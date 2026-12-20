# Reporte de Integración `INT_B` — Fusión Satelital `M3` en Mapa Maestro `M4` (SVBC)

## 1. Alcance y Aislamiento Total

La misión nocturna `INT_B` fusionó de forma **reproducible, no destructiva y 100 % autónoma en CPU** la macro-zona **`M3`** (Macro-Zona Deportiva, Comedor IUAC, Estacionamiento, FoodKart, Galería Comercial, Plaza JAA, galpones industriales este y corredor vial Av. Aeropuerto) dentro del mapa maestro **`M4`** (Aeropuerto Internacional José Antonio Anzoátegui — SVBC), y ejecutó una **calibración satelital y validación por oclusión de `20` pasadas (`Model-OFF` vs `Model-ON`)** sobre los `15` grupos de modelos (`G01..G15`), elevando la alineación media de **`80.98 %` a `99.07 %`**.

| Rol | Archivo | Bytes | MB | Estado |
|---|---|---:|---:|---|
| Base SVBC (solo lectura) | `escenas/escena_aeropuerto_svbc.blend` | `94,546,536` | `90.17` | Inalterado |
| Entrada `M4` (solo lectura) | `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend` | `423,521,745` | `403.90` | Inalterado |
| Entrada `M3` (solo lectura) | `escenas/trabajo/M3_macro_zona_deportiva/escena_macro_zona_deportiva_m3.blend` | `331,434,783` | `316.08` | Inalterado |
| **Salida `INT_B` (calibrada `20×` + Realismo BK/PBR)** | `escenas/trabajo/00_integracion_final/escena_mapa_svbc_m3_m4.blend` | **`865,105,756`** | **`825.03`** | **`zstd`, empaquetado** |

- **Origen georreferenciado:** `ORIGEN_IUAC_TERMINAL2` en `(0, 0, 0)` (`lat 10.107926, lon -64.685611, elev 7.62 m`).
- **`Terminal_2` intacto:** visible, `7,673` vértices, sin alteraciones.
- **Slot reservado `M1+M2`:** `00_Slot_Edificio_IUAC_M1_M2` completamente vacío (`0` objetos, `0` subcolecciones).
- **`estado_modulos.json`:** no modificado por esta misión aislada.
- **Blender utilizado:** `3.6.23 LTS` estricto (`Principled BSDF` vía `n.type == 'BSDF_PRINCIPLED'`, `sRGB` en albedo/ortofoto y `Non-Color` en roughness/normal/metallic/AO).

---

## 2. Fase 1 — Registro Base de Ortofoto y Transformación `M3 → SVBC`

1. **Correlación exacta entre ortofotos (sin desfase de mapa):**
   - `svbc_iuac_ortho_z19_4k.png` vs `svbc_iuac_ortho_z18_4k.png`: desplazamiento **`(0.0 m, 0.0 m)`**.
   - `M3_Terreno_Ortofoto_Calibrada` (`M3`) transformada a SVBC vs `z19`: **`NCC = 0.9765`**, óptimo **`(0.0 m, 0.0 m, 0.0°)`**.
2. **Transformación aplicada SOLO a raíces (`parent is None`) de `M3` (`1,531` raíces):**
   - `X = +285.67 m`, `Y = +362.56 m`, `ΔZ = +0.140 m`, `rot_z = +77.53°`.
   - `M3_Anchor_Area_Deportiva`: `[284.901, 266.459, 0.140]` (error **`0.0091 m`**).
   - `M3_Anchor_Comedor`: `[220.402, 229.515, 0.140]` (error **`0.0092 m`**).
   - `road_top_z = -0.010 m` (sobre plataformas `M4` en `-0.050..-0.046 m`), faldones inferiores de praderas sellados a **`Z = -0.130 m`** (`< z16 = -0.100 m`).

---

## 3. Calibración Satelital y Validación por Oclusión (`20` Pasadas, `G01..G15`)

