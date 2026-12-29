# Informe Técnico y Especificación de Ejecución para Worker — Salto a Texturas 4K Reales y Fotorrealismo en Colab T4 (Sin Agotar RAM)

**Proyecto:** Planos IUAC — Núcleo Oriente (Aeropuerto Internacional G/D José Antonio Anzoátegui, SVBC · Barcelona, Venezuela)  
**Fecha de auditoría base:** `2026-12-29` (`commit base: 2c8e25c`)  
**Escena maestra auditada:** `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend` (`1,043.01 MiB` / `1,093,670,948 B`, MD5 `7d3c71caf60ebe6ecdadd2fd75999598`, Vialidad Gate `8/8 PASS`)  
**Objetivo:** Aumentar drásticamente la calidad visual, activar texturas **4K reales** en superficies hero y elevar el fotorrealismo arquitectónico/ambiental manteniendo el pico de **Host CPU RAM < 7.0–8.0 GiB** en Google Colab Tesla T4 (`12.67 GiB` Host RAM / `15.0 GiB` GPU VRAM), sin OOM (`rc=-9`/`137`) ni regresiones de geometría o gobernanza.

---

## Instrucción Directa de Ejecución para el Worker

Ejecuta todas las fases de este documento en orden estricto: **Fase 1** (Tareas 1.1 y 1.2) → **Fase 2** → **Fase 3** → **Fase 4**.

Cumple de forma no negociable todas las reglas de la **Sección 0** —en particular el uso obligatorio de **Blender `4.5+` (preferiblemente `4.5.9 LTS`) para todo render** porque **`AgX`, Principled BSDF v2 y OIDN GPU** lo requieren (**nunca renderices en Blender `3.6`**)— aplicando el estándar de calidad alta a **`128 spp`**, **iluminación física de alta calidad** (GI rica, MIS en World/luces, Light Portals completos, perfiles IES/`spread` y contraste térmico bajo `AgX`) y **culling seguro por cámara (`frustum_culling.py`)**. **PROHIBIDO bajar la calidad** (jamás reducir `128 spp`, `tex_limit = OFF`, texturas 4K en cuadro, resolución ni caer a `Filmic`/`CPU`): si falla por cuota/sesión/GPU perdida, guarda checkpoint reanudable (`T4_HANDOFF_NEEDED.json` con `action = "SWAP_NEW_T4"`) y avisa para relevar a **otra T4**; si tras los reintentos sin pérdida (`OPTIX` → `CUDA` → `CUDA + tile_size=256 + frustum_culling`) persiste OOM físico, **NO pidas otra T4 igual** (emite `action = "ESCALATE_HIGHER_RAM_GPU"` y avisa para pasar solo esa toma a una GPU con más RAM, ej. Colab L4 `53 GB`). No des por terminada la ejecución hasta aprobar los **4 Gates** (Sección 6) y entregar la **tabla comparativa Antes vs. Después** (confirmando Blender `4.5+` + `AgX`, sin fallback a `Filmic`, y `128 spp`) junto con las evidencias JSON/PNG en `renders/trabajo/00_realismo_qa/validacion_l8_4k_t4/`.

---

## 0. Reglas Inviolables del Proyecto (Lectura Obligatoria Antes de Tocar Código o `.blend`)

1. **Regla de las Dos Versiones de Blender (CRÍTICO para `AgX`):**
   - **Blender `3.6.23 LTS`:** únicamente para edición, saneamiento de texturas/sectores, exportación del paquete desempaquetado y guardado de archivos `.blend` (`compress=True`, guardado atómico `.tmp` → `os.replace`, o `scripts/iuac_core/mesh_ops.py::safe_save_blend()`). **NO renderizar en Blender `3.6`**, porque no soporta `AgX`.
   - **Blender `4.5+` (preferiblemente `4.5.9 LTS`):** **obligatorio** para todo render QA, pruebas de lookdev, swap 4K en memoria, hook **Principled BSDF v2** (`Coat`, `Thin Film`, `Sheen`, `Random Walk SSS`), **OpenImageDenoise acelerado en GPU** y producción final con `view_transform = "AgX"` (`AgX - Medium High Contrast`, `gamma = 1.0`). Todos los scripts de render deben verificar `bpy.app.version >= (4, 5, 0)` antes de renderizar y **abortar** si el transform activo cae a `Filmic`.
2. **Prohibición absoluta de `denoiser = "OPTIX"` (CI-enforced):**
   - `OPTIX` se usa **únicamente** como backend de trazado de rayos (`compute_device_type = "OPTIX"`, con fallback a `"CUDA"`).
   - El denoiser obligatorio es siempre `OPENIMAGEDENOISE` (`RGB_ALBEDO_NORMAL`, `ACCURATE`, `denoising_use_gpu = True` en Blender 4.1+).
   - `tests/test_iuac_core.py::test_no_active_optix_denoiser_assignments_in_repo` inspecciona el AST de todos los `.py` y `.ipynb` rastreados por git; cualquier asignación `denoiser = "OPTIX"` rompe CI.
3. **Maestros inmutables (nunca sobrescribir in-place):**
   - Prohibido sobrescribir `09_MAESTRO_REALISMO.blend`, `escena_maestra_svbc_iuac_completa.blend`, `11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend` ni el archivo de entrada `--input`. Trabajar siempre sobre copias versionadas (ej. `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend` y paquete desempaquetado `escenas/trabajo/00_realismo/render_pkg_t4/`).
4. **Integridad geométrica y Gate 8 vial:**
   - Nunca mover `INT_FINAL_Edificio_IUAC_Root` ni `SVBC_Pistas_15_33_y_02_20`.
   - Nunca modificar geometría, `matrix_world` ni `hide_render` de las fachadas (`01_Ext_Ala_Derecha_IUAC`, `Fachada_Este_34v_Modificada`, `02_Ext_Torre_Vidrio_y_TWR`, `03_Ext_Cuerpo_Central_BAER`, `04_Ext_Ala_Izquierda_Guardia`, `05_Ext_Fachada_Airside`).
   - Preservar intacto el switch dual de Torre de Control (`M2_Sim_Hardware_Fijo`, `M2_Sim_Estado_REAL`, `M2_Sim_Estado_SIMULADOR`).
   - **Preservar mejoras integradas el `2026-12-28/29` (`3b8e78b..6c1d24f`):**
     - **`07_Respaldo_Interior_Temporal` (`3b8e78b`):** contiene `143` objetos visibles de cierre ligero del pasaje PB, hall y recepción (`0` luces/LEDs) para evitar vacío negro tras las puertas de vidrio en renders exteriores → **MANTENER ACTIVO en `VL_Exterior_Aereo_50km` y `VL_Exterior_Cercano_Fachada`** (solo excluir en `VL_Interior_*`).
     - **Marquesina BAER v3 + Obelisco (`e60c28a`) y Plaza Obelisco (`bc5a01e`):** preservar 4 pares de columnas, 2 islas cápsula, 3 pasos peatonales E-O, 17 LEDs, Obelisco, `BAER_Concreto_Lavado_Calido`, `BAER_Pintura_Cebra_Blanca`/`Ocre` (4K) y la alineación exacta `rot_z = -10.22°` (`BAER_Losas_Brick_Map_1022`) en `Ext_Acera_Concreto_Losas_BAER_1022`.
     - **Fachada, jardineras y accesos (`dbfbca9`, `26259e1`, `303babf`, `870c657`, `676278e`):** preservar brocales al piso, zócalo curvo limpio en torre, arbustos/helechos en ambas jardineras amarillas y `Jardinera_Cubica_Blanca_Torre`, y ausencia de topes frente a entrada PB Este.
     - **Zona Oeste ARFF (`7410afe`):** preservar `Realismo_Zona_Oeste_ARFF` (bajo `SEC_05`), cerca perimetral exacta y los 14 materiales `Mat_ARFF_*` (Poly Haven 2K).
     - **Grama mix oficial v9 (`6c1d24f`):** preservar `Isla_Central_Cesped_*` a `Z = 0.1400 m`, `Ext_Cesped_PBR` como tierra orgánica oscura, `BAER_Grama3D_Islas_Centrales` y `_Tpl_BAER_Islas_Grass_Patches` (bajo `SEC_09`).
     - **Auditorio y TWR (`42520a6`):** preservar puertas ahumadas de ancho completo en auditorio PB y la exclusión ya aplicada de `Realismo_Volumetria_Hero` en `VL_Interior_TWR`.
5. **Protección de los 9 `LOCKED_MATERIALS` en disco:**
   - En el `.blend` maestro editable, NO alterar destructivamente estos 9 materiales bloqueados:
     `Pared_Estuco_Azul_Aviacion`, `Int_Terrazzo_PB_Gris`, `Int_Azul_Liso_PB`, `Int_Techo_Blanco_Mate`, `Int_Pared_Blanca_Satin`, `Int_Zocalo_Gris_Medio`, `Int_Terrazzo_Escalera_Claro`, `Int_Gris_Tablero_Medio`, `Int_Metal_Oscuro`.
   - Todas las mejoras de texturas 4K y Principled BSDF v2 sobre estos 9 materiales se aplicarán **en memoria al renderizar** mediante el módulo de Swap 4K y el hook de Blender 4.5 (Fase 2 y Fase 3).
6. **Seguridad de instancias al purgar (CRÍTICO):**
   - Varias colecciones de plantillas (`Taller_Tpl_multimeter`, `Comedor_Tpl_Planta_Ficus`, `Taller_Tpl_rotary_engine_stand`, `_Tpl_Date_Palm_SVBC`, `_Tpl_Bosque_Oeste_Inst`, `_Tpl_Bosque_Norte_Inst`, `_Tpl_BAER_Islas_Grass_Patches`, `SEC_09_Plantillas_Tecnicas_Ocultas`) contienen objetos con `hide_render=True` o excluidos que **SÍ están activos** a través de `Empty.instance_collection` o nodos `Geometry Nodes` (`COLLECTION_INFO` / `OBJECT_INFO`, ej. `GN_BAER_Grama3D_Islas_Centrales`).
   - **JAMÁS** purgar objetos/imágenes sin trazar primero el grafo completo de alcanzabilidad (directos + `Empty.instance_collection` + `Geometry Nodes` + `M2_Sim_Estado_SIMULADOR`).
7. **Higiene de código y CI:**
   - Usar `scripts/iuac_core/paths.py` (cero rutas personales hardcodeadas, cero correos personales).
   - Cero `SyntaxWarning` (`python -W error::SyntaxWarning -m py_compile ...`).
   - Mantener `pytest -v` y `python scripts/build_master_pipeline.py --dry-run` en 100% PASS.
