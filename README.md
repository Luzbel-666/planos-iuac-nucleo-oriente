# Planos IUAC — Núcleo Oriente (Anzoátegui / SVBC)

Documentación técnica, láminas arquitectónicas vectoriales 2D, levantamiento fotográfico y audiovisual de campo, reconstrucción 3D fotorrealista en **Blender 3.6.23 LTS** (edición/guardado), renderizado **Blender 4.5.9 LTS + AgX + Cycles GPU (`OPTIX`/`CUDA` + `OPENIMAGEDENOISE`)** en Google Colab y compilación de video con **FFmpeg** para el **Instituto Universitario de Aeronáutica Civil (IUAC) — Núcleo Oriente** (Aeropuerto Internacional G/D José Antonio Anzoátegui, Barcelona, SVBC).

- **Estado del proyecto (`2026-12-26`, base `f5f1b32`):**
  - **Maestro unificado oficial (`09R`):** `escenas/trabajo/00_realismo/09_MAESTRO_REALISMO.blend` (**`1,435.13 MB`**, MD5 `4cf239131213ee7f5b778ae4324b4a7d`, `15,035` objetos, `8,962` mallas, `2,430` imágenes empaquetadas, `0` sin empaquetar, defaults seguros `64 spp + OPENIMAGEDENOISE`).
  - **Integraciones certificadas en `09R`:** **Vialidad SVBC `8/8 PASS`** (Bloques 1+2+3+Empate en WGS84 ENU exacto) + **Fachada Este/NE 34v (`u0..u11`)** + **PB Ala Este `02B` (100 % solo interior, `302.77 MB`, MD5 `ba7fe26b4e0c6d41aeab702fe35ad965`)** + **Estándar IUAC** + **Entorno real 50 km**.
  - **Código:** `~162+` scripts Python (incluye librería compartida **`scripts/iuac_core/`**, pipeline declarativo **`scripts/build_master_pipeline.py`**, suite **`tests/`** y CI en **GitHub Actions**).
  - **Carpeta Google Drive ACTIVA:** https://drive.google.com/drive/folders/1daUtgX7jCVW78qSjwygq-b09sVcz1ed-

---

## 1. Regla de las Dos Versiones de Blender (Obligatoria)

| Rol | Versión exacta | Uso |
| :--- | :--- | :--- |
| **Edición, modelado, ensamblaje y guardado `.blend`** | **Blender `3.6.23 LTS`** | Todos los scripts de construcción/integración y guardado de maestros (`compress=True`). |
| **Render QA, lookdev visual y video final** | **Blender `4.5.9 LTS` + `AgX`** | `view_transform = "AgX"`, `look = "AgX - Medium High Contrast"`, `gamma = 1.0`, Cycles GPU (`OPTIX` con fallback `CUDA`), denoiser **`OPENIMAGEDENOISE`** (`RGB_ALBEDO_NORMAL`, `ACCURATE`, `denoising_use_gpu = True`). |

> [!CAUTION]
> **PROHIBIDO usar `denoiser = "OPTIX"`** en GPUs Colab T4 (genera frames negros). `OPTIX` solo se usa como *backend de trazado de rayos*; el denoiser obligatorio es siempre `OPENIMAGEDENOISE`. La librería `scripts/iuac_core/render_profile.py` bloquea automáticamente cualquier intento de activar `denoiser = "OPTIX"`.

---

## 2. Arquitectura Modular y Plataforma `scripts/iuac_core/`

### Librería compartida `scripts/iuac_core/` (Python 3.10+, sin dependencias pesadas obligatorias)
| Módulo | Responsabilidad |
| :--- | :--- |
| `scripts/iuac_core/paths.py` | Resolución multiplataforma CLI → env (`IUAC_PROJECT_ROOT`, `IUAC_DRIVE_ROOT`, `IUAC_BLENDER_BIN`, `IUAC_BLENDER_45_BIN`) → autodetección (Colab, Windows, Linux/macOS) y `resolve_font()`. |
| `scripts/iuac_core/geo.py` | Única implementación elipsoidal exacta WGS84 ↔ ENU (Bowring + ECEF), leyendo origen SSOT desde `04_Trabajo en equipo/empalme_maestro.json` (`10.107926° N, -64.685611° W, 5.0 m MSL`). |
| `scripts/iuac_core/render_profile.py` | Perfil único **Blender 4.5.9 LTS + AgX + Cycles GPU + `OPENIMAGEDENOISE`** (con `use_persistent_data = False` si RAM `< 20 GB`) y verificador rápido `verify_rendered_png()` (negro, quemado, magenta `#FF00FF`). |
| `scripts/iuac_core/mesh_ops.py` | `enforce_up_z_normals()` para tiras viales/planas abiertas y `safe_save_blend()` atómico (`.tmp` → `replace`, bloqueando sobrescritura de maestros). |
| `scripts/iuac_core/sectores.py` *(lazy / Worker C)* | Taxonomía y culling de los **9 macro-sectores / View Layers** de la escena maestra. |

