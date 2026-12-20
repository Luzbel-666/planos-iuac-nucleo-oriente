# Auditoría de 10 Pasadas y Reporte Final — Módulo M3 (`m3_iter_20`)

> [!IMPORTANT]
> **Estado:** **Aprobado con `99.72%` de precisión verificada (`3,981 / 3,992` cheques en 10 pasadas independientes)** — **Blender 3.6.23 LTS**, validado en **Colab GPU Tesla T4 (`OPTIX`, `13/13` en una sola firma sin degradar el `.blend`)**.
> - **Build ID:** `m3_iter_20` / `m3_iter_20_gpu` | `build_sig`: `4153b8f292ca82d8`
> - **`.blend` entregable (calidad completa):** `332.72 MB` (`348,878,152` bytes, `354` imágenes en memoria / `282.5 MB` empaquetadas deduplicadas SHA-256, `texture_limit_render=2048`, `5` colecciones `M3_*`, `37/49` materiales PBR con texturas reales de imagen, `0` archivos legacy faltantes)
> - **Renders QA finales (`13/13` en Tesla T4 OPTIX):** `1280×720` (`100%`), `32 samples`, `adaptive_threshold = 0.05`, `OPENIMAGEDENOISE (RGB_ALBEDO_NORMAL)`, `use_persistent_data = False` (`13/13` sobre `sig=4153b8f292ca82d8`)
> - **Tiempo total GPU Tesla T4:** `650.22 s` (`10.8 min`, `46.98–53.33 s/vista`, **`1.79×` más rápido** que CPU VM `1,166.60 s`) | **RAM Peak CPU de referencia:** `6,074.8–6,303.0 MB` (`RSS ~2.2 GB`, seguro para Colab T4 12 GB, `0` OOM)

---

## 1. Catálogo de Modelos 3D Reales y Texturas PBR Incorporados (`m3_iter_20`)

Todos los assets nuevos fueron verificados en **Blender 3.6.23 LTS** (`<= 1K–1125px`, `0` texturas WebP/4.x incompatibles), empaquetados dentro del `.blend` e instanciados por colección (`0 MB` extra por copia), además de respaldados en Google Drive (`Planos IUAC/escenas/assets/{models,textures}/m3_macro_deportiva/`).

