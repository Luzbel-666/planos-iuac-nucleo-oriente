# Reporte Técnico de Empalme — Módulo M1 (`Ensamblaje Integral Edificio IUAC`)

- **Módulo:** `M1` — Ensamblaje Integral Edificio IUAC dentro de `escena_fachada_360.blend`
- **Rama Git:** `mod/m1-ensamblaje-edificio`
- **Responsable:** `seal beal`
- **Blender estricto:** `3.6.23 LTS`
- **Escena base (solo lectura):** `escenas/escena_fachada_360.blend`
- **Escena entregable (Google Drive):** `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend`
  - **Drive File ID:** `1e3fOYUKs_F2HpVyVNY10lt9sVK-2caP7`
  - **Drive Carpeta M1:** `1eQH2n3F4efs8v19TETsd8x6w9TfYSxcc`
  - **Tamaño empaquetado + comprimido:** `1,313,642,820` bytes (`1,252.79 MiB`, MD5 `b8b3a36eb860139a2adb745223b15c9d`)
  - **Texturas empaquetadas:** `1,209` imágenes (`0` sin empaquetar, `0` rotas, `0` duplicados en el mismo espacio de color según `V09`; pares de bytes idénticos conservados intencionalmente cuando difieren en espacio de color `sRGB` vs `Non-Color` para cumplir la regla PBR Blender 3.6)
  - **Activos 3D reales integrados:** `20` modelos BlenderKit (free) / Poly Haven (CC0) normalizados en Blender `3.6.23 LTS` dentro de `escenas/assets/models/m1_ensamblaje/` (`manifest_assets_reales_m1.json`, `46 MB`), más reuso de `Escritorio_Docente_Aula` y `PA_Tpl_Pupitre_grey` de `planta_alta_colab.blend`
  - **Optimización de RAM sin pérdida (`optimize_scene_memory_lossless`):** consolidación de plantillas de vehículos (`sedan`/`suv` con `ShaderNodeAttribute(INSTANCER, "m1_paint_color")`), consolidación de `8` plantillas `.001`, deduplicación de mallas idénticas, `SUBSURF.levels = 0` (solo viewport; `render_levels` intacto) y limpieza de drivers inválidos / avisos `Auto Smooth` → apertura fría verificada en **`3,908.7 MiB VmPeak (3.82 GiB)`** (`4,002,552 kB`, `0` errores) y `use_persistent_data = False` + `OPENIMAGEDENOISE` (`RGB_ALBEDO`)
  - **Resolución nativa del `.blend`:** `1920 × 1080` (`Filmic`, 10 cámaras `Cam_M1_QA_*` permanentes + 19 vistas interiores PA/P2 `Cam_M1_INT_11..29` + 10 vistas PB `Cam_M1_PB_30..39` efímeras en `qa_render_m1.py`; inventario completo **`39/39` vistas a `1280 × 720`** en Cycles CPU local sin degradar el `.blend`)

---

## 1. Colecciones Creadas en la Escena Entregable

Únicamente se agregaron las 4 colecciones autorizadas para `M1` (cero colecciones plantilla `*_Tpl_*` o `*_Templates` enlazadas a la escena):

| Colección | Objetos | Propósito |
| --- | ---: | --- |
| `M1_PB_Ala_Este_Integrada` | 3,551 | Planta Baja Ala Este reconciliada (Recepción desplazada, Vano 0 despejado, traslación en mundo `_translate_hierarchy_world`, fachada Sur/Este ajustadas) |
| `M1_PA_Planta_Alta_Integrada` | 1,015 | Reconstrucción fotogramétrica 1:1 de las 11 salas de Planta Alta dentro de las 7 cavidades (`PA1`..`PA6`) mediante `scripts/modulos/m1_ensamblaje_edificio/pa_rooms/` con activos reales BlenderKit/Poly Haven y cero colisiones AABB |
| `M1_Piso2_APP_Integrado` | 33 | Completado fiel de Piso 2 (`INT-7`: Zona 6 Baño P2 hacia muro Oeste con sanitarios BlenderKit reales, Zona 8 Sala APP histórica con silla giratoria + cajas reales y Zona 9 Mirador semicircular) bajo `Z = 11.40` |
| `M1_Empalmes_y_Huecos` | 19 | `9` umbrales/juntas arquitectónicas + `10` cámaras QA (`Cam_M1_QA_01`..`10`) |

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

