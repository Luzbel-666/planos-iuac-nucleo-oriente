# Manual de Coordinación del Equipo — Planos IUAC (Núcleo Oriente / SVBC)

Todos los colaboradores tienen acceso de edición tanto en **GitHub** como en **Google Drive**. Para poder trabajar en paralelo **sin pisarnos archivos ni romper escenas**, seguimos una división estricta en **4 módulos (`M1`..`M4`)** con carpetas, ramas y colecciones aisladas, regidos por un único contrato técnico: [`empalme_maestro.json`](empalme_maestro.json).

---

## 1. Matriz de Propiedad Exclusiva

| Módulo | Objetivo | Rama Git | Scripts propios (GitHub) | Escena `.blend` salida (Drive) | Assets propios (Drive) | Renders QA (Drive) | Guía individual |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`M1`** | Ensamblaje fiel de PB Ala Este, Planta Alta y Piso 2 APP dentro de Fachada 360 | `mod/m1-ensamblaje-edificio` | `scripts/modulos/m1_ensamblaje_edificio/` | `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend` | `escenas/assets/textures/m1_ensamblaje/` · `models/m1_ensamblaje/` | `renders/trabajo/M1_qa/` | [`INSTRUCCIONES_M1.md`](M1_Ensamblaje_Edificio_Fachada360/INSTRUCCIONES_M1.md) |
| **`M2`** | Auditoría cascarón clonado + interior realista de la Torre de Control (Cabina TWR, Piso 3) | `mod/m2-torre-control-twr` | `scripts/modulos/m2_torre_control_twr/` | `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend` *(parte de `base_clonada_twr_piso3.blend`)* | `escenas/assets/textures/m2_twr/` · `models/m2_twr/` | `renders/trabajo/M2_qa/` | [`INSTRUCCIONES_M2.md`](M2_Torre_Control_TWR_Interior/INSTRUCCIONES_M2.md) |
| **`M3`** | Análisis satelital y macro-zona deportiva (estacionamiento, pista/óvalo, cancha + comedor) | `mod/m3-macro-zona-deportiva` | `scripts/modulos/m3_macro_zona_deportiva/` | `escenas/trabajo/M3_macro_zona_deportiva/escena_macro_zona_deportiva_m3.blend` | `escenas/assets/textures/m3_macro_deportiva/` · `models/m3_macro_deportiva/` | `renders/trabajo/M3_qa/` | [`INSTRUCCIONES_M3.md`](M3_Macro_Zona_Deportiva_Comedor/INSTRUCCIONES_M3.md) |
| **`M4`** | Ecosistema y mapa maestro SVBC (pistas, terreno, vegetación y entorno prioritario lado IUAC) | `mod/m4-ecosistema-svbc` | `scripts/modulos/m4_ecosistema_svbc/` | `escenas/trabajo/M4_ecosistema_svbc/escena_aeropuerto_svbc_m4.blend` | `escenas/assets/textures/m4_svbc/` · `models/m4_svbc/` | `renders/trabajo/M4_qa/` | [`INSTRUCCIONES_M4.md`](M4_Ecosistema_Mapa_SVBC/INSTRUCCIONES_M4.md) |

---

## 2. Las 6 Reglas de Oro Anti-Colisión

1. **Bases Maestras = Solo Lectura.** Nunca edites ni sobrescribas los 7 `.blend` raíz en `escenas/` ni los scripts base en `scripts/*.py` ni `03_Recursos y Scripts/Scripts/*.py`. Todo trabajo nuevo va en `scripts/modulos/mX_*/` y `escenas/trabajo/MX_*/`.
2. **1 rama Git por módulo.** Haz `git checkout mod/mX-...` antes de trabajar y nunca hagas push directo a `main` sin revisión/merge del equipo.
3. **Coordenadas y colecciones según `empalme_maestro.json`.** Usa siempre **Blender 3.6.23 LTS** (NO 4.x/5.x), los orígenes definidos en [`empalme_maestro.json`](empalme_maestro.json) y los prefijos de colección reservados (`M1_*`, `M2_*`, `M3_*`, `M4_*`). Usa el helper compartido `scripts/modulos/_common.py`.
4. **Empaquetado y QA obligatorios.** Todo `.blend` entregable debe ejecutar `bpy.ops.file.pack_all()`, purgar huérfanos y guardarse comprimido (`compress=True`) en su ruta de `escenas/trabajo/MX_*/`, con sus renders de control en `renders/trabajo/MX_qa/` (puedes usar `colab/render_por_modulo.ipynb` en GPU gratis/Colab).
5. **Regla PBR compatible con Blender 3.6 (español/inglés).** Localiza siempre el shader por `n.type == 'BSDF_PRINCIPLED'`. Usa espacio de color `sRGB` para Base Color y `Non-Color` para Roughness, Metallic y Normal.
6. **Cero binarios en GitHub.** A GitHub solo van `.py`, `.md`, `.json` e `.ipynb` (el `.gitignore` ya protege `escenas/`, `renders/`, `Banco de Fotos/`, `assets/` y binarios dentro de `04_Trabajo en equipo/`). Los `.blend`, texturas y renders van únicamente en **Google Drive → `Mi unidad/Planos IUAC`**.

---

## 3. Flujo de Ensamblaje Final (`00_integracion_final`)