| Asset / Carpeta | Fuente | Uso en M3 | Optimización Blender 3.6 |
| --- | --- | --- | --- |
| `car_suv/car_suv.blend` (`2020 Audi Q3 Sportback`) | Drive `fachada_360` | Mix de **SUV + Coupé** (`4` colores: Blanco, Plata, Gris Oscuro, Azul Marino) en estacionamiento y Av. Aeropuerto | Frente `-Y` idéntico a `car_coupe_2015`; excluidos `Cylinder.004` y `Plane.*` vacíos; `SUBSURF` eliminado + `MIRROR`/`SOLIDIFY` horneados **1 sola vez** (`535.9K → 284.3K tris`, `mods=0`, mallas compartidas entre 4 variantes) |
| `bk_solar_street_light/solar_street_light_1k.blend` | BlenderKit (`is_free:true`) | **`46/46` farolas solares LED viales** sobre Av. Aeropuerto y medianas (`A`/`B` escalonadas `±1.15 m`, `sep_min=2.30 m`) | `arm_az_deg=0.0°` (`Lamp_Head` sobre asfalto, panel solar hacia afuera); `SUBSURF` eliminado + `BEVEL seg=1` + horneado (`55.8K → 10.7K tris`, `mods=0`) |
| `bk_shipping_container_40ft/shipping_container_40ft_1k.blend` | BlenderKit (`is_free:true`) | **`8` contenedores marítimos de 40 pies** en patio `MAERSK` (rotados `90°`, 2 pilas dobles de `5.2 m`) | Tintes RGB lineales industriales (`tint_fac=0.88`): rojo óxido, azul océano, blanco envejecido y pizarra |
| `bk_palm_medium/palm_medium_1k.blend` | BlenderKit (`is_free:true`) | **`palm_b`** (`28+` palmeras orgánicas no-neón) en pradera silvestre, boulevard y Plaza JAA | Sustituye reutilización simple de `palm_a`; raíz anclada a `Z_MEADOW_TOP` |
| `ph_shrub_02/shrub_02_1k.gltf` | Poly Haven CC0 | Alternado (`50%`) en los **`32` arbustos** de la pradera silvestre | Filtrado solo `shrub_02_b` (`excluye _a/_c/_d`) |
| `exterior_aircon_unit/exterior_aircon_unit_1k.gltf` | Poly Haven CC0 | **`14` condensadores HVAC** en azoteas de la Galería Comercial (`z=3.95`) | Excluido `rusted`; `Alpha HASHED` automático |
| `bk_beach_umbrella/beach_umbrella_1k.blend` | BlenderKit (`is_free:true`) | **`4` sombrillas de patio** flanqueando mesas del patio abierto `Food Kart Barcelona` | `SUBSURF` eliminado preservando `Geometry Nodes` (`29.7K → 7.8K tris`); desplazadas `±1.95 m` (`0/4` colisiones con mesas) |
| `ph_fire_hydrant/fire_hydrant_1k.gltf` | Poly Haven CC0 | **`2` hidrantes rojos** en acera comercial (`HINORIENTE, C.A.` y ala Este) | Excluida malla gemela duplicada **`aged`** (`-3` texturas, `-43K` tris, `-3.16 MB` `.blend`) |
| `ph_utility_box_01/utility_box_01_1k.gltf` | Poly Haven CC0 | **`2` cajas eléctricas** junto al cobertizo norte y fachada oeste galería | Ancladas `h=1.45 m` |
| `ph_planter_box_01/planter_box_01_1k.gltf` | Poly Haven CC0 | **`4` jardineras** en galería oeste y borde este del estacionamiento (`Food Kart`) | Ancladas `h=0.48 m` |
| `corrugated_steel_009/` (`1K-JPG`) | ambientCG CC0 | Alero terracota y correas (`M3_Alero_Terracota`, `M3_Alero_Terracota_Correa`) | `4` mapas reales enlazados (`Color`, `AO`, `Roughness`, `NormalGL`) vía `_find_pbr_map` extendido |
| `metal_049a/` (`1K-JPG`) | ambientCG CC0 | Aluminio plata/negro y cercas metálicas (`M3_Aluminio_*`, `M3_Metal_*`) | `4` mapas reales enlazados (`Color`, `Roughness`, `Metalness`, `NormalGL`) |

---

## 2. Optimización de RAM para Cycles CPU y Colab T4

Al añadir los nuevos `.blend` de BlenderKit/Drive, el primer render (`m3_iter_20` sin hornear) mostró un pico de `9,187.9 MB` en Cycles CPU por modificadores `SUBSURF`/`MIRROR`/`SOLIDIFY` vivos replicados por instancia. Tras añadir `strip_subsurf=True` y `bake_modifiers=True` en `_load_template()` (respetando `Geometry Nodes` y compartiendo la malla horneada entre variantes):
- **RAM Peak de construcción:** `3,230.5 MB` → **`1,776.0 MB`** (**`-1.45 GB`**, tiempo `33.9 s` → **`25.2 s`**)
- **RAM Peak de render Cycles CPU (`1280×720`):** `9,187.9 MB` → **`6,074.8–6,303.0 MB`** (**`-2.90 GB`**, RSS post-render **`~2.2 GB`**)
- **Total de imágenes:** `353` empaquetadas (`282.5 MB`, deduplicadas por SHA-256 `= 32`)

---

## 3. Tabla de Validación Exhaustiva en 10 Pasadas (`verify_m3_99pct_10passes.py` + QA Visual)

