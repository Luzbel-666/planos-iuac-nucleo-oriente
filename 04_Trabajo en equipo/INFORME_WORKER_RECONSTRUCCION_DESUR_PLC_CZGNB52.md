# Ultra-Informe Técnico y Especificación de Ejecución para Worker — Reconstrucción Fiel 1:1 de `DESUR-PLC / CZGNB-52` (Ex-`Orfa_SO`)

**Proyecto:** Planos IUAC — Núcleo Oriente (Aeropuerto Internacional G/D José Antonio Anzoátegui, SVBC · Barcelona, Anzoátegui, Venezuela)  
**Fecha / Versión:** `2026-12-29` · **Edición v1.0 (Auditoría Forense Completa + Especificación Nivel Producción)**  
**Contrato SSOT asociado:** [`04_Trabajo en equipo/spec_desur_plc_czgnb52.json`](spec_desur_plc_czgnb52.json)  
**Escena maestra de partida (INMUTABLE):** `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend` *(fallback si no está disponible: `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend`)*  
**Copia versionada de salida (OBLIGATORIA):** `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend`  
**Paquete render T4 de salida:** `escenas/trabajo/00_realismo/render_pkg_t4_l10/`  
**Script idempotente a crear:** `scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py`

> **Resumen en una frase:**  
> La construcción actualmente modelada en `ENU (221.0, 47.5)` como **`M3_Ctx_Galpon_Orfa_SO`** (un galpón industrial blanco monolítico de `58.0 × 19.5 m`, `1,131 m²`, `25.0°`) **NO es Distribuidora Orfa** — esa distribuidora de bebidas queda **115 m al ONO cruzando la Av. Aeropuerto**. Con cuádruple evidencia convergente (Google Maps, actas oficiales GNB/SENADES, satélite histórico 2014–2026 y **fotos propias de alta resolución en `Banco de Fotos/Zona Cancha/IMG_5869..5873.png`**), se confirma que ese lote trapezoidal amurallado es la sede real del **Destacamento de Seguridad Urbana Puerto La Cruz (`DESUR-PLC`, adscrito al `CZGNB-52`, Guardia Nacional Bolivariana)**, compuesto por **2 edificaciones de 1 planta (`461.5 m²` reales, `30.1°–32.3°`), anexos con techo terracota, garita `Prevención`, muro perimetral blanco `CZGNB-52` de `2.85 m`, 2 patios de distinto pavimento (asfalto oscuro NE + concreto claro SW), flota táctica de orden público, 3 astas de bandera, churuata, palmeras Bismarckia y barrera arbórea SE/SO**.

---

## Instrucción Directa de Ejecución para el Worker

Ejecuta las fases en orden estricto **sin improvisar medidas ni re-auditar la identidad ya verificada**:

1. **Lectura previa:** Lee `04_Trabajo en equipo/spec_desur_plc_czgnb52.json`, `04_Trabajo en equipo/sectores_escena.json` y `scripts/realismo/corregir_zona_orfa_y_suelo_anexo_06.py` (solo para entender qué creó el bloque `Orfa_SO` legacy; **no** modifiques ese script histórico salvo nota explícita).
2. **Fase 1 (Texturas PIL):** Genera de forma determinista las 2 texturas de identidad visual en `escenas/assets/textures/desur_plc/` (`mural_muro_nw_desur_plc_czgnb52.png` y `muro_patio_desur_plc_cz52.png`), calibradas contra `Banco de Fotos/Zona Cancha/IMG_5873.png` y `IMG_5870.png`.
3. **Fase 2 (Script Blender `3.6.23 LTS`):** Escribe y ejecuta `scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py` sobre una copia hacia `10_MAESTRO_REALISMO_L10_DESUR_PLC.blend` vía `scripts/iuac_core/mesh_ops.py::safe_save_blend()`. Limpia/oculta el galpón `Orfa_SO` y sus props flotantes, reubica los props `INTB_*` que bloqueaban el portón/rampa, y construye los **8 sub-módulos 3D (`A..H`)** dentro de `Realismo_DESUR_PLC_CZGNB52` respetando las cotas `Z` anti-Z-fighting y preservando los empates viales `B1_Orfa_SO_Rampa_Acceso` y `B1_Orfa_SO_Rampa_Norte`.
4. **Fase 3 (Gobernanza):** Declara `Realismo_DESUR_PLC_CZGNB52` en `SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves` (y `_Tpl_DESUR_PLC_Inst` en `SEC_09_Plantillas_Tecnicas_Ocultas` si se crea) dentro de `04_Trabajo en equipo/sectores_escena.json`, y actualiza `04_Trabajo en equipo/estado_modulos.json` al cerrar.
5. **Fase 4 (Empaquetado + Gates 1, 2, 3):** Ejecuta `exportar_paquete_render_t4.py`, `py_compile -W error::SyntaxWarning`, `pytest -v`, `validar_gate_vialidad_svbc.py` (**`8/8 PASS` obligatorio**) y `auditar_memoria_t4.py --enforce-gate3 --expect-unpacked`.
6. **Fase 5 (Gates 4 y 5 en Colab Tesla T4):** Renderiza las **6 cámaras QA dedicadas (`QA_DESUR_01..06`, incluyendo `C2_v7_2` en `2560×1440`)** en **Blender `4.5.9 LTS` + `AgX - Medium High Contrast` + `OPTIX`/`CUDA` + `OPENIMAGEDENOISE` GPU + `128 spp` + `tex_limit=OFF`**, verifica con `verify_rendered_png()`, y aprueba el checklist visual A/B/C **`15/15`**.

---

## 0. Reglas Inviolables, Gobernanza CI y Presupuesto RAM/VRAM

### 0.1 Reglas Obligatorias (No Negociables)

1. **Regla de Dos Versiones de Blender:**
   - **Modelado, edición, ensamblaje y guardado `.blend`:** exclusivamente **Blender `3.6.23 LTS`**, guardando de forma atómica con `scripts/iuac_core/mesh_ops.py::safe_save_blend()` (`compress=True`).
   - **Renders QA y validación final:** exclusivamente **Blender `4.5.9 LTS`** + `view_transform = "AgX"` + `look = "AgX - Medium High Contrast"` + `gamma = 1.0` + Cycles GPU (`OPTIX` → fallback `CUDA` → `CUDA tile=256`) + **`denoiser = "OPENIMAGEDENOISE"`** (`RGB_ALBEDO_NORMAL`, `ACCURATE`, `denoising_use_gpu=True`) + **`128 spp`** + **`tex_limit = "OFF"`**. Abortar si cae a `Filmic` o `CPU`.
2. **Prohibido `denoiser = "OPTIX"` (CI-enforced):** provoca frames negros en Colab T4 y rompe `tests/test_iuac_core.py::test_no_active_optix_denoiser_assignments_in_repo`.
3. **Maestros inmutables (PROHIBIDO sobrescribir in-place):** `09_MAESTRO_REALISMO.blend`, `10_MAESTRO_REALISMO_L4.blend`, `10_MAESTRO_REALISMO_L8_OPT.blend`, `10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend`, `11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend`.
4. **Prohibido usar prefijo `M3_Vehiculo_Via_*`:** el **Gate 6** de `scripts/realismo/validar_gate_vialidad_svbc.py` exige **exactamente `14/14`** vehículos `V01..V14`. Todos los vehículos nuevos del recinto deben nombrarse **`DESUR_Veh_*`**.
5. **Prohibido renombrar objetos colindantes protegidos:** no tocar `B1_Orfa_SO_Rampa_Acceso`, `B1_Orfa_SO_Rampa_Norte`, `M3_Av_Aeropuerto_Calzada_Norte`, `M3_Av_Aeropuerto_Calzada_Sur`, `M3_Vehiculo_Via_01_SUV_Plata`, `M4_Terreno_Ortofoto_IUAC_z18`, `M4_Terreno_Ortofoto_IUAC_z19`, `SVBC_Pistas_15_33_y_02_20`, ni `INT_FINAL_Edificio_IUAC_Root`.
6. **Prohibido `GeometryNodeRealizeInstances`** y prohibido modificar los **`9` `LOCKED_MATERIALS`** del interior/fachada IUAC.
7. **Higiene CI del repositorio:** cero correos personales y cero rutas absolutas de usuario en archivos `.py`, `.md` o `.json` versionados (`tests/test_iuac_core.py::test_no_personal_email_or_user_paths_in_active_files`). Usar `scripts/iuac_core/paths.py` y rutas relativas al proyecto.
8. **Normales `+Z` y sin `SUBSURF >= 2`:** toda malla plana/horizontal (patios, losas, rayados, brocales, cubiertas) debe pasar por `scripts/iuac_core/mesh_ops.py::enforce_up_z_normals()`. Ningún objeto nuevo llevará `SUBSURF` nivel `>= 2`.
9. **Geodesia SSOT:** si se requiere proyectar cualquier lat/lon adicional, usar exclusivamente `scripts/iuac_core/geo.py` (`ORIGIN_LAT=10.107926`, `ORIGIN_LON=-64.685611`, `elev=5.0 m`).

