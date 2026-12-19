# Módulo M3 — Análisis Satelital y Macro-Zona Deportiva + Comedor + Estacionamiento + Pista/Óvalo

## 1. Objetivo (en 2 Fases)
Representar fielmente **todo el gran espacio exterior** que abarca la zona deportiva del IUAC a partir de **imágenes satelitales reales**, integrando el estacionamiento, la gran zona con forma de pista/óvalo de carreras y encajando dentro de ese terreno los dos módulos ya construidos: **`escena_area_deportiva_colab.blend`** y **`escena_comedor.blend`**.

- **Fase 1 (PRIORITARIA — antes de mover nada en 3D):** ubicación exacta georreferenciada, análisis espacial con imágenes satelitales de alta resolución y publicación de `analisis_espacial_m3.json`.
- **Fase 2:** modelado de la macro-zona (terreno, vialidades, estacionamiento, pista/óvalo, bordes y vegetación) y ensamblaje de `escena_area_deportiva_colab.blend` + `escena_comedor.blend` dentro de una sola escena coherente.

---

## 2. Propiedad Exclusiva y Ramas
- **Rama Git:** `mod/m3-macro-zona-deportiva`
- **Scripts (GitHub):** `scripts/modulos/m3_macro_zona_deportiva/`
- **Análisis y JSON (GitHub):** `04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/analisis_espacial_m3.json`
- **Textures / Models (Drive):** `escenas/assets/textures/m3_macro_deportiva/` · `escenas/assets/models/m3_macro_deportiva/`
- **Entregable `.blend` (Drive):** `escenas/trabajo/M3_macro_zona_deportiva/escena_macro_zona_deportiva_m3.blend`
- **Renders QA (Drive):** `renders/trabajo/M3_qa/`
- **Colecciones propias permitidas:** `M3_Macro_Terreno_y_Vialidad`, `M3_Estacionamiento_y_Pista_Ovalo`, `M3_Area_Deportiva_Integrada`, `M3_Comedor_Integrado`, `M3_Camaras_QA`

### Archivos y Fotos de SOLO LECTURA (NO modificar)
- `escenas/escena_area_deportiva_colab.blend` (`80.00 × 40.00 m = 3,200 m²`, origen local `(0,0)` esquina SO de la parcela)
- `escenas/escena_comedor.blend` (`15.45 × 9.95 m = 153.72 m²`, origen local `(0,0)` esquina SO interior)
- `escenas/escena_aeropuerto_svbc.blend` *(solo referencia de coordenadas y ortofoto)*
- `assets/aeropuerto_svbc_fsx/converted/ortho_bounds.json` y `resumen_escena_svbc.json`
- `scripts/construir_escena_area_deportiva.py`, `scripts/generar_comedor_3d.py`, `scripts/descargar_pbr_y_satelite_fachada.py`
- `01_Entregables y Finales/Planos_IUAC_Area_Deportiva.pdf`, `Planos_IUAC_Comedor.pdf`
- `Banco de Fotos/Zona Cancha/` y `Banco de Fotos/Comedor/` y `Banco de Fotos/18. Área Comedor/`
- `04_Trabajo en equipo/empalme_maestro.json`

---

## 3. Referencia de Georreferenciación SVBC (`empalme_maestro.json`)
Para que tu macro-zona encaje exactamente en **`M4`** (`escena_aeropuerto_svbc_m4.blend`):
- **Origen SVBC `(0, 0)`:** `Terminal_2` → `lat = 10.107926`, `lon = -64.685611`, `elev = 7.62 m`.
- **Cobertura actual de ortofoto SVBC (`ortho_bounds.json`):** `lat [10.0824455, 10.1311168]`, `lon [-64.7149658, -64.6655273]`, zoom 16 (`2304×2304 px`).
- Puedes descargar tiles satelitales `z=19/20` (similar a `scripts/descargar_pbr_y_satelite_fachada.py`) para trazar con precisión métrica la pista/óvalo, estacionamiento, accesos y ubicación de la cancha y del comedor.

---

## 4. Entregables por Fase

