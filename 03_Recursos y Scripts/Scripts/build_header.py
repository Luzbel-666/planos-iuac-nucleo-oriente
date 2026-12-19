from pathlib import Path
import os
import base64
from reportlab.platypus import SimpleDocTemplate, Paragraph, Image, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

SCRIPT_DIR = Path(__file__).resolve().parent
RECURSOS_DIR = SCRIPT_DIR.parent / "Recursos"

LOGO_PATH = str(RECURSOS_DIR / "logo_iuac.png")
PDF_PATH = str(RECURSOS_DIR / "header_iuac.pdf")
SVG_PATH = str(RECURSOS_DIR / "header_iuac.svg")

def generate_header_pdf_and_svg():
    # 1. Crear documento PDF de Header (ancho: 820pt, alto: 160pt)
    pdf_filename = PDF_PATH
    doc = SimpleDocTemplate(
        pdf_filename,
        pagesize=(820, 160),
        leftMargin=10,
        rightMargin=10,
        topMargin=5,
        bottomMargin=5
    )

    styles = getSampleStyleSheet()
    
    style_line1 = ParagraphStyle(
        'Line1',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=13.5,
        leading=16,
        textColor=colors.HexColor('#0B2847'),
        spaceAfter=2
    )

    style_line2 = ParagraphStyle(
        'Line2',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=18,
        leading=21,
        textColor=colors.HexColor('#D8232A'),
        spaceAfter=3
    )

    style_line3 = ParagraphStyle(
        'Line3',
        parent=styles['Normal'],
        fontName='Times-Italic',
        fontSize=13,
        leading=16,
        textColor=colors.HexColor('#2C3E50'),
        spaceAfter=2
    )

    style_line4 = ParagraphStyle(
        'Line4',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11.5,
        leading=14,
        textColor=colors.HexColor('#555555')
    )

    text_content = [
        Paragraph("ÁREAS RECUPERADAS Y OCUPADAS DEL", style_line1),
        Paragraph("NÚCLEO ORIENTE (ANZOÁTEGUI)", style_line2),
        Paragraph("“Aeropuerto Internacional G/D José Antonio Anzoátegui”", style_line3),
        Paragraph("PLANTA ALTA DEL TERMINAL NACIONAL", style_line4),
    ]

    img = Image(LOGO_PATH, width=200, height=115)

    # Tabla de 2 columnas: Columna 1 = Logo PNG original, Columna 2 = Titulación
    table_data = [[img, text_content]]
    t = Table(table_data, colWidths=[230, 550])
    t.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (0, 0), 'CENTER'),
        ('LEFTPADDING', (1, 0), (1, 0), 15),
        ('LINEAFTER', (0, 0), (0, -1), 1.5, colors.HexColor('#0B2847')),
    ]))

    doc.build([t])
    print(f"Header en PDF generado exitosamente: {PDF_PATH}")

    # 2. Codificar imagen PNG a base64 para incluirla directamente dentro del SVG (100% autónomo)
    with open(LOGO_PATH, "rb") as image_file:
        base64_logo = base64.b64encode(image_file.read()).decode('utf-8')

    svg_content = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="900" height="150" viewBox="0 0 900 150">

  <!-- LOGO OFICIAL EMBEBIDO (PNG BASE64) -->
  <image href="data:image/png;base64,{base64_logo}" x="10" y="10" width="230" height="130" preserveAspectRatio="xMidYMid meet"/>

  <!-- LÍNEA SEPARADORA VERTICAL -->
  <line x1="260" y1="15" x2="260" y2="135" stroke="#0B2847" stroke-width="1.5" opacity="0.4"/>

  <!-- TEXTOS INSTITUCIONALES -->
  <g transform="translate(285, 0)">
    <text x="0" y="38" font-family="Arial, sans-serif" font-size="15" font-weight="bold" fill="#0B2847" letter-spacing="1">ÁREAS RECUPERADAS Y OCUPADAS DEL</text>
    <text x="0" y="66" font-family="Arial, sans-serif" font-size="21" font-weight="900" fill="#D8232A" letter-spacing="0.5">NÚCLEO ORIENTE (ANZOÁTEGUI)</text>
    <text x="0" y="94" font-family="Georgia, serif" font-size="15" font-style="italic" fill="#2C3E50">“Aeropuerto Internacional G/D José Antonio Anzoátegui”</text>
    <text x="0" y="120" font-family="Arial, sans-serif" font-size="13.5" font-weight="bold" fill="#555555" letter-spacing="0.8">PLANTA ALTA DEL TERMINAL NACIONAL</text>
  </g>
</svg>'''

    with open(SVG_PATH, "w", encoding="utf-8") as f:
        f.write(svg_content)
    print(f"Header en SVG generado exitosamente (con PNG en base64): {SVG_PATH}")

if __name__ == "__main__":
    generate_header_pdf_and_svg()