### Arquitectura de 9 Macro-Sectores / View Layers
Para evitar tiempos elevados de BVH y OOM en Colab T4 (`12.7 GB RAM`), el maestro unificado `09R` se organiza en **9 macro-sectores** (`04_Trabajo en equipo/sectores_escena.json`, provisto por Worker C):
1. Terreno, topografía DEM y entorno urbano/bosques `50 km`.
2. Pistas `15/33` y `02/20`, rodajes, aprons y señalización airside.
3. Red vial pública georreferenciada (`SEG-01..SEG-09C`, `8/8 PASS`) y flota `V01..V14`.
4. Aeropuerto SVBC externo (Terminal Comercial, `HANGARES_1/2` / `HANAGARES_1/2`, SENIAT, aeronaves y GSE).
5. Zona Deportiva, Comedor, FoodKart, Estacionamiento y Plaza JAA (`M3`).
6. Envolvente exterior del edificio IUAC (`01_Ext..06_Ext`, Fachada `34v`, Torre Semicilíndrica y azoteas).
7. Planta Baja Ala Este `02B` (100 % solo interior, origen local-B `(+3.44, +0.44, 0.00)`).
8. Planta Alta (`M1_PA_*`), Simulador APP Piso 2 (`M5_*`) y Torre TWR Piso 3 (`M2_*`).
9. Cámaras QA, iluminación, farolas y rig de producción de video.

---

## 3. Estrategia de Almacenamiento: GitHub vs. Google Drive

GitHub impone un límite de **100 MB por archivo**. Todo el código, contratos JSON/MD, notebooks y CI viven en **GitHub**; las escenas `.blend`, `Banco de Fotos/`, `assets/` y `renders/` viven en **Google Drive** (`/content/drive/MyDrive/Planos IUAC` en Colab, `G:\Mi unidad\Planos IUAC` en Windows).

| Ruta | Destino | Contenido |
| :--- | :--- | :--- |
| `scripts/` (`iuac_core/`, `realismo/`, `pb_ala_este/`, `modulos/`, `video/`) | **GitHub** | `~162+` scripts reproducibles de construcción, integración, QA, estandarización y validación. |
| `colab/` | **GitHub** | `5` notebooks `.ipynb` unificados en **Blender 4.5.9 LTS + AgX + `OPENIMAGEDENOISE`** y scripts auxiliares. |
| `04_Trabajo en equipo/` | **GitHub** (`.md`/`.json`) + **Drive** (binarios) | Contratos SSOT (`empalme_maestro.json`, `pipeline_maestro.json`, `estado_modulos.json`, `catalogo_nombres_claros.json`). |
| `tests/`, `.github/workflows/ci.yml`, `pyproject.toml` | **GitHub** | Suite `pytest`, configuración `ruff` y CI automático (compile, warnings, tests, límite de tamaño). |
| `01_Entregables y Finales/` | **GitHub** (PDFs base) + **Drive** (renders/videos/accesos directos) | Láminas PDF oficiales, renders 1080p y entregas `Escenas_3D_Nombres_Claros/` (`releases.json`, modo `copy` o `shortcut`). |
| `escenas/`, `assets/`, `Banco de Fotos/`, `renders/` | **Google Drive** | `.blend` maestros/módulos, assets PBR/DEM/Date Palm, levantamiento de campo y renders QA. |

> [!TIP]
> Para publicar `Escenas_3D_Nombres_Claros/` sin duplicar `~5.7 GB` de archivos `.blend` en Drive, usa:
> `python scripts/publicar_entregables_limpios.py --mode shortcut` (genera manifiestos y `releases.json` con MD5).

---

## 4. Requisitos del Entorno e Instalación

### Python (sistema) + Blender `3.6.23` y `4.5.9` + FFmpeg
```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip && pip install -r requirements.txt
```
```powershell
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip; pip install -r requirements.txt
```
- **Entorno automatizado (`.agents/environment.json`):** instala `requirements.txt`, `ffmpeg`, librerías headless (`libxrender1`, `libgl1`, `libegl1`, `xvfb`), fuentes `fonts-liberation`/`fonts-dejavu-core`, **Blender `3.6.23 LTS`** (`blender`) y **Blender `4.5.9 LTS`** (`blender45`).
- **Variables de entorno soportadas:** `IUAC_PROJECT_ROOT`, `IUAC_DRIVE_ROOT`, `IUAC_BLENDER_BIN`, `IUAC_BLENDER_45_BIN`, `SMTP_USER`, `SMTP_APP_PASSWORD`, `IUAC_DEST_EMAIL`.

---

## 5. Flujo de Trabajo y Comandos Clave

