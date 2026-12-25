# Informe de Avance — Últimas 48 Horas (Sprint de Estandarización, Fotorrealismo y Auditoría Integral)

**Proyecto:** Planos IUAC — Núcleo Oriente (Aeropuerto Internacional G/D José Antonio Anzoátegui, SVBC · Barcelona, Venezuela)  
**Período cubierto:** `24–25 de diciembre de 2026` (últimas 48 horas)  
**Fecha de emisión:** `2026-12-25`  
**Repositorio GitHub (`main`):** https://github.com/Luzbel-666/planos-iuac-nucleo-oriente  
**Carpeta Google Drive ACTIVA (usar esta):** https://drive.google.com/drive/folders/1daUtgX7jCVW78qSjwygq-b09sVcz1ed-  
*(Nota: la carpeta anterior `1D8zPVVr6UeqOEde79PSjfuVcqngWub9c` quedó congelada/archivada al 21/12/2026. Todo el trabajo activo y los `.blend` actualizados viven en `1daUtgX7jCVW78qSjwygq-b09sVcz1ed-`.)*

---

## 1. Resumen Ejecutivo

En las últimas 48 horas se completó una transformación integral del modelo maestro del proyecto, partiendo de la escena inmutable `escena_maestra_svbc_iuac_completa.blend` (`INT_FINAL`) para crear y validar la nueva línea base oficial **`09_MAESTRO_REALISMO.blend`** (**`09R`** en la carpeta de nombres claros):

1. **Estandarización de peso, memoria y VRAM (`Estándar IUAC`)**: auditoría de `M1..M6` + `INT_FINAL` y creación del filtro automático `scripts/estandarizar_blend_iuac.py`, logrando reducir **`-22.7%`** en disco y **`-47.1%`** en VRAM de texturas en el maestro (y **`-24.6%`** disco / **`-66.0%`** VRAM en `M6`).
2. **Salto fotorrealista global y entorno real de 50 km**: grama 3D Poly Haven, 13 palmeras `Bismarckia nobilis`, topografía real SRTM/Copernicus DEM (1.9–24 km), entorno urbano y bosques reales (~50 km + sede OSM **CONAS-GAES 52**), Lookdev Fotorrealista v1 y migración de render en Colab a **Blender 4.5.9 LTS + `AgX - Medium High Contrast`**.
3. **Auditorías arquitectónicas e interiores fieles a planos PDF y fotos reales**: Planta Baja Este (`02_Techos_LED` reparados, Recepción, Segunda Entrada, Dirección sin baño ficticio, `16. Baño Norte 7.75 × 6.00 m`), Planta Alta (`10. Aula Delta 3.70 × 3.95 m` reubicada + `Vestíbulo Norte` despejado), Hangares Norte (losas limpias `6 × 6 m`, oficinas acristaladas, `+20` aeronaves civiles instanciadas) y **Zona Deportiva y alrededores** con 12 packs **Poly Haven 2K PBR**.
4. **Cero daños a fachadas ni originales**: todas las mejoras se ejecutaron sobre copias en `escenas/trabajo/00_realismo/`. Los módulos base `M1..M6` y `INT_FINAL` permanecen intactos, y el fingerprint de fachadas (`01_Ext_* .. 05_Ext_*`) y el techo terracota (`Membrana_Azotea_Rojo_Terracota_PBR`) fueron verificados intactos.

---

## 2. Métricas Clave — Antes vs. Después

### Escena Maestra (`INT_FINAL` → Estándar → `09_MAESTRO_REALISMO.blend`)

