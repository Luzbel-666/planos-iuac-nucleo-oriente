# Reporte Final de Integración — `INT_FINAL` (SVBC + IUAC Completo)

**Misión:** `INT_FINAL` — Escena Maestra Completa (`M1 2K + M2 TWR + M5 APP + M6 PB RAO` dentro de `INT_B = M4 + M3`)
**Rama Git:** `mod/m4-ecosistema-svbc`
**Motor:** Blender `3.6.23 LTS` estricto (`Principled BSDF` vía `n.type == 'BSDF_PRINCIPLED'`, `sRGB` albedo / `Non-Color` mapas lineales, `0` WebP, `pack_all()` + compresión `zstd`)
**Resolución nativa guardada en `.blend`:** `1920×1080 @ 100%` (renders QA previos ejecutados solo en memoria a `854×480`, `18 spp`, `noise_threshold=0.06`, `OPENIMAGEDENOISE RGB_ALBEDO`, `use_persistent_data=False`, `--texture-limit 512`, `1` cámara por subproceso en CPU local; sin Google Colab; sin renders extra tras integrar `M6`)

---

## 1. Entradas de solo lectura verificadas (intactas bit a bit)

| Entrada | Ruta local | Tamaño exacto | MD5 | ID Google Drive |
|---|---|---|---|---|
| Mapa maestro `INT_B` (`M4 + M3`) | `escenas/trabajo/00_integracion_final/escena_mapa_svbc_m3_m4.blend` | `807,063,128` B (`769.68 MB`) | `8fd4ccd5e350f6a86d309fe71a249a7f` | `18Oc6zfYkUEZ5DtnW-1XE4Ai4r4WBYjfT` |
| Edificio `M1` (2K) | `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend` | `740,098,903` B (`705.81 MB`) | `cbb67088ee5c038f5abb92cd3249b060` | `1e3fOYUKs_F2HpVyVNY10lt9sVK-2caP7` |
| Torre `M2` (Cabina Dual TWR) | `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend` | `153,314,423` B (`146.21 MB`) | `65187515836cba75c7aa2b35bf538ee0` | `1MaIZ-N_-R039mDjBgqvmzZUjy263rqeD` |
| Simulador APP `M5` (Piso 2) | `escenas/trabajo/M5_simulador_app_piso2/escena_app_simulador_m5.blend` | `151,448,662` B (`144.43 MB`) | `a547f3c9a2504d2fcc526dff11b2609b` | `12mprtM_kDy2TRG2M1lNRY__6O8TmySWE` |
| Lista de exclusiones `M5` | `escenas/trabajo/M5_simulador_app_piso2/excluded_objects_m5.json` | 126 nombres exactos | — | `1HzxoJqJhDbq9889aFfznXhv_SLiWOdVe` |
| Auditoría PB RAO `M6` (`7/7 PASS`) | `escenas/trabajo/M6_auditoria_rao_pb/escena_rao_pb_m6.blend` | `420,505,089` B (`401.02 MiB`) | `59d7d48b06440b14b44785a3b106d842` | `1b3DMuCH4jbEGc8RQ-7Veywpu3sQbs0PM` |

> También se reutilizaron los 7 activos preconvertidos de BlenderKit de `INT_A` en `escenas/assets/models/int_a_m1_m2/` (Carpeta Drive `1yoFDVknSgPl8OMMjGM4wgTL40A9VWLTu`) y la lógica de `scripts/modulos/int_a_edificio_m1_m2/ensamblar_m1_m2.py` sin modificar ningún archivo fuente.

---

## 2. Calibración satelital y hallazgo de inversión de signo

Durante la auditoría geométrica contra GPS y la ortofoto `z19` de `INT_B` (`04_Trabajo en equipo/00_Integracion_Final/calibracion_int_final.json` y `00_int_final_calibracion_satelital.png`), se identificó que los valores literales de `empalme_maestro.json` (`rot_z = -100.217°`, `loc = [47.14, -16.39, -0.16]`) corresponden a la transformación `SVBC → Fachada_360` (`sector_9_contexto_aeropuerto_svbc_360`).

