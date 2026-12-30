# Validación Automática Red Vial SVBC / IUAC

- **Escena validada (solo lectura):** `C:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC\escenas\trabajo\00_realismo\render_pkg_t4\releases\10_MAESTRO_L10_5_GN_GALPONES_UNPACKED.blend`
- **Fecha / Tiempo:** `30.41 s`
- **VEREDICTO GLOBAL:** **`PASS`** (`8/8` Gates PASS)

## Resumen de los 8 Gates

| Gate | Estado | Detalle clave |
| :--- | :---: | :--- |
| Gate 1 — Error OSM `< 1.0 m` | **`PASS`** | Bloque 3 (`SEG-09C`): **`PASS`** |
| Gate 2 — Normales `-Z = 0.0 m²` | **`PASS`** | Global `0.0 m²` · Bloque 3: `0.0 m²` (`PASS`) |
| Gate 3 — Z-fighting `< 8 mm` | **`PASS`** | Global `0` pares · Bloque 3: `0` (`PASS`) |
| Gate 4 — Brechas `INT-01..08 <= 0.20 m` | **`PASS`** | `8/8` intersecciones PASS |
| Gate 5 — Colisiones BVH = `0` | **`PASS`** | Global `0` · Bloque 3: `0` (`PASS`) |
| Gate 6 — Flota `V01..V14` (`-Y`, der.) | **`PASS`** | `14/14` vehículos PASS |
| Gate 7 — Barreras `SEG-03` (`FP-04`) | **`PASS`** | `3/3` barreras intactas |
| Gate 8 — Inmutables `0.000 m` | **`PASS`** | Pistas, IUAC Root y Ortofotos `z18`/`z19` |

## Gate 1 — Detalle por Segmento

| ID | Nombre | Bloque 3 | Muestras | Media (m) | p95 (m) | Máx (m) | Estado |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `SEG-01` | Av. Aeropuerto Sur / Oeste Terminal | No | 107 | 0.011 | 0.0 | 1.0 | **`PASS`** |
| `SEG-02` | Distribuidor Oeste / Retorno | No | 17 | 0.0 | 0.0 | 0.0 | **`PASS`** |
| `SEG-03` | Acceso Frontal IUAC / BAER | No | 16 | 0.422 | 1.0 | 1.0 | **`PASS`** |
| `SEG-04` | Ramal Terminal NW (dual) | No | 88 | 0.041 | 0.0 | 1.375 | **`PASS`** |
| `SEG-05` | Av. Aeropuerto Central (4 carriles) | No | 162 | 0.115 | 0.25 | 1.625 | **`PASS`** |
| `SEG-06` | Av. Paparoni Norte | No | 227 | 0.501 | 0.625 | 0.625 | **`PASS`** |
| `SEG-06B` | SE Troncal NE | No | 182 | 0.012 | 0.0 | 1.75 | **`PASS`** |
| `SEG-09A` | Ramal SO | No | 81 | 0.0 | 0.0 | 0.0 | **`PASS`** |
| `SEG-09B` | Bulevar Este Aerocentro | No | 31 | 0.0 | 0.0 | 0.0 | **`PASS`** |
| `SEG-09C_CORR06` | Bloque 3: Loop Terminal SVBC | Sí | 244 | 0.056 | 0.25 | 1.375 | **`PASS`** |
| `SEG-09C_CORR07` | Bloque 3: Rama Este / E-W | Sí | 57 | 0.0 | 0.0 | 0.0 | **`PASS`** |
| `SEG-09C_CORR08` | Bloque 3: Vía SW SENIAT | Sí | 232 | 0.006 | 0.0 | 0.375 | **`PASS`** |
| `SEG-09C_CORR09` | Bloque 3: Galpones Este | Sí | 415 | 0.059 | 0.125 | 1.125 | **`PASS`** |

## Gate 6 — Flota Vehicular `V01..V14`

| ID | OSM | `(X, Y)` | `latR` (m) | `dAz` (°) | `wheel_z` | `z_ref` | `|dZ|` (m) | Estado |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `V01` | `412117873` | `(205.68, 80.98)` | `+1.65` | `+0.00` | `-0.0100` | `-0.0100` | `0.0000` | **`PASS`** |
| `V02` | `412115266` | `(322.98, 220.83)` | `+1.65` | `+0.00` | `-0.0041` | `-0.0100` | `0.0059` | **`PASS`** |
| `V03` | `124804654` | `(334.48, 283.36)` | `+1.65` | `-0.00` | `-0.0100` | `-0.0100` | `0.0000` | **`PASS`** |
| `V04` | `674809080` | `(347.56, 397.81)` | `+1.75` | `-0.00` | `-0.0100` | `-0.0100` | `0.0000` | **`PASS`** |
| `V05` | `129833498` | `(324.17, 591.88)` | `+1.75` | `-0.00` | `-0.0041` | `-0.0100` | `0.0059` | **`PASS`** |
| `V06` | `129833498` | `(301.03, 763.84)` | `+1.75` | `-0.00` | `-0.0100` | `-0.0100` | `0.0000` | **`PASS`** |
| `V07` | `129833474` | `(308.04, 792.66)` | `+1.75` | `-0.00` | `-0.0041` | `-0.0100` | `0.0059` | **`PASS`** |
| `V08` | `129833474` | `(328.22, 633.01)` | `+1.75` | `-0.00` | `-0.0043` | `-0.0100` | `0.0057` | **`PASS`** |
| `V09` | `965211705` | `(418.05, 438.03)` | `+1.75` | `-0.00` | `-0.0041` | `-0.0100` | `0.0059` | **`PASS`** |
| `V10` | `965211705` | `(565.25, 570.99)` | `+1.75` | `+0.00` | `-0.0041` | `-0.0100` | `0.0059` | **`PASS`** |
| `V11` | `965211706` | `(424.4, 427.17)` | `+1.75` | `-0.00` | `-0.0100` | `-0.0100` | `0.0000` | **`PASS`** |
| `V12` | `965211706` | `(522.59, 514.66)` | `+1.75` | `+0.00` | `-0.0041` | `-0.0100` | `0.0059` | **`PASS`** |
| `V13` | `412117884` | `(370.62, -71.69)` | `+1.85` | `+0.00` | `-0.0131` | `-0.0190` | `0.0059` | **`PASS`** |
| `V14` | `412117884` | `(335.48, 67.31)` | `+1.85` | `+0.00` | `-0.0190` | `-0.0190` | `0.0000` | **`PASS`** |

## Gate 4 — Intersecciones `INT-01..INT-08`

- `INT-01` (Distribuidor Oeste): `gap=0.0 m` → **`PASS`**
- `INT-02` (Acceso Frontal IUAC <-> Ramal NW): `gap=0.0 m` → **`PASS`**
- `INT-03` (Hub Ramal NW <-> Av. Aeropuerto / Orfa SO): `gap=0.0 m` → **`PASS`**
- `INT-04` (Plaza JAA (Calzada Sur <-> SE Troncal)): `gap=0.0 m` → **`PASS`**
- `INT-05` (Acceso Zona Deportiva <-> Estacionamiento): `gap=0.0 m` → **`PASS`**
- `INT-06` (Hangares Norte (Portón <-> Via NW)): `gap=0.0 m` → **`PASS`**
- `INT-07` (Ramal SO <-> Bulevar Aerocentro): `gap=0.0 m` → **`PASS`**
- `INT-08` (Calzada Norte <-> INTB_Av_Sur_Calzada): `gap=0.0 m` → **`PASS`**
