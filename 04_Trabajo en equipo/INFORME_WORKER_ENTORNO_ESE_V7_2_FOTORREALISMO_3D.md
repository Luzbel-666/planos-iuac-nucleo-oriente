# Informe Técnico y Especificación de Ejecución para Worker (Edición v2.0) — Fotorrealismo 3D Instanciado del Entorno ESE (`v7_2`), DEM Real y Cerros Tropicales Ultra-Verdes

**Proyecto:** Planos IUAC — Núcleo Oriente (Aeropuerto Internacional G/D José Antonio Anzoátegui, SVBC · Barcelona, Anzoátegui, Venezuela)  
**Fecha / Versión:** `2026-12-29` · **Edición v2.0 (Especificación de Ingeniería Nivel Producción — Auditada Empíricamente)**  
**Escena maestra de partida (INMUTABLE):** `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend` *(copia versionada de trabajo obligatoria: `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend`)*  
**Referencia auditada (paquete T4):** `escenas/trabajo/00_realismo/render_pkg_t4/10_MAESTRO_T4_UNPACKED.blend`  
**Zona objetivo:** Franja recortada superior ESE de **`C2_v7_2_aerea_golden_2k.png`** (`2560×1440`, `u ∈ [0.0, 1.0]`, `v ∈ [0.15, 0.3306]`, azimut `78°–148°` centrado en `113.24° ESE`), cubriendo:
- **Cuadrante cercano `A1` (`2×2 km`):** ENU `X=[150.0, 2150.0]`, `Y=[-1450.0, 550.0]` (`0.98 m/px` a `2048²`).
- **Macro-contexto `A2` (`8×8 km`):** ENU `X=[0.0, 8000.0]`, `Y=[-5500.0, 2500.0]` (`3.91 m/px` a `2048²`).
- **Arco montañoso real ESE (`3.0–24.0 km`):** `X ∈ [1500.0, 24000.0]`, `Y ∈ [-16000.0, 14000.0]` (Naricual, El Pilar, Barbacoas, Vidoño, Valle del Neverí y Serranía del Turimiquire).

> **Qué cambió en la Edición v2.0 (vs. v1.0):**
> Esta versión reemplaza suposiciones por **evidencia empírica verificada en vivo** y elimina 10 riesgos críticos de producción:
> 1. **URL HTTPS pública verificada en vivo de Microsoft Global ML Building Footprints (`quadkey=032320102`, `15.3 MB`)**: conteo real exacto **`2,560` huellas en `A1`** (`12.9×` más que OSM) y **`24,760` en `A2`** (`47×` más que el `.blend` actual), y alerta crítica de que **`properties.height == -1.0` en el 100% (`0/24,760`)**.
> 2. **AWS Mapzen Terrarium DEM `z=12` verificado en vivo** (`~36 KB/tile`): **malla continua real `Cordillera_DEM_Real_ESE_24km`** (`< 5 MB` RAM) en vez de seguir parchando cordones sintéticos BlenderKit, resolviendo de raíz la alineación con `B2`, las brechas laterales y el **origen real de la "grieta triangular blanca" en `(4950, -5350)`** (era una nube blanca `RGB=[255,255,255]` pintada en el mapa satelital `2048²`, NO un hueco hacia el cielo).
> 3. **Hallazgo crítico de doble `Mist` + sol ámbar en `C2_v7_2` (`scripts/realismo/render_piloto_l4.py` L785–889):** el compositor base ya aplica una bruma azul-gris y `set_golden_mist_compositor()` apila encima una **segunda bruma melocotón (`(0.95, 0.80, 0.62)`) sin máscara de cielo**, sobrescribiendo `world.mist_settings` a `start=380 m, depth=4200 m` justo al pie de los cerros! Incluye **matemática exacta RGB compensada** para el sol dorado `(1.0, 0.72, 0.42)`.
> 4. **Arquitectura Urbana Híbrida de 3 Capas Anti-Deformación:** elimina el error v1 de normalizar arquetipos a `1×1×1 m` (tanques ovalados gigantes y ventanas estiradas). Usa **Capa A** (extrusión real 1:1 de polígonos hero en `A1`), **Capa B** (`10` arquetipos a escala métrica real con compensación `TexCoord.Object * INSTANCER(scale_xyz)` **verificada con render real en Blender `3.6.23`**), y **Capa C** (detalles de azotea instanciados a `scale ≈ 1.0`).
> 5. **Optimizaciones críticas Cycles GPU T4:** prohíbe `Random Walk SSS` en `120k` árboles (`Mix Shader(Principled, Translucent, fac=0.10)`), fija `AO.samples = 4, only_local = True`, y desactiva `visible_shadow` en planos satelitales escalonados.
> 6. **Nombres exactos de nodos existentes** verificados en `10_MAESTRO_T4_UNPACKED.blend` (`Mat_INTB_Patio_Grava_2K`, `IUAC_DEP_HSV`, `IUAC_EdgeFade_Mix`, `IUAC_LD3_EarthColMul`).
> 7. **Contratos de gobernanza `sectores_escena.json` y nombres seguros Gate 1–8** (ej. **PROHIBIDO** prefijo `M3_Vehiculo_Via_*` porque Gate 6 exige exactamente `14`!).
> 8. **Reutilización exacta de los scripts oficiales del repo** (`exportar_paquete_render_t4.py`, `auditar_memoria_t4.py`, `render_piloto_l4.py` a **`2560×1440`** con smoke-test `640×360 @ 16 spp` previo, y `auditoria_aerea_zona_recortada_v7_2.py`).
> 9. **4 Blueprints Python copy-paste-ready** (Sección 9) compatibles `3.6.23` y `4.5.9`.
> 10. **Playbook de contingencia y recuperación** (Sección 10).

---

## Instrucción Directa de Ejecución para el Worker

Ejecuta todas las fases en orden estricto:
**Fase 1** (`Scripts 1A y 1B`) → **Gate 2 parcial** → **Fase 2** (`Scripts 2A y 2B`) → **Gate 2** → **Fase 3** (`Scripts 3A y 3B`) → **Fase 4** (`Scripts 4A y 4B` + parche `Mist` en `render_piloto_l4.py`) → **Registro en `04_Trabajo en equipo/sectores_escena.json`** → **Empaquetado T4 (`exportar_paquete_render_t4.py`)** → **Gates 1, 2, 3** → **Smoke-test `C2` `640×360 @ 16 spp`** → **Gates 4 y 5 (`2560×1440` + `A1..A3` @ `128 spp`)**.

Lee primero todos los insumos listados en la **Sección 0.1** (NO repitas la auditoría A/B inicial ya completada). Cumple de forma no negociable todas las reglas inviolables de la **Sección 0.2**:
- **Blender `3.6.23 LTS`** exclusivamente para editar y guardar `.blend` (nunca renderizar finales en `3.6`).
- **Blender `4.5.9 LTS`** + **`AgX - Medium High Contrast`** + **`OPTIX`→`CUDA`→`CUDA tile=256`** + **`OPENIMAGEDENOISE` GPU (`RGB_ALBEDO_NORMAL`, `ACCURATE`)** + **`128 spp`** + **`tex_limit = OFF`** para todo render QA/final.
- **PROHIBIDO `Realize Instances`** en nubes masivas urbanas o forestales.
- **PROHIBIDO `Random Walk SSS`** (`Subsurface Weight`) en bosques/cerros instanciados.
- **PROHIBIDO degradar calidad** (jamás bajar `128 spp` en la entrega final, bajar `tex_limit`, ni caer a `Filmic`/`CPU`). Ante fallo de cuota/sesión/GPU perdida: `T4_HANDOFF_NEEDED.json` con `action = "SWAP_NEW_T4"`. Ante OOM físico persistente tras reintentos sin pérdida: `action = "ESCALATE_HIGHER_RAM_GPU"`.

No declares terminada la tarea hasta aprobar los **5 Gates** (Sección 7) y entregar la comparativa **3-way A/B/C** (`L8 Antes` vs `L9 Después` vs `Google Satellite Real`) verificando **19/19 puntos (`D01..D12` + `D09b` + `M01..M06`)**.

---

## 0. Insumos Verificados, Fuentes Públicas y Reglas Inviolables

### 0.1 Insumos Locales Ya Generados (NO Repetir Auditoría Inicial)

| Insumo | Ruta relativa al repositorio | Especificación / Contenido verificado |
|---|---|---|
| Inventario JSON de discrepancias | `renders/trabajo/00_realismo_qa/auditoria_zona_recortada_v7_2/discrepancias_v7_2.json` | 12 discrepancias `2 km` (`D01..D12`), 6 macro `8 km` (`M01..M06`), 6 `zoom_boxes`. |
| Metadatos geodésicos A/B | `renders/trabajo/00_realismo_qa/auditoria_zona_recortada_v7_2/geodesia_ab_meta.json` | Bbox ENU/WGS84 de `A1`, `A2` y cámara `v7_2` (error ida/vuelta `2.3e-05 m`). |
| Satélite Google `2×2 km` (`z=17`) | `renders/trabajo/00_realismo_qa/auditoria_zona_recortada_v7_2/B1_satelite_google_2km_z17.png` | `2048×2048`, `0.98 m/px`, ENU `X=[150,2150], Y=[-1450,550]`. |
| Referencia híbrida etiquetada `2 km` | `renders/trabajo/00_realismo_qa/auditoria_zona_recortada_v7_2/B1_hybrid_ref_2km.png` | Etiquetas reales de calles, galpones, conjuntos y barrios (`Aerocentro`, `Villas Sucre`, `Bahía Blanca`, `Ciudad Bahía`, `Urdaneta`, `Negro Primero`, `Los Olivos`, `Troncal 9`). |
| Satélite Google `8×8 km` (`z=15`) | `renders/trabajo/00_realismo_qa/auditoria_zona_recortada_v7_2/B2_satelite_google_8km_z15.png` | `2048×2048`, `3.91 m/px`, ENU `X=[0,8000], Y=[-5500,2500]`. Base de verdad para `Río Neverí`, barrios medios y cerros. |
| Referencia híbrida etiquetada `8 km` | `renders/trabajo/00_realismo_qa/auditoria_zona_recortada_v7_2/B2_hybrid_ref_8km.png` | Etiquetas macro (`Los Mesones`, `Urb. El Tamarindo`, `Puente Ayala`, `Mayorquín 2`, `Valle del Neverí`, `Río Neverí`, `Naricual`, `C-2`, `C-3`). |
| Renders base `L8` (ANTES) | `renders/trabajo/00_realismo_qa/auditoria_zona_recortada_v7_2/A1_modelo_cenital_2km.png`, `A2_modelo_cenital_8km.png`, `A3_modelo_oblicua_aerea.png` | `A1`/`A2` `2048²`, `A3` `1920×1080`, Blender `4.5.9 LTS`, `AgX`, `128 spp`, `tex_limit=OFF`. |
| Render hero `C2` `L8` (ANTES) | `renders/trabajo/00_realismo_qa/validacion_l8_4k_t4/C2_v7_2_aerea_golden_2k.png` + `shot_C2_v2.json` | **`2560×1440`**, `108.97 s`, `ram_peak_mb=8780.5`, `vram_used_mb=5258.4`, `OPTIX` + `OIDN`. |
| Láminas A/B y telemetría `A1..A3` | `renders/trabajo/00_realismo_qa/auditoria_zona_recortada_v7_2/AB_01_Zona_Recortada_2km_Limpio.png`, `AB_02_Zona_Recortada_2km_Anotado.png`, `AB_03_Contexto_Macro_8km_Anotado.png`, `AB_04_Split_y_Zooms_Detalle.png`, `AB_Interactivo_Slider.html`, `render_meta_A1.json`, `render_meta_A2.json`, `render_meta_A3.json` | Línea base `VmHWM=8,495.1–8,668.7 MB`, `VmRSS=2,880.2–4,172.7 MB`, `elapsed_s=217.6–747.3 s`. |
| Datasets entorno actuales | `escenas/assets/entorno_50km/entorno_50km_data.npz` (`2.18 MB`), `escenas/assets/entorno_50km/bosque_norte_satelital_candidates.npz` (`0.34 MB`) | Actualmente `entorno_50km_data.npz` solo posee `399` edificios en `A1` y `127` en `X=[2150,8000)`. |
| Scripts oficiales reutilizables | `scripts/realismo/exportar_paquete_render_t4.py`, `scripts/realismo/auditar_memoria_t4.py`, `scripts/realismo/validar_gate_vialidad_svbc.py`, `scripts/realismo/render_piloto_l4.py`, `scripts/realismo/auditoria_aerea_zona_recortada_v7_2.py`, `scripts/realismo/construir_bosque_fondo_oeste_instanciado.py`, `scripts/realismo/analizar_bosque_norte_satelital.py`, `scripts/realismo/aplicar_cerros_blenderkit_y_satelite.py`, `scripts/realismo/aplicar_topografia_real_svbc.py` | Reutilizar directamente; NO duplicar lógica de empaquetado, validación vial ni render T4. |
| Gobernanza base | `04_Trabajo en equipo/INFORME_WORKER_4K_REALISMO_T4.md`, `04_Trabajo en equipo/sectores_escena.json`, `04_Trabajo en equipo/empalme_maestro.json`, `04_Trabajo en equipo/estado_modulos.json` | Reglas maestras, `9` `LOCKED_MATERIALS`, mapa `SEC_01..SEC_09` y contratos de View Layers. |