Las 11 salas cerradas de Planta Alta fueron reconstruidas 1:1 mediante los módulos fotogramétricos en `scripts/modulos/m1_ensamblaje_edificio/pa_rooms/` con activos reales BlenderKit/Poly Haven y plantillas reales (`1,015` objetos totales etiquetados por `m1_room`, `0` colisiones AABB, `0` objetos con estuco azul interior y `0` leakers de pasillo), elevando la cara superior de los pisos `PA1..PA6` sobre `PB_Azotea_Guardia_Central_Alta` (`Z = 4.450 m`) / `Piso2_Base_Bloque` sin Z-fighting:

| Cavidad | Sector (`m1_room`) | Origen Local `X × Y × Z` | Destino `Fachada 360` `X × Y × Z` | Δ Centro `(ΔX, ΔY, ΔZ)` | Escala `SX × SY` (base) | Objetos |
| --- | --- | --- | --- | --- | --- | ---: |
| `PA1` | Alfa (`69`), Pasillo AB (`110`), Bravo (`65`) | `[-13.95, -0.15] × [-8.00, -3.15] × [0, 3.20]` | `[-19.75, -6.58] × [-1.22, 2.13] × [4.462, 7.65]` | `(-6.115, +6.030, +4.462)` | `0.9543 × 0.6907` | 244 |
| `PA2` | Jefatura (`72`) + Baño Uso Múltiple (`86`) | `[-20.00, -14.45] × [-5.80, -3.15] × [0, 3.20]` | `[-26.36, -23.38] × [2.78, 5.92] × [4.462, 7.35]` | `(-7.645, +8.825, +4.462)` | `0.5369 × 1.1849` | 158 |
| `PA3` | Coordinación (`108`) + Zona Noroeste (`49`) | `[-20.00, -15.50] × [0.00, 13.00] × [0, 3.20]` | `[-27.38, -23.76] × [14.46, 23.24] × [4.462, 7.35]` | `(-7.820, +12.350, +4.462)` | `0.8044 × 0.6754` | 157 |
| `PA4` | Aula Charlie (`+ acceso INT-3A`) | `[3.00, 9.40] × [0.00, 3.60] × [0, 3.20]` | `[-2.00, 4.34] × [5.02, 8.14] × [4.462, 7.75]` | `(-5.030, +4.780, +4.462)` | `0.9906 × 0.8667` | 89 |
| `PA5A` | Depósitos 1 y 2 (`depositos`) | `[3.00, 7.30] × [10.15, 15.55] × [0, 3.20]` | `[-3.60, -0.05] × [19.45, 23.15] × [4.620, 7.10]` | `(-6.975, +8.450, +4.620)` | `0.8256 × 0.6852` | 109 |
| `PA5B` | Aula Delta (`delta`) | `[3.00, 6.70] × [19.05, 23.00] × [0, 3.20]` | `[-5.45, -1.75] × [27.48, 31.43] × [4.620, 7.75]` | `(-8.450, +8.430, +4.620)` | `1.0000 × 1.0000` | 89 |
| `PA6` | Aula Eco Principal y Anexo (`eco`) | `[-14.00, 0.00] × [17.90, 23.00] × [0, 3.20]` | `[-19.92, -6.44] × [25.86, 30.34] × [4.620, 7.68]` | `(-6.180, +7.650, +4.620)` | `0.9629 × 0.8784` | 169 |

### 2.3 Tallado de Envolventes en `escena_fachada_360.blend`

