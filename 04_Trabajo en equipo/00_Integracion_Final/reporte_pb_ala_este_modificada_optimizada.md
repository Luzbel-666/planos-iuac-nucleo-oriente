# Reporte Técnico — Módulo Aislado `PB_ALA_ESTE_MODIFICADA` (`02B`)

> **Fecha:** `2026-12-26`  
> **Estado:** **Completado, validado visualmente en GPU T4 (`Blender 4.5.9 LTS + AgX`) y aprobado por dirección.**  
> **Alcance:** Únicamente el **módulo aislado de Planta Baja Ala Este** (`escenas/escena_ala_este_planta_baja.blend`, sin fachada fusionada). `escena_fachada_360.blend`, `09_MAESTRO_REALISMO.blend`, `02_M6_PB_RAO_ESTANDAR.blend` y `escena_rao_pb_m6.blend` permanecen **sin modificar**.

---

## 1. Archivos Publicados y Verificación de Integridad

| Ubicación | Ruta | Tamaño | SHA-256 |
| :--- | :--- | ---: | :--- |
| **Módulo aislado raíz (local + Drive)** | `escenas/escena_ala_este_planta_baja.blend` | `312.66 MB` (`312,662,244 B`) | `4197952cf1e6f9587778578b96b07a74ae4361adb2ce1ede7e8dc93d82cf62c1` |
| **Copia de trabajo (local + Drive)** | `escenas/trabajo/00_realismo/02B_PB_Ala_Este_Modificada_Optimizada.blend` | `312.66 MB` (`312,662,244 B`) | `4197952cf1e6f9587778578b96b07a74ae4361adb2ce1ede7e8dc93d82cf62c1` |
| **Entregable con nombre claro (Drive)** | `01_Entregables y Finales/Escenas_3D_Nombres_Claros/02B_Edificio_IUAC_Planta_Baja_Ala_Este_Modificada_Optimizada.blend` | `312.66 MB` (`312,662,244 B`) | `4197952cf1e6f9587778578b96b07a74ae4361adb2ce1ede7e8dc93d82cf62c1` |
| **Renders QA T4 (local + Drive)** | `renders/trabajo/00_pb_ala_este_modificada_qa/*.png` | `3` vistas (`1920×1350`) | `AgX - Medium High Contrast` |
| **Planos limpios 1:100 (Drive)** | `renders/trabajo/00_pb_ala_este_modificada_qa/planos_limpios_1_100/` | `00`–`09` (PDF/PNG + overlays) | Calibrados al origen `(0,0)` |
| **Scripts reproducibles (Git + Drive)** | `scripts/pb_ala_este/` | `4` scripts Python | Ver §4 |

---

## 2. Cambios Geométricos Aplicados (Origen `RAW` Blender: `X_esc = X_door + 5.16`, `Y_esc = Y_door`)

| Área | Modificación | Verificación |
| :--- | :--- | :--- |
| **Extensión bloque Este (`+1.00 m`)** | Desplazamiento `+1.00 m` hacia el Este de Baños Damas/Caballeros, Cuarto de Servicio y Aulas Lima/Kilo/Mike; estiramiento de `Mini-pasillo` (`1.00 → 2.00 m`), `Pasillo Central`, `Hall Central` y `Hall Norte` | `A1_ppv_shifted=89`, `A1_props_shifted=230`, `A1_floor_shifted=6`, `A1_floor_stretched=9`, `A1_ceil_shifted=32`, `A1_ceil_stretched=3`, `A1_juliett_clamped=3`, `max_X_wall = 30.09 m` (`≤ 30.10`) |
| **Auditorio recortado** | Recorte Norte (`Y_door: 37.08 → 34.75 m`, a ras del techo oliva) y Oeste (`-1.50 m` tarima, escalones, podio y accent wall); `20` sillas eliminadas y `80` redistribuidas en 8 filas | `A2_chairs_deleted=20`, `A2_chairs_moved=80`, `max_chair_Y = 34.19 m` (en ensamble: `Auditorio_Silla_F01_N3 world.y = 34.630 m`), `Coord_Tpl_chair_visitor_alt bad_parents=[]` |
| **Baño Norte ampliado** | Ensanchado simétricamente (`3.50 → 6.50 m`, `X_door = [10.34, 16.84]`, `Y_door = [28.00, 35.30]`); WCs, cambiador y 3 duchas desplazados al Oeste; lavamanos y banca al Este; ducha #3 cerrada (`Mesh_885_close`) | `A4_wc_moved=40`, `A4_sh_moved=25`, `A4_sh_close=1`, `A4_bn_mob=20`, `max_Y_wall = 35.31 m` (`≤ 35.34`) |
| **Puerta Este `INAC`** | Reubicada `-1.08 m` al Sur (`Y_door = [27.00, 27.84]`, división de muro `Mesh_788/789`) | `A3_inac_split=2` |
| **Parches QA finales** | `Bano_Ducha_001..003` ajustadas a `X ≥ 15.60, Y ≤ 35.15`; `Rodapies_Faltantes_Globales` recortados (`max_y_w = 34.675`, `max_y_all = 35.280`); `Mesh_37` bajada `-0.003 m` (`Z = 0.237 m`) eliminando Z-fighting con `Mesh_32` en Secretaría | `0` sillas fuera del muro, `0` recuadro negro en Secretaría, `0` Z-fighting |

