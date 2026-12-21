# Reporte de Integración `INT_B` (`int_b_iter_04`) — Pradera Costera PBR 2K World Space y Re-Fusión `M3` (`m3_iter_24`) en Mapa Maestro `M4` (SVBC)

## 1. Alcance y Aislamiento Total

La iteración **`int_b_iter_04`** parte de la re-fusión reproducible y no destructiva **`M3` (`m3_iter_24`, firma `0324a423e6f6f2f0`) + `M4` (SVBC)** completada en `int_b_iter_03` y reemplaza el material oscuro de aspecto pantanoso de la pradera (`aerial_grass_rock_diff_1k.jpg` + `HSV Value=0.25`) por una **pradera costera fotorrealista de 4 capas en *World Space*** (`Grass004_2K` + `Ground037_2K` + `Ground109_2K` CC0), además de cerrar la costura horizontal residual entre `M3_Grama_Silvestre_Sur` y `M3_Grama_Silvestre_Este` al este de la rotonda.

Se preservan íntegramente:
- La **cancha de voleibol FIVB** nueva de `m3_iter_24` (`8` objetos `M3_Cancha_Voleibol_*` + plantilla `_Tpl_M3_volleyball`).
- Toda la **infraestructura vial 3D y contexto este** cedida por `M3` a `INT_B` desde `m3_iter_23`, en `escenas/assets/models/int_b_m3_m4/int_b_vialidad_y_contexto_base.blend` (`595` objetos raíz, `9` plantillas, `39.53 MB`).
- Todas las mejoras de **`INT_B`**: alineación satelital `20x` (`99.02%`), demarcación vial **INTT** completa, `7` carteles dinámicos fuera de brocal (`0` colisiones), `HANAGARES_1` abierto de lado y lado en memoria, Zona Industrial Este (`151` contenedores BK reales, Aerocentro nivelado, Drapcom, `SENIAT-Este`, `SENIAT–ARFF`), y optimización RAM/VRAM para Tesla T4 (`769.68 MB < 950 MB`).

| Rol | Archivo | Bytes | MB | Estado |
|---|---|---:|---:|---|
| Base SVBC (solo lectura) | `escenas/escena_aeropuerto_svbc.blend` | `94,546,536` | `90.17` | Inalterado |
| Entrada `M4` (solo lectura) | `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend` | `423,521,745` | `403.90` | Inalterado |
| Entrada `M3` (`m3_iter_24`, solo lectura) | `escenas/trabajo/M3_macro_zona_deportiva/escena_macro_zona_deportiva_m3.blend` | `336,203,316` | `320.63` | Inalterado (Drive `1zmF7iEp5078xoIQmbrpB9P7F85OC0SD3`) |
| Paquete base vial/contexto `INT_B` | `escenas/assets/models/int_b_m3_m4/int_b_vialidad_y_contexto_base.blend` | `41,446,493` | `39.53` | `595` objs raíz, `9` plantillas, `49` imgs |
| **Salida `INT_B` (`int_b_iter_04`)** | `escenas/trabajo/00_integracion_final/escena_mapa_svbc_m3_m4.blend` | **`807,063,128`** | **`769.68`** | **`zstd`, empaquetado, `< 950 MB`** |

- **Origen georreferenciado:** `ORIGEN_IUAC_TERMINAL2` en `(0, 0, 0)` (`lat 10.107926, lon -64.685611, elev 7.62 m`).
- **`Terminal_2` intacto:** visible, `7,673` vértices, sin alteraciones.
- **Slot reservado `M1+M2`:** `00_Slot_Edificio_IUAC_M1_M2` completamente vacío (`0` objetos, `0` subcolecciones).
- **`estado_modulos.json`:** no modificado por esta misión aislada.
- **Blender utilizado:** `3.6.23 LTS` estricto (`Principled BSDF` vía `n.type == 'BSDF_PRINCIPLED'`, `sRGB` en albedo/ortofoto/letrero y `Non-Color` en roughness/normal/metallic/AO).

---

## 2. Mejoras de `int_b_iter_04` — Pradera Costera PBR 2K y Cierre Sur-Este

### 2.1 Diagnóstico del aspecto "pantanoso" previo
El shader `M3_Grama_Silvestre` heredado de `m3_iter_24` combinaba `aerial_grass_rock_diff_1k.jpg` (textura oscura de suelo musgoso) con `HSV Value = 0.25` y dos nodos `MULTIPLY` ultra-estirados (`0.019 / 0.0073`), generando un aspecto fangoso/pantanoso y verdoso oscuro poco realista bajo luz solar costera.

