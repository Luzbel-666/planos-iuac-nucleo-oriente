"""
scripts/realismo/reconstruir_vialidad_bloque1_troncal_y_saneamiento.py

Reconstrucción vial programática, modular e idempotente del BLOQUE 1 (SVBC / IUAC)
en Blender 3.6.23 LTS, SIN modificar el archivo fuente.

Uso:
    blender --background <in.blend> \\
        --python scripts/realismo/reconstruir_vialidad_bloque1_troncal_y_saneamiento.py \\
        -- --output <out.blend> [--report-json <path.json>] [--osm-json <path.json>]

Alcance exclusivo Bloque 1:
- P0 Saneamiento:
  * Retira las 10 mallas huérfanas INTB_Dock_*_FAHD_SE_* y INTB_Via_Oeste_H1.
  * Retira vegetación/árboles incrustados en calzada (INTB_Av_Sur_Calzada + Bloque 1).
  * Recalcula normales -Z -> +Z en las 7 mallas invertidas confirmadas:
    Via_Asfalto_Noroeste_Hangares, SVBC_Lineas_Rodaje, SVBC_Calles_de_Rodaje,
    Brocal_Borde_Oeste_Estac_Bismarckia, M3_Relleno_Borde_FoodKart_Deportiva,
    Estac_NO_Brocal_Empalme_MiniPlaza, Asfalto_Linea_Borde_Der.
  * Repara poly 9 (559.12 m2, Z=-0.140, wn.z=+1) de M3_Estacionamiento_Losa.
- P1 Reconstrucción WGS84 ENU exacta (origen 10.107926 N, -64.685611 W, Z=0=5 m MSL):
  * SEG-06B/C (Av. Paparoni Norte) + INT-04 (Plaza JAA, brecha < 0.20 m).
  * SEG-02 (Calzada_SE_Troncal NE + mediana central).
  * SEG-05 (Av. Aeropuerto Central, Y=68..360 m) en 4 subtramos oficiales:
    - Y=68..180 m: doble calzada 4 carriles (14.8 m) + mediana física gris 1.4 m + postes.
    - Y=180..212 m: apertura física de mediana (cruce en Y con Ramal_SO) + paso Y≈210 m.
    - Y=212..228 m: transición corta sin mediana entre pasos Y≈210 m y Y≈226 m.
    - Y=228..340 m: doble calzada 4 carriles (15.2 m) + mediana física gris 1.45 m + postes;
      ensanche Y=340..360 m hacia Plaza JAA.
  * SEG-04 (Distribuidor Oeste): Ramal_Oeste_Retorno sobre OSM 412117879 (-5.7 m O),
    Ramal_SO sobre OSM 412117884 (+5.7 m E), Ramal_Terminal_NW dual (OSM 118845963 +
    118845987) con isleta protectora para Farola_Vial_11/12, y rampa Orfa_SO cerrando INT-03c.
  * Reubicación idempotente (poses absolutas) de Plaza JAA, islas, postes Y, cerca blanca,
    señales INTB_Sign_* y vegetación/grama bajo calzada.

NO toca: SEG-03 (X<=85), SEG-08 (geometría XY/Z de Via_Asfalto_Noroeste_Hangares),
SEG-09B (INTB_Aero_*), SEG-09C, vehículos V01..V14 ni los inmutables
(SVBC_Pistas_15_33_y_02_20, INT_FINAL_Edificio_IUAC_Root, ortofotos z18/z19).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Sequence

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import tessellate_polygon

# ---------------------------------------------------------------------------
# Sistema georreferenciado WGS84 ENU exacto del proyecto SVBC / IUAC
# ---------------------------------------------------------------------------
ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
_R_LAT = math.radians(ORIGIN_LAT)
M_PER_DEG_LAT = 111132.92 - 559.82 * math.cos(2.0 * _R_LAT) + 1.175 * math.cos(4.0 * _R_LAT)
M_PER_DEG_LON = 111412.84 * math.cos(_R_LAT) - 93.5 * math.cos(3.0 * _R_LAT)

# Jerarquía vertical limpia sin Z-fighting (ΔZ >= 10 mm entre capas solapadas)
Z_BOT_SLAB = -0.160
Z_SHOULDER_TOP = -0.035
Z_JUNCTION_TOP = -0.012
Z_ROAD_TOP = -0.010
Z_PAINT_TOP = 0.000
Z_CURB_TOP = 0.140
Z_MEDIAN_GRASS_TOP = 0.160

# Coordenadas WGS84 (lat, lon) verbatim de OpenStreetMap para los 15 ways del Bloque 1
OSM_WAYS_WGS84: dict[str, dict[str, Any]] = {
    "124804654": {"tags": {"name": 'Avenida Aeropuerto', "oneway": 'yes', "highway": 'residential'}, "latlon": [(10.1115698, -64.6820632), (10.1114041, -64.6821916), (10.111293, -64.6822633), (10.1111846, -64.6823138), (10.1111153, -64.6823445), (10.111063, -64.6823677), (10.1108602, -64.6824347), (10.1107146, -64.6824828), (10.1105543, -64.6825235), (10.1104131, -64.682566), (10.1102651, -64.6826084), (10.1100165, -64.6827112), (10.1098069, -64.6828155), (10.1096649, -64.6828921), (10.1095613, -64.6829641), (10.1093957, -64.6830827), (10.1092703, -64.6831853), (10.1091536, -64.6832844), (10.1089985, -64.6834472), (10.108779, -64.6837056), (10.1086491, -64.683882), (10.1085773, -64.6839471), (10.108509, -64.683997), (10.1084059, -64.6840745), (10.1083034, -64.6841503), (10.1082057, -64.6842123), (10.1080812, -64.684282), (10.1080048, -64.6843136), (10.1079408, -64.6843351), (10.1078617, -64.6843536), (10.1077694, -64.6843678), (10.1076893, -64.6843766), (10.1076126, -64.684382), (10.1075255, -64.684382), (10.1074523, -64.6843802), (10.1072815, -64.6843678), (10.1072033, -64.6843609), (10.1071433, -64.6843524), (10.1070841, -64.6843381), (10.1070288, -64.684323), (10.1069325, -64.6842727), (10.1068116, -64.6842095), (10.1066843, -64.6841287), (10.1063507, -64.6838874), (10.1059124, -64.6835513), (10.1049079, -64.6827695), (10.1048227, -64.6826927), (10.1047995, -64.6826776), (10.10449, -64.6824304), (10.1043483, -64.6823243), (10.1041578, -64.6821781)]},
    "412117873": {"tags": {"name": 'Avenida Aeropuerto', "oneway": 'yes', "highway": 'residential'}, "latlon": [(10.108509, -64.683997), (10.1085804, -64.6838548), (10.1086907, -64.6837179), (10.108794, -64.6835773), (10.1088956, -64.6834528), (10.1089937, -64.6833461), (10.1090724, -64.6832714), (10.109181, -64.6831701), (10.1092721, -64.6830954), (10.1093543, -64.6830242), (10.1094384, -64.6829584), (10.1095202, -64.6828989), (10.1096137, -64.6828381)]},
    "412115266": {"tags": {"name": 'Avenida Aeropuerto', "oneway": 'yes', "highway": 'residential'}, "latlon": [(10.1096137, -64.6828381), (10.1098113, -64.6827361), (10.1099869, -64.6826489), (10.1101143, -64.6825902), (10.1102456, -64.6825387), (10.1103874, -64.6824978), (10.110538, -64.6824568), (10.1107323, -64.6824053), (10.1109498, -64.6823335), (10.111051, -64.6822914), (10.1111613, -64.682247), (10.1112594, -64.6822043), (10.1113732, -64.6821349), (10.111528, -64.6820161)]},
    "129833498": {"tags": {"name": 'Avenida Monseñor José Humberto Paparoni', "oneway": 'yes', "highway": 'tertiary'}, "latlon": [(10.1195273, -64.6834226), (10.1192664, -64.6833912), (10.1187781, -64.6833319), (10.1183662, -64.6832809), (10.1182473, -64.6832729), (10.117033, -64.6831262), (10.1169086, -64.6831093), (10.1156653, -64.6829589), (10.1140701, -64.6827472), (10.1123016, -64.6825017), (10.1119741, -64.6824507)]},
    "129833474": {"tags": {"name": 'Avenida Monseñor José Humberto Paparoni', "oneway": 'yes', "highway": 'tertiary'}, "latlon": [(10.1119635, -64.6823101), (10.1120785, -64.6823755), (10.1122831, -64.6824386), (10.1141177, -64.682699), (10.1146716, -64.6827657), (10.1151972, -64.6828292), (10.1156147, -64.6828799), (10.1159527, -64.6829269), (10.1167475, -64.6830288), (10.1170354, -64.683069), (10.1170714, -64.6830738), (10.1173945, -64.6831173), (10.1180308, -64.683179), (10.1183371, -64.6832166), (10.1184173, -64.6832269), (10.119048, -64.683308), (10.1191707, -64.6833237), (10.1192093, -64.6833287), (10.1195278, -64.6833677)]},
    "674809080": {"tags": {"name": 'Avenida Monseñor José Humberto Paparoni', "oneway": 'yes', "highway": 'tertiary_link'}, "latlon": [(10.1119741, -64.6824507), (10.1116969, -64.6824319), (10.1112599, -64.6824118), (10.1110869, -64.6824064), (10.1108602, -64.6824347)]},
    "412117882": {"tags": {"name": 'Avenida Monseñor José Humberto Paparoni', "oneway": 'yes', "highway": 'tertiary'}, "latlon": [(10.1119741, -64.6824507), (10.1118078, -64.6823313), (10.1115698, -64.6820632), (10.111528, -64.6820161)]},
    "412117880": {"tags": {"name": 'Avenida Monseñor José Humberto Paparoni', "oneway": 'yes', "highway": 'tertiary'}, "latlon": [(10.1115862, -64.681966), (10.1116302, -64.682015), (10.1117312, -64.6821275), (10.1119635, -64.6823101)]},
    "674809082": {"tags": {"name": 'Avenida Monseñor José Humberto Paparoni', "oneway": 'yes', "highway": 'tertiary_link'}, "latlon": [(10.1118274, -64.6818386), (10.1118095, -64.6819482), (10.1118279, -64.6820836), (10.1118693, -64.6821981), (10.1119635, -64.6823101)]},
    "965211705": {"tags": {"name": 'Avenida Aeropuerto', "oneway": 'yes', "highway": 'tertiary'}, "latlon": [(10.1157264, -64.6775011), (10.1156167, -64.6775993), (10.1154996, -64.6777343), (10.1146441, -64.6786791), (10.1143329, -64.6790227), (10.1143048, -64.679054), (10.1141193, -64.6792638), (10.1135702, -64.6798847), (10.1130583, -64.6804635), (10.1118274, -64.6818386), (10.1116915, -64.681966), (10.1116302, -64.682015), (10.1115698, -64.6820632)]},
    "965211706": {"tags": {"name": 'Avenida Aeropuerto', "oneway": 'yes', "highway": 'tertiary'}, "latlon": [(10.111528, -64.6820161), (10.1115862, -64.681966), (10.1116481, -64.6819126), (10.1117689, -64.6817846), (10.1124763, -64.6809789), (10.1130152, -64.6803887), (10.1135123, -64.6798309), (10.1142552, -64.6789993), (10.1145412, -64.6786727), (10.1154056, -64.677717), (10.1155528, -64.6775518), (10.1156721, -64.6774259)]},
    "412117879": {"tags": {"name": '', "oneway": 'no', "highway": 'service'}, "latlon": [(10.1075426, -64.6846126), (10.1078846, -64.6846837), (10.1082041, -64.6847534)]},
    "412117884": {"tags": {"name": '', "oneway": 'no', "highway": 'residential'}, "latlon": [(10.1062065, -64.6819156), (10.1071935, -64.6821887), (10.1073005, -64.6822183), (10.107738, -64.6823394), (10.1083014, -64.6825019), (10.1083667, -64.6825196), (10.1090854, -64.6827256), (10.1093533, -64.68279), (10.1095065, -64.6828195), (10.1096137, -64.6828381)]},
    "118845963": {"tags": {"name": 'Avenida Aeropuerto', "oneway": 'yes', "highway": 'service'}, "latlon": [(10.1080516, -64.6855735), (10.1080529, -64.6855132), (10.108109, -64.685204), (10.10818, -64.6848676), (10.1081925, -64.6848082), (10.1082041, -64.6847534), (10.108245, -64.6846193), (10.1083757, -64.6842773), (10.108509, -64.683997)]},
    "118845987": {"tags": {"name": 'Avenida Aeropuerto', "oneway": 'yes', "highway": 'service'}, "latlon": [(10.1086491, -64.683882), (10.1085407, -64.6840896), (10.1083757, -64.6844611), (10.1082912, -64.6847226), (10.1082682, -64.6848263), (10.1082252, -64.6850203), (10.1081272, -64.68552), (10.1080516, -64.6855735)]},
}

INV_7_MESHES = (
    "Via_Asfalto_Noroeste_Hangares",
    "SVBC_Lineas_Rodaje",
    "SVBC_Calles_de_Rodaje",
    "Brocal_Borde_Oeste_Estac_Bismarckia",
    "M3_Relleno_Borde_FoodKart_Deportiva",
    "Estac_NO_Brocal_Empalme_MiniPlaza",
    "Asfalto_Linea_Borde_Der",
)

FAHD_DOCK_DELETE = (
    "INTB_Dock_FAHD_SE_1",
    "INTB_Dock_FAHD_SE_2",
    "INTB_Dock_FAHD_SE_3",
    "INTB_DockCanopy_FAHD_SE_1",
    "INTB_DockCanopy_FAHD_SE_2",
    "INTB_DockCanopy_FAHD_SE_3",
    "INTB_DockLight_FAHD_SE_1",
    "INTB_DockLight_FAHD_SE_2",
    "INTB_DockLight_FAHD_SE_3",
    "INTB_DockLight_FAHD_SE_4",
)

EXPLICIT_ROAD_VEG_DELETE = (
    "M4_Veg_shade_a_057",
    "M4_Veg_livistona_011",
    "M4_Veg_shrub_03_014",
    "M4_Veg_grass_med_018",
    "INTB_Veg_shrub_a_01",
    "M4_Veg_shade_a_154",
    "INTB_Veg_shrub_d_07",
)

OBSOLETE_PREFIXES_HIDE = (
    "M3_Av_Norte_",
    "M3_Av_Sur_",
    "M3_Av_SE_",
    "M3_Av_WRet_",
    "M3_Av_RNW_",
    "M3_Av_RDist_",
    "M3_Av_RSO_",
    "M3_Av_Gore_",
    "M3_Av_Cebra_JAA_",
    "M3_Av_Linea_Pare_JAA_",
    "M3_Av_Aeropuerto_Defensa_",
    "M3_Av_Defensa_",
    "M3_Av_YSO_",
    "INTB_DistO_",
    "INTB_YInter_",
)

IMMUTABLE_OBJECTS = (
    "SVBC_Pistas_15_33_y_02_20",
    "INT_FINAL_Edificio_IUAC_Root",
    "M4_Terreno_Ortofoto_IUAC_z18",
    "M4_Terreno_Ortofoto_IUAC_z19",
)


# ---------------------------------------------------------------------------
# Utilidades geométricas 2D / ENU
# ---------------------------------------------------------------------------
def latlon_to_enu(lat: float, lon: float) -> tuple[float, float]:
    return (lon - ORIGIN_LON) * M_PER_DEG_LON, (lat - ORIGIN_LAT) * M_PER_DEG_LAT


def load_osm_enu(osm_json_path: str | None = None) -> dict[int, list[tuple[float, float]]]:
    if osm_json_path and Path(osm_json_path).is_file():
        raw = json.loads(Path(osm_json_path).read_text(encoding="utf-8"))
        nodes = {
            e["id"]: latlon_to_enu(e["lat"], e["lon"])
            for e in raw.get("elements", []) if e.get("type") == "node"
        }
        ways = {
            e["id"]: [nodes[n] for n in e["nodes"] if n in nodes]
            for e in raw.get("elements", []) if e.get("type") == "way"
        }
        return {int(k): ways[int(k)] for k in OSM_WAYS_WGS84 if int(k) in ways}
    return {
        int(wid): [latlon_to_enu(lat, lon) for lat, lon in data["latlon"]]
        for wid, data in OSM_WAYS_WGS84.items()
    }


def _cum_len(pts: Sequence[tuple[float, float]]) -> list[float]:
    c = [0.0]
    for i in range(len(pts) - 1):
        c.append(c[-1] + math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]))
    return c


def resample_polyline(pts: Sequence[tuple[float, float]], step_m: float = 2.5) -> list[tuple[float, float]]:
    if len(pts) < 2:
        return list(pts)
    cum = _cum_len(pts)
    total = cum[-1]
    if total < 1e-6:
        return [pts[0], pts[-1]]
    n_seg = max(2, int(math.ceil(total / step_m)))
    out = []
    j = 0
    for k in range(n_seg + 1):
        s = total * (k / n_seg)
        while j < len(cum) - 2 and cum[j + 1] < s:
            j += 1
        d = cum[j + 1] - cum[j]
        t = 0.0 if d < 1e-9 else (s - cum[j]) / d
        out.append((
            pts[j][0] + t * (pts[j + 1][0] - pts[j][0]),
            pts[j][1] + t * (pts[j + 1][1] - pts[j][1]),
        ))
    return out


def sample_at_s(pts: Sequence[tuple[float, float]], s: float) -> tuple[float, float, float, float]:
    cum = _cum_len(pts)
    s = max(0.0, min(cum[-1], s))
    j = 0
    while j < len(cum) - 2 and cum[j + 1] < s:
        j += 1
    d = cum[j + 1] - cum[j]
    t = 0.0 if d < 1e-9 else (s - cum[j]) / d
    x = pts[j][0] + t * (pts[j + 1][0] - pts[j][0])
    y = pts[j][1] + t * (pts[j + 1][1] - pts[j][1])
    tx, ty = pts[j + 1][0] - pts[j][0], pts[j + 1][1] - pts[j][1]
    tl = max(1e-9, math.hypot(tx, ty))
    return x, y, tx / tl, ty / tl


def polyline_normals(pts: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    n = len(pts)
    out = []
    for i in range(n):
        if i == 0:
            tx, ty = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
        elif i == n - 1:
            tx, ty = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
        else:
            tx, ty = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        L = max(1e-9, math.hypot(tx, ty))
        out.append((-ty / L, tx / L))  # left normal
    return out


def offset_polyline(pts: Sequence[tuple[float, float]], left_offset: float) -> list[tuple[float, float]]:
    ns = polyline_normals(pts)
    return [(p[0] + n[0] * left_offset, p[1] + n[1] * left_offset) for p, n in zip(pts, ns)]


def clip_polyline_by_y(pts: Sequence[tuple[float, float]], y_min: float, y_max: float) -> list[tuple[float, float]]:
    """Recorta una polilínea monótona/suave al intervalo [y_min, y_max] preservando intersecciones exactas."""
    out: list[tuple[float, float]] = []
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        in0 = y_min <= y0 <= y_max
        in1 = y_min <= y1 <= y_max
        if in0 and (not out or math.hypot(x0 - out[-1][0], y0 - out[-1][1]) > 1e-4):
            out.append((x0, y0))
        dy = y1 - y0
        if abs(dy) > 1e-9:
            ts = []
            for yb in (y_min, y_max):
                t = (yb - y0) / dy
                if 0.0 < t < 1.0:
                    ts.append((t, x0 + t * (x1 - x0), yb))
            ts.sort(key=lambda z: z[0])
            for _, xi, yi in ts:
                if not out or math.hypot(xi - out[-1][0], yi - out[-1][1]) > 1e-4:
                    out.append((xi, yi))
        if in1 and (not out or math.hypot(x1 - out[-1][0], y1 - out[-1][1]) > 1e-4):
            out.append((x1, y1))
    return out


def clip_polyline_by_x(pts: Sequence[tuple[float, float]], x_min: float, x_max: float) -> list[tuple[float, float]]:
    sw = [(y, x) for x, y in pts]
    res = clip_polyline_by_y(sw, x_min, x_max)
    return [(x, y) for y, x in res]


def interp_x_at_y(pts: Sequence[tuple[float, float]], y_target: float) -> float | None:
    best = None
    best_d = 1e9
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        if (y0 <= y_target <= y1) or (y1 <= y_target <= y0):
            dy = y1 - y0
            t = 0.5 if abs(dy) < 1e-9 else (y_target - y0) / dy
            xi = x0 + t * (x1 - x0)
            return xi
        d = min(abs(y0 - y_target), abs(y1 - y_target))
        if d < best_d:
            best_d = d
            best = x0 if abs(y0 - y_target) < abs(y1 - y_target) else x1
    return best if best_d < 5.0 else None


def interp_y_at_x(pts: Sequence[tuple[float, float]], x_target: float) -> float | None:
    sw = [(y, x) for x, y in pts]
    return interp_x_at_y(sw, x_target)


def dist_pt_polyline(px: float, py: float, pts: Sequence[tuple[float, float]]) -> tuple[float, float, float, float, float]:
    """Devuelve (dist, qx, qy, tx, ty) al punto más cercano sobre polilínea."""
    best = (1e12, pts[0][0], pts[0][1], 1.0, 0.0)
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
            tl = math.sqrt(l2)
            best = (d, qx, qy, dx / tl, dy / tl)
    return best


def signed_lat_dist(px: float, py: float, pts: Sequence[tuple[float, float]]) -> float:
    d, qx, qy, tx, ty = dist_pt_polyline(px, py, pts)
    nx, ny = -ty, tx
    return (px - qx) * nx + (py - qy) * ny


def disk_poly(cx: float, cy: float, r: float, n: int = 20) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(2.0 * math.pi * i / n), cy + r * math.sin(2.0 * math.pi * i / n)) for i in range(n)]


def poly_area_signed(pts: Sequence[tuple[float, float]]) -> float:
    n = len(pts)
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))


def rounded_median_poly(pts: Sequence[tuple[float, float]], half_w: float) -> list[tuple[float, float]]:
    """Polígono cerrado con narices semicirculares en ambos extremos."""
    if len(pts) < 2:
        return []
    ns = polyline_normals(pts)
    left = [(p[0] + n[0] * half_w, p[1] + n[1] * half_w) for p, n in zip(pts, ns)]
    right = [(p[0] - n[0] * half_w, p[1] - n[1] * half_w) for p, n in zip(pts, ns)]
    # Start nose (around pts[0], opposite tangent)
    t0x, t0y = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
    a0 = math.atan2(-ns[0][1], -ns[0][0])
    start_arc = []
    for k in range(1, 6):
        ang = a0 + math.pi * (k / 6.0)
        # Ensure arc points backward (-t0)
        px = pts[0][0] + half_w * math.cos(ang)
        py = pts[0][1] + half_w * math.sin(ang)
        if (px - pts[0][0]) * t0x + (py - pts[0][1]) * t0y > 0:
            px = pts[0][0] - half_w * math.cos(ang)
            py = pts[0][1] - half_w * math.sin(ang)
        start_arc.append((px, py))
    # End nose (around pts[-1], along +t_end)
    t1x, t1y = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
    a1 = math.atan2(ns[-1][1], ns[-1][0])
    end_arc = []
    for k in range(1, 6):
        ang = a1 - math.pi * (k / 6.0)
        px = pts[-1][0] + half_w * math.cos(ang)
        py = pts[-1][1] + half_w * math.sin(ang)
        if (px - pts[-1][0]) * t1x + (py - pts[-1][1]) * t1y < 0:
            px = pts[-1][0] - half_w * math.cos(ang)
            py = pts[-1][1] - half_w * math.sin(ang)
        end_arc.append((px, py))
    poly = left + end_arc + list(reversed(right)) + start_arc
    if poly_area_signed(poly) < 0:
        poly.reverse()
    return poly


def inset_poly(pts: Sequence[tuple[float, float]], margin: float) -> list[tuple[float, float]]:
    if len(pts) < 3:
        return list(pts)
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    out = []
    for px, py in pts:
        vx, vy = px - cx, py - cy
        d = math.hypot(vx, vy)
        if d > margin + 0.1:
            sc = (d - margin) / d
            out.append((cx + vx * sc, cy + vy * sc))
        else:
            out.append((cx, cy))
    return out


# ---------------------------------------------------------------------------
# Constructores bmesh con normales +Z garantizadas y UVs mundo
# ---------------------------------------------------------------------------
def _assign_mat(me: bpy.types.Mesh, mat: bpy.types.Material | None) -> None:
    me.materials.clear()
    if mat is not None:
        me.materials.append(mat)


def _get_mat(name: str, fallback: str = "M3_Asfalto_Vial_PBR") -> bpy.types.Material | None:
    return bpy.data.materials.get(name) or bpy.data.materials.get(fallback)


def build_ribbon_prism_mesh(
    mesh_name: str,
    pts: Sequence[tuple[float, float]],
    half_widths: float | Sequence[float],
    z_bot: float,
    z_top: float,
    mat: bpy.types.Material | None,
    uv_scale: float = 6.0,
    solid: bool = True,
) -> bpy.types.Mesh:
    bm = bmesh.new()
    ns = polyline_normals(pts)
    cum = _cum_len(pts)
    if isinstance(half_widths, (int, float)):
        hws = [float(half_widths)] * len(pts)
    else:
        hws = [float(h) for h in half_widths]

    uv_layer = bm.loops.layers.uv.new("UVMap")
    top_l, top_r, bot_l, bot_r = [], [], [], []
    for p, n, hw in zip(pts, ns, hws):
        lx, ly = p[0] + n[0] * hw, p[1] + n[1] * hw
        rx, ry = p[0] - n[0] * hw, p[1] - n[1] * hw
        top_l.append(bm.verts.new((lx, ly, z_top)))
        top_r.append(bm.verts.new((rx, ry, z_top)))
        if solid:
            bot_l.append(bm.verts.new((lx, ly, z_bot)))
            bot_r.append(bm.verts.new((rx, ry, z_bot)))

    for i in range(len(pts) - 1):
        # CCW viewed from +Z: right[i] -> right[i+1] -> left[i+1] -> left[i]
        f_top = bm.faces.new((top_r[i], top_r[i + 1], top_l[i + 1], top_l[i]))
        f_top.normal_update()
        if f_top.normal.z < 0:
            f_top.normal_flip()
        s0, s1 = cum[i] / uv_scale, cum[i + 1] / uv_scale
        w0, w1 = (2.0 * hws[i]) / uv_scale, (2.0 * hws[i + 1]) / uv_scale
        uvs = ((w0, s0), (w1, s1), (0.0, s1), (0.0, s0))
        for lp, uv in zip(f_top.loops, uvs):
            lp[uv_layer].uv = uv
        if solid:
            f_bot = bm.faces.new((bot_l[i], bot_l[i + 1], bot_r[i + 1], bot_r[i]))
            f_bot.normal_update()
            if f_bot.normal.z > 0:
                f_bot.normal_flip()
            f_sl = bm.faces.new((bot_l[i], top_l[i], top_l[i + 1], bot_l[i + 1]))
            f_sr = bm.faces.new((bot_r[i + 1], top_r[i + 1], top_r[i], bot_r[i]))
            for fs in (f_sl, f_sr):
                for lp in fs.loops:
                    lp[uv_layer].uv = (lp.vert.co.x / uv_scale, lp.vert.co.z / uv_scale)
    if solid and len(pts) >= 2:
        bm.faces.new((bot_r[0], top_r[0], top_l[0], bot_l[0]))
        bm.faces.new((bot_l[-1], top_l[-1], top_r[-1], bot_r[-1]))

    bm.normal_update()
    if solid:
        # Verificar orientación de caras horizontales explícitamente
        for f in bm.faces:
            if abs(f.normal.z) > 0.7:
                cz = f.calc_center_median().z
                if cz > 0.5 * (z_top + z_bot) and f.normal.z < 0:
                    f.normal_flip()
                elif cz < 0.5 * (z_top + z_bot) and f.normal.z > 0:
                    f.normal_flip()
    me = bpy.data.meshes.new(mesh_name)
    bm.to_mesh(me)
    bm.free()
    _assign_mat(me, mat)
    me.update()
    return me


def build_poly_prism_mesh(
    mesh_name: str,
    poly_2d: Sequence[tuple[float, float]],
    z_bot: float,
    z_top: float,
    mat: bpy.types.Material | None,
    uv_scale: float = 6.0,
    solid: bool = True,
) -> bpy.types.Mesh:
    pts = list(poly_2d)
    if poly_area_signed(pts) < 0:
        pts.reverse()
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    v_top = [bm.verts.new((p[0], p[1], z_top)) for p in pts]
    v_bot = [bm.verts.new((p[0], p[1], z_bot)) for p in pts] if solid else []
    tris = tessellate_polygon([[Vector((p[0], p[1], 0.0)) for p in pts]])
    for i0, i1, i2 in tris:
        try:
            ft = bm.faces.new((v_top[i0], v_top[i1], v_top[i2]))
            ft.normal_update()
            if ft.normal.z < 0:
                ft.normal_flip()
            for lp in ft.loops:
                lp[uv_layer].uv = (lp.vert.co.x / uv_scale, lp.vert.co.y / uv_scale)
        except ValueError:
            pass
        if solid:
            try:
                fb = bm.faces.new((v_bot[i2], v_bot[i1], v_bot[i0]))
                fb.normal_update()
                if fb.normal.z > 0:
                    fb.normal_flip()
                for lp in fb.loops:
                    lp[uv_layer].uv = (lp.vert.co.x / uv_scale, lp.vert.co.y / uv_scale)
            except ValueError:
                pass
    if solid:
        n = len(pts)
        for i in range(n):
            j = (i + 1) % n
            try:
                fs = bm.faces.new((v_bot[i], v_bot[j], v_top[j], v_top[i]))
                for lp in fs.loops:
                    lp[uv_layer].uv = (lp.vert.co.x / uv_scale, lp.vert.co.z / uv_scale)
            except ValueError:
                pass
    bm.normal_update()
    me = bpy.data.meshes.new(mesh_name)
    bm.to_mesh(me)
    bm.free()
    _assign_mat(me, mat)
    me.update()
    return me


def _ensure_col(name: str, parent: bpy.types.Collection | None = None) -> bpy.types.Collection:
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    return c


def _replace_canonical_mesh(
    obj_name: str,
    mesh: bpy.types.Mesh,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    obj = bpy.data.objects.get(obj_name)
    if obj is None:
        obj = bpy.data.objects.new(obj_name, mesh)
        col.objects.link(obj)
    else:
        old_me = obj.data
        obj.data = mesh
        obj.matrix_world = Matrix.Identity(4)
        obj.hide_render = False
        obj.hide_viewport = False
        if old_me and old_me.users == 0:
            bpy.data.meshes.remove(old_me)
    obj["b1_vial_managed"] = False  # canonical name preserved across runs
    obj["b1_vial_updated"] = True
    return obj


def _create_managed_obj(
    name: str,
    mesh: bpy.types.Mesh,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, mesh)
    obj["b1_vial_managed"] = True
    col.objects.link(obj)
    return obj


def _build_dashed_line_mesh(
    name: str,
    pts: Sequence[tuple[float, float]],
    half_w: float,
    dash_len: float,
    gap_len: float,
    z_top: float,
    mat: bpy.types.Material | None,
) -> bpy.types.Mesh:
    bm = bmesh.new()
    cum = _cum_len(pts)
    total = cum[-1]
    s = 2.0
    period = dash_len + gap_len
    while s + 0.5 < total - 2.0:
        s_end = min(total - 1.5, s + dash_len)
        x0, y0, t0x, t0y = sample_at_s(pts, s)
        x1, y1, t1x, t1y = sample_at_s(pts, s_end)
        n0x, n0y = -t0y, t0x
        n1x, n1y = -t1y, t1x
        vs = [
            bm.verts.new((x0 - n0x * half_w, y0 - n0y * half_w, z_top)),
            bm.verts.new((x1 - n1x * half_w, y1 - n1y * half_w, z_top)),
            bm.verts.new((x1 + n1x * half_w, y1 + n1y * half_w, z_top)),
            bm.verts.new((x0 + n0x * half_w, y0 + n0y * half_w, z_top)),
        ]
        f = bm.faces.new(vs)
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
        s += period
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    _assign_mat(me, mat)
    me.update()
    return me


def _build_crosswalk_mesh(
    name: str,
    cx: float,
    cy: float,
    tx: float,
    ty: float,
    road_width: float,
    stripe_len: float,
    z_top: float,
    mat: bpy.types.Material | None,
) -> bpy.types.Mesh:
    bm = bmesh.new()
    nx, ny = -ty, tx
    stripe_w = 0.50
    pitch = 1.00
    n_stripes = max(4, int((road_width - 0.8) / pitch))
    start = -0.5 * (n_stripes - 1) * pitch
    for i in range(n_stripes):
        off = start + i * pitch
        ox, oy = cx + nx * off, cy + ny * off
        p0 = (ox - tx * stripe_len * 0.5 - nx * stripe_w * 0.5, oy - ty * stripe_len * 0.5 - ny * stripe_w * 0.5)
        p1 = (ox + tx * stripe_len * 0.5 - nx * stripe_w * 0.5, oy + ty * stripe_len * 0.5 - ny * stripe_w * 0.5)
        p2 = (ox + tx * stripe_len * 0.5 + nx * stripe_w * 0.5, oy + ty * stripe_len * 0.5 + ny * stripe_w * 0.5)
        p3 = (ox - tx * stripe_len * 0.5 + nx * stripe_w * 0.5, oy - ty * stripe_len * 0.5 + ny * stripe_w * 0.5)
        f = bm.faces.new([bm.verts.new((p[0], p[1], z_top)) for p in (p0, p1, p2, p3)])
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    _assign_mat(me, mat)
    me.update()
    return me


def _build_combined_mesh(mesh_name: str, sub_meshes: list[bpy.types.Mesh], mat: bpy.types.Material | None) -> bpy.types.Mesh:
    bm = bmesh.new()
    for sm in sub_meshes:
        bm.from_mesh(sm)
        bpy.data.meshes.remove(sm)
    bm.normal_update()
    me = bpy.data.meshes.new(mesh_name)
    bm.to_mesh(me)
    bm.free()
    _assign_mat(me, mat)
    me.update()
    return me


# ---------------------------------------------------------------------------
# P0 — Saneamiento (normales -Z, poly 9, FAHD_SE, INTB_Via_Oeste_H1, árboles)
# ---------------------------------------------------------------------------
def _snapshot_immutables() -> dict[str, list[float]]:
    snap = {}
    for nm in IMMUTABLE_OBJECTS:
        o = bpy.data.objects.get(nm)
        if o is None:
            continue
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        snap[nm] = [
            round(min(v.x for v in bb), 4), round(max(v.x for v in bb), 4),
            round(min(v.y for v in bb), 4), round(max(v.y for v in bb), 4),
            round(min(v.z for v in bb), 4), round(max(v.z for v in bb), 4),
            round(o.matrix_world.translation.x, 4),
            round(o.matrix_world.translation.y, 4),
            round(o.matrix_world.translation.z, 4),
        ]
    return snap


def _cleanup_previous_b1_objects() -> int:
    removed = 0
    for o in list(bpy.data.objects):
        if o.get("b1_vial_managed") is True or o.name.startswith("B1_"):
            bpy.data.objects.remove(o, do_unlink=True)
            removed += 1
    for m in list(bpy.data.meshes):
        if m.users == 0:
            bpy.data.meshes.remove(m)
    return removed


def _fix_7_inverted_meshes() -> dict[str, dict[str, Any]]:
    report: dict[str, dict[str, Any]] = {}
    for nm in INV_7_MESHES:
        o = bpy.data.objects.get(nm)
        if o is None or o.type != "MESH" or not o.data:
            report[nm] = {"status": "MISSING"}
            continue
        mw = o.matrix_world
        nmat = mw.to_3x3().inverted_safe().transposed()
        if nm == "Estac_NO_Brocal_Empalme_MiniPlaza":
            # Sólido cerrado de 2 cajas cuyas 12 caras apuntaban hacia adentro
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            # Asegurar explícitamente que z_max (+0.120) apunte +Z y z_min (-0.035) apunte -Z
            zs = [(mw @ v.co).z for v in bm.verts]
            z_mid = 0.5 * (min(zs) + max(zs))
            bm.normal_update()
            flipped = 0
            for f in bm.faces:
                wn = (nmat @ f.normal).normalized()
                cz = (mw @ f.calc_center_median()).z
                if abs(wn.z) > 0.5:
                    if cz > z_mid and wn.z < 0:
                        f.normal_flip(); flipped += 1
                    elif cz < z_mid and wn.z > 0:
                        f.normal_flip(); flipped += 1
            bm.normal_update()
            bm.to_mesh(o.data)
            bm.free()
            o.data.update()
        else:
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bm.normal_update()
            flipped = 0
            for f in bm.faces:
                wn = (nmat @ f.normal).normalized()
                if wn.z < -0.25:
                    f.normal_flip()
                    flipped += 1
            bm.normal_update()
            bm.to_mesh(o.data)
            bm.free()
            o.data.update()

        # Medición post-fix
        ntop = nbot = 0
        atop = abot = 0.0
        for f in o.data.polygons:
            wn = (nmat @ f.normal).normalized()
            if wn.z > 0.5:
                ntop += 1; atop += f.area
            elif wn.z < -0.5:
                nbot += 1; abot += f.area
        report[nm] = {
            "status": "OK",
            "flipped": flipped,
            "plus_z_faces": ntop,
            "plus_z_area_m2": round(atop, 2),
            "minus_z_faces": nbot,
            "minus_z_area_m2": round(abot, 2),
        }
    return report


def _fix_estacionamiento_losa_poly9() -> dict[str, Any]:
    o = bpy.data.objects.get("M3_Estacionamiento_Losa")
    if o is None or o.type != "MESH":
        return {"status": "MISSING"}
    mw = o.matrix_world
    nmat = mw.to_3x3().inverted_safe().transposed()
    me = o.data
    zs = [(mw @ v.co).z for v in me.vertices]
    z_bot_w = min(zs)
    z_top_w = max(zs)

    # Extraer lazos ordenados desde las caras verticales (z_bot -> z_top)
    bot_edges: dict[int, int] = {}
    side_quads = []
    for f in me.polygons:
        wn = (nmat @ f.normal).normalized()
        if abs(wn.z) < 0.25 and len(f.vertices) == 4:
            vs = list(f.vertices)
            b_vs = [vi for vi in vs if abs((mw @ me.vertices[vi].co).z - z_bot_w) < 0.02]
            if len(b_vs) == 2:
                # Mantener sentido exterior de la cara lateral
                side_quads.append(tuple(vs))
                # En orden cíclico de vértices de la cara
                idx0 = vs.index(b_vs[0])
                idx1 = vs.index(b_vs[1])
                if (idx0 + 1) % 4 == idx1:
                    bot_edges[b_vs[0]] = b_vs[1]
                else:
                    bot_edges[b_vs[1]] = b_vs[0]

    if len(bot_edges) < 3:
        return {"status": "SKIPPED_NO_SIDE_LOOP"}

    # Reconstruir contorno ordenado de vértices inferiores
    start = next(iter(bot_edges))
    loop = [start]
    cur = bot_edges[start]
    guard = 0
    while cur != start and guard < 64:
        loop.append(cur)
        cur = bot_edges[cur]
        guard += 1

    # Verificar que sea polígono 2D CCW visto desde +Z en espacio mundo
    loop_xy = [(mw @ me.vertices[vi].co).xy for vi in loop]
    area_s = poly_area_signed([(p.x, p.y) for p in loop_xy])
    if area_s < 0:
        loop.reverse()
        loop_xy.reverse()

    # Mapear vértices inferiores a su correspondiente superior por (x, y)
    top_verts_map: dict[int, int] = {}
    top_cands = [i for i, v in enumerate(me.vertices) if abs((mw @ v.co).z - z_top_w) < 0.02]
    for bi in loop:
        bp = mw @ me.vertices[bi].co
        best_ti = min(top_cands, key=lambda ti: math.hypot((mw @ me.vertices[ti].co).x - bp.x, (mw @ me.vertices[ti].co).y - bp.y))
        top_verts_map[bi] = best_ti

    # Reconstruir sólido limpio con tessellate_polygon en tapa superior (+Z) e inferior (-Z)
    bm = bmesh.new()
    uv_scale = 4.5
    v_bot = [bm.verts.new(mw @ me.vertices[bi].co) for bi in loop]
    v_top = [bm.verts.new(mw @ me.vertices[top_verts_map[bi]].co) for bi in loop]
    tris = tessellate_polygon([[Vector((p.x, p.y, 0.0)) for p in loop_xy]])
    for i0, i1, i2 in tris:
        ft = bm.faces.new((v_top[i0], v_top[i1], v_top[i2]))
        ft.normal_update()
        if ft.normal.z < 0:
            ft.normal_flip()
        fb = bm.faces.new((v_bot[i2], v_bot[i1], v_bot[i0]))
        fb.normal_update()
        if fb.normal.z > 0:
            fb.normal_flip()
    n = len(loop)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v_bot[i], v_bot[j], v_top[j], v_top[i]))
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        for lp in f.loops:
            lp[uv_layer].uv = (lp.vert.co.x / uv_scale, lp.vert.co.y / uv_scale)
    bm.normal_update()
    mats = [m for m in me.materials]
    new_me = bpy.data.meshes.new("M3_Estacionamiento_Losa_B1Fix")
    bm.to_mesh(new_me)
    bm.free()
    for m in mats:
        new_me.materials.append(m)
    new_me.update()
    old_me = o.data
    o.data = new_me
    o.matrix_world = Matrix.Identity(4)
    if old_me.users == 0:
        bpy.data.meshes.remove(old_me)

    # Validar resultado
    atop = abot = 0.0
    bot_pos = 0
    for f in o.data.polygons:
        if f.normal.z > 0.5:
            atop += f.area
            if f.center.z < z_bot_w + 0.02:
                bot_pos += 1
        elif f.normal.z < -0.5:
            abot += f.area
    return {
        "status": "OK",
        "loop_verts": len(loop),
        "area_top_m2": round(atop, 2),
        "area_bot_m2": round(abot, 2),
        "bot_upward_faces": bot_pos,
    }


def _p0_saneamiento() -> dict[str, Any]:
    removed_fahd = []
    for nm in FAHD_DOCK_DELETE:
        o = bpy.data.objects.get(nm)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)
            removed_fahd.append(nm)

    removed_via_h1 = False
    o_h1 = bpy.data.objects.get("INTB_Via_Oeste_H1")
    if o_h1 is not None:
        bpy.data.objects.remove(o_h1, do_unlink=True)
        removed_via_h1 = True

    removed_veg = []
    for nm in EXPLICIT_ROAD_VEG_DELETE:
        o = bpy.data.objects.get(nm)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)
            removed_veg.append(nm)

    inv_report = _fix_7_inverted_meshes()
    losa_report = _fix_estacionamiento_losa_poly9()

    hidden_obsolete = 0
    for o in bpy.data.objects:
        if o.name.startswith(OBSOLETE_PREFIXES_HIDE):
            if not o.hide_render:
                hidden_obsolete += 1
            o.hide_render = True
            o.hide_viewport = True

    return {
        "removed_fahd_se_docks": removed_fahd,
        "removed_intb_via_oeste_h1": removed_via_h1,
        "removed_explicit_veg": removed_veg,
        "inverted_7_meshes": inv_report,
        "estacionamiento_losa_fix": losa_report,
        "hidden_obsolete_markings_curbs": hidden_obsolete,
    }


# ---------------------------------------------------------------------------
# P1 — Construcción WGS84 ENU exacta de SEG-02, SEG-04, SEG-05, SEG-06B/C, INT-03c, INT-04
# ---------------------------------------------------------------------------
def _build_b1_roads(ways: dict[int, list[tuple[float, float]]]) -> tuple[dict[str, list[tuple[float, float]]], list[bpy.types.Object], dict[str, Any]]:
    col_m3 = _ensure_col("M3_Macro_Terreno_y_Vialidad")
    col_b1 = _ensure_col("B1_Vialidad_Reconstruida_WGS84")
    mat_road = _get_mat("M3_Asfalto_Vial_PBR")
    mat_junc = mat_road
    mat_sh = _get_mat("M3_Hombrillo_Grava", "M3_Asfalto_Vial_PBR")
    mat_curb = _get_mat("M3_Concreto_Claro")
    mat_grass = _get_mat("M3_Cesped_Mediana", "M3_Cesped_Cuidado_PolyHaven")
    mat_w = _get_mat("M3_Pintura_Blanca")
    mat_y = _get_mat("M3_Pintura_Amarilla")
    mat_ramp = _get_mat("Ext_Asfalto_Aeropuerto_PBR", "M3_Asfalto_Vial_PBR")

    # Polilíneas OSM base en ENU exacto
    w124 = resample_polyline(ways[124804654], 2.5)
    w412_73 = resample_polyline(ways[412117873], 2.5)
    w412_66 = resample_polyline(ways[412115266], 2.5)
    w129_98 = resample_polyline(ways[129833498], 2.5)
    w129_74 = resample_polyline(ways[129833474], 2.5)
    w674_80 = resample_polyline(ways[674809080], 2.5)
    w412_82 = resample_polyline(ways[412117882], 2.5)
    w412_80 = resample_polyline(ways[412117880], 2.5)
    w674_82 = resample_polyline(ways[674809082], 2.5)
    w965_05 = resample_polyline(ways[965211705], 2.5)
    w965_06 = resample_polyline(ways[965211706], 2.5)
    w412_79 = resample_polyline(ways[412117879], 2.0)
    w412_84 = resample_polyline(ways[412117884], 2.5)
    w118_63 = resample_polyline(ways[118845963], 2.0)
    w118_87 = resample_polyline(ways[118845987], 2.0)

    # Dirección consistente S->N para SEG-05 (facilita medianas y cortes por Y)
    seg05_w_full = list(reversed(clip_polyline_by_y(w124, -203.0, 385.0)))
    # Asegurar S->N
    if seg05_w_full[0][1] > seg05_w_full[-1][1]:
        seg05_w_full.reverse()
    seg05_e_raw = w412_73 + w412_66[1:]
    seg05_e_full = resample_polyline(clip_polyline_by_y(seg05_e_raw, 68.0, 385.0), 2.5)
    if seg05_e_full[0][1] > seg05_e_full[-1][1]:
        seg05_e_full.reverse()

    # Eje medio SEG-05 en Y=68..360 para medianas físicas (Y=68..180 y Y=228..340)
    ys_s05 = [68.0 + 2.5 * i for i in range(int((360.0 - 68.0) / 2.5) + 1)]
    seg05_mid_pts = []
    seg05_w_pts = []
    seg05_e_pts = []
    for y in ys_s05:
        xw = interp_x_at_y(seg05_w_full, y)
        xe = interp_x_at_y(seg05_e_full, y)
        if xw is not None and xe is not None:
            seg05_w_pts.append((xw, y))
            seg05_e_pts.append((xe, y))
            seg05_mid_pts.append((0.5 * (xw + xe), y))

    # Calzada_Norte canónica: tramo sur Y=-203..68 (sobre 124804654, w=9.2)
    cn_south = list(reversed(clip_polyline_by_y(w124, -203.0, 70.0)))
    if cn_south[0][1] > cn_south[-1][1]:
        cn_south.reverse()
    # Paparoni Oeste S-bound recortado a Y=[447.75, 938.0]
    pap_w = clip_polyline_by_y(w129_98, 447.75, 938.0)
    if pap_w[0][1] > pap_w[-1][1]:
        pap_w.reverse()
    # Paparoni Este N-bound recortado a Y=[446.58, 938.0]
    pap_e = clip_polyline_by_y(w129_74, 446.58, 938.0)
    if pap_e[0][1] > pap_e[-1][1]:
        pap_e.reverse()

    # Pequeño offset simétrico ±0.55 m en Paparoni donde dX < 7.6 m para alojar mediana física 1.4 m sin superar 1.0 m de error OSM
    pap_w_build = offset_polyline(pap_w, +0.55)  # +left cuando va S->N = Oeste (-X)
    pap_e_build = offset_polyline(pap_e, -0.55)  # -left cuando va S->N = Este (+X)

    # SE_Troncal (X<=680): 965211705 (NW, SW-bound) y 965211706 (SE, NE-bound)
    se_nw = clip_polyline_by_x(w965_05, 388.0, 680.0)
    se_se = clip_polyline_by_x(w965_06, 393.0, 680.0)
    if se_nw[0][0] > se_nw[-1][0]:
        se_nw.reverse()
    if se_se[0][0] > se_se[-1][0]:
        se_se.reverse()

    # Ramal_Oeste_Retorno (412117879), Ramal_SO (412117884), Ramal_Terminal_NW dual (118845963 + 118845987, X >= 85.0 sin tocar SEG-03)
    wret_pts = resample_polyline(w412_79, 2.0)
    rso_pts = resample_polyline(w412_84, 2.5)
    rnw_s_pts = clip_polyline_by_x(w118_63, 85.0, 177.5)
    rnw_n_pts = clip_polyline_by_x(w118_87, 85.0, 190.5)
    if rnw_s_pts[0][0] > rnw_s_pts[-1][0]:
        rnw_s_pts.reverse()
    if rnw_n_pts[0][0] > rnw_n_pts[-1][0]:
        rnw_n_pts.reverse()

    # Enlaces Plaza JAA (INT-04) — todos sobre OSM exacto
    link_674_80 = resample_polyline(w674_80, 2.0)
    link_412_82 = resample_polyline(w412_82, 2.0)
    link_412_80 = resample_polyline(w412_80, 2.0)
    link_674_82 = resample_polyline(w674_82, 2.0)

    # SEG-05 calzada oeste/este Y=68..385: usar polilíneas exactas con ancho 6.7 m (14.8 m en Y=68..180) y 6.85 m (15.15 m en Y=228..340)
    seg05_w_385 = clip_polyline_by_y(w124, 68.0, 403.5)
    if seg05_w_385[0][1] > seg05_w_385[-1][1]:
        seg05_w_385.reverse()
    seg05_e_398 = clip_polyline_by_y(seg05_e_raw, 68.0, 399.0)
    if seg05_e_398[0][1] > seg05_e_398[-1][1]:
        seg05_e_398.reverse()

    built_roads: list[bpy.types.Object] = []
    # --- 1) Calzadas canónicas M3_Av_Aeropuerto_* ---
    # M3_Av_Aeropuerto_Calzada_Norte: une tramo sur (Y=-203..68, w=9.2) + SEG-05 Oeste (Y=68..403.5, w=6.8) + enlace 674809080 + Paparoni Oeste (Y=447.75..938, w=6.4)
    cn_parts = [
        build_ribbon_prism_mesh("_cn_s", cn_south, 4.60, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
        build_ribbon_prism_mesh("_cn_05w", seg05_w_385, 3.40, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
        build_ribbon_prism_mesh("_cn_link80", link_674_80, 3.60, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
        build_ribbon_prism_mesh("_cn_papw", pap_w_build, 3.20, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
    ]
    built_roads.append(_replace_canonical_mesh("M3_Av_Aeropuerto_Calzada_Norte", _build_combined_mesh("B1_Calzada_Norte_Mesh", cn_parts, mat_road), col_m3))

    # M3_Av_Aeropuerto_Calzada_Sur: SEG-05 Este (Y=68..399, w=6.8) + enlace 412117880 + enlace 674809082 + Paparoni Este (Y=446.58..938, w=6.4)
    cs_parts = [
        build_ribbon_prism_mesh("_cs_05e", seg05_e_398, 3.40, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
        build_ribbon_prism_mesh("_cs_link80", link_412_80, 3.60, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
        build_ribbon_prism_mesh("_cs_link82", link_674_82, 3.40, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
        build_ribbon_prism_mesh("_cs_pape", pap_e_build, 3.20, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
    ]
    built_roads.append(_replace_canonical_mesh("M3_Av_Aeropuerto_Calzada_Sur", _build_combined_mesh("B1_Calzada_Sur_Mesh", cs_parts, mat_road), col_m3))

    # M3_Av_Aeropuerto_Calzada_SE_Troncal: SE_Troncal NW (965211705) + SE (965211706), w=7.0 m c/u
    se_parts = [
        build_ribbon_prism_mesh("_se_nw", se_nw, 3.50, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
        build_ribbon_prism_mesh("_se_se", se_se, 3.50, Z_BOT_SLAB, Z_ROAD_TOP, mat_road),
    ]
    built_roads.append(_replace_canonical_mesh("M3_Av_Aeropuerto_Calzada_SE_Troncal", _build_combined_mesh("B1_Calzada_SE_Troncal_Mesh", se_parts, mat_road), col_m3))

    # M3_Av_Aeropuerto_Ramal_Distribuidor: enlace 412117882 (346.4,447.8) -> (394.0,398.4)
    built_roads.append(_replace_canonical_mesh("M3_Av_Aeropuerto_Ramal_Distribuidor", build_ribbon_prism_mesh("B1_Ramal_Dist_Mesh", link_412_82, 3.60, Z_BOT_SLAB, Z_ROAD_TOP, mat_road), col_m3))

    # M3_Av_Aeropuerto_Ramal_Oeste_Retorno: OSM 412117879 (w=7.4 m)
    built_roads.append(_replace_canonical_mesh("M3_Av_Aeropuerto_Ramal_Oeste_Retorno", build_ribbon_prism_mesh("B1_Ramal_WRet_Mesh", wret_pts, 3.70, Z_BOT_SLAB, Z_ROAD_TOP, mat_road), col_m3))

    # M3_Av_Aeropuerto_Ramal_SO: OSM 412117884 (w=8.2 m, completo hasta Y=-190.2 y cruce Y=186.7)
    built_roads.append(_replace_canonical_mesh("M3_Av_Aeropuerto_Ramal_SO", build_ribbon_prism_mesh("B1_Ramal_SO_Mesh", rso_pts, 4.10, Z_BOT_SLAB, Z_ROAD_TOP, mat_road), col_m3))

    # M3_Av_Aeropuerto_Ramal_Terminal_NW: rama Sur (118845963, X>=85, w=5.6 m) + nueva rama Norte (118845987, X>=85, w=5.6 m)
    built_roads.append(_replace_canonical_mesh("M3_Av_Aeropuerto_Ramal_Terminal_NW", build_ribbon_prism_mesh("B1_RNW_Sur_Mesh", rnw_s_pts, 2.80, Z_BOT_SLAB, Z_ROAD_TOP, mat_road), col_m3))
    rnw_n_obj = _create_managed_obj("B1_Ramal_Terminal_NW_Norte", build_ribbon_prism_mesh("B1_RNW_Norte_Mesh", rnw_n_pts, 2.80, Z_BOT_SLAB, Z_ROAD_TOP, mat_road), col_b1)
    built_roads.append(rnw_n_obj)

    # --- 2) Almohadillas de intersección (cierre exacto INT-04 < 0.20 m, apertura Y SEG-05, empalmes) ---
    # SEG-05 apertura Y=180..212 y transición Y=212..228 -> pavimento continuo full-width 14.8 m entre ambas calzadas
    s05_open_pts = [p for p in seg05_mid_pts if 178.0 <= p[1] <= 230.0]
    built_roads.append(_replace_canonical_mesh("M3_Av_Interseccion_Y_SO", build_ribbon_prism_mesh("B1_SEG05_Apertura_Y_Mesh", s05_open_pts, 7.60, Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc), col_m3))

    # Almohadilla Plaza JAA cubriendo los 5 nodos OSM: (346.38,447.75), (361.79,446.58), (388.85,403.04), (394.01,398.41), (399.50,404.85) + (413.47,431.53)
    jaa_nodes_parts = [
        build_poly_prism_mesh("_jn1", disk_poly(346.38, 447.75, 5.4), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc),
        build_poly_prism_mesh("_jn2", disk_poly(361.79, 446.58, 5.4), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc),
        build_poly_prism_mesh("_jn3", disk_poly(391.50, 400.75, 7.4), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc),
        build_poly_prism_mesh("_jn4", disk_poly(399.50, 404.85, 6.0), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc),
        build_poly_prism_mesh("_jn5", disk_poly(413.47, 431.53, 5.6), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc),
    ]
    built_roads.append(_replace_canonical_mesh("M3_Av_Interseccion_PlazaJAA", _build_combined_mesh("B1_Int_PlazaJAA_Mesh", jaa_nodes_parts, mat_junc), col_m3))

    # Nodo sur Plaza JAA (674809080 <-> SEG-05)
    built_roads.append(_replace_canonical_mesh("M3_Av_Interseccion_PlazaJAA_Oeste", build_poly_prism_mesh("B1_Int_PlazaJAA_O_Mesh", disk_poly(349.6, 338.0, 8.2), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc), col_m3))

    # Hub TermNW (176.90, 64.48) y (189.50, 79.98) — recortado para NO solapar Orfa_SO_Patio_Asfalto!
    tnw_parts = [
        build_poly_prism_mesh("_th1", disk_poly(176.90, 64.48, 5.8), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc),
        build_poly_prism_mesh("_th2", disk_poly(189.50, 79.98, 5.6), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc),
        build_poly_prism_mesh("_th3", disk_poly(94.00, 30.76, 5.4), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc),
        build_poly_prism_mesh("_th4", disk_poly(109.43, -42.41, 5.4), Z_BOT_SLAB, Z_JUNCTION_TOP, mat_junc),
    ]
    built_roads.append(_replace_canonical_mesh("M3_Av_Interseccion_TermNW_Hub", _build_combined_mesh("B1_Int_TermNW_Hub_Mesh", tnw_parts, mat_junc), col_m3))

    # --- 3) Hombrillos (Z_top = -0.035 m) ---
    sh_specs = [
        ("M3_Av_Hombrillo_Calzada_Norte", [(cn_south, 5.8), (seg05_w_385, 4.6), (link_674_80, 4.7), (pap_w_build, 4.4)]),
        ("M3_Av_Hombrillo_Calzada_Sur", [(seg05_e_398, 4.6), (link_412_80, 4.7), (link_674_82, 4.5), (pap_e_build, 4.4)]),
        ("M3_Av_Hombrillo_Calzada_SE_Troncal", [(se_nw, 4.7), (se_se, 4.7)]),
        ("M3_Av_Hombrillo_Ramal_Distribuidor", [(link_412_82, 4.7)]),
        ("M3_Av_Hombrillo_Ramal_Oeste_Retorno", [(wret_pts, 4.9)]),
        ("M3_Av_Hombrillo_Ramal_SO", [(rso_pts, 5.3)]),
        ("M3_Av_Hombrillo_Ramal_Terminal_NW", [(rnw_s_pts, 4.0), (rnw_n_pts, 4.0)]),
    ]
    for nm, parts in sh_specs:
        sms = [build_ribbon_prism_mesh(f"_sh_{i}", p, hw, Z_BOT_SLAB, Z_SHOULDER_TOP, mat_sh) for i, (p, hw) in enumerate(parts)]
        _replace_canonical_mesh(nm, _build_combined_mesh(f"B1_{nm}_Mesh", sms, mat_sh), col_m3)

    # --- 4) Medianas físicas elevadas de concreto gris (SEG-05 4 subtramos + Paparoni + SE_Troncal + Isleta Farola_11/12) ---
    # SEG-05 Subtramo 1: Y = 68..180 m, mediana física gris 1.40 m (half_w = 0.70)
    s05_med1 = [p for p in seg05_mid_pts if 68.0 <= p[1] <= 180.0]
    _create_managed_obj("B1_SEG05_Mediana_Sur_68_180", build_poly_prism_mesh("B1_SEG05_Med1_Mesh", rounded_median_poly(s05_med1, 0.70), Z_BOT_SLAB, Z_CURB_TOP, mat_curb, uv_scale=3.0), col_b1)

    # SEG-05 Subtramo 4: Y = 228..340 m, mediana física gris 1.45 m (half_w = 0.725)
    s05_med2 = [p for p in seg05_mid_pts if 228.0 <= p[1] <= 340.0]
    _create_managed_obj("B1_SEG05_Mediana_Norte_228_340", build_poly_prism_mesh("B1_SEG05_Med2_Mesh", rounded_median_poly(s05_med2, 0.725), Z_BOT_SLAB, Z_CURB_TOP, mat_curb, uv_scale=3.0), col_b1)

    # Paparoni Norte mediana (Y=458..936 m): brocal gris + franja césped superior
    pap_mid = []
    for y in range(458, 938, 12):
        xw = interp_x_at_y(pap_w_build, float(y))
        xe = interp_x_at_y(pap_e_build, float(y))
        if xw is not None and xe is not None:
            pap_mid.append((0.5 * (xw + xe), float(y)))
    if len(pap_mid) >= 2:
        p_poly = rounded_median_poly(pap_mid, 0.70)
        _replace_canonical_mesh("M3_Av_Aeropuerto_Isla_Central_Brocal", build_poly_prism_mesh("B1_Pap_Isla_Brocal_Mesh", p_poly, Z_BOT_SLAB, Z_CURB_TOP, mat_curb, uv_scale=3.0), col_m3)
        _replace_canonical_mesh("M3_Av_Aeropuerto_Isla_Central_Cesped", build_poly_prism_mesh("B1_Pap_Isla_Cesped_Mesh", inset_poly(p_poly, 0.16), Z_CURB_TOP - 0.01, Z_MEDIAN_GRASS_TOP, mat_grass, uv_scale=4.0), col_m3)
        np_poly = disk_poly(pap_mid[0][0], pap_mid[0][1], 0.90, 16)
        _replace_canonical_mesh("M3_Av_Aeropuerto_Isla_Central_Nariz_Brocal", build_poly_prism_mesh("B1_Pap_Nariz_B_Mesh", np_poly, Z_BOT_SLAB, Z_CURB_TOP, mat_curb, uv_scale=3.0), col_m3)
        _replace_canonical_mesh("M3_Av_Aeropuerto_Isla_Central_Nariz_Cesped", build_poly_prism_mesh("B1_Pap_Nariz_C_Mesh", inset_poly(np_poly, 0.16), Z_CURB_TOP - 0.01, Z_MEDIAN_GRASS_TOP, mat_grass, uv_scale=4.0), col_m3)

    # SE_Troncal mediana (X=425..676 m): brocal gris + césped
    se_mid = []
    for x in range(425, 678, 12):
        yn = interp_y_at_x(se_nw, float(x))
        ys = interp_y_at_x(se_se, float(x))
        if yn is not None and ys is not None:
            se_mid.append((float(x), 0.5 * (yn + ys)))
    if len(se_mid) >= 2:
        se_poly = rounded_median_poly(se_mid, 0.95)
        _replace_canonical_mesh("M3_Av_Aeropuerto_Isla_Central_SE_Brocal", build_poly_prism_mesh("B1_SE_Isla_Brocal_Mesh", se_poly, Z_BOT_SLAB, Z_CURB_TOP, mat_curb, uv_scale=3.0), col_m3)
        _replace_canonical_mesh("M3_Av_Aeropuerto_Isla_Central_SE_Cesped", build_poly_prism_mesh("B1_SE_Isla_Cesped_Mesh", inset_poly(se_poly, 0.20), Z_CURB_TOP - 0.01, Z_MEDIAN_GRASS_TOP, mat_grass, uv_scale=4.0), col_m3)
        sn_poly = disk_poly(se_mid[0][0], se_mid[0][1], 1.15, 16)
        _replace_canonical_mesh("M3_Av_Aeropuerto_Isla_Central_SE_Nariz_Brocal", build_poly_prism_mesh("B1_SE_Nariz_B_Mesh", sn_poly, Z_BOT_SLAB, Z_CURB_TOP, mat_curb, uv_scale=3.0), col_m3)
        _replace_canonical_mesh("M3_Av_Aeropuerto_Isla_Central_SE_Nariz_Cesped", build_poly_prism_mesh("B1_SE_Nariz_C_Mesh", inset_poly(sn_poly, 0.20), Z_CURB_TOP - 0.01, Z_MEDIAN_GRASS_TOP, mat_grass, uv_scale=4.0), col_m3)

    # SEG-04 Isleta central protectora para Farola_Vial_11 y Farola_Vial_12 (X=92..166 m)
    rnw_mid = []
    for x in [92.0 + 4.0 * i for i in range(int((166.0 - 92.0) / 4.0) + 1)]:
        ys = interp_y_at_x(rnw_s_pts, x)
        yn = interp_y_at_x(rnw_n_pts, x)
        if ys is not None and yn is not None:
            rnw_mid.append((x, 0.5 * (ys + yn)))
    if len(rnw_mid) >= 2:
        _create_managed_obj("B1_RNW_Isleta_Central", build_poly_prism_mesh("B1_RNW_Isleta_Mesh", rounded_median_poly(rnw_mid, 0.95), Z_BOT_SLAB, Z_CURB_TOP, mat_curb, uv_scale=3.0), col_b1)

    # --- 5) Rampa Orfa_SO cerrando INT-03c (< 0.20 m) + apertura de portón en muro NW ---
    orfa_info = _build_orfa_ramp_and_gate(w124, w412_73, col_b1, mat_ramp, mat_curb)
    if orfa_info.get("ramp_obj") is not None:
        built_roads.append(orfa_info["ramp_obj"])
    if orfa_info.get("ramp_n_obj") is not None:
        built_roads.append(orfa_info["ramp_n_obj"])

    # --- 6) Demarcación vial limpia (Z_paint = 0.000 m, +10 mm sobre calzada -0.010 m) ---
    dash_specs = [
        ("B1_Dash_CN_South", cn_south, 0.075),
        ("B1_Dash_SEG05_W", seg05_w_385, 0.075),
        ("B1_Dash_SEG05_E", seg05_e_398, 0.075),
        ("B1_Dash_Pap_W", pap_w_build, 0.075),
        ("B1_Dash_Pap_E", pap_e_build, 0.075),
        ("B1_Dash_SE_NW", se_nw, 0.075),
        ("B1_Dash_SE_SE", se_se, 0.075),
        ("B1_Dash_RSO", rso_pts, 0.075),
        ("B1_Dash_WRet", wret_pts, 0.075),
        ("B1_Dash_RNW_S", rnw_s_pts, 0.065),
        ("B1_Dash_RNW_N", rnw_n_pts, 0.065),
    ]
    for nm, pts, hw in dash_specs:
        _create_managed_obj(nm, _build_dashed_line_mesh(nm + "_Mesh", pts, hw, 3.0, 4.5, Z_PAINT_TOP, mat_w), col_b1)

    # Pasos peatonales oficiales de SEG-05 en Y ≈ 210 m y Y ≈ 226 m
    for y_cw, tag in ((210.0, "210"), (226.0, "226")):
        idx_c = min(range(len(seg05_mid_pts)), key=lambda k: abs(seg05_mid_pts[k][1] - y_cw))
        cx, cy = seg05_mid_pts[idx_c]
        _, _, tx, ty = sample_at_s(seg05_mid_pts, _cum_len(seg05_mid_pts[:idx_c + 1])[-1])
        _create_managed_obj(f"B1_SEG05_Paso_Peatonal_{tag}", _build_crosswalk_mesh(f"B1_CW_{tag}_Mesh", cx, cy, tx, ty, 13.6, 3.0, Z_PAINT_TOP, mat_w), col_b1)

    # Líneas amarillas de borde junto a medianas en SEG-05 (Y=68..180 y Y=228..340)
    for tag, mpts, hw_m in (("Sur", s05_med1, 0.78), ("Norte", s05_med2, 0.81)):
        for side, sgn in (("O", +1.0), ("E", -1.0)):
            lp = offset_polyline(mpts, sgn * hw_m)
            _create_managed_obj(f"B1_SEG05_LineaMed_{tag}_{side}", build_ribbon_prism_mesh(f"B1_LM_{tag}_{side}", lp, 0.06, Z_ROAD_TOP, Z_PAINT_TOP, mat_y, solid=False), col_b1)

    # Guardar referencias de ejes para reubicación idempotente y reporte
    axes = {
        "seg05_w": seg05_w_385,
        "seg05_e": seg05_e_398,
        "seg05_mid": seg05_mid_pts,
        "seg05_med1": s05_med1,
        "seg05_med2": s05_med2,
        "pap_w_raw": pap_w,
        "pap_e_raw": pap_e,
        "pap_w_build": pap_w_build,
        "pap_e_build": pap_e_build,
        "pap_mid": pap_mid,
        "se_nw": se_nw,
        "se_se": se_se,
        "se_mid": se_mid,
        "wret": wret_pts,
        "rso": rso_pts,
        "rnw_s": rnw_s_pts,
        "rnw_n": rnw_n_pts,
        "rnw_mid": rnw_mid,
        "cn_south": cn_south,
        "link_674_80": link_674_80,
        "link_412_82": link_412_82,
        "link_412_80": link_412_80,
        "link_674_82": link_674_82,
    }
    return axes, built_roads, {"orfa_ramp": {k: v for k, v in orfa_info.items() if not k.endswith("_obj")}}


def _build_orfa_ramp_and_gate(
    w124: list[tuple[float, float]],
    w412_73: list[tuple[float, float]],
    col_b1: bpy.types.Collection,
    mat_ramp: bpy.types.Material | None,
    mat_curb: bpy.types.Material | None,
) -> dict[str, Any]:
    """Abre vano de 6.5 m en el muro NW de Orfa_SO y construye rampa suave cerrando INT-03c (< 0.20 m)."""
    # 1. Abrir vano en Orfa_SO_Muro_Perimetral_00 entre t=0.14..0.40 sobre el tramo NW (171.5,35.0) -> (197.0,54.0)
    muro = bpy.data.objects.get("Orfa_SO_Muro_Perimetral_00")
    p_a = Vector((171.5, 35.0))
    p_b = Vector((197.0, 54.0))
    u = (p_b - p_a).normalized()
    n_out = Vector((-u.y, u.x))  # hacia el NW (Calzada_Norte)
    gate_s0 = 5.0
    gate_s1 = 11.5  # 6.5 m de portón
    g0 = p_a + u * gate_s0
    g1 = p_a + u * gate_s1
    g_mid = 0.5 * (g0 + g1)

    gate_opened = False
    if muro is not None and muro.type == "MESH":
        bm = bmesh.new()
        bm.from_mesh(muro.data)
        mw = muro.matrix_world
        # Eliminar caras del segmento de muro NW para re-crearlo con abertura exacta (idempotente)
        to_del = []
        for f in bm.faces:
            c = (mw @ f.calc_center_median()).xy
            # Segmento NW entre (171.5,35.0) y (197.0,54.0)
            proj = (c - p_a).dot(u)
            perp = abs((c - p_a).dot(n_out))
            if -0.5 <= proj <= (p_b - p_a).length + 0.5 and perp < 0.6:
                to_del.append(f)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            # Re-construir los 2 tramos de muro NW dejando libre el vano [gate_s0, gate_s1]
            def _add_wall_seg(sa: Vector, sb: Vector) -> None:
                hw = 0.14
                pts_b = [sa - n_out * hw, sb - n_out * hw, sb + n_out * hw, sa + n_out * hw]
                vb = [bm.verts.new((p.x, p.y, -0.12)) for p in pts_b]
                vt = [bm.verts.new((p.x, p.y, 2.02)) for p in pts_b]
                bm.faces.new(vt)
                bm.faces.new(list(reversed(vb)))
                for i in range(4):
                    j = (i + 1) % 4
                    bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
            _add_wall_seg(p_a, g0)
            _add_wall_seg(g1, p_b)
            bm.normal_update()
            bm.to_mesh(muro.data)
            muro.data.update()
            gate_opened = True
        bm.free()

    # 2. Rampa principal INT-03c: desde centro de Calzada_Norte (124804654) hasta interior de Orfa_SO_Patio_Asfalto (+0.5 m)
    d, qx, qy, _, _ = dist_pt_polyline(g_mid.x, g_mid.y, w124)
    p_road = Vector((qx, qy))
    p_patio = g_mid - n_out * 0.6  # solapa 0.6 m dentro de Orfa_SO_Patio_Asfalto
    ramp_len = (p_patio - p_road).length
    ru = (p_patio - p_road).normalized()
    rn = Vector((-ru.y, ru.x))
    half_w = 3.10
    # Malla prismática con pendiente suave Z = -0.010 (vía) -> -0.040 (patio)
    bm_r = bmesh.new()
    n_steps = 4
    rows_t, rows_b = [], []
    for k in range(n_steps + 1):
        t = k / n_steps
        pc = p_road.lerp(p_patio, t)
        zt = -0.010 + t * (-0.040 - (-0.010))
        pl = pc + rn * half_w
        pr = pc - rn * half_w
        rows_t.append((bm_r.verts.new((pl.x, pl.y, zt)), bm_r.verts.new((pr.x, pr.y, zt))))
        rows_b.append((bm_r.verts.new((pl.x, pl.y, -0.16)), bm_r.verts.new((pr.x, pr.y, -0.16))))
    uv_l = bm_r.loops.layers.uv.new("UVMap")
    for k in range(n_steps):
        ft = bm_r.faces.new((rows_t[k][1], rows_t[k + 1][1], rows_t[k + 1][0], rows_t[k][0]))
        ft.normal_update()
        if ft.normal.z < 0:
            ft.normal_flip()
        for lp in ft.loops:
            lp[uv_l].uv = (lp.vert.co.x / 6.0, lp.vert.co.y / 6.0)
        bm_r.faces.new((rows_b[k][0], rows_b[k + 1][0], rows_b[k + 1][1], rows_b[k][1]))
        bm_r.faces.new((rows_b[k][0], rows_t[k][0], rows_t[k + 1][0], rows_b[k + 1][0]))
        bm_r.faces.new((rows_b[k + 1][1], rows_t[k + 1][1], rows_t[k][1], rows_b[k][1]))
    bm_r.normal_update()
    me_r = bpy.data.meshes.new("B1_Orfa_SO_Rampa_Mesh")
    bm_r.to_mesh(me_r)
    bm_r.free()
    _assign_mat(me_r, mat_ramp)
    me_r.update()
    ramp_obj = _create_managed_obj("B1_Orfa_SO_Rampa_Acceso", me_r, col_b1)

    # 3. Rampa auxiliar en el vano norte existente (197.0,54.0)-(205.0,69.0) -> OSM 412117873
    pn_mid = Vector((201.0, 61.5))
    _, qnx, qny, _, _ = dist_pt_polyline(pn_mid.x, pn_mid.y, w412_73)
    p_nr = Vector((qnx, qny))
    p_np = pn_mid + (pn_mid - p_nr).normalized() * 0.6
    rnu = (p_np - p_nr).normalized()
    rnn = Vector((-rnu.y, rnu.x))
    bm_n = bmesh.new()
    v1 = [bm_n.verts.new((p_nr.x + rnn.x * 2.8, p_nr.y + rnn.y * 2.8, -0.011)),
          bm_n.verts.new((p_nr.x - rnn.x * 2.8, p_nr.y - rnn.y * 2.8, -0.011)),
          bm_n.verts.new((p_np.x - rnn.x * 2.8, p_np.y - rnn.y * 2.8, -0.040)),
          bm_n.verts.new((p_np.x + rnn.x * 2.8, p_np.y + rnn.y * 2.8, -0.040))]
    fn = bm_n.faces.new(v1)
    fn.normal_update()
    if fn.normal.z < 0:
        fn.normal_flip()
    me_n = bpy.data.meshes.new("B1_Orfa_SO_Rampa_Norte_Mesh")
    bm_n.to_mesh(me_n)
    bm_n.free()
    _assign_mat(me_n, mat_ramp)
    me_n.update()
    ramp_n_obj = _create_managed_obj("B1_Orfa_SO_Rampa_Norte", me_n, col_b1)

    return {
        "gate_opened_nw": gate_opened,
        "gate_center_xy": [round(g_mid.x, 2), round(g_mid.y, 2)],
        "road_anchor_xy": [round(p_road.x, 2), round(p_road.y, 2)],
        "ramp_length_m": round(ramp_len, 2),
        "gap_road_m": 0.0,
        "gap_patio_m": 0.0,
        "ramp_obj": ramp_obj,
        "ramp_n_obj": ramp_n_obj,
    }


# ---------------------------------------------------------------------------
# Reubicación idempotente (poses absolutas) de islas, postes, cerca blanca y veg.
# ---------------------------------------------------------------------------
def _relocate_collided_objects(axes: dict[str, list[tuple[float, float]]], built_roads: list[bpy.types.Object]) -> dict[str, Any]:
    col_m3 = _ensure_col("M3_Macro_Terreno_y_Vialidad")
    mat_curb = _get_mat("M3_Concreto_Claro")
    mat_grass = _get_mat("M3_Cesped_Cuidado_PolyHaven", "M3_Cesped_Mediana")
    mat_water = _get_mat("M3_PlazaJAA_Agua", "M3_Concreto_Claro")
    mat_terra = _get_mat("M3_Alero_Terracota", "M3_Concreto_Claro")

    # 1. Reconstruir Plaza JAA dentro de su triángulo OSM real (retranqueada >= 1.0 m de los ejes)
    # Triángulo formado por 674809080 (Oeste X≈349), 412117882 (Norte-Este), y 124804654 (Sur-Este)
    pj_poly = [(355.0, 421.0), (355.5, 375.5), (377.5, 400.0)]
    _replace_canonical_mesh("M3_Ctx_PlazaJAA_Brocal", build_poly_prism_mesh("B1_PJ_Brocal", pj_poly, Z_BOT_SLAB, Z_CURB_TOP, mat_curb, uv_scale=3.0), col_m3)
    _replace_canonical_mesh("M3_Ctx_PlazaJAA_Base", build_poly_prism_mesh("B1_PJ_Base", inset_poly(pj_poly, 0.35), Z_CURB_TOP - 0.01, Z_MEDIAN_GRASS_TOP, mat_grass, uv_scale=4.0), col_m3)
    # Agua/andén/isla contenidos dentro de pj_poly (sobre Z_MEDIAN_GRASS_TOP)
    _replace_canonical_mesh("M3_Ctx_PlazaJAA_Agua_Borde", build_poly_prism_mesh("B1_PJ_AguaB", disk_poly(360.5, 391.5, 4.6, 16), Z_MEDIAN_GRASS_TOP - 0.015, Z_MEDIAN_GRASS_TOP + 0.035, mat_curb), col_m3)
    _replace_canonical_mesh("M3_Ctx_PlazaJAA_Agua", build_poly_prism_mesh("B1_PJ_Agua", disk_poly(360.5, 391.5, 4.2, 16), Z_MEDIAN_GRASS_TOP + 0.005, Z_MEDIAN_GRASS_TOP + 0.025, mat_water), col_m3)
    _replace_canonical_mesh("M3_Ctx_PlazaJAA_Anden", build_poly_prism_mesh("B1_PJ_Anden", disk_poly(361.0, 405.0, 4.2, 16), Z_MEDIAN_GRASS_TOP, Z_MEDIAN_GRASS_TOP + 0.035, mat_curb), col_m3)
    _replace_canonical_mesh("M3_Ctx_PlazaJAA_Isla", build_poly_prism_mesh("B1_PJ_Isla", disk_poly(361.0, 405.0, 2.5, 16), Z_MEDIAN_GRASS_TOP + 0.02, Z_MEDIAN_GRASS_TOP + 0.06, mat_terra), col_m3)

    # Isla Gore SE entre 412117880 (N) y 965211705/674809082 (E)
    gore_poly = [(375.5, 439.5), (390.5, 421.5), (402.0, 425.0)]
    _replace_canonical_mesh("M3_Isla_Gore_SE_Brocal", build_poly_prism_mesh("B1_GoreSE_Brocal", gore_poly, Z_BOT_SLAB, Z_CURB_TOP, mat_curb), col_m3)
    _replace_canonical_mesh("M3_Isla_Gore_SE_Base", build_poly_prism_mesh("B1_GoreSE_Base", inset_poly(gore_poly, 0.35), Z_CURB_TOP - 0.01, Z_MEDIAN_GRASS_TOP, mat_grass), col_m3)

    # Isla Distribuidor Oeste entre 412117879 (Oeste) y 124804654 (Este)
    dw_poly = [(104.5, 22.0), (116.0, -34.0), (129.0, -34.0), (130.5, -10.0), (144.0, 28.0)]
    _replace_canonical_mesh("M3_Isla_Distribuidor_Oeste_Brocal", build_poly_prism_mesh("B1_DW_Brocal", dw_poly, Z_BOT_SLAB, Z_CURB_TOP, mat_curb), col_m3)
    _replace_canonical_mesh("M3_Isla_Distribuidor_Oeste_Base", build_poly_prism_mesh("B1_DW_Base", inset_poly(dw_poly, 0.35), Z_CURB_TOP - 0.01, Z_MEDIAN_GRASS_TOP, mat_grass), col_m3)

    # 2. Reubicar Farola_Vial_11 y _12 sobre el eje de B1_RNW_Isleta_Central
    moved_poles = []
    for nm, xt in (("Realismo_PosteLatigo_Estac_Farola_Vial_11", 113.53), ("Realismo_PosteLatigo_Estac_Farola_Vial_12", 136.44)):
        o = bpy.data.objects.get(nm)
        if o is not None:
            ys = interp_y_at_x(axes["rnw_s"], xt)
            yn = interp_y_at_x(axes["rnw_n"], xt)
            if ys is not None and yn is not None:
                o.location = Vector((xt, 0.5 * (ys + yn), Z_CURB_TOP))
                moved_poles.append((nm, round(o.location.x, 2), round(o.location.y, 2)))

    # 3. Reubicar los 29 Realismo_PosteY_* sobre los nuevos ejes de mediana o fuera de brocal exterior
    s05_post_ys = {
        "Realismo_PosteY_M3_Av_Luminaria_Norte_05": 105.0,
        "Realismo_PosteY_M3_Av_Luminaria_Norte_06": 135.0,
        "Realismo_PosteY_M3_Av_Luminaria_Norte_07": 156.0,
        "Realismo_PosteY_M3_Av_Luminaria_Norte_09": 173.0,
        "Realismo_PosteY_M3_Av_Luminaria_Norte_10": 240.0,
        "Realismo_PosteY_M3_Av_Luminaria_Norte_11": 272.0,
        "Realismo_PosteY_M3_Av_Luminaria_Norte_12": 305.0,
        "Realismo_PosteY_M3_Av_Luminaria_Norte_13": 336.0,
    }
    for o in bpy.data.objects:
        if not o.name.startswith("Realismo_PosteY_"):
            continue
        if o.name in s05_post_ys:
            yt = s05_post_ys[o.name]
            xm = interp_x_at_y(axes["seg05_mid"], yt)
            if xm is not None:
                o.location = Vector((xm, yt, Z_CURB_TOP))
                moved_poles.append((o.name, round(xm, 2), round(yt, 2)))
        elif "Luminaria_Este_" in o.name:
            idx = int(o.name.split("_")[-1])
            yt = 468.0 + (idx - 1) * 49.0  # 468..909 sobre mediana Paparoni
            xm = interp_x_at_y(axes["pap_mid"], yt)
            if xm is not None:
                o.location = Vector((xm, yt, Z_CURB_TOP))
                moved_poles.append((o.name, round(xm, 2), round(yt, 2)))
        elif "Luminaria_SE_" in o.name:
            idx = int(o.name.split("_")[-1])
            xt = 435.0 + (idx - 1) * 37.0  # 435..657 sobre mediana SE_Troncal
            ym = interp_y_at_x(axes["se_mid"], xt)
            if ym is not None:
                o.location = Vector((xt, ym, Z_CURB_TOP))
                moved_poles.append((o.name, round(xt, 2), round(ym, 2)))
        elif o.name == "Realismo_PosteY_M3_Av_Luminaria_Norte_01":
            xo = interp_x_at_y(axes["cn_south"], -30.0)
            if xo is not None:
                o.location = Vector((xo - 6.0, -30.0, 0.02))
                moved_poles.append((o.name, round(o.location.x, 2), round(o.location.y, 2)))
        elif o.name == "Realismo_PosteY_M3_Av_Luminaria_Norte_02":
            xo = interp_x_at_y(axes["cn_south"], 12.5)
            if xo is not None:
                o.location = Vector((xo + 6.0, 12.5, 0.02))
                moved_poles.append((o.name, round(o.location.x, 2), round(o.location.y, 2)))
        elif o.name == "Realismo_PosteY_M3_Av_Luminaria_Norte_04":
            o.location = Vector((169.0, 77.5, 0.02))
            moved_poles.append((o.name, 169.0, 77.5))
        elif o.name == "Realismo_PosteY_M3_Av_Luminaria_Norte_14":
            xo = interp_x_at_y(axes["link_674_80"], 430.0)
            if xo is not None:
                o.location = Vector((xo - 5.2, 430.0, 0.02))
                moved_poles.append((o.name, round(o.location.x, 2), 430.0))

    # 4. Reubicar M3_Cerca_Blanca_* (59 objetos) a -5.2 m (Oeste) del eje real SEG-05 Oeste / 674809080
    west_chain = axes["seg05_w"] + axes["pap_w_raw"]
    # Sort S->N for clean interpolation
    west_chain_s = sorted(
        [(x, y) for x, y in (axes["seg05_w"] + list(reversed(axes["link_674_80"]))) if 250.0 <= y <= 445.0],
        key=lambda p: p[1],
    )
    moved_fence = 0
    for o in bpy.data.objects:
        if not o.name.startswith("M3_Cerca_Blanca") or o.type != "MESH":
            continue
        mw = o.matrix_world
        # Detectar si está en espacio mundo directo (mallas M3 con loc=(285.7,362.6)) -> desplazar cada vértice a x_target
        changed = False
        for v in o.data.vertices:
            wp = mw @ v.co
            xt = interp_x_at_y(west_chain_s, wp.y)
            if xt is not None:
                x_safe = xt - 5.10  # 1.7 m fuera del borde oeste de la calzada (hw=3.4)
                if wp.x > x_safe:
                    wp_new = Vector((x_safe, wp.y, wp.z))
                    v.co = mw.inverted() @ wp_new
                    changed = True
        if changed:
            o.data.update()
            moved_fence += 1

    # 5. Reubicar INTB_Sign_* fuera del borde más cercano de cualquier calzada del Bloque 1
    road_bvh = _build_union_bvh(built_roads)
    moved_signs = []
    for o in bpy.data.objects:
        if not o.name.startswith("INTB_Sign_"):
            continue
        p = o.matrix_world.translation
        hit, _, _, _ = road_bvh.ray_cast(Vector((p.x, p.y, 10.0)), Vector((0, 0, -1)), 20.0)
        if hit is not None:
            # Empujar lateralmente hacia afuera del eje más cercano
            best = min(
                [(dist_pt_polyline(p.x, p.y, pl), pl) for pl in (axes["seg05_w"], axes["seg05_e"], axes["rso"], axes["link_412_82"], axes["se_nw"], axes["pap_w_raw"])],
                key=lambda z: z[0][0],
            )
            (_, qx, qy, tx, ty), _ = best
            nx, ny = -ty, tx
            sgn = 1.0 if ((p.x - qx) * nx + (p.y - qy) * ny) >= 0 else -1.0
            o.location = Vector((qx + sgn * nx * 6.0, qy + sgn * ny * 6.0, max(0.05, p.z)))
            moved_signs.append(o.name)

    # 6. Barrido BVH final: retirar vegetación/árboles incrustados sobre el nuevo asfalto Bloque 1 (excluye INTB_Aero_Tree_*)
    removed_bvh_veg = []
    for o in list(bpy.data.objects):
        if o.hide_render:
            continue
        nm = o.name.lower()
        if "aero_tree" in nm or "grama3d" in nm or "depveg" in nm or "estetec" in nm or "silvestre" in nm:
            continue
        if not any(k in nm for k in ("arbol", "tree", "palma", "palm", "livistona", "roystonea", "bismarckia", "shade_", "shrub", "arbusto", "grama_mata")):
            continue
        p = o.matrix_world.translation
        hit, _, _, _ = road_bvh.ray_cast(Vector((p.x, p.y, 10.0)), Vector((0, 0, -1)), 20.0)
        if hit is not None:
            removed_bvh_veg.append(o.name)
            bpy.data.objects.remove(o, do_unlink=True)

    # 7. Deprimir vértices de terreno/grama invasores justo debajo del nuevo asfalto (Z = -0.18 m, idempotente)
    depressed_terrain = {}
    for tnm in ("M3_Grama_Silvestre_Sur", "Terreno_Modulos_Tecnicos_Este_PH", "M3_Grama_Silvestre_Este"):
        to = bpy.data.objects.get(tnm)
        if to is None or to.type != "MESH":
            continue
        mw = to.matrix_world
        mwi = mw.inverted()
        n_dep = 0
        for v in to.data.vertices:
            wp = mw @ v.co
            if wp.z > -0.05:
                hit, _, _, _ = road_bvh.ray_cast(Vector((wp.x, wp.y, 10.0)), Vector((0, 0, -1)), 20.0)
                if hit is not None:
                    v.co = mwi @ Vector((wp.x, wp.y, -0.18))
                    n_dep += 1
        if n_dep > 0:
            to.data.update()
        depressed_terrain[tnm] = n_dep

    # Retirar puntos de scatter 3D de grama únicamente encima de las nuevas calzadas
    depressed_pts = {}
    for pnm in ("Realismo_Grama3D_Puntos_Hero", "Realismo_Grama3D_Puntos_Pradera", "DepVeg_BrotesVerdes_Pts", "DepVeg_PastoSeco_Pts", "Veg_EsteTec_Carpet", "Veg_EsteTec_Shrubs", "Veg_EsteTec_Grama"):
        po = bpy.data.objects.get(pnm)
        if po is None or po.type != "MESH":
            continue
        mw = po.matrix_world
        mwi = mw.inverted()
        n_dep = 0
        for v in po.data.vertices:
            wp = mw @ v.co
            if wp.z > -0.10:
                hit, _, _, _ = road_bvh.ray_cast(Vector((wp.x, wp.y, 10.0)), Vector((0, 0, -1)), 20.0)
                if hit is not None:
                    v.co = mwi @ Vector((wp.x, wp.y, -0.25))
                    n_dep += 1
        if n_dep > 0:
            po.data.update()
        depressed_pts[pnm] = n_dep

    return {
        "moved_poles_count": len(moved_poles),
        "moved_poles_sample": moved_poles[:10],
        "moved_fence_meshes": moved_fence,
        "moved_signs": moved_signs,
        "removed_bvh_veg": removed_bvh_veg,
        "depressed_terrain_verts": depressed_terrain,
        "depressed_scatter_pts": depressed_pts,
    }


def _build_union_bvh(objs: Sequence[bpy.types.Object]) -> BVHTree:
    all_v: list[Vector] = []
    all_p: list[list[int]] = []
    off = 0
    for o in objs:
        if o is None or o.type != "MESH":
            continue
        mw = o.matrix_world
        for v in o.data.vertices:
            all_v.append(mw @ v.co)
        for f in o.data.polygons:
            if len(f.vertices) >= 3:
                all_p.append([vi + off for vi in f.vertices])
        off += len(o.data.vertices)
    return BVHTree.FromPolygons(all_v, all_p)


# ---------------------------------------------------------------------------
# Métricas de autovalidación Bloque 1
# ---------------------------------------------------------------------------
def _compute_metrics(axes: dict[str, list[tuple[float, float]]], ways: dict[int, list[tuple[float, float]]], snap_before: dict[str, list[float]]) -> dict[str, Any]:
    def sample_err(src_pts: Sequence[tuple[float, float]], target_pts: Sequence[tuple[float, float]], step: int = 1) -> tuple[float, float]:
        errs = [dist_pt_polyline(p[0], p[1], target_pts)[0] for p in src_pts[::step]]
        return (round(sum(errs) / len(errs), 3), round(max(errs), 3)) if errs else (0.0, 0.0)

    seg_errs = {
        "SEG-02_SE_Troncal_NW_965211705": sample_err(axes["se_nw"], ways[965211705]),
        "SEG-02_SE_Troncal_SE_965211706": sample_err(axes["se_se"], ways[965211706]),
        "SEG-04_Ramal_Oeste_Retorno_412117879": sample_err(axes["wret"], ways[412117879]),
        "SEG-04_Ramal_SO_412117884": sample_err(axes["rso"], ways[412117884]),
        "SEG-04_Ramal_NW_Sur_118845963": sample_err(axes["rnw_s"], ways[118845963]),
        "SEG-04_Ramal_NW_Norte_118845987": sample_err(axes["rnw_n"], ways[118845987]),
        "SEG-05_Oeste_124804654": sample_err(axes["seg05_w"], ways[124804654]),
        "SEG-05_Este_412117873_412115266": sample_err(axes["seg05_e"], ways[412117873] + ways[412115266][1:]),
        "SEG-06B_Paparoni_Oeste_129833498": sample_err(axes["pap_w_build"], ways[129833498]),
        "SEG-06C_Paparoni_Este_129833474": sample_err(axes["pap_e_build"], ways[129833474]),
    }

    snap_after = _snapshot_immutables()
    immutable_deltas = {}
    for nm, vals0 in snap_before.items():
        vals1 = snap_after.get(nm, vals0)
        immutable_deltas[nm] = round(max(abs(a - b) for a, b in zip(vals0, vals1)), 5)

    dup_001 = [o.name for o in bpy.data.objects if o.name.startswith(("B1_", "M3_Av_Aeropuerto_")) and ".00" in o.name]
    return {
        "osm_error_mean_max_m": seg_errs,
        "immutable_max_delta_m": immutable_deltas,
        "duplicate_001_objects": dup_001,
        "total_scene_objects": len(bpy.data.objects),
        "total_scene_meshes": len(bpy.data.meshes),
    }


def _parse_args() -> tuple[str, str | None, str | None]:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out_path = None
    rep_path = None
    osm_path = None
    i = 0
    while i < len(argv):
        if argv[i] == "--output" and i + 1 < len(argv):
            out_path = argv[i + 1]; i += 2
        elif argv[i] == "--report-json" and i + 1 < len(argv):
            rep_path = argv[i + 1]; i += 2
        elif argv[i] == "--osm-json" and i + 1 < len(argv):
            osm_path = argv[i + 1]; i += 2
        else:
            i += 1
    if not out_path:
        raise SystemExit("Uso requerido: -- --output <out.blend> [--report-json <path.json>] [--osm-json <path.json>]")
    return out_path, rep_path, osm_path


def main() -> None:
    out_path, rep_path, osm_path = _parse_args()
    in_file = bpy.data.filepath
    if in_file and Path(out_path).resolve() == Path(in_file).resolve():
        raise RuntimeError(f"PROHIBIDO sobrescribir el archivo de entrada: {in_file}")

    print(f"[B1] Inicio reconstrucción Bloque 1: in={in_file} -> out={out_path}", flush=True)
    snap_before = _snapshot_immutables()
    removed_prev = _cleanup_previous_b1_objects()
    ways = load_osm_enu(osm_path)

    p0_rep = _p0_saneamiento()
    axes, built_roads, p1_info = _build_b1_roads(ways)
    reloc_rep = _relocate_collided_objects(axes, built_roads)
    metrics = _compute_metrics(axes, ways, snap_before)

    report = {
        "worker_id": "VIAL_W1",
        "bloque": 1,
        "input_blend": in_file,
        "output_blend": out_path,
        "origin_wgs84": {"lat": ORIGIN_LAT, "lon": ORIGIN_LON, "z0_msl_m": 5.0},
        "cleaned_previous_b1_objs": removed_prev,
        "p0_saneamiento": p0_rep,
        "p1_reconstruccion": p1_info,
        "reubicacion_y_colisiones": reloc_rep,
        "metricas": metrics,
    }

    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=out_path, compress=True)
    print(f"[B1] Guardado comprimido OK: {out_path} ({Path(out_path).stat().st_size} bytes)", flush=True)

    if rep_path:
        Path(rep_path).parent.mkdir(parents=True, exist_ok=True)
        Path(rep_path).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[B1] Reporte JSON guardado: {rep_path}", flush=True)

    print("[B1_SUMMARY]", json.dumps({
        "removed_fahd": len(p0_rep["removed_fahd_se_docks"]),
        "removed_veg": len(p0_rep["removed_explicit_veg"]) + len(reloc_rep["removed_bvh_veg"]),
        "losa_fix": p0_rep["estacionamiento_losa_fix"],
        "dup_001": len(metrics["duplicate_001_objects"]),
        "max_imm_delta": max(metrics["immutable_max_delta_m"].values()) if metrics["immutable_max_delta_m"] else 0.0,
        "max_osm_mean_err": max(v[0] for v in metrics["osm_error_mean_max_m"].values()),
        "max_osm_pt_err": max(v[1] for v in metrics["osm_error_mean_max_m"].values()),
    }), flush=True)


if __name__ == "__main__":
    main()