### 0.2 Presupuesto Estricto RAM / VRAM (Delta Neto en Tesla T4 `12.67 GiB`)

| Partida | Conteo / Tamaño | Delta Host RAM | Delta VRAM | Regla |
| :--- | :--- | ---: | ---: | :--- |
| Remoción de `M3_Ctx_Galpon_Orfa_SO*` (9) + `Realismo_Compuesto_Orfa_SO` (3) + `INTB_Roof*` (4) | `-16` objetos | `-0.2 MB` | `-0.2 MB` | Libera meshes legacy. |
| Nueva arquitectura `Realismo_DESUR_PLC_CZGNB52` (muro, garita, portones, Bloque E, Bloque SW, anexos, patios, brocales, astas, churuata) | `~18k–24k tris` | `+3.0 a +5.0 MB` | `+1.5 a +3.0 MB` | Procedural + mats existentes. |
| 2 texturas PIL dedicadas (`mural_muro_nw...` `2048×512` + `muro_patio...` `1024×512`) | `~1.5 MB` PNG en disco | `+6.0 MB` | `+6.0 MB` | Empaquetadas `sRGB`, `CLIP`. |
| Flota patio NE (`8–10` autos) + camión patio SW (`_Tpl_INTB_BK_Box_Truck` tintado blanco) | Instancing real | `+0.5 MB` | **`+0.0 MB`** | 0 mallas/texturas nuevas. |
| Flota táctica ligera (`1× Ballena`, `2× VN-4`, `1× Hilux`) | `~2k tris` totales, `0` tex | `+0.5 MB` | `+0.3 MB` | Materiales PBR sólidos. |
| Palmas `Bismarckia` (`4`) + cinturón arbóreo SE/SO (`~28–40` árboles/arbustos) | Instancing sobre `_Tpl_*` | `+1.0 a +2.0 MB` | **`+0.0 MB`** | Reutilizar `_Tpl_*` existentes. |
| **DELTA NETO TOTAL PROYECTADO** | **`< 26k tris` nuevos** | **`+10 a +14 MB`** | **`+7 a +10 MB`** | **Muy por debajo del margen T4 (`VmHWM < 9,500 MB`).** |

---

## 1. Dossier Forense de Identidad Real y Causa Raíz del Error

### 1.1 Cuádruple Evidencia Independiente Convergente

| Fuente | Evidencia exacta verificada |
| :--- | :--- |
| **1. Google Maps (POI directo)** | Pin **`DESUR PTO. LA CRUZ`** (`Government office`) directamente sobre las estructuras oeste/centrales en **`10.1083755, -64.6837579`**, dirección `4858+C4X, Av. Monseñor Jose Humberto Pararoni, Barcelona 6001, Anzoátegui` (Plus Code `4858+9HJ` en el centro del lote). Sin Street View ni Photo Spheres en Av. Aeropuerto frente al lote; Mapillary `0` capturas; Wikimapia sin polígono etiquetado. |
| **2. Documentos oficiales GNB / SENADES / Prensa** | Actas de Supervisión **SENADES N° 61** (15 ago. 2025), **Formato de Revista `DESUR-PLC`** (30 nov. 2022), **Acta de Retención Preventiva** (24 mar. 2023) y **Parte Numérico** (30 dic. 2022): sitúan textualmente la sede del **`Destacamento de Seguridad Urbana Puerto La Cruz (DESUR-PLC)` / `Primera Compañía (Puesto Comando)`** en *"Av. principal vía el Aeropuerto Internacional G/D José Antonio Anzoátegui, sector El Aeropuerto, ciudad de Barcelona, Municipio Simón Bolívar"*. **Cuadro de Orden Público (`DESUR-PLC`)** inventaría **`02` blindados Norinco VN-4 operativos**, `87` trajes antitrauma, `77` escudos, `78` máscaras, `53` cascos Kevlar y `1,662` cartuchos `38 mm NF01-E`. **Diario El Vistazo** (9 oct. 2016) confirma sede DESUR en Barcelona al menos desde 2016. |
| **3. Evidencia fotográfica real en el propio repo** | En **`Banco de Fotos/Zona Cancha/IMG_5873.png`** (`4032×3024`, crop normalizado `[0.39, 0.625, 0.525, 0.685]`) y **`IMG_5872.png`** (`[0.38, 0.615, 0.52, 0.675]`) mirando al SSO desde el kartódromo delante del hotel inconcluso (`way 1512725233`), se lee literalmente en el muro perimetral blanco: letras vinotinto serif gigantes **`CZGNB-52`**, **dos escudos heráldicos**, un **mural pictórico colorido** a la derecha y, por paralaje en **`IMG_5870.png`** (`[0.76, 0.635, 0.90, 0.705]`), el texto negro **`...ACAMENTO DE ...`** a la izquierda, con fascia/cubierta rojiza detrás. |
| **4. Satélite multi-plataforma y multi-época (2014–2026)** | **`auditoria_mapa_satelital/assets/ortho_z19.webp`** (`crop [0.63, 0.34, 0.83, 0.50]`), Bing Maps y Esri Wayback (`2014-02-20` a `2026-12-17`) muestran consistentemente el lote trapezoidal amurallado con **2 edificios articulados**, **anexo NW de techo rojo-naranja/terracota**, **patio NE de asfalto oscuro** (`~8–10` autos/pickups) y **patio SW de concreto claro** (`4–5` vehículos grandes blancos). |

### 1.2 Desambiguación Geográfica (No Confundir con Otras Sedes)

| Unidad / Negocio | Ubicación real | Por qué NO es este recinto |
| :--- | :--- | :--- |
| **`Distribuidora Orfa`** *(bebidas, tel. `0281-2766592`)* | `10.1086008, -64.6846387` (**115 m al ONO cruzando Av. Aeropuerto**) | Origen del error histórico de nomenclatura `Orfa_SO` en `calibracion_satelital_int_b.json` y `corregir_zona_orfa_y_suelo_anexo_06.py`. |
| **`CZGNB-52` HQ *(ex-CORE 7)*** | Calle/Av. El Taladro, sector El Pensil, al lado de la Refinería de Puerto La Cruz | Otra base militar (`Patio de Honor Batalla de Urica`). |
| **`D-521` (6ta Compañía)** | 2da planta del terminal del Aeropuerto SVBC | Opera dentro del complejo aeroportuario. |
| **`CONAS - GAES 52`** | Nueva Barcelona / Av. Fabricio Ojeda (`10.1514094, -64.7040361`, ~5.2 km NNO) | Ya modelado aparte en `Realismo_CONAS_GAES52_Sede` (`SEC_07`). |
| **`DESUR-PLC` (`CZGNB-52`)** | **`10.10845, -64.68360` (`ENU [221, 58]`)** | **SÍ es este recinto.** |

### 1.3 Cronología Satelital Verificada (Esri Wayback `2014–2026`)

- **`2014-02-20` – `2016-12-20`:** Recinto trapezoidal amurallado ya construido (galpones al NO cruzando la avenida aún eran bosque). Bloque E con techo oscuro, estructuras blancas al O y caseta blanca en esquina NE.
- **`2018-12-14` – `2020-12-16`:** Construidos los galpones blancos al NO; desaparece caseta de esquina NE para conformar el patio de estacionamiento asfaltado NE (con vehículos blancos alineados en 2020).
- **`2022-11-30` – `2024-12-12`:** Recrecimiento del muro perimetral **`+3 hiladas de bloque`**, nuevo **Depósito de Orden Público**, nuevo **Calabozo**, remodelación de **Sala de Evidencias** y **Parque de Armas**. Patio SW despejado en concreto claro; arbolado interior y trasero consolidado.
- **`2025-12-18` – `2026-06-30`:** Acentos rojo/blanco en acceso NW; techo oscuro en bloque E con equipos blancos y anexo terracota en bloque SW.
- **`2026-09-24` – `2026-12-17`:** Aparece una **cubierta/extensión larga rojo-naranja** en el borde norte del edificio este, coherente con la fascia/alero rojizo en fotos recientes de la unidad.

