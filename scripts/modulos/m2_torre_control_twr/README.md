# Módulo M2 — Scripts de Interior Realista Cabina TWR (Piso 3 · Cabina Dual 360°)

- **Rama Git:** `mod/m2-torre-control-twr`
- **Guía completa:** [`../../../04_Trabajo en equipo/M2_Torre_Control_TWR_Interior/INSTRUCCIONES_M2.md`](../../../04_Trabajo%20en%20equipo/M2_Torre_Control_TWR_Interior/INSTRUCCIONES_M2.md)
- **Scripts (Blender 3.6.23 LTS estricto):**
  - `extraer_base_twr_m2.py`: clona los 41 objetos reales `Piso3_*` / `TWR_*` desde `escenas/escena_fachada_360.blend` (sin `Tmp_TWR_*`) hacia `escenas/trabajo/M2_torre_control_twr/base_clonada_twr_piso3.blend` y audita medidas vs. `Planos_IUAC_Piso3.pdf`.
  - `generar_texturas_twr_m2.py`: genera **22 texturas activas** PBR y gráficas/pantallas aeronáuticas SVBC en `escenas/assets/textures/m2_twr/`, incluyendo la **panorámica fotográfica continua de 270°** recortada y empalmada desde `sim_photo_raw/` con horizontes alineados (`m2_sim_panoramica_oeste.png`, `m2_sim_panoramica_norte.png`, `m2_sim_panoramica_este.png`), las **2 pantallas LCD 16:9 (`1280×720`) de techo** (`m2_relojes_utc_meteo.png` reloj maestro/ATIS y `m2_techo_meteo_der.png` AWOS/rosa de vientos, reemplazando `m2_teclado_atc.png`), el panel de control táctil dual (`m2_panel_control_sim.png`) y la cartelera Sur/Este (`m2_cartelera_corcho_sur.png`).
  - `descargar_assets_m2.py`: descarga de forma aislada **15 modelos 3D reales** y **5 packs PBR CC0 (`1K/2K`, 0 errores)** desde la biblioteca del proyecto en Drive, Poly Haven CC0, ambientCG CC0 y **8 modelos gratuitos de BlenderKit** convertidos vía `convert_glb_webp_to_blender36()` a glTF 2.0 compatible con Blender 3.6 (`<= 1024 px` sin `EXT_texture_webp`): `Modern Chair` (`0a3ef22a-d4c6-45fb-bb53-af7ae5bff1e6`, sillas ATC), **Dell 24" S2421HN** (`bk_dell_monitor`), **teclado y ratón** (`bk_kb_mouse`), **headset con soporte metálico** (`bk_headset_stand`), **micrófono condensador Blue Yeti** (`bk_mic_yeti`), **iPad con soporte metálico** (`bk_ipad_stand`), **teléfono VoIP Yealink T58 Pro** (`bk_yealink_phone`) y **torre PC corporativa** (`bk_pc_office`) hacia `escenas/assets/models/m2_twr/` y `escenas/assets/textures/m2_twr/pbr_cc0/`, documentados en `manifest_assets_m2.json`.
  - `construir_twr_m2.py`: abre `base_clonada_twr_piso3.blend` (sin modificar los 41 objetos base), construye la **Cabina Dual TWR (`MODO REAL ↔ MODO SIMULADOR 360°`)**, alternable mediante `set_modo_simulador(scene, bool)` y `scene["twr_modo_simulador"]`:
    - **Consola en "U" pegada a muros N/O/E:** holgura técnica `4 cm` (`max_Y = 32.1800 m <= 32.20 m`), **3 monitores Dell 24" S2421HN instanciados** con capturas reales SVBC en el LCD (Radar, ATM, AWOS), **2 monitores Dell 24" 16:9 colgados del techo** sobre soporte VESA dual-tubo, **2 juegos de teclado/ratón**, **2 micrófonos Blue Yeti negro mate** (malla ligera optimizada), **2 headsets sobre soporte**, **2 consolas táctiles VCCS sobre iPad**, **teléfono VoIP Yealink T58 Pro**, **2 torres PC corporativas bajo consola** y cartelera Este reubicada/poblada.
    - **Sillas ergonómicas ATC de BlenderKit:** `Modern Chair` (`bk_atc_chair_b36.glb`) con **aro reposapiés cromado de dibujo** integrado e **instancing obligatorio** (`M2_Silla_ATC_1.data is M2_Silla_ATC_2.data`).
    - **Sistema dual motorizado 360° vertical exacto a plomo (`90°`) en 3 subcolecciones anidadas** dentro de `M2_TWR_Interior_Realista` (conservando estrictamente 3 colecciones raíz para append limpio en `M1`):
      - `M2_Sim_Hardware_Fijo`: cajones perimetrales superiores verticales (`Z[15.812, 15.878]`), **5 rieles guía verticales**, panel de control dual `MODO REAL / MODO SIMULADOR` y **3 proyectores Epson EB-810E instanciados** (`0.695×0.341×0.156 m`, óptica UST perpendicular a `34–38 cm` de pantalla para proyección sin distorsión óptica, bahía trasera de puertos I/O + cable umbilical, soporte spider de 4 brazos, altura libre `> 2.40 m`; puente HUD en `Y = 31.02` sin obstruir haces).
      - `M2_Sim_Estado_REAL`: barras inferiores recogidas bajo los cajones (cristales 360° despejados) y **3 sillas replegables de evaluadores** instanciadas y **plegadas** contra el muro Sur.
      - `M2_Sim_Estado_SIMULADOR`: **3 pantallas frontales verticales `270°`** (cara interior ALR fotográfica emisiva `1.35` con normales verificadas hacia el interior `(+1,0,0)/(0,-1,0)/(-1,0,0)` + cara exterior blackout opaco `6 mm`), **persiana blackout Sur vertical `100%` opaca**, **estor blackout de mirilla y blackout sobrepuerta con faldón superior y aletas laterales anti-filtración**, **3 ópticas láser UST encendidas**, plafones LED/luces de techo atenuados y **3 sillas replegables de evaluadores desplegadas** mirando hacia `+Y`.
    - **Métricas y validación (14/14 PASS):** **72 mallas interiores** (`627,470` polígonos), **138 materiales PBR M2**, **178/178 imágenes empaquetadas** (`145` imágenes interiores `<= 2048 px`, deduplicadas por SHA-256, **`12/12` grupos instanciados**, `0 SUBSURF > 1`), `0` colisiones BVH (22 mallas de envolvente y 87 pares críticos), contacto al ras `±4 mm` en **23/23 props** y altura libre `> 2.40 m` en **3/3 EB-810E**. Escena guardada en **Cycles 1920×1080@100%, 64 spp, adaptive 0.03, OIDN** y empaquetada (`pack_all()` + `compress=True`) en `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend` (**`146.21 MB`**). **Por defecto NO renderiza Cycles en CPU.**
    - **Nota exterior SO:** el cable diagonal oscuro visible en la esquina SO pertenece al objeto base de solo lectura **`TWR_Antenas_Guayas`** (se conservó intacto junto con los 41 objetos base clonados).
  - `verificar_empalme_m2.py`: verifica de forma independiente el `.blend` guardado (`1920x1080@100%`, 3 colecciones raíz + 3 subcolecciones `M2_Sim_*`, **`178/178` imágenes empaquetadas**, `twr_modo_simulador=False` por defecto) y simula un `append` limpio de `M2_TWR_Interior_Realista` (`72/72` mallas interiores, `138/138` materiales, `22/22` texturas) y `M2_TWR_Iluminacion_y_Camaras` (`18/18` cámaras/luces) en una escena vacía en `(0, 0, 0)` para `M1` (`X[-5.134, -1.072], Y[28.367, 32.278], Z[13.181, 15.879]`, **5/5 PASS**).
  - `qa_render_m2.py`: script QA multi-cámara dual compatible con **Celda 5 (`SCRIPT_MODULO`)**, **Celda 6 (Cola Automática / Granja GPU)** de `colab/render_por_modulo.ipynb` y **modo CPU nocturno local en memoria** (`--cpu-nocturno`, `--cpu-final`, `--view <1..10>` sin degradar el `.blend`). Reutiliza `configure_cycles_auto()`, añade salvaguarda persistente `_m2_render_safeguard` (`OPENIMAGEDENOISE`, `use_persistent_data=False`), oculta **35 objetos de techo** solo en `02_real_cenital_planta_sin_techo.png` (incluyendo `M2_Techo_Monitor_Izq/Der` y `M2_Sim_Barras_Recogidas_360`) y renderiza **10 cámaras duales** (`01`..`06` REAL + `07`..`10` SIMULADOR) generando `qa_render_summary.json` en `renders/trabajo/M2_qa/`.
