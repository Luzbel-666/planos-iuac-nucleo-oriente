# Planos IUAC — Núcleo Oriente (Anzoátegui / SVBC)

Documentación técnica, láminas arquitectónicas vectoriales 2D, levantamiento fotográfico y audiovisual de campo, reconstrucción 3D en **Blender 3.6 LTS**, pipeline de renderizado **Cycles GPU en Google Colab** y compilación de video con **FFmpeg** para el **Instituto Universitario de Aeronáutica Civil (IUAC) — Núcleo Oriente** (Aeropuerto Internacional G/D José Antonio Anzoátegui, Barcelona, SVBC).

- **Tamaño total actual del proyecto:** `157` carpetas | `1,924` archivos | `~7.29 GB`
- **Entorno principal:** Windows 10/11 x64 (local) + Linux x64 GPU (Google Colab)

---

## 1. Estrategia de Almacenamiento: GitHub vs. Google Drive

GitHub impone un límite estricto de **100 MB por archivo** (con advertencias desde **50 MB**). Este proyecto contiene escenas `.blend` de hasta **828.5 MB**, presentaciones `.pptx` de **118–137 MB** y un banco multimedia que supera los **3.5 GB**, por lo que debe dividirse entre **GitHub** (código, scripts, notebooks y entregables ligeros) y **Google Drive** (escenas 3D, banco de fotos/videos, assets pesados y renders).

| Carpeta / Archivo raíz | Tamaño aprox. | Destino recomendado | Contenido |
| :--- | ---: | :--- | :--- |
| `README.md` | <0.1 MB | **GitHub** | Esta guía de proyecto y entorno. |
| `ÁREAS RECUPERADAS Y OCUPADAS DEL IUAC NÚCLEO ORIENTE (ANZOÁTEGUI).docx` | 3.3 MB | **GitHub** | Documento base descriptivo de áreas recuperadas y ocupadas. |
| `01_Entregables y Finales/` | 2.3 MB | **GitHub** | 7 láminas PDF finales listas para impresión y presentación. |
| `03_Recursos y Scripts/` | 23.7 MB | **GitHub** | Membretes vectoriales, leyendas, láminas de investigación de fachada y 15 scripts Python 2D/3D. |
| `scripts/` | 1.9 MB | **GitHub** | 26 scripts Python de construcción 3D, texturas, señalización, QA y video. |
| `colab/` | <0.1 MB | **GitHub** | 4 notebooks `.ipynb` (incl. `render_por_modulo.ipynb`) y 2 scripts auxiliares para Cycles GPU en Colab. |
| `Banco de Fotos/` | ~3,587.8 MB | **Google Drive** | Levantamiento de campo, originales `.DNG`/`.HEIC`, 11 videos `.mp4`, 14 audios y dossier `.pptx` (>100 MB). |
| `escenas/` | ~3,455.3 MB | **Google Drive** | 7 escenas `.blend` maestras (90–828.5 MB) y librería `assets/` (HDRIs, materiales PBR, modelos y 254 texturas). |
| `assets/` | ~264.7 MB | **Google Drive** | Aeropuerto SVBC convertido (28 modelos `.glb` y 350 texturas `.png`). |
| `renders/` | ~123.5 MB | **Google Drive** | 124 imágenes `.png` de QA, previews y vistas de estudio. |
| `02_Editables y CAD/` | 0 MB | **Google Drive** | Carpeta vacía; reservada para editables pesados (`.af`, `.dwg`, `.dxf`). |
| `04_Trabajo en equipo/` | <0.1 MB | **GitHub (`.md`/`.json`) + Drive (binarios)** | Manual del equipo, `empalme_maestro.json`, `estado_modulos.json` y guías `M1`..`M4`. |

- **Total aproximado en GitHub:** `~31 MB`
- **Total aproximado en Google Drive:** `~7.26 GB`

### Cómo combinar GitHub y Google Drive