### 1.4 Tabla Forense de las 9 Brechas Críticas (Modelo Actual vs. Realidad)

| # | Dimensión | Modelo actual (`Orfa_SO`) | Realidad verificada (`DESUR-PLC / CZGNB-52`) | Sev. |
| :---: | :--- | :--- | :--- | :---: |
| **1** | Identidad / Nombre | `M3_Ctx_Galpon_Orfa_SO` / `Realismo_Compuesto_Orfa_SO` | **`DESUR Puerto La Cruz (CZGNB-52, GNB)`** | **CRÍTICA** |
| **2** | Tipología | 1 galpón industrial blanco con 3 portones enrollables y ventanal negro | Acuartelamiento táctico de 1 planta: **2 bloques escalonados + anexos + garita `Prevención` + porche** | **CRÍTICA** |
| **3** | Área edificada | `1,131.0 m²` (`58.0 × 19.5 m`) | **`461.5 m²` en 2 bloques (`~510 m²` con anexos)** → el 3D actual tiene **`2.2×` más área** | **CRÍTICA** |
| **4** | Orientación (Azimut) | `25.0°` | **`32.3°`** (principal) / **`30.1°`** (SW) → desfase angular de **`7.3°`** | **ALTA** |
| **5** | Posición | Centrado en `(221.0, 47.5)`, invadiendo patio SW y callejón SE | Bloque E en **`(225.74, 58.50)`**, Bloque SW en **`(210.29, 52.85)`**, patio SW **totalmente abierto** | **CRÍTICA** |
| **6** | Cubiertas y color | Techo plano industrial claro homogéneo | **Techo carbón/negro** + **alero rojo-vinotinto** + extensión norte terracota + techo gris plano SW + **anexo techo rojo-naranja** | **CRÍTICA** |
| **7** | Muro y portón | Muro concreto crudo bajo (`2.02 m`), abertura vacía sin portón ni garita | Muro **blanco `~2.85 m`** con **`CZGNB-52` vinotinto**, escudos, mural, **portón gris antracita** y **garita `Prevención` blanco/rojo** | **CRÍTICA** |
| **8** | Patios / pavimentos | 1 asfalto uniforme + 11 rayas vacías | **2 pavimentos sin solape**: asfalto oscuro + **brocal amarillo** NE (`790 m²`) y **concreto claro** SW (`~720 m²`) | **ALTA** |
| **9** | Flota y paisajismo | `0` vehículos, `0` astas, `0` churuata, `0` árboles SE | `8–10` autos NE + `4–5` tácticos blancos SW + **3 astas VE** + **churuata** + **4 palmas Bismarckia** + **cinturón arbóreo SE/SO** | **ALTA** |

---

## 2. Inventario Empírico del Maestro `L9` y Contratos de Convivencia Vial

Verificado directamente abriendo `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend` en **Blender `3.6.23 LTS`**.

### 2.1 Objetos Legacy a Eliminar / Vaciar

1. **9 meshes de `M3_Macro_Terreno_y_Vialidad`:**
   - `M3_Ctx_Galpon_Orfa_SO`
   - `M3_Ctx_Galpon_Orfa_SO_Banda_N`
   - `M3_Ctx_Galpon_Orfa_SO_Banda_O`
   - `M3_Ctx_Galpon_Orfa_SO_Porton_1`, `M3_Ctx_Galpon_Orfa_SO_Porton_2`, `M3_Ctx_Galpon_Orfa_SO_Porton_3`
   - `M3_Ctx_Galpon_Orfa_SO_Pretil`
   - `M3_Ctx_Galpon_Orfa_SO_Techo`
   - `M3_Ctx_Galpon_Orfa_SO_Zocalo`
2. **3 meshes de `Realismo_Compuesto_Orfa_SO`:**
   - `Orfa_SO_Muro_Perimetral_00` (`Z = -0.12..2.02`)
   - `Orfa_SO_Patio_Asfalto` (`Z = -0.16..-0.04`)
   - `Orfa_SO_Rayado_Estac` (`Z = -0.027`)
   *(Vaciar por completo y dejar la colección oculta o removerla de forma limpia; **nunca** dejar mallas viejas visibles que generen Z-fighting en Gate 3.)*

### 2.2 Props `INT_B_Realismo_BK_PBR` Flotantes o Mal Ubicados

| Objeto | Estado actual en `L9` | Acción obligatoria |
| :--- | :--- | :--- |
| `INTB_RoofAC_Orfa_SO_01` | Flotando en `(197.54, 41.702, 8.87)` | **Eliminar / ocultar** (`hide_viewport=True`, `hide_render=True`). |
| `INTB_RoofAC_Orfa_SO_02` | Flotando en `(240.548, 61.757, 8.87)` | **Eliminar / ocultar**. |
| `INTB_RoofVent_Orfa_SO_01` | Flotando en `(201.495, 33.219, 8.87)` | **Eliminar / ocultar**. |
| `INTB_RoofVent_Orfa_SO_02` | Flotando en `(244.503, 53.274, 8.87)` | **Eliminar / ocultar**. |
| `INTB_Barrier_01..03` | `(201.0..204.4, 62.5..64.1, -0.04)` bloqueando portón NW | **Reubicar** en fila de control interior/lateral en `(204.2, 68.2)`, `(205.2, 66.8)`, `(206.2, 65.4)` (`Z=-0.04`, `rot_z=32.3°`), o ocultar si interfieren con el radio de giro. |
| `INTB_PowerBox_04` | `(195.5, 34.5, -0.09)` en medio del patio SW | **Reubicar** junto al muro interior SO: `(176.5, 22.0, -0.038)`, `rot_z=32.3°`. |
| `INTB_Hydrant_03` | `(171.637, 41.439, -0.092)` sobre borde de rampa SW | **Reubicar** al exterior despejado: `(169.8, 32.5, -0.04)`. |

### 2.3 Objetos Colindantes Protegidos (INTOCABLES)

- `B1_Orfa_SO_Rampa_Acceso` (`bb=[163.668..180.333, 36.968..51.634, -0.16..-0.01]`): enlace `INT-03c` hacia `Calzada Norte`.
- `B1_Orfa_SO_Rampa_Norte` (`bb=[190.211..203.568, 59.292..74.097, -0.04..-0.011]`): enlace hacia calzada norte frente al quiebre NW.
- `M3_Av_Aeropuerto_Calzada_Norte` y `M3_Av_Aeropuerto_Calzada_Sur`.
- **`M3_Vehiculo_Via_01_SUV_Plata`** en `(205.675, 80.982, 0.001)` (**CRÍTICO Gate 6**).
- `M4_Terreno_Ortofoto_IUAC_z18` (`Z = -0.092`) y `M4_Terreno_Ortofoto_IUAC_z19` (`Z = -0.086`) (**CRÍTICO Gate 8**).

### 2.4 Matriz de Cotas `Z` Anti-Z-Fighting y Advertencia sobre `_is_road_curb_sw_mesh()`

| Elemento | `Z_bot` (m) | `Z_top` (m) | Separación vs. capa vecina |
| :--- | ---: | ---: | :--- |
| Ortofoto `z18` / `z19` | `-0.092` / `-0.086` | `-0.092` / `-0.086` | `46 mm` por debajo de patios. |
| Calzada `M3_Av_Aeropuerto_Calzada_Norte` | `-0.160` | `-0.010` | Empata vía rampas `B1_*` (`-0.010 → -0.040`). |
| `DESUR_Patio_NE_Asfalto` | `-0.160` | **`-0.040`** | `0.0 m²` de solape XY con patio SW (frontera exacta `P_div`). |
| `DESUR_Patio_SW_Concreto` | `-0.160` | **`-0.040`** | `0.0 m²` de solape XY con patio NE. |
| `DESUR_Rayado_PatioNE` | — | **`-0.028`** | **`+12 mm`** sobre patio (`> 8 mm` exigidos por Gate 3). |
| `DESUR_Brocal_Amarillo_*` | `-0.120` | **`+0.110`** | Sólido cerrado con tapas `+Z` obligatorias (`enforce_up_z_normals`). |
| Piso interior / desplante Edif. E y SW | `-0.120` | **`+0.060`** | `+100 mm` sobre patios (evita humedad y Z-fighting). |
| Muro perimetral blanco (`H = 2.85 m`) | `-0.120` | **`+2.730`** *(o `+2.85` sobre `-0.04`)* | Anclado bajo cota de terreno sin flotar. |