| Métrica | Base `INT_FINAL` (20 dic) | Tras `estandarizar_blend_iuac.py` (24 dic) | **`09_MAESTRO_REALISMO.blend` (`09R`, 25 dic)** |
|---|---:|---:|---:|
| Peso en disco (`.blend` `zstd`) | `1,482.55 MB` | `1,146.50 MB` (`-22.7%`) | **`1,267.51 MB`** (`-14.5%` vs base, con entorno 50 km + PBR 2K + interiores + Date Palm + ISO 3D) |
| Objetos totales | `15,110` | `15,110` | **`14,442`** |
| Mallas únicas | `9,111` | `8,882` (`229` dedup) | **`8,673`** |
| Materiales | `2,810` | `2,399` (`411` dedup) | **`2,111`** |
| Imágenes empaquetadas | `2,315` | `2,272` (`47` dedup) | **`1,792`** |
| VRAM estimada (texturas) | `13,451.74 MB` (~13.1 GB) | `7,118.14 MB` (`-47.1%`) | Optimizada (instancias GN sin realizar + `0` WebP) |
| `SUBSURF >= 2` | `410` (~14.79M polys extra) | **`0`** | **`0`** |
| Imágenes sin empaquetar | `0` | `0` | **`0`** |
| Imágenes WebP | `0` | `0` | **`0`** |
| Resolución nativa guardada | `1920×1080 @ 100%` | `1920×1080 @ 100%` | **`1920×1080 @ 100%`** |
| Versión de archivo `.blend` | Blender `3.6.23 LTS` | Blender `3.6.23 LTS` | **Blender `3.6.x`** (`[3,6,14]`, abre en 3.6.23 y 4.5.9 + AgX) |
| MD5 verificado | — | — | `a37e2faec20e36b45f028ad915d64d1f` (`1,329,083,603` B) |
| Drive File ID | — | — | `1wY-QpvvkNTPIH160oYfn12lAC5LDHryM` |

### Módulo Estandarizado (`M6` → `02_M6_PB_RAO_ESTANDAR.blend` / `02E`)

| Métrica | `M6` original (`escena_rao_pb_m6.blend`) | **`02_M6_PB_RAO_ESTANDAR.blend` (`02E`)** | Cambio |
|---|---:|---:|---:|
| Peso en disco | `401.02 MB` | **`302.18 MB`** | **`-24.6%`** |
| VRAM estimada (texturas) | `6,495.98 MB` | **`2,210.81 MB`** | **`-66.0%`** |
| `SUBSURF >= 2` | `237` (~12.48M polys extra) | **`0`** | **`-100%`** |
| Mallas deduplicadas / instanciadas | `2,491` | `2,339` | `-152` mallas (`296,457` polys dedup) |
| Materiales deduplicados | `740` | `697` | `-43` materiales |
| Imágenes sin empaquetar / WebP | `0 / 0` | **`0 / 0`** | Limpio |

---

## 3. Cronología de las 9 Fases Ejecutadas (24–25 dic 2026)

### Fase 1 — Auditoría de Peso/VRAM y Filtro Estándar IUAC
- `scripts/auditoria_peso_estandar.py` → generó `auditoria_peso_y_estandar.md` y `.json` en modo 100% solo lectura sobre `M1..M6` + `INT_FINAL`. Detectó `989` imágenes repetidas entre módulos (`~8.04 GB` VRAM duplicados en Drive), `671` mallas duplicadas sin instanciar en `INT_FINAL` y `376–410` modificadores `SUBSURF >= 2`.
- `scripts/estandarizar_blend_iuac.py` → filtro automático no destructivo: recorta `SUBSURF <= 1`, instancia mallas idénticas por SHA-256, corrige `sRGB`/`Non-Color`, deduplica materiales `.001` e imágenes `(sha256, colorspace)`, escala texturas por tamaño real del objeto (`512` / `1024` / `2048` / `4096`), elimina WebP/TIFF/DDS y guarda atómicamente con `zstd`.
- Salidas generadas: `02_M6_PB_RAO_ESTANDAR.blend` (`estandarizacion_m6_stats.json`) y base inicial de `09_MAESTRO_REALISMO.blend` (`estandarizacion_maestro_stats.json`).

### Fase 2 — Grama 3D, Palmeras Bismarckia, Optimización e Iluminación Caribeña
- `aplicar_grama_3d_polyhaven.py` + `mejorar_densidad_grama_3d.py`: descargó `grass_bermuda_01` y `grass_medium_01` CC0 de Poly Haven (`2K`) e instanció **43,368** puntos/parches compuestos con Geometry Nodes sobre 15 superficies (`27,841` Hero + `15,527` Pradera, `grama_3d_stats.json`).
- `aplicar_bismarckia_y_suelo_natural.py` + `aplicar_lookdev_postes_y_correcciones.py` + `pulir_portada_islas_bismarckia_suv.py` + `agregar_acera_isla_bismarckia.py`: 13 palmeras reales `Bismarckia nobilis` reasentadas en `matrix_world.translation` (troncos engrosados y acera perimetral de `1.00 m`), postes metálicos, mezcla natural seco/verde World Space y corrección de ruedas SUV.
- `optimizar_instancias_autos_y_arboles.py`: consolidación de vehículos por carrocería con `Object Info → Color`.
- `aplicar_cielo_caribeno_baer.py` + `ajustar_cielo_azul_caribeno_agx.py` + `aplicar_suelos_polyhaven_y_banquetas.py`: cielo azul cobalto caribeño `4K` (`kloofendal_38d_partly_cloudy_puresky_4k.exr`) calibrado para `AgX`, banquetas azules de cemento fieles a la entrada BAER y `concrete_pavement_03` 2K.
- **Cartografía NextGIS** (`03_Recursos y Scripts/Cartografia_NextGIS/`): bounds WGS84 SVBC, capturas de referencia vectorial/entrada BAER, imagen satelital del entorno y ficha `topografia_dem_svbc.md`.