8. **Prohibición de degradación de calidad y Protocolo de Fallback en Dos Rutas (CRÍTICO):**
   - **NUNCA** degradar calidad para "hacer que quepa" o sobrevivir en una T4 agotada: prohibido bajar `tex_limit` a `2048`/`1024`/`512`, bajar `samples` por debajo de `128 spp`, bajar resolución, apagar texturas 4K en cuadro, cambiar `AgX` a `Filmic` o hacer fallback a `CPU`.
   - **Reintentos permitidos en la misma T4 (0% pérdida visual):** `OPTIX` → `CUDA` → `CUDA + tile_size=256 + frustum_culling`, manteniendo idénticos `128 spp`, `tex_limit = OFF`, texturas 4K en cuadro, resolución 100% y `AgX`.
   - **Ruta A — Cuota/vida/sesión agotada (`SWAP_NEW_T4`):** si la T4 se queda sin cuota/tiempo de vida, pierde GPU (`nvidia-smi` falla) o se desconecta la sesión Colab → pausar limpiamente con checkpoint 100% reanudable (`T4_HANDOFF_NEEDED.json`) y avisar al usuario de inmediato para relevar a **otra T4**.
   - **Ruta B — OOM físico real (`ESCALATE_HIGHER_RAM_GPU`):** si persiste OOM (`rc in (-9, 137)`) incluso tras `CUDA + tile_size=256 + frustum_culling` → **NO pedir otra T4 igual** (tiene los mismos `12.67 GiB` de Host RAM); emitir diagnóstico exacto (`top 10` objetos/texturas vivas y RAM pico) para escalar solo esa toma a una GPU con más RAM (ej. **Colab L4 `53 GB` RAM**) o ajustar el culling de esa cámara.

---

## 1. Diagnóstico Cuantitativo Base (Auditoría Directa de `10_MAESTRO_REALISMO_L4.blend`)

### 1.1 Asimetría de Memoria en Google Colab Tesla T4
| Recurso T4 | Capacidad Física | Uso Actual Medido | Diagnóstico |
|---|---:|---:|---|
| **GPU VRAM (Tesla T4 GDDR6)** | `15.00 GiB` (`15,360 MiB`) | `3.52 – 4.95 GB` por View Layer (`7.43 GB` de texturas activas totales en `ViewLayer` maestro, incluyendo instancias/GN) | **Holgada (> 10 GB libres).** Creció tras los commits del `28–29/12`, pero no es el cuello de botella actual. |
| **Host CPU RAM (Colab gratis)** | `12.67 GiB` (~`11.1 GiB` útiles) | `8.86 GB` en probe 540p (`renders/storyboard/l5_poc/report_probe.json`) hasta `11.05 GB` en PB (`renders/trabajo/00_realismo_qa/lookdev_v2_qa_2k/benchmark_t4_results.json`) | **Cuello de botella crítico.** A `< 1.6 GB` del OOM kill (`rc=-9`/`137`). |

### 1.2 Inventario Exacto de `10_MAESTRO_REALISMO_L4.blend`
- **Archivo en disco:** `1,043.01 MiB` (`1,093,670,948 B`, MD5 `7d3c71caf60ebe6ecdadd2fd75999598`, `zstd`), con **`823.8 MB` de imágenes empaquetadas** (`+93.2 MB` respecto a la auditoría previa).
- **Objetos / Geometría:** `12,967` objetos, `10,488` mesh objects, `8,135` mallas únicas (`4,634,469` polígonos únicos; `10,602,693` instanciados directos + `57` objetos con `Geometry Nodes`), `2,510` materiales, `150` luces, `125` cámaras.
- **Imágenes:** `2,397` totales (`2,328` realmente alcanzables incluyendo instancias/GN/World = **`7,434.1 MB` RealVRAM / `791.3 MB` disco**; **`69` verdaderamente muertas/inalcanzables** = `314.6 MB` VRAM / `32.5 MB` disco).
  - Distribución por resolución: `<=256`: `107`, `257..512`: `1,426`, `513..1024`: `473`, `1025..2048`: `378`, `>2048`: `13` (incluye set `asphalt_02_*_4k`, `VideoPhone_*` 4K, `svbc_iuac_ortho_z18/z19_4k`, `SVBC_ORTHOPHOTO_SAT` `2304²`, `kloofendal_48d_*_4k.exr`, `faldon_baer_lateral_4k.png`).
  - Formatos en cabecera: `JPG_p8_c3`: `1,121`, `PNG_bd8_ct2`: `761`, `PNG_bd8_ct6`: `145`, `JPG_p8_c1`: `158`, `PNG_bd8_ct0`: `177`, `PNG_bd16_*`: `24` (`ct2: 12`, `ct0: 9`, `ct6: 3`), `EXR`: `11` (`+5` nuevos respecto a los `6` previos).
  - Sufijos `.NNN`: `1,025` imágenes.
- **Defaults peligrosos guardados en el `.blend`:** `use_simplify = False`, `simplify_subdivision_render = 6`, `samples = 64`, `210` modificadores `SUBSURF` activos (**`5` con `render_levels >= 2`** en `PB_Ala_Este_02B_Integrada`: `PB_RecP_BK_MonitorDell_Housing.001` en nivel **`4`**, `PB_RecP_BK_MonitorDell_Stand.001` en nivel **`3`**, y `PB_RecP_BK_MonitorDell_p2 jack.001` / `usb.001` / `usb2.001` en nivel `2`).

### 1.3 Los 5 Cuellos de Botella Medidos que Causan los OOM y Borrosidad
1. **BUG CRÍTICO en View Layers (`SEC_05` filtrado a todos los interiores):**
   - `SVBC_Pistas_15_33_y_02_20` está listado en `objetos_protegidos_siempre` en `04_Trabajo en equipo/sectores_escena.json` y pertenece a `02_Pistas_Calles_Plataformas` (hija de `SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves`).
   - En `scripts/iuac_core/sectores.py`, `_ensure_protected_ancestors_active()` fuerza `SEC_05.exclude = False`, lo que deja activas las **15/15 subcolecciones de `SEC_05`** (hangares, aeronaves, terminal, terrenos, subestación y la nueva `Realismo_Zona_Oeste_ARFF` del commit `7410afe` —que además aún falta declarar en `04_Trabajo en equipo/sectores_escena.json`, igual que `_Tpl_BAER_Islas_Grass_Patches` en `SEC_09`—) en **todos los View Layers interiores** (cifras medidas de VRAM viva incluyendo instancias/GN):
     - `VL_Interior_APP` (sala sin ventanas): **`3,520.9 MB` (`738` imgs, `3,075` reachObjs)** con `SEC_05` (`15/15`) y `SEC_01` activos.
     - `VL_Interior_PB_Ala_Este`: **`4,790.7 MB` (`1,435` imgs, `6,443` reachObjs)** con `SEC_05` (`15/15`).
     - `VL_Interior_PA`: **`3,859.3 MB` (`777` imgs, `4,396` reachObjs)** con `SEC_05` (`15/15`).
     - `VL_Interior_Comedor`: **`4,752.2 MB` (`941` imgs, `5,449` reachObjs)** con `SEC_05` (`15/15`).
     - `VL_Interior_TWR`: **`4,947.9 MB` (`1,033` imgs, `6,088` reachObjs)** (ya excluye `Realismo_Volumetria_Hero` desde `42520a6`).
     - `VL_Exterior_Aereo_50km`: **`4,682.6 MB` (`870` imgs, `6,010` reachObjs)**; `VL_Exterior_Cercano_Fachada`: **`4,634.6 MB` (`867` imgs, `5,965` reachObjs)**.
   - Además, `_Tpl_Bosque_Oeste_Inst` y `_Tpl_Bosque_Norte_Inst` están como colecciones raíz activas fuera de `SEC_09_Plantillas_Tecnicas_Ocultas`.
2. **Cap global destructivo `texture_limit_render = "1024"` y desajustes activos en runners:**
   - Activo en `scripts/iuac_core/render_profile.py`, `colab/colab_video_render.py`, `colab/colab_qa_multicam.py`, `colab/pool_t4_worker.py`, `scripts/realismo/recrear_v6_7_hiperrealista_t4.py` y `scripts/storyboard/render_storyboard_l4_t4.py` (`zone_tex_limit()` capa exteriores a `1024` e interiores a `2048` y permite fallback silencioso a `Filmic`/`CPU`).
   - Además existen dos bugs activos en `main`: `scripts/realismo/render_piloto_l4.py` usa default `--tex-limit NONE` (en vez del enum válido `"OFF"`), y `colab/pool_t4_worker.py` envía `--frame-start`/`--frame-end`/`--frame-step` cuando `colab/colab_video_render.py` solo acepta `--start`/`--end`/`--step` (y aún no implementa `--prune-excluded`, `--no-placeholder` ni `--existing-dir` pese a la nota en `estado_modulos.json`).
   - Re-escala a `1024 px` **todas** las texturas en Cycles, incluido el HDRI 4K del cielo (`4096×2048` → `1024×512`, generando nubes borrosas en `qa_v2_01_ext_fachada_baer_2k.png`) y las ortofotos 4K (`qa_v2_02_ext_aerea_golden_2k.png`). No evita la carga inicial en Host RAM del `.blend` empaquetado.
3. **`552` mapas escalares `Non-Color` guardados en 3/4 canales RGB/RGBA (`1,097.0 MB` desperdiciados):**
   - Roughness, AO, Metallic, Bump y Alpha ocupan `4 bytes/px` en vez de `1 byte/px` (escala de grises real 1-canal `L` en Cycles).
4. **Regresiones puntuales 4K / EXR 32-bit / PNG 16-bit (`~750 MB` VRAM / `~1,180 MB` Host RAM):**
   - `PB_RecP_BK_IPPhone_YealinkT58Pro.003` (teléfono de 22 cm en PB): 3 texturas `4096×4096` (`VideoPhone_material_BaseColor.png`, `VideoPhone_material_Normal.png`, `VideoPhone_material_Metallic.png-VideoPhone_material_Roughn.002`) = **`192 MB` VRAM**.
   - **6 mapas nuevos de Grama v9 (`6c1d24f`, `+144 MB` VRAM / `~280 MB` Host RAM):** `grass_medium_01_nor_gl_2k.exr` (`32 MB` VRAM, `7.05 MB` disco), `grass_medium_01_rough_2k.exr` (`32 MB` VRAM), `grass_medium_01_alpha_2k.png` (`PNG 16-bit`, `8 MB` VRAM), `grass_bermuda_01_nor_gl_2k.exr` (`32 MB` VRAM, `5.28 MB` disco), `grass_bermuda_01_rough_2k.exr` (`32 MB` VRAM), `grass_bermuda_01_alpha_2k.png` (`PNG 16-bit`, `8 MB` VRAM).
   - `asphalt_02_disp_4k.exr`: `4096×4096` EXR (`128 MB` VRAM / `256 MB` Host RAM) sin displacement adaptativo real (`simplify_subdiv = 0`).
   - `asphalt_02_nor_gl_4k.jpg`: `16.60 MB` en disco (JPEG sobre-inflado).
   - `kloofendal_48d_partly_cloudy_puresky_4k.exr`: `72.14 MB` disco, 32-bit float (`d=128`, `128 MB` Host RAM) en vez de Half-Float 16-bit EXR (`~18–22 MB` disco, `64 MB` Host RAM). *(Discrepancia documental: `empalme_maestro.json` cita `kloofendal_38d_partly_cloudy_puresky_4k.exr half16`, pero la imagen real empaquetada en `10_MAESTRO_REALISMO_L4.blend` sigue siendo `kloofendal_48d_partly_cloudy_puresky_4k.exr`.)*
   - `WoodFineVeneerOakLarge001_NRM16_4K.tif` (`2048×2048`, PNG-16bit, `32 MB` VRAM) y `.002` (`1024×1024`, `8 MB`), usados solo en bandejas/marcos de pizarras en `M1_PA_Planta_Alta_Integrada`.
   - `grass_medium_02_nor_gl.png.001` (EXR, `32 MB`), `grass_medium_02_rough.png.001` (EXR, `32 MB`), `grass_medium_02_alpha.png.001` (PNG-16bit, `8 MB`), más 14 mapas 16-bit de props pequeños (`shrub_02/04_*`, `nettle_plant_*`, `cardboard_box_01_*`, `multi_cleaner_bottle_*`, `Wrench_Highpoly_*`, `Furniture Wood 2_Normal.exr`).
   - `69` imágenes verdaderamente inalcanzables (`314.6 MB` VRAM), incluyendo `grass_medium_01_nor_gl/rough/alpha.png.001` (`72 MB` EXR/16-bit) y `vidpfdt_2K_Displacement.exr.003` (`32 MB` EXR).
