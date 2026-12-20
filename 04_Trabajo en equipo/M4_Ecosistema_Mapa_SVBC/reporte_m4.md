# Reporte Técnico — Módulo M4 (Ecosistema y Mapa Maestro Aeropuerto SVBC)

- **Fecha:** 2026-12-20
- **Rama Git:** `mod/m4-ecosistema-svbc`
- **Responsable:** Carmen Siles (`mesaverde513-cyber`)
- **Motor / Versión estricta:** Blender **3.6.23 LTS** (`scripts/modulos/_common.py`)
- **Escena base (solo lectura, intacta):** `escenas/escena_aeropuerto_svbc.blend` (`94,546,536` bytes)
- **Entregable `.blend` (Google Drive):** `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend` (**403.90 MB**, `423,521,745` bytes, `pack_all()` + deduplicación SHA-256 + `orphans_purge` + `compress=True` `zstd`, ID `1BUzmVUs-2X9jklawtY-n3Ci4nftUhYVs`)
- **Análisis fotogramétrico 3D (Google Drive + repo):** `04_Trabajo en equipo/M4_Ecosistema_Mapa_SVBC/analisis_elevacion_3d_m4.json` (**16 edificaciones** medidas sobre `z=19`, `0.1514×0.2100 m/px`, **0 colisiones SAT**)
- **Renders QA (Google Drive):** `renders/trabajo/M4_qa/` (**9 vistas + 1 lámina comparativa = 10 PNGs + `qa_render_summary.json`** — `m4_iter_11`: vistas `04, 06, 08, 09` en **Cycles CPU local por subproceso** `1280×720 / 28 spp` `OPENIMAGEDENOISE RGB_ALBEDO` `288.86 s`, pico `~3.23 GiB`; vistas `01, 02, 03, 05, 07` en `Tesla T4` `OPTIX` `1920×1080 / 64 spp`)
- **Assets propios M4 (Google Drive):**
  - `escenas/assets/textures/m4_svbc/` (ortofotos `z=18` y `z=19` 4K, huellas de caucho, designadores ICAO, `pbr_2k/` CC0 y `signage/` con **21 PNGs 2K/1K** de identidad corporativa SVBC, incluyendo `bandera_venezuela_1k.png` tejido/cosido `1024×640`, `847.4 KB`)
  - `escenas/assets/models/m4_svbc/` (modelos glTF 1K CC0 + **6 GLBs civiles/GSE de BlenderKit**, excluyendo `bk_exec_jet` militar armado)

---

## 1. Resultado de la Suite de 10 Verificaciones (`verificar_m4.py -- --check-drive`)

| ID | Verificación | Estado | Evidencia exacta (`m4_iter_11`) |
| :--- | :--- | :---: | :--- |
| **V1** | Entorno y Rama Git | **PASS** | `Blender=3.6.23`, `branch=mod/m4-ecosistema-svbc`, `ffmpeg=True`, `py_deps=True` |
| **V2** | Bases Inmutables y Anti-Colisión | **PASS** | `base_bytes=94546536`, `bad_git=[]`, `tracked_m4_bins=[]` |
| **V3** | Origen `(0,0,0)` y `Terminal_2` Intacto | **PASS** | `ORIGEN_IUAC_TERMINAL2=(0,0,0)` (`10.107926, -64.685611`), `Terminal_2` visible (`7673` verts, `22` mats) |
| **V4** | Colecciones Permitidas y Slots Vacíos | **PASS** | `Terreno=2`, `Pistas=8`, `Vegetacion=722`, `Detalles=420`, `Camaras=9`; slots `00_Slot_Edificio_IUAC_M1_M2` y `00_Slot_Macro_Zona_Deportiva_M3` con `0` objetos |
| **V5** | Empaquetado, Compresión, RAM y 7/7 DDS | **PASS** | `compressed=zstd`, `size=403.90MB`, `438/438` imgs empaquetadas, `0` rotas, `subsurf_gt1=0`, `sha_dups=0` (`47` deduplicadas), `dds_bad=[]` |
| **V6** | Cumplimiento PBR Blender 3.6 | **PASS** | `pbr_errors=[]`, `LightPath=True`, `HDRI=Linear`, `LIGHTS1 Emission Strength=0.0`, `aduanaseniat` césped PBR natural, micro-estuco procedural, bandera textil sin emisión |
| **V7** | Terreno Satelital Multi-Resolución | **PASS** | Orden Z estricto (`-0.100 < -0.092 < -0.086 < -0.050`), `visible_shadow=False`, `z18` y `z19` `4096×4096` RGBA |
| **V8** | Pistas PBR y Balizas ICAO | **PASS** | `UV FLAT` + `NormalMap` + `Bump`, `4/4` números ICAO (`16×9 m`), decals completos, `204` balizas de pista (`124` blancas + `80` ámbar), `32` verdes umbral, `8` azules rodaje |
| **V9** | Vegetación 3D, Props, Edificios, Hangares/SENIAT, BVH 3D y Reserva M3 | **PASS** | `veg=722`, `props=51`, `edif=16` (+6 HVAC), `ac=18`, `seniat=13`, `h1=29`, `h2=4`, `gse=39`, `sat_min=+1.94m`, `edif_coll=[]`, `ac_bad=[]`, **`bvh_hits=[]`**, **`m3_vert_hits=[]`**, `mil_leak=[]`, `banned=[]`, `veg_coll=0`, `prop_bad=[]` |
| **V10** | QA Visual (0 magenta) y Entregables Drive | **PASS** | `10/10` PNGs verificados (`m4_iter_11`: `04/06/08/09` `1280×720@28 spp` CPU + `01/02/03/05/07` `1920×1080@64 spp` GPU), `0` píxeles magenta, `drive_checked=True`, `drive_missing=[]` |

