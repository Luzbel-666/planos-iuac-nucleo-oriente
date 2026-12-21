# Reporte Misión M6 — Auditoría Fotogramétrica y Corrección en Bucle de RAO (PB Ala Este)

## 1. Metadatos y Entregables

| Campo | Valor |
| --- | --- |
| **Módulo / Rama Git** | `M6_auditoria_rao_pb` · rama local `mod/m6-auditoria-rao-pb` (0 binarios en Git, sin push) |
| **Versión de Blender** | `3.6.23 LTS` estricto (`Principled BSDF` vía `n.type == 'BSDF_PRINCIPLED'`, `sRGB` albedo / `Non-Color` datos, 0 WebP, máx. `2048 px`, `pack_all()` + zstd) |
| **Fuente base (solo lectura)** | `escena_edificio_completo_m1.blend` (Drive ID `1e3fOYUKs_F2HpVyVNY10lt9sVK-2caP7`, `740,098,903` B, MD5 `cbb67088ee5c038f5abb92cd3249b060`) |
| **Base aislada extraída** | `escenas/trabajo/M6_auditoria_rao_pb/base_rao_pb_m6.blend` (`508,317,106` B / `508.32 MB` / `484.77 MiB`) |
| **Entregable final (`.blend`)** | `escenas/trabajo/M6_auditoria_rao_pb/escena_rao_pb_m6.blend` |
| **Tamaño exacto entregable** | **`420,505,089` bytes (`420.51 MB` decimal / `401.02 MiB` binario)** — `< 450 MB` (`29.49 MB` de margen) |
| **MD5 entregable** | `59d7d48b06440b14b44785a3b106d842` |
| **Drive File ID (`.blend`)** | **`1b3DMuCH4jbEGc8RQ-7Veywpu3sQbs0PM`** (carpeta `M6_auditoria_rao_pb`: `1PiUwWjfTcV0TXIDSMWfqS28rT9dVzKpb`) |
| **Resolución nativa `.blend`** | `1920×1080` (`100%`, `Filmic`, `CYCLES`, PNG RGBA) |
| **QA rápido local ejecutado** | Cycles CPU local, `854×480` (480p, 16:9), `18 spp`, `noise_threshold = 0.06`, `OPENIMAGEDENOISE`, `use_persistent_data = False`, 1 cámara por subproceso — **25/25 vistas inspeccionadas** |
| **Verificación `verificar_m6.py`** | **`7/7 PASS` (`exit code 0`, `all_pass: true`)** |

### Respaldos en Google Drive (`Planos IUAC` — carpetas nuevas exclusivas M6)

| Carpeta / Archivo | Drive ID |
| --- | --- |
| `escenas/trabajo/M6_auditoria_rao_pb/` | `1PiUwWjfTcV0TXIDSMWfqS28rT9dVzKpb` |
| └ `escena_rao_pb_m6.blend` | `1b3DMuCH4jbEGc8RQ-7Veywpu3sQbs0PM` |
| `scripts/modulos/m6_auditoria_rao_pb/` | `19uUtRjCDn-ROkfrAC6ZTjVCtiNwdQYQ6` |
| └ `extraer_rao_m6.py` | `1vFkVKbTYaNQ46pyTR5V65lSSGrf_FA-x` |
| └ `construir_rao_m6.py` | `1lwil3A66gClZvGw272MrX21o-xJfpgkM` |
| └ `verificar_m6.py` | `1N1BGjQt8TjzlgTrPQQBONw1MkLtrtp8w` |
| └ `qa_render_m6.py` | `1Py0dqmAWo-YaYxvlfJ8iUN6gWYZFt9Ck` |
| `renders/trabajo/M6_qa/` (25 PNGs + `qa_render_summary.json`) | `1t3NUOqydTdbrr--zzWisQSJyBJmNSJos` |
| `04_Trabajo en equipo/M6_Auditoria_RAO_PB/` (`reporte_m6.md` + `m6_verify_final.json`) | `1YmYk9Dj-ZL3N__z19WjIsJrvYN2KpGGJ` |

---

## 2. Resultado de Verificación Automatizada (`verificar_m6.py`)

Comparación exacta entre la base extraída de M1 (`m6_baseline_verify_v3.json`) y el entregable final Ciclo 5 (`m6_verify_final.json`):