> [!WARNING]
> **Trampa de Gate 2 en `validar_gate_vialidad_svbc.py`:** `_is_road_curb_sw_mesh()` incluye **cualquier** objeto cuyo nombre contenga `brocal`, `acera`, `cebra`, `asfalto_flecha` o `asfalto_linea` (si no empieza por `INT_FINAL_`). Por tanto, **todos** los `DESUR_Brocal_*` y `DESUR_Acera_*` se auditan automáticamente en Gate 2 (`0.0 m²` normales `-Z`) y Gate 3 (`|dZ| >= 8 mm`). Ejecuta siempre `enforce_up_z_normals(bm, z_mid=...)` antes de convertir a mesh.

---

## 3. Levantamiento Métrico Exacto y Descomposición en 8 Sub-Módulos (`A..H`)

Todas las coordenadas están en el **sistema ENU SVBC oficial** (`scripts/iuac_core/geo.py`, `ORIGIN_LAT=10.107926, ORIGIN_LON=-64.685611`) y coinciden byte a byte con `04_Trabajo en equipo/spec_desur_plc_czgnb52.json`.

### Módulo A — Muro Perimetral Blanco (`H = 2.85 m`) + Identidad Gráfica `CZGNB-52`
- **Polígono perimetral `P0..P5` (`3,111.62 m²` exactos, espesor `0.28 m`, `z_bot=-0.12`, `z_top=2.85`):**
  `P0=(175.0, 14.0)` → `P1=(255.0, 50.0)` → `P2=(245.5, 96.5)` → `P3=(204.5, 72.0)` → `P4=(197.0, 54.0)` → `P5=(171.5, 35.0)` → `P0`. *(El retranqueo `P4→P3` recorta `~84.98 m²` respecto al polígono crudo de estacionamiento `way 953212113` para dejar el sobreancho exterior de acceso junto a `B1_Orfa_SO_Rampa_Norte`.)*
- **Dos aberturas exactas para empatar rampas B1 (sin bloquear tráfico):**
  - **Portón principal NW** sobre tramo `P4(197.0, 54.0) → P3(204.5, 72.0)`: vano libre de **`6.0 m`** centrado en el eje de `B1_Orfa_SO_Rampa_Norte` (`[190.211..203.568, 59.292..74.097]`).
  - **Portón secundario SW** sobre tramo `P5(171.5, 35.0) → P4(197.0, 54.0)`: rango exacto **`s ∈ [5.0, 11.5 m]`** (`(175.51, 37.99)` → `(180.72, 41.88)`, **`6.5 m`** exactos alineados 1:1 con `B1_Orfa_SO_Rampa_Acceso`).
- **Remate superior y postes:** albardilla/tapa oscura de `0.36 × 0.08 m` a lo largo de todo el borde superior + pilastras salientes `0.38 × 0.38 m` cada `6–7 m` (incluidas en el tramo frontal `P3 → P2`, reflejando los postes blancos visibles en `IMG_5873.png`).
- **Mural frontal exterior NW (`P3(204.5, 72.0) → P2(245.5, 96.5)`, `47.76 m`):**
  - Quad exterior separado **`+0.025 m`** hacia afuera (`NNW`) sobre la cara del muro blanco (`Z = 0.0..2.78 m`), UV `[0..1, 0..1]` **sin repetir** (`extension='CLIP'`), con `mural_muro_nw_desur_plc_czgnb52.png` (`2048×512`).
  - **Composición visual fiel a `IMG_5873.png` / `IMG_5870.png`:** fondo blanco encalado con ligera suciedad basal → tercio izquierdo texto negro institucional **`DESTACAMENTO DE SEGURIDAD URBANA`** → zona central letras serif vinotinto gigantes **`CZGNB-52`** (con pequeño emblema sobre el `52`) → derecha dos escudos heráldicos + mural pictórico colorido (amarillo/azul/rojo/blanco).

### Módulo B — Garita de `Prevención` y Dos Portones Metálicos Antracita
- **`DESUR_Prevencion_Garita`:** junto al hombro interior/sur del portón principal NW (`centro=(199.2, 56.8)`, `4.2 × 3.4 × 3.10 m`, `rot_z=67.4°`, orientada al acceso vial).
  - Acabado fiel a fotos de `@gnbdesurplc_anz_ve`: muros blancos, **zócalo inferior rojo intenso (`0.0..1.0 m`)**, ventanales corridos con marco aluminio antracita y vidrio oscuro reflectivo, parapeto/fascia roja (`0.40 m`) y cubierta corrugada inclinada oculta tras el parapeto.
- **`DESUR_Porton_Principal_NW`** (`6.0 m × 2.65 m`) y **`DESUR_Porton_Secundario_SW`** (`6.5 m × 2.55 m`):
  - Bastidor + **barrotes/lamas verticales gris carbón/antracita** (`spacing 0.14 m`, `roughness=0.40`, `metallic=0.72`). Dejar entreabierta una hoja del portón principal NW (`~25°` opcional) para sensación viva.

### Módulo C — Edificio Principal Este (`OSM way 953212121`, `367.8 m²`, eje `32.3°`)
- **Polígono exacto ENU (12 vértices, `OBB 33.98 × 16.78 m`):**
  `[(214.34, 55.99), (216.29, 52.93), (213.96, 51.44), (219.30, 43.09), (229.99, 49.85), (227.83, 53.21), (245.84, 64.61), (240.85, 72.39), (227.14, 63.72), (225.23, 66.70), (223.16, 65.38), (224.91, 62.67)]`
- **Volumetría y fachada fiel:**
  - **1 planta:** muros `0.06 → 3.85 m`, cubierta inclinada baja (2 aguas/faldón NW hacia patio, cumbrera `4.65 m`).
  - **Zócalo rojo institucional** continuo `0.06 → 1.10 m` (+ botagua sutil) y resto de muro **blanco mate envejecido** (albedo lineal `<= 0.62`, **nunca** `1.0`!).
  - **Fascia / alero perimetral rojo-vinotinto** (`0.42 m` de alto, volado `0.65 m` sobre el frente NW hacia el patio NE).
  - **Porche saliente NW** en los vértices `[(224.91, 62.67), (223.16, 65.38), (225.23, 66.70), (227.14, 63.72)]` con `4` pilares blancos de sección cuadrada (`0.28 × 0.28 m`) y corredor techado.
  - **Ventanas horizontales con rejas metálicas** a lo largo de la fachada NW (marcos antracita, vidrio oscuro reflectivo, barras verticales cada `0.18 m`), puertas metálicas de acceso y **letrero institucional verde `GNB`**.
  - **Cubierta carbón/negra + extensión norte terracota:** faldón principal en chapa/manto **gris carbón oscuro** (`albedo 0.045..0.075`) con variación `Noise` + `AO`, más **faldón/anexo alero largo rojo-naranja/terracota** sobre la cara norte (`ref. Wayback 2026-09`).
  - **Equipos sobre techo:** `4–6` cajas/condensadores blancos rectangulares (incluyendo un detalle claro en forma de `X`/`+` visible en `ortho_z19.webp`), reusando `_Tpl_INTB_BK_Rooftop_AC` y `_Tpl_INTB_BK_Rooftop_Vent`.
- **Astabandera triple (`DESUR_Astabandera_VE`):**
  - `3` mástiles tubulares blancos (`h = 6.8 m, 8.2 m, 6.8 m`, separación `1.35 m`) sobre base de concreto junto al parapeto frontal rojo (`~[230.2, 66.2, 3.85]`).
  - Mástil central con **Bandera de Venezuela** (paño ondulado ligero reutilizando `M4_SENIAT_Bandera_VE` / `bandera_venezuela_1k.png`).

### Módulo D — Edificio Secundario SW (`OSM way 953212122`, `93.7 m²`, eje `30.1°`) + Anexos NW
- **Polígono exacto ENU (10 vértices, `OBB 13.92 × 8.74 m`):**
  `[(202.79, 48.59), (200.28, 52.86), (212.30, 59.84), (214.33, 56.38), (213.44, 55.86), (215.19, 52.88), (213.55, 51.93), (214.20, 50.84), (209.39, 48.05), (207.47, 51.30)]`
