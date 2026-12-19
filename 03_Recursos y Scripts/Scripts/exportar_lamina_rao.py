"""
Script oficial de generación y exportación de la Lámina Arquitectónica Oficial IUAC:
PLANOS RAO (ÁREAS RECUPERADAS Y OCUPADAS DEL NÚCLEO ORIENTE)
Aeropuerto Internacional G/D José Antonio Anzoátegui

Genera:
1. PDF Oficial: 01_Entregables y Finales/Planos_IUAC_Distribucion_General_RAO.pdf
2. Preview PNG: 03_Recursos y Scripts/Recursos/preview_rao.png
"""

from pathlib import Path
import math
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import matplotlib.image as mpimg
import matplotlib.patheffects as path_effects

# Rutas del proyecto
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent.parent
DELIVERABLES_DIR = PROJECT_DIR / "01_Entregables y Finales"
CAD_DIR = PROJECT_DIR / "02_Editables y CAD"
RESOURCES_DIR = PROJECT_DIR / "03_Recursos y Scripts" / "Recursos"
LOGO_PATH = RESOURCES_DIR / "logo_iuac.png"

PDF_FINAL = DELIVERABLES_DIR / "Planos_IUAC_Distribucion_General_RAO.pdf"
PREVIEW_PNG = RESOURCES_DIR / "preview_rao.png"

