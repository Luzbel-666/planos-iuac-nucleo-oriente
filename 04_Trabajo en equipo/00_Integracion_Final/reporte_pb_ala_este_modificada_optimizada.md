# Reporte Técnico — Módulo Aislado `PB_ALA_ESTE_MODIFICADA` (`02B`)

> **Fecha:** `2026-12-26` (`commit f5f1b32`)  
> **Estado:** **Completado, limpiado a 100 % solo interior (`302.77 MB`), validado visualmente en GPU T4 (`Blender 4.5.9 LTS + AgX`) e INTEGRADO dentro del maestro unificado `09_MAESTRO_REALISMO.blend`.**  
> **Alcance:** Módulo aislado `02B` (`4,754` objetos solo interior tras remover `391` elementos exteriores/fachada/acera/pérgola/matas/puertas y vidrios de recepción vía `scripts/pb_ala_este/limpiar_exterior_y_frente_02b.py`). Los módulos base legados (`escena_fachada_360.blend`, `02_M6_PB_RAO_ESTANDAR.blend` y `escena_rao_pb_m6.blend`) permanecen intactos.

---

## 1. Archivos Publicados y Verificación de Integridad (`f5f1b32`)

| Ubicación | Ruta | Tamaño | Hash verificado |
| :--- | :--- | ---: | :--- |
| **Copia de trabajo (local + Drive)** | `escenas/trabajo/00_realismo/02B_PB_Ala_Este_Modificada_Optimizada.blend` | **`302.77 MB`** | MD5 `ba7fe26b4e0c6d41aeab702fe35ad965` · SHA-256 `36d0fb8f7ac9c39e2d012a9c59fa8b0e6646eecc27ad60958be6a125fcea709c` |
| **Entregable con nombre claro (Drive)** | `01_Entregables y Finales/Escenas_3D_Nombres_Claros/02B_Edificio_IUAC_Planta_Baja_Ala_Este_Modificada_Optimizada.blend` | **`302.77 MB`** | MD5 `ba7fe26b4e0c6d41aeab702fe35ad965` · SHA-256 `36d0fb8f7ac9c39e2d012a9c59fa8b0e6646eecc27ad60958be6a125fcea709c` |
| **Maestro unificado con `02B` integrado** | `escenas/trabajo/00_realismo/09_MAESTRO_REALISMO.blend` (`09R`) | **`1,435.13 MB`** (`1,435,130,095 B`) | MD5 `4cf239131213ee7f5b778ae4324b4a7d` · SHA-256 `98cc1ac4871da72d375c7c9692d77025193d6a2873855a10147c4e7322438b71` |
| **Renders QA T4 (local + Drive)** | `renders/trabajo/00_pb_ala_este_modificada_qa/*.png` | `3` vistas (`1920×1350`) | `AgX - Medium High Contrast` |
| **Planos limpios 1:100 (Drive)** | `renders/trabajo/00_pb_ala_este_modificada_qa/planos_limpios_1_100/` | `00`–`09` (PDF/PNG + overlays) | Calibrados al origen `(0,0)` |
| **Scripts reproducibles (Git + Drive)** | `scripts/pb_ala_este/` + `scripts/realismo/integrar_pb_02b_y_fachada_34v_en_09_maestro.py` | `6` scripts Python | Ver §4 y §5 |

---

## 2. Cambios Geométricos Aplicados (Origen `RAW` Blender: `X_esc = X_door + 5.16`, `Y_esc = Y_door`)