| Check | Base M1 (`base_rao_pb_m6.blend`) | Final M6 (`escena_rao_pb_m6.blend`) | Estado |
| --- | --- | --- | --- |
| **`V01` Entorno, colecciones y tamaño** | `508.32 MB` (`> 450 MB`), `PB=3551`, `CTX=176` | **`420.51 MB / 401.02 MiB`**, `1920×1080`, `PB=3578`, `CTX=176`, `0` instancias rotas | **PASS** |
| **`V02` Fronteras estrictas M1** | `0` errores (`roof_bottom_ref_z = 3.60`) | **`0` errores** (`Vano 0` despejado, `X <= 29.20`, `Y >= 0.60` Loggia / `>= 0.37` Frente Sur, **`Z <= 3.445 m`** bajo losa M1) | **PASS** |
| **`V03` Integridad física / flotantes / Z-fighting** | `1` escala colapsada (`RecepDir_DeskMat`), `4` flotantes, `30` Z-fight | **`0` aplastados, `0` escalas inválidas, `0` flotantes/hundidos, `0` Z-fighting visible** | **PASS** |
| **`V04` Colisiones AABB + BVH reales** | `30` colisiones entre muebles (`416` inst.) | **`0` colisiones entre muebles (`414` inst.), `0` colisiones con fachada contexto** | **PASS** |
| **`V05` Puertas y señalética (determinante > 0)** | `0` espejados | **`0` espejados o invertidos** | **PASS** |
| **`V06` PBR, colorspaces, empaquetado, `<=2048 px`** | `1` `4096²` TIF, `56` `bad_colorspace`, `1` `NO_BSDF` (`Metal A scratched.002`) | **`932` empaquetadas, `0` sin empaquetar, `0` WebP, `0` `>2048 px`, `0` enlaces rotos, `0` `bad_colorspace`, `0` duplicados byte, `0` nodos inválidos** | **PASS** |
| **`V07` Iluminación PB equilibrada** | `2` luces fuera de rango (`Luz_Vestibulo_S/N` en `Z=3.80`) | **`42` luces PB, `0` fuera de rango (`0.15 <= Z <= 3.42 m`)** | **PASS** |
| **Resumen** | `2/7 PASS` | **`7/7 PASS` (`all_pass: true`)** | **OK** |

> **Nota metodológica sobre precisión en `V03`/`V04`:**
> - En `V03`, el detector de Z-fighting evalúa todas las superficies horizontales visibles (pisos, plataformas, tarimas, escritorios, sofito de techos y tapas de muros/cielorrasos), excluyendo únicamente caras inferiores enterradas (`wn.z < -0.995, z <= 0.245`) y uniones constructivas delgadas muro-rodapié (`z <= 0.245, min(ox,oy) < 0.22 m`) que jamás se renderizan como coplanares.
> - En `V04`, el límite de polígonos para BVH real se elevó de `18,000` a `120,000` (en `base_rao_pb_m6.blend` y `construir_rao_m6.py`), eliminando falsos positivos de fallback AABB en activos reales de alto detalle (`Office Chair.003` con `56,218` polys, `plastic_crate_01` con `18,320` polys y `Taller_Tpl_metal_shelf` con `25,536` polys).

---

## 3. Caso de Estudio — Alturas de Techo PB Este vs M1 (Opción C Aprobada)

### 3.1 Diagnóstico estructural en M1

La auditoría cruzada de `escena_edificio_completo_m1.blend` contra las fotos reales (`Banco de Fotos/1..21`) identificó la causa raíz de la colisión de techos:

