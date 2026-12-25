# Auditoría de Peso, Memoria y Estandarización — `M1..M6` + `INT_FINAL`

**Fecha:** 2026-12-24 01:42:51 · **Modo:** 100% solo lectura (ningún `.blend` modificado)
**Motor:** Blender `3.6.23 LTS` (`--factory-startup`, parseo de encabezados sin `img.pixels`)

## 1. Resumen ejecutivo

La escena maestra **`INT_FINAL`** pesa **1482.5 MB** en disco, contiene **15.110 objetos** y **2.315 imágenes empaquetadas** que ocupan **1099.6 MB** comprimidas pero se expanden a **13741 MB (~13.42 GB)** de memoria cruda sin comprimir (VRAM/RAM).

- **Ahorro directo estimado en VRAM de texturas solo aplicando el Estándar IUAC:** **13741 MB → 6873 MB (`-50.0%`)**.
- **Desperdicio de geometría en `INT_FINAL`:** **671 mallas duplicadas sin instanciar** (1.851.056 polígonos extra) y **376 modificadores `SUBSURF` con nivel ≥ 2** (~15.277.635 polígonos generados al renderizar).
- **Duplicación cruzada entre módulos aislados (`M1..M6`):** **989 imágenes idénticas** aparecen repetidas en ≥ 2 módulos (470.5 MB empaquetados y **8037 MB VRAM** duplicados en Drive).

## 2. Comparativa por módulo (`M1..M6` + `INT_FINAL`)

| Módulo | Descripción | `.blend` (MB) | RAM pico abrir (MB) | Objetos | Mallas dup. | `SUBSURF≥2` | Imágenes | VRAM hoy (MB) | VRAM estándar (MB) | Ahorro | Mats `.001` | CS err. |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`M1`** | Fachada y Planta Alta | 702.1 | 0 | 9.010 | 345 | 368 | 1.209 | 8853 | 3426 | -61.3% | 547 | 80 |
| **`M2`** | Torre de Control TWR | 146.2 | 0 | 131 | 1 | 0 | 178 | 1204 | 731 | -39.3% | 15 | 10 |
| **`M3`** | Zona Deportiva y Comedor | 320.6 | 0 | 2.091 | 31 | 0 | 347 | 3188 | 1314 | -58.8% | 34 | 16 |
| **`M4`** | Aeropuerto SVBC | 403.9 | 0 | 1.704 | 12 | 0 | 438 | 1756 | 1663 | -5.3% | 83 | 43 |
| **`M5`** | Simulador APP Piso 2 | 144.4 | 0 | 569 | 94 | 0 | 272 | 1629 | 840 | -48.5% | 66 | 8 |
| **`M6`** | Planta Baja RAO | 401.0 | 0 | 4.944 | 307 | 213 | 932 | 6609 | 1808 | -72.6% | 419 | 73 |
| **`INT_FINAL`** | Maestro Completo SVBC+IUAC | 1482.5 | 0 | 15.110 | 671 | 376 | 2.315 | 13741 | 6873 | -50.0% | 1255 | 160 |

## 3. Dónde se va la memoria de texturas (Buckets)

| Módulo | Huérfanas / sin usar | Props `<1.5 m` con `≥2K` | Props `1.5–4 m` con `≥2K` | Hero / mundo / legibles | Props OK (`<2K`) |
|---|---:|---:|---:|---:|---:|
| **`M1`** | 39 (376 MB) | 236 (3175 MB) | 49 (776 MB) | 174 (2217 MB) | 711 (2309 MB) |
| **`M2`** | 6 (96 MB) | 3 (24 MB) | 4 (64 MB) | 50 (563 MB) | 115 (458 MB) |
| **`M3`** | 2 (2 MB) | 53 (578 MB) | 26 (886 MB) | 118 (1209 MB) | 148 (513 MB) |
| **`M4`** | 0 (0 MB) | 0 (0 MB) | 0 (0 MB) | 363 (1498 MB) | 75 (258 MB) |
| **`M5`** | 6 (96 MB) | 2 (32 MB) | 6 (80 MB) | 52 (588 MB) | 206 (833 MB) |
| **`M6`** | 47 (674 MB) | 202 (2610 MB) | 31 (496 MB) | 64 (906 MB) | 588 (1923 MB) |
| **`INT_FINAL`** | 34 (106 MB) | 288 (3498 MB) | 66 (1032 MB) | 675 (4763 MB) | 1252 (4343 MB) |