5. **Multiplicación de Host RAM (`2.5×–3×`) por `.blend` empaquetado + `use_persistent_data = True`:**
   - Un `.blend` con `823.8 MB` empaquetados carga en Host RAM todas las imágenes de todos los sectores antes de podar, y `use_persistent_data = True` añade `+3.65 GB` de RAM pico (`11.05 GB` vs `7.4 GB` medido en `benchmark_t4_results.json`).

---

## 2. Arquitectura Objetivo y Presupuesto de Memoria T4

| Métrica por View Layer típico | Estado Actual (Cap `1024`, empaquetado, bug `SEC_05`) | Objetivo Post-Ejecución (Paquete desempaquetado + Swap 4K selectivo + `tex_limit=OFF`) |
|---|---:|---:|
| Peso `.blend` en `/content/` | `1,043.01 MiB` (`1,093.7 MB`) | `~190 – 240 MB` (+ carpetas `tex_base/` y `tex_4k/` leídas bajo demanda) |
| `VL_Interior_APP` VRAM real | `3,520.9 MB` (`738` imgs) | `<= 600 MB` (`<= 250` imgs, con héroes interiores en 4K) |
| `VL_Interior_PB_Ala_Este` VRAM real | `4,790.7 MB` (`1,435` imgs) | `<= 1,700 MB` (con terrazzo/muros/madera PB en 4K) |
| `VL_Interior_PA` VRAM real | `3,859.3 MB` (`777` imgs) | `<= 1,350 MB` (con pisos/muros/escritorios PA en 4K) |
| `VL_Exterior_Aereo_50km` VRAM real | `4,682.6 MB` (`870` imgs, cap 1K) | `~3,600 – 4,800 MB` (**con héroes 4K + cielo 4K + ortofotos 4K + ARFF 2K + grama 8-bit**) |
| **Pico Host CPU RAM en Colab T4 (`12.67 GiB`)** | **`8,862 – 11,046 MB`** | **`4,500 – 7,200 MB`** (**Gate duro: `< 8,200 MB`**) |
| **GPU VRAM en Colab T4 (`15.0 GiB`)** | `3,521 – 4,948 MB` por View Layer | **`3,500 – 6,500 MB`** (**Gate duro: `< 10,000 MB`**) |
| Backend Cycles + Denoiser | `CUDA` + `OPENIMAGEDENOISE` | **`OPTIX` raytracing** (`~30–40%` más rápido) + **`OPENIMAGEDENOISE` GPU** |

**Fórmula obligatoria de codificación por material Hero 4K (100–148 MB/material en vez de 256 MB):**
- `Base Color`: `4096×4096` JPEG `quality=90, optimize=True, progressive=False` → `64 MB` VRAM (`~2.5–4 MB` disco).
- `NormalGL`: `4096×4096` JPEG `quality=92, subsampling=0` o PNG 8-bit (`64 MB`) para héroes primer plano; `2048×2048` (`16 MB`) + micro-bump procedural World-Space para superficies medias/lejanas.
- `Roughness`: `4096×4096` **1-canal Grayscale `L`** (PNG/JPEG `mode="L"`) → **`16 MB` VRAM** (`1 byte/px` en Cycles).
- `AO` / `Metallic`: `2048×2048` **1-canal Grayscale `L`** → **`4 MB` VRAM** (o empaquetado ORM `R=AO, G=Rough, B=Metal`).
- `Displacement`: **PROHIBIDO EXR 32-bit 4K**; si se usa para bump, 1-canal `L` `2048×2048` (`4 MB`).
- `HDRI Cielo 4K`: `4096×2048` **EXR 16-bit Half-Float (`ZIP`)** → `64 MB` VRAM / `~18–22 MB` disco.

---

## 3. FASE 1 — Desbloqueo de RAM T4 y Corrección de Fugas (Ejecutar Primero)

### Tarea 1.1 — Corregir Bug de Fuga `SEC_05`, Limpiar `VL_Interior_*` y Reubicar `_Tpl_Bosque_*`
**Archivos a modificar:**
- `04_Trabajo en equipo/sectores_escena.json`
- `scripts/iuac_core/sectores.py`
- `scripts/realismo/organizar_sectores_y_viewlayers_maestro.py`
- `tests/test_iuac_core.py`

**Cambios exactos:**
1. En `04_Trabajo en equipo/sectores_escena.json`:
   - Sacar `"SVBC_Pistas_15_33_y_02_20"` de `"objetos_protegidos_siempre"` y moverlo a una nueva clave `"objetos_protegidos_exteriores": ["SVBC_Pistas_15_33_y_02_20"]`. Dejar en `"objetos_protegidos_siempre"` únicamente `["INT_FINAL_Edificio_IUAC_Root", "Sol_SVBC_Barcelona"]`.
   - En `"SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves" -> "colecciones"`, agregar `"Realismo_Zona_Oeste_ARFF"` (completa los `15/15` hijos declarados desde `7410afe`).
   - En `"SEC_09_Plantillas_Tecnicas_Ocultas" -> "colecciones"`, agregar `"_Tpl_Bosque_Oeste_Inst"`, `"_Tpl_Bosque_Norte_Inst"` y `"_Tpl_BAER_Islas_Grass_Patches"`.
   - En `"view_layers" -> "VL_Interior_APP" -> "exclude"`, agregar explícitamente:
     `"01_Ext_Ala_Derecha_IUAC"`, `"02_Ext_Torre_Vidrio_y_TWR"`, `"03_Ext_Cuerpo_Central_BAER"`, `"04_Ext_Ala_Izquierda_Guardia"`, `"05_Ext_Fachada_Airside"`, `"07_Respaldo_Interior_Temporal"`, `"M1_Empalmes_y_Huecos"`, `"Realismo_Luz_Marquesina_BAER"`, `"Realismo_Light_Portals"`, `"Realismo_Volumetria_Hero"` (manteniendo `00_Slot_Edificio_IUAC_M1_M2` activo para proteger `INT_FINAL_Edificio_IUAC_Root`).
   - En `"view_layers" -> "VL_Interior_PB_Ala_Este" -> "exclude"`, agregar `"04_Ext_Ala_Izquierda_Guardia"`, `"05_Ext_Fachada_Airside"`, `"07_Respaldo_Interior_Temporal"`.
   - En `"view_layers" -> "VL_Interior_PA" -> "exclude"`, agregar `"04_Ext_Ala_Izquierda_Guardia"`, `"05_Ext_Fachada_Airside"`, `"07_Respaldo_Interior_Temporal"`, `"Realismo_Volumetria_Hero"`.
   - En `"view_layers" -> "VL_Interior_TWR" -> "exclude"`, agregar `"07_Respaldo_Interior_Temporal"` y **conservar** `"Realismo_Volumetria_Hero"` (ya añadido en `42520a6`).
   - **CRÍTICO (`3b8e78b`): NO excluir `"07_Respaldo_Interior_Temporal"` en `"VL_Exterior_Aereo_50km"` ni en `"VL_Exterior_Cercano_Fachada"`** — contiene `143` objetos visibles de cierre ligero del pasaje PB, hall y recepción (`0` luces/LEDs) necesarios para que no aparezca un vacío negro tras las puertas de vidrio exteriores. Excluirlo únicamente en los View Layers interiores (`VL_Interior_APP`, `VL_Interior_PB_Ala_Este`, `VL_Interior_PA`, `VL_Interior_Comedor`, `VL_Interior_TWR`).
2. En `scripts/iuac_core/sectores.py`:
   - Actualizar `_collect_protected_cols()` para aceptar `vl_id`: solo proteger `"objetos_protegidos_exteriores"` cuando `vl_id in ("ViewLayer", "VL_Exterior_Aereo_50km", "VL_Exterior_Cercano_Fachada", "VL_Interior_TWR")`.
   - Corregir `_ensure_protected_ancestors_active(root_lc, protected_cols, exclude_names, changed)` (CRÍTICO): cuando se des-excluye un ancestro que contenía una colección protegida (por ejemplo `SEC_01` porque contiene `00_Slot_Edificio_IUAC_M1_M2`), **re-aplicar `exclude = True`** a todos los hijos hermanos que estén en `exclude_names` (o cuyo ancestro inmediato estuvo en `exclude_names`), impidiendo que la semántica RNA de Blender re-active colecciones hermanas no deseadas.
   - En `diagnosticar_sectores()`, agregar reporte de `sec05_excluido_en_interiores` y verificar que en `VL_Interior_APP`, `VL_Interior_PB_Ala_Este`, `VL_Interior_PA` y `VL_Interior_Comedor`, `SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves` tenga `effective_exclude == True` y `0/15` hijos activos.
3. En `tests/test_iuac_core.py`:
   - Añadir test unitario `test_sectores_contract_excludes_sec05_in_interiors_and_contains_forest_tpls` validando `sectores_escena.json` y lógica de `_collect_protected_cols` / `_ensure_protected_ancestors_active` con stubs ligeros.

### Tarea 1.2 — Crear `scripts/realismo/sanear_memoria_t4_l8.py` (Saneamiento Profundo de Memoria y Formatos)
Crear un script idempotente, ejecutable en Python del sistema (controller con Pillow/OpenEXR/numpy) + worker Blender `3.6.23 LTS` (`--factory-startup`), con CLI:
```bash
python scripts/realismo/sanear_memoria_t4_l8.py \
  --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend \
  --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \
  --report-json 04_Trabajo\ en\ equipo/00_Integracion_Final/reporte_saneamiento_l8.json
```

**Operaciones exactas (en orden):**
1. **Organizar sectores y View Layers** invocando la lógica corregida de `scripts/iuac_core/sectores.py` y `organizar_sectores_y_viewlayers_maestro.py` (mueve `_Tpl_Bosque_Oeste_Inst` y `_Tpl_Bosque_Norte_Inst` a `SEC_09` y regenera todos los `VL_*`).
2. **Snapshots de integridad pre-proceso:**
   - Fingerprint MD5 de fachadas (`01_Ext_*..05_Ext_*` + `Fachada_Este_34v_Modificada`).
   - Firmas de los 9 `LOCKED_MATERIALS` (nodos, enlaces, valores).
   - Matrices `matrix_world` de `INT_FINAL_Edificio_IUAC_Root` y `SVBC_Pistas_15_33_y_02_20`.
   - Estado de `M2_Sim_Estado_REAL` y `M2_Sim_Estado_SIMULADOR`.