### 0.2 Fuentes Geoespaciales Públicas Verificadas en Vivo (`2026-12-29`, Sin Auth)

| Fuente | URL / Endpoint exacto verificado | Datos reales medidos en Barcelona (SVBC) | Advertencia crítica |
|---|---|---|---|
| **Microsoft Global ML Building Footprints** (`2026-02-03`) | `https://minedbuildings.z5.web.core.windows.net/global-buildings/2026-02-03/global-buildings.geojsonl/RegionName=Venezuela/quadkey=032320102/part-00109-4feead82-d499-422b-94cb-c036c212127a.c000.csv.gz` (`15.3 MB`, **cubre el 100% de `A2`!**) | `199,862` polígonos totales; **`2,560` polígonos exactos en `A1`**; **`24,760` polígonos exactos en `A2`**. *(Si extiendes `> 8 km` al Este/SE hacia `20 km`, busca el quadkey vecino **`032320013`** en `https://minedbuildings.z5.web.core.windows.net/global-buildings/dataset-links.csv`.)* | **`properties["height"] == -1.0` y `confidence == -1.0` en `0/24,760` (`100%`) de `A2`.** Inferir altura por área/aspecto/OSM/barrio; NO leer `height` ciegamente. |
| **AWS Mapzen Terrarium DEM (`z=12`)** | `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/{tx}/{ty}.png` (`~36 KB/tile`, `~38 m/px`) | Tile SE validado (`12/1312/1932.png`, `36,980 B`): `min=0.0 m`, `p50=17.0 m`, `max=359.0 m`. Fórmula: `elev = (R*256 + G + B/256) - 32768`. | Descargar `z=12` con caché en `escenas/assets/dem_svbc/z12/` (actualmente `escenas/assets/dem_svbc` **NO existe** en el workspace). |
| **OSM Overpass API** | `https://overpass-api.de/api/interpreter` (mirrors: `overpass.kumi.systems`, `lz4.overpass-api.de`) | `A1`: `198` buildings, **`360` highways**, `0` waterways. `A2`: `3,032` buildings, **`1,406` highways**, **`37` waterways**. | Excelente para red vial, `waterway` y etiquetas semánticas (`industrial`, `commercial`, `apartments`, `name`). Insuficiente solo para casas. |
| **Google Satellite (`lyrs=s`)** | Reutilizar fetcher/caché de `scripts/realismo/auditoria_aerea_zona_recortada_v7_2.py` (`renders/trabajo/00_realismo_qa/auditoria_zona_recortada_v7_2/_tile_cache/`) | Reproyección exacta `enu_to_wgs84` → Web Mercator bilineal (`error=2.3e-05 m`). | Inspeccionar visualmente los tiles de `48 km` para evitar nubes blancas sobre cerros. |

### 0.3 Reglas Inviolables (Checklist de Cumplimiento Obligatorio)

1. **Regla de Dos Versiones de Blender:**
   - **Edición y guardado `.blend`:** exclusivamente **Blender `3.6.23 LTS`**, clonando hacia **`escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend`** vía `scripts/iuac_core/mesh_ops.py::safe_save_blend()`.
   - **Render QA/final:** exclusivamente **Blender `4.5.9 LTS`** + `AgX - Medium High Contrast` (`gamma=1.0`) + Cycles GPU (`OPTIX` → `CUDA` → `CUDA tile=256`) + `OPENIMAGEDENOISE` GPU (`RGB_ALBEDO_NORMAL`, `ACCURATE`) + `128 spp` + `tex_limit="OFF"`. Abortar si cae a `Filmic` o `CPU`.
2. **Maestros inmutables (PROHIBIDO sobrescribir in-place):** `09_MAESTRO_REALISMO.blend`, `10_MAESTRO_REALISMO_L4.blend`, `10_MAESTRO_REALISMO_L8_OPT.blend`, `11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend`.
3. **Prohibido `denoiser = "OPTIX"` (CI-enforced):** usar siempre `scripts/iuac_core/render_profile.py::apply_render_profile(..., denoiser="OPENIMAGEDENOISE")`.
4. **Prohibido `Realize Instances` en nubes masivas:** toda nube nueva urbana, de azotea, vehicular o forestal debe usar `GeometryNodeInstanceOnPoints` (`Pick Instance=True`, `Separate Children=True`, `Reset Children=True`, `show_viewport=False`, `show_render=True`).
5. **Protecciones activas intocables:** los **`9` `LOCKED_MATERIALS`** (`Pared_Estuco_Azul_Aviacion`, `Int_Terrazzo_PB_Gris`, `Int_Azul_Liso_PB`, `Int_Techo_Blanco_Mate`, `Int_Pared_Blanca_Satin`, `Int_Zocalo_Gris_Medio`, `Int_Terrazzo_Escalera_Claro`, `Int_Gris_Tablero_Medio`, `Int_Metal_Oscuro`), colección `07_Respaldo_Interior_Temporal` (`143` objs), fachadas IUAC (`01_Ext_Ala_Derecha_IUAC`..`05_Ext_Fachada_Airside`), `INT_FINAL_Edificio_IUAC_Root`, `SVBC_Pistas_15_33_y_02_20`, `M2_Sim_*`, y **Vialidad Gate `8/8 PASS`**.
6. **Contratos de nombres seguros para `validar_gate_vialidad_svbc.py`:**
   - **PROHIBIDO** nombrar nuevos vehículos **`M3_Vehiculo_Via_*`**: **Gate 6** exige estrictamente `len == 14` (`V01..V14`). Usa `ESE_Flota_Troncal9_Pts` y `ESE_EstacNE_Autos_Pts`.
   - **PROHIBIDO** nombrar nuevas calles **`B3_SEG09C_*`** ni **`M3_Av_*`**: Gates 1/2/5 aplican reglas específicas B1/B2/B3. Usa `ESE_Via_*` y `ESE_EstacNE_*`.
7. **Registro obligatorio en `04_Trabajo en equipo/sectores_escena.json`:** toda colección nueva (`Realismo_*` y `_Tpl_*`) debe declararse bajo su sector `SEC_03` / `SEC_06` / `SEC_07` / `SEC_09` para evitar fugas de memoria hacia `VL_Interior_*` y aprobar `auditar_memoria_t4.py`.
8. **Geodesia SSOT:** usar exclusivamente `scripts/iuac_core/geo.py` (`ORIGIN_LAT=10.107926`, `ORIGIN_LON=-64.685611`, `ORIGIN_ELEV=5.0 m`).
9. **Higiene de repositorio y CI:** **cero rutas personales de usuario** y **cero correos personales** en archivos del repo (`tests/test_iuac_core.py::test_no_personal_email_or_user_paths_in_active_files`). Todo script nuevo debe pasar `python -m py_compile -W error::SyntaxWarning` y `python -m pytest -v`.

---

## 1. Diagnóstico Cuantitativo Completo (18 Discrepancias + Bonus + "Smoking Gun" de `Mist`)

### 1.1 Discrepancias en `A1` (`2×2 km`, `X=[150,2150], Y=[-1450,550]`)