| Variante | `rot_z` | `(X, Y)` | Error GPS medio | Error GPS máx |
|---|---:|---|---:|---:|
| Literal `empalme_maestro.json` | `-100.217°` | `(47.14, -16.39)` | `138.452 m` | `205.100 m` |
| **Inversa exacta aplicada (`INT_A → SVBC`)** | **`+100.217°`** | **`(-47.14, +16.39)`** | **`0.200 m`** | **`0.355 m`** |
| Ajuste Kabsch 36 vértices GPS | `+100.176°` | `(-47.130, +16.450)` | `0.185 m` | `0.355 m` |

### Cota vertical `Z_cal = +0.105 m` y zócalo de fundación

- `M4_Terreno_Ortofoto_IUAC_z19`: `-0.086 m`
- `SVBC_Plataformas_Aprons`: `-0.046 m`
- `Asfalto_Lotes_Oeste_y_Perimetral` (tras `+0.105 m`): **`-0.039 m`** (`+7 mm` sobre apron, `+47 mm` sobre `z19`)
- `Asfalto_Explanada_Guardia_Oeste`: **`-0.037 m`**
- `Asfalto_Explanada_Frontal_Este`: **`-0.035 m`**
- `Estac_Linea_*`: **`-0.029 m`** (`-15 mm` por debajo de vialidad `M3` en `-0.014 m`)
- `Acera_Frontal_IUAC`, `Acera_Frontal_Guardia`, `Acera_Acceso_BAER`, arranque de muros: **`+0.105 m`**
- **`INT_FINAL_Zocalo_Fundacion`**: `Z_loc = [-0.250, -0.002]` → mundo **`[-0.145 m, +0.103 m]`** (empotrado `5.9 cm` bajo `z19` y `9.9 cm` bajo `SVBC_Plataformas_Aprons`, eliminando holguras en esquina Airside y evitando Z-fighting bajo pisos PB).

---

## 3. Limpieza quirúrgica de solapes y sellado `M5`

| Acción | Detalle | Resultado |
|---|---|---|
| Bloques FSX / postes en huella `INT_A` | `Terminal_2`, `Ant_1`, `4ltclstr`, `4ltclstr_01`, `4ltclstr_03`, `AM_US_Navy_Flag_01` | Ocultos en viewport y render (también mediante *library overrides* en `linked.blend`) |
| Contexto duplicado de `06_Ext_Vialidad_y_Entorno` | Planos horizonte/satélite/apron, líneas aéreas duplicadas, vías externas `Av_Aeropuerto`/`Asfalto_Av*` y cajas de contexto lejano | `104` objetos eliminados en Etapa B |
| Luces `SUN` duplicadas | `Sun_SVBC_Key` (importada desde `INT_A`) | Eliminada; único sol activo `Sol_SVBC_Barcelona` con `SVBC_Daylight_World` |
| Luz legada TWR | `Fill_Cabina_TWR_Interior` | `energy = 0.0`, oculta en viewport y render |
| Poda de vegetación/props `M4` | `M4_SVBC_Vegetacion_Entorno_IUAC` y `M4_SVBC_Detalles_Prioritarios` con margen `2.0 m` | `0` intrusiones dentro de la huella de `INT_A` |
| Exclusiones `M5` (`excluded_objects_m5.json`) | Ventana oeste inventada + `109` `Int7_APP_*` + `15` props legados (incluidas 4 luces puestas a `0 W`) | `126/126` ocultos y `0` reactivados |
| Sellado exterior ventana Oeste `M5` | `M5_Parche_Exterior_Ventana_Oeste` (`X[-6.005,-5.815], Y[28.86,32.64], Z[8.76,10.19]`, `Pared_Estuco_Azul_Aviacion`) | `25/25` impactos raycast exteriores (previo `0/25`) |
| Colecciones base clonadas excluidas | `M2_Base_Clonada_Fachada360_Piso3_TWR`, `M5_Base_Clonada_Piso2_APP`, `M6_Base_Contexto_Fachada_PB` | Ausentes |
| Sustitución PB Ala Este → **`M6`** | `M1_PB_Ala_Este_Integrada` reemplazada por **`M6_PB_RAO_Corregido`** (`3578` objetos, `escena_rao_pb_m6.blend` en origen `(0,0,0)`) | Propagada en `INT_A`, `completa` y `linked` (`root["source_m6"]`) |
| Saneamiento PBR `Non-Color` + dedup SHA-256 | `_fix_pbr_noncolor_sockets()` (con clon `_NC` si se comparte con `sRGB`) + `user_remap()` y `bpy.data.textures` | `INT_A`: `fixed=7, cloned=4, dedup=854`; `Completa`: `nc_fixed=2, nc_cloned=4, dedup=83` |
| **Reconstrucción satelital Airside IUAC** (`_rebuild_airside_iuac_apron_satellite_faithful`) | Eliminación de 5 dedos falsos FSX AFCAD (`SVBC_Calles_de_Rodaje`: `22` caras, `SVBC_Lineas_Rodaje`: `11` caras); plataforma central envejecida `INT_FINAL_Apron_Central_IUAC` (`Z=-0.0425 m`, `Mat_INT_FINAL_Apron_Central_Weathered`); fillets curvos NW/SW `INT_FINAL_Fillets_Rodaje_Oeste` (`Z=-0.0325 m`); reconstrucción de `M4_Plataforma_Demarcacion_IUAC` (`363` polígonos: 4 bahías curvas de doble carril, arcos guía en T, vía blanca Airside y margen segmentado); `M4_Baliza_Twy_000..007` movidas al hombrillo Oeste (`u=-12.0 m`) | Empalme fiel a ortofoto `z19` sin dedos oscuros ni línea diagonal sobre la esquina NO del IUAC |

