# Módulo M1 — Ensamblaje Integral Edificio IUAC dentro de `escena_fachada_360.blend`

## 1. Objetivo
Ensamblar y reconciliar de manera fiel **Planta Baja Ala Este**, **Planta Alta** y **Piso 2 (Sala APP y Mirador)** dentro de la envolvente 360° de `escena_fachada_360.blend`, sin colisiones de muros, sin duplicación de elementos ni huecos abiertos, dejando limpio el espacio interior de la **Cabina TWR (Piso 3)** para el módulo **`M2`**.

---

## 2. Propiedad Exclusiva y Ramas
- **Rama Git:** `mod/m1-ensamblaje-edificio`
- **Scripts (GitHub):** `scripts/modulos/m1_ensamblaje_edificio/`
- **Textures / Models (Drive):** `escenas/assets/textures/m1_ensamblaje/` · `escenas/assets/models/m1_ensamblaje/`
- **Entregable `.blend` (Drive):** `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend`
- **Renders QA (Drive):** `renders/trabajo/M1_qa/`
- **Colecciones propias permitidas:** `M1_PB_Ala_Este_Integrada`, `M1_PA_Planta_Alta_Integrada`, `M1_Piso2_APP_Integrado`, `M1_Empalmes_y_Huecos`

### Archivos de SOLO LECTURA (NO modificar)
- `escenas/escena_fachada_360.blend`
- `escenas/escena_ala_este_planta_baja.blend`
- `escenas/planta_alta_colab.blend`
- `scripts/construir_fachada_360.py`, `scripts/interior_fachada_360.py`, `scripts/generar_planta_alta_3d.py`, `scripts/planta_alta_3d_spec.py`
- `01_Entregables y Finales/Planos_IUAC_Distribucion_General_RAO.pdf`
- `01_Entregables y Finales/Planos_IUAC_Planta_Alta_Recuperada.pdf`
- `01_Entregables y Finales/Planos_IUAC_Piso2.pdf`
- `03_Recursos y Scripts/Scripts/exportar_lamina_piso2.py`
- `03_Recursos y Scripts/Recursos/Investigacion_Fachada/especificacion_fachada_completa_iuac.json`
- `04_Trabajo en equipo/empalme_maestro.json`

---

## 3. Coordenadas y Alineaciones Clave (`empalme_maestro.json`)
- **Sistema de coordenadas:** Fachada 360 (`X=0, Y=0` unión Torre Cilíndrica de Vidrio y Ala Derecha IUAC; `Z=0.00` acera exterior).
  - `Y-`: frente Landside (estacionamiento, azimut `79.77°`).
  - `Y+`: Airside (plataforma/pista, azimut `259.77°`).
- **Planta Baja Ala Este (`escena_ala_este_planta_baja.blend`):**
  - Ya alineada **1:1** con `escena_fachada_360.blend`: `X[-3.00, 30.00]`, `Y[0.00, 37.00]`, `Z[-0.15, 4.30]`, delta `[0.0, 0.0, 0.0]`.
  - Ocultar `Tmp_Respaldo_Loggia_IUAC` y respaldos que tapen las ventanas del Ala Este en `07_Respaldo_Interior_Temporal`.
- **Planta Alta (`planta_alta_colab.blend`):**
  - Sistema local: `X[-20.00, 9.40]`, `Y[-8.00, 23.0933]`, `Z=0.00` (`PB_Z = -4.48`).
  - Transformación inicial de referencia a **auditar y ajustar métricamente**: `ΔX ≈ -6.0 m`, `ΔY ≈ +4.6 m`, `ΔZ = +4.61 m`, reconciliando sus muros y vanos con la colección `07b_Int_Recorrido_Aeropuerto` y la envolvente exterior de 36 vértices.
- **Piso 2 — Sala APP y Mirador:**
  - `INT-7` actual en `07b_Int_Recorrido_Aeropuerto`: `X[-5.80, -0.18]`, `Y[27.25, 33.10]`, `Z[8.06, 11.40]` + Mirador semicircular `Y[33.30, 38.00]`.
  - Completar y auditar contra `Planos_IUAC_Piso2.pdf` y `03_Recursos y Scripts/Scripts/exportar_lamina_piso2.py`.