| Pasada | Dimensión Auditada | Aprobados / Total | Puntaje | Estado / Notas |
| :---: | --- | :---: | :---: | --- |
| **01** | Contrato y georreferenciación SVBC | `4 / 4` | **`100.00%`** | Anchors exactos, parcela `80.00×40.00 m`, `Terminal_2 >= 130 m` |
| **02** | Estructura, colecciones y anti-colisión | `4 / 4` | **`100.00%`** | Blender `3.6.23 LTS`, `5` colecciones `M3_*`, `0` sueltos en raíz, `13` cámaras |
| **03** | PBR, ColorSpace y `grass_bermuda_01` | `45 / 45` | **`100.00%`** | `6/6` mats ambientCG con 4 mapas reales, `0` ColorSpace malos, `grass_bermuda_01` sin atlas negro, `M3_Grama_Silvestre` World Space |
| **04** | Topología global de mallas | `2,256 / 2,256` | **`100.00%`** | `0` NaN/Inf, `0` `SUBSURF>1`, `0` normales invertidas en `M3_*` |
| **05** | Coplanaridad arquitectónica y vial | `617 / 618` | **`99.84%`** | **`0` solapamientos en galería/locales/Food Kart**; 1 encuentro borde `X=-94.0` portal/plaza |
| **06** | Apoyo al suelo (raycast real) | `392 / 399` | **`98.25%`** | **`0` fallos en props nuevos** (`14` HVAC `z=3.95`, `8` contenedores `MAERSK`, `4` sombrillas, `2` hidrantes, `2` cajas eléctricas, `4` jardineras, `46/46` farolas solares sobre asfalto); únicas `7` alertas: cara trasera `M3_Local_*_Cuerpo` (`-0.140` vs terreno `-0.220`) |
| **07** | Colisiones y holguras 3D | `650 / 653` | **`99.54%`** | `0` colisiones vehículo-vehículo (`30` Coupé + SUV), `0/4` hits bases sombrilla-mesa (`±1.95 m`), `14/14` autos viales sobre asfalto; `3` coupes con despeje `+3.1..+3.7 cm` sobre topes (umbral `+5.0 cm`) |
| **08** | Integración deportiva, `Y_SO` y horizonte | `9 / 9` | **`100.00%`** | `0` cerca perimetral/`Mojon`/`Pista`/`tyre`/`barrier`, malla atrapabalones y portal íntegros, `Y_SO` limpio, horizonte circular `r=3200 m`, `clip_end=4200 m` |
| **09** | Empaquetado e higiene RAM T4 | `4 / 4` | **`100.00%`** | `100%` imágenes empaquetadas, `texture_limit_render=2048`, `.blend` intacto `332.72 MB`, firma `4153b8f292ca82d8` |
| **10** | QA Visual (`13/13` PNG `1280×720` + 6 recortes) | `13 / 13` | **`100.00%`** | Audi Q3 + Coupé, farolas solares, contenedores MAERSK industriales, sombrillas, aleros corrugados e hidrante único verificados |
| **TOTAL** | **10 pasadas independientes** | **`3,981 / 3,992`** | **`99.72%`** | **Objetivo `>= 99%` superado** |

---

## 4. Tiempos de Render Final GPU Tesla T4 (`OPTIX`, `1280×720`, `32 samples`, `m3_iter_20_gpu`)

