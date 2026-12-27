"""Script de envío automatizado de planos por correo electrónico vía SMTP SSL.

Credenciales seguras: NO se aceptan contraseñas por línea de comandos (`sys.argv`).
Variables de entorno requeridas:
    - `SMTP_USER`: correo remitente de Gmail.
    - `SMTP_APP_PASSWORD`: contraseña de aplicación (o ingreso interactivo vía `getpass`).
    - `IUAC_DEST_EMAIL`: destinatario del envío.
Adjuntos: PDF oficial y vista previa PNG.
"""

from __future__ import annotations

import getpass
import os
import smtplib
import sys
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent.parent
PDF_PATH = BASE_DIR / "01_Entregables y Finales" / "Planos_IUAC_Piso2.pdf"
PNG_PATH = BASE_DIR / "03_Recursos y Scripts" / "Recursos" / "preview_piso2.png"


def enviar_planos(remitente: str, password_app: str, destinatario: str) -> None:
    """Envía los archivos de Piso 2 vía SMTP SSL de Gmail."""
    user = remitente.strip()
    pwd = password_app.strip()
    dest = destinatario.strip()
    if not user or not pwd or not dest:
        raise ValueError("Se requieren SMTP_USER, SMTP_APP_PASSWORD e IUAC_DEST_EMAIL no vacíos.")

    msg = MIMEMultipart()
    msg["From"] = user
    msg["To"] = dest
    msg["Subject"] = "Planos Oficiales IUAC - Segundo Piso (Núcleo Oriente)"

    cuerpo = """Estimado equipo IUAC,

Adjunto a este correo se encuentran los archivos técnicos actualizados correspondientes al Segundo Piso del IUAC (Núcleo Oriente - Aeropuerto G/D José Antonio Anzoátegui):

1. Planos_IUAC_Piso2.pdf - Lámina técnica oficial lista para impresión (Escala 1:100).
2. preview_piso2.png - Render de alta definición (200 DPI).

Saludos cordiales.
"""
    msg.attach(MIMEText(cuerpo, "plain", "utf-8"))

    for ruta in (PDF_PATH, PNG_PATH):
        if ruta.exists():
            part = MIMEBase("application", "octet-stream")
            part.set_payload(ruta.read_bytes())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f'attachment; filename="{ruta.name}"')
            msg.attach(part)
            print(f"Adjuntado: {ruta.name}")
        else:
            print(f"Advertencia: No se encontró {ruta}")

    print("Conectando con el servidor SMTP de Gmail...")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(user, pwd)
        server.send_message(msg)

    print(f"¡Correo enviado exitosamente a {dest}!")


def main() -> int:
    user_email = os.environ.get("SMTP_USER", "").strip()
    user_pwd = os.environ.get("SMTP_APP_PASSWORD", "").strip()
    dest_email = os.environ.get("IUAC_DEST_EMAIL", "").strip()

    if len(sys.argv) > 1:
        print(
            "ERROR: Por seguridad ya no se aceptan credenciales por argumentos CLI.\n"
            "Configura las variables de entorno SMTP_USER, SMTP_APP_PASSWORD e IUAC_DEST_EMAIL.",
            file=sys.stderr,
        )
        return 2

    if not user_email or not dest_email:
        print(
            "Uso seguro (sin contraseñas en CLI):\n"
            "  SMTP_USER='tu@gmail.com' IUAC_DEST_EMAIL='destino@dominio.com' \\\n"
            "  SMTP_APP_PASSWORD='xxxx xxxx xxxx xxxx' python \"03_Recursos y Scripts/Scripts/enviar_correo.py\"\n"
            "(Si omites SMTP_APP_PASSWORD en una terminal interactiva, se pedirá vía getpass.)",
            file=sys.stderr,
        )
        return 2

    if not user_pwd:
        if sys.stdin.isatty():
            user_pwd = getpass.getpass("SMTP App Password: ").strip()
        else:
            print("ERROR: Falta variable de entorno SMTP_APP_PASSWORD.", file=sys.stderr)
            return 2

    enviar_planos(user_email, user_pwd, dest_email)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
