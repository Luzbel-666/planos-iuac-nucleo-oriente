# Reporte Técnico de Empalme — Módulo M1 (`Ensamblaje Integral Edificio IUAC`)

- **Módulo:** `M1` — Ensamblaje Integral Edificio IUAC dentro de `escena_fachada_360.blend`
- **Rama Git:** `mod/m1-ensamblaje-edificio`
- **Responsable:** `seal beal`
- **Blender estricto:** `3.6.23 LTS`
- **Escena base (solo lectura):** `escenas/escena_fachada_360.blend`
- **Escena entregable (Google Drive):** `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend`
  - **Drive File ID:** `1e3fOYUKs_F2HpVyVNY10lt9sVK-2caP7`
  - **Drive Carpeta M1:** `1eQH2n3F4efs8v19TETsd8x6w9TfYSxcc`
  - **Tamaño empaquetado + comprimido (optimizado a 2K):** **`740,098,903` bytes (`705.81 MiB`)**, **MD5 `cbb67088ee5c038f5abb92cd3249b060`** *(reducción de **`-546.62 MiB` / `-43.6%`** desde `1,313,265,476` bytes = `1,252.43 MiB` base Ciclo 14; meta `< 750 MB` superada)*
  - **Texturas empaquetadas (`optimize_textures_2k.py`):** `1,209` imágenes empaquetadas bajadas de `1,069.87 MB` (`71 > 2048 px` = `533.69 MB`, tras deduplicación SHA-256 previa de `152` copias = `158.79 MB`) a **`512.54 MB`** (`216.0s`, `repacked=671`, `resized=70`, Normal/alfa real/logos/texto/pantallas/pequeñas `<=32 KB` en PNG comprimido `compress_level=9`, Base Color opacos `sRGB` y Roughness/Metallic/AO opacos `Non-Color` en JPEG `q=92`, float/HDR/EXR intactos `skip_hdr_exr=15`, `0` sin empaquetar, `0` rotas, `0` duplicados en el mismo colorspace `V09`, separación `sRGB` vs `Non-Color` preservada al `100%`)
  - **Activos 3D reales integrados:** `20` modelos BlenderKit (free) / Poly Haven (CC0) normalizados en Blender `3.6.23 LTS` dentro de `escenas/assets/models/m1_ensamblaje/` (`manifest_assets_reales_m1.json`, `46 MB`), más reuso de `Escritorio_Docente_Aula` y `PA_Tpl_Pupitre_grey` de `planta_alta_colab.blend`
  - **Optimización de RAM (`optimize_scene_memory_lossless` + `optimize_textures_2k`):** consolidación de plantillas de vehículos (`sedan`/`suv` con `ShaderNodeAttribute(INSTANCER, "m1_paint_color")`), consolidación de `8` plantillas `.001`, deduplicación de mallas idénticas, `SUBSURF.levels = 0` (solo viewport; `render_levels` intacto), liberación inmediata `buffers_free()`/`gc.collect()` contra fuga `ImBuf` y limpieza de drivers inválidos / avisos `Auto Smooth` → apertura en frío bajada de **`3,908.7 MiB VmPeak`** (`4,002,552 kB`, `VmRSS = 3,075,152 kB`) a **`3,486.7 MiB VmPeak (3.41 GiB)`** (`3,570,428 kB`, **`-422.0 MiB`**, `VmRSS = 2,491,500 kB`, `0` errores)
  - **Resolución nativa y política de iteración QA (`Cycles CPU local`, sin Colab T4):** `.blend` nativo **`1920 × 1080`** y texturas **2K** (`Filmic`, `10` cámaras `Cam_M1_QA_*` + `19` vistas interiores `Cam_M1_INT_11..29` + `28` vistas PB `Cam_M1_PB_30..57` en `qa_render_m1.py`, `57` vistas totales); iteraciones rápidas de `render_qa_cpu_local.py` en **Cycles CPU local a `854 × 480 / 18 spp` (`noise_threshold = 0.06`, `OPENIMAGEDENOISE`, `use_persistent_data = False`, `1` cámara/subproceso)** aplicado solo en memoria (`pa_14`/`pa_15`/`qa_03` en `1280 × 720 / 28 spp`, `pa_10` y `pb_01..pb_28` `28/28` en `854 × 480 / 18 spp`; `render_request.json` neutralizado `request_id: ""`).

---

## 1. Colecciones Creadas en la Escena Entregable

Únicamente se agregaron las 4 colecciones autorizadas para `M1` (cero colecciones plantilla `*_Tpl_*` o `*_Templates` enlazadas a la escena):

| Colección | Objetos | Propósito |
| --- | ---: | --- |
| `M1_PB_Ala_Este_Integrada` | 3,551 | Planta Baja Ala Este reconciliada (Recepción desplazada, Vano 0 despejado, traslación en mundo `_translate_hierarchy_world`, fachada Sur/Este ajustadas) |
| `M1_PA_Planta_Alta_Integrada` | 1,016 | Reconstrucción fotogramétrica 1:1 de las 11 salas de Planta Alta dentro de las 7 cavidades (`PA1`..`PA6`) mediante `scripts/modulos/m1_ensamblaje_edificio/pa_rooms/` con activos reales BlenderKit/Poly Haven y cero colisiones AABB |
| `M1_Piso2_APP_Integrado` | 33 | Completado fiel de Piso 2 (`INT-7`: Zona 6 Baño P2 hacia muro Oeste con sanitarios BlenderKit reales, Zona 8 Sala APP histórica con silla giratoria + cajas reales y Zona 9 Mirador semicircular) bajo `Z = 11.40` |
| `M1_Empalmes_y_Huecos` | 19+ | `9` umbrales/juntas arquitectónicas, `10` cámaras QA (`Cam_M1_QA_01`..`10`) y acabados Oeste PA (`M1_Int3B_*` / `M1_Int4_*` / puerta exterior gris) |

---

## 2. Deltas `(ΔX, ΔY, ΔZ)` Aplicados y Reconciliación Geométrica

### 2.1 Planta Baja Ala Este (`escena_ala_este_planta_baja.blend` → `M1_PB_Ala_Este_Integrada`)