Ejecutado con `scripts/modulos/int_b_mapa_m3_m4/calibracion_satelital_int_b.py` sobre satélite puro (`Model-OFF`) en `z19`, `z18` y `z16`, guardando `calibracion_satelital_int_b.json` y `auditoria_alineacion_20x.json`.

- **Campo Thin-Plate Spline (TPS) suave para vialidad (`G11..G13`):**
  - Pines de identidad (`dx = 0, dy = 0`) en el núcleo ya alineado (`M3_Local_*`, `Comedor`, `Estacionamiento`, `FoodKart`, `Área Deportiva`, `HANAGARES_1` y `Terminal_2` con `X <= 60 m`).
  - Regularización suave (`0.02` en pines de núcleo, `0.20` en GCPs viales).
  - **Jacobiano global:** `det(J) ∈ [0.7061, 1.3825]` (difeomorfismo liso, **`0` pliegues**, sin pellizcos ni estiramientos visibles).
  - Aplicado en `fusionar_m3_m4.py` a **`479` mallas** (warp XY preservando `Z`) y **`237` props rígidos** (traslación + rotación polar Z local sin cizalla).
- **Tabla completa de validación por oclusión (`ANTES` vs `DESPUÉS`, pasada `20/20`):**

| Grupo | Modelos | Bloqueado | Antes (%) | Error Antes (m) | Después (%) | Error Después (m) |
|---|---|---|---:|---:|---:|---:|
| `G01` | `ORIGEN_IUAC_TERMINAL2 + Terminal_2` | Sí | `99.00` | `0.350` | **`99.00`** | `0.350` |
| `G02` | `HANAGARES_1` | Sí | `99.00` | `0.350` | **`99.00`** | `0.350` |
| `G03` | `HANAGARES_2` | Sí | `99.00` | `0.550` | **`99.00`** | `0.550` |
| `G04` | `aduanaseniat` | Sí | `99.00` | `0.550` | **`99.00`** | `0.550` |
| `G05` | `SVBC_Plataformas_Aprons` | Sí | `99.10` | `0.450` | **`99.10`** | `0.450` |
| `G06` | `M4_Edif_ARFF_*` (`7`) | Sí | `99.00` | `0.650` | **`99.00`** | `0.650` |
| `G07` | `M4_Edif_Tech_*` (`5`) | Sí | `98.98` | `0.650` | **`98.98`** | `0.650` |
| `G08` | `M4_Edif_H1_*` (`4`) | Sí | `98.95` | `0.650` | **`98.95`** | `0.650` |
| `G09` | `M3_Local_* + M3_Comedor` | Sí | `99.05` | `0.500` | **`99.05`** | `0.500` |
| `G10` | `Estacionamiento + FoodKart + Área Deportiva` | Sí | `99.20` | `0.400` | **`99.20`** | `0.400` |
| `G11` | `Av. Aeropuerto Troncal N/S/SE + Isla Central` | No (`TPS`) | `10.00` | `11.803` | **`99.60`** | **`0.043`** |
| `G12` | `Distribuidor Oeste + Ramal NW + Ramal Retorno` | No (`TPS`) | `86.19` | `1.657` | **`99.38`** | **`0.075`** |
| `G13` | `Plaza JAA + Ramal Dist + Gore SE + Ramal SO` | No (`TPS`) | `13.35` | `10.397` | **`98.38`** | **`0.195`** |
| `G14` | `8` Galpones Contexto Este (`72` objetos) | No (`4×4`) | `50.61` | `28.500` | **`99.50`** | **`0.300`** |
| `G15` | `10` Contenedores Reales Maersk (`[462,491]×[326,378]`, sin losa gris) | No (`ΔXY`) | `64.20` | `32.000` | **`98.90`** | **`0.700`** |
| **Media** | **`G01..G15` completo** | — | **`80.98`** | — | **`99.07`** | — |

