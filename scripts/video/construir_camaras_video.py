"""
scripts/video/construir_camaras_video.py

Inyecta los 2 recorridos de cámara (NO solapados) en `09_MAESTRO_VIDEO_T4.blend`:
  - VIDEO 1 — Institucional Corto (Frames 1..1560, 65 s @ 24 fps, 9 planos V1_S01..V1_S09)
  - VIDEO 2 — Walking-Drone / Walkthrough Completo (Frames 2001..6680, 3 min 15 s @ 24 fps, 6 capítulos)

Incluye:
  - Curvas NURBS suaves (`FOLLOW_PATH` + `TRACK_TO`) y `timeline_markers`.
  - Keyframes `CONSTANT` del toggle dual TWR (`M2_Sim_Estado_REAL`,
    `M2_Sim_Estado_SIMULADOR` a nivel de OBJETO — no de colección, pues
    `Collection.hide_render` no es animatable en Blender 3.6.23 — + las 4 luces
    `M2_Luz_*` + `LED_Techo_Cabina_TWR` Emission Strength) en los frames:
    `1` (REAL), `1140` (SIM), `1249` (REAL), `4681` (SIM), `5001` (REAL).
  - Apertura limpia por keyframes `CONSTANT` únicamente de las hojas de puerta
    atravesadas en Walkthrough (M5 D6 cerrada en APP y abierta en Mirador;
    Comedor `AccesoEste_Hoja_Norte_*`/`Sur_*`; Eco Este; Charlie/Alfa hojas).
  - Auditoría BVH automática (`video_paths_qa.json`).
  - Generación de 2 animatics rápidos (`BLENDER_WORKBENCH` vía `xvfb-run`,
    fallback automático Cycles CPU 480x270 4 spp) + 2 hojas de contacto PNG.

Uso:
  $HOME/.local/bin/blender -b escenas/trabajo/00_video_produccion/09_MAESTRO_VIDEO_T4.blend \
      --python-exit-code 1 --python scripts/video/construir_camaras_video.py -- --mode build
  xvfb-run -a $HOME/.local/bin/blender -b escenas/trabajo/00_video_produccion/09_MAESTRO_VIDEO_T4.blend \
      --python-exit-code 1 --python scripts/video/construir_camaras_video.py -- --mode animatics
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_video_produccion" / "09_MAESTRO_VIDEO_T4.blend"
DEFAULT_QA_JSON = PROJECT_ROOT / "escenas" / "trabajo" / "00_video_produccion" / "video_paths_qa.json"
DEFAULT_ANIMATICS_DIR = PROJECT_ROOT / "01_Entregables y Finales" / "Videos_Finales" / "animatics"

CAM_COL_ROOT = "09_VIDEO_Produccion_Camaras"
CAM_COL_V1 = "V1_Institucional"
CAM_COL_V2 = "V2_Walkthrough_Drone"


# ---------------------------------------------------------------------------
# Sub-modo Pillow (system python3) para crear las 2 hojas de contacto PNG
# ---------------------------------------------------------------------------
def run_contact_sheets_worker(manifest_path: Path) -> int:
    from PIL import Image, ImageDraw, ImageFont

    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    for sheet in data["sheets"]:
        tiles = sheet["tiles"]
        cols = int(sheet["cols"])
        rows = math.ceil(len(tiles) / cols)
        tw, th = int(sheet["tile_w"]), int(sheet["tile_h"])
        pad = 10
        header_h = 46
        canvas_w = cols * tw + (cols + 1) * pad
        canvas_h = header_h + rows * th + (rows + 1) * pad
        canvas = Image.new("RGB", (canvas_w, canvas_h), (14, 22, 36))
        draw = ImageDraw.Draw(canvas)

        try:
            f_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
            f_lbl = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
        except Exception:
            f_title = ImageFont.load_default()
            f_lbl = ImageFont.load_default()

        draw.text((pad, 10), sheet["title"], fill=(245, 248, 255), font=f_title)
        for i, tile in enumerate(tiles):
            r = i // cols
            c = i % cols
            x0 = pad + c * (tw + pad)
            y0 = header_h + pad + r * (th + pad)
            img_path = Path(tile["path"])
            if img_path.is_file() and img_path.stat().st_size > 0:
                with Image.open(img_path).convert("RGB") as im:
                    im = im.resize((tw, th), Image.Resampling.LANCZOS)
                    canvas.paste(im, (x0, y0))
            else:
                draw.rectangle([x0, y0, x0 + tw, y0 + th], fill=(50, 20, 20))
            # Franja superior con shot + frame
            label = f"F{tile['frame']:04d} · {tile['label']}"
            draw.rectangle([x0, y0, x0 + tw, y0 + 24], fill=(8, 16, 30))
            draw.text((x0 + 8, y0 + 4), label, fill=(240, 210, 110), font=f_lbl)

        out_path = Path(sheet["out_path"])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out_path, format="PNG")
        print(f"[contact_sheet] Guardada {out_path} ({len(tiles)} vistas)")
    return 0


# ---------------------------------------------------------------------------
# Definición declarativa de planos (coordenadas en frames W / B / D / C)
# ---------------------------------------------------------------------------
def build_shot_specs() -> list[dict[str, Any]]:
    # Cada punto es ("W"|"B"|"D"|"C", x, y, z)
    return [
        # ==================== VIDEO 1: INSTITUCIONAL (1..1560) ====================
        {
            "name": "V1_S01_Apertura_Aerea",
            "video": 1,
            "start": 1,
            "end": 168,
            "lens": 26.0,
            "kind": "ext",
            "label": "SVBC + IUAC Aéreo",
            "cam": [("W", 140.0, -180.0, 125.0), ("W", 106.0, -136.0, 88.0), ("W", 72.0, -92.0, 52.0)],
            "tgt": [("B", 0.0, 18.0, 8.0)],
        },
        {
            "name": "V1_S02_Aprox_AvAeropuerto",
            "video": 1,
            "start": 169,
            "end": 336,
            "lens": 24.0,
            "kind": "ext",
            "label": "Av. Aeropuerto / Fachada",
            "cam": [("W", 48.0, -62.0, 22.0), ("B", 10.0, -22.0, 6.5), ("B", 6.5, -10.5, 2.3)],
            "tgt": [("B", 4.5, 2.0, 2.2)],
        },
        {
            "name": "V1_S03_Recepcion_PB_RAO",
            "video": 1,
            "start": 337,
            "end": 528,
            "lens": 18.0,
            "kind": "int",
            "label": "Recepción PB RAO",
            # Despejado de Mesh_130 (X>=8.67), Mesh_454 (Y=4.92..5.07) y RecP_Estuco (Y=4.41)
            "cam": [("B", 5.30, 5.60, 1.65), ("B", 5.15, 8.80, 1.65), ("B", 5.10, 12.20, 1.65), ("B", 5.05, 15.40, 1.65)],
            "tgt": [("B", 5.20, 10.50, 1.55), ("B", 5.00, 15.80, 1.55), ("B", 6.50, 21.50, 1.55)],
        },
        {
            "name": "V1_S04_Planta_Alta_Pasillo",
            "video": 1,
            "start": 529,
            "end": 696,
            "lens": 20.0,
            "kind": "int",
            "label": "Planta Alta Pasillo",
            "cam": [("B", -7.50, 3.62, 6.00), ("B", -13.50, 3.62, 6.00), ("B", -19.50, 3.62, 6.00)],
            "tgt": [("B", -14.00, 3.62, 5.95), ("B", -23.50, 3.62, 5.95)],
        },
        {
            "name": "V1_S05_Piso2_Sim_APP",
            "video": 1,
            "start": 697,
            "end": 888,
            "lens": 18.0,
            "kind": "int",
            "label": "Piso 2 Simulador APP",
            "cam": [("B", -0.90, 28.00, 9.65), ("B", -2.40, 28.20, 9.65), ("B", -4.60, 28.60, 9.65)],
            "tgt": [("B", -3.40, 32.10, 9.25)],
        },
        {
            "name": "V1_S06_Piso2_Mirador",
            "video": 1,
            "start": 889,
            "end": 1032,
            "lens": 22.0,
            "kind": "ext",
            "label": "Mirador Panorámico",
            "cam": [("B", -2.90, 34.40, 9.65), ("B", -2.90, 35.80, 9.75)],
            "tgt": [("B", -28.0, 56.0, 7.0), ("B", -3.0, 78.0, 4.0), ("B", 34.0, 62.0, 6.0)],
        },
        {
            "name": "V1_S07_Torre_TWR_Climax",
            "video": 1,
            "start": 1033,
            "end": 1248,
            "lens": 17.0,
            "kind": "int",
            "label": "TWR REAL -> SIM 360°",
            "cam": [("B", -1.80, 28.90, 14.85), ("B", -3.05, 28.65, 14.82), ("B", -4.20, 28.90, 14.85)],
            "tgt": [("B", -3.05, 32.40, 14.55)],
        },
        {
            "name": "V1_S08_Zona_Deportiva_Comedor",
            "video": 1,
            "start": 1249,
            "end": 1416,
            "lens": 24.0,
            "kind": "ext",
            "label": "Zona Deportiva + Comedor",
            # Despejado del voladizo sur de la cancha (Y >= -14.84)
            "cam": [("D", -175.0, -20.0, 16.0), ("D", -115.0, -24.0, 12.0), ("D", -62.0, -20.0, 5.5)],
            "tgt": [("D", -125.0, 14.0, 3.0), ("D", -72.0, -2.0, 2.5), ("D", -55.0, -4.0, 2.5)],
        },
        {
            "name": "V1_S09_Cierre_Orbital",
            "video": 1,
            "start": 1417,
            "end": 1560,
            "lens": 26.0,
            "kind": "ext",
            "label": "Cierre Orbital SVBC",
            "cam": [("W", -120.0, -65.0, 38.0), ("W", -160.0, -88.0, 62.0), ("W", -190.0, -110.0, 88.0)],
            "tgt": [("W", 10.0, 60.0, 6.0)],
        },
        # ==================== VIDEO 2: WALKTHROUGH-DRONE (2001..6680) ====================
        # Cap 1 (2001..2840): PB RAO completo
        {
            "name": "V2_C1_S01_Loggia_Recepcion",
            "video": 2,
            "start": 2001,
            "end": 2210,
            "lens": 18.0,
            "kind": "int",
            "label": "Cap1 Loggia -> Recepción",
            # Entra centrado por IUAC_Puerta (X[7.76,9.44], Y=0.44), despejado de Mesh_130 (X>=8.67) y Mesh_454 (Y>=4.92)
            "cam": [("B", 8.15, -6.50, 1.65), ("B", 8.15, 0.44, 1.65), ("B", 8.15, 2.60, 1.65), ("B", 7.90, 4.10, 1.65)],
            "tgt": [("B", 8.10, 3.80, 1.70), ("B", 6.50, 4.55, 1.65), ("B", 5.50, 5.20, 1.60)],
        },
        {
            "name": "V2_C1_S02_Vestibulo_SegundaEnt",
            "video": 2,
            "start": 2211,
            "end": 2420,
            "lens": 18.0,
            "kind": "int",
            "label": "Cap1 CMA/Foxtrot -> 2da Ent",
            "cam": [("B", 5.60, 6.50, 1.65), ("B", 5.40, 10.50, 1.65), ("B", 5.40, 15.80, 1.65), ("B", 7.80, 15.95, 1.65), ("B", 10.20, 15.95, 1.65)],
            "tgt": [("B", 3.50, 10.00, 1.55), ("B", 3.50, 12.20, 1.55), ("B", 10.50, 15.95, 1.55), ("B", 16.00, 15.95, 1.55)],
        },
        {
            "name": "V2_C1_S03_PasilloCentral_Kilo",
            "video": 2,
            "start": 2421,
            "end": 2640,
            "lens": 18.0,
            "kind": "int",
            "label": "Cap1 HallSur/Golf/Coord/Kilo",
            "cam": [("B", 10.20, 15.95, 1.65), ("B", 13.50, 15.95, 1.65), ("B", 16.80, 15.55, 1.65), ("B", 20.40, 15.95, 1.65)],
            "tgt": [("B", 15.00, 12.50, 1.55), ("B", 18.50, 15.95, 1.55), ("B", 22.10, 17.60, 1.55)],
        },
        {
            "name": "V2_C1_S04_Auditorio",
            "video": 2,
            "start": 2641,
            "end": 2840,
            "lens": 18.0,
            "kind": "int",
            "label": "Cap1 Auditorio",
            # Recta limpia por el centro de la doble puerta (X=2.25, Y=29..29.82) antes de girar
            "cam": [("B", 2.25, 27.00, 1.65), ("B", 2.25, 29.40, 1.70), ("B", 2.25, 31.10, 1.78), ("B", 4.80, 32.80, 1.85), ("B", 9.20, 33.00, 1.85)],
            "tgt": [("B", 2.25, 32.00, 1.65), ("B", 10.00, 33.00, 1.75), ("B", 16.80, 33.00, 1.80)],
        },
        # Cap 2 (2841..3680): Planta Alta
        {
            "name": "V2_C2_S01_PA_PasilloPrincipal",
            "video": 2,
            "start": 2841,
            "end": 3020,
            "lens": 18.0,
            "kind": "int",
            "label": "Cap2 PA Pasillo Principal",
            "cam": [("B", -5.50, 3.50, 5.95), ("B", -12.60, 3.50, 5.95), ("B", -18.50, 3.50, 5.95)],
            "tgt": [("B", -15.00, 3.50, 5.90), ("B", -23.00, 3.50, 5.90)],
        },
        {
            "name": "V2_C2_S02_PA_Aula_Alfa",
            "video": 2,
            "start": 3021,
            "end": 3180,
            "lens": 18.0,
            "kind": "int",
            "label": "Cap2 PA Aula Alfa",
            # Centra en el vano AccesoAB (X=-12.82) y oculta hojas/carteles móviles durante 3021..3180
            "cam": [("B", -12.82, 2.85, 5.95), ("B", -12.82, 1.75, 5.95), ("B", -13.90, 1.70, 5.95), ("B", -15.50, 1.00, 5.95), ("B", -17.80, 0.45, 5.95)],
            "tgt": [("B", -12.90, 1.20, 5.85), ("B", -15.50, 1.20, 5.85), ("B", -18.20, 0.10, 5.75), ("B", -19.40, -0.40, 5.75)],
        },
        {
            "name": "V2_C2_S03_PA_Aula_Charlie",
            "video": 2,
            "start": 3181,
            "end": 3350,
            "lens": 18.0,
            "kind": "int",
            "label": "Cap2 PA Aula Charlie",
            "cam": [("B", -2.95, 3.80, 5.95), ("B", -2.95, 4.75, 5.95), ("B", -2.95, 5.70, 5.95), ("B", -0.80, 6.60, 5.95), ("B", 2.00, 6.60, 5.95)],
            "tgt": [("B", -2.50, 6.50, 5.85), ("B", 1.80, 6.70, 5.80), ("B", 4.10, 6.70, 5.75)],
        },
        {
            "name": "V2_C2_S04_PA_Pasillo12_Banca",
            "video": 2,
            "start": 3351,
            "end": 3520,
            "lens": 20.0,
            "kind": "int",
            "label": "Cap2 PA Pasillo12 y Banca",
            # Evita recorte de esquina NURBS sobre Int5A_P12_MuroO_S_Gris (X=-5.96) y MuroS_Gris (Y=23.62)
            "cam": [("B", -4.78, 8.50, 5.95), ("B", -4.78, 22.80, 5.95), ("B", -4.78, 24.55, 5.95), ("B", -6.40, 24.55, 5.95), ("B", -9.50, 24.50, 5.95)],
            "tgt": [("B", -4.78, 22.50, 5.90), ("B", -7.50, 24.55, 5.90), ("B", -14.00, 24.50, 5.90)],
        },
        {
            "name": "V2_C2_S05_PA_Aula_Eco",
            "video": 2,
            "start": 3521,
            "end": 3680,
            "lens": 18.0,
            "kind": "int",
            "label": "Cap2 PA Aula Eco",
            # Inicia dentro de Aula Eco y frena 1.45 m antes de Eco_MuroDiv_SegEnd (X=-13.2)
            "cam": [("B", -6.85, 29.00, 6.05), ("B", -8.30, 28.40, 6.05), ("B", -10.20, 27.95, 6.05), ("B", -11.75, 27.80, 6.05)],
            "tgt": [("B", -9.50, 28.60, 5.95), ("B", -12.40, 27.50, 5.90), ("B", -14.50, 26.80, 5.90)],
        },
        # Cap 3 (3681..4400): Piso 2 Simulador APP + Mirador Panorámico
        {
            "name": "V2_C3_S01_P2_APP_Interior",
            "video": 2,
            "start": 3681,
            "end": 4120,
            "lens": 18.0,
            "kind": "int",
            "label": "Cap3 Piso 2 APP Interior",
            "cam": [
                ("B", -1.10, 27.90, 9.68),
                ("B", -1.60, 30.20, 9.62),
                ("B", -3.20, 30.60, 9.58),
                ("B", -4.50, 29.20, 9.65),
                ("B", -2.80, 28.40, 9.68),
                ("B", -4.70, 31.20, 9.65),
            ],
            "tgt": [
                ("B", -2.20, 32.30, 9.20),
                ("B", -5.70, 30.50, 9.50),
                ("B", -3.50, 27.40, 9.50),
                ("B", -0.30, 29.80, 9.60),
                ("B", -4.90, 33.00, 9.50),
            ],
        },
        {
            "name": "V2_C3_S02_P2_Mirador_180",
            "video": 2,
            "start": 4121,
            "end": 4400,
            "lens": 22.0,
            "kind": "ext",
            "label": "Cap3 Mirador Paneo 180°",
            "cam": [("B", -4.90, 32.10, 9.65), ("B", -4.90, 34.80, 9.68), ("B", -2.90, 35.60, 9.75), ("B", -1.60, 35.60, 9.75)],
            "tgt": [("B", -4.90, 44.0, 9.50), ("B", -38.0, 50.0, 7.50), ("B", -3.0, 80.0, 4.00), ("B", 42.0, 58.0, 6.00)],
        },
        # Cap 4 (4401..5000): Piso 3 Torre TWR (REAL -> SIM)
        {
            "name": "V2_C4_S01_TWR_REAL",
            "video": 2,
            "start": 4401,
            "end": 4680,
            "lens": 17.5,
            "kind": "int",
            "label": "Cap4 TWR Modo Real",
            "cam": [("B", -4.40, 28.85, 14.82), ("B", -3.05, 28.70, 14.82), ("B", -1.60, 29.10, 14.85)],
            "tgt": [("B", -2.50, 33.50, 14.40), ("B", -4.20, 33.00, 14.40)],
        },
        {
            "name": "V2_C4_S02_TWR_SIMULADOR",
            "video": 2,
            "start": 4681,
            "end": 5000,
            "lens": 17.0,
            "kind": "int",
            "label": "Cap4 TWR Simulador 360°",
            "cam": [("B", -1.60, 29.10, 14.85), ("B", -3.05, 28.62, 14.82), ("B", -4.30, 29.20, 14.82)],
            "tgt": [("B", -4.80, 31.20, 14.70), ("B", -3.05, 32.20, 14.65), ("B", -1.30, 31.20, 14.70)],
        },
        # Cap 5 (5001..5720): Vuelo dron Airside SVBC
        {
            "name": "V2_C5_S01_Airside_Despegue",
            "video": 2,
            "start": 5001,
            "end": 5240,
            "lens": 24.0,
            "kind": "ext",
            "label": "Cap5 Despegue TWR / Plataforma",
            "cam": [("B", -3.0, 39.0, 17.5), ("B", -15.0, 68.0, 20.0), ("W", -15.0, 95.0, 22.0)],
            "tgt": [("B", -3.0, 20.0, 10.0), ("W", 30.0, 110.0, 4.0)],
        },
        {
            "name": "V2_C5_S02_Hangares2_SENIAT_Pistas",
            "video": 2,
            "start": 5241,
            "end": 5480,
            "lens": 24.0,
            "kind": "ext",
            "label": "Cap5 Hangares2 / SENIAT / Pistas",
            "cam": [("W", 55.0, -110.0, 24.0), ("W", 125.0, -210.0, 18.0), ("W", 145.0, -265.0, 24.0), ("W", 60.0, -180.0, 34.0)],
            "tgt": [("W", 195.0, -225.0, 5.0), ("W", 180.0, -220.0, 5.0), ("W", -180.0, -120.0, 2.0)],
        },
        {
            "name": "V2_C5_S03_Hangares1_AvAero_M3",
            "video": 2,
            "start": 5481,
            "end": 5720,
            "lens": 24.0,
            "kind": "ext",
            "label": "Cap5 Hangares1 -> Av. Aeropuerto",
            "cam": [("W", 85.0, -25.0, 22.0), ("W", 125.0, 85.0, 18.0), ("W", 170.0, 185.0, 15.0), ("D", -168.0, -26.0, 12.0)],
            "tgt": [("W", 110.0, 190.0, 6.0), ("D", -130.0, 10.0, 4.0)],
        },
        # Cap 6 (5721..6680): FoodKart -> Comedor -> Cancha FIBA -> Elevación Final
        {
            "name": "V2_C6_S01_FoodKart_Comedor",
            "video": 2,
            "start": 5721,
            "end": 6120,
            "lens": 18.0,
            "kind": "mixed",
            "label": "Cap6 FoodKart -> Comedor",
            "cam": [
                ("D", -134.0, -21.0, 3.20),
                ("D", -132.0, -5.0, 2.40),
                ("C", 18.50, 4.97, 1.65),
                ("C", 15.53, 4.97, 1.62),
                ("C", 12.20, 5.30, 1.68),
                ("C", 7.80, 5.60, 1.68),
                ("C", 4.40, 6.20, 1.68),
            ],
            "tgt": [
                ("D", -132.0, 12.0, 2.00),
                ("C", 15.50, 4.97, 1.50),
                ("C", 8.50, 3.00, 1.05),
                ("C", 8.20, 7.20, 1.05),
                ("C", 13.80, 3.20, 1.25),
            ],
        },
        {
            "name": "V2_C6_S02_Cancha_FIBA_Caney",
            "video": 2,
            "start": 6121,
            "end": 6440,
            "lens": 20.0,
            "kind": "ext",
            "label": "Cap6 Cancha FIBA + Caney",
            # Cruza Norte de la malla voleibol (Y<=2.15) a Y=3.10 y Sur a Z=3.8 (bajo techo 6.0)
            "cam": [
                ("D", -67.0, -10.5, 2.20),
                ("D", -61.5, -11.5, 3.40),
                ("D", -55.5, -12.6, 3.80),
                ("D", -46.5, -8.5, 2.60),
                ("D", -45.5, 3.10, 2.40),
                ("D", -55.5, 3.10, 2.60),
                ("D", -66.5, 2.60, 2.60),
            ],
            "tgt": [
                ("D", -68.0, -5.0, 3.10),
                ("D", -55.5, -5.0, 2.00),
                ("D", -43.0, -5.0, 3.10),
                ("D", -55.5, 10.0, 2.00),
                ("D", -82.5, 10.0, 2.20),
            ],
        },
        {
            "name": "V2_C6_S03_Elevacion_Final",
            "video": 2,
            "start": 6441,
            "end": 6680,
            "lens": 24.0,
            "kind": "ext",
            "label": "Cap6 Elevación Final",
            "cam": [("D", -78.0, 10.0, 8.0), ("D", -130.0, -35.0, 32.0), ("W", 260.0, -20.0, 68.0), ("W", 190.0, -170.0, 95.0)],
            "tgt": [("D", -75.0, 0.0, 3.0), ("W", 145.0, 210.0, 5.0), ("W", 35.0, 85.0, 8.0)],
        },
    ]


# ---------------------------------------------------------------------------
# Construcción dentro de Blender 3.6.23 LTS
# ---------------------------------------------------------------------------
def _set_constant_interp(id_data) -> None:
    ad = getattr(id_data, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"


def _clear_hide_fcurves(obj) -> None:
    ad = getattr(obj, "animation_data", None)
    if not ad or not ad.action:
        return
    for fc in list(ad.action.fcurves):
        if fc.data_path in ("hide_viewport", "hide_render"):
            ad.action.fcurves.remove(fc)


def _keyframe_hide_states(objs: list, states: list[tuple[int, bool]]) -> None:
    for ob in objs:
        _clear_hide_fcurves(ob)
        for frame, hidden in states:
            ob.hide_viewport = hidden
            ob.hide_render = hidden
            ob.keyframe_insert(data_path="hide_viewport", frame=frame)
            ob.keyframe_insert(data_path="hide_render", frame=frame)
        _set_constant_interp(ob)


def _setup_twr_toggle(bpy) -> dict[str, Any]:
    """Keyframea toggle dual TWR a nivel de OBJETO (Collection.hide_render no es animatable en 3.6)."""
    # Asegurar que las colecciones padre queden SIEMPRE visibles en viewport y render
    col_real = bpy.data.collections.get("M2_Sim_Estado_REAL")
    col_sim = bpy.data.collections.get("M2_Sim_Estado_SIMULADOR")
    real_objs = []
    sim_objs = []
    if col_real:
        col_real.hide_viewport = False
        col_real.hide_render = False
        real_objs = list(col_real.all_objects)
    if col_sim:
        col_sim.hide_viewport = False
        col_sim.hide_render = False
        sim_objs = list(col_sim.all_objects)

    # Estados solicitados: 1 (REAL), 1140 (SIM), 1249 (REAL), 4681 (SIM), 5001 (REAL)
    schedule = [(1, False), (1140, True), (1249, False), (4681, True), (5001, False)]
    _keyframe_hide_states(real_objs, [(f, is_sim) for f, is_sim in schedule])
    _keyframe_hide_states(sim_objs, [(f, not is_sim) for f, is_sim in schedule])

    # Luces TWR
    light_levels = {
        "M2_Luz_Techo_Norte": (42.0, 0.5),
        "M2_Luz_Techo_Sur": (36.0, 0.4),
        "M2_Luz_Consola_O": (6.0, 1.8),
        "M2_Luz_Consola_E": (6.0, 1.8),
    }
    keyed_lights = []
    for lname, (e_real, e_sim) in light_levels.items():
        ob = bpy.data.objects.get(lname)
        if not ob or ob.type != "LIGHT":
            continue
        ob.hide_viewport = False
        ob.hide_render = False
        ad = ob.data.animation_data
        if ad and ad.action:
            for fc in list(ad.action.fcurves):
                if fc.data_path == "energy":
                    ad.action.fcurves.remove(fc)
        for f, is_sim in schedule:
            ob.data.energy = e_sim if is_sim else e_real
            ob.data.keyframe_insert(data_path="energy", frame=f)
        _set_constant_interp(ob.data)
        keyed_lights.append(lname)

    # Desactivar fill legacy
    fill_ob = bpy.data.objects.get("Fill_Cabina_TWR_Interior")
    if fill_ob:
        if fill_ob.type == "LIGHT":
            fill_ob.data.energy = 0.0
        fill_ob.hide_viewport = True
        fill_ob.hide_render = True

    # Material LED_Techo_Cabina_TWR (Principled BSDF Emission Strength)
    led_mats = []
    for mat in bpy.data.materials:
        if "led_techo_cabina_twr" in mat.name.lower():
            led_mats.append(mat)
    led_obj = bpy.data.objects.get("LED_Techo_Cabina_TWR")
    if led_obj and led_obj.type == "MESH":
        for slot in led_obj.material_slots:
            if slot.material and slot.material not in led_mats:
                led_mats.append(slot.material)

    keyed_led_mats = []
    for mat in led_mats:
        if not mat.use_nodes:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        sock = bsdf.inputs.get("Emission Strength")
        if sock is None or sock.is_linked:
            continue
        for f, is_sim in schedule:
            sock.default_value = 0.15 if is_sim else 4.2
            sock.keyframe_insert(data_path="default_value", frame=f)
        _set_constant_interp(mat.node_tree)
        keyed_led_mats.append(mat.name)

    real_sched = [(f, is_sim) for f, is_sim in schedule]
    sim_sched = [(f, not is_sim) for f, is_sim in schedule]
    vis_sched = {ob.name: real_sched for ob in real_objs}
    vis_sched.update({ob.name: sim_sched for ob in sim_objs})
    return {
        "real_objs": len(real_objs),
        "sim_objs": len(sim_objs),
        "lights": keyed_lights,
        "led_mats": keyed_led_mats,
        "frames": schedule,
        "vis_schedules": vis_sched,
    }


def _setup_door_keyframes(bpy) -> tuple[dict[str, list[str]], dict[str, list[tuple[int, bool]]]]:
    """Abre/oculta limpiamente SOLO las hojas de puerta que cruza el walkthrough."""
    door_groups: list[tuple[str, list[tuple[int, bool]], Any]] = [
        # Puerta doble Este Comedor: abierta en Cap 6 (5721..6680)
        (
            "comedor_este",
            [(1, False), (5721, True), (6681, False)],
            lambda n: n.startswith("AccesoEste_Hoja_Norte_") or n.startswith("AccesoEste_Hoja_Sur_"),
        ),
        # M5 Puerta D6 Mirador: cerrada en APP (V1_S05 y V2_C3_S01), abierta SOLO en salida Mirador (4121..4400)
        (
            "m5_puerta_d6",
            [(1, False), (4121, True), (4401, False)],
            lambda n: n.startswith("M5_Arq_PuertaD6_")
            and (
                "Hoja" in n
                or "ZocaloInox" in n
                or "Mirilla" in n
                or "Antipanico" in n
                or "Cierrapuertas" in n
            ),
        ),
        # Eco Puerta Este doble: abierta en Cap 2 Eco (3521..3680)
        (
            "pa_eco_este",
            [(1, False), (3521, True), (3681, False)],
            lambda n: n in (
                "Eco_PuertaEste_Hoja_N",
                "Eco_PuertaEste_Hoja_S",
                "Eco_PuertaEste_Astragal",
                "Eco_PuertaEste_Pomo_V",
                "Eco_PuertaEste_Tope_Sello",
            ),
        ),
        # PA Charlie hoja abierta: oculta si roza garganta durante 3181..3350
        (
            "pa_charlie",
            [(1, False), (3181, True), (3351, False)],
            lambda n: n == "PA4_Charlie_Puerta_Entrada_Hoja",
        ),
        # PA Alfa y AccesoAB hojas/carteles móviles ocultos durante 3021..3180
        (
            "pa_alfa",
            [(1, False), (3021, True), (3181, False)],
            lambda n: n in (
                "PasAB_Puerta_Alfa_Hoja",
                "PasAB_Puerta_Alfa_Cartel",
                "PasAB_Puerta_AccesoAB_Hoja",
                "PasAB_Puerta_AccesoAB_Cartel",
            ),
        ),
        # Puerta doble principal INAC/IUAC abierta en Cap 1 entrada (2001..2210), manteniendo marco
        (
            "iuac_entrada_principal",
            [(1, False), (2001, True), (2211, False)],
            lambda n: n.startswith("IUAC_Puerta_") and n != "IUAC_Puerta_Doble_Bastidor_Marco",
        ),
    ]
    summary: dict[str, list[str]] = {}
    vis_sched: dict[str, list[tuple[int, bool]]] = {}
    for gname, states, pred in door_groups:
        objs = [ob for ob in bpy.data.objects if pred(ob.name)]
        _keyframe_hide_states(objs, states)
        summary[gname] = sorted(ob.name for ob in objs)
        for ob in objs:
            vis_sched[ob.name] = states
    return summary, vis_sched


def _make_nurbs_curve(bpy, name: str, pts: list, col):
    cdata = bpy.data.curves.new(name=name, type="CURVE")
    cdata.dimensions = "3D"
    cdata.resolution_u = 32
    spline = cdata.splines.new(type="NURBS")
    spline.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        spline.points[i].co = (p.x, p.y, p.z, 1.0)
    spline.use_endpoint_u = True
    spline.order_u = min(4, len(pts))
    cobj = bpy.data.objects.new(name, cdata)
    col.objects.link(cobj)
    return cobj


def _animate_follow_path(obj, curve_obj, f_start: int, f_end: int) -> None:
    obj.location = (0.0, 0.0, 0.0)
    con = obj.constraints.new(type="FOLLOW_PATH")
    con.target = curve_obj
    con.use_fixed_location = True
    con.use_curve_follow = False
    con.offset_factor = 0.0
    con.keyframe_insert(data_path="offset_factor", frame=f_start)
    con.offset_factor = 1.0
    con.keyframe_insert(data_path="offset_factor", frame=f_end)
    if obj.animation_data and obj.animation_data.action:
        for fc in obj.animation_data.action.fcurves:
            if "offset_factor" in fc.data_path:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"


def _clear_previous_rig(bpy, scene) -> None:
    # Limpiar markers V1_/V2_ previos
    for m in list(scene.timeline_markers):
        if m.name.startswith("V1_") or m.name.startswith("V2_"):
            scene.timeline_markers.remove(m)
    # Limpiar colección 09_VIDEO_Produccion_Camaras si existe
    root = bpy.data.collections.get(CAM_COL_ROOT)
    if root:
        for ob in list(root.all_objects):
            data = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if data and data.users == 0:
                if isinstance(data, bpy.types.Camera):
                    bpy.data.cameras.remove(data)
                elif isinstance(data, bpy.types.Curve):
                    bpy.data.curves.remove(data)
        for ch in list(root.children):
            bpy.data.collections.remove(ch)
        bpy.data.collections.remove(root)


def _eval_frames_map(bpy):
    from mathutils import Matrix

    B = bpy.data.objects["INT_FINAL_Edificio_IUAC_Root"].matrix_world.copy()
    C = bpy.data.objects["M3_Anchor_Comedor"].matrix_world.copy()
    D = Matrix.Translation((285.67, 362.56, 0.14)) @ Matrix.Rotation(math.radians(77.53), 4, "Z")
    W = Matrix.Identity(4)
    return {"W": W, "B": B, "C": C, "D": D}


def _to_world(frames_map, pt):
    from mathutils import Vector

    space, x, y, z = pt
    return frames_map[space] @ Vector((x, y, z))


def _add_noise_modifier(id_data, data_path: str, index: int, frame: int, val: float, strength: float, scale: float, phase: float, depth: int = 2) -> None:
    id_data.keyframe_insert(data_path=data_path, index=index, frame=frame)
    ad = getattr(id_data, "animation_data", None)
    if not ad or not ad.action:
        return
    fc = next((c for c in ad.action.fcurves if c.data_path == data_path and c.array_index == index), None)
    if fc is None:
        return
    for mod in list(fc.modifiers):
        if mod.type == "NOISE":
            fc.modifiers.remove(mod)
    nm = fc.modifiers.new(type="NOISE")
    nm.strength = float(strength)
    nm.scale = float(scale)
    nm.phase = float(phase)
    nm.depth = int(depth)


def _create_all_shots(bpy, scene, use_dof: bool = True, use_shake: bool = True) -> list[dict[str, Any]]:
    _clear_previous_rig(bpy, scene)
    root = bpy.data.collections.new(CAM_COL_ROOT)
    scene.collection.children.link(root)
    col_v1 = bpy.data.collections.new(CAM_COL_V1)
    col_v2 = bpy.data.collections.new(CAM_COL_V2)
    root.children.link(col_v1)
    root.children.link(col_v2)

    frames_map = _eval_frames_map(bpy)
    specs = build_shot_specs()
    created = []

    for shot_idx, spec in enumerate(specs):
        col = col_v1 if spec["video"] == 1 else col_v2
        name = spec["name"]
        f_s, f_e = int(spec["start"]), int(spec["end"])
        cam_pts = [_to_world(frames_map, p) for p in spec["cam"]]
        tgt_pts = [_to_world(frames_map, p) for p in spec["tgt"]]

        cam_data = bpy.data.cameras.new(name=f"CAM_{name}")
        cam_data.lens = float(spec["lens"])
        cam_data.sensor_width = 36.0
        cam_data.clip_start = 0.08
        cam_data.clip_end = 3500.0
        cam_obj = bpy.data.objects.new(name=f"CAM_{name}", object_data=cam_data)
        col.objects.link(cam_obj)

        cam_curve = _make_nurbs_curve(bpy, f"PATH_{name}", cam_pts, col)
        _animate_follow_path(cam_obj, cam_curve, f_s, f_e)

        tgt_empty = bpy.data.objects.new(name=f"TGT_{name}", object_data=None)
        tgt_empty.empty_display_size = 0.3
        col.objects.link(tgt_empty)
        if len(tgt_pts) == 1:
            tgt_empty.location = tgt_pts[0]
        else:
            tgt_curve = _make_nurbs_curve(bpy, f"TPATH_{name}", tgt_pts, col)
            _animate_follow_path(tgt_empty, tgt_curve, f_s, f_e)

        # Depth of Field físico vinculado al objetivo del plano (9 aspas)
        if use_dof:
            cam_data.dof.use_dof = True
            cam_data.dof.aperture_blades = 9
            cam_data.dof.focus_object = tgt_empty
            if name in ("V1_S05_Piso2_Sim_APP", "V1_S07_Torre_TWR_Climax", "V2_C3_S01_P2_APP_Interior") or name.startswith("V2_C4_"):
                cam_data.dof.aperture_fstop = 2.6
            elif spec["kind"] == "int":
                cam_data.dof.aperture_fstop = 4.0
            elif name in ("V1_S02_Aprox_AvAeropuerto", "V1_S08_Zona_Deportiva_Comedor", "V2_C6_S01_FoodKart_Comedor", "V2_C6_S02_Cancha_FIBA_Caney"):
                cam_data.dof.aperture_fstop = 5.6
            else:
                cam_data.dof.aperture_fstop = 7.1

        # Micro-movimiento orgánico gimbal/respiración (compatible con TRACK_TO)
        if use_shake:
            is_ext = spec["kind"] == "ext"
            tgt_amp = 0.06 if is_ext else 0.032
            cam_z_amp = 0.018 if is_ext else 0.014
            base_ph = shot_idx * 17.3
            _add_noise_modifier(tgt_empty, "location", 0, f_s, float(tgt_empty.location.x), tgt_amp, 26.0, base_ph + 1.1)
            _add_noise_modifier(tgt_empty, "location", 1, f_s, float(tgt_empty.location.y), tgt_amp * 0.7, 29.0, base_ph + 5.7)
            _add_noise_modifier(tgt_empty, "location", 2, f_s, float(tgt_empty.location.z), tgt_amp * 0.5, 24.0, base_ph + 9.3)
            _add_noise_modifier(cam_obj, "location", 2, f_s, float(cam_obj.location.z), cam_z_amp, 22.0, base_ph + 3.4)

        trk = cam_obj.constraints.new(type="TRACK_TO")
        trk.target = tgt_empty
        trk.track_axis = "TRACK_NEGATIVE_Z"
        trk.up_axis = "UP_Y"

        marker = scene.timeline_markers.new(name=name, frame=f_s)
        marker.camera = cam_obj

        created.append({**spec, "cam_obj_name": cam_obj.name, "tgt_obj_name": tgt_empty.name})

    scene.camera = bpy.data.objects[created[0]["cam_obj_name"]]
    scene.frame_start = 1
    scene.frame_end = 6680
    return created


def _is_glass_name(name: str) -> bool:
    nl = name.lower()
    return any(k in nl for k in ("vidrio", "glass", "cristal", "ventan", "mirilla"))


def _is_hidden_at_frame(obj_name: str, frame: int, vis_schedules: dict[str, list[tuple[int, bool]]]) -> bool:
    sched = vis_schedules.get(obj_name)
    if not sched:
        return False
    hidden = sched[0][1]
    for kf, h in sched:
        if kf <= frame:
            hidden = h
        else:
            break
    return hidden


def _audit_bvh(
    bpy,
    scene,
    shots: list[dict[str, Any]],
    vis_schedules: dict[str, list[tuple[int, bool]]],
    sample_step: int = 8,
) -> dict[str, Any]:
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    t_bvh = time.time()
    print("[bvh_audit] Muestreando posiciones de cámara (pasada única)...", flush=True)
    shot_samples: list[dict[str, Any]] = []
    for sh in shots:
        cam_ob = bpy.data.objects[sh["cam_obj_name"]]
        tgt_ob = bpy.data.objects[sh["tgt_obj_name"]]
        st = sample_step if sh["kind"] != "ext" else max(sample_step * 2, 16)
        frames = sorted(set(list(range(sh["start"], sh["end"] + 1, st)) + [sh["start"], sh["end"]]))
        samples = []
        for f in frames:
            scene.frame_set(f)
            p = cam_ob.matrix_world.translation.copy()
            t = tgt_ob.matrix_world.translation.copy()
            fwd = t - p
            dist_t = fwd.length
            fwd = fwd.normalized() if dist_t > 1e-4 else Vector((0.0, 1.0, 0.0))
            samples.append((f, p, fwd, dist_t))
        shot_samples.append({"shot": sh, "samples": samples})
        print(f"  [bvh_audit]   muestreado {sh['name']}: {len(samples)} pts", flush=True)

    # Pre-cálculo de AABBs por shot con margen 1.5 m
    shot_boxes = []
    for item in shot_samples:
        pts = [s[1] for s in item["samples"]]
        pad = 1.5
        shot_boxes.append((
            min(p.x for p in pts) - pad, max(p.x for p in pts) + pad,
            min(p.y for p in pts) - pad, max(p.y for p in pts) + pad,
            min(p.z for p in pts) - pad, max(p.z for p in pts) + pad,
        ))

    def near_any_shot(bmin, bmax) -> bool:
        for bx0, bx1, by0, by1, bz0, bz1 in shot_boxes:
            if bmax[0] >= bx0 and bmin[0] <= bx1 and bmax[1] >= by0 and bmin[1] <= by1 and bmax[2] >= bz0 and bmin[2] <= bz1:
                return True
        return False

    print("[bvh_audit] Indexando AABBs candidatos...", flush=True)
    ignored_names = ("plano_terreno", "satelital", "orthophoto", "sky", "dome")
    candidates: list[dict[str, Any]] = []
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not obj.data or not obj.data.vertices:
            continue
        is_dyn = obj.name in vis_schedules
        if (not is_dyn) and obj.hide_render:
            continue
        nl = obj.name.lower()
        if (not is_dyn) and any(k in nl for k in ignored_names):
            continue
        mw = obj.matrix_world
        pts = [mw @ Vector(c) for c in obj.bound_box]
        bmin = (min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))
        bmax = (max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))
        if (bmax[0] - bmin[0] > 200.0 or bmax[1] - bmin[1] > 200.0) and (bmax[2] - bmin[2] < 0.5):
            continue
        if not near_any_shot(bmin, bmax):
            continue
        mw_inv = mw.inverted_safe()
        candidates.append({
            "name": obj.name,
            "mesh": obj.data,
            "bmin": bmin,
            "bmax": bmax,
            "mw": mw.copy(),
            "mw_inv": mw_inv,
            "scale_max": max(mw.to_scale().length / math.sqrt(3.0), 1e-4),
            "is_glass": _is_glass_name(obj.name),
            "is_dyn": is_dyn,
        })
    print(f"[bvh_audit] Candidatos AABB cercanos: {len(candidates)} ({time.time()-t_bvh:.1f}s)", flush=True)

    # Caché lazy de BVH local por datablock `mesh` (cero duplicación en instancias)
    mesh_bvh_cache: dict[int, BVHTree | None] = {}

    def get_local_bvh(mesh) -> BVHTree | None:
        key = id(mesh)
        if key in mesh_bvh_cache:
            return mesh_bvh_cache[key]
        if len(mesh.polygons) == 0:
            mesh_bvh_cache[key] = None
            return None
        mesh.calc_loop_triangles()
        verts = [v.co.copy() for v in mesh.vertices]
        polys = [tuple(t.vertices) for t in mesh.loop_triangles]
        tree = BVHTree.FromPolygons(verts, polys) if polys else None
        mesh_bvh_cache[key] = tree
        return tree

    def aabb_overlap(c, p0, p1, pad: float) -> bool:
        bmin, bmax = c["bmin"], c["bmax"]
        if bmax[0] < min(p0.x, p1.x) - pad or bmin[0] > max(p0.x, p1.x) + pad:
            return False
        if bmax[1] < min(p0.y, p1.y) - pad or bmin[1] > max(p0.y, p1.y) + pad:
            return False
        if bmax[2] < min(p0.z, p1.z) - pad or bmin[2] > max(p0.z, p1.z) + pad:
            return False
        return True

    def ray_cast_candidates(orig: Vector, end_pt: Vector, frame: int, skip_glass: bool, cands: list[dict[str, Any]]):
        vec = end_pt - orig
        seg_len = vec.length
        if seg_len < 1e-4:
            return None
        for c in cands:
            if skip_glass and c["is_glass"]:
                continue
            if c["is_dyn"] and _is_hidden_at_frame(c["name"], frame, vis_schedules):
                continue
            if not aabb_overlap(c, orig, end_pt, 0.05):
                continue
            tree = get_local_bvh(c["mesh"])
            if tree is None:
                continue
            lo = c["mw_inv"] @ orig
            le = c["mw_inv"] @ end_pt
            lv = le - lo
            ll = lv.length
            if ll < 1e-6:
                continue
            loc, _nrm, _fi, _d = tree.ray_cast(lo, lv / ll, ll)
            if loc is not None:
                hit_w = c["mw"] @ loc
                dist_w = (hit_w - orig).length
                kind = "dynamic" if c["is_dyn"] else ("glass" if c["is_glass"] else "solid")
                return (c["name"], kind, dist_w, hit_w)
        return None

    def nearest_candidate(pos: Vector, frame: int, radius: float, cands: list[dict[str, Any]]):
        best_d = radius
        best_nm = None
        for c in cands:
            if c["is_dyn"] and _is_hidden_at_frame(c["name"], frame, vis_schedules):
                continue
            if not aabb_overlap(c, pos, pos, best_d):
                continue
            tree = get_local_bvh(c["mesh"])
            if tree is None:
                continue
            lp = c["mw_inv"] @ pos
            loc, _nrm, _fi, _d = tree.find_nearest(lp, best_d / max(c["scale_max"], 0.05))
            if loc is not None:
                dw = ((c["mw"] @ loc) - pos).length
                if dw < best_d:
                    best_d = dw
                    best_nm = c["name"]
        return best_d if best_nm is not None else 999.0, best_nm

    collisions = []
    los_blocks = []
    near_warnings = []
    shot_reports = []

    for s_idx, item in enumerate(shot_samples):
        sh = item["shot"]
        samples = item["samples"]
        bx0, bx1, by0, by1, bz0, bz1 = shot_boxes[s_idx]
        local_cands = [
            c for c in candidates
            if c["bmax"][0] >= bx0 and c["bmin"][0] <= bx1
            and c["bmax"][1] >= by0 and c["bmin"][1] <= by1
            and c["bmax"][2] >= bz0 and c["bmin"][2] <= bz1
        ]
        is_ext = sh["kind"] == "ext"
        min_clear_req = 0.35 if is_ext else 0.14
        sh_col = 0
        sh_los = 0
        sh_min_dist = 999.0

        for idx, (f, pos, fwd, dist_t) in enumerate(samples):
            nd, nnm = nearest_candidate(pos, f, 1.0, local_cands)
            sh_min_dist = min(sh_min_dist, nd)
            if nd < min_clear_req:
                near_warnings.append({
                    "shot": sh["name"], "frame": f, "dist_m": round(nd, 3), "obj": nnm,
                    "pos": [round(pos.x, 2), round(pos.y, 2), round(pos.z, 2)],
                })

            if idx > 0:
                f_prev, p_prev, _, _ = samples[idx - 1]
                hit = ray_cast_candidates(p_prev, pos, f, skip_glass=False, cands=local_cands)
                if hit is not None:
                    sh_col += 1
                    collisions.append({
                        "shot": sh["name"], "frames": [f_prev, f],
                        "obj": hit[0], "kind": hit[1],
                        "dist_along": round(hit[2], 3),
                        "seg_len": round((pos - p_prev).length, 3),
                        "hit": [round(hit[3].x, 2), round(hit[3].y, 2), round(hit[3].z, 2)],
                    })

            los_len = min(0.85, max(0.25, 0.35 * dist_t))
            lhit = ray_cast_candidates(pos, pos + fwd * los_len, f, skip_glass=True, cands=local_cands)
            if lhit is not None:
                sh_los += 1
                los_blocks.append({
                    "shot": sh["name"], "frame": f, "obj": lhit[0], "dist_m": round(lhit[2], 3),
                })

        shot_reports.append({
            "shot": sh["name"],
            "video": sh["video"],
            "frames": [sh["start"], sh["end"]],
            "samples": len(samples),
            "collisions": sh_col,
            "los_blocks": sh_los,
            "min_clearance_m": round(sh_min_dist, 3) if sh_min_dist < 900 else None,
        })
        print(f"  [bvh_audit] {sh['name']}: col={sh_col} los={sh_los} min_d={shot_reports[-1]['min_clearance_m']} cands={len(local_cands)}", flush=True)

    print(f"[bvh_audit] Finalizado en {time.time()-t_bvh:.1f}s | BVHs cacheados={len(mesh_bvh_cache)}", flush=True)
    return {
        "total_shots": len(shots),
        "sample_step": sample_step,
        "bvh_meshes_cached": len(mesh_bvh_cache),
        "total_collisions": len(collisions),
        "total_los_blocks": len(los_blocks),
        "near_warnings_count": len(near_warnings),
        "collisions": collisions[:60],
        "los_blocks": los_blocks[:60],
        "near_warnings": near_warnings[:60],
        "shots": shot_reports,
    }


def _clamp_subsurf(bpy, scene, max_level: int = 1) -> int:
    clamped = 0
    for ob in bpy.data.objects:
        if ob.type != "MESH":
            continue
        for mod in ob.modifiers:
            if mod.type == "SUBSURF":
                changed = False
                if mod.levels > max_level:
                    mod.levels = max_level
                    changed = True
                if mod.render_levels > max_level:
                    mod.render_levels = max_level
                    changed = True
                if changed:
                    clamped += 1
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = max_level
    scene.render.simplify_subdivision_render = max_level
    scene.cycles.debug_use_spatial_splits = False
    return clamped


def _render_animatics(
    bpy,
    scene,
    animatics_dir: Path,
    ffmpeg_bin: str,
    target: str = "all",
    cache_dir: str = "/tmp/iuac_anim_cache",
    max_new: int = 0,
) -> dict[str, Any]:
    animatics_dir.mkdir(parents=True, exist_ok=True)
    cache_root = Path(cache_dir).resolve()
    cache_root.mkdir(parents=True, exist_ok=True)
    specs = build_shot_specs()
    for sh in specs:
        cname = f"CAM_{sh['name']}"
        if cname not in bpy.data.objects:
            raise RuntimeError(f"Falta cámara {cname}; ejecuta primero --mode build.")

    # Cycles CPU ultra-rápido y estable (medido: ~9.5 s/f, 9.4-10.7 GB RSS fijo, sin OOM de Workbench llvmpipe)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 4
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 1
    scene.cycles.transmission_bounces = 1
    scene.cycles.transparent_max_bounces = 2
    scene.cycles.use_denoising = False
    scene.cycles.debug_use_spatial_splits = False
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 0
    scene.render.simplify_subdivision_render = 0
    scene.cycles.texture_limit_render = "256"
    scene.render.use_persistent_data = True
    scene.render.resolution_x = 480
    scene.render.resolution_y = 270
    scene.render.resolution_percentage = 100
    scene.render.use_stamp = True
    scene.render.use_stamp_frame = True
    scene.render.use_stamp_camera = True
    scene.render.use_stamp_marker = True
    scene.render.use_stamp_date = False
    scene.render.use_stamp_time = False
    scene.render.use_stamp_render_time = False
    scene.render.use_stamp_filename = False
    scene.render.use_stamp_scene = False
    scene.render.use_stamp_memory = False
    scene.render.stamp_font_size = 14
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    step_v1 = 24
    step_v2 = 48
    engine_label = "CYCLES_CPU_480x270_4SPP_S0"

    def log_msg(msg: str) -> None:
        try:
            print(msg, flush=True)
        except BrokenPipeError:
            pass
        try:
            with (cache_root / f"anim_{target}.log").open("a", encoding="utf-8") as lf:
                lf.write(msg + "\n")
        except Exception:
            pass

    log_msg(f"[animatics] target={target} | Engine={engine_label} | cache={cache_root} | max_new={max_new}")

    def sync_cam(f: int):
        ms = [m for m in scene.timeline_markers if m.camera is not None and m.frame <= f]
        if ms:
            best = max(ms, key=lambda m: m.frame)
            scene.camera = best.camera

    v1_key_frames = [
        (80, "V1_S01 Aéreo SVBC"),
        (250, "V1_S02 Av. Aeropuerto"),
        (370, "V1_S03 Recepción Inicio"),
        (490, "V1_S03 Vestíbulo PB"),
        (610, "V1_S04 PA Pasillo"),
        (780, "V1_S05 P2 Sim APP"),
        (960, "V1_S06 Mirador"),
        (1080, "V1_S07 TWR REAL"),
        (1195, "V1_S07 TWR SIM 360°"),
        (1340, "V1_S08 Deportiva/Comedor"),
        (1490, "V1_S09 Cierre Orbital"),
    ]
    v2_key_frames = [
        (2050, "C1 Loggia Vano 0"),
        (2160, "C1 Recepción"),
        (2310, "C1 CMA/Foxtrot"),
        (2390, "C1 2da Entrada"),
        (2530, "C1 HallSur/Golf/Coord"),
        (2620, "C1 Taller Kilo"),
        (2760, "C1 Auditorio"),
        (2930, "C2 PA Pasillo Princ"),
        (3120, "C2 PA Aula Alfa"),
        (3280, "C2 PA Aula Charlie"),
        (3440, "C2 PA Pasillo12/Banca"),
        (3610, "C2 PA Aula Eco"),
        (3760, "C3 APP Consolas"),
        (3980, "C3 APP Oeste/TMA"),
        (4270, "C3 Mirador 180°"),
        (4540, "C4 TWR REAL"),
        (4840, "C4 TWR SIM 360°"),
        (5120, "C5 Airside Despegue"),
        (5360, "C5 Hang2/SENIAT"),
        (5600, "C5 Hang1/Av.Aero"),
        (5780, "C6 FoodKart"),
        (6075, "C6 Comedor Interior"),
        (6280, "C6 Cancha FIBA/Caney"),
        (6580, "C6 Elevación Final"),
    ]

    result: dict[str, Any] = {"engine": engine_label, "target": target, "complete": True}
    sheets_to_build = []
    rendered_this_call = 0

    def run_one_video(
        tag: str,
        seq_frames: list[int],
        key_pairs: list[tuple[int, str]],
        out_mp4: Path,
        out_cs: Path,
        sheet_title: str,
        effective_fps: float,
    ) -> bool:
        nonlocal rendered_this_call
        vdir = cache_root / tag
        vdir.mkdir(parents=True, exist_ok=True)
        rendered_map: dict[int, Path] = {}
        t0 = time.time()
        all_needed = sorted(set(seq_frames) | {f for f, _ in key_pairs})
        existing = sum(1 for f in all_needed if (vdir / f"f_{f:04d}.png").is_file() and (vdir / f"f_{f:04d}.png").stat().st_size > 0)
        log_msg(f"[animatics] {tag}: total={len(all_needed)} existentes={existing} pendientes={len(all_needed)-existing}")
        newly = 0
        for idx, f in enumerate(all_needed, start=1):
            fp = vdir / f"f_{f:04d}.png"
            if fp.is_file() and fp.stat().st_size > 0:
                rendered_map[f] = fp
                continue
            if max_new > 0 and rendered_this_call >= max_new:
                log_msg(f"[animatics] {tag}: pausa limpia por max_new={max_new} (hechos={existing+newly}/{len(all_needed)})")
                return False
            scene.frame_set(f)
            sync_cam(f)
            scene.render.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            rendered_map[f] = fp
            newly += 1
            rendered_this_call += 1
            if newly == 1 or (existing + newly) % 10 == 0 or (existing + newly) == len(all_needed):
                el = time.time() - t0
                avg = el / newly
                log_msg(f"[animatics] {tag} {existing+newly}/{len(all_needed)} (F{f:04d}) | {el:.1f}s ({avg:.1f}s/f)")

        concat_lines = []
        for f in seq_frames:
            concat_lines.append(f"file '{rendered_map[f].as_posix()}'")
            concat_lines.append(f"duration {1.0 / effective_fps:.6f}")
        concat_lines.append(f"file '{rendered_map[seq_frames[-1]].as_posix()}'")
        cfile = vdir / "concat.txt"
        cfile.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
        proc = subprocess.run(
            [
                ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(cfile),
                "-vf", "fps=24,format=yuv420p",
                "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(out_mp4),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            log_msg(f"[animatics] FFMPEG ERROR {proc.returncode}: {proc.stderr[-1000:]}")
            raise RuntimeError(f"FFmpeg falló en {tag}: {proc.returncode}")

        tiles = [{"frame": f, "label": lbl, "path": str(rendered_map[f])} for f, lbl in key_pairs]
        sheets_to_build.append({
            "title": sheet_title,
            "cols": 4,
            "tile_w": 420,
            "tile_h": 236,
            "out_path": str(out_cs),
            "tiles": tiles,
        })
        log_msg(f"[animatics] {tag} MP4 listo -> {out_mp4} ({out_mp4.stat().st_size/1048576:.2f} MB)")
        return True

    if target in ("v1", "all"):
        v1_frames = list(range(1, 1561, step_v1))
        if v1_frames[-1] != 1560:
            v1_frames.append(1560)
        out_v1 = animatics_dir / "01_ANIMATIC_Institucional.mp4"
        cs_v1 = animatics_dir / "contact_sheet_video1.png"
        ok_v1 = run_one_video(
            "v1", v1_frames, v1_key_frames, out_v1, cs_v1,
            f"VIDEO 1 — Institucional Corto (Frames 1..1560, {engine_label})",
            24.0 / step_v1,
        )
        if ok_v1:
            result["v1_mp4"] = str(out_v1)
            result["cs_v1"] = str(cs_v1)
        else:
            result["complete"] = False

    if result["complete"] and target in ("v2", "all"):
        v2_frames = list(range(2001, 6681, step_v2))
        if v2_frames[-1] != 6680:
            v2_frames.append(6680)
        out_v2 = animatics_dir / "02_ANIMATIC_Walkthrough_Drone.mp4"
        cs_v2 = animatics_dir / "contact_sheet_video2.png"
        ok_v2 = run_one_video(
            "v2", v2_frames, v2_key_frames, out_v2, cs_v2,
            f"VIDEO 2 — Walking-Drone Walkthrough Completo (Frames 2001..6680, {engine_label})",
            24.0 / step_v2,
        )
        if ok_v2:
            result["v2_mp4"] = str(out_v2)
            result["cs_v2"] = str(cs_v2)
        else:
            result["complete"] = False

    if sheets_to_build:
        mpath = cache_root / f"sheets_{target}.json"
        mpath.write_text(json.dumps({"sheets": sheets_to_build}, ensure_ascii=False), encoding="utf-8")
        py_sys = shutil.which("python3") or "/usr/bin/python3"
        cs_proc = subprocess.run(
            [py_sys, str(Path(__file__).resolve()), "--contact-sheets", str(mpath)],
            capture_output=True,
            text=True,
        )
        if cs_proc.returncode != 0:
            log_msg(f"[animatics] CONTACT SHEET ERROR: {cs_proc.stderr[-1000:]}")
            raise RuntimeError(f"contact_sheets falló: {cs_proc.returncode}")
        log_msg(cs_proc.stdout.strip())

    return result


def main_blender(args: argparse.Namespace) -> int:
    import bpy

    t0 = time.time()
    scene = bpy.context.scene

    if args.mode == "clamp-subsurf":
        clamped = _clamp_subsurf(bpy, scene, max_level=1)
        out_blend = Path(args.output_blend).resolve() if args.output_blend else Path(bpy.data.filepath).resolve()
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
        rem_hi = sum(
            1
            for ob in bpy.data.objects
            if ob.type == "MESH"
            for mod in ob.modifiers
            if mod.type == "SUBSURF" and (mod.levels > 1 or mod.render_levels > 1)
        )
        print(
            f"[clamp_subsurf] Limitados={clamped} | Restantes>1={rem_hi} | "
            f"Guardado {out_blend} ({out_blend.stat().st_size/1048576:.2f} MB) en {time.time()-t0:.1f}s",
            flush=True,
        )
        return 0

    if args.mode in ("build", "all"):
        shots = _create_all_shots(bpy, scene, use_dof=(not args.no_dof), use_shake=(not args.no_shake))
        twr_info = _setup_twr_toggle(bpy)
        doors_info, door_sched = _setup_door_keyframes(bpy)
        clamped = _clamp_subsurf(bpy, scene, max_level=1)

        vis_schedules = dict(twr_info.pop("vis_schedules", {}))
        vis_schedules.update(door_sched)

        bvh_report = _audit_bvh(bpy, scene, shots, vis_schedules, sample_step=args.bvh_step)
        bvh_report["twr_toggle"] = twr_info
        bvh_report["doors_keyframed"] = doors_info
        bvh_report["subsurf_clamped_to_1"] = clamped
        bvh_report["build_elapsed_s"] = round(time.time() - t0, 2)

        qa_path = Path(args.qa_json).resolve()
        qa_path.parent.mkdir(parents=True, exist_ok=True)
        qa_path.write_text(json.dumps(bvh_report, indent=2, ensure_ascii=False), encoding="utf-8")

        scene.frame_set(1)
        scene.render.resolution_x = int(args.res_x)
        scene.render.resolution_y = int(args.res_y)
        scene.render.resolution_percentage = 100
        scene.render.fps = 24
        if hasattr(scene.cycles, "pixel_filter_type"):
            scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        if hasattr(scene.cycles, "filter_width"):
            scene.cycles.filter_width = 1.12
        bpy.ops.file.pack_all()
        out_blend = Path(args.output_blend).resolve() if args.output_blend else Path(bpy.data.filepath).resolve()
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
        print(
            f"[construir_camaras] Guardado {out_blend} ({out_blend.stat().st_size/1048576:.2f} MB) | "
            f"SUBSURF_clamped={clamped} | BVH colisiones={bvh_report['total_collisions']} | "
            f"LOS={bvh_report['total_los_blocks']} | near_warn={bvh_report['near_warnings_count']}",
            flush=True,
        )

    if args.mode in ("animatics", "all"):
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            raise RuntimeError("No se encontró 'ffmpeg' en PATH.")
        res = _render_animatics(
            bpy,
            scene,
            Path(args.animatics_dir).resolve(),
            ffmpeg_bin,
            target=args.animatic_target,
            cache_dir=args.cache_dir,
            max_new=args.max_new,
        )
        try:
            print(json.dumps(res, indent=2, ensure_ascii=False), flush=True)
        except BrokenPipeError:
            pass
    return 0


def parse_args() -> argparse.Namespace:
    if "--contact-sheets" in sys.argv:
        p = argparse.ArgumentParser()
        p.add_argument("--contact-sheets", required=True)
        return p.parse_args()
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description="Construye cámaras, toggle TWR, BVH y animatics.")
    p.add_argument("--mode", choices=["build", "clamp-subsurf", "animatics", "all"], default="build")
    p.add_argument("--animatic-target", choices=["v1", "v2", "all"], default="all")
    p.add_argument("--cache-dir", default="/tmp/iuac_anim_cache")
    p.add_argument("--max-new", type=int, default=0, help="Máximo frames nuevos por invocación (0 = sin límite).")
    p.add_argument("--output-blend", default="")
    p.add_argument("--qa-json", default=str(DEFAULT_QA_JSON))
    p.add_argument("--animatics-dir", default=str(DEFAULT_ANIMATICS_DIR))
    p.add_argument("--bvh-step", type=int, default=8)
    p.add_argument("--res-x", type=int, default=1920)
    p.add_argument("--res-y", type=int, default=1080)
    p.add_argument("--no-dof", action="store_true")
    p.add_argument("--no-shake", action="store_true")
    return p.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    if hasattr(args, "contact_sheets"):
        sys.exit(run_contact_sheets_worker(Path(args.contact_sheets)))
    sys.exit(main_blender(args))
