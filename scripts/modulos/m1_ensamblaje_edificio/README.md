# Módulo M1 — Scripts de Ensamblaje Integral Edificio IUAC

- **Rama Git:** `mod/m1-ensamblaje-edificio`
- **Guía completa:** [`../../../04_Trabajo en equipo/M1_Ensamblaje_Edificio_Fachada360/INSTRUCCIONES_M1.md`](../../../04_Trabajo%20en%20equipo/M1_Ensamblaje_Edificio_Fachada360/INSTRUCCIONES_M1.md)
- **Script principal esperado:** `ensamblar_m1.py` (y `qa_render_m1.py` opcional)
- **Salida `.blend`:** `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend`
- **Renders QA:** `renders/trabajo/M1_qa/`
- **Colecciones permitidas:** `M1_PB_Ala_Este_Integrada`, `M1_PA_Planta_Alta_Integrada`, `M1_Piso2_APP_Integrado`, `M1_Empalmes_y_Huecos`

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import check_blender_36, load_empalme, module_paths, make_col, get_bsdf, pack_and_save

check_blender_36()
paths = module_paths("M1", ensure_dirs=True)
```