Se aplicó descomposición booleana exacta de cuboides (`carve_box_from_mesh`) y booleana exacta (`carve_bool_exact`) preservando UVs, normales e índices de material exterior en:
- `PA_Espina_Central` (cavidad `PA4` + recorte inferior `(-5.84, -0.28, 0.55, 4.12, 4.18, 4.27)` sobre `Int1_HallPB`), `PA_Espina_Este_Norte_Charlie`, `PA_Este_Aula_Charlie_Cuerpo`.
- `PB_Losa_Cubierta_Principal`: sustracción `(-5.84, 0.00, 0.20, 4.12, 3.35, 3.85)` liberando el cielo raso real de `Int1_HallPB` (`Z = 4.26 m`), junto con alzado de `Int2_Fascia_Llegada_Bot` a `Y >= 0.55`, `Z[4.260, 4.295]`.
- `PA_Charlie_Transicion_Talud`: sustracción `(-5.98, -3.93, 8.35, 9.45, 4.40, 7.22)` liberando el paso continuo de `Pasillo 12 / INT-5A`.
- `Piso2_Base_Bloque` (cavidad `PA5A`), `PA_Bloque_GNB_Norte` (cavidad `PA3`), `PA_Airside_Aula_Eco` (`PA6` + 4 vanos Norte/Sur), `Torre_Antigua_Nucleo_Int` (`PA5B`, garganta Delta y Baño P2).
- Vanos de puertas interiores: `Int7_PasilloP2_MuroO` (Baño P2), `Int3B_Remate_Muro_O_Gris`/`Blanco` (`PA2`), `Int5A_P12_MuroN_Fondo` (`PA5B`).
- `PA_Bloque_Curvo_Oeste`: sustracción booleana secuencial (`cavidad PA2` + portal explícito `(-23.50..-23.22, 3.80..4.70, 4.46..6.50)` + vano ampliado `WinW` de Baño PA `(-26.14, -25.94, 2.56, 3.98, 6.18, 6.96)`).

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
| `V05` | 7 cavidades PA, escala, anti-duplicados y Z pisos | **PASS** | `PA1(244) PA2(158) PA3(157) PA4(89) PA5A(109) PA5B(89) PA6(169)`; `0` duplicados; `0` pisos con Z-fighting; `0` `bad_instance_scales` |
| `V06` | Integridad envolventes talladas y raycast pasos/puertas/techo | **PASS** | `8` envolventes intactas exteriormente, `9/9` pasos libres (incluyendo `INT1_HallPB` y `Pasillo 12`) |
| `V07` | Piso 2 fiel (Mirador curvo, Baño Oeste/adentro, APP) | **PASS** | `33` objetos; `0` prefijos prohibidos; `0` vértices fuera del Mirador curvo; WC/lavamanos/portapapel realistas; `0` colisiones |
| `V08` | Escaleras `INT-2` (`77`) / `INT-6` (`45`) y `9` umbrales | **PASS** | `0` intrusiones en cajas de escalera, `9` umbrales presentes |
| `V09` | PBR `BSDF_PRINCIPLED`, pack 100% y deduplicación | **PASS** | `1,209` imágenes empaquetadas (`0` sin empaquetar, `0` rotas, `0` duplicados en mismo colorspace) |
| `V10` | `10` cámaras QA M1 y raycast línea de vista `>= 0.70 m` | **PASS** | `10` cámaras `1920 × 1080` activas, `0` bloqueos `< 0.70 m` |
| `V11` | Cobertura fotogramétrica PA (`pa_rooms/`), etiquetas y sufijos | **PASS** | `11/11` salas PA cubiertas (`1,015` objs), `0` etiquetas `m1_room` faltantes, `0` sufijos `.00N` |
| `V12` | Tolerancia AABB `0` colisiones en las `11` salas PA | **PASS** | `0` colisiones intra-sala y `0` solapamientos estructurales cruzados |
| `V13` | Cero estuco azul exterior visible dentro de PA | **PASS** | `0` objetos PA con material azul exterior y `0` impactos de estuco azul interior en sondas raycast |
| `V14` | Depósitos sin racks prohibidos y umbrales de shader | **PASS** | `109` objs; `0` racks ni nombres `"estante"`; `0` errores shader; cielorraso oscuro `Oscuro_Dep1` presente |
| `V15` | Aula Eco paredes lisas, rodapié negro y gabinete amarillo | **PASS** | `169` objs; `0` `DivMad` prohibidos; `Eco_PA6_GabAmarillo` (`MESH` con `"Amarillo"`), puertas nogal + `bk_door_lever` y `21` pupitres |
| `V16` | Aula Charlie rodapié rojo, 3 ventanas ciegas `2×2` y pupitres | **PASS** | `89` objs; rodapié rojo (`Rojo_Charlie`), `Escritorio_Docente_Aula`, `bk_electrical_panel`, `3` ventanas ciegas `2×2` y `20` pupitres |
| `V17` | Aula Delta nicho Este real, carta aeronáutica, bajante y pupitres | **PASS** | `89` objs; nicho Este, `bk_electrical_panel` Este + `bk_wall_outlet` Sur, carta aeronáutica, bajante PVC y `11` pupitres |
| `V18` | PA1 Alfa, Pasillo AB y Bravo completos | **PASS** | Alfa (`69` objs, `16` pupitres), Bravo (`65` objs, `bk_electrical_panel`, `18` pupitres), Pasillo AB (`110` objs, ventilador `bk_electric_fan`, `2` dispensadores, cortina y pizarra trípode) |
| `V19` | PA2 Jefatura y Baño Uso Múltiple detallados | **PASS** | Jefatura (`72` objs, cartera `bk_leather_handbag`, mochila `bk_backpack_black`, tablero + toma reales); Baño (`86` objs, `bk_shower_mixer`, cortina translúcida, WC, lavamanos, urinario) |
| `V20` | PA3 Coordinación, Zona NW y 19 cámaras interiores despejadas | **PASS** | Coordinación (`108` objs, `bk_metal_desk`, `bk_office_swivel_chair`, mochila en cubículo, `bk_thermos`), Zona NW (`49` objs), `19/19` líneas de vista `>= 0.70 m` |

