# Módulo M4 — Scripts de Mejora del Ecosistema / Mapa Maestro SVBC

- **Rama Git:** `mod/m4-ecosistema-svbc`
- **Guía completa:** [`../../../04_Trabajo en equipo/M4_Ecosistema_Mapa_SVBC/INSTRUCCIONES_M4.md`](../../../04_Trabajo%20en%20equipo/M4_Ecosistema_Mapa_SVBC/INSTRUCCIONES_M4.md)
- **Script principal esperado:** `mejorar_svbc_m4.py` (y `qa_render_m4.py` opcional)
- **Salida `.blend`:** `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend`
- **Renders QA:** `renders/trabajo/M4_qa/`
- **Colecciones permitidas:** `M4_SVBC_Terreno_AltaRes`, `M4_SVBC_Pistas_PBR`, `M4_SVBC_Vegetacion_Entorno_IUAC`, `M4_SVBC_Detalles_Prioritarios`, `M4_SVBC_Camaras_QA`
- **Slots vacíos reservados:** `00_Slot_Edificio_IUAC_M1_M2`, `00_Slot_Macro_Zona_Deportiva_M3`
- **Advertencia:** NO ejecutar `scripts/construir_aeropuerto_svbc_blender.py` (no existe `assets/aeropuerto_svbc_fsx/raw/`). Abrir `escenas/escena_aeropuerto_svbc.blend` de forma no destructiva.

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import check_blender_36, load_empalme, module_paths, make_col, get_bsdf, pack_and_save

check_blender_36()
paths = module_paths("M4", ensure_dirs=True)
```