---

## 2. Remodelado Arquitectónico 3D, Empresas Reales SVBC y Flota Civil (`m4_iter_07` → `m4_iter_11`)

### A. `aduanaseniat` (SENIAT — Aduana Subalterna Aérea de Barcelona)
Basado en fotografías reales (`mazo4f_seniat.jpg` + `ADUANASENIAT3/5`):
- **Tambor curvo frontal NO (`M4_SENIAT_Curved_Facade`)**: muro cortina de vidrio azul cielo reflectante con `16` columnas/parteluces 3D de aluminio anodizado, friso superior curvo vinotinto institucional profundo `(0.22, 0.020, 0.042)` y banner curvo centrado en el arco frontal (`-55°..+55°`, sin salto angular `atan2`).
- **Rotulación, micro-estuco y limpieza de fantasmas FSX**: 4 placas 3D enmarcadas 2K (`SENIAT` + tricolor 8 estrellas y `ADUANA SUBALTERNA AÉREA DE BARCELONA`) en pilones NO (bajo `Z=10.39 m`) y fachada SE; materiales base `ADUANASENIAT0/3/4/5` y `M4_SENIAT_Concreto_Limpio` igualados a concreto crema limpio con relieve procedural `_add_subtle_stucco_bump()` (`Noise Scale=28, Detail=6, Bump Strength=0.055`, **0 texturas extra**) eliminando texto fantasma detrás de las placas.
- **Accesos dobles arquitectónicos, azotea y bandera realista (`M4_SENIAT_Canopy_Steps_Roof`)**: marquesinas de vidrio/vinotinto, puertas dobles vidrio/aluminio en NO y SE con vestíbulo oscuro posterior, marco perimetral, montante superior (*transom*) y travesaño (`Z=2.38 m`), parteluz central, zócalos y tiradores tubulares de acero inox (`0.90 m`), escalones y pasamanos inox **en ambos accesos (NO y SE)**, ventanales verticales `mat[2]` con parteluces 3D y cuarto técnico crema limpio + 4 HVAC en azotea. La bandera plana rígida se reemplazó por:
  - **Textura textil `bandera_venezuela_1k.png` (`1024×640`, `847.4 KB`)**: vainilla reforzada de lona cruda (`x=0..34`), doble costura vertical, 2 ojales metálicos de latón, tricolor levemente insolado con 8 estrellas, costuras entre franjas, dobladillo perimetral con doble pespunte y trama *twill* determinista (`seed=202612`).
  - **Shader PBR translúcido `_make_flag_cloth_mat()` (cero emisión)**: `HueSaturation` (`S=0.88, V=0.86`), `Principled BSDF` (`Roughness=0.84, Specular=0.14, Sheen=0.75`), micro-relieve de trama X/Y (`Bump`) y mezcla `Fac=0.25` con `ShaderNodeBsdfTranslucent` para retroiluminación solar real.
  - **Simulación física real `M4_SENIAT_Flag_Cloth`**: malla `48×32` quads (`2.40×1.56 m`, `1,617` verts), orientada a `24°` (viento costero), fijada en la vainilla, simulada en Blender 3.6.23 LTS con `CLOTH` (`quality=6, mass=0.12, gravity=0.18`) + `WIND` (`strength=120, flow=0`) + `TURBULENCE` (`strength=220, size=0.90`), congelada en frame `30` con `use_smooth=True` (`fly_z_droop=0.323 m`, `cross_wave_amp=0.296 m`, `z_hem_wave=0.262 m`).
  - **Mástil arquitectónico `M4_SENIAT_Flagpole_Mast`**: plinto de concreto en 2 niveles, brida inox con 4 pernos de anclaje, mástil cónico inox de 24 segmentos con sombreado suave (`Z=0.39..10.80 m`), polea superior, esfera remate de latón cepillado (`Z=10.92 m`), driza mate vertical, cornamusa metálica (`Z=1.65 m`) y 2 mosquetones de latón (`Z=10.62, 9.14 m`).