---

## 3. Optimización Aplicada

| Métrica | Original (`868.74 MB`) | Optimizado (`312.66 MB`) | Mejora |
| :--- | ---: | ---: | ---: |
| **Tamaño en disco** | `868.74 MB` | **`312.66 MB`** | **`-556.08 MB (-64.0%)`** |
| **Mallas únicas** | `3,462` | `2,215` | `1,289` vínculos instanciados seguros (excluyendo `01_Estructura` y `02_Techos_LED`) |
| **Polígonos únicos** | `3,274,070` | `1,702,702` | `44` props pesados decimados (`-1,267,972` polis) + `27` `SUBSURF` eliminados / `215` limitados a nivel `1` |
| **Texturas empaquetadas** | `748.19 MB` | `231.27 MB` | `53` duplicados SHA-256 unificados + `249` texturas reescaladas (`512/1024/2048 px`) |
| **Errores `Auto Smooth`** | `243` | `0` | Corregidos en origen |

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
  - `generar_planos_limpios_sin_leyenda.py`
  - `colab_t4_render_validacion_pb.py`

---

## 5. Próximo Paso Oficial (Integración en `09_MAESTRO_REALISMO.blend`)

Con el módulo aislado `02B` aprobado y resguardado de forma independiente, el siguiente paso es:
1. **Modificar la geometría de la fachada Este/NE** directamente sobre **`09_MAESTRO_REALISMO.blend`** (modelo maestro de alta calidad) siguiendo los `34` vértices calibrados en Google Satellite `z=20` (`u0..u11` + OSM `v13..v34`, `SAT_Y_OFFSET_M = +1.7240 m`, `ΔX = 0.000 m`):
   - `u0=(30.15, 0.00)`, `u1=(30.15, 6.49)`, `u2=(33.94, 6.49)`, `u3=(33.94, 10.51)`, `u4=(30.90, 10.51)`, `u5=(30.90, 19.36)`, `u6=(33.49, 19.36)`, `u7=(33.49, 27.25)`, `u8=(42.31, 27.25)`, `u9=(42.31, 35.78)`, `u10=(20.65, 35.78)`, `u11=(20.65, 45.60)`.
   - Alinear `IUAC_Este_Ventana_Aluminio` y `IUAC_Este_Visera_Gris` a `X_ext = 30.15` y mantener `Airside_Porton_Embarque_05` dentro de `X_ext ≤ 20.65`.
2. **Integrar este módulo aislado (`02B`)** alineado al origen universal `Origen (0,0) = Centro Puerta Principal` (`X_ext = X_esc + 3.44 m`, `Y_ext = Y_esc + 0.44 m`), excluyendo plantillas `*_Tpl_*` del parentado para preservar el posicionamiento exacto de instancias (`Auditorio_Sillas_Estudiantes`, etc.).
3. Re-validar en **Blender 4.5.9 LTS + AgX** sobre GPU T4 y resolver el pequeño tramo de losa frontal SE (`Aula November`), el patio/caseta Este vacío (`u7..u9`) y la ventanería definitiva de los tramos Este/NE modificados.
