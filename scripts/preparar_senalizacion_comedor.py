"""
scripts/preparar_senalizacion_comedor.py

Genera los mapas PBR de alta resolución (2048 px: _color, _metallic, _roughness,
_bump) para la placa arquitectónica del Comedor General en:
    escenas/assets/textures/senalizacion_comedor/
y una hoja de contacto 2D en:
    renders/comedor_qa/preview_placas_comedor_2d.png

Reutiliza exactamente el mismo diseño y motor PBR de `scripts/preparar_senalizacion.py`.
Para los Sanitarios 1 y 2 se reutilizan las texturas PBR existentes de
`bano_damas` y `bano_caballeros` en `escenas/assets/textures/senalizacion/` junto
con el modelo 3D `escenas/assets/models/senalizacion/metal_3d_bathroom_signage.blend`.

Uso:
    python scripts/preparar_senalizacion_comedor.py
"""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

import preparar_senalizacion as base_sig  # noqa: E402

TEX_DIR_COMEDOR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "senalizacion_comedor"
PREVIEW_PATH_COMEDOR = PROJECT_ROOT / "renders" / "comedor_qa" / "preview_placas_comedor_2d.png"

# (id, kicker, title, width_m, height_m)
COMEDOR_ROOM_PLAQUES: tuple[tuple[str, str, str, float, float], ...] = (
    ("comedor_general", "SERVICIOS ESTUDIANTILES", "COMEDOR GENERAL", 0.34, 0.105),
    ("cocina_comedor", "SERVICIO DE COMEDOR", "ÁREA DE COCINA", 0.30, 0.10),
)


def main() -> None:
    TEX_DIR_COMEDOR.mkdir(parents=True, exist_ok=True)
    PREVIEW_PATH_COMEDOR.parent.mkdir(parents=True, exist_ok=True)

    # Redirigir TEX_DIR del módulo base a senalizacion_comedor
    base_sig.TEX_DIR = TEX_DIR_COMEDOR

    generated: list[Path] = []
    for idx, (stem, kicker, title, wm, hm) in enumerate(COMEDOR_ROOM_PLAQUES, start=1):
        p = base_sig.generate_room_plaque(stem, kicker, title, wm, hm, seed=700 + idx)
        generated.append(p)

    # Verificar que bano_damas, bano_caballeros y el modelo 3D existan para reutilización
    base_tex_dir = PROJECT_ROOT / "escenas" / "assets" / "textures" / "senalizacion"
    bano_damas = base_tex_dir / "bano_damas_color.png"
    bano_caballeros = base_tex_dir / "bano_caballeros_color.png"
    assert bano_damas.exists(), f"Falta textura bano_damas_color.png en {bano_damas}"
    assert bano_caballeros.exists(), f"Falta textura bano_caballeros_color.png en {bano_caballeros}"
    assert base_sig.MODEL_DEST.exists(), f"Falta modelo 3D de señalización baño en {base_sig.MODEL_DEST}"

    base_sig.build_contact_sheet(generated + [bano_damas, bano_caballeros], PREVIEW_PATH_COMEDOR)
    print(f"[OK] Generados {len(generated)} sets PBR ({len(generated) * 4} mapas PNG) en {TEX_DIR_COMEDOR}.")
    print(f"[OK] Hoja de contacto guardada en {PREVIEW_PATH_COMEDOR}.")


if __name__ == "__main__":
    main()
