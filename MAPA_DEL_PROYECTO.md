# Mapa del Proyecto — Nombres Claros de Planos IUAC

> **Importante:** Las carpetas técnicas internas (`M1..M6`, `INT_A`, `INT_B`, `INT_FINAL`) se conservan **intactas** para no romper ningún script ni agente activo. Esta guía y la carpeta **`01_Entregables y Finales/Escenas_3D_Nombres_Claros/`** te dan nombres humanos claros para saber exactamente qué es cada archivo y dónde editar cada cosa.

---

## 1. Tabla Oficial de Nombres Claros

### Módulos aislados (aquí SÍ se edita)

| # | Nombre claro | Código técnico | Archivo limpio | Qué contiene |
| :---: | --- | :---: | --- | --- |
| **01** | **Edificio IUAC — Fachada y Planta Alta** | `M1` | `01_Edificio_IUAC_Fachada_y_Planta_Alta.blend` | Fachada 360°, aulas Alfa..Eco, Jefatura, Coordinación, Depósitos, Baño PA, baño/mirador Piso 2. |
| **02** | **Edificio IUAC — Planta Baja RAO** | `M6` | `02_Edificio_IUAC_Planta_Baja_RAO.blend` | Recepción Principal, Dirección Académica, Pasillos 1 y 2, Licencias INAC, Cafetín, aulas y baños de Planta Baja. |
| **03** | **Simulador de Aproximación (APP · Piso 2)** | `M5` | `03_Simulador_Aproximacion_APP_Piso2.blend` | Sala APP/TRACON remodelada (sin ventana): 3 consolas radar, instructor, 3 sillas evaluadores, mapas TMA/AIP, TV 70", rack 42U y A/C. |
| **04** | **Torre de Control (TWR · Piso 3)** | `M2` | `04_Torre_de_Control_TWR_Piso3.blend` | Cabina dual **REAL / SIMULADOR 360°**: consolas ATC, 3 proyectores Epson EB-810E, persianas blackout, sillas evaluadores y equipos reales. |
| **05** | **Zona Deportiva y Comedor** | `M3` | `05_Zona_Deportiva_y_Comedor.blend` | Cancha FIBA, Comedor IUAC completo por dentro (salón, cocina, baños), estacionamiento, FoodKart y Plaza JAA. |
| **06** | **Aeropuerto SVBC (Pistas, Hangares y SENIAT)** | `M4` | `06_Aeropuerto_SVBC_Pistas_y_Hangares.blend` | Pistas `15/33` y `02/20`, plataformas, `HANAGARES_1/2`, aduana SENIAT con bandera Cloth, 18 aeronaves y 39 GSE. |

### Ensambles automáticos (NO se modelan interiores aquí)

| # | Nombre claro | Código técnico | Archivo limpio | Qué junta |
| :---: | --- | :---: | --- | --- |
| **07** | **ENSAMBLE — Edificio IUAC Completo** | `INT_A` | `07_ENSAMBLE_Edificio_IUAC_Completo.blend` | Une **`01 + 02 + 03 + 04`** en `(0, 0, 0)`. |
| **08** | **ENSAMBLE — Mapa Aeropuerto + Deportiva** | `INT_B` | `08_ENSAMBLE_Mapa_Aeropuerto_y_Deportiva.blend` | Une **`05 + 06`** calibrado satelitalmente (`99%`) + Av. Aeropuerto y Zona Este. |
| **09** | **MAESTRO FINAL — Aeropuerto SVBC + Edificio IUAC Completo** | `INT_FINAL` | `09_MAESTRO_Aeropuerto_SVBC_y_IUAC_Completo.blend` | Archivo maestro portátil final: inserta **`07`** dentro de **`08`**. |
| **09L** | **MAESTRO FINAL (Versión Liviana para Laptop)** | `INT_FINAL` | `09_MAESTRO_Aeropuerto_SVBC_y_IUAC_Liviano.blend` | Versión ligera enlazada para abrir fluido en laptops con gráfica integrada. |
| **02E** | **Edificio IUAC — Planta Baja RAO (Estándar Optimizado)** | `M6_ESTANDAR` | `02E_Edificio_IUAC_Planta_Baja_RAO_Estandar.blend` | `M6` optimizado con `estandarizar_blend_iuac.py` (`302.18 MB`, `-24.6%` disco, `-66.0%` VRAM, `0 SUBSURF>=2`). |
| **02B** | **Edificio IUAC — Planta Baja Ala Este (Modificada y Optimizada)** | `PB_ALA_ESTE_MODIFICADA` | `02B_Edificio_IUAC_Planta_Baja_Ala_Este_Modificada_Optimizada.blend` | Módulo aislado aprobado (`312.66 MB`, `-64.0%`, sin fachada fusionada): `+1.00 m` bloque Este/pasillos, Auditorio `Y≤34.75 m` (`80` sillas), Baño Norte `6.50×7.30 m`, puerta `INAC` `-1.08 m`, QA duchas/rodapiés/Z-fighting y validación T4 `Blender 4.5.9 + AgX`. |
| **09R** | **MAESTRO REALISMO — Aeropuerto SVBC + IUAC (50 km)** | `REALISMO_MAESTRO` | `09R_MAESTRO_REALISMO_SVBC_y_IUAC.blend` | **Nueva línea base oficial de realismo y QA** (`1,256.87 MB`, Estándar IUAC, Lookdev v1, grama 3D, topografía DEM + entorno 50 km, Hangares +20 aviones, auditoría PB/PA y Zona Deportiva Poly Haven 2K). |

