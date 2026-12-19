# Módulo M2 — Auditoría del Cascarón Clonado + Interior Realista Cabina TWR (Piso 3)

## 1. Objetivo (en 2 Fases)
El modelo estructural real de la **Torre de Control (Piso 3 + Cabina TWR + Pasarela con Barandal)** vive dentro de `escenas/escena_fachada_360.blend`. Por eso **ya se clonó y aisló** ese espacio exacto 1:1 en:

- **`escenas/trabajo/M2_torre_control_twr/base_clonada_twr_piso3.blend`** *(41 objetos reales `Piso3_*` y `TWR_*`, sin `Tmp_TWR_*`, generado por `scripts/modulos/m2_torre_control_twr/extraer_base_twr_m2.py`)*

El trabajo de **`M2`** se divide en 2 fases:
- **Fase 1 — Auditoría y ajuste del cascarón clonado (`M2_Base_Clonada_Fachada360_Piso3_TWR`):** verificar y, si corresponde, ajustar el rectángulo de la cabina (`4.40×4.35 m`), el espacio perimetral con barandal (`6.40×7.30 m`, `h=0.96 m`), la puerta Oeste y las alturas (`Z=13.10..16.55 m`) frente a `Planos_IUAC_Piso3.pdf` y las fotos reales.
- **Fase 2 — Modelado interior realista (`M2_TWR_Interior_Realista`):** construir todo el interior fotorrealista de la Cabina TWR dentro de `base_clonada_twr_piso3.blend` (en coordenadas exactas de Fachada 360 para encaje directo `(0, 0, 0)` en `M1`) y guardar en **`escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend`**.

---

## 2. Propiedad Exclusiva y Ramas
- **Rama Git:** `mod/m2-torre-control-twr`
- **Scripts (GitHub):** `scripts/modulos/m2_torre_control_twr/`
  - Ya incluido: `extraer_base_twr_m2.py` *(generador del clon `base_clonada_twr_piso3.blend`)*
- **Textures / Models (Drive):** `escenas/assets/textures/m2_twr/` · `escenas/assets/models/m2_twr/`
- **Base clonada lista para usar (Drive):** `escenas/trabajo/M2_torre_control_twr/base_clonada_twr_piso3.blend`
- **Entregable final `.blend` (Drive):** `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend`
- **Renders QA (Drive):** `renders/trabajo/M2_qa/`
- **Colecciones propias permitidas:** `M2_Base_Clonada_Fachada360_Piso3_TWR`, `M2_TWR_Interior_Realista`, `M2_TWR_Iluminacion_y_Camaras`

### Archivos y Fotos de SOLO LECTURA (NO modificar)
- `01_Entregables y Finales/Planos_IUAC_Piso3.pdf`
- `03_Recursos y Scripts/Scripts/exportar_lamina_piso3.py`
- `escenas/escena_fachada_360.blend` *(NO editar directamente; ya tienes tu clon aislado)*
- `Banco de Fotos/Zona Torre De control/Nuevas Tomas - Torre de Control Antigua/02_Interior_Cabina_y_Pasarela_TWR_Antigua/` (**38 fotos reales**)
- `Banco de Fotos/Zona Torre De control/Nuevas Tomas - Torre de Control Antigua/01_Exterior_y_Escalera_Metalica_Roja/` (**71 fotos reales**)
- `Banco de Fotos/Videos por Zona/VID02_Planta_Alta_Pasillo_Escalera_Ojo_de_Buey_y_Torre_Antigua_Cabina_TWR.mp4`
- `04_Trabajo en equipo/empalme_maestro.json`

---

## 3. Auditoría Métrica Inicial: Fachada 360 vs. `Planos_IUAC_Piso3.pdf`

