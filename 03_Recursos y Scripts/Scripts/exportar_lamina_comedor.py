"""
Script oficial de generación y exportación de la lámina técnica del COMEDOR IUAC:
ÁREAS RECUPERADAS Y OCUPADAS DEL NÚCLEO ORIENTE (ANZOÁTEGUI)
Aeropuerto Internacional G/D José Antonio Anzoátegui

Genera:
1. PDF Oficial: 01_Entregables y Finales/Planos_IUAC_Comedor.pdf
2. Preview PNG: 03_Recursos y Scripts/Recursos/preview_comedor.png
"""

from pathlib import Path
import math
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import matplotlib.image as mpimg
import matplotlib.patheffects as path_effects

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent.parent
DELIVERABLES_DIR = PROJECT_DIR / "01_Entregables y Finales"
RESOURCES_DIR = PROJECT_DIR / "03_Recursos y Scripts" / "Recursos"
LOGO_PATH = RESOURCES_DIR / "logo_iuac.png"

PDF_FINAL = DELIVERABLES_DIR / "Planos_IUAC_Comedor.pdf"
PREVIEW_PNG = RESOURCES_DIR / "preview_comedor.png"

def render_comedor_sheet():
    # Lienzo apaisado oficial de alta resolución técnica (proporción Tabloid / A3 expandido)
    fig = plt.figure(figsize=(25, 15.5), dpi=300)

    # -------------------------------------------------------------
    # 0. RECUADRO PERIMETRAL Y MARCO INSTITUCIONAL
    # -------------------------------------------------------------
    ax_sheet = fig.add_axes([0, 0, 1, 1])
    ax_sheet.set_xlim(0, 2500)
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

    # Línea vertical divisoria del membrete
    div_x = 266
    ax_sheet.plot([div_x, div_x], [1365, 1495], color='#0B2847', linewidth=2.2)

    text_x = div_x + 24
    ax_sheet.text(text_x, 1478, "ÁREAS SOLICITADAS DEL",
                  fontsize=20.5, fontweight='bold', color='#0B2847', va='baseline')
    ax_sheet.text(text_x, 1432, "NÚCLEO ORIENTE (ANZOÁTEGUI)",
                  fontsize=26, fontweight='heavy', color='#D8232A', va='baseline')
    ax_sheet.text(text_x, 1394, "“Aeropuerto Internacional G/D José Antonio Anzoátegui”",
                  fontsize=17.5, fontstyle='italic', color='#2C3E50', va='baseline')
    ax_sheet.text(text_x, 1365, "COMEDOR GENERAL — LEVANTAMIENTO ARQUITECTÓNICO OFICIAL",
                  fontsize=13.5, fontweight='bold', color='#444444', va='baseline')

    # -------------------------------------------------------------
    # 2. COLUMNA IZQUIERDA: LEYENDA DE ZONAS
    # -------------------------------------------------------------
    ax_sheet.text(265, 1320, "LEYENDA DE ZONAS",
                  fontsize=19.5, fontweight='bold', color='#0B2847', ha='center', va='baseline')
    ax_sheet.plot([45, 485], [1302, 1302], color='#0B2847', linewidth=2.2)

    zonas_info = [
        ("1", "Salón Comedor Principal", "15.45m x 9.95m", "149.22 m²", False),
        ("2", "Sanitario 1 (Cubículo Sur)", "1.50m x 1.50m", "2.25 m²", False),
        ("3", "Sanitario 2 (Cubículo Norte)", "1.50m x 1.50m", "2.25 m²", False),
        ("4", "Acceso Principal (Doble Hoja)", "Vano 1.80m x 2.10m", "Acceso Este", False),
    ]

    curr_y = 1250
    y_step = 68
    for num, nombre, dims, sup, is_unroofed in zonas_info:
        bg_circle = '#E2E5E9' if is_unroofed else '#FFFFFF'
        c = patches.Circle((75, curr_y), 15.5, fill=True, facecolor=bg_circle, edgecolor='#111111', linewidth=1.5)
        ax_sheet.add_patch(c)
        ax_sheet.text(75, curr_y - 1, num, fontsize=12.0, fontweight='bold', color='#111111', ha='center', va='center')
        
        ax_sheet.text(104, curr_y + 5.0, nombre, fontsize=12.5, fontweight='bold', color='#111111', va='baseline')
        ax_sheet.text(104, curr_y - 10.5, f"{dims}  •  {sup}", fontsize=10.5, color='#444444', va='baseline')
        
        curr_y -= y_step

    # Resumen de Superficies al pie de la columna
    box_y = curr_y - 16
    ax_sheet.text(265, box_y - 16, "RESUMEN DE SUPERFICIES", fontsize=14.5, fontweight='heavy', color='#0B2847', ha='center')
    ax_sheet.plot([45, 485], [box_y - 28, box_y - 28], color='#0B2847', linewidth=1.1)
    
    # Salón Comedor
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 56), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 49, "Salón Principal de Comedor:", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 49, "149.22 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    # Batería Sanitaria
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 82), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 75, "Módulos Sanitarios (1 y 2):", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 75, "4.50 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    ax_sheet.plot([45, 485], [box_y - 98, box_y - 98], color='#0B2847', linewidth=1.2)
    ax_sheet.text(55, box_y - 118, "SUPERFICIE CONSTRUIDA:", fontsize=12.5, fontweight='heavy', color='#0B2847', va='center')
    ax_sheet.text(475, box_y - 118, "153.72 m²", fontsize=13.8, fontweight='heavy', color='#0B2847', ha='right', va='center')

    # Cuadro adicional de datos geométricos
    box_geo_y = box_y - 150
    ax_sheet.text(265, box_geo_y - 16, "DATOS GENERALES DE PLANTA", fontsize=14.0, fontweight='heavy', color='#0B2847', ha='center')
    ax_sheet.plot([45, 485], [box_geo_y - 28, box_geo_y - 28], color='#0B2847', linewidth=1.1)

    items_geo = [
        ("Ancho Fachada:", "15.45 m"),
        ("Longitud / Fondo:", "9.95 m"),
        ("Capacidad Instalada:", "96 Comensales (16 Mesas)"),
        ("Tipo de Estructura:", "Planta Baja Techada")
    ]
    curr_geo_y = box_geo_y - 54
    for label, val in items_geo:
        ax_sheet.text(60, curr_geo_y, label, fontsize=11.2, color='#444444', va='center')
        ax_sheet.text(475, curr_geo_y, val, fontsize=11.8, fontweight='bold', color='#111111', ha='right', va='center')
        curr_geo_y -= 27

    # Escala técnica y gráfica (sin brújula)
    ax_sheet.text(50, 95, "ESCALA: 1:100  |  ACOTADO EN METROS", fontsize=11.5, color='#444444', fontweight='semibold')
    
    # Barra de escala gráfica técnica (0, 1m, 2m, 3m, 5m)
    sb_x = 50
    sb_y = 66
    sb_w = 40 # 1m = 40pt
    # Tramos alternos blanco/negro
    ax_sheet.add_patch(patches.Rectangle((sb_x, sb_y), sb_w, 8, facecolor='#0B2847', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.add_patch(patches.Rectangle((sb_x + sb_w, sb_y), sb_w, 8, facecolor='#FFFFFF', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.add_patch(patches.Rectangle((sb_x + 2*sb_w, sb_y), sb_w, 8, facecolor='#0B2847', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.add_patch(patches.Rectangle((sb_x + 3*sb_w, sb_y), 2*sb_w, 8, facecolor='#FFFFFF', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.text(sb_x, sb_y - 12, "0", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + sb_w, sb_y - 12, "1m", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + 2*sb_w, sb_y - 12, "2m", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + 3*sb_w, sb_y - 12, "3m", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + 5*sb_w, sb_y - 12, "5m", fontsize=8.5, ha='center', va='top', color='#555555')

    # -------------------------------------------------------------
    # 3. PLANO ARQUITECTÓNICO PRINCIPAL
    # -------------------------------------------------------------
    ax_plan = fig.add_axes([0.245, 0.050, 0.730, 0.810])
    ax_plan.set_aspect('equal')

    # Límites del plano en metros:
    ax_plan.set_xlim(-3.6, 18.8)
    ax_plan.set_ylim(-2.8, 13.8)
    ax_plan.axis('off')

    c_wall_stroke = '#111111'
    c_wall_fill = '#E5E9EC'
    c_door = '#111111'
    c_dim_ext = '#1A2530'
    c_dim_int = '#5A6E7F'
    c_dim_text = '#334155'
    c_indoor = '#FFFFFF'
    c_furn = '#94A3B8'
    c_corridor = '#F8FAFC'

    # Fondo interior del salón
    ax_plan.add_patch(patches.Rectangle((0, 0), 15.45, 9.95, facecolor=c_indoor, edgecolor='none', zorder=1))

    # Trazado arquitectónico y CAD
    cad_lines = []

    W = 0.15 # Espesor de muro 15 cm

    def draw_wall_rect(x1, y1, x2, y2):
        rx, ry = min(x1, x2), min(y1, y2)
        rw, rh = abs(x2 - x1), abs(y2 - y1)
        ax_plan.add_patch(patches.Rectangle((rx, ry), rw, rh, facecolor=c_wall_fill, edgecolor=c_wall_stroke, linewidth=1.4, zorder=5))
        # Para CAD: polígono o líneas perimetrales
        cad_lines.append(((rx, ry), (rx + rw, ry), "MUROS"))
        cad_lines.append(((rx + rw, ry), (rx + rw, ry + rh), "MUROS"))
        cad_lines.append(((rx + rw, ry + rh), (rx, ry + rh), "MUROS"))
        cad_lines.append(((rx, ry + rh), (rx, ry), "MUROS"))

    def draw_door(hx, hy, size=0.85, hinge='left', open_dir='down', orientation='h'):
        """Dibuja puerta arquitectónica normalizada con hoja y arco a 90°"""
        if orientation == 'h':
            if open_dir == 'down':
                ax_plan.plot([hx, hx], [hy, hy - size], color=c_door, linewidth=1.5, zorder=8)
                theta1 = 270 if hinge == 'left' else 180
                theta2 = 360 if hinge == 'left' else 270
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=theta1, theta2=theta2,
                                  color=c_door, linestyle='--', linewidth=1.1, zorder=8)
            else:
                ax_plan.plot([hx, hx], [hy, hy + size], color=c_door, linewidth=1.5, zorder=8)
                theta1 = 0 if hinge == 'left' else 90
                theta2 = 90 if hinge == 'left' else 180
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=theta1, theta2=theta2,
                                  color=c_door, linestyle='--', linewidth=1.1, zorder=8)
            ax_plan.add_patch(arc)
        else: # vertical
            if open_dir == 'left':
                ax_plan.plot([hx - size, hx], [hy, hy], color=c_door, linewidth=1.5, zorder=8)
                theta1 = 90 if hinge == 'bottom' else 180
                theta2 = 180 if hinge == 'bottom' else 270
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=theta1, theta2=theta2,
                                  color=c_door, linestyle='--', linewidth=1.1, zorder=8)
            else:
                ax_plan.plot([hx, hx + size], [hy, hy], color=c_door, linewidth=1.5, zorder=8)
                theta1 = 0 if hinge == 'bottom' else 270
                theta2 = 90 if hinge == 'bottom' else 360
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=theta1, theta2=theta2,
                                  color=c_door, linestyle='--', linewidth=1.1, zorder=8)
            ax_plan.add_patch(arc)

    def draw_dim_h(x1, x2, y, text, offset=0.22, proj_y=None, is_ext=False):
        color = c_dim_ext if is_ext else c_dim_int
        text_color = c_dim_ext if is_ext else c_dim_text
        lw = 0.90 if is_ext else 0.65
        ts = 0.14 if is_ext else 0.09
        fsize = 8.5 if is_ext else 7.0
        fweight = 'bold' if is_ext else 'semibold'

        ax_plan.plot([x1, x2], [y, y], color=color, linewidth=lw, zorder=9)
        ax_plan.plot([x1 - ts, x1 + ts], [y - ts, y + ts], color=color, linewidth=lw*1.4, zorder=9)
        ax_plan.plot([x2 - ts, x2 + ts], [y - ts, y + ts], color=color, linewidth=lw*1.4, zorder=9)
        if proj_y is not None:
            gap = 0.08 if y > proj_y else -0.08
            ax_plan.plot([x1, x1], [proj_y + gap, y + ts if y < proj_y else y - ts], color='#94A3B8', linestyle=':', linewidth=0.75, zorder=2)
            ax_plan.plot([x2, x2], [proj_y + gap, y + ts if y < proj_y else y - ts], color='#94A3B8', linestyle=':', linewidth=0.75, zorder=2)
        if text:
            ax_plan.text((x1 + x2)/2, y + offset, text, ha='center', va='bottom' if offset > 0 else 'top',
                         fontsize=fsize, fontweight=fweight, color=text_color, zorder=12,
                         bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.9))

    def draw_dim_v(x, y1, y2, text, offset=0.22, proj_x=None, is_ext=False):
        color = c_dim_ext if is_ext else c_dim_int
        text_color = c_dim_ext if is_ext else c_dim_text
        lw = 0.90 if is_ext else 0.65
        ts = 0.14 if is_ext else 0.09
        fsize = 8.5 if is_ext else 7.0
        fweight = 'bold' if is_ext else 'semibold'

        ax_plan.plot([x, x], [y1, y2], color=color, linewidth=lw, zorder=9)
        ax_plan.plot([x - ts, x + ts], [y1 - ts, y1 + ts], color=color, linewidth=lw*1.4, zorder=9)
        ax_plan.plot([x - ts, x + ts], [y2 - ts, y2 + ts], color=color, linewidth=lw*1.4, zorder=9)
        if proj_x is not None:
            gap = 0.08 if x > proj_x else -0.08
            ax_plan.plot([proj_x + gap, x + ts if x < proj_x else x - ts], [y1, y1], color='#94A3B8', linestyle=':', linewidth=0.75, zorder=2)
            ax_plan.plot([proj_x + gap, x + ts if x < proj_x else x - ts], [y2, y2], color='#94A3B8', linestyle=':', linewidth=0.75, zorder=2)
        if text:
            ax_plan.text(x - offset, (y1 + y2)/2, text, ha='center', va='center', rotation=90,
                         fontsize=fsize, fontweight=fweight, color=text_color, zorder=12,
                         bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.9))

    # -------------------------------------------------------------
    # CONSTRUCCIÓN DE MUROS PERIMETRALES
    # Ancho: 15.45 m | Largo: 9.95 m
    # -------------------------------------------------------------
    # Muro Sur (Y = 0): continuo de X = -W a X = 15.45 + W
    draw_wall_rect(-W, -W, 15.45 + W, 0)

    # Muro Norte (Y = 9.95): continuo de X = -W a X = 15.45 + W
    draw_wall_rect(-W, 9.95, 15.45 + W, 9.95 + W)

    # Muro Oeste (X = 0): continuo de Y = 0 a Y = 9.95
    draw_wall_rect(-W, 0, 0, 9.95)

    # Muro Este (X = 15.45): con vano de puerta doble
    # De Y = 0 a Y = 4.07 (tramo inferior)
    draw_wall_rect(15.45, 0, 15.45 + W, 4.07)
    # De Y = 5.88 a Y = 9.95 (tramo superior)
    draw_wall_rect(15.45, 5.88, 15.45 + W, 9.95)

    # Vano y Puerta Doble de Acceso Este (Y = 4.07 a Y = 5.88, ancho 1.81 m)
    door_w = (5.88 - 4.07) / 2 # 0.905 m por hoja
    # Umbral punteado
    ax_plan.plot([15.45, 15.45], [4.07, 5.88], color=c_door, linestyle=':', linewidth=1.2, zorder=7)
    cad_lines.append(((15.45, 4.07), (15.45, 5.88), "PUERTAS"))

    # Hoja inferior (bisagra en y=4.07, abate hacia adentro hacia la pared sur)
    ax_plan.plot([15.45 - door_w, 15.45], [4.07, 4.07], color=c_door, linewidth=1.5, zorder=8)
    arc_door_bot = patches.Arc((15.45, 4.07), 2*door_w, 2*door_w, angle=0, theta1=90, theta2=180,
                               color=c_door, linestyle='--', linewidth=1.1, zorder=8)
    ax_plan.add_patch(arc_door_bot)

    # Hoja superior (bisagra en y=5.88, abate hacia adentro hacia la pared norte)
    ax_plan.plot([15.45 - door_w, 15.45], [5.88, 5.88], color=c_door, linewidth=1.5, zorder=8)
    arc_door_top = patches.Arc((15.45, 5.88), 2*door_w, 2*door_w, angle=0, theta1=180, theta2=270,
                               color=c_door, linestyle='--', linewidth=1.1, zorder=8)
    ax_plan.add_patch(arc_door_top)

    # Rótulo de Acceso Principal (colocado limpiamente al interior de la entrada)
    ax_plan.text(14.10, 4.975, "ACCESO\nPRINCIPAL", ha='center', va='center',
                 fontsize=8.5, fontweight='bold', color='#0B2847', zorder=12,
                 bbox=dict(boxstyle="square,pad=0.2", facecolor='white', edgecolor='none', alpha=0.9))
    # Flecha sutil de ingreso
    ax_plan.annotate('', xy=(13.30, 4.975), xytext=(15.30, 4.975),
                     arrowprops=dict(arrowstyle="-|>", color='#0B2847', lw=1.5, mutation_scale=11), zorder=8)

    # -------------------------------------------------------------
    # MÓDULO INTERIOR DE SANITARIOS / SERVICIOS (Oeste: X = 0 a 1.50, Y = 3.47 a 6.47)
    # -------------------------------------------------------------
    # Muro divisorio Este del módulo (X = 1.50, Y = 3.47 a 6.47)
    draw_wall_rect(1.50, 3.47, 1.50 + W, 6.47)

    # Muro divisorio central entre Baño 1 y Baño 2 (Y = 4.97, X = 0 a 1.50)
    draw_wall_rect(0, 4.97 - W/2, 1.50, 4.97 + W/2)

    # Muro frontal Sur del Baño 1 (Y = 3.47): vano de puerta de X = 0 a X = 0.80, muro de 0.80 a 1.50+W
    draw_wall_rect(0.80, 3.47 - W, 1.50 + W, 3.47)
    # Puerta Baño 1 (vano en Y = 3.47, bisagra en X = 0, abate hacia adentro contra muro oeste)
    door_b1_w = 0.75
    ax_plan.plot([0, 0.80], [3.47, 3.47], color=c_door, linestyle=':', linewidth=1.1, zorder=7)
    draw_door(0, 3.47, size=door_b1_w, hinge='left', open_dir='up', orientation='h')

    # Muro frontal Norte del Baño 2 (Y = 6.47): vano de puerta de X = 0 a X = 0.80, muro de 0.80 a 1.50+W
    draw_wall_rect(0.80, 6.47, 1.50 + W, 6.47 + W)
    # Puerta Baño 2 (vano en Y = 6.47, bisagra en X = 0, abate hacia adentro contra muro oeste)
    ax_plan.plot([0, 0.80], [6.47, 6.47], color=c_door, linestyle=':', linewidth=1.1, zorder=7)
    draw_door(0, 6.47, size=door_b1_w, hinge='left', open_dir='down', orientation='h')

    # Sanitarios (Inodoro + Lavamanos) en cada cubículo
    # Baño 1 (Sur: Y = 3.47 a 4.97, X = 0 a 1.50)
    # Inodoro contra el muro Este (X = 1.50, Y = 4.30)
    ax_plan.add_patch(patches.Rectangle((1.50 - 0.16, 4.30 - 0.14), 0.16, 0.28, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.8, zorder=6))
    ax_plan.add_patch(patches.Ellipse((1.50 - 0.32, 4.30), 0.24, 0.20, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.8, zorder=6))
    ax_plan.add_patch(patches.Circle((1.50 - 0.32, 4.30), 0.04, facecolor='#CBD5E1', edgecolor='none', zorder=7))
    # Lavamanos en esquina sur-este
    ax_plan.add_patch(patches.Rectangle((1.50 - 0.35, 3.47 + 0.08), 0.30, 0.22, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.8, zorder=6))
    ax_plan.add_patch(patches.Circle((1.50 - 0.20, 3.47 + 0.19), 0.03, facecolor='#64748B', edgecolor='none', zorder=7))

    # Baño 2 (Norte: Y = 4.97 a 6.47, X = 0 a 1.50)
    # Inodoro contra el muro Este (X = 1.50, Y = 5.64)
    ax_plan.add_patch(patches.Rectangle((1.50 - 0.16, 5.64 - 0.14), 0.16, 0.28, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.8, zorder=6))
    ax_plan.add_patch(patches.Ellipse((1.50 - 0.32, 5.64), 0.24, 0.20, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.8, zorder=6))
    ax_plan.add_patch(patches.Circle((1.50 - 0.32, 5.64), 0.04, facecolor='#CBD5E1', edgecolor='none', zorder=7))
    # Lavamanos en esquina norte-este
    ax_plan.add_patch(patches.Rectangle((1.50 - 0.35, 6.47 - 0.30), 0.30, 0.22, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.8, zorder=6))
    ax_plan.add_patch(patches.Circle((1.50 - 0.20, 6.47 - 0.19), 0.03, facecolor='#64748B', edgecolor='none', zorder=7))

    # Rótulos de los Baños
    ax_plan.text(0.70, 4.60, "2. BAÑO 1\n(SUR)", ha='center', va='center', fontsize=6.8, fontweight='bold', color='#0B2847', zorder=12)
    ax_plan.text(0.70, 5.34, "3. BAÑO 2\n(NORTE)", ha='center', va='center', fontsize=6.8, fontweight='bold', color='#0B2847', zorder=12)

    # -------------------------------------------------------------
    # MOBILIARIO DE COMEDOR (DISTRIBUCIÓN ARQUITECTÓNICA FUNCIONAL)
    # 16 mesas de 6 comensales con pasillo central de circulación directa
    # -------------------------------------------------------------
    table_xs = [4.2, 6.9, 9.6, 12.3]
    # Ala Norte (filas a Y = 7.3 y Y = 8.8)
    # Ala Sur (filas a Y = 1.1 y Y = 2.6)
    table_ys = [1.15, 2.65, 7.30, 8.80]
    for tx in table_xs:
        for ty in table_ys:
            # Mesa (1.80m x 0.80m)
            ax_plan.add_patch(patches.Rectangle((tx - 0.90, ty - 0.38), 1.80, 0.76,
                                                facecolor='#F8FAFC', edgecolor=c_furn, linewidth=0.7, linestyle='-', zorder=2))
            # Sillas superiores (3 sillas)
            for cx in [-0.55, 0.0, 0.55]:
                ax_plan.add_patch(patches.Rectangle((tx + cx - 0.18, ty + 0.40), 0.36, 0.12,
                                                    facecolor='#FFFFFF', edgecolor=c_furn, linewidth=0.55, zorder=2))
            # Sillas inferiores (3 sillas)
            for cx in [-0.55, 0.0, 0.55]:
                ax_plan.add_patch(patches.Rectangle((tx + cx - 0.18, ty - 0.52), 0.36, 0.12,
                                                    facecolor='#FFFFFF', edgecolor=c_furn, linewidth=0.55, zorder=2))

    # Indicador de pasillo de circulación central
    ax_plan.plot([2.0, 13.8], [4.975, 4.975], color='#CBD5E1', linestyle='-.', linewidth=0.8, zorder=2)

    # -------------------------------------------------------------
    # ROTULACIÓN ARQUITECTÓNICA PRINCIPAL DEL COMEDOR
    # -------------------------------------------------------------
    txt_comedor = ax_plan.text(8.0, 5.30, "1. SALÓN COMEDOR",
                               ha='center', va='center', fontsize=16.5, fontweight='heavy', color='#0B2847', zorder=12)
    txt_comedor.set_path_effects([path_effects.withStroke(linewidth=4.5, foreground='white')])

    txt_sub = ax_plan.text(8.0, 4.65, "ÁREA LIBRE: 149.22 m²  |  CAPACIDAD INSTALADA: 96 COMENSALES (16 MESAS)",
                           ha='center', va='center', fontsize=9.2, fontweight='bold', color='#334155', zorder=12)
    txt_sub.set_path_effects([path_effects.withStroke(linewidth=3.5, foreground='white')])

    # -------------------------------------------------------------
    # SISTEMA DE COTAS TÉCNICAS (CON LÍNEAS TESTIGO Y PRECISIÓN MILIMÉTRICA)
    # -------------------------------------------------------------
    # COTA SUPERIOR (ANCHO TOTAL)
    draw_dim_h(0, 15.45, 10.95, "15.45 m (ANCHO TOTAL)", offset=0.32, proj_y=9.95, is_ext=True)

    # COTA INFERIOR (ANCHO BASE)
    draw_dim_h(0, 15.45, -1.25, "15.45 m", offset=-0.32, proj_y=0, is_ext=True)

    # COTAS LATERALES IZQUIERDAS (OESTE)
    # 1. Cota total Oeste (9.95 m)
    draw_dim_v(-2.30, 0, 9.95, "9.95 m (LARGO TOTAL)", offset=0.38, proj_x=0, is_ext=True)

    # 2. Cotas parciales Oeste
    # Tramo inferior: 3.47 m
    draw_dim_v(-0.90, 0, 3.47, "3.47 m", offset=0.25, proj_x=0)
    # Altura del módulo: 3.00 m
    draw_dim_v(-0.90, 3.47, 6.47, "3 m", offset=0.25, proj_x=0)
    # Tramo superior: 3.48 m
    draw_dim_v(-0.90, 6.47, 9.95, "3.48 m", offset=0.25, proj_x=0)

    # 3. Cotas internas del módulo sanitario
    # Altura de cada cubículo: 1.50 m
    draw_dim_v(2.30, 3.47, 4.97, "1.5 m", offset=-0.22, proj_x=1.50)
    draw_dim_v(2.30, 4.97, 6.47, "1.5 m", offset=-0.22, proj_x=1.50)
    # Cota total de 3 m en el módulo (lado interior derecho)
    draw_dim_v(2.95, 3.47, 6.47, "3 m", offset=-0.25, proj_x=1.50)
    # Ancho del módulo: 1.50 m
    draw_dim_h(0, 1.50, 7.20, "1.5 m", offset=0.22, proj_y=6.47)

    # COTAS LATERALES DERECHAS (ESTE)
    # Tramo inferior a puerta: 4.07 m
    draw_dim_v(16.55, 0, 4.07, "4.07 m", offset=-0.25, proj_x=15.45)
    # Vano de puerta doble: 1.81 m
    draw_dim_v(16.55, 4.07, 5.88, "1.81 m", offset=-0.25, proj_x=15.45)
    # Tramo superior desde puerta: 4.07 m
    draw_dim_v(16.55, 5.88, 9.95, "4.07 m", offset=-0.25, proj_x=15.45)
    # Cota total Este
    draw_dim_v(17.75, 0, 9.95, "9.95 m", offset=-0.38, proj_x=15.45, is_ext=True)

    # -------------------------------------------------------------
    # 4. EXPORTACIÓN
    # -------------------------------------------------------------
    DELIVERABLES_DIR.mkdir(parents=True, exist_ok=True)
    RESOURCES_DIR.mkdir(parents=True, exist_ok=True)

    plt.savefig(str(PDF_FINAL), format='pdf', facecolor='white', bbox_inches='tight')
    plt.savefig(str(PREVIEW_PNG), format='png', facecolor='white', bbox_inches='tight', dpi=250)
    plt.close()

    print(f"Lámina del Comedor generada con éxito:")
    print(f"PDF Oficial: {PDF_FINAL}")
    print(f"Preview PNG: {PREVIEW_PNG}")

if __name__ == "__main__":
    render_comedor_sheet()