- **Acabado:** 1 planta (`muros 0.06 → 3.35 m`, pretil `3.65 m`), blanco mate + zócalo rojo `1.0 m`, ventanas con rejas, **techo plano gris-concreto envejecido** con 2–3 cajas/tanques de servicio.
- **Anexos NW (firmas visuales clave en `ortho_z19.webp` y Bing Maps):**
  - **`DESUR_Anexo_Terracota`:** módulo rectangular adosado al NW en `(207.2, 57.6)`, **`6.2 × 4.2 × 2.85 m`**, `rot_z=31.0°`, **techo corrugado rojo-naranja/terracota** (`Techo_Corrugado_Naranja_PBR`).
  - **`DESUR_Cobertizo_Oscuro_SW`:** estructura/cobertizo adyacente en `(201.4, 54.4)`, **`6.0 × 3.2 × 2.65 m`**, `rot_z=31.0°`, cubierta metálica oscura.

### Módulo E — Dos Patios Diferenciados sin Solape XY + Brocales Amarillos + Muro Interior
- **Partición exacta (cero solape XY → `0.0 m²` Z-fighting):**
  - **`DESUR_Patio_SW_Concreto`:** `[(175.0, 14.0), (215.0, 32.0), (203.0, 48.0), (197.0, 54.0), (171.5, 35.0)]`, `z_bot=-0.16, z_top=-0.04`, material **`Mat_ARFF_Concreto_Losa_PH2K`** (concreto claro envejecido contrastando contra el patio NE).
  - **`DESUR_Patio_NE_Asfalto`:** `[(215.0, 32.0), (255.0, 50.0), (245.5, 96.5), (204.5, 72.0), (197.0, 54.0), (203.0, 48.0)]`, `z_bot=-0.16, z_top=-0.04`, material **`Ext_Asfalto_Aeropuerto_PBR`**.
  - *(Incluye automáticamente la zona `way 953212113` de `789.9 m²` y el callejón trasero SE `way 953212120` de `67.5 m`.)*
- **Brocales amarillos (`DESUR_Brocal_Amarillo_*`, `Z=-0.12..+0.11`):** bordes perimetrales e islas de jardineras bajas interiores pintadas en amarillo vial (`Comedor_Pintura_Amarillo_Vial` / `M3_Pintura_Amarilla` desaturado).
- **Rayado blanco (`DESUR_Rayado_PatioNE`, `Z=-0.028`, `+12 mm` sobre asfalto):**
  - Fila principal de **`8–9` puestos perpendiculares** frente a la cara NW del edificio principal (`~2.6 × 5.2 m` c/u, eje `32.3°`).
  - Fila secundaria de **`6–7` puestos** contra el muro interior NW (`P3 → P2`).
- **Muro interior vinotinto (`DESUR_Muro_Patio_CZ52`):** paño de acento interior de `~8.0 × 2.5 m` junto al patio de formación NE con `muro_patio_desur_plc_cz52.png` (`"COMANDO DE ZONA 52 / DESUR PUERTO LA CRUZ"` en blanco sobre vinotinto).
- **Luminarias interiores de patio:** `3` instancias `_Tpl_Poste_Latigo_Simple_SVBC` (0 MB VRAM) en perímetro NE/SW.

### Módulo F — Flota Vehicular Realista (**SIEMPRE** `DESUR_Veh_*`, **NUNCA** `M3_Vehiculo_Via_*`)
- **Patio NE (`8–10` vehículos estacionados de retroceso en formación):**
  - Instanciar `_Tpl_M3_suv_blanco`, `_Tpl_M3_auto_plata` y `_Tpl_sedan_plata` (`0 MB` VRAM extra!), orientados perpendicularmente a `32.3°` (`+122.3°` / `-57.7°`) con ruedas apoyadas exactamente en `Z = -0.040 m` (`±0.005 m`).
- **Patio SW / Parque Automotor (`5` vehículos tácticos/grandes blancos):**
  - `1×` **`DESUR_Veh_Tropa_Isuzu_01`**: instancia de `_Tpl_INTB_BK_Box_Truck` tintada en blanco vía `material_slot.link = "OBJECT"` en `(181.2, 23.8, -0.04)` (respeta `INTB_PowerBox_04`).
  - `1×` **`DESUR_Veh_Ballena_01`**: cisterna blindado lanza-agua blanco (`7.6 × 2.5 × 3.3 m`, `< 600 tris`), rejilla frontal, pala ariete y cañón de techo en `(183.5, 29.0, -0.04)`, `rot_z = 122.3°`.
  - `2×` **`DESUR_Veh_VN4_01` / `02`**: blindados `4×4` **Norinco VN-4** blancos (`5.4 × 2.4 × 2.6 m`, `< 500 tris`) en `(188.5, 25.8, -0.04)` y `(193.5, 29.0, -0.04)`, `rot_z = 122.3°`.
  - `1×` **`DESUR_Veh_Hilux_01`**: pickup blanca patrulla (`5.2 × 1.9 × 1.85 m`, `< 450 tris`) en `(198.2, 32.2, -0.04)`, `rot_z = 122.3°`.

### Módulo G — Paisajismo Interior y Cortina Arbórea Exterior (0 MB VRAM)
- **Interior (jardinera muro NW / patio NE):** `4` instancias de **`_Tpl_Bismarckia_Nobilis_Real`** (`scale 0.85–1.05`, base en `Z = 0.02` dentro de brocales amarillos) + **`DESUR_Churuata_Patio`** (kiosco cónico de techo de palma `r = 2.6 m, h = 3.4 m`, `6` postes de madera oscura, en `(236.5, 84.5)` despejado de vehículos).
- **Exterior (detrás del muro SE `P0 → P1` y esquina SO `P0/P5`, fiel a `ortho_z19.webp`):**
  - `18–26` árboles densos instanciando **`_Tpl_Bosque_Norte_Inst`** y **`_Tpl_shade_tree_a`** + `12–16` arbustos **`_Tpl_INTB_PH_Shrub_A..D`** pegados al borde exterior del muro SE (`dist = 2.0..6.5 m` hacia el SE) y en la cuña SO. **Verificar distancia `>= 3.0 m` a `M3_Av_Aeropuerto_Calzada_Norte` y rampas B1 (Gate 5).**

### Módulo H — Referencia de Dependencias Interiores (Justificación de Vanos — NO Modelar Mobiliario)
No se modelan interiores detallados (recinto de contexto exterior). Las dependencias documentadas en el *Formato de Revista `DESUR-PLC`* (nov. 2022), *Parte Numérico* (dic. 2022) y *Acta SENADES* (ago. 2025) definen la tipología de fachadas cerradas/rejas:
- **Puesto Comando / Primera Compañía** (oficinas, ayudantía, sala de reuniones) → fachada NW con porche, ventanales con rejas y astabandera.
- **Parque de Armas** y **Sala de Resguardo de Evidencias Físicas (SENADES)** → vanos altos pequeños protegidos con reja y puerta metálica blindada (sin vidrios panorámicos a ras de suelo).
- **Depósito de Material de Orden Público** y **Calabozo** → bloque secundario SW / ala posterior SE con muros macizos, zócalo rojo y ventilaciones altas enrejadas.
- **Comedor (`Ranchero`) y Cuadras de Tropa** → ala este/NE bajo cubierta oscura con condensadores A/C visibles.

---

## 4. Ingeniería de Materiales PBR y Señalética PIL (Compatible `3.6.23` y `4.5.9 + AgX`)

> [!IMPORTANT]
> **Calibración anti-quemado bajo `AgX` + Sol Dorado (`v7_2`):**  
> **Nunca** uses `(1.0, 1.0, 1.0)` en muros blancos ni `(1.0, 0.0, 0.0)` en zócalos/fascias rojas. Al renderizar con `AgX` y exposición exterior, esos valores se lavan o queman a blanco puro / naranja neón.