3. **Purga segura por alcanzabilidad real (NO destructiva de instancias):**
   - Construir `reachable_objs` desde `ViewLayer` + todos los objetos dentro de `M2_Sim_Estado_SIMULADOR` (para preservar modo simulador TWR) + expansión recursiva de `Empty.instance_collection`, `o.parent`, modificadores `NODES` (`node_group` + inputs de `OBJECT`/`COLLECTION` + `COLLECTION_INFO`/`OBJECT_INFO`).
   - Identificar imágenes NO referenciadas por ningún material de `reachable_objs` ni por `scene.world` (en auditoría actual: ~`66–69` imágenes, excluyendo las 3 de `M2_Sim_Estado_SIMULADOR`, ahorrando `~299 MB` VRAM, incluyendo `grass_medium_01_nor_gl/rough/alpha.png.001` y `vidpfdt_2K_Displacement.exr.003`). Desvincular de materiales sin usuarios y purgar con `orphans_purge` (×3).
4. **Correcciones quirúrgicas de texturas anómalas (vía worker Pillow/numpy fuera de la RAM de Blender):**
   - **Props pequeños `>= 2048 px`:** detectar cualquier imagen usada únicamente en objetos con diagonal máxima `< 1.5 m` (excepto listas `READABLE` / pantallas / señalética / logos) y reescalar a `512×512` (esto corrige automáticamente `VideoPhone_material_BaseColor.png`, `VideoPhone_material_Normal.png` y `VideoPhone_material_Metallic.png-VideoPhone_material_Roughn.002` de `4096×4096` → `512×512`, ahorrando **`189 MB` VRAM**).
   - **Conversión universal a 1-canal Grayscale `L` (`1 byte/px` en Cycles):** para TODA imagen con `colorspace != "sRGB"` que NO sea Normal map ni ORM/ARM multicanal ni tenga canal Alpha activo conectado (`alpha_linked`), verificar si es acromática (`max(|R-G|, |R-B|) <= 2` en `uint8`). Si lo es, guardar en modo `L` (`PNG` `optimize=True` para máscaras/alpha/metal/disp; `JPEG` `L` `quality=90, optimize=True` para AO/Roughness `>= 512 px` cuando reduce tamaño). Ahorro objetivo: **`~1,050–1,100 MB` VRAM y Host RAM** (`552` imágenes).
   - **Eliminación de EXR 32-bit y PNG 16-bit innecesarios:**
     - `asphalt_02_disp_4k.exr` (`4096×4096` EXR, `128 MB` VRAM / `256 MB` Host RAM): convertir a PNG 8-bit 1-canal `L` `2048×2048` (`4 MB` VRAM; `-124 MB` VRAM / `-252 MB` Host RAM).
     - `asphalt_02_nor_gl_4k.jpg` (`16.6 MB` disco): recomprimir a JPEG `quality=92, subsampling=0, optimize=True` (`~3.5–4.5 MB` disco).
     - `kloofendal_48d_partly_cloudy_puresky_4k.exr` (`72.14 MB` disco, 32-bit float): convertir a **EXR 16-bit Half-Float con compresión `ZIP`** (vía Blender `save_render`/compositor o OpenImageIO/`cv2`/`imageio` half-float verificando preservación del pico solar `> 99%` de luminancia relativa) → `~18–22 MB` disco y `-64 MB` Host RAM.
     - **6 mapas activos de Grama v9 (`6c1d24f`):** `grass_medium_01_nor_gl_2k.exr`, `grass_medium_01_rough_2k.exr`, `grass_medium_01_alpha_2k.png`, `grass_bermuda_01_nor_gl_2k.exr`, `grass_bermuda_01_rough_2k.exr`, `grass_bermuda_01_alpha_2k.png` → convertir a `1024×1024` PNG 8-bit (`RGB` para normal, `L` 1-canal para rough y alpha; ahorro **`-132 MB` VRAM / `~260 MB` Host RAM**) manteniendo las copias muertas `.png.001` purgadas en el paso 3.
     - `grass_medium_02_nor_gl.png.001` (EXR), `grass_medium_02_rough.png.001` (EXR), `grass_medium_02_alpha.png.001` (PNG-16bit): convertir a `1024×1024` PNG 8-bit (`RGB` para normal, `L` para rough y alpha) → `-66 MB` VRAM.
     - `WoodFineVeneerOakLarge001_NRM16_4K.tif` y `.002` (16-bit en marcos de pizarra PA): convertir a `1024×1024` PNG 8-bit `RGB` → `-32 MB` VRAM.
     - Resto de props pequeños en PNG 16-bit (`shrub_02_*`, `shrub_04_*`, `nettle_plant_*`, `cardboard_box_01_*`, `multi_cleaner_bottle_*`, `Wrench_Highpoly_*`, `Furniture Wood 2_Normal.exr`): convertir a PNG 8-bit (`RGB` normal, `L` escalares).
5. **Deduplicación y Defaults seguros:**
   - Deduplicar imágenes por `(pixel_sha256, colorspace)` y materiales exactos no bloqueados (revisando `Pared_Pintura_Blanca_Cepillada` / `.001` / `.002`).
   - Recortar todos los `SUBSURF` activos a `render_levels <= 1` (corrige los **`5` modificadores `SUBSURF >= 2`** en `PB_Ala_Este_02B_Integrada`: `PB_RecP_BK_MonitorDell_Housing.001` nivel `4`, `Stand.001` nivel `3`, `p2 jack.001` / `usb.001` / `usb2.001` nivel `2`).
   - Guardar en el `.blend` defaults seguros de alta calidad: `use_simplify = True`, `simplify_subdivision_render = 0`, `samples = 128`, `use_adaptive_sampling = True`, `adaptive_threshold = 0.010`, `adaptive_min_samples = 32`, `sample_clamp_direct = 0.0`, `sample_clamp_indirect = 10.0`, `denoiser = "OPENIMAGEDENOISE"`, `denoising_input_passes = "RGB_ALBEDO_NORMAL"`, `use_persistent_data = False`.
6. **Aserciones post-proceso obligatorias** (abortar sin guardar si falla cualquiera):
   - `facade_intact == True`, `locked_mats_intact == True`, `max_matrix_delta < 1e-6` en `INT_FINAL_Edificio_IUAC_Root` y `SVBC_Pistas_15_33_y_02_20`, `twr_dual_preserved == True`, `unpacked_images == 0`, `VL_Interior_APP` sin `SEC_05` ni fachadas, `07_Respaldo_Interior_Temporal` intacto (`143` objetos activos en exteriores), `Isla_Central_Cesped_*` a `Z ≈ 0.1400 m` y `Ext_Acera_Concreto_Losas_BAER_1022` conservando `BAER_Losas_Brick_Map_1022`.
7. **Actualizar también `scripts/estandarizar_blend_iuac.py`** para que en futuras corridas del pipeline maestro aplique siempre la conversión universal a 1-canal `L` (sin el piso de 250 KB) y el recorte de EXR/16-bit no-HDRI.

---

## 4. FASE 2 — Paquete Desempaquetado + Librería Externa 4K + Swap Dinámico T4

### Tarea 2.1 — Script Exportador de Paquete Desempaquetado (`scripts/realismo/exportar_paquete_render_t4.py`)
Crear script que toma `10_MAESTRO_REALISMO_L8_OPT.blend` (solo lectura) en Blender `3.6.23 LTS` y genera el paquete ligero para Colab T4:
- **Destino:** `escenas/trabajo/00_realismo/render_pkg_t4/`
  - `10_MAESTRO_T4_UNPACKED.blend` (~`180–220 MB`, `compress=True`, `0` imágenes empaquetadas).
  - `tex_base/` con todas las imágenes desempaquetadas deduplicadas por `sha256[:16]` + extensión limpia, enlazadas por **ruta relativa POSIX** (`//tex_base/<hash>_<stem>.<ext>`).
  - `manifest_render_pkg.json` con: `source_md5`, `blend_mb`, `tex_base_count`, `tex_base_mb`, y mapa `view_layer -> [lista de archivos tex_base requeridos]` (para poder copiar a Colab SSD solo lo necesario o el paquete completo).
- **Verificación obligatoria del script:** reabrir `10_MAESTRO_T4_UNPACKED.blend` en Blender `3.6.23 LTS` en modo solo lectura y verificar `missing_files == 0` (`bpy.ops.file.report_missing_files` / `Path(bpy.path.abspath(im.filepath)).is_file()` para todas las imágenes activas).

### Tarea 2.2 — Librería Selectiva Hero 4K (`04_Trabajo en equipo/catalogo_hero_4k.json` + `scripts/realismo/preparar_libreria_4k_hero.py`)
Crear el catálogo declarativo `04_Trabajo en equipo/catalogo_hero_4k.json` y el script `scripts/realismo/preparar_libreria_4k_hero.py` que descarga desde la API oficial de Poly Haven (`https://api.polyhaven.com/files/<slug>`) y convierte automáticamente cada mapa con la regla de canales óptima (Diff 4K JPG q=90, Nor 4K JPG 4:4:4 q=92 o 2K, Rough 4K 1-canal `L`, AO 2K 1-canal `L`, HDRI 4K EXR 16-bit Half-Float `ZIP`), guardando en `escenas/assets/textures_4k_hero/` (Google Drive; NO commitear binarios a GitHub).

**Tabla exacta de los 22 materiales Hero 4K prioritarios (mapeados a nombres reales en `10_MAESTRO_REALISMO_L4.blend`):**

