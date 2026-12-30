# Ultra-Informe Técnico y Especificación de Ejecución para Worker — Arquitectura Modular, Pre-Check Visual `0 CU`, Biblioteca Curada de Assets, Empaquetado Incremental y QA Preventivo (Flujo v2 `L11+`)

**Proyecto:** Planos IUAC — Núcleo Oriente (Aeropuerto Internacional G/D José Antonio Anzoátegui, SVBC · Barcelona, Anzoátegui, Venezuela)  
**Fecha de auditoría empírica:** `2026-12-29` (estado real medido sobre `L8_OPT`, `L9_ENTORNO_ESE` y `L10_DESUR_PLC`)  
**Ámbito:** Refactorización estructural del flujo de producción 3D local + Google Drive + Google Colab Tesla T4 para eliminar retrabajo en GPU, reducir en **`5×–10×`** el ciclo por iteración, recuperar **`~5.2 GB`** de disco local (`+1.34 GB` en Google Drive) y blindar todas las iteraciones futuras (`L11+`) contra errores de proporción, cajas placeholder y regresiones de memoria.  
**Escena maestra de referencia:** `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend` *(aplicar tras certificar `L10.2`, o sobre `10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend` si se ejecuta antes del cierre de L10)*.

> **Resumen ejecutivo en una frase:**  
> Durante `L8 → L9 → L10.2`, el cuello de botella dejó de ser la RAM de Colab T4 (resuelta en `L8`) y pasó a ser el **ciclo de iteración monolítico**: abrir/guardar maestros de `~966 MB` (`5.5 min` solo de I/O local), triplicar `2,357` texturas idénticas (`99.92%` duplicadas = `2.00 GB` en `tex_base/` + `3.87 GB` en `.blend1`), acumular `127` modelos sin contrato en `24` carpetas ad-hoc y descubrir fallos visuales obvios (escudos deformados `1.875×`, aceras beige expuestas, vehículos caja, chimeneas sobredimensionadas) **después** de quemar tiempo y unidades de cómputo (CU) en renders `2K 128 spp` de Colab. La autopsia cronometrada en vivo del lote `L10` (`2026-12-29`, `16:08 → 19:03` = **`175 min` acumulados y `~225 min` proyectados**) reveló que **`> 85%` del tiempo y de los CU se quema en 12 cuellos de botella evitables** —principalmente: subir `916 MiB` por SCP secuencial (`~48–52 min` con la GPU T4 encendida al `0%` de uso), desperdiciar **`58.7%` del tiempo de Colab (`15.8 min` de `27 min`)** reabriendo el `.blend` 6 veces sin `use_persistent_data` ni `frustum_culling`, recompilar kernels OptiX (`3.7 min`/sesión), y crashear EEVEE en Intel OpenGL sobre el maestro de `920 MiB` obligando a usar Cycles CPU (`15.8 min` en pre-checks). Esta especificación resuelve los **12 cuellos de botella medidos** en **6 fases ordenadas**, reduciendo un lote completo de **`~175–225 min` → `~22–28 min`** (`8×–10×` más rápido, **`-85%` CU**) sin bajar un solo píxel de calidad final (`Blender 4.5.9 LTS + AgX + 128 spp + tex_limit=OFF + OPENIMAGEDENOISE GPU`).

---

## Instrucción Directa de Ejecución para el Worker (Flujo Principal)

Ejecuta este documento **en orden estricto**: **Fase 0** (Guardrails & higiene base) → **Fase 1** (Sandbox modular por recinto + integrador atómico) → **Fase 2** (Compuerta visual local EEVEE `0 CU`) → **Fase 3** (Biblioteca central saneada `escenas/assets/library/` + sanitizador genérico) → **Fase 4** (Pool incremental `tex_base_shared/` + fix de caché Colab + sync delta Drive) → **Fase 5** (Validadores preventivos Gate 0 / Gate 3B + runner declarativo `run_sector_pipeline.py` + tests CI) → **Fase 6** (Piloto de verificación sobre `L10.2`, limpieza segura `--dry-run`/`--apply` y aprobación de **Gates A..E**).

- **Cuándo arrancar:** si el lote `L10.2` (`DESUR-PLC`) está en cierre, **termina y certifica primero `L10.2`** para que `10_MAESTRO_REALISMO_L10_DESUR_PLC.blend` sea la primera release oficial congelada sobre la que se ejecuta esta migración sin interferencias.
- **Cero gasto de Colab innecesario:** todas las fases (`0..6`) se desarrollan, prueban y validan **100% en local (`0 CU`)**, salvo si el usuario solicita explícitamente una corrida smoke en Colab para Gate D (que también cuenta con pruebas unitarias offline completas en `pytest`).
- **No declarar terminada la tarea** hasta aprobar **Gates A, B, C, D y E** (Sección 7) y entregar la **tabla comparativa Antes vs. Después** con métricas reales medidas.

---

## 0. Reglas Inviolables del Proyecto y No-Regresión

1. **Regla de Dos Versiones de Blender (se mantiene intacta):**
   - **Blender `3.6.23 LTS`:** obligatorio para extracción de sandboxes, modelado, saneamiento de assets, integración al maestro, organización de sectores, auditorías geométricas y exportación del paquete desempaquetado (`compress=True`, guardado atómico).
   - **Blender `4.5.9 LTS`:** obligatorio para **todo render de QA final y producción** con `view_transform = "AgX"`, `look = "AgX - Medium High Contrast"`, `gamma = 1.0`, `128 spp`, `tex_limit = "OFF"`, `OPTIX` raytracing (fallback sin pérdida `CUDA` → `CUDA tile_size=256 + frustum_culling`) y `denoiser = "OPENIMAGEDENOISE"` (`RGB_ALBEDO_NORMAL`, `ACCURATE`, GPU).
   - **Aclaración crítica sobre Fase 2 (Pre-Check Local EEVEE `0 CU`):** el pre-check visual local en `BLENDER_EEVEE` / `BLENDER_EEVEE_NEXT` es exclusivamente una **compuerta preventiva de geometría, silueta, proporciones, cobertura de suelo y legibilidad** previa al merge y previa a Colab. **JAMÁS reemplaza ni rebaja Gate 4 en Blender `4.5.9 LTS + Cycles + AgX + 128 spp`**.
2. **Prohibición absoluta de `denoiser = "OPTIX"` (CI-enforced):** ningún `.py` ni `.ipynb` puede asignar `denoiser = "OPTIX"` (`tests/test_iuac_core.py::test_no_active_optix_denoiser_assignments_in_repo`).
3. **Maestros inmutables (ampliación obligatoria en código):** jamás sobrescribir in-place `09_MAESTRO_REALISMO.blend`, `10_MAESTRO_REALISMO_L4.blend`, `10_MAESTRO_REALISMO_L8_OPT.blend`, `10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend`, `10_MAESTRO_REALISMO_L10_DESUR_PLC.blend` (una vez certificado), `11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend`, `escena_maestra_svbc_iuac_completa.blend`, `escena_aeropuerto_svbc.blend` ni `escena_fachada_360.blend`.
4. **Protecciones estructurales y viales:** preservar intactos los **`9` `LOCKED_MATERIALS`**, el switch dual TWR (`M2_Sim_Hardware_Fijo`, `M2_Sim_Estado_REAL`, `M2_Sim_Estado_SIMULADOR`), `07_Respaldo_Interior_Temporal` (`143` objetos activos en `VL_Exterior_*`, excluido en `VL_Interior_*`), `INT_FINAL_Edificio_IUAC_Root`, `SVBC_Pistas_15_33_y_02_20`, fachadas `01_Ext_*..05_Ext_*` + `Fachada_Este_34v_Modificada`, y exactamente **`14/14` vehículos `M3_Vehiculo_Via_*`** (`Gate 6` vial).
5. **Prohibido `GeometryNodeRealizeInstances`** y prohibido `SUBSURF` con `render_levels >= 2`. Toda malla horizontal (`acera`, `brocal`, `patio`, `losa`, `isla`, `rayado`) debe pasar por `scripts/iuac_core/mesh_ops.py::enforce_up_z_normals()`.
6. **Higiene CI:** usar siempre `scripts/iuac_core/paths.py` (`resolve_project_root`, `resolve_drive_root`, `resolve_blender_bin`, `resolve_font`); **cero** rutas personales absolutas, **cero** correos personales, **cero** `C:\Program Files\Blender Foundation\...` hardcodeados fuera de `paths.py`, **cero** `SyntaxWarning` (`python -W error::SyntaxWarning -m py_compile`).
7. **Prohibición de degradación de calidad en Colab T4:** el Protocolo de Fallback en Dos Rutas (`SWAP_NEW_T4` vs `ESCALATE_HIGHER_RAM_GPU` vía `T4_HANDOFF_NEEDED.json`) permanece intacto. Jamás bajar de `128 spp`, `tex_limit = "OFF"`, `AgX` ni caer a `CPU`.
8. **Prohibición absoluta de `.tar` monolíticos, `scp` de `50 MiB` y troceado en chunks de `25 MB` / `50 MB` para Colab (`UPLOAD_BEFORE_GPU`):** queda **prohibido** empacar el paquete completo de `~916–937 MB` en un `.tar` y subirlo por `scp`/`colab upload` mientras la GPU T4 está encendida y cobrando CU (`48–52 min` de GPU ociosa medidos en `task-2460`). Todo flujo headless hacia Colab debe descargar desde Google Drive a velocidad de datacenter (`100–300 MB/s`) mediante **`rclone` / Google Drive API OAuth headless** (o Drive montado en notebook), sincronizando únicamente deltas **CON COLAB APAGADO (`0 CU`)** antes de iniciar la GPU.
9. **Paridad obligatoria Local ↔ Drive (`DRIVE_HASH_LOCK`):** la **única fuente de verdad es el archivo local**. Queda prohibido sincronizar maestros intermedios de `920 MiB` mientras una fase sigue iterando, y queda prohibido encender una GPU Colab si `md5(local) != md5(Drive)` para la release/delta a renderizar (bloqueo automático previo al arranque de sesión).
10. **Eficiencia obligatoria en GPU Colab (cero procesos redundantes ni scripts ad-hoc en `scratch/`):**
    - Toda tanda de cámaras que comparta View Layer, World y Sol (ej. `QA_DESUR_01..05`) debe renderizarse en **UN solo proceso Blender `4.5.9 LTS`** con `use_persistent_data = True` y `frustum_culling.py` activo (prohibido reabrir el `.blend` 5 veces y cargar `5.5 GB` de texturas 5 veces).
    - Prohibido escribir runners/uploaders descartables en `scratch/` (`render_desur_qa_b45.py`, `upload_l10_desur.py`): todo pasa por los módulos versionados y testeados en `scripts/realismo/` y `scripts/iuac_core/`.

---

## 1. Auditoría Forense Empírica de Cuellos de Botella (Datos Medidos el `2026-12-29`)

Todas las cifras de esta sección fueron medidas directamente sobre el workspace activo de `Planos IUAC` y los logs de ejecución de `L8`, `L9` y `L10.2`:

### 1.1 Los 12 Cuellos de Botella Reales Medidos