---

## 4. Pipeline reproducible y ejecución con `--m6-blend`

Scripts en `scripts/modulos/int_final/`:
- `ensamblar_maestra_svbc_iuac.py` (`--stage {a,b,patch-b,linked,all}`; `INTA_COLS_FOR_FINAL` e `INTA_COLS_FOR_LINKED` incluyen `M6_PB_RAO_Corregido`)
- `verificar_maestra.py` (`F01..F10`, flag `--check-drive`, valida `pb_collection` / `pb_objs` y ausencia de `M6_Base_Contexto_Fachada_PB`)
- `qa_render_final.py` (CPU local `854×480`, `18 spp`, `--texture-limit 512` por defecto, `1` cámara por subproceso)

Comando usado para integrar `M6_PB_RAO_Corregido`:

```bash
python3 scripts/modulos/int_final/ensamblar_maestra_svbc_iuac.py \
  --stage all \
  --m6-blend escenas/trabajo/M6_auditoria_rao_pb/escena_rao_pb_m6.blend \
  --m6-col M6_PB_RAO_Corregido
```

---

## 5. Entregables `.blend` finales

| Archivo | Tamaño exacto | MD5 | Compresión | Nativa | Pico RAM (`VmPeak`) |
|---|---:|---|---|---|---|
| `escena_edificio_iuac_m1_m2.blend` (`M1 2K + M2 + M5 + M6`) | `875,170,534` B (`834.63 MB`) | `6d920c85fd2da74a0d8c2372e6dc946c` | `zstd` | `1920×1080 @ 100%` | `5163.5 MB` (Etapa A) |
| `escena_maestra_svbc_iuac_completa.blend` (portátil) | `1,554,566,802` B (`1482.55 MB`) | `142f982949ae3a17a0db1ff30c37c656` | `zstd` | `1920×1080 @ 100%` | `6668.7 MB` (Etapa B) |
| `escena_maestra_svbc_iuac_linked.blend` (viewport) | `100,058` B (`0.10 MB`) | `657ad3a0cae72767101a993eed368522` | `zstd` | `1920×1080 @ 100%` | 2 librerías relativas `//` + overrides |

---

## 6. Verificación automática (`verificar_maestra.py` — `10/10 PASS`)