1. En **Google Drive**, coloca las carpetas pesadas dentro de una carpeta raíz llamada exactamente **`Planos IUAC`** en `Mi unidad` (`/content/drive/MyDrive/Planos IUAC`).
   - Los notebooks de `colab/` usan por defecto `DRIVE_PROJECT_REL_PATH = "Planos IUAC"`.
   - **Para colaboradores con la carpeta compartida:** en Google Drive haz clic derecho sobre la carpeta compartida → **Organizar** → **Añadir acceso directo a Drive** → **Mi unidad** y asegúrate de que el acceso directo se llame exactamente **`Planos IUAC`**.
2. Clona el repositorio de **GitHub** (o sincroniza los scripts) dentro de esa misma estructura de carpetas para que las rutas relativas (`escenas/`, `renders/`, `assets/`, `colab/`, `scripts/`) coincidan tanto en local como en Google Colab.
3. Si sincronizas todo en una PC con Google Drive para escritorio, también puedes mantener el `.git` únicamente sobre los archivos ligeros usando el `.gitignore` sugerido.

### `.gitignore` recomendado para GitHub

```gitignore
# Python cache y entornos virtuales
__pycache__/
*.py[cod]
.venv/
venv/

# Carpetas pesadas alojadas en Google Drive
Banco de Fotos/
escenas/
assets/
renders/
video/
02_Editables y CAD/

# 04_Trabajo en equipo: versionar solo control/configuración (.md, .json); binarios en Drive
04_Trabajo en equipo/**
!04_Trabajo en equipo/**/
!04_Trabajo en equipo/**/*.md
!04_Trabajo en equipo/**/*.json

# Archivos pesados y temporales de Blender / CAD / multimedia
*.blend
*.blend1
*.blend2
*.glb
*.gltf
*.bin
*.exr
*.DNG
*.HEIC
*.mp4
*.pptx
*.zip
```

---

## 2. Requisitos del Entorno (Environment)

### Software base

| Herramienta | Versión requerida / probada | Uso principal |
| :--- | :--- | :--- |
| **Sistema Operativo** | Windows 10/11 x64 (local) · Linux x64 (Colab) | Desarrollo/generación local y render headless remoto. |
| **Python (sistema)** | `3.10+` (probado: **Python 3.14.2**) | Planos 2D PDF, texturas/señalización, descargas y compilación de video. |
| **Blender** | **Blender 3.6 LTS** (probado: **3.6.23 LTS**) | Construcción 3D, QA y render Cycles. Incluye Python embebido `3.10.13` y `numpy 1.23.5`. |
| **FFmpeg** | Con soporte `libx264` en `PATH` (probado: **8.1.2**) | Compilación de secuencias PNG a `.mp4` (`scripts/compilar_video.py` y Colab). |
| **Google Colab** *(opcional)* | GPU NVIDIA (`T4`, `L4` o `A100`) | Renderizado Cycles GPU (`OPTIX` con fallback a `CUDA` + `OPENIMAGEDENOISE`). |

> [!WARNING]
> **Usa estrictamente Blender 3.6 LTS (`3.6.23`).** NO ejecutes los scripts en Blender 4.x o 5.x sin migrarlos previamente, ya que existen cambios incompatibles en los sockets de `Principled BSDF` y en las APIs de materiales y mallas.
> En Windows, los comandos de referencia asumen la instalación estándar en:
> `C:\Program Files\Blender Foundation\Blender 3.6\blender.exe`

- **Nota sobre Google Colab:** Los notebooks de `colab/` descargan e instalan automáticamente **Blender 3.6.23 Linux x64** en `/content/blender` y, si faltan librerías gráficas en modo headless, instalan `libxrender1`, `libxi6`, `libxxf86vm1`, `libxfixes3` y `libgl1`.

### Fuentes tipográficas del sistema