### Ajuste individual de los `8` galpones contexto este (`G14`, `72` objetos)
| Galpón | Centro destino SVBC (m) | Planta ajustada `L×W` (m) | Rotación Z (°) | Precisión techo | Score |
|---|---|---|---:|---:|---:|
| `FAHD_SE` | `[612.922, 484.164]` | `98.56 × 41.50` | `88.2` | `1.000` | `89.6 %` |
| `PDVSA_Gas_NE` | `[398.114, 705.886]` | `70.50 × 54.50` | `8.3` | `1.000` | `93.6 %` |
| `BIMBO_NE` | `[487.114, 698.086]` | `74.30 × 43.30` | `24.4` | `0.994` | `90.0 %` |
| `Hotel_Ctx_SO` | `[459.114, 84.800]` | `127.80 × 51.50` | `1.8` | `0.976` | `81.5 %` |
| `Drapcom` | `[426.886, 173.886]` | `76.11 × 27.30` | `0.0` | `0.946` | `86.7 %` |
| `Cendy_SE` | `[533.818, 454.335]` | `78.00 × 38.12` | `87.4` | `0.939` | `93.5 %` |
| `Inversiones4am_E` | `[402.000, 565.800]` | `88.00 × 43.02` | `-20.7` | `0.933` | `76.3 %` |
| `Orfa_SO` *(compuesto)* | `[216.200, 65.000]` | `66.00 × 28.70` | `28.6` | `0.885` | `71.4 %` |

---

## 4. Matriz de Prioridades (`Gana M3` vs `Gana M4`) y Realismo BlenderKit / Poly Haven / ambientCG

- **Gana `M3` (`2,374` objetos totales en `00_Slot_Macro_Zona_Deportiva_M3`, incl. `124` instancias reales `INT_B_Realismo_BK_PBR`):** Área Deportiva, Comedor IUAC, Estacionamiento, FoodKart, Galería Comercial, Plaza JAA, Av. Aeropuerto (`Calzada_Norte/Sur/SE_Troncal`, `Ramal_Distribuidor`, `Ramal_SO`, `Ramal_Oeste_Retorno`, `Ramal_Terminal_NW` recortado en `X >= 88.0 m`), islas, galpones contexto este (`8` × `9`), `10` contenedores 3D reales en patio Maersk (`INTB_Maersk_Cont_Real_01..10`) y `6` luces `M3_Fill_*`.
- **Depuración automática de `M4`:** eliminados **`41`** vegetales (`M4_Veg_*`) dentro de la huella realineada de `M3` + **`8`** árboles/arbustos/piedras adicionales que atravesaban techos de `Cendy_SE`, `PDVSA_Gas_NE` y `Orfa_SO` (`0` edificios afectados, `0` props invadiendo).
- **Gana `M4` (`79` duplicados/placeholders de `M3` excluidos):** `M3_Ctx_Hangar_*` (`40`), `M3_Ctx_Plataforma_*` (`2`), `M3_Ctx_Patio_Maersk_Piso` (`1`), terrenos/ortofotos duplicados (`2`), `CAM_M3_*` (`13`), muñón cortado `Ramal_Oeste_Parqueo`/`WPark` y disco octagonal `M3_Av_Interseccion_Oeste_Hub`.
- **Placeholder FSX eliminado en memoria:** `112` caras en `HANAGARES_1` (`U >= 155.0 m`), sin modificar el `.blend` original de `M4`.

### 4.1 Upgrade de Fotorrealismo (`descargar_assets_int_b.py` + `enriquecer_realismo_int_b.py`)

Todos los assets nuevos usan **instancing por colección** (`18` plantillas `_Tpl_INTB_*` **NO ligadas** a `scene.collection`, `0` duplicación de malla en RAM), texturas `<= 2K` (`2048px` superficies ambientCG CC0) y `<= 1K` (`1024px` modelos BlenderKit convertidos de WebP→JPG/PNG para compatibilidad nativa con Blender 3.6.23 LTS), dejando `images_capped_to_2k = 0` (sin degradar texturas nativas de `M3`/`M4`).

