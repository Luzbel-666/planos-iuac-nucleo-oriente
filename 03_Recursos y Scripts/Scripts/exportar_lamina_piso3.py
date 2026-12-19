"""
Generador de Lámina Arquitectónica Oficial IUAC - Tercer Piso (Torre de Control)
Núcleo Oriente - Aeropuerto Internacional G/D José Antonio Anzoátegui

ORIENTACIÓN ROTADA 90° (Eje longitudinal vertical alineado con Piso 2):
- Torre de Control (TWR) orientada hacia ARRIBA del plano (+Y, norte / área de pistas)
- Acceso desde escaleras y Terraza Superior en la parte INFERIOR (-Y, sur / terminal)
- Ancho total de la planta: 6.40m (Eje X)
- Largo total de la planta: 10.90m (Eje Y)
- Gradas metálicas (1.05m de ancho x 1.10m de largo, 6 peldaños) ubicadas en el lado Este (X in [4.55, 5.60], Y in [2.50, 3.60]), alineadas 1:1 con las fotos reales y escena_fachada_360.blend
- Mobiliario técnico ATC ultra-profesional orientado al Norte: pantallas radar, teclados, bahía strip y sillas 24h
- Textos y cotas perfectamente orientados en horizontal para máxima legibilidad arquitectónica
- Escala oficial ampliada 1:75, acotado en metros
"""

from pathlib import Path
import math
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import matplotlib.image as mpimg

# Rutas del proyecto
SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent.parent
FINALES_DIR = BASE_DIR / "01_Entregables y Finales"
RECURSOS_DIR = SCRIPT_DIR.parent / "Recursos"

PDF_FINAL = FINALES_DIR / "Planos_IUAC_Piso3.pdf"
PREVIEW_PNG = RECURSOS_DIR / "preview_piso3.png"
LOGO_PATH = RECURSOS_DIR / "logo_iuac.png"