### B. `HANAGARES_1` (Zona Norte — Aviación General)
Basado en foto real de **Aviatech's OMAC-N 485** (`aviatechs_frente.jpg`):
- **Portones corredizos de aluminio acanalado cepillado** a media altura (`3.10 m`, `leaf_w=0.15` dejando `~23.2 m` libres en R1/R2), riel inferior oscuro y **protectores de columna amarillo/negro** (`0.76×0.76×1.65 m`, `REPEAT`).
- **Interiores operativos**: oficinas/mezzanine 2 pisos azules posicionadas **estrictamente dentro** de `R1_NNW` (`V[120.2,124.8]`) y `R2_SSE` (`V[226.6,231.2]`), ventanales tintados, murales interiores, luminarias LED high-bay encendidas y líneas amarillas de guía en plataforma.
- **25 carteles 2K de empresas reales SVBC**: `AVIATECH'S, C.A. (OMAC-N 485)`, `SUNDANCE AIR VENEZUELA`, `PDVSA AVIACIÓN`, `AVIOR REGIONAL`, `FBO EJECUTIVO SVBC`, `AEROEJECUTIVOS DE ORIENTE`, `AEROCLUB BARCELONA (CIA)`, `TAS AVIATION HANDLING`, `HELISUR ORIENTE`, `BAER`, `SERVICIOS AÉREOS ANZOÁTEGUI` e `INAC`.

### C. `HANAGARES_2` (Zona Sur — Hangares Rojos)
- **Apertura no destructiva en memoria** de `54` caras de portones `DOORS0258` en los 3 hangares principales:
  - **Hangar #2 — `Avior Airlines`** (`half_w=12.20 m`, riel `11.45 m`): `EMB-120 Brasilia` (`19.72 m` span) emergiendo con escalera amarilla, carro GPU y tractor remolcador.
  - **Hangar #3 — `ISCAR Ground Services / Amerijet Cargo`** (`half_w=6.35 m`, riel `7.95 m`): `Cessna 172` dentro + marquesina metálica de muelle de carga NE con `2` contenedores decimados (`342k → 2.7k` verts), montacargas operando y `4` pallets EUR apilados.
  - **Hangar #4 — `Rutaca Airlines`** (`half_w=10.85 m`, riel `6.95 m`): `Citation II` emergiendo + GPU y conos.
- Pisos epóxicos oscuros interiores, pared de fondo, cerchas metálicas con LEDs encendidos, cumbreras y extractores eólicos alineados a los picos medidos y 3 carteles 2K ajustados dentro de cada hastial/fascia.

### D. Flota 100% Civil (`18` Aeronaves) + Equipos GSE (`39` Props)
- **Aeronaves (`M4_Aircraft_*`, 0 militares, `z_min ∈ [0.10, 0.15]`, 0 colisiones SAT):** `cessna172` (`7`, BlenderKit real decimado a `65.7k` verts), `citation2` (`6`), `emb120` (`3`), `citationx` (`1`) y `bell214` (`1`). Excluido `bk_exec_jet.glb` al detectar metadatos militares armados.
- **Equipos GSE (`M4_GSE_*`):** conos de seguridad (`17`), carros GPU (`5`), tractores remolcadores (`4`), escaleras de mantenimiento amarillas (`4`), pallets EUR (`4`), contenedores de carga (`2`), carros rojos de herramientas (`2`, `216` verts, 0 texturas extra, reemplazando `bk_toolbox` de 47 imágenes) y montacargas (`1`, `31k` verts).

---

## 3. Scripts del Módulo (`scripts/modulos/m4_ecosistema_svbc/`)