### 2.2 Nuevo asset CC0 y shader PBR de 4 capas en *World Space*
- **Nuevo asset (`descargar_assets_int_b.py`):** se incorporó **`Ground109`** (`ambientCG`, `2K-JPG` CC0: tierra seca arenosa beige costera con gravilla fina — `Color`, `NormalGL` y `Roughness`).
- **Función `_build_photoreal_coastal_meadow_material(name, soil_thresh, dry_fac)` (`enriquecer_realismo_int_b.py`):** proyectada en *World Space* (`ShaderNodeNewGeometry.Position`, `BOX` con `projection_blend=0.25`):
  - **Capa 1 (grama base sin tiling):** doble muestreo rotado y desfasado de `Grass004_2K` (`Scale=0.24, RotZ=11°` y `Scale=0.068, RotZ=67°`, mezcla orgánica `Noise Scale=0.055`, `MapRange 0.34..0.66 → 0..0.45`, `HSV(0.495, 0.90, 0.72)`).
  - **Capa 2 (variación soleada/dorada):** rama `HSV(0.455, 0.76, 0.88)` mezclada por Perlin macro (`Scale=0.024, Detail=8, Distortion=0.40`, rampa `0.38..0.62`, factor `min(0.85, dry_fac * 1.45)`).
  - **Capa 3 (grama rala y tierra seca costera):** `Ground037_2K` (`Scale=0.18, RotZ=37°`, `HSV(0.490, 0.86, 0.78)`, rampa `[soil_thresh-0.12..soil_thresh+0.02] × 0.78`) + `Ground109_2K` (`Scale=0.14, RotZ=23°`, `HSV(0.500, 0.88, 0.78)`, rampa `[soil_thresh-0.03..soil_thresh+0.10]`), modulados con máscara multi-escala (`Noise 0.022` + `0.095`).
  - **Ruptura meso-escala de macollas:** `Noise Scale=0.14, Detail=8, Roughness=0.75`, rampa `0.34..0.66` → `(0.58,0.56,0.48)..(1.12,1.08,0.96)`, `MULTIPLY` `Fac=0.42`, evitando aspecto liso/pastel tras el denoiser `OPENIMAGEDENOISE`.
  - **Capa 4 (respuesta física mate):** `Roughness` mezclada en `MapRange(0.80..0.96)`, `Specular=0.20`, `NormalMap(Strength=1.25)` + micro-`Bump(Strength=0.30, Distance=0.04, Noise Scale=12.0)`.
- **Materiales reconstruidos:**
  - `M3_Grama_Silvestre` (`soil_thresh=0.52, dry_fac=0.45`).
  - `M3_Cesped_Mediana` (`soil_thresh=0.58, dry_fac=0.35`), unificando las medianas viales visibles en `05` y `06`.
  - `_harmonize_grass_bermuda_ramp()` aplicado como salvaguarda segura (en la escena fusionada `grass_bermuda_01` no posee `VALTORGB`, conservando la textura natural brillante de `M4`).
- **Cierre de costura Sur–Este (`_clean_parcela_cesped_seam()`):** ajuste de `2` vértices NW de `M3_Grama_Silvestre_Sur` (`x < 306, y > 340` → `y=344.35`; vértices superiores `z > 0.05` → `z=0.1397`, `visible_shadow=False`), eliminando la línea horizontal residual al este de la rotonda reportada en `iter_03`.

### 2.3 Base conservada de `int_b_iter_03` (`m3_iter_24` + `INTB_Base_Vialidad_y_Contexto`)
- **Añadido en `m3_iter_24`:** `8` objetos `M3_Cancha_Voleibol_*` + `_Tpl_M3_volleyball` (`Mikasa Volleyball`).
- **Cedido por `M3` desde `m3_iter_23`:** `12` cintas planas guía eliminadas y `INTB_Base_Vialidad_y_Contexto` (`595` objetos) anexado bajo `M3_Macro_Terreno_y_Vialidad`; **`13`** plantillas `.001` deduplicadas, **`518`** slots de material `.001` consolidados y **`36`** materiales redundantes eliminados (`M3_Asfalto_Vial_Plano`: `0` usuarios).
- **Empalme `Parcela_Cesped_80x40` y `INTB_Verge_Front_Norte`:** bordes expandidos sin brechas ni cuña arenosa junto a `FoodKart`, más fallback `INTB_Isla_Palma_01` (`_Tpl_palm_tree_a`).

---

## 3. Resumen Conservado: Calibración 20x, Señalización INTT, `HANAGARES_1` Abierto y Zona Este