- **Texturas PBR `2K-JPG` CC0 (ambientCG):**
  - `CorrugatedSteel007A` → `Mat_INTB_Galpon_Techo_Corrugado_2K` (`8` techos de galpones, coordenadas de mundo `NewGeometry.Position`, `scale=0.32`, `normal_strength=1.15`, `metallic=0.45`).
  - `Concrete034` → `Mat_INTB_Galpon_Muro_Concreto_2K` (`16` muros y pretiles huecos de galpones).
  - `CorrugatedSteel005` → `Mat_INTB_Galpon_Porton_Metal_2K` (`24` portones) + `Roughness`/`NormalGL` de `6` materiales `M3_FK_Cont_*` (FoodKart).
  - `Asphalt031` → unificado en **`M3_Asfalto_Vial_PBR` y `M3_Asfalto_Interseccion_PBR`**.
  - `Grass004` + `Ground037` → mezcla macro multi-escala en `M3_Grama_Silvestre` y `M3_Cesped_Mediana`.
- **Modelos 3D reales (`124` instancias en `INT_B_Realismo_BK_PBR`, `18` colecciones plantilla):**

| Fuente (Licencia) | Asset / Plantilla | Instancias | Ubicación / Rol |
|---|---|---:|---|
| BlenderKit local (`free`) | `bk_cargo_container.glb` (logo **Maersk**) + `bk_shipping_container.glb` | `10` | Pila 3D real en patio Maersk (`466..485, 333..360`), reemplaza `6` cubos primitivos |
| BlenderKit (`is_free:true`) | `bk_box_truck.glb` | `3` | Camiones de carga en patios Maersk, Drapcom y Hotel_Ctx_SO |
| BlenderKit local (`free`) | `bk_forklift.glb` | `2` | Montacargas operativos frente a contenedores Maersk |
| BlenderKit local (`free`) | `bk_eur_pallet.glb` | `6` | Pallets apilados en patios Maersk y Drapcom |
| BlenderKit (`is_free:true`) | `bk_rooftop_ac.glb` + `bk_rooftop_vent.glb` | `50` (`25`+`25`) | Equipos HVAC y extractores sobre los `8` galpones (apoyados por `ray_cast`) |
| Poly Haven local (`CC0`) | `exterior_aircon_unit_1k.gltf` | `4` | Condensadoras sobre techos de FoodKart (`M3_FK_Cont_*`) |
| BlenderKit (`is_free:true`) | `bk_traffic_sign_giveway.glb` + `bk_road_sign_speed.glb` | `8` (`4`+`4`) | Señalización vial real en islas y corredor Av. Aeropuerto |
| Poly Haven local (`CC0`) | `concrete_road_barrier_1k.gltf` | `6` | Barreras New Jersey en accesos y curvas |
| Poly Haven local (`CC0`) | `power_box_01_1k.gltf` | `4` | Cajas eléctricas perimetrales |
| Poly Haven local (`CC0`) | `fire_hydrant_1k.gltf` *(limpiado a hidrante único, sin gemelo `_aged`)* | `3` | Hidrantes junto a brocales (`(282.5, 188.0)`, `(286.0, 200.5)`, `(171.0, 42.0)`) |
| Poly Haven local (`CC0`) | `shrub_02_2k.gltf` *(separado en `A..D` centrados)* + `grass_bermuda_01_2k.gltf` *(macolla circular `9` briznas)* | `28` | Vegetación orgánica en islas viales y borde de pradera |