### Línea base oficial de realismo (`09R`)

La escena **`09R`** (`escenas/trabajo/00_realismo/09_MAESTRO_REALISMO.blend`) es la nueva línea base oficial para QA visual, lookdev y futura generación de video (`09_MAESTRO_REALISMO_VIDEO.blend`). Todo el pipeline reproducible vive en `scripts/auditoria_peso_estandar.py`, `scripts/estandarizar_blend_iuac.py` y los 33 scripts idempotentes de `scripts/realismo/`. Para editar y guardar usa **Blender 3.6.23 LTS**; **Blender 4.5.9 LTS + AgX** se reserva para render en Colab.

---

## 2. Regla de oro: ¿Dónde corrijo cada cosa?

* **¿Detalle dentro de la Torre de Control?** → **04** (`M2`).
* **¿Detalle dentro del Simulador APP?** → **03** (`M5`).
* **¿Detalle en Planta Alta o Fachada?** → **01** (`M1`).
* **¿Detalle en Planta Baja (RAO)?** → **02** (`M6`).
* **¿Detalle en la Cancha o el Comedor?** → **05** (`M3`).
* **¿Detalle en Pistas, Hangares o SENIAT?** → **06** (`M4`).
* **¿Solo un desfase de encaje entre dos bloques (ej. árbol entrando a un edificio o borde de acera)?** → **08** (`INT_B`) o **09** (`INT_FINAL`).

Después de corregir un módulo aislado, solo se re-ejecuta el ensamble y hereda el cambio limpio sin perder nada.

---

## 3. Cómo actualizar la carpeta de nombres claros (1 comando)

```powershell
python scripts/publicar_entregables_limpios.py
```

El script lee `04_Trabajo en equipo/catalogo_nombres_claros.json` (solo lectura sobre `escenas/trabajo/`), copia de forma incremental los `.blend` actualizados a:

```text
G:\Mi unidad\Planos IUAC\01_Entregables y Finales\Escenas_3D_Nombres_Claros\
```

y genera automáticamente `LEEME_ESCENAS.md` con estado (`LISTO` / `EN CURSO`), peso en MB y fecha.

---

## 4. Nombres recomendados para tus chats en Antigravity

Puedes renombrar manualmente el título de cada conversación así:

1. `01 · Edificio IUAC — Fachada y Planta Alta` *(antes `M1`)*
2. `02 · Edificio IUAC — Planta Baja RAO` *(antes `M6`)*
3. `03 · Simulador de Aproximación (APP · Piso 2)` *(antes `M5`)*
4. `04 · Torre de Control (TWR · Piso 3)` *(antes `M2`)*
5. `05 · Zona Deportiva y Comedor` *(antes `M3`)*
6. `06 · Aeropuerto SVBC (Pistas, Hangares y SENIAT)` *(antes `M4`)*
7. `09 · MAESTRO FINAL — Aeropuerto + IUAC` *(antes `INT_FINAL` en `C`)*
