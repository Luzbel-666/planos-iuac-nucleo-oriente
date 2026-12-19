"""
scripts/preparar_senalizacion_planta_alta.py

Genera los mapas PBR de alta resolución (2048 px: _color, _metallic, _roughness,
_bump) para las 10 placas arquitectónicas de Planta Alta Recuperada en:
    escenas/assets/textures/senalizacion_pa/
y una hoja de contacto 2D en:
    renders/planta_alta_qa/preview_placas_pa_2d.png

Reutiliza exactamente el mismo diseño y motor PBR de `scripts/preparar_senalizacion.py`.
Para el Baño de Uso Múltiple (Zona 4) se reutilizan las texturas existentes de
`bano_mixto` en `escenas/assets/textures/senalizacion/` junto con el modelo 3D
`escenas/assets/models/senalizacion/metal_3d_bathroom_signage.blend`.
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import preparar_senalizacion as base_sig  # noqa: E402

TEX_DIR_PA = PROJECT_ROOT / "escenas" / "assets" / "textures" / "senalizacion_pa"
PREVIEW_PATH_PA = PROJECT_ROOT / "renders" / "planta_alta_qa" / "preview_placas_pa_2d.png"

# (id, kicker, title, width_m, height_m)
PA_ROOM_PLAQUES: tuple[tuple[str, str, str, float, float], ...] = (
    ("jefatura_nucleo",    "DIRECCIÓN",      "JEFATURA DE NÚCLEO",     0.32, 0.10),
    ("coord_academica_pa", "ADMINISTRACIÓN", "COORDINACIÓN ACADÉMICA", 0.34, 0.10),
    ("aulas_alfa_bravo",   "ACCESO",         "AULAS ALFA · BRAVO",     0.32, 0.095),
    ("aula_alfa",          "AULA",           "ALFA",                   0.26, 0.095),
    ("aula_bravo",         "AULA",           "BRAVO",                  0.26, 0.095),
    ("aula_charlie",       "AULA",           "CHARLIE",                0.28, 0.095),
    ("deposito_1",         "SERVICIOS",      "DEPÓSITO 1",             0.26, 0.095),
    ("deposito_2",         "SERVICIOS",      "DEPÓSITO 2",             0.26, 0.095),
    ("aula_delta",         "AULA",           "DELTA",                  0.26, 0.095),
    ("aula_eco",           "AULA",           "ECO",                    0.26, 0.095),
)


def main() -> None:
    TEX_DIR_PA.mkdir(parents=True, exist_ok=True)
    # Redirigir TEX_DIR del módulo base a senalizacion_pa
    base_sig.TEX_DIR = TEX_DIR_PA

    generated: list[Path] = []
    for idx, (stem, kicker, title, wm, hm) in enumerate(PA_ROOM_PLAQUES, start=1):
        p = base_sig.generate_room_plaque(stem, kicker, title, wm, hm, seed=500 + idx)
        generated.append(p)

    # Verificar que bano_mixto exista para reutilización
    bano_color = PROJECT_ROOT / "escenas" / "assets" / "textures" / "senalizacion" / "bano_mixto_color.png"
    assert bano_color.exists(), f"Falta textura bano_mixto_color.png en {bano_color}"
    assert base_sig.MODEL_DEST.exists(), f"Falta modelo 3D de señalización baño en {base_sig.MODEL_DEST}"

    base_sig.build_contact_sheet(generated + [bano_color], PREVIEW_PATH_PA)
    print(f"[OK] Generados {len(generated)} sets PBR ({len(generated) * 4} mapas PNG) en {TEX_DIR_PA}.")


if __name__ == "__main__":
    main()