### Fase 1 — Análisis Espacial y Ubicación (primero!)
1. Lámina(s) diagnóstica(s) con ortofoto satelital de alta resolución (guardadas en `renders/trabajo/M3_qa/`) mostrando:
   - Contorno total de la macro-zona y dimensiones reales en metros.
   - Estacionamiento y accesos viales.
   - Trazado exacto de la zona tipo pista de carreras / óvalo.
   - Huellas proyectadas de **`80×40 m`** (Área Deportiva) y **`15.45×9.95 m`** (Comedor) verificando que caben sin solapamiento.
2. Archivo **`04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/analisis_espacial_m3.json`** con:
   - `lat_centro`, `lon_centro`
   - `svbc_x_m`, `svbc_y_m`, `svbc_z_m`, `rot_z_deg` (conversión exacta al sistema de `escena_aeropuerto_svbc.blend`)
   - `poligono_macro_m`, `estacionamiento_bbox_m`, `pista_ovalo_geometria_m`
   - `area_deportiva_pose_local` (`x, y, z, rot_z_deg`)
   - `comedor_pose_local` (`x, y, z, rot_z_deg`)
   *(Avisar al equipo al terminar Fase 1 para volcar el anclaje en `empalme_maestro.json` y que `M4` reserve esa franja sin taparla con vegetación).*

### Fase 2 — Escena 3D de la Macro-Zona
1. Script reproducible en `scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py` (Blender **3.6.23 LTS** + `scripts/modulos/_common.py`).
2. Modelar terreno con ortofoto z19/z20 + PBR, vialidad, estacionamiento (demarcación, brocales, islas), la pista/óvalo de carreras, aceras de conexión y vegetación perimetral.
3. Hacer `append` (sin modificar los originales) de `escena_area_deportiva_colab.blend` y `escena_comedor.blend` en `M3_Area_Deportiva_Integrada` y `M3_Comedor_Integrado` usando las poses del JSON de Fase 1.
4. Guardar empaquetado (`pack_all` + `compress=True`) en `escenas/trabajo/M3_macro_zona_deportiva/escena_macro_zona_deportiva_m3.blend`.
5. Generar mínimo 6 renders QA en `renders/trabajo/M3_qa/` (cenital ortográfica comparada con satélite, aéreas SO/NE, vista estacionamiento + acceso comedor, vista pista/óvalo + cancha).

---

## 5. Prompt listo para pegar en Antigravity

```text
Trabaja en el módulo M3 del proyecto Planos IUAC.
1. Asegúrate de estar en la rama Git `mod/m3-macro-zona-deportiva`.
2. Lee primero `04_Trabajo en equipo/README_EQUIPO.md`, `04_Trabajo en equipo/empalme_maestro.json` y `04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/INSTRUCCIONES_M3.md`.
3. NO modifiques `escena_area_deportiva_colab.blend`, `escena_comedor.blend`, `escena_aeropuerto_svbc.blend` ni scripts fuera de `scripts/modulos/m3_macro_zona_deportiva/`.
4. FASE 1 (primero, antes de construir el 3D completo): analiza imágenes satelitales de alta resolución del sector de la cancha/zona deportiva del aeropuerto SVBC (puedes reutilizar la lógica de tiles de `scripts/descargar_pbr_y_satelite_fachada.py`), mide en metros la macro-zona completa (incluyendo estacionamiento y la gran zona con forma de pista de carreras/óvalo), ubica con exactitud `80×40 m` (Área Deportiva) y `15.45×9.95 m` (Comedor), genera una lámina cenital en `renders/trabajo/M3_qa/` y guarda todos los datos de georreferenciación y poses en `04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/analisis_espacial_m3.json`.
5. Pídele confirmación al usuario tras mostrar la lámina satelital de Fase 1 antes de pasar a Fase 2 (`scripts/modulos/m3_macro_zona_deportiva/construir_macro_m3.py` -> `escenas/trabajo/M3_macro_zona_deportiva/escena_macro_zona_deportiva_m3.blend` con Blender 3.6.23 LTS, `pack_all()` y renders QA).
6. Sube avances y JSON únicamente en la rama `mod/m3-macro-zona-deportiva`.
```