---

## 6. Resultados de QA Visual Multi-Cámara en Cycles CPU Local (`39/39` Vistas a `1280 × 720`)

Todas las vistas finales fueron renderizadas localmente en la VM mediante `scripts/modulos/m1_ensamblaje_edificio/render_qa_cpu_local.py` (`3,532.8s` acumulados en `qa_render_summary.json` en Cycles CPU, `1` cámara por subproceso de Blender `3.6.23 LTS` para liberar RAM, `1280 × 720`, `32 samples` en las 18 vistas actualizadas de PA/Piso 2/Cortes, `adaptive_threshold = 0.05`, `OPENIMAGEDENOISE RGB_ALBEDO`, `use_persistent_data = False`, manteniendo intacta la calidad nativa `1920 × 1080` y texturas del `.blend`), guardadas en `renders/trabajo/M1_qa/`:

| Vista | Archivo PNG | Cámara QA | Tamaño | Estado | Hallazgo visual confirmado (`1280 × 720`) |
| :---: | --- | --- | ---: | :---: | --- |
| `01` | `qa_01_corte_isometrico.png` | `Cam_M1_QA_01_Corte_Isometrico` | `1,515.9 KB` | **APROBADA** | Corte integral limpio sin restos ni intrusiones; PB Ala Este abierta, PA reconstruida, Ojo de Buey, Piso 2 curvo y Cabina TWR despejada |
| `02` | `qa_02_seccion_pb_ala_este.png` | `Cam_M1_QA_02_Seccion_PB_AlaEste` | `1,363.9 KB` | **APROBADA** | `cutaway_pb` limpio: cero frisos, pretiles ni bajantes flotando sobre PB; pizarra Juliett e interiores íntegros |
| `03` | `qa_03_seccion_pa_cavidades.png` | `Cam_M1_QA_03_Seccion_PA_Cavidades` | `1,415.5 KB` | **APROBADA** | Pisos PA1..PA6 sin Z-fighting sobre terrazas rojas; cavidades PA2/PA3 limpias con vanos tallados y cero colisiones exteriores |
| `04` | `qa_04_escalera_curva_int2_pa.png` | `Cam_M1_QA_04_Escalera_Curva_INT2_PA` | `1,302.8 KB` | **APROBADA** | Techo Hall PB elevado limpiamente (`Z = 4.26 m`) con sofito blanco, foco empotrado, emblema IUAC y tuberías al ras del parapeto |
| `05` | `qa_05_escalera_ojo_buey_p2_app.png` | `Cam_M1_QA_05_Escalera_OjoBuey_P2_APP` | `1,185.4 KB` | **APROBADA** | Escalera Ojo de Buey con reja roja, muro descascarado y vano abierto hacia Sala APP y casillero 4×8 |
| `06` | `qa_06_piso2_app_bano_mirador.png` | `Cam_M1_QA_06_Piso2_APP_Bano_Mirador` | `1,433.4 KB` | **APROBADA** | Mirador semicircular fiel al barandal y losa terracota sin salientes rectangulares; silla con cajas reales BlenderKit/Poly Haven y sanitarios P2 al Oeste |
| `07` | `qa_07_fachada_sur_landside.png` | `Cam_M1_QA_07_Fachada_Sur_Landside` | `1,279.9 KB` | **APROBADA** | Fachada Sur Landside sin obstrucción, atrio vidriado, Vano 0 libre, TWR limpia y vehículo con material intacto |
| `08` | `qa_08_fachada_airside_oeste.png` | `Cam_M1_QA_08_Fachada_Airside_Oeste` | `1,246.4 KB` | **APROBADA** | Fachada Airside Oeste con torre semicircular limpia del Mirador D6 abierto, Aula Eco (`PA6`) con ventanales sin invasiones y Cabina TWR despejada |
| `09` | `qa_09_cabina_twr_limpia_m2.png` | `Cam_M1_QA_09_Cabina_TWR_Limpia_M2` | `1,106.2 KB` | **APROBADA** | Cabina TWR Piso 3 completamente despejada (`0` objetos `Tmp_TWR_*`), puerta de acceso y vista de pista intactas para `M2` |
| `10` | `qa_10_detalle_loggia_vano0_este.png` | `Cam_M1_QA_10_Detalle_Loggia_Vano0_Este` | `1,543.7 KB` | **APROBADA** | Torre curva vidriada intacta a la izquierda, Pasaje / Vano 0 abierto, columnas, jardineras y puertas INAC/IUAC nítidas |