## 4. Principales culpables en `INT_FINAL`

### 4.1 Texturas gigantes en objetos pequeños (`< 1.5 m`, `≥ 2048 px`)

| Imagen | Res | VRAM (MB) | Diag obj (m) | Ejemplo de objeto | Material |
|---|---|---:|---:|---|---|
| `0.jpg.007` | 2048×2048 | 16.0 | 0.27 | `PA_Tpl_Libros_BK_book7` | `Mat..004` |
| `1.jpg.001` | 2048×2048 | 16.0 | 0.27 | `PA_Tpl_Libros_BK_books6` | `Mat..003` |
| `2.jpg` | 2048×2048 | 16.0 | 0.27 | `PA_Tpl_Libros_BK_books6` | `Mat..003` |
| `2.jpg.008` | 2048×2048 | 16.0 | 0.21 | `PA_Tpl_Libros_BK_book8` | `Mat..005` |
| `2.jpg.009` | 2048×2048 | 16.0 | 0.27 | `PA_Tpl_Libros_BK_book7` | `Mat..004` |
| `3.jpg.001` | 2048×2048 | 16.0 | 0.21 | `PA_Tpl_Libros_BK_book8` | `Mat..005` |
| `3.jpg.002` | 2048×2048 | 16.0 | 0.27 | `PA_Tpl_Libros_BK_books6` | `Mat..003` |
| `allu-brushed_BaseColor.jpg.001` | 2048×2048 | 16.0 | 0.03 | `Circle.103` | `Alu brushed.002` |
| `allu-brushed_Metallic.jpg.001` | 2048×2048 | 16.0 | 0.03 | `Circle.103` | `Alu brushed.002` |
| `allu-brushed_Normal.jpg.001` | 2048×2048 | 16.0 | 0.03 | `Circle.103` | `Alu brushed.002` |
| `allu-brushed_Roughness.jpg.001` | 2048×2048 | 16.0 | 0.03 | `Circle.103` | `Alu brushed.002` |
| `BaseColor.001` | 2048×2048 | 16.0 | 0.23 | `Wrench.001` | `Wrench.002` |
| `Bitmaptexture.001` | 2048×2048 | 16.0 | 1.45 | `Office Chair.003` | `Office Chair.001` |
| `Bitmaptexture.002` | 2048×2048 | 16.0 | 1.45 | `Office Chair.003` | `Office Chair.001` |
| `Bitmaptexture.003` | 2048×2048 | 16.0 | 1.45 | `Office Chair.003` | `Office Chair.001` |

### 4.2 Top 15 imágenes que más VRAM consumen