Varios scripts de generación de señalización, gráficas y texto 3D (`scripts/construir_fachada_360.py`, `scripts/crear_logos_3d.py`, `scripts/generar_comedor_3d.py`, `scripts/preparar_grafica_planta_alta.py`, `03_Recursos y Scripts/Scripts/generar_texturas_rao.py` y `scripts/descargar_pbr_y_satelite_fachada.py`) cargan fuentes TrueType desde `C:\Windows\Fonts\`:

- `arial.ttf`, `arialbd.ttf`, `ARIALNB.TTF`
- `calibri.ttf`, `calibrib.ttf`
- `segoeui.ttf`, `segoeuib.ttf`
- `impact.ttf`

Si ejecutas esos scripts en Linux o macOS, instala fuentes compatibles (por ejemplo Liberation/Carlito) o actualiza las rutas de fuente antes de ejecutarlos.

---

## 3. Dependencias de Python e Instalación Paso a Paso

Este proyecto usa **dos intérpretes Python distintos**:

1. **Python del sistema** (necesita los paquetes listados abajo): ejecuta los generadores de planos 2D, texturas con Pillow, descargas de assets, envío de correo y compilación FFmpeg.
2. **Python embebido de Blender 3.6.23** (no requiere `pip install`): ejecuta los scripts con `bpy`, `bmesh`, `mathutils` y `numpy` integrados.

### Paquetes de Python (sistema)

| Paquete (`pip`) | Import | Versión probada | Propósito |
| :--- | :--- | :--- | :--- |
| `numpy` | `numpy` | `2.4.4` | Cálculos geométricos, planos 2D y manipulación de imágenes. |
| `matplotlib` | `matplotlib` | `3.10.9` | Renderizado vectorial de las 6 láminas PDF y láminas de fachada. |
| `pillow` | `PIL` | `12.3.0` | Generación de texturas PBR, señalización, gráficas y conversión de texturas SVBC. |
| `PyMuPDF` | `fitz` | `1.27.1` | Ensamblaje del dossier multipágina en `generar_todos_los_planos.py`. |
| `reportlab` | `reportlab` | `4.5.1` | Generación del membrete institucional PDF/SVG en `build_header.py`. |
| `python-docx` | `docx` | `1.2.0` | *Opcional.* Lectura/automatización de documentos `.docx`. |

> **Entorno automatizado en Antigravity:** el repositorio incluye [`.agents/environment.json`](.agents/environment.json), que instala automáticamente `requirements.txt`, `ffmpeg`, las librerías headless y **Blender 3.6.23 LTS** al preparar una VM o entorno remoto de Antigravity.

### Instalación en Windows (PowerShell)

```powershell
# 1. Crear y activar entorno virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependencias (versiones probadas)
pip install --upgrade pip
pip install numpy==2.4.4 matplotlib==3.10.9 pillow==12.3.0 PyMuPDF==1.27.1 reportlab==4.5.1 python-docx==1.2.0

# 3. Verificar entorno completo
python --version
python -c "import numpy, matplotlib, PIL, fitz, reportlab, docx; print('OK: paquetes Python listos')"
& "C:\Program Files\Blender Foundation\Blender 3.6\blender.exe" --version
ffmpeg -version
```

### Instalación en Linux / macOS (Bash)

```bash
# 1. Crear y activar entorno virtual
python3 -m venv .venv
source .venv/bin/activate

# 2. Instalar dependencias
pip install --upgrade pip
pip install numpy==2.4.4 matplotlib==3.10.9 pillow==12.3.0 PyMuPDF==1.27.1 reportlab==4.5.1 python-docx==1.2.0