| Elemento | En `escena_fachada_360.blend` (clon) | En `Planos_IUAC_Piso3.pdf` | Estado |
| :--- | :--- | :--- | :--- |
| Pasarela exterior (losa) | `6.40 × 7.30 m` (`X[-6.20, 0.20]`, `Y[26.00, 33.30]`) | `6.40 × 7.30 m` | ✅ Coincide 1:1 |
| Cabina exterior | `4.40 × 4.35 m` (`19.14 m²`, `X[-5.25, -0.85]`, `Y[28.15, 32.50]`) | `4.40 × 4.35 m` (`19.14 m²`) | ✅ Coincide 1:1 |
| Márgenes de pasarela | `O=0.95` · `E=1.05` · `S=2.15` · `N=0.80 m` | `O=0.95` · `E=1.05` · `S=2.15` · `N=0.80 m` | ✅ Coincide 1:1 |
| Terraza Sur | `6.40 × 2.60 m` (`Y[23.40, 26.00]`, `Z=11.80`) | `6.40 × 2.60 m` (+ `1.00 m` escalera = `10.90 m`) | ✅ Coincide |
| Barandal pasarela | `h = 0.96 m` (`Z=13.10..14.06`) | Perimetral | ⚠️ Validar visualmente en fotos |
| Altura libre interior | `2.70 m` (`Z=13.18..15.88`, antepecho `13.10..14.15`, vidrio `14.15..16.00`, cornisa `16.00..16.55`) | N/A (plano 2D) | ⚠️ Validar contra 38 fotos |
| **Vano puerta Oeste** | **`0.80 m`** (`Y[28.39, 29.19]`) | **`0.90 m`** | ⚠️ **Revisar en Fase 1** |
| **Escalera Terraza→Pasarela** | **`X[-1.65, -0.60]`** (6 peldaños, derecha según 71 fotos) | Centrada esquemática (`1.05×0.90 m`) | ⚠️ **Confirmar contra fotos** |

> [!WARNING]
> **Bug conocido en el placeholder antiguo (ya excluido del clon):** en `scripts/construir_fachada_360.py`, `Tmp_TWR_Consola_Principal` estaba colocada en `Y = [32.00, 33.00]`, sobresaliendo fuera del muro Norte (`Y = 32.50`). El clon `base_clonada_twr_piso3.blend` **NO** incluye ningún `Tmp_TWR_*`.

---

## 4. Qué Debe Incluir el Interior Realista (Fase 2)
Basado en las **38 fotos** de `02_Interior_Cabina_y_Pasarela_TWR_Antigua/` + `Planos_IUAC_Piso3.pdf`:
- Interior libre exacto: **`X[-5.03, -1.07]` (`3.96 m`) × `Y[28.37, 32.28]` (`3.91 m`)**, piso **`Z=13.18`**, techo **`Z=15.88`**, puerta Oeste despejada (`X=-5.25, Y[28.39, 29.19]`).
- Piso técnico realista con zócalos/juntas y desgaste natural.
- Consola principal ATC orientada hacia pistas (`+Y` Airside) respetando estrictamente `Y <= 32.20` (sin atravesar el vidrio inclinado ni el antepecho).
- Bahías de *flight strips*, paneles de comunicaciones VHF, micrófonos/headsets, teclados, monitores radar/meteorología con texturas emisivas nítidas (`sRGB` para albedo/pantallas, `Non-Color` para roughness/metallic/normal).
- Sillas ergonómicas 24h de controlador con holgura de circulación desde la puerta Oeste.
- Equipos auxiliares reales visibles en las fotos: paneles eléctricos, radios, relojes UTC/local, extintor, aire acondicionado/ductos, cortinas/parasoles, luminarias de techo y plafón (`Z <= 15.88`).

---