| # | Cuello de botella medido | Evidencia exacta en el repositorio / disco | Impacto operativo actual |
| :---: | :--- | :--- | :--- |
| **1** | **Ciclo de iteración monolítico sobre maestros de `~950 MB`** | Cada corrección en `L9` (`942.6 MB`) o `L10` (`966.7 MB`) obliga a: abrir maestro completo → reconstruir → guardar `966 MB` (~`4 min`) → reabrir para `organizar_sectores_y_viewlayers_maestro.py` → reabrir para `exportar_paquete_render_t4.py` (~`1.5 min`). | **`~5.5 min` de I/O local puro por intento** antes de ver una sola imagen; **`20–35 min` + CU** por ciclo completo con Colab. |
| **2** | **Ausencia de compuerta visual local (`0 CU`) antes de Colab** | En `L8` (4 rondas de corrección en `C2`), `L9` (chimenea 2× alta, parche alfombra, línea sombra) y `L10.1` (emblemas aplastados `1.875×`, vehículos tipo caja, parches beige/salmón en aceras, marco rojo tipo bloque), los errores macro se detectaron **después** de renderizar `2K 128 spp` en Colab T4. | **~70–85% del retrabajo y consumo de CU** se originó por defectos visibles en 3 segundos en EEVEE local. |
| **3** | **Triplicación de `tex_base/` (`99.9%` idénticos) entre paquetes T4** | `render_pkg_t4/tex_base/`: `2,358` archivos (`663.5 MB`); `render_pkg_t4_l9/tex_base/`: `2,357` archivos (`667.2 MB`, **`2,354` compartidos = `99.87%`**); `render_pkg_t4_l10/tex_base/`: `2,359` archivos (`669.6 MB`, **`2,357` compartidos = `99.92%`**). Suma: **`2,000.4 MB`** solo en `tex_base/` (`2,762.1 MB` totales con los `.blend`), replicado además en Google Drive. | Cada lote `L(N+1)` añade **`+938 MB`** redundantes en OneDrive + **`+938 MB`** en Drive + re-escritura de `2,359` archivos. |
| **4** | **Acumulación silenciosa de `3,865.0 MB` en archivos `.blend1`** | En `escenas/trabajo/00_realismo/` existen `4` archivos `.blend1` (`09_MAESTRO`, `L4`, `L9`, `L10`) que ocupan **`3,865.0 MB` (`3.87 GB`)** sincronizándose con OneDrive; `safe_save_blend()` no fija `save_version = 0`. | **`3.87 GB` desperdiciados** en OneDrive + tráfico innecesario de sincronización en cada guardado. |
| **5** | **Dispersión y falta de contrato en `escenas/assets/models/`** | **`127` archivos (`726.0 MB`)** repartidos en **`24` subcarpetas** ad-hoc (`area_deportiva`, `desur_plc`, `hvac_azotea_l8`, `recepcion_bk`, carpetas UUID sueltas como `laptop-14-inches_b859d115...`, `office-desk-chai_e10dd1ba...`, `waiting-bench-ch_6a8e2480...`) sin catálogo central ni saneamiento garantizado. Causa raíz directa de `bk_ip_phone_white` (`4096²`, `192 MB` VRAM) y `bk_dell_monitor_24` (`SUBSURF=4`). Además `preparar_vehiculos_desur_bk.py:102` hardcodea `BLENDER_EXE` de Windows. | Retrabajo descargando/limpiando modelos en cada sector, fugas de VRAM/`SUBSURF`, y tentación de construir cajas procedurales placeholder. |
| **6** | **Bug latente de colisión de caché en `colab/pool_t4_worker.py:370`** | `ensure_local_blend()` mapea cualquier `render_pkg_t4*` o `10_MAESTRO_T4_UNPACKED.blend` al mismo destino `POOL_CACHE_DIR / "render_pkg_t4" / "10_MAESTRO_T4_UNPACKED.blend"`, validando solo por tamaño en bytes. | Riesgo de mezclar `L8`/`L9`/`L10` en sesiones largas de Pool T4 e imposibilidad de usar sync selectivo por View Layer. |
| **7** | **Orquestación manual por shell y protección incompleta de maestros** | Encadenar `reconstruir → organizar_sectores → exportar_paquete` manualmente en PowerShell ya produjo un fallo real en el paso 2 de `L10.2` (omisión de `--report-json`). Además `mesh_ops.py::DEFAULT_PROTECTED_BLENDS` solo protege 4 archivos antiguos (faltan `L4`, `L8_OPT`, `L9`, `L10`, `11_MAESTRO_STORYBOARD`). | Fallos tontos de CLI al cerrar lotes, falta de trazabilidad unificada post-L8 en `pipeline_maestro.json`, y maestros `L4..L10` sin candado programático. |
| **8** | **Subida `.tar` (`916 MiB`) por SCP secuencial `50 MiB` CON Colab T4 encendida** | `colab.EXE` headless no monta Drive interactivamente → `upload_l10_desur.py` sube `19` chunks de `50 MiB` a `~0.32 MiB/s` (`77–232 s`/chunk). Medido en vivo: `task-1975` (`16.3 min`), `task-2036` (`11.3 min` descartados) y `task-2460` (`17.7 min` solo para `6/19` → **`~50 min` proyectados**). | **`45–77 min` de GPU T4 pagada ociosa al `0%`** transfiriendo `> 670 MB` que ya existen en Drive. |
| **9** | **`58.7%` del tiempo de Colab desperdiciado reabriendo el `.blend` 6 veces sin `use_persistent_data` ni `frustum_culling`** | En `task-1975.log`, `QA_DESUR_01..06` tardaron **`27.0 min` wall** cuando el raytracing real (incl. denoise) fue solo **`11.15 min`** (`QA_DESUR_02..05` perdieron **`70–74%`** del tiempo cada una reabriendo `268 MB`, podando `5,061` objs y cargando `5.49 GB` de texturas en VRAM sin `frustum_culling`). | **`15.8 min` de GPU perdidos por corrida** solo en carga repetitiva innecesaria. |
| **10** | **Recompilación de kernels OptiX (`sm_75`) + descarga de Blender `4.5.9` en cada sesión Colab** | En `task-1975.log`, `QA_DESUR_01` tardó `4:59` frente a `1:16` en `QA_DESUR_02` (**`+3.7 min`** compilando OptiX desde cero) más `~1 min` bajando/extrayendo `blender-4.5.9` desde `blender.org`. | **`~4.5–5.0 min` fijos de CU tirados** al iniciar cada nueva sesión Colab. |
| **11** | **Crash de EEVEE en Intel OpenGL sobre maestro `920 MiB` → fallback lento a Cycles CPU (`15.8 min`)** | `task-2298.log` crasheó a los `132 s` con `EXCEPTION_ACCESS_VIOLATION` (`rc=11`) al sincronizar `13k` objetos (`3.7 GB` RAM). El fallback `local_precheck_l10_2.py` (Cycles CPU 8 spp) tardó **`5.6m + 3.9m + 4.1m = 13.6 min`** porque solo usó `hide_render=True` y cargó `svbc_satelite_48km_4k` y `asphalt_02_disp_4k.exr` (`4.1 GB` RAM!). | **`15.8 min`** en pre-checks locales que deberían tardar **`15–35 s`** sobre un sandbox de `35 MB`. |
| **12** | **Scripts ad-hoc en `scratch/`, regresiones invisibles y desincronización Local ↔ Drive** | `render_desur_qa_b45.py` devolvió `gate4_pass=False` tras `50.4 min` por bugs `tex_off` y `missing_0=54`; `asphalt_02_disp_4k.exr` reapareció activo en `L10` (`task-2356:274`); plantillas `_Tpl_DESUR_*` ocultaron instancias de 5 vehículos (`task-2385..2398`); vía `ESE_Via_RedLocal_A1_Asfalto` (`Z=-0.02`) invadió `DESUR_Patio_NE` (`Z=-0.04`); y Drive quedó desfasado `21 min` detrás del local (`18:17` vs `18:38`). | **2 rebuilds completos extra** (`~14 min`), corrida de `50 min` con falso `FAIL` y riesgo constante de renderizar un `.blend` viejo. |

### 1.2 Tabla Comparativa de Impacto Proyectado (Antes vs. Después)

| Métrica operativa | Medido hoy en `L10` (`16:08→19:03`) | Flujo v2 (`L11+`, post-implementación) | Mejora real |
| :--- | ---: | ---: | :--- |
| **Tiempo total de extremo a extremo por recinto** | **`175 min` (`~225 min` proyectados)** | **`~22 – 28 min`** *(100% verificado + 1 corrida T4)* | **`8× – 10×` más rápido** |
| **Tiempo de Colab T4 por corrida QA (6 tomas `128 spp`)** | **`50.4 min` (`~78 min` con internet lento)** | **`~9 – 12 min`** *(batch persistente + caché OptiX + rclone)* | **`-76%` a `-85%` CU** |
| Subida/transferencia a Colab con GPU encendida | **`16.3 – 50.0 min`** (`916 MiB` SCP 50 MiB) | **`~5 – 10 s`** *(descarga Drive→Colab vía `rclone` a `200 MB/s`; subida local con GPU apagada `0 CU`)* | **`-99%` tiempo GPU ociosa** |
| Overhead de carga en Colab (`QA_DESUR_01..06`) | **`15.8 min` (`58.7%` de `27 min`)** | **`~2.5 min`** *(1 proceso mono-zona `use_persistent_data=True` + `frustum_culling`)* | **`-84%` overhead GPU** |
| Compilación OptiX + setup Blender `4.5.9` por sesión | **`~4.7 min`** | **`~15 – 25 s`** *(caché OptiX `sm_75` + tar en Drive)* | **`-90%` arranque Colab** |
| Pre-check visual local (`4` vistas, `0 CU`) | **`4.1 – 5.6 min`** *(y crash EEVEE `2.2 min`)* | **`15 – 35 s`** *(sobre sandbox `25–65 MB`, cascada EEVEE→Cycles 512px)* | **`10× – 15×` más rápido** |
| Rebuilds locales por iteración | **`3.6 – 7.3 min`** × `5` veces (`21.9 min`) | **`< 25 s`** en sandbox; **`1` solo merge** (`~3 min`) al final | **`-85%` I/O local** |
| Subida residencial desde PC (Modo Internet Lento) | **`916 – 937 MiB`** por cada corrida | **`0 MB`** en local; **`< 25 – 65 MB`** *(delta script/sandbox)* o **`~260 MB`** *(release)* | **`-72%` a `-97%` red** |
| Espacio recuperado inmediatamente tras migración | `0 MB` | **`~5.2 GB` local** (`3.87 GB` `.blend1` + `1.34 GB` `tex_base`) + **`~1.34 GB` Drive** | Limpieza inmediata |

### 1.3 Autopsia Cronometrada Real del Lote `L10` (`2026-12-29`, `16:08 → 19:03`)

#### A) Línea de tiempo consolidada (`175 min` ejecutados, `~225 min` proyectados al cierre de `task-2460`)