### 6.1 Galería Interior de Aulas y Zonas Cerradas (Planta Alta y Piso 2 — `19/19 APROBADAS` a `1280 × 720`)

| Vista | Archivo PNG | Sala / Zona cerrada | Tamaño | Estado | Detalle interior verificado (`1280 × 720`) |
| :---: | --- | --- | ---: | :---: | --- |
| `11` | `pa_01_aula_alfa.png` | `PA1` — Aula Alfa | `1,244.9 KB` | **APROBADA** | Cielo raso reticular, split A/C, cortinas verticales azules, pizarra, TV mural, manija `bk_door_lever` en puerta y 16 pupitres |
| `12` | `pa_02_aula_bravo.png` | `PA1` — Aula Bravo | `1,273.5 KB` | **APROBADA** | Tablero eléctrico real `bk_electrical_panel` en muro Norte, soporte TV, cortinas azules, pizarra y 18 pupitres |
| `13` | `pa_03_aula_charlie.png` | `PA4` — Aula Charlie | `1,186.0 KB` | **APROBADA** | Rodapié rojo vivo, escritorio docente real `Escritorio_Docente_Aula`, tablero `bk_electrical_panel`, manija real, 3 ventanas ciegas `2×2` y 20 pupitres |
| `14` | `pa_04_aula_delta.png` | `PA5B` — Aula Delta | `1,257.1 KB` | **APROBADA** | Nicho Este profundo con split A/C, tablero `bk_electrical_panel` Este + toma `bk_wall_outlet` Sur, manija real en puerta marmolada `INT-5A` y 11 pupitres |
| `15` | `pa_05_aula_eco_este.png` | `PA6` — Aula Eco Principal (E) | `1,380.8 KB` | **APROBADA** | Tablero eléctrico NW negro, gabinete amarillo real `bk_wall_cabinet` con manijas oscuras y ranura visible, carpeta `ph_binder_notebook`, manija `bk_door_lever` en puerta nogal y mesón negro |
| `16` | `pa_06_aula_eco_oeste.png` | `PA6` — Aula Eco Anexo (O) | `1,335.9 KB` | **APROBADA** | Paredes blancas lisas (cero estuco azul), luminarias LED circulares, pizarra con marco madera, carta aeronáutica Oeste, split A/C y pupitres |
| `17` | `pa_07_pasillo_ab.png` | `PA1` — Pasillo A/B | `1,228.8 KB` | **APROBADA** | Cabezal real de ventilador `bk_electric_fan` con rejilla calada sobre pedestal cromado, manija `bk_door_lever`, 2 dispensadores, pizarra trípode y cortina elevada |
| `18` | `pa_08_jefatura.png` | `PA2` — Jefatura PA | `1,227.1 KB` | **APROBADA** | Cartera cuero negro `bk_leather_handbag` con herrajes dorados, mochila `bk_backpack_black`, tablero `bk_electrical_panel` + toma `bk_wall_outlet` y escritorio naranja |
| `19` | `pa_09_bano_pa.png` | `PA2` — Baño Uso Múltiple | `1,243.7 KB` | **APROBADA** | Ventana `WinW` con cortina azul hielo translúcida, zócalo mármol, mezcladora cromada `bk_shower_mixer`, espejo, WC y urinario |
| `20` | `pa_10_coordinacion.png` | `PA3` — Coordinación | `1,204.2 KB` | **APROBADA** | Escritorio central `bk_metal_desk`, silla ergonómica `bk_office_swivel_chair` mirando `-X`, mochila `bk_backpack_black` en cubículo y termo `bk_thermos` negro |
| `21` | `pa_11_zona_noroeste.png` | `PA3` — Zona Noroeste | `1,185.9 KB` | **APROBADA** | Zócalo gris (`Z <= 5.95 m`), 3 pilastras estructurales, puerta GNB Norte cerrada con calcomanías y celosía azul e iluminación lineal |
| `22` | `pa_12_deposito_1.png` | `PA5A` — Depósito 1 | `1,297.1 KB` | **APROBADA** | Cielorraso oscuro `Oscuro_Dep1`, par de pupitres reales `PA_Tpl_Pupitre_grey` apilados, butaca naranja real `bk_waiting_armchair` mirando `-X`, manguera verde despejada y malla Voronoi |
| `23` | `pa_13_deposito_2.png` | `PA5A` — Depósito 2 | `1,270.2 KB` | **APROBADA** | Armario doble carbón (`bk_storage_cabinet`), maletero carbón neutro (`bk_wall_cabinet`), archivero gris Norte, cajas cerradas reales (`ph_cardboard_box_01` + `bk_cardboard_box_02`) con rollo cilíndrico |
| `24` | `pa_14_pasillo_principal_int3b.png` | `INT-3B` — Pasillo Principal | `1,045.2 KB` | **APROBADA** | Piso terrazo, zócalo gris, luminarias lineales, carteleras y ventanas hacia Aula Alfa con puerta abierta en tabique Sur |
| `25` | `pa_15_galeria_int4.png` | `INT-4` — Galería Oeste | `1,161.7 KB` | **APROBADA** | Columnas grises hacia azotea, cielo iluminado y escudos GNB sobre puerta doble |
| `26` | `pa_16_pasillo_12_int5a.png` | `INT-5A` — Pasillo 12 | `1,129.6 KB` | **APROBADA** | Corredor continuo despejado sin franja roja hasta puerta marmolada de Aula Delta y vista hacia escalera roja `Ojo de Buey` |
| `27` | `pa_17_pasillo_banca_int5b.png` | `INT-5B` — Pasillo Banca Turquesa | `1,039.2 KB` | **APROBADA** | Banca modular turquesa, gabinete, luminarias y ventanal oeste de cierre |
| `28` | `pa_18_piso2_sala_app.png` | `INT-7` — Sala APP (Piso 2) | `1,400.7 KB` | **APROBADA** | Muros de corcho, plafones caídos, ventanal Airside, puerta roja al Mirador, casillero 4×8 y bastidor Este superior calado (sin tapa trasera) |
| `29` | `pa_19_piso2_bano.png` | `INT-7` — Baño P2 | `966.3 KB` | **APROBADA** | Inodoro real `bk_toilet_p2`, lavamanos blanco porcelana `bk_pedestal_sink`, portapapel horizontal `bk_toilet_paper` al ras del muro Sur y cerámica nítida |