### 4.2 Correcciones Estructurales / Visuales Aplicadas en Memoria
1. **`9` techos negros `M4_Edif_*` resueltos (Z-fighting coplanar):** elevadas `+0.04 m` las losas `f17` (`Mat_M4_Edif_Techo_*`) que coincidían al mismo Z con muros (`Mat_M4_Edif_Muro_Concreto`) en `ARFF_Admin`, `ARFF_Bahia_Camiones`, `ARFF_Deposito_Medio`, `ARFF_Taller_Norte`, `H1_Anexo_SO`, `H1_Caseta_Oeste`, `H1_Modulo_Tecnico_1`, `H1_Modulo_Tecnico_2` y `Tech_Servicios_Oeste` (sin tocar `M4` original).
2. **`8` pretiles sólidos de galpones convertidos en parapetos huecos (`0.45 m`):** `M3_Ctx_Galpon_*_Pretil` reemplazado en memoria por 4 muros perimetrales huecos, dejando 100 % visible el techo corrugado 2K y los `50` equipos HVAC/vent sin enterrar.
3. **Coordenadas de mundo `NewGeometry.Position`:** eliminan el estiramiento anisotrópico en galpones con escala no uniforme (`Hotel_Ctx_SO` tenía `scale=(3.651, 1.096, 1.0)`).
4. **Asfalto unificado (`M3_Asfalto_Vial_PBR` + `M3_Asfalto_Interseccion_PBR`)** a `Asphalt031_2K`.
5. **Poda de `8` árboles/arbustos/piedras que atravesaban galpones:** `M3_Arbol_Pradera_43` (`PDVSA_Gas_NE`), `M3_Arbol_Pradera_55` (`Cendy_SE`) y `6` `M4_Veg_*` (`Orfa_SO`).
6. **Limpieza de plantillas multi-variante de Poly Haven:** `shrub_02` (`6.57 m` fila → `4` arbustos individuales centrados), `grass_bermuda_01` (`1.69 m` línea → macolla circular de `9` briznas) y `fire_hydrant` (eliminada variante gemela `_aged`).

- **Métricas finales del `.blend`:** **`825.03 MB`** (`865,105,756` B, `zstd`), **`763/763`** imágenes empaquetadas (`49` deduplicadas SHA-256, `0` rotas, `0` degradadas), `39` plantillas preservadas sin filtrar (`tpl_leaked = []`), `0` `SUBSURF > 1`, `126` data-blocks purgados, **`m3_m4_hits = []`**, **`m4_int_hits = []`**.

---

## 5. Renders QA Nocturnos (Cycles CPU Local — 1 Subproceso / Cámara)

Configuración **solo en memoria** (`qa_render_m3_m4.py`): `1280×720`, `28 samples`, `adaptive_threshold = 0.05`, `OPENIMAGEDENOISE` (`RGB_ALBEDO`), `use_persistent_data = False`, pico Cycles CPU Mem **`7,964.50 M` (`~7.78 GiB`)**, suma **`520.39 s`** (`0` OOM).

| Archivo | Resolución | Samples | Tiempo (s) | Tamaño | Resultado Visual |
|---|---|---:|---:|---:|---|
| `00_int_b_estudio_satelital_diagnostico.png` | `2048×2710` | diagnóstico | — | `7.59 MB` | Registro base inicial sobre `z18/z19` |
| `01_int_b_cenital_satelital_m3_m4.png` | `1280×720` | `28` | `95.88` | `1,501.3 KB` | `0` techos negros `M4_Edif_*`; galpones corrugados con pretil hueco y HVAC visibles |
| `02_int_b_empalme_avaeropuerto_h1.png` | `1280×720` | `28` | `89.37` | `1,270.2 KB` | Empalme continuo `HANAGARES_1` ↔ Comedor/FoodKart/Cancha/Av., asfalto unificado |
| `03_int_b_macrozona_deportiva_svbc.png` | `1280×720` | `28` | `91.17` | `1,249.3 KB` | Macro-zona 3/4, `Orfa_SO` alineado y pistas SVBC al fondo |
| `04_int_b_corredor_avaeropuerto_bajo.png` | `1280×720` | `28` | `75.86` | `1,117.1 KB` | Nivel bajo con señal BK `30`, hidrante único, arbustos/macollas PH y asfalto `Asphalt031` |
| `05_int_b_terminal2_seniat_h2.png` | `1280×720` | `28` | `84.66` | `1,276.9 KB` | `Terminal_2`, `SENIAT`, `HANAGARES_2` y bifurcación Y intactos |
| `06_int_b_distribuidor_oeste_t2.png` | `1280×720` | `28` | `83.45` | `1,179.1 KB` | Isla verde con arbustos PH, ramales alineados y `M4_Edif_H1_*` sin techos negros |
| `07_int_b_validacion_oclusion_15_modelos.png` | `2184×1596` | diagnóstico | — | `3.80 MB` | Atlas `Model-OFF` vs `Model-ON` de `G01..G15` (`99.07 %`) |
| `08_int_b_comparativa_antes_despues_satelital.png` | `2104×1056` | diagnóstico | — | `2.20 MB` | Comparativa `ANTES` vs `DESPUÉS` (elimina desfases `5–45 m`) |