| Imagen | Fmt | Res | Disco (MB) | VRAM (MB) | Bucket | Diag obj (m) |
|---|---|---|---:|---:|---|---:|
| `svbc_iuac_ortho_z18_4k.png` | PNG | 4096×4096 | 24.41 | 64.0 | `hero_or_world` | 1910.50 |
| `svbc_iuac_ortho_z19_4k.png` | PNG | 4096×4096 | 22.87 | 64.0 | `hero_or_world` | 1060.19 |
| `floor_tiles_02_nor_4k.png` | EXR | 2048×2048 | 7.97 | 32.0 | `hero_or_world` | 15.95 |
| `Furniture Wood 2_Normal.exr` | EXR | 2048×2048 | 9.37 | 32.0 | `hero_or_world` | 17.43 |
| `vidpfdt_2K_Displacement.exr.001` | EXR | 2048×2048 | 4.13 | 32.0 | `hero_or_world` | -1.00 |
| `WoodFineVeneerOakLarge001_NRM16_4K.tif` | EXR | 2048×2048 | 11.26 | 32.0 | `hero_or_world` | 4.61 |
| `SVBC_ORTHOPHOTO_SAT.png` | PNG | 2304×2304 | 10.40 | 20.2 | `hero_or_world` | 7638.25 |
| `0.jpg.007` | JPEG | 2048×2048 | 0.47 | 16.0 | `small_prop_over_1k` | 0.27 |
| `1.jpg.001` | JPEG | 2048×2048 | 0.75 | 16.0 | `small_prop_over_1k` | 0.27 |
| `2.jpg` | PNG | 2048×2048 | 2.25 | 16.0 | `small_prop_over_1k` | 0.27 |
| `2.jpg.008` | PNG | 2048×2048 | 2.02 | 16.0 | `small_prop_over_1k` | 0.21 |
| `2.jpg.009` | JPEG | 2048×2048 | 0.20 | 16.0 | `small_prop_over_1k` | 0.27 |
| `2207860_Marble_Diffuse` | PNG | 2048×2048 | 4.76 | 16.0 | `medium_prop_over_2k` | 1.97 |
| `3.jpg.001` | JPEG | 2048×2048 | 0.10 | 16.0 | `small_prop_over_1k` | 0.21 |
| `3.jpg.002` | JPEG | 2048×2048 | 0.07 | 16.0 | `small_prop_over_1k` | 0.27 |

### 4.3 Top 10 grupos de mallas duplicadas sin instanciar

| Copias | Polys c/u | Polys desperdiciados | Dim local (m) | Ejemplos |
|---:|---:|---:|---|---|
| 2 | 100.660 | 100.660 | [2.09, 5.22, 1.36] | `body`, `body.001` |
| 4 | 25.536 | 76.608 | [0.04, 0.04, 2.0] | `Plane.228`, `Plane.229` |
| 8 | 10.375 | 72.625 | [0.28, 0.75, 0.75] | `Wheel_back_left`, `Wheel_back_left.001` |
| 2 | 56.218 | 56.218 | [0.7, 0.7, 1.06] | `Mesh.007`, `Mesh.250` |
| 4 | 18.588 | 55.764 | [1.23, 0.02, 0.1] | `IUAC_Subtitulo_Linea1`, `IUAC_Subtitulo_Linea1.001` |
| 7 | 9.280 | 55.680 | [0.19, 0.18, 0.27] | `zylinder.001`, `zylinder.002` |
| 4 | 16.439 | 49.317 | [1.13, 0.02, 0.1] | `IUAC_Subtitulo_Linea2`, `IUAC_Subtitulo_Linea2.001` |
| 2 | 43.820 | 43.820 | [0.41, 0.01, 0.41] | `Nut.039`, `Nut.072` |
| 13 | 3.532 | 42.384 | [0.36, 0.05, 0.46] | `Plane.166`, `Plane.168` |
| 2 | 38.451 | 38.451 | [15.03, 14.43, 4.73] | `M4_SharedAC_citation2`, `Mesh_CITATION_II` |

### 4.4 Peores modificadores `SUBSURF`

| Objeto | Base polys | `render_levels` | Polys extra est. | Colección |
|---|---:|---:|---:|---|
| `Plane.088` | 5.176 | 4 | 1.319.880 | `M6_PB_RAO_Corregido` |
| `Saucer1.001` | 576 | 5 | 589.248 | `Coord_Tpl_Mueble_Aereo_Norte.001` |
| `Saucer2.001` | 576 | 5 | 589.248 | `Coord_Tpl_Mueble_Aereo_Norte.001` |
| `Saucer3.001` | 576 | 5 | 589.248 | `Coord_Tpl_Mueble_Aereo_Norte.001` |
| `Saucer4.001` | 576 | 5 | 589.248 | `Coord_Tpl_Mueble_Aereo_Norte.001` |
| `Saucer5.001` | 576 | 5 | 589.248 | `Coord_Tpl_Mueble_Aereo_Norte.001` |
| `Saucer6.001` | 576 | 5 | 589.248 | `Coord_Tpl_Mueble_Aereo_Norte.001` |
| `Cup1.001` | 556 | 5 | 568.788 | `Coord_Tpl_Mueble_Aereo_Norte.001` |
| `Cup2.001` | 556 | 5 | 568.788 | `Coord_Tpl_Mueble_Aereo_Norte.001` |
| `Cup3.001` | 556 | 5 | 568.788 | `Coord_Tpl_Mueble_Aereo_Norte.001` |

