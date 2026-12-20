# Reporte de Auditoría del Cascarón Clonado — Módulo M2 (Cabina TWR · Piso 3)

**Fecha:** 2026-12-19  
**Rama Git:** `mod/m2-torre-control-twr`  
**Escena auditada (solo lectura):** `escenas/trabajo/M2_torre_control_twr/base_clonada_twr_piso3.blend` (80.18 MB, generado por `extraer_base_twr_m2.py` desde `escena_fachada_360.blend`)  
**Blender utilizado:** `3.6.23 LTS`  
**Fuentes de contraste:** `01_Entregables y Finales/Planos_IUAC_Piso3.pdf`, `03_Recursos y Scripts/Scripts/exportar_lamina_piso3.py`, foto exterior real de referencia (`05d5be34-...jpg`), 22 tomas representativas de `01_Exterior_y_Escalera_Metalica_Roja/` y las 38 tomas de `02_Interior_Cabina_y_Pasarela_TWR_Antigua/`.

---

## 1. Resumen Ejecutivo

- Se verificaron los **41 objetos reales** (`Piso3_*` y `TWR_*`) dentro de la colección `M2_Base_Clonada_Fachada360_Piso3_TWR`, con **0 objetos `Tmp_TWR_*`** presentes y `M2_TWR_Interior_Realista` inicialmente vacía.
- **No se modificó ninguno de los 41 objetos base** para garantizar el encaje exacto 1:1 en origen `(0, 0, 0)` dentro de `M1` y `escena_fachada_360.blend`.
- El entorno de mundo `World_Fachada_SVBC_Dia` conserva el HDRI empaquetado `kloofendal_48d_partly_cloudy_puresky_2k.exr` (`2048×1024`, Linear, intensidades `1.15 / 0.78`).
- Las proporciones exteriores, el barandal perimetral, la escalera metálica Este, la puerta Oeste, el ángulo de inclinación de los cristales 360°, la cornisa roja, la escalera marinera y los mástiles/antenas coinciden fielmente con el plano 2D y las fotografías reales.

---

## 2. Tabla de Verificación Métrica (Clon 3D vs. `Planos_IUAC_Piso3.pdf` vs. Fotos Reales)