| Subconjunto / Ajuste PB | ΔX (m) | ΔY (m) | ΔZ (m) | Tratamiento aplicado |
| --- | ---: | ---: | ---: | --- |
| Base general PB Ala Este | `0.00` | `0.00` | `0.00` | Alineación 1:1 en `X[-3.075, 29.20]`, `Y[0.37, 36.925]` |
| `Recepcion_Principal_Nueva` y `Logos_Recepcion_3D` | `+3.55` | `0.00` | `0.00` | Reubicada al este del `Pasaje / Vano 0`, centrada tras `IUAC_Ventanal_Izq` (`X[3.62, 8.66]`, `Y[0.60, 4.42]`) vía `_translate_hierarchy_world` |
| `RecP_Maceta_Concreto`, `RecP_Planta_Ficus` y remates `RecP_*` | `+3.55` | `+0.40` | `0.00` | Despejada del vidrio Sur (`Y = 0.44`); `RecP_Cove_LED_Izq` y `RecP_Estuco_Der_Fondo` trasladados en mundo sin aplastamiento |
| Decoración/Banderas/Pizarra Sur (`Bandera_*`, `Mobiliario_flag_*`, `Mobiliario_whiteboard_004`) | `0.00` | `+0.52` | `0.00` | Retraídas dentro de loggia/aulas `Y >= 0.60` desplazando vértices en mundo incluso con padres `hide_viewport=True` (`Mesh_2977..2984` íntegros) |
| `Escritorio_Oficina_Ejecutivo_006_Inst` | `0.00` | `+0.15` | `0.00` | Holgura interior Sur |
| `DirAcad_Cuadro_Mapa_Venezuela_Mesh` | Reubicado | `→ (11.88, 2.60, 2.00)` | rot `-90° Z` | Reubicado en tabique interior Este de Dirección Académica |
| Aula Juliett muro Este (`Mesh_653..654`, `Mesh_1126`, `Mobiliario_whiteboard_007` / `Mesh_4017..4019`, `Silla_Docente_008`, `Escritorio_008`) | `-0.82` | `0.00` | `0.00` | Alineado al paño interior del muro Este (`X <= 29.20`, pizarra con rotación `180° Z` trasladada sin aplastar; `Mesh_655` excluido) |
| Frente Sur (`Mesh_456`, `Mesh_457`, `Mesh_3631`) | Recorte `X < 13.40` | `+0.445` (`Y[0.37, 0.52]`) | `0.00` | Removido tramo sobre Loggia; `Mesh_458` excluido |
| Clamps globales | `Vano 0` / `X<=29.20` | `Y>=0.60` Loggia / `>=0.37` Sur | `Z<=4.30` dob. alt / `<=3.70` | Vano 0 libre; `380` objetos exteriores/storefront/cámaras/Luces sol excluidos; `2` texturas rotas limpiadas |

### 2.2 Planta Alta por Cavidades y Reconstrucción Fotogramétrica (`pa_rooms/` → `M1_PA_Planta_Alta_Integrada`)

Las 11 salas cerradas de Planta Alta fueron reconstruidas 1:1 mediante los módulos fotogramétricos en `scripts/modulos/m1_ensamblaje_edificio/pa_rooms/` con activos reales BlenderKit/Poly Haven y plantillas reales (`1,016` objetos totales etiquetados por `m1_room`, `0` colisiones AABB, `0` objetos con estuco azul interior y `0` leakers de pasillo), elevando la cara superior de los pisos `PA1..PA6` sobre `PB_Azotea_Guardia_Central_Alta` (`Z = 4.450 m`) / `Piso2_Base_Bloque` sin Z-fighting (con redistribución Ciclo 14 y rediseño 4 puestos Ciclo 14b de `PA2`/`PA3` Oeste):

| Cavidad | Sector (`m1_room`) | Origen Local `X × Y × Z` | Destino `Fachada 360` `X × Y × Z` | Δ Centro `(ΔX, ΔY, ΔZ)` | Escala `SX × SY` (base) | Objetos |
| --- | --- | --- | --- | --- | --- | ---: |
| `PA1` | Alfa (`69`), Pasillo AB (`110`), Bravo (`65`) | `[-13.95, -0.15] × [-8.00, -3.15] × [0, 3.20]` | `[-19.75, -6.58] × [-1.22, 2.13] × [4.462, 7.65]` | `(-6.115, +6.030, +4.462)` | `0.9543 × 0.6907` | 244 |
| `PA2` | Jefatura (`72`) + Baño Uso Múltiple (`73`) | `[-20.00, -14.45] × [-5.80, -3.15] × [0, 3.20]` | `[-26.40, -21.35] × [0.56, 2.68] × [4.462, 7.412]` | `(-6.650, +6.095, +4.462)` | `0.910 × 0.800` | 145 |
| `PA3` | Coordinación (`114`) + Zona Noroeste (`49`) | `[-20.00, -15.50] × [0.00, 13.00] × [0, 3.20]` | `[-27.80, -23.72] × [4.65, 19.38] × [4.462, 8.020]` | `(-8.010, +5.515, +4.462)` | `0.884 × 1.133` | 163 |
| `PA4` | Aula Charlie (`+ acceso INT-3A`) | `[3.00, 9.40] × [0.00, 3.60] × [0, 3.20]` | `[-2.00, 4.34] × [5.02, 8.14] × [4.462, 7.75]` | `(-5.030, +4.780, +4.462)` | `0.9906 × 0.8667` | 89 |
| `PA5A` | Depósitos 1 y 2 (`depositos`) | `[3.00, 7.30] × [10.15, 15.55] × [0, 3.20]` | `[-3.60, -0.05] × [19.45, 23.15] × [4.620, 7.10]` | `(-6.975, +8.450, +4.620)` | `0.8256 × 0.6852` | 109 |
| `PA5B` | Aula Delta (`delta`) | `[3.00, 6.70] × [19.05, 23.00] × [0, 3.20]` | `[-5.45, -1.75] × [27.48, 31.43] × [4.620, 7.75]` | `(-8.450, +8.430, +4.620)` | `1.0000 × 1.0000` | 89 |
| `PA6` | Aula Eco Principal y Anexo (`eco`, tabique `X=-13.22`) | `[-14.00, 0.00] × [17.90, 23.00] × [0, 3.20]` | `[-19.92, -6.44] × [25.86, 30.34] × [4.620, 7.68]` | `(-6.180, +7.650, +4.620)` | `0.9629 × 0.8784` | 177 |

### 2.3 Tallado de Envolventes en `escena_fachada_360.blend`

Se aplicó descomposición booleana exacta de cuboides (`carve_box_from_mesh`) y booleana exacta (`carve_bool_exact`) preservando UVs, normales e índices de material exterior en:
- `PA_Espina_Central` (cavidad `PA4` + recorte inferior `(-5.84, -0.28, 0.55, 4.12, 4.18, 4.27)` sobre `Int1_HallPB`), `PA_Espina_Este_Norte_Charlie`, `PA_Este_Aula_Charlie_Cuerpo`.
- `PB_Losa_Cubierta_Principal`: sustracción `(-5.84, 0.00, 0.20, 4.12, 3.35, 3.85)` liberando el cielo raso real de `Int1_HallPB` (`Z = 4.26 m`), junto con alzado de `Int2_Fascia_Llegada_Bot` a `Y >= 0.55`, `Z[4.260, 4.295]`.
- `PA_Charlie_Transicion_Talud`: sustracción `(-5.98, -3.93, 8.35, 9.45, 4.40, 7.22)` liberando el paso continuo de `Pasillo 12 / INT-5A`.
- `Piso2_Base_Bloque` (cavidad `PA5A`), `PA_Bloque_GNB_Norte` (cavidad `PA3`), `PA_Airside_Aula_Eco` (`PA6` + 4 vanos Norte/Sur), `Torre_Antigua_Nucleo_Int` (`PA5B`, garganta Delta y Baño P2).
- Vanos de puertas interiores: `Int7_PasilloP2_MuroO` (Baño P2), `Int5A_P12_MuroN_Fondo` (`PA5B`), `Int4_GNB_Muro_O_*` (Zona Noroeste) e `Int4_GNB_Muro_N_*` preservando visibles `Int4_GNB_Puerta_Fondo_*`.
- `PA_Bloque_Curvo_Oeste` y torre curva: reconstruido y ampliado a `X[-27.95, -23.35], Y[0.52, 8.80]`, tallado booleano exacto (`7` sustracciones cubriendo Coordinación + 3 nichos hasta `X=-27.925`, extensión `Int3B_Pasillo` + puerta exterior gris `X=-27.80` entreabierta `12°` y Jefatura en esquina SO) + reconciliación de torre curva (`24` cascarones / `800` caras pintadas a `Pared_Estuco_Azul_Aviacion` + `10` entrecalles alineadas a `Z=7.35 / 8.25 m`) + barandal frontal PB unificado en `Rojo_Oxido_Metal_2026`.
- `PA_Bloque_Retranqueado_Oeste`: `2` cortes booleanos exactos para ventana Sur de `4. Baño` (alineada a `PA_Ventana_Jefatura_1`, derrames `Y>=0.405`) y cobertura del vestíbulo `INT-4`.