# 3. Verificar entorno completo
python3 --version
python3 -c "import numpy, matplotlib, PIL, fitz, reportlab, docx; print('OK: paquetes Python listos')"
blender --version
ffmpeg -version
```

---

## 4. Servicios Externos, Red y Variables de Entorno

### Servicios externos (opcionales)

Si sincronizas `escenas/` y `assets/` desde Google Drive, todos los recursos ya están en disco y **no** necesitas conexión a APIs externas. Solo se usan si deseas volver a descargar o regenerar assets desde cero:

- **Poly Haven API** (`https://api.polyhaven.com`): descarga pública de HDRIs y materiales PBR (sin API key).
- **BlenderKit API pública** (`https://www.blenderkit.com/api/v1/search/`): consulta de modelos y materiales gratuitos.
- **Tiles satelitales** (ArcGIS World Imagery y Google Maps Satellite): ortofotos descargadas por `scripts/convertir_texturas_svbc.py` y `scripts/descargar_pbr_y_satelite_fachada.py`.
- **Gmail SMTP SSL** (`smtp.gmail.com:465`): utilidad opcional `03_Recursos y Scripts/Scripts/enviar_correo.py`, que recibe credenciales por argumentos CLI:
  ```bash
  python "03_Recursos y Scripts/Scripts/enviar_correo.py" <tu_correo_gmail> <contraseña_aplicacion_16_digitos> [destinatario]
  ```
  > [!IMPORTANT]
  > **Privacidad y seguridad:** Nunca subas contraseñas ni tokens al repositorio. Antes de publicar el repo como público en GitHub, revisa y ajusta (si lo prefieres) el correo destinatario preconfigurado en `03_Recursos y Scripts/Scripts/enviar_correo.py`.

### Variables de entorno soportadas

| Script | Variable | Valores / Uso |
| :--- | :--- | :--- |
| `colab/colab_render_override.py` | `RENDER_MODE` | `PREVIEW` o `FINAL` (define calidad, sobrescritura y placeholders). |
| `colab/colab_render_override.py` | `RES_X` / `RES_Y` | Resolución base en píxeles (ej. `1920` / `1080` o `3840` / `2160`). |
| `colab/colab_render_override.py` | `RES_PERCENT` | Porcentaje de escala (`1..100`, por defecto `50` en preview, `100` en final). |
| `colab/colab_render_override.py` | `SAMPLES` | Muestras Cycles (por defecto `32` en preview, `128` en final). |
| `colab/colab_render_override.py` | `NOISE_THRESHOLD` | Umbral adaptativo de ruido Cycles (ej. `0.05`, `0.02`, `0.015`). |
| `colab/colab_render_override.py` | `OUTPUT_PATTERN` | Patrón de salida para frames PNG (ej. `.../frame_####`). |
| `scripts/qa_render_area_deportiva.py` | `DEPORTIVA_SAMPLES` | Muestras Cycles QA (por defecto `22`). |
| `scripts/qa_render_area_deportiva.py` | `DEPORTIVA_RES_X` / `DEPORTIVA_RES_Y` | Resolución QA (por defecto `1120` × `630`). |
| `scripts/qa_render_area_deportiva.py` | `DEPORTIVA_RENDER_ONLY` | Filtro opcional para renderizar solo cámaras específicas. |
| `scripts/qa_render_comedor.py` | `COMEDOR_RENDER_ONLY` | Filtro opcional de vistas QA del comedor. |
| `scripts/qa_render_planta_alta.py` | `PA_RENDER_ONLY` | Filtro opcional de vistas QA de planta alta. |
| `03_Recursos y Scripts/Scripts/generar_3d_rao_blender.py` | `RAO_RENDER_ONLY` | Filtro opcional de vistas QA del modelo RAO. |

---

## 5. Estructura Completa del Directorio

