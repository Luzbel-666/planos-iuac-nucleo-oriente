# Reporte Técnico de Entrega — Módulo M5 (Simulador de Control de Aproximación APP / TRACON · Piso 2 — Zona 8)

**Fecha:** 2026-12-20  
**Rama Git:** `mod/m5-simulador-app-piso2` (aislada; 0 modificaciones fuera de M5, 0 binarios en Git)  
**Blender utilizado:** `3.6.23 LTS` estricto  
**Escena final:** `escenas/trabajo/M5_simulador_app_piso2/escena_app_simulador_m5.blend` — **`144.43 MiB`** (`151,448,662` bytes, compresión `zstd`, `< 220 MB`, `pack_all()`)  
**Base clonada ligera:** `escenas/trabajo/M5_simulador_app_piso2/base_clonada_app_piso2.blend` — **`61.41 MiB`** (`64,392,822` bytes, `< 80 MB`, `45` objetos en `M5_Base_Clonada_Piso2_APP`)  
**Resolución nativa guardada en `.blend`:** `1920×1080 @ 100%` (intacta para aprobación final 1080p/4K)  
**Resolución de QA actual (solo en memoria):** `854×480` (16:9), `18 spp`, `noise_threshold = 0.06`, `OPENIMAGEDENOISE`, `use_persistent_data = False`, Cycles CPU local (1 cámara por subproceso)

---

## 1. Resumen Ejecutivo de la Reforma Integral

Se diseñó y construyó de forma 100% aislada y no destructiva la reforma integral de la **Sala APP / TRACON (Piso 2 — Zona 8)**, transformando el salón abandonado de referencia en un simulador moderno de control de aproximación alineado con ergonomía FAA / MIL-STD-1472, las fotos reales de `Banco de Fotos/Zona Torre De control/Area APP/` y las observaciones puntuales de revisión visual del usuario:

- **Encaje 1:1 en origen `(0, 0, 0)` para `INT_A`:** `X[-5.80, -0.18] × Y[27.25, 33.10] × Z[8.06, 11.40]` (`5.62 m × 5.85 m × 3.34 m`). Interior neto: `XI[-5.73, -0.25]`, `YI[27.32, 33.03]`, `Z_FLOOR = 8.076 m`, `Z_WAINSCOT = 10.35 m`, `Z_CEIL = 10.96 m`.
- **Corrección arquitectónica obligatoria (ventana inexistente):** conforme a `Planos_IUAC_Piso2.pdf`, la Sala APP **no tiene ventana**. Se omitieron los objetos de la ventana inventada en `escena_fachada_360.blend` y se selló limpiamente el muro Oeste con tabiquería continua mate (`25/25` raycasts bloqueados, cero filtraciones de luz).
- **Depuración y ajustes pedidos en revisión visual (QA 01):**
  - Eliminados los **11 paneles acústicos perforados oscuros** (`M5_Arq_PanelAc_*`).
  - Eliminado el **friso superior Norte** (`M5_Arq_Friso_*`) y su luz de acento (`M5_Luz_Acento_Friso`).
  - Eliminada la **placa blanca `INAC | IUAC`** de la pilastra Oeste (`M5_Arq_Placa_INAC_*`) y su luz (`M5_Luz_Acento_INAC`).
  - Conservada únicamente la **señalización verde iluminada `SALIDA / EXIT`** sobre la puerta D6 (retirado el letrero colgante duplicado `M5_Arq_Exit_Sign_BK` y corregido el mapeo UV sin efecto espejo).
  - **Pilastra Oeste restaurada:** se reconstruyó el **cajetín / gabinete eléctrico metálico de doble puerta** con **rejilla inferior de 4 lamas** fiel al muro real (`0db7236f...jfif` / `ChatGPT Image 23 may`), instalando encima la pizarra real `bk_whiteboard` de procedimientos VOR BCN orientada hacia `+X`.