### Fase 3 — Topografía Real DEM, Cordilleras, Estacionamiento Satelital, Lookdev v1 y Colab B4.5 AgX
- `aplicar_horizonte_natural_svbc.py` + `aplicar_topografia_real_svbc.py`: `clip_end >= 5000 m`, topografía real **SRTM/Copernicus DEM** (AWS Terrarium z=12, radio `1.9–24 km`, Turimiquire hasta `978.3 m`, Bahía de Barcelona/Mar Caribe sin cerros falsos).
- `aplicar_cerros_blenderkit_y_satelite.py`: entorno satelital real **ESRI World Imagery `4096×4096` (`48×48 km`)** + 4 modelos 3D sólidos de cordilleras de BlenderKit (`18` cordones en 3 capas de profundidad).
- `aplicar_asfalto_y_autos_estacionamiento.py` + `corregir_estacionamiento_satelital.py`: asfalto dual-escala (`aerial_asphalt_01`) y reconstrucción exacta del rayado blanco, topes y 14 autos según satélite Google z=20 (`NO1`, `NO2`, `SO1..SO5` con holgura estricta respecto a la cerca perimetral).
- **`aplicar_lookdev_fotorrealista_v1.py`**:
  - Compositor: `Mist` con rampa suave `SMOOTHSTEP` (adiós halos dentados), menor aberración cromática (`0.0005`) y viñeteado óptico `3.5%`.
  - Cielo/Reflejos: `MAXIMUM(Is Camera Ray, Is Glossy Ray)` + desactivado `visible_glossy` en luminarias TWR + `Light Portals` en ventanales clave.
  - Materiales PBR: micro-biseles `ShaderNodeBevel`, `AmbientOcclusion`, suciedad vertical, desgaste vial `~18%`, translucidez en palmas `Bismarckia` y vidrios Fresnel `IOR 1.52`.
- **Actualización pipeline Colab (`colab/`)**: `colab_render_override.py`, `colab_video_render.py`, `render_videos_t4.ipynb` (migrado a **Blender 4.5.9 LTS + `AgX - Medium High Contrast`**, `use_light_tree=True`, `RGB_ALBEDO_NORMAL`, `Motion Blur shutter=0.5`, `max_bounces=8`, `VIDEO1=48 spp`, `VIDEO2=32 spp`), más runners `colab_qa_t4_runner.py` y `colab_qa_b45_agx_runner.py`.

### Fase 4 — Cerca Perimetral, Vialidad, Pantano, Losas de Hangares y Garita Airside
- `construir_cerca_perimetral_hangares.py`: cerca perimetral aeroportuaria continua (brocal de concreto, malla ciclón, 3 largueros, brazos 45° + 3 hilos de púas) con **portón vehicular airside blanco**, empalmada al milímetro con `M3_Cerca_Aeropuerto_Norte_Poste_00..68`.
- `reparar_vialidad_y_accesos_svbc.py`: restauración exacta del techo terracota original (`Membrana_Azotea_Rojo_Terracota_PBR`), calzada doble asfaltada de acceso a terminal, isleta central bajo farolas y asfalto oeste de estacionamiento `Bismarckia`.
- `aplicar_suelo_pantanoso_hangares.py` + `aplicar_realismo_hangares_pantano_y_garita.py`: depresión de drenaje/matorral tropical denso Poly Haven 2K (`forest_ground_04`, `brown_mud_*`, `grass_medium_02`, `nettle_plant`, `moss_01`), **losas limpias de concreto `6.0 × 6.0 m`** en Hangares Norte (contrastadas contra rodajes en asfalto oscuro) y **garita principal BAER airside NE** (`Realismo_Garita_y_Paso_Airside_NE`).
- `aplicar_ajustes_aerea_4zonas.py` + `mezclar_parche_marron_con_verde.py`: suelo terroso oeste Poly Haven mezclado orgánicamente con verde/pantano, reconstrucción fiel del **edificio técnico/subestación (`50.0 × 29.0 m`)**, empalme de cerca y bordillo amarillo con la mini-plaza, pasos peatonales anchos (`6.3–6.9 m`) + rebote suave bajo marquesina BAER.