```text
Planos IUAC/
├── README.md
├── ÁREAS RECUPERADAS Y OCUPADAS DEL IUAC NÚCLEO ORIENTE (ANZOÁTEGUI).docx
│
├── 01_Entregables y Finales/       # 7 láminas PDF finales (2.3 MB)
│   ├── Planos_IUAC_Completo_Nucleo_Oriente.pdf   # Dossier maestro multipágina:
│   │   # 1. Planta Alta Recuperada (Área Recuperada y Ocupada)
│   │   # 2. Planta Baja RAO (Área Solicitada)
│   │   # 3. Segundo Piso - APP / Torre de Control (Área Solicitada)
│   │   # 4. Tercer Piso - Torre de Control TWR (Área Solicitada)
│   │   # 5. Comedor General y Sanitarios (Área Solicitada)
│   │   # 6. Área Deportiva y Recreativa (Área Solicitada)
│   ├── Planos_IUAC_Planta_Alta_Recuperada.pdf
│   ├── Planos_IUAC_Distribucion_General_RAO.pdf
│   ├── Planos_IUAC_Piso2.pdf
│   ├── Planos_IUAC_Piso3.pdf
│   ├── Planos_IUAC_Comedor.pdf
│   └── Planos_IUAC_Area_Deportiva.pdf
│
├── 02_Editables y CAD/             # Vacía (reservada para editables pesados)
│
├── 03_Recursos y Scripts/          # Recursos gráficos 2D y scripts de planos (23.7 MB)
│   ├── Recursos/                   # header_iuac.pdf/.svg, leyenda_zonas.svg, previews e Investigacion_Fachada/
│   └── Scripts/                    # 15 scripts Python (exportar_lamina_*.py, generar_todos_los_planos.py, build_header.py, etc.)
│
├── 04_Trabajo en equipo/           # Manual del equipo, contratos JSON y guías M1..M4
│   ├── README_EQUIPO.md            # Reglas anti-colisión y matriz de propiedad exclusiva
│   ├── empalme_maestro.json        # Coordenadas, cotas Z y fronteras entre módulos
│   ├── estado_modulos.json         # Tablero de avance por módulo
│   ├── M1_Ensamblaje_Edificio_Fachada360/INSTRUCCIONES_M1.md
│   ├── M2_Torre_Control_TWR_Interior/INSTRUCCIONES_M2.md
│   ├── M3_Macro_Zona_Deportiva_Comedor/INSTRUCCIONES_M3.md
│   └── M4_Ecosistema_Mapa_SVBC/INSTRUCCIONES_M4.md
│
├── assets/                         # Aeropuerto SVBC convertido desde FSX (264.7 MB — Drive)
│   └── aeropuerto_svbc_fsx/converted/  # models/ (28 .glb), textures/ (350 .png), JSONs de referencia
│
├── Banco de Fotos/                 # Levantamiento fotográfico, videos, audios y dossier (~3.59 GB — Drive)
│   ├── 1..21 [Zonas numeradas]     # Fachada, recepción, pasillos, aulas, coordinación, baños, dirección, etc.
│   ├── Comedor/, Zona Azotea y Terraza Tecnica/, Zona Cancha/, Zona Escaleras/,
│   │   Zona Planta Alta - Pasillos y Escaleras/, Zona Torre De control/
│   ├── Croquis de Planos/, Audio Notas/, Videos por Zona/, Dossier De fotos/, Originales_Respaldo/
│   └── INDICE_BANCO_DE_FOTOS.md, Propuesta.pdf, inventario_zonas.json
│
├── colab/                          # Notebooks y scripts para render Cycles GPU en Google Colab
│   ├── colab_render_override.py
│   ├── render_ala_este_planta_baja_colab.ipynb
│   ├── render_coordinacion_8vistas_colab.ipynb
│   ├── render_orbital_fachada_colab.ipynb
│   ├── render_por_modulo.ipynb     # Parametrizado para los 7 .blend
│   └── render_sesion_coordinacion_colab.py
│
├── escenas/                        # Escenas maestras Blender 3.6 LTS y librería 3D (~3.46 GB — Drive)
│   ├── escena_aeropuerto_svbc.blend
│   ├── escena_ala_este_planta_baja.blend
│   ├── escena_area_deportiva_colab.blend
│   ├── escena_comedor.blend
│   ├── escena_fachada_360.blend
│   ├── escena_fachada_360_orbital_colab.blend
│   ├── planta_alta_colab.blend
│   └── assets/                     # hdri/, materials/, models/ y textures/ (254 texturas)
│
├── renders/                        # Renders de QA, previews y vistas de estudio (123.5 MB — Drive)
│   └── aeropuerto_svbc_qa/, area_deportiva_qa/, comedor_qa/, coordinacion_academica/,
│       coordinacion_academica_colab/, fachada_360/, final/, logos/, orbital_dron_preview/, planta_alta_qa/
│
└── scripts/                        # 26 scripts Python base (solo lectura) + scripts/modulos/ (trabajo en equipo)
    └── modulos/                    # _common.py + m1_ensamblaje_edificio/, m2_torre_control_twr/, m3_macro_zona_deportiva/, m4_ecosistema_svbc/
```