- **Calibración satelital `20x` (`G01..G15`):** `79.84 %` → **`99.02 %`**, `det(J) ∈ [0.8105, 1.3729]` (`467` mallas deformadas en XY, `222` props rígidos trasladados/rotados, `8` galpones este alineados / `72` objetos).
- **`HANAGARES_1` abierto de lado y lado en memoria:** `350` caras de muros cerrados/espina `mat01` (`Z ≤ 5.25`), `162` caras de oficinas azules/vidrio y `4` carteles interiores flotantes eliminados; columnas, cerchas, techos arqueados, losas, anexo sur, `Fascia_Blanca`, `LED_HighBay`, carteles superiores, aeronaves y `HANAGARES_2` intactos.
- **Demarcación vial INTT completa (`01, 02, 03, 04, 06`):** `4` flechas `+Z` dextrógiras centradas en carril, cebra perpendicular de `8` franjas (`8.49 m`, `0` líneas cruzándola), `2` barras de pare paralelas, guía amarilla discontinua en intersección Y, barra sólida completa en `Ramal_SO`, V-Gore pintado + `2` chevrones en nariz `YSO`, cebra y pare del estacionamiento elevados a `Z=+0.0042`, cierre `DA_1→DA_2` (`29 m`) sin `"X"` (`70` caras recortadas) + V-Gore tangente en Distribuidor Oeste, cierre `DA_4→DA_5` en bifurcación norte, pintura termoplástica *World Space* sin sombras (`287` objs), y **`7` carteles 3D BlenderKit con `0` colisiones viales**.
- **Zona Industrial Este, `SENIAT-Este` y `SENIAT–ARFF`:** `151` contenedores reales BK en patios de grava cálida `Ground037_2K`, `6` postes LED, Aerocentro nivelado con pórtico beige/letrero, `4` cuerpos `SENIAT-Este` y estacionamiento `SENIAT–ARFF` (`10` vehículos instanciados).
- **Optimización RAM/VRAM T4 y balance final:** `15` texturas `<= 1K`, `9` `<= 2K`, `5` mallas compartidas decimadas, `4K` ortofotos intactas (`svbc_iuac_ortho_z18_4k.png`, `z19_4k.png`, `SVBC_ORTHOPHOTO_SAT.png`), **`3,227`** objetos en `00_Slot_Macro_Zona_Deportiva_M3` (`356` instancias reales en `INT_B_Realismo_BK_PBR`), **`841/841`** imágenes empaquetadas (`99` dedup SHA-256, `0` rotas), `0` `SUBSURF > 1`, `tpl_leaked = []`, **`m3_m4_hits = []`**, **`m4_int_hits = []`**.

---

## 4. Renders QA Finales (`int_b_iter_04` — Cycles CPU Local `1280×720 / 28 spp`)

Renderizado definitivo en **Cycles CPU local** (`1` cámara por subproceso, `use_persistent_data = False`, `OPENIMAGEDENOISE` `RGB_ALBEDO`, `adaptive_threshold = 0.05`, sin usar ni esperar Colab T4). En `int_b_iter_04` se re-renderizaron las `6` vistas afectadas por la pradera (`01..06`, Tanda 1 `01..04`: `404.67 s`, Tanda 2 `05..06`: `188.79 s` según `qa_render_summary.json`); `09` y `10` (Zona Este) se conservan sin cambios de `iter_03`.

| Archivo | Resolución | Samples | Tiempo (s) | Bytes | Validación Visual |
|---|---|---:|---:|---:|---|
| `00_int_b_estudio_satelital_diagnostico.png` | `2048×2710` | diagnóstico | — | `7,958,038` | Registro base sobre `z18/z19` |
| `01_int_b_cenital_satelital_m3_m4.png` | `1280×720` | `28` | `107.57` | `1,444,082` | **Pradera costera verde-oliva/dorada + `Ground109`**, sin aspecto pantanoso, sin costura este de la rotonda |
| `02_int_b_empalme_avaeropuerto_h1.png` | `1280×720` | `28` | `99.69` | `1,259,785` | Integración orgánica con suelo satelital SVBC, `H1` abierto, señalización INTT nítida |
| `03_int_b_macrozona_deportiva_svbc.png` | `1280×720` | `28` | `109.46` | `1,236,497` | Relieve de macollas y claros secos naturales bajo cancha/voleibol FIVB, sin línea Sur–Este |
| `04_int_b_corredor_avaeropuerto_bajo.png` | `1280×720` | `28` | `87.95` | `1,090,270` | Pradera natural mate a ras de brocal junto a `FoodKart`, 4 flechas `+Z`, cebra y carteles |
| `05_int_b_terminal2_seniat_h2.png` | `1280×720` | `28` | `98.22` | `1,250,473` | `M3_Cesped_Mediana` consistente con pradera, `H1` abierto, `Terminal_2`/`SENIAT`/`H2` intactos |
| `06_int_b_distribuidor_oeste_t2.png` | `1280×720` | `28` | `90.58` | `1,165,310` | `DA_1→DA_2` continuo, medianas unificadas, V-Gore recto, `INTB_Isla_Palma_01` |
| `07_int_b_validacion_oclusion_15_modelos.png` | `2184×1596` | diagnóstico | — | `3,977,813` | Atlas `Model-OFF` vs `Model-ON` (`G01..G15`, `99.02 %`) |
| `08_int_b_comparativa_antes_despues_satelital.png` | `2104×1056` | diagnóstico | — | `2,308,152` | Comparativa `ANTES` vs `DESPUÉS` (`detJ=[0.8105, 1.3729]`) |
| `09_int_b_zona_este_aerocentro_drapcom.png` | `1280×720` | `28` | `84.31` | `1,037,178` | *(Conservada `iter_03`)* Aerocentro nivelado, pórtico beige/letrero, bulevar con palmas |
| `10_int_b_zona_este_contenedores.png` | `1280×720` | `28` | `89.65` | `1,102,317` | *(Conservada `iter_03`)* Patio grava cálida, `151` contenedores BK, camiones y `6` LEDs |