## 5. Inventario de árboles y vegetación actual

| Módulo | Grupo / Prefijo | Objetos | Mallas únicas | ¿Instanciado? | Polys totales | Z min..max (m) | Colecciones |
|---|---|---:|---:|:---:|---:|---|---|
| **`M3`** | `AccesoEste_Hoja` | 36 | 36 | No | 264 | 0.01..2.09 | `M3_Comedor_Integrado` |
| **`M3`** | `M3_Arbusto` | 32 | 0 | No | 0 | -0.18..0.21 | `M3_Estacionamiento_y_Pista_Ovalo` |
| **`M3`** | `M3_Arbol_Pradera` | 30 | 0 | No | 0 | -0.22..0.17 | `M3_Estacionamiento_y_Pista_Ovalo` |
| **`M3`** | `grass_bermuda` | 19 | 19 | No | 917 | -0.01..0.17 | `_Tpl_M3_grass_bermuda` |
| **`M3`** | `semhfc3h_2K` | 17 | 17 | No | 408 | 9.58..10.54 | `_Tpl_palm_tree_a` |
| **`M3`** | `Arbusto_Ornamental` | 12 | 0 | No | 0 | 0.02..0.02 | `M3_Area_Deportiva_Integrada` |
| **`M3`** | `Plane` | 11 | 11 | No | 1.210 | 9.16..9.99 | `_Tpl_palm_tree_a` |
| **`M3`** | `Palma_Real` | 8 | 0 | No | 0 | 0.0..0.08 | `M3_Area_Deportiva_Integrada` |
| **`M3`** | `Arbol_Frondoso` | 7 | 0 | No | 0 | 0.06..0.11 | `M3_Area_Deportiva_Integrada` |
| **`M3`** | `Model-335-lp` | 6 | 6 | No | 4.080 | 9.75..10.13 | `_Tpl_palm_tree_a` |
| **`M3`** | `Alcorque_Palma` | 4 | 4 | No | 512 | 0.0..0.14 | `M3_Area_Deportiva_Integrada` |
| **`M3`** | `M3_Jardinera_Real` | 4 | 0 | No | 0 | -0.14..-0.02 | `M3_Estacionamiento_y_Pista_Ovalo`, `M3_Macro_Terreno_y_Vialidad` |
| **`M3`** | `RecP_Maceta` | 3 | 2 | Sí | 43.484 | -0.2..0.46 | `Comedor_Tpl_Planta_Ficus` |
| **`M3`** | `Palm Tree_M` | 2 | 2 | No | 15.851 | -0.3..14.99 | `_Tpl_M3_palm_medium_b` |
| **`M3`** | `Portal_Porton` | 2 | 2 | No | 168 | 0.09..2.28 | `M3_Area_Deportiva_Integrada` |
| **`M3`** | `M3_Estacionamiento_Jardinera` | 2 | 2 | No | 12 | -0.14..0.95 | `M3_Macro_Terreno_y_Vialidad` |
| **`M3`** | `Comedor_Planta` | 2 | 0 | No | 0 | 0.0..0.0 | `M3_Comedor_Integrado` |
| **`M3`** | `Broadleaf Dense Tree Adult` | 1 | 1 | No | 118.723 | -0.09..5.94 | `_Tpl_shade_tree_a` |
| **`M3`** | `street_lamp` | 1 | 1 | No | 30.610 | 0.0..3.87 | `_Tpl_M3_ph_street_lamp` |
| **`M3`** | `Plane.11184` | 1 | 1 | No | 20.138 | 1.04..1.41 | `Comedor_Tpl_Planta_Ficus` |
| **`M3`** | `Plane.11186` | 1 | 1 | No | 20.138 | 1.07..1.55 | `Comedor_Tpl_Planta_Ficus` |
| **`M3`** | `Plane.11188` | 1 | 1 | No | 20.138 | 1.28..1.69 | `Comedor_Tpl_Planta_Ficus` |
| **`M3`** | `Plane.11190` | 1 | 1 | No | 20.138 | 1.81..1.98 | `Comedor_Tpl_Planta_Ficus` |
| **`M3`** | `Plane.11192` | 1 | 1 | No | 20.138 | 1.28..1.54 | `Comedor_Tpl_Planta_Ficus` |
| **`M3`** | `Plane.11194` | 1 | 1 | No | 20.138 | 1.56..1.73 | `Comedor_Tpl_Planta_Ficus` |
| **`M4`** | `M4_Veg_ph` | 242 | 5 | Sí | 2.473.748 | -0.09..1.67 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`M4`** | `M4_Veg_shade` | 157 | 1 | Sí | 18.639.511 | -0.09..13.66 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`M4`** | `M4_Veg_shrub` | 125 | 2 | Sí | 1.381.810 | -0.09..2.1 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`M4`** | `M4_Veg_palm` | 76 | 0 | No | 0 | -0.09..-0.09 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`M4`** | `M4_Veg_grass` | 57 | 1 | Sí | 130.359 | -0.09..0.71 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`M4`** | `M4_Veg_areca` | 39 | 0 | No | 0 | -0.29..-0.2 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`M4`** | `M4_Veg_livistona` | 26 | 0 | No | 0 | -0.15..-0.11 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`M4`** | `M4_Edif_Tech` | 1 | 1 | No | 108 | -0.09..4.53 | `M4_SVBC_Detalles_Prioritarios` |
| **`M4`** | `Grass` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_01` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_02` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_03` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_04` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_05` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_06` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_07` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_08` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_09` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_10` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_11` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_12` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_13` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_14` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_15` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M4`** | `Grass_16` | 1 | 1 | No | 88 | -0.9..1.21 | `07_Vegetacion_y_Detalles` |
| **`M1`** | `PA3_Coord` | 106 | 66 | Sí | 55.356 | 4.44..8.0 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PA4_Charlie` | 80 | 53 | Sí | 1.373 | 4.44..7.06 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PA5A_Dep1` | 68 | 56 | Sí | 10.974 | 4.62..7.67 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PA2_Jef` | 66 | 56 | Sí | 81.072 | 4.46..6.78 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `Jardinera_Real` | 64 | 10 | Sí | 220 | 0.0..0.24 | `01_Ext_Ala_Derecha_IUAC` |
| **`M1`** | `Eco_PA6` | 60 | 54 | Sí | 14.636 | 4.6..7.08 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PA2_Bano` | 57 | 57 | No | 17.555 | 4.44..7.41 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `Panel_L` | 52 | 30 | Sí | 760 | 6.75..8.0 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PA3_ZonaNW` | 45 | 45 | No | 278 | 4.44..7.32 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PA1_Alfa` | 40 | 20 | Sí | 350 | 4.46..6.96 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PasAB_Tabique` | 38 | 38 | No | 228 | 4.46..6.96 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PA5A_Dep2` | 30 | 26 | Sí | 99.800 | 4.55..7.1 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PA1_PasAB` | 25 | 23 | Sí | 10.960 | 4.46..6.75 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `Puerta_w` | 24 | 3 | Sí | 1.272 | 0.0..2.39 | `M1_PB_Ala_Este_Integrada` |
| **`M1`** | `Entorno_Palma` | 22 | 10 | Sí | 1.818 | -0.14..2.65 | `06_Ext_Vialidad_y_Entorno` |
| **`M1`** | `PasAB_Puerta` | 21 | 15 | Sí | 90 | 4.46..6.53 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `Eco_Pupitre` | 21 | 0 | No | 0 | 4.62..4.62 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `Bravo_Pupitre` | 18 | 0 | No | 0 | 4.46..4.46 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `PA5B_Delta` | 17 | 16 | Sí | 1.187 | 4.62..7.3 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `semhfc3h_2K` | 17 | 16 | Sí | 408 | 9.58..10.54 | `_Tpl_palm_tree_a` |
| **`M1`** | `Alfa_Muro` | 12 | 12 | No | 72 | 4.46..6.96 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `Bravo_Muro` | 12 | 12 | No | 72 | 4.46..6.96 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `Delta_Vestibulo` | 12 | 12 | No | 72 | 4.62..7.04 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `Eco_Meson` | 12 | 12 | No | 72 | 4.62..5.38 | `M1_PA_Planta_Alta_Integrada` |
| **`M1`** | `Eco_Pizarra` | 12 | 12 | No | 72 | 5.58..6.74 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `M4_Veg_ph` | 218 | 5 | Sí | 2.220.640 | -0.09..1.67 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`INT_FINAL`** | `M4_Veg_shade` | 131 | 1 | Sí | 7.776.291 | -0.09..13.66 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`INT_FINAL`** | `M4_Veg_shrub` | 107 | 2 | Sí | 1.190.430 | -0.09..2.1 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`INT_FINAL`** | `PA3_Coord` | 106 | 66 | Sí | 55.356 | 4.55..8.11 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `PA4_Charlie` | 80 | 53 | Sí | 1.373 | 4.55..7.17 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `PA5A_Dep1` | 68 | 56 | Sí | 10.974 | 4.72..7.78 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `PA2_Jef` | 66 | 56 | Sí | 81.072 | 4.57..6.89 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `M4_Veg_palm` | 65 | 0 | No | 0 | -0.09..-0.09 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`INT_FINAL`** | `Jardinera_Real` | 64 | 10 | Sí | 220 | 0.1..0.34 | `01_Ext_Ala_Derecha_IUAC` |
| **`INT_FINAL`** | `Eco_PA6` | 60 | 54 | Sí | 14.636 | 4.7..7.19 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `PA2_Bano` | 57 | 57 | No | 17.555 | 4.55..7.52 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `M4_Veg_grass` | 52 | 1 | Sí | 118.924 | -0.09..0.71 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`INT_FINAL`** | `Panel_L` | 52 | 30 | Sí | 760 | 6.86..8.1 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `PA3_ZonaNW` | 45 | 45 | No | 278 | 4.55..7.43 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `PA1_Alfa` | 40 | 20 | Sí | 350 | 4.57..7.07 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `PasAB_Tabique` | 38 | 38 | No | 228 | 4.57..7.07 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `AccesoEste_Hoja` | 36 | 36 | No | 264 | 0.15..2.23 | `M3_Comedor_Integrado` |
| **`INT_FINAL`** | `semhfc3h_2K` | 34 | 33 | Sí | 816 | 9.58..10.54 | `_Tpl_palm_tree_a`, `_Tpl_palm_tree_a.001` |
| **`INT_FINAL`** | `M3_Arbusto` | 32 | 0 | No | 0 | -0.04..0.35 | `M3_Estacionamiento_y_Pista_Ovalo` |
| **`INT_FINAL`** | `grass_bermuda` | 31 | 31 | No | 1.490 | -0.01..0.35 | `_Tpl_INTB_PH_Grass_Clump`, `_Tpl_M3_grass_bermuda` |
| **`INT_FINAL`** | `PA5A_Dep2` | 30 | 26 | Sí | 99.800 | 4.65..7.2 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `M3_Arbol_Pradera` | 30 | 0 | No | 0 | -0.08..0.31 | `M3_Estacionamiento_y_Pista_Ovalo` |
| **`INT_FINAL`** | `M4_Veg_areca` | 29 | 0 | No | 0 | -0.29..-0.2 | `M4_SVBC_Vegetacion_Entorno_IUAC` |
| **`INT_FINAL`** | `PA1_PasAB` | 25 | 23 | Sí | 10.960 | 4.57..6.85 | `M1_PA_Planta_Alta_Integrada` |
| **`INT_FINAL`** | `INTB_Veg` | 25 | 0 | No | 0 | 0.06..0.16 | `INT_B_Realismo_BK_PBR` |

## 6. Imágenes repetidas entre módulos aislados (`M1..M6`)

- **Total hashes únicos en `M1..M6`:** 2.230
- **Hashes repetidos en ≥ 2 módulos:** 989
- **Peso extra empaquetado por repetición:** 470.5 MB
- **VRAM extra por repetición:** 8037 MB

| Imagen (ejemplo) | Res | Módulos | Copias | Extra VRAM (MB) |
|---|---|---|---:|---:|
| `brushed paint white_Metallic.png` | 2048×2048 | M1, M2, M3, M5, M6 | 5 | 64.0 |
| `brushed paint white_Normal.jpg` | 2048×2048 | M1, M2, M3, M5, M6 | 5 | 64.0 |
| `brushed paint white_Roughness.jpg` | 2048×2048 | M1, M2, M3, M5, M6 | 5 | 64.0 |
| `brushed paint white_SpecularLevel.png` | 2048×2048 | M1, M2, M3, M5, M6 | 5 | 64.0 |
| `kloofendal_48d_partly_cloudy_puresky_2k.exr` | 2048×1024 | M1, M2, M4, M5, M6 | 5 | 64.0 |
| `metal_plate_nor_gl_2k.jpg` | 2048×2048 | M1, M2, M4, M5, M6 | 5 | 64.0 |
| `painted_plaster_wall_nor_gl_2k.jpg` | 2048×2048 | M1, M2, M4, M5, M6 | 5 | 64.0 |
| `bitumen_nor_gl_2k.jpg` | 2048×2048 | M1, M2, M5, M6 | 4 | 48.0 |
| `painted_concrete_nor_gl_2k.jpg` | 2048×2048 | M1, M2, M4, M6 | 4 | 48.0 |
| `Stucco Wall V3_normal.jpg` | 2048×2048 | M1, M2, M5, M6 | 4 | 48.0 |
| `Concete_06_Polished_basecolor.jpg` | 2048×2048 | M1, M3, M6 | 3 | 32.0 |
| `Concete_06_Polished_normal.jpg` | 2048×2048 | M1, M3, M6 | 3 | 32.0 |
| `Concete_06_Polished_roughness.jpg` | 2048×2048 | M1, M3, M6 | 3 | 32.0 |
| `concrete_floor_worn_001_diff_2k.jpg` | 2048×2048 | M1, M3, M6 | 3 | 32.0 |
| `concrete_floor_worn_001_nor_gl_2k.jpg` | 2048×2048 | M1, M3, M6 | 3 | 32.0 |

## 7. Propuesta de Estándar Único IUAC (para el Paso 2)

1. **Script Filtro Automático (`scripts/estandarizar_blend_iuac.py`)** que cada colaborador corre antes de subir su `.blend` a la cola:
   - **Texturas por tamaño real del objeto:** `< 1.5 m` → `512 px`; `1.5–4 m` → `1024 px`; `≥ 4 m` y mapas/pantallas/radares legibles → `2048 px`; ortofotos principales → `4096 px`. Formato `0` WebP (JPEG q=85 para `sRGB` opaco, PNG para `Non-Color`/alfa).
   - **Purga segura:** elimina imágenes/materiales/mallas huérfanas, deduplica imágenes por `SHA-256 + colorspace` y corrige `colorspace` (`sRGB` ↔ `Non-Color`).
   - **Tope `SUBSURF`:** `render_levels ≤ 1` por defecto (≤ 2 solo en piezas hero explícitas).
   - **Instanciación automática:** detecta mallas idénticas repetidas y las enlaza a un único datablock compartido.
2. **Librería Estándar IUAC (`libreria_estandar_iuac.blend` en Drive):**
   - **4–5 especies tropicales fotorrealistas instanciadas** (palmeras, ficus/samán/neem, arbustos, grama 3D) con shader translúcido y variación automática vía `Object Info → Random`.
   - **Materiales base compartidos** (asfalto SVBC, concreto envejecido, aceras, estuco azul/blanco, vidrio `IOR 1.52`) y **preset único de sol hora dorada + `Mist` + `AgX`** (en copia de render Blender 4.5 LTS).
3. **Integración con la cola de GPU:** al bajar el peso y la VRAM antes de alquilar, las pruebas de cada worker en `M1..M6` corren mucho más rápido y con amplio margen en **RTX 4090 (24 GB VRAM / ≥ 64 GB RAM)**.