### Fase 5 — Entorno Urbano y Bosques 50 km, CONAS-GAES 52, Hangares Norte y Señalética
- `construir_entorno_urbano_y_bosques_50km.py` + `escenas/assets/entorno_50km/entorno_50km_data.npz` (`2.18 MB`): contexto urbano y forestal real (~48–50 km alrededor de SVBC) con 6 arquetipos arquitectónicos venezolanos y 2 de copa tropical instanciados vía Geometry Nodes (`0` texturas extra, `<200 MB` RAM), proyectados por BVH al terreno/DEM, más la sede verificada OSM de **CONAS - GAES 52** (Nueva Barcelona, `10.1514094, -64.7040361`).
- `mejorar_hangares_norte_y_conas.py`: oficinas interiores acristaladas de 1 y 2 pisos dentro de `HANAGARES_1` (`R2_SSE`, `R2_NNW`, `R3_SSE`, dejando `R1_NNW` despejada), **`+20` aeronaves civiles instanciadas** (`M4_SharedAC_*`, `0` RAM extra), GSE adicionales y `Realismo_Carport_Guardia_Oeste` con tótem institucional `GNB Destacamento 521 / Enlace CONAS - GAES 52`.
- `generar_texturas_senaletica_pil.py`: 9 texturas 1K nítidas de señalética real SVBC/IUAC generadas con Pillow en `escenas/assets/textures/overnight_signs/` y empaquetadas en el `.blend` (`Placa_GNB_CONAS_GAES52`, `CEMA_Oriente_*`, `Placa_Jamba_Recepcion`, `Cartel_Libre_De_Humo`, `Emblema_Alado_IUAC`, `CocaCola_Cooler_Front`, `Carta_Aeronautica_SVBC_Delta`, `Prohibido_El_Paso_PA`).

### Fase 6 — Auditorías Interiores Exactas vs. Planos PDF y Fotos Reales
- **Planta Alta (`auditar_y_corregir_pa_delta_y_salones.py`):**
  - Reubicación exacta de **`10. Aula Delta` (`3.70 × 3.95 m`)** a `X[-3.95, -0.25], Y[27.45, 31.40], Z[4.62, 7.30]`, liberando por completo el acceso hacia Aula Eco.
  - Reconstrucción de **`Vestíbulo Norte`**: puerta marmolada cerrada con cartel *"PROHIBIDO EL PASO"*, puerta y ventana interior hacia Aula Delta y banca turquesa de 3 plazas.
  - Interior completo de Aula Delta: 11 pupitres individuales, pizarra, bajante PVC, carta aeronáutica SVBC, Split A/C, caja eléctrica y canaleta. Auditoría del resto de salones PA sin perforaciones de fachada.
- **Planta Baja Este (`auditar_y_corregir_pb_este.py`):**
  - Reparación de **`02_Techos_LED`** (`180` cielorrasos y paneles LED que aparecían desplazados a `(0,0,0)` por `hide_viewport=True`).
  - **Recepción Principal fiel:** despeje de `IUAC_Puerta_Doble`, reubicación de mostrador/banca, portal blanco abierto en piedra rugosa, señalética, gabinete contra incendio y panel `CEMA Oriente`.
  - **Segunda Entrada y Segundo Pasillo:** portal de aluminio negro completo (doble vidrio + laterales + travesaño), cartel *"100% LIBRE DE HUMO"*, alarma roja, emblema alado y enfriador Coca-Cola.
  - **Dirección / Jefatura:** conservación del muro curvo blanco, **eliminación de ~30 objetos del baño inexistente** (error del PDF) y amoblado del *"cuartico de la gobernabilidad"* como archivo/depósito.
  - **`11. Baños (Damas y Caballeros)`** y reconstrucción exacta de **`16. Baño Norte` (`7.75 × 6.00 m`)**: pasillo distribuidor central, 3 duchas, 2 cambiadores, banca/lockers, 3 cabinas WC y tocador triple.

