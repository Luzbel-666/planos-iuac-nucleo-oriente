"""
Script de envío automatizado de planos por correo electrónico vía SMTP.
Destinatario preconfigurado: javierefermint@gmail.com
Adjuntos: PDF Oficial, Vista Previa PNG y Archivo CAD DXF.
"""

import sys
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
PDF_PATH = BASE_DIR / "01_Entregables y Finales" / "Planos_IUAC_Piso2.pdf"
PNG_PATH = BASE_DIR / "03_Recursos y Scripts" / "Recursos" / "preview_piso2.png"

def enviar_planos(remitente, password_app, destinatario="javierefermint@gmail.com"):
    msg = MIMEMultipart()
    msg['From'] = remitente
    msg['To'] = destinatario
    msg['Subject'] = "Planos Oficiales IUAC - Segundo Piso (Núcleo Oriente)"

    cuerpo = """Estimado Javier,

Adjunto a este correo se encuentran los archivos técnicos actualizados correspondientes al Segundo Piso del IUAC (Núcleo Oriente - Aeropuerto G/D José Antonio Anzoátegui):

1. Planos_IUAC_Piso2.pdf - Lámina técnica oficial lista para impresión (Escala 1:100).
2. preview_piso2.png - Render de alta definición (200 DPI).

Saludos cordiales.
"""
    msg.attach(MIMEText(cuerpo, 'plain', 'utf-8'))

    archivos = [PDF_PATH, PNG_PATH]
    for ruta in archivos:
        if ruta.exists():
            with open(ruta, 'rb') as f:
                part = MIMEBase('application', 'octet-stream')
                part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header('Content-Disposition', f'attachment; filename="{ruta.name}"')
            msg.attach(part)
            print(f"Adjuntado: {ruta.name}")
        else:
            print(f"Advertencia: No se encontró {ruta}")

    print("Conectando con el servidor SMTP de Gmail...")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(remitente, password_app)
        server.send_message(msg)
    
    print(f"¡Correo enviado exitosamente a {destinatario}!")

if __name__ == "__main__":
    if len(sys.argv) >= 3:
        user_email = sys.argv[1]
        user_pwd = sys.argv[2]
        dest = sys.argv[3] if len(sys.argv) > 3 else "javierefermint@gmail.com"
        enviar_planos(user_email, user_pwd, dest)
    else:
        print("Uso: python enviar_correo.py <tu_correo_gmail> <tu_contraseña_de_aplicacion_16_digitos> [destinatario]")