## 4. Frontera Estricta con `M2` (Torre de Control TWR)
- **NO** modeles ni decores el interior de la Cabina TWR (`Z >= 13.10`, caja `X[-5.25, -0.85]`, `Y[28.15, 32.50]`).
- **SÍ** oculta o elimina en tu copia de trabajo `escena_edificio_completo_m1.blend` los objetos `Tmp_TWR_*` de `07_Respaldo_Interior_Temporal` (nota: `Tmp_TWR_Consola_Principal` incluso sobresale del muro norte en `Y=32.00..33.00`), dejando el interior limpio para encajar `M2` en `(0, 0, 0)`.
- **Nota de integración del cascarón Piso 3:** `M2` trabaja sobre un clon exacto de los 41 objetos `Piso3_*` / `TWR_*` (`escenas/trabajo/M2_torre_control_twr/base_clonada_twr_piso3.blend`). Si `M2` publica correcciones estructurales en `reporte_cascaron_m2.md` dentro de `M2_Base_Clonada_Fachada360_Piso3_TWR`, en la integración final esos objetos sustituyen a los `Piso3_*` / `TWR_*` actuales de `02_Ext_Torre_Vidrio_y_TWR`.

---

## 5. Entregables y Criterios de QA
1. Script reproducible en `scripts/modulos/m1_ensamblaje_edificio/ensamblar_m1.py` usando `scripts/modulos/_common.py` (Blender **3.6.23 LTS**).
2. Archivo empaquetado (`pack_all` + `orphans_purge` + `compress=True`): `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend`.
3. Mínimo 8 renders QA en `renders/trabajo/M1_qa/` cubriendo:
   - Corte transversal/isométrico sin techo mostrando PB + PA + Piso 2 encajados.
   - Unión de Escalera Principal curva con Vestíbulo PA.
   - Unión de Escalera Ojo de Buey con Piso 2 / Sala APP.
   - Fachada Landside y Airside verificando que ningún muro interior atraviese la piel exterior.
   - Vista del hueco limpio de Cabina TWR (sin `Tmp_TWR_*`).
4. Actualizar un informe corto `reporte_empalme_m1.md` en esta carpeta con los deltas exactos `(ΔX, ΔY, ΔZ)` aplicados a PA y Piso 2, y marcar el estado en `04_Trabajo en equipo/estado_modulos.json`.

---

## 6. Prompt listo para pegar en Antigravity

```text
Trabaja en el módulo M1 del proyecto Planos IUAC.
1. Asegúrate de estar en la rama Git `mod/m1-ensamblaje-edificio`.
2. Lee primero `04_Trabajo en equipo/README_EQUIPO.md`, `04_Trabajo en equipo/empalme_maestro.json` y `04_Trabajo en equipo/M1_Ensamblaje_Edificio_Fachada360/INSTRUCCIONES_M1.md`.
3. Usa estrictamente Blender 3.6.23 LTS y el helper `scripts/modulos/_common.py`.
4. NO modifiques ninguno de los 7 `.blend` raíz en `escenas/` ni los scripts legacy fuera de `scripts/modulos/m1_ensamblaje_edificio/`.
5. Audita geométricamente en modo headless las bboxes de `escena_fachada_360.blend`, `escena_ala_este_planta_baja.blend` y `planta_alta_colab.blend`, y diseña `scripts/modulos/m1_ensamblaje_edificio/ensamblar_m1.py` para ensamblar PB Ala Este, Planta Alta y Piso 2 APP dentro de una copia de `escena_fachada_360.blend`, eliminando/ocultando `Tmp_Respaldo_*` y `Tmp_TWR_*` (dejando libre el interior de Cabina TWR para M2), reconciliando duplicidades con `07b_Int_Recorrido_Aeropuerto`.
6. Guarda el resultado empaquetado en `escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend`, genera los renders QA en `renders/trabajo/M1_qa/` (o prepara el uso de `colab/render_por_modulo.ipynb`), documenta los deltas exactos en `04_Trabajo en equipo/M1_Ensamblaje_Edificio_Fachada360/reporte_empalme_m1.md`, y haz commit/push únicamente en la rama `mod/m1-ensamblaje-edificio`.
```