| # | Zona / View Layer | Material(es) exacto(s) en `.blend` | Fuente / Slug Poly Haven | Mapas 4K/2K en `textures_4k_hero/` | VRAM est. |
|---:|---|---|---|---|---:|
| 1 | Exterior Fachada | `Pared_Estuco_Azul_Aviacion` *(swap en memoria)* | `painted_plaster_wall` | `diff` 4K, `nor_gl` 4K, `rough` 4K (`L`), `ao` 2K (`L`) | `148 MB` |
| 2 | Exterior Azotea | `Membrana_Azotea_Rojo_Terracota_PBR` | `bitumen` | `diff` 4K, `nor_gl` 4K, `rough` 4K (`L`), `ao` 2K (`L`) | `148 MB` |
| 3 | Exterior Aceras | `Ext_Acera_Concreto_Losas`, `Ext_Acera_Concreto_Losas_BAER_1022` *(preservar `BAER_Losas_Brick_Map_1022` a `-10.22°`)*, `Comedor_Acera_Concreto` | `concrete_pavers` | `diff` 4K, `nor_gl` 4K, `rough` 4K (`L`) | `144 MB` |
| 4 | Exterior Concreto | `Concreto_Alero_Gris_Claro`, `Amarillo_Brocal_Vial`, `M3_Concreto_Claro`, `BAER_Concreto_Lavado_Calido` | `painted_concrete` | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`) | `96 MB` |
| 5 | Exterior Estuco | `Comedor_Estuco_Blanco_Fachada`, `Dep_Estuco_Blanco` | `white_plaster_02` | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`) | `96 MB` |
| 6 | Exterior Hangares | `Techo_Corrugado_Hangares_PBR`, `Mat_INTB_Galpon_Techo_Corrugado_2K` | `corrugated_iron` | `diff` 4K, `nor_gl` 4K, `rough` 4K (`L`) | `144 MB` |
| 7 | Exterior Hangares / ARFF | `Mat_INTB_Galpon_Muro_Concreto_2K`, `Mat_M4_Edif_Muro_Concreto` *(suite `Mat_ARFF_*` ya en Poly Haven 2K: proteger `Mat_ARFF_Muro_Concreto`, `Mat_ARFF_Suelo_Compuesto_PH2K`, `Mat_ARFF_Concreto_Losa_PH2K`, `Mat_ARFF_Techo_Naranja_Metal`, `Mat_ARFF_Techo_Gris_Metal`; promover a 4K solo si están `IN_FRUSTUM` cercanos)* | `concrete_wall_008` | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`) | `96 MB` |
| 8 | Exterior Terrazas | `Ext_Concreto_Patio_Terrazas_PBR`, `Concreto_Lavado_Terrazas_PBR` | `gravel_concrete_03` | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`) | `96 MB` |
| 9 | Vialidad / Pistas | `Ext_Asfalto_Aeropuerto_PBR`, `Ext_Asfalto_Bahias_PBR`, `M3_Asfalto_Vial_PBR` | `asphalt_02` + `asphalt_04` | `diff` 4K, `nor_gl` 4K, `rough` 4K (`L`), `ao` 2K (`L`) *(sin EXR disp)* | `148 MB` |
| 10 | Terreno / Suelos | `Mat_Suelo_Terroso_PolyHaven_SVBC` | `forrest_ground_01` + `brown_mud_dry` | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`) | `96 MB` |
| 11 | Terreno / Grama | `M3_Grama_Silvestre` *(NO tocar `Ext_Cesped_PBR`: es tierra orgánica oscura bajo `BAER_Grama3D_Islas_Centrales`; preservar `Mat_BAER_Medium_01_Official` y `Mat_BAER_Bermuda_01_Official`)* | `aerial_grass_rock` | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`) | `96 MB` |
| 12 | Ortofotos | `Mat_M4_Terreno_IUAC_z19_PBR` + z18 | `svbc_iuac_ortho_z18_4k`, `z19_4k` (locales) | Ya en 4K JPG (`64 MB` c/u); asegurar `tex_limit=OFF` | `128 MB` |
| 13 | Cancha FIBA | `Mat_Cancha_FIBA_4K` | Local existente 4K | Ya en 4K; asegurar `tex_limit=OFF` | `64 MB` |
| 14 | Interior PB Terrazzo | `Int_Terrazzo_PB_Gris`, `Int_Terrazzo_Escalera_Claro` *(swap en memoria)* | `terrazzo_slab_02` (Poly Haven) o mapa local 4K | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`) | `96 MB` |
| 15 | Interior Muros | `Pared_Pintura_Blanca_Cepillada`, `Int_Pared_Blanca_Satin` *(swap en memoria)* | `painted_plaster_wall` (compartido #1) | Reutiliza #1 (`0 MB` extra) | `0 MB` |
| 16 | Interior Recepción | `RecP_Concreto_Panel`, `PB_RecP_Estuco_Pedroso_Renovado` | `concrete_floor_worn_001` | `diff` 4K, `nor_gl` 4K, `rough` 4K (`L`) | `144 MB` |
| 17 | Interior Madera | Mostrador recepción, puertas, escritorios (`oak_veneer_01`, `natural_walnut_veneer`) | `oak_veneer_01` + `natural_walnut_veneer` | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`) | `96 MB` |
| 18 | Interior Baños | `Bano_Piso_Granito_Gris.002` | `floor_tiles_02` / granito 4K | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`) | `96 MB` |
| 19 | Interior Metal/Taller | `metal_plate` (mesas Taller Kilo, contenedores ISO FoodKart) | `metal_plate` | `diff` 4K, `nor_gl` 2K, `rough` 4K (`L`), `metal` 2K (`L`) | `100 MB` |
| 20 | Cielo Día HDRI | `SVBC_Daylight_World` *(en `10_MAESTRO_REALISMO_L4.blend` el archivo activo real es `kloofendal_48d_partly_cloudy_puresky_4k.exr`; corregir la referencia `38d` en `empalme_maestro.json`)* | `kloofendal_48d_partly_cloudy_puresky` | `4096×2048` **EXR Half-Float 16-bit `ZIP`** | `64 MB` |
| 21 | Cielo Golden HDRI | Modo Golden Hour (`P2`, `v7_2`) | `qwantani_late_afternoon_puresky` | `4096×2048` **EXR Half-Float 16-bit `ZIP`** | `64 MB` |
| 22 | Señalética / Faldón / Cebra BAER | `faldon_baer_lateral_4k.png`, `Faldon_BAER_Frontal_4K`, `BAER_Pintura_Cebra_Blanca`, `BAER_Pintura_Cebra_Ocre` + logos CEMA/INAC | Locales existentes | Mantener resolución nativa 4K/2K sin downscaling | `16 MB` |

*(Nota: Al ejecutarse por View Layer podado, nunca están activos los 22 sets a la vez: exteriores activan ~11–13 sets `~1.4–1.8 GB`, interiores activan ~5–7 sets `~0.6–0.9 GB`.)*

**Verificación dinámica en Poly Haven + respaldo CC0 con ambientCG 4K:**
Antes de descargar los packs en `scripts/realismo/preparar_libreria_4k_hero.py`, el worker debe:
1. Consultar primero `https://api.polyhaven.com/assets?t=textures` (y `?t=hdris`) para verificar que cada slug de la tabla existe y detectar si hay un slug **4K superior o actualizado** en Poly Haven (por ejemplo, si cambió el nombre de `terrazzo_slab_02` o existe una variante más realista de estuco, asfalto o terrazzo).
2. Usar **ambientCG 4K** (`https://ambientcg.com/`, licencia **CC0**, descarga directa ZIP 4K sin login) como fuente secundaria/respaldo para materiales que ya provienen de ambientCG en la escena (`Asphalt033`, `Plaster001`, `Ground037` o `Terrazzo*`) o cuando un slug de Poly Haven no tenga equivalente exacto, aplicando **exactamente las mismas reglas de codificación** (`Diff` 4K JPG q=90, `Nor` 4K JPG 4:4:4 q=92 o 2K, `Rough` 4K 1-canal `L`, `AO` 2K 1-canal `L`, sin EXR displacement).

### Tarea 2.3 — Módulo `scripts/iuac_core/texture_swap_4k.py` (Swap Dinámico en Memoria Post-Poda y Guiado por Cámara)
Implementar módulo limpio importable en Blender `4.5.9 LTS` (y testeable con mocks en `pytest`):
- **Firma principal:**
  ```python
  def apply_hero_4k_swap(
      bpy_module: Any,
      *,
      tex4k_dir: Path,
      catalog_path: Path | None = None,
      max_extra_vram_mb: float = 2800.0,
      zone: str = "",
      in_frustum_images: set[str] | None = None,
  ) -> dict[str, Any]:
  ```
- **Algoritmo exacto:**
  1. Se invoca **después** de activar el View Layer, ejecutar `prune_excluded_in_memory()` + `apply_safe_frustum_culling()` + `orphans_purge()` + `malloc_trim(0)`.
  2. Lista solo las `bpy.data.images` vivas tras la poda (más `world` activo). Si `in_frustum_images` no es `None`, **prioriza y restringe** el Swap 4K exclusivamente a las imágenes visibles en `IN_FRUSTUM` (más el World HDRI), dejando las de `REFLECTION_OR_SHADOW_KEEP` en `tex_base` 1K/2K.
  3. Matchea cada imagen contra `catalogo_hero_4k.json` por basename/prefijo o material asignado (ordenado por prioridad `1..22`).
  4. Suma el delta de VRAM estimado (`w*h*bpp / 1048576`); mientras no exceda `max_extra_vram_mb`, desempaca en memoria si hiciera falta (`unpack(method='REMOVE')` o crea copia en memoria), asigna `img.filepath = str(target_4k_path)`, preserva `img.colorspace_settings.name` exactamente (`sRGB` / `Non-Color` / `Linear`), y ejecuta `img.reload()`.
  5. Devuelve reporte JSON con `swapped_images`, `skipped_budget`, `skipped_out_of_frustum`, `est_added_vram_mb`, `rss_mb_after`.

### Tarea 2.3B — Culling Seguro por Cámara / Frustum Culling para Raytracing (`scripts/iuac_core/frustum_culling.py`)
Implementar un módulo reutilizable que se ejecuta **exclusivamente en memoria al renderizar** (jamás guarda cambios al `.blend`), ocultando/podando props pequeños fuera de cámara sin romper sombras, iluminación global ni reflejos en vidrios/pisos:
- **Proyección exacta de cámara:** evaluar las 8 esquinas del `bound_box` en espacio mundo usando `bpy_extras.object_utils.world_to_camera_view(scene, cam, pt)` con margen de seguridad (`margin = 0.30`, es decir `x, y ∈ [-0.30, 1.30]` y `z > -2.5 m`). En video (`colab_video_render.py`), calcular la **unión de frustums** muestreando el rango `[frame_start..frame_end]` cada `~10` frames para evitar *popping*.
- **Clasificación obligatoria en 3 zonas seguras (0% fugas de luz ni reflejos rotos):**
  1. **`IN_FRUSTUM` (en cámara o margen `±30%`):** geometría intacta + **elegible para Swap 4K Hero** (máxima prioridad a `< 60 m` de cámara).
  2. **`REFLECTION_OR_SHADOW_KEEP` (fuera de cámara, pero estructural o grande):** toda envolvente arquitectónica (`SEC_01_*`, muros, pisos, techos, puertas, ventanas, fachadas, pistas `SVBC_Pistas_*`, hangares, terrenos/ortofotos, árboles/edificios grandes con diagonal `>= 2.5 m`, luces, portales y `INT_FINAL_Edificio_IUAC_Root`) → **se conserva la geometría intacta** (evita fugas de luz en interiores y mantiene reflejos 100% reales en vidrios/terrazzo), **PERO queda excluida del Swap 4K** (se queda en `tex_base` 1K/2K: ahorro extra de RAM/VRAM con 0% diferencia visible en reflejos).
  3. **`SAFE_TO_PRUNE` (props pequeños fuera de cámara):** objetos `MESH` o `EMPTY` instanciados con diagonal `< 2.5 m` fuera del frustum (y a `> 6 m` detrás de la cámara o en habitaciones ajenas cerradas; excluyendo cualquier estructura, muro, luz, cámara, portal o plantilla referenciada por objetos de Zona 1 o Zona 2) → se eliminan **en memoria** antes de `orphans_purge()` + `malloc_trim(0)`, liberando mallas y texturas exclusivas (ej. en PB Recepción elimina props de Taller Kilo como el multímetro de 248 texturas, baños y oficinas ajenas).
- **Apoyo opcional con Camera Cull nativo de Cycles:** activar `scene.cycles.use_camera_cull = True` (`camera_cull_margin = 0.25`) y marcar `obj.use_camera_cull = True` **únicamente** en props pequeños y vegetación menor dispersa (nunca en muros, fachadas, techos, pisos, pistas ni horizonte 50 km).
- **Salida JSON del módulo:** `{in_frustum_count, reflection_shadow_keep_count, safe_pruned_count, in_frustum_images, est_ram_saved_mb, top_kept_heavy_textures}`.

