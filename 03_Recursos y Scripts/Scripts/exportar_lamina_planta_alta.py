"""
Script oficial de generación y exportación de la lámina técnica de Planta Alta:
ÁREAS RECUPERADAS Y OCUPADAS DEL IUAC NÚCLEO ORIENTE
Aeropuerto Internacional G/D José Antonio Anzoátegui
"""

from pathlib import Path
import math
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import matplotlib.image as mpimg

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent.parent
DELIVERABLES_DIR = PROJECT_DIR / "01_Entregables y Finales"
RESOURCES_DIR = PROJECT_DIR / "03_Recursos y Scripts" / "Recursos"
LOGO_PATH = RESOURCES_DIR / "logo_iuac.png"

PDF_FINAL = DELIVERABLES_DIR / "Planos_IUAC_Planta_Alta_Recuperada.pdf"
PREVIEW_PNG = RESOURCES_DIR / "preview_planta_alta.png"

def render_sheet():
    # Lienzo apaisado de alta precisión (proporción Tabloid / A3)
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

    # Marco exterior e interior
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
    ax_sheet.text(text_x, 1478, "ÁREAS RECUPERADAS Y OCUPADAS DEL",
                  fontsize=20.5, fontweight='bold', color='#0B2847', va='baseline')
    ax_sheet.text(text_x, 1432, "NÚCLEO ORIENTE (ANZOÁTEGUI)",
                  fontsize=26, fontweight='heavy', color='#D8232A', va='baseline')
    ax_sheet.text(text_x, 1394, "“Aeropuerto Internacional G/D José Antonio Anzoátegui”",
                  fontsize=17.5, fontstyle='italic', color='#2C3E50', va='baseline')
    ax_sheet.text(text_x, 1365, "PLANTA ALTA DEL TERMINAL NACIONAL — LEVANTAMIENTO OFICIAL",
                  fontsize=13.5, fontweight='bold', color='#444444', va='baseline')

    # -------------------------------------------------------------
    # 2. COLUMNA IZQUIERDA: LEYENDA DE ZONAS (14 ZONAS COMPLETAS)
    # -------------------------------------------------------------
    ax_sheet.text(265, 1320, "LEYENDA DE ZONAS",
                  fontsize=19.5, fontweight='bold', color='#0B2847', ha='center', va='baseline')
    ax_sheet.plot([45, 485], [1302, 1302], color='#0B2847', linewidth=2.2)

    zonas_info = [
        ("1", "Escalera Principal de Entrada", "", "", False),
        ("2", "Pasillo Principal", "", "", False),
        ("3", "Oficina Jefatura de Núcleo", "2.00m x 2.80m", "5.60 m²", False),
        ("4", "Baño de Uso Múltiple", "1.90m x 2.80m", "5.32 m²", False),
        ("5", "Coordinación Académica", "4.50m x 4.00m", "18.00 m²", False),
        ("6", "Aula de Clases ALFA", "5.80m x 5.00m", "29.00 m²", False),
        ("7", "Aula de Clases BRAVO", "6.65m x 5.00m", "33.25 m²", False),
        ("8", "Aula de Clases CHARLIE", "6.40m x 3.60m", "23.04 m²", False),
        ("9", "Depósitos 1 y 2", "4.30m x 5.40m", "23.22 m²", False),
        ("10", "Aula de Clases DELTA", "3.70m x 3.95m", "14.62 m²", False),
        ("11", "Aula de Clases ECO", "14.00m x 5.10m", "71.40 m²", False),
        ("12", "Pasillo a Torre Antigua", "", "", False),
        ("13", "Área de Descanso 1", "3.20m x 6.55m", "20.96 m²", True),
        ("14", "Área de Descanso 2", "14.10m x 2.00m", "28.20 m²", True),
    ]

    curr_y = 1265
    y_step = 50.0
    for num, nombre, dims, sup, is_unroofed in zonas_info:
        bg_circle = '#E2E5E9' if is_unroofed else '#FFFFFF'
        c = patches.Circle((75, curr_y), 15.5, fill=True, facecolor=bg_circle, edgecolor='#111111', linewidth=1.5)
        ax_sheet.add_patch(c)
        ax_sheet.text(75, curr_y - 1, num, fontsize=12.0, fontweight='bold', color='#111111', ha='center', va='center')

        if sup:
            ax_sheet.text(104, curr_y + 5.0, nombre, fontsize=12.5, fontweight='bold', color='#111111', va='baseline')
            ax_sheet.text(104, curr_y - 10.5, f"{dims}  •  {sup}", fontsize=10.5, color='#444444', va='baseline')
        else:
            ax_sheet.text(104, curr_y - 1, nombre, fontsize=12.5, fontweight='bold', color='#111111', va='center')
        curr_y -= y_step

    # Resumen de Superficies al pie de la columna (excluidos pasillos y conexiones 1, 2, 12)
    box_y = curr_y - 16
    ax_sheet.text(265, box_y - 16, "RESUMEN DE SUPERFICIES", fontsize=14.5, fontweight='heavy', color='#0B2847', ha='center')
    ax_sheet.plot([45, 485], [box_y - 28, box_y - 28], color='#0B2847', linewidth=1.1)
    
    # Cuadrito para Aulas y Académico
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 56), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 49, "Aulas de Clases (A, B, C, D, E):", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 49, "171.31 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    # Administrativo y Servicios
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 82), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 75, "Administración y Servicios:", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 75, "52.14 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    # Áreas de Descanso y Exteriores (con color distintivo)
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 108), 14, 14, facecolor='#E2E5E9', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 101, "Áreas de Descanso:", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 101, "61.29 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    ax_sheet.plot([45, 485], [box_y - 124, box_y - 124], color='#0B2847', linewidth=1.2)
    ax_sheet.text(55, box_y - 144, "ÁREA TOTAL RECUPERADA:", fontsize=12.5, fontweight='heavy', color='#0B2847', va='center')
    ax_sheet.text(475, box_y - 144, "284.74 m²", fontsize=13.8, fontweight='heavy', color='#0B2847', ha='right', va='center')

    # -------------------------------------------------------------
    # 2.1 ESCALA TÉCNICA Y GRÁFICA (ESTILO Y POSICIÓN COMEDOR, ESCALA 1:100)
    # -------------------------------------------------------------
    ax_sheet.text(50, 95, "ESCALA: 1:100  |  ACOTADO EN METROS", fontsize=11.5, color='#444444', fontweight='semibold')

    # Barra de escala gráfica técnica calibrada a escala oficial 1:100 (1m = 39.3701 pt)
    sb_x = 50
    sb_y = 66
    sb_w = 40  # 1m = 40pt (estándar Comedor)

    # Tramos alternos azul institucional / blanco
    ax_sheet.add_patch(patches.Rectangle((sb_x, sb_y), sb_w, 8, facecolor='#0B2847', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.add_patch(patches.Rectangle((sb_x + sb_w, sb_y), sb_w, 8, facecolor='#FFFFFF', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.add_patch(patches.Rectangle((sb_x + 2 * sb_w, sb_y), sb_w, 8, facecolor='#0B2847', edgecolor='#0B2847', linewidth=1.0))
    ax_sheet.add_patch(patches.Rectangle((sb_x + 3 * sb_w, sb_y), 2 * sb_w, 8, facecolor='#FFFFFF', edgecolor='#0B2847', linewidth=1.0))

    # Cifras métricas inferiores
    ax_sheet.text(sb_x, sb_y - 12, "0", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + sb_w, sb_y - 12, "1m", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + 2 * sb_w, sb_y - 12, "2m", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + 3 * sb_w, sb_y - 12, "3m", fontsize=8.5, ha='center', va='top', color='#555555')
    ax_sheet.text(sb_x + 5 * sb_w, sb_y - 12, "5m", fontsize=8.5, ha='center', va='top', color='#555555')

    # -------------------------------------------------------------
    # 3. PLANO ARQUITECTÓNICO PRINCIPAL (ESCALA REGLAMENTARIA 1:100)
    # -------------------------------------------------------------
    ax_plan = fig.add_axes([0.332732, 0.030968, 0.516536, 0.909325])
    ax_plan.set_aspect('equal')

    # Extensión del plano en metros (calibrada para máxima escala 1:100):
    ax_plan.set_xlim(-21.55, 11.25)
    ax_plan.set_ylim(-9.90, 25.90)
    ax_plan.axis('off')

    # Estilos gráficos
    c_wall_fill = '#E5E9EC'
    c_wall_stroke = '#1A2530'
    c_indoor = '#FFFFFF'
    c_unroofed = '#FFFFFF'
    c_dim = '#4A5568'
    c_door = '#1A2530'
    c_glaz = '#1976D2'
    W = 0.15

    def draw_wall_rect(x1, y1, x2, y2):
        rx, ry = min(x1, x2), min(y1, y2)
        rw, rh = abs(x2 - x1), abs(y2 - y1)
        ax_plan.add_patch(patches.Rectangle((rx, ry), rw, rh, facecolor=c_wall_fill, edgecolor=c_wall_stroke, linewidth=1.3, zorder=5))

    def draw_window(x1, y1, x2, y2):
        """Ventanales con doble línea azul reglamentaria"""
        rx, ry = min(x1, x2), min(y1, y2)
        rw, rh = abs(x2 - x1), abs(y2 - y1)
        ax_plan.add_patch(patches.Rectangle((rx, ry), rw, rh, facecolor='#FFFFFF', edgecolor=c_wall_stroke, linewidth=1.0, zorder=6))
        if rw > rh:
            # Ventanal horizontal
            my = (y1 + y2) / 2
            ax_plan.plot([rx, rx + rw], [my - 0.03, my - 0.03], color=c_glaz, linewidth=1.5, zorder=7)
            ax_plan.plot([rx, rx + rw], [my + 0.03, my + 0.03], color=c_glaz, linewidth=1.5, zorder=7)
        else:
            # Ventanal vertical
            mx = (x1 + x2) / 2
            ax_plan.plot([mx - 0.03, mx - 0.03], [ry, ry + rh], color=c_glaz, linewidth=1.5, zorder=7)
            ax_plan.plot([mx + 0.03, mx + 0.03], [ry, ry + rh], color=c_glaz, linewidth=1.5, zorder=7)

    def draw_door(hx, hy, size=0.90, hinge='left', open_dir='down', orientation='h'):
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
        else:
            if open_dir == 'left':
                ax_plan.plot([hx, hx - size], [hy, hy], color=c_door, linewidth=1.5, zorder=8)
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

    def draw_double_door(hx1=0.40, hx2=2.60, y_bot=18.80, leaf_size=1.10):
        """Dibuja puerta de doble hoja del pasillo idéntica al croquis (hojas al norte, arcos batiendo hacia el centro sur)"""
        y_top = y_bot + leaf_size
        mid_x = (hx1 + hx2) / 2.0
        # Hojas abiertas contra los muros
        ax_plan.plot([hx1, hx1], [y_bot, y_top], color=c_door, linewidth=1.5, zorder=8)
        ax_plan.plot([hx2, hx2], [y_bot, y_top], color=c_door, linewidth=1.5, zorder=8)
        # Arcos de barrido que se encuentran en el punto central inferior
        arc1 = patches.Arc((hx1, y_bot), 2*leaf_size, 2*leaf_size, angle=0, theta1=0, theta2=90,
                           color=c_door, linestyle='--', linewidth=1.1, zorder=8)
        ax_plan.add_patch(arc1)
        arc2 = patches.Arc((hx2, y_bot), 2*leaf_size, 2*leaf_size, angle=0, theta1=90, theta2=180,
                           color=c_door, linestyle='--', linewidth=1.1, zorder=8)
        ax_plan.add_patch(arc2)

    def draw_closed_door_v(x, y1, y2, label="PUERTA CERRADA"):
        """Dibuja puerta cerrada arquitectónica en muro vertical con mochetas, marco, hoja cerrada y rótulo"""
        ymin, ymax = min(y1, y2), max(y1, y2)
        # Líneas de mocheta / cierre del vano
        ax_plan.plot([x - W, x], [ymin, ymin], color=c_wall_stroke, linewidth=1.3, zorder=6)
        ax_plan.plot([x - W, x], [ymax, ymax], color=c_wall_stroke, linewidth=1.3, zorder=6)
        
        # Umbral (piso)
        ax_plan.plot([x - W, x - W], [ymin, ymax], color='#BDC3C7', linewidth=0.8, zorder=3)
        ax_plan.plot([x, x], [ymin, ymax], color='#BDC3C7', linewidth=0.8, zorder=3)
        
        # Marco de carpintería
        fw = 0.04
        fd = 0.06
        ax_plan.add_patch(patches.Rectangle((x - W, ymin), fd, fw, facecolor='#2C3E50', edgecolor='none', zorder=7))
        ax_plan.add_patch(patches.Rectangle((x - W, ymax - fw), fd, fw, facecolor='#2C3E50', edgecolor='none', zorder=7))
        
        # Hoja cerrada de la puerta (panel de 4cm en el plano del muro)
        leaf_thick = 0.04
        leaf_x = x - W/2 - leaf_thick/2
        ax_plan.add_patch(patches.Rectangle((leaf_x, ymin + fw), leaf_thick, (ymax - ymin) - 2*fw,
                                            facecolor='#FFFFFF', edgecolor=c_door, linewidth=1.3, zorder=8))
        
        # Manija o picaporte simbólico
        mid_y = (ymin + ymax) / 2
        ax_plan.plot([x, x + 0.04], [mid_y, mid_y], color=c_door, linewidth=1.5, zorder=9)
        
        # Rótulo arquitectónico
        if label:
            text_y = mid_y - 0.12 if '\n' in label else mid_y
            ax_plan.text(x + 0.35, text_y, label, ha='center', va='center', rotation=90,
                         fontsize=5.2, fontweight='heavy', color='#333333', linespacing=0.85, zorder=10)

    def draw_closed_door_h(y, x1, x2, label=""):
        """Dibuja puerta cerrada arquitectónica en muro horizontal con mochetas, marco y hoja cerrada"""
        xmin, xmax = min(x1, x2), max(x1, x2)
        ax_plan.plot([xmin, xmin], [y, y + W], color=c_wall_stroke, linewidth=1.3, zorder=6)
        ax_plan.plot([xmax, xmax], [y, y + W], color=c_wall_stroke, linewidth=1.3, zorder=6)
        ax_plan.plot([xmin, xmax], [y, y], color='#BDC3C7', linewidth=0.8, zorder=3)
        ax_plan.plot([xmin, xmax], [y + W, y + W], color='#BDC3C7', linewidth=0.8, zorder=3)
        fw = 0.04
        fd = 0.06
        ax_plan.add_patch(patches.Rectangle((xmin, y), fw, fd, facecolor='#2C3E50', edgecolor='none', zorder=7))
        ax_plan.add_patch(patches.Rectangle((xmax - fw, y), fw, fd, facecolor='#2C3E50', edgecolor='none', zorder=7))
        leaf_thick = 0.04
        leaf_y = y + W/2 - leaf_thick/2
        ax_plan.add_patch(patches.Rectangle((xmin + fw, leaf_y), (xmax - xmin) - 2*fw, leaf_thick,
                                            facecolor='#FFFFFF', edgecolor=c_door, linewidth=1.3, zorder=8))
        mid_x = (xmin + xmax) / 2
        ax_plan.plot([mid_x, mid_x], [y, y - 0.04], color=c_door, linewidth=1.5, zorder=9)
        if label:
            ax_plan.text(mid_x, y + W + 0.25, label, ha='center', va='bottom',
                         fontsize=5.2, fontweight='heavy', color='#333333', linespacing=0.85, zorder=10)

    def draw_dim_h(x1, x2, y, text, offset=0.25, proj_y=None):
        ax_plan.plot([x1, x2], [y, y], color=c_dim, linewidth=0.60, zorder=9)
        ts = 0.10
        ax_plan.plot([x1 - ts, x1 + ts], [y - ts, y + ts], color=c_dim, linewidth=0.80, zorder=9)
        ax_plan.plot([x2 - ts, x2 + ts], [y - ts, y + ts], color=c_dim, linewidth=0.80, zorder=9)
        if proj_y is not None:
            ax_plan.plot([x1, x1], [proj_y, y - ts if y > proj_y else y + ts], color='#CBD5E1', linestyle=':', linewidth=0.55, zorder=2)
            ax_plan.plot([x2, x2], [proj_y, y - ts if y > proj_y else y + ts], color='#CBD5E1', linestyle=':', linewidth=0.55, zorder=2)
        ax_plan.text((x1 + x2)/2, y + offset, text, ha='center', va='bottom' if offset > 0 else 'top',
                     fontsize=7.0, fontweight='medium', color=c_dim, zorder=12)

    def draw_dim_v(x, y1, y2, text, offset=0.25, proj_x=None):
        ax_plan.plot([x, x], [y1, y2], color=c_dim, linewidth=0.60, zorder=9)
        ts = 0.10
        ax_plan.plot([x - ts, x + ts], [y1 - ts, y1 + ts], color=c_dim, linewidth=0.80, zorder=9)
        ax_plan.plot([x - ts, x + ts], [y2 - ts, y2 + ts], color=c_dim, linewidth=0.80, zorder=9)
        if proj_x is not None:
            ax_plan.plot([proj_x, x - ts if x > proj_x else x + ts], [y1, y1], color='#CBD5E1', linestyle=':', linewidth=0.55, zorder=2)
            ax_plan.plot([proj_x, x - ts if x > proj_x else x + ts], [y2, y2], color='#CBD5E1', linestyle=':', linewidth=0.55, zorder=2)
        ax_plan.text(x - offset, (y1 + y2)/2, text, ha='center', va='center', rotation=90,
                     fontsize=7.0, fontweight='medium', color=c_dim, zorder=12)

    # =============================================================
    # SUELOS / FONDOS DE RECINTOS (COLOR BASE ÚNICO #FFFFFF)
    # =============================================================
    # 1. Pasillo Principal (Zona 2)
    ax_plan.add_patch(patches.Rectangle((-20.00, -3.00), 23.20, 3.00, facecolor='#FFFFFF', edgecolor='none', zorder=1))
    ax_plan.add_patch(patches.Rectangle((3.20, -3.00), 1.60, 3.00, facecolor='#FFFFFF', edgecolor='none', zorder=1))

    # Pasillo vertical abierto a la derecha de Zona 5 (hacia área técnica)
    ax_plan.add_patch(patches.Rectangle((-15.50, 0.00), 1.40, 13.00, facecolor='#FFFFFF', edgecolor='none', zorder=1))

    # Pasillo de acceso entre salones 6 y 7
    ax_plan.add_patch(patches.Rectangle((-8.15, -8.00), 1.50, 5.00, facecolor='#FFFFFF', edgecolor='none', zorder=1))

    # 2. Pasillo Torre Antigua (Zona 12) y remate norte sombreado como descanso (sin etiqueta; 3.00m x 4.0433m = 12.13 m²)
    y_vest_top = 19.05 + (12.13 / 3.00)
    ax_plan.add_patch(patches.Rectangle((0.00, 0.00), 3.00, 19.05, facecolor='#FFFFFF', edgecolor='none', zorder=1))
    ax_plan.add_patch(patches.Rectangle((0.00, 19.05), 3.00, y_vest_top - 19.05, facecolor='#E2E5E9', edgecolor='none', zorder=1))

    # 3. Recintos Cerrados
    ax_plan.add_patch(patches.Rectangle((-20.00, -5.80), 2.00, 2.80, facecolor='#FFFFFF', edgecolor='none', zorder=1)) # Zona 3
    ax_plan.add_patch(patches.Rectangle((-16.50, -5.80), 1.90, 2.80, facecolor='#FFFFFF', edgecolor='none', zorder=1)) # Zona 4
    ax_plan.add_patch(patches.Rectangle((-20.00, 0.00), 4.50, 4.00, facecolor='#FFFFFF', edgecolor='none', zorder=1))  # Zona 5
    ax_plan.add_patch(patches.Rectangle((-13.95, -8.00), 5.80, 5.00, facecolor='#FFFFFF', edgecolor='none', zorder=1)) # Zona 6
    ax_plan.add_patch(patches.Rectangle((-6.65, -8.00), 6.65, 5.00, facecolor='#FFFFFF', edgecolor='none', zorder=1))  # Zona 7
    ax_plan.add_patch(patches.Rectangle((3.00, 3.60), 3.20, 6.55, facecolor='#E2E5E9', edgecolor='none', zorder=1))  # Zona 13 (Descanso 1)
    ax_plan.add_patch(patches.Rectangle((3.00, 10.15), 4.30, 5.40, facecolor='#FFFFFF', edgecolor='none', zorder=1))  # Zona 9
    ax_plan.add_patch(patches.Rectangle((3.00, 19.05), 3.70, 3.95, facecolor='#FFFFFF', edgecolor='none', zorder=1))  # Zona 10
    ax_plan.add_patch(patches.Rectangle((-14.00, 17.90), 14.00, 5.10, facecolor='#FFFFFF', edgecolor='none', zorder=1))  # Zona 11
    ax_plan.add_patch(patches.Rectangle((-14.10, 15.90), 14.10, 2.00, facecolor='#E2E5E9', edgecolor='none', zorder=1)) # Zona 14 (Descanso 2)
    ax_plan.add_patch(patches.Rectangle((-18.00, 4.00), 2.50, 9.00, facecolor='#FFFFFF', edgecolor='none', zorder=1))  # Zona Noroeste (blanco, sin color)
    # 4. Áreas Rayadas Técnicas (Ductos / Terrazas no ocupadas / Áreas sin acceso)
    # Área rayada junto a Aula Charlie
    hatch_rect1 = patches.Rectangle((6.20, 3.60), 3.20, 6.55, facecolor='none', edgecolor='#7F8C8D', hatch='//', linewidth=1.2, zorder=2)
    ax_plan.add_patch(hatch_rect1)
    ax_plan.add_patch(patches.Rectangle((6.20, 3.60), 3.20, 6.55, facecolor='#FFFFFF', edgecolor='none', zorder=1))

    # Espacio 16: Área Clausurada / Sin paso (rallada sin acceso)
    hatch_rect2 = patches.Rectangle((4.80, -3.00), 4.60, 3.00, facecolor='none', edgecolor='#7F8C8D', hatch='//', linewidth=1.2, zorder=2)
    ax_plan.add_patch(hatch_rect2)
    ax_plan.add_patch(patches.Rectangle((4.80, -3.00), 4.60, 3.00, facecolor='#FFFFFF', edgecolor='none', zorder=1))

    # =============================================================
    # ESCALERAS
    # =============================================================
    # 1. Escalera Principal de Entrada (Zona 1, adosada a Aula Bravo)
    ax_plan.add_patch(patches.Rectangle((0.00, -8.00), 3.00, 5.00, facecolor='#FFFFFF', edgecolor='#444444', linewidth=1.3, zorder=2))
    n_p1 = 12
    for i in range(n_p1 + 1):
        sy = -8.00 + i * (5.00 / n_p1)
        ax_plan.plot([0.00, 3.00], [sy, sy], color='#555555', linewidth=0.9, zorder=3)
    ax_plan.plot([1.50, 1.50], [-8.00, -3.00], color='#444444', linewidth=1.2, zorder=3)
    ax_plan.annotate('', xy=(0.75, -3.30), xytext=(0.75, -7.50),
                     arrowprops=dict(arrowstyle="-|>", color='#111111', lw=1.6, mutation_scale=12), zorder=4)
    ax_plan.plot(0.75, -7.50, marker='o', markersize=3.5, color='#111111', zorder=4)
    draw_wall_rect(3.00, -8.00, 3.00 + W, -3.00) # Muro este de la escalera

    # 2. Escalera Intermedia hacia Torre Antigua (Doble escalera con línea central divisoria)
    ax_plan.add_patch(patches.Rectangle((3.00, 15.55), 3.70, 3.50, facecolor='#FFFFFF', edgecolor='#444444', linewidth=1.3, zorder=2))
    n_p2 = 9
    for i in range(n_p2 + 1):
        sx = 3.00 + i * (3.70 / n_p2)
        ax_plan.plot([sx, sx], [15.55, 19.05], color='#555555', linewidth=0.9, zorder=3)
    # Línea central divisoria (doble escalera):
    ax_plan.plot([3.00, 6.70], [17.30, 17.30], color='#444444', linewidth=1.3, zorder=4)
    # Acceso de subida en la parte superior con flecha apuntando a la derecha:
    ax_plan.annotate('', xy=(6.20, 18.175), xytext=(3.40, 18.175),
                     arrowprops=dict(arrowstyle="-|>", color='#111111', lw=1.6, mutation_scale=12), zorder=5)
    ax_plan.plot(3.40, 18.175, marker='o', markersize=3.5, color='#111111', zorder=5)
    # Rótulo de destino en el tramo inferior:
    ax_plan.text(4.85, 16.425, "A TORRE ANTIGUA", ha='center', va='center',
                 fontsize=6.8, fontweight='bold', color='#222222', zorder=10,
                 bbox=dict(boxstyle="square,pad=0.2", facecolor='#FFFFFF', edgecolor='none', alpha=1.0))

    # =============================================================
    # MUROS, PUERTAS Y VENTANALES
    # =============================================================
    # Coordinación Académica (Zona 5)
    draw_wall_rect(-20.00 - W, 0.00, -20.00, 4.00)
    draw_wall_rect(-20.00 - W, 4.00, -15.50, 4.00 + W)
    draw_wall_rect(-15.50 - W, 0.00, -15.50, 4.00) # Muro este
    draw_wall_rect(-20.00 - W, 0.00, -16.50, W)
    draw_door(-16.50, 0.00, size=0.90, hinge='left', open_dir='up', orientation='h')
    draw_wall_rect(-15.60, 0.00, -15.50, W)

    draw_wall_rect(-14.10, 0.00, -14.10 + W, 15.90) # Muro este del pasillo / oeste del patio

    # Delimitación de Área de Descanso sin techo y remate norte con DOS puertas a zona técnica restringida:
    draw_wall_rect(-18.00 - W, 4.00 + W, -18.00, 13.00 + W) # Muro oeste exterior
    draw_wall_rect(-18.00 - W, 13.00, -15.80, 13.00 + W) # Muro norte sobre descanso exterior
    draw_closed_door_h(13.00, -15.80, -15.00, label="") # Puerta norte 1 cerrada
    draw_wall_rect(-15.00, 13.00, -14.90, 13.00 + W) # Mocheta intermedia entre las 2 puertas
    draw_closed_door_h(13.00, -14.90, -14.10, label="") # Puerta norte 2 cerrada

    # Muro norte de Pasillo 2 hacia el patio central (de X = -14.10 a X = 0.00):
    draw_wall_rect(-14.10, 0.00, 0.00, W)

    # Pasillo Principal: Muro Oeste con Puerta Cerrada frente a Coordinación:
    draw_wall_rect(-20.00 - W, -5.80, -20.00, -1.00) # Muro oeste continuo desde Jefatura
    draw_closed_door_v(-20.00, -1.00, -0.10, label="")
    draw_wall_rect(-20.00 - W, -0.10, -20.00, 0.00) # Mocheta superior en esquina con Coordinación

    # Jefatura (Zona 3) - Muro ciego sur
    draw_wall_rect(-20.00, -5.80 - W, -18.00, -5.80)
    draw_wall_rect(-18.00, -5.80 - W, -18.00 + W, -3.00 - W) # Muro este
    draw_wall_rect(-20.00, -3.00 - W, -19.60, -3.00)
    draw_door(-19.60, -3.00, size=0.85, hinge='left', open_dir='down', orientation='h')
    
    # Muro continuo norte que une Jefatura y Baño frente a Pasillo Principal:
    draw_wall_rect(-18.75, -3.00 - W, -16.20, -3.00)

    # Baño (Zona 4) - Muro ciego sur y nueva distribución sanitaria
    draw_wall_rect(-16.50 - W, -5.80 - W, -16.50, -3.00) # Muro oeste
    draw_wall_rect(-16.50, -5.80 - W, -14.60, -5.80) # Muro sur ciego
    draw_wall_rect(-14.60, -5.80 - W, -14.60 + W, -3.00) # Muro este

    # Muro norte del baño y puerta de acceso reubicada a la derecha:
    draw_wall_rect(-16.50, -3.00 - W, -15.50, -3.00) # Muro norte sobre la ducha
    draw_door(-15.50, -3.00 - W, size=0.80, hinge='left', open_dir='down', orientation='h')
    draw_wall_rect(-14.70, -3.00 - W, -14.60, -3.00) # Mocheta este de puerta

    # Artefactos Sanitarios de Zona 4 (Baño):
    # 1. Ducha (Esquina Noroeste, 1.00m x 1.20m):
    sh_x1, sh_x2 = -16.50, -15.50
    sh_y1, sh_y2 = -4.35, -3.00 - W
    ax_plan.add_patch(patches.Rectangle((sh_x1, sh_y1), sh_x2 - sh_x1, sh_y2 - sh_y1,
                                        facecolor='#F8FAFC', edgecolor='#94A3B8', linewidth=0.8, zorder=4))
    ax_plan.plot([sh_x2, sh_x2], [sh_y1, sh_y2], color=c_wall_stroke, linewidth=1.8, zorder=6) # Mampara este
    ax_plan.plot([sh_x1, sh_x2], [sh_y1, sh_y1], color=c_wall_stroke, linewidth=1.8, zorder=6) # Brocal sur
    ax_plan.plot([sh_x1, sh_x2], [sh_y2, sh_y1], color='#CBD5E1', linewidth=0.6, linestyle=':', zorder=5) # Pendiente
    ax_plan.plot([sh_x1, sh_x2], [sh_y1, sh_y2], color='#CBD5E1', linewidth=0.6, linestyle=':', zorder=5)
    ax_plan.add_patch(patches.Circle((-16.00, -3.75), 0.05, facecolor='#64748B', edgecolor='#334155', linewidth=0.8, zorder=6))
    ax_plan.add_patch(patches.Wedge((-16.50, -3.75), 0.12, -45, 45, facecolor='#94A3B8', edgecolor='#334155', linewidth=0.7, zorder=6))

    # 2. Lavamanos (Muro Este, Y = -4.15):
    lav_x, lav_y = -14.60, -4.15
    ax_plan.add_patch(patches.Rectangle((lav_x - 0.42, lav_y - 0.23), 0.42, 0.46,
                                        facecolor='#FFFFFF', edgecolor='#334155', linewidth=1.1, zorder=6))
    ax_plan.add_patch(patches.Ellipse((lav_x - 0.22, lav_y), 0.28, 0.34,
                                      facecolor='#F1F5F9', edgecolor='#64748B', linewidth=0.9, zorder=7))
    ax_plan.add_patch(patches.Circle((lav_x - 0.07, lav_y), 0.03, facecolor='#334155', zorder=8))

    # 3. Poceta / Inodoro (Muro Este, Y = -5.20):
    wc_x, wc_y = -14.60, -5.20
    ax_plan.add_patch(patches.Rectangle((wc_x - 0.20, wc_y - 0.22), 0.20, 0.44,
                                        facecolor='#FFFFFF', edgecolor='#334155', linewidth=1.1, zorder=6))
    ax_plan.add_patch(patches.Ellipse((wc_x - 0.42, wc_y), 0.38, 0.34,
                                      facecolor='#FFFFFF', edgecolor='#334155', linewidth=1.1, zorder=6))
    ax_plan.add_patch(patches.Ellipse((wc_x - 0.42, wc_y), 0.26, 0.22,
                                      facecolor='#F1F5F9', edgecolor='#94A3B8', linewidth=0.8, zorder=7))

    # Vano libre entre Baño y Aula Alfa
    draw_wall_rect(-14.60, -3.00 - W, -13.95, -3.00)

    # Aula Alfa (Zona 6, X in [-13.95, -8.15])
    draw_wall_rect(-13.95 - W, -8.00 - W, -13.95, -3.00)
    draw_wall_rect(-13.95, -8.00 - W, -8.15, -8.00)
    draw_window(-13.00, -8.00 - W, -9.10, -8.00)
    draw_wall_rect(-13.95, -3.00 - W, -8.15, -3.00) # Muro norte continuo ciego a Pasillo 2
    # Muro divisorio este con pasillo de acceso:
    draw_wall_rect(-8.15 - W, -8.00 - W, -8.15, -5.35)
    draw_door(-8.15, -5.35, size=0.85, hinge='bottom', open_dir='left', orientation='v') # Puerta bate a Alfa
    draw_wall_rect(-8.15 - W, -4.50, -8.15, -3.00)

    # Pasillo de Acceso entre Aulas (X in [-8.15, -6.65]):
    draw_wall_rect(-8.15, -3.00 - W, -7.80, -3.00)
    draw_door(-7.80, -3.00, size=0.85, hinge='left', open_dir='down', orientation='h') # Puerta desde Pasillo 2
    draw_wall_rect(-6.95, -3.00 - W, -6.65, -3.00)
    draw_wall_rect(-8.15, -8.00 - W, -6.65, -8.00)
    draw_window(-7.80, -8.00 - W, -7.00, -8.00)

    # Aula Bravo (Zona 7, X in [-6.65, 0.00])
    draw_wall_rect(-6.65, -3.00 - W, 0.00, -3.00) # Muro norte continuo ciego a Pasillo 2
    draw_wall_rect(-6.65, -8.00 - W, 0.00, -8.00)
    draw_window(-5.70, -8.00 - W, -1.00, -8.00)
    # Muro divisorio oeste con pasillo de acceso:
    draw_wall_rect(-6.65, -8.00 - W, -6.65 + W, -6.85)
    draw_door(-6.65, -6.85, size=0.85, hinge='bottom', open_dir='right', orientation='v') # Puerta bate a Bravo
    draw_wall_rect(-6.65, -6.00, -6.65 + W, -3.00)
    # Muro este compartido con Escalera 1:
    draw_wall_rect(0.00 - W, -8.00 - W, 0.00, -3.00)

    # Conexión Pasillo 2 hacia el este
    draw_wall_rect(3.00, -3.00 - W, 9.40 + W, -3.00)
    draw_wall_rect(9.40, -3.00 - W, 9.40 + W, 0.00)

    # Puerta Doble de Acceso a Pasillo Torre Antigua (Zona 12)
    draw_double_door(0.00, 2.85, y_bot=0.00, leaf_size=1.40)

    # Aula Charlie (Zona 8)
    draw_wall_rect(3.00, 3.60, 9.40 + W, 3.60 + W)
    draw_wall_rect(9.40, 0.00, 9.40 + W, 3.60 + W)
    draw_wall_rect(3.00 - W, -W, 3.00, 3.60)
    draw_door(3.00, 0.00, size=0.90, hinge='left', open_dir='up', orientation='h')
    draw_wall_rect(3.90, 0.00 - W, 9.40 + W, 0.00)

    # Partición con Puerta hacia Área Clausurada en X = 4.80:
    draw_wall_rect(4.80 - W, -3.00, 4.80, -0.90) # Muro continuo
    draw_closed_door_v(4.80, -0.90, 0.00, label="") # Puerta de acceso cerrada a área clausurada

    # Descanso 1 (Zona 13) y Área Rayada
    draw_wall_rect(9.40, 3.60, 9.40 + W, 10.15)
    draw_wall_rect(6.20, 3.60, 6.20 + W, 10.15)
    draw_wall_rect(3.00, 10.15, 9.40 + W, 10.15 + W)

    # Depósitos (Zona 9)
    draw_wall_rect(7.30, 10.15, 7.30 + W, 15.55 + W)
    draw_wall_rect(3.00, 15.55, 7.30 + W, 15.55 + W)
    draw_wall_rect(3.00, 12.85 - W/2, 7.30, 12.85 + W/2)
    draw_wall_rect(3.00 - W, 10.15, 3.00, 10.60)
    draw_door(3.00, 10.60, size=0.85, hinge='bottom', open_dir='right', orientation='v')
    draw_wall_rect(3.00 - W, 11.45, 3.00, 13.30)
    draw_door(3.00, 13.30, size=0.85, hinge='bottom', open_dir='right', orientation='v')
    draw_wall_rect(3.00 - W, 14.15, 3.00, 15.55)

    # Escalera a Torre Antigua
    draw_wall_rect(6.70, 15.55, 6.70 + W, 19.05)

    # Aula Delta (Zona 10)
    draw_wall_rect(3.00, 19.05 - W, 6.70 + W, 19.05) # Muro sur compartido con Escalera
    draw_wall_rect(6.70, 19.05 - W, 6.70 + W, 23.00 + W) # Muro este exterior
    draw_wall_rect(3.00, 23.00, 6.70 + W, 23.00 + W) # Muro norte

    # Aula Eco (Zona 11)
    draw_wall_rect(-14.00 - W, 17.90, -14.00, 23.00 + W) # Muro oeste exterior
    draw_wall_rect(-14.00 - W, 23.00, 0.00, 23.00 + W) # Muro norte
    draw_wall_rect(-14.00, 17.90 - W, 0.00, 17.90) # Muro sur sobre Balcón (Zona 14)

    # Remate norte del pasillo proyectado (Vestíbulo Aulas 10 y 11 con Puerta Cerrada a Torre Antigua):
    draw_wall_rect(0.00 - W, y_vest_top, 0.90, y_vest_top + W)
    draw_closed_door_h(y_vest_top, 0.90, 2.10, label="")
    draw_wall_rect(2.10, y_vest_top, 3.00 + W, y_vest_top + W)
    draw_wall_rect(0.00 - W, 23.00, 0.00, y_vest_top) # Extensión muro oeste
    draw_wall_rect(3.00, 23.00, 3.00 + W, y_vest_top) # Extensión muro este

    # Puertas de Aulas 10 y 11 en el vestíbulo norte:
    # Puerta Aula Eco (11) a la izquierda (bate hacia adentro de Aula 11):
    draw_wall_rect(0.00 - W, 22.20, 0.00, 23.00)
    draw_door(0.00, 22.20, size=0.90, hinge='top', open_dir='left', orientation='v')
    draw_wall_rect(0.00 - W, 17.90, 0.00, 21.30)

    # Puerta Aula Delta (10) a la derecha (reubicada abajo según corrección en rojo):
    draw_wall_rect(3.00, 21.30, 3.00 + W, 23.00)
    draw_door(3.00, 20.40, size=0.90, hinge='bottom', open_dir='right', orientation='v')
    draw_wall_rect(3.00, 19.05 - W, 3.00 + W, 20.40)

    # Mochetas sólidas y Puerta de Doble Hoja en Pasillo 12 (alineadas con escalera en Y=19.05):
    draw_wall_rect(0.00, 19.05 - W, 0.40, 19.05) # Mocheta izquierda sólida
    draw_wall_rect(2.60, 19.05 - W, 3.00, 19.05) # Mocheta derecha sólida
    draw_double_door(0.40, 2.60, y_bot=19.05, leaf_size=1.10)

    # Zona 14 (Área de Descanso 2 / Balcón cerrado con muros arquitectónicos)
    # Muro sur sobre patio central:
    draw_wall_rect(-14.10 - W, 15.90 - W, 0.00, 15.90)
    # Muro oeste exterior:
    draw_wall_rect(-14.10 - W, 15.90 - W, -14.10, 17.90)
    # Muro norte (remate al oeste de Aula Eco):
    draw_wall_rect(-14.10 - W, 17.90 - W, -14.00, 17.90)

    # Muro Oeste Pasillo 12 hacia patio central
    draw_wall_rect(0.00 - W, 0.00, 0.00, 15.90)

    # =============================================================
    # RÓTULOS DE IDENTIFICACIÓN DE ZONAS (TEXTO ARQUITECTÓNICO LIMPIO)
    # =============================================================
    # 1. Escalera Principal de Entrada (adosada a Aula Bravo)
    ax_plan.text(2.25, -5.50, "1. ESCALERA\nPRINCIPAL",
                 ha='center', va='center', fontsize=5.0, fontweight='heavy', color='#111111',
                 bbox=dict(boxstyle='square,pad=0.25', facecolor='#FFFFFF', edgecolor='none', alpha=1.0),
                 zorder=10)

    # 2. Pasillo Principal
    ax_plan.text(-8.00, -1.50, "2. PASILLO PRINCIPAL",
                 ha='center', va='center', fontsize=9.0, fontweight='heavy', color='#0B2847', zorder=10)

    # 3. Jefatura de Núcleo
    ax_plan.text(-19.00, -4.40, "3. JEFATURA",
                 ha='center', va='center', fontsize=5.6, fontweight='heavy', color='#111111', zorder=10)

    # 4. Baño de Uso Múltiple
    ax_plan.text(-15.65, -4.80, "4. BAÑO",
                 ha='center', va='center', fontsize=6.2, fontweight='heavy', color='#111111', zorder=10)

    # 5. Coordinación Académica
    ax_plan.text(-17.75, 1.70, "5. COORDINACIÓN\nACADÉMICA",
                 ha='center', va='center', fontsize=8.8, fontweight='heavy', color='#111111', zorder=10)



    # 6. Aula Alfa
    ax_plan.text(-11.05, -5.50, "6. AULA ALFA",
                 ha='center', va='center', fontsize=9.2, fontweight='heavy', color='#0B2847', zorder=10)

    # Pasillo de acceso entre salones 6 y 7
    ax_plan.text(-7.40, -5.50, "PASILLO\nACCESO",
                 ha='center', va='center', rotation=90, fontsize=6.2, fontweight='bold', color='#666666', zorder=10)

    # 7. Aula Bravo
    ax_plan.text(-3.32, -5.50, "7. AULA BRAVO",
                 ha='center', va='center', fontsize=9.2, fontweight='heavy', color='#0B2847', zorder=10)

    # 8. Aula Charlie
    ax_plan.text(6.20, 1.60, "8. AULA CHARLIE",
                 ha='center', va='center', fontsize=9.0, fontweight='heavy', color='#0B2847', zorder=10)

    # Espacio 16: Área Clausurada / Sin Acceso (Solo rallado técnico, sin textos)

    # 9. Depósitos 1 y 2
    ax_plan.text(5.15, 14.10, "DEPÓSITO 2", ha='center', va='center', fontsize=7.5, fontweight='bold', color='#444444', zorder=10)
    ax_plan.text(5.15, 11.50, "9. DEPÓSITO 1", ha='center', va='center', fontsize=7.5, fontweight='bold', color='#444444', zorder=10)

    # 10. Aula Delta
    ax_plan.text(4.85, 21.80, "10. AULA DELTA",
                 ha='center', va='center', fontsize=8.5, fontweight='heavy', color='#0B2847', zorder=10)

    # 11. Aula Eco
    ax_plan.text(-7.00, 20.45, "11. AULA ECO",
                 ha='center', va='center', fontsize=9.0, fontweight='heavy', color='#0B2847', zorder=10)

    # 12. Pasillo a Torre Antigua (vertical)
    ax_plan.text(1.50, 7.50, "12. PASILLO A TORRE ANTIGUA",
                 ha='center', va='center', rotation=90, fontsize=8.8, fontweight='heavy', color='#0B2847', zorder=10)

    # 13. Área de Descanso 1
    ax_plan.text(4.45, 6.85, "13. DESCANSO 1",
                 ha='center', va='center', fontsize=6.8, fontweight='heavy', color='#333333', zorder=10)

    # 14. Área de Descanso 2 (Balcón)
    ax_plan.text(-7.05, 16.90, "14. ÁREA DE DESCANSO 2",
                 ha='center', va='center', fontsize=8.8, fontweight='heavy', color='#333333', zorder=10)

    # =============================================================
    # COTAS TÉCNICAS RIGUROSAS
    # =============================================================
    # 1. Cotas de Aulas Alfa y Bravo y Escalera 1 (Fachada Sur exterior)
    draw_dim_h(-13.95, -8.15, -9.00, "5,80 m", offset=-0.25, proj_y=-8.00)
    draw_dim_h(-6.65, 0.00, -9.00, "6,65 m", offset=-0.25, proj_y=-8.00)
    draw_dim_h(0.00, 3.00, -9.00, "3,00 m", offset=-0.25, proj_y=-8.00)
    draw_dim_v(3.85, -8.00, -3.00, "5,00 m", offset=-0.25, proj_x=3.00)

    # 2. Cotas de Jefatura y Baño
    draw_dim_h(-20.00, -18.00, -6.60, "2,00 m", offset=-0.25, proj_y=-5.80)
    draw_dim_h(-16.50, -14.60, -6.60, "1,90 m", offset=-0.25, proj_y=-5.80)
    draw_dim_v(-20.80, -5.80, -3.00, "2,80 m", offset=0.25, proj_x=-20.00)

    # 3. Ancho de Pasillo Principal (Fachada Oeste exterior)
    draw_dim_v(-20.80, -3.00, 0.00, "3,00 m", offset=0.25, proj_x=-20.00)

    # 4. Cotas de Coordinación Académica y Área de Descanso 3 (Sin Techo)
    draw_dim_h(-20.00, -15.50, 3.60, "4,50 m", offset=-0.25, proj_y=4.00)
    draw_dim_v(-20.80, 0.00, 4.00, "4,00 m", offset=0.25, proj_x=-20.00)
    draw_dim_h(-18.00, -14.10, 14.30, "3,90 m", offset=0.25, proj_y=13.00)
    draw_dim_v(-18.50, 4.00, 13.00, "9,00 m", offset=0.25, proj_x=-18.00)

    # 5. Cotas de Aula Charlie y Descanso 4 (Sin Techo)
    draw_dim_h(3.00, 9.40, 3.20, "6,40 m", offset=-0.25, proj_y=3.60)
    draw_dim_v(10.40, 0.00, 3.60, "3,60 m", offset=-0.25, proj_x=9.40)
    draw_dim_h(4.80, 9.40, -3.70, "4,60 m", offset=-0.25, proj_y=-3.00)
    draw_dim_v(10.40, -3.00, 0.00, "3,00 m", offset=-0.25, proj_x=9.40)

    # 6. Cotas de Descanso 1 (Zona 13)
    draw_dim_h(3.00, 6.20, 3.85, "3,20 m", offset=0.20, proj_y=3.60)
    draw_dim_v(10.40, 3.60, 10.15, "6,55 m", offset=-0.25, proj_x=9.40)

    # 7. Cotas de Depósitos (Zona 9)
    draw_dim_h(3.00, 7.30, 15.20, "4,30 m", offset=-0.20, proj_y=15.55)
    draw_dim_v(8.30, 10.15, 15.55, "5,40 m", offset=-0.25, proj_x=7.30)

    # 8. Cotas de Aula Delta (Zona 10)
    draw_dim_h(3.00, 6.70, 25.00, "3,70 m", offset=0.25, proj_y=23.00)
    draw_dim_v(7.70, 19.05, 23.00, "3,95 m", offset=-0.25, proj_x=6.70)

    # 9. Cotas de Aula Eco (Zona 11) y Pasillo a Torre Antigua (Fachada Norte exterior continua)
    draw_dim_h(-14.00, 0.00, 25.00, "14,00 m", offset=0.25, proj_y=23.00)
    draw_dim_h(0.00, 3.00, 25.00, "3,00 m", offset=0.25, proj_y=y_vest_top)
    draw_dim_v(-14.90, 17.90, 23.00, "5,10 m", offset=0.25, proj_x=-14.00)

    # 10. Cotas de Área de Descanso 2 (Zona 14)
    draw_dim_h(-14.10, 0.00, 15.10, "14,10 m", offset=-0.25, proj_y=15.90)
    draw_dim_v(-14.90, 15.90, 17.90, "2,00 m", offset=0.25, proj_x=-14.10)

    # Guardar entregables oficiales
    plt.savefig(str(PDF_FINAL), format='pdf', bbox_inches='tight', dpi=300)
    plt.savefig(str(PREVIEW_PNG), format='png', bbox_inches='tight', dpi=200)
    plt.close()

    print("Lámina de Planta Alta exportada con éxito:")
    print(f"PDF: {PDF_FINAL}")
    print(f"PNG: {PREVIEW_PNG}")

if __name__ == "__main__":
    render_sheet()
