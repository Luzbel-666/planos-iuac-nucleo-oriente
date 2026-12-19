# Módulo M2 — Scripts de Interior Realista Cabina TWR (Piso 3)

- **Rama Git:** `mod/m2-torre-control-twr`
- **Guía completa:** [`../../../04_Trabajo en equipo/M2_Torre_Control_TWR_Interior/INSTRUCCIONES_M2.md`](../../../04_Trabajo%20en%20equipo/M2_Torre_Control_TWR_Interior/INSTRUCCIONES_M2.md)
- **Scripts:**
  - `extraer_base_twr_m2.py` *(incluido)*: clona los 41 objetos reales `Piso3_*` / `TWR_*` desde `escenas/escena_fachada_360.blend` (sin `Tmp_TWR_*`) hacia `escenas/trabajo/M2_torre_control_twr/base_clonada_twr_piso3.blend` y audita medidas vs. `Planos_IUAC_Piso3.pdf`.
  - `construir_twr_m2.py` *(por crear)*: construye el interior realista sobre el clon y guarda `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend`.
- **Renders QA:** `renders/trabajo/M2_qa/`
- **Colecciones permitidas:** `M2_Base_Clonada_Fachada360_Piso3_TWR`, `M2_TWR_Interior_Realista`, `M2_TWR_Iluminacion_y_Camaras`

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import check_blender_36, load_empalme, module_paths, make_col, get_bsdf, pack_and_save

check_blender_36()
paths = module_paths("M2", ensure_dirs=True)
```