---

## 3. Completado Piso 2 (`M1_Piso2_APP_Integrado`, `Z < 11.40 m`)

Reconciliado estrictamente contra el Banco de Fotos (`Area APP`, `VID02`) y `03_Recursos y Scripts/Scripts/exportar_lamina_piso2.py`:
- **Zona 6 (`Baño P2`, `[-5.78, -3.58] × [25.84, 27.16] × [7.98, 10.76]`):** Piso cerámico beige, zócalo cerámico + pared blanca superior, cielo raso con luminaria LED (`65W`); puerta `Int7_Puerta_Bano_P2_Hoja` con apertura hacia adentro (`+32°`, `max_x <= -3.52`) y sanitarios reales BlenderKit adosados al muro Oeste/Sur (`bk_toilet_p2` taza + tanque, `bk_pedestal_sink` blanqueado porcelana y `bk_toilet_paper` horizontal al ras del muro Sur).
- **Zona 8 (`Sala APP`):** Sin hojas inventadas en puertas (acceso APP y D6 abiertas con muros de corcho). Mobiliario histórico real del Banco de Fotos: **bastidor inclinado de madera al Este del casillero 4×8 (`X[-2.00, -1.15]`, despejando `Int7_APP_Casillero_4x8_Marco_Caido`)** y **silla giratoria real (`bk_office_swivel_chair`) con 2 cajas de cartón reales apiladas (`ph_cardboard_box_01` + `bk_cardboard_box_02`)** + luz fill `90W`.
- **Zona 9 (`Mirador`):** Exclusivamente la **losa semicircular terracota y barandal curvo rojo originales (`Piso2_Mirador_Losa` / `Piso2_Mirador_Barandal`, centro `(-2.90, 34.45)`, radios `2.95 × 3.55 m`)**, más el umbral metálico `M1_P2_Mirador_Umbral_D6`.

---

## 4. Frontera con M2 (Cabina TWR Piso 3)

- **Eliminados permanentemente (`14` objetos):** todos los `Tmp_TWR_*` (`Bahia_Tiras`, `Consola_*`, `Monitor_1..3`, `Pantalla_1..3`, `Silla_*`) de `07_Respaldo_Interior_Temporal`.
- **Ocultados (`14` respaldos/fondos ciegos):** `Tmp_Respaldo_Loggia_IUAC`, `Tmp_Respaldo_PA_Central`, `Tmp_Respaldo_PA_Airside`, `Tmp_Respaldo_Airside`, `PA_Central_Trasero`, `PA_Central_Vent_Fondo_1..5` y `Int3B_MuroS_VanoFondo_1..4`.
- **Verificación en caja TWR `[-5.03, -1.07] × [28.37, 32.28] × [13.18, 15.88]`:** `0` intrusiones desde colecciones `M1_*`, `0` objetos `M1` con `Z >= 13.10`, y `41` elementos estructurales `Piso3_*`/`TWR_*` preservados intactos para `M2`.

---

## 5. Resultados de Verificación Headless (`verificar_m1.py` — `20/20 PASS`)

| ID | Verificación | Resultado | Evidencia clave verificada (`verificar_m1.py`) |
| --- | --- | :---: | --- |
| `V01` | Blender 3.6.23 y colecciones `M1_*` / sin `*_Tpl_*` | **PASS** | `4` colecciones `M1_*` presentes, `0` plantillas enlazadas |
| `V02` | Frontera TWR / M2 limpia | **PASS** | `0` `Tmp_TWR_*`, `0` intrusiones TWR, `0` objetos M1 con `Z >= 13.10`, `41` objetos `Piso3/TWR` preservados |
| `V03` | Respaldos temporales y vanos ciegos ocultos | **PASS** | `14/14` ocultos en viewport y render |
| `V04` | Límites PB Ala Este y anti-aplastamiento | **PASS** | `3,551` objetos PB, `0` errores en Vano 0 / Loggia Sur / Juliett Este / Recepción y `0` aplastamientos |
| `V05` | 7 cavidades PA, escala, anti-duplicados y Z pisos | **PASS** | `PA1(244) PA2(145) PA3(163) PA4(89) PA5A(109) PA5B(89) PA6(177)`; `0` duplicados; `0` pisos con Z-fighting; `0` `bad_instance_scales` |
| `V06` | Integridad envolventes talladas, torre curva, Oeste PA y raycast | **PASS** | `8` envolventes intactas exteriormente, `9/9` pasos libres, `0` caras blancas en torre curva, `entrecalles` alineadas (`7.35/8.25 m`), zona Oeste PA íntegra (`Int3B` vanos `>=6.75 m`, sin `CornerReturn_SE`, `Fascia_N >= 7.22 m` y raycasts `Int3B_Pasillo_Piso` / `M1_Int4_Vestibulo_Fascia_N_Int`) |
| `V07` | Piso 2 fiel (Mirador curvo, Baño Oeste/adentro, APP) | **PASS** | `33` objetos; `0` prefijos prohibidos; `0` vértices fuera del Mirador curvo; WC/lavamanos/portapapel realistas; `0` colisiones |
| `V08` | Escaleras `INT-2` (`77`) / `INT-6` (`45`) y `9` umbrales | **PASS** | `0` intrusiones en cajas de escalera, `9` umbrales presentes |
| `V09` | PBR `BSDF_PRINCIPLED`, pack 100% y deduplicación 2K | **PASS** | `1,209` imágenes empaquetadas (`512.54 MB` tras `optimize_textures_2k.py`, `0` sin empaquetar, `0` rotas, `0` duplicados en mismo colorspace) |
| `V10` | `10` cámaras QA M1 y raycast línea de vista `>= 0.70 m` | **PASS** | `10` cámaras `1920 × 1080` activas, `0` bloqueos `< 0.70 m` |
| `V11` | Cobertura fotogramétrica PA (`pa_rooms/`), etiquetas y sufijos | **PASS** | `11/11` salas PA cubiertas (`1,016` objs), `0` etiquetas `m1_room` faltantes, `0` sufijos `.00N`, `0` techos con retícula duplicada (`double_grid_ceilings=[]`) |
| `V12` | Tolerancia AABB `0` colisiones en las `11` salas PA | **PASS** | `0` colisiones intra-sala y `0` solapamientos estructurales cruzados |
| `V13` | Cero estuco azul exterior visible dentro de PA | **PASS** | `0` objetos PA con material azul exterior y `0` impactos de estuco azul interior en sondas raycast |
| `V14` | Depósitos sin racks prohibidos y umbrales de shader | **PASS** | `109` objs; `0` racks ni nombres `"estante"`; `0` errores shader; cielorraso oscuro `Oscuro_Dep1` presente |
| `V15` | Aula Eco tabique madera laminada, puerta y gabinete amarillo | **PASS** | `177` objs; `Eco_MuroDiv` en madera laminada `Puerta_BK_Madera_2K` + `12` molduras nogal `Eco_PA6_DivMad_*`, `Eco_Puerta_Div_Hoja` abierta, `Eco_PA6_GabAmarillo`, puertas nogal + `bk_door_lever` y `21` pupitres |
| `V16` | Aula Charlie rodapié rojo, 3 ventanas ciegas `2×2` y pupitres | **PASS** | `89` objs; rodapié rojo (`Rojo_Charlie`), `Escritorio_Docente_Aula`, `bk_electrical_panel`, `3` ventanas ciegas `2×2` y `20` pupitres |
| `V17` | Aula Delta nicho Este real, carta aeronáutica, bajante y pupitres | **PASS** | `89` objs; nicho Este, `bk_electrical_panel` Este + `bk_wall_outlet` Sur, carta aeronáutica, bajante PVC y `11` pupitres |
| `V18` | PA1 Alfa, Pasillo AB y Bravo completos | **PASS** | Alfa (`69` objs, `16` pupitres), Bravo (`65` objs, `bk_electrical_panel`, `18` pupitres), Pasillo AB (`110` objs, ventilador `bk_electric_fan`, `2` dispensadores, cortina y pizarra trípode) |
| `V19` | PA2 Jefatura y Baño Uso Múltiple detallados | **PASS** | Jefatura (`72` objs, cartera `bk_leather_handbag`, mochila `bk_backpack_black`, tablero + toma reales); Baño (`73` objs, `bk_shower_mixer`, `PA2_Bano_Cortina_Sur` translúcida, WC, lavamanos, urinario) |
| `V20` | PA3 Coordinación, Zona NW y 19 cámaras interiores despejadas | **PASS** | Coordinación (`114` objs, `4` escritorios/`4` sillas, `Divisor_W/E`, `Pizarra_E`, núcleo Norte, `CanalPiso_2O/2E`), Zona NW (`49` objs), `19/19` líneas de vista `>= 0.70 m` |

