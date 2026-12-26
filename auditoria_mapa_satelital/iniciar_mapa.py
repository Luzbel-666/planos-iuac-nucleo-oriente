"""
auditoria_mapa_satelital/iniciar_mapa.py

Lanzador local ligero para abrir el Mapa Satelital Interactivo de Auditoría IUAC / SVBC.
Uso:
  python auditoria_mapa_satelital/iniciar_mapa.py
  python auditoria_mapa_satelital/iniciar_mapa.py --no-browser --port 8765
"""
from __future__ import annotations

import argparse
import functools
import http.server
import mimetypes
import socket
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("text/css", ".css")


def find_free_port(preferred: int) -> int:
    for p in range(preferred, preferred + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return preferred


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor local del Mapa Satelital IUAC / SVBC")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    port = find_free_port(args.port)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"[IUAC MAPA SATELITAL] Sirviendo {ROOT}")
    print(f"[URL] {url}")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[OK] Servidor detenido.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
