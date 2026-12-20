# Reporte de Integración INT_A — Torre M2 dentro del Edificio Completo M1

**Fecha:** 20 de diciembre de 2026  
**Módulo:** `INT_A` (integración aislada `M2 → M1` + auditoría estructural 360° + reemplazo de props procedurales por modelos reales BlenderKit, modo autónomo en CPU)  
**Motor y versión:** Blender **3.6.23 LTS** estricto (`CYCLES` · Filmic · Medium High Contrast)  
**Estado:** **PASS — 20/20 invariantes + 22 activos reales en cabina (`15` M2 + `7` INT_A BlenderKit) + 6/6 renders QA HD `1280×720 @ 32 spp` + 12/12 barrido 360° `960×540 @ 16 spp` aprobados**

---

## 1. Entradas de solo lectura (NO modificadas)

| Rol | Ruta en Drive (`Planos IUAC`) | Tamaño | MD5 | Drive ID |
| --- | --- | ---: | --- | --- |
| Base edificio M1 | `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend` | `1,268,081,795` B (`1209.34 MB`) | `03c2058e7339b82a0ed18ccf2116f2aa` | `1e3fOYUKs_F2HpVyVNY10lt9sVK-2caP7` |
| Interior / Simulador TWR M2 | `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend` | `146.21 MB` | `65187515836cba75c7aa2b35bf538ee0` | `1MaIZ-N_-R039mDjBgqvmzZUjy263rqeD` |

No se sobrescribió ni alteró ningún archivo `.blend`, script ni estado de `M1`, `M2`, `M3`, `M4`, `_common.py`, `estado_modulos.json` ni ninguno de los 41 objetos base `TWR_*/Piso3_*`.

---

## 2. Resumen del ensamblaje reproducible (`ensamblar_m1_m2.py`)

El script `scripts/modulos/int_a_edificio_m1_m2/ensamblar_m1_m2.py` es **100% reproducible e idempotente** desde cero:

- **Posicionamiento exacto:** `append` directo en `(0.0, 0.0, 0.0)` con alineación `1:1` sobre los 41 objetos `TWR_*` y `Piso3_*` ya presentes en M1 (`drift <= 1 mm`).
- **Colecciones importadas:** únicamente `M2_TWR_Interior_Realista` (con sus 3 subcolecciones duales `M2_Sim_Hardware_Fijo`, `M2_Sim_Estado_REAL`, `M2_Sim_Estado_SIMULADOR`) y `M2_TWR_Iluminacion_y_Camaras`.
- **Exclusión obligatoria:** **NO** se importó `M2_Base_Clonada_Fachada360_Piso3_TWR` (cero duplicados del cascarón, cristales, puerta, pasarela ni barandales).
- **Pre-flight M1:** `0` placeholders `Tmp_TWR_*` y `0` intrusiones no-TWR dentro del volumen interior `X[-5.03, -1.07]`, `Y[28.37, 32.28]`, `Z[13.18, 15.88]`.
- **Iluminación calibrada:** la bombilla heredada `Fill_Cabina_TWR_Interior` (`240.0 W`) quedó desactivada permanentemente (`0.0 W`, `hide_render=True`, `hide_viewport=True`) y cualquier duplicado `LED_Techo_Cabina_TWR.*` se remapeó al material canónico de M1.
- **Correcciones geométricas y modelos reales:** `_apply_inta_precision_fixes()` aplica los ajustes de proyectores, grilla de plafón/altavoz/puente, monitores ATC, esquineros y sellado de pantallas/sobrepuerta (aletas sólidas de `12 mm`), y `_replace_procedural_props_with_real_assets()` sustituye los 7 grupos de props procedurales restantes (13 objetos) por modelos reales gratuitos de BlenderKit respetando *instancing*, capas UV secundarias (`UVMap.001`/`UVMap.002`) y PBR Blender 3.6.23 LTS (Secciones 3 y 4).
- **Cámaras dedicadas:** `INT_A_QA_Camaras` (`CAM_INT_A_01..06`, `clip_end = 2000.0 m`) e `INT_A_360_Auditoria_Camaras` (`CAM_360_01..08` órbita exterior cada 45° + `CAM_360_09..12` interiores, `clip_end = 2000.0 m`), además de `clip_end >= 2000.0 m` en las cámaras heredadas de M2.
- **Empaquetado y deduplicación sin pérdida:** deduplicación de imágenes empaquetadas por llave `(SHA-256, colorspace_settings.name)` (**4 duplicadas eliminadas**, **1294 empaquetadas únicas** durante la dedup, **1291** finales tras purgar huérfanos sin mezclar `sRGB` con `Non-Color`), `orphans_purge` (`46` datablocks), `pack_all()` y guardado con compresión `zstd` (`compress=True`), sin degradar mallas ni texturas.
- **Estado por defecto guardado:** `MODO_REAL` (`scene["twr_modo_simulador"] = False`), cristales 360° despejados, resolución nativa `1920×1080` Cycles `OPENIMAGEDENOISE`.
- **Entregable `.blend`:** `escenas/trabajo/00_integracion_final/escena_edificio_iuac_m1_m2.blend` — **`1,342,854,918` B (`1280.65 MB`)**, MD5 **`0dd85377863a0dd94d18e2c7450e8a6c`**, `objs = 9019`, `mats = 1262`, `imgs = 1291`, `VmPeak = 4708.0 MB`.