---

## 6. Resultados de QA Visual Multi-Cámara (Cycles CPU Local: `1280×720` base + `854×480` Ciclo 14b)

- **Política de render QA (`Cycles CPU local`, sin Colab T4):** las iteraciones rápidas se renderizan directo en Cycles CPU local mediante `scripts/modulos/m1_ensamblaje_edificio/render_qa_cpu_local.py` a **`854 × 480` (`480p`, 16:9), `18 spp` (`16–20 spp`), `noise_threshold = 0.06`, `OPENIMAGEDENOISE`, `use_persistent_data = False`, `1` cámara/subproceso**, aplicado solo en memoria sin modificar la resolución nativa (`1920 × 1080`) ni texturas 2K del `.blend` (reservando `1080p`/`4K` para la aprobación final; las vistas de línea base permanecen en `1280 × 720` y `renders/trabajo/M1_qa/render_request.json` sigue neutralizado `request_id: ""`, `1T3BRB4DwAjuXHbH-Wfksezy2ZiNweyPi`).
- **Vistas QA de ensamblaje y fachadas (`10/10 APROBADAS` a `1280 × 720`, `03` actualizada tras Ciclo 14b):** guardadas junto con `qa_render_summary.json` en `renders/trabajo/M1_qa/`:

| Vista | Archivo PNG | Cámara QA | Tamaño | Estado | Hallazgo visual confirmado (`1280 × 720`) |
| :---: | --- | --- | ---: | :---: | --- |
| `01` | `qa_01_corte_isometrico.png` | `Cam_M1_QA_01_Corte_Isometrico` | `1,502.5 KB` | **APROBADA** | Corte integral limpio sin restos ni intrusiones; torre curva azul con doble entrecalle alineada, PB Ala Este abierta, PA reconstruida, Piso 2 curvo y Cabina TWR despejada |
| `02` | `qa_02_seccion_pb_ala_este.png` | `Cam_M1_QA_02_Seccion_PB_AlaEste` | `1,363.9 KB` | **APROBADA** | `cutaway_pb` limpio: cero frisos, pretiles ni bajantes flotando sobre PB; pizarra Juliett e interiores íntegros |
| `03` | `qa_03_seccion_pa_cavidades.png` | `Cam_M1_QA_03_Seccion_PA_Cavidades` | `1,406.0 KB` | **APROBADA** | Torre curva azul + doble entrecalle alineada (`7.35/8.25 m`), barandal frontal rojo óxido unificado, zona Oeste (`PA2`/`PA3`/`INT-4`) y fascia exterior `M1_Int4_Vestibulo_Fascia_N` limpias |
| `04` | `qa_04_escalera_curva_int2_pa.png` | `Cam_M1_QA_04_Escalera_Curva_INT2_PA` | `1,301.1 KB` | **APROBADA** | Techo Hall PB elevado limpiamente (`Z = 4.26 m`) con sofito blanco, foco empotrado, emblema IUAC y tuberías al ras del parapeto |
| `05` | `qa_05_escalera_ojo_buey_p2_app.png` | `Cam_M1_QA_05_Escalera_OjoBuey_P2_APP` | `1,185.4 KB` | **APROBADA** | Escalera Ojo de Buey con reja roja, muro descascarado y vano abierto hacia Sala APP y casillero 4×8 |
| `06` | `qa_06_piso2_app_bano_mirador.png` | `Cam_M1_QA_06_Piso2_APP_Bano_Mirador` | `1,433.4 KB` | **APROBADA** | Mirador semicircular fiel al barandal y losa terracota sin salientes rectangulares; silla con cajas reales BlenderKit/Poly Haven y sanitarios P2 al Oeste |
| `07` | `qa_07_fachada_sur_landside.png` | `Cam_M1_QA_07_Fachada_Sur_Landside` | `1,276.4 KB` | **APROBADA** | Fachada Sur Landside sin obstrucción, torre curva azul + entrecalles limpias, barandal rojo óxido unificado, Vano 0 libre y TWR limpia |
| `08` | `qa_08_fachada_airside_oeste.png` | `Cam_M1_QA_08_Fachada_Airside_Oeste` | `1,248.0 KB` | **APROBADA** | Fachada Airside Oeste con torre semicircular limpia del Mirador D6 abierto, zona PA Oeste sin intrusiones y Cabina TWR despejada |
| `09` | `qa_09_cabina_twr_limpia_m2.png` | `Cam_M1_QA_09_Cabina_TWR_Limpia_M2` | `1,106.2 KB` | **APROBADA** | Cabina TWR Piso 3 completamente despejada (`0` objetos `Tmp_TWR_*`), puerta de acceso y vista de pista intactas para `M2` |
| `10` | `qa_10_detalle_loggia_vano0_este.png` | `Cam_M1_QA_10_Detalle_Loggia_Vano0_Este` | `1,543.7 KB` | **APROBADA** | Torre curva vidriada intacta a la izquierda, Pasaje / Vano 0 abierto, columnas, jardineras y puertas INAC/IUAC nítidas |