### Fase 7 — Correcciones Aéreas Satelitales (`06_qa_aerea_aeropuerto_golden.png`)
- `corregir_3_anotaciones_aerea_06.py`: unificación de `Via_Asfalto_Noroeste_Hangares` al asfalto oscuro `Mat_Rodaje_Asfalto_SVBC`, reconstrucción lógica de las 3 flechas blancas frente a `Barrera_Guardia` y terreno `2K` Poly Haven con vegetación instanciada en los módulos técnicos este.
- `corregir_zona_orfa_y_suelo_anexo_06.py`: reubicación de **`M3_Ctx_Galpon_Orfa_SO`** (y sus 8 partes + 4 props de techo + barreras) fuera de Av. Aeropuerto a su huella real en `(221.0, 47.5)` con patio asfaltado y muro perimetral (`Realismo_Compuesto_Orfa_SO`); eliminación de la isla ficticia y parche beige frente a `Realismo_Edif_Anexo_SVBC`, reformando el brocal diagonal y la franja oeste (`Realismo_Borde_Oeste_Anexo_SVBC`).

### Fase 8 — Auditoría Poly Haven 2K PBR de Zona Deportiva + Orquestador y QA Visual
- `auditar_y_mejorar_zona_deportiva_polyhaven.py`: auditoría y mejora fotorrealista 100% idempotente de `M3_Area_Deportiva_Integrada`, `M3_Estacionamiento_y_Pista_Ovalo`, `M3_Comedor_Integrado`, galería comercial, FoodKart, caney, pradera y cercas, usando **12 packs Poly Haven 2K JPG** (`concrete_wall_008`, `gravel_concrete_02`, `concrete_tiles_02`, `herringbone_pavement`, `white_stucco_02`, `painted_plaster_wall`, `corrugated_iron_02`, `metal_plate`, `wood_planks`, `sandy_gravel_02`, `scuffed_cement`, `garage_floor`), micro-biseles, AO y anti-tiling World Space, **preservando intacto `Mat_Cancha_FIBA_4K`**.
- `patch_y_render_qa_overnight.py`: orquestador unificado con verificación automática de fingerprint de fachadas (`FACADE_INTACT=True`) y techo terracota, ejecutando la batería de vistas QA del sprint (integrando Módulos 9 y 10 en el mismo pipeline idempotente; **`43` renders QA finales** publicados en la galería, excluidos los 3 `preview_dem_*.png` diagnósticos).

### Fase 9 — Palmeras Date Palm Instanciadas, Limpieza Visual de Av. Aeropuerto, Contenedores ISO 3D FoodKart y Malla Ciclónica (Módulos 9, `#0d` y 10)
- **Módulo 9 — Sustitución masiva de palmeras (`sustituir_palmeras_date_palm_svbc.py`):**
  - Asset persistido en `escenas/assets/date_palm_svbc/` (`Date Palm.fbx` + `16` PNGs en `textures/`; `12` texturas `<= 1024 px` empaquetadas en el `.blend`).
  - Plantilla única multimaterial `_Tpl_Date_Palm_SVBC` / `_Tpl_Date_Palm_SVBC_Mesh` (`7,245` vértices / `9,941` polígonos, `7.3383 m` de altura, pivote `Z=0.00`), con 4 shaders PBR (`Mat_DatePalm_SVBC_TrunkBase`, `Bark`, `Stems`, `Fronds` con cutout alfa RGBA, `22%` `Translucent BSDF` y variación tonal `Object Info -> Random`).
  - **1,288 instancias reemplazadas:** **168 `EMPTY`** (`06_Ext_Vialidad_y_Entorno`: 1, `INT_B_Realismo_BK_PBR`: 21, `M3_Area_Deportiva_Integrada`: 8, `M3_Estacionamiento_y_Pista_Ovalo`: 21 incl. asentamiento Z en 5 `palm_medium_b`, `M4_SVBC_Vegetacion_Entorno_IUAC`: 115, `Realismo_Edif_Anexo_SVBC`: 2) + **2 Geometry Nodes (1,120 pts)**: `GN_Ent50k_Bosque_Palmas` (900 pts, `IUAC_DP_ScaleFix = 1.826`) y `GN_Horizonte_Palmas_Perimetral` (220 pts, rango `1.35–2.10`).
  - **Reducción de vértices por plantilla:** `2,243,380` → `7,245` (**`309.6×`**), `0` referencias remanentes a `_Tpl_M4_palm_a`, `_Tpl_M3_palm_medium_b`, `_Tpl_M4_areca` y `_Tpl_M4_livistona`, preservando intactas las `13` palmeras `Bismarckia` (`26` totales incl. `06_Ext_Vialidad_y_Entorno`) y los árboles de hoja ancha `_Tpl_shade_tree_a`.
  - Validación idempotente pasada 2 (`converted=0`, `updated_gn=0`, `delta_objs/mats/imgs=0`, `0` WebP, `0` sin empaquetar) y QA visual en `02c_qa`, `02_qa`, `06b_qa` y `06_qa`.