| Área | Modificación | Verificación |
| :--- | :--- | :--- |
| **Extensión bloque Este (`+1.00 m`)** | Desplazamiento `+1.00 m` hacia el Este de Baños Damas/Caballeros, Cuarto de Servicio y Aulas Lima/Kilo/Mike; estiramiento de `Mini-pasillo` (`1.00 → 2.00 m`), `Pasillo Central`, `Hall Central` y `Hall Norte` | `A1_ppv_shifted=89`, `A1_props_shifted=230`, `A1_floor_shifted=6`, `A1_floor_stretched=9`, `A1_ceil_shifted=32`, `A1_ceil_stretched=3`, `A1_juliett_clamped=3`, `max_X_wall = 30.09 m` (`≤ 30.10`) |
| **Auditorio recortado** | Recorte Norte (`Y_door: 37.08 → 34.75 m`, a ras del techo oliva) y Oeste (`-1.50 m` tarima, escalones, podio y accent wall); `20` sillas eliminadas y `80` redistribuidas en 8 filas | `A2_chairs_deleted=20`, `A2_chairs_moved=80`, `max_chair_Y = 34.19 m` (en ensamble: `Auditorio_Silla_F01_N3 world.y = 34.630 m`), `Coord_Tpl_chair_visitor_alt bad_parents=[]` |
| **Baño Norte ampliado** | Ensanchado simétricamente (`3.50 → 6.50 m`, `X_door = [10.34, 16.84]`, `Y_door = [28.00, 35.30]`); WCs, cambiador y 3 duchas desplazados al Oeste; lavamanos y banca al Este; ducha #3 cerrada (`Mesh_885_close`) | `A4_wc_moved=40`, `A4_sh_moved=25`, `A4_sh_close=1`, `A4_bn_mob=20`, `max_Y_wall = 35.31 m` (`≤ 35.34`) |
| **Puerta Este `INAC`** | Reubicada `-1.08 m` al Sur (`Y_door = [27.00, 27.84]`, división de muro `Mesh_788/789`) | `A3_inac_split=2` |
| **Parches QA finales** | `Bano_Ducha_001..003` ajustadas a `X ≥ 15.60, Y ≤ 35.15`; `Rodapies_Faltantes_Globales` recortados (`max_y_w = 34.675`, `max_y_all = 35.280`); `Mesh_37` bajada `-0.003 m` (`Z = 0.237 m`) eliminando Z-fighting con `Mesh_32` en Secretaría | `0` sillas fuera del muro, `0` recuadro negro en Secretaría, `0` Z-fighting |
| **Limpieza solo interior (`02B` final)** | Remoción de **`391` elementos exteriores** (fachada, acera, pérgola, matas, puertas y vidrios de recepción) mediante `scripts/pb_ala_este/limpiar_exterior_y_frente_02b.py` | **`4,754` objetos** solo interior, `0` imágenes sin empaquetar, `302.77 MB` |

---

## 3. Optimización Aplicada

| Métrica | Original (`868.74 MB`) | Etapa pre-limpieza (`312.66 MB`) | **`02B` final solo interior (`302.77 MB`)** | Mejora total |
| :--- | ---: | ---: | ---: | ---: |
| **Tamaño en disco** | `868.74 MB` | `312.66 MB` (`-64.0%`) | **`302.77 MB`** | **`-565.97 MB (-65.1%)`** |
| **Objetos** | — | `5,145` | **`4,754`** | `-391` elementos exteriores |
| **Mallas únicas** | `3,462` | `2,215` | Deduplicadas (sin `01_Estructura` ni `02_Techos_LED`) | `1,289` vínculos instanciados seguros |
| **Polígonos únicos** | `3,274,070` | `1,702,702` | `44` props decimados (`-1,267,972` polis) | `27 SUBSURF` eliminados / `215` limitados a nivel `1` |
| **Texturas empaquetadas** | `748.19 MB` | `231.27 MB` | **`0` sin empaquetar** | `53` duplicados SHA-256 unificados + `249` reescaladas |
| **Errores `Auto Smooth`** | `243` | `0` | **`0`** | Corregidos en origen |

---

## 4. Evidencia de Validación Visual en Colab GPU T4