- **Distribución equilibrada en las 4 paredes (sin concentrar todo en un solo ángulo):**
  - **Muro Norte:** 3 consolas radar ATC modulares de doble nivel (`APP-1`, `APP-2`, `APP-3`) con monitores PPI SVBC, monitores superiores (EFS, METAR/TAF, STAR/IAC), tablets VCCS `bk_ipad_stand` alineadas a la normal del cristal, trackballs, headsets, teléfonos IP Yealink, portapapeles y 3 sillas ergonómicas rojo/negro; puerta Noroeste **D6** hacia Mirador con barra antipánico y letrero luminoso verde `SALIDA / EXIT`.
  - **Muro Sur:** **Cartelera oficial gigante 1:1 TMA Barcelona 2023** (`2.214 × 1.560 m`, rasterizada a `2048×1443 px` desde PDF oficial) bajo el aire acondicionado split inverter; **puesto de Instructor / Pseudopiloto** reubicado al sector Sur mirando hacia el Norte sobre las 3 consolas (escritorio técnico multinivel con raycast `0.0 mm` flotando, doble monitor, micrófono cuello de ganso, lámpara, teléfono IP y taza); **Rack de servidores 42U** acristalado con LEDs sutiles en esquina SO; **dimmer**, **puerta de acceso Sureste** (`ÁREA RESTRINGIDA — SOLO PERSONAL AUTORIZADO`) y **extintor CO2** señalizado.
  - **Muro Este (derecha entrando por SE):** **Mapa oficial gigante 1:1 AIP Venezuela ENR 6.1 (2020)** (`1.983 × 1.880 m`, rasterizado a `2048×1942 px` desde PDF oficial), **pantalla mural de 70"** con situación aérea TMA Barcelona y **3 sillas de evaluadores** ordenadas en ángulo hacia ONO sin obstruir el paso.
  - **Muro Oeste:** muro continuo azul pizarra aeronáutico mate + franja superior gris con moldura cepillada en `Z = 10.35 m`, ventana completamente sellada, pilastra Oeste con gabinete eléctrico doble puerta + rejilla de 4 lamas + pizarra VOR BCN.
- **Piso y cielo raso:** porcelanato técnico gris mate 60×60 cm (`Z[8.066, 8.076]`, sin z-fighting sobre `Int7_APP_Piso`) y cielo raso acústico modular 60×60 cm con foseado perimetral LED indirecto, difusores y detector de humo.

---

## 2. Integración Limpia en `INT_A` (`(0, 0, 0)`)

### Colecciones a anexar (`append`, `link=False`) en `(0, 0, 0)`

| Colección | Objetos | Propósito |
| :--- | :---: | :--- |
| `M5_APP_Reforma_Arquitectonica` | `108` | Piso porcelanato, muros mate, cielo raso, foseado, puertas SE/D6, cajetín/rejilla Oeste, mapas oficiales gigantes y señalización |
| `M5_APP_Simulador_Interior` | `395` | Consolas APP 1–3, equipos VCCS, sillas ergonómicas, puesto de instructor, 3 sillas de evaluadores, TV 70", pizarra VOR, Rack 42U, A/C split, extintor CO2 |
| `M5_APP_Iluminacion_y_Camaras` | `21` | Iluminación TRACON de penumbra controlada, luces de tarea/galería calibradas y 9 cámaras QA |

> Nota: **no** anexar `M5_Base_Clonada_Piso2_APP` dentro de `INT_A` (solo sirve como envolvente de referencia aislada en M5).

### Lista exacta de objetos a ocultar en `INT_A` (`excluded_objects_m5.json`)

Resumen verificado sobre `escenas/trabajo/M5_simulador_app_piso2/excluded_objects_m5.json` (`126` nombres únicos a ocultar):

1. **Ventana inexistente y su luz (`3` objetos):**
   - `Piso2_Ventanal_APP_Oeste_Marco`
   - `Piso2_Ventanal_APP_Oeste_Vidrio`
   - `Int7_APP_Luz_VentOeste` *(también aparece en el listado `Int7_APP_*`)*
2. **Interiores antiguos y muebles abandonados `Int7_APP_*` (`109` entradas, `108` adicionales a la luz):**
   - Antepecho, acabados antiguos y corcho: `Int7_APP_Antepecho_O`, `Int7_APP_Blanco_*`, `Int7_APP_Corcho_*`, `Int7_APP_Pilastra_Sup`, `Int7_APP_Pilastra_Yeso`
   - Cielo raso y conduits obsoletos: `Int7_APP_Cielo_Plafones`, `Int7_APP_Cielo_Reticula`, `Int7_APP_Plafones_Caidos`, `Int7_APP_Conduits_Oscuros`, `Int7_APP_Conduits_Plenum`, `Int7_APP_Caja_Empalme_Techo`
   - Casillero caído 4×8 completo: `Int7_APP_Casillero_4x8_*` (`61` objetos)
   - Gabinete eléctrico antiguo abierto y rejilla: `Int7_APP_Gab_*`, `Int7_APP_Rejilla_Lama_0..2`
   - Luminarias antiguas, marcos, dinteles y bastidor caído: `Int7_APP_LED_01_*`, `Int7_APP_Luz_Mirador`, `Int7_APP_MarcoAcceso_*`, `Int7_APP_Marco_Madera_Caido`, `Int7_APP_Mirador_Marco_*`, `Int7_APP_Dintel_*`
