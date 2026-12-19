# Módulo M3 — Scripts de Análisis Satelital y Macro-Zona Deportiva + Comedor

- **Rama Git:** `mod/m3-macro-zona-deportiva`
- **Guía completa:** [`../../../04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/INSTRUCCIONES_M3.md`](../../../04_Trabajo%20en%20equipo/M3_Macro_Zona_Deportiva_Comedor/INSTRUCCIONES_M3.md)
- **Scripts esperados:**
  - Fase 1 (Python estándar): `analisis_satelital_m3.py` → genera `04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/analisis_espacial_m3.json` y láminas en `renders/trabajo/M3_qa/`.
  - Fase 2 (Blender 3.6.23 LTS): `construir_macro_m3.py` → genera `escenas/trabajo/M3_macro_zona_deportiva/escena_macro_zona_deportiva_m3.blend`.
- **Colecciones permitidas:** `M3_Macro_Terreno_y_Vialidad`, `M3_Estacionamiento_y_Pista_Ovalo`, `M3_Area_Deportiva_Integrada`, `M3_Comedor_Integrado`, `M3_Camaras_QA`

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import load_empalme, module_paths

paths = module_paths("M3", ensure_dirs=True)
```
