"""
Script Maestro de Generación y Compilación de Planos IUAC
Núcleo Oriente - Aeropuerto Internacional G/D José Antonio Anzoátegui

Ejecuta todos los generadores técnicos y compila el dossier único oficial:
'Planos_IUAC_Completo_Nucleo_Oriente.pdf'
"""

from pathlib import Path
import subprocess
import sys
import fitz  # PyMuPDF

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent.parent
FINALES_DIR = BASE_DIR / "01_Entregables y Finales"

PLANOS = [
    ("exportar_lamina_planta_alta.py", FINALES_DIR / "Planos_IUAC_Planta_Alta_Recuperada.pdf", "1. Planta Alta Recuperada (Área Recuperada y Ocupada)"),
    ("exportar_lamina_rao.py", FINALES_DIR / "Planos_IUAC_Distribucion_General_RAO.pdf", "2. Distribución General RAO (Planta Baja - Área Solicitada)"),
    ("exportar_lamina_piso2.py", FINALES_DIR / "Planos_IUAC_Piso2.pdf", "3. Segundo Piso (Piso 2 - Área Solicitada)"),
    ("exportar_lamina_piso3.py", FINALES_DIR / "Planos_IUAC_Piso3.pdf", "4. Tercer Piso (Piso 3 Torre de Control - Área Solicitada)"),
    ("exportar_lamina_comedor.py", FINALES_DIR / "Planos_IUAC_Comedor.pdf", "5. Comedor General y Sanitarios (Área Solicitada)"),
    ("exportar_lamina_area_deportiva.py", FINALES_DIR / "Planos_IUAC_Area_Deportiva.pdf", "6. Área Deportiva y Recreativa (Área Solicitada)")
]

DOSSIER_FINAL = FINALES_DIR / "Planos_IUAC_Completo_Nucleo_Oriente.pdf"

def generar_todos(regenerar=True):
    print("=" * 70)
    print(" INICIANDO COMPILACIÓN TÉCNICA - PLANOS IUAC NÚCLEO ORIENTE")
    print("=" * 70)

    if regenerar:
        for script_name, pdf_path, descripcion in PLANOS:
            script_path = SCRIPT_DIR / script_name
            print(f"\n[Generando] {descripcion}...")
            res = subprocess.run([sys.executable, str(script_path)], capture_output=True, text=True, errors='replace')
            if res.returncode == 0:
                print(f"  [OK] Completado con exito: {pdf_path.name}")
            else:
                print(f"  [ERROR] Fallo en {script_name}:\n{res.stderr}")
                return False

    print("\n" + "=" * 70)
    print(" COMPILANDO DOSSIER MAESTRO MULTIPAGINA...")
    print("=" * 70)

    dossier = fitz.open()
    for _, pdf_path, desc in PLANOS:
        if not pdf_path.exists():
            print(f"Error: No se encontro el archivo {pdf_path}")
            return False
        doc_sheet = fitz.open(str(pdf_path))
        try:
            dossier.insert_pdf(doc_sheet)
        except Exception:
            clean_bytes = doc_sheet.tobytes(deflate=True, clean=True)
            clean_doc = fitz.open("pdf", clean_bytes)
            dossier.insert_pdf(clean_doc)
            clean_doc.close()
        doc_sheet.close()
        print(f"  + Insertada lamina: {desc} ({pdf_path.name})")

    dossier.save(str(DOSSIER_FINAL), garbage=4, deflate=True)
    dossier.close()

    print(f"\n[OK] Dossier maestro generado con exito en:")
    print(f"  {DOSSIER_FINAL}")
    print(f"  Total de laminas: {len(PLANOS)}")
    print("=" * 70)
    return True

if __name__ == "__main__":
    generar_todos()