| Check | Descripción | Estado | Métrica clave |
|---|---|---|---|
| `F01` | Blender 3.6.23, entradas inmutables, 1080p nativa y `zstd` | **PASS** | `sources_ok=True`, `zstd={int_a,completa,linked}: True` |
| `F02` | `0` árboles/props `M4` dentro de `INT_A` y `Terminal_2`/`Ant_1` ocultos | **PASS** | `m4_intrusions=[]`, `6/6` ocultos |
| `F03` | Separación `Z` sin coplanaridad (`0` Z-fighting) | **PASS** | `z_conflicts=[]` |
| `F04` | Sol único, `World` `INT_B` y `Fill_Cabina_TWR_Interior` apagado | **PASS** | `['Sol_SVBC_Barcelona']`, `SVBC_Daylight_World` |
| `F05` | `126` excluidos `M5` ocultos + colecciones `M5`/`PB` completas sin clones | **PASS** | `visible_excl=[]`, `lit_excl=[]`, `m5=[109,395,21]`, **`pb_collection='M6_PB_RAO_Corregido'` (`3578` objs)** |
| `F06` | PBR 3.6, `0` WebP, `0` rotas/sin empaquetar, `0` dup SHA-256+colorspace | **PASS** | `imgs=2315`, `unpacked=0`, `broken=0`, `sha_dups=0`, `cs_errors=[]` |
| `F07` | Toggle dual TWR (`REAL`/`SIMULADOR`) y ventana Oeste `M5` sellada | **PASS** | `real_ok=True`, `sim_ok=True`, `25/25` raycast |
| `F08` | Integridad `M3` (`m3_iter_24`), pasto PBR 2K WS, voleibol, `H1`/`H2`/`SENIAT` | **PASS** | `m3_objs=3227`, `grass_ws_ok=True`, `voley_ok=True` |
| `F09` | `clip_end >= 2500 m` en todas las cámaras y `>=9` cámaras `INT_FINAL` | **PASS** | `qa_cam_count=10`, `short_clip_cams=[]` |
| `F10` | Escala positiva, apertura `linked.blend` y overrides (respaldo Drive validado con `--check-drive`) | **PASS** | `root_scale=[1,1,1]`, `linked_overrides_ok=True`, `vm_peak_mb=11573.7` |

---

## 7. Galería QA (`renders/trabajo/00_integracion_final/`)

| Vista | Archivo | Modo | Tiempo CPU | Tamaño | `VmPeak` | Inspección visual |
|---|---|---|---:|---:|---:|---|
| `00` | `00_int_final_calibracion_satelital.png` | Diagnóstica | — | `3,034,160` B | — | Encaje exacto `(+100.217°, -47.14, +16.39)` sobre `z19` |
| `01` | `01_int_final_cenital_completa.png` | `REAL` | `260.35 s` | `653,514` B | `27274.3 MB` | Encuadre `ortho_scale=1220`: 5 dedos falsos FSX eliminados, plataforma central envejecida, 4 bahías curvas, fillets NW/SW, pistas `02/20` y `15/33`, IUAC, `HANAGARES_1` y `M3` completo |
| `02` | `02_int_final_fachada_principal_avaero.png` | `REAL` | `247.99 s` | `554,670` B | — | Fachada principal IUAC, estacionamiento y `Av. Aeropuerto` alineados |
| `03` | `03_int_final_airside_twr_hangares.png` | `REAL` | `292.25 s` | `533,871` B | `28035.8 MB` | Lado Airside: plataforma envejecida, bahías curvas amarillas, vía blanca de servicio, muro oeste `M5` sellado y `HANAGARES_1` abiertos |
| `04` | `04_int_final_peatonal_loggia_vano0.png` | `REAL` | `283.56 s` | `489,954` B | `25991.7 MB` | Acera, topes, Loggia Sur y Vano 0 limpios sin Z-fighting |
| `05` | `05_int_final_twr_real_pistas_svbc.png` | `REAL` | `307.82 s` | `546,871` B | `27269.8 MB` | Interior cabina TWR mirando a bahías curvas reconstruidas, fillets NW/SW, pistas reales `15/33`, `02/20` y hangares SVBC |
| `06` | `06_int_final_twr_simulador_270.png` | `SIM 270°` | `329.40 s` | `567,921` B | `27333.2 MB` | Blackout total frente al sol de SVBC; proyección panorámica 270° nítida |
| `07` | `07_int_final_app_m5_interior.png` | `REAL` | `325.61 s` | `505,143` B | `26504.7 MB` | Interior Simulador APP `M5` sin filtración solar ni `Int7_APP_*` |
| `08` | `08_int_final_transicion_iuac_h1_m3.png` | `REAL` | `285.77 s` | `565,345` B | `27964.3 MB` | Transición continua IUAC → `Av. Aeropuerto` → `HANAGARES_1` → `M3` |
| `09` | `09_int_final_base_z_esquina_airside.png` | `REAL` | `301.07 s` | `468,633` B | `25989.8 MB` | Esquina Airside sin línea amarilla errónea, concreto envejecido + línea blanca de servicio reflejada en ventanales y zócalo continuo (`Z=-0.145 m` mundo) |
| `10` | `10_int_final_app_m5_muro_oeste.png` | `REAL` | `322.59 s` | `457,530` B | `25992.2 MB` | Muro Oeste sellado del simulador `M5`, cero luz solar exterior, tablero radar y salida |