- **No existe Planta Alta al Este de `X = 4.60 m`:** la totalidad del ala RAO es de un solo nivel (`PA4`/Charlie, `Descanso 1`, `PA5A`/`PA5B`/APP/Mirador se ubican en `X <= 4.60 m`).
- **`PB_Losa_Cubierta_Principal`:** losa plana continua `X[-52.22, 29.22] × Y[0.36, 45.45] × Z[3.450, 3.750]` (`0.300 m` de espesor). Su cara inferior (`-Z` en **`3.450 m`**) tiene asignado `Pared_Estuco_Azul_Aviacion` (azul marino oscuro) y solo fue recortada en `Int1_HallPB` (`X[-5.84, 0.00]`).
- **`PB_Losa_Cubierta_Desnivel_Frontal`:** bloque macizo `X[11.475, 24.395] × Y[0.355, 11.495] × Z[3.750, 4.450]` (`1.000 m` total junto con la losa principal; pretil `IUAC_Pretil_Coping` en `5.170 m`).
- **Escalón bajo al Norte de `Y = 11.500 m`:** `PB_Azotea_Este_Baja_y_EsquinaDer` `X[11.470, 29.235] × Y[11.500, 22.000] × Z[3.750, 3.900]` (cubre gradas de Hall Sur, Segundo Pasillo, Golf, Baños D/C, Taller Kilo y Cuarto de Servicio).
- **Límite `IUAC_Loggia_Plafon`:** penetra en `Y[0.02, 1.45]` a `Z = 2.850 m` sobre el frente sur de Recepción/Jefatura.

### 3.2 Jerarquía escalonada de 4 niveles implementada (Opción C — `Z <= 3.440 m`)