---

## 3. Reemplazo de props procedurales por modelos reales BlenderKit (`22` activos reales en cabina)

Sumados a los **15 activos reales** ya integrados en M2 (sillas ergonómicas ATC, monitores Dell 24", teclado/ratón, headsets, micrófonos Blue Yeti, iPads VCCS, teléfono Yealink, PCs, binoculares, extintor, portapapeles, libro de novedades, carpeta AIP, papelera y taza), `INT_A` reemplazó los **7 grupos de props procedurales restantes (13 slots de objeto)** descargados mediante `descargar_assets_int_a.py` en `escenas/assets/models/int_a_m1_m2/` (todos `is_free:true`, GLB convertidos a JPEG/PNG `<= 1024px` sin WebP para Blender 3.6.23 LTS, `errors == []`):

| # | Objeto(s) reemplazado(s) | Modelo BlenderKit (Asset ID) | Formato | Polis / Instancing | Capas UV verificadas | Ajuste / Integración |
| --- | --- | --- | :---: | ---: | --- | --- |
| 1 | `M2_Aire_Acondicionado_Consola` | `Portable Air Conditioner - White` (`c73cedc0-5108-49a9-af5b-7ee5af5c9164`) | `glb_b36` | `29,312` (`users=1`) | `['UVMap']` | Frente `-X`, escala real `1.0`, `Z_min=13.1905`, `X_max=-1.154` (22 mm libre de zócalo) |
| 2 | `M2_Tablero_Electrico_TWR` | `Electrical control panel` (`014eedf5-987a-4dd2-952e-ce4822fdf1a9`) | `glb_b36` | `7,489` (`users=1`) | `['UVMap']` | Parado (`90,0,-90`), conduits abajo sobre zócalo `Z=13.320`, `X_max=-1.133`, triángulo AT nativo |
| 3 | `M2_Detector_Humo` | `Smoke detector Intelbras DFE 521` (`20e0256b-adb0-4b05-8c32-b2655ac1006e`) | `glb_b36` | `20,880` (`users=1`) | `['UVMap', 'UVMap.001']` | Invertido `(180,0,0)` en `(-2.735, 30.670, Z_max=15.878)`, preservando `UVMap.001` y `sRGB` en `mesh-transformed` |
| 4 | `M2_Difusor_HVAC_1`, `M2_Difusor_HVAC_2` | `HVAC Vent 3D Scanned` (`29d302a8-4256-4d18-ab8e-b7ec369c291a`) | `.blend 1K` | `40,436` (**`users=2`**) | `['UVMap']` | Escalado a `0.460 m` (`X`), centrado en paños `(-3.365/-2.735, 29.970)`, copia `Non-Color` separada (`_NC`) para Roughness/Normal |
| 5 | `M2_Letrero_Salida` | `Exit sign (PT/EN)` (`9c290d7c-13db-4770-8a8e-c6a9c0e60bde`) | `glb_b36` | `6,640` (`users=1`) | `['UVMap', 'UVMap.001', 'UVMap.002']` | Suspendido `(180,0,90)` en `(-4.890, 28.780, Z_max=15.878)`, lámina `Plane.002` remapeada a `M2_Letrero_Salida_Emisivo` sin espejo |
| 6 | `M2_Sim_Panel_Control_Dual` | `Intercom Hikvision DS-KH7300EY` (`53541b8b-d845-471c-ad32-41bcde1c8039`) | `glb_b36` | `6,137` (`users=1`) | `['UVMap', 'UVMap.001']` | Montado `(90,0,90)` en `X_min=-4.968`, `Y=29.355`, `Z=13.790`, LCD táctil `11.2×11.2 cm` (`1:1`) sobre bisel blanco preservando `UVMap.001` |
| 7 | `M2_Silla_Evaluador_Desp_1..3` + `Pleg_1..3` | `Folding Chair` (`f2501274-3807-465c-a03e-f3a1cd97438e`) | `glb_b36` | `7,826` / `7,706` (**`users=3` c/u**) | `['UVMap']` | 5 islas de respaldo + 10 islas de asiento acolchado negro mate/cromo sobre soporte mural de acero (`Y_min=28.4305`, desplegada `0°` / plegada `+84°`) |

*(Se mantuvo `M2_Altavoz_VHF_Techo` limpio empotrado al no existir un altavoz de techo real gratuito adecuado en BlenderKit.)*

**Correcciones de integridad UV y PBR detectadas durante la auditoría visual:**
- **`UVMap.001` preservado:** en `_import_real_asset_mesh()` se eliminó el borrado de capas UV secundarias para que los materiales *baked* de `bk_smoke_detector`, `bk_wall_panel_hik` y `bk_exit_sign` lean su `UVMap.001` real (dejando `"UVMap"` como `active` / `active_render` para las texturas propias).
- **Eliminación de capa `'Float2'`:** `_bm_assign_box_uvs()` pasó de `uv.verify()` (que creaba `'Float2'` con `91.5%` en `(0,0)` sobre las sillas) a `get("UVMap") or new("UVMap")`, restaurando los cojines negro mate (`bc=0.07, met=0.01`) con cerco cromado (`bc=0.94, met=1.00`).
- **Separación de colorespace y tokens seguros:** `_sanitize_asset_materials()` clona el datablock de imagen (`_NC`) si nodos distintos comparten `sRGB` y `Non-Color`, conserva `sRGB` en nodos compartidos `Color`/`Alpha`, y evita falsos positivos como `"orm"` dentro de `"mesh-transformed"`.

---

## 4. Correcciones geométricas de precisión aplicadas en `INT_A`

| # | Objeto(s) | Corrección determinista aplicada | Resultado verificado |
| --- | --- | --- | --- |
| 1 | `3× M2_Proyector_EB810E_*` + `3× M2_EB810E_Optica_Activa_*` | Desplazamiento respetando *instancing*: Norte `+45 mm` `Y`, Oeste `-8 mm` `X`, Este `+8 mm` `X` | `0` colisiones BVH; `45/45` rayos de proyección despejados |
| 2 | `M2_Plafon_Acustico_Grilla`, `M2_Altavoz_VHF_Techo`, puente + Dell cenitales | Reconstrucción de barra central `X=-3.05` (`n_y0=31.855`), altavoz centrado en `(-3.365, 30.670)` y puente/Dell `+8 mm` `Y` | `0` cruces T-bar/LED; confirmado en `11_360_int_techo_proyectores.png` |
| 3 | `M2_Aire_Acondicionado_Consola` *(asset BK real)* | Posicionado directo en `X_max=-1.154`, `Y=30.160`, `Z_min=13.1905` | Apoyado en piso (`<= 2 mm`) y `22 mm` libre de zócalo |
| 4 | `3×` monitores ATC (`Radar`, `ATM`, `Meteo`) | Elevación `+4.5 mm` en `+Z` | Apoyo limpio sobre repisa (`Z=14.134`) |
| 5 | `M2_Esquineros_Interior_360` | Reconstrucción `bmesh` recortada a `Z[13.311, 14.169]` con bisel `3 mm` | `0` solapes contra zócalo/antepecho |
| 6 | `6×` sillas de evaluadores *(asset BK real)* | Posicionadas directo en `Y_min=28.4305`, `Z_min=13.351`, `X=(-3.76, -3.22, -2.68)` | Ancladas al ras del muro Sur (`<= 2 mm`) |
| 7 | Pantallas 360° + `M2_Sim_Blackout_Sobrepuerta` | Clamp de esquinas en `Oeste/Este/Sur` + reconstrucción de sobrepuerta como **4 cajas sólidas** con aletas de **`12 mm`** | Sello opaco (`<= 1.5 mm`), **0 fugas de luz** en `12_360_int_sim_sur_puerta_blackout.png` |

---

## 5. Verificación automatizada (`verificar_m1_m2.py` — 20/20 PASS)

Fuente estructurada: `04_Trabajo en equipo/00_Integracion_Final/validacion_int_a_m1_m2.json` (`VmPeak = 4436.2 MB`).

| # | Invariante | Estado | Detalle |
| --- | --- | :---: | --- |
| 1 | `blender_3_6_lts` | PASS | `Blender 3.6.23` |
| 2 | `bvh_zero_m1_non_twr_collisions` | PASS | `0` colisiones BVH contra `0` mallas no-TWR de M1 en zona TWR |
| 3 | `bvh_zero_shell_collisions_m1` | PASS | `0` colisiones BVH contra `22` mallas envolvente M1 |
| 4 | `camera_and_lighting_integrity_360` | PASS | `18/18` cámaras (`6 QA + 12 360°`) `clip_end >= 2000` y despejadas (`0.35 m`), `legacy fill=0` |
| 5 | `dual_mode_toggle_functional` | PASS | `False → True → False` OK (`M2_Sim_*`, `LED_Techo_Cabina_TWR` `4.2 ↔ 0.15`, luces M2, `legacy fill=0`) |
| 6 | `images_100pct_packed_and_deduped` | PASS | `packed=1291`, `unpacked=0`, `missing_m2=[]`, `dup_sha=0` |
| 7 | `m1_shell_alignment_1to1` | PASS | `41/41` objetos `TWR_*/Piso3_*` alineados `1:1` (`drift <= 1 mm`) |
| 8 | `m2_collections_and_counts` | PASS | `sub=['M2_Sim_Estado_REAL', 'M2_Sim_Estado_SIMULADOR', 'M2_Sim_Hardware_Fijo']`, `int_meshes=72`, `m2_cam_lights=18`, `inta_cams=6`, `dot_dups=[]` |
| 9 | `m2_interior_bounds_and_frustum` | PASS | `72/72` mallas M2 dentro de cabina y frustum (`>= 5 cm`), `polys=822042` |
| 10 | `m2_zero_floating_props` | PASS | `23` apoyos piso/tapete/repisa/muro/techo dentro de `<= 2 mm` |
| 11 | `m2_zero_severe_internal_bvh_overlaps` | PASS | `0` colisiones internas severas (`> 1 mm`) ni pares prohibidos en `72` mallas M2 |
| 12 | `negative_scale_and_normals_health` | PASS | `0` escalas negativas en `113` objetos + normales ALR apuntando al centro interior |
| 13 | `no_base_clone_duplicated` | PASS | `excluded_present=False`, `TWR/Piso3_count=41` |
| 14 | `no_tmp_twr` | PASS | `0` objetos `Tmp_TWR_*` |
| 15 | `pbr_m2_colorspaces` | PASS | `149` materiales M2 auditados recursivamente (`sRGB` / `Non-Color`) |
| 16 | `projector_3x_sightlines_unobstructed` | PASS | `3× EB-810E` (`45` rayos `5×3`) con `0` obstrucciones |
| 17 | `ram_and_mesh_health` | PASS | `72/72` mallas M2 sin NaN/Inf, `total_m2_polys=822042`, `blend=1280.65 MB`, `VmPeak=4436.2 MB` |
| 18 | `simulador_360_blackout_seal` | PASS | Estor puerta márgenes `>= 24 mm` (`Y_S=29.3`, `Y_N=30.6`, `Z_bot=24.0`, `Z_top=41.0`), sello riel/cajón `<= 1.5 mm` |
| 19 | `tower_360_shell_seams_and_m1_audit` | PASS | `10/10` encuentros primarios con `gap 0.0 mm` \| `3` notas solo lectura registradas |
| 20 | `west_door_and_stairs_clearance` | PASS | `Puerta → barandal = 0.886 m`, vano interior despejado, accesos escalera Piso3/Tramo2 libres |

---

## 6. Renders QA principales en Cycles CPU (`1280×720 @ 32 spp`)

Ejecución de **1 cámara por subproceso fresco de Blender** con límites **estrictamente en memoria** (`use_simplify=True`, `simplify_subdivision_render=1`, `--texture-limit AUTO`: `1024` interiores / `512` exteriores en CPU; `OFF` en GPU). Consolidado en `renders/trabajo/00_int_a_m1_m2_qa/qa_render_summary.json` (`views_rendered = 6`, `total_seconds = 1444.16 s`, `max_vm_peak_mb = 24574.8 MB` virtual):

| # | Archivo | Cámara | Modo | `tex_limit` | Tiempo (s) | Tamaño (KB) | Inspección visual |
| --- | --- | --- | :---: | :---: | ---: | ---: | --- |
| 1 | `01_inta_ext_edificio_m1_twr_real.png` | `CAM_INT_A_01_Ext_Edificio_M1_TWR_REAL` | `REAL` | `512` | `210.20` | `1385.6` | PASS: edificio M1 completo + cabina TWR M2 amueblada arriba |
| 2 | `02_inta_int_twr_real_vistas_m1.png` *(re-render)* | `CAM_INT_A_02_Int_TWR_REAL_Vistas_M1` | `REAL` | `1024` | `301.71` | `1419.1` | PASS 10/10: entorno M1 nítido; monitores ATC, EB-810E y Dell cenitales despejados |
| 3 | `03_inta_int_twr_simulador_270.png` *(re-render)* | `CAM_INT_A_03_Int_TWR_Simulador_270` | `SIM` | `1024` | `324.86` | `1430.6` | PASS 10/10: panorámica 270° continua, **A/C portátil blanco real** abajo derecha, **detector Intelbras blanco** arriba centro, EB-810E encendidos |
| 4 | `04_inta_ext_twr_simulador_blackout.png` | `CAM_INT_A_04_Ext_TWR_Simulador_Blackout` | `SIM` | `512` | `199.41` | `1417.9` | PASS: cierre blackout opaco 360° detrás de cristales inclinados |
| 5 | `05_inta_empalme_puerta_pasarela_escalera.png` | `CAM_INT_A_05_Empalme_Puerta_Pasarela_Esc` | `REAL` | `512` | `203.94` | `1607.4` | PASS: puerta Oeste, pasarela, barandales rojos y escalera sin duplicados |
| 6 | `06_inta_ext_airside_norte_twr_real.png` | `CAM_INT_A_06_Ext_Airside_Norte_TWR_REAL` | `REAL` | `512` | `204.04` | `1428.1` | PASS: fachada Airside Norte/NE de M1 con mobiliario M2 visible tras los cristales |

---

## 7. Barrido visual completo 360° (`--suite 360`, `960×540 @ 16 spp`)

Consolidado en `renders/trabajo/00_int_a_m1_m2_qa/360_auditoria/360_render_summary.json` (`views_rendered = 12`, `total_seconds = 1916.19 s`, `max_vm_peak_mb = 25026.8 MB` virtual):

| # | Archivo | Cámara | Modo | `tex_limit` | Tiempo (s) | Tamaño (KB) | Veredicto M2 / Piso 3 | Notas M1 (solo lectura) |
| --- | --- | --- | :---: | :---: | ---: | ---: | :---: | --- |
| 1 | `01_360_ext_n_000.png` | `CAM_360_01_Ext_N_000` | `REAL` | `512` | `148.18` | `779.6` | PASS | `Piso2_Puerta_Mirador_D6` sin hoja |
| 2 | `02_360_ext_ne_045.png` | `CAM_360_02_Ext_NE_045` | `REAL` | `512` | `154.54` | `807.0` | PASS | Vano abierto `Mirador_D6` en Piso 2 |
| 3 | `03_360_ext_e_090.png` | `CAM_360_03_Ext_E_090` | `REAL` | `512` | `152.16` | `817.4` | PASS | Escalera marinera y pasarela sin duplicados |
| 4 | `04_360_ext_se_135.png` | `CAM_360_04_Ext_SE_135` | `REAL` | `512` | `154.80` | `877.6` | PASS | Escalera 6 peldaños y pasarela SE limpias |
| 5 | `05_360_ext_s_180.png` | `CAM_360_05_Ext_S_180` | `REAL` | `512` | `152.00` | `835.7` | PASS | Parche negro Sur en `Torre_Antigua_Nucleo_Int` (`Y=23.40`) + desfase `447.7 mm` en `Tramo2` |
| 6 | `06_360_ext_sw_225.png` | `CAM_360_06_Ext_SW_225` | `REAL` | `512` | `131.60` | `852.5` | PASS | Banda negra bajo ventanal Oeste (`X=-6.00`) + costura lejana plataforma/terreno |
| 7 | `07_360_ext_w_270.png` | `CAM_360_07_Ext_W_270` | `REAL` | `512` | `135.87` | `800.6` | PASS | Puerta Oeste, capota y barandales limpios |
| 8 | `08_360_ext_nw_315.png` | `CAM_360_08_Ext_NW_315` | `REAL` | `512` | `135.27` | `808.8` | PASS | Franja vertical oscura NO (`X=-6.00, Y=33.30`) + vano `Mirador_D6` |
| 9 | `09_360_int_este_ac_corcho.png` *(re-render)* | `CAM_360_09_Int_Este_AC_Corcho` | `REAL` | `1024` | `194.74` | `803.5` | PASS 10/10 | Tablero eléctrico real BK con conduits/AT; sillas plegadas negro mate/cromo |
| 10 | `10_360_int_sur_evaluadores_puerta.png` *(re-render)* | `CAM_360_10_Int_Sur_Evaluadores_Puerta` | `REAL` | `1024` | `183.15` | `802.5` | PASS 10/10 | 3 sillas plegadas negro mate/cromo; panel Hikvision bisel claro `1:1`; letrero `SALIDA` + barra LED blanca |
| 11 | `11_360_int_techo_proyectores.png` *(re-render)* | `CAM_360_11_Int_Techo_Proyectores` | `REAL` | `1024` | `184.39` | `762.0` | PASS 10/10 | **2 difusores HVAC reales** + **detector Intelbras blanco brillante** centrados en paños; 3 EB-810E libres de T-bar/LED |
| 12 | `12_360_int_sim_sur_puerta_blackout.png` *(re-render)* | `CAM_360_12_Int_SIM_Sur_Puerta_Blackout` | `SIM` | `1024` | `189.49` | `758.5` | PASS 10/10 | **3 sillas desplegadas negro mate/cromo**, panel Hikvision blanco, `SALIDA` nítido, **0 fugas blackout** |

---

## 8. Hallazgos estructurales del barrido 360° en M1 (Solo Lectura)

Ninguno de estos hallazgos proviene de `M2` ni de `INT_A`, y **NO fueron modificados** para respetar el aislamiento estricto de `M1`:

1. **Causa raíz exacta de los 3 parches/franjas negras en `Torre_Antigua_Nucleo_Int` (`Pared_Azul_Rustica_TWR`, escala `(1,1,1)`, `custom_normals=False`, `mods=[]`):** polígonos coplanares solapados que provocan auto-intersección de rayos (*z-fighting*) en Cycles:
   - **Fachada Sur `Y = 23.40`** *(evidencia: `05_360_ext_s_180.png`)*: `poly#68` (`0.78 m²`) y `poly#74` (`6.51 m²`) se solapan coplanarmente con `poly#210` (`X[-6.00,-3.95], Z[7.18,11.46]`, `8.77 m²`) — **`7.29 m²`**.
   - **Fachada Oeste `X = -6.00`** *(evidencia: `06_360_ext_sw_225.png`, `08_360_ext_nw_315.png`)*: `poly#109` vs `poly#142` (`12.80 m²` bajo el ventanal `Piso2_Ventanal_APP_Oeste`), `poly#101` vs `poly#142` (`5.88 m²`), `poly#107` vs `poly#142` (`2.42 m²`) y vs `poly#125` (`0.54 m²`, franja vertical NO), `poly#70` vs `poly#213` (`0.50 m²`, esquina SO).
   - **Fachada Norte `Y = 33.30`:** `poly#102` vs `poly#120` (`0.61 m²`) y vs `poly#141` (`0.62 m²`).
   - *Recomendación para M1:* eliminar/disolver las caras coplanares duplicadas residuales de los cortes booleanos en `Torre_Antigua_Nucleo_Int`.
2. **Vano sin hoja (`Piso2_Puerta_Mirador_D6`):** marcos presentes, *raycast* central `Z=9.0 m` devuelve `MISS` (visible en `01`, `02`, `08`).
3. **Desfase vertical escalera inferior (`M1_STAIR_TRAMO2_Z_GAP`):** `447.7 mm` entre `Piso2_Base_Bloque` (`Z_max=8.000 m`) y `Torre_Escalera_Roja_Tramo2` (`Z_min=8.448 m`).
4. **Costura lejana plataforma/terreno:** línea oscura visible en el horizonte suroeste de `06_360_ext_sw_225.png`.
5. **Proximidad de cable coaxial exterior (`TWR_COAX_EAVE_PROXIMITY`):** `12` vértices de `TWR_Antenas_Cable_Coaxial` en alero SE (`X≈-0.89, Y≈28.11, Z≈14.20`), sin invadir la cabina.
6. **Micro-caras degeneradas en assets importados (`M2_IMPORTED_ASSET_ZERO_AREA_FACES`):** caras `< 1e-8 m²` en assets BlenderKit de alta densidad; sin impacto en Cycles ni BVH.

---

## 9. Regeneración desde cero

```bash
# 0. Descargar los 7 modelos reales de BlenderKit para INT_A (si faltan en local)
python3 scripts/modulos/int_a_edificio_m1_m2/descargar_assets_int_a.py

# 1. Re-ensamblar INT_A + ajustes de precisión + 7 grupos de modelos reales + 18 cámaras
$HOME/.local/bin/blender -b --python-exit-code 1 --python scripts/modulos/int_a_edificio_m1_m2/ensamblar_m1_m2.py

# 2. Auditar los 20 invariantes + alineación 1:1 + BVH + apoyos + blackout + PBR + SHA-256
$HOME/.local/bin/blender -b --python-exit-code 1 --python scripts/modulos/int_a_edificio_m1_m2/verificar_m1_m2.py

# 3. Renderizar QA HD (1 cámara por subproceso) y barrido 360°
for v in 1 2 3 4 5 6; do
  python3 scripts/modulos/int_a_edificio_m1_m2/qa_render_m1_m2.py --suite qa --views "$v" --res-x 1280 --res-y 720 --samples 32 --noise-threshold 0.05 --texture-limit AUTO --simplify-subdiv 1
done
for v in 1 2 3 4 5 6 7 8 9 10 11 12; do
  python3 scripts/modulos/int_a_edificio_m1_m2/qa_render_m1_m2.py --suite 360 --views "$v" --res-x 960 --res-y 540 --samples 16 --noise-threshold 0.06 --texture-limit AUTO --simplify-subdiv 1
done
```

---

## 10. Inventario completo de respaldo en Google Drive (`Planos IUAC`)

- **Escena fusionada (`escenas/trabajo/00_integracion_final`, carpeta `11maXr_nUsXMUfgwHq3KqtR2o5Q1Aqojj`):**
  - `escena_edificio_iuac_m1_m2.blend` — `1EeAVtl5V3Z-j2rNB4JGhNfYlU3HNUeFl` (`1,342,854,918` B, MD5 `0dd85377863a0dd94d18e2c7450e8a6c`)
- **Modelos reales INT_A (`escenas/assets/models/int_a_m1_m2`, carpeta `1yoFDVknSgPl8OMMjGM4wgTL40A9VWLTu`):**
  - `bk_ac_portable_b36.glb` — `1ZQ5E9BLYebyEwjgYcTFBUiREITLFnZF9` (`2.7 MB`)
  - `bk_elec_panel_b36.glb` — `1dJfkO1CW3DQlbxLk5E7_nqjj4-JAAvR3` (`967.5 KB`)
  - `bk_exit_sign_b36.glb` — `1ltkn1RYhpdi8pPvDq1nowr-RF26R3S6I` (`599.3 KB`)
  - `bk_folding_chair_b36.glb` — `1PUwXqTLfYMwcXZPE2iuSlWBGaYiFfAAq` (`1.1 MB`)
  - `bk_hvac_vent.blend` — `1udb8ni3cRFZQPDoYa4ynP-mIAASgeDSM` (`1.5 MB`)
  - `bk_smoke_detector_b36.glb` — `1wFp7i9amDvPQN3vHB0fv3qHQB1CJLkPY` (`1.4 MB`)
  - `bk_wall_panel_hik_b36.glb` — `14KT-Z6rxQOAaTZxZ1f9Tavl0MtAAhztx` (`292.1 KB`)
  - `manifest_assets_int_a.json` — `1bLKPWIKvkZ-uS4QSyN8JTpcd26JbWDtt` (`2.2 KB`)
- **Scripts (`scripts/modulos/int_a_edificio_m1_m2`, carpeta `1ASji0C0xsCpw55QxNvtRv_kp1OnuiRFk`):**
  - `descargar_assets_int_a.py` — `1WD_G9seFn85-s0NBk8ASqoLq0ZlDtXVE` *(nuevo)*
  - `ensamblar_m1_m2.py` — `1P-H6piPBNKtDETaOX7Rn9sVnfPyd3SSo` *(actualizado)*
  - `verificar_m1_m2.py` — `1qZRiAXgKlHSL1spfSHV7oQrQBfGM0Fje` *(actualizado)*
  - `qa_render_m1_m2.py` — `17bS-FtukYLBnii3RXOGy-JAgHcUqkpoV`
- **Renders QA HD (`renders/trabajo/00_int_a_m1_m2_qa`, carpeta `1ad2y1Py0IH7FKHH3TnDYw6KwGGwSc_HD`):**
  - `01_inta_ext_edificio_m1_twr_real.png` — `1JTFhBgVCjnETn-x8vdutPOELa18rfLJ4`
  - `02_inta_int_twr_real_vistas_m1.png` — `1_3jLLQM02w0Cyjyqp7SwkbyHTuHajw0U` *(actualizada)*
  - `03_inta_int_twr_simulador_270.png` — `17EdPIO5FWJrmWuNTIWFP2_U_lOhfY_K2` *(actualizada)*
  - `04_inta_ext_twr_simulador_blackout.png` — `1uyop70ZlUQFWtYRHF44Jm3u043vBt3QS`
  - `05_inta_empalme_puerta_pasarela_escalera.png` — `1EnkwYpkcjgR6X8oPnpdjTNzIr6mL2ufn`
  - `06_inta_ext_airside_norte_twr_real.png` — `1mTtblvLfcKhljTa6Sm3IVGJIOAVr6pqf`
  - `qa_render_summary.json` — `1CVT0DijTqUYoCXu-gdIxG0_QMIQb1RPR` *(actualizado)*
- **Subcarpeta barrido 360° (`renders/trabajo/00_int_a_m1_m2_qa/360_auditoria`, carpeta `1Kb4Y6BfpjFY8bvH9RworldReo1LpphMV`):**
  - `01_360_ext_n_000.png` — `1IFoUp8LhBdtrLEKRnUHZL86zMe6EQPOu`
  - `02_360_ext_ne_045.png` — `1JMbAv8zitKIYnvU6gVzn627xswLIRbp7`
  - `03_360_ext_e_090.png` — `1hR6BC5ulC6klk7rYyG1MU15rI65uqFF8`
  - `04_360_ext_se_135.png` — `1uJ_9vZGZMwmuRpSOYHplfcCJOuXJNRVP`
  - `05_360_ext_s_180.png` — `1lizWUI84tjcUGgAN3ubmz4qa4TiN5NRX`
  - `06_360_ext_sw_225.png` — `1u21aaOPdeWYdQimB1CNqYgSU-9Odi8w6`
  - `07_360_ext_w_270.png` — `1rFHbTsAVunQdKlK7b44bRKatqj4y1hr4`
  - `08_360_ext_nw_315.png` — `1z8Zv_qLjGtB14c_Iw8AI_z1rXcXWinkO`
  - `09_360_int_este_ac_corcho.png` — `1t7kyea85nK920UJ8eqmuUVAO0tX7QbL5` *(actualizada)*
  - `10_360_int_sur_evaluadores_puerta.png` — `1zKpFhkcBEAUGRrTHNBNaMKAv7eccLQ2b` *(actualizada)*
  - `11_360_int_techo_proyectores.png` — `17X7GuORIVQ9mrlCAjC3CpuXnwT_QjYkt` *(actualizada)*
  - `12_360_int_sim_sur_puerta_blackout.png` — `1UvIsVwazAk9KVCkNuVL9T-ZFCzt1cC3V` *(actualizada)*
  - `360_render_summary.json` — `1m-4_SnI7gf6xY3qqFHJopMrs2S3Igzde` *(actualizado)*
- **Documentación y validación (`04_Trabajo en equipo/00_Integracion_Final`, carpeta `1xbbG2JoQdOOnC2yf1NKjud4ZrbBiZmCU`):**
  - `validacion_int_a_m1_m2.json` — `1EUZxVJJAURZHRU2H1k_lDtDCfG__27aZ` *(actualizado)*
  - `reporte_int_a_m1_m2.md` — `1fTBTCMI6bl80zACThw8dBkkN3xg06yxS` *(actualizado)*