| Material | Reutilizado / Nuevo | Base Color lineal (o textura) | Roughness | Metallic | Detalle procedural |
| :--- | :---: | :--- | :---: | :---: | :--- |
| `DESUR_Muro_Blanco_Encalado` | Nuevo | `(0.56, 0.55, 0.52)` | `0.78–0.90` | `0.00` | `Noise(0.25)` suciedad lluvia + `AO(1.8 m)` basal (`0.72..1.0`). |
| `DESUR_Zocalo_Rojo_GNB` | Nuevo *(o `Rojo_Institucional_BAER_TWR`)* | `(0.34, 0.032, 0.028)` | `0.62–0.76` | `0.00` | Leve variación `Noise(0.5)` + `Bump(0.06)`. |
| `DESUR_Albardilla_Oscura` | Nuevo | `(0.09, 0.095, 0.10)` | `0.72` | `0.10` | Concreto/remate superior oscuro de muro. |
| `DESUR_Porton_Antracita` | Nuevo | `(0.055, 0.06, 0.068)` | `0.38` | `0.72` | Hierro pintado lamas verticales. |
| `DESUR_Techo_Carbon_Negro` | Nuevo | `(0.042, 0.045, 0.048)` | `0.68–0.86` | `0.18` | `Wave` sutil + `Noise(0.18)` manchas/parches asfálticos. |
| `DESUR_Techo_Gris_SW` | Nuevo | `(0.26, 0.255, 0.235)` | `0.78–0.92` | `0.10` | Concreto/zinc envejecido con `AO(2.5 m)`. |
| `DESUR_Techo_Terracota` | Reusar `Techo_Corrugado_Naranja_PBR` | *(mapa 2K existente)* | — | — | Anexo NW y alero norte 2026. |
| `DESUR_Vidrio_Reflectivo_Oscuro` | Nuevo *(o `M4_OfV_Vidrio_Tintado`)* | `(0.03, 0.055, 0.065)` | `0.08` | `0.15` | `Specular IOR Level = 0.78` (`IOR 1.52`). |
| `DESUR_Brocal_Amarillo` | Reusar `Comedor_Pintura_Amarillo_Vial` | *(existente)* | — | — | O nuevo `(0.58, 0.39, 0.045)`, `R=0.72`. |
| `DESUR_Veh_Blanco_Tactico` | Nuevo | `(0.62, 0.62, 0.60)` | `0.28` | `0.15` | `Coat Weight / Clearcoat = 0.35`. |
| `DESUR_Mural_NW_CZGNB52` | Nuevo (`PIL`) | `mural_muro_nw_desur_plc_czgnb52.png` (`sRGB`, `CLIP`) | `0.76` | `0.00` | `extension='CLIP'`, multiplicado `0.90` por `AO(1.4 m)`. |
| `DESUR_Muro_Patio_CZ52` | Nuevo (`PIL`) | `muro_patio_desur_plc_cz52.png` (`sRGB`, `CLIP`) | `0.74` | `0.00` | Vinotinto con letras blancas. |
| `DESUR_Patio_NE_Asfalto` | Reusar `Ext_Asfalto_Aeropuerto_PBR` | *(existente)* | — | — | 0 MB VRAM extra. |
| `DESUR_Patio_SW_Concreto` | Reusar `Mat_ARFF_Concreto_Losa_PH2K` | *(existente)* | — | — | 0 MB VRAM extra. |
| `DESUR_Bandera_VE` | Reusar `M4_SENIAT_Bandera_VE` | *(existente)* | — | — | `bandera_venezuela_1k.png`. |

**Texturas PIL a generar en `escenas/assets/textures/desur_plc/` (y empaquetar dentro del `.blend`):**
1. **`mural_muro_nw_desur_plc_czgnb52.png` (`2048×512 px`):** fondo `#ECEAE2` con degradado leve de suciedad basal (`#C9C4B6` en `15%` inferior); franja izquierda texto negro bold `DESTACAMENTO DE SEGURIDAD URBANA`; centro letras serif vinotinto `#6E161D` gigantes **`CZGNB-52`** + emblema circular dorado pequeño sobre `52`; derecha 2 escudos heráldicos (`gnb_escudos_destacamento_521_2k.png` si está legible, o escudos vectoriales PIL) + panel mural institucional estilizado (franjas/ondas amarillo `#D8A820`, azul `#1C4B8C`, rojo `#B4232A` y blanco). Usar `scripts/iuac_core/paths.py::resolve_font()` para compatibilidad Windows/Linux.
2. **`muro_patio_desur_plc_cz52.png` (`1024×512 px`):** fondo vinotinto `#661820` con sutil borde blanco y texto blanco bold centrado: **`COMANDO DE ZONA 52`** (línea 1) / **`DESUR PUERTO LA CRUZ`** (línea 2).

---

## 5. Arquitectura del Script Idempotente y Blueprints Python (`3.6.23` & `4.5.9`)

**Firma CLI recomendada de `scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py`:**

```bash
blender --background escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend \
  --python-exit-code 1 \
  --python scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py -- \
  --spec "04_Trabajo en equipo/spec_desur_plc_czgnb52.json" \
  --output "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend" \
  --report-json "renders/trabajo/00_realismo_qa/desur_plc_l10/build_desur_report.json"
```

### Blueprint A — Carga SSOT, Saneamiento Idempotente de `Orfa_SO` y Props `INTB_*`

```python
import json
from pathlib import Path
import bpy
from mathutils import Vector

def load_spec_and_clean_legacy(spec_path: Path) -> tuple[dict, bpy.types.Collection, dict]:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    inv = spec["inventario_legacy_actual"]
    removed, hidden, moved = [], [], []

    # 1. Eliminar/ocultar los 9 meshes legacy de M3_Ctx_Galpon_Orfa_SO*
    for name in inv["objetos_eliminar_o_ocultar_m3"]:
        o = bpy.data.objects.get(name)
        if o is not None:
            o.hide_viewport = True
            o.hide_render = True
            bpy.data.objects.remove(o, do_unlink=True)
            removed.append(name)

    # 2. Vaciar Realismo_Compuesto_Orfa_SO (evita Z-fighting en Gate 3)
    old_col_name = inv["objetos_eliminar_coleccion_orfa_legacy"]["coleccion"]
    old_col = bpy.data.collections.get(old_col_name)
    if old_col is not None:
        for o in list(old_col.objects):
            removed.append(o.name)
            bpy.data.objects.remove(o, do_unlink=True)
        old_col.hide_viewport = True
        old_col.hide_render = True

    # 3. Props INTB_* flotantes o bloqueando acceso/rampa
    for item in inv["objetos_reubicar_o_sustituir_intb"]:
        o = bpy.data.objects.get(item["nombre"])
        if o is None:
            continue
        if item["accion"] == "eliminar_o_ocultar":
            o.hide_viewport = True
            o.hide_render = True
            hidden.append(o.name)
        else:
            o.location = Vector(item["nueva_pos_xyz"])
            o.rotation_euler.z = __import__("math").radians(float(item.get("rot_z_deg", 0.0)))
            moved.append(o.name)

    # 4. Recrear de forma 100% idempotente la colección Realismo_DESUR_PLC_CZGNB52
    col_name = spec["escena_y_salidas"]["coleccion_nueva"]
    col = bpy.data.collections.get(col_name)
    if col is not None:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col = bpy.data.collections.new(col_name)
        sec05 = bpy.data.collections.get(spec["escena_y_salidas"]["sector_destino"])
        (sec05 or bpy.context.scene.collection).children.link(col)
    col.hide_viewport = False
    col.hide_render = False

    return spec, col, {"removed": removed, "hidden": hidden, "moved": moved}
```

### Blueprint B — Constructor Paramétrico de Edificio Articulado (Zócalo Rojo + Fascia Roja + UV Métrica)

```python
import math
import bmesh
import bpy
from mathutils import Vector

def build_articulated_gnb_building(
    name: str,
    col: bpy.types.Collection,
    verts_xy: list[list[float]],
    z_floor: float,
    wall_h: float,
    zocalo_h: float,
    fascia_h: float,
    mats: list[bpy.types.Material],  # [0]=muro_blanco, [1]=zocalo_rojo, [2]=fascia_roja, [3]=techo
    overhang_m: float = 0.45,
) -> bpy.types.Object:
    """Extruye un polígono OSM exacto con bandas horizontales reales (zócalo + muro + fascia) y UV métrica."""
    bm = bmesh.new()
    n = len(verts_xy)
    z_levels = [z_floor - 0.14, z_floor + zocalo_h, z_floor + wall_h - fascia_h, z_floor + wall_h]
    rings = [[bm.verts.new((float(x), float(y), z)) for x, y in verts_xy] for z in z_levels]

    for band, mat_idx in ((0, 1), (1, 0), (2, 2)):
        r0, r1 = rings[band], rings[band + 1]
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            f.material_index = mat_idx

    # Losa base (tapa inferior) y cubierta superior (material 3)
    f_top = bm.faces.new(rings[-1])
    f_top.material_index = 3
    f_bot = bm.faces.new(list(reversed(rings[0])))
    f_bot.material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_l = bm.loops.layers.uv.verify()
    for f in bm.faces:
        f.normal_update()
        ax = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(ax.z) > 0.7:
                lp[uv_l].uv = (co.x * 0.25, co.y * 0.25)
            elif abs(ax.x) > abs(ax.y):
                lp[uv_l].uv = (co.y * 0.25, co.z * 0.25)
            else:
                lp[uv_l].uv = (co.x * 0.25, co.z * 0.25)

    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    col.objects.link(obj)
    return obj
```