- **Bloque `#0d` en Módulo 8 — Limpieza de artefactos blancos en Av. Aeropuerto (`auditar_y_mejorar_zona_deportiva_polyhaven.py`):**
  - Función idempotente `ocultar_artefactos_blancos_av_aeropuerto(bpy)` con lista `ARTEFACTOS_BLANCOS_AV_AEROPUERTO`: ocultó **11 objetos** (`M3_Ctx_PlazaJAA_Monumento` y 10 props huérfanos desplazados ~150 m desde `M3_Ctx_Galpon_Cendy_SE`: `INTB_Dock_Cendy_SE_1..3`, `INTB_DockCanopy_Cendy_SE_1..3`, `INTB_DockLight_Cendy_SE_1..4`). Pasada 2 verificada (`pass2_hidden=0`, `delta_objs=0`).
- **Módulo 10 — Contenedores ISO 3D FoodKart, relleno de borde y malla ciclónica (`mejorar_foodkart_y_cerca_deportiva.py`):**
  - **Contenedores ISO 20ft 3D (Bloque A):** malla compartida `M3_FK_Container_20ft_HiRes_Data` (`1,664` vértices / `1,146` polígonos, `10` instancias de objeto), con corrugado trapezoidal 3D, marco ISO/8 esquinero/bolsillos para montacargas, puertas dobles con 4 barras/bisagras, ventana empotrada con vidrio oscuro, LED `3200K`, mostrador inoxidable, toldo corrugado elevado `+20°` con 2 amortiguadores y campana superior; shaders industriales Poly Haven 2K `metal_plate` (`AO=4`, `Bevel=4`, `Pointiness`, `material_slots[0].link='OBJECT'`). Ocultas las `90` primitivas previas `M3_FK_Cont_*`.
  - **Relleno de borde trasero FoodKart (Bloque B):** `M3_Relleno_Borde_FoodKart_Deportiva` (`52` verts / `36` polys, `M3_Grama_Silvestre` 2K) + `60` matas instanciadas (`DepVeg_BordeFoodKart_Pts` reutilizando `GN_DepVeg_PastoSeco`), cubriendo la franja de `~3.6 m` donde se exponía la ortofoto borrosa (`ortho_hits=[]`).
  - **Malla ciclónica sin ruido (Bloque C):** reconstrucción de `Mat_Cerca_Airside_Malla_Ciclon` con mapeo triplanar vertical en rombos (`~6.25 cm`, `Mortar Size=0.030`, `Mortar Smooth=0.30`) y acero galvanizado oscuro mate (`Metallic=0.22`, `Roughness=0.74`, `Specular=0.16`), eliminando el chispeo estático blanco/azulado.
  - Pasada 2 verificada (`hi_count=10`, `pass2_prims_hidden=0`, `delta_objs/meshes/mats/imgs=0`, `ortho_hits=[]`, `facade_intact=True`, `roof_ok=True`) y QA visual en `02b_qa`, **`02d_qa_foodkart_contenedores_detalle.png`** (nueva vista) y `02_qa`.

---

## 4. Dónde Está Cada Cosa (GitHub vs. Google Drive) y Limpieza Realizada

### En GitHub (`main` — sin binarios pesados)
- `scripts/auditoria_peso_estandar.py` y `scripts/estandarizar_blend_iuac.py`
- `scripts/realismo/` (**35 scripts Python**, idénticos 35/35 por SHA-256 con Drive; suma `sustituir_palmeras_date_palm_svbc.py` y `mejorar_foodkart_y_cerca_deportiva.py`)
- `colab/colab_render_override.py`, `colab/colab_video_render.py`, `colab/render_videos_t4.ipynb` (actualizado a Blender 4.5.9 + AgX)
- `01_Entregables y Finales/Planos_IUAC_Elevaciones_y_Perfiles_Acotados.pdf` (`7.12 MB`)
- `03_Recursos y Scripts/Cartografia_NextGIS/` (5 archivos: `nextgis_cartografia_svbc.md`, `topografia_dem_svbc.md`, 3 imágenes de referencia)
- `04_Trabajo en equipo/`: `README_EQUIPO.md`, `catalogo_nombres_claros.json`, `estado_modulos.json` y `00_Integracion_Final/` (reportes, stats JSON e **este informe**)
- `MAPA_DEL_PROYECTO.md` (actualizado con `02E` y `09R`)