Para ser **100% plug-and-play en M1/M6 hoy** (sin cortar ninguna losa de fachada) y reflejar fielmente la jerarquía espacial real de las fotos (pasillo central y Auditorio claramente más altos; salones y servicios más acogedores), se implementó en [`apply_option_c_ceiling_hierarchy()`](file:///home/antigravity/planos-iuac-nucleo-oriente/scripts/modulos/m6_auditoria_rao_pb/construir_rao_m6.py#L1522):

| Nivel | Ambientes | Cota piso | Cota cielo raso (`Z_bot..Z_top`) | Altura libre | Referencia visual / nota |
| --- | --- | --- | --- | --- | --- |
| **1 — Servicios bajos** | Cuarto de Servicio | `0.00` | `2.420..2.500 m` | `2.42 m` | El ambiente más bajo real (`58/59.png`); lámpara y luz en `2.42 / 2.35` |
| **1b — Baños D/C y NW** | Baños Damas/Caballeros, Baños NW | `0.00` | `2.580..2.660 m` | `2.58 m` | Coincide con proporción compacta real (`56/60/73/83.png`) |
| **2a — Aulas / Oficinas `0.00`** | Foxtrot, Taller Kilo, Lima, Mike, Cafetín, Licencias INAC | `0.00` | `2.760..2.840 m` | `2.76 m` | Proyectores acortados (`0.15 m`) y campana Cafetín enrasados; **Baños Norte** en `2.780..2.860 m` para librar ventana norte (`2.70 m`) |
| **2b — Circulación baja** | 1er Pasillo/Vestíbulo, Hall Cafetería, Corredor L Lima, Vestíbulo Nicho E | `0.00` | `2.800..2.880 m` | `2.80 m` | Incluye dos techos nuevos faltantes (`M6_Techo_Vestibulo_NichoE`, `M6_Techo_Corredor_L_Lima_O/N`) |
| **2c — Ala Sur `+0.24` (bajo Loggia)** | Jefatura, Aula India, Plafón flotante Recepción | `+0.24` / `0.00` | `2.845..2.925 m` | `2.605 m` / `2.845 m` | Enrasa limpio bajo `IUAC_Loggia_Plafon` (`2.850 m`); `Mesh_1102` dividida entre India y Hotel |
| **2d — Ala Sur `+0.24` (frente)** | Secretaría, Golf, Hotel, November, Juliett | `+0.24` / `0.06` | `2.920..3.000 m` | `2.68 m` (`2.86 m` foso Nov.) | Cierra sobre vanos y puertas sin invadir `PB_Losa_Cubierta_Principal` |
| **3 — Altos** | **Auditorio** | `0.00` / `+0.65` | `3.360..3.440 m` | `3.36 m` (`2.71 m` tarima) | Sobre-muros `M6_Auditorio_SobreMuro_*` en `3.201..3.430` |
| **3b — Eje central alto** | **Segundo Pasillo RAO + Gradas Hall Sur** | `0.00` / `+0.24` | `3.380..3.440 m` | **`3.38 m`** (`+58 cm` sobre 1er Pasillo) | `Mesh_1056` dividida vs Servicio; sobre-muros `3.201..3.430` (sin `SO` redundante sobre `Mesh_379`) |
| **4 — Tragaluz modular** | **Hall Sur (nave T invertida)** | `+0.24` | `3.380..3.420 m` (difusor `3.405..3.430`) | `3.18 m` (M6) / **`3.94 m` (`INT_A`)** | 10 lamas blancas transversales + cofia continua `Sofito_N` sellando borde norte (`--hall-sur-z 3.42` por defecto; `4.18` listo para `INT_A`) |

*Todos los muros/particiones no techo se recortaron estrictamente a `<= 3.434 m` (`Mesh_461/463 <= 3.430 m`) en modo M6 para evitar Z-fighting contra tapas de cielo raso en `3.440 m`.*

### 3.3 Receta exacta para elevar el tragaluz de Hall Sur en `INT_A` (`--hall-sur-z 4.18`)

Cuando `INT_A` integre `M6_PB_RAO_Corregido` y quiera reproducir la nave elevada real (`~4.18 m` libres, `4.25–4.35 m` en `54/55.png`) bajo la cubierta frontal existente:

1. **Recorte booleano exacto en `PB_Losa_Cubierta_Principal`:** ejecutar `carve_bool_exact` en `X[12.10, 22.40] × Y[6.60, 11.40] × Z[3.35, 3.85]`.
2. **Vaciado inferior de `PB_Losa_Cubierta_Desnivel_Frontal`:** ahuecar únicamente `Z[3.70, 4.25]` dentro de `X[12.10, 22.40] × Y[6.60, 11.40]`, **conservando íntegra la tapa superior `Z[4.25, 4.45]`** (preserva ductos en `4.56..4.82 m` y pretil `IUAC_Pretil_Coping` en `5.170 m`).
3. **Recorte de `IUAC_Loggia_Plafon`:** reducir de `Y[0.02, 1.45]` a `Y[0.02, 0.60]` para despejar el cielo raso sobre el frente interior.
4. **Regeneración y verificación elevada:** ejecutar:
   ```bash
   blender --factory-startup -b escenas/trabajo/M6_auditoria_rao_pb/base_rao_pb_m6.blend \
     --python-exit-code 1 --python scripts/modulos/m6_auditoria_rao_pb/construir_rao_m6.py \
     -- --hall-sur-z 4.18
   blender --factory-startup -b escenas/trabajo/M6_auditoria_rao_pb/escena_rao_pb_m6.blend \
     --python-exit-code 1 --python scripts/modulos/m6_auditoria_rao_pb/verificar_m6.py \
     -- --z-cap-mode int_a
   ```
   y actualizar `V06` de `verificar_m1.py` para admitir `Z <= 4.305 m` únicamente dentro de `X[11.45, 24.41] × Y[0.34, 11.48]`. *(Nota: los faldones `M6_HallSur_SobreMuro_*` se generan automáticamente cuando `hall_sur_z > 3.44`.)*

---

## 4. Auditoría Ambiente por Ambiente (Carpetas `1.` a `21.`)

*(Las fotografías numeradas en `Banco de Fotos/` reflejan el cascarón real en obra; `ChatGPT Image *.png`, `*_prompt.json`, `Planos_IUAC_Distribucion_General_RAO.pdf` y `rao_3d_spec.py` definen los acabados objetivo aplicados sobre dicho cascarón.)*

| # / Carpeta | Ambiente RAO | Ref. clave | Hallazgos detectados en base M1 | Corrección aplicada en M6 | Vista QA final | Estado |
| --- | --- | --- | --- | --- | --- | --- |
| **1.** Fachada Entrada | Loggia Sur, Vano 0 y encuentros | `1. Fachada...` | Verificar despeje `Vano 0`, frente sur `Y >= 0.37` y Loggia `Y >= 0.60` | Validado en `V02` (`0` cruces), `M6_Base_Contexto_Fachada_PB` intacta, plafón Recepción enrasado en `2.845` | `m6_24`, `m6_00` | **APROBADA** |
| **2.** Recepción Principal | Recepción Principal | `01/04.png` | Brecha `Z=2.65..3.06`, antepecho interior expuesto, `RecP_Luz_Cove_Izq` en `Y=0.22`, paneles LED cuadrados bruscos | Cerrada brecha/antepecho crema (`Y>=0.60`), luz cove movida a `Y=0.68`, `RecP_Estuco_Crema` más cálido, removidos `RecP_Panel_LED_*`, luz balanceada con pinspots | `m6_01` | **APROBADA** |
| **3.** Primer Pasillo | Vestíbulo / Primer Pasillo | `03/04/16/17.png` | `Luz_Vestibulo_S/N` en `Z=3.80` (`V07`), nicho este sin losa de techo, paneles LED movidos a `3.194` por malla compartida `Mesh_1014` | Luces bajadas a `2.72` bajo techo `2.80 m`, creado `M6_Techo_Vestibulo_NichoE`, desacoplada malla `Mesh_1014` (`users=78`) restaurando todos los LED empotrados | `m6_02` | **APROBADA** |
| **4.** Aula del Primer Pasillo | Aula Foxtrot | `06.png` | Escritorio docente procedural blanco, colisión silla-escritorio, poste proyector largo | Plantilla `Escritorio_Docente_Aula` reemplazada con `bk_metal_desk.blend` real (`scale=1`), silla separada BVH, techo `2.76 m`, poste VideoBeam acortado `0.15 m`, LED empotrados visibles | `m6_03` | **APROBADA** |
| **5.** Segunda Entrada | Acceso doble vidrio a 2do Pasillo | `16/17.png` | Puertas vidrio con Fresnel oscuro tipo espejo; vista al pasillo cortada por cull caja `X<=16` y junta negra en muro sur | Shader `Puerta_BK_Vidrio_Claro` con `Layer Weight` acotado (`0.05..0.28`) + transparente en sombras; cull ampliado a `X=26.5`; junta negra resuelta en Segundo Pasillo | `m6_04` | **APROBADA** |
| **6.** Coordinación Académica | Coordinación Académica | `19.png` (ref. oficina) | Falso positivo BVH en 3 sillas ergonómicas por límite `18k` polys (`Office Chair.003` tiene `56,218`), LED oculto en `3.194` | Elevado límite BVH a `120k`, restauradas posiciones originales M1 de `Coord_NE/SE/SO` (`0` colisiones reales dentro de cada escritorio L), techo `2.76 m` con LED empotrados | `m6_05` | **APROBADA** |
| **7.** Segundo Pasillo Principal | Eje central RAO (`Y=14.5..17.5`) | `19/21/56/62/67.png` | Misma altura que pasillo 1 en M1, `Mesh_1056` sin dividir sobre Servicio, franja negra por Z-fighting vertical de `M6_PasilloC_SobreMuro_SO` sobre `Mesh_379` | Elevado a **`3.38 m`** (`+58 cm` vs 1er Pasillo), luz `M6_Luz_Pasillo_C3`, `SobreMuro_SO` eliminado y resto ajustado a `3.201..3.430` exacto, LED empotrados visibles hasta Servicio | `m6_06` | **APROBADA** |
| **8.** Ala Derecha vista general | Integración PB Este / vista cenital | `planos/preview_rao` | Z-fighting en plataformas `Z=0.0` (`Mesh_15/19/20`, `Mesh_32/34/37..44`, `Mesh_1930/1931`), anexo contexto visible en `m6_00` | Eliminados duplicados `Mesh_19/20`, dividida `Mesh_37` en 2 losas no solapadas, elevados fondos ocultos a `0.006`, `Mesh_1931` ajustada `-4 mm`, filtro `CTX X>29.25` en `m6_00` | `m6_00` | **APROBADA** |
| **9.** Aula Bravo / Golf | Aula Golf (`+0.24`) | `36.png` | Escritorio docente procedural, silla solapada, proyector colisionando con LED | `bk_metal_desk` real + silla despejada BVH, proyector desplazado `+0.65 m` libre de LED, techo `2.92 m` | `m6_10` | **APROBADA** |
| **10.** Licencias INAC | Patio Cafetería / Licencias INAC | `10.png` | Confirmar continuidad de puertas, ventana interior y LED empotrados | Techo `2.76 m` con LED visibles, vidrio claro `Puerta_BK_Vidrio_Claro`, puertas y rodapiés limpios | `m6_16` | **APROBADA** |
| **11.** Cafetín | Cafetín / Cocina y Barra | `14.png` | Lado cocina oscuro y lado este (taburetes/barra, `X>-0.93`) sin luz propia; `Mesh_1045` con `users=2` en `2.68` | Añadido ducto inoxidable sobre campana hasta techo `2.76 m`, `M6_Luz_Cafetin` (`-1.95, 22.5, 2.68`, `175W`) + nueva `M6_Luz_Cafetin_Barra` (`0.0, 22.35, 2.68`, `145W`), `Mesh_1045` copiada a único usuario en `2.76..2.84` | `m6_15` | **APROBADA** |
| **12.** Aula Avión Charly / Hotel | Aula Hotel (`+0.24`) | `41/45.png` | Techo compartido `Mesh_1102` con India, escritorio procedural, LED oculto | `Mesh_1102` dividida (`M6_Techo_India` vs `M6_Techo_Hotel` en `2.92 m`), `bk_metal_desk`, LED empotrados visibles, proyector enrasado | `m6_12` | **APROBADA** |
| **13.** Aula Simulador ICA / India | Aula India (`+0.24`) | `48.png` | **Faltaba muro sur interior `X=8.75..13.40`**, pizarra quedaba desfasada, techo unido a Hotel | Creado `M6_Muro_Sur_Interior_Jef_India` (`Y[0.605, 0.655]`, blanco `+Y` / gris oscuro `-Y`) + rodapié, pizarra `Mesh_3048..3050` desplazada `+0.056 m`, `M6_Techo_India` en `2.845 m` | `m6_11` | **APROBADA** |
| **14.** Aula Delta / Juliett | Aula Juliett Este (`+0.24`) | `51/53.png` | Pupitres `071/072` invadían escritorio docente `008`, proyector cerca de LED | Columnas `Pupitre_061..072` reacomodadas en `X[23.22..27.06]`, escritorio `008`/silla en `27.45 / 28.20`, `bk_metal_desk`, proyector `-0.65 m`, techo `2.92 m` | `m6_14` | **APROBADA** |
| **15.** Baños | Baños D/C y Baños Norte | `56/60/73/83.png` | Mosaico crema inconsistente en `Mesh_683,685,688,691`; altura uniforme M1 | Unificado `Bano_Pared_Azulejo_Franjas` en Baños D/C (`2.58 m`); Baños Norte en `2.78 m` librando ventana norte (`2.70 m`) con LED restaurado | `m6_17`, `m6_18` | **APROBADA** |
| **16.** Cuarto de Servicio | Cuarto de Servicio (`0.00`) | `58/59.png` | Cámara bloqueada por hoja puerta (`LOS=0.05 m`), techo alto, pulverizador de **`1.99 m`**, 3 props flotando en carrito y colisiones en repisa oeste | Cámara reubicada (`LOS=1.90 m`), `M6_Techo_Servicio` en **`2.42 m`**, pulverizador escalado uniformemente a **`0.287 m`** en `(24.715, 16.08, 1.350)`, papel absorbente en `Madeira` `(24.705, 15.84, 1.350)`, toallas centradas en `Bottom Tray` `(24.80, 16.00, 0.4055)` y sprays en `Top Tray` (`0.6775`) | `m6_19` | **APROBADA** |
| **17.** Aula Eco / Lima | Aula Lima (`0.00`) | `64.png` | Muro oeste desnudo sin listones de roble, corredor en L sin techo | Añadidos listones verticales de roble `M6_Lima_Listones_Oeste` hasta `2.755 m`, creados `M6_Techo_Corredor_L_Lima_O/N` (`2.80 m`), `bk_metal_desk`, LED empotrado visible | `m6_21` | **APROBADA** |
| **18.** Área Comedor / Mike & Auditorio | Aula Mike Comp. + Auditorio | `68.png` | Laptop docente tono rosado (`Laptop14_mat.002`), Auditorio sin listones flancos y techo bajo sobre tarima | Desaturado `Laptop14_mat.002` a gris espacial (`Sat=0.08, Val=0.72`), añadidos listones roble flancos escenario, Auditorio elevado a **`3.36 m`** (`2.71 m` sobre tarima `+0.65`), LED restaurados | `m6_22`, `m6_23` | **APROBADA** |
| **19.** Sección Media | Hall Sur y Nave del Tragaluz | `37/54/55/76.png` | Losa azul M1 visible en `3.450`, `Sofito_NO/NE` dejaba rendija norte abierta hacia azul M1, Z-fight `ExtT` vs `NO` | Tragaluz T invertida modular (`hz=3.42` M6 / `4.18` `INT_A`), 10 lamas blancas, cofia continua `M6_HallSur_Tragaluz_Sofito_N` (`12..22.5`), `ExtT` desde `Y=10.00`, cero azul visible | `m6_07` | **APROBADA** |
| **20.** Oficina de Dirección | Secretaría y Jefatura (`+0.24`) | `29.png` | `DirAcad_Cuadro_Mapa_Venezuela_Mesh` mirando `+X` hacia muro este, muro sur abierto en Jefatura, banderas sin anclar, `RecepDir_DeskMat` aplastado, laptop rosada | Mapa Venezuela rotado `180°` (`-X`), mural mapamundi generado `M6_Jefatura_Mapa_Mundi` + 4 listones roble, foto B/N aviación `M6_Secretaria_Cuadro_Aero`, banderas en `0.240`, escala baked en `DeskMat`, laptop gris espacial; sillas en posición real M1 (`0` BVH) | `m6_08`, `m6_09` | **APROBADA** |
| **21.** Aula N / Taller Kilo | Aula November (`+0.06`/`+0.24`) y Taller Kilo | `21/64.png` | Franjas azules discontinuas en November; colisiones BVH y estación de soldadura flotante en Taller Kilo | Franjas azules continuas `Mesh_3631/3632` + `M6_Nov_Franja_Azul_Oeste`; banco Taller Kilo asentado con raycast + cajas separadas (`0` flotantes, `0` colisiones), techo `2.76 m` con LED | `m6_13`, `m6_20` | **APROBADA** |

---

## 5. Optimización PBR y Reducción de Tamaño (`508.32 MB → 420.51 MB`)

- **Conversión selectiva vía `python3`/Pillow (`<= 2048 px`, `0` WebP):** `21` texturas infladas (EXR/TIFF no-HDR, `SteelBrushedNRM16_4K_.tif` `4096² → 2048² PNG`, y mapas normales/datos PNG `>= 2.8 MB` de props pequeños/telas/placas a `1024 px` PNG sin pérdida). Ahorro bruto de **`92.51 MiB`**, preservando intactos `kloofendal_48d_partly_cloudy_puresky_2k.exr` (`19.13 MiB`) y `mapa_aeronautico_venezuela_2k.png` (`3.44 MiB`).
- **Saneamiento de shaders y colorspaces (`V06` `0` errores):**
  - `Metal A scratched.002` (`NO_BSDF`) convertido a `Principled BSDF` limpio (`Metallic=0.88`, `Roughness=0.34`).
  - Separación automática de nodos `TEX_IMAGE` compartidos entre canales de color (`sRGB`) y datos (`Non-Color`), más división dirigida de cadenas `ColorRamp` intermedias en `Black Leather.001` (`Color Ramp.007 → Mix.006`) y `main metal.003` (`ColorRamp.001 → Bump`), duplicando **`21` datablocks** (`_NC`) y pasando de `56` a **`0` errores `bad_colorspace`**.
  - `Laptop14_mat.002` desaturado con `ShaderNodeHueSaturation` (`Sat=0.08, Val=0.72`).
  - `Puerta_BK_Vidrio_Claro` migrado a `Layer Weight (Facing)` acotado (`0.05..0.28`) + rayo de sombra transparente.
  - Desacople de mallas compartidas (`Mesh_1014` `users=78`, `Mesh_1045` `users=2`) en `_set_obj_z_range`, `_cap_obj_z` y clamp global.
- **Resultado final empaquetado:** `932` imágenes empaquetadas, `3× orphans_purge`, `compress=True` (zstd) → **`420,505,089` B (`420.51 MB / 401.02 MiB`)**.

---

## 6. Enchufe en `INT_A`

1. Importar (append) únicamente la colección **`M6_PB_RAO_Corregido`** en origen exacto `(0, 0, 0)` reemplazando a `M1_PB_Ala_Este_Integrada` (no tocar Planta Alta, Piso 2 ni TWR).
2. **NO** importar `M6_Base_Contexto_Fachada_PB` (es solo contexto local de referencia PB en `Z <= 4.50 m`).
3. Si se desea el tragaluz elevado real (`4.18 m` libres en lugar de `3.42 m` compatibilidad M1), seguir la receta booleana de 4 pasos de la **Sección 3.3**.