### Tarea 2.4 — Actualizar Runners T4 para Desactivar Cap `1024`, Recuperar `OPTIX` Raytracing y Gestionar Memoria
**Archivos a actualizar:**
1. `scripts/iuac_core/render_profile.py`:
   - Agregar `PRESETS_T4` con parámetros explícitos de alta calidad:
     - **`HERO_4K_STILL` (default para stills y Gate 4):** `samples = 128`, `use_adaptive_sampling = True`, `adaptive_threshold = 0.010`, `adaptive_min_samples = 32`, `pixel_filter_type = "BLACKMAN_HARRIS"`, `filter_width = 1.00`, `sample_clamp_direct = 0.0` (preserva rango dinámico solar `AgX`), `sample_clamp_indirect = 10.0`, `caustics_reflective = False`, `caustics_refractive = False`, `blur_glossy = 0.5` (`filter_glossy`), `transparent_max_bounces = 16` (follaje denso sin manchas negras), exteriores (`max_bounces = 10`, `diffuse_bounces = 4`, `glossy_bounces = 5`, `transmission_bounces = 8`, `volume_bounces = 0`), interiores (`max_bounces = 12`, `diffuse_bounces = 6`, `glossy_bounces = 6`, `transmission_bounces = 10`, `volume_bounces = 0`), `OPTIX` raytracing + `OPENIMAGEDENOISE` GPU (`RGB_ALBEDO_NORMAL`, `ACCURATE`).
     - **`VIDEO_T4_HQ`:** `samples = 128`, `adaptive_threshold = 0.015`, `adaptive_min_samples = 24`, `use_animated_seed = True` para tomas hero (con override CLI `--samples` si se requiere perfil más rápido en lotes largos).
     - **`QA_FAST_2K`:** preset opcional solo para pruebas exploratorias rápidas (no válido para Gate 4).
   - Cambiar default de `texture_limit` en modo desempaquetado/saneado a `"OFF"` (manteniendo parámetro explícito `texture_limit="OFF"` / `"4096"` / `"2048"` / `"1024"`).
   - Auto-ajustar `tile_size = 512` cuando `res_x >= 3200` (4K output) y `1024` para `<= 2560`, permitiendo override `tile_size = 256` en reintento OOM sin pérdida.
   - Mantener `use_persistent_data = False` por defecto si RAM `< 20 GB`, con flag explícito `allow_persistent_same_zone: bool = False`.
2. `scripts/realismo/render_piloto_l4.py`:
   - **Corregir bug de enum `--tex-limit NONE`:** normalizar `"NONE"` a `"OFF"` y cambiar el default a `"OFF"` (evita `TypeError` de enum en `texture_limit_render` de Cycles).
   - Añadir flags CLI `--tex4k-dir`, `--max-4k-vram-mb`, `--enable-b45-lookdev`, `--sky-mode {auto,hdri4k,nishita}`, **`--frustum-cull`** (default ON en stills), **`--frustum-margin 0.30`** y `--tile-size`.
   - Cambiar selección automática de backend: probar `OPTIX` → `CUDA` → `CUDA + tile_size=256 + frustum_cull` cuando `--prune-excluded` está activo, manteniendo **siempre** `128 spp`, `tex_limit = "OFF"`, `AgX` y `denoiser = "OPENIMAGEDENOISE"`. Jamás bajar `tex_limit`, `samples`, resolución ni caer a `CPU`.
   - Invocar en este orden exacto tras `prune_excluded_in_memory()`: `apply_safe_frustum_culling()` → `orphans_purge()` + `malloc_trim(0)` → `apply_hero_4k_swap(..., in_frustum_images=...)` → `apply_b45_lookdev_hook()`.
   - Ante GPU perdida/cuota agotada/desconexión emitir `[ALERTA_T4_RELEVO]` con `action = "SWAP_NEW_T4"`; ante OOM persistente incluso tras `CUDA + tile_size=256 + frustum_cull`, emitir `[ALERTA_ESCALAR_RAM]` con `action = "ESCALATE_HIGHER_RAM_GPU"` y `reason = "HARDWARE_RAM_EXCEEDED"` (incluyendo top 10 texturas/objetos activos), preservando las tomas ya validadas.
3. `colab/pool_t4_worker.py` y `colab/pool_t4_manager.py`:
   - **FIX CRÍTICO CLI P0-1 en `run_video_chunk()`:** reemplazar los flags inválidos `--frame-start` / `--frame-end` / `--frame-step` por `--start` / `--end` / `--step` (los que realmente acepta `colab/colab_video_render.py` en `main`).
   - Soportar copia incremental del paquete `render_pkg_t4/` + `textures_4k_hero/` al SSD `/content/pool_cache/` (usando `shutil.copy2` solo si falta o difiere tamaño).
   - **Eliminar** el viejo reintento degradante (`tex=2048` / `tex=1024` / `tex=512`) y aplicar la **escalera sin pérdida + Protocolo de Fallback en Dos Rutas**:
     - **Chequeo de salud pre-toma y post-error:** validar `nvidia-smi` (GPU presente y activa), montaje/acceso a Google Drive y errores de sesión/cuota/CUDA/OOM (`rc in (-9, 137)`, timeout Colab, GPU perdida).
     - **Reintentos permitidos en la misma T4 (0% pérdida visual):**
       1. `(OPTIX, 128 spp, tex=OFF, tile=1024/512, frustum_cull=ON)`
       2. Si OOM/error OptiX → `(CUDA, 128 spp, tex=OFF, tile=1024/512, frustum_cull=ON)`
       3. Si OOM → `(CUDA, 128 spp, tex=OFF, tile=256, frustum_cull=ON)` (reduce buffer de framebuffer + pases OIDN sin cambiar un solo píxel de calidad).
       **Jamás bajar a `2048`/`1024`/`512`, `< 128 spp` ni `CPU`.**
     - **Ruta A — Si falla por cuota, GPU perdida o desconexión (`action = "SWAP_NEW_T4"`):**
       1. Liberar el lock en `claimed/` y devolver el trabajo a `pending/` sin marcarlo como fallido definitivo (conservando intactos todos los PNGs ya terminados y validados con `verify_rendered_png()` para reanudación exacta).
       2. Escribir `renders/trabajo/_pool_t4/T4_HANDOFF_NEEDED.json` con: `status = "T4_HANDOFF_REQUIRED"`, `action = "SWAP_NEW_T4"`, `reason` (`GPU_QUOTA_EXHAUSTED` | `GPU_LOST` | `SESSION_DISCONNECTED`), `worker_id`, `completed_items`, `pending_items`, `last_error`, `timestamp_utc` y comando exacto de reanudación.
       3. Actualizar estado del worker a `exhausted_needs_new_t4`, emitir `[ALERTA_T4_RELEVO] Se requiere nueva T4 — calidad intacta en 128 spp / 4K / tex=OFF` y detener limpiamente para que el usuario dé acceso a otra T4.
     - **Ruta B — Si persiste OOM físico incluso tras intento #3 (`action = "ESCALATE_HIGHER_RAM_GPU"`):**
       1. Devolver el job a `pending/` (etiquetado con `requires_high_ram = true` para que otra T4 NO entre en bucle infinito sobre la misma toma), conservando todos los PNGs previos válidos.
       2. Escribir `renders/trabajo/_pool_t4/T4_HANDOFF_NEEDED.json` con: `status = "T4_HANDOFF_REQUIRED"`, `action = "ESCALATE_HIGHER_RAM_GPU"`, `reason = "HARDWARE_RAM_EXCEEDED"`, `ram_peak_mb`, `top_heavy_objects_textures`, `recommended_gpu = "Colab L4 (53 GB RAM)"`, `completed_items`, `pending_items` y comando exacto de reanudación.
       3. Emitir `[ALERTA_ESCALAR_RAM] NO relevar a otra T4 igual — escalar esta toma a GPU con más RAM (Colab L4 53 GB)` y avisar de inmediato al usuario.
     - Al iniciar en la nueva sesión (T4 o L4), borrar `T4_HANDOFF_NEEDED.json`, omitir automáticamente las salidas existentes válidas y reanudar exactamente desde el punto pendiente.
   - En `colab/pool_t4_manager.py`, añadir subcomando `check-handoff` (y mostrar alerta diferenciando `SWAP_NEW_T4` vs `ESCALATE_HIGHER_RAM_GPU` en `status`).
   - Soportar default `tex_limit="OFF"` y `samples=128` en `enqueue-pilot` y `enqueue-video` cuando `blend_rel` apunta a `render_pkg_t4/10_MAESTRO_T4_UNPACKED.blend`.
4. `colab/colab_video_render.py`:
   - **Nota sobre parches P0 en `main`:** aunque `estado_modulos.json` documenta flags P0 (`--prune-excluded` / `--prune-single-zone`, `--no-placeholder` para evitar `use_placeholder=True`, y `--existing-dir`), **aún no existen en `colab/colab_video_render.py` en `main`** y deben implementarse ahora junto con lo siguiente:
   - Añadir flags `--prune-excluded` / `--prune-single-zone`, `--no-placeholder`, `--existing-dir`, `--frustum-cull` (calculando la **unión de frustums** muestreando cada `~10` frames del chunk para evitar *popping*) y `--frustum-margin 0.30`. Si el rango `[start..end]` del chunk cae 100% dentro de una única zona, ejecuta `prune_excluded_in_memory()` + `apply_safe_frustum_culling()` una vez al inicio, aplica `apply_hero_4k_swap(..., in_frustum_images=...)`, activa `use_persistent_data = True` solo para ese chunk homogéneo y usa `texture_limit = "OFF"`.
   - Si el chunk cruza múltiples zonas, forzar `use_persistent_data = False` para evitar el pico de `+3.65 GB` entre cambios de zona.
   - Integrar la misma escalera sin pérdida (`OPTIX` → `CUDA` → `CUDA + tile_size=256 + frustum_cull`) y el **Protocolo de Fallback en Dos Rutas (`SWAP_NEW_T4` vs `ESCALATE_HIGHER_RAM_GPU`)** en `T4_HANDOFF_NEEDED.json`, conservando frames ya renderizados y validados.
   - Añadir soporte `--tex4k-dir` y `--enable-b45-lookdev`.
5. `scripts/storyboard/render_storyboard_l4_t4.py`:
   - Eliminar el cap `1024`/`2048` en `zone_tex_limit()` cuando se usa el paquete desempaquetado L8 (`tex_limit = "OFF"`).
   - Prohibir el fallback silencioso a `Filmic` y `CPU` en `setup_cycles_l4()`: abortar si `bpy.app.version < (4, 5, 0)` o si no hay `AgX` / GPU NVIDIA.
   - Alinear con `frustum_culling.py` y la escalera sin pérdida (`OPTIX` → `CUDA` → `CUDA + tile_size=256 + frustum_cull`).

---

## 5. FASE 3 — Salto de Fotorrealismo en Shaders, Intemperismo, Iluminación y Hook Blender 4.5

### Tarea 3.1 — Script `scripts/realismo/aplicar_hiperrealismo_l8_weathering_y_contexto.py` (`0 MB` texturas extra)
Script idempotente compatible con Blender `3.6.23 LTS` y `4.5.9 LTS`, todos los nodos con prefijo `IUAC_L8_`, ejecutado sobre `10_MAESTRO_REALISMO_L8_OPT.blend` (NUNCA modifica los 9 `LOCKED_MATERIALS`):