### En Google Drive (`1daUtgX7jCVW78qSjwygq-b09sVcz1ed-`)
- **`escenas/trabajo/00_realismo/`** *(carpeta ID `1_ZhY4nF0np57OGMQv_wRdapjiMXU2BKY`)*:
  - `09_MAESTRO_REALISMO.blend` (`1,267.51 MB`, MD5 `a37e2faec20e36b45f028ad915d64d1f`, ID `1wY-QpvvkNTPIH160oYfn12lAC5LDHryM`)
  - `02_M6_PB_RAO_ESTANDAR.blend` (`302.18 MB`, ID `1L2IpKeOiadn1jRLrzwGIh979LV83Otz1`)
- **`01_Entregables y Finales/Escenas_3D_Nombres_Claros/`**:
  - Copias publicadas con nombres claros: **`02E_Edificio_IUAC_Planta_Baja_RAO_Estandar.blend`**, **`09R_MAESTRO_REALISMO_SVBC_y_IUAC.blend`** (`1,267.51 MB`, MD5 verificado), `LEEME_ESCENAS.md` y copia de este informe.
- **`01_Entregables y Finales/Renders_Finales_1080p/09R_Realismo_QA_2026-12-25/`**:
  - **`43` renders PNG finales** del sprint de realismo y auditorías (incluye nueva vista `02d_qa_foodkart_contenedores_detalle.png` y las 5 actualizaciones `02`, `02b`, `02c`, `06`, `06b`; excluye los 3 `preview_dem_*.png` diagnósticos iniciales).
- **`escenas/assets/date_palm_svbc/`** (`Date Palm.fbx` + `16` PNGs en `textures/`, `12` empaquetados `<= 1024 px`), **`escenas/assets/entorno_50km/entorno_50km_data.npz`** (`2.18 MB`), **`escenas/assets/polyhaven_realismo/`** (HDRIs, texturas y packs 2K) y **`escenas/assets/textures/overnight_signs/`** (9 texturas 1K).