```text
M2 (Cabina TWR interior, coords Fachada 360) ──┐
                                                ├──► Edificio Completo IUAC (M1 + M2) ──┐
M1 (Fachada 360 + PB + PA + Piso 2 APP) ───────┘                                       │
                                                                                        ├──► Mapa Maestro Final SVBC
M3 (Análisis satelital + Macro-Zona Deportiva + Comedor) ──────────────────────────────┤    (escenas/trabajo/00_integracion_final/)
                                                                                        │
M4 (Aeropuerto SVBC mejorado: pistas, vegetación, entorno prioritario) ────────────────┘
```

- **Encaje `M2 → M1`:** directo en `(0, 0, 0)` porque `M2` modela en coordenadas exactas de `escena_fachada_360.blend`.
- **Encaje `M1+M2 → M4`:** rotación Z `-100.217°`, traslación `[47.14, -16.39, -0.16]` (ocultando `Terminal_2` FSX dentro de `M4`).
- **Encaje `M3 → M4`:** usando los parámetros georreferenciados que `M3` registrará en `04_Trabajo en equipo/M3_Macro_Zona_Deportiva_Comedor/analisis_espacial_m3.json` y se volcarán en `empalme_maestro.json`.

---

## 4. Primeros Pasos para Cualquier Colaborador

1. En **Google Drive**, crea un acceso directo en **`Mi unidad`** llamado exactamente **`Planos IUAC`** apuntando a la **carpeta compartida activa** del proyecto:
   https://drive.google.com/drive/folders/1daUtgX7jCVW78qSjwygq-b09sVcz1ed-
   *(Nota: la carpeta previa `1D8zPVVr6UeqOEde79PSjfuVcqngWub9c` quedó congelada/archivada al 21/12/2026).*
2. Clona el repo:
   ```bash
   git clone https://github.com/Luzbel-666/planos-iuac-nucleo-oriente.git
   cd planos-iuac-nucleo-oriente
   ```
3. Cambia a la rama de tu módulo (`git checkout mod/mX-...`) o trabaja en `main` tras `git pull origin main`, y actualiza [`estado_modulos.json`](estado_modulos.json).
4. Lee tu guía `INSTRUCCIONES_MX.md` y el informe más reciente en `04_Trabajo en equipo/00_Integracion_Final/INFORME_AVANCE_48H_2026-12-25.md`.

### Reglas actualizadas de Estándar IUAC y versiones de Blender

- **Filtro obligatorio antes de subir nuevos `.blend` a la cola GPU:** ejecuta `python scripts/estandarizar_blend_iuac.py --input origen.blend --output destino_estandar.blend --stats-json stats.json` (recorta `SUBSURF <= 1`, deduplica mallas/materiales/imágenes, corrige `sRGB`/`Non-Color`, elimina WebP y empaqueta todo con `zstd`).
- **Regla de versiones de Blender:**
  - **Edición y guardado de `.blend` compartidos:** estrictamente **Blender 3.6.23 LTS**.
  - **Renderizado final / QA en Google Colab:** **Blender 4.5.9 LTS + `AgX - Medium High Contrast`** (en lectura, sin romper compatibilidad de guardado del maestro 3.6).

---

## 5. Flujo Modular v2 (`L11+`) — Sandbox-First, Pre-Check `0 CU` y Pool Incremental

A partir de `L11+`, ningún recinto se itera directamente sobre el maestro de `~920 MB` ni se sube a Colab por `.tar`/SCP:

1. **Gate 0 pre-build:** definir `04_Trabajo en equipo/spec_<recinto>.json` con fotos, `ortho_z19`, proporciones `1:1` de murales y `assets_3d` registrados en [`catalogo_assets_3d.json`](catalogo_assets_3d.json) (**cero cajas placeholder**). Validar con `scripts/realismo/validar_spec_recinto.py`.
2. **Sandbox ligero (`25–65 MB`):** extraer entorno acotado con `scripts/realismo/run_sector_pipeline.py --phase init-sandbox`.
3. **Iteración local `0 CU`:** ejecutar `--phase iterate-local` (corre **Gate 3B** `auditar_calidad_recinto.py --strict` y **Gate 3.5** `precheck_visual_local_eevee.py --diagnostic-overlay --strict`, con fallback automático `EEVEE → CYCLES_CPU_FAST`). Inspeccionar contact sheets antes de fusionar.
4. **Promoción única al maestro:** ejecutar `--phase promote-to-master --sync-drive` (merge atómico deduplicado, sectores, export incremental hacia `render_pkg_t4/tex_base_shared/` con puntero `releases/CURRENT.json`, Gate 2 `8/8`, Gate 3 memoria y sync delta a Drive).
5. **Colab T4 (`UPLOAD_BEFORE_GPU` + `DRIVE_HASH_LOCK`):** prohibidos los `.tar` monolíticos y chunks de `25/50 MiB` por SCP. Verificar paridad MD5 antes de encender GPU (`colab_drive_bridge.py --verify-drive-hash`) y renderizar tandas mono-zona con `render_piloto_l4.py --spec-shots ... --batch-same-zone` (`Blender 4.5.9 LTS + AgX + 128 spp + tex_limit=OFF + OPENIMAGEDENOISE GPU`).