1. **Azotea Terracota (`Membrana_Azotea_Rojo_Terracota_PBR`):**
   - Añadir juntas de solape de manto asfáltico cada `1.00 m` en World XY (`ShaderNodeTexBrick` con `Row Height=1.0`, `Brick Width=10.0`, `Mortar Size=0.012`, `Mortar Smooth=0.35` → `Bump` `Strength=0.14`, `Distance=0.008`).
   - Decoloración solar + cercos de polvo/agua seca (`ShaderNodeTexNoise` macro escala `0.18` + `ShaderNodeAmbientOcclusion` `distance=0.85 m`, `samples=8` → `Mix` `MULTIPLY` sutil `Fac=0.22` en Base Color y `Map Range` `0.38..0.88` en Roughness).
2. **Edificios de Contexto Blancos (adiós efecto "maqueta"):**
   - Materiales objetivo: `Mat_Ent50k_Pared_Casa`, `Mat_Ent50k_Techo_Concreto`, `Mat_Ent50k_Techo_Zinc`, `Mat_AnexoSVBC_Muro_Crema`, `Mat_AnexoSVBC_Techo_Blanco`, `Mat_AnexoSVBC_Techo_Oscuro`, `Mat_INTB_Galpon_Muro_Concreto_2K`, `Mat_INTB_Galpon_Techo_Corrugado_2K`.
   - En `Mat_Ent50k_Pared_Casa`:
     - `Object Info -> Random` → `ColorRamp` con 5 tonos urbanos venezolanos realistas (blanco cálido, crema pálido, ocre suave, gris cemento, terracota muy desaturado).
     - Patrón procedural de ventanas en World XYZ (`Brick` `3.2 m × 2.8 m`, `Mortar` en marco) mezclando un `25%` de fachadas hacia vidrio oscuro reflectivo (`Base Color=(0.03, 0.04, 0.05)`, `Roughness=0.08`, `Specular=0.6`).
   - En `Mat_Ent50k_Techo_Concreto`, `Mat_Ent50k_Techo_Zinc`, `Mat_AnexoSVBC_Techo_Blanco`:
     - `Noise` multi-escala en World XY + `Object Info -> Random` rompiendo el blanco uniforme con manchas de humedad/grava/óxido suave (`Roughness 0.55..0.90`).
   - En `Mat_AnexoSVBC_Muro_Crema` y `Mat_INTB_Galpon_Muro_Concreto_2K`:
     - Suciedad vertical en base (`World Z` `0.0..0.75 m` modulado con `Noise` → oscurecimiento `12%` y aumento de roughness).
3. **Micro-detalle procedural y ruptura de costura en Ortofoto y Terrenos (`Mat_M4_Terreno_IUAC_z19_PBR`, `Mat_Suelo_Terroso_PolyHaven_SVBC`, `M3_Grama_Silvestre`):**
   - Superponer `ShaderNodeTexNoise` (escala `1.8` y `14.0`) + `ShaderNodeTexVoronoi` (grava fina escala `35.0`) en coordenadas `Object/World`: modulación de valor `±10%` en `Base Color`, `Roughness` orgánico `0.68..0.96`, y `Bump` fino (`Strength=0.18`, `Distance=0.02`) para dar textura real incluso a baja altura de dron.
4. **Corrección de Vidrios Arquitectónicos (`Vidrio_Reflectivo_Azul_Oscuro`, `Vidrio_Loggia_Oscuro_Reflectivo`, `Mat_INTB_Aerocentro_Vidrio`, `Vidrio_ATC_Cabina_TWR`, `PB_Vidrio_Ahumado_Reflejante`, `Mat_ARFF_Vidrio_Oscuro`, `M4_SENIAT_Vidrio_Marquesina`):**
   - Reducir cualquier `Bump` de ondulación float excesivo a `Strength <= 0.012`, `Noise Scale = 0.45`, `Detail = 1.5` (elimina el reflejo ondulado "de espejo de feria" en la torre curva de `qa_v2_01_ext_fachada_baer_2k.png`).
   - Garantizar en todos estos vidrios la rama `Light Path -> Is Shadow Ray` mezclando hacia `Transparent BSDF` blanco (`Fac = Is Shadow Ray`), asegurando rayos solares limpios en interiores y eliminando moteado de denoiser.
5. **`ShaderNodeBevel` selectivo en arquitectura hero:**
   - Aplicar `ShaderNodeBevel` (`radius = 0.007 m`, `samples = 4`) únicamente en los materiales arquitectónicos hero (`Amarillo_Brocal_Vial`, `Ext_Acera_Concreto_Losas`, `Ext_Acera_Concreto_Losas_BAER_1022` *(respetando `BAER_Losas_Brick_Map_1022`)*, `BAER_Concreto_Lavado_Calido`, `Concreto_Alero_Gris_Claro`, `Rojo_Institucional_BAER_TWR`, `Comedor_Estuco_Blanco_Fachada`, `RecP_Concreto_Panel`, `PB_RecP_Estuco_Pedroso_Renovado`) si aún no tienen un nodo `BEVEL`. No añadir a props pequeños ni vegetación.

### Tarea 3.2 — Hook No Destructivo Blender 4.5.9 LTS (`scripts/iuac_core/lookdev_b45_hook.py`)
Se ejecuta **exclusivamente en memoria** dentro de Blender `4.5.9 LTS` al renderizar (jamás se guarda al `.blend` 3.6 y respeta los 9 `LOCKED_MATERIALS` en disco):
1. **Mejoras Principled BSDF v2 (exclusivas Blender 4.0+/4.5):**
   - **Recubrimiento (`Coat`):** en `Int_Terrazzo_PB_Gris`, `Int_Terrazzo_Escalera_Claro`, `Bano_Piso_Granito_Gris.002` activar `Coat Weight = 0.28`, `Coat Roughness = 0.12` (modulada con `Noise` `0.06..0.22` para reflejo realista de tráfico peatonal); en pinturas de autos y fuselajes de aeronaves (`M3_Vehiculo_*`, `M4_SharedAC_*`), `Coat Weight = 0.85`, `Coat Roughness = 0.04`.
   - **Recubrimiento óptico solar (`Thin Film`, Blender 4.2+):** en `Vidrio_Reflectivo_Azul_Oscuro`, `Vidrio_Loggia_Oscuro_Reflectivo`, `Mat_INTB_Aerocentro_Vidrio` y `Mat_ARFF_Vidrio_Oscuro`, activar `Thin Film Thickness = 340.0` (nm) y `Thin Film IOR = 1.38`.
   - **Sheen de microfibra/follaje:** en materiales de sillas/tela (`Auditorio`, `Office Chair`) y vegetación cercana (`Bismarckia`, `DatePalm`, `Grama`), activar `Sheen Weight = 0.35`, `Sheen Roughness = 0.55`.
   - **Translucidez / SSS (`RANDOM_WALK`):** en persianas verticales PA y hojas cercanas de `Bismarckia`/`Mango`, `Subsurface Weight = 0.10`, `Subsurface Scale = 0.015`.
2. **Intemperismo costero en memoria sobre `Pared_Estuco_Azul_Aviacion`:**
   - Sin modificar el archivo `.blend` en disco: inyectar escurridos verticales sutiles (`World XYZ` escalado `(1.8, 1.8, 0.18)` → `Noise` + `AO` `distance=0.45 m`) y gradiente suave de polvo en base `Z = 0.0..0.55 m` (`Mix MULTIPLY Fac=0.14`) + `ShaderNodeBevel` (`radius=0.008 m`, `samples=4`) + `Roughness` roto (`0.58..0.84`).
3. **Soporte `--sky-mode` en memoria:**
   - `hdri4k`: usa el EXR 4K Half-Float sin downscaling (`tex_limit = OFF`).
   - `nishita`: reconstruye `World` con `ShaderNodeTexSky` (`sky_type='NISHITA'`, `altitude=5.0`, `air_density=1.25`, `dust_density=1.65`, `ozone_density=1.5`, alineado al vector solar de `Sol_SVBC_Barcelona`) → `0 MB` RAM y resolución infinita en reflejos.

### Tarea 3.3 — Iluminación de Alta Calidad y Micro-Desorden en Interiores y Exteriores (`scripts/realismo/mejorar_iluminacion_interiores_l8.py`)
1. **Global Illumination y Multiple Importance Sampling (MIS):**
   - Configurar `world.cycles.sampling_method = 'MANUAL'` con `sample_map_resolution = 2048` (o `'AUTOMATIC'`) para muestrear con alta precisión el disco solar del HDRI 4K Half-Float.
   - Asegurar `use_multiple_importance_sampling = True` en `Sol_SVBC_Barcelona` y en todas las `AREA` lights principales.
   - Mantener rebotes ricos de GI en el perfil de render: `diffuse_bounces = 6` y `transmission_bounces = 10` en interiores, `max_bounces = 10` en exteriores y `transparent_max_bounces = 16` global (evita manchas negras en copas de árboles y palmeras densas).
   - Conservar `sample_clamp_direct = 0.0`, `sample_clamp_indirect = 10.0` y `blur_glossy = 0.5` (`filter_glossy`).
2. **Iluminación exterior física caribeña (`10.1° N`):**
   - Calibrar ángulo solar físico realista: `0.53°` en día pleno, `0.75°–1.0°` en golden hour.
   - Sincronizar exactamente vector de `Sol_SVBC_Barcelona` con el pico solar del HDRI 4K Half-Float (o `Nishita Sky` `0 MB`).
   - Balancear relleno difuso del cielo (`bg_diff = 0.65–0.78`) para sombras solares nítidas con relleno celeste natural, más bruma atmosférica `Mist` calibrada.
3. **Light Portals completos:**
   - Inspeccionar aberturas de fachada/puertas acristaladas en PA (`Alfa`, `Bravo`, `Charlie`, `Delta`, `Eco`, `Coordinación`, `Jefatura`), PB (Recepción, Pasillo 1) y Comedor; crear en `Realismo_Light_Portals` luces `AREA` con `is_portal = True` orientadas hacia el interior (respetando los portales existentes de Lookdev v1/v2 sin duplicarlos).
4. **Luminarias fotométricas (IES / `spread` físico) y jerarquía Key/Fill/Accent:**
   - Complementar/reemplazar paneles emisivos planos por `AREA` lights con `spread = 95°–110°` y/o nodos `ShaderNodeTexIES` ligeros (`< 10 KB`, `0 MB` RAM relevante) en downlights y luminarias principales.
   - Aplicar contraste térmico real: entrada de luz día/ventana `5600–6000K` vs. LED interior `4000K` (`(1.0, 0.94, 0.86)`) en aulas/pasillos y acentos `3200–3500K` en recepción, foseados y auditorio.
   - Desactivar `visible_glossy = False` en luces de relleno auxiliares para eliminar reflejos rectangulares falsos en vidrios y pisos pulidos (solo deben reflejarse los difusores físicos reales).
   - Calibrar exposición bajo `AgX - Medium High Contrast` validando histograma en `verify_rendered_png()` (`mean_luma` objetivo entre `0.40` y `0.60`, `clip_white < 1.5%`, `crush_black < 3.0%`).
5. **Evaluación A/B de `use_light_tree` en interiores a `128 spp`:**
   - Comparar `use_light_tree = True` vs `False` en `VL_Interior_PB_Ala_Este` (`~91` luces) y `VL_Interior_PA` (`~75` luces) a `128 spp`, adoptando el ganador en relación ruido/tiempo.