### 6.1 Galería Interior de Aulas y Zonas Cerradas (Planta Alta y Piso 2 — `19/19 APROBADAS`, `720p` base + `480p` en iteración Ciclo 14b)

| Vista | Archivo PNG | Sala / Zona cerrada | Tamaño | Estado | Detalle interior verificado (`1280×720` base / `854×480` Ciclo 14b) |
| :---: | --- | --- | ---: | :---: | --- |
| `11` | `pa_01_aula_alfa.png` | `PA1` — Aula Alfa | `1,196.0 KB` | **APROBADA** | Cielo raso modular limpio (sin doble retícula), split A/C, cortinas verticales azules, pizarra, TV mural, manija `bk_door_lever` en puerta y 16 pupitres |
| `12` | `pa_02_aula_bravo.png` | `PA1` — Aula Bravo | `1,217.5 KB` | **APROBADA** | Cielo raso modular blanco limpio, tablero eléctrico real `bk_electrical_panel` en muro Norte, soporte TV, cortinas azules, pizarra y 18 pupitres |
| `13` | `pa_03_aula_charlie.png` | `PA4` — Aula Charlie | `1,121.0 KB` | **APROBADA** | Cielo raso modular limpio, rodapié rojo vivo, escritorio docente real `Escritorio_Docente_Aula`, tablero `bk_electrical_panel`, manija real, 3 ventanas ciegas `2×2` y 20 pupitres |
| `14` | `pa_04_aula_delta.png` | `PA5B` — Aula Delta | `1,232.5 KB` | **APROBADA** | Cielo raso modular limpio, nicho Este profundo con split A/C, tablero `bk_electrical_panel` Este + toma `bk_wall_outlet` Sur, manija real en puerta marmolada `INT-5A` y 11 pupitres |
| `15` | `pa_05_aula_eco_este.png` | `PA6` — Aula Eco Principal (E) | `1,291.0 KB` | **APROBADA** | Cielo raso modular blanco limpio, tablero NW, gabinete amarillo real `bk_wall_cabinet`, carpeta `ph_binder_notebook`, manija `bk_door_lever` en puerta nogal y mesón negro (cara Este del tabique de madera con 3 láminas centradas verificada visualmente por cámara auxiliar CPU) |
| `16` | `pa_06_aula_eco_oeste.png` | `PA6` — Aula Eco Anexo (O) | `1,243.2 KB` | **APROBADA** | Tabique divisorio `Eco_MuroDiv` en madera laminada `Puerta_BK_Madera_2K` con carpintería de nogal (`ZocaloW`, `CoronaW`, `ListonW_1..3` formando 4 paños), puerta conectora `Eco_Puerta_Div` abierta al Anexo con manija real, pizarra Sur, split A/C y 9 pupitres sin colisiones |
| `17` | `pa_07_pasillo_ab.png` | `PA1` — Pasillo A/B | `1,212.6 KB` | **APROBADA** | Cielo raso modular blanco limpio, cabezal real de ventilador `bk_electric_fan` con rejilla calada sobre pedestal cromado, manija `bk_door_lever`, 2 dispensadores, pizarra trípode y cortina elevada |
| `18` | `pa_08_jefatura.png` | `PA2` — Jefatura PA | `1,164.6 KB` | **APROBADA** | Sala reubicada (`X[-26.40,-24.40]`) sin colisiones; cartera cuero negro `bk_leather_handbag`, mochila `bk_backpack_black`, tablero `bk_electrical_panel` + toma `bk_wall_outlet` y escritorio naranja |
| `19` | `pa_09_bano_pa.png` | `PA2` — Baño Uso Múltiple | `1,330.2 KB` | **APROBADA** | Baño reubicado (`X[-23.25,-21.35]`) con ventana Sur real, derrames limpios `Y>=0.405`, cortina `PA2_Bano_Cortina_Sur` sin interferencias, mezcladora `bk_shower_mixer`, espejo, WC y urinario |
| `20` | `pa_10_coordinacion.png` | `PA3` — Coordinación | `609.7 KB` | **APROBADA (`480p`)** | Rediseño ergonómico para `4` trabajadores cómodos en perímetro Oeste/Este (`Desk1..4`, `Silla1..4`, `Divisor_W/E`, `Pizarra_E`, pasillo `1.16 m`, núcleo Norte `GabGris`/`Impresora`/`LockerNE`/`Cafe_Mesa` y `CanalPiso_2O/2E` sin cruz en el suelo) |
| `21` | `pa_11_zona_noroeste.png` | `PA3` — Zona Noroeste | `1,190.4 KB` | **APROBADA** | Zócalo gris (`Z <= 5.95 m`), 3 pilastras estructurales, puerta GNB Norte cerrada con calcomanías, celosía azul e iluminación lineal |
| `22` | `pa_12_deposito_1.png` | `PA5A` — Depósito 1 | `1,297.1 KB` | **APROBADA** | Cielorraso oscuro `Oscuro_Dep1`, par de pupitres reales `PA_Tpl_Pupitre_grey` apilados, butaca naranja real `bk_waiting_armchair` mirando `-X`, manguera verde despejada y malla Voronoi |
| `23` | `pa_13_deposito_2.png` | `PA5A` — Depósito 2 | `1,251.2 KB` | **APROBADA** | Cielo raso modular blanco limpio, armario doble carbón (`bk_storage_cabinet`), maletero carbón neutro (`bk_wall_cabinet`), archivero gris Norte, cajas cerradas reales (`ph_cardboard_box_01` + `bk_cardboard_box_02`) y rollo cilíndrico |
| `24` | `pa_14_pasillo_principal_int3b.png` | `INT-3B` — Pasillo Principal | `1,031.1 KB` | **APROBADA** | Ventanas altas `+0.58 m` (`Z[6.80,7.56]`) despejando marco fino `AccesoAB` (`Y[2.600,2.702]`, garganta `Y=2.60`), sin Z-fighting negro en `X=-23.660` (`CornerReturn_SE_*` removido), terrazo continuo hasta puerta gris oeste (`12°`) bajo letrero de salida |
| `25` | `pa_15_galeria_int4.png` | `INT-4` — Galería Oeste | `1,058.3 KB` | **APROBADA** | Columnas grises hacia azotea, `M1_Int4_Vestibulo_Fascia_N_Int` ampliada a `Y[8.74,8.800]` (con `Fascia_N` ext. desde `Y=8.800, Z[7.225,8.150]`, `0` línea azul interior) y escudos GNB sobre puerta doble `Int4_GNB_Puerta_Fondo_*` |
| `26` | `pa_16_pasillo_12_int5a.png` | `INT-5A` — Pasillo 12 | `1,129.6 KB` | **APROBADA** | Corredor continuo despejado sin franja roja hasta puerta marmolada de Aula Delta y vista hacia escalera roja `Ojo de Buey` |
| `27` | `pa_17_pasillo_banca_int5b.png` | `INT-5B` — Pasillo Banca Turquesa | `1,039.2 KB` | **APROBADA** | Banca modular turquesa, gabinete, luminarias y ventanal oeste de cierre |
| `28` | `pa_18_piso2_sala_app.png` | `INT-7` — Sala APP (Piso 2) | `1,400.7 KB` | **APROBADA** | Muros de corcho, plafones caídos, ventanal Airside, puerta roja al Mirador, casillero 4×8 y bastidor Este superior calado (sin tapa trasera) |
| `29` | `pa_19_piso2_bano.png` | `INT-7` — Baño P2 | `966.3 KB` | **APROBADA** | Inodoro real `bk_toilet_p2`, lavamanos blanco porcelana `bk_pedestal_sink`, portapapel horizontal `bk_toilet_paper` al ras del muro Sur y cerámica nítida |