---

## 5. Verificación Automática (`I1..I10`) y Respaldo en Google Drive

Suite `scripts/modulos/int_b_mapa_m3_m4/verificar_m3_m4.py -- --check-drive`: **`10/10 PASS`** (`drive_checked=True, drive_missing=[]`). El check **`I5`** valida ahora `Grass004_2K-JPG_Color.jpg` + `NEW_GEOMETRY` en `M3_Grama_Silvestre`.

| Carpeta Drive (`Planos IUAC`) | ID | Contenido |
|---|---|---|
| `escenas/trabajo/00_integracion_final/` | `11maXr_nUsXMUfgwHq3KqtR2o5Q1Aqojj` | `escena_mapa_svbc_m3_m4.blend` (`18Oc6zfYkUEZ5DtnW-1XE4Ai4r4WBYjfT`) |
| `escenas/assets/models/int_b_m3_m4/` | `16_tDuUoj5aAdx11X3uCcHA3s5FPk9Lnp` | `int_b_vialidad_y_contexto_base.blend` (`1CKFmtZUVx-rInN1bDAw2484wCLgZK7_h`) |
| `scripts/modulos/int_b_mapa_m3_m4/` | `1A-2_eXJ3IedpX7t50E3v0f3nokZvGabE` | `estudio_satelital_empalme_m3_m4.py`, `calibracion_satelital_int_b.py`, `extraer_base_vialidad_int_b.py`, `fusionar_m3_m4.py`, `descargar_assets_int_b.py` (con `Ground109` 2K), `construir_zona_este_int_b.py`, `enriquecer_realismo_int_b.py`, `verificar_m3_m4.py`, `qa_render_m3_m4.py` |
| `04_Trabajo en equipo/00_Integracion_Final/` | `1nUl0aH1UgHjr1-VnqN_KciEElCQ6FhkT` | `estudio_empalme_m3_m4.json`, `calibracion_satelital_int_b.json`, `auditoria_alineacion_20x.json`, `reporte_int_b_m3_m4.md` |
| `renders/trabajo/00_int_b_m3_m4_qa/` | `1anPFK1k5CODADSwrJ3JoY5tynMjuVvwg` | `00..10` PNGs + `qa_render_summary.json` |

## 6. Reproducibilidad

1. `python3 scripts/modulos/int_b_mapa_m3_m4/descargar_assets_int_b.py` *(incluye `Ground109_2K-JPG` CC0 de `ambientCG`)*
2. `python3 scripts/modulos/int_b_mapa_m3_m4/calibracion_satelital_int_b.py`
3. `$HOME/.local/bin/blender -b --python-exit-code 1 --python scripts/modulos/int_b_mapa_m3_m4/fusionar_m3_m4.py` *(requiere `escenas/assets/models/int_b_m3_m4/int_b_vialidad_y_contexto_base.blend` cuando `M3` sea `m3_iter_23+`)*
4. `python3 scripts/modulos/int_b_mapa_m3_m4/qa_render_m3_m4.py --overnight-cpu --res 1280x720 --samples 28 --views 1,2,3,4` y luego `--views 5,6` (o `--views 5,6,7,8` para regenerar también `09` y `10`)
5. `$HOME/.local/bin/blender -b --python-exit-code 1 --python scripts/modulos/int_b_mapa_m3_m4/verificar_m3_m4.py -- --check-drive`