- **Entregable `.blend` (Google Drive):** `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend` — Drive ID **`1MaIZ-N_-R039mDjBgqvmzZUjy263rqeD`**, **`146.21 MB`** (`153,314,423` bytes), MD5 **`65187515836cba75c7aa2b35bf538ee0`**.
- **Renders QA (Granja GPU Colab Tesla T4 OPTIX):** `renders/trabajo/M2_qa/` (`01`..`10`, 1920×1080@64 spp, aprobado **10/10** en **`m2_iter_09`** en **`427.88 s`**) + `qa_render_summary.json`.
- **Colecciones permitidas:** `M2_Base_Clonada_Fachada360_Piso3_TWR`, `M2_TWR_Interior_Realista` (subcolecciones `M2_Sim_Hardware_Fijo`, `M2_Sim_Estado_REAL`, `M2_Sim_Estado_SIMULADOR`), `M2_TWR_Iluminacion_y_Camaras`.

## Política de renderizado (obligatoria)

- **NUNCA degradar texturas, mallas ni materiales guardados dentro del `.blend` entregable.**
- En la VM se ejecutan generación/descarga de assets, ensamblaje headless, validaciones geométricas/empalme y `--dry-run`.
- Los renders QA finales en Full HD (`1920×1080@64 spp`, `RGB_ALBEDO_NORMAL`) se ejecutan en **Google Colab con GPU** (Celda 5 manual o Celda 6 cola automática `render_request.json` → `render_done.json`).
- Si no hay worker Colab disponible (modo nocturno autónomo), `qa_render_m2.py` soporta **renders QA CPU seguros en memoria** sin tocar el `.blend`: `--cpu-nocturno` (`960×540`, `24 spp`, `noise 0.05`, `RGB_ALBEDO`), `--cpu-final` (`1280×720`, `32 spp`, `noise 0.05`, `RGB_ALBEDO`) y `--view <1..10>` (1 cámara por subproceso Blender, `use_persistent_data=False`).