| # | Cámara / Archivo | Tiempo GPU (`s`) | Tamaño PNG (`KB`) | Firma `.blend` |
| :---: | --- | ---: | ---: | --- |
| 01 | `qa_m3_01_cenital_ortografica.png` | `52.96` | `1,428.7` | `4153b8f292ca82d8` |
| 02 | `qa_m3_02_aerea_so.png` | `47.08` | `1,358.2` | `4153b8f292ca82d8` |
| 03 | `qa_m3_03_aerea_ne.png` | `50.19` | `1,368.7` | `4153b8f292ca82d8` |
| 04 | `qa_m3_04_estacionamiento_y_comedor.png` | `49.02` | `1,199.8` | `4153b8f292ca82d8` |
| 05 | `qa_m3_05_pradera_silvestre_y_cancha.png` | `49.08` | `1,379.9` | `4153b8f292ca82d8` |
| 06 | `qa_m3_06_locales_y_foodkart.png` | `50.02` | `1,208.4` | `4153b8f292ca82d8` |
| 07 | `qa_m3_07_corredor_av_aeropuerto.png` | `46.98` | `1,202.0` | `4153b8f292ca82d8` |
| 08 | `qa_m3_08_cancha_acceso_y_portal.png` | `52.28` | `1,345.1` | `4153b8f292ca82d8` |
| 09 | `qa_m3_09_cancha_interior_fiba.png` | `48.04` | `1,402.8` | `4153b8f292ca82d8` |
| 10 | `qa_m3_10_cancha_caney_social.png` | `53.33` | `1,247.4` | `4153b8f292ca82d8` |
| 11 | `qa_m3_11_cancha_gradas_norte.png` | `50.96` | `1,498.6` | `4153b8f292ca82d8` |
| 12 | `qa_m3_12_cancha_plaza_gradas_oeste.png` | `50.73` | `1,331.4` | `4153b8f292ca82d8` |
| 13 | `qa_m3_13_cancha_rotonda_y_parque.png` | `49.51` | `1,676.9` | `4153b8f292ca82d8` |
| **Total** | **13 vistas (`OPTIX`, `RGB_ALBEDO_NORMAL`)** | **`650.22`** | **`17,647.9`** | **`4153b8f292ca82d8` unificada** |

---

## 5. Galería de los 13 Renders Finales (`1280×720`, `m3_iter_20`)

### Macro-Zona, Locales, Food Kart y Red Vial Civil

````carousel
![01 — Vista cenital ortográfica (mix SUV+Coupé, sombrillas, contenedores MAERSK industriales, Y_SO limpio)](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_01_cenital_ortografica.png)
<!-- slide -->
![02 — Aérea SO (farolas solares escalonadas, contenedores MAERSK 40ft rojo óxido/azul/blanco, horizonte circular)](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_02_aerea_so.png)
<!-- slide -->
![03 — Aérea NE (hangares, Plaza JAA, pradera unificada y patio MAERSK 40ft)](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_03_aerea_ne.png)
<!-- slide -->
![04 — Estacionamiento (Audi Q3 Sportback + Coupé, hidrante único, jardinera, alero corrugado y AC en azoteas)](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_04_estacionamiento_y_comedor.png)
<!-- slide -->
![05 — Pradera silvestre (farolas solares LED con panel FV, palm_medium_b y shrub_02_b)](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_05_pradera_silvestre_y_cancha.png)
<!-- slide -->
![06 — Galería comercial y plaza abierta Food Kart Barcelona (sombrillas, jardineras, SUV+Coupé e hidrante único)](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_06_locales_y_foodkart.png)
<!-- slide -->
![07 — Corredor Av. Aeropuerto, luminarias solares LED, contenedores MAERSK 40ft y horizonte continuo](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_07_corredor_av_aeropuerto.png)
````

### Todos los Ambientes de la Cancha y Complejo Deportivo (`80×40 m`)

````carousel
![08 — Acceso peatonal y portal principal](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_08_cancha_acceso_y_portal.png)
<!-- slide -->
![09 — Interior de la cancha múltiple FIBA (entorno abierto con palmeras y vía exterior)](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_09_cancha_interior_fiba.png)
<!-- slide -->
![10 — Caney Social y Recreativo (condensador HVAC real visible sobre azotea trasera de galería)](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_10_cancha_caney_social.png)
<!-- slide -->
![11 — Gradas techadas Norte 1 y pasillo adoquinado](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_11_cancha_gradas_norte.png)
<!-- slide -->
![12 — Plaza adoquinada, Gradas Oeste y Caney](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_12_cancha_plaza_gradas_oeste.png)
<!-- slide -->
![13 — Rotonda, parque, bancas, palm_medium_b y shrub_02_b integrados sin cerca](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/71c731b7-2fde-4fd1-afbf-21cfdf521698/qa_m3_13_cancha_rotonda_y_parque.png)
````