3. **Objetos heredados de M1 en Sala APP (`15` objetos):**
   - `M1_P2_APP_Bastidor_Este_Poste_SO`, `_SE`, `_NO`, `_NE`, `_Estante_1..3`, `_Tope_Tras`, `_Tope_Frente`, `_Tope_O`, `_Tope_E` (`11`)
   - `M1_P2_APP_Silla_Cajas_Base`, `_Caja_1`, `_Caja_2` (`3`)
   - `M1_P2_APP_Luz_Fill` (`1`)

> `Int7_APP_Piso` (`Z_max = 8.064`) e `Int7_APP_Losa_Sup` (`Z[11.36, 11.46]`) pueden permanecer visibles sin conflicto: el piso porcelanato M5 descansa en `Z[8.066, 8.076]`.

---

## 3. Verificación Automática (`verificar_m5.py` — `9/9 PASS`)

Fuente: `renders/trabajo/M5_qa/verificacion_m5.json`

| ID | Comprobación | Resultado | Métrica / Evidencia |
| :--- | :--- | :---: | :--- |
| `V01_colecciones_y_blender36` | Versión Blender, 4 colecciones raíz exactas, 0 sueltos, 0 `_Tpl_`, resolución nativa | ✅ PASS | Blender `3.6.23`, `1920x1080@100%`, 0 objetos sueltos |
| `V02_ventana_sellada_y_limpieza` | 0 objetos prohibidos y raycast 5×5 hacia `-X` en zona de ventana | ✅ PASS | `0` prohibidos, **`25/25`** raycasts bloqueados |
| `V03_volumen_estricto_app` | 100% mallas M5 dentro de `X[-5.80,-0.18] Y[27.25,33.10] Z[8.06,11.40]` | ✅ PASS | **`0`** fuera de volumen |
| `V04_cero_colisiones_aabb` | Cero colisiones AABB entre grupos independientes | ✅ PASS | `47` grupos verificados, **`0`** colisiones |
| `V05_cero_props_flotando_2mm` | Cero props flotando (`<= 2 mm`) sobre piso o superficies | ✅ PASS | `37` grupos verificados, **`0`** flotando |
| `V06_paso_libre_SE_a_D6` | Paso libre mínimo `>= 0.90 m` entre Puerta SE y D6 | ✅ PASS | Ancho mín. **`0.90 m`**, **`0`** bloqueos |
| `V07_pbr_texturas_y_peso` | `BSDF_PRINCIPLED`, 0 WebP, `<= 2048 px`, colorespace, 100% empaquetadas, 0 dup SHA-256, `< 220 MB` | ✅ PASS | **`144.43 MiB`** (base **`61.41 MiB`**), `272` imágenes empaquetadas, `0` fallos |
| `V08_append_limpio_int_a_000` | `append` limpio simulando `INT_A` en escena vacía `(0, 0, 0)` | ✅ PASS | `108` arq / `395` int / `21` cam, `0` sin empaquetar |
| `V09_camaras_qa_y_linea_vista` | 9 cámaras QA presentes y línea de vista `>= 0.60 m` | ✅ PASS | `9/9` cámaras despejadas |

---

## 4. QA Visual Local (Cycles CPU `854×480`, `18 spp`, `noise_threshold = 0.06`, OIDN)

Fuente: `renders/trabajo/M5_qa/qa_render_summary.json` — **Tiempo total (9 vistas): `356.63 s`**.

