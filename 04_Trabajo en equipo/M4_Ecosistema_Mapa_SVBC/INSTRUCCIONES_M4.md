# Módulo M4 — Ecosistema y Mapa Maestro Aeropuerto SVBC (`escena_aeropuerto_svbc.blend`)

## 1. Objetivo
Mejorar visualmente el verdadero **"mapa maestro" del ecosistema** (`escena_aeropuerto_svbc.blend`): **texturas PBR de pistas, calles de rodaje y plataformas, terreno satelital de mayor nitidez, vegetación 3D realista y mejora de edificios/detalles**, **priorizando el lado alrededor del aeropuerto que nos compete (entorno de `Terminal_2` / IUAC)** antes de integrar finalmente `M1+M2` y `M3`.

---

## 2. Propiedad Exclusiva y Ramas
- **Rama Git:** `mod/m4-ecosistema-svbc`
- **Scripts (GitHub):** `scripts/modulos/m4_ecosistema_svbc/`
- **Textures / Models (Drive):** `escenas/assets/textures/m4_svbc/` · `escenas/assets/models/m4_svbc/`
- **Entregable `.blend` (Drive):** `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend`
- **Renders QA (Drive):** `renders/trabajo/M4_qa/`
- **Colecciones propias permitidas:** `M4_SVBC_Terreno_AltaRes`, `M4_SVBC_Pistas_PBR`, `M4_SVBC_Vegetacion_Entorno_IUAC`, `M4_SVBC_Detalles_Prioritarios`, `M4_SVBC_Camaras_QA`
- **Slots vacíos a dejar preparados para integración final:** `00_Slot_Edificio_IUAC_M1_M2` y `00_Slot_Macro_Zona_Deportiva_M3`

### Archivos de SOLO LECTURA (NO modificar)
- `escenas/escena_aeropuerto_svbc.blend` *(base de partida — abrir y guardar como `escena_aeropuerto_svbc_m4.blend`)*
- `assets/aeropuerto_svbc_fsx/converted/` (`ortho_bounds.json`, `resumen_escena_svbc.json`, `models/*.glb`, `textures/*.png`)
- `scripts/construir_aeropuerto_svbc_blender.py`, `scripts/convertir_texturas_svbc.py`, `scripts/qa_render_aeropuerto_svbc.py`
- `escenas/assets/textures/pbr_fachada/` y `escenas/assets/models/fachada_360/` y `escenas/assets/models/area_deportiva/` (puedes **reutilizar/enlazar** sus texturas PBR y árboles 3D reales en modo lectura)
- `04_Trabajo en equipo/empalme_maestro.json`

---

## 3. Advertencia Técnica Crítica (NO romper)

> [!CAUTION]
> La carpeta `assets/aeropuerto_svbc_fsx/raw/` **NO existe** en el repositorio ni en Drive (solo está `converted/`).
> **NO** re-ejecutes `scripts/construir_aeropuerto_svbc_blender.py` desde cero porque fallará al buscar los `.BGL` originales.
> Trabaja **de forma no destructiva** abriendo `escenas/escena_aeropuerto_svbc.blend` con Blender 3.6.23 LTS, aplicando mejoras por script y guardando en `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend`.

### Texturas DDS faltantes conocidas en el origen FSX (7)
`resumen_escena_svbc.json` reporta estas 7 texturas faltantes:
- `ANT_1_TEXTURE0.DDS`
- `AS332 PP-MUM NO PX_$MPANEL.DDS`, `AS332 PP-MUM NO PX_$MPANEL2.DDS`, `AS332 PP-MUM NO PX_BODENAN.DDS`
- `MI8_EVU_BMP.DDS`, `MI8_EVU_PLYWOOD.DDS`
- `SHADOW.DDS`
Si algún objeto cercano al lado IUAC muestra rosa/magenta por estas texturas, sustituye su material por un PBR limpio en Blender 3.6 (`n.type == 'BSDF_PRINCIPLED'`).

---

## 4. Priorización de Zonas (de mayor a menor)
1. **Prioridad CRÍTICA (trabajar primero y al máximo detalle):**
   - Entorno inmediato de `Terminal_2` (origen `0, 0`), **sin modificar ni borrar `Terminal_2`** (solo dejarlo listo para ocultarse al encajar `M1+M2`).
   - Plataforma de aviación general frente a `Terminal_2` (`aprons`), calles de rodaje conectadas (`taxiways`).
   - Hangares y edificios vecinos del lado IUAC: **`HANAGARES_1`** (`center [116.26, 244.41]`), **`HANAGARES_2`** (`center [106.89, -268.26]`) y **`aduanaseniat`** (`center [197.97, -229.61]`).
   - Franja de acceso vial/estacionamiento y reserva despejada para la **Macro-Zona Deportiva (`M3`)** *(consultar `analisis_espacial_m3.json` cuando Fase 1 de M3 esté lista)*.
