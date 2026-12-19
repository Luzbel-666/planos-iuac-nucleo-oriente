# Scripts Modulares de Trabajo en Equipo (`scripts/modulos/`)

Esta carpeta organiza todo el código **nuevo** desarrollado en paralelo por los 4 módulos del equipo (`M1`..`M4`), **sin mover ni romper** ninguno de los scripts legacy que ya existen en `scripts/*.py` y `03_Recursos y Scripts/Scripts/*.py`.

## Regla de Separación: Legacy vs. Modulos

### Scripts legacy (SOLO LECTURA — no mover ni renombrar)
- `scripts/*.py` (26 scripts base: `construir_fachada_360.py`, `interior_fachada_360.py`, `generar_planta_alta_3d.py`, `generar_comedor_3d.py`, `construir_escena_area_deportiva.py`, `construir_aeropuerto_svbc_blender.py`, `qa_render_*.py`, etc.).
- `03_Recursos y Scripts/Scripts/*.py` (15 scripts de láminas PDF 2D y especificaciones).

### Código nuevo del equipo (editable por módulo)
- `_common.py`: helpers compartidos (`load_empalme`, `module_paths`, `check_blender_36`, `get_bsdf`, `make_col`, `pack_and_save`).
- `m1_ensamblaje_edificio/`: ensamblaje de PB Ala Este + Planta Alta + Piso 2 APP dentro de `escena_fachada_360.blend`.
- `m2_torre_control_twr/`: modelado realista interior de la Cabina TWR (Piso 3) en coords exactas de Fachada 360.
- `m3_macro_zona_deportiva/`: análisis satelital (`analisis_espacial_m3.json`) + macro-zona deportiva, estacionamiento, pista/óvalo y comedor.
- `m4_ecosistema_svbc/`: mejoras PBR de pistas, terreno y vegetación prioritaria del mapa maestro `escena_aeropuerto_svbc.blend`.

Consulta [`../../04_Trabajo en equipo/README_EQUIPO.md`](../../04_Trabajo%20en%20equipo/README_EQUIPO.md) y [`../../04_Trabajo en equipo/empalme_maestro.json`](../../04_Trabajo%20en%20equipo/empalme_maestro.json) antes de crear scripts nuevos.
