"""
Script oficial de generación y exportación de la Lámina Arquitectónica Oficial IUAC:
ÁREA DEPORTIVA Y RECREATIVA DEL NÚCLEO ORIENTE (ANZOÁTEGUI)
Aeropuerto Internacional G/D José Antonio Anzoátegui

Incluye:
- Cancha reglamentaria FIBA de usos múltiples (básquetbol, futsal, voleibol)
- 3 Módulos de graderías de 4 niveles
- Representación arquitectónica técnica normalizada de techado y cubiertas:
  * Proyección perimetral de aleros con línea discontinua (dashed)
  * Apoyos y columnas estructurales tubulares (HSS)
  * Ejes de cumbrera y flechas de pendientes de aguas pluviales
  * Detalle constructivo en corte transversal con cercha metálica y cubierta termoacústica
- Cotas rigurosas en negro puro sin textos superfluos
- Exportación a PDF de alta resolución y vista previa PNG
"""

from pathlib import Path
import math
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.collections import LineCollection
import matplotlib.image as mpimg
import matplotlib.patheffects as path_effects

# Rutas del proyecto
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent.parent
DELIVERABLES_DIR = PROJECT_DIR / "01_Entregables y Finales"
RESOURCES_DIR = PROJECT_DIR / "03_Recursos y Scripts" / "Recursos"
LOGO_PATH = RESOURCES_DIR / "logo_iuac.png"

PDF_FINAL = DELIVERABLES_DIR / "Planos_IUAC_Area_Deportiva.pdf"
PREVIEW_PNG = RESOURCES_DIR / "preview_area_deportiva.png"

