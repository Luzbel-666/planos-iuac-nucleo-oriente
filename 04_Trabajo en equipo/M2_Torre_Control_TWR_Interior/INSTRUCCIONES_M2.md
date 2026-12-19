# Módulo M2 — Interior Realista de la Torre de Control (Cabina TWR · Piso 3)

## 1. Objetivo
Modelar de manera **fotorrealista, detallada y fiel a fotos/planos** todo el interior de la **Cabina de la Torre de Control (TWR — Piso 3)** en coordenadas **exactas de `escena_fachada_360.blend`**, de modo que se integre en **`M1`** con transformación `(0, 0, 0)` sin colisionar con la envolvente ni los ventanales inclinados.

---

## 2. Propiedad Exclusiva y Ramas
- **Rama Git:** `mod/m2-torre-control-twr`
- **Scripts (GitHub):** `scripts/modulos/m2_torre_control_twr/`
- **Textures / Models (Drive):** `escenas/assets/textures/m2_twr/` · `escenas/assets/models/m2_twr/`
- **Entregable `.blend` (Drive):** `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend`
- **Renders QA (Drive):** `renders/trabajo/M2_qa/`
- **Colecciones propias permitidas:** `M2_TWR_Interior_Realista`, `M2_TWR_Iluminacion_y_Camaras`

### Archivos y Fotos de SOLO LECTURA (NO modificar)
- `01_Entregables y Finales/Planos_IUAC_Piso3.pdf`
- `03_Recursos y Scripts/Scripts/exportar_lamina_piso3.py`
- `escenas/escena_fachada_360.blend` *(solo lectura para usar la envolvente/cristales como referencia visual en QA)*
- `Banco de Fotos/Zona Torre De control/Nuevas Tomas - Torre de Control Antigua/02_Interior_Cabina_y_Pasarela_TWR_Antigua/` (**38 fotos reales**)
- `Banco de Fotos/Zona Torre De control/Nuevas Tomas - Torre de Control Antigua/01_Exterior_y_Escalera_Metalica_Roja/` (**71 fotos reales**)
- `Banco de Fotos/Videos por Zona/VID02_Planta_Alta_Pasillo_Escalera_Ojo_de_Buey_y_Torre_Antigua_Cabina_TWR.mp4`
- `04_Trabajo en equipo/empalme_maestro.json`

---

## 3. Volumen Exacto de la Cabina (Coords Fachada 360)

> [!WARNING]
> **Bug conocido en el placeholder antiguo:** en `scripts/construir_fachada_360.py`, `Tmp_TWR_Consola_Principal` estaba colocada en `Y = [32.00, 33.00]`, **sobresaliendo fuera del muro Norte (`Y = 32.50`)**. NO copies esas coordenadas.

Respeta estrictamente la envolvente interna verificada en `empalme_maestro.json`:

| Cota / Dimensión | Valor exacto (m) | Nota |
| :--- | :--- | :--- |
| Exterior X | `[-5.25, -0.85]` | Ancho exterior `4.40 m` |
| Exterior Y | `[28.15, 32.50]` | Largo exterior `4.35 m` |
| Espesor muro base | `0.22 m` | Hasta `Z = 14.15 m` |
| **Interior libre X** | **`[-5.03, -1.07]`** | **Ancho útil `3.96 m`** |
| **Interior libre Y** | **`[-]` → `[28.37, 32.28]`** | **Largo útil `3.91 m`** |
| Losa pasarela exterior | `Z = 13.10` | Exterior |
| **Piso interior terminado** | **`Z = 13.18`** | Nivel `0` de todo el mobiliario |
| Tope antepecho interior | `Z = 14.15` | Debajo del vidrio inclinado |
| **Techo interior** | **`Z = 15.88`** | Tope de luminarias/equipos techo |
| Tope vidrio inclinado | `Z = 16.00` | `flare = 0.46 m` hacia afuera desde `Z=14.15` |
| Puerta de acceso (muro Oeste) | `X = -5.25`, `Y = [28.39, 29.19]`, `Z = [13.10, 15.20]` | **Mantener despejado el paso interior** |

---