> **Nota al worker:** para el **alero volado** (`overhang_m = 0.45..0.65`), crea una losa superior extruida con offset exterior normalizado `0.45 m` sobre `z_floor + wall_h` en material `DESUR_Zocalo_Rojo_GNB`, y añade los **marcos/rejas de ventana y puertas** en la cara NW mediante segmentos alineados a la normal de cada arista. Para los **patios (`DESUR_Patio_*`)** y **brocales (`DESUR_Brocal_*`)**, importa y llama siempre a `iuac_core.mesh_ops.enforce_up_z_normals(bm, z_mid=...)` antes de `bm.to_mesh()`.

### Blueprint C — Generador PIL de Mural Vial `CZGNB-52` + Flota Táctica Ligera (`Ballena` / `VN-4`)

```python
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import random

def generate_desur_mural_png(out_path: Path, font_path: str | None = None) -> Path:
    """Genera mural_muro_nw_desur_plc_czgnb52.png (2048x512 sRGB) calibrado a IMG_5873.png / IMG_5870.png."""
    w, h = 2048, 512
    img = Image.new("RGB", (w, h), (236, 234, 226))
    draw = ImageDraw.Draw(img)

    # Leve suciedad basal determinista (muro real exterior)
    rng = random.Random(5201)
    for y in range(int(h * 0.72), h):
        t = (y - h * 0.72) / (h * 0.28)
        r = int(236 - 42 * t)
        g = int(234 - 44 * t)
        b = int(226 - 46 * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    for _ in range(900):
        px, py = rng.randint(0, w - 1), rng.randint(int(h * 0.65), h - 1)
        c = rng.randint(155, 205)
        draw.point((px, py), fill=(c, c - 4, c - 10))

    # Franja superior fina oscura + línea vinotinto institucional
    draw.rectangle([0, 0, w, 18], fill=(42, 44, 46))
    draw.rectangle([0, 488, w, h], fill=(110, 22, 29))

    def _font(sz: int):
        if font_path and Path(font_path).is_file():
            return ImageFont.truetype(font_path, sz)
        return ImageFont.load_default()

    # Tercio izquierdo: "...DESTACAMENTO DE SEGURIDAD URBANA..."
    draw.text((70, 180), "DESTACAMENTO DE", fill=(28, 30, 32), font=_font(54))
    draw.text((70, 250), "SEGURIDAD URBANA", fill=(28, 30, 32), font=_font(50))

    # Centro: rótulo gigante vinotinto 'CZGNB-52'
    draw.text((645, 128), "CZGNB-52", fill=(110, 22, 29), font=_font(185))
    draw.ellipse([1165, 58, 1245, 138], fill=(184, 146, 48), outline=(90, 20, 24), width=5)

    # Derecha: 2 escudos heráldicos + panel mural tricolor institucional
    draw.rectangle([1470, 110, 1595, 360], fill=(138, 28, 34), outline=(196, 158, 52), width=8)
    draw.ellipse([1620, 115, 1735, 360], fill=(38, 46, 36), outline=(196, 158, 52), width=8)
    # Mural estilizado amarillo / azul / rojo
    draw.polygon([(1765, 385), (1855, 120), (1925, 385)], fill=(216, 168, 32))
    draw.polygon([(1835, 385), (1935, 100), (2010, 385)], fill=(28, 75, 140))
    draw.polygon([(1910, 385), (2005, 170), (2035, 385)], fill=(180, 35, 42))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    return out_path
```

*(Para `muro_patio_desur_plc_cz52.png` de `1024×512`, usar la misma estructura con fondo `#661820`, marco blanco fino interior y texto blanco centrado `"COMANDO DE ZONA 52"` / `"DESUR PUERTO LA CRUZ"`. Para los vehículos tácticos `DESUR_Veh_Ballena_01` y `DESUR_Veh_VN4_01/02`, modelar cascos biselados bajos `< 600 tris` con ruedas cilíndricas `12` lados, parabrisas con malla oscura y cañón/escotilla de techo en material `DESUR_Veh_Blanco_Tactico` + `DESUR_Porton_Antracita`, garantizando `z_min = -0.040 m`.)*

---

## 6. Gobernanza Obligatoria: `sectores_escena.json` y `estado_modulos.json`

Antes de exportar el paquete T4 (`render_pkg_t4_l10/`), registra en **`04_Trabajo en equipo/sectores_escena.json`**:

1. En `sectores.SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves.colecciones`, añadir:
   - **`"Realismo_DESUR_PLC_CZGNB52"`** *(se apaga automáticamente en `VL_Interior_PB_Ala_Este`, `VL_Interior_PA`, `VL_Interior_APP`, `VL_Interior_Comedor` → **`0.00 MB` fuga en interiores**; visible en `ViewLayer`, `VL_Exterior_Aereo_50km`, `VL_Exterior_Cercano_Fachada` y `VL_Interior_TWR`)*.
   - **Mantener** `"Realismo_Compuesto_Orfa_SO"` en la lista si existe aún como colección vacía para compatibilidad retroactiva con `L8`/`L9`, o documentar su retiro limpio.
2. Si creas `_Tpl_DESUR_PLC_Inst`, declararla en `sectores.SEC_09_Plantillas_Tecnicas_Ocultas.colecciones` (`force_hide_viewport: true`, `force_hide_render: true`).
3. Al concluir la validación **5/5 Gates PASS**, añadir la entrada **`DESUR_PLC_L10`** (con bytes, MD5, SHA-256, `blender_saved_version: "3.6.23"`, `vialidad_gate: "8/8 PASS"` y ruta QA) en **`04_Trabajo en equipo/estado_modulos.json`**.

---

## 7. Protocolo de Validación Obligatoria (Gates 1–5) y 6 Cámaras QA

### 7.1 Comandos Exactos (PowerShell)

```powershell
# 1) Construir L10 en Blender 3.6.23 LTS
& "C:\Program Files\Blender Foundation\Blender 3.6\blender.exe" --background `
  "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend" `
  --python-exit-code 1 `
  --python "scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py" -- `
  --spec "04_Trabajo en equipo/spec_desur_plc_czgnb52.json" `
  --output "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend" `
  --report-json "renders/trabajo/00_realismo_qa/desur_plc_l10/build_desur_report.json"

# 2) GATE 1: Sintaxis, lint y tests de gobernanza
python -m py_compile -W error::SyntaxWarning scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py
ruff check scripts/realismo/reconstruir_recinto_desur_plc_czgnb52.py
python -m pytest -v

# 3) GATE 2: Vialidad SVBC (DEBE pasar 8/8, incluyendo Gate 6 = 14/14 M3_Vehiculo_Via_*)
& "C:\Program Files\Blender Foundation\Blender 3.6\blender.exe" --background `
  "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend" `
  --python-exit-code 1 `
  --python "scripts/realismo/validar_gate_vialidad_svbc.py" -- `
  --out-json "renders/trabajo/00_realismo_qa/desur_plc_l10/gate2_vialidad.json" `
  --out-md "renders/trabajo/00_realismo_qa/desur_plc_l10/gate2_vialidad.md"

# 4) Empaquetado T4 + GATE 3: Auditoría de memoria, sectores y texturas
python scripts/realismo/exportar_paquete_render_t4.py `
  --input "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend" `
  --out-dir "escenas/trabajo/00_realismo/render_pkg_t4_l10"

& "C:\Program Files\Blender Foundation\Blender 3.6\blender.exe" --factory-startup --background `
  "escenas/trabajo/00_realismo/render_pkg_t4_l10/10_MAESTRO_T4_UNPACKED.blend" `
  --python-exit-code 1 `
  --python "scripts/realismo/auditar_memoria_t4.py" -- `
  --out-json "renders/trabajo/00_realismo_qa/desur_plc_l10/gate3_memoria_t4.json" `
  --enforce-gate3 --expect-unpacked
```

### 7.2 Las 6 Cámaras QA Dedicadas (Gate 4 · Colab Tesla T4 · Blender `4.5.9 LTS` + `AgX` + `OIDN` + `128 spp`)