### 6.2 Galería Interior de Planta Baja Ala Este (`28/28 APROBADAS` a `854 × 480 / 18 spp` en Cycles CPU Local con Culling Espacial)

| Vista | Archivo PNG | Espacio Planta Baja | Tamaño | Estado | Detalle interior verificado (`854 × 480 / 18 spp`) |
| :---: | --- | --- | ---: | :---: | --- |
| `30` | `pb_01_recepcion_principal.png` | `PB` — Recepción Principal | `601.3 KB` | **APROBADA** | Paneles concreto Oeste, letreros 3D IUAC/INAC + focos, mostrador madera/blanco con monitor y lámpara, maceta esquina y ventanal Sur Landside |
| `31` | `pb_02_direccion_academica.png` | `PB` — Secretaría / Dir. Académica | `489.2 KB` | **APROBADA** | Muro curvo blanco con rodapié negro fiel a `pb_dir_51`, mostrador curvo con monitor Dell, maceta terracota, puerta Jefatura y LED perimetral |
| `32` | `pb_03_coordinacion_pb.png` | `PB` — Coordinación Académica PB | `524.1 KB` | **APROBADA** | Cubículos blancos medios fieles a `pb_coord_23`, sillas plegables de madera en muro, pizarra al fondo y puerta de vidrio abierta al pasillo |
| `33` | `pb_04_aula_juliett_este.png` | `PB` — Aula Juliett Este | `529.6 KB` | **APROBADA** | Franja azul perimetral, pupitres escolares, escritorio docente, pizarra en muro Este, VideoBeam y luz LED perimetral |
| `34` | `pb_05_aula_hotel_sur.png` | `PB` — Aula Hotel Sur (Avión) | `542.9 KB` | **APROBADA** | 16 pupitres ordenados, escritorio docente lateral, VideoBeam superior, luminarias LED empotradas y piso terrazo |
| `35` | `pb_06_taller_kilo.png` | `PB` — Taller Kilo | `598.7 KB` | **APROBADA** | Banco de trabajo con tablero herramientas, osciloscopio Rigol, fuente DC, multímetro, mesa metálica con motor rotatorio y estanterías con cajas |
| `36` | `pb_07_auditorio.png` | `PB` — Auditorio Mike | `543.8 KB` | **APROBADA** | 100 butacas completas, luminarias LED cuadradas + foseado perimetral y doble puerta de acceso desde pasillo |
| `37` | `pb_08_banos_pb.png` | `PB` — Baños Caballeros Central | `559.8 KB` | **APROBADA** | Muros de mosaico cerámico, 3 cubículos crema con muretes alicatados, tocador lavamanos y salida al pasillo |
| `38` | `pb_09_pasillo_central_pb.png` | `PB` — Pasillo Central PB | `475.7 KB` | **APROBADA** | Eje longitudinal despejado, puertas laterales aluminio/madera, barandal rampa accesible y acceso hacia Taller/Baños |
| `39` | `pb_10_vestibulo_pb.png` | `PB` — Vestíbulo Principal PB | `551.2 KB` | **APROBADA** | Ventana de servicio CMA a la izquierda, bancas metálicas de espera, macetas terracota, doble puerta trasera y ventana |
| `40` | `pb_11_aula_foxtrot.png` | `PB` — Aula Foxtrot (Oeste) | `564.6 KB` | **APROBADA** | 16 pupitres roble/negro, escritorio docente, pizarra amplia, VideoBeam en techo y ventanal corrido al vestíbulo |
| `41` | `pb_12_cafeteria.png` | `PB` — Cafetería PB | `477.3 KB` | **APROBADA** | Cocina acero inoxidable con campana, plancha, cafetera, fregadero, barra pasa-platos con 3 taburetes, maceta y banca |
| `42` | `pb_13_aula_golf.png` | `PB` — Aula Golf | `493.9 KB` | **APROBADA** | 12 pupitres individuales hacia el Oeste, escritorio docente, pizarra con foseado LED y VideoBeam en nivel `+0.24 m` |
| `43` | `pb_14_jefatura_despacho.png` | `PB` — Despacho de Jefatura | `539.1 KB` | **APROBADA** | Escritorio ejecutivo, 2 sillas visita, banderas Venezuela e INAC, repisas roble con carpetas, cuadro izquierdo y ventanal Sur |
| `44` | `pb_15_bano_jefatura.png` | `PB` — Baño Privado Jefatura | `669.4 KB` | **APROBADA** | Muro curvo con mosaico azul/madera, espejo retroiluminado vertical, lavamanos con mueble, inodoro suspendido, papelera y portapapel |
| `45` | `pb_16_aula_india.png` | `PB` — Aula India | `519.4 KB` | **APROBADA** | 4 estaciones laptop sobre mesón flotante de roble, sillas ergonómicas, franjas azules, pizarra Sur, VideoBeam y ventana al hall |
| `46` | `pb_17_aula_november.png` | `PB` — Aula November | `564.7 KB` | **APROBADA** | Desnivel de 1 escalón (`-18 cm`) entre puerta/tarima docente y zona de 16 pupitres, pizarra Oeste, franja azul y VideoBeam |
| `47` | `pb_18_hall_sur_aula_avion.png` | `PB` — Hall Sur / Fachada Avión | `534.8 KB` | **APROBADA** | Fachada temática de fuselaje con 10 ventanillas de avión iluminadas y franjas azules, accesos a India/Hotel/November y tragaluz superior |
| `48` | `pb_19_bano_damas_pb.png` | `PB` — Baño Damas Central | `568.4 KB` | **APROBADA** | Mesón de 3 lavamanos con espejo amplio retroiluminado, revestimiento azul/listones madera y 3 cabinas WC crema |
| `49` | `pb_20_aula_lima.png` | `PB` — Aula Lima | `521.7 KB` | **APROBADA** | 12 pupitres individuales, escritorio docente, pizarra Norte, VideoBeam y foseado LED perimetral |
| `50` | `pb_21_aula_mike_computacion.png` | `PB` — Aula Mike (Computación) | `575.7 KB` | **APROBADA** | 12 estaciones PC/laptop individuales, escritorio docente, pantalla de proyección sobre muro azul aviación y VideoBeam |
| `51` | `pb_22_cuarto_servicio.png` | `PB` — Cuarto de Servicio | `662.8 KB` | **APROBADA** | Batea utilitaria de concreto con grifos, estantería metálica con insumos de limpieza, carrito trapeador, escoba, rollo papel y señal |
| `52` | `pb_23_banos_duchas_norte.png` | `PB` — Baños y Duchas Norte | `571.7 KB` | **APROBADA** | 3 cabinas WC con puertas roble y manijas, puertas de vidrio al área de duchas, banca vestuario, espejo y ventana alta |
| `53` | `pb_24_banos_nw_auditorio.png` | `PB` — Baños NW (Cafetería/Auditorio) | `532.4 KB` | **APROBADA** | Tocador triple con espejo retroiluminado, 3 cabinas WC crema y muro de mosaico beige con iluminación ambiental |
| `54` | `pb_25_hall_cafeteria_auditorio.png` | `PB` — Hall Cafetería–Auditorio | `485.1 KB` | **APROBADA** | Pasillo norte despejado con foseado LED hacia la doble puerta vidriada abierta del Auditorio y puertas laterales roble/gris |
| `55` | `pb_26_coord_oficina_privada.png` | `PB` — Oficina Privada Coordinación | `502.0 KB` | **APROBADA** | Credenza oeste con gabinetes aéreos de roble, escritorio ejecutivo, monitor Dell, portalápices, bandeja y sillas visitante/ejecutiva |
| `56` | `pb_27_corredor_norte_aulas.png` | `PB` — Corredor Norte Aulas | `422.9 KB` | **APROBADA** | Corredor Norte en L junto a Aula Lima hasta el núcleo sanitario Norte y salida al corredor |
| `57` | `pb_28_area_cma.png` | `PB` — Área CMA (Oeste) | `524.5 KB` | **APROBADA** | Recinto cerrado Oeste según `rao_3d_spec.py` (`unavail_cma`), piso terrazo, cielorraso LED, puerta de vidrio y ventanal con barra al vestíbulo |