| Elemento | Geometría en `base_clonada_twr_piso3.blend` | `Planos_IUAC_Piso3.pdf` | Contraste Fotográfico | Estado |
| :--- | :--- | :--- | :--- | :--- |
| **Pasarela exterior** (`Piso3_Pasarela_Losa` + `_Tope`) | `6.40 × 7.30 m` · `X[-6.20, 0.20]`, `Y[26.00, 33.30]` · tope `Z = 13.10 m` | `6.40 × 7.30 m` | Coincide en proporción y vuelo sobre fuste azul | ✅ OK 1:1 |
| **Terraza Sur** (`Piso3_Terraza_Sur`) | `6.40 × 2.60 m` · `X[-6.20, 0.20]`, `Y[23.40, 26.00]` · tope `Z = 11.80 m` | `6.40 × 2.60 m` (+ `1.00 m` escalera = `10.90 m`) | Manto impermeabilizado rojo terracota fiel a tomas `014..025` | ✅ OK 1:1 |
| **Cabina exterior** (`TWR_Base_*`) | `4.40 × 4.35 m` (`19.14 m²`) · `X[-5.25, -0.85]`, `Y[28.15, 32.50]` · muro `0.22 m` | `4.40 × 4.35 m` (`19.14 m²`) | Estuco azul rústico fiel a foto real exterior (`05d5be34`) y `001..013` | ✅ OK 1:1 |
| **Márgenes de pasarela** | `O = 0.95 m` · `E = 1.05 m` · `S = 2.15 m` · `N = 0.80 m` | `O = 0.95` · `E = 1.05` · `S = 2.15` · `N = 0.80 m` | Coincide con circulación perimetral real | ✅ OK 1:1 |
| **Puerta de acceso Oeste** (`TWR_Puerta_*`) | Vano `0.80 m` · `X = -5.25`, `Y[28.39, 29.19]`, `Z[13.10, 15.20]` · hoja blanca con mirilla | Referencia `0.90 m` | Validada por coordinación (`0.80 m` definitiva) | ✅ **Validada OK (sin cambios)** |
| **Escalera Terraza→Pasarela** (`Piso3_Escalera_Metalica`) | `1.05 × 1.10 m`, 6 peldaños · `X[-1.65, -0.60]`, `Y[24.90, 26.00]` (lado Este) | `1.05 × 1.10 m`, 6 peldaños (lado Este) | Coincide 1:1 con fotos reales `014`, `031`, `035` y foto exterior | ✅ **Alineada 1:1 (sin cambios)** |
| **Piso y techo interior** (`TWR_Piso_Interior`, `TWR_Techo_Interior`) | Piso `Z = 13.18 m` · techo interior `Z = 15.88 m` · altura libre `2.70 m` | N/A (planta 2D) | Proporción vertical fiel a las 38 tomas `001..038` | ✅ OK |
| **Antepecho y cristales inclinados 360°** (`TWR_Cristales_Inclinados_360`, `TWR_Carpinteria_Roja`) | Antepecho top `Z = 14.15 m` · vidrio `Z = 14.15..16.00 m` (`h = 1.85 m`, `flare = 0.46 m`, inclinación `13.96°`) · 3 paños Sur/Norte × 4 paños Este/Oeste | 3 paños Sur/Norte (con montantes) | Fiel a foto real exterior (`05d5be34`): inclinación, carpintería rojo óxido y división de paños | ✅ OK |
| **Cornisa superior** (`TWR_Cornisa_Roja`) | `Z = 16.00..16.55 m` (`h = 0.55 m`, `5.44 × 5.39 m`) | N/A | Perfil trapezoidal superior y remate rojo óxido fieles a foto real | ✅ OK |
| **Barandal pasarela** (`Piso3_Pasarela_Barandales`) | `h = 0.96 m` (`Z = 13.10..14.06 m`), 3 rieles horizontales rojo óxido | Perimetral | Coincide con las 3 barras horizontales y color rojo óxido en foto real exterior y tomas `031..071` | ✅ OK |
| **Escalera marinera y antenas** (`TWR_Escalera_Marinera`, `TWR_Antenas_*`, `TWR_Balizas_Obstruccion`) | Fachada Sur lado Este (`X[-1.70, -1.20]`, top `Z = 17.49 m`) y mástiles hasta `Z = 21.00 m` | N/A | Fieles a la silueta real de la torre antigua | ✅ OK |

---

## 3. Hallazgos de Acabados y Recomendaciones para Integración (`M1` / `construir_fachada_360.py`)

1. **Hallazgo 1 — Antepecho interior Sur faltante en el cascarón base:**
   - El clon cuenta con forros interiores blancos de `0.06 m` en Norte (`TWR_Interior_Antepecho_N`, `Y[32.22, 32.28]`), Este (`TWR_Interior_Antepecho_E`, `X[-1.13, -1.07]`) y Oeste-Norte (`TWR_Interior_Antepecho_O`, `X[-5.03, -4.97]`), pero **no tiene forro interior en el muro Sur**: `TWR_Base_Sur` expone estuco azul exterior hacia el interior de la cabina (visible en `base_cam_05_int_sw.png`).
   - **Resolución aplicada en M2 (sin tocar la colección base):** se añadió `M2_Antepecho_Interior_Sur` (`Y[28.372, 28.430]`, `Z[13.182, 14.168]`) y la repisa perimetral interior `M2_Repisa_Antepecho_360` dentro de `M2_TWR_Interior_Realista`. Recomendado replicar en `construir_fachada_360.py` si en el futuro se regenera el edificio.

2. **Hallazgo 2 — Volumen libre interior neto entre forros de 6 cm:**
   - El volumen estructural de contrato es `X[-5.03, -1.07]` (`3.96 m`) × `Y[28.37, 32.28]` (`3.91 m`).
   - Descontando los forros de `0.06 m` (`Z = 13.18..14.17 m`), la holgura neta despejada es **`X[-4.97, -1.13]` (`3.84 m`) × `Y[28.43, 32.22]` (`3.79 m`)**. Todo el mobiliario de M2 respeta esta cota neta para garantizar cero interpenetraciones con los forros blancos ni con los cristales inclinados.