2. **Prioridad ALTA:**
   - **Pistas `15/33` (`3012×40 m`) y `02/20` (`3114×40 m`):** reemplazar/enriquecer materiales planos por PBR (asfalto realista, variación macro, marcas viales/umbrales/centerline/touchdown, roughness/normal `Non-Color`, sin tiling repetitivo).
   - **Vegetación 3D:** sustituir planos/billboards `Grass` y añadir vegetación tropical 3D instanciada (compartiendo mallas para cuidar memoria) en bordes viales, perímetro de hangares y alrededores del lado IUAC — **NO** colocar árboles dentro del footprint de `Terminal_2`, pistas, taxiways ni dentro del polígono de `M3`.
   - **Terreno satelital:** parche/overlay de mayor resolución (`z=18/19`) alrededor del cuadrante IUAC fundido limpiamente con `SVBC_ORTHOPHOTO_SAT` (`z=16`).
3. **Prioridad MEDIA:** `SVBC_Terminal` (terminal internacional, `center [335.35, -434.89]`), torres de iluminación/antenas (`LightTower`, `4ltclstr`), aeronaves cercanas.
4. **Prioridad BAJA (no invertir tiempo hasta cerrar 1–2):** Base Aérea militar lado Oeste (`B_Aerea1`, `B_Aerea2`) y bordes lejanos del mapa 5×5 km.

---

## 5. Entregables y Criterios de QA
1. **NO cambiar el origen ni rotar `escena_aeropuerto_svbc.blend`** (`lat 10.107926, lon -64.685611` debe seguir en `(0, 0, 0)` para respetar `transformacion_edificio_a_svbc` y el anclaje de `M3`).
2. Script reproducible no destructivo en `scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py` (Blender **3.6.23 LTS** + `scripts/modulos/_common.py`).
3. Archivo empaquetado (`pack_all` + `orphans_purge` + `compress=True`): `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend`.
4. Mínimo 6 renders QA en `renders/trabajo/M4_qa/` (antes/después aéreo general, `Terminal_2`/IUAC + plataforma, `HANAGARES_1/2` + `aduanaseniat`, detalle rasante de pista/taxiway PBR y vegetación 3D perimetral).
5. Actualizar `04_Trabajo en equipo/estado_modulos.json` y publicar reporte corto de mejoras y consumo de VRAM/vértices en `04_Trabajo en equipo/M4_Ecosistema_Mapa_SVBC/reporte_m4.md`.

---

## 6. Prompt listo para pegar en Antigravity

```text
Trabaja en el módulo M4 del proyecto Planos IUAC.
1. Asegúrate de estar en la rama Git `mod/m4-ecosistema-svbc`.
2. Lee primero `04_Trabajo en equipo/README_EQUIPO.md`, `04_Trabajo en equipo/empalme_maestro.json` y `04_Trabajo en equipo/M4_Ecosistema_Mapa_SVBC/INSTRUCCIONES_M4.md`.
3. CRÍTICO: NO re-ejecutes `scripts/construir_aeropuerto_svbc_blender.py` (no existe `assets/aeropuerto_svbc_fsx/raw/`) y NO sobrescribas `escenas/escena_aeropuerto_svbc.blend` ni cambies su origen `(0,0,0)`.
4. Usa estrictamente Blender 3.6.23 LTS y `scripts/modulos/_common.py`. Abre `escenas/escena_aeropuerto_svbc.blend` de forma no destructiva y escribe un script `scripts/modulos/m4_ecosistema_svbc/mejorar_svbc_m4.py` que:
   - Mejore texturas PBR (asfalto/concreto/marcas/macro-variación/roughness/normal `Non-Color`) en pistas 15/33 y 02/20, calles de rodaje y plataformas priorizando el lado de `Terminal_2` (IUAC).
   - Mejore materiales de `HANAGARES_1`, `HANAGARES_2`, `aduanaseniat` y corrija las 7 texturas DDS faltantes si aparecen en rosa/magenta.
   - Añada vegetación 3D instanciada tropical (reutilizando plantillas de `escenas/assets/models/fachada_360/` y `area_deportiva/`) alrededor del lado IUAC sin invadir pistas, plataformas, `Terminal_2` ni el área de M3.
   - Prepare las colecciones vacías `00_Slot_Edificio_IUAC_M1_M2` y `00_Slot_Macro_Zona_Deportiva_M3` (manteniendo `Terminal_2` intacto por ahora).
   - Guarde empaquetado en `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend` con `pack_all()` y `compress=True`.
5. Genera mínimo 6 renders QA en `renders/trabajo/M4_qa/` (apoyándote en `colab/render_por_modulo.ipynb` si hace falta), documenta cambios en `04_Trabajo en equipo/M4_Ecosistema_Mapa_SVBC/reporte_m4.md`, y haz commit/push únicamente en `mod/m4-ecosistema-svbc`.
```