## 5. Entregables y Criterios de QA
1. **Fase 1:** `04_Trabajo en equipo/M2_Torre_Control_TWR_Interior/reporte_cascaron_m2.md` confirmando medidas y detallando **cualquier corrección** hecha a `M2_Base_Clonada_Fachada360_Piso3_TWR` (puerta, barandal, alturas) para que `M1` / `construir_fachada_360.py` puedan replicarla o sustituir esos 41 objetos al integrar.
2. **Fase 2:** Script reproducible `scripts/modulos/m2_torre_control_twr/construir_twr_m2.py` usando `scripts/modulos/_common.py` (Blender **3.6.23 LTS**).
3. Texturas propias en `escenas/assets/textures/m2_twr/` y archivo empaquetado (`pack_all` + `compress=True`):
   `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend`.
   - Mantener **separadas** `M2_Base_Clonada_Fachada360_Piso3_TWR`, `M2_TWR_Interior_Realista` y `M2_TWR_Iluminacion_y_Camaras`.
4. Mínimo 6 renders QA en `renders/trabajo/M2_qa/` (esquina puerta→consola `+Y`, cenital sin techo, detalle consola/radios, pasarela con barandal y vista exterior a través de los cristales inclinados confirmando que nada sobresale).
5. Actualizar `04_Trabajo en equipo/estado_modulos.json` y subir únicamente en `mod/m2-torre-control-twr`.

---

## 6. Prompt listo para pegar en Antigravity

```text
Trabaja en el módulo M2 del proyecto Planos IUAC.
1. Asegúrate de estar en la rama Git `mod/m2-torre-control-twr`.
2. Lee primero `04_Trabajo en equipo/README_EQUIPO.md`, `04_Trabajo en equipo/empalme_maestro.json` y `04_Trabajo en equipo/M2_Torre_Control_TWR_Interior/INSTRUCCIONES_M2.md`.
3. Ya tienes listo el clon aislado del Piso 3 / Cabina TWR (41 objetos reales de Fachada 360, sin `Tmp_TWR_*`): `escenas/trabajo/M2_torre_control_twr/base_clonada_twr_piso3.blend` (generado por `scripts/modulos/m2_torre_control_twr/extraer_base_twr_m2.py`). NO modifiques `escenas/escena_fachada_360.blend` ni scripts legacy fuera de `scripts/modulos/m2_torre_control_twr/`.
4. FASE 1 (Auditoría del cascarón): inspecciona `base_clonada_twr_piso3.blend` junto con `01_Entregables y Finales/Planos_IUAC_Piso3.pdf`, `03_Recursos y Scripts/Scripts/exportar_lamina_piso3.py` y las fotos en `Banco de Fotos/Zona Torre De control/Nuevas Tomas - Torre de Control Antigua/`. Verifica y ajusta dentro de `M2_Base_Clonada_Fachada360_Piso3_TWR` cualquier discrepancia de medidas en el rectángulo `4.40x4.35 m`, la pasarela con barandal `6.40x7.30 m` (`h=0.96 m`), el vano de la puerta Oeste (`0.80 m` vs `0.90 m`), la escalera Terraza->Pasarela y las alturas (`Z=13.10..16.55 m`). Documenta todo en `04_Trabajo en equipo/M2_Torre_Control_TWR_Interior/reporte_cascaron_m2.md`.
5. FASE 2 (Interior realista): usando Blender 3.6.23 LTS y `scripts/modulos/_common.py`, abre `base_clonada_twr_piso3.blend` y modela el interior realista completo dentro de `M2_TWR_Interior_Realista` respetando `X[-5.03, -1.07]`, `Y[28.37, 32.28]`, piso `Z=13.18`, techo `Z=15.88` y la puerta Oeste despejada. Valida por script cero colisiones, guarda `escenas/trabajo/M2_torre_control_twr/escena_twr_interior_m2.blend` con `pack_all()` + `compress=True`, genera mínimo 6 renders QA en `renders/trabajo/M2_qa/` (o usa `colab/render_por_modulo.ipynb`), actualiza `04_Trabajo en equipo/estado_modulos.json` y haz commit/push únicamente en `mod/m2-torre-control-twr`.
```