> **Nota Anexo INAC (`X[3.5, 15.5], Y[23.5, 29.0]`):** No se incluye cámara interior al tratarse de un recinto cerrado sin mobiliario (`unavail_inac` en `rao_3d_spec.py`).

---

## 7. Remediación Forense vs. Banco de Fotos, Planos Oficiales y Activos Reales

1. **Mirador Panorámico P2 (`VID02_00m57s..01m03s`, `exportar_lamina_piso2.py`):** Eliminado pavimento rectangular excedente (`M1_P2_Mirador_Pavimento`), sardineles O/E/N, 2 bancas, 2 apliques LED y hoja vidriada D6 que rompían la curvatura semicircular real de `Piso2_Mirador_Losa` (`20.67 m²`).
2. **Sala APP P2 (`Area APP/0db7236f`, `VID02`):** Eliminada consola radar moderna/cian y puerta de acceso inventada; agregados bastidor inclinado Este (`X[-2.00, -1.15]`, abierto al fondo sin placa trasera y sin colisión con `Int7_APP_Casillero_4x8_Marco_Caido`) y silla real `bk_office_swivel_chair` con 2 cajas de cartón reales (`ph_cardboard_box_01` + `bk_cardboard_box_02`) junto al corcho existente.
3. **Baño P2 (`exportar_lamina_piso2.py`):** Invertida hoja `Int7_Puerta_Bano_P2_Hoja` de `-28°` (hacia pasillo) a `+32°` (hacia el interior del baño), reemplazados WC/lavamanos/portapapel por `bk_toilet_p2`, `bk_pedestal_sink` blanco porcelana y `bk_toilet_paper` horizontal al ras del muro Sur, preservando proyección cerámica (`_build_bano_p2_wall_tile_mat`).
4. **Planta Alta (`qa_03` y `pa_16`):** Eliminado Z-fighting elevando caras superiores de pisos `PA1..PA6` a `4.462 / 4.620 m` sobre cubiertas inferiores, tallado portal explícito `PA2` y ventana ampliada `WinW` de Baño en `PA_Bloque_Curvo_Oeste`, abierto `PA_Charlie_Transicion_Talud` para liberar `Pasillo 12`, preservado espesor Z en techos/paneles bajos y filtrados leakers de pasillo.
5. **Planta Baja y `cutaway_pb` (`qa_02`):** Corregido bug de matrices congeladas en padres con `hide_viewport=True` y matrices rotadas `180°` mediante `_translate_hierarchy_world`, y limpiado `cutaway_pb` de frisos/pretiles/bajantes/`Int1_*`/umbrales altos.
6. **Techo Hall PB bajo escalera curva (`qa_04`, `esc_2.jpg`, `sup_0.jpg`):** Eliminado el saliente de `PB_Losa_Cubierta_Principal` (`Z[3.45, 3.75]`) y la losa inferior de `PA_Espina_Central` sobre `Int1_HallPB`, y alzado `Int2_Fascia_Llegada_Bot` al ras del parapeto blanco y techo `Z = 4.26 m` con luminaria y tuberías visibles.
7. **Reconstrucción Fotogramétrica de las 11 Salas de Planta Alta (`pa_rooms/`):** Modeladas 1:1 contra el Banco de Fotos y videos (`VID01..04`) todas las salas de `PA1..PA6` sobre `photogrammetry_base.py`, alcanzando `0` colisiones AABB, `0` invasiones exteriores de fachada, `0` texturas con estuco azul interior en salas lisas y validación integral `20/20 PASS`.
8. **Sustitución Integral por 20 Activos Reales BlenderKit (free) / Poly Haven (CC0) (`descargar_assets_reales_m1.py`, `assets_reales_catalog.json`):** Descargados y normalizados a escala métrica y rotación estándar (`frente -Y, espalda +Y, arriba +Z`) en Blender `3.6.23 LTS` dentro de `escenas/assets/models/m1_ensamblaje/` (con conversión GLB WebP→PNG `<=1024 px`, `pack_all()` y verificación por preview `320×320`). Integrados mediante `place_real_asset_mesh` / `spawn_real_asset_tpl` (soportando `fit_mode="stretch"` tras rotaciones y tintado PBR en modo `MULTIPLY` en `_make_tinted_mat`) en reemplazo de cajas/cilindros procedurales en `PA1..PA6` y Piso 2 (detalle completo de los 20 modelos y plantillas Colab en `bitacora_validacion_10_ciclos_m1.md`).
9. **Eliminación de Doble Retícula y Z-fighting en Techos Modulares PA (`Ciclo 12`, `photogrammetry_base.py`, `verificar_m1.py`):** Removidos `ShaderNodeTexBrick`/`Bump.001` en coordenadas de mundo de `PA_Techo_Modular_Acustico_BK` conservando únicamente `office ceiling tiles.jpg` (`sRGB`) continua, reemplazada la perfilería metálica altamente reflectante por `M1_PA_Ceiling_Grid_White` blanco satinado (`Roughness=0.45`, `Metallic=0.08`), rebajados `2 mm` los travesaños Y (`cross_zc=z-0.003`) en `add_modular_ceiling` para eliminar triángulos negros en cruces `+`, añadido chequeo de regresión `double_grid_ceilings` en `V11` y re-renderizadas las `9` vistas afectadas (`pa_01..08`, `pa_13`) a `1280×720`.
10. **Restauración de Tabique Divisorio de Madera Laminada y Puerta Conectora en `PA6` Aula Eco (`Ciclo 13`, `photogrammetry_base.py`, `room_eco.py`, `qa_render_m1.py`, `verificar_m1.py`):** Añadido `"tabique_madera"` reutilizando `Puerta_BK_Madera_2K` (`0` imágenes nuevas) y restaurado `Eco_MuroDiv` en `X_DIV = -13.22` (`0.10 m`, alineado detrás del machón Norte sin invadir ventanas exteriores) con `12` molduras de nogal oscuro `Eco_PA6_DivMad_*` (`Zocalo*`, `Corona*`, `ListonE/W_1..3` en 4 paños de `90 cm`), puerta conectora de nogal `Eco_Puerta_Div` abierta hacia `-X` con manijas `bk_door_lever` y 3 láminas centradas (`Y=27.27, 28.17, 29.07`). Reencuadrada vista `16` (`pa_06`) para mostrar la cara Oeste completa del tabique y verificada visualmente la cara Este por cámara auxiliar en CPU local tras neutralizar `M1_qa/render_request.json` (`request_id=""`) por límite `12.7 GB` RAM de Colab T4.
11. **Reconciliación Torre Curva, Barandal Oeste y Zona Oeste PA (`Ciclo 14 + 14b`, `ensamblar_m1.py`, `pa_rooms/{__init__,room_bano,room_jefatura,room_coordinacion}.py`, `qa_render_m1.py`, `verificar_m1.py`):** Recoloreados `24` cascarones (`800` caras) exteriores de la torre de vidrio curva a `Pared_Estuco_Azul_Aviacion` + alineadas `10` entrecalles horizontales (`7.35 / 8.25 m`); unificados `Guardia_Barandal_Azotea` + `PA_Oeste_Barandal_Terraza_Rojo` en `Rojo_Oxido_Metal_2026`; ampliado `PA_Bloque_Curvo_Oeste` (`X[-27.95, -23.35], Y[0.52, 8.80]`) con cortes #2/#4/#5/#7 rebajados a `z0=4.44` eliminando la losa azul bajo `Int3B_Pasillo_Piso`, estrechado y extendido `Int3B_Pasillo` a `X=-27.80` con filete SW (`r=0.22 m`) y puerta gris exterior entreabierta `12°`; elevadas ventanas altas `Int3B_MuroS` `+0.58 m` (`Z[6.80, 7.56]`), afinado marco `Int3B_Puerta_Acceso_AB_Marco_*` (`Y[2.600, 2.702]`, garganta `Y=2.60`) y eliminado `CornerReturn_SE_*` suprimendo el Z-fighting negro en `X=-23.660`; ampliada `M1_Int4_Vestibulo_Fascia_N_Int` a `Y[8.74, 8.800]` con `M1_Int4_Vestibulo_Fascia_N` exterior desde `Y[8.800, 8.840], Z[7.225, 8.150]` preservando visibles `Int4_GNB_Puerta_Fondo_*`; y reubicadas `3. Jefatura` (`X[-26.40,-24.40]`), `4. Baño` (`X[-23.25,-21.35]`, derrames `Y>=0.405` y cortina `PA2_Bano_Cortina_Sur` sin colisión) y `5. Coordinación` rediseñada para `4` trabajadores cómodos en perímetro O/E (`Desk1..4`, `Silla1..4`, `Divisor_W/E`, `Pizarra_E`, pasillo `1.16 m`, núcleo Norte y `CanalPiso_2O/2E` sin cruz en el piso) + sondas raycast `V06` y conteo `V20`.
12. **Optimización Nativa de Texturas a Máximo 2K, Fuga ImBuf Resuelta y Política QA `480p` (`optimize_textures_2k.py`, `ensamblar_m1.py`, `render_qa_cpu_local.py`):** Corregida la decodificación acumulativa `ImBuf` (`>34 GiB` OOM al leer `img.size`/`file_format`/`is_float`) mediante liberación inmediata `_free_image_buffer()` (`buffers_free()`) + `gc.collect()` y ejecutando la deduplicación SHA-256 (`152` copias = `158.79 MB`) antes de la pasada 2K. Sin alterar geometría, UVs, materiales ni `render_levels`, redujo `1,209` texturas empaquetadas de `1,069.87 MB` (`71 >2K = 533.69 MB`) a **`512.54 MB`** (`216.0s`, `repacked=671`, `resized=70`, PNG `compress_level=9` para Normals, alfa real, logos/texto/pantallas y `<=32 KB`; JPEG `q=92` para Base Color `sRGB` y Roughness/Metallic/AO `Non-Color`; float/EXR intactos `skip_hdr_exr=15`), bajando el `.blend` Zstd (`1920×1080` nativo) de `1,252.43 MiB` (`VmPeak 3,908.7 MiB`) a **`705.81 MiB` (`740,098,903` B, MD5 `cbb67088ee5c038f5abb92cd3249b060`, `VmPeak 3,486.7 MiB = 3.41 GiB`, `VmRSS 2,491,500 kB`, `-422.0 MiB`, `[M1 VERIFY] 20/20 PASS`, `0` duplicados `V09`)**, con iteración QA en Cycles CPU local a **`854×480 / 18 spp / noise_threshold=0.06`** solo en memoria (`pa_14`/`pa_15`/`qa_03` verificados a `720p` y `pa_10` a `480p`).