1. **`generar_assets_m4.py`** — Ortofotos `z=18`/`z=19` 4K, marcas de pista ICAO y `generar_senaletica_svbc_2k()` (**21** PNGs corporativos).
2. **`descargar_assets_reales_m4.py`** — Descarga assets CC0 (`ambientCG` + `Poly Haven`) y GLBs de BlenderKit con `_convert_glb_webp_to_png()` (compatibility Blender 3.6.23 LTS).
3. **`detalle_hangares_seniat_m4.py`** — Remodelado 3D de `aduanaseniat`, `HANAGARES_1`, `HANAGARES_2`, flota civil y GSE con optimización `_decimate_mesh()` para RAM de Tesla T4.
4. **`mejorar_svbc_m4.py`** — Ensamblado reproducible no destructivo en Blender 3.6.23 LTS (`_common.py`), 16 edificaciones elevadas SAT-libres, 722 veg, 51 props, 9 cámaras QA (`Cam_M4_01..09`) y exclusiones de línea visual para `Cam_M4_06/08/09` y muelle ISCAR.
5. **`qa_render_m4.py`** — Dual: Colab GPU (`1920×1080`, `64 spp`, `OPTIX` + `OIDN RGB_ALBEDO_NORMAL`) y modo nocturno autónomo **`--overnight-cpu`** (1 subproceso Blender 3.6.23 LTS por cámara, `1280×720`, `28 spp`, `adaptive_threshold=0.05`, `use_persistent_data=False`, `OIDN RGB_ALBEDO`, sin degradar el `.blend` entregable).
6. **`verificar_m4.py`** — Suite automática de 10 verificaciones (`V1..V10`), incluyendo SAT 2D de edificios/aeronaves, **auditoría BVH 3D en espacio mundo (`GSE`/`Aircraft`/`Props`)**, **verificación exacta por vértice contra `analisis_espacial_m3.json`**, bloqueo `bk_exec_jet` y `--check-drive`.

---

## 4. Evolución de Iteraciones (`m4_iter_01` → `m4_iter_11`)

- **`m4_iter_01..06`:** base PBR + `z=18`/`z=19`, assets 2K CC0, colección `palm_a`, 7 Audi Q3 completos, 16 edificaciones 3D PBR elevadas y resolución de 5 colisiones SAT 2D (`sat_min=+1.94 m`, `373.71 MB`, `287.80 s`).
- **`m4_iter_07`:** integración inicial de `detalle_hangares_seniat_m4.py` (`424.06 MB`); trabajador previo se detuvo tras `01`/`02`, donde además se detectó `M4_H1_Oficina_Azul` sobresaliendo tras `v_back`.
- **`m4_iter_08`:** oficinas corregidas dentro de bahías (`V[120.2,124.8]` y `[226.6,231.2]`), optimización para Tesla T4 (`409.27 MB`, `container` `342k → 2.7k`, `bk_toolbox` reemplazado por carro ligero), **10/10 PNGs en `387.57 s`**.
- **`m4_iter_09`:** 6 pulidos visuales (cuarto técnico SENIAT concreto crema limpio, vinotinto más profundo, `ADUANASENIAT3/4/5` sin fantasmas FSX, asta desplazada a `(178.5,-228.5)`, portones de aluminio cepillado acanalado, columnas amarillo/negro en `REPEAT` y `Cam_M4_09` ampliada a `28 mm`), `403.01 MB`, `380.40 s`, `10/10 PASS --check-drive`.
- **`m4_iter_10`:** bandera venezolana del SENIAT reconstruida con simulación física real **Cloth + Wind + Turbulence** (`48×32` quads, `fly_z_droop=0.323 m`, `cross_wave_amp=0.296 m`, `z_hem_wave=0.262 m`), shader textil PBR translúcido sin emisión, textura tejida/cosida `bandera_venezuela_1k.png` con vainilla de lona y ojales de latón, y mástil arquitectónico completo (`M4_SENIAT_Flagpole_Mast`), `403.71 MB`, `372.55 s`, `10/10 PASS --check-drive`.
- **`m4_iter_11` (final, modo nocturno autónomo CPU local):** eliminadas las **4 colisiones BVH 3D reales** (`M4_Prop_hydrant_02`/`power_box_01`, `H1_Cone_01`/`H1_Tug_B1`, `Rutaca_Cone_02`/`Rutaca_GPU_01` e `ISCAR_Forklift_01`/`Pallet_03,04`); verificados **0 vértices** dentro de `reserva_para_m4` (`analisis_espacial_m3.json`); añadidos micro-estuco procedural en muros SENIAT (`0` texturas extra) y **accesos dobles arquitectónicos NO y SE** (vestíbulo oscuro, montante superior, parteluz, zócalos/tiradores inox y pasamanos NO); `qa_render_m4.py` actualizado a `--overnight-cpu` (1 subproceso por cámara, pico `~3.23 GiB`) y `verificar_m4.py` endurecido con BVH 3D y vértices M3. **`403.90 MB`**, vistas `04/06/08/09` en **`288.86 s` CPU**, **`10/10 PASS --check-drive`**.

