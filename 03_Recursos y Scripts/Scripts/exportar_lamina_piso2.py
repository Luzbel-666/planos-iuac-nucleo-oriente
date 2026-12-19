"""
Generador de Lámina Arquitectónica Oficial IUAC - Segundo Piso (Piso 2)
ORIENTACIÓN ROTADA 90°:
- Mirador Panorámico orientado hacia ARRIBA del plano (+Y)
- Acceso y escalera exterior en la parte INFERIOR (-Y)
- Paredes con relleno gris arquitectónico claro (#E5E9EC) y trazo oscuro (#1A2530)
- Líneas testigo proyectadas (transparentes / punteadas) hacia cotas parciales y cota total
- Cuadros de texto con fondo del mismo color que su área (evitando recuadros blancos sobre gris)
- Línea de eje sin colisionar con rótulos de área
- Puertas correctamente orientadas con vanos limpios y hojas adosadas a muros
- Líneas de ascenso de escaleras 100% centradas matemáticamente en cada tramo
- Resumen de superficies sin recuadro contenedor exterior ni sombreado de fondo
- Leyenda limpia sin redundancia de "Sin Techo" / "Techada"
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

PDF_FINAL = FINALES_DIR / "Planos_IUAC_Piso2.pdf"
PREVIEW_PNG = RECURSOS_DIR / "preview_piso2.png"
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
    ax_sheet.text(text_x, 1365, "SEGUNDO PISO — ZONA DE APP / TORRE DE CONTROL",
                  fontsize=13.5, fontweight='bold', color='#444444', va='baseline')

    # -------------------------------------------------------------
    # 2. COLUMNA IZQUIERDA: LEYENDA DE ZONAS
    # -------------------------------------------------------------
    ax_sheet.text(265, 1320, "LEYENDA DE ZONAS",
                  fontsize=19.5, fontweight='bold', color='#0B2847', ha='center', va='baseline')
    ax_sheet.plot([45, 485], [1302, 1302], color='#0B2847', linewidth=2.2)

    zonas_info = [
        ("1", "Escalera Exterior de Acceso", "", "", True),
        ("2", "Terraza", "", "", True),
        ("4", "Escalera Acceso a Torre de Control", "", "", True),
        ("5", "Escaleras", "(2.20m x 5.60m)", "12.32 m²", False),
        ("6", "Baño de Servicio", "(1.25m x 2.20m)", "2.75 m²", False),
        ("7", "Pasillo Distribuidor", "(1.25m x 3.40m)", "4.25 m²", False),
        ("8", "Control de Aproximación", "(5.75m x 5.60m)", "32.20 m²", False),
        ("9", "Mirador Panorámico", "(4.70m x 5.60m)", "20.67 m²", True),
    ]

    curr_y = 1260
    y_step = 62.0
    for num, nombre, dims, sup, is_unroofed in zonas_info:
        bg_circle = '#E2E5E9' if is_unroofed else '#FFFFFF'
        c = patches.Circle((75, curr_y), 15.5, fill=True, facecolor=bg_circle, edgecolor='#111111', linewidth=1.5)
        ax_sheet.add_patch(c)
        ax_sheet.text(75, curr_y - 1, num, fontsize=12.0, fontweight='bold', color='#111111', ha='center', va='center')
        
        if sup:
            ax_sheet.text(104, curr_y + 5.0, nombre, fontsize=12.5, fontweight='bold', color='#111111', va='baseline')
            ax_sheet.text(104, curr_y - 10.5, f"{dims}  •  {sup}", fontsize=10.5, color='#444444', va='baseline')
        else:
            # Sin medidas para áreas de acceso exterior / terraza (1, 2, 4)
            ax_sheet.text(104, curr_y - 1, nombre, fontsize=12.5, fontweight='bold', color='#111111', va='center')
        
        curr_y -= y_step

    # Resumen de Superficies (rebalance: excluidas áreas exteriores 1, 2, 4)
    box_y = curr_y - 16
    ax_sheet.text(265, box_y - 16, "RESUMEN DE SUPERFICIES", fontsize=14.5, fontweight='heavy', color='#0B2847', ha='center')
    ax_sheet.plot([45, 485], [box_y - 28, box_y - 28], color='#0B2847', linewidth=1.1)
    
    # Cuadrito blanco para Área Techada
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 56), 14, 14, facecolor='#FFFFFF', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 49, "Áreas Techadas:", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 49, "51.52 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')
    
    # Cuadrito gris para Área Abierta (Mirador Panorámico)
    ax_sheet.add_patch(patches.Rectangle((55, box_y - 82), 14, 14, facecolor='#E2E5E9', edgecolor='#333333', linewidth=1.2))
    ax_sheet.text(78, box_y - 75, "Áreas Abiertas (Mirador):", fontsize=11.5, color='#333333', va='center')
    ax_sheet.text(475, box_y - 75, "20.67 m²", fontsize=12.2, fontweight='bold', color='#111111', ha='right', va='center')

    ax_sheet.plot([45, 485], [box_y - 98, box_y - 98], color='#0B2847', linewidth=1.2)
    ax_sheet.text(55, box_y - 118, "ÁREA TOTAL PLANTA:", fontsize=12.5, fontweight='heavy', color='#0B2847', va='center')
    ax_sheet.text(475, box_y - 118, "72.19 m²", fontsize=13.8, fontweight='heavy', color='#0B2847', ha='right', va='center')

    # -------------------------------------------------------------
    # 2.1 ESCALA TÉCNICA Y GRÁFICA (ESTÁNDAR COMEDOR, ESCALA 1:75)
    # -------------------------------------------------------------
    ax_sheet.text(50, 95, "ESCALA: 1:75  |  ACOTADO EN METROS", fontsize=11.5, color='#444444', fontweight='semibold')
    
    # Barra de escala gráfica técnica calibrada a escala 1:75 (1m = 53.33 pt)
    sb_x = 50
    sb_y = 66
    sb_w = 40  # 1m = 40pt (estándar Comedor)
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
    # 3. PLANO ARQUITECTÓNICO PRINCIPAL (ESCALA AMPLIADA 1:75)
    # -------------------------------------------------------------
    ax_plan = fig.add_axes([0.220, 0.032, 0.760, 0.920])
    ax_plan.set_xlim(-3.00, 6.80)
    ax_plan.set_ylim(-2.55, 18.10)
    ax_plan.set_aspect('equal')
    ax_plan.axis('off')

    # Colores arquitectónicos auténticos y elegantes
    c_wall_stroke = '#1A2530'
    c_wall_fill = '#E5E9EC'    # Gris arquitectónico suave para muros (¡no negro!)
    c_unroofed = '#E2E5E9'     # Gris suave para áreas exteriores sin techo
    c_indoor = '#FFFFFF'       # Blanco para espacios interiores techados
    w_line = 1.4
    c_dim = '#222222'
    c_mesh = '#555555'

    # Helper de muros directos en coordenadas rotadas (X_new, Y_new)
    def draw_wall(x1, y1, x2, y2):
        min_x, max_x = min(x1, x2), max(x1, x2)
        min_y, max_y = min(y1, y2), max(y1, y2)
        w_box = patches.Rectangle((min_x, min_y), max_x - min_x, max_y - min_y,
                                  facecolor=c_wall_fill, edgecolor=c_wall_stroke, linewidth=w_line, zorder=5)
        ax_plan.add_patch(w_box)

    # Helper de puertas en muros horizontales
    def draw_door_h(x_hinge, y_wall, size=0.90, hinge_side="right", open_dir="up"):
        hx = x_hinge
        hy = y_wall
        if open_dir == "up":
            ey = hy + size
            ex = hx
            ax_plan.plot([hx, ex], [hy, ey], color=c_wall_stroke, linewidth=1.5, zorder=6)
            if hinge_side == "right":
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=90, theta2=180,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.1, zorder=6)
            else:
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=0, theta2=90,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.1, zorder=6)
            ax_plan.add_patch(arc)
        else: # down
            ey = hy - size
            ex = hx
            ax_plan.plot([hx, ex], [hy, ey], color=c_wall_stroke, linewidth=1.5, zorder=6)
            if hinge_side == "right":
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=180, theta2=270,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.1, zorder=6)
            else:
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=270, theta2=360,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.1, zorder=6)
            ax_plan.add_patch(arc)

    # Helper de puertas en muros verticales
    def draw_door_v(x_wall, y_hinge, size=0.80, hinge_side="bottom", open_dir="left"):
        hx = x_wall
        hy = y_hinge
        if open_dir == "left":
            ex = hx - size
            ey = hy
            ax_plan.plot([hx, ex], [hy, ey], color=c_wall_stroke, linewidth=1.5, zorder=6)
            if hinge_side == "bottom":
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=90, theta2=180,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.1, zorder=6)
            else:
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=180, theta2=270,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.1, zorder=6)
            ax_plan.add_patch(arc)
        else: # right
            ex = hx + size
            ey = hy
            ax_plan.plot([hx, ex], [hy, ey], color=c_wall_stroke, linewidth=1.5, zorder=6)
            if hinge_side == "bottom":
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=0, theta2=90,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.1, zorder=6)
            else:
                arc = patches.Arc((hx, hy), 2*size, 2*size, angle=0, theta1=270, theta2=360,
                                  color=c_wall_stroke, linestyle='--', linewidth=1.1, zorder=6)
            ax_plan.add_patch(arc)

    # Helper de cotas con líneas testigo punteadas
    def draw_dim_v(x, y1, y2, text, offset=0.25, rotate=False, proj_x=None):
        ax_plan.plot([x, x], [y1, y2], color=c_dim, linewidth=1.0, zorder=4)
        ts = 0.14
        ax_plan.plot([x - ts, x + ts], [y1 - ts, y1 + ts], color=c_dim, linewidth=1.4, zorder=4)
        ax_plan.plot([x - ts, x + ts], [y2 - ts, y2 + ts], color=c_dim, linewidth=1.4, zorder=4)
        
        # Líneas testigo horizontales punteadas
        if proj_x is not None:
            ax_plan.plot([proj_x, x - ts*0.7], [y1, y1], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)
            ax_plan.plot([proj_x, x - ts*0.7], [y2, y2], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)

        if rotate:
            ax_plan.text(x - offset, (y1 + y2)/2, text, ha='center', va='center', rotation=90,
                         fontsize=9.0, fontweight='bold', color=c_dim,
                         bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.9))
        else:
            ax_plan.text(x - offset, (y1 + y2)/2, text, ha='right', va='center',
                         fontsize=9.0, fontweight='bold', color=c_dim,
                         bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.9))

    def draw_dim_h(x1, x2, y, text, offset=0.25, proj_y=None):
        ax_plan.plot([x1, x2], [y, y], color=c_dim, linewidth=1.0, zorder=4)
        ts = 0.14
        ax_plan.plot([x1 - ts, x1 + ts], [y - ts, y + ts], color=c_dim, linewidth=1.4, zorder=4)
        ax_plan.plot([x2 - ts, x2 + ts], [y - ts, y + ts], color=c_dim, linewidth=1.4, zorder=4)
        
        # Líneas testigo verticales punteadas
        if proj_y is not None:
            ax_plan.plot([x1, x1], [proj_y, y + ts*0.7], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)
            ax_plan.plot([x2, x2], [proj_y, y + ts*0.7], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)

        ax_plan.text((x1 + x2)/2, y - offset, text, ha='center', va='top',
                     fontsize=9.0, fontweight='bold', color=c_dim,
                     bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.9))

    W = 0.15

    # =============================================================
    # A. ZONA 1: ESCALERA EXTERIOR DE ACCESO (-Y, AL FONDO INFERIOR) - SIN TECHO
    # Comienza exactamente en la pared (X = 0.00) y se extiende hasta X = 5.60
    # =============================================================
    ax_plan.add_patch(patches.Rectangle((0.00, -1.00), 5.60, 1.00, facecolor=c_unroofed, edgecolor='none', zorder=1))

    # Reja perimetral en Y = -1.00 (inicia en X = 0.00, no se extiende más allá)
    ax_plan.plot([0.00, 5.60], [-1.00, -1.00], color=c_mesh, linewidth=2.0, zorder=6)
    for rx in np.linspace(0.15, 5.45, 28):
        ax_plan.plot([rx, rx], [-1.06, -0.94], color=c_mesh, linewidth=1.0, zorder=6)

    # Inicio de la escalera adosado a la pared exterior (X = 0.00)
    ax_plan.plot([0.00, 0.00], [-1.00, 0.00], color='#1A2530', linewidth=1.4, zorder=5)

    # Muro derecho (X = 5.60)
    draw_wall(5.60, -1.00, 5.60 + W, 0.00)

    # Muro divisorio en Y = 0.00 con vano de puerta de reja hacia la terraza
    draw_wall(0.00, 0.00, 4.50, W)
    draw_wall(5.40, 0.00, 5.60 + W, W)
    
    # Puerta de reja que abre hacia la izquierda (bisagra en X = 4.50, bate hacia la izquierda)
    draw_door_h(4.50, 0.00, size=0.90, hinge_side="left", open_dir="up")
    # Detalle de reja en la hoja de la puerta
    for ry in np.linspace(0.18, 0.72, 4):
        ax_plan.plot([4.43, 4.57], [ry, ry], color=c_mesh, linewidth=1.2, zorder=7)

    # Peldaños de la escalera exterior
    num_p_ext = 14
    for i in range(num_p_ext + 1):
        px = 0.15 + i * (4.20 / num_p_ext)
        ax_plan.plot([px, px], [-1.00, 0.00], color='#555555', linewidth=1.0, zorder=3)

    # Flecha centrada matemáticamente en el tramo (Y = -0.50)
    ax_plan.annotate('', xy=(4.25, -0.50), xytext=(0.40, -0.50),
                     arrowprops=dict(arrowstyle="-|>", color='#111111', lw=1.8, mutation_scale=14), zorder=4)
    ax_plan.plot(0.40, -0.50, marker='o', markersize=4.0, color='#111111', zorder=4)

    # Rótulo con fondo idéntico al área gris
    ax_plan.text(2.35, -0.50, "1. ESCALERA DE ACCESO", ha='center', va='center',
                 fontsize=7.2, fontweight='bold', color='#111111', zorder=10,
                 bbox=dict(boxstyle="square,pad=0.15", facecolor=c_unroofed, edgecolor='none'))

    # =============================================================
    # B. ZONAS 2, 3 Y 4: TERRAZA AL DESCUBIERTO (Y in [0.00, 3.95]) - SIN TECHO
    # =============================================================
    # Fondo gris continuo desde Y = 0.00 para evitar franjas blancas en vanos exteriores
    ax_plan.add_patch(patches.Rectangle((0.00, 0.00), 5.60, 3.95, facecolor=c_unroofed, edgecolor='none', zorder=1))

    # Murito antepecho a la izquierda (X = 0.00)
    draw_wall(-W, 0.00, 0.00, 3.95 + W)

    # Cerca metálica exterior a la derecha (X = 5.60)
    ax_plan.plot([5.60, 5.60], [W, 1.75], color=c_mesh, linewidth=2.0, zorder=6)
    for cy in np.linspace(W + 0.20, 1.55, 6):
        ax_plan.plot([5.52, 5.68], [cy, cy], color=c_mesh, linewidth=1.2, zorder=6)

    # -------------------------------------------------------------
    # ZONA 3: PLATAFORMA METÁLICA Y ESCALONES DE DESNIVEL
    # -------------------------------------------------------------
    ax_plan.add_patch(patches.Rectangle((4.40, 2.95), 1.20, 1.00, facecolor=c_unroofed, edgecolor='#333333', linewidth=1.2, zorder=2))
    ax_plan.add_patch(patches.Rectangle((4.40, 1.75), 1.20, 1.20, facecolor=c_unroofed, edgecolor='#333333', linewidth=1.2, zorder=2))
    for k in range(1, 3):
        ky = 2.95 - k * (1.20 / 3)
        ax_plan.plot([4.40, 5.60], [ky, ky], color='#555555', linewidth=1.0, zorder=3)

    # Rótulo de Zona 3 eliminado definitivamente a solicitud

    # -------------------------------------------------------------
    # ZONA 4: ESCALERA ACCESO A TORRE DE CONTROL (Y in [2.95, 3.95], X in [0.00, 4.40])
    # Tramo completo continuo hasta la pared exterior (sin cortes)
    # -------------------------------------------------------------
    ax_plan.add_patch(patches.Rectangle((0.00, 2.95), 4.40, 1.00, facecolor=c_unroofed, edgecolor='#333333', linewidth=1.2, zorder=2))
    num_p_p3 = 15
    for i in range(num_p_p3 + 1):
        sx = 0.00 + i * (4.40 / num_p_p3)
        ax_plan.plot([sx, sx], [2.95, 3.95], color='#555555', linewidth=0.9, zorder=3)

    # Flecha centrada matemáticamente en el tramo continuo (Y = 3.45)
    ax_plan.annotate('', xy=(0.20, 3.45), xytext=(4.15, 3.45),
                     arrowprops=dict(arrowstyle="-|>", color='#111111', lw=1.6, mutation_scale=12), zorder=4)
    ax_plan.plot(4.15, 3.45, marker='o', markersize=3.5, color='#111111', zorder=4)

    # Rótulo perfectamente centrado en los 4.40m de tramo
    ax_plan.text(2.20, 3.45, "4. ACCESO A TORRE DE CONTROL", ha='center', va='center',
                 fontsize=6.2, fontweight='bold', color='#111111', zorder=10,
                 bbox=dict(boxstyle="square,pad=0.15", facecolor=c_unroofed, edgecolor='none'))

    # Rótulo de Terraza con fondo idéntico al piso gris (sin metraje por rebalance)
    ax_plan.text(2.20, 1.80, "2. TERRAZA", ha='center', va='center',
                 fontsize=8.5, fontweight='bold', color='#111111', zorder=10,
                 bbox=dict(boxstyle="square,pad=0.20", facecolor=c_unroofed, edgecolor='none'))

    # =============================================================
    # C. ZONA 5: NÚCLEO CENTRAL DE ESCALERAS Y VESTÍBULO (TECHADO - BLANCO)
    # =============================================================
    # Y in [3.95, 6.15], X in [0.00, 5.60]
    ax_plan.add_patch(patches.Rectangle((0.00, 3.95), 5.60, 2.20, facecolor=c_indoor, edgecolor='none', zorder=1))

    # Muro divisorio inferior (Y = 3.95) con vano de puerta hacia la terraza
    draw_wall(-W, 3.95, 4.50, 3.95 + W)
    draw_wall(5.40, 3.95, 5.60 + W, 3.95 + W)
    # Puerta abre hacia abajo a la terraza (lado derecho adosada al muro)
    draw_door_h(5.40, 3.95, size=0.90, hinge_side="right", open_dir="down")

    # Muro divisorio superior (Y = 6.15) con vano hacia el pasillo
    draw_wall(-W, 6.15, 4.50, 6.15 + W)
    draw_wall(5.40, 6.15, 5.60 + W, 6.15 + W)
    # Puerta abre hacia arriba al pasillo (lado derecho adosada al muro)
    draw_door_h(5.40, 6.15, size=0.90, hinge_side="right", open_dir="up")

    # Muros exteriores laterales
    draw_wall(-W, 3.95, 0.00, 6.15 + W)
    draw_wall(5.60, 3.95, 5.60 + W, 6.15 + W)

    # Descanso de la escalera al fondo izquierdo (X in [0.00, 1.40])
    ax_plan.add_patch(patches.Rectangle((0.00, 3.95 + W), 1.40, 2.20 - W, facecolor=c_indoor, edgecolor='#666666', linewidth=1.0, zorder=2))

    # Dos tramos de escalera perfectamente simétricos:
    # Tramo 1 (inferior): Y in [4.12, 5.07] -> Eje Y = 4.595
    # Tramo 2 (superior): Y in [5.18, 6.13] -> Eje Y = 5.655
    # Peldaños entre X = 1.40 y X = 4.30
    t1_y1, t1_y2 = 4.12, 5.07
    t2_y1, t2_y2 = 5.18, 6.13
    for i in range(10):
        px = 1.40 + i * (2.90 / 9)
        ax_plan.plot([px, px], [t1_y1, t1_y2], color='#555555', linewidth=0.9, zorder=3)
        ax_plan.plot([px, px], [t2_y1, t2_y2], color='#555555', linewidth=0.9, zorder=3)
    ax_plan.plot([1.40, 4.30], [t1_y2, t1_y2], color='#111111', linewidth=1.2, zorder=3)
    ax_plan.plot([1.40, 4.30], [t2_y1, t2_y1], color='#111111', linewidth=1.2, zorder=3)

    # Líneas de ascenso 100% centradas en cada tramo
    ax_plan.annotate('', xy=(1.60, 4.595), xytext=(4.10, 4.595),
                     arrowprops=dict(arrowstyle="-|>", color='#222222', lw=1.6, mutation_scale=11), zorder=4)
    ax_plan.plot(4.10, 4.595, marker='o', markersize=3.5, color='#222222', zorder=4)

    ax_plan.annotate('', xy=(4.10, 5.655), xytext=(1.60, 5.655),
                     arrowprops=dict(arrowstyle="-|>", color='#111111', lw=1.6, mutation_scale=11), zorder=4)
    ax_plan.plot(1.60, 5.655, marker='o', markersize=3.5, color='#222222', zorder=4)

    # Rótulo de Zona 5 unificado como Escaleras con superficie en el plano
    ax_plan.text(4.95, 5.125, "5. ESCALERAS\n12.32 m²", ha='center', va='center',
                 fontsize=7.2, fontweight='bold', color='#111111', zorder=10,
                 bbox=dict(boxstyle="square,pad=0.15", facecolor='white', edgecolor='none', alpha=0.95))

    # =============================================================
    # D. ZONAS 6 Y 7: BAÑO Y PASILLO (Y in [6.15, 7.40]) - TECHADO - BLANCO
    # =============================================================
    ax_plan.add_patch(patches.Rectangle((0.00, 6.15 + W), 5.60, 1.25 - W, facecolor=c_indoor, edgecolor='none', zorder=1))

    # Muros laterales
    draw_wall(-W, 6.15, 0.00, 7.40 + W)
    draw_wall(5.60, 6.15, 5.60 + W, 7.40 + W)

    # Pared divisoria vertical entre Baño (izq) y Pasillo (der) en X = 2.20
    # Segmento inferior
    draw_wall(2.20 - W/2, 6.15 + W, 2.20 + W/2, 6.35)
    # Segmento superior
    draw_wall(2.20 - W/2, 7.15, 2.20 + W/2, 7.40)
    # Puerta al Baño desde el pasillo (abre a la izquierda, hacia adentro del baño)
    draw_door_v(2.20, 6.35, size=0.80, hinge_side="bottom", open_dir="left")

    # Muro superior (Y = 7.40) con vano hacia APP en el pasillo (X in [4.50, 5.40])
    draw_wall(-W, 7.40, 4.50, 7.40 + W)
    draw_wall(5.40, 7.40, 5.60 + W, 7.40 + W)
    # Puerta abre hacia arriba al interior de APP
    draw_door_h(5.40, 7.40, size=0.90, hinge_side="right", open_dir="up")

    # Sanitarios en el Baño (adosados al muro izquierdo X = 0)
    # Inodoro en esquina inferior izquierda
    ax_plan.add_patch(patches.Rectangle((0.05, 6.35), 0.20, 0.32, facecolor='white', edgecolor='#333333', linewidth=1.1, zorder=3))
    ax_plan.add_patch(patches.Circle((0.35, 6.51), 0.14, facecolor='white', edgecolor='#333333', linewidth=1.1, zorder=3))
    # Lavamanos en esquina superior izquierda
    ax_plan.add_patch(patches.Rectangle((0.05, 7.00), 0.36, 0.24, facecolor='white', edgecolor='#333333', linewidth=1.1, zorder=3))

    # Textos limpios y centrados sin colisiones
    ax_plan.text(0.95, 6.82, "6. BAÑO\n2.75 m²", ha='center', va='center',
                 fontsize=7.2, fontweight='bold', color='#111111', zorder=10)
    ax_plan.text(3.60, 6.78, "7. PASILLO\n4.25 m²", ha='center', va='center',
                 fontsize=7.2, fontweight='bold', color='#111111', zorder=10)

    # =============================================================
    # E. ZONA 8: CONTROL DE APROXIMACIÓN (APP) (Y in [7.40, 13.15]) - TECHADO - BLANCO
    # =============================================================
    ax_plan.add_patch(patches.Rectangle((0.00, 7.40 + W), 5.60, 5.75 - W, facecolor=c_indoor, edgecolor='none', zorder=1))

    # Muros laterales de APP
    draw_wall(-W, 7.40, 0.00, 13.15 + W)
    draw_wall(5.60, 7.40, 5.60 + W, 13.15 + W)

    # Muro superior divisorio en Y = 13.15 con vano al mirador
    draw_wall(-W, 13.15, 0.30, 13.15 + W)
    draw_wall(1.20, 13.15, 5.60 + W, 13.15 + W)
    # Puerta abre hacia abajo al interior de APP
    draw_door_h(0.30, 13.15, size=0.90, hinge_side="left", open_dir="down")

    # Rótulo perfectamente horizontal y centrado con tipografía idéntica a 6 y 7
    ax_plan.text(2.80, 10.15, "8. CONTROL DE APROXIMACIÓN (APP)\n32.20 m²", ha='center', va='center',
                 fontsize=8.5, fontweight='bold', color='#111111', zorder=10, linespacing=1.35)

    # =============================================================
    # F. ZONA 9: MIRADOR PANORÁMICO (Y in [13.15, 17.85]) - SIN TECHO
    # =============================================================
    # Parámetros del semicírculo del mirador
    # Base: Y = 13.15, X in [0.00, 5.60].
    # Tramo recto vertical hasta Y = 14.30, y cúpula con radio 2.80m en X y 3.55m en Y hasta Y = 17.85
    R_x = 2.80
    R_y = 3.55
    pts_mir = [(0.00, 13.15), (0.00, 14.30)]
    for i in range(61):
        ang = math.pi - math.pi * (i / 60)
        px = 2.80 + R_x * math.cos(ang)
        py = 14.30 + R_y * math.sin(ang)
        pts_mir.append((px, py))
    pts_mir.append((5.60, 14.30))
    pts_mir.append((5.60, 13.15))

    # Relleno gris para zona exterior sin techo
    patch_mir = patches.Polygon(pts_mir, closed=True, facecolor=c_unroofed, edgecolor='none', zorder=1)
    ax_plan.add_patch(patch_mir)

    # Barandal continuo
    xs_b = [p[0] for p in pts_mir]
    ys_b = [p[1] for p in pts_mir]
    ax_plan.plot(xs_b, ys_b, color='#222222', linewidth=2.2, zorder=5)

    # Balustres perimetrales
    for i in range(0, len(xs_b), 4):
        if ys_b[i] <= 14.30:
            sign = 1 if xs_b[i] > 2.80 else -1
            ax_plan.plot([xs_b[i], xs_b[i] - sign * 0.12], [ys_b[i], ys_b[i]], color='#222222', linewidth=1.2, zorder=5)
        else:
            vx = xs_b[i] - 2.80
            vy = ys_b[i] - 14.30
            norm = math.hypot(vx, vy)
            if norm > 0:
                ax_plan.plot([xs_b[i], xs_b[i] - 0.12 * vx / norm],
                             [ys_b[i], ys_b[i] - 0.12 * vy / norm], color='#222222', linewidth=1.2, zorder=5)

    # Eje vertical con hueco para no colisionar con los textos
    ax_plan.plot([2.80, 2.80], [13.30, 14.05], color='#888888', linestyle='--', linewidth=1.0, zorder=3)
    ax_plan.plot([2.80, 2.80], [15.25, 17.85], color='#888888', linestyle='--', linewidth=1.0, zorder=3)
    ax_plan.text(2.62, 16.00, "4,70 m", ha='right', va='center', rotation=90,
                 fontsize=8.5, fontweight='bold', color=c_dim)

    # Rótulo de Mirador con tipografía idéntica a 6 y 7
    ax_plan.text(2.80, 14.65, "9. MIRADOR PANORÁMICO\n20.67 m²", ha='center', va='center',
                 fontsize=8.2, fontweight='bold', color='#111111', zorder=10,
                 bbox=dict(boxstyle="square,pad=0.18", facecolor=c_unroofed, edgecolor='none'),
                 linespacing=1.35)

    # =============================================================
    # 4. LÍNEAS DE COTAS GENERALES CON TESTIGOS PROYECTADOS
    # =============================================================
    # Cotas parciales en Y (a la izquierda en X = -1.20)
    dim_x = -1.20
    draw_dim_v(dim_x, -1.00, 0.00, "1,00 m", proj_x=0.00)
    draw_dim_v(dim_x, 0.00, 3.95, "3,95 m", proj_x=0.00)
    draw_dim_v(dim_x, 3.95, 6.15, "2,20 m", proj_x=0.00)
    draw_dim_v(dim_x, 6.15, 7.40, "1,25 m", proj_x=0.00)
    draw_dim_v(dim_x, 7.40, 13.15, "5,75 m", proj_x=0.00)
    draw_dim_v(dim_x, 13.15, 17.85, "4,70 m", proj_x=0.00)

    # Cota total de 18,85 m en X = -2.30 con proyección limpia
    draw_dim_v(-2.30, -1.00, 17.85, "18,85 m", offset=0.32, rotate=True)
    # Proyecciones testigo hacia la cota grande
    ax_plan.plot([0.00, -2.45], [-1.00, -1.00], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)
    ax_plan.plot([2.80, -2.45], [17.85, 17.85], color='#BDC3C7', linestyle=':', linewidth=0.8, zorder=2)

    # Horizontal al fondo inferior (ancho total de 5,60 m)
    draw_dim_h(0.00, 5.60, -1.70, "5,60 m", proj_y=-1.00)

    plt.savefig(str(PDF_FINAL), format='pdf', bbox_inches='tight', dpi=300)
    plt.savefig(str(PREVIEW_PNG), format='png', bbox_inches='tight', dpi=200)
    plt.close()

    print(f"Lámina oficial generada con éxito en:")
    print(f"PDF: {PDF_FINAL}")
    print(f"PNG: {PREVIEW_PNG}")

if __name__ == "__main__":
    render_official_sheet()