---

## 8. Estado de Sincronización Git y Google Drive

- Todos los scripts (`scripts/modulos/m1_ensamblaje_edificio/*.py`, `optimize_textures_2k.py`, `render_qa_cpu_local.py`, `assets_reales_catalog.json` y `pa_rooms/*.py`), este reporte técnico, `bitacora_validacion_10_ciclos_m1.md` y `04_Trabajo en equipo/estado_modulos.json` quedan **commiteados en la rama exclusiva `mod/m1-ensamblaje-edificio`** (cero archivos binarios `.blend`/`.png` en Git y cero modificaciones a maestros `.blend` o scripts legacy; si `git push` retorna HTTP `403` en el entorno remoto, quedan respaldados íntegros en Drive).
- Todos los entregables actualizados (`escenas/assets/models/m1_ensamblaje/` en `14D1NQQ5ma0VDNWGGff6p61z1yjVD0m5l`, `.blend` optimizado 2K `1e3fOYUKs_F2HpVyVNY10lt9sVK-2caP7` con exactos `740,098,903` bytes / MD5 `cbb67088ee5c038f5abb92cd3249b060`, scripts Python incluyendo `ensamblar_m1.py`, `optimize_textures_2k.py`, `qa_render_m1.py`, `render_qa_cpu_local.py`, `verificar_m1.py` y `pa_rooms/*.py`, los `57` PNGs QA en `renders/trabajo/M1_qa/` (`1ve273xtLa4SawQ1vZO_l4e1aFoBlqyXs`, incluidas `pb_01..pb_28`) + `qa_render_summary.json`, `render_request.json` `1T3BRB4DwAjuXHbH-Wfksezy2ZiNweyPi` neutralizado `request_id=""`, `reporte_empalme_m1.md`, `bitacora_validacion_10_ciclos_m1.md` y `estado_modulos.json`) quedaron **sincronizados IN-PLACE en Google Drive (`Planos IUAC`)**.