---

## 5. Métricas Técnicas (`m4_iter_11`)

| Métrica | Valor |
| :--- | :--- |
| Archivo entregable | `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend` |
| Tamaño `.blend` (`zstd` empaquetado) | **403.90 MB** (`423,521,745` bytes) |
| Imágenes totales / empaquetadas / rotas | **438 / 438 / 0** (`47` deduplicadas SHA-256) |
| Mallas únicas / vértices / polígonos | **186 / 1,623,088 / 1,389,320** |
| Vértices / polígonos mallas directas instanciadas | **25,419,089 / 28,861,753** |
| Vegetación 3D instanciada | **722** (`0` colisiones, `0` prohibidas) |
| Edificaciones 3D PBR elevadas | **16** (`12` Zona A + `4` Zona B) + **6** HVAC (`sat_min=+1.94 m`) |
| Colisiones BVH 3D / Vértices en reserva M3 | **0 (`bvh_hits=[]`)** / **0 (`m3_vert_hits=[]`)** |
| Flota civil + GSE + Señalética | **18** aeronaves civiles, **39** GSE, **13** obj. SENIAT, **29** obj. `H1`, **4** obj. `H2` |
| Props 3D reales entorno / Balizas ICAO | **51** props (`0` defectos) / **244** balizas (`204` pista, `32` umbral, `8` rodaje) |
| QA nocturno CPU (`04/06/08/09`, `1280×720 / 28 spp`, 1 subproceso/cámara) | **288.86 s** (`pico ~3.23 GiB`, `OIDN RGB_ALBEDO`, `use_persistent_data=False`) |

---

## 6. Renders QA (`renders/trabajo/M4_qa/` — `m4_iter_11`)

| Archivo | Descripción | Motor / Res / spp | Tiempo | Tamaño |
| :--- | :--- | :---: | :---: | :---: |
| `00_m4_comparativa_antes_despues.png` | Comparativa antes/después (aérea y `Terminal_2`/IUAC + ARFF 3D vs base FSX) | Compuesta | — | 3.00 MB |
| `01_m4_aerea_general.png` | Vista aérea panorámica general (`z=19`/`z=18`/`z=16`, `"33"`, reserva `M3`, hangares) | `OPTIX` `1920×1080` `64` | 40.96 s | 3.20 MB |
| `02_m4_terminal2_iuac_plataforma.png` | `Terminal_2` intacto + Estación ARFF/Tech sin colisiones + `HANAGARES_1` limpio | `OPTIX` `1920×1080` `64` | 42.33 s | 2.68 MB |
| `03_m4_hangares1_entorno_norte.png` | `HANAGARES_1` remodelado (carteles 2K, aluminio, franjas amarillo/negro, aeronaves) | `OPTIX` `1920×1080` `64` | 41.89 s | 2.77 MB |
| `04_m4_hangares2_aduanaseniat.png` | Avior (`EMB-120`), ISCAR (muelle/montacargas despejados), Rutaca (cono/GPU libres) y SENIAT | `CPU` `1280×720` `28` | 78.46 s | 1.33 MB |
| `05_m4_rasante_pista_taxiway_pbr.png` | Rasante pista `02/20`: `Asphalt033` 2K PBR, `"02"` ICAO, caucho y hangares rojos al fondo | `OPTIX` `1920×1080` `64` | 39.69 s | 1.91 MB |
| `06_m4_vegetacion_3d_perimetral_iuac.png` | Fachada SE `aduanaseniat` (puerta doble vidrio/inox, micro-estuco, hidrante/caja separados, bandera Cloth) | `CPU` `1280×720` `28` | 65.28 s | 1.08 MB |
| `07_m4_interseccion_pistas_holdshort.png` | Plataforma `Concrete044D` 2K + `Road013A`, `Terminal_2` y bandera | `OPTIX` `1920×1080` `64` | 39.84 s | 2.11 MB |
| `08_m4_seniat_fachada_frontal.png` | Fachada frontal curva SENIAT: puerta doble vidrio/inox + tiradores/pasamanos NO, estuco y bandera Cloth | `CPU` `1280×720` `28` | 75.25 s | 1.07 MB |
| `09_m4_hangares1_interior_aeronaves.png` | Interior `HANAGARES_1`: `PDVSA`, `AVIATECH'S`, `AVIOR REG.`, `H1_Cone_01` despejado del tractor y GSE | `CPU` `1280×720` `28` | 69.87 s | 0.97 MB |