| ID Cámara | `loc_enu (X, Y, Z)` | `tgt_enu (X, Y, Z)` | Lente | Res. | Propósito de auditoría A/B/C |
| :--- | :--- | :--- | :---: | :---: | :--- |
| **`QA_DESUR_01_Cenital_Satelite`** | `(216.0, 56.0, 145.0)` | `(216.0, 56.0, 0.0)` | `50 mm` | `1920×1080` | Comparativa 1:1 en planta contra `auditoria_mapa_satelital/assets/ortho_z19.webp`. |
| **`QA_DESUR_02_Aerea_NW_AvAeropuerto`** | `(172.0, 128.0, 32.0)` | `(219.0, 56.0, 2.5)` | `35 mm` | `1920×1080` | Muro `CZGNB-52`, portón NW, garita, 2 bloques y 2 patios. |
| **`QA_DESUR_03_Aerea_SW_ParqueAutomotor`** | `(146.0, -2.0, 26.0)` | `(208.0, 48.0, 2.0)` | `32 mm` | `1920×1080` | Patio SW concreto claro, flota táctica blanca, anexo terracota y rampa `INT-03c`. |
| **`QA_DESUR_04_Peatonal_Muro_CZGNB52`** | `(210.0, 108.0, 3.2)` | `(226.0, 81.0, 1.8)` | `38 mm` | `1920×1080` | Legibilidad y contraste del mural `CZGNB-52` frente a `IMG_5873.png`. |
| **`QA_DESUR_05_Porton_Prevencion_y_PatioNE`** | `(182.0, 74.0, 2.8)` | `(220.0, 62.0, 2.2)` | `28 mm` | `1920×1080` | Garita `Prevención`, portón antracita, empate `B1_Orfa_SO_Rampa_Norte` y patio NE. |
| **`QA_DESUR_06_Integracion_C2_v7_2`** | `(-95.0, 48.0, 44.0)` | `(75.0, -25.0, 6.0)` | `26 mm` | **`2560×1440`** | A/B exacto contra `C2_v7_2_aerea_golden_2k.png` (verificar integración visual SVBC). |

**Criterios duros Gate 4:** `view_transform == "AgX"`, `samples == 128`, `tex_limit == "OFF"`, `VmHWM < 9,500 MB`, `VRAM < 9,500 MB`, `verify_rendered_png(p)["ok"] == True` (`0.0%` magenta, ni negro ni quemado) en las 6 imágenes.

### 7.3 Checklist Visual Obligatorio Gate 5 (`15/15 PASS`)

- [ ] `01`: Desaparecen totalmente los 9 meshes de `M3_Ctx_Galpon_Orfa_SO*` y los 4 props flotantes `INTB_Roof*` (`Z=8.87`).
- [ ] `02`: La silueta cenital (`QA_DESUR_01`) coincide con `ortho_z19.webp` en 2 bloques (`32.3°` / `30.1°`) y no en 1 caja `25°`.
- [ ] `03`: Muro perimetral blanco de `~2.85 m` con albardilla oscura y postes frontales fiel a `IMG_5873.png` (sin quemarse bajo `AgX`).
- [ ] `04`: Mural exterior NW `CZGNB-52` + escudos + mural tricolor + `DESTACAMENTO DE SEGURIDAD URBANA` nítido, derecho y sin estiramiento (`extension='CLIP'`).
- [ ] `05`: Portón principal NW gris antracita + garita `Prevención` blanca/roja empatando limpio con `B1_Orfa_SO_Rampa_Norte` (cero barreras bloqueando).
- [ ] `06`: Portón secundario SW `6.5 m` alineado 1:1 con `B1_Orfa_SO_Rampa_Acceso` (`INT-03c` sin brecha).
- [ ] `07`: Edificio Principal Este (`way 953212121`) con **zócalo rojo**, **alero/fascia roja**, **porche NW con columnas**, ventanas enrejadas, **techo carbón/negro** y extensión norte terracota.
- [ ] `08`: **3 astas blancas** con Bandera de Venezuela sobre/detrás del parapeto rojo del Edificio Este.
- [ ] `09`: Edificio Secundario SW (`way 953212122`) con techo plano gris + **módulo anexo de techo rojo-naranja/terracota** + cobertizo oscuro NW.
- [ ] `10`: **2 patios claramente diferenciados**: asfalto oscuro NE con brocales amarillos y rayado blanco (`Z=-0.028`) vs. losa de concreto claro SW (sin Z-fighting).
- [ ] `11`: Muro interior vinotinto `"COMANDO DE ZONA 52 / DESUR PUERTO LA CRUZ"` legible desde `QA_DESUR_02` / `05`.
- [ ] `12`: Flota NE (`8–10` autos/SUVs instanciados) y flota SW (`1× Isuzu/box truck blanco`, `1× Ballena`, `2× VN-4`, `1× Hilux`) apoyadas al ras de `-0.040 m` sin colisiones.
- [ ] `13`: `4` palmas `Bismarckia` interiores + `churuata` de palma despejada de puestos vehiculares.
- [ ] `14`: Cortina arbórea densa al exterior SE y esquina SO sin invadir `M3_Av_Aeropuerto_Calzada_Norte` ni rampas B1.
- [ ] `15`: Integración natural sin "manchas blancas" ni saltos de escala en `QA_DESUR_06_Integracion_C2_v7_2` (`2560×1440`).

---

## 8. Playbook de Contingencia y Trampas Conocidas

| Síntoma / Fallo | Causa raíz exacta | Solución inmediata |
| :--- | :--- | :--- |
| **Gate 2 falla con normales `-Z` en `DESUR_Brocal_*`** | `_is_road_curb_sw_mesh()` audita todo objeto con `brocal`/`acera` en el nombre. | Ejecutar `enforce_up_z_normals(bm, z_mid=0.0)` antes de guardar y verificar tapa superior `+Z`. |
| **Gate 3 falla por Z-fighting en patios o rayado** | `DESUR_Patio_SW` y `DESUR_Patio_NE` se solaparon en frontera, o `Orfa_SO_Patio_Asfalto` no se eliminó. | Garantizar frontera común exacta `[(215.0, 32.0), (203.0, 48.0), (197.0, 54.0)]`, eliminar `Realismo_Compuesto_Orfa_SO` y fijar rayado en `Z=-0.028` (`+12 mm`). |
| **Gate 5 falla por árbol/arbusto sobre asfalto** | Instancias del cinturón SO/NE colocadas demasiado cerca de `Calzada_Norte` o `Rampa_Acceso`. | Filtrar coordenadas de árboles exigiendo distancia `>= 3.0 m` a `B1_Orfa_SO_Rampa_*` y a la polilínea de `M3_Av_Aeropuerto_Calzada_Norte`. |
| **Gate 6 falla (`total != 14`)** | Algún vehículo nuevo fue nombrado `M3_Vehiculo_Via_*`. | Renombrar inmediatamente a `DESUR_Veh_*`. |
| **Muro blanco `CZGNB-52` se quema bajo `AgX` en `C2`** | Albedo `(1.0, 1.0, 1.0)` o PNG demasiado brillante. | Mantener base lineal `<= 0.62` (PNG `#ECEAE2` con factor `0.90` o multiplicador AO). |
| **Mural aparece espejado o invertido en la pared `P3→P2`** | Orden de vértices del quad exterior `P3 → P2` vs. normal hacia NNW. | Calcular `tangent = (P2 - P3).normalized()` y `n_out = Vector((-tangent.y, tangent.x))` (comprobar que `n_out.y > 0`), asignar UV `(0,0)->(1,0)->(1,1)->(0,1)` en el sentido que mire desde Av. Aeropuerto. |
| **Textura PIL ausente (`magenta`) en Colab T4** | Se guardó sin `img.pack()` antes de `exportar_paquete_render_t4.py`. | Llamar `img.pack()` sobre las 2 imágenes PIL antes de `safe_save_blend()`, y confirmar `missing == 0` en `gate3_memoria_t4.json`. |
| **Diferencias API Blender `3.6` vs `4.5`** | `Specular` vs `Specular IOR Level`, `ShaderNodeMixRGB` vs `ShaderNodeMix(data_type="RGBA")`. | Usar `bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")` y `ShaderNodeMix` con fallback `ShaderNodeMixRGB`. |
| **PowerShell 5.1 rompe comillas en `python -c` o `--python-expr`** | Escapado de comillas y tuberías. | Ejecutar scripts desde archivo `.py`. |
| **Timeout / OOM en Colab T4** | Copia FUSE lenta o fuga de colección nueva en `VL_Interior_*`. | Verificar registro en `SEC_05`, usar `ThreadPoolExecutor(max_workers=12)` al copiar `render_pkg_t4_l10/`, y ante fallo de cuota/GPU escribir `T4_HANDOFF_NEEDED.json` (`SWAP_NEW_T4` / `ESCALATE_HIGHER_RAM_GPU`) sin degradar `128 spp` ni `tex_limit=OFF`. |