def render_rao_sheet():
    # Lienzo apaisado oficial de alta resolución técnica (A3 / Tabloid expandido)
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
    # 1. ENCABEZADO INSTITUCIONAL SUPERIOR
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
    ax_sheet.text(text_x, 1365, "PLANTA BAJA — LEVANTAMIENTO ARQUITECTÓNICO OFICIAL (RAO)",
                  fontsize=13.5, fontweight='bold', color='#444444', va='baseline')

    # -------------------------------------------------------------
    # 2. COLUMNA IZQUIERDA: LEYENDA DE ZONAS (16 ZONAS COMPLETAS)
    # -------------------------------------------------------------
    ax_sheet.text(265, 1320, "LEYENDA DE ZONAS",
                  fontsize=19.5, fontweight='bold', color='#0B2847', ha='center', va='baseline')
    ax_sheet.plot([45, 485], [1302, 1302], color='#0B2847', linewidth=2.2)

    zonas_info = [
        ("1", "Recepción Principal", "8.00m x 4.50m", "36.00 m²", False),
        ("2", "Cafetería", "2.50m x 4.00m", "10.00 m²", False),
        ("3", "Coordinación Académica", "7.50m x 6.00m", "45.00 m²", False),
        ("4", "Aula Foxtrot", "7.50m x 3.50m", "26.25 m²", False),
        ("5", "Secretaría de Jefatura", "4.00m x 2.75m", "11.00 m²", False),
        ("6", "Jefatura", "4.00m x 3.00m", "12.00 m²", False),
        ("7", "Aula Hotel", "2.00m x 5.00m", "10.00 m²", False),
        ("8", "Aula Golf", "6.00m x 6.50m", "39.00 m²", False),
        ("9", "Aula Mike", "6.00m x 5.00m", "30.00 m²", False),
        ("10", "Aula India", "9.00m x 4.00m", "36.00 m²", False),
        ("11", "Baños (Damas y Caballeros)", "6.50m x 4.50m", "29.25 m²", False),
        ("12", "Aula Juliett", "6.50m x 4.00m", "26.00 m²", False),
        ("13", "Aula Kilo", "7.00m x 10.00m", "70.00 m²", False),
        ("14", "Aula Lima", "6.50m x 8.00m", "52.00 m²", False),
        ("15", "Cuarto de Servicio", "1.50m x 2.00m", "3.00 m²", False),
        ("16", "Baño Norte (Duchas y Aseo)", "7.75m x 6.00m", "46.50 m²", False),
    ]

    curr_y = 1265
    y_step = 49.0
    for num, nombre, dims, sup, is_unroofed in zonas_info:
        bg_circle = '#E2E5E9' if is_unroofed else '#FFFFFF'
        c = patches.Circle((75, curr_y), 15.5, fill=True, facecolor=bg_circle, edgecolor='#111111', linewidth=1.5)
        ax_sheet.add_patch(c)
        ax_sheet.text(75, curr_y - 1, num, fontsize=12.0, fontweight='bold', color='#111111', ha='center', va='center')
        
        ax_sheet.text(104, curr_y + 5.0, nombre, fontsize=12.5, fontweight='bold', color='#111111', va='baseline')
        ax_sheet.text(104, curr_y - 10.5, f"{dims}  •  {sup}", fontsize=10.5, color='#444444', va='baseline')
        
        curr_y -= y_step

    # Resumen de Superficies al pie de la columna (Antiguo RAO + Recepción + Cafetería)
    box_y = curr_y - 14
    ax_sheet.text(265, box_y - 16, "RESUMEN DE SUPERFICIES", fontsize=14.5, fontweight='heavy', color='#0B2847', ha='center')
    ax_sheet.plot([45, 485], [box_y - 28, box_y - 28], color='#0B2847', linewidth=1.1)
    
    # Antiguo RAO
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 56), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 49, "Antiguo RAO:", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 49, "658.00 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    # Recepción
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 82), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 75, "Recepción:", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 75, "36.00 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    # Cafetería
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 108), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 101, "Cafetería:", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 101, "10.00 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    ax_sheet.plot([45, 485], [box_y - 120, box_y - 120], color='#0B2847', linewidth=1.2)
    ax_sheet.text(55, box_y - 140, "ÁREA TOTAL:", fontsize=12.5, fontweight='heavy', color='#0B2847', va='center')
    ax_sheet.text(475, box_y - 140, "704.00 m²", fontsize=13.8, fontweight='heavy', color='#0B2847', ha='right', va='center')

    # -------------------------------------------------------------
    # 2.1 ELEMENTOS TÉCNICOS: ESCALA GRÁFICA Y DATOS DE LÁMINA (ESTÁNDAR COMEDOR)
    # -------------------------------------------------------------
    ax_sheet.text(50, 95, "ESCALA: 1:100  |  ACOTADO EN METROS", fontsize=11.5, color='#444444', fontweight='semibold')
    
    # Barra de escala gráfica técnica (0, 1m, 2m, 3m, 5m)
    sb_x = 50
    sb_y = 66
    sb_w = 40  # 1m = 40pt
    # Tramos alternos azul marino y blanco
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
    # 3. PLANO ARQUITECTÓNICO PRINCIPAL (SISTEMA DE COORDENADAS)
    # -------------------------------------------------------------
    ax_plan = fig.add_axes([0.235, 0.0245, 0.745, 0.9271])
    ax_plan.set_aspect('equal')

    # Límites del plano en metros:
    ax_plan.set_xlim(-2.70, 37.30)
    ax_plan.set_ylim(-3.50, 37.20)
    ax_plan.axis('off')

    c_wall_stroke = '#1A2530'     # Trazo perimetral oscuro arquitectónico (idéntico a los demás planos IUAC)
    c_wall_fill = '#E5E9EC'       # Gris arquitectónico suave para muros (idéntico a los demás planos IUAC)
    c_wall_color = c_wall_stroke  # Para mochetas y remates de vanos
    c_semimuro_stroke = '#1A2530' # Trazo perimetral para semimuros
    c_semimuro_fill = '#E5E9EC'   # Relleno arquitectónico suave para semimuros
    c_semimuro_color = c_semimuro_fill
    c_door = '#111111'            # Puertas en trazo negro/antracita limpio
    w_line = 1.35                 # Grosor reglamentario de línea de muros
    w_line_semi = 1.15            # Grosor de línea de semimuros
    c_dim = '#222222'
    c_corridor = '#FAFBFC'
    c_indoor = '#FFFFFF'

    # --- Patios y Circulaciones (Fondos) ---
    # Patios exteriores y recintos anexos achurados
    ax_plan.add_patch(patches.Rectangle((0, 4.5), 3.5, 7.0, facecolor='#F4F5F7', hatch='///', edgecolor='#888888', linewidth=0.8, zorder=1))
    ax_plan.add_patch(patches.Rectangle((3.50, 23.5), 12.00, 3.5, facecolor='#F4F5F7', hatch='///', edgecolor='#888888', linewidth=0.8, zorder=1))
    # Etiquetas en recintos especiales
    txt_cma = ax_plan.text(1.75, 8.0, "CMA", fontsize=9.0, fontweight='heavy', color='#0B2847', ha='center', va='center', zorder=12)
    txt_cma.set_path_effects([path_effects.withStroke(linewidth=3.5, foreground='#F4F5F7')])
    txt_inac = ax_plan.text(4.35, 25.25, "INAC", fontsize=8.2, fontweight='heavy', color='#0B2847', ha='center', va='center', zorder=12)
    txt_inac.set_path_effects([path_effects.withStroke(linewidth=3.5, foreground='#F4F5F7')])

    # Circulaciones y pasillos
    ax_plan.add_patch(patches.Rectangle((3.5, 4.5), 4.5, 14.5, facecolor=c_corridor, edgecolor='none', zorder=1)) # Vestíbulo vertical
    ax_plan.add_patch(patches.Rectangle((0, 19.0), 3.5, 1.5, facecolor=c_corridor, edgecolor='none', zorder=1))   # Paso cafetería
    ax_plan.add_patch(patches.Rectangle((8.0, 14.5), 21.50, 3.0, facecolor=c_corridor, edgecolor='none', zorder=1)) # Pasillo central (hasta Servicio en 29.50)
    ax_plan.add_patch(patches.Rectangle((15.5, 9.5), 7.5, 5.0, facecolor=c_corridor, edgecolor='none', zorder=1))   # Paso a baños (7.50 m)
    ax_plan.add_patch(patches.Rectangle((12.0, 6.5), 14.00, 3.5, facecolor=c_corridor, edgecolor='none', zorder=1)) # Circulación abierta sur (14.00 m)
    # Corredor L de Kilo (2.00 m x 11.00 m + 7.00 m x 1.00 m)
    ax_plan.add_patch(patches.Rectangle((15.5, 17.5), 2.00, 11.0, facecolor=c_corridor, edgecolor='none', zorder=1))
    ax_plan.add_patch(patches.Rectangle((15.5, 27.5), 9.00, 1.0, facecolor=c_corridor, edgecolor='none', zorder=1))

    # Recintos interiores
    ax_plan.add_patch(patches.Rectangle((0, 0), 8.0, 4.5, facecolor=c_indoor, edgecolor='none', zorder=1))
    ax_plan.add_patch(patches.Rectangle((0, 11.5), 3.5, 7.5, facecolor='#F4F5F7', hatch='///', edgecolor='#888888', linewidth=0.8, zorder=1))
    ax_plan.add_patch(patches.Rectangle((0, 20.5), 2.5, 4.0, facecolor=c_indoor, edgecolor='none', zorder=1))
    ax_plan.add_patch(patches.Rectangle((8.0, 17.5), 7.5, 6.0, facecolor=c_indoor, edgecolor='none', zorder=1))
    ax_plan.add_patch(patches.Rectangle((8.0, 11.0), 7.5, 3.5, facecolor=c_indoor, edgecolor='none', zorder=1))
    ax_plan.add_patch(patches.Rectangle((8.0, 8.25), 4.0, 2.75, facecolor=c_indoor, edgecolor='none', zorder=1))
    ax_plan.add_patch(patches.Rectangle((8.0, 5.0), 4.0, 3.25, facecolor=c_indoor, edgecolor='none', zorder=1))
    # Aulas sur (Hotel 2x5 en y=1.5..6.5; Golf 6x6.5 en y=0..6.5; Mike 6x5 horizontal en y=1.5..6.5 hasta x=26.0)
    ax_plan.add_patch(patches.Rectangle((12.0, 1.5), 2.0, 5.0, facecolor=c_indoor, edgecolor='none', zorder=1))  # Hotel
    ax_plan.add_patch(patches.Rectangle((14.0, 0.0), 6.0, 6.5, facecolor=c_indoor, edgecolor='none', zorder=1))  # Golf
    ax_plan.add_patch(patches.Rectangle((20.0, 1.5), 6.0, 5.0, facecolor=c_indoor, edgecolor='none', zorder=1))  # Mike
    # Ala derecha (India 9x4; Baños 6.5x4.5; Juliett 6.5x4; Kilo 6x10; Lima 6.5x8; Serv 1.5x2; Baño Norte 7.75x6.00 = 46.50 m²)
    ax_plan.add_patch(patches.Rectangle((26.00, 6.0), 9.0, 4.0, facecolor=c_indoor, edgecolor='none', zorder=1))  # India
    ax_plan.add_patch(patches.Rectangle((23.00, 10.0), 6.5, 4.5, facecolor=c_indoor, edgecolor='none', zorder=1)) # Baños D/C
    ax_plan.add_patch(patches.Rectangle((24.50, 17.5), 6.5, 4.0, facecolor=c_indoor, edgecolor='none', zorder=1)) # Juliett
    ax_plan.add_patch(patches.Rectangle((17.50, 17.5), 7.0, 10.0, facecolor=c_indoor, edgecolor='none', zorder=1)) # Kilo
    ax_plan.add_patch(patches.Rectangle((24.50, 20.5), 6.5, 8.0, facecolor=c_indoor, edgecolor='none', zorder=1)) # Lima
    ax_plan.add_patch(patches.Rectangle((29.50, 14.5), 1.5, 2.0, facecolor=c_indoor, edgecolor='none', zorder=1)) # Servicio
    ax_plan.add_patch(patches.Rectangle((18.00, 28.5), 7.75, 6.0, facecolor=c_indoor, edgecolor='none', zorder=1)) # Baño Norte (7.75x6.00 = 46.50 m²)
    ax_plan.add_patch(patches.Rectangle((21.25, 28.5), 1.25, 2.3, facecolor=c_corridor, edgecolor='none', zorder=2)) # Pasillo distribuidor Baño Norte

    # --- Funciones de Trazado Arquitectónico con Grosor Reglamentario ---

    cad_lines = []
    cad_texts = []

    def draw_wall(x1, y1, x2, y2, t=0.15, ext1=True, ext2=True, color=None, stroke_color=None, lw=None, layer="MUROS"):
        if color is None:
            color = c_wall_fill
        if stroke_color is None:
            stroke_color = c_wall_stroke
        if lw is None:
            lw = w_line
            
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 1e-6:
            return
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux # Vector unitario perpendicular
        
        e1 = (t / 2.0) if ext1 else 0.0
        e2 = (t / 2.0) if ext2 else 0.0
        
        p1 = (x1 - e1*ux + nx*t/2.0, y1 - e1*uy + ny*t/2.0)
        p2 = (x2 + e2*ux + nx*t/2.0, y2 + e2*uy + ny*t/2.0)
        p3 = (x2 + e2*ux - nx*t/2.0, y2 + e2*uy - ny*t/2.0)
        p4 = (x1 - e1*ux - nx*t/2.0, y1 - e1*uy - ny*t/2.0)
        
        # Muro idéntico al estándar oficial de los demás planos IUAC (relleno gris arquitectónico + borde oscuro)
        poly = patches.Polygon([p1, p2, p3, p4], facecolor=color, edgecolor=stroke_color, linewidth=lw, zorder=5)
        ax_plan.add_patch(poly)
        
        # Líneas para CAD DXF (bifilar con mochetas de cierre)
        cad_lines.append((p1, p2, layer))
        cad_lines.append((p4, p3, layer))
        if not ext1:
            cad_lines.append((p4, p1, layer))
        if not ext2:
            cad_lines.append((p3, p2, layer))

    def draw_semimuro(x1, y1, x2, y2, t=0.10, ext1=True, ext2=True):
        draw_wall(x1, y1, x2, y2, t=t, ext1=ext1, ext2=ext2, color=c_semimuro_fill, stroke_color=c_semimuro_stroke, lw=w_line_semi, layer="SEMIMUROS")

    def draw_door(hx, hy, size=0.90, hinge='left', open_dir='down', orientation='h'):
        if orientation == 'h':
            if open_dir == 'down':
                ax_plan.plot([hx, hx], [hy, hy - size], color=c_door, linewidth=1.4, zorder=8)
                t1 = 270 if hinge == 'left' else 180
                t2 = 360 if hinge == 'left' else 270
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=t1, theta2=t2, color=c_door, linestyle='--', linewidth=1.1, zorder=8)
                cad_lines.append(((hx, hy), (hx, hy - size), "PUERTAS"))
            else:
                ax_plan.plot([hx, hx], [hy, hy + size], color=c_door, linewidth=1.4, zorder=8)
                t1 = 0 if hinge == 'left' else 90
                t2 = 90 if hinge == 'left' else 180
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=t1, theta2=t2, color=c_door, linestyle='--', linewidth=1.1, zorder=8)
                cad_lines.append(((hx, hy), (hx, hy + size), "PUERTAS"))
            ax_plan.add_patch(arc)
        else:
            if open_dir == 'left':
                ax_plan.plot([hx, hx - size], [hy, hy], color=c_door, linewidth=1.4, zorder=8)
                t1 = 90 if hinge == 'bottom' else 180
                t2 = 180 if hinge == 'bottom' else 270
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=t1, theta2=t2, color=c_door, linestyle='--', linewidth=1.1, zorder=8)
                cad_lines.append(((hx, hy), (hx - size, hy), "PUERTAS"))
            else:
                ax_plan.plot([hx, hx + size], [hy, hy], color=c_door, linewidth=1.4, zorder=8)
                t1 = 0 if hinge == 'bottom' else 270
                t2 = 90 if hinge == 'bottom' else 360
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=t1, theta2=t2, color=c_door, linestyle='--', linewidth=1.1, zorder=8)
                cad_lines.append(((hx, hy), (hx + size, hy), "PUERTAS"))
            ax_plan.add_patch(arc)

    def draw_closed_door_h(x1, x2, y, t=0.15, layer="PUERTAS"):
        """Dibuja puerta cerrada en muro horizontal con mochetas, marco y hoja cerrada"""
        xmin, xmax = min(x1, x2), max(x1, x2)
        y_bot = y - t/2.0
        y_top = y + t/2.0
        
        # Mochetas laterales del vano
        ax_plan.plot([xmin, xmin], [y_bot, y_top], color=c_wall_stroke, linewidth=1.3, zorder=6)
        ax_plan.plot([xmax, xmax], [y_bot, y_top], color=c_wall_stroke, linewidth=1.3, zorder=6)
        
        # Líneas de umbral
        ax_plan.plot([xmin, xmax], [y_bot, y_bot], color='#BDC3C7', linewidth=0.8, zorder=3)
        ax_plan.plot([xmin, xmax], [y_top, y_top], color='#BDC3C7', linewidth=0.8, zorder=3)
        
        # Marcos laterales (jambs)
        fw = 0.04
        fd = 0.06
        ax_plan.add_patch(patches.Rectangle((xmin, y - fd/2.0), fw, fd, facecolor='#2C3E50', edgecolor='none', zorder=7))
        ax_plan.add_patch(patches.Rectangle((xmax - fw, y - fd/2.0), fw, fd, facecolor='#2C3E50', edgecolor='none', zorder=7))
        
        # Hoja cerrada de la puerta (blanco con borde oscuro)
        leaf_thick = 0.04
        ax_plan.add_patch(patches.Rectangle((xmin + fw, y - leaf_thick/2.0), (xmax - xmin) - 2*fw, leaf_thick,
                                            facecolor='#FFFFFF', edgecolor=c_door, linewidth=1.3, zorder=8))
        
        # CAD DXF
        cad_lines.append(((xmin, y_bot), (xmin, y_top), "MUROS"))
        cad_lines.append(((xmax, y_bot), (xmax, y_top), "MUROS"))
        cad_lines.append(((xmin + fw, y), (xmax - fw, y), layer))

    def draw_closed_door_v(y1, y2, x, t=0.15, layer="PUERTAS"):
        """Dibuja puerta cerrada en muro vertical con mochetas, marco y hoja cerrada"""
        ymin, ymax = min(y1, y2), max(y1, y2)
        x_left = x - t/2.0
        x_right = x + t/2.0

        # Mochetas del vano
        ax_plan.plot([x_left, x_right], [ymin, ymin], color=c_wall_stroke, linewidth=1.3, zorder=6)
        ax_plan.plot([x_left, x_right], [ymax, ymax], color=c_wall_stroke, linewidth=1.3, zorder=6)

        # Líneas de umbral
        ax_plan.plot([x_left, x_left], [ymin, ymax], color='#BDC3C7', linewidth=0.8, zorder=3)
        ax_plan.plot([x_right, x_right], [ymin, ymax], color='#BDC3C7', linewidth=0.8, zorder=3)

        # Marcos (jambs)
        fw = 0.04
        fd = 0.06
        ax_plan.add_patch(patches.Rectangle((x - fd/2.0, ymin), fd, fw, facecolor='#2C3E50', edgecolor='none', zorder=7))
        ax_plan.add_patch(patches.Rectangle((x - fd/2.0, ymax - fw), fd, fw, facecolor='#2C3E50', edgecolor='none', zorder=7))

        # Hoja cerrada de la puerta
        leaf_thick = 0.04
        ax_plan.add_patch(patches.Rectangle((x - leaf_thick/2.0, ymin + fw), leaf_thick, (ymax - ymin) - 2*fw,
                                            facecolor='#FFFFFF', edgecolor=c_door, linewidth=1.3, zorder=8))

        # CAD DXF
        cad_lines.append(((x_left, ymin), (x_right, ymin), "MUROS"))
        cad_lines.append(((x_left, ymax), (x_right, ymax), "MUROS"))
        cad_lines.append(((x, ymin + fw), (x, ymax - fw), layer))

    c_dim_ext = '#1A2530'      # Color para cotas perimétricas exteriores (definición estructural)
    c_dim_int = '#758A99'      # Tono gris azulado suave/discreto para cotas interiores
    c_dim_text = '#4A5568'     # Texto sutil y profesional para cotas interiores

    def draw_dim_h(x1, x2, y, text, offset=0.20, proj_y=None, is_ext=False):
        color = c_dim_ext if is_ext else c_dim_int
        text_color = c_dim_ext if is_ext else c_dim_text
        lw = 0.85 if is_ext else 0.55
        ts = 0.14 if is_ext else 0.08
        fsize = 8.2 if is_ext else 6.6
        fweight = 'bold' if is_ext else 'semibold'

        ax_plan.plot([x1, x2], [y, y], color=color, linewidth=lw, zorder=9)
        ax_plan.plot([x1 - ts, x1 + ts], [y - ts, y + ts], color=color, linewidth=lw*1.3, zorder=9)
        ax_plan.plot([x2 - ts, x2 + ts], [y - ts, y + ts], color=color, linewidth=lw*1.3, zorder=9)
        if proj_y is not None:
            ax_plan.plot([x1, x1], [proj_y, y - ts if y > proj_y else y + ts], color='#BDC3C7', linestyle=':', linewidth=0.5, zorder=2)
            ax_plan.plot([x2, x2], [proj_y, y - ts if y > proj_y else y + ts], color='#BDC3C7', linestyle=':', linewidth=0.5, zorder=2)
        if text:
            ax_plan.text((x1 + x2)/2, y + offset, text, ha='center', va='bottom' if offset > 0 else 'top',
                         fontsize=fsize, fontweight=fweight, color=text_color, zorder=12)

        # Registro CAD DXF (Cotas y Textos)
        cad_lines.append(((x1, y), (x2, y), "COTAS"))
        cad_lines.append(((x1 - ts, y - ts), (x1 + ts, y + ts), "COTAS"))
        cad_lines.append(((x2 - ts, y - ts), (x2 + ts, y + ts), "COTAS"))
        if text:
            clean_text = text.replace(" (ANCHO FACHADA SUR)", "").replace(" (LONGITUD OESTE)", "").replace(" (ANCHO SUPERIOR)", "").replace(" (LONGITUD ESTE)", "")
            cad_texts.append((clean_text, ((x1 + x2)/2, y + (offset if offset != 0 else 0.15)), 0.20 if not is_ext else 0.32, 0, "COTAS"))

        # Registro en CAD DXF (Cotas y Textos)
        if text:
            clean_text = text.replace(" (ANCHO FACHADA SUR)", "").replace(" (LONGITUD OESTE)", "").replace(" (ANCHO SUPERIOR)", "").replace(" (LONGITUD ESTE)", "")

    def draw_dim_v(x, y1, y2, text, offset=0.20, proj_x=None, is_ext=False):
        color = c_dim_ext if is_ext else c_dim_int
        text_color = c_dim_ext if is_ext else c_dim_text
        lw = 0.85 if is_ext else 0.55
        ts = 0.14 if is_ext else 0.08
        fsize = 8.2 if is_ext else 6.6
        fweight = 'bold' if is_ext else 'semibold'

        ax_plan.plot([x, x], [y1, y2], color=color, linewidth=lw, zorder=9)
        ax_plan.plot([x - ts, x + ts], [y1 - ts, y1 + ts], color=color, linewidth=lw*1.3, zorder=9)
        ax_plan.plot([x - ts, x + ts], [y2 - ts, y2 + ts], color=color, linewidth=lw*1.3, zorder=9)
        if proj_x is not None:
            ax_plan.plot([proj_x, x - ts if x > proj_x else x + ts], [y1, y1], color='#BDC3C7', linestyle=':', linewidth=0.5, zorder=2)
            ax_plan.plot([proj_x, x - ts if x > proj_x else x + ts], [y2, y2], color='#BDC3C7', linestyle=':', linewidth=0.5, zorder=2)
        if text:
            ax_plan.text(x - offset, (y1 + y2)/2, text, ha='center', va='center', rotation=90,
                         fontsize=fsize, fontweight=fweight, color=text_color, zorder=12)

        # Registro CAD DXF (Cotas y Textos)
        cad_lines.append(((x, y1), (x, y2), "COTAS"))
        cad_lines.append(((x - ts, y1 - ts), (x + ts, y1 + ts), "COTAS"))
        cad_lines.append(((x - ts, y2 - ts), (x + ts, y2 + ts), "COTAS"))
        if text:
            clean_text = text.replace(" (ANCHO FACHADA SUR)", "").replace(" (LONGITUD OESTE)", "").replace(" (ANCHO SUPERIOR)", "").replace(" (LONGITUD ESTE)", "")
            cad_texts.append((clean_text, (x - offset, (y1 + y2)/2), 0.20 if not is_ext else 0.32, 90, "COTAS"))

        # Registro en CAD DXF (Cotas y Textos)
        if text:
            clean_text = text.replace(" (ANCHO FACHADA SUR)", "").replace(" (LONGITUD OESTE)", "").replace(" (ANCHO SUPERIOR)", "").replace(" (LONGITUD ESTE)", "")

    # =============================================================
    # LÍNEAS ARQUITECTÓNICAS DE MUROS CON GROSOR REGLAMENTARIO
    # =============================================================
    # Fachada Oeste exterior continua (x=0, y=0 a 24.5)
    draw_wall(0, 0, 0, 24.5, ext1=True, ext2=True)
    
    # 1. RECEPCIÓN
    draw_wall(0, 0, 5.0, 0, ext1=True, ext2=False)   # Vano de puerta en 5.0 a 7.0
    draw_wall(7.0, 0, 8.0, 0, ext1=False, ext2=True)
    draw_wall(0, 4.5, 3.5, 4.5, ext1=True, ext2=True) # Muro norte Recepción bajo patio
    draw_wall(8.0, 0, 8.0, 5.0, ext1=True, ext2=True) # Muro este Recepción (separa de Ducto)
    # Puerta doble de entrada
    draw_door(5.0, 0, size=1.0, hinge='left', open_dir='up', orientation='h')
    draw_door(7.0, 0, size=1.0, hinge='right', open_dir='up', orientation='h')
    ax_plan.plot([5.0, 7.0], [0, 0], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # 2. PATIO LATERAL Y AULA FOXTROT
    draw_wall(3.5, 4.5, 3.5, 11.5, ext1=True, ext2=True) # Muro este del patio lateral
    draw_wall(0, 11.5, 3.5, 11.5, ext1=True, ext2=True)  # Muro divisorio patio / Aula Foxtrot
    draw_wall(0, 19.0, 3.5, 19.0, ext1=True, ext2=True)  # Muro norte Foxtrot
    # Muro este Aula Foxtrot con ventanal corrido (vano de puerta 11.5 a 12.4, ventana 14.0 a 18.5)
    # Tramo inferior de muro (entre puerta y ventana, y=12.40 a 14.00)
    draw_wall(3.5, 12.4, 3.5, 14.0, ext1=False, ext2=False)
    # Tramo superior de muro (mocheta de esquina norte, y=18.50 a 19.00)
    draw_wall(3.5, 18.5, 3.5, 19.0, ext1=False, ext2=True)

    # Ventana en muro este (x=3.5, y=14.00 a 18.50, longitud 4.50 m)
    c_win_frame = '#0284C7' # Azul arquitectónico / CAD para marco y vidrio de ventana
    c_win_glass = '#38BDF8'
    # Mochetas del vano de ventana
    ax_plan.plot([3.50 - 0.075, 3.50 + 0.075], [14.00, 14.00], color=c_wall_stroke, linewidth=1.4, zorder=8)
    ax_plan.plot([3.50 - 0.075, 3.50 + 0.075], [18.50, 18.50], color=c_wall_stroke, linewidth=1.4, zorder=8)
    cad_lines.append(((3.50 - 0.075, 14.00), (3.50 + 0.075, 14.00), "MUROS"))
    cad_lines.append(((3.50 - 0.075, 18.50), (3.50 + 0.075, 18.50), "MUROS"))
    # Relleno de vidrio suave
    ax_plan.add_patch(patches.Rectangle((3.50 - 0.05, 14.00), 0.10, 4.50, facecolor='#E0F2FE', edgecolor='none', zorder=6))
    # Marcos perimetrales de la ventana
    ax_plan.plot([3.50 - 0.04, 3.50 - 0.04], [14.00, 18.50], color=c_win_frame, linewidth=1.1, zorder=8)
    ax_plan.plot([3.50 + 0.04, 3.50 + 0.04], [14.00, 18.50], color=c_win_frame, linewidth=1.1, zorder=8)
    # Vidrio central continuo
    ax_plan.plot([3.50, 3.50], [14.00, 18.50], color=c_win_glass, linewidth=1.4, zorder=9)
    # Montantes intermedios / perfilería (módulos de 1.50 m en y=15.50 e y=17.00)
    for ym in [15.50, 17.00]:
        ax_plan.plot([3.50 - 0.05, 3.50 + 0.05], [ym, ym], color=c_win_frame, linewidth=1.1, zorder=10)
        cad_lines.append(((3.50 - 0.05, ym), (3.50 + 0.05, ym), "VENTANAS"))
    cad_lines.append(((3.50 - 0.04, 14.00), (3.50 - 0.04, 18.50), "VENTANAS"))
    cad_lines.append(((3.50 + 0.04, 14.00), (3.50 + 0.04, 18.50), "VENTANAS"))
    cad_lines.append(((3.50, 14.00), (3.50, 18.50), "VENTANAS"))

    draw_closed_door_v(11.575, 12.40, 3.50)

    # 3. CAFETERÍA (x=0 a 2.5, y=20.5 a 24.5)
    # Muro norte: fachada continua y sólida de x=0 a 2.50
    draw_wall(0, 24.5, 2.5, 24.5, ext1=True, ext2=True)

    # Muro este: vertical de y=20.5 a 23.60 (vano de acceso desde el patio en y=23.60 a 24.425)
    d_east_size = 24.425 - 23.60  # 0.825 m
    draw_wall(2.5, 20.5, 2.5, 23.60, ext1=True, ext2=False)
    # Mocheta inferior del vano este
    ax_plan.plot([2.5 - 0.075, 2.5 + 0.075], [23.60, 23.60], color=c_wall_stroke, linewidth=1.35, zorder=8)
    cad_lines.append(((2.5 - 0.075, 23.60), (2.5 + 0.075, 23.60), "MUROS"))
    # Umbral de acceso este desde el patio
    ax_plan.plot([2.5, 2.5], [23.60, 24.425], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # Puerta batiente este (hoja abierta adosada al muro norte hacia el interior)
    ax_plan.plot([2.425, 2.425 - d_east_size], [24.425, 24.425], color=c_door, linewidth=1.4, zorder=8)
    cad_lines.append(((2.425, 24.425), (2.425 - d_east_size, 24.425), "PUERTAS"))
    arc_e = patches.Arc((2.425, 24.425), 2*d_east_size, 2*d_east_size, angle=0, theta1=180, theta2=270, color=c_door, linestyle='--', linewidth=1.1, zorder=8)
    ax_plan.add_patch(arc_e)

    # Muro sur con puerta de acceso en el tramo izquierdo (x=0 a 0.90)
    draw_wall(0.90, 20.5, 2.5, 20.5, ext1=False, ext2=True)
    d_s_size = 0.825
    ax_plan.plot([0.075, 0.075], [20.5, 20.5 + d_s_size], color=c_door, linewidth=1.4, zorder=8)
    arc_s = patches.Arc((0.075, 20.5), 2*d_s_size, 2*d_s_size, angle=0, theta1=0, theta2=90, color=c_door, linestyle='--', linewidth=1.1, zorder=8)
    ax_plan.add_patch(arc_s)
    cad_lines.append(((0.075, 20.5), (0.075, 20.5 + d_s_size), "PUERTAS"))
    ax_plan.plot([0.075, 0.90], [20.5, 20.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)
    ax_plan.plot([0.90, 0.90], [20.5 - 0.075, 20.5 + 0.075], color=c_wall_color, linewidth=1.5, zorder=8)

    # División vertical interior en x=1.25:
    # Tramo inferior: Semimuro (amarillo en croquis, y=20.5 a 22.5, t=0.10 m)
    draw_semimuro(1.25, 20.5, 1.25, 22.5, t=0.10, ext1=True, ext2=False)
    # Tramo superior: Pared completa (rojo en croquis, y=22.5 a 24.5, t=0.15 m)
    draw_wall(1.25, 22.5, 1.25, 24.5, t=0.15, ext1=False, ext2=True)

    # 4. PATIO SUPERIOR Y RECINTO ANEXO (x=3.5 a 15.5, y=23.5 a 27.0)
    # Perímetro exterior
    draw_wall(3.5, 23.5, 3.5, 27.0, ext1=True, ext2=True) # Muro oeste
    draw_wall(3.5, 27.0, 15.5, 27.0, ext1=True, ext2=True) # Muro norte
    # Muro este Patio integrado en muro continuo x=15.5

    # Muro divisorio interior vertical (separa recinto anexo de patio superior)
    draw_wall(5.20, 23.5, 5.20, 27.0, ext1=True, ext2=True)

    # Cerramiento sur (y = 23.50, x = 3.50 a 8.00):
    # Puerta de acceso a recinto anexo CERRADA (x = 3.50 a 4.35)
    draw_closed_door_h(3.50, 4.35, 23.50)

    # Ventana en recinto anexo (x = 4.35 a 5.20)
    # Mochetas laterales de ventana con espesor 0.15 m
    ax_plan.plot([4.35, 4.35], [23.50 - 0.075, 23.50 + 0.075], color=c_wall_color, linewidth=1.5, zorder=8)
    ax_plan.plot([5.20, 5.20], [23.50 - 0.075, 23.50 + 0.075], color=c_wall_color, linewidth=1.5, zorder=8)
    # Marco y vidrio
    ax_plan.plot([4.35, 5.20], [23.46, 23.46], color='#475569', linewidth=0.9, zorder=8)
    ax_plan.plot([4.35, 5.20], [23.54, 23.54], color='#475569', linewidth=0.9, zorder=8)
    ax_plan.plot([4.35, 5.20], [23.50, 23.50], color='#475569', linewidth=1.2, zorder=9)

    # Muro entre ventana y puerta de acceso a patio (x = 5.20 a 6.65)
    draw_wall(5.20, 23.50, 6.65, 23.50, ext1=True, ext2=False)

    # Puerta de acceso a Patio Superior CERRADA (x = 6.65 a 7.55)
    draw_closed_door_h(6.65, 7.55, 23.50)

    # Muro que conecta con Cubículo 1 (x = 7.55 a 8.00)
    draw_wall(7.55, 23.50, 8.00, 23.50, ext1=False, ext2=True)

    # 5. COORDINACIÓN ACADÉMICA (x=8.0 a 15.5, y=17.5 a 23.5)
    draw_wall(8.0, 17.5, 8.0, 23.5, ext1=True, ext2=True)  # Muro oeste exterior
    draw_wall(8.0, 23.5, 15.5, 23.5, ext1=True, ext2=True) # Muro norte exterior
    # Muro este Coordinacion integrado en muro continuo x=15.5
    # Muro sur con puerta de acceso central (vano 11.3 a 12.3)
    draw_wall(8.0, 17.5, 11.3, 17.5, ext1=True, ext2=False)
    draw_wall(12.3, 17.5, 15.5, 17.5, ext1=False, ext2=True)
    draw_door(12.3, 17.5, size=1.0, hinge='right', open_dir='up', orientation='h')
    ax_plan.plot([11.3, 12.3], [17.5, 17.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)
    
    # Cubículos interiores de Coordinación Académica:
    # 1. Cubículo 1 (Privado: muros completos, puerta y ventana interior):
    # Muro sur continuo divisorio con Cubículo 4 (y=20.5, x=8.0 a 10.5)
    draw_wall(8.0, 20.5, 10.5, 20.5, ext1=True, ext2=True)
    
    # Muro divisorio este (entre Cubículo 1 y Cubículo 2, x=10.5) con puerta de acceso y ventana interior
    # Puerta de acceso a Cubículo 1 en muro este (vano y=20.50 a 21.35, abate hacia adentro a la izquierda)
    draw_door(10.5, 20.50, size=0.85, hinge='bottom', open_dir='left', orientation='v')
    ax_plan.plot([10.5, 10.5], [20.50, 21.35], color=c_door, linestyle=':', linewidth=1.0, zorder=7)
    
    # Tramo intermedio de muro (mocheta entre puerta y ventana interior, y=21.35 a 21.80)
    draw_wall(10.5, 21.35, 10.5, 21.80, ext1=False, ext2=False)
    # Tramo superior de muro (mocheta sobre ventana interior, y=23.00 a 23.50)
    draw_wall(10.5, 23.00, 10.5, 23.50, ext1=False, ext2=True)
    # Ventana interior (x=10.5, y=21.80 a 23.00, ancho 1.20m)
    c_win_frame = '#0284C7' # Azul arquitectónico / CAD para marco y vidrio de ventana
    c_win_glass = '#38BDF8'
    ax_plan.plot([10.50 - 0.075, 10.50 + 0.075], [21.80, 21.80], color=c_wall_stroke, linewidth=1.4, zorder=8)
    ax_plan.plot([10.50 - 0.075, 10.50 + 0.075], [23.00, 23.00], color=c_wall_stroke, linewidth=1.4, zorder=8)
    ax_plan.add_patch(patches.Rectangle((10.45, 21.80), 0.10, 1.20, facecolor='#E0F2FE', edgecolor='none', zorder=6))
    ax_plan.plot([10.46, 10.46], [21.80, 23.00], color=c_win_frame, linewidth=1.1, zorder=8)
    ax_plan.plot([10.54, 10.54], [21.80, 23.00], color=c_win_frame, linewidth=1.1, zorder=8)
    ax_plan.plot([10.50, 10.50], [21.80, 23.00], color=c_win_glass, linewidth=1.4, zorder=9)
    cad_lines.append(((10.46, 21.80), (10.46, 23.00), "VENTANAS"))
    cad_lines.append(((10.54, 21.80), (10.54, 23.00), "VENTANAS"))
    cad_lines.append(((10.50, 21.80), (10.50, 23.00), "VENTANAS"))

    # 2. Semimuros modulares de puestos de trabajo (Cubículos 2, 3, 4 y 5):
    # Semimuro divisorio entre Cubículo 2 y Cubículo 3 (x=13.0, paso en 20.5 a 21.2)
    draw_semimuro(13.0, 21.2, 13.0, 23.5, ext1=False, ext2=True)
    t_sm1 = ax_plan.text(12.86, 22.35, "SEMIMURO", rotation=90, ha='right', va='center', fontsize=4.4, fontweight='bold', color='#64748B', zorder=12)
    t_sm1.set_path_effects([path_effects.withStroke(linewidth=1.6, foreground='#FFFFFF')])

    # Semimuro horizontal divisorio entre Cubículo 3 y Cubículo 5 (y=20.5, x=13.0 a 15.5)
    draw_semimuro(13.0, 20.5, 15.5, 20.5, ext1=True, ext2=True)

    # Semimuros de Cubículo 4 (suroeste): muro este (x=10.5) con vano de acceso en medio
    draw_semimuro(10.5, 17.5, 10.5, 18.2, ext1=True, ext2=False)
    draw_semimuro(10.5, 19.3, 10.5, 20.5, ext1=False, ext2=True)

    # Semimuros de Cubículo 5 (sureste): muro oeste (x=13.0) con vano de acceso en medio
    draw_semimuro(13.0, 17.5, 13.0, 18.2, ext1=True, ext2=False)
    draw_semimuro(13.0, 19.3, 13.0, 20.5, ext1=False, ext2=True)

    # 6. PASILLO CENTRAL HORIZONTAL
    # Acceso doble desde vestíbulo alineado en muro principal (x=8.0, y=14.5 a 17.5)
    draw_wall(8.0, 14.5, 8.0, 15.0, ext1=True, ext2=False)
    draw_wall(8.0, 17.0, 8.0, 17.5, ext1=False, ext2=True)
    draw_door(8.0, 15.0, size=1.0, hinge='bottom', open_dir='right', orientation='v')
    draw_door(8.0, 17.0, size=1.0, hinge='top', open_dir='right', orientation='v')
    ax_plan.plot([8.0, 8.0], [15.0, 17.0], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # 7. AULA GOLF (x=8.0 a 15.5, y=11.0 a 14.5)
    draw_wall(8.0, 14.5, 15.5, 14.5, ext1=True, ext2=True) # Norte
    draw_wall(8.0, 11.0, 8.0, 14.5, ext1=True, ext2=True)  # Oeste
    draw_wall(8.0, 11.0, 15.5, 11.0, ext1=True, ext2=True) # Sur continuo
    # Muro este Aula Golf con ventana (vano de puerta 11.0 a 12.0, ventana 12.25 a 14.25)
    # Tramo inferior de muro (mocheta entre puerta y ventana, y=12.00 a 12.25)
    draw_wall(15.5, 12.0, 15.5, 12.25, ext1=False, ext2=False)
    # Tramo superior de muro (mocheta de esquina norte, y=14.25 a 14.50)
    draw_wall(15.5, 14.25, 15.5, 14.5, ext1=False, ext2=True)

    # Ventana en muro este (x=15.5, y=12.25 a 14.25, longitud 2.00 m)
    c_win_frame = '#0284C7' # Azul arquitectónico / CAD para marco y vidrio de ventana
    c_win_glass = '#38BDF8'
    # Mochetas del vano de ventana
    ax_plan.plot([15.50 - 0.075, 15.50 + 0.075], [12.25, 12.25], color=c_wall_stroke, linewidth=1.4, zorder=8)
    ax_plan.plot([15.50 - 0.075, 15.50 + 0.075], [14.25, 14.25], color=c_wall_stroke, linewidth=1.4, zorder=8)
    cad_lines.append(((15.50 - 0.075, 12.25), (15.50 + 0.075, 12.25), "MUROS"))
    cad_lines.append(((15.50 - 0.075, 14.25), (15.50 + 0.075, 14.25), "MUROS"))
    # Relleno de vidrio suave
    ax_plan.add_patch(patches.Rectangle((15.50 - 0.05, 12.25), 0.10, 2.00, facecolor='#E0F2FE', edgecolor='none', zorder=6))
    # Marcos perimetrales de la ventana
    ax_plan.plot([15.50 - 0.04, 15.50 - 0.04], [12.25, 14.25], color=c_win_frame, linewidth=1.1, zorder=8)
    ax_plan.plot([15.50 + 0.04, 15.50 + 0.04], [12.25, 14.25], color=c_win_frame, linewidth=1.1, zorder=8)
    # Vidrio central continuo
    ax_plan.plot([15.50, 15.50], [12.25, 14.25], color=c_win_glass, linewidth=1.4, zorder=9)
    # Montante intermedio (módulos de 1.00 m en y=13.25)
    ax_plan.plot([15.50 - 0.05, 15.50 + 0.05], [13.25, 13.25], color=c_win_frame, linewidth=1.1, zorder=10)
    cad_lines.append(((15.50 - 0.05, 13.25), (15.50 + 0.05, 13.25), "VENTANAS"))
    cad_lines.append(((15.50 - 0.04, 12.25), (15.50 - 0.04, 14.25), "VENTANAS"))
    cad_lines.append(((15.50 + 0.04, 12.25), (15.50 + 0.04, 14.25), "VENTANAS"))
    cad_lines.append(((15.50, 12.25), (15.50, 14.25), "VENTANAS"))
    draw_door(15.5, 11.0, size=0.90, hinge='bottom', open_dir='left', orientation='v')
    ax_plan.plot([15.5, 15.5], [11.0, 12.0], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # 8. SECRETARÍA DE DIRECCIÓN (x=8.0 a 12.0, y=8.25 a 11.0)
    draw_wall(8.0, 8.25, 8.0, 11.0, ext1=True, ext2=True)  # Oeste
    draw_wall(12.0, 8.25, 12.0, 10.0, ext1=True, ext2=False)# Este continuo hasta nuevo vano superior
    draw_door(12.0, 10.0, size=0.90, hinge='bottom', open_dir='left', orientation='v')
    ax_plan.plot([12.0, 12.0], [10.0, 11.0], color=c_door, linestyle=':', linewidth=1.0, zorder=7)
    # Muro divisorio Secretaría / Dirección (vano 9.0 a 10.0)
    draw_wall(8.0, 8.25, 9.0, 8.25, ext1=True, ext2=False)
    draw_wall(10.0, 8.25, 12.0, 8.25, ext1=False, ext2=True)
    draw_door(9.0, 8.25, size=0.90, hinge='left', open_dir='down', orientation='h')
    ax_plan.plot([9.0, 10.0], [8.25, 8.25], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # 9. DIRECCIÓN (x=8.0 a 12.0, y=5.0 a 8.25)
    draw_wall(12.0, 5.0, 12.0, 8.25, ext1=True, ext2=True) # Este
    draw_wall(8.0, 5.0, 12.0, 5.0, ext1=True, ext2=True)   # Sur (separa de Ducto)
    # Muro oeste con saliente de ducto
    draw_wall(8.0, 7.0, 8.0, 8.25, ext1=True, ext2=True)
    draw_wall(7.5, 7.0, 8.0, 7.0, ext1=True, ext2=True)
    draw_wall(7.5, 5.0, 7.5, 7.0, ext1=True, ext2=True)
    draw_wall(7.5, 5.0, 8.0, 5.0, ext1=True, ext2=True)

    # 10. RECESO EXTERIOR SUR (Zona morada eliminada, abierta al exterior)
    # Sin muros de cerramiento en fachada sur entre 8.0 y 12.0

    # 11. AULAS SUR: HOTEL (2x5), GOLF (6x6.5), MIKE (6x5 horizontal hasta x=26.0)
    draw_wall(12.0, 1.5, 14.0, 1.5, ext1=True, ext2=True)    # Sur Hotel
    draw_wall(14.0, 0.0, 20.0, 0.0, ext1=True, ext2=True)    # Sur Golf (alineada con y=0.0)
    draw_wall(20.0, 1.5, 26.0, 1.5, ext1=True, ext2=True)    # Sur Mike
    # Muros divisorios verticales:
    draw_wall(12.0, 1.5, 12.0, 5.0, ext1=True, ext2=True)    # Oeste Hotel
    draw_wall(14.0, 0.0, 14.0, 6.5, ext1=True, ext2=True)    # Divisorio Hotel / Golf
    draw_wall(20.0, 0.0, 20.0, 6.5, ext1=True, ext2=True)    # Divisorio Golf / Mike
    draw_wall(26.0, 1.5, 26.0, 6.5, ext1=True, ext2=True)    # Este Mike (empalma directo con India en x=26.0)
    # Muros norte con puertas en la línea y=6.5:
    # Hotel (vano 12.0 a 12.9)
    draw_wall(12.9, 6.5, 14.0, 6.5, ext1=False, ext2=True)
    draw_door(12.0, 6.5, size=0.90, hinge='left', open_dir='down', orientation='h')
    ax_plan.plot([12.0, 12.9], [6.5, 6.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)
    # Golf (vano 14.0 a 15.0)
    draw_wall(15.0, 6.5, 20.0, 6.5, ext1=False, ext2=True)
    draw_door(14.0, 6.5, size=0.95, hinge='left', open_dir='down', orientation='h')
    ax_plan.plot([14.0, 15.0], [6.5, 6.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)
    # Mike (vano 20.0 a 21.0)
    draw_wall(21.0, 6.5, 26.0, 6.5, ext1=False, ext2=True)
    draw_door(20.0, 6.5, size=0.95, hinge='left', open_dir='down', orientation='h')
    ax_plan.plot([20.0, 21.0], [6.5, 6.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # 12. PASILLO / CIRCULACIÓN DE AULAS SUR

    # 13. AULA INDIA (10) (y=6.0 a 10.0, x=26.00 a 35.00 -> 9.00m x 4.00m)
    draw_wall(26.00, 10.0, 29.50, 10.0, ext1=True, ext2=True) # Norte India / Baño Caballeros
    draw_wall(29.50, 10.0, 35.00, 10.0, ext1=True, ext2=True) # Norte exterior India
    draw_wall(35.00, 6.0, 35.00, 10.0, ext1=True, ext2=True)  # Este exterior
    draw_wall(26.00, 6.0, 35.00, 6.0, ext1=True, ext2=True)   # Sur
    draw_wall(26.00, 7.5, 26.00, 10.0, ext1=False, ext2=True) # Oeste (vano acceso 6.5 a 7.5 desde pasillo)
    draw_door(26.00, 6.5, size=0.90, hinge='bottom', open_dir='right', orientation='v')
    ax_plan.plot([26.00, 26.00], [6.5, 7.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # 14. BAÑOS (11) (x=23.00 a 29.50, y=10.0 a 14.5 -> 6.50m x 4.50m fijos)
    draw_wall(23.00, 10.0, 26.25, 10.0, ext1=True, ext2=True) # Sur Baño Damas
    draw_wall(23.00, 10.0, 23.00, 14.5, ext1=True, ext2=True) # Oeste
    draw_wall(29.50, 10.0, 29.50, 14.5, ext1=True, ext2=True) # Este
    draw_wall(26.25, 10.0, 26.25, 14.5, ext1=True, ext2=True) # Tabique central divisorio
    # Muro norte con vanos pegados al tabique central
    draw_wall(23.00, 14.5, 25.35, 14.5, ext1=True, ext2=False)
    draw_wall(27.15, 14.5, 31.00, 14.5, ext1=False, ext2=True) # Muro continuo norte Caballeros y sur Servicio
    # Puerta baño Damas
    ax_plan.plot([26.25, 26.25], [14.5, 13.6], color=c_door, linewidth=1.4, zorder=8)
    arc_b1 = patches.Arc((26.25, 14.5), 1.8, 1.8, angle=0, theta1=180, theta2=270, color=c_door, linestyle='--', linewidth=1.1, zorder=8)
    ax_plan.add_patch(arc_b1)
    ax_plan.plot([25.35, 26.25], [14.5, 14.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)
    # Puerta baño Caballeros
    ax_plan.plot([26.25, 26.25], [14.5, 13.6], color=c_door, linewidth=1.4, zorder=8)
    arc_b2 = patches.Arc((26.25, 14.5), 1.8, 1.8, angle=0, theta1=270, theta2=360, color=c_door, linestyle='--', linewidth=1.1, zorder=8)
    ax_plan.add_patch(arc_b2)
    ax_plan.plot([26.25, 27.15], [14.5, 14.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # 14.1 DESNIVEL DE CIRCULACIÓN: ESCALERAS Y RAMPA ACCESIBLE (x=15.5 a 23.00, y=12.5 a 14.5)
    # División entre escaleras (4.50m) y rampa (3.00m) en x=20.00
    ax_plan.plot([20.00, 20.00], [12.5, 14.5], color='#334155', linewidth=1.2, zorder=5)
    cad_lines.append(((20.00, 12.5), (20.00, 14.5), "LINEAS_GUIA"))

    # Gradas / Escaleritas (3 huellas de 0.30m, x=15.5 a 20.00)
    for sy in [14.20, 13.90, 13.60]:
        ax_plan.plot([15.5, 20.00], [sy, sy], color='#334155', linewidth=1.1, zorder=5)

    # Indicador de escaleras
    ax_plan.plot([17.75], [14.40], marker='o', markersize=2.8, color='#475569', zorder=6)
    ax_plan.annotate('', xy=(17.75, 13.55), xytext=(17.75, 14.40),
                arrowprops=dict(arrowstyle='->', color='#475569', lw=1.1, mutation_scale=9), zorder=6)

    # Rampa accesible (x=20.00 a 23.00, y=12.5 a 14.5)
    ax_plan.plot([20.00, 23.00], [12.5, 12.5], color='#334155', linewidth=1.2, zorder=5)

    # Flecha de pendiente de rampa
    ax_plan.plot([21.50], [14.40], marker='o', markersize=2.8, color='#475569', zorder=6)
    ax_plan.annotate('', xy=(21.50, 12.70), xytext=(21.50, 14.40),
                arrowprops=dict(arrowstyle='->', color='#475569', lw=1.1, mutation_scale=9), zorder=6)

    # 15. CUARTO DE SERVICIO (15) (x=29.50 a 31.00, y=14.5 a 16.5 -> 1.50m x 2.00m fijos)
    draw_wall(29.50, 16.5, 31.00, 16.5, ext1=True, ext2=True) # Norte (separa de Aula Juliett)
    draw_wall(31.00, 14.5, 31.00, 16.5, ext1=True, ext2=True) # Este exterior
    # Sur Servicio integrado en muro y=14.5 continuo
    draw_wall(29.50, 15.5, 29.50, 16.5, ext1=False, ext2=True) # Oeste (vano de puerta 14.5 a 15.5)
    # Puerta abriendo adentro de Servicio
    ax_plan.plot([29.50, 30.40], [14.5, 14.5], color=c_door, linewidth=1.4, zorder=8)
    arc_s = patches.Arc((29.50, 14.5), 1.8, 1.8, angle=0, theta1=0, theta2=90, color=c_door, linestyle='--', linewidth=1.1, zorder=8)
    ax_plan.add_patch(arc_s)
    ax_plan.plot([29.50, 29.50], [14.5, 15.4], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # 16. AULA JULIETT (12) (x=24.50 a 31.00, y=17.5 a 20.5 + escalón y=16.5 a 17.5 en x=29.50 a 31.00)
    draw_wall(24.50, 20.5, 31.00, 20.5, ext1=True, ext2=True) # Norte (separa de Aula Lima)
    # Oeste Juliett integrado en muro x=24.50 continuo
    draw_wall(24.50, 17.5, 25.50, 17.5, ext1=True, ext2=False) # Sur tramo izq
    draw_wall(26.50, 17.5, 29.50, 17.5, ext1=False, ext2=True) # Sur tramo der (vano 25.50 a 26.50)
    draw_door(25.50, 17.5, size=0.90, hinge='left', open_dir='up', orientation='h')
    ax_plan.plot([25.50, 26.50], [17.5, 17.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)
    # Escalón de Aula Juliett hacia Cuarto de Servicio
    draw_wall(29.50, 16.5, 29.50, 17.5, ext1=True, ext2=True) # Muro vertical del escalón
    draw_wall(31.00, 16.5, 31.00, 20.5, ext1=True, ext2=True) # Este exterior

    # 17. AULA KILO (13) (x=17.50 a 24.50, y=17.5 a 27.5 -> 7.00m x 10.00m)
    draw_wall(17.50, 17.5, 17.50, 27.5, ext1=True, ext2=True) # Oeste
    draw_wall(17.50, 27.5, 24.50, 27.5, ext1=True, ext2=True) # Norte completo
    draw_wall(24.50, 17.5, 24.50, 27.5, ext1=True, ext2=True) # Muro continuo este Kilo / oeste Juliett y Lima
    draw_wall(17.50, 17.5, 20.50, 17.5, ext1=True, ext2=False) # Sur izq
    draw_wall(21.50, 17.5, 24.50, 17.5, ext1=False, ext2=True) # Sur der (vano 20.50 a 21.50)
    draw_door(20.50, 17.5, size=0.90, hinge='left', open_dir='up', orientation='h')
    ax_plan.plot([20.50, 21.50], [17.5, 17.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # 18. CORREDOR EN L DE KILO (x=15.5 a 17.50, y=17.5 a 28.5; y sobre Kilo 27.5 a 28.5)
    draw_wall(15.5, 17.5, 15.5, 28.5, ext1=True, ext2=True) # Muro oeste continuo del corredor
    draw_wall(15.5, 28.5, 18.00, 28.5, ext1=True, ext2=True) # Muro norte tramo izq
    draw_wall(25.75, 28.5, 31.00, 28.5, ext1=True, ext2=True) # Muro norte continuo sobre Aula Lima!

    # 19. NÚCLEO SANITARIO NORTE DIVIDIDO CON PASILLO (x=18.00 a 25.75, y=28.5 a 34.5 -> 7.75m x 6.00m = 46.50 m²)
    #     - Pasillo distribuidor central: x=21.25 a 22.50, y=28.50 a 30.80 (1.25m x 2.30m)
    #     - Espacio Oeste (Duchas y Vestidor): x=18.00 a 21.25 (sur) / 22.50 (norte)
    #     - Espacio Este (Aseo: Cubículos WC y Lavamanos): x=22.50 a 25.75, y=28.50 a 34.50 (3.25m x 6.00m)
    draw_wall(18.00, 28.5, 18.00, 34.5, ext1=True, ext2=True) # Oeste exterior continuo
    draw_wall(18.00, 34.5, 25.75, 34.5, ext1=True, ext2=True) # Norte exterior
    draw_wall(25.75, 28.5, 25.75, 34.5, ext1=True, ext2=True) # Este exterior

    # Muro sur con puerta principal de acceso al pasillo en x = 21.425 a 22.325 (vano de 0.90m)
    draw_wall(18.00, 28.5, 21.425, 28.5, ext1=True, ext2=False)
    draw_wall(22.325, 28.5, 25.75, 28.5, ext1=False, ext2=True)
    draw_door(22.325, 28.5, size=0.90, hinge='right', open_dir='up', orientation='h')
    ax_plan.plot([21.425, 22.325], [28.5, 28.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)
    ax_plan.plot([21.425, 21.425], [28.5 - 0.075, 28.5 + 0.075], color=c_wall_color, linewidth=1.3, zorder=8)
    ax_plan.plot([22.325, 22.325], [28.5 - 0.075, 28.5 + 0.075], color=c_wall_color, linewidth=1.3, zorder=8)

    # Muros del pasillo central y tabique divisorio entre Duchas/Vestidor y Aseo (t=0.10 m)
    # Muro oeste del pasillo (x=21.25, y=28.50 a 30.80) con puerta hacia Duchas y Vestidor en y=29.75 a 30.60
    draw_wall(21.25, 28.50, 21.25, 29.75, t=0.10, ext1=True, ext2=False)
    draw_wall(21.25, 30.60, 21.25, 30.80, t=0.10, ext1=False, ext2=True)
    draw_door(21.25, 30.60, size=0.85, hinge='top', open_dir='left', orientation='v')
    ax_plan.plot([21.25, 21.25], [29.75, 30.60], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # Cierre norte del pasillo (y=30.80, x=21.25 a 22.50)
    draw_wall(21.25, 30.80, 22.50, 30.80, t=0.10, ext1=True, ext2=True)

    # Muro este continuo (x=22.50, y=28.50 a 34.50) con puerta hacia Aseo (WC y Lavamanos) en y=29.75 a 30.60
    draw_wall(22.50, 28.50, 22.50, 29.75, t=0.10, ext1=True, ext2=False)
    draw_wall(22.50, 30.60, 22.50, 34.50, t=0.10, ext1=False, ext2=True)
    draw_door(22.50, 30.60, size=0.85, hinge='top', open_dir='right', orientation='v')
    ax_plan.plot([22.50, 22.50], [29.75, 30.60], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # Ventanas altas independientes en muro norte para ventilación (y = 34.50)
    for wx1, wx2 in [(18.80, 21.70), (23.10, 25.15)]:
        ax_plan.plot([wx1, wx2], [34.50, 34.50], color='#475569', linewidth=1.8, zorder=6)
        ax_plan.plot([wx1, wx2], [34.50, 34.50], color='#94A3B8', linewidth=0.9, linestyle='--', zorder=7)
        cad_lines.append(((wx1, 34.50), (wx2, 34.50), "VENTANAS"))

    # --- ESPACIO OESTE: ÁREA DE DUCHAS Y VESTIDOR ---
    # Batería de 3 Duchas al fondo norte (x = 18.075 a 21.90, y = 33.45 a 34.425)
    s_y_bot = 33.45
    s_y_top = 34.425
    shower_coords = [
        (18.075, 19.30),
        (19.38, 20.60),
        (20.68, 21.90)
    ]
    for s_x1, s_x2 in shower_coords:
        ax_plan.add_patch(patches.Rectangle((s_x1, s_y_bot), s_x2 - s_x1, s_y_top - s_y_bot, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.9, zorder=3))
        ax_plan.plot([s_x1, s_x2], [s_y_bot, s_y_top], color='#94A3B8', linestyle=':', linewidth=0.7, zorder=4)
        ax_plan.plot([s_x1, s_x2], [s_y_top, s_y_bot], color='#94A3B8', linestyle=':', linewidth=0.7, zorder=4)
        c_sx, c_sy = (s_x1 + s_x2) / 2.0, (s_y_bot + s_y_top) / 2.0
        ax_plan.add_patch(patches.Circle((c_sx, c_sy), 0.045, facecolor='#64748B', edgecolor='#334155', linewidth=0.8, zorder=6))

    draw_wall(19.34, s_y_bot, 19.34, s_y_top, t=0.08, ext1=True, ext2=True)
    draw_wall(20.64, s_y_bot, 20.64, s_y_top, t=0.08, ext1=True, ext2=True)
    draw_wall(21.94, s_y_bot, 21.94, s_y_top, t=0.08, ext1=True, ext2=True)

    ax_plan.plot([18.075, 21.94], [s_y_bot, s_y_bot], color='#334155', linewidth=1.6, zorder=6)
    cad_lines.append(((18.075, s_y_bot), (21.94, s_y_bot), "MUROS"))
    for s_x1, _ in shower_coords:
        ax_plan.plot([s_x1, s_x1 + 0.30], [s_y_bot, s_y_bot - 0.20], color='#475569', linewidth=1.2, zorder=7)

    # 2 Cubículos de Vestidor privado en esquina suroeste (x=18.075 a 19.30, y=28.575 a 30.80)
    draw_wall(18.075, 30.80, 19.30, 30.80, t=0.06, color='#CBD5E1', stroke_color='#475569', ext1=True, ext2=True)
    draw_wall(18.075, 29.69, 19.30, 29.69, t=0.06, color='#CBD5E1', stroke_color='#475569', ext1=True, ext2=True)
    for vy in [28.575, 29.69]:
        ax_plan.plot([19.30, 19.30], [vy, vy + 0.30], color='#475569', linewidth=1.2, zorder=5)
        ax_plan.plot([19.30, 19.30], [vy + 0.30, vy + 0.90], color='#111111', linestyle='--', linewidth=0.8, zorder=7)
        ax_plan.plot([19.30, 18.85], [vy + 0.90, vy + 0.90], color='#111111', linewidth=1.1, zorder=8)
        # Banquito interior del vestidor
        ax_plan.add_patch(patches.Rectangle((18.075, vy + 0.15), 0.32, 0.55, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.7, zorder=5))

    # Banca larga de vestidor en muro sur (x=19.60 a 21.05, y=28.58) y casilleros en muro este (x=22.02 a 22.45)
    ax_plan.add_patch(patches.Rectangle((19.60, 28.575), 1.45, 0.42, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.8, zorder=5))
    ax_plan.add_patch(patches.Rectangle((22.02, 31.10), 0.43, 1.95, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.8, zorder=5))
    for ly_lock in [31.58, 32.07, 32.56]:
        ax_plan.plot([22.02, 22.45], [ly_lock, ly_lock], color='#94A3B8', linewidth=0.6, zorder=6)

    # --- ESPACIO ESTE: ÁREA DE ASEO (3 CUBÍCULOS WC Y LAVAMANOS) ---
    # 3 Cabinas de WC al fondo norte (x=22.55 a 25.675, y=33.05 a 34.425)
    wc_y_front = 33.05
    wc_y_top = 34.425
    wc_xs = [(22.55, 23.59), (23.59, 24.63), (24.63, 25.675)]
    draw_wall(23.59, wc_y_front, 23.59, wc_y_top, t=0.06, color='#CBD5E1', stroke_color='#475569')
    draw_wall(24.63, wc_y_front, 24.63, wc_y_top, t=0.06, color='#CBD5E1', stroke_color='#475569')

    for x_a, x_b in wc_xs:
        cx = (x_a + x_b) / 2.0
        # Inodoro adosado al muro norte mirando al sur
        ax_plan.add_patch(patches.Rectangle((cx - 0.18, wc_y_top - 0.15), 0.36, 0.15, facecolor='white', edgecolor='#334155', linewidth=0.8, zorder=6))
        ax_plan.add_patch(patches.Ellipse((cx, wc_y_top - 0.33), 0.30, 0.36, facecolor='white', edgecolor='#334155', linewidth=0.8, zorder=6))
        ax_plan.add_patch(patches.Circle((cx, wc_y_top - 0.33), 0.04, facecolor='#94A3B8', edgecolor='none', zorder=7))
        # Puerta de cabina WC
        ax_plan.plot([x_a, x_a + 0.25], [wc_y_front, wc_y_front], color='#475569', linewidth=1.2, zorder=5)
        ax_plan.plot([x_a + 0.25, x_a + 0.85], [wc_y_front, wc_y_front], color='#111111', linestyle='--', linewidth=0.8, zorder=7)
        ax_plan.plot([x_a + 0.85, x_a + 0.85], [wc_y_front, wc_y_front + 0.45], color='#111111', linewidth=1.1, zorder=8)
        ax_plan.plot([x_a + 0.85, x_b], [wc_y_front, wc_y_front], color='#475569', linewidth=1.2, zorder=5)

    # Mesón con 3 lavamanos en muro este (x=25.15 a 25.675, y=28.80 a 31.65)
    ax_plan.add_patch(patches.Rectangle((25.15, 28.80), 0.525, 2.85, facecolor='#FFFFFF', edgecolor='#475569', linewidth=0.9, zorder=5))
    for ly in [29.32, 30.22, 31.12]:
        ax_plan.add_patch(patches.Rectangle((25.41 - 0.21, ly - 0.16), 0.42, 0.32, facecolor='#FFFFFF', edgecolor='#334155', linewidth=0.8, zorder=6))
        ax_plan.add_patch(patches.Ellipse((25.41, ly), 0.31, 0.21, facecolor='#F1F5F9', edgecolor='#64748B', linewidth=0.7, zorder=7))
        ax_plan.add_patch(patches.Circle((25.41, ly), 0.025, facecolor='#94A3B8', edgecolor='none', zorder=8))

    # 20. AULA LIMA (14) (x=24.50 a 31.00, y=20.5 a 28.5 -> 6.50m x 8.00m)
    draw_wall(31.00, 20.5, 31.00, 28.5, ext1=True, ext2=True) # Este exterior
    # Puerta abriendo hacia adentro de Aula Lima desde Corredor en L
    draw_door(24.50, 28.5, size=1.0, hinge='top', open_dir='right', orientation='v')
    ax_plan.plot([24.50, 24.50], [27.5, 28.5], color=c_door, linestyle=':', linewidth=1.0, zorder=7)

    # =============================================================
    # ROTULACIÓN ARQUITECTÓNICA DE ZONAS (NOMBRE NUMERADO DIRECTO)
    # Sin círculos sobre el plano, según estándar oficial IUAC
    # =============================================================
    # 1. Recepción Principal (centrado en la sala principal sin tabique x in [0.0, 8.0])
    ax_plan.text(4.00, 2.25, "1. RECEPCIÓN",
                 ha='center', va='center', fontsize=7.6, fontweight='heavy', color='#0B2847', zorder=12)

    # 2. Cafetería
    txt_caf = ax_plan.text(0.625, 22.8, "2. CAFETERÍA", rotation=90,
                           ha='center', va='center', fontsize=6.0, fontweight='heavy', color='#0B2847', zorder=12)
    txt_caf.set_path_effects([path_effects.withStroke(linewidth=2.0, foreground='#FFFFFF')])

    # 3. Coordinación Académica (Módulo de Cubículos de Atención y Oficinas)
    ax_plan.text(11.75, 18.9, "3. COORDINACIÓN\nACADÉMICA",
                 ha='center', va='center', fontsize=6.5, fontweight='heavy', color='#0B2847', zorder=12)
    # Rótulos modulares para cubículos
    ax_plan.text(9.25, 22.0, "CUBÍCULO 1", ha='center', va='center', fontsize=5.5, fontweight='bold', color='#555555', zorder=12)
    ax_plan.text(14.25, 22.0, "CUBÍCULO 3", ha='center', va='center', fontsize=5.5, fontweight='bold', color='#555555', zorder=12)
    ax_plan.text(9.25, 18.8, "CUBÍCULO 4", ha='center', va='center', fontsize=5.5, fontweight='bold', color='#555555', zorder=12)
    ax_plan.text(14.25, 18.8, "CUBÍCULO 5", ha='center', va='center', fontsize=5.5, fontweight='bold', color='#555555', zorder=12)

    # 4. Aula Foxtrot
    ax_plan.text(11.75, 12.5, "4. AULA FOXTROT",
                 ha='center', va='center', fontsize=7.6, fontweight='heavy', color='#0B2847', zorder=12)

    # 5. Secretaría de Dirección
    ax_plan.text(10.0, 9.6, "5. SECRETARÍA",
                 ha='center', va='center', fontsize=6.8, fontweight='heavy', color='#0B2847', zorder=12)

    # 6. Jefatura
    ax_plan.text(10.0, 6.6, "6. JEFATURA",
                 ha='center', va='center', fontsize=6.8, fontweight='heavy', color='#0B2847', zorder=12)

    # 7. Aula Hotel
    ax_plan.text(12.85, 4.0, "7. AULA\nHOTEL",
                 ha='center', va='center', fontsize=5.8, fontweight='heavy', color='#0B2847', zorder=12)

    # 8. Aula Golf
    ax_plan.text(17.00, 3.25, "8. AULA GOLF",
                 ha='center', va='center', fontsize=7.6, fontweight='heavy', color='#0B2847', zorder=12)

    # 9. Aula Mike
    ax_plan.text(23.00, 4.0, "9. AULA MIKE",
                 ha='center', va='center', fontsize=7.6, fontweight='heavy', color='#0B2847', zorder=12)

    # 10. Aula India
    ax_plan.text(30.50, 8.0, "10. AULA INDIA",
                 ha='center', va='center', fontsize=7.6, fontweight='heavy', color='#0B2847', zorder=12)

    # 11. Baños (Damas y Caballeros)
    ax_plan.text(24.625, 12.25, "11. BAÑO\nDAMAS",
                 ha='center', va='center', fontsize=6.4, fontweight='heavy', color='#0B2847', zorder=12)
    ax_plan.text(27.875, 12.25, "11. BAÑO\nCABALLEROS",
                 ha='center', va='center', fontsize=6.4, fontweight='heavy', color='#0B2847', zorder=12)

    # 12. Aula Juliett
    ax_plan.text(27.75, 18.8, "12. AULA JULIETT",
                 ha='center', va='center', fontsize=7.6, fontweight='heavy', color='#0B2847', zorder=12)

    # 13. Aula Kilo
    ax_plan.text(21.00, 22.5, "13. AULA KILO",
                 ha='center', va='center', fontsize=7.6, fontweight='heavy', color='#0B2847', zorder=12)

    # 14. Aula Lima
    ax_plan.text(27.75, 24.5, "14. AULA LIMA",
                 ha='center', va='center', fontsize=7.6, fontweight='heavy', color='#0B2847', zorder=12)

    # 15. Cuarto de Servicio
    ax_plan.text(30.25, 15.5, "15. SERV.",
                 ha='center', va='center', fontsize=5.6, fontweight='heavy', color='#0B2847', zorder=12)

    # 16. Núcleo Sanitario Norte dividido (Duchas/Vestidor + Pasillo + Aseo WC/Lavamanos)
    t_dv = ax_plan.text(20.15, 32.10, "16. DUCHAS Y\nVESTIDOR",
                        ha='center', va='center', fontsize=5.8, fontweight='heavy', color='#0B2847', zorder=12)
    t_dv.set_path_effects([path_effects.withStroke(linewidth=2.0, foreground='#FFFFFF')])

    ax_plan.text(21.875, 29.95, "PASILLO", rotation=90,
                 ha='center', va='center', fontsize=4.8, fontweight='bold', color='#666666', zorder=12)

    t_as = ax_plan.text(23.88, 31.65, "16. ASEO\n(BAÑOS Y\nLAVAMANOS)",
                        ha='center', va='center', fontsize=5.5, fontweight='heavy', color='#0B2847', zorder=12)
    t_as.set_path_effects([path_effects.withStroke(linewidth=2.0, foreground='#FFFFFF')])

    # Pasillo Central
    ax_plan.text(13.5, 15.2, "PASILLO CENTRAL DE CIRCULACIÓN",
                 ha='center', va='center', fontsize=6.6, fontweight='bold', color='#666666', zorder=12)

    # =============================================================
    # LÍNEAS DE COTA TÉCNICAS (DISCRETAS Y ARQUITECTÓNICAS)
    # =============================================================
    # Superiores
    draw_dim_h(0, 2.5, 25.1, "2.5 m", offset=0.16, proj_y=24.5)
    draw_dim_h(18.00, 25.75, 35.1, "7.75 m", offset=0.18, proj_y=34.5)
    draw_dim_v(17.30, 28.5, 34.5, "6 m", offset=0.18, proj_x=18.00)
    
    # Coordinación (módulo de cubículos)
    draw_dim_h(8.0, 15.5, 19.9, "7.5 m", offset=0.14)
    draw_dim_h(8.0, 10.5, 22.8, "2.5 m", offset=0.14)
    draw_dim_h(10.5, 13.0, 22.8, "2.5 m", offset=0.14)
    draw_dim_h(13.0, 15.5, 22.8, "2.5 m", offset=0.14)
    draw_dim_v(8.5, 20.5, 23.5, "3 m", offset=0.16)
    draw_dim_v(8.5, 17.5, 20.5, "3 m", offset=0.16)

    # Pasillo L y Kilo
    draw_dim_v(16.80, 17.5, 28.5, "11 m", offset=0.16)
    draw_dim_v(17.90, 17.5, 27.5, "10 m", offset=0.18)
    draw_dim_h(17.50, 24.50, 26.9, "7 m", offset=-0.16)
    draw_dim_h(15.50, 17.50, 17.1, "2 m", offset=-0.16)

    # Lima y Juliett
    draw_dim_v(31.60, 20.5, 28.5, "8 m", offset=-0.18, proj_x=31.00)
    draw_dim_h(24.50, 31.00, 20.9, "6.5 m", offset=0.15)
    draw_dim_h(24.50, 31.00, 20.1, "6.5 m", offset=-0.15)
    draw_dim_v(24.90, 17.5, 20.5, "3 m", offset=0.16)
    draw_dim_v(31.60, 16.5, 20.5, "4 m", offset=-0.18, proj_x=31.00)

    # Servicio y Corredor este
    draw_dim_h(29.50, 31.00, 16.1, "1.5 m", offset=0.14)
    draw_dim_v(31.60, 14.5, 16.5, "2 m", offset=-0.18, proj_x=31.00)
    draw_dim_v(29.10, 14.5, 17.5, "3 m", offset=0.16)

    # Pasillo central
    draw_dim_h(8.0, 29.50, 16.0, "", offset=0.16)
    ax_plan.text(14.5, 16.0 + 0.16, "21.50 m", ha='center', va='bottom',
                 fontsize=6.8, fontweight='semibold', color=c_dim_text, zorder=12)

    draw_dim_v(7.3, 14.5, 17.5, "3 m", offset=0.18, proj_x=8.0)

    # Foxtrot y Paso a Baños
    draw_dim_h(8.0, 15.5, 13.9, "7.5 m", offset=0.15)
    draw_dim_v(8.6, 11.0, 14.5, "3.5 m", offset=0.16)
    draw_dim_h(15.5, 23.00, 11.2, "7.5 m", offset=0.18)

    # Baños
    draw_dim_h(23.00, 26.25, 9.5, "3.25 m", offset=0.15)
    draw_dim_h(26.25, 29.50, 9.5, "3.25 m", offset=0.15)
    draw_dim_v(30.15, 10.0, 14.5, "4.5 m", offset=-0.18)

    # India
    draw_dim_v(35.50, 6.0, 10.0, "4 m", offset=-0.18, proj_x=35.00)
    draw_dim_h(26.00, 35.00, 5.1, "9 m", offset=-0.16)

    # Secretaría y Dirección
    draw_dim_v(7.4, 8.25, 11.0, "2.75 m", offset=0.18)
    draw_dim_v(11.5, 5.0, 8.0, "3 m", offset=0.18)
    draw_dim_h(8.0, 12.0, 4.5, "4 m", offset=-0.16)

    # Pasillo y Aulas Sur
    draw_dim_h(12.0, 26.00, 7.3, "14.0 m", offset=0.18)
    draw_dim_h(12.0, 14.0, 0.7, "2 m", offset=-0.20, proj_y=1.5)
    draw_dim_h(14.0, 20.0, -0.8, "6 m", offset=-0.20, proj_y=0.0)
    draw_dim_h(20.0, 26.0, 0.7, "6 m", offset=-0.20, proj_y=1.5)
    
    # Cota 5m en Hotel, 6.5m en Golf, 5m en Mike
    ax_plan.plot([13.7, 13.7], [1.5, 6.5], color=c_dim_int, linewidth=0.55, zorder=9)
    ax_plan.plot([13.7 - 0.08, 13.7 + 0.08], [1.5 - 0.08, 1.5 + 0.08], color=c_dim_int, linewidth=0.7, zorder=9)
    ax_plan.plot([13.7 - 0.08, 13.7 + 0.08], [6.5 - 0.08, 6.5 + 0.08], color=c_dim_int, linewidth=0.7, zorder=9)
    ax_plan.text(13.73, 4.0, "5 m", ha='left', va='center', rotation=90,
                 fontsize=6.6, fontweight='semibold', color=c_dim_text, zorder=12)
    draw_dim_v(19.6, 0.0, 6.5, "6.5 m", offset=0.16)
    draw_dim_v(25.6, 1.5, 6.5, "5 m", offset=0.16)

    # Oeste
    draw_dim_v(-0.8, 20.5, 24.5, "4 m", offset=0.18, proj_x=0)
    draw_dim_v(-0.8, 11.5, 19.0, "7.5 m", offset=0.18, proj_x=0)
    draw_dim_v(-0.8, 0, 4.5, "4.5 m", offset=0.18, proj_x=0)
    draw_dim_h(3.5, 8.0, 18.2, "4.5 m", offset=0.18)
    draw_dim_h(0, 3.5, 18.2, "3.5 m", offset=0.18)
    draw_dim_h(0, 5.0, -0.7, "5 m", offset=-0.20, proj_y=0)
    draw_dim_h(7.0, 8.0, -0.7, "2 m", offset=-0.20, proj_y=0)

    # TOTALES PERIMÉTRICOS (DEFINICIÓN ESTRUCTURAL EXTERIOR)
    draw_dim_h(0, 26.0, -2.5, "26 m (ANCHO FACHADA SUR)", offset=-0.35, proj_y=0.0, is_ext=True)
    draw_dim_v(-2.2, 0, 24.5, "24.5 m (LONGITUD OESTE)", offset=0.40, proj_x=0, is_ext=True)
    draw_dim_h(7.0, 31.0, 36.3, "24 m (ANCHO SUPERIOR)", offset=0.35, is_ext=True)
    draw_dim_v(36.2, 0.0, 28.5, "28.5 m (LONGITUD ESTE)", offset=-0.40, proj_x=35.0, is_ext=True)

    # -------------------------------------------------------------
    # 4. EXPORTACIÓN EN ALTA RESOLUCIÓN (PDF Y PREVIEW)
    # -------------------------------------------------------------
    DELIVERABLES_DIR.mkdir(parents=True, exist_ok=True)
    RESOURCES_DIR.mkdir(parents=True, exist_ok=True)

    # Guardar en PDF de entrega oficial
    plt.savefig(str(PDF_FINAL), format='pdf', facecolor='white', bbox_inches='tight')

    # Guardar en PNG para previsualización instantánea
    plt.savefig(str(PREVIEW_PNG), format='png', facecolor='white', bbox_inches='tight', dpi=250)
    plt.close()

    print(f"Lámina integral RAO generada con éxito:")
    print(f"PDF Oficial: {PDF_FINAL}")
    print(f"Preview PNG: {PREVIEW_PNG}")

if __name__ == "__main__":
    render_rao_sheet()