```text
[QA_VERIFY] Blender=4.5.9 LTS | CM=AgX/AgX - Medium High Contrast | Backend=OPTIX ['Tesla T4'] | Denoiser=OPENIMAGEDENOISE (RGB_ALBEDO_NORMAL) | Samples=48 | use_simplify=True | TexLimit=1024 | LightTree=True | MaxBounces=6 | Res=1920x1350 | Tile=512
```

- `01_cenital_completo_fachada_modificada.png`: `307.1 s` (`3,981 KB`, `RSS=3.79 GB`, `Avail=6.66 GB/12.67 GB`)
- `02_cenital_zoom_ala_este_modificada.png`: `121.0 s` (`4,191 KB`, `RSS=3.76 GB`, `Avail=6.83 GB/12.67 GB`)
- `03_aerea_oblicua_fachada_y_este.png`: `122.3 s` (`4,315 KB`, `RSS=3.68 GB`, `Avail=7.10 GB/12.67 GB`)
- **Pipeline anti-OOM (12.67 GiB RAM):** 2 subprocesos efímeros en `/tmp/` (`STAGE1_SLIM` eliminando `2,763` modificadores `Auto Smooth` en fachada + `833` en PB; deduplicación SHA-256 `1038 → 1024` y reducción externa con `PIL` `453.1 → 107.4 MB`, `0` errores, sin `im.scale()`) + `use_simplify=True`.
- **Scripts versionados en `scripts/pb_ala_este/`:**
  - `modificar_y_optimizar_ala_este_pb.py`
  - `patch_qa_ala_este_pb.py`
  - `limpiar_exterior_y_frente_02b.py`
  - `generar_planos_limpios_sin_leyenda.py`
  - `colab_t4_render_validacion_pb.py`

---

## 5. Estado de Integración en `09_MAESTRO_REALISMO.blend` (`COMPLETADO`)

La integración en **`09_MAESTRO_REALISMO.blend` (`09R`)** fue **completada y validada el 2026-12-26** mediante `scripts/realismo/integrar_pb_02b_y_fachada_34v_en_09_maestro.py` (parte de la etapa 2 de `04_Trabajo en equipo/pipeline_maestro.json`):

1. **Fachada Este/NE 34v (`u0..u11` + OSM `v13..v34`, `SAT_Y_OFFSET_M = +1.7240 m`):** `16` muros y `12` copings con `0` solapes 3D, entrecalles unidas en `u10`, muro azul divisorio extendido hasta `X=42.46` con botagua y remate exterior, barandilla perimetral roja de `46` postes dividida en ambas caras del muro azul, alero SE limpio (`u0_u1_Alero Z<=3.45`, cierre Este `X=30.35`), equipos NE asentados en `Z=3.89`, acera frontal al ras del muro amarillo (`Y=-2.05, X=3.60`) y `Mesh_4054` recortada a `X<=33.75`.
2. **Integración `02B` 100 % solo interior:** insertada en origen local-B `(+3.44, +0.44, 0.00)` dentro de `INT_FINAL_Edificio_IUAC_Root`, excluyendo plantillas `*_Tpl_*` del parentado para preservar instancias (`Auditorio_Sillas_Estudiantes`, etc.).
3. **Certificación del maestro unificado `09R` (`f5f1b32`):**
   - `1,435.13 MB` (`1,435,130,095 B`), MD5 `4cf239131213ee7f5b778ae4324b4a7d`, SHA-256 `98cc1ac4871da72d375c7c9692d77025193d6a2873855a10147c4e7322438b71`.
   - `15,035` objetos · `8,962` mallas · `2,430` imágenes empaquetadas (`0` sin empaquetar) · defaults seguros `64 spp + OPENIMAGEDENOISE`.
   - **`10/10` vistas Tesla T4 (`Blender 4.5.9 LTS + AgX + OPTIX + OPENIMAGEDENOISE`)** y **Vialidad `8/8 PASS`** (`validar_gate_vialidad_svbc.py`).