| # | Archivo PNG | Cámara | Tiempo | Tamaño | Estado |
| :-: | :--- | :--- | :---: | :---: | :---: |
| 01 | `01_general_desde_puerta_se.png` | `CAM_M5_QA_01_General_Puerta_SE` | `42.95 s` | `606.5 KB` | ✅ Aprobada (QA 480p) |
| 02 | `02_consolas_radar_y_muro_inac_iuac.png` | `CAM_M5_QA_02_Consolas_y_Muro_INAC` | `41.98 s` | `595.6 KB` | ✅ Aprobada (QA 480p) |
| 03 | `03_primer_plano_radar_svbc_y_vccs.png` | `CAM_M5_QA_03_PrimerPlano_Radar_VCCS` | `35.85 s` | `611.6 KB` | ✅ Aprobada (QA 480p) |
| 04 | `04_vista_instructor_hacia_consolas.png` | `CAM_M5_QA_04_Instructor_Hacia_Consolas` | `44.66 s` | `633.5 KB` | ✅ Aprobada (QA 480p) |
| 05 | `05_muro_oeste_ventana_sellada_inac.png` | `CAM_M5_QA_05_Muro_Oeste_Ventana_Sellada` | `42.09 s` | `542.1 KB` | ✅ Aprobada (QA 480p) |
| 06 | `06_esquina_rack42u_ac_evaluadores_se.png` | `CAM_M5_QA_06_Rack42U_AC_PuertaSE` | `42.93 s` | `577.7 KB` | ✅ Aprobada (QA 480p) |
| 07 | `07_muro_este_pantalla_tma_pizarra_vor.png` | `CAM_M5_QA_07_Muro_Este_TMA_Pizarra` | `43.70 s` | `591.6 KB` | ✅ Aprobada (QA 480p) |
| 08 | `08_techo_acustico_led_y_salida_d6.png` | `CAM_M5_QA_08_Techo_LED_y_Salida_D6` | `42.04 s` | `585.0 KB` | ✅ Aprobada (QA 480p) |
| 09 | `09_cenital_planta_distribucion.png` | `CAM_M5_QA_09_Cenital_Planta` | `20.43 s` | `503.0 KB` | ✅ Aprobada (QA 480p; `sensor_fit=VERTICAL`, `ortho_scale=6.45`, planta completa sin recortes) |

> **Nota de producción:** Las vistas anteriores se renderizaron en `854×480` únicamente como override en memoria para iteración rápida en CPU. `escena_app_simulador_m5.blend` conserva su resolución nativa `1920×1080 @ 100%` y texturas hasta `2048 px`, listo para renderizado final `1080p` / `4K` una vez aprobado el diseño.

---

## 5. Fuentes de Activos 3D y Cartografía Oficial (`0 WebP`, `<= 2048 px`)

### Modelos 3D reales y materiales PBR (`descargar_assets_m5.py`)
- **BlenderKit (`is_free:true`, 21 modelos):** `bk_atc_chair` (`0a3ef22a...`), `bk_eval_chair` (`5bc6c900...` cuero negro/cromo), `bk_chair_instructor` (`5d54f3aa...`), `bk_inst_desk` (`9c56be9b...`), `bk_dual_monitor_arm` (`da0b27a7...`), `bk_whiteboard` (`419a849f...`), `bk_marker` (`ad1aa25b...`), `bk_exit_sign` (`48e09ace...`, retirado en la vista por duplicidad con el letrero verde D6), `bk_lectern_mic` (`52e45ca4...`, micrófono cuello de ganso `televic.004`), `bk_desk_lamp` (`a65e7882...`), `bk_monitor_27` (`e03ac19c...`), `bk_dell_monitor` (`a89acc61...`), `bk_kb_mouse` (`5c4b5e9a...`), `bk_headset_stand` (`16e04b0a...`), `bk_ipad_stand` (`8f15145b...`), `bk_yealink_phone` (`9a818aa3...`), `bk_ac_split` (`1e05bc05...`), `bk_smoke_detector` (`20e0256b...`), `bk_tv_wall` (`ad2a1b9a...`), `bk_door_lever` (`13d41a22...`), `bk_coffee_mug` (`d1613979...`).
- **Poly Haven CC0 (3 modelos, glTF 1K):** `korean_fire_extinguisher_01`, `binder_notebook`, `clipboard`.
- **Google Drive proyecto (2 modelos + logo oficial):** `trash_bin_office.blend` (`1GEvnrie1pQUAu73agsAjIk1OHTWYqGL3`), `folder_documents.glb` (`1cYfPP2aNZc-MpcK6rUt2P37QT5sq_Mhw`, convertido a `_b36.glb` sin WebP), `logo_inac_500px.png` (`1Md_xqTc7pki4DS6Mu1DD32YzChlp2UxA`).
- **ambientCG CC0 (5 sets PBR JPG 1K–2K):** `Plaster001` (2K), `Metal049A` (1K), `Metal046B` (1K), `Plastic012A` (1K), `Fabric082A` (1K).