def render_sports_sheet():
    # Lienzo apaisado oficial de alta resolución técnica (proporción Tabloid / A3 expandido)
    fig = plt.figure(figsize=(25, 15.5), dpi=300)

    # -------------------------------------------------------------
    # 0. RECUADRO PERIMETRAL Y MARCO INSTITUCIONAL
    # -------------------------------------------------------------
    ax_sheet = fig.add_axes([0, 0, 1, 1])
    ax_sheet.set_xlim(0, 2500)
    ax_sheet.set_ylim(1550, 0)  # Invertir para trabajar en coordenadas tipo página si es necesario, o mantener estándar
    # Mantener sistema cartesiano estándar para compatibilidad con código previo
    ax_sheet.set_ylim(0, 1550)
    ax_sheet.axis('off')

    # Fondo blanco puro
    ax_sheet.add_patch(patches.Rectangle((0, 0), 2500, 1550, facecolor='#FFFFFF', edgecolor='none'))

    # Doble marco técnico perimetral en azul marino institucional
    ax_sheet.add_patch(patches.Rectangle((25, 25), 2450, 1500, facecolor='none', edgecolor='#0B2847', linewidth=2.8))
    ax_sheet.add_patch(patches.Rectangle((33, 33), 2434, 1484, facecolor='none', edgecolor='#0B2847', linewidth=1.0))

    # -------------------------------------------------------------
    # 1. ENCABEZADO INSTITUCIONAL SUPERIOR (ESTÁNDAR PLANTA BAJA)
    # -------------------------------------------------------------
    logo_file = RESOURCES_DIR / "logo_iuac_tight.png" if (RESOURCES_DIR / "logo_iuac_tight.png").exists() else LOGO_PATH
    if logo_file.exists():
        logo_img = mpimg.imread(str(logo_file))
        ax_logo = fig.add_axes([48 / 2500, 1365 / 1550, 198 / 2500, 130 / 1550])
        ax_logo.imshow(logo_img)
        ax_logo.axis('off')

    div_x = 266
    ax_sheet.plot([div_x, div_x], [1365, 1495], color='#0B2847', linewidth=2.2)

    text_x = div_x + 24
    ax_sheet.text(text_x, 1478, "ÁREAS SOLICITADAS DEL",
                  fontsize=20.5, fontweight='bold', color='#0B2847', va='baseline')
    ax_sheet.text(text_x, 1432, "NÚCLEO ORIENTE (ANZOÁTEGUI)",
                  fontsize=26, fontweight='heavy', color='#D8232A', va='baseline')
    ax_sheet.text(text_x, 1394, "“Aeropuerto Internacional G/D José Antonio Anzoátegui”",
                  fontsize=17.5, fontstyle='italic', color='#2C3E50', va='baseline')
    ax_sheet.text(text_x, 1365, "ÁREA DEPORTIVA Y RECREATIVA",
                  fontsize=14.0, fontweight='bold', color='#444444', va='baseline')

    # -------------------------------------------------------------
    # 2. COLUMNA LATERAL IZQUIERDA: LEYENDA Y ESPECIFICACIONES
    # -------------------------------------------------------------
    ax_sheet.text(265, 1320, "LEYENDA DE ZONAS",
                  fontsize=19.5, fontweight='bold', color='#0B2847', ha='center', va='baseline')
    ax_sheet.plot([45, 485], [1302, 1302], color='#0B2847', linewidth=2.2)

    zones = [
        ("1", "Cancha de Usos Múltiples (Techada)", "30.80m x 17.80m (Losa)", "548.24 m²"),
        ("2", "Gradas Norte 1", "13.70m x 7.00m", "95.90 m²"),
        ("3", "Gradas Norte 2", "13.70m x 7.00m", "95.90 m²"),
        ("4", "Gradas Oeste", "15.00m x 7.00m", "105.00 m²"),
        ("5", "Caney Social y Recreativo (Techado)", "10.00m x 8.00m", "80.00 m²"),
        ("6", "Plaza Central y Accesos", "Pasillos y conexiones", "260.00 m²"),
        ("7", "Áreas Verdes, Paisajismo y Senderos", "Jardines, palmas y adoquines", "2.014,96 m²"),
    ]

    curr_y = 1255
    y_step = 50.0
    for num, name, dims, sup in zones:
        circ = patches.Circle((75, curr_y), 15.5, facecolor='#FFFFFF', edgecolor='#0B2847', linewidth=1.5)
        ax_sheet.add_patch(circ)
        ax_sheet.text(75, curr_y - 1, num, fontsize=12.0, fontweight='bold', color='#0B2847', ha='center', va='center')
        
        ax_sheet.text(104, curr_y + 5.0, name, fontsize=12.5, fontweight='bold', color='#0B2847', va='baseline')
        ax_sheet.text(104, curr_y - 10.5, f"{dims}  •  {sup}", fontsize=10.5, color='#444444', va='baseline')
        
        curr_y -= y_step

    # Resumen de Superficies al pie de la columna
    box_y = curr_y - 14
    ax_sheet.text(265, box_y - 16, "RESUMEN DE SUPERFICIES", fontsize=14.5, fontweight='heavy', color='#0B2847', ha='center')
    ax_sheet.plot([45, 485], [box_y - 28, box_y - 28], color='#0B2847', linewidth=1.1)
    
    # Cancha Deportiva
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 54), 14, 14, facecolor='#E3EDF7', edgecolor='#0B2847', linewidth=1.1))
    ax_sheet.text(78, box_y - 47, "Cancha Deportiva (Losa):", fontsize=11.2, color='#333333', va='center')
    ax_sheet.text(475, box_y - 47, "548.24 m²", fontsize=11.8, fontweight='bold', color='#111111', ha='right', va='center')

    # Gradas
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 78), 14, 14, facecolor='#E2E5E9', edgecolor='#333333', linewidth=1.1))
    ax_sheet.text(78, box_y - 71, "Gradas (3 Módulos):", fontsize=11.2, color='#333333', va='center')
    ax_sheet.text(475, box_y - 71, "296.80 m²", fontsize=11.8, fontweight='bold', color='#111111', ha='right', va='center')

    # Caney Social y Recreativo
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 102), 14, 14, facecolor='#EDF2F7', edgecolor='#0B2847', linewidth=1.1))
    ax_sheet.text(78, box_y - 95, "Caney Recreativo:", fontsize=11.2, color='#333333', va='center')
    ax_sheet.text(475, box_y - 95, "80.00 m²", fontsize=11.8, fontweight='bold', color='#111111', ha='right', va='center')

    # Circulación y Plazas
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 126), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.1))
    ax_sheet.text(78, box_y - 119, "Plazas y Circulaciones:", fontsize=11.2, color='#333333', va='center')
    ax_sheet.text(475, box_y - 119, "260.00 m²", fontsize=11.8, fontweight='bold', color='#111111', ha='right', va='center')

    # Áreas Verdes y Senderos
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 150), 14, 14, facecolor='#E8F5E9', edgecolor='#2E7D32', linewidth=1.0))
    ax_sheet.text(78, box_y - 143, "Áreas Verdes y Senderos:", fontsize=11.2, color='#333333', va='center')
    ax_sheet.text(475, box_y - 143, "2.014,96 m²", fontsize=11.8, fontweight='bold', color='#111111', ha='right', va='center')

    # Área Techada Bajo Cubierta
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 174), 14, 14, facecolor='#0B2847', edgecolor='#0B2847', linewidth=1.1))
    ax_sheet.text(78, box_y - 167, "Bajo Cubierta (Techada):", fontsize=11.2, fontweight='bold', color='#0B2847', va='center')
    ax_sheet.text(475, box_y - 167, "1.103,88 m²", fontsize=11.8, fontweight='bold', color='#0B2847', ha='right', va='center')

    ax_sheet.plot([45, 485], [box_y - 188, box_y - 188], color='#0B2847', linewidth=1.2)
    ax_sheet.text(55, box_y - 208, "ÁREA TOTAL DEL COMPLEJO:", fontsize=12.2, fontweight='heavy', color='#0B2847', va='center')
    ax_sheet.text(475, box_y - 208, "3.200,00 m²", fontsize=13.5, fontweight='heavy', color='#0B2847', ha='right', va='center')

    # Separador sutil bajo el Total
    ax_sheet.plot([45, 485], [box_y - 224, box_y - 224], color='#0B2847', linewidth=0.8)

    # Datos técnicos del levantamiento (sin recuadro, con mayor espacio y tipografía más grande)
    spec_title_y = box_y - 264
    ax_sheet.text(265, spec_title_y, "DATOS TÉCNICOS DEL LEVANTAMIENTO",
                  fontsize=14.5, fontweight='heavy', color='#0B2847', ha='center')
    ax_sheet.plot([45, 485], [spec_title_y - 12, spec_title_y - 12], color='#0B2847', linewidth=1.1)
    
    specs = [
        ("Dimensiones Parcela:", "80.00 m x 40.00 m"),
        ("Área Bruta Terreno:", "3.200,00 m² (Rect.)"),
        ("Valla Perimetral:", "240.00 m (H = 2.50 m)"),
        ("Cancha Reglamentaria:", "28.00 m x 15.00 m (FIBA)"),
        ("Malla Atrapabalones:", "97.20 m (H = 4.00 m)"),
        ("Puertas de Control:", "3 Uds. Batientes (P1-P3)"),
        ("Gradas (3 Módulos):", "4 Niveles (~280 As.)"),
        ("Caney Social:", "10.00 m x 8.00 m (80 m²)"),
        ("Estructura Cubiertas:", "Pórticos Metálicos HSS"),
        ("Cubierta Caney:", "4 Aguas (Pendiente 20%)"),
    ]
    s_y = spec_title_y - 36
    for label, val in specs:
        ax_sheet.text(55, s_y, label, fontsize=11.2, fontweight='bold', color='#334155', va='center')
        ax_sheet.text(475, s_y, val, fontsize=11.2, color='#1E293B', ha='right', va='center')
        s_y -= 25.5

    # -------------------------------------------------------------
    # 2.1 ESCALA TÉCNICA Y GRÁFICA (ESTÁNDAR COMEDOR, ESCALA 1:200)
    # -------------------------------------------------------------
    ax_sheet.text(50, 95, "ESCALA: 1:200  |  ACOTADO EN METROS", fontsize=11.5, color='#444444', fontweight='semibold')
    
    # Barra de escala gráfica técnica (0, 2m, 4m, 6m, 10m a escala 1:200)
    sb_x = 50
    sb_y = 66
    sb_w = 40  # tramo base = 40pt (representa 2.0m a 1:200)
    # Tramos alternos azul marino y blanco
    ax_sheet.add_patch(patches.Rectangle((sb_x, sb_y), sb_w, 8, facecolor='#0B2847', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.add_patch(patches.Rectangle((sb_x + sb_w, sb_y), sb_w, 8, facecolor='#FFFFFF', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.add_patch(patches.Rectangle((sb_x + 2*sb_w, sb_y), sb_w, 8, facecolor='#0B2847', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.add_patch(patches.Rectangle((sb_x + 3*sb_w, sb_y), 2*sb_w, 8, facecolor='#FFFFFF', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.text(sb_x, sb_y - 12, "0", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + sb_w, sb_y - 12, "2m", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + 2*sb_w, sb_y - 12, "4m", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + 3*sb_w, sb_y - 12, "6m", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + 5*sb_w, sb_y - 12, "10m", fontsize=8.5, ha='center', va='top', color='#555555')

    # -------------------------------------------------------------
    # 3. PLANO ARQUITECTÓNICO PRINCIPAL (SISTEMA DE COORDENADAS)
    # -------------------------------------------------------------
    ax_plan = fig.add_axes([0.222, 0.035, 0.763, 0.835])
    ax_plan.set_aspect('equal')

    # Límites del lienzo técnico
    ax_plan.set_xlim(-11.0, 89.0)
    ax_plan.set_ylim(-8.5, 47.5)
    ax_plan.axis('off')

    # Colores técnicos
    c_court_slab = '#F1F5F9'
    c_court_paint = '#E2E8F0'
    c_court_lines = '#000000'
    c_key_fill = '#CBD5E1'
    c_bleacher_bg = '#E2E8F0'
    c_bleacher_stroke = '#000000'
    c_fence = '#000000'
    c_grass_base = '#F4FAF2'  # Base de césped pastel muy suave

    # Fondo general del terreno con césped arquitectónico sutil
    ax_plan.add_patch(patches.Rectangle((0, 0), 80, 40, facecolor=c_grass_base, edgecolor='none', zorder=0))

    # Cerca perimetral / límite de parcela
    ax_plan.add_patch(patches.Rectangle((0, 0), 80, 40, facecolor='none', edgecolor=c_fence, linewidth=1.8, linestyle='--', zorder=2))

    # Mojones esquineros
    corner_pts = [(0, 0), (80, 0), (80, 40), (0, 40)]
    for cx, cy in corner_pts:
        ax_plan.plot(cx, cy, marker='s', markersize=5, color='#000000', zorder=6)

    # Rótulo de linderos
    ax_plan.text(40.0, 40.8, "LINDERO NORTE — LÍMITE CON EL AEROPUERTO",
                 fontsize=7.8, fontweight='bold', color='#000000', ha='center', va='bottom', zorder=7)
    ax_plan.text(40.0, -0.8, "LINDERO SUR",
                 fontsize=7.8, fontweight='bold', color='#000000', ha='center', va='top', zorder=7)
    ax_plan.text(80.8, 20.0, "LINDERO ESTE\nÁREA DE EXPANSIÓN",
                 fontsize=7.8, fontweight='bold', color='#000000', ha='left', va='center', rotation=-90, zorder=7)
    ax_plan.text(-0.8, 23.0, "LINDERO OESTE\nACCESO DESDE EL CAMPUS",
                 fontsize=7.8, fontweight='bold', color='#000000', ha='right', va='center', rotation=90, zorder=7)

    # -------------------------------------------------------------
    # -------------------------------------------------------------
    # ZONAS DE JARDÍN Y CÉSPED CON TEXTURA PUNTILLISTA CAD
    # -------------------------------------------------------------
    green_patches = [
        # Jardín Oeste & Noroeste
        patches.Polygon([(0.5, 25.5), (5.8, 25.5), (5.8, 39.5), (0.5, 39.5)], facecolor='#E3F2DF', edgecolor='#A5D6A7', linewidth=0.8, zorder=1),
        # Jardín Suroeste
        patches.Polygon([(0.5, 0.5), (7.5, 0.5), (7.5, 11.5), (0.5, 11.5)], facecolor='#E3F2DF', edgecolor='#A5D6A7', linewidth=0.8, zorder=1),
        # Jardín Norte
        patches.Polygon([(6.0, 34.5), (24.0, 34.5), (24.0, 39.5), (6.0, 39.5)], facecolor='#E3F2DF', edgecolor='#A5D6A7', linewidth=0.8, zorder=1),
        # Bolsillo verde Caney - Cancha
        patches.Polygon([(17.0, 24.5), (22.5, 24.5), (22.5, 33.5), (17.0, 33.5)], facecolor='#E3F2DF', edgecolor='#A5D6A7', linewidth=0.8, zorder=1),
        # Retiro Sur Verde
        patches.Polygon([(8.0, 0.5), (53.5, 0.5), (53.5, 5.5), (8.0, 5.5)], facecolor='#E3F2DF', edgecolor='#A5D6A7', linewidth=0.8, zorder=1),
        # Gran Parque Paisajístico Recreativo Este
        patches.Polygon([(54.5, 0.5), (79.5, 0.5), (79.5, 16.5), (54.5, 16.5)], facecolor='#E3F2DF', edgecolor='#81C784', linewidth=0.9, zorder=1),
    ]
    for gp in green_patches:
        ax_plan.add_patch(gp)

    # Textura puntillista suave en el Gran Parque Este (estilo CAD sand / stippling)
    np.random.seed(42)
    stipple_x = np.random.uniform(55.2, 79.0, 350)
    stipple_y = np.random.uniform(1.0, 16.0, 350)
    ax_plan.scatter(stipple_x, stipple_y, s=0.35, color='#4A7C59', alpha=0.45, zorder=1.5)

    # Pavimento de Plaza Central y pasillos peatonales
    ax_plan.add_patch(patches.Rectangle((15.00, 5.80), 8.10, 18.50, facecolor='#FAFAFA', edgecolor='#CBD5E1', linewidth=0.8, zorder=1))
    ax_plan.add_patch(patches.Polygon([(0, 12.0), (8.0, 12.0), (8.0, 16.0), (0, 16.0)], facecolor='#FAFAFA', edgecolor='#CBD5E1', linewidth=0.8, zorder=1))
    ax_plan.add_patch(patches.Rectangle((15.00, 24.30), 8.10, 1.70, facecolor='#FAFAFA', edgecolor='#CBD5E1', linewidth=0.8, zorder=1))

    # -------------------------------------------------------------
    # CAMINOS CON ADOQUINES EN ESPIGA (HERRINGBONE PAVEMENT CAD)
    # -------------------------------------------------------------
    def draw_herringbone_pathway(ax, left_e, right_e, brick_l=0.42, brick_w=0.21, angle_deg=45, cap_ends=False):
        path_polygon_pts = left_e + right_e[::-1]
        poly_patch = patches.Polygon(path_polygon_pts, facecolor='#FFFFFF', edgecolor='none', linewidth=0, zorder=2)
        ax.add_patch(poly_patch)

        xs = [p[0] for p in path_polygon_pts]
        ys = [p[1] for p in path_polygon_pts]
        xmin, xmax = min(xs) - 0.8, max(xs) + 0.8
        ymin, ymax = min(ys) - 0.8, max(ys) + 0.8

        cx, cy = (xmin + xmax) / 2, (ymin + ymax) / 2
        diag = math.hypot(xmax - xmin, ymax - ymin) + 1.5

        w, l = brick_w, brick_l
        rad = math.radians(angle_deg)
        cos_a, sin_a = math.cos(rad), math.sin(rad)

        lines = []
        for u in np.arange(-diag/2, diag/2, l):
            for v in np.arange(-diag/2, diag/2, l):
                pts_segs = [
                    ((u, v), (u + l, v)),
                    ((u, v + w), (u + w, v + w)),
                    ((u + w, v + w), (u + w, v + l)),
                    ((u + l, v), (u + l, v + l)),
                    ((u, v), (u, v + w)),
                ]
                for (p1, p2) in pts_segs:
                    x1 = cx + (p1[0] * cos_a - p1[1] * sin_a)
                    y1 = cy + (p1[0] * sin_a + p1[1] * cos_a)
                    x2 = cx + (p2[0] * cos_a - p2[1] * sin_a)
                    y2 = cy + (p2[0] * sin_a + p2[1] * cos_a)
                    lines.append([(x1, y1), (x2, y2)])

        lc = LineCollection(lines, colors='#3A3A3A', linewidths=0.55, zorder=2.4)
        lc.set_clip_path(poly_patch)
        ax.add_collection(lc)

        # Bordillos laterales continuos y limpios (sin cerrar vanos ni crear nudos)
        ax.plot([p[0] for p in left_e], [p[1] for p in left_e], color='#000000', linewidth=1.3, zorder=2.8)
        ax.plot([p[0] for p in right_e], [p[1] for p in right_e], color='#000000', linewidth=1.3, zorder=2.8)

        if cap_ends:
            ax.plot([left_e[0][0], right_e[0][0]], [left_e[0][1], right_e[0][1]], color='#000000', linewidth=1.3, zorder=2.8)
            ax.plot([left_e[-1][0], right_e[-1][0]], [left_e[-1][1], right_e[-1][1]], color='#000000', linewidth=1.3, zorder=2.8)

    def build_path_corridor(center_pts, half_w=1.0):
        left_e, right_e = [], []
        for i in range(len(center_pts)):
            x, y = center_pts[i]
            if i == 0:
                dx = center_pts[1][0] - x
                dy = center_pts[1][1] - y
            elif i == len(center_pts) - 1:
                dx = x - center_pts[i-1][0]
                dy = y - center_pts[i-1][1]
            else:
                dx = center_pts[i+1][0] - center_pts[i-1][0]
                dy = center_pts[i+1][1] - center_pts[i-1][1]
            L = math.hypot(dx, dy)
            if L == 0: L = 1.0
            nx, ny = -dy / L, dx / L
            left_e.append((x + nx * half_w, y + ny * half_w))
            right_e.append((x - nx * half_w, y - ny * half_w))
        return left_e, right_e

    def catmull_rom_chain(waypoints, samples_per_seg=8):
        pts = np.array(waypoints)
        result = []
        for i in range(1, len(pts) - 2):
            p0, p1, p2, p3 = pts[i-1], pts[i], pts[i+1], pts[i+2]
            for t in np.linspace(0, 1, samples_per_seg, endpoint=(i == len(pts)-3)):
                pos = 0.5 * ((2*p1) + (-p0 + p2)*t + (2*p0 - 5*p1 + 4*p2 - p3)*(t**2) + (-p0 + 3*p1 - 3*p2 + p3)*(t**3))
                result.append((float(pos[0]), float(pos[1])))
        return result

    # 1. Camino en espiga desde Acceso Principal hacia el Caney (despejado y con entronques limpios)
    waypoints_caney = [
        (0.0, 14.0),
        (1.0, 14.0),
        (2.5, 14.8),
        (4.5, 17.5),
        (6.8, 21.0),
        (9.0, 23.8),
        (10.5, 25.0),
        (11.5, 25.5),
        (11.5, 26.0)
    ]
    smooth_caney = catmull_rom_chain(waypoints_caney, 8)
    left_caney, right_caney = build_path_corridor(smooth_caney, half_w=0.70)
    left_caney[0] = [0.0, 14.70]
    right_caney[0] = [0.0, 13.30]
    left_caney[-1] = [10.80, 26.00]
    right_caney[-1] = [12.20, 26.00]
    draw_herringbone_pathway(ax_plan, left_caney, right_caney, brick_l=0.42, brick_w=0.21, angle_deg=45, cap_ends=False)

    # 2. Camino conector Caney Este hacia Graderías Norte y Cancha
    waypoints_conn = [
        (16.5, 30.0),
        (17.5, 30.0),
        (19.0, 29.2),
        (20.5, 28.0),
        (21.8, 26.8),
        (22.8, 26.0)
    ]
    smooth_conn = catmull_rom_chain(waypoints_conn, 8)
    left_conn, right_conn = build_path_corridor(smooth_conn, half_w=0.65)
    left_conn[0] = [16.50, 30.65]
    right_conn[0] = [16.50, 29.35]
    draw_herringbone_pathway(ax_plan, left_conn, right_conn, brick_l=0.40, brick_w=0.20, angle_deg=35, cap_ends=False)

    # 3. Camino y Rotonda Paisajística en el Gran Parque Este
    path_east_center = [
        (53.90, 9.20), (55.5, 9.35), (57.5, 9.8), (60.5, 10.2), (63.5, 9.8),
        (66.5, 9.2), (69.5, 9.0), (72.5, 9.5), (75.2, 10.5)
    ]
    left_east, right_east = build_path_corridor(path_east_center, half_w=0.90)
    left_east[0] = (53.90, 10.10)
    right_east[0] = (53.90, 8.30)
    draw_herringbone_pathway(ax_plan, left_east, right_east, brick_l=0.45, brick_w=0.225, angle_deg=45, cap_ends=False)
    ax_plan.plot([left_east[-1][0], right_east[-1][0]], [left_east[-1][1], right_east[-1][1]], color='#000000', linewidth=1.3, zorder=2.8)

    # Rotonda circular de adoquines con alcorque central en el Parque Este (idéntica a la imagen)
    rotonda_xc, rotonda_yc = 68.0, 9.0
    rotonda_r_ext = 4.20
    rotonda_r_int = 2.40

    # Anillo exterior de adoquines concéntrico
    ax_plan.add_patch(patches.Circle((rotonda_xc, rotonda_yc), rotonda_r_ext, facecolor='#FAFAFA', edgecolor='#000000', linewidth=1.3, zorder=2))
    ax_plan.add_patch(patches.Circle((rotonda_xc, rotonda_yc), rotonda_r_int, facecolor='#E3F2DF', edgecolor='#000000', linewidth=1.1, zorder=2))
    # Juntas radiales de adoquines en la rotonda
    for deg in np.linspace(0, 360, 32, endpoint=False):
        rad = math.radians(deg)
        ax_plan.plot([rotonda_xc + rotonda_r_int * math.cos(rad), rotonda_xc + rotonda_r_ext * math.cos(rad)],
                     [rotonda_yc + rotonda_r_int * math.sin(rad), rotonda_yc + rotonda_r_ext * math.sin(rad)],
                     color='#444444', linewidth=0.55, zorder=2.3)
    # Círculo medio de traba
    ax_plan.add_patch(patches.Circle((rotonda_xc, rotonda_yc), (rotonda_r_ext + rotonda_r_int)/2, fill=False, edgecolor='#444444', linewidth=0.55, linestyle='--', zorder=2.3))

    # Bancos semicirculares de descanso alrededor de la rotonda (como en el detalle de la imagen)
    for ang_b in [135, 225]:
        rad_b = math.radians(ang_b)
        bx = rotonda_xc + (rotonda_r_ext + 0.6) * math.cos(rad_b)
        by = rotonda_yc + (rotonda_r_ext + 0.6) * math.sin(rad_b)
        ax_plan.add_patch(patches.Rectangle((bx - 0.75, by - 0.25), 1.5, 0.50, facecolor='#D7CCC8', edgecolor='#3E2723', linewidth=0.9, zorder=5))
        ax_plan.text(bx, by - 0.55, "BANCO", fontsize=4.8, color='#5D4037', ha='center', zorder=6)

    t_verde = ax_plan.text(68.0, 1.8, "7. ÁREA VERDE Y PAISAJISMO",
                 fontsize=6.8, fontweight='heavy', color='#1B5E20', ha='center', zorder=6)
    t_verde.set_path_effects([path_effects.withStroke(linewidth=2.5, foreground='#FFFFFF')])

    # -------------------------------------------------------------
    # SÍMBOLOS ARQUITECTÓNICOS CAD DE PALMAS Y ÁRBOLES
    # -------------------------------------------------------------
    def draw_cad_palm(ax, x, y, r, num_fronds=9, curl=1, with_ring=True, ring_r_factor=1.28):
        """
        Dibuja la palma idéntica al plano CAD de referencia del usuario:
        Frondas en espiral, folíolos plumosos densos, alcorque de piedra concéntrico con juntas radiales.
        """
        if with_ring:
            outer_r = r * ring_r_factor
            inner_r = r * (ring_r_factor - 0.16)
            ax.add_patch(patches.Circle((x, y), outer_r, facecolor='#FAFAFA', edgecolor='#000000', linewidth=1.2, zorder=3))
            ax.add_patch(patches.Circle((x, y), inner_r, facecolor='#E3F2DF', edgecolor='#000000', linewidth=0.9, zorder=3))
            for deg in np.linspace(0, 360, 20, endpoint=False):
                rad = math.radians(deg)
                ax.plot([x + inner_r * math.cos(rad), x + outer_r * math.cos(rad)],
                        [y + inner_r * math.sin(rad), y + outer_r * math.sin(rad)],
                        color='#000000', linewidth=0.6, zorder=3.5)

        # Sombra sutil
        ax.add_patch(patches.Circle((x + 0.10*r, y - 0.10*r), r * 0.95, facecolor='#000000', alpha=0.07, zorder=4))

        base_angles = np.linspace(0, 360, num_fronds, endpoint=False)
        for base_deg in base_angles:
            t_steps = np.linspace(0.15, 1.0, 22)
            rads = [math.radians(base_deg + curl * 28.0 * (t ** 1.25)) for t in t_steps]
            dists = [r * t for t in t_steps]
            spine_x = [x + d * math.cos(ang) for d, ang in zip(dists, rads)]
            spine_y = [y + d * math.sin(ang) for d, ang in zip(dists, rads)]

            for i in range(2, len(t_steps)):
                t = t_steps[i]
                px, py = spine_x[i], spine_y[i]
                ang = rads[i]
                w = r * 0.32 * math.sin(t * math.pi)
                ang_l = ang + math.radians(52 * curl)
                ang_r = ang - math.radians(52 * curl)

                ax.plot([px, px + w * math.cos(ang_l)], [py, py + w * math.sin(ang_l)],
                        color='#1E3F1C', linewidth=1.1, solid_capstyle='round', zorder=5)
                ax.plot([px, px + w * 0.88 * math.cos(ang_r)], [py, py + w * 0.88 * math.sin(ang_r)],
                        color='#1E3F1C', linewidth=1.1, solid_capstyle='round', zorder=5)

            ax.plot(spine_x, spine_y, color='#0D220D', linewidth=1.5, zorder=6)

        ax.add_patch(patches.Circle((x, y), r * 0.14, facecolor='#0D220D', edgecolor='#000000', linewidth=1.2, zorder=7))
        ax.add_patch(patches.Circle((x, y), r * 0.06, facecolor='#FFFFFF', edgecolor='#000000', linewidth=0.7, zorder=7))

    def draw_cad_tree(ax, x, y, r, num_lobes=14):
        """
        Dibuja árbol lobulado CAD con ramificación bifurcada.
        """
        ax.add_patch(patches.Circle((x + 0.12*r, y - 0.12*r), r, facecolor='#000000', alpha=0.06, zorder=4))
        thetas = np.linspace(0, 2*np.pi, 120)
        rs = r * (1.0 + 0.06 * np.sin(num_lobes * thetas) + 0.03 * np.cos(2 * num_lobes * thetas))
        lx = x + rs * np.cos(thetas)
        ly = y + rs * np.sin(thetas)
        ax.fill(lx, ly, facecolor='#E2F0D9', edgecolor='#1E3F1C', linewidth=1.1, zorder=4)

        for mang in [20, 85, 145, 210, 275, 335]:
            rad = math.radians(mang)
            bx = x + r * 0.65 * math.cos(rad)
            by = y + r * 0.65 * math.sin(rad)
            ax.plot([x, bx], [y, by], color='#1E3F1C', linewidth=1.0, zorder=5)
            for sub_deg in [-25, 25]:
                sub_rad = rad + math.radians(sub_deg)
                sx = bx + r * 0.28 * math.cos(sub_rad)
                sy = by + r * 0.28 * math.sin(sub_rad)
                ax.plot([bx, sx], [by, sy], color='#1E3F1C', linewidth=0.7, zorder=5)

        ax.add_patch(patches.Circle((x, y), r * 0.12, facecolor='#1E3F1C', edgecolor='#1E3F1C', zorder=6))

    # --- UBICACIÓN DE PALMERAS Y ÁRBOLES SEGÚN EL PATRÓN DE LA IMAGEN ---
    # 1. Palma central monumental en la rotonda del Parque Este (con alcorque circular)
    draw_cad_palm(ax_plan, rotonda_xc, rotonda_yc, 1.9, num_fronds=9, with_ring=False)

    # 2. Alineación de 3 palmeras a lo largo del camino oeste (como en la franja jardinera de la imagen)
    draw_cad_palm(ax_plan, 1.8, 29.5, 1.4, num_fronds=8, with_ring=False)
    draw_cad_palm(ax_plan, 1.8, 23.5, 1.3, num_fronds=8, with_ring=False)
    draw_cad_palm(ax_plan, 1.8, 17.5, 1.3, num_fronds=8, with_ring=False)

    # 3. Palma destacada en la esquina suroeste (con alcorque circular concéntrico)
    draw_cad_palm(ax_plan, 2.2, 1.8, 1.05, num_fronds=8, with_ring=True)

    # 4. Palma en la franja norte entre Caney y Graderías (con alcorque)
    draw_cad_palm(ax_plan, 21.0, 38.6, 1.2, num_fronds=8, with_ring=True)

    # 5. Palma en el jardín este
    draw_cad_palm(ax_plan, 58.5, 5.0, 1.6, num_fronds=9, with_ring=True)
    draw_cad_palm(ax_plan, 76.0, 4.8, 1.6, num_fronds=9, with_ring=True)

    # 6. Árboles frondosos lobulados en los retiros y esquinas
    draw_cad_tree(ax_plan, 1.8, 38.0, 1.3, num_lobes=14)
    draw_cad_tree(ax_plan, 1.8, 8.5, 1.5, num_lobes=14)
    draw_cad_tree(ax_plan, 11.5, 38.8, 1.1, num_lobes=12)
    draw_cad_tree(ax_plan, 20.0, 32.8, 1.15, num_lobes=14)
    draw_cad_tree(ax_plan, 18.5, 1.8, 1.2, num_lobes=12)
    draw_cad_tree(ax_plan, 62.5, 13.5, 2.1, num_lobes=16)
    draw_cad_tree(ax_plan, 73.5, 13.5, 2.0, num_lobes=16)

    # --- B. CANCHA DE USOS MÚLTIPLES ---
    # Coordenadas maestras de la losa:
    slab_x1 = 23.10
    slab_w = 30.80
    slab_x2 = slab_x1 + slab_w  # 53.90 m
    slab_y1 = 6.10
    slab_h = 17.80
    slab_y2 = slab_y1 + slab_h  # 23.90 m

    # 1. Losa general de concreto con banda perimetral de seguridad
    ax_plan.add_patch(patches.Rectangle((slab_x1, slab_y1), slab_w, slab_h,
                                        facecolor=c_court_slab, edgecolor=c_court_lines, linewidth=1.5, zorder=2))

    # 2. Campo de juego reglamentario (28.00 m x 15.00 m)
    court_x1 = 24.50
    court_l = 28.00
    court_x2 = court_x1 + court_l  # 52.50 m
    court_y1 = 7.50
    court_w = 15.00
    court_y2 = court_y1 + court_w  # 22.50 m
    court_xc = (court_x1 + court_x2) / 2  # 38.50 m
    court_yc = (court_y1 + court_y2) / 2  # 15.00 m

    ax_plan.add_patch(patches.Rectangle((court_x1, court_y1), court_l, court_w,
                                        facecolor=c_court_paint, edgecolor=c_court_lines, linewidth=1.8, zorder=3))

    # Demarcación FIBA - Línea central y círculo de salto
    ax_plan.plot([court_xc, court_xc], [court_y1, court_y2], color=c_court_lines, linewidth=1.6, zorder=4)

    circle_center = patches.Circle((court_xc, court_yc), 1.80, facecolor=c_court_paint, edgecolor=c_court_lines, linewidth=1.6, zorder=4)
    ax_plan.add_patch(circle_center)

    # Demarcación de Baloncesto FIBA
    key_w = 4.90
    key_l = 5.80
    key_y1 = court_yc - key_w / 2  # 11.55 m
    key_y2 = court_yc + key_w / 2  # 16.45 m

    # Zona restrictiva Oeste
    ax_plan.add_patch(patches.Rectangle((court_x1, key_y1), key_l, key_w,
                                        facecolor=c_key_fill, edgecolor=c_court_lines, linewidth=1.6, zorder=4))

    arc_key_west = patches.Arc((court_x1 + key_l, court_yc), 3.60, 3.60, angle=0, theta1=270, theta2=90,
                               color=c_court_lines, linewidth=1.6, zorder=4)
    ax_plan.add_patch(arc_key_west)
    arc_key_west_dash = patches.Arc((court_x1 + key_l, court_yc), 3.60, 3.60, angle=0, theta1=90, theta2=270,
                                    color=c_court_lines, linewidth=1.2, linestyle='--', zorder=4)
    ax_plan.add_patch(arc_key_west_dash)

    for mark_d in [1.75, 2.60, 3.45, 4.30]:
        ax_plan.plot([court_x1 + mark_d, court_x1 + mark_d], [key_y1 - 0.20, key_y1], color=c_court_lines, linewidth=1.2, zorder=5)
        ax_plan.plot([court_x1 + mark_d, court_x1 + mark_d], [key_y2, key_y2 + 0.20], color=c_court_lines, linewidth=1.2, zorder=5)

    ax_plan.plot([court_x1, 27.49], [court_y1 + 0.90, court_y1 + 0.90], color=c_court_lines, linewidth=1.6, zorder=4)
    ax_plan.plot([court_x1, 27.49], [court_y2 - 0.90, court_y2 - 0.90], color=c_court_lines, linewidth=1.6, zorder=4)

    arc_3p_west = patches.Arc((court_x1 + 1.575, court_yc), 13.50, 13.50, angle=0, theta1=282.1, theta2=77.9,
                              color=c_court_lines, linewidth=1.6, zorder=4)
    ax_plan.add_patch(arc_3p_west)

    # Tablero y aro oeste
    ax_plan.plot([court_x1 + 1.20, court_x1 + 1.20], [court_yc - 0.90, court_yc + 0.90], color='#000000', linewidth=2.8, zorder=6)
    hoop_west = patches.Circle((court_x1 + 1.575, court_yc), 0.23, facecolor='none', edgecolor='#000000', linewidth=1.4, zorder=6)
    ax_plan.add_patch(hoop_west)
    ax_plan.plot([court_x1 - 0.80, court_x1 + 1.20], [court_yc, court_yc], color='#000000', linewidth=2.2, zorder=5)
    ax_plan.plot(court_x1 - 0.80, court_yc, marker='s', markersize=5, color='#000000', zorder=6)

    # Zona restrictiva Este
    ax_plan.add_patch(patches.Rectangle((court_x2 - key_l, key_y1), key_l, key_w,
                                        facecolor=c_key_fill, edgecolor=c_court_lines, linewidth=1.6, zorder=4))

    arc_key_east = patches.Arc((court_x2 - key_l, court_yc), 3.60, 3.60, angle=0, theta1=90, theta2=270,
                               color=c_court_lines, linewidth=1.6, zorder=4)
    ax_plan.add_patch(arc_key_east)
    arc_key_east_dash = patches.Arc((court_x2 - key_l, court_yc), 3.60, 3.60, angle=0, theta1=270, theta2=90,
                                    color=c_court_lines, linewidth=1.2, linestyle='--', zorder=4)
    ax_plan.add_patch(arc_key_east_dash)

    for mark_d in [1.75, 2.60, 3.45, 4.30]:
        ax_plan.plot([court_x2 - mark_d, court_x2 - mark_d], [key_y1 - 0.20, key_y1], color=c_court_lines, linewidth=1.2, zorder=5)
        ax_plan.plot([court_x2 - mark_d, court_x2 - mark_d], [key_y2, key_y2 + 0.20], color=c_court_lines, linewidth=1.2, zorder=5)

    ax_plan.plot([court_x2 - 1.415 - 1.575, court_x2], [court_y1 + 0.90, court_y1 + 0.90], color=c_court_lines, linewidth=1.6, zorder=4)
    ax_plan.plot([court_x2 - 1.415 - 1.575, court_x2], [court_y2 - 0.90, court_y2 - 0.90], color=c_court_lines, linewidth=1.6, zorder=4)

    arc_3p_east = patches.Arc((court_x2 - 1.575, court_yc), 13.50, 13.50, angle=0, theta1=102.1, theta2=257.9,
                              color=c_court_lines, linewidth=1.6, zorder=4)
    ax_plan.add_patch(arc_3p_east)

    # Tablero y aro este
    ax_plan.plot([court_x2 - 1.20, court_x2 - 1.20], [court_yc - 0.90, court_yc + 0.90], color='#000000', linewidth=2.8, zorder=6)
    hoop_east = patches.Circle((court_x2 - 1.575, court_yc), 0.23, facecolor='none', edgecolor='#000000', linewidth=1.4, zorder=6)
    ax_plan.add_patch(hoop_east)
    ax_plan.plot([court_x2 + 0.80, court_x2 - 1.20], [court_yc, court_yc], color='#000000', linewidth=2.2, zorder=5)
    ax_plan.plot(court_x2 + 0.80, court_yc, marker='s', markersize=5, color='#000000', zorder=6)

    # Porterías de Futsal / Balonmano
    ax_plan.plot([court_x1, court_x1 - 1.00, court_x1 - 1.00, court_x1],
                 [court_yc - 1.50, court_yc - 1.50, court_yc + 1.50, court_yc + 1.50],
                 color='#000000', linewidth=1.8, zorder=5)
    ax_plan.plot([court_x2, court_x2 + 1.00, court_x2 + 1.00, court_x2],
                 [court_yc - 1.50, court_yc - 1.50, court_yc + 1.50, court_yc + 1.50],
                 color='#000000', linewidth=1.8, zorder=5)

    # Rótulo de la Cancha de Usos Múltiples (Zona 1) — Ubicado en banda perimetral sur para no tapar líneas reglamentarias
    t_cancha = ax_plan.text(court_xc, 6.80, "1. CANCHA DE USOS MÚLTIPLES",
                            fontsize=8.2, fontweight='heavy', color='#000000', ha='center', va='center', zorder=8)
    t_cancha.set_path_effects([path_effects.withStroke(linewidth=2.5, foreground='#E2E8F0')])

    # -------------------------------------------------------------
    # CERRAMIENTO PERIMETRAL: MALLA ATRAPABALONES (H = 4.00 m)
    # -------------------------------------------------------------
    def draw_court_ball_net(ax, sx1, sx2, sy1, sy2):
        """
        Dibuja el cerramiento perimetral de la cancha con malla atrapabalones (H=4.00m):
        - Tensor superior e inferior perimetral
        - Trama gráfica CAD de malla ciclón con aspas cruzadas
        - Postes tubulares HSS Ø3" cada ~3.08m y esquineros reforzados
        - Puertas batientes de acceso (P-1 hacia Plaza y P-2 hacia Tribunas)
        - Anotaciones técnicas normalizadas
        """
        gate_w_y1, gate_w_y2 = 21.50, 23.50  # Puerta P-1 en testero Oeste
        gate_n_x1, gate_n_x2 = 37.50, 39.50  # Puerta P-2 en lateral Norte
        gate_e_y1, gate_e_y2 = 8.20, 10.20   # Puerta P-3 en testero Este (hacia Parque y Rotonda)

        segments = [
            ((sx1, sy1), (sx2, sy1), 'h'),        # Cerramiento Sur
            ((sx2, sy1), (sx2, gate_e_y1), 'v'),  # Cerramiento Este Tramo A (Sur)
            ((sx2, gate_e_y2), (sx2, sy2), 'v'),  # Cerramiento Este Tramo B (Norte)
            ((sx1, sy2), (gate_n_x1, sy2), 'h'),  # Cerramiento Norte Tramo A
            ((gate_n_x2, sy2), (sx2, sy2), 'h'),  # Cerramiento Norte Tramo B
            ((sx1, sy1), (sx1, gate_w_y1), 'v'),  # Cerramiento Oeste Tramo
        ]

        for (p1, p2, orient) in segments:
            # Línea de tensión perimetral en negro continuo
            ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color='#000000', linewidth=1.8, zorder=6)

            # Trama de malla ciclón con aspas cruzadas CAD
            length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            n_ticks = int(length / 0.55)
            for i in range(n_ticks):
                t = (i + 0.5) / n_ticks
                mx = p1[0] + t * (p2[0] - p1[0])
                my = p1[1] + t * (p2[1] - p1[1])
                if orient == 'h':
                    ax.plot([mx - 0.12, mx + 0.12], [my - 0.14, my + 0.14], color='#1E293B', linewidth=0.7, zorder=6)
                    ax.plot([mx - 0.12, mx + 0.12], [my + 0.14, my - 0.14], color='#1E293B', linewidth=0.7, zorder=6)
                else:
                    ax.plot([mx - 0.14, mx + 0.14], [my - 0.12, my + 0.12], color='#1E293B', linewidth=0.7, zorder=6)
                    ax.plot([mx + 0.14, mx - 0.14], [my - 0.12, my + 0.12], color='#1E293B', linewidth=0.7, zorder=6)

        # Puerta 1: Acceso Oeste (hacia Plaza y Caney)
        ax.plot([sx1, sx1], [gate_w_y1, gate_w_y1], marker='o', markersize=4, color='#000000', zorder=7)
        ax.plot([sx1, sx1], [gate_w_y2, gate_w_y2], marker='o', markersize=4, color='#000000', zorder=7)
        ax.plot([sx1, sx1 - 1.80], [gate_w_y1, gate_w_y1], color='#000000', linewidth=1.5, zorder=6)
        arc_gw = patches.Arc((sx1, gate_w_y1), 3.60, 3.60, angle=0, theta1=90, theta2=180, color='#000000', linewidth=0.8, linestyle=':', zorder=6)
        ax.add_patch(arc_gw)
        t_p1 = ax.text(sx1 - 0.35, (gate_w_y1 + gate_w_y2)/2, "P-1\nACCESO", fontsize=5.8, fontweight='bold', color='#000000', ha='right', va='center', zorder=9)
        t_p1.set_path_effects([path_effects.withStroke(linewidth=2.5, foreground='#FFFFFF')])

        # Puerta 2: Acceso Norte (hacia Tribunas / Graderías)
        ax.plot([gate_n_x1, gate_n_x1], [sy2, sy2], marker='o', markersize=4, color='#000000', zorder=7)
        ax.plot([gate_n_x2, gate_n_x2], [sy2, sy2], marker='o', markersize=4, color='#000000', zorder=7)
        ax.plot([gate_n_x1, gate_n_x1], [sy2, sy2 + 1.80], color='#000000', linewidth=1.5, zorder=6)
        arc_gn = patches.Arc((gate_n_x1, sy2), 3.60, 3.60, angle=0, theta1=0, theta2=90, color='#000000', linewidth=0.8, linestyle=':', zorder=6)
        ax.add_patch(arc_gn)
        t_p2 = ax.text((gate_n_x1 + gate_n_x2)/2, sy2 + 0.65, "P-2\nGRADAS", fontsize=6.2, fontweight='heavy', color='#000000', ha='center', va='center', zorder=9)
        t_p2.set_path_effects([path_effects.withStroke(linewidth=2.5, foreground='#FFFFFF')])

        # Puerta 3: Acceso Este (hacia Parque y Rotonda Paisajística)
        ax.plot([sx2, sx2], [gate_e_y1, gate_e_y1], marker='o', markersize=4, color='#000000', zorder=7)
        ax.plot([sx2, sx2], [gate_e_y2, gate_e_y2], marker='o', markersize=4, color='#000000', zorder=7)
        ax.plot([sx2, sx2 + 1.80], [gate_e_y1, gate_e_y1], color='#000000', linewidth=1.5, zorder=6)
        arc_ge = patches.Arc((sx2, gate_e_y1), 3.60, 3.60, angle=0, theta1=0, theta2=90, color='#000000', linewidth=0.8, linestyle=':', zorder=6)
        ax.add_patch(arc_ge)
        t_p3 = ax.text(sx2 + 0.35, gate_e_y2 + 0.45, "P-3\nACCESO", fontsize=5.8, fontweight='bold', color='#000000', ha='left', va='bottom', zorder=9)
        t_p3.set_path_effects([path_effects.withStroke(linewidth=2.5, foreground='#FFFFFF')])

        # Postes esquineros reforzados
        for cx, cy in [(sx1, sy1), (sx2, sy1), (sx2, sy2), (sx1, sy2)]:
            ax.add_patch(patches.Circle((cx, cy), 0.26, facecolor='#000000', edgecolor='#000000', zorder=7))

        # Postes intermedios Sur (cada ~3.08m)
        for px in np.linspace(sx1, sx2, 11)[1:-1]:
            ax.add_patch(patches.Circle((px, sy1), 0.16, facecolor='#000000', edgecolor='#000000', zorder=7))

        # Postes intermedios Norte (omitiendo vano de puerta P-2)
        for px in np.linspace(sx1, sx2, 11)[1:-1]:
            if not (gate_n_x1 - 0.2 < px < gate_n_x2 + 0.2):
                ax.add_patch(patches.Circle((px, sy2), 0.16, facecolor='#000000', edgecolor='#000000', zorder=7))

        # Postes intermedios Este (omitiendo vano de puerta P-3)
        for py in np.linspace(sy1, sy2, 7)[1:-1]:
            if not (gate_e_y1 - 0.2 < py < gate_e_y2 + 0.2):
                ax.add_patch(patches.Circle((sx2, py), 0.16, facecolor='#000000', edgecolor='#000000', zorder=7))

        # Postes intermedios Oeste (omitiendo vano de puerta P-1)
        for py in np.linspace(sy1, sy2, 7)[1:-1]:
            if py < gate_w_y1 - 0.2:
                ax.add_patch(patches.Circle((sx1, py), 0.16, facecolor='#000000', edgecolor='#000000', zorder=7))

    draw_court_ball_net(ax_plan, slab_x1, slab_x2, slab_y1, slab_y2)

    # -------------------------------------------------------------
    # C. GRADERÍAS NORTE (2 MÓDULOS DE 13.70 m x 7.00 m)
    # -------------------------------------------------------------
    bleach_n_y1 = 26.50
    bleach_n_y2 = 33.50
    bleach_n_h = 7.00

    def draw_bleacher_module_h(x1, x2, y1, y2, label_name, zone_num):
        w = x2 - x1
        h = y2 - y1
        ax_plan.add_patch(patches.Rectangle((x1, y1), w, h, facecolor=c_bleacher_bg,
                                            edgecolor=c_bleacher_stroke, linewidth=1.8, zorder=2))

        # 4 Gradas escalonadas horizontales
        tier_step = 1.15
        tier_y_start = y1 + 1.20
        for i in range(4):
            ty = tier_y_start + i * tier_step
            ax_plan.add_patch(patches.Rectangle((x1 + 0.30, ty), w - 0.60, tier_step,
                                                facecolor=c_bleacher_bg, edgecolor='#000000', linewidth=0.8, zorder=3))
            ax_plan.plot([x1 + 0.30, x2 - 0.30], [ty, ty], color='#000000', linewidth=1.2, zorder=4)
        
        ax_plan.plot([x1 + 0.30, x2 - 0.30], [tier_y_start + 4 * tier_step, tier_y_start + 4 * tier_step],
                     color='#000000', linewidth=1.2, zorder=4)

        # Barandales perimetrales
        ax_plan.plot([x1 + 0.15, x2 - 0.15], [y2 - 0.15, y2 - 0.15], color='#000000', linewidth=1.0, linestyle=':', zorder=4)
        ax_plan.plot([x1 + 0.15, x1 + 0.15], [y1 + 0.15, y2 - 0.15], color='#000000', linewidth=1.0, linestyle=':', zorder=4)
        ax_plan.plot([x2 - 0.15, x2 - 0.15], [y1 + 0.15, y2 - 0.15], color='#000000', linewidth=1.0, linestyle=':', zorder=4)

        # Rótulo de Gradas Norte
        mid_x = (x1 + x2) / 2
        ax_plan.text(mid_x, (y1 + y2)/2, f"{zone_num}. {label_name}",
                     fontsize=7.8, fontweight='heavy', color='#000000', ha='center', va='center', zorder=8,
                     bbox=dict(boxstyle="square,pad=0.25", facecolor=c_bleacher_bg, edgecolor='none'))

    # Dibujar Módulo Norte 1 y Módulo Norte 2
    draw_bleacher_module_h(24.50, 38.20, bleach_n_y1, bleach_n_y2, "GRADAS NORTE 1", "2")
    draw_bleacher_module_h(38.80, 52.50, bleach_n_y1, bleach_n_y2, "GRADAS NORTE 2", "3")

    # Pasillo central entre las graderías norte
    ax_plan.add_patch(patches.Rectangle((38.20, bleach_n_y1), 0.60, bleach_n_h, facecolor=c_bleacher_bg,
                                        edgecolor='#000000', linewidth=0.8, linestyle='--', zorder=1))

    # -------------------------------------------------------------
    # D. GRADERÍAS OESTE (TRIBUNA LATERAL: 15.00 m x 7.00 m)
    # -------------------------------------------------------------
    bleach_w_x1 = 8.00
    bleach_w_x2 = 15.00
    bleach_w_y1 = 6.50
    bleach_w_y2 = 21.50
    bleach_w_len = 15.00
    bleach_w_w = 7.00

    ax_plan.add_patch(patches.Rectangle((bleach_w_x1, bleach_w_y1), bleach_w_w, bleach_w_len,
                                        facecolor=c_bleacher_bg, edgecolor='#000000', linewidth=1.8, zorder=2))

    # 4 Gradas escalonadas verticales
    w_tier_step = 1.15
    w_tier_x_start = bleach_w_x1 + 1.20
    for i in range(4):
        tx = w_tier_x_start + i * w_tier_step
        ax_plan.add_patch(patches.Rectangle((tx, bleach_w_y1 + 0.30), w_tier_step, bleach_w_len - 0.60,
                                            facecolor=c_bleacher_bg, edgecolor='#000000', linewidth=0.8, zorder=3))
        ax_plan.plot([tx, tx], [bleach_w_y1 + 0.30, bleach_w_y2 - 0.30], color='#000000', linewidth=1.2, zorder=4)

    ax_plan.plot([w_tier_x_start + 4 * w_tier_step, w_tier_x_start + 4 * w_tier_step],
                 [bleach_w_y1 + 0.30, bleach_w_y2 - 0.30], color='#000000', linewidth=1.2, zorder=4)

    # Barandales oeste
    ax_plan.plot([bleach_w_x1 + 0.15, bleach_w_x1 + 0.15], [bleach_w_y1 + 0.15, bleach_w_y2 - 0.15],
                 color='#000000', linewidth=1.0, linestyle=':', zorder=4)

    # Rótulo de Gradas Oeste — Solo denominación de la zona
    mid_wx = (bleach_w_x1 + bleach_w_x2) / 2
    mid_wy = (bleach_w_y1 + bleach_w_y2) / 2
    ax_plan.text(mid_wx, mid_wy, "4. GRADAS OESTE",
                 fontsize=8.0, fontweight='heavy', color='#000000', ha='center', va='center', zorder=8,
                 bbox=dict(boxstyle="square,pad=0.25", facecolor=c_bleacher_bg, edgecolor='none'))

    # Rótulo de Plaza / Circulación (Zona 6)
    ax_plan.text(19.0, 8.5, "6. PLAZA CENTRAL\nY ACCESOS", fontsize=7.6, fontweight='heavy', color='#000000', ha='center', va='center', zorder=8)

    # Puerta de entrada / acceso principal
    ax_plan.plot([-0.4, 0.4], [12.0, 12.0], color='#000000', linewidth=3.0, zorder=7)
    ax_plan.plot([-0.4, 0.4], [16.0, 16.0], color='#000000', linewidth=3.0, zorder=7)
    ax_plan.text(-1.8, 14.0, "ACCESO\nPRINCIPAL", fontsize=6.2, fontweight='bold', color='#D8232A', ha='center', va='center', zorder=8)
    ax_plan.annotate('', xy=(0.8, 14.0), xytext=(-0.8, 14.0),
                     arrowprops=dict(arrowstyle="->", color='#D8232A', lw=1.2), zorder=8)

    # -------------------------------------------------------------
    # E. CANEY SOCIAL Y RECREATIVO (ZONA 5) — 10.00 m x 8.00 m (80.00 m²)
    # -------------------------------------------------------------
    caney_x1 = 6.50
    caney_x2 = 16.50
    caney_w = 10.00
    caney_y1 = 26.00
    caney_y2 = 34.00
    caney_h = 8.00
    caney_xc = (caney_x1 + caney_x2) / 2  # 11.50 m
    caney_yc = (caney_y1 + caney_y2) / 2  # 30.00 m

    # 1. Losa de piso de concreto pulido / rústico
    ax_plan.add_patch(patches.Rectangle((caney_x1, caney_y1), caney_w, caney_h,
                                        facecolor='#F3F6F9', edgecolor='#000000', linewidth=1.6, zorder=2))

    # Junta / borde perimetral de acabado
    ax_plan.add_patch(patches.Rectangle((caney_x1 + 0.15, caney_y1 + 0.15), caney_w - 0.30, caney_h - 0.30,
                                        fill=False, edgecolor='#CBD5E1', linewidth=0.8, linestyle='--', zorder=3))

    # 2. Muretes perimetrales bajos (antepecho h = 0.85 m) con vanos de acceso
    # Pared Oeste continua (respaldo de barra de servicio)
    ax_plan.plot([caney_x1 + 0.12, caney_x1 + 0.12], [caney_y1, caney_y2], color='#000000', linewidth=2.2, zorder=5)
    # Pared Norte continua
    ax_plan.plot([caney_x1, caney_x2], [caney_y2 - 0.12, caney_y2 - 0.12], color='#000000', linewidth=2.2, zorder=5)
    # Pared Este (vano de acceso peatonal hacia cancha y graderías norte de 2.00 m: y de 29.00 a 31.00)
    ax_plan.plot([caney_x2 - 0.12, caney_x2 - 0.12], [caney_y1, 29.00], color='#000000', linewidth=2.2, zorder=5)
    ax_plan.plot([caney_x2 - 0.12, caney_x2 - 0.12], [31.00, caney_y2], color='#000000', linewidth=2.2, zorder=5)
    # Pared Sur (vano de acceso central hacia la plaza de 2.50 m: x de 10.25 a 12.75)
    ax_plan.plot([caney_x1, 10.25], [caney_y1 + 0.12, caney_y1 + 0.12], color='#000000', linewidth=2.2, zorder=5)
    ax_plan.plot([12.75, caney_x2], [caney_y1 + 0.12, caney_y1 + 0.12], color='#000000', linewidth=2.2, zorder=5)

    # 3. Equipamiento interior: Barra de servicio / mesón y fregadero
    # Mesón longitudinal oeste (0.60 m x 4.40 m)
    ax_plan.add_patch(patches.Rectangle((caney_x1 + 0.20, 27.80), 0.60, 4.40,
                                        facecolor='#FFFFFF', edgecolor='#000000', linewidth=1.1, zorder=4))
    # Fregadero / bacha doble
    ax_plan.add_patch(patches.Rectangle((caney_x1 + 0.25, 29.50), 0.50, 1.00,
                                        facecolor='#E2E8F0', edgecolor='#000000', linewidth=0.9, zorder=5))
    ax_plan.plot([caney_x1 + 0.25, caney_x1 + 0.75], [30.00, 30.00], color='#000000', linewidth=0.8, zorder=5)
    ax_plan.text(caney_x1 + 0.50, 31.60, "BARRA", fontsize=5.5, fontweight='bold', color='#333333',
                 ha='center', va='center', rotation=90, zorder=5)

    # 4. Mobiliario: Mesas con bancos integrados (4 conjuntos picnic de 1.60 m x 1.30 m)
    for tx in [9.60, 13.80]:
        for ty in [28.00, 32.00]:
            # Mesa
            ax_plan.add_patch(patches.Rectangle((tx - 0.75, ty - 0.35), 1.50, 0.70,
                                                facecolor='#FFFFFF', edgecolor='#000000', linewidth=0.9, zorder=5))
            # Bancos laterales
            ax_plan.add_patch(patches.Rectangle((tx - 0.75, ty + 0.45), 1.50, 0.25,
                                                facecolor='#E2E8F0', edgecolor='#000000', linewidth=0.7, zorder=5))
            ax_plan.add_patch(patches.Rectangle((tx - 0.75, ty - 0.70), 1.50, 0.25,
                                                facecolor='#E2E8F0', edgecolor='#000000', linewidth=0.7, zorder=5))

    # 5. Rótulo de identificación de Zona 5 (Caney) — Solo el nombre del área
    t_caney = ax_plan.text(caney_xc - 0.50, caney_yc, "5. CANEY SOCIAL\nY RECREATIVO",
                 fontsize=6.8, fontweight='heavy', color='#000000', ha='center', va='center', zorder=8)
    t_caney.set_path_effects([path_effects.withStroke(linewidth=2.5, foreground='#FFFFFF')])

    # 6. Proyección de Cubierta del Caney (Techo a 4 aguas con alero perimetral de 0.60 m)
    roof_can_x1 = caney_x1 - 0.60  # 5.90 m
    roof_can_x2 = caney_x2 + 0.60  # 17.10 m
    roof_can_w = roof_can_x2 - roof_can_x1  # 11.20 m
    roof_can_y1 = caney_y1 - 0.60  # 25.40 m
    roof_can_y2 = caney_y2 + 0.60  # 34.60 m
    roof_can_h = roof_can_y2 - roof_can_y1  # 9.20 m

    # Alero perimetral en línea discontinua (zorder=3.5 para no cruzar sobre el sendero de adoquines)
    ax_plan.add_patch(patches.Rectangle((roof_can_x1, roof_can_y1), roof_can_w, roof_can_h,
                                        fill=False, edgecolor='#000000', linewidth=1.3, linestyle=(0, (6, 3.5)), zorder=3.5))

    # Columnas estructurales de soporte (4 esquinas + 2 marcos de acceso sur + 1 intermedia norte)
    caney_cols = [
        (caney_x1, caney_y1), (10.10, caney_y1), (12.90, caney_y1), (caney_x2, caney_y1),
        (caney_x1, caney_y2), (caney_xc, caney_y2), (caney_x2, caney_y2)
    ]
    for cx, cy in caney_cols:
        ax_plan.add_patch(patches.Rectangle((cx - 0.175, cy - 0.175), 0.35, 0.35,
                                            facecolor='#000000', edgecolor='#000000', zorder=8))

    # Cumbrera central longitudinal (eje a 4 aguas de 2.00 m en el centro)
    cumbr_x1 = caney_xc - 1.00  # 10.50 m
    cumbr_x2 = caney_xc + 1.00  # 12.50 m
    ax_plan.plot([cumbr_x1, cumbr_x2], [caney_yc, caney_yc],
                 color='#000000', linestyle=(0, (10, 4, 2, 4)), linewidth=1.0, zorder=4)

    # 4 Limatesas hacia las 4 esquinas del alero (con zorder=4 para no solapar mobiliario)
    ax_plan.plot([cumbr_x1, roof_can_x1], [caney_yc, roof_can_y2], color='#000000', linestyle=(0, (8, 3)), linewidth=0.85, zorder=4)
    ax_plan.plot([cumbr_x1, roof_can_x1], [caney_yc, roof_can_y1], color='#000000', linestyle=(0, (8, 3)), linewidth=0.85, zorder=4)
    ax_plan.plot([cumbr_x2, roof_can_x2], [caney_yc, roof_can_y2], color='#000000', linestyle=(0, (8, 3)), linewidth=0.85, zorder=4)
    ax_plan.plot([cumbr_x2, roof_can_x2], [caney_yc, roof_can_y1], color='#000000', linestyle=(0, (8, 3)), linewidth=0.85, zorder=4)

    # Flechas de pendiente de aguas pluviales (caída a 4 aguas) - Desplazada del vano de acceso para total limpieza
    ax_plan.annotate('PEND. 20%', xy=(caney_xc, roof_can_y2 - 0.15), xytext=(caney_xc, caney_y2 - 0.65),
                     arrowprops=dict(arrowstyle="->", color='#000000', lw=0.8),
                     fontsize=5.6, fontweight='bold', color='#000000', ha='center', va='center', zorder=8,
                     bbox=dict(boxstyle="square,pad=0.10", facecolor='#FFFFFF', edgecolor='none'))
    ax_plan.annotate('PEND. 20%', xy=(8.50, roof_can_y1 + 0.15), xytext=(8.50, caney_y1 + 0.65),
                     arrowprops=dict(arrowstyle="->", color='#000000', lw=0.8),
                     fontsize=5.6, fontweight='bold', color='#000000', ha='center', va='center', zorder=8,
                     bbox=dict(boxstyle="square,pad=0.10", facecolor='#FFFFFF', edgecolor='none'))



    # -------------------------------------------------------------
    # F. SISTEMA DE CUBIERTAS DE CANCHA Y GRADERÍAS
    # -------------------------------------------------------------
    # 1. CUBIERTA PRINCIPAL DE LA CANCHA DE USOS MÚLTIPLES
    # Alero voladizo perimetral de 0.80 m
    roof_c_x1 = slab_x1 - 0.80   # 22.30 m
    roof_c_x2 = slab_x2 + 0.80   # 54.70 m
    roof_c_w = roof_c_x2 - roof_c_x1  # 32.40 m
    roof_c_y1 = slab_y1 - 0.80   # 5.30 m
    roof_c_y2 = slab_y2 + 0.80   # 24.70 m
    roof_c_h = roof_c_y2 - roof_c_y1  # 19.40 m

    # Línea discontinua de proyección de alero de cubierta de cancha
    ax_plan.add_patch(patches.Rectangle((roof_c_x1, roof_c_y1), roof_c_w, roof_c_h,
                                        fill=False, edgecolor='#000000', linewidth=1.4, linestyle=(0, (6, 3.5)), zorder=7))

    # Eje de Cumbrera longitudinal (centro de la cancha a dos aguas, Y = 15.00 m) — Rotulado al extremo Oeste exterior
    ax_plan.plot([roof_c_x1 - 0.20, roof_c_x2], [court_yc, court_yc], color='#000000', linestyle=(0, (10, 4, 2, 4)), linewidth=0.9, zorder=7)
    t_cumb = ax_plan.text(roof_c_x1 - 0.40, court_yc, "EJE DE CUMBRERA\n(H = +7.50 m)",
                          fontsize=5.8, fontweight='bold', color='#000000', ha='right', va='center', zorder=8)
    t_cumb.set_path_effects([path_effects.withStroke(linewidth=2.5, foreground='#FFFFFF')])

    # Flechas de pendiente de aguas pluviales (Cancha a dos aguas, ubicadas en cuadrante este despejado libre de líneas)
    # Caída Norte:
    ann_n = ax_plan.annotate('PENDIENTE 15%', xy=(42.5, 21.8), xytext=(42.5, 19.2),
                             arrowprops=dict(arrowstyle="->", color='#000000', lw=1.0),
                             fontsize=6.2, fontweight='bold', color='#000000', ha='center', va='center', zorder=8)
    ann_n.set_path_effects([path_effects.withStroke(linewidth=2.2, foreground=c_court_paint)])
    # Caída Sur:
    ann_s = ax_plan.annotate('PENDIENTE 15%', xy=(42.5, 8.2), xytext=(42.5, 10.8),
                             arrowprops=dict(arrowstyle="->", color='#000000', lw=1.0),
                             fontsize=6.2, fontweight='bold', color='#000000', ha='center', va='center', zorder=8)
    ann_s.set_path_effects([path_effects.withStroke(linewidth=2.2, foreground=c_court_paint)])

    # Columnas estructurales de soporte de la cubierta de la cancha (12 columnas tubulares perimetrales HSS)
    col_c_xs = np.linspace(slab_x1, slab_x2, 6)
    for cx in col_c_xs:
        # Fila Norte (en borde de losa)
        ax_plan.add_patch(patches.Rectangle((cx - 0.20, slab_y2 - 0.20), 0.40, 0.40, facecolor='#000000', edgecolor='#000000', zorder=8))
        # Fila Sur (en borde de losa)
        ax_plan.add_patch(patches.Rectangle((cx - 0.20, slab_y1 - 0.20), 0.40, 0.40, facecolor='#000000', edgecolor='#000000', zorder=8))

    # 2. CUBIERTA / MARQUESINA DE GRADERÍAS NORTE
    # Volado de alero de 0.60 m
    roof_n_x1 = 24.50 - 0.60     # 23.90 m
    roof_n_x2 = 52.50 + 0.60     # 53.10 m
    roof_n_w = roof_n_x2 - roof_n_x1  # 29.20 m
    roof_n_y1 = bleach_n_y1 - 0.60  # 25.90 m
    roof_n_y2 = bleach_n_y2 + 0.60  # 34.10 m
    roof_n_h = roof_n_y2 - roof_n_y1  # 8.20 m

    ax_plan.add_patch(patches.Rectangle((roof_n_x1, roof_n_y1), roof_n_w, roof_n_h,
                                        fill=False, edgecolor='#000000', linewidth=1.3, linestyle=(0, (6, 3.5)), zorder=7))

    # Columnas estructurales posteriores (donde apoya la estructura en la pared trasera norte)
    col_n_xs = [24.50, 31.50, 38.50, 45.50, 52.50]
    for cx in col_n_xs:
        ax_plan.add_patch(patches.Rectangle((cx - 0.175, bleach_n_y2 - 0.175), 0.35, 0.35, facecolor='#000000', edgecolor='#000000', zorder=8))

    # Flecha de pendiente hacia canal posterior norte (ubicada verticalmente dentro del pasillo central)
    ax_plan.annotate('PENDIENTE 10%', xy=(38.5, 33.1), xytext=(38.5, 29.5),
                     arrowprops=dict(arrowstyle="->", color='#000000', lw=0.9),
                     fontsize=6.0, fontweight='bold', color='#000000', ha='center', va='center', rotation=90, zorder=8,
                     bbox=dict(boxstyle="square,pad=0.10", facecolor=c_bleacher_bg, edgecolor='none'))

    # 3. CUBIERTA / MARQUESINA DE GRADERÍAS OESTE
    # Volado de alero de 0.60 m
    roof_w_x1 = bleach_w_x1 - 0.60  # 7.40 m
    roof_w_x2 = bleach_w_x2 + 0.60  # 15.60 m
    roof_w_w = roof_w_x2 - roof_w_x1  # 8.20 m
    roof_w_y1 = bleach_w_y1 - 0.60  # 5.90 m
    roof_w_y2 = bleach_w_y2 + 0.60  # 22.10 m
    roof_w_h = roof_w_y2 - roof_w_y1  # 16.20 m

    ax_plan.add_patch(patches.Rectangle((roof_w_x1, roof_w_y1), roof_w_w, roof_w_h,
                                        fill=False, edgecolor='#000000', linewidth=1.3, linestyle=(0, (6, 3.5)), zorder=7))

    # Columnas estructurales posteriores (pared trasera oeste)
    col_w_ys = [6.50, 11.50, 16.50, 21.50]
    for cy in col_w_ys:
        ax_plan.add_patch(patches.Rectangle((bleach_w_x1 - 0.175, cy - 0.175), 0.35, 0.35, facecolor='#000000', edgecolor='#000000', zorder=8))

    # Flecha de pendiente hacia canal posterior oeste (en zona superior, libre de textos de rótulo)
    ax_plan.annotate('PENDIENTE 10%', xy=(9.3, 19.5), xytext=(12.0, 19.5),
                     arrowprops=dict(arrowstyle="->", color='#000000', lw=0.9),
                     fontsize=6.2, fontweight='bold', color='#000000', ha='center', va='center', rotation=90, zorder=8,
                     bbox=dict(boxstyle="square,pad=0.12", facecolor=c_bleacher_bg, edgecolor='none'))

    # -------------------------------------------------------------
    # F. SECCIÓN / DETALLE TÉCNICO EN EL ÁREA ESTE
    # CORTE TRANSVERSAL CON ESTRUCTURA DE CUBIERTA
    # -------------------------------------------------------------
    det_box_x = 59.2
    det_box_y = 17.0
    det_w = 20.2
    det_h = 21.0
    ax_plan.add_patch(patches.Rectangle((det_box_x, det_box_y), det_w, det_h,
                                        facecolor='#FFFFFF', edgecolor='#000000', linewidth=1.0, zorder=6))
    ax_plan.text(det_box_x + det_w/2, det_box_y + det_h - 1.2, "DETALLE CONSTRUCTIVO DE GRADAS",
                 fontsize=8.0, fontweight='heavy', color='#000000', ha='center', zorder=7)
    ax_plan.text(det_box_x + det_w/2, det_box_y + det_h - 2.1, "CORTE TRANSVERSAL TÍPICO CON CUBIERTA (4 NIVELES)",
                 fontsize=6.4, fontstyle='italic', color='#333333', ha='center', zorder=7)
    ax_plan.plot([det_box_x + 1.2, det_box_x + det_w - 1.2], [det_box_y + det_h - 2.6, det_box_y + det_h - 2.6],
                 color='#000000', linewidth=0.8, zorder=7)

    # Dibujo esquemático del perfil escalonado
    sec_x0 = det_box_x + 2.2
    sec_y0 = det_box_y + 4.5
    sec_step_w = 2.4
    sec_step_h = 1.35
    curr_sx = sec_x0 + 1.6
    curr_sy = sec_y0
    sec_pts = [(sec_x0, sec_y0), (curr_sx, sec_y0)]
    for i in range(4):
        curr_sy += sec_step_h
        sec_pts.append((curr_sx, curr_sy))
        curr_sx += sec_step_w
        sec_pts.append((curr_sx, curr_sy))
    sec_pts.append((curr_sx, sec_y0))
    sec_poly = patches.Polygon(sec_pts, closed=True, facecolor='#E2E8F0', edgecolor='#000000', linewidth=1.2, zorder=7)
    ax_plan.add_patch(sec_poly)

    # Columna estructural metálica posterior (tubo HSS)
    col_top_y = sec_y0 + 10.4
    col_w = 0.55
    ax_plan.add_patch(patches.Rectangle((curr_sx, sec_y0), col_w, col_top_y - sec_y0,
                                        facecolor='#1E293B', edgecolor='#000000', linewidth=1.0, zorder=8))

    # Cercha metálica inclinada en voladizo (viga marquesina)
    beam_front_x = sec_x0 - 0.4
    beam_front_y = sec_y0 + 8.4
    ax_plan.plot([curr_sx + col_w, beam_front_x], [col_top_y, beam_front_y], color='#000000', linewidth=2.0, zorder=9)
    # Tornapunta estructural diagonal
    ax_plan.plot([curr_sx, curr_sx - 3.4], [sec_y0 + 7.2, sec_y0 + 9.1], color='#000000', linewidth=1.6, zorder=9)

    # Lámina de techo termoacústica (cubierta con alero)
    roof_pts = [(curr_sx + col_w + 0.3, col_top_y + 0.3), (beam_front_x - 0.4, beam_front_y + 0.25),
                (beam_front_x - 0.4, beam_front_y + 0.1), (curr_sx + col_w + 0.3, col_top_y + 0.15)]
    roof_poly = patches.Polygon(roof_pts, closed=True, facecolor='#0B2847', edgecolor='#000000', linewidth=0.9, zorder=10)
    ax_plan.add_patch(roof_poly)

    # Canal de recolección de aguas de lluvia posterior
    ax_plan.add_patch(patches.Rectangle((curr_sx + col_w, col_top_y - 0.4), 0.55, 0.4,
                                        facecolor='#CBD5E1', edgecolor='#000000', linewidth=0.8, zorder=10))

    # Barandal metálico en la parte superior del corte
    ax_plan.plot([curr_sx - 0.2, curr_sx - 0.2], [curr_sy, curr_sy + 1.8], color='#000000', linewidth=1.2, zorder=8)
    ax_plan.plot([curr_sx - 0.2, curr_sx - 1.8], [curr_sy + 1.8, curr_sy + 1.8], color='#000000', linewidth=1.2, zorder=8)

    # Rótulos de especificación de materiales con espaciado limpio
    ax_plan.text(det_box_x + det_w/2, det_box_y + 3.6, "• Estructura Gradas: Concreto Armado f'c = 250 kg/cm²",
                 fontsize=6.4, color='#000000', ha='center', zorder=8)
    ax_plan.text(det_box_x + det_w/2, det_box_y + 2.5, "• Peldaños: Huella 1.15m | Contrahuella 0.40m",
                 fontsize=6.4, color='#000000', ha='center', zorder=8)
    ax_plan.text(det_box_x + det_w/2, det_box_y + 1.4, "• Cubierta: Cercha Metálica en Voladizo (Tubo Estructural)",
                 fontsize=6.4, color='#000000', ha='center', zorder=8)
    ax_plan.text(det_box_x + det_w/2, det_box_y + 0.4, "• Techo: Lámina Termoacústica Autoportante e = 0.50mm",
                 fontsize=6.4, color='#000000', ha='center', zorder=8)

    # -------------------------------------------------------------
    # 4. COTAS ARQUITECTÓNICAS RIGUROSAS (SUTILES Y SIN SUPERPOSICIONES)
    # -------------------------------------------------------------
    def draw_dim_h(x1, x2, y, text, offset=0.40, proj_y=None, is_ext=False):
        color = '#000000'
        text_color = '#000000'
        lw = 0.65 if is_ext else 0.42
        ts = 0.22 if is_ext else 0.14
        fsize = 6.8 if is_ext else 5.6
        fweight = 'bold'

        ax_plan.plot([x1, x2], [y, y], color=color, linewidth=lw, zorder=9)
        ax_plan.plot([x1 - ts, x1 + ts], [y - ts, y + ts], color=color, linewidth=lw*1.2, zorder=9)
        ax_plan.plot([x2 - ts, x2 + ts], [y - ts, y + ts], color=color, linewidth=lw*1.2, zorder=9)
        if proj_y is not None:
            ax_plan.plot([x1, x1], [proj_y, y], color='#444444', linestyle=':', linewidth=0.38, zorder=2)
            ax_plan.plot([x2, x2], [proj_y, y], color='#444444', linestyle=':', linewidth=0.38, zorder=2)
        ax_plan.text((x1 + x2)/2, y + offset, text, ha='center', va='bottom' if offset > 0 else 'top',
                     fontsize=fsize, fontweight=fweight, color=text_color, zorder=10,
                     bbox=dict(boxstyle="square,pad=0.08", facecolor='#FFFFFF', edgecolor='none', alpha=0.9))

    def draw_dim_v(x, y1, y2, text, offset=0.40, proj_x=None, is_ext=False):
        color = '#000000'
        text_color = '#000000'
        lw = 0.65 if is_ext else 0.42
        ts = 0.22 if is_ext else 0.14
        fsize = 6.8 if is_ext else 5.6
        fweight = 'bold'

        ax_plan.plot([x, x], [y1, y2], color=color, linewidth=lw, zorder=9)
        ax_plan.plot([x - ts, x + ts], [y1 - ts, y1 + ts], color=color, linewidth=lw*1.2, zorder=9)
        ax_plan.plot([x - ts, x + ts], [y2 - ts, y2 + ts], color=color, linewidth=lw*1.2, zorder=9)
        if proj_x is not None:
            ax_plan.plot([proj_x, x], [y1, y1], color='#444444', linestyle=':', linewidth=0.38, zorder=2)
            ax_plan.plot([proj_x, x], [y2, y2], color='#444444', linestyle=':', linewidth=0.38, zorder=2)
        ax_plan.text(x + offset, (y1 + y2)/2, text, ha='left' if offset > 0 else 'right', va='center', rotation=90,
                     fontsize=fsize, fontweight=fweight, color=text_color, zorder=10,
                     bbox=dict(boxstyle="square,pad=0.08", facecolor='#FFFFFF', edgecolor='none', alpha=0.9))

    # --- A. COTAS SUR (CADENA CONTINUA EN Y = 3.80 m Y LOSA EN Y = 1.80 m) ---
    draw_dim_h(0.00, bleach_w_x1, 3.80, "8.00 m", offset=-0.35, proj_y=0.00)
    draw_dim_h(bleach_w_x1, bleach_w_x2, 3.80, "7.00 m", offset=-0.35, proj_y=bleach_w_y1)
    draw_dim_h(bleach_w_x2, court_x1, 3.80, "9.50 m", offset=-0.35, proj_y=court_y1)
    draw_dim_h(court_x1, court_x2, 3.80, "28.00 m", offset=-0.35, proj_y=court_y1)
    draw_dim_h(slab_x1, slab_x2, 1.80, "30.80 m", offset=-0.35, proj_y=slab_y1)

    # --- B. COTAS ESTE (ALINEADAS EN X = 55.20 m Y LOSA EN X = 57.60 m) ---
    draw_dim_v(55.20, court_y1, court_y2, "15.00 m", offset=0.35, proj_x=court_x2)
    draw_dim_v(55.20, bleach_n_y1, bleach_n_y2, "7.00 m", offset=0.35, proj_x=bleach_n_x2 if 'bleach_n_x2' in locals() else 52.50)
    draw_dim_v(57.60, slab_y1, slab_y2, "17.80 m", offset=0.35, proj_x=slab_x2)

    # --- C. COTAS NORTE (CADENA CONTINUA EN Y = 35.80 m) ---
    draw_dim_h(0.00, caney_x1, 35.80, "6.50 m", offset=0.35, proj_y=caney_y2)
    draw_dim_h(caney_x1, caney_x2, 35.80, "10.00 m", offset=0.35, proj_y=caney_y2)
    draw_dim_h(caney_x2, 24.50, 35.80, "8.00 m", offset=0.35, proj_y=caney_y2)
    draw_dim_h(24.50, 38.20, 35.80, "13.70 m", offset=0.35, proj_y=bleach_n_y2)
    draw_dim_h(38.80, 52.50, 35.80, "13.70 m", offset=0.35, proj_y=bleach_n_y2)

    # --- D. COTAS OESTE (CADENA PERIMÉTRICA EXTERIOR EN X = -3.80 m, SIN CRUZAR CAMINERÍAS NI ENTRADA) ---
    draw_dim_v(-3.80, 0.00, bleach_w_y1, "6.50 m", offset=-0.40, proj_x=0.00)
    draw_dim_v(-3.80, bleach_w_y1, bleach_w_y2, "15.00 m", offset=-0.40, proj_x=bleach_w_x1)
    draw_dim_v(-3.80, bleach_w_y2, caney_y1, "4.50 m", offset=-0.40, proj_x=bleach_w_x1)
    draw_dim_v(-3.80, caney_y1, caney_y2, "8.00 m", offset=-0.40, proj_x=caney_x1)
    draw_dim_v(-3.80, caney_y2, 40.00, "6.00 m", offset=-0.40, proj_x=0.00)

    # --- E. COTAS TOTALES PERIMÉTRICAS DE LA PARCELA (80.00 m x 40.00 m) ---
    draw_dim_h(0.00, 80.00, 43.80, "80.00 m", offset=0.55, proj_y=40.00, is_ext=True)
    draw_dim_v(-6.60, 0.00, 40.00, "40.00 m", offset=-0.60, proj_x=0.00, is_ext=True)



    # -------------------------------------------------------------
    # 6. EXPORTACIÓN EN ALTA RESOLUCIÓN (PDF Y PREVIEW PNG)
    # -------------------------------------------------------------
    DELIVERABLES_DIR.mkdir(parents=True, exist_ok=True)
    RESOURCES_DIR.mkdir(parents=True, exist_ok=True)

    # Guardar en PDF de entrega oficial
    plt.savefig(str(PDF_FINAL), format='pdf', facecolor='white', bbox_inches='tight')

    # Guardar en PNG para previsualización instantánea
    plt.savefig(str(PREVIEW_PNG), format='png', facecolor='white', bbox_inches='tight', dpi=250)
    plt.close()

    print(f"Lámina oficial de Área Deportiva generada con éxito:")
    print(f"PDF Oficial: {PDF_FINAL}")
    print(f"Preview PNG: {PREVIEW_PNG}")

if __name__ == "__main__":
    render_sports_sheet()