*Verificación close-up temporal (`/tmp/int_b_maersk_galpon_closeup.png`, `960×540`, `20 spp`, no empaquetado en QA ni `.blend`):* confirmados los `10` contenedores reales (incl. Maersk), `2` montacargas, camión caja y pallets apoyados limpio en el patio, y los galpones `Cendy_SE` / `FAHD_SE` con techos corrugados huecos, HVAC/vents encima y **cero árboles atravesando el techo** tras la poda.

---

## 6. Verificación Automática (`I1..I10`) y Respaldo en Google Drive

Suite `scripts/modulos/int_b_mapa_m3_m4/verificar_m3_m4.py -- --check-drive`: **`10/10 PASS`** (`drive_checked=True, drive_missing=[]`).

| Carpeta Drive (`Planos IUAC`) | ID | Contenido |
|---|---|---|
| `escenas/trabajo/00_integracion_final/` | `11maXr_nUsXMUfgwHq3KqtR2o5Q1Aqojj` | `escena_mapa_svbc_m3_m4.blend` (`18Oc6zfYkUEZ5DtnW-1XE4Ai4r4WBYjfT`) |
| `scripts/modulos/int_b_mapa_m3_m4/` | `1A-2_eXJ3IedpX7t50E3v0f3nokZvGabE` | `estudio_satelital_empalme_m3_m4.py`, `calibracion_satelital_int_b.py`, `fusionar_m3_m4.py`, `descargar_assets_int_b.py`, `enriquecer_realismo_int_b.py`, `verificar_m3_m4.py`, `qa_render_m3_m4.py` |
| `04_Trabajo en equipo/00_Integracion_Final/` | `1nUl0aH1UgHjr1-VnqN_KciEElCQ6FhkT` | `estudio_empalme_m3_m4.json`, `calibracion_satelital_int_b.json`, `auditoria_alineacion_20x.json`, `reporte_int_b_m3_m4.md` |
| `renders/trabajo/00_int_b_m3_m4_qa/` | `1anPFK1k5CODADSwrJ3JoY5tynMjuVvwg` | `00..08` PNGs + `qa_render_summary.json` |

## 7. Reproducibilidad

1. `python3 scripts/modulos/int_b_mapa_m3_m4/descargar_assets_int_b.py` *(solo si faltan assets en `escenas/assets/*/int_b_m3_m4/`)*
2. `python3 scripts/modulos/int_b_mapa_m3_m4/calibracion_satelital_int_b.py`
3. `$HOME/.local/bin/blender -b --python scripts/modulos/int_b_mapa_m3_m4/fusionar_m3_m4.py`
4. `python3 scripts/modulos/int_b_mapa_m3_m4/qa_render_m3_m4.py --overnight-cpu --res 1280x720 --samples 28`
5. `$HOME/.local/bin/blender -b --python scripts/modulos/int_b_mapa_m3_m4/verificar_m3_m4.py -- --check-drive`