## Ejecución reproducible

```bash
# 1. Generar las 22 texturas activas PBR, panorámica fotográfica 270° y pantallas LCD 16:9 SVBC (VM)
python3 scripts/modulos/m2_torre_control_twr/generar_texturas_twr_m2.py

# 2. Descargar 15 modelos 3D reales (8 BlenderKit + biblioteca/Poly Haven) y 5 packs PBR CC0 1K/2K (VM)
python3 scripts/modulos/m2_torre_control_twr/descargar_assets_m2.py

# 3. Construir, deduplicar, validar 14 invariantes y empaquetar en 1080p nativo Cycles (headless, sin render CPU)
blender -b --python-exit-code 1 --python scripts/modulos/m2_torre_control_twr/construir_twr_m2.py

# 4. Verificar empaquetado 100% (178/178) y append limpio para M1 en (0, 0, 0)
blender -b --python-exit-code 1 --python scripts/modulos/m2_torre_control_twr/verificar_empalme_m2.py

# 5. Verificar las 10 cámaras duales y lista de 35 objetos de techo sin renderizar (dry-run en VM)
blender -b escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend \
    --python-exit-code 1 --python scripts/modulos/m2_torre_control_twr/qa_render_m2.py -- --dry-run

# 6. (Opcional nocturno sin Colab) Renderizar 1 vista en CPU en memoria sin degradar el .blend
blender -b escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend \
    --python-exit-code 1 --python scripts/modulos/m2_torre_control_twr/qa_render_m2.py -- --cpu-nocturno --view 7
```

## Render QA en Google Colab (Celda 5 / Celda 6 Granja GPU)

En `Planos IUAC/colab/render_por_modulo.ipynb`:
1. Ejecuta **Celda 1** (GPU + Drive) y **Celda 2** (Blender 3.6.23 LTS).
2. En **Celda 5 (QA Multi-Cámara)** o **Celda 6 (Cola Automática `render_request.json` → `render_done.json`)** usa:
   - `MODULO_QA = "M2"`
   - `QA_MODO = "SCRIPT_MODULO"` (alterna automáticamente `REAL` en `01`..`06` y `SIMULADOR` en `07`..`10`, y oculta 35 objetos de techo en `02_real_cenital_planta_sin_techo.png`)
   - `QA_RES_PRESET = "Escena nativa (0x0)"`, `QA_RES_PERCENT = 100`, `QA_SAMPLES = 64`, `NOISE_THRESHOLD = 0.03`.
3. Al finalizar las rondas (`m2_iter_01..09` aprobadas), desconecta y elimina el entorno de ejecución de Colab.