def render_official_sheet():
    # Canvas oficial normalizado (proporción Tabloid / A3 expandido)
    fig = plt.figure(figsize=(25, 15.5), dpi=300, facecolor='white')
    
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
    logo_file = RECURSOS_DIR / "logo_iuac_tight.png" if (RECURSOS_DIR / "logo_iuac_tight.png").exists() else LOGO_PATH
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
    ax_sheet.text(text_x, 1365, "TERCER PISO — TORRE DE CONTROL (TWR)",
                  fontsize=13.5, fontweight='bold', color='#444444', va='baseline')

    # -------------------------------------------------------------
    # 2. COLUMNA IZQUIERDA: LEYENDA DE ZONAS Y RESUMEN
    # -------------------------------------------------------------
    ax_sheet.text(265, 1320, "LEYENDA DE ZONAS",
                  fontsize=19.5, fontweight='bold', color='#0B2847', ha='center', va='baseline')
    ax_sheet.plot([45, 485], [1302, 1302], color='#0B2847', linewidth=2.2)

    zonas_info = [
        ("1", "Escalera de Acceso", "(1.00m x 4.40m)", "4.40 m²", True),
        ("2", "Terraza Superior", "(2.60m x 6.40m)", "16.64 m²", True),
        ("3", "Pasarela Panorámica Exterior", "(Perimetral)", "29.58 m²", True),
        ("4", "Torre de Control - TWR", "(4.35m x 4.40m)", "19.14 m²", False),
    ]

    curr_y = 1250
    y_step = 70.0
    for num, nombre, dims, sup, is_unroofed in zonas_info:
        bg_circle = '#E2E5E9' if is_unroofed else '#FFFFFF'
        c = patches.Circle((75, curr_y), 15.5, fill=True, facecolor=bg_circle, edgecolor='#111111', linewidth=1.5)
        ax_sheet.add_patch(c)
        ax_sheet.text(75, curr_y - 1, num, fontsize=12.0, fontweight='bold', color='#111111', ha='center', va='center')
        
        ax_sheet.text(104, curr_y + 5.0, nombre, fontsize=12.5, fontweight='bold', color='#111111', va='baseline')
        ax_sheet.text(104, curr_y - 10.5, f"{dims}  •  {sup}", fontsize=10.5, color='#444444', va='baseline')
        
        curr_y -= y_step

    # Resumen de Superficies
    box_y = curr_y - 20
    ax_sheet.text(265, box_y - 16, "RESUMEN DE SUPERFICIES", fontsize=14.5, fontweight='heavy', color='#0B2847', ha='center')
    ax_sheet.plot([45, 485], [box_y - 28, box_y - 28], color='#0B2847', linewidth=1.1)
    
    # Cuadrito blanco para Área Techada
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 56), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 49, "Áreas Techadas (Cabina):", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 49, "19.14 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')
    
    # Cuadrito gris para Área Abierta
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 82), 14, 14, facecolor='#E2E5E9', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 75, "Áreas Abiertas (Terraza + Pasarela):", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 75, "50.62 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    ax_sheet.plot([45, 485], [box_y - 98, box_y - 98], color='#0B2847', linewidth=1.2)
    ax_sheet.text(55, box_y - 118, "ÁREA TOTAL PLANTA:", fontsize=12.5, fontweight='heavy', color='#0B2847', va='center')
    ax_sheet.text(475, box_y - 118, "69.76 m²", fontsize=13.8, fontweight='heavy', color='#0B2847', ha='right', va='center')

    # -------------------------------------------------------------
    # 2.1 ESCALA TÉCNICA Y GRÁFICA (ESTÁNDAR 1:75)
    # -------------------------------------------------------------
    ax_sheet.text(50, 95, "ESCALA: 1:75  |  ACOTADO EN METROS", fontsize=11.5, color='#444444', fontweight='semibold')
    
    # Barra de escala gráfica técnica (0, 1m, 2m, 3m, 5m)
    sb_x = 50
    sb_y = 66
    sb_w = 40  # 1m = 40pt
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
    # 3. PLANO ARQUITECTÓNICO PRINCIPAL (ROTADO 90° - VERTICAL)
    # -------------------------------------------------------------
    ax_plan = fig.add_axes([0.220, 0.035, 0.760, 0.920])
    ax_plan.set_aspect('equal')
    
    # Coordenadas: ancho edificio 6.40m, alto 10.90m
    # xlim y ylim centrados armónicamente en el área gráfica
    ax_plan.set_xlim(-4.80, 10.00)
    ax_plan.set_ylim(-3.00, 14.00)
    ax_plan.axis('off')

    # Colores arquitectónicos auténticos
    c_unroofed = '#E2E5E9'     # Gris suave para áreas exteriores sin techo
    c_indoor = '#FFFFFF'       # Blanco puro para cabina techada
    c_wall_fill = '#E5E9EC'    # Gris arquitectónico suave para muros
    c_wall_stroke = '#1A2530'  # Trazo perimetral oscuro
    c_glaz_blue = '#3498DB'    # Azul reglamentario para ventanales acristalados
    c_mesh = '#555555'         # Color barandal metálico
    c_dim = '#222222'          # Color cotas
    w_line = 1.6
    W = 0.15

    # Helper de muros
    def draw_wall(x1, y1, x2, y2):
        min_x, max_x = min(x1, x2), max(x1, x2)
        min_y, max_y = min(y1, y2), max(y1, y2)
        w_box = patches.Rectangle((min_x, min_y), max_x - min_x, max_y - min_y,
                                  facecolor=c_wall_fill, edgecolor=c_wall_stroke, linewidth=w_line, zorder=5)
        ax_plan.add_patch(w_box)

    # Helper de barandales con marcas perpendiculares
    def draw_railing(x1, y1, x2, y2, n_ticks=None, tick_len=0.14):
        ax_plan.plot([x1, x2], [y1, y2], color=c_mesh, linewidth=2.2, zorder=6)
        length = math.hypot(x2 - x1, y2 - y1)
        if n_ticks is None:
            n_ticks = max(2, int(length / 0.35))
        xs = np.linspace(x1, x2, n_ticks)
        ys = np.linspace(y1, y2, n_ticks)
        dx_l = (x2 - x1) / length if length > 0 else 0
        dy_l = (y2 - y1) / length if length > 0 else 0
        px = -dy_l * (tick_len / 2)
        py = dx_l * (tick_len / 2)
        for x, y in zip(xs, ys):
            ax_plan.plot([x - px, x + px], [y - py, y + py], color=c_mesh, linewidth=1.2, zorder=6)

    # Helper de ventanal acristalado reglamentario
    def draw_window_h(x1, x2, y):
        ax_plan.plot([x1, x2], [y, y], color=c_glaz_blue, linewidth=2.8, zorder=7)

    def draw_window_v(x, y1, y2):
        ax_plan.plot([x, x], [y1, y2], color=c_glaz_blue, linewidth=2.8, zorder=7)

    # Helper de puertas en muros verticales
    def draw_door_v(x_wall, y_hinge, size=0.90, hinge_side="bottom", open_dir="right"):
        hx = x_wall
        hy = y_hinge
        if open_dir == "right":
            ex = hx + size
            ey = hy
            ax_plan.plot([hx, ex], [hy, ey], color=c_wall_stroke, linewidth=1.6, zorder=8)
            if hinge_side == "bottom":
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=0, theta2=90,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.2, zorder=8)
            else:
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=270, theta2=360,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.2, zorder=8)
            ax_plan.add_patch(arc)
        else:
            ex = hx - size
            ey = hy
            ax_plan.plot([hx, ex], [hy, ey], color=c_wall_stroke, linewidth=1.6, zorder=8)
            if hinge_side == "bottom":
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=90, theta2=180,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.2, zorder=8)
            else:
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=180, theta2=270,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.2, zorder=8)
            ax_plan.add_patch(arc)

    # Helper de cotas verticales con textos horizontales legibles
    def draw_dim_v(x, y1, y2, text, offset=0.20, rotate=False, proj_x=None):
        ax_plan.plot([x, x], [y1, y2], color=c_dim, linewidth=1.1, zorder=4)
        ts = 0.15
        ax_plan.plot([x - ts, x + ts], [y1 - ts, y1 + ts], color=c_dim, linewidth=1.5, zorder=4)
        ax_plan.plot([x - ts, x + ts], [y2 - ts, y2 + ts], color=c_dim, linewidth=1.5, zorder=4)
        if proj_x is not None:
            ax_plan.plot([proj_x, x - ts*0.7], [y1, y1], color='#BDC3C7', linestyle=':', linewidth=0.9, zorder=2)
            ax_plan.plot([proj_x, x - ts*0.7], [y2, y2], color='#BDC3C7', linestyle=':', linewidth=0.9, zorder=2)
        if rotate:
            ax_plan.text(x - offset, (y1 + y2)/2, text, ha='center', va='center', rotation=90,
                         fontsize=9.5, fontweight='bold', color=c_dim,
                         bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.9))
        else:
            ax_plan.text(x - offset, (y1 + y2)/2, text, ha='right', va='center',
                         fontsize=9.2, fontweight='bold', color=c_dim,
                         bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.9))

    # Helper de cotas horizontales
    def draw_dim_h(x1, x2, y, text, offset=0.25, proj_y=None, top_side=False):
        ax_plan.plot([x1, x2], [y, y], color=c_dim, linewidth=1.1, zorder=4)
        ts = 0.15
        ax_plan.plot([x1 - ts, x1 + ts], [y - ts, y + ts], color=c_dim, linewidth=1.5, zorder=4)
        ax_plan.plot([x2 - ts, x2 + ts], [y - ts, y + ts], color=c_dim, linewidth=1.5, zorder=4)
        if proj_y is not None:
            if top_side:
                ax_plan.plot([x1, x1], [proj_y, y - ts*0.7], color='#BDC3C7', linestyle=':', linewidth=0.9, zorder=2)
                ax_plan.plot([x2, x2], [proj_y, y - ts*0.7], color='#BDC3C7', linestyle=':', linewidth=0.9, zorder=2)
            else:
                ax_plan.plot([x1, x1], [proj_y, y + ts*0.7], color='#BDC3C7', linestyle=':', linewidth=0.9, zorder=2)
                ax_plan.plot([x2, x2], [proj_y, y + ts*0.7], color='#BDC3C7', linestyle=':', linewidth=0.9, zorder=2)
        if top_side:
            ax_plan.text((x1 + x2)/2, y + offset, text, ha='center', va='bottom',
                         fontsize=9.5, fontweight='bold', color=c_dim,
                         bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.9))
        else:
            ax_plan.text((x1 + x2)/2, y - offset, text, ha='center', va='top',
                         fontsize=9.5, fontweight='bold', color=c_dim,
                         bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.9))

    # =============================================================
    # A. ZONA 2: TERRAZA SUPERIOR (Y in [0.00, 3.60], X in [0.00, 6.40])
    # =============================================================
    ax_plan.add_patch(patches.Rectangle((0.00, 0.00), 6.40, 3.60, facecolor=c_unroofed, edgecolor='none', zorder=1))

    # Barandales exteriores de la Terraza
    draw_railing(0.00, 0.00, 6.40, 0.00, n_ticks=19)  # Fondo sur
    draw_railing(6.40, 0.00, 6.40, 3.60, n_ticks=11)  # Lateral este
    draw_railing(0.00, 0.00, 0.00, 3.60, n_ticks=11)  # Lateral oeste

    # -------------------------------------------------------------
    # ZONA 1: ESCALERA EXTERIOR DE ACCESO (Y in [0.00, 1.00], X in [1.00, 5.40])
    # Tramo de 4.40m de longitud por 1.00m de ancho
    # -------------------------------------------------------------
    ax_plan.add_patch(patches.Rectangle((1.00, 0.00), 4.40, 1.00, facecolor='#DCE0E5', edgecolor='#444444', linewidth=1.2, zorder=2))
    num_p_arr = 15
    for i in range(num_p_arr + 1):
        px = 1.00 + i * (4.40 / num_p_arr)
        ax_plan.plot([px, px], [0.00, 1.00], color='#555555', linewidth=0.9, zorder=3)

    # Flecha indicando ascenso continuo (sube hacia la izquierda)
    ax_plan.annotate('', xy=(1.25, 0.35), xytext=(5.15, 0.35),
                     arrowprops=dict(arrowstyle="-|>", color='#111111', lw=1.6, mutation_scale=12), zorder=4)
    ax_plan.plot(5.15, 0.35, marker='o', markersize=3.5, color='#111111', zorder=4)

    # Rótulo horizontal en la escalera
    ax_plan.text(3.20, 0.68, "1. ESCALERA DE ACCESO", ha='center', va='center',
                 fontsize=7.5, fontweight='bold', color='#111111', zorder=10,
                 bbox=dict(boxstyle="square,pad=0.15", facecolor='#DCE0E5', edgecolor='none'))

    # Rótulo de Terraza Superior (horizontal, ubicado al lateral izquierdo despejado)
    ax_plan.text(1.40, 2.10, "2. TERRAZA SUPERIOR\n16.64 m²", ha='center', va='center',
                 fontsize=9.0, fontweight='bold', color='#111111', zorder=10)

    # =============================================================
    # B. MURO DIVISORIO Y GRADAS DE ACCESO (ZONA 3)
    # Muro divisorio en Y = 3.60
    # Gradas metálicas lado Este (X in [4.55, 5.60], ancho 1.05m)
    # Longitud de gradas: 1.10m (Y in [2.50, 3.60], 6 peldaños), fiel a fotos reales y escena_fachada_360.blend
    # =============================================================
    gx1, gx2 = 4.55, 5.60
    gy1, gy2 = 2.50, 3.60
    g_mid_x = (gx1 + gx2) / 2.0

    # Muro divisorio en Y = 3.60
    draw_wall(0.00, 3.60 - W/2, gx1, 3.60 + W/2)
    draw_railing(0.00, 3.60, gx1, 3.60, n_ticks=14)

    draw_wall(gx2, 3.60 - W/2, 6.40, 3.60 + W/2)
    draw_railing(gx2, 3.60, 6.40, 3.60, n_ticks=3)

    # Escalera metálica de 6 peldaños integrada (lado Este)
    ax_plan.add_patch(patches.Rectangle((gx1, gy1), gx2 - gx1, gy2 - gy1, facecolor=c_unroofed, edgecolor='none', zorder=2))
    ax_plan.plot([gx1, gx2], [gy1, gy1], color='#333333', linewidth=1.2, zorder=4)
    for k in range(1, 6):
        yk = gy1 + k * ((gy2 - gy1) / 6.0)
        ax_plan.plot([gx1, gx2], [yk, yk], color='#555555', linewidth=0.9, zorder=4)

    # Flecha de subida hacia la pasarela (+Y)
    ax_plan.annotate('', xy=(g_mid_x, 3.48), xytext=(g_mid_x, 2.64),
                     arrowprops=dict(arrowstyle="-|>", color='#111111', lw=1.5, mutation_scale=10), zorder=5)
    ax_plan.plot(g_mid_x, 2.64, marker='o', markersize=3.0, color='#111111', zorder=5)

    # Pasamanos laterales
    ax_plan.plot([gx1, gx1], [gy1, gy2], color='#333333', linewidth=1.4, zorder=6)
    ax_plan.plot([gx2, gx2], [gy1, gy2], color='#333333', linewidth=1.4, zorder=6)

    # Cotas de las gradas (ancho 1.05m y largo 1.10m)
    # Cota vertical (1,10 m) a la izquierda de las gradas (sin solapar borde Este X=6.40)
    s_x = 4.22
    ax_plan.plot([s_x, s_x], [gy1, gy2], color=c_dim, linewidth=1.1, zorder=4)
    ts = 0.12
    ax_plan.plot([s_x - ts, s_x + ts], [gy1 - ts, gy1 + ts], color=c_dim, linewidth=1.4, zorder=4)
    ax_plan.plot([s_x - ts, s_x + ts], [gy2 - ts, gy2 + ts], color=c_dim, linewidth=1.4, zorder=4)
    ax_plan.plot([s_x, gx1], [gy1, gy1], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)
    ax_plan.plot([s_x, gx1], [gy2, gy2], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)
    ax_plan.text(s_x - 0.12, (gy1 + gy2)/2, "1,10 m", ha='right', va='center',
                 fontsize=8.5, fontweight='bold', color=c_dim)

    # Cota horizontal (1,05 m) debajo de las gradas
    s_y = 2.18
    ax_plan.plot([gx1, gx2], [s_y, s_y], color=c_dim, linewidth=1.1, zorder=4)
    ax_plan.plot([gx1 - ts, gx1 + ts], [s_y - ts, s_y + ts], color=c_dim, linewidth=1.4, zorder=4)
    ax_plan.plot([gx2 - ts, gx2 + ts], [s_y - ts, s_y + ts], color=c_dim, linewidth=1.4, zorder=4)
    ax_plan.plot([gx1, gx1], [s_y, gy1], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)
    ax_plan.plot([gx2, gx2], [s_y, gy1], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)
    ax_plan.text(g_mid_x, s_y - 0.12, "1,05 m", ha='center', va='top',
                 fontsize=8.5, fontweight='bold', color=c_dim)

    # =============================================================
    # C. ZONA 3: PASARELA PANORÁMICA PERIMETRAL (Y in [3.60, 10.90], X in [0.00, 6.40])
    # =============================================================
    ax_plan.add_patch(patches.Rectangle((0.00, 3.60), 6.40, 7.30, facecolor=c_unroofed, edgecolor='none', zorder=1))

    # Barandales exteriores perimetrales
    draw_railing(6.40, 3.60, 6.40, 10.90, n_ticks=22) # Este (derecha)
    draw_railing(0.00, 10.90, 6.40, 10.90, n_ticks=19) # Norte (arriba)
    draw_railing(0.00, 3.60, 0.00, 10.90, n_ticks=22) # Oeste (izquierda)

    # Rótulo de Pasarela Panorámica (en el corredor sur-este de la pasarela)
    ax_plan.text(4.85, 4.65, "3. PASARELA\nPANORÁMICA\n29.58 m²", ha='center', va='center',
                 fontsize=8.2, fontweight='bold', color='#111111', zorder=10)

    # =============================================================
    # D. ZONA 4: CABINA TORRE DE CONTROL - TWR (TECHADA - BLANCO)
    # Medidas reales rotadas:
    # Ancho X: Cabina 4.40m (X in [0.95, 5.35])
    #   Pasarela oeste: 0.95m (X in [0.00, 0.95])
    #   Pasarela este: 1.05m (X in [5.35, 6.40])
    #   Total X: 0.95 + 4.40 + 1.05 = 6.40m
    # Alto Y: Cabina 4.35m (Y in [5.75, 10.10])
    #   Pasarela sur: 2.15m (Y in [3.60, 5.75])
    #   Pasarela norte: 0.80m (Y in [10.10, 10.90])
    #   Total Y: 3.60 + 2.15 + 4.35 + 0.80 = 10.90m
    # =============================================================
    cw_x1, cw_x2 = 0.95, 5.35
    cw_y1, cw_y2 = 5.75, 10.10

    ax_plan.add_patch(patches.Rectangle((cw_x1, cw_y1), 4.40, 4.35, facecolor=c_indoor, edgecolor='none', zorder=2))

    # Columnas esquineras (0.22m x 0.22m)
    col_size = 0.22
    cols = [
        (cw_x1, cw_y1),
        (cw_x2 - col_size, cw_y1),
        (cw_x2 - col_size, cw_y2 - col_size),
        (cw_x1, cw_y2 - col_size)
    ]
    for cx_col, cy_col in cols:
        ax_plan.add_patch(patches.Rectangle((cx_col, cy_col), col_size, col_size,
                                            facecolor='#2C3E50', edgecolor='#1A2530', linewidth=1.5, zorder=6))

    # Cerramientos exteriores de la cabina (AZUL REGLAMENTARIO DE VIDRIO)
    # 1. Lado Sur (Y = 5.75): Antepecho y ventana panorámica
    draw_wall(cw_x1 + col_size, cw_y1, cw_x2 - col_size, cw_y1 + W)
    draw_window_h(cw_x1 + col_size, cw_x2 - col_size, cw_y1 + W/2)

    # 2. Lado Norte (Y = 10.10): Antepecho y ventana panorámica
    draw_wall(cw_x1 + col_size, cw_y2 - W, cw_x2 - col_size, cw_y2)
    draw_window_h(cw_x1 + col_size, cw_x2 - col_size, cw_y2 - W/2)

    # 3. Lado Este (X = 5.35): Ventanal panorámico continuo
    draw_wall(cw_x2 - W, cw_y1 + col_size, cw_x2, cw_y2 - col_size)
    draw_window_v(cw_x2 - W/2, cw_y1 + col_size, cw_y2 - col_size)

    # 4. Lado Oeste (X = 0.95) - ACCESO Y PUERTA DE LA CABINA
    # Puerta en Y in [6.10, 7.00] (vano de 0.90m)
    draw_wall(cw_x1, cw_y1 + col_size, cw_x1 + W, 6.10)
    draw_wall(cw_x1, 7.00, cw_x1 + W, cw_y2 - col_size)
    draw_window_v(cw_x1 + W/2, 7.00, cw_y2 - col_size)

    # Puerta batiente oeste (abre hacia adentro a la derecha, bisagra en Y = 6.10)
    draw_door_v(cw_x1, 6.10, size=0.90, hinge_side="bottom", open_dir="right")

    # Montantes/mullions arquitectónicos
    for mx in [2.45, 3.85]:
        ax_plan.plot([mx, mx], [cw_y2 - W, cw_y2], color='#1A2530', linewidth=1.2, zorder=8)
        ax_plan.plot([mx, mx], [cw_y1, cw_y1 + W], color='#1A2530', linewidth=1.2, zorder=8)
    for my in [7.20, 8.50, 9.30]:
        ax_plan.plot([cw_x2 - W, cw_x2], [my, my], color='#1A2530', linewidth=1.2, zorder=8)
    for my in [7.90, 8.90]:
        ax_plan.plot([cw_x1, cw_x1 + W], [my, my], color='#1A2530', linewidth=1.2, zorder=8)

    # =============================================================
    # E. MOBILIARIO TÉCNICO ATC ULTRA-PROFESIONAL (ORIENTADO AL NORTE)
    # =============================================================
    c_desk_face = '#F4F6F7'
    c_desk_stroke = '#2C3E50'
    c_screen_border = '#1A2530'
    c_screen_fill = '#2C3E50'
    c_chair_fill = '#BDC3C7'
    c_chair_stroke = '#2C3E50'

    # 1. Consola principal horizontal (X in [1.50, 4.80], Y in [8.75, 9.75])
    ax_plan.add_patch(patches.Rectangle((1.50, 8.75), 3.30, 1.00, facecolor=c_desk_face, edgecolor=c_desk_stroke, linewidth=1.3, zorder=4))
    ax_plan.plot([1.50, 4.80], [8.75, 8.75], color='#BDC3C7', linewidth=1.0, zorder=4)

    # Alas laterales de comunicaciones (hacia el sur)
    ax_plan.add_patch(patches.Rectangle((1.50, 7.95), 0.70, 0.80, facecolor=c_desk_face, edgecolor=c_desk_stroke, linewidth=1.2, zorder=4))
    ax_plan.add_patch(patches.Rectangle((4.10, 7.95), 0.70, 0.80, facecolor=c_desk_face, edgecolor=c_desk_stroke, linewidth=1.2, zorder=4))

    # Rebordes interiores de trabajo fino CAD
    ax_plan.plot([1.60, 4.70], [8.85, 8.85], color='#A6ACAF', linewidth=0.7, zorder=4)
    ax_plan.plot([1.60, 1.60], [8.85, 9.65], color='#A6ACAF', linewidth=0.7, zorder=4)
    ax_plan.plot([4.70, 4.70], [8.85, 9.65], color='#A6ACAF', linewidth=0.7, zorder=4)

    # 2. Monitores Radar y Displays ATM de Alta Fidelidad (SIN TEXTOS)
    monitors_x = [2.00, 3.15, 4.30]
    for mx in monitors_x:
        ax_plan.add_patch(patches.Rectangle((mx - 0.32, 9.45), 0.64, 0.08, facecolor='#7F8C8D', edgecolor=c_screen_border, linewidth=0.8, zorder=5))
        ax_plan.add_patch(patches.Rectangle((mx - 0.30, 9.30), 0.60, 0.15, facecolor=c_screen_fill, edgecolor=c_screen_border, linewidth=1.0, zorder=5))
        ax_plan.add_patch(patches.Rectangle((mx - 0.22, 8.95), 0.44, 0.22, facecolor='#EAEDED', edgecolor='#7F8C8D', linewidth=0.8, zorder=5))
        ax_plan.plot([mx, mx], [9.00, 9.12], color='#BDC3C7', linewidth=0.6, zorder=6)

    # 3. Bahía central de tiras de progresión de vuelo (Flight Progress Strip Bay)
    ax_plan.add_patch(patches.Rectangle((2.50, 8.90), 1.30, 0.35, facecolor='#E5E8E8', edgecolor='#566573', linewidth=1.0, zorder=5))
    for sx in np.linspace(2.55, 3.75, 7):
        ax_plan.plot([sx, sx], [8.92, 9.23], color='#7F8C8D', linewidth=0.8, zorder=6)

    # 4. Paneles táctiles de comunicaciones en las alas
    ax_plan.add_patch(patches.Rectangle((1.55, 8.05), 0.48, 0.60, facecolor='#2C3E50', edgecolor='#1A2530', linewidth=1.0, zorder=5))
    ax_plan.add_patch(patches.Rectangle((1.59, 8.09), 0.40, 0.52, facecolor='#34495E', edgecolor='none', zorder=6))
    for bx in [1.65, 1.83]:
        for by in [8.14, 8.28, 8.42]:
            ax_plan.add_patch(patches.Rectangle((bx, by), 0.12, 0.10, facecolor='#4A6572', edgecolor='#7F8C8D', linewidth=0.5, zorder=7))
    
    ax_plan.add_patch(patches.Rectangle((4.27, 8.05), 0.48, 0.60, facecolor='#2C3E50', edgecolor='#1A2530', linewidth=1.0, zorder=5))
    ax_plan.add_patch(patches.Rectangle((4.31, 8.09), 0.40, 0.52, facecolor='#34495E', edgecolor='none', zorder=6))
    for bx in [4.37, 4.55]:
        for by in [8.14, 8.28, 8.42]:
            ax_plan.add_patch(patches.Rectangle((bx, by), 0.12, 0.10, facecolor='#4A6572', edgecolor='#7F8C8D', linewidth=0.5, zorder=7))

    # 5. Sillas ergonómicas aeronáuticas (mirando hacia el NORTE)
    chair_positions = [(2.45, 8.35), (3.85, 8.35)]
    for cx_ch, cy_ch in chair_positions:
        r_base = 0.28
        for angle_deg in range(0, 360, 72):
            rad = math.radians(angle_deg)
            bx = cx_ch + r_base * math.cos(rad)
            by = cy_ch + r_base * math.sin(rad)
            ax_plan.plot([cx_ch, bx], [cy_ch, by], color='#7F8C8D', linewidth=1.2, zorder=6)
            ax_plan.add_patch(patches.Circle((bx, by), 0.035, facecolor='#2C3E50', edgecolor='none', zorder=7))
        
        ax_plan.add_patch(patches.Rectangle((cx_ch - 0.22, cy_ch - 0.22), 0.44, 0.44,
                                            facecolor=c_chair_fill, edgecolor=c_chair_stroke, linewidth=1.1, zorder=7))
        arc_back = patches.Arc((cx_ch, cy_ch - 0.16), 0.42, 0.40, angle=0, theta1=200, theta2=340,
                               color=c_chair_stroke, linewidth=2.2, zorder=8)
        ax_plan.add_patch(arc_back)
        ax_plan.add_patch(patches.Rectangle((cx_ch - 0.25, cy_ch - 0.12), 0.07, 0.24,
                                            facecolor='#7F8C8D', edgecolor=c_chair_stroke, linewidth=0.8, zorder=8))
        ax_plan.add_patch(patches.Rectangle((cx_ch + 0.18, cy_ch - 0.12), 0.07, 0.24,
                                            facecolor='#7F8C8D', edgecolor=c_chair_stroke, linewidth=0.8, zorder=8))

    # 6. Rótulo de la cabina: "4. TWR" horizontal y limpio
    ax_plan.text(3.15, 6.75, "4. TWR\n19.14 m²",
                 ha='center', va='center', fontsize=9.5, fontweight='heavy', color='#0B2847', zorder=10)

    # =============================================================
    # 4. LÍNEAS DE COTAS GENERALES
    # =============================================================
    # --- Cotas Verticales (Eje Y, a la izquierda en X = -1.20, -2.30 y -3.40) ---
    # Parciales con texto HORIZONTAL ultra legible
    draw_dim_v(-1.20, 0.00, 1.00, "1,00 m", offset=0.20, rotate=False, proj_x=0.00)
    draw_dim_v(-1.20, 1.00, 3.60, "2,60 m", offset=0.20, rotate=False, proj_x=0.00)
    draw_dim_v(-1.20, 3.60, 5.75, "2,15 m", offset=0.20, rotate=False, proj_x=cw_x1)
    draw_dim_v(-1.20, 5.75, 10.10, "4,35 m", offset=0.20, rotate=False, proj_x=cw_x1)
    draw_dim_v(-1.20, 10.10, 10.90, "0,80 m", offset=0.20, rotate=False, proj_x=cw_x1)

    # Subtotales con texto rotado a 90° para nombres de áreas
    draw_dim_v(-2.30, 0.00, 3.60, "3,60 m  (TERRAZA 2)", offset=0.35, rotate=True, proj_x=-1.20)
    draw_dim_v(-2.30, 3.60, 10.90, "7,30 m  (TORRE DE CONTROL)", offset=0.35, rotate=True, proj_x=-1.20)

    # Cota Total 10,90 m
    draw_dim_v(-3.40, 0.00, 10.90, "10,90 m", offset=0.35, rotate=True, proj_x=-2.30)

    # --- Cotas Horizontales Inferiores (Terraza / Escalera de acceso, en Y = -1.20 y Y = -2.00) ---
    draw_dim_h(0.00, 1.00, -1.20, "1,00 m", proj_y=0.00)
    draw_dim_h(1.00, 5.40, -1.20, "4,40 m", proj_y=0.00)
    draw_dim_h(5.40, 6.40, -1.20, "1,00 m", proj_y=0.00)
    draw_dim_h(0.00, 6.40, -2.00, "6,40 m", proj_y=-1.20)

    # --- Cotas Horizontales Superiores (Torre de Control / Pasarela, en Y = 11.90 y Y = 12.70) ---
    draw_dim_h(0.00, 0.95, 11.90, "0,95 m", proj_y=10.90, top_side=True)
    draw_dim_h(0.95, 5.35, 11.90, "4,40 m", proj_y=cw_y2, top_side=True)
    draw_dim_h(5.35, 6.40, 11.90, "1,05 m", proj_y=10.90, top_side=True)
    draw_dim_h(0.00, 6.40, 12.70, "6,40 m", proj_y=11.90, top_side=True)

    # Guardar entregables de alta resolución
    plt.savefig(str(PDF_FINAL), format='pdf', bbox_inches='tight', dpi=300)
    plt.savefig(str(PREVIEW_PNG), format='png', bbox_inches='tight', dpi=300)
    plt.close()

    print(f"Lámina técnica Piso 3 actualizada con éxito con orientación rotada 90°:")
    print(f"PDF: {PDF_FINAL}")
    print(f"PNG: {PREVIEW_PNG}")

if __name__ == "__main__":
    render_official_sheet()