### A. Pipeline Maestro Declarativo (`pipeline_maestro.json`)
```bash
# Simulación limpia (sin modificar archivos)
python scripts/build_master_pipeline.py --dry-run

# Ejecución de un rango de etapas con trazabilidad MD5
python scripts/build_master_pipeline.py \
  --input copia_vialidad_8_8.blend \
  --output salida_09r_estandar.blend \
  --from-stage integrar_pb_02b_y_fachada_34v \
  --to-stage validar_gate_vialidad_svbc \
  --trace-json trace_build.json
```

### B. Validador Automático Vial (8 Gates, solo lectura)
```bash
blender --background copia_09r.blend --python-exit-code 1 \
  --python scripts/realismo/validar_gate_vialidad_svbc.py -- \
  --out-json reporte_vialidad.json --out-md reporte_vialidad.md
```

### C. Flujo Google Colab T4 CLI (`google-colab-cli`) y Notebooks
Todos los notebooks en `colab/` usan **Blender 4.5.9 LTS + `AgX - Medium High Contrast` + Cycles GPU (`OPTIX`/`CUDA`) + `OPENIMAGEDENOISE`** y verifican automáticamente los PNGs con `verify_rendered_png()`:
- `colab/render_por_modulo.ipynb` (incluye `09R` y `02B`, además de `M1..M4`, `INT_A/B/FINAL` y granja).
- `colab/render_videos_t4.ipynb` (producción reanudable Videos 1 y 2).
- `colab/render_ala_este_planta_baja_colab.ipynb`
- `colab/render_coordinacion_8vistas_colab.ipynb`
- `colab/render_orbital_fachada_colab.ipynb`

Flujo rápido con CLI (cada worker con su propia cuenta/sesión T4):
```bash
colab new -s worker_t4 --gpu T4
colab drivemount -s worker_t4
colab exec -s worker_t4 --timeout 600 < tu_script_render.py
colab stop -s worker_t4
```

### D. Pruebas Unitarias, Lint y CI
```bash
pytest -v
ruff check scripts/iuac_core scripts/build_master_pipeline.py tests
python3 -W error::SyntaxWarning -m py_compile scripts/iuac_core/*.py scripts/build_master_pipeline.py scripts/publicar_entregables_limpios.py
```

### E. Planos 2D, Envío de Correo Seguro y Publicación Limpia
```bash
python "03_Recursos y Scripts/Scripts/generar_todos_los_planos.py"
SMTP_USER="tu@gmail.com" SMTP_APP_PASSWORD="xxxx xxxx xxxx xxxx" IUAC_DEST_EMAIL="dest@dominio.com" \
  python "03_Recursos y Scripts/Scripts/enviar_correo.py"
python scripts/publicar_entregables_limpios.py --mode shortcut --dry-run
```

---

## 6. Contratos Fuente Única de Verdad (SSOT)
- [`04_Trabajo en equipo/empalme_maestro.json`](04_Trabajo%20en%20equipo/empalme_maestro.json) — Origen WGS84 (`10.107926, -64.685611, 5.0 m MSL`), transformación real de `INT_FINAL_Edificio_IUAC_Root` (`[-47.14, 16.39, 0.105]`, `+100.217°`), regla de dos versiones y catálogo de módulos `M1..M6`, `02B`, `VIALIDAD_8_8`, `09R`.
- [`04_Trabajo en equipo/pipeline_maestro.json`](04_Trabajo%20en%20equipo/pipeline_maestro.json) — DAG declarativo de construcción y validación.
- [`04_Trabajo en equipo/estado_modulos.json`](04_Trabajo%20en%20equipo/estado_modulos.json) — Tablero vivo de estado, MD5 y validaciones.
- [`04_Trabajo en equipo/catalogo_nombres_claros.json`](04_Trabajo%20en%20equipo/catalogo_nombres_claros.json) — Mapeo entre rutas técnicas y nombres humanos claros.
- [`MAPA_DEL_PROYECTO.md`](MAPA_DEL_PROYECTO.md) — Guía rápida de dónde editar cada módulo.

---

## 7. Solución de Problemas Frecuentes
- **Frames negros en Colab T4:** confirma que `denoiser = "OPENIMAGEDENOISE"` (`RGB_ALBEDO_NORMAL`) y nunca `"OPTIX"`.
- **OOM en T4 (12.67 GiB RAM):** copia el `.blend` al SSD `/content/`, usa `texture_limit_render="1024"`, `simplify_subdivision_render=0` y `use_persistent_data=False` (automático en `iuac_core.render_profile`).
- **Rutas Windows en Linux/Colab:** usa siempre `iuac_core.paths` (`IUAC_PROJECT_ROOT` / `IUAC_DRIVE_ROOT` / `IUAC_BLENDER_BIN`) y `resolve_font()`.
- **Protección contra sobrescritura:** `safe_save_blend()` impide sobrescribir directamente `09_MAESTRO_REALISMO.blend` u otros maestros protegidos.