## 4. Qué Debe Incluir el Interior Realista
Basado en las **38 fotos** de `02_Interior_Cabina_y_Pasarela_TWR_Antigua/` + `Planos_IUAC_Piso3.pdf`:
- Piso técnico / acabado realista según fotos (zócalo/rodapié perimetral, juntas, desgaste realista).
- Consola principal ATC orientada hacia el lado de pistas (`+Y` Airside) respetando estrictamente `Y <= 32.20` (sin tocar el vidrio ni el antepecho).
- Bahías de flight strips (tiras de progreso), consolas de comunicaciones VHF, micrófonos/headsets, teclados, monitores radar/meteorología con texturas emisivas nítidas (`Non-Color` en roughness/normal, `sRGB` en pantallas/albedo).
- Sillas ergonómicas 24h de controlador bien proporcionadas y ubicadas con holgura de circulación desde la puerta Oeste.
- Equipos auxiliares reales visibles en las fotos: paneles eléctricos, radios, relojes UTC/local, extintor, aire acondicionado/ductos, cortinas enrollables/parasoles si aparecen, luminarias de techo y acabados del plafón (`Z <= 15.88`).
- Validar que **ningún vértice** de `M2_TWR_Interior_Realista` salga del volumen libre `X[-5.03, -1.07]`, `Y[28.37, 32.28]` (debajo de `Z=14.15`) ni atraviese el vidrio inclinado o la puerta Oeste.

---

## 5. Entregables y Criterios de QA
1. Script reproducible en `scripts/modulos/m2_torre_control_twr/construir_twr_m2.py` usando `scripts/modulos/_common.py` (Blender **3.6.23 LTS**).
2. Texturas propias en `escenas/assets/textures/m2_twr/` (y empaquetadas con `pack_all`).
3. Archivo empaquetado: `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend`.
   - Mantener **separadas** las colecciones `M2_TWR_Interior_Realista` y `M2_TWR_Iluminacion_y_Camaras` para poder hacer *append* limpio en `M1` sin duplicar la envolvente exterior.
4. Mínimo 6 renders QA en `renders/trabajo/M2_qa/` (esquina acceso puerta mirando a consola +Y, vista cenital sin techo, detalle de consola/pantallas/radios, vista exterior a través de los cristales inclinados confirmando que nada sobresale, e iluminación diurna + nocturna opcional).

---

## 6. Prompt listo para pegar en Antigravity

```text
Trabaja en el módulo M2 del proyecto Planos IUAC.
1. Asegúrate de estar en la rama Git `mod/m2-torre-control-twr`.
2. Lee primero `04_Trabajo en equipo/README_EQUIPO.md`, `04_Trabajo en equipo/empalme_maestro.json` y `04_Trabajo en equipo/M2_Torre_Control_TWR_Interior/INSTRUCCIONES_M2.md`.
3. Inspecciona visualmente las referencias en `Banco de Fotos/Zona Torre De control/Nuevas Tomas - Torre de Control Antigua/02_Interior_Cabina_y_Pasarela_TWR_Antigua/`, `01_Entregables y Finales/Planos_IUAC_Piso3.pdf` y `03_Recursos y Scripts/Scripts/exportar_lamina_piso3.py`.
4. Usa estrictamente Blender 3.6.23 LTS y `scripts/modulos/_common.py`. NO modifiques `escenas/escena_fachada_360.blend` ni scripts legacy fuera de `scripts/modulos/m2_torre_control_twr/`.
5. Construye el interior realista de la Cabina TWR dentro de la colección `M2_TWR_Interior_Realista` en coordenadas EXACTAS de Fachada 360: interior libre X[-5.03, -1.07], Y[28.37, 32.28], piso Z=13.18, antepecho top Z=14.15, techo interior Z=15.88, respetando la puerta Oeste (X=-5.25, Y[28.39, 29.19]). OJO: ignora el bug de `Tmp_TWR_Consola_Principal` en Y=32..33.
6. Valida por script que ningún objeto invada los muros ni la puerta, guarda `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend` con `pack_all()` + `compress=True`, genera mínimo 6 renders QA en `renders/trabajo/M2_qa/` (puedes apoyarte en `colab/render_por_modulo.ipynb`), actualiza `04_Trabajo en equipo/estado_modulos.json`, y haz commit/push únicamente en `mod/m2-torre-control-twr`.
```