### Limpieza ejecutada en Drive (~2.55 GB liberados)
- Eliminadas carpetas duplicadas tras verificar SHA-256 idéntico: `04_Trabajo en equipo/00_Integracion_Final (1)` y `04_Trabajo en equipo/M6_Auditoria_RAO_PB (1)`.
- Eliminados temporales y snapshot obsoleto en `escenas/trabajo/00_realismo/`: `09_MAESTRO_REALISMO.blend.part1` (`1,288.20 MB`), `09_MAESTRO_REALISMO_B45_AGX.blend` (`1,254.38 MB`, previo a los 12 parches del 25 dic), `roof_red_36_vrg4gk6f.blend1`, `v11_36_b11t1aq3.blend1`.
- Eliminado `renders/trabajo/00_realismo_qa/09_qa_horizonte_turimiquire (1).png` (`2.71 MB`, copia reemplazada).
- Eliminados `__pycache__` en `G:\Mi unidad\Planos IUAC\scripts\`.

---

## 5. Protocolo para Colaboradores — Cómo Seguir Trabajando

### 1. Actualizar tu entorno local y Google Drive
1. Asegúrate de tener el acceso directo **`Planos IUAC`** en `Mi unidad` apuntando a la **carpeta activa**:
   https://drive.google.com/drive/folders/1daUtgX7jCVW78qSjwygq-b09sVcz1ed-
2. Sincroniza el repositorio Git:
   ```powershell
   git fetch origin
   git checkout main
   git pull origin main
   ```

### 2. Regla estricta de versiones y estándar
- **Editar / guardar `.blend` compartidos:** usar estrictamente **Blender 3.6.23 LTS**.
- **Renderizar / QA en Google Colab:** usar **Blender 4.5.9 LTS + `AgX - Medium High Contrast`** (en lectura; `colab/render_videos_t4.ipynb` ya está configurado así).
- **Antes de subir cualquier `.blend` nuevo a la cola GPU:** correr siempre el filtro estándar:
  ```powershell
  python scripts/estandarizar_blend_iuac.py --input "origen.blend" --output "destino_estandar.blend" --stats-json "stats.json"
  ```
- **Regla anti-colisión:** NO sobrescribir los `.blend` base (`escenas/*.blend` ni `escenas/trabajo/M1..M6/*` ni `INT_FINAL`). Para cambios de realismo o QA, trabajar siempre sobre copia de `09_MAESTRO_REALISMO.blend` (`09R`) o vía script idempotente en `scripts/realismo/`.

### 3. Próximos pasos oficiales — Misión prioritaria de TODOS los workers

#### Prioridad 1 — Inspección, auditoría a ultra profundidad y reconstrucción desde 0 del interior de la **Planta Baja Ala Este (RAO)**
El interior actual de la Planta Baja Ala Este **no refleja fielmente las fotos reales de referencia**. Por orden del proyecto, **todos los workers** trabajarán ahora en esta única misión prioritaria:

1. **Metodología obligatoria de levantamiento geométrico (desde 0, basada en evidencia real):**
   - **Conteo y medición rigurosa en fotos reales:** auditar la geometría exacta de cada recinto **contando y midiendo las losas/baldosas del piso y las láminas/módulos del cielorraso (techo raso)** directamente sobre las fotos reales de `Banco de Fotos/`:
     - `2. Recepcion Principal` · `3. Primer Pasillo` · `4. Aula del Primer Pasillo` · `5. Segunda Entrada` · `6. Coordinacion Academica` · `7. Segundo pasillo Principal` · `8. Ala Derecha vista general` · `10. Licencias INAC` · `11. Cafettin` · `15. Baños` · `16. Cuarto de Servicio` · `19. Sección Media` · `20. Oficina de Dirección` · `21. Aula N`
     - Más `Dossier De fotos/`, `Croquis de Planos/` y `Videos por Zona/`.
   - **El plano 2D actual es solo referencia auxiliar (NO verdad absoluta):** `Planos_IUAC_Distribucion_General_RAO.pdf` **no** debe tomarse como medida definitiva. En la práctica, se levantará un **plano nuevo auditado desde 0** a partir de la evidencia fotográfica real, usando el plano actual únicamente para complementar zonas o distribuciones que no aparezcan visibles en las fotos.
   - **Protección de fachada y estándar:** mantener 100% intacto el envolvente exterior (`01_Ext_* .. 05_Ext_*`) y el techo terracota, guardar los `.blend` compartidos en **Blender 3.6.23 LTS** y pasar `scripts/estandarizar_blend_iuac.py` antes de entregar.

2. **Ejecución paralela e independiente con GPU T4 propia vía Colab CLI:**
   - **Cada worker debe instalar y configurar el Colab CLI (`colab`) con su propia cuenta de Google** y ejecutar todo el protocolo usando **su propia GPU T4** (`colab new`, `colab upload`/`download`, `colab exec`, `colab stop` — **no** compartir sesión ni pisarse carpetas).
   - Trabajar de manera **100% independiente** (sin copiarse avances entre sí), identificando sus salidas, scripts, nuevo plano/conteos y renders QA con su propio nombre o rama Git.
   - **Entregables mínimos por worker para el cruce:**
     - Tabla/reporte de auditoría a ultra profundidad con **conteo de losas de piso y módulos de cielorraso** por zona y dimensiones derivadas.
     - **Nuevo plano / esquema acotado** desde 0 (distinguiendo qué proviene de fotos reales vs. qué se complementó con el plano de referencia).
     - Escena/script reconstruido compatible con Blender `3.6.23 LTS` + renders QA de verificación desde la misma posición de las fotos reales (renderizados en su propia T4 con Blender `4.5.9 LTS + AgX`).

3. **Cruce y consolidación final:**
   - Una vez que cada worker complete su ejecución independiente, el equipo **cruzará todos los resultados** (conteos, geometría, proporciones y comparativas foto vs. render) para resolver discrepancias y aprobar la reconstrucción definitiva de la Planta Baja Ala Este.

#### Etapa posterior (solo tras aprobar y consolidar Planta Baja Ala Este)
- Integrar la reconstrucción definitiva de **Planta Baja Ala Este** en `09_MAESTRO_REALISMO.blend`.
- Generar `escenas/trabajo/00_video_produccion/09_MAESTRO_REALISMO_VIDEO.blend` (`preparar_escena_video.py` + `construir_camaras_video.py`) — `colab/render_videos_t4.ipynb` lo detectará automáticamente.
- Re-renderizar Videos 1 y 2 en Colab T4/L4 (**Blender 4.5.9 LTS + AgX**) y recompilar con `scripts/video/compilar_videos_finales.py`.
- Si se reconstruyen módulos base desde cero más adelante, portar también las auditorías previas de PA (`M1`) y Zona Deportiva (`M3`).