| ID | Sev. | ENU / `u` en `v7_2` | Objeto / Material real en `.blend` | Evidencia medida y causa raíz exacta | Fase |
|---|---|---|---|---|---|
| **`D01`** | `CRITICA` | `X=[650.2,920.0], Y=[-550.0,650.2]` (`u=15%–55%`) | `B3_Terreno_Extension_Este_X650` (`B3_Terreno_Extension_PBR`) | Losa procedural beige (`8` verts, `Z=-0.086..-0.098 m`, `0` texturas) que borra **Calle Rómulo Betancourt**, **Villas Sucre**, acceso **Aerocentro Este** y oeste de **Ciudad Bahía**. Sostiene `47` cajas `Horizonte_Silueta_Urbana`, `14` casas `Ent50k` y `374` árboles errantes. *(Verificado: `validar_gate_vialidad_svbc.py` solo la cita en **L546** como candidato opcional Z-fighting de Gate 3; borrarla mantiene `8/8 PASS`.)* | **1A** |
| **`D02`** | `CRITICA` | Corte L `X=650.0, Y=-750.0` (`u=25%–65%`) | `M4_Terreno_Ortofoto_IUAC_z18` (`Mat_M4_Terreno_IUAC_z18_PBR`, `blend=BLEND`) / `SVBC_Terreno_Satelital` (`Mat_SVBC_Ortofoto_Satelital`) | Corte duro `z18` (`0.32 m/px`, `Z=-0.031 m`) → `SVBC_ORTHOPHOTO_SAT.png` (`2304²` = `2.35 m/px`, `Z=-0.10 m`). Ambos materiales tienen **`IUAC_LD3_EarthColMul` (`MULTIPLY fac=0.88`)**, y `SVBC` mezcla `coast_sand_rocks_02_diff_2k.jpg` (`Mix (Legacy)` `fac=0.22`), tiñendo barrios reales de arena marrón. | **1B** |
| **`D03`** | `CRITICA` | `X=[624.0,735.5], Y=[32.0,62.0]` (`u=18%–50%`) | `B3_SEG09C_CORR09_Galpones_Este_*` | La red vial pública 3D muere como muñón en **`X=729.9 m`**. Faltan `Calle Rómulo Betancourt`, `Calle Ciudad Bahía`, `C. Puente Ayala` y malla local `A1`. | **2A** |
| **`D04`** | `CRITICA` | `X=[538.3,2150.0], Y=[-1450.0,550.0]` (`u=10%–57%`) | `Ent50k_Edificaciones_Pts` (`399` en `A1`) + `Horizonte_Silueta_Urbana` (`180` cajas) | **Déficit severo:** `399` edificios en `A1` vs **`2,560` huellas reales en MS ML `032320102`**. Además `Horizonte_Silueta_Urbana` (`180` cajas sin textura) invade `INTB_Aero` (`(637.8,-3.9)`, `(547.4,38.3)`), vías y `B3_X650`. | **1A + 3** |
| **`D05`** | `ALTA` | `X=[150.0,2150.0], Y=[-1450.0,550.0]` (`u=20%–65%`) | `BosqueOeste_Cercano_Pts` (`1,622` en `A1`), `BosqueOeste_Fondo_Pts` (`498`), `Horizonte_Bosque_Perimetral` (`962`), `Horizonte_Palmas_Perimetral` (`139`), `Ent50k_Bosque_Cerca_Broadleaf_Pts` (`322`) | **>3,500 árboles invasores en zona urbana/industrial este** (`374` sobre `B3_X650`, `1,634` en `X=[920..2150]`, `6` en `SVBC_Terminal`). **Causa raíz exacta:** `scripts/realismo/construir_bosque_fondo_oeste_instanciado.py` **L817–827** muestrea hasta `X=+1200`, `+2300` y `+2500` con `_Tpl_shade_tree_a` (`16k tris` c/u). | **1A + 4D** |
| **`D06`** | `CRITICA` | `X≈[1400,2150], Y≈[-1450,550]` (`u=38%`) | Ausente (solo textura `SVBC_ORTHOPHOTO_SAT.png`) | **Troncal 9 / Av. Principal Los Mesones** sin calzadas 3D, mediana, postes ni tráfico; árboles y casitas caen sobre su traza. | **2A** |
| **`D07`** | `ALTA` | `(359.4, -241.4)` (`u=61.9%`) | `Ant_1_01` (`27.9 m`, `ANT_1_TEXTURE0.DDS` faltante) | Monolito blanco visible en `C2` (`4:27 a. m.`), oculto (`hide_render=True`) en `.blend` local (`8:46 a. m.`). **Eliminar definitivamente.** | **1A** |
| **`D08`** | `CRITICA` | `(308.6, -451.7)` (`u=88.4%`) | `AM_US_Navy_Flag` (`hide_render=False`) | Bandera activa de la Armada de EE. UU. heredada de FSX junto al terminal de Barcelona, Venezuela. **Eliminar definitivamente.** | **1A** |
| **`D09`** | `ALTA` | `X=[257,438], Y=[-540,-266]` (`u=66%–85%`) | `SVBC_Terminal` (`38` mats, **`11` sin textura `slot[0..10]`**), `LightTower*` (`×6`, `27.8 m`), `cellAndWeatherTowerFinal_01` (`25.2 m`) | Cian chillón `slot[1]` (`[0.0,0.502,0.502]`), azul `slot[5]`, amarillo `slot[9]` (`[1.0,0.8,0.196]`), blancos puros `slot[8]/[10]`. Torres sobredimensionadas. | **1A** |
| **`D09b` (Bonus)** | `ALTA` | `X≈[320,440], Y≈[-440,-310]` | `B3_SEG09C_CORR06_Loop_Terminal` (Zoom #5 `AB_04`) | Estacionamiento público diagonal al NE de `SVBC_Terminal` borrado en un óvalo liso de asfalto sin islas verdes, cajones ni autos. | **2A** |
| **`D10`** | `MEDIA` | `X=[388.9,624.4], Y=[-20.5,187.6]` (`u=0%–22%`) | `INTB_Patio_Grava_Z2` (`Mat_INTB_Patio_Grava_2K`) + `INTB_Aero_*` | Patio logístico rosado/terroso por **`IUAC_DEP_HSV` + `IUAC_DEP_Tint`** sobre mapas Poly Haven 2K (`sandy_gravel_02` + `rocky_trail_02`). **Conservar mapas 2K y solo neutralizar color.** Faltan contenedores, camiones y nave este. | **2A + 3** |
| **`D11`** | `MEDIA` | `X=[380,560], Y=[-300,-140]` (`u=50%–75%`) | Lote baldío SE terminal | Suelo excesivamente pálido/arenoso frente al matorral oscuro marrón-verdoso de Google Satellite `z=17`. | **2A + 4D** |
| **`D12`** | `MEDIA` | `X=[920,2150], Y=[-1450,-100]` (`u=29%–60%`) | `SVBC_Terreno_Satelital` (`2304²` = `2.35 m/px`) | `Urdaneta`, `Negro Primero`, `Los Olivos`, `C.C. Tamarindo` y `Centro Emp. Oriente` borrosos y sin volumen 3D coherente de techos. | **1B + 3** |

### 1.2 Discrepancias Macro en `A2` (`8×8 km`) y Cordillera + Hallazgo "Smoking Gun" de `Mist`

| ID | Sev. | ENU / `u` en `v7_2` | Objeto / Archivo culpable | Evidencia numérica empírica y causa raíz | Fase |
|---|---|---|---|---|---|
| **`M01`** | `CRITICA` | `X=2201.2, Y=-2818.4` (`u=49%`) | `Horizonte_Satelite_SVBC_48km` (`Mat_Horizonte_Satelite_SVBC_48km`) | El archivo `2bf1dbf39adb6a98_svbc_satelite_esri_48km_4k.jpg` (`0.64 MB`) **en realidad mide `2048×2048` (`23.4 m/px`)** + `dirt_aerial_02_diff_2k.jpg` `OVERLAY fac=0.28`. **Salto `10×` de nitidez** + esponja gris-verdosa borrosa bajo los cerros. | **1B** |
| **`M02`** | `CRITICA` | `X=[2201,5500], Y=[-3500,500]` (`u=35%–55%`) | `Horizonte_Satelite_SVBC_48km` + `Ent50k_Edificaciones_Pts` | Llanura `Los Mesones / El Tamarindo / Puente Ayala / Mayorquín 2 / Valle Neverí` casi vacía: **`127` edificios en `X=[2150,8000)`** vs **`24,760` huellas reales MS ML en `A2`**. | **2A + 3** |
| **`M03`** | `CRITICA` | Meandro `X≈[3000,7800], Y≈[-2800,400]` (`u=45%`) | Ausente (`37` waterways OSM sin malla) | **Río Neverí** (`Polar` → `Finca Pérez Vivas` → `Naricual`) sin agua 3D especular ni bosque de galería continuo. | **2B + 4D** |
| **`M04`** | `ALTA` | `X=[2000,4482], Y=[437,2997]` (borde NE) | `BosqueNorte_Gigante_Pts` (`5,106` pts en cuadrante E) | Corte geométrico recto artificial alrededor de `Ojo de Agua / Mayorquín III`. | **1A + 4D** |
| **`M05`** | `ALTA` | `X=[4200,8000], Y=[-5500,-3600]` (`u=66%–97%`) | `Cordon_Barbacoas_SSE_03`, `Cordon_ElPilar_SE_02`, `Cordon_Naricual_SE_01` (`Mat_Cordillera_Real_SVBC`) | **Triple causa raíz verificada:** **(1)** En `aplicar_cerros_blenderkit_y_satelite.py` L399–404, `mr_sl` (`Normal.Z ∈ [0.72,0.88]`, **`28.3°–43.9°`**) pinta **100% roca marrón** casi toda ladera; **(2)** `ramp_forest` (L374–380) tope oliva `(0.072,0.092,0.036)` × `aerial_grass_rock_diff_2k.jpg` seco (`V=0.62`) + **sol ámbar `(1.0, 0.72, 0.42)`** = marrón caqui; **(3)** **diagnóstico exacto del "triángulo blanco" `(4950,-5350)`**: raycast devuelve `('Horizonte_Satelite_SVBC_48km', -0.22, 1.0)` y el píxel en la textura `2048²` mide **`RGB=[232.5, 236.2, 232.9]` (`max=[255,255,255]`)** en `(5050,-5350)` — **es una nube blanca literal pintada en la textura satelital asomándose entre dos cordones sintéticos** (que ya bajaban a `Z=-5.0 m`). | **4A + 4B** |
| **`M06`** | `MEDIA` | `X=[6000,22000], Y=[-10000,4000]` (`u=5%–59%`) | `Ent50k_Bosque_Lejano_Pts` (`935` pts en sierra SE `3.5–8.5 km`) | Solo **`935` árboles aislados** (~1 cada `150 m`) sobre `100%` marrón liso → efecto "granos/pimientos". | **4C** |
| **`SMK` (Nuevo)** | `CRITICA` | Toda la banda `> 400 m` en `C2_v7_2` | Compositor del `.blend` + `scripts/realismo/render_piloto_l4.py` **L785–889** | **Doble acumulación de `Mist` en `C2`:** el compositor base ya tiene una bruma azul-gris (`Mix`, `[0.52,0.72,0.92]`, `To Max=0.16`, `start=450, depth=26000, LINEAR`), y `set_golden_mist_compositor()` **apila encima una SEGUNDA bruma melocotón (`(0.95,0.80,0.62)`, `To Max=0.16`) SIN máscara de cielo**, sobrescribiendo `world.mist_settings` a **`start=380.0 m, depth=4200.0 m` (`QUADRATIC`)**! La niebla naranja satura al `100%` a solo `4.58 km`, lavando por completo el pie y color verde de los cerros! | **4A (Parche `render_piloto_l4.py`)** |

---

## 2. Arquitectura de Presupuesto RAM / VRAM (Colab Tesla T4 `12.67 / 15.0 GiB`)

### 2.1 Baseline Medido (`VL_Exterior_Aereo_50km`)

- **`C2_v7_2_aerea_golden_2k.png` (`2560×1440`, `128 spp`, `OPTIX + OIDN`, `frustum_cull`):** `ram_peak_mb = 8,780.5 MB`, `ram_rss_mb = 2,745.6 MB`, `vram_used_mb = 5,258.4 MB`, `108.97 s`.
- **`A1..A3` (`auditoria_zona_recortada_v7_2.py`):** `VmHWM = 8,495.1 – 8,668.7 MB`, `VmRSS = 2,880.2 – 4,172.7 MB`, `217.6 – 747.3 s`.
- **Margen real libre de Host RAM:** **`~3.9 – 4.2 GiB`**.

### 2.2 Presupuesto Estricto Asignado (Delta Neto Proyectado)

| Partida | Delta Host RAM | Delta VRAM | Regla dura |
|---|---:|---:|---|
| Limpieza **1A** (`Horizonte_Silueta_Urbana` ×180, `AM_US_Navy_Flag`, `Ant_1_01`, poda `1,622` `_Tpl_shade_tree_a` `16k tris` en `A1` + `962` perimetrales) | `-25 a -45 MB` | `-15 a -30 MB` | Libera BVH y tiempo de render. |
| Sustitución cordones sintéticos ESE por **`Cordillera_DEM_Real_ESE_24km`** (`~40k–55k` tris desde Terrarium `z=12`) | `+3 a +6 MB` (neto `~0 MB` al ocultar 13 cordones BK) | `+2 a +4 MB` | Malla continua sin grietas ni nubes. |
| **Nueva textura #1:** `svbc_satelite_anillo_medio_13km_4k.jpg` (`4096²` sRGB JPG `q=88`, `X=[-3500,9500], Y=[-7500,5500]`, **`3.17 m/px`**) | `+64 MB` | `+64 MB` | `~4.5 MB` en disco. Elimina `M01`. |
| **Reemplazo #2:** `svbc_satelite_48km_real_4k.jpg` (`4096²` real sin nubes, **`11.72 m/px`**) | `+48 MB` | `+48 MB` | Elimina `2048²` con nube blanca. |
| **Reemplazo #3:** `svbc_ortho_sat_ring2_4k.jpg` (`4096²`, **`1.32 m/px`**, Google Satellite limpio) | `+42 MB` | `+42 MB` | Eleva nitidez `A1`/`D12`. |
| **Ciudad ESE Híbrida 3 Capas** (`~200` hero extruidos en 1 malla `~20k tris` + `24k–35k` instancias GN escala métrica + `3k–6k` detalles azotea 1:1, **0 texturas de imagen**) | `+32 a +52 MB` | `+16 a +28 MB` | `0` `Realize Instances`, `0` texturas 4K. |
| **Bosques cerros + Río Neverí + patios (`90k–130k` instancias GN)** (`8` arquetipos ligeros `70–240 tris`, **0 texturas**, **SIN SSS**) | `+45 a +75 MB` | `+20 a +40 MB` | `60k` clusters × 6 copas = `~360k` árboles visuales. |
| **Vialidad 3D ESE + Estacionamiento NE + Río Neverí** (`< 25k tris`) | `+10 a +15 MB` | `+5 a +10 MB` | Procedural PBR; normas `+Z`. |
| **Vehículos, postes, contenedores, HVAC** (`500–850` inst. reusando `_Tpl_M3_*`, `_Tpl_sedan_plata`, `_Tpl_Poste_*`, `_Tpl_INTB_BK_*`) | `+5 a +12 MB` | **`+0 MB`** | `0` mallas/texturas nuevas en VRAM. |
| **TOTAL PROYECTADO `VmHWM` (`VL_Exterior_Aereo_50km`)** | **`~8,730 – 9,080 MB`** | **`~5.5 – 7.0 GiB`** | **Gate 4 duro: `< 9,500 MB` RAM / `< 9,500 MB` VRAM.** |

### 2.3 Optimizaciones Críticas de Velocidad y Realismo en Cycles GPU

1. **PROHIBIDO `Random Walk SSS` (`Subsurface Weight`) en bosques/cerros instanciados:** sobre `120,000` instancias icosphéricas intersecadas dispara el tiempo de render y crea artefactos oscuros. Sustitúyelo siempre por **`Mix Shader(Principled BSDF, Translucent BSDF, fac=0.10)`** (mismo resplandor cálido en contraluz rasante, **`~10×` más rápido**).
2. **`Ambient Occlusion.samples = 4`, `only_local = True`** en `Mat_Cordillera_Real_SVBC` (con `128 spp` equivale a `512` muestras efectivas AO/píxel y es `4×` más rápido que `samples=16`).
3. **`obj.visible_shadow = False`** en los planos satelitales de suelo superpuestos (`M4_Terreno_Ortofoto_IUAC_z18`, `SVBC_Terreno_Satelital`, `Terreno_Satelite_AnilloMedio_13km`) para evitar líneas de sombra parásitas en los bordes del feather alfa (`6–7 cm` de escalón Z).
4. **Higiene GN verificada empíricamente:** en Blender `3.6.23` Cycles confirmamos por render de prueba que los atributos `POINT` (`FLOAT`, `FLOAT_VECTOR`, `INT`, `FLOAT_COLOR`) en la nube padre se leen intactos dentro del material de los arquetipos con **`ShaderNodeAttribute(attribute_type="INSTANCER")`** (resultado de prueba real: izquierda `[1.0, 0.0, 0.0]`, derecha `[0.0, 0.0, 1.0]`).

---

## 3. FASE 1 — Saneamiento Quirúrgico, Limpieza FSX y Suelo Satelital Multi-Anillo

### 3.1 Script 1A: `scripts/realismo/fase1_saneamiento_ese_y_fsx.py` (`D01, D04, D05, D07, D08, D09, M04`)

100% idempotente, ejecutado en **Blender `3.6.23 LTS`**. Guarda en `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend` vía `safe_save_blend()`.

1. **Eliminar permanentemente (objeto + datablock huérfano si `users==0`):**
   - `AM_US_Navy_Flag` (`D08`).
   - `Ant_1_01` (`D07`, y material `Ant_1_mat00_ANT_1_TEXTURE0`).
   - Todos los objetos de `Horizonte_Silueta_Urbana` (`180` cajas sin textura).
   - `B3_Terreno_Extension_Este_X650` (`D01`; confirmado opcional en `validar_gate_vialidad_svbc.py` L546. Preservar `B3_Terreno_Extension_Norte_Y650`).
2. **Rematerialización PBR de `SVBC_Terminal` (`D09`, solo `slot[0..10]` sin mapa Base Color; preservar los `27` slots restantes):**
   - `slot[0]` → negro caucho/marco mate `(0.025, 0.026, 0.028)`, `M=0.40, R=0.55`.
   - `slot[1]` (cian chillón) → acero estructural gris-azulado `(0.11, 0.145, 0.175)`, `M=0.68, R=0.44` + `Noise` desgaste.
   - `slot[2]` → grafito `(0.08, 0.085, 0.09)`, `M=0.35, R=0.58`.
   - `slot[3]` → vidrio ahumado oscuro `(0.05, 0.09, 0.095)`, `M=0.15, R=0.16, Spec=0.55`.
   - `slot[4]` → hormigón gris medio `(0.18, 0.185, 0.19)`, `R=0.72` + `AO`.
   - `slot[5]` (azul brillante) → vidrio arquitectónico azul-gris oscuro `(0.055, 0.105, 0.175)`, `M=0.25, R=0.14`.
   - `slot[6]` → aluminio cepillado `(0.48, 0.49, 0.50)`, `M=0.78, R=0.36`.
   - `slot[7]` y `slot[9]` (amarillo de juguete) → ocre arquitectónico apagado `(0.46, 0.34, 0.11)` / `(0.52, 0.39, 0.13)`, `R=0.56`.
   - `slot[8]` y `slot[10]` (blanco puro `1.0`) → estuco/alucobond cálido sucio `(0.58, 0.56, 0.52)`, `R=0.54` + `AO(3.0 m)`.
3. **Estilizado de torres FSX (`D09`):** re-escalar desde su base `Z_min` local: `LightTower*` (`×6`) `27.8 m → 16.5 m` (`scale_xy *= 0.72`); `cellAndWeatherTowerFinal_01` `25.2 m → 19.0 m`. Desaturar rojo `(0.36, 0.055, 0.045)` y blanco `(0.58, 0.57, 0.55)`, `R=0.50`.
4. **Poda definitiva de `D05` y suavizado de `M04`:**
   - **Parche en el origen:** en `scripts/realismo/construir_bosque_fondo_oeste_instanciado.py` **L817–827**, añadir filtro duro `cand = cand[cand[:, 0] <= 160.0]` en `cand_near`, `cand_mid` y `cand_outer`.
   - En `fase1_saneamiento_ese_y_fsx.py`, usar el **Blueprint 9.3** (filtrando preservando todos los atributos `POINT`) para:
     - `BosqueOeste_Cercano_Pts` y `BosqueOeste_Fondo_Pts`: **eliminar `X > 160.0`** (`-2,120` árboles errantes en `A1`!).
     - `Horizonte_Bosque_Perimetral`, `Horizonte_Palmas_Perimetral`, `Ent50k_Bosque_Cerca_Broadleaf_Pts`, `Ent50k_Bosque_Cerca_Palmas_Pts`: eliminar todo punto dentro de `X ∈ [150, 2150], Y ∈ [-1450, 550]`.
     - `BosqueNorte_Gigante_Pts` (`M04`): recortar con transición orgánica ruidosa (`X > 3600` o `Y < 750`) para suprimir el borde recto rectangular.
5. Emitir `renders/trabajo/00_realismo_qa/entorno_ese_l9/fase1a_saneamiento_report.json`.

### 3.2 Script 1B: `scripts/realismo/fase1_suelo_satelital_multianillo.py` (`D02, D12, M01`)

Pila continua de 5 anillos georreferenciados con `iuac_core.geo.enu_to_wgs84` + muestreo bilineal (`extension='CLIP'`, `interpolation='Cubic'`, `colorspace='sRGB'`), **aprovechando los nodos exactos ya existentes en el `.blend`**.

| Anillo | Objeto Blender | Bbox ENU `[X0,X1,Y0,Y1]` | `Z` | Textura / Escala | Cambios exactos sobre nodos existentes |
|---|---|---|---:|---|---|
| **0 (Inmut.)** | `M4_Terreno_Ortofoto_IUAC_z19` | Actual intacta | `-0.025 m` | `4096²` (`~0.15 m/px`) | NO tocar. |
| **1** | `M4_Terreno_Ortofoto_IUAC_z18` | `[-650,650,-750,650]` | `-0.031 m` | `4096²` (`0.32 m/px`) | Ajustar **`IUAC_EdgeFade_Mix`** → feather alfa perimetral `35 m` (`Mix Shader(Transparent BSDF, Principled BSDF)` — 100% compatible `3.6/4.5` Cycles). Bajar **`IUAC_LD3_EarthColMul`** de `0.88` a **`0.15`**. Fijar `obj.visible_shadow = False`. |
| **2 (Mej.)** | `SVBC_Terreno_Satelital` | `[-3217.4,2201.2,-2818.4,2565.1]` | `-0.100 m` | **`svbc_ortho_sat_ring2_4k.jpg`** (`4096²`, `1.32 m/px`, `z=16`) | En `Mat_SVBC_Ortofoto_Satelital`: **`Mix (Legacy)`** (`coast_sand_rocks_02_diff_2k.jpg`) → **`fac = 0.0`**, **`IUAC_LD3_EarthColMul`** → **`fac = 0.10`**. Feather alfa exterior `140 m` vía `Transparent BSDF`. `obj.visible_shadow = False`. |
| **3 (NUEVO)** | `Terreno_Satelite_AnilloMedio_13km` | `[-3500,9500,-7500,5500]` | `-0.160 m` | **`svbc_satelite_anillo_medio_13km_4k.jpg`** (`4096²`, **`3.17 m/px`**, `z=15`) | Material `Mat_Terreno_AnilloMedio_13km` limpio (`Roughness=0.92`, `Specular=0.08`, sin capa `dirt`/`sand`). Feather alfa exterior `450 m` vía `Transparent BSDF`. Ubicar en `Realismo_Horizonte_SVBC` (`SEC_07`). `obj.visible_shadow = False`. |
| **4 (Rep.)** | `Horizonte_Satelite_SVBC_48km` | `[-24000,24000,-24000,24000]` | `-0.220 m` | **`svbc_satelite_48km_real_4k.jpg`** (`4096²` real **sin nubes**, **`11.72 m/px`**) | En `Mat_Horizonte_Satelite_SVBC_48km`: bajar **`dirt_aerial_02_diff_2k.jpg`** `OVERLAY` de `0.28` a **`0.08`**. Asegurar que ningún píxel sobre `X ∈ [2000,12000], Y ∈ [-10000,0]` sea nube blanca (`V > 0.85, S < 0.12`; si existe, inpaint/reemplazar por mediana verde vecina). |

- **Igualación colorimétrica automática:** antes de escribir los 3 JPG en `escenas/texturas/entorno_satelital/`, igualar media/desviación por canal RGB en las bandas de solape contra Anillo 1 (`z18`) con peso `0.60` (preserva verdes naturales de `A2` y cerros sin desaturarlos a arena).

---

## 4. FASE 2 — Vialidad 3D ESE, Estacionamiento NE, Aerocentro y Río Neverí

### 4.1 Script 2A: `scripts/realismo/fase2_vialidad_ese_y_estacionamiento.py` (`D03, D06, D09b, D10, D11`)

1. **Extracción OSM con caché** (`escenas/assets/entorno_50km/osm_ese_vialidad_cache.json`):
   - `A1` (`360` ways): `motorway|trunk|primary|secondary|tertiary|residential|unclassified|service`.
   - `A2` (`1,406` ways totales): filtrar arterias principales (`motorway|trunk|primary|secondary|tertiary`: `Troncal 9`, `C-2`, `C-3`, `C. Puente Ayala`, `Av. Argimiro Gabaldón`).
   - Proyectar con `iuac_core.geo.wgs84_to_enu_2d`.
2. **Cintas viales 3D (colección `Realismo_Vialidad_ESE`, prefijo `ESE_Via_*`, normales `+Z` con `enforce_up_z_normals`):**
   - **Recorte obligatorio contra Bloque 1/2/3:** excluir cualquier sub-tramo cuyo centroide caiga dentro de `B3_SEG09C_*_Asfalto`, `M3_Av_*`, `INTB_Av_*`, `INTB_Aero_Bulevar_Piso`, `Vialidad_Acceso_Terminal_Asfalto`, `SVBC_Plataformas_Aprons`, `SVBC_Calles_de_Rodaje` (`margen=0.4 m` para empalmar a tope sin solape `|dZ|<8mm`!).
   - **Elevaciones `Z` seguras:** `Troncal 9` doble calzada `2×7.5 m` + mediana `3.0 m` (`Z_TOP=-0.012 m`, brocal `+0.12 m`, rayado `-0.004 m`); `Calle Rómulo Betancourt` empalmando `CORR09` (`X=729.9 m`, ancho `9.5 m`, `Z_TOP=-0.015 m`); `Calle Ciudad Bahía` y red interna `A1` (`6.5–8.5 m`, `Z_TOP=-0.020 m`); macro-arterias `A2` (`C-2/C-3/Puente Ayala`, `8.0–11.0 m`, `Z_TOP=-0.045 m`, elevándose a `Z=+1.8 m` en cruces sobre `Río Neverí`).
   - **Alumbrado y tráfico en Troncal 9 (`0` VRAM extra, nombres seguros):** `ESE_Postes_Troncal9_Pts` (`_Tpl_Poste_Y_Curva_SVBC` cada `38 m` en mediana) y **`ESE_Flota_Troncal9_Pts`** (`120–180` autos/camiones reusando `_Tpl_M3_auto_plata`, `_Tpl_M3_suv_blanco`, `_Tpl_sedan_plata`, `_Tpl_INTB_BK_Box_Truck` orientados a tangente de carril). **NO usar prefijo `M3_Vehiculo_Via_*`.**
3. **Estacionamiento Público Diagonal NE de `SVBC_Terminal` (`D09b`, `X≈[320,440], Y≈[-440,-310]`):**
   - Colección `Realismo_Estacionamiento_NE_Terminal`, prefijo `ESE_EstacNE_*` (recortar o elevar `+0.012 m` sobre `CORR06`).
   - `3–4` islas verdes con brocal `+0.14 m`, rayado blanco `45°` fiel a `B1`, `6–8` farolas `_Tpl_Poste_Latigo_Simple_SVBC` y **`60–90` autos estacionados** (`ESE_EstacNE_Autos_Pts`, `65–75%` ocupación, GN sin `Realize Instances`).
4. **Refinamiento exacto de `INTB_Patio_Grava_Z2` (`D10`) y lote baldío SE (`D11`):**
   - **`Mat_INTB_Patio_Grava_2K`:** **NO sobrescribir sus mapas Poly Haven 2K** (`sandy_gravel_02` + `rocky_trail_02` diff/rough/nor/AO). Ajustar únicamente los nodos existentes:
     - **`IUAC_DEP_HSV`:** `Saturation = 0.35`, `Value = 0.72` (elimina el rosado/terroso y produce concreto/grava logística gris-arena real!).
     - **`IUAC_DEP_Tint`:** color `(0.72, 0.73, 0.74, 1.0)`, `fac = 0.35`.
   - En patios logísticos de `Aerocentro` vistos en `B1` (`0` colisión vial): instanciar `15–25` contenedores (`_Tpl_INTB_BK_Cont40_*`) y `6–10` camiones (`_Tpl_INTB_BK_Box_Truck`).
   - Lote baldío SE del terminal (`D11`): parche suave con feather alfa de tierra laterítica oscura/matorral verde-pardo + arbustos bajos instanciados en bordes (Fase 4D).
5. Exportar **`escenas/assets/entorno_50km/mask_vialidad_ese.npz`** (`0.5 m/px` en `A1`, `2.0 m/px` en `A2`, dilatado `+4 m`).

### 4.2 Script 2B: `scripts/realismo/fase2_rio_neveri_y_cauces.py` (`M03`)

1. Extraer los **`37` `way["waterway"]`** de `A2` (`escenas/assets/entorno_50km/osm_rio_neveri_cache.json`), suavizar con Catmull-Rom y contrastar ancho real (`24–45 m`) contra agua oscura en `B2_satelite_google_8km_z15.png`.
2. Generar **`Rio_Neveri_Agua`** (`Realismo_Hidrografia_ESE`, `Z=-0.040 m`, normales `+Z`) con **`Mat_Rio_Neveri_PBR`** (procedural, `0` texturas): verde-pardo sedimentoso `(0.022, 0.036, 0.025)`, `Roughness=0.07–0.16` anisotrópico a lo largo del cauce (destello solar dorado real en `v7_2`!), `IOR=1.333`, `Bump Strength=0.14`.
3. Exportar **`escenas/assets/entorno_50km/mask_rio_neveri.npz`** (espejo de agua + banda ribereña de `0–55 m` por margen para Fase 4D).

---

## 5. FASE 3 — Ciudad ESE Híbrida de 3 Capas (MS ML Verificado + Cero Deformación + `< 50 MB` RAM)

### 5.1 Script 3A: `scripts/realismo/fase3_extraer_huellas_urbanas_ese.py` (`D04, D12, M02`)

1. **Fuente Primaria Verificada (100% real, `0` auth):**
   - Descargar vía streaming HTTPS el único archivo `15.3 MB` que cubre todo `A2`:
     `quadkey=032320102` (URL exacta en **Sección 0.2**), filtrando al vuelo al bbox ENU `A2` (**`24,760` huellas**, de las cuales **`2,560` están en `A1`**!). Cachear en `escenas/assets/entorno_50km/ms_ml_a2_cache.geojsonl`.
   - Fusionar por IoU (`IoU < 0.25`) con los `way["building"]` de OSM (`198` en `A1`, `3,032` en `A2`) conservando etiquetas semánticas (`industrial`, `warehouse`, `commercial`, `apartments`, `building:levels`, `name`).
   - **Complemento satelital selectivo (solo huecos):** en zonas urbanas compactas de `B1`/`B2` (`Urdaneta`, `Negro Primero`, `Los Mesones`, `Aerocentro Este`) con píxeles de techo a **`> 9 m`** de todo polígono ML/OSM, generar lotes alineados a la tangente de calle OSM más cercana.
2. **Exclusión estricta:** eliminar huellas que solapen `mask_vialidad_ese.npz`, `mask_rio_neveri.npz` (agua), pistas/plataformas, `SVBC_Terminal + 12 m`, `INTB_Aero_* + 2 m` o `03_Edificios_Terminales_IUAC + 10 m`.
3. **Inferencia determinística de altura (CRÍTICO: `properties.height == -1.0` en `0/24,760` edificios ML!):**
   - Si OSM trae `building:levels` → `h = levels * 3.0 + 0.5`.
   - `industrial`/`warehouse` (`area >= 450 m²`, `aspect >= 1.5`) → `h = 7.0–10.5 m`.
   - `commercial` (`area >= 350 m²`, `aspect < 1.5`) → `h = 6.5–11.0 m`.
   - `apartments` / bloque en `Ciudad Bahía`, `Puente Ayala`, `Mayorquín` → `h = 10.5–16.0 m` (`3–5` pisos).
   - `townhouse` (`Villas Sucre`, `Bahía Blanca`, `Urb. El Tamarindo`) → `h = 6.0–6.8 m` (`2` pisos).
   - Vivienda compacta (`40–180 m²`): `75%` `1P` (`3.2–4.0 m`), `25%` `2P` (`5.8–7.0 m`), con jitter orgánico `±15%` determinístico.
4. **Orientación y OBB exacto:** calcular el Minimum-Area Bounding Box (`rotating calipers` sobre convex hull 2D; ver Blueprint 9.1) para obtener `(cx, cy, w, l, rot_z)` sin errores de ejes `90°`.
5. **Muestreo satelital `roof_tint` + `wall_tint` + `roof_metal`:** mediana RGB lineal `3×3`/`5×5` en `B1` (`A1`) o `B2` (`A2`), con clamp anti-quemado `V ∈ [0.06, 0.58]` (regla anti-"palomitas blancas" bajo `AgX`).
6. Guardar **`escenas/assets/entorno_50km/ciudad_ese_instancias_v9.npz`** (incluyendo polígonos exactos para Capa A).

### 5.2 Script 3B: `scripts/realismo/fase3_construir_ciudad_ese_instanciada.py` (Arquitectura Anti-Deformación)

**Por qué NO normalizar a `1×1×1 m`:** estirar un cubo unitario con tanque/parapeto/ventanas a `(25, 10, 4.5)` produce tanques ovalados gigantes y ventanas estiradas de juguete. Se reemplaza por **3 Capas limpias:**

- **Capa A — Hero Industrial y Comercial en `A1` (`CiudadESE_Hero_Extruidos`, `~150–250` edificios con `area >= 300 m²`):**
  - Extrusión directa de los **polígonos exactos ML/OSM** (`Aerocentro Este`, `Embutidos El Valle`, `Scan System`, `C.C. Galerías`, `C.C. Tamarindo`, `Centro Emp. Oriente`, `Siderúrgica`, `Agro Pok`, `PDVAL`, `E/S Oasis`) respetando formas reales en L/U, con parapeto real de `0.45 m` o cumbrera a `2` aguas, fusionados en **1 sola malla ligera (`~15k–25k tris` ≈ `~3 MB` RAM)** con UV métrica real (`1 unidad UV = 1 m`) y faldón basal `-0.5 m`.
- **Capa B — Tejido Residencial y Barrios `A1` + `A2` (`24,000–35,000` instancias GN en `_Tpl_Ciudad_ESE_Inst`):**
  - **`10` arquetipos construidos a ESCALA MÉTRICA REAL** (base en `Z=0.0`, faldón `-0.5 m`, **sin tanques pegados** — van en Capa C!):
    | `idx` | Nombre | Dim. base real `(W×L×H m)` | Tris | Uso |
    |---:|---|---|---:|---|
    | `0` | `ESE_Bld_00_Casa_Zinc_1P` | `8.5 × 7.0 × 3.4` | `~42` | Barrios zinc 2 aguas con alero `0.35 m` |
    | `1` | `ESE_Bld_01_Casa_Teja_1P` | `9.0 × 8.0 × 3.6` | `~48` | Casas 4 aguas teja arcilla |
    | `2` | `ESE_Bld_02_Casa_Platabanda_1P` | `9.5 × 8.5 × 3.5` | `~46` | Losa plana + parapeto `0.45 m` |
    | `3` | `ESE_Bld_03_Casa_Platabanda_2P` | `9.5 × 8.5 × 6.5` | `~58` | 2P + castillete escalera |
    | `4` | `ESE_Bld_04_Casa_Alargada_1P` | `6.5 × 12.5 × 3.5` | `~46` | Lotes profundos urbanos típicos |
    | `5` | `ESE_Bld_05_Townhouse_2P` | `6.5 × 12.0 × 6.4` | `~54` | `Villas Sucre`, `Bahía Blanca`, `El Tamarindo` |
    | `6` | `ESE_Bld_06_Bloque_Res_4P` | `22.0 × 12.0 × 13.5` | `~72` | `Ciudad Bahía`, `Puente Ayala`, `Mayorquín` |
    | `7` | `ESE_Bld_07_Comercial_Cuadro` | `20.0 × 18.0 × 7.2` | `~64` | Comercio / oficinas `A2` |
    | `8` | `ESE_Bld_08_Galpon_Modulo` | `26.0 × 15.0 × 8.0` | `~56` | **Modularizar** naves largas en `2–4` módulos contiguos (no estirar `5×`!) |
    | `9` | `ESE_Bld_09_Barrio_Far` | `9.5 × 8.0 × 4.0` | `~24` | Corona `4–8 km` |
  - **Regla de selección y escala acotada:** elegir `inst_idx` por relación de aspecto del OBB real; acotar **`scale_xy ∈ [0.75, 1.35]`**, **`scale_z ∈ [0.85, 1.25]`**. *(Eliminar duplicados previos de `Ent50k_Edificaciones_Pts` dentro de `X ∈ [150,8000], Y ∈ [-5500,2500]`.)*
- **Capa C — Detalles de Azotea 1:1 Sin Deformar (`CiudadESE_DetallesAzotea_Pts`, `3,000–6,000` instancias GN, `scale ≈ 1.0`):**
  - Colección `_Tpl_DetallesAzotea_ESE_Inst`: tanque azul cilíndrico (`1.05 m`, `(0.025, 0.11, 0.30)`), tanque negro (`1.05 m`), caseta/unidad A/C (`_Tpl_INTB_BK_Rooftop_Vent` reutilizado), extractor eólico industrial. Sembrar **solo en `A1`** sobre techos planos/galpones de Capa A y Capa B (`idx ∈ {2,3,6,8}`).
- **Compensación métrica de shaders (`Mat_ESE_Muro_Urbano_PBR` y `Mat_ESE_Techo_Satelital_PBR` — Blueprint 9.4):**
  - Multiplicar `TexCoord.Object` × `ShaderNodeAttribute("INSTANCER", "scale_xyz")` antes del patrón de ventanas (`1.2×1.1 m`, piso `3.0 m`) y canal de zinc (`Wave Scale` real = `0.25 m/canal`).
  - **Regla Anti-"Palomitas Blancas" (`v7_2`):** al retirar los `>3,500` árboles falsos de `D05`, la ciudad queda expuesta en primer plano de `v7_2`. Mantener paredes en albedo lineal **`<= 0.50`** (`crema (0.48, 0.42, 0.32)`, `arena (0.42, 0.35, 0.27)`, `bloque gris (0.26, 0.25, 0.24)`, `blanco sucio (0.50, 0.47, 0.43)`, `terracota (0.38, 0.19, 0.14)`), techos `<= 0.58` con `AO(4.0 m)` y base sombreada (`Z < 1.2 m`).
- **Metas mínimas:** **`>= 2,500–3,500`** edificios en `A1` (vs. `399`), **`>= 22,000–28,000`** en `A2` (vs. `127`).

---

## 6. FASE 4 — DEM Real, Parche de Doble `Mist`, Cerros Ultra-Verdes Compensados y Bosques (`M03..M06, D05`)

### 6.1 Pilar 4A — Colorimetría Verde Selva Compensada para Sol Dorado + Parche Obligatorio `Mist` en `render_piloto_l4.py`

#### A. Matemática del "Cerro Marrón" bajo Sol Dorado (`render_piloto_l4.py` L872: `sun.data.color = (1.0, 0.72, 0.42)`)

| Albedo lineal del cerro/copa | Multiplicado por `Daylight (1.0, 1.0, 1.0)` | Multiplicado por **`Golden (1.0, 0.72, 0.42)`** | Percepción `AgX` bajo `v7_2` |
|---|---|---|---|
| **Actual (`v1`/L8):** oliva `(0.052, 0.092, 0.022)` | `R/G = 0.57` (oliva apagado) | **`(0.052, 0.066, 0.009)` → `R/G = 0.79`** | **Marrón caqui / arcilla seca** |
| **v2.0 Compensado (`0.45` dosel):** **`(0.010, 0.058, 0.016)`** | `R/G = 0.17` (verde bosque intenso) | **`(0.010, 0.042, 0.0067)` → `R/G = 0.24`** | **Verde selva tropical exuberante** |
| **v2.0 Compensado (`0.75` sol):** **`(0.018, 0.082, 0.020)`** | `R/G = 0.22` (esmeralda vivo) | **`(0.018, 0.059, 0.0084)` → `R/G = 0.30`** | **Verde frondoso luminoso (no marrón)** |

#### B. Re-ingeniería de `Mat_Cordillera_Real_SVBC` (`scripts/realismo/fase4_cerros_verdes_y_geometria.py`)
- **Pendiente de roca (`mr_sl` en `aplicar_cerros_blenderkit_y_satelite.py` L399–404):** cambiar `From Min=0.72, From Max=0.88` → **`From Min=0.36, From Max=0.54`**, **`To Min=0.45, To Max=0.0`** (solo paredes `57°–69°` y conservando `55%` musgo verde).
- **Eliminar `MULTIPLY fac=0.88` de `aerial_grass_rock_diff_2k.jpg` seco** (reducir a `fac=0.18` desaturado).
- **`ramp_forest` 4 paradas compensadas (`R` muy bajo, `G` rico):**
  - `0.15` quebradas: **`(0.004, 0.032, 0.010, 1.0)`**
  - `0.45` dosel: **`(0.010, 0.058, 0.016, 1.0)`**
  - `0.75` laderas soleadas: **`(0.018, 0.082, 0.020, 1.0)`**
  - `0.95` crestas: **`(0.026, 0.098, 0.022, 1.0)`**
- **Micro-copas:** `Noise(0.0008, Det=6)` + `Noise(0.0045, Det=8)` + `Voronoi(F1, Scale=0.055, Rand=0.92)` en `Color (Multiply fac=0.35)` y `Bump (Strength=0.90, Dist=8.0 m)`.
- **AO rápido:** **`Ambient Occlusion.samples = 4, only_local = True, Distance = 160.0 m`** (`MapRange 0.25..0.95 → 0.48..1.0`, `Multiply fac=0.72`).
- **`Roughness = 0.88–0.96`**, **`Specular IOR Level = 0.08`**.

#### C. Parche Obligatorio de Doble `Mist` en `scripts/realismo/render_piloto_l4.py` (L785–848) + Compositor Base
1. **Evitar doble bruma:** en `set_golden_mist_compositor()`, cuando `active=True`, **neutralizar (fac=`0.0`) el `Mix` de bruma azul-gris del compositor base** (o unificar ambos en un único pase atmosférico), y **multiplicar siempre** por la máscara de cielo `Mist < 0.995` (`IUAC_LD_MistSmooth`) para no teñir las nubes.
2. **Calibrar alcance real (no `4.2 km`!):**
   - `scene.world.mist_settings.start = 1600.0` (ciudad `0.3–1.6 km` 100% cristalina).
   - `scene.world.mist_settings.depth = 20000.0` (`QUADRATIC`).
   - `IUAC_L4_GoldenMistRng`: `To Max = 0.10`, color **`(0.74, 0.77, 0.76, 1.0)`** (bruma atmosférica tropical neutra-fresca, en vez de melocotón `(0.95, 0.80, 0.62)` que mataba el verde de la sierra!).
   - Resultado: **3 planos de profundidad fotográficos** (ciudad nítida `0.3–2.5 km`, cerros cercanos verde intenso `3–8 km`, serranía `8–22 km` con perspectiva aérea natural).

### 6.2 Pilar 4B — Malla Continua DEM Real `Cordillera_DEM_Real_ESE_24km` (`M05`, Opción Primaria Recomendada)

Dentro de `scripts/realismo/fase4_cerros_verdes_y_geometria.py` (ver **Blueprint 9.2**):
1. Descargar tiles **AWS Mapzen Terrarium `z=12`** (caché `escenas/assets/dem_svbc/z12/`) cubriendo `X ∈ [1500, 24000], Y ∈ [-16000, 14000]` con `iuac_core.geo.enu_to_wgs84`.
2. Construir grid adaptativo `Cordillera_DEM_Real_ESE_24km` (`~160×170` = `~54k` tris, **`< 5 MB` RAM**, pasos `~120–160 m` o `90 m` en `X<10 km`, suave con Laplace ligero para evitar escalones `8-bit` del PNG).
   - **Clamp costero limpio:** donde `elev_rel = elev_m - 5.0 <= 4.0 m`, hundir a **`Z = -8.0 m`** (cero interferencia con llanura urbana, vías ni `Río Neverí`). Para `4.0 < elev_rel <= 12.0 m`, rampa `smoothstep` desde `-8.0 m` hasta `elev_rel` real.
   - Asignar **`Mat_Cordillera_Real_SVBC`** (Sección 6.1B) y colocar en `Realismo_Horizonte_SVBC` (`SEC_07`).
3. **Ocultar (`hide_render = True`) los `13` cordones sintéticos BlenderKit** del arco ESE cubierto por el DEM real (`Cordon_Barbacoas_SSE_03`, `Cordon_ElPilar_SE_02`, `Cordon_Naricual_SE_01`, `Cordon_Naricual_Mid_01/02`, `Fondo_Valle_Neveri_E_01/ESE_02`, `Serrania_Turimiquire_E_03/EE_04/C_02/N_01`, `Estribacion_Vidono_Mid_01/02`, `Cordon_Pozuelos_NE_02`, `Cordon_PuertoLaCruz_NE_03`, `Cordon_Venezuela_NE_01` — verificar visualmente no dejar huecos en NE). **Preservar** `Cerro_El_Morro_Lecheria` y `Cerro_Piritu_Clarines_SW`.
   - *(Fallback solo si falla descarga S3 Terrarium: conservar los cordones BK, hundir bordes a `-18 m` y añadir 2–3 estribaciones en `X=[1800,6800], Y=[-4800,-2900]`, limpiando igualmente la nube blanca de `48km` en `(4950,-5350)`.)*

### 6.3 Pilar 4C — Densificación Masiva 100% Instanciada de Bosques en Cerros (`80k–130k` inst., `SIN SSS`)

**Script 4B:** `scripts/realismo/fase4_bosque_cerros_y_vegetacion_instanciada.py` (`M06`)

- **Biblioteca `_Tpl_Bosque_Cerros_Inst` (`8` arquetipos, `0` texturas, base hundida `-3 a -6 m`):**
  - **Familia A (`0..3`, árboles individuales `3–7 km` y Río Neverí):** `6–9` icospheres deformadas irregulares (samán, apamate, ceiba, ribereño) + tronco corto, `120–240` tris, Ø `12–18 m`, `H = 10–18 m`.
  - **Familia B (`4..7`, clusters multi-copa `5–24 km`):** `5–7` copas fusionadas en 1 malla, `70–130` tris, Ø `28–48 m`, `H = 14–24 m`. **`60k` clusters = `~360k` árboles visuales.**
- **Estratificación inteligente de densidad sobre `Cordillera_DEM_Real_ESE_24km` (1 `BVHTree` vivo a la vez):**
  - **Prioridad máxima (laderas hacia `v7_2`, `dot(N, dir_to_v7_2) > -0.15`, líneas de cresta/horizonte y todo `A2` `X=[0,8000], Y=[-5500,2500]`):**
    - `3.0–8.5 km`: espaciado hex con jitter **`14–20 m`** (solape `35–55%`, cero suelo pelado!), **`~45k–65k` pts**.
    - `8.5–22 km` (visible y crestas): espaciado **`26–38 m`** con clusters `38–58 m`, **`~30k–45k` pts**.
  - **Baja prioridad (caras opuestas/valles ocultos `> 10 km`):** espaciado **`42–55 m`** con clusters `45–60 m` (ahorra `~20k` instancias invisibles!).
  - Anclaje orgánico: `Normal.Z >= 0.42`, `z_pt = z_hit - (2.5 + 3.5 * (1 - Normal.Z))`, `rot_x/y ∈ [-14°, +14°]`, `rot_z ∈ [0, 360°]`, `scale_xy ∈ [0.85, 1.55]`, `scale_z ∈ [0.80, 1.45]`.
  - Vaciar los viejos `935+` puntos oliva de `Ent50k_Bosque_Lejano_Pts` sobre el arco ESE cubierto.
- **Shader `Mat_BosqueCerros_Tropical_PBR` (Blueprint 9.4):** paleta compensada verde selva + `INSTANCER("canopy_tint")` + auto-sombreado `Normal.Z` + **`Mix Shader(Principled, Translucent, fac=0.10)`** (**`0` SSS!**).

### 6.4 Pilar 4D — Bosque de Galería del Río Neverí y Arbolado Urbano Satelital (`M03, D05, M04`)

1. **`BosqueRioNeveri_Galeria_Pts` (`4,000–7,000` inst., `SEC_07`):** márgenes de `mask_rio_neveri.npz` (`0–55 m`, espaciado `11–16 m`), Familia A + `_Tpl_Bosque_Norte_Inst` (`239–331` tris), `0` árboles sobre agua.
2. **`BosqueUrbano_ESE_Satelital_Pts` (`6,000–12,000` inst., `SEC_06`):** detector `ExG = 2G - R - B`, `G/R`, `HSV` reutilizado de `scripts/realismo/analizar_bosque_norte_satelital.py` sobre `B1` (`A1`) y `B2` (`A2`). Exclusión estricta: `ciudad_ese_instancias_v9.npz (+2 m)`, `mask_vialidad_ese.npz (+4 m)`, agua `Río Neverí`, `SVBC_Terminal (+12 m)`, `INTB_Aero (+6 m)`. Usar Familia A / `_Tpl_Bosque_Norte_Inst` (NO `_Tpl_shade_tree_a` de `16k tris`!) + puntuales `_Tpl_Date_Palm_SVBC` en bulevares reales.
3. **Suavizado `M04`:** extender puntos de transición orgánica desde `BosqueNorte_Gigante_Pts` hacia el bosque de galería del Río Neverí.

---

## 7. FASE 5 — Registro de Sectores, Empaquetado Oficial T4 y los 5 Gates

### 7.1 Actualización Obligatoria de `04_Trabajo en equipo/sectores_escena.json`

Antes de exportar el paquete T4, registrar las nuevas colecciones para evitar fugas de memoria a `VL_Interior_*` y aprobar `auditar_memoria_t4.py`:

| Sector en `sectores_escena.json` | Colecciones nuevas a declarar |
|---|---|
| `SEC_03_Vialidad_Estacionamiento_y_Accesos` | `Realismo_Vialidad_ESE`, `Realismo_Estacionamiento_NE_Terminal` |
| `SEC_06_Vegetacion_y_Suelos_Cercanos` | `Realismo_Vegetacion_Urbana_ESE` |
| `SEC_07_Entorno_50km_y_Horizonte` | `Realismo_Ciudad_ESE_Instanciada`, `Realismo_Bosque_Cerros_ESE`, `Realismo_Hidrografia_ESE` |
| `SEC_09_Plantillas_Tecnicas_Ocultas` (`force_hide_*=True`) | `_Tpl_Ciudad_ESE_Inst`, `_Tpl_Bosque_Cerros_Inst`, `_Tpl_DetallesAzotea_ESE_Inst` |

### 7.2 Comandos Oficiales de Empaquetado y Validación (Gates 1–5)

```powershell
# Empaquetado T4 oficial (NO reescribir exportador)
python scripts/realismo/exportar_paquete_render_t4.py --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend --out-dir escenas/trabajo/00_realismo/render_pkg_t4_l9

# GATE 1: Sintaxis, gobernanza y CI
python -m py_compile -W error::SyntaxWarning scripts/realismo/fase1_saneamiento_ese_y_fsx.py scripts/realismo/fase1_suelo_satelital_multianillo.py scripts/realismo/fase2_vialidad_ese_y_estacionamiento.py scripts/realismo/fase2_rio_neveri_y_cauces.py scripts/realismo/fase3_extraer_huellas_urbanas_ese.py scripts/realismo/fase3_construir_ciudad_ese_instanciada.py scripts/realismo/fase4_cerros_verdes_y_geometria.py scripts/realismo/fase4_bosque_cerros_y_vegetacion_instanciada.py
python -m pytest -v

# GATE 3: Auditoría oficial de memoria, sectores, empaquetado y SUBSURF
& "C:\Program Files\Blender Foundation\Blender 3.6\blender.exe" --factory-startup --background escenas/trabajo/00_realismo/render_pkg_t4_l9/10_MAESTRO_T4_UNPACKED.blend --python-exit-code 1 --python scripts/realismo/auditar_memoria_t4.py -- --out-json renders/trabajo/00_realismo_qa/entorno_ese_l9/gate3_memoria_t4.json --enforce-gate3 --expect-unpacked
```

| Gate | Procedimiento | Criterio duro PASS |
|---|---|---|
| **GATE 1** | `py_compile -W error::SyntaxWarning` + `pytest -v` | `EXIT 0`, **`100% PASS`** (`0` `denoiser="OPTIX"`, `0` rutas personales/correos). |
| **GATE 2** | `scripts/realismo/validar_gate_vialidad_svbc.py` (Blender `3.6.23`) sobre `10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend` | **`8/8 PASS`** (incluye Gate 6 = exactamente `14/14` `M3_Vehiculo_Via_*`), `9/9 LOCKED_MATERIALS`, `07_Respaldo_Interior_Temporal` intacta (`143` objs). |
| **GATE 3** | `auditar_memoria_t4.py --enforce-gate3 --expect-unpacked` + chequeo de instanciación | `0` `GeometryNodeRealizeInstances`; `0` `missing_images`; `.blend < 300 MB`; `0` `AM_US_Navy_Flag`, `Ant_1_01`, `Horizonte_Silueta_Urbana`, `B3_Terreno_Extension_Este_X650`; edificios `A1 >= 2,500`, `A2 >= 22,000`; árboles cerros ESE **`>= 60,000`**; `0` árboles sobre `SVBC_Terminal`, `INTB_Aero`, `Troncal 9` o agua `Río Neverí`. |
| **GATE 4** | **Colab Tesla T4 (Blender `4.5.9 LTS` + `AgX` + `OPENIMAGEDENOISE` GPU + `tex_limit=OFF`):** *(1)* smoke-test rápido `C2` **`640×360 @ 16 spp`** (`~15–20 s`) para confirmar tono verde selva y ausencia de doble `Mist` antes del render largo; *(2)* `render_piloto_l4.py` **`--shots C2` (`2560×1440 @ 128 spp`)**; *(3)* `auditoria_aerea_zona_recortada_v7_2.py` (`A1_v9`, `A2_v9`, `A3_v9` @ `128 spp`). | **`VmHWM < 9,500 MB`** (objetivo `< 9,200 MB`), **`VRAM < 9,500 MB`**, `magenta_pct == 0.0%`, `verify_rendered_png()["ok"] == True` en las 4 imágenes, `view_transform == "AgX"`, `samples == 128`, `tex_limit == "OFF"`. |
| **GATE 5** | Revisión visual **3-way A/B/C** (`L8 Antes` vs `L9 Después` vs `Google Satellite`) + slider HTML en `renders/trabajo/00_realismo_qa/entorno_ese_l9/` | **19/19 puntos PASS** (checklist inferior). |

### 7.3 Checklist Visual Obligatorio Gate 5 (`19/19`)

- [ ] `D01`: Cero losa beige `B3_X650`; calles, lotes y galpones reales visibles al este de `X=650 m`.
- [ ] `D02`: Cero costura rectangular L `z18 → SVBC` y cero tinte marrón-arena en barrios.
- [ ] `D03`: `CORR09` empalma continuamente con `Calle Rómulo Betancourt` y calles internas.
- [ ] `D04`: `>= 2,500` edificios reales alineados a huella ML/OSM en `A1`, cero cajas sobre `INTB_Aero`/calles, cero deformación de ventanas/tanques.
- [ ] `D05`: Cero muro verde invasor en zona urbana/industrial; arbolado coincide con copas reales en `B1`.
- [ ] `D06`: **Troncal 9 / Av. Principal Los Mesones** 3D con doble calzada, separador, postes y tráfico.
- [ ] `D07`/`D08`: `Ant_1_01` y `AM_US_Navy_Flag` ausentes por completo.
- [ ] `D09`: `SVBC_Terminal` sin cercha cian ni arco amarillo chillón; torres `LightTower*` en `~16.5 m`.
- [ ] `D09b`: Estacionamiento público diagonal NE de `SVBC_Terminal` con islas verdes, rayado `45°`, farolas y autos.
- [ ] `D10`/`D11`: `INTB_Patio_Grava_Z2` gris-arena logístico (mapas 2K intactos) + contenedores/camiones; baldío SE natural.
- [ ] `D12`: Barrios `Urdaneta`, `Negro Primero`, `Los Olivos`, `C.C. Tamarindo` y `Centro Emp. Oriente` con techos 3D variados y albedos contenidos (sin "palomitas blancas").
- [ ] `M01`: **Desaparece la banda gris borrosa** al pie de la sierra en `v7_2` (`1.32 → 3.17 → 11.72 m/px`).
- [ ] `M02`: Llanura media `2–8 km` poblada con `>= 22,000` estructuras reales y arterias `C-2`/`C-3`/`Puente Ayala`.
- [ ] `M03`: **Río Neverí** visible como agua especular serpenteante con bosque de galería denso en ambas márgenes.
- [ ] `M04`: Borde este/sur de `BosqueNorte_Gigante` orgánico y continuo hacia el río.
- [ ] `M05`/`M06` (**PRIORIDAD USUARIO — CERROS**): En `C2_v7_2` (`2560×1440`), `A2` y `A3`, **toda la silueta y laderas se ven profundamente verdes y densamente arboladas** con volumen continuo, sin laderas marrones, sin efecto "pimientos" y sin la nube blanca en `(4950, -5350)`.
- [ ] `SMK`: Sin doble `Mist` melocotón a `4.2 km`; ciudad nítida, cerros cercanos verde intenso, serranía lejana con bruma atmosférica sutil.

---

## 8. Mapa de Scripts, Orden de Ejecución y Trampas Conocidas

| Paso | Script | Artefacto / Reporte JSON |
|---:|---|---|
| 1 | `scripts/realismo/fase1_saneamiento_ese_y_fsx.py` (+ parche `construir_bosque_fondo_oeste_instanciado.py` L817–827) | `renders/trabajo/00_realismo_qa/entorno_ese_l9/fase1a_saneamiento_report.json` |
| 2 | `scripts/realismo/fase1_suelo_satelital_multianillo.py` | `escenas/texturas/entorno_satelital/*.jpg` + `fase1b_multianillo_report.json` |
| 3 | `scripts/realismo/fase2_vialidad_ese_y_estacionamiento.py` | `osm_ese_vialidad_cache.json`, `mask_vialidad_ese.npz`, `fase2a_vialidad_report.json` |
| 4 | `scripts/realismo/fase2_rio_neveri_y_cauces.py` | `osm_rio_neveri_cache.json`, `mask_rio_neveri.npz`, `fase2b_rio_report.json` |
| 5 | `scripts/realismo/fase3_extraer_huellas_urbanas_ese.py` | `ms_ml_a2_cache.geojsonl`, `ciudad_ese_instancias_v9.npz`, `fase3a_huellas_report.json` |
| 6 | `scripts/realismo/fase3_construir_ciudad_ese_instanciada.py` | `fase3b_ciudad_report.json` |
| 7 | `scripts/realismo/fase4_cerros_verdes_y_geometria.py` (+ parche `set_golden_mist_compositor` en `render_piloto_l4.py` L785–848) | `escenas/assets/dem_svbc/z12/*.png`, `fase4a_cerros_report.json` |
| 8 | `scripts/realismo/fase4_bosque_cerros_y_vegetacion_instanciada.py` | `fase4b_bosques_report.json` |
| 9 | Editar `04_Trabajo en equipo/sectores_escena.json` → `exportar_paquete_render_t4.py` → Gates 1/2/3 | `escenas/trabajo/00_realismo/render_pkg_t4_l9/` + `gate3_memoria_t4.json` |
| 10 | Colab T4: smoke-test `640×360@16 spp` → `render_piloto_l4.py --shots C2` (`2560×1440@128 spp`) → `auditoria_aerea_zona_recortada_v7_2.py` | `C2_v7_2_l9_2k.png`, `A1_v9.png`, `A2_v9.png`, `A3_v9.png`, `ABC_3way_comparativa.png`, `ABC_Slider.html` |

**Trampas técnicas ya vividas (NO repetirlas):**
1. **PowerShell 5.1 rompe comillas y `|` en `--python-expr` / `python -c`:** usar archivos `.py` o Base64.
2. **`colab drivemount` expira a veces en 1er intento:** reintentar una vez antes de diagnosticar error.
3. **`shutil.copytree` sobre FUSE dispara timeout (`900 s`):** usar `ThreadPoolExecutor(max_workers=12)` imprimiendo progreso cada `150` archivos.
4. **8 View Layers renderizados por error en Colab (`3×` más lento):** activar solo `vl.use = (vl.name == "VL_Exterior_Aereo_50km")`.
5. **Timeouts por silencio (`600 s`) con `subprocess.run(..., capture_output=True)`:** usar `subprocess.Popen` con streaming en vivo.
6. **Diferencias API Blender `3.6.23` vs `4.5.9`:** `ShaderNodeMix(data_type="RGBA")` con fallback `ShaderNodeMixRGB`; `Specular IOR Level`/`Specular`; `ng.interface.new_socket` vs `ng.inputs.new`.
7. **Cerrar sesión Colab al terminar** para proteger cuota.

---

## 9. Blueprints de Código Python Copy-Paste-Ready (`3.6.23` & `4.5.9`)

### 9.1 Extractor Streaming MS ML `quadkey=032320102` + OBB (PCA) + `roof_tint`

```python
import gzip, json, math, urllib.request
from pathlib import Path
import numpy as np
from iuac_core.geo import wgs84_to_enu_2d

MS_URL = (
    "https://minedbuildings.z5.web.core.windows.net/global-buildings/2026-02-03/"
    "global-buildings.geojsonl/RegionName=Venezuela/quadkey=032320102/"
    "part-00109-4feead82-d499-422b-94cb-c036c212127a.c000.csv.gz"
)

def poly_obb_pca(pts_xy: np.ndarray) -> tuple[float, float, float, float, float]:
    """Devuelve (cx, cy, width, length, rot_z_rad) con length >= width."""
    mean = pts_xy.mean(axis=0)
    centered = pts_xy - mean
    cov = np.cov(centered.T)
    eigvals, eigvecs = np.linalg.eigh(cov)
    major = eigvecs[:, np.argmax(eigvals)]
    minor = np.array([-major[1], major[0]], dtype=np.float64)
    u = centered @ major
    v = centered @ minor
    umin, umax = float(u.min()), float(u.max())
    vmin, vmax = float(v.min()), float(v.max())
    c_local = 0.5 * (umin + umax) * major + 0.5 * (vmin + vmax) * minor
    cx, cy = float(mean[0] + c_local[0]), float(mean[1] + c_local[1])
    length = max(2.5, umax - umin)
    width = max(2.5, vmax - vmin)
    rot_z = math.atan2(float(major[1]), float(major[0]))
    return cx, cy, width, length, rot_z

def fetch_ms_ml_a2(cache_path: Path, bounds_enu=(0.0, 8000.0, -5500.0, 2500.0)) -> list[dict]:
    if cache_path.is_file() and cache_path.stat().st_size > 100_000:
        return [json.loads(line) for line in cache_path.open("r", encoding="utf-8")]
    x0, x1, y0, y1 = bounds_enu
    out = []
    req = urllib.request.Request(MS_URL, headers={"User-Agent": "IUAC-Build/2.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, gzip.GzipFile(fileobj=resp) as gz:
        for raw in gz:
            feat = json.loads(raw)
            ring = feat["geometry"]["coordinates"][0]
            lon_c = sum(p[0] for p in ring) / len(ring)
            lat_c = sum(p[1] for p in ring) / len(ring)
            if not (10.055 <= lat_c <= 10.135 and -64.690 <= lon_c <= -64.608):
                continue
            pts = np.array([wgs84_to_enu_2d(p[1], p[0]) for p in ring[:-1]], dtype=np.float64)
            cx, cy = float(pts[:, 0].mean()), float(pts[:, 1].mean())
            if x0 <= cx <= x1 and y0 <= cy <= y1 and len(pts) >= 3:
                obx, oby, w, l, rz = poly_obb_pca(pts)
                out.append({"poly": pts.tolist(), "cx": obx, "cy": oby, "w": w, "l": l, "rot_z": rz, "src": "ms_ml"})
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("w", encoding="utf-8") as fh:
        for rec in out:
            fh.write(json.dumps(rec) + "\n")
    return out
```

### 9.2 Constructor DEM Real Terrarium `z=12` (`Cordillera_DEM_Real_ESE_24km`)

```python
import math, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image
from iuac_core.geo import enu_to_wgs84

def latlon_to_tile_f(lat_deg: float, lon_deg: float, z: int) -> tuple[float, float]:
    n = 2.0 ** z
    tx = (lon_deg + 180.0) / 360.0 * n
    lr = math.radians(lat_deg)
    ty = (1.0 - math.asinh(math.tan(lr)) / math.pi) / 2.0 * n
    return tx, ty

def sample_terrarium_grid(
    tile_dir: Path, x0=1500.0, x1=24000.0, y0=-16000.0, y1=14000.0, nx=160, ny=170, z=12, elev_airport=5.0
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    xs = np.linspace(x0, x1, nx)
    ys = np.linspace(y0, y1, ny)
    # Pre-descarga única de tiles necesarios
    corners = [enu_to_wgs84(x, y) for x in (x0, x1) for y in (y0, y1)]
    txs = [latlon_to_tile_f(lat, lon, z)[0] for lat, lon, _ in corners]
    tys = [latlon_to_tile_f(lat, lon, z)[1] for lat, lon, _ in corners]
    tx0, tx1 = int(math.floor(min(txs))), int(math.floor(max(txs)))
    ty0, ty1 = int(math.floor(min(tys))), int(math.floor(max(tys)))
    tile_dir.mkdir(parents=True, exist_ok=True)
    mosaic = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), dtype=np.float32)
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            fp = tile_dir / f"{tx}_{ty}.png"
            if not fp.is_file():
                url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{tx}/{ty}.png"
                req = urllib.request.Request(url, headers={"User-Agent": "IUAC-DEM/2.0"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    fp.write_bytes(r.read())
            rgb = np.asarray(Image.open(fp).convert("RGB"), dtype=np.float32)
            elev = (rgb[:, :, 0] * 256.0 + rgb[:, :, 1] + rgb[:, :, 2] / 256.0) - 32768.0
            ry, rx = (ty - ty0) * 256, (tx - tx0) * 256
            mosaic[ry:ry + 256, rx:rx + 256] = elev

    h_tot, w_tot = mosaic.shape
    zz = np.zeros((ny, nx), dtype=np.float32)
    for j, yv in enumerate(ys):
        for i, xv in enumerate(xs):
            lat, lon, _ = enu_to_wgs84(float(xv), float(yv))
            txf, tyf = latlon_to_tile_f(lat, lon, z)
            px = np.clip((txf - tx0) * 256.0 - 0.5, 0.0, w_tot - 1.001)
            py = np.clip((tyf - ty0) * 256.0 - 0.5, 0.0, h_tot - 1.001)
            ix, iy = int(px), int(py)
            fx, fy = px - ix, py - iy
            v = (mosaic[iy, ix] * (1 - fx) * (1 - fy) + mosaic[iy, ix + 1] * fx * (1 - fy)
                 + mosaic[iy + 1, ix] * (1 - fx) * fy + mosaic[iy + 1, ix + 1] * fx * fy)
            rel = float(v) - elev_airport
            if rel <= 4.0:
                zz[j, i] = -8.0
            elif rel < 12.0:
                t = (rel - 4.0) / 8.0
                zz[j, i] = -8.0 + (rel + 8.0) * (t * t * (3.0 - 2.0 * t))
            else:
                zz[j, i] = rel
    return xs, ys, zz
```

### 9.3 Helper de Filtrado de Nubes de Puntos Preservando Todos los Atributos `POINT`

```python
import bpy, numpy as np

def filter_point_cloud_preserve_attrs(obj: bpy.types.Object, keep_mask: np.ndarray) -> tuple[int, int]:
    """Filtra vertices de una nube GN conservando TODOS los atributos POINT."""
    me = obj.data
    n = len(me.vertices)
    if n == 0 or len(keep_mask) != n:
        return n, n
    keep = np.asarray(keep_mask, dtype=bool)
    n_new = int(keep.sum())
    if n_new == n:
        return n, n_new
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    xyz = co.reshape(n, 3)[keep]

    saved = []
    for attr in me.attributes:
        if attr.domain != "POINT" or attr.name == "position":
            continue
        dt = attr.data_type
        if dt == "FLOAT":
            arr = np.empty(n, dtype=np.float32); attr.data.foreach_get("value", arr)
            saved.append((attr.name, dt, "value", arr[keep]))
        elif dt == "INT":
            arr = np.empty(n, dtype=np.int32); attr.data.foreach_get("value", arr)
            saved.append((attr.name, dt, "value", arr[keep]))
        elif dt == "BOOLEAN":
            arr = np.empty(n, dtype=bool); attr.data.foreach_get("value", arr)
            saved.append((attr.name, dt, "value", arr[keep]))
        elif dt == "FLOAT_VECTOR":
            arr = np.empty(n * 3, dtype=np.float32); attr.data.foreach_get("vector", arr)
            saved.append((attr.name, dt, "vector", arr.reshape(n, 3)[keep].ravel()))
        elif dt in ("FLOAT_COLOR", "BYTE_COLOR"):
            arr = np.empty(n * 4, dtype=np.float32); attr.data.foreach_get("color", arr)
            saved.append((attr.name, dt, "color", arr.reshape(n, 4)[keep].ravel()))

    me_new = bpy.data.meshes.new(f"{me.name}_filtered")
    me_new.from_pydata(xyz.tolist(), [], [])
    for name, dt, field, vals in saved:
        a = me_new.attributes.new(name=name, type=dt, domain="POINT")
        a.data.foreach_set(field, vals)
    me_new.update()
    old = obj.data
    obj.data = me_new
    if old.users == 0:
        bpy.data.meshes.remove(old)
    me_new.name = old.name
    return n, n_new
```

### 9.4 Shaders Clave: Muro Urbano Métrico + Bosque Cerros (`Translucent BSDF`, Sin SSS)

```python
import bpy

def build_mat_bosque_cerros_tropical(name: str = "Mat_BosqueCerros_Tropical_PBR") -> bpy.types.Material:
    """Verde selva compensado para sol dorado (1.0, 0.72, 0.42), CERO Random Walk SSS."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.88
    spec = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if spec:
        spec.default_value = 0.08

    oi = nt.nodes.new("ShaderNodeObjectInfo")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0.15, (0.004, 0.032, 0.010, 1.0)
    cr.elements[1].position, cr.elements[1].color = 0.95, (0.026, 0.098, 0.022, 1.0)
    cr.elements.new(0.45).color = (0.010, 0.058, 0.016, 1.0)
    cr.elements.new(0.75).color = (0.018, 0.082, 0.020, 1.0)
    nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_type = "INSTANCER"
    attr.attribute_name = "canopy_tint"
    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"; mix_c.blend_type = "MIX"; mix_c.inputs[0].default_value = 0.35
    nt.links.new(ramp.outputs["Color"], mix_c.inputs[6])
    nt.links.new(attr.outputs["Color"], mix_c.inputs[7])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange"); mr.clamp = True
    mr.inputs["From Min"].default_value = -0.45; mr.inputs["From Max"].default_value = 0.95
    mr.inputs["To Min"].default_value = 0.48; mr.inputs["To Max"].default_value = 1.16
    nt.links.new(geom.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])

    mul_ao = nt.nodes.new("ShaderNodeMix")
    mul_ao.data_type = "RGBA"; mul_ao.blend_type = "MULTIPLY"; mul_ao.inputs[0].default_value = 0.85
    nt.links.new(mix_c.outputs[2], mul_ao.inputs[6])
    nt.links.new(mr.outputs["Result"], mul_ao.inputs[7])
    nt.links.new(mul_ao.outputs[2], bsdf.inputs["Base Color"])

    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    nt.links.new(mul_ao.outputs[2], trans.inputs["Color"])
    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.inputs["Fac"].default_value = 0.10
    nt.links.new(bsdf.outputs["BSDF"], mix_sh.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out.inputs["Surface"])
    return mat

def add_metric_object_coords(nt: bpy.types.NodeTree) -> bpy.types.NodeSocket:
    """Devuelve coordenadas Object compensadas por INSTANCER('scale_xyz') -> ventanas/zinc SIN deformar."""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sc = nt.nodes.new("ShaderNodeAttribute")
    sc.attribute_type = "INSTANCER"
    sc.attribute_name = "scale_xyz"
    vm = nt.nodes.new("ShaderNodeVectorMath")
    vm.operation = "MULTIPLY"
    nt.links.new(tc.outputs["Object"], vm.inputs[0])
    nt.links.new(sc.outputs["Vector"], vm.inputs[1])
    return vm.outputs["Vector"]
```

---

## 10. Playbook de Contingencia y Recuperación

| Síntoma / Fallo | Diagnóstico probable | Acción inmediata (sin degradar calidad) |
|---|---|---|
| **Overpass devuelve `429` / `504`** | Límite temporal del servidor principal | Alternar a `https://overpass.kumi.systems/api/interpreter` o `https://lz4.overpass-api.de/api/interpreter` con backoff `5 s / 15 s / 30 s` y caché obligatorio en JSON. |
| **Fallo de descarga MS ML (`032320102`)** | Corte temporal Azure Blob | Reintentar 2 veces; si persiste, activar fallback satelital `B1`/`B2` + subdivisión por manzanas OSM (`360`/`1,406` ways), manteniendo el objetivo `A1 >= 2,500`. |
| **Fallo S3 Terrarium DEM `z=12`** | Error de red puntual | Reintentar por tile; fallback: conservar cordones BK con borde hundido `-18 m` + 3 estribaciones cercanas + eliminación de la nube blanca en `svbc_satelite_48km_real_4k.jpg`. |
| **Smoke-test `C2` (`640×360@16 spp`): cerros aún oliváceos/marrón** | Doble `Mist` sigue activo o canal `R` alto bajo sol `(1.0, 0.72, 0.42)` | Confirmar en `render_piloto_l4.py` que la bruma azul-gris base quedó en `fac=0.0` y `mist_settings.start=1600, depth=20000, To Max=0.10`; bajar canal `R` de `ramp_forest` y `Mat_BosqueCerros_Tropical_PBR` en `-25%`. |
| **`VmHWM > 9,300 MB` en Colab T4** | Colección nueva no registrada en `sectores_escena.json`, `Realize Instances` accidental o demasiado bosque oculto | Auditar con `auditar_memoria_t4.py --enforce-gate3`; verificar `0` `Realize Instances`; subir espaciado en laderas ocultas `> 10 km` de `45 → 60 m`. Si tras reintentos sin pérdida (`OPTIX → CUDA → CUDA tile=256`) sigue OOM → `ESCALATE_HIGHER_RAM_GPU`. |
| **`validar_gate_vialidad_svbc.py` falla Gate 6** | Vehículos nuevos nombrados `M3_Vehiculo_Via_*` | Renombrar inmediatamente a `ESE_Flota_Troncal9_Pts` / `ESE_EstacNE_Autos_Pts` para restaurar `14/14` exacto. |
| **Líneas oscuras finas en bordes de anillos satelitales** | `visible_shadow = True` en planos superpuestos | Establecer `obj.visible_shadow = False` en `M4_Terreno_Ortofoto_IUAC_z18`, `SVBC_Terreno_Satelital` y `Terreno_Satelite_AnilloMedio_13km`. |