### 6.2 Galería Interior de Planta Baja Ala Este (`10/10 APROBADAS` a `1280 × 720` con Culling Espacial en Memoria)

| Vista | Archivo PNG | Espacio Planta Baja | Tamaño | Estado | Detalle interior verificado (`1280 × 720`) |
| :---: | --- | --- | ---: | :---: | --- |
| `30` | `pb_01_recepcion_principal.png` | `PB` — Recepción Principal | `1,358.2 KB` | **APROBADA** | Paneles concreto Oeste, letreros 3D IUAC/INAC + focos, mostrador madera/blanco iluminado, planta esquina y ventanal Sur Landside sin intrusiones |
| `31` | `pb_02_direccion_academica.png` | `PB` — Dirección Académica | `1,069.8 KB` | **APROBADA** | Muro curvo blanco con rodapié negro fiel a `pb_dir_51`, mostrador curvo con monitor Dell, maceta terracota, marco madera y LED perimetral |
| `32` | `pb_03_coordinacion_pb.png` | `PB` — Coordinación PB | `1,139.8 KB` | **APROBADA** | Cubículos blancos medios fieles a `pb_coord_23`, sillas plegables de madera en muro, pizarra al fondo y puerta aluminio negra abierta al pasillo |
| `33` | `pb_04_aula_juliett_este.png` | `PB` — Aula Juliett Este | `1,135.3 KB` | **APROBADA** | Encuadre limpio (`(24.22, 6.80, 1.75)` sin jamba lateral), franja azul mural, pupitres escolares, escritorio docente, pizarra y VideoBeam en techo |
| `34` | `pb_05_aula_hotel_sur.png` | `PB` — Aula Hotel Sur | `1,169.0 KB` | **APROBADA** | Pupitres ordenados, podio docente derecho, VideoBeam superior, luminarias LED empotradas, piso terrazo y cero intrusión superior |
| `35` | `pb_06_taller_kilo.png` | `PB` — Taller Kilo | `1,286.9 KB` | **APROBADA** | Banco de trabajo con tablero herramientas, osciloscopio Rigol, fuente DC, multímetro, PCB, mesa metálica con motor rotatorio y estanterías con cajas |
| `36` | `pb_07_auditorio.png` | `PB` — Auditorio Mike | `1,164.8 KB` | **APROBADA** | Hileras completas de sillas negras, luminarias LED cuadradas + foseado perimetral, puerta abierta sin losas flotantes de PA |
| `37` | `pb_08_banos_pb.png` | `PB` — Baños PB | `1,229.8 KB` | **APROBADA** | Muros de mosaico cerámico, 3 cubículos crema con muretes alicatados, mesón lavamanos y puerta de salida al pasillo |
| `38` | `pb_09_pasillo_central_pb.png` | `PB` — Pasillo Central PB | `1,042.8 KB` | **APROBADA** | Eje longitudinal despejado (`13.9 m`), puertas laterales aluminio/madera, rampa al fondo fiel a `pb_pasillo2_19` y acceso limpio hacia Taller |
| `39` | `pb_10_vestibulo_pb.png` | `PB` — Vestíbulo PB | `1,190.6 KB` | **APROBADA** | Ventana de servicio lateral izquierda, bancas metálicas de espera, macetas terracota, doble puerta madera al fondo y ventana de paso fiel a `pb_pasillo1_03` |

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