3. **Hallazgo 3 — Textura de losa en pasarela (`Piso3_Pasarela_Losa_Tope`):**
   - En la foto real exterior (`05d5be34-...jpg`), la pasarela perimetral es losa de **concreto vaciado liso con juntas de dilatación cuadradas**, mientras que el clon hereda `Ext_Concreto_Patio_Terrazas_PBR` (patrón de adoquín tipo hueso).
   - Se conserva intacto en el clon para mantener paridad visual con `M1` / `escena_fachada_360.blend`; se sugiere evaluar su actualización a losa lisa en la integración final `M1`.

4. **Hallazgo 4 — Cámara base `CAM_M2_04_Pasarela_Barandal_Norte`:**
   - En `(-5.65, 32.90, 14.75)`, el montante rojo de la esquina NO bloquea el centro del encuadre. Se conserva intacta la cámara original del clon y se incorporan 7 cámaras QA despejadas (`CAM_M2_QA_01..07`) en `M2_TWR_Iluminacion_y_Camaras`.

5. **Hallazgo 5 — Elementos reales rescatados de las 38 fotos (`02_Interior_Cabina_y_Pasarela_TWR_Antigua/`):**
   - Las tomas reales muestran la cabina en desuso/deterioro con evidencia clara de sus acabados y equipos originales:
     - **Piso:** baldosa cerámica cuadrada clara (`~40×40 cm`) con juntas grises (tomas `016..038`).
     - **Techo:** plafón acústico modular blanco en retícula metálica (`~60×60 cm`, tomas `008..011`).
     - **Muros/tratamiento acústico:** corcho acústico granular marrón cálido (tomas `012..038`).
     - **Tablero eléctrico:** gabinete metálico industrial beige-gris de doble puerta sobre canaleta/zócalo técnico inferior (tomas `016..019`).
     - **Casillero de fichas de vuelo:** mueble modular de madera/laminado crema con matriz **`4 × 5` compartimentos/gavetas oscuras** junto a la salida Oeste (tomas `025..032`).
   - En **Fase 2** todos estos elementos se reconstruyen y restauran a estándar operativo limpio y fotorrealista, integrados con la consola ATC en forma de U de `Planos_IUAC_Piso3.pdf`.

---

## 4. Mapeo Exacto Plano 2D (`exportar_lamina_piso3.py`) → 3D Fachada 360

La transformación exacta de coordenadas locales de planta (`0..6.40 × 0..10.90 m`) a coordenadas mundiales de `escena_fachada_360.blend` es:

$$X_{3D} = x_{2D} - 6.20 \qquad Y_{3D} = y_{2D} + 22.40$$

| Elemento (Plano 2D) | Coordenadas 2D (`m`) | Coordenadas 3D M2 (`m`) | Verificación |
| :--- | :--- | :--- | :--- |
| Esquina SO Terraza Sur | `(0.00, 1.00)` | `(-6.20, 23.40)` | Coincide exacto con `Piso3_Terraza_Sur` |
| Pasarela perimetral | `x[0.00, 6.40]`, `y[3.60, 10.90]` | `X[-6.20, 0.20]`, `Y[26.00, 33.30]` | Coincide exacto con `Piso3_Pasarela_Losa` |
| Cabina exterior | `x[0.95, 5.35]`, `y[5.75, 10.10]` | `X[-5.25, -0.85]`, `Y[28.15, 32.50]` | Coincide exacto con `TWR_Base_*` |
| Escalera Terraza→Pasarela | `x[4.55, 5.60]`, `y[2.50, 3.60]` | `X[-1.65, -0.60]`, `Y[24.90, 26.00]` | Coincide exacto con `Piso3_Escalera_Metalica` |
| **Consola principal ATC (Norte)** | `x[1.50, 4.80]`, `y[8.75, 9.75]` | **`X[-4.70, -1.40]`, `Y[31.15, 32.15]`** | ✅ **`Y <= 32.20`** (sin invadir `TWR_Interior_Antepecho_N` en `32.22`) |
| Alas laterales VCCS (O y E) | `y[7.95, 8.75]` | `Y[30.35, 31.15]` | ✅ Puerta Oeste y circulación totalmente despejadas |

> [!NOTE]
> El placeholder legado `Tmp_TWR_Consola_Principal` en `construir_fachada_360.py` estaba ubicado en `Y[32.00, 33.00]`, atravesando el muro Norte (`Y = 32.50`). La consola de M2 queda estrictamente contenida en `Y <= 32.15`, corrigiendo el defecto por completo.