| Ventana horaria | Tareas medidas (`logs`) | Duración real | Diagnóstico forense del desperdicio |
| :--- | :--- | ---: | :--- |
| `16:08 → 16:16` | `task-1955` (Build L10.1 + Gates 1–3 + export) | `7.3 min` | Monolítico sobre maestro `942 MB` + volcado de `2,359` archivos `tex_base`. |
| `16:16 → 17:07` | `task-1975` (Colab T4 `L10.1`: `16.3m` SCP + `27.0m` render + `7.1m` setup/descarga) | **`50.4 min`** | **100% descartado visualmente** por falta de pre-check local (mural deformado `1.875×`, vehículos caja, aceras beige) + `15.8m` overhead sin persistencia + bugs `tex_off`/`missing_0`. |
| `17:12 → 17:27` | `task-2030` (Rebuild L10.1b `3.1m`) + `task-2036` (SCP `13/18` abortado `11.3m`) | **`14.4 min`** | Abortado a mitad de subida tras feedback del usuario (`11.3m` de T4 quemados en vano). |
| `17:27 → 18:04` | `task-2046..2246` (Búsqueda + 3 fallos + saneamiento de 5 vehículos BK) | `16.0 min` | Sin biblioteca curada ni sanitizador genérico (`apc_ballena` 4.67M tris falló 2 veces antes de arreglar depsgraph). |
| `18:05 → 18:13` | `task-2255..2299` (Build L10.2 `2.6m` + error CLI `--report-json` + Gate 2 FAIL `7/8` + **crash EEVEE `2.2m`**) | `8.5 min` | Fallo manual de CLI + crash Intel OpenGL (`EXCEPTION_ACCESS_VIOLATION`) en EEVEE sobre maestro `920 MB`. |
| `18:15 → 18:29` | `task-2351..2376` (Rebuild #2 `3.7m` + Gates `1.9m` + 2 pre-checks Cycles CPU `5.6m + 3.9m`) | `15.1 min` | Pre-checks cargaron `4.1 GB` RAM (`svbc_satelite_48km` + `asphalt_02_disp_4k.exr`); revelaron vehículos ocultos por `_Tpl_*` y vía ESE invadiendo patio. |
| `18:30 → 18:45` | `task-2385..2455` (5 diagnósticos + Rebuild #3 `3.6m` + Gates `1.8m` + Pre-check #3 `4.1m` + nuevo `.tar` `916 MiB`) | `15.2 min` | 3ra reconstrucción completa de `920 MB` + Drive quedó desfasado (`18:17` vs `18:38`). |
| `18:45 → 19:03+` | `task-2460` (Colab T4 `L10.2`: lleva `17.7m` solo en `6/19` chunks SCP `50 MiB` → **`~50m` subida + `~27m` render**) | **`17.7 min`** *(proy. `~77m`)* | **Cuello #1 absoluto:** internet residencial a `0.32 MiB/s` manteniendo la GPU T4 encendida `~50 min` al `0%` de uso. |

#### B) Desglose exacto de render GPU en `task-1975.log` (prueba empírica del `58.7%` de overhead)

| Toma (`128 spp`, `OPTIX + OIDN GPU`) | Tiempo real Cycles + Denoise | Tiempo total subproceso | Overhead perdido (carga/poda/Swap 4K/OptiX) | % Perdido |
| :--- | ---: | ---: | ---: | ---: |
| `QA_DESUR_01_Cenital_Satelite` *(1920×1080)* | `4:59` (`299 s`, incl. `~225 s` compile OptiX) | `486.0 s` (`8.1 min`) | `187.0 s` (`3.1 min`) | `38.5%` |
| `QA_DESUR_02_Aerea_NW_AvAeropuerto` *(1920×1080)* | **`1:16` (`76 s`)** | `275.2 s` (`4.6 min`) | **`199.2 s` (`3.3 min`)** | **`72.4%`** |
| `QA_DESUR_03_Aerea_SW_ParqueAutomotor` *(1920×1080)* | **`1:10` (`70 s`)** | `231.3 s` (`3.9 min`) | **`161.3 s` (`2.7 min`)** | **`69.7%`** |
| `QA_DESUR_04_Peatonal_Muro_CZGNB52` *(1920×1080)* | **`1:01` (`61 s`)** | `218.6 s` (`3.6 min`) | **`157.6 s` (`2.6 min`)** | **`72.1%`** |
| `QA_DESUR_05_Porton_Prevencion_y_PatioNE` *(1920×1080)* | **`0:57` (`57 s`)** | `216.1 s` (`3.6 min`) | **`159.1 s` (`2.7 min`)** | **`73.6%`** |
| `QA_DESUR_06_Integracion_C2_v7_2` *(2560×1440)* | **`1:46` (`106 s`)** | `192.0 s` (`3.2 min`) | **`86.0 s` (`1.4 min`)** | **`44.8%`** |
| **TOTAL 6 TOMAS** | **`11.15 min` (`669 s`)** *(solo `~7.4 min` sin compile OptiX)* | **`27.0 min` (`1,619 s`)** | **`15.8 min` (`950 s`)** | **`58.7%`** |

---

## 2. FASE 0 — Guardrails Base, Candados de Maestros e Higiene `.blend1` (Ejecutar Primero)

**Archivos a modificar:**
- `scripts/iuac_core/mesh_ops.py`
- `scripts/realismo/preparar_vehiculos_desur_bk.py`
- `tests/test_iuac_core.py`

**Cambios exactos:**
1. En `scripts/iuac_core/mesh_ops.py`:
   - Ampliar `DEFAULT_PROTECTED_BLENDS` para incluir todos los maestros inmutables certificados:
     ```python
     DEFAULT_PROTECTED_BLENDS: tuple[str, ...] = (
         "09_MAESTRO_REALISMO.blend",
         "10_MAESTRO_REALISMO_L4.blend",
         "10_MAESTRO_REALISMO_L8_OPT.blend",
         "10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend",
         "10_MAESTRO_REALISMO_L10_DESUR_PLC.blend",
         "11_MAESTRO_STORYBOARD_CAMARAS_30FPS.blend",
         "escena_maestra_svbc_iuac_completa.blend",
         "escena_aeropuerto_svbc.blend",
         "escena_fachada_360.blend",
     )
     ```
     *(Nota: en `reconstruir_recinto_desur_plc_czgnb52.py` si alguna vez se re-ejecuta sobre `L10`, usar siempre copia versionada nueva ej. `10_MAESTRO_REALISMO_L10_2_DESUR_PLC.blend` o pasar explícitamente `allow_protected_name=True` solo en migraciones autorizadas; mantener el bloqueo por defecto activo.)*
   - En `safe_save_blend()`, **suprimir la creación de `.blend1` de forma segura con stubs de tests**:
     - Leer `filepaths = getattr(getattr(getattr(bpy_module, "context", None), "preferences", None), "filepaths", None)`.
     - Si `filepaths is not None` y tiene atributo `save_version`: guardar `prev_save_ver = filepaths.save_version`, fijar `filepaths.save_version = 0` dentro de `try ... finally` para restaurarlo al terminar.
     - Tras `tmp_path.replace(dest)`, limpiar cualquier residuo `dest.with_suffix(dest.suffix + "1")` y `tmp_path.with_suffix(tmp_path.suffix + "1")` con `unlink(missing_ok=True)`.
     - **Pitfall crítico verificado en `tests/test_iuac_core.py:175`:** el test `test_safe_save_blend_protects_masters_and_saves_atomically` usa un `fake_bpy = SimpleNamespace(ops=...)` **sin atributo `.context`**. Usar `getattr` defensivo evita romper ese test existente.
2. En `scripts/realismo/preparar_vehiculos_desur_bk.py`:
   - Eliminar el hardcode de Windows `BLENDER_EXE = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")` (línea 102) y sustituirlo por `scripts/iuac_core/paths.py::resolve_blender_bin(version="3.6")`.
3. En `scripts/realismo/organizar_sectores_y_viewlayers_maestro.py`:
   - Verificar que utiliza `safe_save_blend()` (o desactiva `save_version = 0`) y soporta un default seguro para `--report-json` (si se omite, deriva `<output_dir>/<output_stem>_sectores_report.json` en vez de abortar en mitad de un pipeline, manteniendo compatibilidad con `--report-json` explícito).

---

## 3. FASE 1 — Arquitectura de Sandbox Modular por Recinto (`Asset/Sector-First`)

### 3.1 Flujo Estándar de Vida de Cualquier Recinto Futuro (`L11+`)

```mermaid
flowchart LR
    S0["Gate 0: Spec + Referencias\n(validar_spec_recinto.py)"] --> S1["1. Extraer Sandbox Ligero\n25-65 MB (crear_sandbox_recinto.py)"]
    S1 --> S2["2. Iterar Script de Recinto\n(<30 s en local)"]
    S2 --> S3["3. Gate 3B + Gate 3.5 EEVEE\n(<60 s local, 0 CU)"]
    S3 -->|"Hallazgos visuales o\nGate 3B FAIL"| S2
    S3 -->|"Aprobado visualmente\n+ sello sha256"| S4["4. Merge Atómico al Maestro\n(integrar_modulo_en_maestro.py)"]
    S4 --> S5["5. Sectores + Export Incremental\n(tex_base_shared/) + Gates 1-3"]
    S5 --> S6["6. Gate 4 Colab T4 (1 corrida)\nB4.5.9 + AgX + 128 spp + Gate 5"]
```

### 3.2 Script 1A: `scripts/realismo/crear_sandbox_recinto.py`

Extrae un `.blend` autónomo ligero (`25–65 MB`) recortado alrededor del recinto objetivo desde el maestro vigente (en Blender `3.6.23 LTS`), preservando 100% del contexto visual/vial necesario para desarrollar y previsualizar con exactitud milimétrica.

**CLI exacta:**
```bash
python scripts/realismo/crear_sandbox_recinto.py \
  --master escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend \
  --spec "04_Trabajo en equipo/spec_<recinto>.json" \
  --bbox-pad-m 65.0 \
  --shared-tex-dir escenas/trabajo/00_realismo/render_pkg_t4/tex_base_shared \
  --out-blend "escenas/trabajo/01_sandboxes/sandbox_<recinto>.blend" \
  --report-json "escenas/trabajo/01_sandboxes/sandbox_<recinto>_manifest.json"
```

**Algoritmo exacto (ejecutado en worker Blender `3.6.23 LTS --factory-startup`):**
1. **Cálculo del AABB objetivo:** lee `poligono_enu_m` (o `bbox_enu_m`) desde `--spec` y expande `[xmin - pad, xmax + pad, ymin - pad, ymax + pad]` (default `pad = 65.0 m`).
2. **Conjunto mínimo a conservar en el sandbox (`keep_objs`):**
   - **Iluminación y atmósfera reales:** `Sol_SVBC_Barcelona`, `scene.world` (mismo HDRI/sol del maestro), más cualquier cámara listada en `spec["camaras_qa"]` y opcionalmente `C2_v7_2` (para comprobar integración en vista aérea).
   - **Contexto colindante de solo lectura (`iuac_sandbox_ctx = True`):**
     - `M4_Terreno_Ortofoto_IUAC_z18` y `M4_Terreno_Ortofoto_IUAC_z19` (necesarios para verificar cobertura y que no queden parches beige expuestos).
     - Todas las mallas de vialidad/rampas (`M3_Av_*`, `B1_*`, `Vialidad_*`, `Asfalto_*`, `M3_Vehiculo_Via_*`) cuyo bounding box XY intersecte el AABB expandido.
     - Edificios, muros, árboles y props vecinos dentro del AABB expandido (para silueta, sombras proyectadas y no colisión BVH).
     - Los objetos legacy listados en `spec["legacy_cleanup"]` (para que el script de reconstrucción pruebe su propia lógica de limpieza/reubicación igual que en el maestro).
   - **Plantillas `_Tpl_*` solicitadas:** expande recursivamente (vía `_expand_reach` de `exportar_paquete_render_t4.py`) únicamente las colecciones/plantillas declaradas en `spec["plantillas_requeridas"]` (colocadas ocultas bajo `SEC_09_Plantillas_Tecnicas_Ocultas`), evitando cargar las `~12,000` mallas ajenas de PB/PA/TWR/APP/50km.
   - **Materiales PBR compartidos disponibles:** marca con `use_fake_user = True` los materiales PBR base solicitados en `spec["materiales_pbr_reutilizados"]` (más un set base estándar de ~20 materiales arquitectónicos del maestro: `white_stucco_02`, `painted_plaster_wall`, `corrugated_iron`, `bitumen`, `concrete_wall_008`, `Ext_Acera_Concreto_Losas`, `BAER_Concreto_Lavado_Calido`, `Mat_Suelo_Terroso_PolyHaven_SVBC`, `painted_concrete`, `scuffed_cement`, etc.) para que el script del recinto clone/reutilice exactamente los mismos shaders PBR con `+0.00 MB` VRAM extra al fusionar.
3. **Purga agresiva y enlace ligero de texturas:**
   - Elimina todos los objetos fuera de `keep_objs`, corre `bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)` ×3.
   - Si se proporciona `--shared-tex-dir` (y existe `tex_base_shared/`), remapea las imágenes vivas del sandbox por `sha256[:16]` a rutas relativas hacia `tex_base_shared/` (`//../../00_realismo/render_pkg_t4/tex_base_shared/<sha16>_...`) para que el sandbox pese **`~15–45 MB`** y abra en **`< 4 segundos`**! (Con flag `--pack-minimal` opcional si se quiere portable).
4. **Guardado y manifiesto:** guarda vía `safe_save_blend()` (`compress=True`, `save_version=0`) y emite `sandbox_<recinto>_manifest.json` con `master_md5`, `bbox_xy`, `kept_objects_count`, `pbr_materials_available`, `sandbox_mb`, `elapsed_s`.

### 3.3 Script 1B: `scripts/realismo/integrar_modulo_en_maestro.py`

Fusiona de forma atómica y libre de duplicados la colección validada del sandbox en una nueva copia versionada del maestro.

**CLI exacta:**
```bash
python scripts/realismo/integrar_modulo_en_maestro.py \
  --master escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend \
  --sandbox-blend "escenas/trabajo/01_sandboxes/sandbox_<recinto>_built.blend" \
  --spec "04_Trabajo en equipo/spec_<recinto>.json" \
  --precheck-json "renders/trabajo/00_realismo_qa/<recinto>_precheck_local/precheck_local_report.json" \
  --output "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L11_<RECINTO>.blend" \
  --report-json "04_Trabajo en equipo/00_Integracion_Final/merge_<recinto>.json"
```

**Algoritmo exacto y salvaguardas no negociables:**
1. **Validación de compuerta previa (anti-bypass):** lee `--precheck-json` y verifica:
   - `verdict == "PASS"` (Gate 3B + Gate 3.5 local aprobados),
   - `blend_sha256 == sha256(sandbox_blend)` (impide integrar un `.blend` modificado después del pre-check sin re-validarlo; solo sobrescribible con `--allow-unverified` explícito que queda registrado en el reporte).
2. **Snapshots de integridad pre-merge en el maestro:**
   - MD5 geométrico de fachadas (`01_Ext_*..05_Ext_*` + `Fachada_Este_34v_Modificada`),
   - Firmas de los `9` `LOCKED_MATERIALS`,
   - `matrix_world` de `INT_FINAL_Edificio_IUAC_Root` y `SVBC_Pistas_15_33_y_02_20`,
   - Conteo y matrices de `14/14` `M3_Vehiculo_Via_*`,
   - Estado de `M2_Sim_Estado_REAL` / `SIMULADOR` y `07_Respaldo_Interior_Temporal` (`143` objs).
3. **Limpieza legacy controlada:** remueve u oculta los objetos de `spec["legacy_cleanup"]["remove"]` / `hide` y reubica `spec["legacy_cleanup"]["relocate"]`, abortando si cualquiera pertenece a la lista de objetos protegidos (`B1_*`, `M3_Vehiculo_Via_*`, `M3_Av_*`, `M4_Terreno_Ortofoto_*`, `SVBC_Pistas_*`, `INT_FINAL_*`, fachadas).
4. **Reemplazo idempotente de la colección destino (`collection_name` + `tpl_collection_name`):**
   - Si `Realismo_<RECINTO>` o `_Tpl_<RECINTO>_Inst` ya existían en el maestro, elimina sus objetos previos para que el merge sea **100% idempotente**.
   - Hace `bpy.data.libraries.load(str(sandbox_blend), link=False)` importando únicamente las colecciones declaradas en el `spec` (NUNCA importa los objetos `iuac_sandbox_ctx=True`).
   - Enlaza `Realismo_<RECINTO>` bajo `spec["sector_destino"]` (ej. `SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves`) y `_Tpl_<RECINTO>_Inst` bajo `SEC_09_Plantillas_Tecnicas_Ocultas`.
5. **Deduplicación quirúrgica post-append (`user_remap` — CRÍTICO para `+0.00 MB` VRAM extra):**
   - Todo material importado con sufijo `.001/.002` cuyo nombre base ya exista en el maestro (en especial cualquiera de los `LOCKED_MATERIALS` o los PBR compartidos) se remapea vía `mat_dup.user_remap(mat_orig)` si comparten firma de nodos/imágenes o si el nombre base está en `LOCKED_MATERIALS`, y se elimina el duplicado.
   - Toda imagen importada cuyo `(sha256_bytes, colorspace)` o `(filepath_norm, colorspace)` coincida con una imagen ya existente en el maestro se remapea vía `img_dup.user_remap(img_orig)` y se elimina el duplicado.
   - Toda textura nueva genuina (ej. murales del recinto) se verifica `packed` o en ruta relativa limpia y se registra en el delta de VRAM del reporte.
6. **Aserciones post-merge obligatorias** (abortar sin guardar si falla cualquiera):
   - `facade_intact == True`, `locked_mats_intact == True`, `max_protected_matrix_delta < 1e-6`, `m3_vehiculos_count == 14`, `respaldo_count == 143`, `0` `SUBSURF >= 2` en objetos importados, `0` objetos nuevos con prefijo `M3_Vehiculo_Via_*`.
7. **Guardado atómico:** `safe_save_blend(bpy, output, compress=True)` (sin `.blend1`) + escritura de `merge_<recinto>.json`.

---

## 4. FASE 2 — Compuerta Visual Local Obligatoria (`Gate 3.5 — Local EEVEE + Asset Sheet, 0 CU`)

**Objetivo:** Ningún recinto nuevo vuelve a consumir Google Colab T4 antes de superar una inspección visual local completa en `< 60 s` y `0 CU`.

### Script a crear: `scripts/realismo/precheck_visual_local_eevee.py`

**CLI exacta:**
```bash
python scripts/realismo/precheck_visual_local_eevee.py \
  --blend "escenas/trabajo/01_sandboxes/sandbox_<recinto>_built.blend" \
  --spec "04_Trabajo en equipo/spec_<recinto>.json" \
  --out-dir "renders/trabajo/00_realismo_qa/<recinto>_precheck_local/" \
  --res 1280x720 \
  --eevee-samples 32 \
  --diagnostic-overlay \
  --strict
```

**Los 4 entregables automáticos que genera (en `< 60 s` locales, `0 CU`):**
1. **`contact_sheet_textures_2d.png` (Inspección 2D de texturas nuevas del recinto):**
   - Toma todas las texturas listadas en `spec["texturas_2d_nuevas"]` (murales, carteles, escudos, señalética).
   - Las compone en una lámina con **relación de aspecto real 1:1** (jamás estirada), estampando arriba de cada pieza: `filename | WxH px | ratio_img=X.XX | ratio_3d=Y.YY | delta=Z.Z% | PASS/FAIL`.
   - Falla inmediatamente si algún archivo falta, mide `< 256 px` en el eje menor o excede `±8%` de distorsión respecto al quad 3D del `spec`.
2. **`contact_sheet_assets_3d.png` (Inspección 3D aislada de plantillas nuevas):**
   - Si el recinto incorpora plantillas en `_Tpl_<RECINTO>_Inst` o `escenas/assets/library/`, las alinea temporalmente en una escena de estudio limpia (cámara orto/perspectiva `3/4`, grilla de `1 m`, fondo neutro) y renderiza en EEVEE local un contact sheet etiquetado con `nombre | L×W×H m | tris | tex_count | VRAM MB` (generalizando el patrón exitoso de `desur_vehicles_preview.png`).
3. **`precheck_contact_sheet_eevee.png` + `ab_cenital_vs_ortho_local.png` (Vistas multi-ángulo en contexto real con cascada anti-crash Intel OpenGL):**
   - **Regla anti-crash (lección empírica de `task-2298.log`):** el pre-check local **SIEMPRE** corre sobre el **sandbox ligero (`25–65 MB`, `< 300` objetos)** —nunca sobre el maestro de `920 MiB`, donde EEVEE crasheó con `EXCEPTION_ACCESS_VIOLATION` (`rc=11`) en GPU integrada Intel— y **poda en memoria** cualquier `Geometry Nodes`/satélite lejano para no cargar texturas `4K` de `50 km` en RAM.
   - **Cascada automática de motor local (en UN solo proceso Blender con `use_persistent_data = True`):**
     1. **Intento 1 (`BLENDER_EEVEE` / `BLENDER_EEVEE_NEXT`):** `1280×720`, `taa_render_samples=32`, `use_gtao=True`, `shadow_cascade_size='2048'` (~`3–5 s`/cámara sobre sandbox ligero).
     2. **Fallback automático sin intervención (`CYCLES_CPU_FAST`)** si EEVEE devuelve crash OpenGL (`rc in (11, -11, 3221225477)`): `CYCLES` `CPU`, `8 spp`, `max_bounces=2`, `diffuse_bounces=1`, `glossy_bounces=1`, `texture_limit_render='512'`, `1024×576`, `use_persistent_data=True`, cielo `Background` ligero sin HDRI 4K (~`6–9 s`/cámara sobre el sandbox = **`25–35 s` totales** frente a los **`5.6 min`** sobre el maestro en `task-2356`!).
   - **Comparativa cenital 1:1 (`ab_cenital_vs_ortho_local.png`):** empareja automáticamente la vista cenital EEVEE con el recorte calibrado ENU de `auditoria_mapa_satelital/assets/ortho_z19.webp` para detectar al instante desfases angulares, edificios mal posicionados o patios incompletos.
   - **Mapa falso-color de cobertura (`precheck_ground_coverage_diag.png`, cuando `--diagnostic-overlay` está activo):** sobrescribe temporalmente en memoria los materiales de suelo para pintar:
     - **Verde:** pavimentos/aceras/islas del recinto nuevo (`Realismo_<RECINTO>`),
     - **Azul:** calzada pública y rampas (`M3_Av_*`, `B1_*`),
     - **Rojo brillante:** `M4_Terreno_Ortofoto_*` expuesto a cielo abierto dentro de la zona de influencia,
     - **Naranja brillante:** `M3_Av_Hombrillo_*` expuesto.
     Cualquier parche beige/salmón mal cubierto salta en rojo/naranja en 1 segundo!
4. **`precheck_local_report.json` (Sello criptográfico para habilitar el merge y Colab):**
   - Ejecuta `verify_rendered_png()` sobre todas las vistas EEVEE generadas (cero frames negros/magenta).
   - Incorpora el resultado embebido de `auditar_calidad_recinto.py` (Gate 3B).
   - Escribe `blend_sha256`, `elapsed_s`, `verdict: "PASS" | "BLOCKED"`, `blocking_reasons: [...]` y `artifacts: [...]`.

> [!IMPORTANT]
> **Regla operativa obligatoria (Human-in-the-Loop `0 CU`):** Antes de promover un sandbox al maestro o abrir Colab T4, el worker **SIEMPRE** debe leer con `read_file` (`MediaResolution="high"`) las 3 láminas (`contact_sheet_textures_2d.png`, `contact_sheet_assets_3d.png`, `precheck_contact_sheet_eevee.png` + `ab_cenital_vs_ortho_local.png`). Si existen dudas creativas o cambios arquitectónicos mayores, mostrar primero el pre-check local al usuario y pedir confirmación antes de gastar un solo segundo de GPU Colab.

---

## 5. FASE 3 — Biblioteca Central Curada de Assets 3D (`escenas/assets/library/`) y Política "Cero Cajas Placeholder"

### 5.1 Taxonomía Única y Contrato `Asset Ready v1`

Sustituir progresivamente el crecimiento desordenado de `escenas/assets/models/` (`127` archivos / `726.0 MB` en `24` carpetas sin contrato) por una biblioteca normalizada en **`escenas/assets/library/`** gobernada por el SSOT **`04_Trabajo en equipo/catalogo_assets_3d.json`**:

```text
escenas/assets/library/
├── vehicles/               # pickups, SUVs, 4x4 tácticos, APC/ballena, camiones tropa/carga, ARFF
├── hvac_industrial/        # chillers industriales, condensadoras split, extractores, chimeneas, tanques Rotoplas
├── vegetation_tropical/    # DatePalm, Bismarckia, árboles sombra, mango, arbustos Poly Haven reales, grama 3D
├── site_furniture_fences/  # cercas metálicas aprobadas, portones, barreras, postes alumbrado, hidrantes, bancas
├── architecture_props/     # puertas, ventanas/rejas, astas/banderas, señalética vial, luminarias exteriores
├── interior_office_edu/    # pupitres, sillas oficina, escritorios, monitores/IP phones YA SANEADOS
├── interior_technical/     # consolas ATC/APP, equipos Taller Kilo, mobiliario comedor
└── _previews/              # contact sheets y thumbnails 640x480 por asset_id
```

**Contrato técnico inviolable de todo `.blend` aceptado en `escenas/assets/library/` (`Asset Ready v1`):**

| Criterio | Regla obligatoria | Justificación (incidente previo evitado) |
| :--- | :--- | :--- |
| **Versión y guardado** | Blender `3.6.23 LTS`, `compress=True`, `save_version=0`, `0` cámaras/luces/planos de estudio. | Evita contaminación de escenas y `.blend1`. |
| **Colección raíz única** | Exactamente 1 colección `Tpl_<categoria>_<slug>` que agrupa todas las mallas del asset. | Permite instancing limpio vía `Empty.instance_collection` o `SEC_09`. |
| **Ejes y apoyo métrico** | Frente **`-Y`**, arriba **`+Z`**, centro XY en `(0, 0)`, punto más bajo en **`Z = 0.000 ± 0.002 m`**, escala aplicada `(1, 1, 1)` en metros reales. | Compatibilidad 1:1 con Gate 6 vial y colocación sin flotación ni hundimiento. |
| **Higiene de modificadores** | **Eliminar** `SUBSURF`, `BEVEL`, `WEIGHTED_NORMAL`, `SHRINKWRAP` y tornillería micro (`diag < 0.03 m`) **antes** de evaluar `MIRROR`/`SOLIDIFY` en una única evaluación de depsgraph (`evaluated_depsgraph_get()`). **`0` `SUBSURF >= 2`**. | Evita el cuelgue `O(N²)` de depsgraph (`apc_ballena`), mallas destrozadas por decimación y el bug `SUBSURF=4` de `bk_dell_monitor_24`. |
| **Presupuesto de triángulos** | `prop_small <= 8k`; `furniture <= 15k`; `hvac/fence <= 25k`; `vehicle_bg <= 25k`; `vehicle_hero <= 95k` (o `<= 150k` blindado complejo); `tree <= 45k`. | Mantiene BVH rápido y bajo pico de Host RAM en Colab T4. |
| **Presupuesto de texturas** | `0` EXR 32-bit, `0` PNG 16-bit, `0` WebP. Tope por diagonal del asset: `< 1.5 m → <= 512 px`; `1.5..5 m → <= 1024 px`; `> 5 m → <= 2048 px`. Escalares (`Rough`/`Metal`/`AO`/`Alpha`) en **1-canal Grayscale `L`**. Preferir PBR procedural (`0` imágenes = `+0.00 MB` VRAM) en flotas/equipos metálicos. | Erradica regresiones como `bk_ip_phone_white` (`4096²` = `192 MB` en un teléfono de `22 cm`). |
| **Preview + metadatos SSOT** | Thumbnail `<asset_id>_preview.png` (`640×480` EEVEE 3/4 con grilla `1 m`) + entrada en `04_Trabajo en equipo/catalogo_assets_3d.json` con `verified_visual: true`. | Permite auditar visualmente antes de importar en cualquier recinto. |

### 5.2 Esquema de `04_Trabajo en equipo/catalogo_assets_3d.json`

```json
{
  "schema_version": "1.0",
  "ultima_actualizacion": "2026-12-29",
  "library_root": "escenas/assets/library",
  "assets": {
    "veh_pickup_hilux_gnb": {
      "category": "vehicles",
      "collection_name": "Tpl_vehicles_pickup_hilux_gnb",
      "blend_rel": "escenas/assets/library/vehicles/tpl_pickup_hilux_gnb.blend",
      "preview_rel": "escenas/assets/library/_previews/veh_pickup_hilux_gnb_preview.png",
      "source": "BlenderKit Free — Ford Raptor 2020",
      "license": "Royalty Free (BlenderKit Free Plan)",
      "dims_m": [2.23, 5.35, 1.86],
      "front_axis": "-Y",
      "z_min_m": 0.0,
      "tris": 70000,
      "subsurf_max_level": 0,
      "image_count": 0,
      "tex_max_px": 0,
      "est_vram_mb": 0.0,
      "blend_mb": 5.82,
      "sha256": "<sha256>",
      "verified_visual": true,
      "tags": ["vehiculo", "pickup", "tactico", "gnb", "desur"]
    }
  }
}
```

### 5.3 Scripts a Crear en Fase 3

1. **`scripts/realismo/sanear_asset_libreria.py`** (sanitizador universal reutilizable):
   - Generaliza la lógica probada en `scripts/realismo/preparar_vehiculos_desur_bk.py` para cualquier archivo `.blend`, `.glb`, `.fbx` o descarga BlenderKit Free / Poly Haven.
   - Usa **`scripts/iuac_core/paths.py::resolve_blender_bin(version="3.6")`** (cero rutas hardcodeadas).
   - CLI exacta:
     ```bash
     python scripts/realismo/sanear_asset_libreria.py \
       --input <raw.blend|raw.glb> \
       --asset-id <slug> \
       --category <vehicles|hvac_industrial|vegetation_tropical|site_furniture_fences|architecture_props|interior_office_edu|interior_technical> \
       --target-length-m 5.35 \
       --max-tris 75000 \
       --strip-images \
       --source "BlenderKit Free — <nombre>" \
       --render-preview \
       --register-catalog
     ```
   - Ejecuta la secuencia probada sin cuelgues: eliminar cámaras/luces/estudios → filtrar a `set(bpy.context.view_layer.objects)` → eliminar `SUBSURF`/`BEVEL`/`WEIGHTED_NORMAL`/`SHRINKWRAP` y micro-tornillería → evaluación única de depsgraph → bbox real desde vértices transformados (no caché `o.bound_box`) → centrar XY, apoyar `Z=0.000`, orientar frente `-Y`, normalizar escala → decimación con piso seguro → optimización externa de imágenes (Pillow: WebP/EXR/16-bit → 8-bit `RGB`/`L` `<= cap`, o `--strip-images` + materiales PBR limpios con preservación de neumáticos `"tire"/"wheel"/"rueda"/"undercarriage"` y vidrios) → guardado atómico `safe_save_blend()` → render EEVEE `<asset_id>_preview.png` → actualización atómica de `04_Trabajo en equipo/catalogo_assets_3d.json`.
2. **`scripts/realismo/inventariar_migracion_assets.py`** (auditoría no destructiva de `escenas/assets/models/`):
   - Escanea los `127` archivos existentes en `escenas/assets/models/`, detecta violaciones del contrato (`SUBSURF >= 2`, texturas `>= 2048` en props pequeños, WebP/EXR/PNG16, nombres UUID sueltos) y genera `04_Trabajo en equipo/00_Integracion_Final/inventario_migracion_assets.json`.
   - Migra **inicialmente** (por copia saneada, sin borrar `escenas/assets/models/` para no romper scripts históricos) el núcleo de alta reutilización:
     - Los **5 vehículos tácticos** de `escenas/assets/models/desur_plc/desur_tpl_*.blend`,
     - Los **equipos HVAC industriales** de `escenas/assets/models/hvac_azotea_l8/` y `planta_alta/outdoor_ac_unit.blend`,
     - Los **árboles/palmeras/arbustos** aprobados (`area_deportiva/shade_tree_a_png.glb`, `palm_tree_*.blend`, y las cercas/portones aprobados en `L8`),
     - Los **props de oficina/recepción** ya saneados (`bk_dell_monitor_24`, `bk_ip_phone_white` a `<= 512 px` y `SUBSURF = 0`).

### 5.4 Política Operativa "Cero Cajas Placeholder"

En todo `spec_<recinto>.json` e informe de worker futuro (`L11+`):
- **PROHIBIDO** construir con cubos, prismas o esferas procedurales: **vehículos**, **unidades HVAC / chillers / aires**, **vegetación (árboles, palmeras, arbustos)** o **mobiliario visible en cámara**.
- Todo elemento de esas categorías debe referenciar un `asset_id` válido de `04_Trabajo en equipo/catalogo_assets_3d.json` (o una plantilla `_Tpl_*` existente aprobada en el maestro). Si no existe un modelo adecuado, el worker debe ejecutar `sanear_asset_libreria.py` **antes** de construir el recinto.

---

## 6. FASE 4 — Almacenamiento Incremental `tex_base_shared/`, Fix de Caché Colab y Sync Delta Drive

### 6.1 Nueva Estructura de Paquetes T4 (Adiós Triplicación de `2.00 GB`)

```text
escenas/trabajo/00_realismo/render_pkg_t4/
├── tex_base_shared/                          # ÚNICO pool inmutable por contenido (<sha16>_<stem>.<ext>)
│   └── index_tex_base_shared.json            # Índice sha16 -> {filename, bytes, dims, first_release, releases[]}
├── releases/
│   ├── 10_MAESTRO_L8_OPT_UNPACKED.blend      # ~240 MB (enlaces relativos //../tex_base_shared/<sha16>_...)
│   ├── 10_MAESTRO_L8_OPT_manifest.json
│   ├── 10_MAESTRO_L9_ESE_UNPACKED.blend      # ~245 MB (+0 MB duplicados)
│   ├── 10_MAESTRO_L9_ESE_manifest.json
│   ├── 10_MAESTRO_L10_DESUR_UNPACKED.blend   # ~259 MB (+2.4 MB reales por los 2 murales DESUR!)
│   ├── 10_MAESTRO_L10_DESUR_manifest.json
│   └── CURRENT.json                          # Puntero SSOT: {release_id, blend_rel, blend_sha256, manifest_rel}
└── manifest_render_pkg.json                  # Alias/copia del manifest activo para retrocompatibilidad
```

> **Claridad de versionado de maestros (sin confusión de nombres):** el nombre del maestro **NO cambia mientras iteras** dentro de una fase (solo se edita el sandbox aislado). El sufijo de hito (`L8` → `L9` → `L10` → `L11`) avanza **únicamente** al congelar un nuevo sector aprobado para conservar el anterior como respaldo inmutable, y `releases/CURRENT.json` siempre señala automáticamente el maestro único vigente para que ni el usuario ni los scripts tengan que memorizar versiones.

### 6.2 Cambios Exactos en `scripts/realismo/exportar_paquete_render_t4.py`

1. Añadir flags CLI:
   - `--shared-tex-dir` (default cuando `--release-id` está presente: `escenas/trabajo/00_realismo/render_pkg_t4/tex_base_shared`),
   - `--release-id` (ej. `10_MAESTRO_L10_DESUR` → guarda `releases/10_MAESTRO_L10_DESUR_UNPACKED.blend` + `releases/10_MAESTRO_L10_DESUR_manifest.json` y actualiza `releases/CURRENT.json`),
   - `--legacy-layout` (mantiene el comportamiento anterior `tex_base/` + `10_MAESTRO_T4_UNPACKED.blend` para compatibilidad si un script antiguo lo solicita),
   - `--gc-unused` + `--apply` (por defecto `dry-run`; borra en `tex_base_shared/` únicamente hashes no referenciados por ningún `releases/*_manifest.json`).
2. **Deduplicación incremental sin re-escrituras (append-only por `sha256[:16]`):**
   - Al desempaquetar cada imagen, calcula `sha16 = hashlib.sha256(raw).hexdigest()[:16]`.
   - Busca primero si `sha16` ya existe en `index_tex_base_shared.json` (o `shared_tex_dir.glob(f"{sha16}_*")` con tamaño exacto `len(raw)`):
     - **Si ya existe:** **NO reescribe el archivo** (cero I/O de disco, cero re-subida en OneDrive/Google Drive!), incrementa `reused_textures_count`, y reutiliza su `rel_name` exacto.
     - **Si es nueva:** escribe atómicamente (`tmp -> os.replace`) en `shared_tex_dir / rel_name`, incrementa `new_textures_added` y suma `new_textures_bytes`.
   - Calcula el prefijo relativo POSIX real desde `out_blend.parent` hasta `shared_tex_dir` usando `os.path.relpath(shared_tex_dir, out_blend.parent).replace("\\", "/")` (p. ej. `//../tex_base_shared/<rel_name>`).
   - **JAMÁS borra archivos ajenos en `shared_tex_dir`** durante el export (elimina el bucle destructor de líneas 275–277 cuando `--shared-tex-dir` está activo).
3. **Verificación obligatoria en Blender `3.6.23 LTS`:** reabre el `.blend` exportado en modo solo lectura (`--verify-worker`) y exige `packed == 0` y `missing == 0`.
4. **Higiene `.blend1`:** desactivar `save_version = 0` antes de `save_as_mainfile`.
5. **Reporte en `manifest`:** registrar `release_id`, `shared_tex_dir_rel`, `blend_sha256`, `reused_textures_count`, `new_textures_added`, `new_textures_mb`, `total_unique_textures`, `view_layer_files` (con rutas relativas a `shared_tex_dir`).

### 6.3 Fix del Bug de Caché y Sync Selectivo en `colab/pool_t4_worker.py`, `colab/pool_t4_manager.py` y `scripts/realismo/render_piloto_l4.py`

1. **En `colab/pool_t4_worker.py::ensure_local_blend()` (actualmente líneas 364–392):**
   - Soportar ambos layouts (`render_pkg_t4/releases/<id>_UNPACKED.blend` + `tex_base_shared/` y legacy `render_pkg_t4*/tex_base/`).
   - **Eliminar la colisión de nombres:** preservar la estructura relativa dentro de `POOL_CACHE_DIR`:
     - Pool compartido único en SSD: `POOL_CACHE_DIR / "render_pkg_t4" / "tex_base_shared"` (sincronizado incrementalmente una sola vez entre trabajos de distintas releases!).
     - Archivo `.blend` en SSD con su nombre versionado real: `POOL_CACHE_DIR / "render_pkg_t4" / "releases" / src.name` (para layout nuevo) o `POOL_CACHE_DIR / src.parent.name / src.name` (para layout legacy).
   - **Validación de caché por tamaño + `sha256` del manifest (no solo tamaño):** leer `blend_sha256` del `*_manifest.json` hermano (si existe) y guardar un sidecar `.sha256` en SSD local para garantizar que una release reconstruida con el mismo tamaño nunca use un caché viejo.
   - **Sincronización selectiva por View Layer (`--selective-vl-sync`, activable por job):** si `manifest["view_layer_files"][view_layer]` existe, `_sync_dir_incremental` copia desde Google Drive al SSD local **únicamente** los `~250–870` archivos de ese View Layer (`~150–320 MB`) en vez de los `2,359` totales (`670 MB`), reduciendo a menos de la mitad el arranque en Colab!
2. **En `colab/pool_t4_manager.py::_is_unpacked_l8_blend()` (línea 104):**
   - Reconocer `"render_pkg_t4"`, `"_unpacked.blend"`, `"tex_base_shared"` y `"l8_opt"` / `"l9_"` / `"l10_"` / `"l11_"` para asegurar defaults `128 spp` y `tex_limit="OFF"` en todas las releases nuevas.
   - Permitir `--blend-rel auto` que resuelve el `.blend` activo desde `escenas/trabajo/00_realismo/render_pkg_t4/releases/CURRENT.json`.
3. **En `scripts/realismo/render_piloto_l4.py`:**
   - Soportar lectura transparente de `releases/*_UNPACKED.blend` junto a `../tex_base_shared/` cuando se copia a `/content/` (copiando incrementalmente `tex_base_shared/` o el subconjunto del View Layer activo sin crear `.tar` temporales).

### 6.4 Script Nuevo: `scripts/realismo/sincronizar_drive_incremental.py`

Reemplaza los comandos manuales de copia/empaquetado hacia Google Drive (`G:\Mi unidad\Planos IUAC`, resuelto dinámicamente con `scripts/iuac_core/paths.py::resolve_drive_root()`):

```bash
python scripts/realismo/sincronizar_drive_incremental.py \
  --targets render_pkg_shared,textures_4k_hero,library,qa_reports \
  --release-id 10_MAESTRO_L10_DESUR \
  --verify-hash
```
- Compara `(rel_path, size_bytes)` (y `sha256` en archivos `.blend`/`.json`) entre repo local y `DRIVE_ROOT`.
- Copia atómicamente (`*.part -> os.replace`) **únicamente los deltas nuevos o modificados** (ej. al pasar de `L9` a `L10`, sube `1` `.blend` de `259 MB` + `2` PNGs de `2.4 MB` en vez de `938 MB`!).
- Incluye subcomando seguro de higiene de disco `--cleanup-legacy` (en **`--dry-run` por defecto**; requiere `--apply` explícito):
  1. Detecta y lista todos los `*.blend1` en `escenas/trabajo/00_realismo/` (`3,865.0 MB` recuperables).
  2. Tras confirmar que `L8`, `L9` y `L10` ya existen verificados (`missing == 0`) dentro de `render_pkg_t4/releases/` apuntando a `tex_base_shared/`, permite purgar los directorios duplicados antiguos `render_pkg_t4_l9/` y `render_pkg_t4_l10/` (`~1.34 GB` duplicados locales + `~1.34 GB` en Google Drive).

### 6.5 Puente Headless Google Drive (`rclone` / Drive API), Regla `UPLOAD_BEFORE_GPU`, `DRIVE_HASH_LOCK` y Modo Internet Lento

**Causa raíz real del fallo en `task-2460` (`48–52 min` subiendo `916 MiB` por SCP con la T4 encendida):** `colab.EXE` opera en modo **headless CLI** donde `google.colab.drive.mount()` interactivo no funciona sin navegador; al no existir un puente headless a Google Drive, el flujo cayó en `upload_l10_desur.py` (`scp` secuencial en `19` trozos de `50 MiB` a `0.32 MiB/s`).

**Solución definitiva — Nuevo módulo `scripts/realismo/colab_drive_bridge.py`:**
1. **Prohibición estricta:** ningún script nuevo ni flujo de render en Colab puede generar `.tar` monolíticos del paquete completo ni dividir `.blend`/`tex_base` en chunks de `25 MB` o `50 MB` (`*_segs_*`, `/content/chunks`), ni subir archivos por `scp` mientras una GPU Colab está facturando CU.
2. **Regla `UPLOAD_BEFORE_GPU` (`0` segundos de GPU ociosa):** toda sincronización desde la PC del usuario hacia Google Drive (`G:\Mi unidad\Planos IUAC\` o `rclone copy`) ocurre **100% ANTES de crear la sesión Colab T4**. Solo se llama a `colab create` cuando la subida está confirmada en la nube.
3. **Regla `DRIVE_HASH_LOCK` (paridad bit a bit obligatoria):**
   - La **única fuente de verdad es el archivo local**. Nunca sincronizar borradores de `920 MiB` en mitad de iteraciones.
   - Antes de encender la T4, `colab_drive_bridge.py --verify-drive-hash` compara el `md5` local de `releases/<id>_UNPACKED.blend` (o del delta en `--low-bandwidth-colab`) contra el `md5Checksum` real en los servidores de Google Drive (vía `rclone md5sum` / Drive API — **NO** basta con ver el archivo en `G:\` si Drive Desktop aún no terminó de subirlo a la nube!). Si difieren o falta, **bloquea el encendido de la GPU** y muestra exactamente qué falta sincronizar.
4. **Descarga Headless Drive → Colab a velocidad de datacenter (`100–300 MB/s` = `5–10 s`):**
   - Se configura una única vez `rclone` (remoto `gdrive_iuac:` guardado localmente fuera de git, p. ej. `~/.config/rclone/rclone.conf`, NUNCA commiteado al repositorio).
   - Al arrancar la sesión Colab headless, `colab_drive_bridge.py` inyecta de forma efímera la configuración `rclone` en `/tmp/rclone.conf` (borrada automáticamente en `finally`), y ejecuta `rclone copy --transfers 16 --checkers 16 --files-from vl_files.txt gdrive_iuac:"Planos IUAC/..." /content/pool_cache/` trayendo **solo los archivos del View Layer activo** + `releases/<id>_UNPACKED.blend` + `textures_4k_hero/` en **`~5–12 segundos`** desde los servidores de Google (**`0` bytes desde el internet residencial del usuario**!). *(En notebooks interactivos con navegador, usa directamente `/content/drive/MyDrive/Planos IUAC/` con el mismo `--selective-vl-sync`.)*
5. **Modo Internet Lento / Inestable (`--low-bandwidth-colab`):**
   - Cuando la conexión residencial sea demasiado lenta incluso para subir el `.blend` desempaquetado de `~259 MB` a Drive:
     1. Toda iteración y aprobación visual ocurre **100% en local** (`0 MB` de subida, `0 CU`).
     2. Para Gate 4 en Colab, se sube únicamente el **paquete delta mínimo** (`< 25–65 MB` totales):
        - **Opción 1 (Script + Texturas/Assets nuevos, `< 25 MB`):** pushear `reconstruir_<recinto>.py` + `spec_<recinto>.json` a GitHub (`< 200 KB`) y subir a Drive solo las texturas nuevas (`~2–5 MB`) y assets nuevos (`~5–20 MB`); en el SSD de Colab se aplica el script o `integrar_modulo_en_maestro.py` (`~20–40 s`) sobre el maestro que **ya reside en Google Drive**.
        - **Opción 2 (Sandbox aprobado, `25–65 MB`):** subir a Drive solo `sandbox_<recinto>_built.blend` (`25–65 MB`) y ejecutar `integrar_modulo_en_maestro.py` en el SSD de Colab sobre `releases/CURRENT.json` antes de lanzar Blender `4.5.9 LTS`.
     3. La subida residencial cae de **`916 MiB` → `< 25–65 MB`** (`-93%` a `-97%`), con **`0` splits**, **`0` `.tar`** y **`0` segundos de T4 esperando la red**.

### 6.6 Aceleración de Render en Colab T4 (`-65%` Tiempo de GPU Sin Perder Calidad)

Derivada directamente del desglose medido en `task-1975.log` (`27.0 min` wall donde `15.8 min` fueron overhead puro y `3.7 min` compilación OptiX):

1. **Modo Batch Mono-Zona Persistente (`--batch-same-zone` en `scripts/realismo/render_piloto_l4.py`):**
   - Añadir soporte `--spec <spec.json> --spec-shots QA_01,QA_02,... --batch-same-zone` directamente dentro de `render_piloto_l4.py` (eliminando para siempre scripts descartables en `scratch/` como `render_desur_qa_b45.py` y `run_gate4_desur_l10_t4.py`, que introdujeron los bugs `tex_off` y `missing_0=54`).
   - Todas las cámaras que compartan el mismo View Layer, World y Sol (ej. `QA_DESUR_01..05`) se renderizan en **UN SOLO proceso de Blender `4.5.9 LTS`** con:
     - `scene.render.use_persistent_data = True` (conserva BVH + `5.49 GB` de texturas cargadas en GPU entre tomas de la misma zona),
     - `prune_excluded_in_memory()` ejecutado **1 sola vez**,
     - **`apply_safe_frustum_culling()` obligatorio** usando la unión de frustums de las cámaras del lote (en `task-1975`, `QA_DESUR_01..05` no llamaron a `frustum_culling` y cargaron `50 km` completos para tomas cercanas!),
     - `apply_hero_4k_swap()` + `apply_b45_lookdev_hook()` ejecutados **1 sola vez**,
     - Guardián de memoria entre tomas: tras cada toma verifica `VmHWM`; solo si supera `8,800 MB` hace `gc.collect()` + `malloc_trim(0)` o divide el resto en un subproceso limpio automáticamente (cero OOM).
   - **Ahorro medido real:** `QA_DESUR_01..05` bajan de **`23.8 min` → `~7–9 min`** manteniendo intactos `128 spp`, `tex_limit = "OFF"`, `4K` y `AgX`!
2. **Caché Persistente de Kernels OptiX (`sm_75`) y Binario Blender `4.5.9` en Drive (`_colab_cache/`):**
   - Almacenar una sola vez en Google Drive (`_colab_cache/blender-4.5.9-linux-x64.tar.xz` y `_colab_cache/optix_cache_t4_b459.tar.zst` capturado de `/root/.cache/cycles/kernels` y `/root/.nv/ComputeCache` tras la primera compilación limpia en T4).
   - Al iniciar cualquier sesión Colab, `colab_drive_bridge.py` restaura ambos desde Drive en `< 8 s` (ahorrando **`~3.7 min`** de compilación OptiX en la primera toma + **`~1.0 min`** de descarga desde `blender.org` = **`~4.5 min` ahorrados en CADA corrida Colab**!).
3. **Verificador unificado de Gate 4 en `iuac_core/render_profile.py`:**
   - Unificar la validación de `missing_active_count == 0` (solo imágenes realmente usadas por materiales activos tras poda, nunca falsos positivos de 54 imágenes de interiores podados) y normalizar la clave `tex_limit == "OFF"` para eliminar falsos `gate4_pass=False`.

---

## 7. FASE 5 — Validadores Preventivos Automáticos (`Gate 0` + `Gate 3B`) y Runner Declarativo por Sector

### 7.1 Gate 0 — Validador Pre-Build de Especificación y Referencias: `scripts/realismo/validar_spec_recinto.py`

Se ejecuta **ANTES de escribir o correr geometría** para cualquier recinto nuevo (`L11+`). Garantiza que las referencias reales, proporciones de texturas 2D, cotas `Z` y catálogo de assets 3D estén cerrados desde el diseño.

**CLI exacta:**
```bash
python scripts/realismo/validar_spec_recinto.py \
  --spec "04_Trabajo en equipo/spec_<recinto>.json" \
  --out-json "04_Trabajo en equipo/00_Integracion_Final/gate0_spec_<recinto>.json"
```

**Validaciones obligatorias de Gate 0 (exit code `1` si falla cualquiera):**
1. **Contrato de gobernanza:** `recinto_id`, `collection_name`, `sector_destino` (debe existir como clave `SEC_0*` en `04_Trabajo en equipo/sectores_escena.json`), `poligono_enu_m` (mínimo 3 vértices, polígono simple de área positiva).
2. **Paquete de referencias verificadas (`referencias_verificadas`):**
   - Al menos 1 referencia satelital verificada (`ortho_z19` / bbox ENU).
   - Al menos 1 referencia fotográfica local existente en disco (ej. `Banco de Fotos/...`) o fuente documental trazada.
   - Si declara escudos/emblemas/logos oficiales (`emblemas_oficiales`), todos los archivos PNG/SVG deben existir en disco y no ser placeholders vacíos (`> 5 KB`).
3. **Verificación matemática de aspecto 1:1 en texturas 2D (`texturas_2d_nuevas`):**
   - Para cada textura legible con `(width_px, height_px, target_quad_w_m, target_quad_h_m)`:
     $$\text{distorsión} = \max\left(\frac{r_{\text{img}}}{r_{3D}}, \frac{r_{3D}}{r_{\text{img}}}\right) \le 1.08$$
     donde $r_{\text{img}} = \text{width\_px}/\text{height\_px}$ y $r_{3D} = \text{target\_quad\_w\_m}/\text{target\_quad\_h\_m}$.
   - Si el archivo PNG ya existe, valida además sus dimensiones reales en cabecera Pillow contra `(width_px, height_px)`.
4. **Verificación analítica de cotas `Z` anti-Z-fighting (`z_layers`):**
   - Para todo par de capas con posible solape XY (`solapables: true`), exige $|Z_{\text{top},A} - Z_{\text{top},B}| \ge 0.010\text{ m}$ (margen sobre los `8 mm` exigidos por Gate 3 vial).
5. **Verificación de activos 3D contra catálogo (`assets_3d`):**
   - Todo `asset_id` declarado debe existir en `04_Trabajo en equipo/catalogo_assets_3d.json` con `verified_visual == true` (o ser un `_Tpl_*` listado en `plantillas_existentes_maestro`). Prohibido especificar `"tipo": "box_placeholder"`.
6. **Protección de vecinos (`legacy_cleanup`):**
   - Ningún nombre en `legacy_cleanup.remove` / `hide` puede coincidir con patrones protegidos (`^M3_Vehiculo_Via_`, `^B1_.*Rampa`, `^M3_Av_`, `^M4_Terreno_Ortofoto_`, `^SVBC_Pistas_`, `^INT_FINAL_`, `^0[1-5]_Ext_`, `^Fachada_Este_34v`).

### 7.2 Gate 3B — Auditor Preventivo Geométrico/Visual de Recinto: `scripts/realismo/auditar_calidad_recinto.py`

Corre en Blender `3.6.23 LTS` (`--factory-startup`, solo lectura, `< 15 s`) sobre el **sandbox** (antes del merge) y nuevamente sobre el **maestro** (post-merge).

**CLI exacta:**
```bash
blender -b --factory-startup "escenas/trabajo/01_sandboxes/sandbox_<recinto>_built.blend" \
  --python-exit-code 1 \
  --python scripts/realismo/auditar_calidad_recinto.py -- \
  --spec "04_Trabajo en equipo/spec_<recinto>.json" \
  --out-json "renders/trabajo/00_realismo_qa/<recinto>_precheck_local/gate3b_calidad_recinto.json" \
  --strict
```

**Los 6 guardias automáticos de Gate 3B:**

1. **`UV_ASPECT_RATIO_GUARD` (adiós murales/emblemas deformados):**
   - Recorre cada objeto `MESH` de `collection_name` que use texturas legibles (`_is_readable()` importado/compartido con `auditar_memoria_t4.py`, o cualquier textura listada en `spec["texturas_2d_nuevas"]`).
   - Por cada cara o isla UV plana del material legible, mide el tamaño real en metros `(w_m, h_m)` sobre ejes tangentes U/V en `matrix_world`, el span UV `(du, dv)`, y las dimensiones `(img_w, img_h)` de la imagen.
   - Calcula la relación efectiva de densidad de píxeles $\text{px\_per\_m}_u = (du \cdot \text{img\_w}) / w_m$ y $\text{px\_per\_m}_v = (dv \cdot \text{img\_h}) / h_m$, y el factor de anamorfosis:
     $$\text{stretch} = \max\left(\frac{\text{px\_per\_m}_u}{\text{px\_per\_m}_v}, \frac{\text{px\_per\_m}_v}{\text{px\_per\_m}_u}\right)$$
   - **Umbral duro:** `stretch <= 1.08` (`8%` máximo). *(Sobre el error histórico de `mural_muro_nw` en `L10.1`, habría reportado `stretch = 1.875 → FAIL` en `0.2 s`!)*
2. **`ANTI_PLACEHOLDER_GUARD` (adiós vehículos/aires/árboles falsos):**
   - Escanea todos los objetos visibles de `collection_name` cuyo nombre contenga tokens de categorías hero (`veh`, `camion`, `truck`, `auto`, `car`, `patrulla`, `apc`, `hvac`, `chiller`, `ac_unit`, `aire`, `arbol`, `tree`, `palma`, `palm`, `arbusto`, `shrub`, `bush`, `chimenea`).
   - Verifica que: (a) provienen de una instancia (`Empty.instance_collection` apuntando a `_Tpl_*`/`Tpl_*`) o malla detallada con **`>= 40` polígonos**; y (b) **NO** son prismas/cajas primitivas (`tris <= 12` y `mesh_volume / bbox_volume > 0.88`, o esfera/icosphere primitiva sin ramaje en árboles/arbustos).
   - Reporta la lista exacta de infractores y falla bajo `--strict`.
3. **`GROUND_GAP_AND_INTRUSION_GUARD` (adiós parches beige/salmón e invasiones de vías vecinas):**
   - Construye una grilla XY (`paso = 0.50 m`) sobre la unión del polígono del recinto (`poligono_enu_m`) y la franja frontal hasta la calzada pública más cercana (`spec["franja_acera_cobertura_enu"]`, si se declara).
   - Lanza raycasts verticales `scene.ray_cast(depsgraph, (x, y, 5.0), (0, 0, -1), distance=10.0)` y clasifica el objeto impactado.
   - **Check A (huecos expuestos):** `exposed_ortho_or_hombrillo_pct <= 2.0%` (primer impacto en `M4_Terreno_Ortofoto_*` o `M3_Av_Hombrillo_*` fuera de zonas permitidas).
   - **Check B (intrusiones externas por encima del patio — lección de `task-2412`):** dentro del polígono cerrado interior del recinto, falla si cualquier malla externa (`ESE_Via_*`, `M3_Av_*`, etc.) aparece por encima de la cota del patio del recinto (`Z_hit > Z_patio`, como ocurrió cuando `ESE_Via_RedLocal_A1_Asfalto` a `Z=-0.02` cubrió `DESUR_Patio_NE` a `Z=-0.04`).
4. **`VIAL_CLEARANCE_AND_NORMALS_GUARD` (mini-Gate 2/3/5 en el sandbox en `< 3 s`):**
   - Verifica `0.0 m²` de caras con normal `-Z` en cualquier malla horizontal (`acera`, `brocal`, `patio`, `losa`, `isla`, `rayado`, `rampa`) del recinto.
   - Verifica `0` intersecciones BVH no deseadas con calzadas públicas (`M3_Av_*`), rampas protegidas (`B1_*`) y edificios vecinos fuera del recinto.
   - Verifica `|dZ| >= 0.010 m` entre capas solapables del recinto y la ortofoto/patios vecinos.
5. **`VRAM_AND_SUBSURF_DELTA_GUARD` (mini-Gate 3 en el sandbox + caza de regresiones EXR):**
   - Verifica `0` `SUBSURF >= 2`, `0` EXR 32-bit (incluyendo verificación explícita de que **`asphalt_02_disp_4k.exr`**, detectado aún activo en `task-2356:274`, sea saneado/purgado del maestro), `0` PNG 16-bit, `0` WebP, `0` props `< 1.5 m` con texturas `>= 2048 px`, `0` objetos nuevos con prefijo `M3_Vehiculo_Via_*`, y que `delta_tris` y `delta_vram_mb` estén dentro del presupuesto declarado en `spec["presupuesto"]`.
6. **`INSTANCE_VISIBILITY_GUARD` (lección empírica de `task-2385..2398`):**
   - Evalúa `bpy.context.evaluated_depsgraph_get().object_instances` sobre el View Layer de render y verifica que **todo `Empty` con `instance_collection` dentro del recinto genera `>= 1` instancia renderizable** (caza al instante el error en que una colección `_Tpl_*` padre con `hide_render=True` vuelve invisibles a todos los vehículos/árboles instanciados en Cycles!).

### 7.3 Runner Declarativo Unificado por Sector: `scripts/realismo/run_sector_pipeline.py`

Elimina por completo las cadenas frágiles de comandos PowerShell escritos a mano (como el error de `--report-json` ocurrido en `task-2255`).

**CLI exacta (3 fases limpias):**

```bash
# 1) Arrancar un recinto nuevo (Gate 0 + extracción de sandbox 25-65 MB)
python scripts/realismo/run_sector_pipeline.py \
  --phase init-sandbox \
  --spec "04_Trabajo en equipo/spec_<recinto>.json" \
  --master escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend

# 2) Bucle rápido de iteración en local (<60-90 s, 0 CU): build recinto + Gate 3B + Gate 3.5 EEVEE
python scripts/realismo/run_sector_pipeline.py \
  --phase iterate-local \
  --spec "04_Trabajo en equipo/spec_<recinto>.json" \
  --build-script scripts/realismo/reconstruir_<recinto>.py

# 3) Promoción única al maestro (solo cuando Gate 3B + 3.5 están PASS y aprobados visualmente):
#    merge -> sectores -> export incremental tex_base_shared -> Gate 2 (8/8) -> Gate 3 -> sync Drive
python scripts/realismo/run_sector_pipeline.py \
  --phase promote-to-master \
  --spec "04_Trabajo en equipo/spec_<recinto>.json" \
  --master escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend \
  --release-id 10_MAESTRO_L11_<RECINTO> \
  --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L11_<RECINTO>.blend \
  --sync-drive
```

- Soporta `--dry-run` (imprime todos los comandos resueltos sin ejecutar) y escribe trazabilidad JSON en `04_Trabajo en equipo/00_Integracion_Final/trace_sector_<recinto>.json` (duración por etapa, códigos de retorno, MD5 entrada/salida, veredicto global).
- Registra las nuevas etapas en `04_Trabajo en equipo/pipeline_maestro.json` bajo un bloque dedicado `"flujo_modular_sectores"` (sin romper las 6 etapas base que verifica `tests/test_iuac_core.py::test_pipeline_dry_run_succeeds`).

### 7.4 Nuevos Tests de Gobernanza en `tests/test_iuac_core.py`

Añadir al menos **7 tests unitarios/gobernanza nuevos** (ejecutables en Python puro sin requerir Blender ni Colab):
1. `test_default_protected_blends_covers_all_immutable_masters`: verifica que `09_MAESTRO`, `L4`, `L8_OPT`, `L9_ENTORNO_ESE`, `L10_DESUR_PLC` y `11_MAESTRO_STORYBOARD` estén en `mesh_ops.DEFAULT_PROTECTED_BLENDS`.
2. `test_safe_save_blend_disables_blend1_and_handles_stub_bpy`: valida que `safe_save_blend()` funciona con `fake_bpy` sin `.context`, pone `save_version = 0` cuando existe `preferences.filepaths` y limpia `.blend1` residuales.
3. `test_no_hardcoded_blender_exe_outside_paths_module`: inspecciona archivos `.py` rastreados en `scripts/` y `colab/` y falla si aparece `Program Files\Blender Foundation` fuera de `scripts/iuac_core/paths.py` (evita repetir el hardcode de `preparar_vehiculos_desur_bk.py:102`).
4. `test_spec_validator_gate0_aspect_ratio_and_protected_guards`: prueba `validar_spec_recinto.py` rechazando un mural `2048×512` sobre quad `20.7×2.76 m` (`1.875× > 1.08×`), rechazando borrado de `M3_Vehiculo_Via_01_SUV_Plata` y aceptando un spec válido `3840×512`.
5. `test_uv_stretch_and_anti_placeholder_pure_math`: prueba las funciones puras de `auditar_calidad_recinto.py` sobre casos sintéticos (cubo 12 tris marcado como `DESUR_Veh_Camion` → `FAIL`; malla 500 tris o instancia `_Tpl_*` → `PASS`; quad con stretch `1.01` → `PASS`; `1.50` → `FAIL`).
6. `test_shared_tex_base_incremental_and_pool_worker_no_cache_collision`: prueba con `tmp_path` que `pool_t4_worker.py::ensure_local_blend()` mantiene separados `releases/10_MAESTRO_L9_UNPACKED.blend` y `releases/10_MAESTRO_L10_UNPACKED.blend` compartiendo un único `tex_base_shared/` y respetando la copia selectiva por View Layer.
7. `test_asset_library_catalog_schema_and_contracts`: valida `04_Trabajo en equipo/catalogo_assets_3d.json` (campos obligatorios, `subsurf_max_level <= 1`, `front_axis == "-Y"`, `abs(z_min_m) <= 0.005`, `verified_visual == True`).

---

## 8. FASE 6 — Plan de Migración Sin Disrupción y 5 Gates de Aceptación (`Gates A..E`)

### 8.1 Secuencia Segura de Despliegue (Sobre `L10.2` Certificado)

1. **Pre-condición:** `L10.2` (`10_MAESTRO_REALISMO_L10_DESUR_PLC.blend`) cerrado y certificado.
2. **Implementar Fases 0–5** (todos los scripts nuevos, cambios en `mesh_ops.py`, `exportar_paquete_render_t4.py`, `pool_t4_worker.py`, `pool_t4_manager.py`, `render_piloto_l4.py`, `preparar_vehiculos_desur_bk.py`, `catalogo_assets_3d.json` y los 7 tests nuevos).
3. **Migración inicial de `tex_base_shared/` (sin borrar nada todavía):**
   - Ejecutar `exportar_paquete_render_t4.py --shared-tex-dir escenas/trabajo/00_realismo/render_pkg_t4/tex_base_shared --release-id 10_MAESTRO_L10_DESUR --input escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend`.
   - Opcionalmente exportar `L9` contra el mismo `tex_base_shared/` y medir `reused_textures_count` vs `new_textures_added` (debe confirmar `~2,357` reutilizadas y `0–2` nuevas!).
4. **Prueba piloto real (smoke test en local, `0 CU`) usando `DESUR-PLC` como banco de pruebas:**
   - Correr `validar_spec_recinto.py` (Gate 0) sobre `spec_desur_plc_czgnb52.json` (o versión extendida de prueba).
   - Correr `crear_sandbox_recinto.py` desde `10_MAESTRO_REALISMO_L10_DESUR_PLC.blend` → verificar sandbox `< 80 MB` y apertura `< 5 s`.
   - Correr `auditar_calidad_recinto.py` (Gate 3B) y `precheck_visual_local_eevee.py` (Gate 3.5) sobre el sandbox → verificar ejecución `< 90 s`, `0` distorsión UV, `0` placeholders, `< 2%` huecos de suelo y `verify_rendered_png == True`.
   - Migrar los 5 vehículos de `escenas/assets/models/desur_plc/` + HVAC + vegetación base a `escenas/assets/library/` vía `sanear_asset_libreria.py` y registrar en `04_Trabajo en equipo/catalogo_assets_3d.json`.
5. **Reclamación segura de espacio (`~5.2 GB` local + `~1.34 GB` Drive):**
   - Correr `python scripts/realismo/sincronizar_drive_incremental.py --cleanup-legacy` (modo `--dry-run`) y revisar el listado exacto.
   - Una vez confirmado que `render_pkg_t4/releases/10_MAESTRO_L10_DESUR_UNPACKED.blend` pasó `verify-worker` (`missing == 0`) y `auditar_memoria_t4.py --enforce-gate3 --expect-unpacked`, aplicar `--cleanup-legacy --apply` para eliminar los `4` `.blend1` (`3,865.0 MB`) y los `tex_base/` redundantes de `render_pkg_t4_l9/` y `render_pkg_t4_l10/` (`~1.34 GB`).

### 8.2 Los 5 Gates Duros de Aceptación (Todos Obligatorios)

| Gate | Comandos exactos de verificación | Criterio de aprobación obligatorio |
| :---: | :--- | :--- |
| **Gate A** *(CI y Tests)* | `pytest -v`<br>`python -W error::SyntaxWarning -m py_compile scripts/iuac_core/*.py scripts/realismo/crear_sandbox_recinto.py scripts/realismo/integrar_modulo_en_maestro.py scripts/realismo/precheck_visual_local_eevee.py scripts/realismo/sanear_asset_libreria.py scripts/realismo/inventariar_migracion_assets.py scripts/realismo/exportar_paquete_render_t4.py scripts/realismo/sincronizar_drive_incremental.py scripts/realismo/validar_spec_recinto.py scripts/realismo/auditar_calidad_recinto.py scripts/realismo/run_sector_pipeline.py colab/pool_t4_worker.py colab/pool_t4_manager.py`<br>`python scripts/build_master_pipeline.py --dry-run`<br>`python scripts/realismo/run_sector_pipeline.py --phase promote-to-master --spec "04_Trabajo en equipo/spec_desur_plc_czgnb52.json" --master escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_DESUR_PLC.blend --release-id TEST_DRY --output escenas/trabajo/00_realismo/tmp_dry.blend --dry-run` | **`0` errores, `0` `SyntaxWarning`, `100%` tests PASS** (incluyendo los 7+ nuevos tests de gobernanza y `test_no_active_optix_denoiser_assignments_in_repo`). |
| **Gate B** *(Sandbox + Pre-Check Local Anti-Crash `0 CU`)* | Ejecutar `crear_sandbox_recinto.py`, `auditar_calidad_recinto.py --strict` y `precheck_visual_local_eevee.py --strict` sobre el recinto piloto (`DESUR-PLC`). | Sandbox **`< 80 MB`**, tiempo total `Gate 3B + Gate 3.5` **`< 60 s`** (`0 CU`, con fallback limpio `EEVEE → CYCLES_CPU_FAST` si Intel OpenGL falla), los **6 guardias** (`UV_ASPECT_RATIO`, `ANTI_PLACEHOLDER`, `GROUND_GAP_AND_INTRUSION`, `VIAL_CLEARANCE`, `VRAM_SUBSURF`, `INSTANCE_VISIBILITY`) en `PASS`, `verify_rendered_png == ok`. |
| **Gate C** *(Export Incremental + Gate 2 & Gate 3 + Cero EXR32)* | Exportar `L10` contra `tex_base_shared/`, re-exportar inmediatamente una 2da vez midiendo delta, y correr `validar_gate_vialidad_svbc.py` + `auditar_memoria_t4.py --enforce-gate3 --expect-unpacked` sobre `releases/10_MAESTRO_L10_DESUR_UNPACKED.blend`. | `missing_files == 0`, `packed == 0`, `blend_mb < 280 MB`, en 2da corrida **`new_textures_added == 0`**, **`0` EXR 32-bit (sin `asphalt_02_disp_4k.exr`)**, **Vialidad `8/8 PASS`**, **Gate 3 `100% PASS`**, **`0` archivos `.blend1` nuevos**. |
| **Gate D** *(Puente Headless Drive, Batch Mono-Zona & Caché OptiX)* | Ejecutar tests unitarios de `colab_drive_bridge.py` (`UPLOAD_BEFORE_GPU` + `DRIVE_HASH_LOCK`), `--batch-same-zone` en `render_piloto_l4.py`, caché/sync selectivo de `pool_t4_worker.py` y `sincronizar_drive_incremental.py --verify-hash`. | `0` colisiones de caché entre releases, **`0` `.tar` monolíticos ni `scp` `25/50 MB`**, `DRIVE_HASH_LOCK` bloquea desincronización Local≠Drive, modo `--batch-same-zone` (`use_persistent_data=True` + `frustum_culling`) y restauración `_colab_cache/` (OptiX + B4.5.9) validados, defaults `128 spp` + `tex_limit=OFF` + `AgX` + `OPENIMAGEDENOISE` intactos. |
| **Gate E** *(SSOT + Reporte Final)* | Actualizar `04_Trabajo en equipo/pipeline_maestro.json`, `estado_modulos.json`, `README_EQUIPO.md`, `catalogo_assets_3d.json`, y emitir reporte comparativo en `04_Trabajo en equipo/00_Integracion_Final/reporte_optimizacion_flujo_v2.json`. | Todos los JSONs válidos (`test_all_team_jsons_are_valid`), espacio recuperado documentado en MB reales y tabla **Antes vs. Después** completa. |

---

## 9. Entregables Exactos del Worker

1. **Entregables en GitHub (código + SSOT + tests):**
   - Modificados:
     - `scripts/iuac_core/mesh_ops.py` (`DEFAULT_PROTECTED_BLENDS` ampliado + supresión `.blend1`)
     - `scripts/realismo/exportar_paquete_render_t4.py` (`--shared-tex-dir`, `--release-id`, `--gc-unused`, `CURRENT.json`)
     - `scripts/realismo/organizar_sectores_y_viewlayers_maestro.py` (default seguro de `--report-json` + `safe_save_blend`)
     - `scripts/realismo/preparar_vehiculos_desur_bk.py` (reemplazar `BLENDER_EXE` hardcodeado por `resolve_blender_bin`)
     - `scripts/realismo/render_piloto_l4.py` (lectura de `releases/*_UNPACKED.blend` + `tex_base_shared/`, modo `--spec-shots --batch-same-zone` con `use_persistent_data=True` + `frustum_culling`, eliminando scripts ad-hoc en `scratch/`)
     - `colab/pool_t4_worker.py` y `colab/pool_t4_manager.py` (fix caché por release + sync selectivo por View Layer + `CURRENT.json`)
     - `tests/test_iuac_core.py` (+7 tests de gobernanza y guardias matemáticos)
     - `04_Trabajo en equipo/pipeline_maestro.json`, `estado_modulos.json`, `README_EQUIPO.md`
   - Nuevos:
     - `scripts/realismo/crear_sandbox_recinto.py`
     - `scripts/realismo/integrar_modulo_en_maestro.py`
     - `scripts/realismo/precheck_visual_local_eevee.py`
     - `scripts/realismo/sanear_asset_libreria.py`
     - `scripts/realismo/inventariar_migracion_assets.py`
     - `scripts/realismo/sincronizar_drive_incremental.py`
     - `scripts/realismo/colab_drive_bridge.py` (puente headless `rclone`/Drive API `100–300 MB/s`, `UPLOAD_BEFORE_GPU`, `DRIVE_HASH_LOCK` y restauración `_colab_cache/` OptiX + B4.5.9)
     - `scripts/realismo/validar_spec_recinto.py`
     - `scripts/realismo/auditar_calidad_recinto.py`
     - `scripts/realismo/run_sector_pipeline.py`
     - `04_Trabajo en equipo/catalogo_assets_3d.json`
2. **Entregables en Disco / Google Drive (NUNCA commitear binarios a GitHub):**
   - `escenas/trabajo/00_realismo/render_pkg_t4/tex_base_shared/` + `releases/10_MAESTRO_L10_DESUR_UNPACKED.blend` + `releases/CURRENT.json`
   - `escenas/assets/library/` (con los assets núcleo migrados y sus `_previews/*.png`)
   - `04_Trabajo en equipo/00_Integracion_Final/reporte_optimizacion_flujo_v2.json` e `inventario_migracion_assets.json`
   - Evidencia visual del piloto local (`0 CU`) en `renders/trabajo/00_realismo_qa/piloto_flujo_v2_precheck_local/`.

---

## 10. Plantilla Operativa Estándar para Cualquier Recinto Futuro (`L11+`)

Copiar este checklist al abrir cualquier nuevo lote de trabajo (`L11`, `L12`, ...):

1. **Pre-Diseño (`Gate 0`):** reunir fotos reales (`Banco de Fotos/`), crop satelital (`ortho_z19`), emblemas oficiales RGBA verificados y crear `04_Trabajo en equipo/spec_<recinto>.json`. Correr `validar_spec_recinto.py` → `PASS`.
2. **Assets 3D Reales:** verificar que todos los vehículos, HVAC, cercas y árboles estén en `04_Trabajo en equipo/catalogo_assets_3d.json`. Si falta alguno, ejecutar `sanear_asset_libreria.py --render-preview --register-catalog` e inspeccionar visualmente el preview. **Prohibido usar cajas placeholder.**
3. **Sandbox Ligero:** ejecutar `run_sector_pipeline.py --phase init-sandbox` (`25–65 MB`, `< 15 s`).
4. **Iteración Rápida Local (`0 CU`):** desarrollar `scripts/realismo/reconstruir_<recinto>.py` y correr `run_sector_pipeline.py --phase iterate-local` (`< 90 s`). Inspeccionar `contact_sheet_textures_2d.png`, `contact_sheet_assets_3d.png`, `precheck_contact_sheet_eevee.png`, `ab_cenital_vs_ortho_local.png` y `precheck_ground_coverage_diag.png` en alta resolución (y validar con el usuario si hay decisiones estéticas). Repetir hasta `Gate 3B == PASS` y `0` hallazgos visuales.
5. **Promoción Única al Maestro:** ejecutar `run_sector_pipeline.py --phase promote-to-master --sync-drive` (merge atómico deduplicado → sectores → export incremental en `tex_base_shared/` → Vialidad `8/8 PASS` → Gate 3 memoria → sync delta a Drive; **prohibido crear `.tar` o trocear en `25 MB`**). Si el internet de subida está muy lento, activar `--low-bandwidth-colab` para subir únicamente el delta de script/módulo (`< 25–65 MB`).
6. **Certificación Final en Colab T4 (`~9–12 min`, 1 sola corrida):** verificar `colab_drive_bridge.py --verify-drive-hash` (`UPLOAD_BEFORE_GPU` + `DRIVE_HASH_LOCK`) **con Colab apagado**, luego encender T4, descargar desde Drive a `~200 MB/s` (`5–10 s`) junto con `_colab_cache/` (OptiX `sm_75` + Blender `4.5.9`), ejecutar Gate 4 vía `render_piloto_l4.py --spec-shots ... --batch-same-zone` (**1 proceso mono-zona con `use_persistent_data=True` + `frustum_culling` + `AgX` + `128 spp` + `tex_limit=OFF` + `OPENIMAGEDENOISE GPU`**) con apagado automático en `finally`, aprobar Gate 5 visual y cerrar SSOT.