---

## 8. Estado de Sincronización Git y Google Drive

- Todos los scripts (`scripts/modulos/m1_ensamblaje_edificio/*.py`, `assets_reales_catalog.json` y `pa_rooms/*.py`), este reporte técnico, `bitacora_validacion_10_ciclos_m1.md` y `04_Trabajo en equipo/estado_modulos.json` quedan **commiteados en la rama exclusiva `mod/m1-ensamblaje-edificio`** (cero archivos binarios `.blend`/`.png` en Git y cero modificaciones a maestros `.blend` o scripts legacy).
- Todos los entregables actualizados (`escenas/assets/models/m1_ensamblaje/` con los 20 `.blend` + `manifest_assets_reales_m1.json` en `14D1NQQ5ma0VDNWGGff6p61z1yjVD0m5l`, `.blend` empaquetado `1e3fOYUKs_F2HpVyVNY10lt9sVK-2caP7`, scripts Python incluyendo `descargar_assets_reales_m1.py`, `assets_reales_catalog.json` y `pa_rooms/*.py`, `reporte_empalme_m1.md`, `bitacora_validacion_10_ciclos_m1.md`, `estado_modulos.json`, `qa_render_summary.json` consolidado y los **`39/39` PNG finales a `1280 × 720`** en `renders/trabajo/M1_qa/`) quedaron **sincronizados IN-PLACE en Google Drive (`Planos IUAC`)**.