### Cartografía oficial convertida desde PDF (`generar_texturas_app_m5.py`)
- **`m5_mapa_aip_venezuela.png`** (`2048×1942 px`, `2155.8 KB`): rasterizado con `pdftocairo` desde `Venezuela_lower_airspace_chart_(2020).pdf` (respaldo en `escenas/assets/textures/m5_app/refs/Venezuela_lower_airspace_chart_2020.pdf`), montado **1:1 (`1.983 × 1.880 m`)** en el **muro Este**.
- **`m5_cartelera_tma_barcelona.png`** (`2048×1443 px`, `1247.7 KB`): rasterizado con `pdftocairo` desde `pdf-carta-de-area-tma-barcelona-2023_compress.pdf` (respaldo en `escenas/assets/textures/m5_app/refs/carta_area_tma_barcelona_2023.pdf`), montado **1:1 (`2.214 × 1.560 m`)** en el **muro Sur**.
- Pantallas radar SVBC (`m5_radar_ppi_app1..3.png`, `2048×1440 px`), pantallas superiores EFS/METAR/STAR (`1920×1080 px`), VCCS (`1280×800 px`), situación aérea TMA 70" (`2048×1152 px`), pizarra VOR (`2048×1360 px`), señalización y mapas PBR de porcelanato/plafón (`<= 2048 px`, `0 WebP`).

---

## 6. Respaldo en Google Drive (`Planos IUAC`: `1D8zPVVr6UeqOEde79PSjfuVcqngWub9c`)

| Recurso | Carpeta Drive | Drive File / Folder ID |
| :--- | :--- | :--- |
| Carpeta `M5_simulador_app_piso2` | `escenas/trabajo` (`1pIPqwk5oUVZyz7GWoo2RKqaU51NT0-Co`) | `1-P7Ct2QlrdIBdvulidVblW9Xi4QfjxNv` |
| `escena_app_simulador_m5.blend` (`144.43 MiB`) | `escenas/trabajo/M5_simulador_app_piso2` | `12mprtM_kDy2TRG2M1lNRY__6O8TmySWE` |
| `base_clonada_app_piso2.blend` (`61.41 MiB`) | `escenas/trabajo/M5_simulador_app_piso2` | `1Y22E21m3LvqLDbl7tQZ0neMUhUXhDxJ5` |
| `excluded_objects_m5.json` | `escenas/trabajo/M5_simulador_app_piso2` | `1HzxoJqJhDbq9889aFfznXhv_SLiWOdVe` |
| Carpeta `M5_Simulador_APP_Piso2` | `04_Trabajo en equipo` (`1Qygwxyb1z9mYstiosS3p4WzLI9dGulSw`) | `1pwJGFY46RQ_TIDeNRRZax1iTAiMzQEYD` |
| `reporte_m5.md` | `04_Trabajo en equipo/M5_Simulador_APP_Piso2` | `1PlvR164cq3rO4EyoMNEyJI288Am2R3rL` |
| Carpeta `m5_simulador_app_piso2` (6 `.py`) | `scripts/modulos` (`1umeaZqnq3yJIrrf2I4rnVGu9Ynd3xwIw`) | `1hDqRds1wSWWmrkWHGl6cJgDGOCVUqLQC` |
| Carpeta `M5_qa` (9 PNG + 2 JSON) | `renders/trabajo` (`1T_ffESlk-tlOLyJh9iuyJHpWle0Kr-Ie`) | `1p5oO12w6GSJ1kZx7fDPkluAmMD2UoZ3M` |
| `verificacion_m5.json` | `renders/trabajo/M5_qa` | `1N6ecrVwK1KyNEag6Q7MyjQaBKRrHrFi2` |
| `qa_render_summary.json` | `renders/trabajo/M5_qa` | `1r4D37JzLYSTmKpk6RQ0Ssk08ZsMNLH6Z` |

### Scripts reproducibles incluidos (`scripts/modulos/m5_simulador_app_piso2/`)
- `extraer_base_app_m5.py` — Extracción solo lectura desde `escena_fachada_360.blend`
- `descargar_assets_m5.py` — Descarga BlenderKit / Poly Haven / ambientCG / Drive (`0 WebP`)
- `generar_texturas_app_m5.py` — Conversión PDF oficial -> PNG + texturas técnicas radar/VCCS/PBR
- `construir_app_m5.py` — Construcción completa de reforma, equipamiento, iluminación y 9 cámaras QA
- `verificar_m5.py` — Suite automática `V01..V09` (`9/9 PASS`)
- `qa_render_m5.py` — Render local Cycles CPU (`854×480` en memoria, 1 cámara por subproceso)