---

## 5B. Trabajo en Equipo — División en 4 Módulos (`M1`..`M4`)

El trabajo paralelo del equipo se organiza sin mover ni romper los 7 `.blend` raíz ni los scripts legacy. Consulta [`04_Trabajo en equipo/README_EQUIPO.md`](04_Trabajo%20en%20equipo/README_EQUIPO.md) y [`04_Trabajo en equipo/empalme_maestro.json`](04_Trabajo%20en%20equipo/empalme_maestro.json).

| Módulo | Objetivo | Rama Git | Carpeta Scripts | `.blend` salida (Drive) | Guía |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`M1`** | Ensamblaje fiel de PB Ala Este, Planta Alta y Piso 2 APP dentro de Fachada 360 | `mod/m1-ensamblaje-edificio` | `scripts/modulos/m1_ensamblaje_edificio/` | `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend` | [`INSTRUCCIONES_M1.md`](04_Trabajo%20en%20equipo/M1_Ensamblaje_Edificio_Fachada360/INSTRUCCIONES_M1.md) |
| **`M2`** | Auditoría cascarón clonado + interior realista de la Torre de Control (Cabina TWR, Piso 3) | `mod/m2-torre-control-twr` | `scripts/modulos/m2_torre_control_twr/` | `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend` *(base: `base_clonada_twr_piso3.blend`)* | [`INSTRUCCIONES_M2.md`](04_Trabajo%20en%20equipo/M2_Torre_Control_TWR_Interior/INSTRUCCIONES_M2.md) |
| **`M3`** | Análisis satelital y macro-zona deportiva + comedor + estacionamiento + pista/óvalo | `mod/m3-macro-zona-deportiva` | `scripts/modulos/m3_macro_zona_deportiva/` | `escenas/trabajo/M3_macro_zona_deportiva/escena_macro_zona_deportiva_m3.blend` | [`INSTRUCCIONES_M3.md`](04_Trabajo%20en%20equipo/M3_Macro_Zona_Deportiva_Comedor/INSTRUCCIONES_M3.md) |
| **`M4`** | Ecosistema y mapa maestro SVBC (pistas, terreno y vegetación prioritaria lado IUAC) | `mod/m4-ecosistema-svbc` | `scripts/modulos/m4_ecosistema_svbc/` | `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend` | [`INSTRUCCIONES_M4.md`](04_Trabajo%20en%20equipo/M4_Ecosistema_Mapa_SVBC/INSTRUCCIONES_M4.md) |

---

## 6. Guía Rápida de Ejecución (Pipelines)

### A. Planos Arquitectónicos 2D (PDF)

```powershell
# Regenerar membrete institucional PDF/SVG
python "03_Recursos y Scripts/Scripts/build_header.py"

# Regenerar las 6 láminas y compilar Planos_IUAC_Completo_Nucleo_Oriente.pdf
python "03_Recursos y Scripts/Scripts/generar_todos_los_planos.py"
```

### B. Texturas, Gráfica y Señalización

```powershell
python scripts/preparar_senalizacion.py
python scripts/preparar_senalizacion_comedor.py
python scripts/preparar_senalizacion_planta_alta.py
python scripts/preparar_grafica_planta_alta.py
python scripts/preparar_texturas_fachada_360.py
python scripts/preparar_texturas_interior_fachada.py
```

### C. Construcción y QA en Blender 3.6 LTS (Headless)

Define el alias en PowerShell para simplificar los comandos:

```powershell
$BLENDER = "C:\Program Files\Blender Foundation\Blender 3.6\blender.exe"

# Construir escenas principales
& $BLENDER --factory-startup -b --python-exit-code 1 --python "scripts/construir_fachada_360.py"
& $BLENDER --factory-startup -b --python-exit-code 1 --python "scripts/generar_planta_alta_3d.py"
& $BLENDER --factory-startup -b --python-exit-code 1 --python "scripts/generar_comedor_3d.py"
& $BLENDER --factory-startup -b --python-exit-code 1 --python "scripts/construir_escena_area_deportiva.py"
& $BLENDER -b --python "scripts/construir_aeropuerto_svbc_blender.py"
& $BLENDER --factory-startup -b --python "scripts/crear_logos_3d.py"

# Renders QA locales
& $BLENDER --factory-startup -b "escenas/escena_fachada_360.blend" --python-exit-code 1 --python "scripts/qa_render_fachada_360.py" -- --samples 48
& $BLENDER --factory-startup -b "escenas/planta_alta_colab.blend" --python-exit-code 1 --python "scripts/qa_render_planta_alta.py"
& $BLENDER --factory-startup -b "escenas/escena_comedor.blend" --python-exit-code 1 --python "scripts/qa_render_comedor.py"
& $BLENDER --factory-startup -b "escenas/escena_area_deportiva_colab.blend" --python-exit-code 1 --python "scripts/qa_render_area_deportiva.py"

# Empaquetar una escena .blend con texturas embebidas para Google Colab
& $BLENDER -b "escenas/mi_escena.blend" --python "scripts/preparar_colab.py"
```

### D. Render GPU en Google Colab

1. Abre cualquiera de los notebooks de `colab/` en Google Colab:
   - `colab/render_por_modulo.ipynb` *(selector parametrizado para cualquiera de los 7 `.blend`: `planta_alta_colab`, `escena_comedor`, `escena_area_deportiva_colab`, `escena_aeropuerto_svbc`, `escena_ala_este_planta_baja`, `escena_fachada_360_orbital_colab`, `escena_fachada_360`).*
   - `colab/render_orbital_fachada_colab.ipynb` (animación orbital dron 360°, 360 frames @ 24 fps).
   - `colab/render_ala_este_planta_baja_colab.ipynb` (secuencia PNG reanudable `PREVIEW` / `FINAL`).
   - `colab/render_coordinacion_8vistas_colab.ipynb` (sesión de 8 vistas Full HD de Coordinación Académica).
   > Si eres colaborador con la carpeta compartida, crea primero el acceso directo en **`Mi unidad/Planos IUAC`** (clic derecho → *Organizar → Añadir acceso directo a Drive*).
2. Selecciona **Entorno de ejecución → Cambiar tipo de entorno de ejecución → GPU (`T4`, `L4` o `A100`)**.
3. Ejecuta las celdas en orden: verifica la GPU, monta Drive (`MyDrive/Planos IUAC`), instala Blender `3.6.23 LTS` Linux x64 y renderiza.
4. Al terminar y verificar las salidas en Google Drive, ve a **Entorno de ejecución → Desconectar y eliminar el entorno de ejecución** para detener el consumo de unidades de cómputo.

### E. Compilación de Video Local (FFmpeg)

```powershell
python scripts/compilar_video.py --input-dir renders/final --output video/render_final.mp4 --fps 24 --crf 18
```

*(Añade `--allow-gaps` si deseas compilar una secuencia incompleta usando lista `concat`.)*

---

## 7. Solución de Problemas Frecuentes

- **Errores de API / materiales en Blender:** Verifica que la versión sea exactamente **Blender 3.6 LTS (`3.6.23`)**. Blender 4.x/5.x rompe compatibilidad con los sockets de `Principled BSDF`.
- **GitHub rechaza `git push` por archivos >100 MB:** Comprueba tu `.gitignore` antes de hacer `git add`. Las carpetas `escenas/`, `Banco de Fotos/`, `assets/` y `renders/` deben subirse a Google Drive, no a GitHub.
- **Texturas faltantes al abrir en Linux o Google Colab:** Ejecuta `scripts/preparar_colab.py` en local para empaquetar las texturas dentro del `.blend` y convertir/sanear rutas absolutas de Windows.
- **`'ffmpeg' no se encontró en el PATH`:** Instala FFmpeg, añade su carpeta `bin/` a la variable de entorno `PATH` y reinicia la terminal.
- **Fuentes no encontradas en Linux/macOS:** Instala equivalentes TrueType o ajusta las rutas `C:\Windows\Fonts\...` en los scripts de gráfica y texto 3D.