6. **Micro-desorden anti-clonación determinista (`random.Random(20261229)`):**
   - Aplicar a pupitres y sillas de aulas PA (`Alfa..Eco`) que no tengan la propiedad personalizada `iuac_l8_jittered`: rotación Z `±2.5°` y desplazamiento XY `±0.015 m` (validando que ningún pupitre atraviese muros ni reduzca pasillo central).
   - Añadir variación `Object Info -> Random` (`HSV Value 0.94..1.06`, `Sat 0.92..1.08`) en maderas/tapices de pupitres y sillas.

---

## 6. FASE 4 — Validación Cuantitativa, Benchmark A/B en T4 y Criterios de Aceptación (Gates)

El worker NO puede declarar terminada la tarea hasta pasar **TODOS** los gates siguientes y guardar evidencia JSON + PNG en `renders/trabajo/00_realismo_qa/validacion_l8_4k_t4/`:

### Gate 1 — Pruebas de Repositorio y CI (Local)
```bash
pytest -v
python -W error::SyntaxWarning -m py_compile scripts/iuac_core/*.py scripts/realismo/sanear_memoria_t4_l8.py scripts/realismo/exportar_paquete_render_t4.py scripts/realismo/preparar_libreria_4k_hero.py scripts/realismo/aplicar_hiperrealismo_l8_weathering_y_contexto.py scripts/realismo/mejorar_iluminacion_interiores_l8.py
python scripts/build_master_pipeline.py --dry-run
```
- **Requisito:** `0` errores, `0` warnings de sintaxis, `100%` tests PASS.

### Gate 2 — Validación Vial y de Integridad en Blender `3.6.23 LTS`
```bash
blender -b --factory-startup escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \
  --python-exit-code 1 \
  --python scripts/realismo/validar_gate_vialidad_svbc.py -- \
  --out-json 04_Trabajo\ en\ equipo/00_Integracion_Final/gate_vialidad_l8.json \
  --out-md 04_Trabajo\ en\ equipo/00_Integracion_Final/gate_vialidad_l8.md
```
- **Requisito:** **8/8 PASS**, `facade_intact == True`, `locked_mats_intact == True`, `twr_dual_preserved == True`.

### Gate 3 — Auditoría Estática de Memoria y Sectores (Script `scripts/realismo/auditar_memoria_t4.py`)
Ejecutar en solo lectura sobre `10_MAESTRO_REALISMO_L8_OPT.blend` y sobre `render_pkg_t4/10_MAESTRO_T4_UNPACKED.blend`:
- `VL_Interior_APP`: `SEC_05` excluido (`0/15`), fachadas `01_Ext..05_Ext` excluidas, `imgs <= 250`, `RealVRAM <= 600 MB`.
- `VL_Interior_PB_Ala_Este`: `SEC_05` excluido (`0/15`), `RealVRAM <= 1,600 MB` (antes del swap 4K).
- `VL_Interior_PA`: `SEC_05` excluido (`0/15`), `RealVRAM <= 1,150 MB`.
- `07_Respaldo_Interior_Temporal`: **ACTIVO (`143` objs)** en `VL_Exterior_Aereo_50km` y `VL_Exterior_Cercano_Fachada`, y **EXCLUIDO** en `VL_Interior_*`.
- `"Realismo_Zona_Oeste_ARFF"` declarado dentro de `SEC_05` en `sectores_escena.json`, y `"_Tpl_BAER_Islas_Grass_Patches"` declarado dentro de `SEC_09`.
- `0` colecciones `_Tpl_Bosque_*` en raíz (ambas dentro de `SEC_09`).
- `0` props `< 1.5 m` con texturas `>= 2048 px` (`VideoPhone` <= `512 px`).
- `0` mapas escalares `Non-Color` `>= 512 px` guardados en RGB/RGBA (todos 1-canal `L` u ORM).
- `0` archivos EXR 32-bit float (`kloofendal_48d` y `qwantani` en 16-bit Half-Float `ZIP`; `asphalt_02_disp` y los 4 mapas `grass_medium_01_*_2k` / `grass_bermuda_01_*_2k` fuera de EXR).
- `0` `SUBSURF` con `render_levels >= 2` (incluidos los `5` de `PB_RecP_BK_MonitorDell_*`); `use_simplify == True`.
- `10_MAESTRO_T4_UNPACKED.blend` pesa `< 280 MB` en disco y tiene `0` rutas faltantes.

### Gate 4 — Benchmark Real A/B en Google Colab Tesla T4 (`Blender 4.5.9 LTS + AgX + OPTIX raytracing + OPENIMAGEDENOISE GPU`)
Renderizar **5 tomas de control** a **`128 spp`** (`adaptive_threshold = 0.010`, `adaptive_min_samples = 32`, `HERO_4K_STILL`) usando `render_pkg_t4/10_MAESTRO_T4_UNPACKED.blend` + `textures_4k_hero/` + `tex_limit=OFF` + `--enable-b45-lookdev` + `--prune-excluded`:
1. **`C1_v2_5_fachada_vidrio_2k.png`** (`2560×1440`, `128 spp`, `VL_Exterior_Cercano_Fachada`): valida cielo 4K sin pixelación, reflejo limpio de torre curva con `Thin Film`, estuco azul con weathering en memoria y bevels.
2. **`C2_v7_2_aerea_golden_2k.png`** (`2560×1440`, `128 spp`, `VL_Exterior_Aereo_50km`, Golden 4K): valida asfalto 4K sin EXR disp, ortofoto 4K real + detalle procedural, manto terracota con solapes y edificios blancos vecinos con ventanas/variación.
3. **`C3_v3_4_aula_pa_2k.png`** (`2560×1440`, `128 spp`, `VL_Interior_PA`): valida luz direccional por portales + LED con `spread`/IES + contraste térmico + micro-desorden de pupitres + `SEC_05` excluido.
4. **`C4_v4_1_recepcion_pb_2k.png`** (`2560×1440`, `128 spp`, `VL_Interior_PB_Ala_Este`): valida terrazzo 4K + `Coat` BSDF v2 + madera/concreto 4K + pico RAM muy por debajo de los `11.05 GB` anteriores.
5. **`C5_v2_5_fachada_4k_stress.png`** (`3840×2160` salida 4K real, `128 spp`, `tile_size = 512`, `VL_Exterior_Cercano_Fachada`): prueba de estrés definitiva en salida 4K + texturas 4K en Colab T4.

**Umbrales obligatorios de aprobación (reporte `validacion_l8_4k_t4/reporte_benchmark_t4.json`):**
- `blender_version >= 4.5` (preferiblemente `4.5.9 LTS`) y `view_transform == "AgX"` (look `AgX - Medium High Contrast`, sin fallback a `Filmic`) en las 5 tomas.
- `samples == 128` confirmado en las 5 tomas (`adaptive_threshold == 0.010`, `adaptive_min_samples == 32`).
- QA de exposición e iluminación bajo `AgX`: `0.38 <= mean_luma <= 0.62`, `clip_white < 2.0%`, `crush_black < 3.5%`, sin *fireflies* ni reflejos falsos de luces auxiliares (`visible_glossy = False`).
- `ram_peak_mb < 8,200 MB` en las 5 tomas (objetivo: `4,800 – 7,000 MB`).
- `vram_peak_mb < 10,000 MB` en las 5 tomas.
- `backend_used == "OPTIX"` y `denoiser == "OPENIMAGEDENOISE"` en las 5 tomas.
- `tex_limit_used == "OFF"` y **`0` degradaciones de calidad** (ningún fallback a `2048`/`1024`/`512`, `< 128 spp`, `Filmic` ni `CPU`; `0` OOM `rc=-9`/`137`).
- **Validación A/B de `frustum_culling.py` en `C1` (exterior con reflejos en vidrio) y `C4` (interior PB con reflejos en terrazzo y salas vecinas ocultas):** `0` fugas de luz, `0` reflejos perdidos y ahorro medido de RAM/objetos podados.
- Mecanismo de fallback en dos rutas **`T4_HANDOFF_NEEDED.json`** (`SWAP_NEW_T4` vs `ESCALATE_HIGHER_RAM_GPU` + `requires_high_ram`), reanudación sin pérdida y lógica de clasificación en 3 zonas de `frustum_culling.py` implementados y **probados con tests unitarios en `tests/test_iuac_core.py`**.
- `verify_rendered_png(p)["ok"] == True` (`magenta_pct == 0.0`, sin frames negros ni quemados).
- Generar `contact_sheet_ab_l8_4k.png` comparando antes (`qa_v2_01/02/03`, `v3_4_raw`) vs después (`C1..C4`) con etiquetas de resolución, `RAM Peak MB`, `VRAM MB` y segundos.

---

## 7. Orden de Ejecución y Entregables del Worker

1. **Entregable 1 (GitHub):** Fix en `04_Trabajo en equipo/sectores_escena.json`, `scripts/iuac_core/sectores.py`, `scripts/estandarizar_blend_iuac.py` y tests en `tests/test_iuac_core.py`.
2. **Entregable 2 (GitHub):** Nuevos scripts:
   - `scripts/realismo/sanear_memoria_t4_l8.py`
   - `scripts/realismo/auditar_memoria_t4.py`
   - `scripts/realismo/exportar_paquete_render_t4.py`
   - `scripts/realismo/preparar_libreria_4k_hero.py`
   - `scripts/iuac_core/texture_swap_4k.py`
   - `scripts/iuac_core/frustum_culling.py`
   - `scripts/iuac_core/lookdev_b45_hook.py`
   - `scripts/realismo/aplicar_hiperrealismo_l8_weathering_y_contexto.py`
   - `scripts/realismo/mejorar_iluminacion_interiores_l8.py`
   - `04_Trabajo en equipo/catalogo_hero_4k.json`
3. **Entregable 3 (GitHub):** Actualización de `scripts/iuac_core/render_profile.py`, `scripts/realismo/render_piloto_l4.py`, `scripts/storyboard/render_storyboard_l4_t4.py`, `colab/pool_t4_worker.py`, `colab/pool_t4_manager.py` y `colab/colab_video_render.py`.
4. **Entregable 4 (Google Drive — nunca en GitHub):**
   - `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend`
   - `escenas/trabajo/00_realismo/render_pkg_t4/` (`10_MAESTRO_T4_UNPACKED.blend` + `tex_base/` + `manifest_render_pkg.json`)
   - `escenas/assets/textures_4k_hero/`
   - `renders/trabajo/00_realismo_qa/validacion_l8_4k_t4/` (`C1..C5`, `contact_sheet_ab_l8_4k.png`, `reporte_benchmark_t4.json`).
   - **4B — Sincronización de SSOT JSONs y derivado de video al certificar L8:** actualizar `04_Trabajo en equipo/estado_modulos.json`, `pipeline_maestro.json`, `catalogo_nombres_claros.json` y `empalme_maestro.json` (corrigiendo `kloofendal_38d` → `kloofendal_48d` half16 y el estado real de los parches P0 en `colab/`), y reconstruir `escenas/trabajo/00_video_produccion/10_MAESTRO_REALISMO_L4_VIDEO.blend` vía `scripts/video/construir_camaras_video.py` solo a partir del nuevo maestro L8 certificado.
5. **Reporte final del worker:** Tabla comparativa Antes vs. Después (tamaño `.blend`, `RAM Peak MB`, `VRAM MB`, tiempo por frame, resolución efectiva, confirmación explícita de Blender `4.5+` + `AgX` sin fallback a `Filmic`, y resultado de los 4 Gates).
