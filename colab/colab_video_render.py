"""
colab/colab_video_render.py

Renderizador reanudable de producción de video para Google Colab (GPU T4 / L4 / A100)
en Blender 4.5.9 LTS (AgX) o Blender 3.6.23 LTS.

Características:
  - Por defecto usa Cycles OptiX GPU (fallback automático a CUDA y CPU).
  - Denoiser OPENIMAGEDENOISE (RGB_ALBEDO_NORMAL, prefilter ACCURATE; nunca OPTIX denoiser en T4).
  - Culling unificado vía scripts/iuac_core/sectores.py (con fallback actualizado a PB_Ala_Este_02B_Integrada y PB_02B_Techos_LED).
  - 1280x720 @ 100%, `use_persistent_data=True`, `use_auto_tile=True`,
    `tile_size=512`, `use_simplify=True`, `texture_limit_render='1024'`.
  - Soporte opcional `--engine EEVEE` (`GTAO`, `SSR`, `Soft Shadows`, `32` samples).
  - Reanudable 100%: limpia PNGs de 0 bytes antes de empezar, usa
    `use_overwrite=False` y `use_placeholder=True`, omite frames existentes > 0 B,
    y escribe `progress_<preset>.json` cada 10 frames.
  - Respeta `timeline_markers` y keyframes de TWR/puertas en cada frame.

Uso dentro de Colab / Blender:
  /content/blender/blender -b /content/09_MAESTRO_VIDEO_T4.blend \
      --python-exit-code 1 \
      --python "/content/drive/MyDrive/Planos IUAC/colab/colab_video_render.py" -- \
      --preset VIDEO1_INSTITUCIONAL \
      --output-dir "/content/drive/MyDrive/Planos IUAC/renders/video_produccion/video1_institucional"
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import bpy


PRESETS: dict[str, dict[str, Any]] = {
    "VIDEO1_INSTITUCIONAL": {
        "subdir": "video1_institucional",
        "start": 1,
        "end": 1560,
        "frames": None,
        "samples": 48,
        "noise_threshold": 0.020,
        "max_bounces": 8,
        "diffuse_bounces": 4,
        "glossy_bounces": 4,
        "transmission_bounces": 6,
        "transparent_max_bounces": 12,
    },
    "VIDEO2_WALKTHROUGH_COMPLETO": {
        "subdir": "video2_walkthrough",
        "start": 2001,
        "end": 6680,
        "frames": None,
        "samples": 32,
        "noise_threshold": 0.030,
        "max_bounces": 8,
        "diffuse_bounces": 4,
        "glossy_bounces": 4,
        "transmission_bounces": 6,
        "transparent_max_bounces": 12,
    },
    "VIDEO2_PARTE_1": {
        "subdir": "video2_walkthrough",
        "start": 2001,
        "end": 4400,
        "frames": None,
        "samples": 32,
        "noise_threshold": 0.030,
        "max_bounces": 8,
        "diffuse_bounces": 4,
        "glossy_bounces": 4,
        "transmission_bounces": 6,
        "transparent_max_bounces": 12,
    },
    "VIDEO2_PARTE_2": {
        "subdir": "video2_walkthrough",
        "start": 4401,
        "end": 6680,
        "frames": None,
        "samples": 32,
        "noise_threshold": 0.030,
        "max_bounces": 8,
        "diffuse_bounces": 4,
        "glossy_bounces": 4,
        "transmission_bounces": 6,
        "transparent_max_bounces": 12,
    },
    "TEST_5_FRAMES": {
        "subdir": "test_5_frames",
        "start": 1,
        "end": 5950,
        "frames": [1, 420, 780, 1180, 5950],
        "samples": 48,
        "noise_threshold": 0.020,
        "max_bounces": 8,
        "diffuse_bounces": 4,
        "glossy_bounces": 4,
        "transmission_bounces": 6,
        "transparent_max_bounces": 12,
    },
}


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description="Render reanudable de video IUAC/SVBC en Colab T4.")
    p.add_argument("--preset", choices=sorted(PRESETS.keys()), default="VIDEO1_INSTITUCIONAL")
    p.add_argument("--output-dir", required=True)
    p.add_argument("--engine", choices=["CYCLES", "EEVEE"], default="CYCLES")
    p.add_argument("--start", type=int, default=0, help="Override frame inicial (0 = preset).")
    p.add_argument("--end", type=int, default=0, help="Override frame final (0 = preset).")
    p.add_argument("--samples", type=int, default=0, help="Override muestras (0 = preset).")
    p.add_argument("--noise-threshold", type=float, default=0.0, help="Override noise threshold (0 = preset).")
    p.add_argument("--step", type=int, default=1, help="Paso de frames (default: 1; use 2 en --rife-mode).")
    p.add_argument("--res-x", type=int, default=1920, help="Resolución horizontal (default: 1920).")
    p.add_argument("--res-y", type=int, default=1080, help="Resolución vertical (default: 1080).")
    p.add_argument("--filter-width", type=float, default=1.12, help="Blackman-Harris pixel filter width (default: 1.12).")
    p.add_argument("--tile-size", type=int, default=1024, help="Cycles auto-tile size (default: 1024, ganador benchmark T4).")
    p.add_argument("--shutter", type=float, default=0.0, help="Motion blur shutter (0=auto: 0.25 en RIFE/step>=2, 0.50 en step=1).")
    p.add_argument("--rife-mode", action="store_true", help="Fuerza step>=2, shutter=0.25 y apaga grano compositor pre-RIFE.")
    p.add_argument("--grain-mode", choices=["auto", "off", "on"], default="auto", help="Control del nodo IUAC_LD2_GrainMix.")
    p.add_argument("--simplify-subdiv", type=int, default=0, help="Límite SUBSURF en render para estabilidad T4 (default: 0).")
    p.add_argument(
        "--texture-limit",
        choices=["OFF", "256", "512", "1024", "2048"],
        default="1024",
        help="Límite de texturas en Cycles (default: 1024 gracias al culling por zona).",
    )
    p.add_argument(
        "--view-transform",
        choices=["AgX", "Filmic"],
        default="AgX",
        help="Color management transform (default: AgX en Blender 4.5+, fallback Filmic en 3.6).",
    )
    p.add_argument(
        "--look",
        default="AgX - Medium High Contrast",
        help="Look de Color Management (default: 'AgX - Medium High Contrast').",
    )
    p.add_argument(
        "--no-motion-blur",
        action="store_true",
        help="Desactivar Motion Blur cinematográfico (por defecto activo con shutter=0.5).",
    )
    p.add_argument(
        "--backend",
        choices=["AUTO", "OPTIX", "CUDA"],
        default="AUTO",
        help="Backend GPU Cycles (default: AUTO -> OPTIX con fallback CUDA si el 1er frame sale negro).",
    )
    p.add_argument("--overwrite", action="store_true", help="Sobrescribir PNGs existentes.")
    p.add_argument("--progress-json", default="", help="Ruta alternativa para progress_<preset>.json.")
    return p.parse_args(argv)


def _mem_mb() -> tuple[float, float]:
    """Devuelve (VmRSS_MB, VmHWM_MB) en Linux; (-1, -1) fuera de Linux."""
    try:
        rss_kb = hwm_kb = 0
        for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmRSS:"):
                rss_kb = int(line.split()[1])
            elif line.startswith("VmHWM:"):
                hwm_kb = int(line.split()[1])
        return round(rss_kb / 1024.0, 1), round(hwm_kb / 1024.0, 1)
    except Exception:
        return -1.0, -1.0


def _trim_ram() -> None:
    """Libera referencias Python y devuelve páginas libres al SO (glibc)."""
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


# Colecciones protegidas que NUNCA deben excluirse ni podarse
PROTECTED_COLS = frozenset({
    "09_VIDEO_Produccion_Camaras",
    "V1_Institucional",
    "V2_Walkthrough_Drone",
    "00_Slot_Edificio_IUAC_M1_M2",
    "00_Camaras_y_Referencia",
    "SEC_01_Edificio_IUAC_Fachada_y_Estructura",
    "SEC_08_Iluminacion_Global_y_Camaras",
})

_ZONE_EXACT_EXCLUDES: dict[str, frozenset[str]] = {
    "EXTERIOR_SVBC_M3": frozenset({
        "PB_Ala_Este_02B_Integrada",
        "PB_02B_Techos_LED",
        "M6_PB_RAO_Corregido",
        "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada",
        "M5_APP_Simulador_Interior",
        "M5_APP_Reforma_Arquitectonica",
        "M5_APP_Iluminacion_y_Camaras",
        "M1_Piso2_APP_Integrado",
        "M2_TWR_Interior_Realista",
        "M2_TWR_Iluminacion_y_Camaras",
        "07b_Int_Recorrido_Aeropuerto",
        "M3_Comedor_Integrado",
        "Comedor_Mobiliario_Mesas_Sillas",
        "Comedor_Cocina_Equipamiento",
        "Comedor_Sanitarios_Equipamiento",
        "Realismo_Volumetria_Hero",
        "SEC_02_Interiores_IUAC",
        "SEC_04B_Comedor_Interior",
        "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
    "INTERIOR_PB": frozenset({
        "M1_PA_Planta_Alta_Integrada",
        "M5_APP_Simulador_Interior",
        "M5_APP_Reforma_Arquitectonica",
        "M5_APP_Iluminacion_y_Camaras",
        "M1_Piso2_APP_Integrado",
        "M2_TWR_Interior_Realista",
        "M2_TWR_Iluminacion_y_Camaras",
        "M3_Comedor_Integrado",
        "04_Cancha_FIBA_y_Cubierta",
        "Comedor_Mobiliario_Mesas_Sillas",
        "Comedor_Cocina_Equipamiento",
        "Comedor_Sanitarios_Equipamiento",
        "Realismo_Cloud_Gobo",
        "Realismo_Volumetria_Hero",
        "SEC_02B_PA_Planta_Alta",
        "SEC_02C_Piso2_Simulador_APP",
        "SEC_02D_Piso3_Torre_TWR",
        "SEC_04_Macro_Zona_Deportiva_y_Comedor",
        "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",
        "SEC_06_Vegetacion_y_Suelos_Cercanos",
        "SEC_07_Entorno_50km_y_Horizonte",
        "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
    "INTERIOR_PA": frozenset({
        "PB_Ala_Este_02B_Integrada",
        "PB_02B_Techos_LED",
        "M6_PB_RAO_Corregido",
        "M1_PB_Ala_Este_Integrada",
        "M5_APP_Simulador_Interior",
        "M5_APP_Reforma_Arquitectonica",
        "M5_APP_Iluminacion_y_Camaras",
        "M1_Piso2_APP_Integrado",
        "M2_TWR_Interior_Realista",
        "M2_TWR_Iluminacion_y_Camaras",
        "M3_Comedor_Integrado",
        "04_Cancha_FIBA_y_Cubierta",
        "Comedor_Mobiliario_Mesas_Sillas",
        "Comedor_Cocina_Equipamiento",
        "Comedor_Sanitarios_Equipamiento",
        "Realismo_Cloud_Gobo",
        "SEC_02A_PB_Ala_Este",
        "SEC_02C_Piso2_Simulador_APP",
        "SEC_02D_Piso3_Torre_TWR",
        "SEC_03_Vialidad_Estacionamiento_y_Accesos",
        "SEC_04_Macro_Zona_Deportiva_y_Comedor",
        "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",
        "SEC_06_Vegetacion_y_Suelos_Cercanos",
        "SEC_07_Entorno_50km_y_Horizonte",
        "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
    "INTERIOR_APP": frozenset({
        "PB_Ala_Este_02B_Integrada",
        "PB_02B_Techos_LED",
        "M6_PB_RAO_Corregido",
        "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada",
        "M2_TWR_Interior_Realista",
        "M2_TWR_Iluminacion_y_Camaras",
        "07b_Int_Recorrido_Aeropuerto",
        "M3_Comedor_Integrado",
        "04_Cancha_FIBA_y_Cubierta",
        "Comedor_Mobiliario_Mesas_Sillas",
        "Comedor_Cocina_Equipamiento",
        "Comedor_Sanitarios_Equipamiento",
        "Realismo_Cloud_Gobo",
        "SEC_02A_PB_Ala_Este",
        "SEC_02B_PA_Planta_Alta",
        "SEC_02D_Piso3_Torre_TWR",
        "SEC_02E_Recorrido_Comun",
        "SEC_03_Vialidad_Estacionamiento_y_Accesos",
        "SEC_04_Macro_Zona_Deportiva_y_Comedor",
        "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",
        "SEC_06_Vegetacion_y_Suelos_Cercanos",
        "SEC_07_Entorno_50km_y_Horizonte",
        "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
    "INTERIOR_TWR": frozenset({
        "PB_Ala_Este_02B_Integrada",
        "PB_02B_Techos_LED",
        "M6_PB_RAO_Corregido",
        "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada",
        "M5_APP_Simulador_Interior",
        "M5_APP_Reforma_Arquitectonica",
        "M5_APP_Iluminacion_y_Camaras",
        "M1_Piso2_APP_Integrado",
        "07b_Int_Recorrido_Aeropuerto",
        "Comedor_Mobiliario_Mesas_Sillas",
        "Comedor_Cocina_Equipamiento",
        "Comedor_Sanitarios_Equipamiento",
        "M3_Comedor_Integrado",
        "SEC_02A_PB_Ala_Este",
        "SEC_02B_PA_Planta_Alta",
        "SEC_02C_Piso2_Simulador_APP",
        "SEC_02E_Recorrido_Comun",
        "SEC_04B_Comedor_Interior",
        "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
    "COMEDOR_INTERIOR": frozenset({
        "01_Ext_Ala_Derecha_IUAC",
        "02_Ext_Torre_Vidrio_y_TWR",
        "03_Ext_Cuerpo_Central_BAER",
        "04_Ext_Ala_Izquierda_Guardia",
        "05_Ext_Fachada_Airside",
        "07_Respaldo_Interior_Temporal",
        "M1_Empalmes_y_Huecos",
        "Realismo_Luz_Marquesina_BAER",
        "Realismo_Light_Portals",
        "PB_Ala_Este_02B_Integrada",
        "PB_02B_Techos_LED",
        "M6_PB_RAO_Corregido",
        "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada",
        "M5_APP_Simulador_Interior",
        "M5_APP_Reforma_Arquitectonica",
        "M5_APP_Iluminacion_y_Camaras",
        "M1_Piso2_APP_Integrado",
        "M2_TWR_Interior_Realista",
        "M2_TWR_Iluminacion_y_Camaras",
        "07b_Int_Recorrido_Aeropuerto",
        "Realismo_Cloud_Gobo",
        "Realismo_Volumetria_Hero",
        "SEC_02_Interiores_IUAC",
        "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",
        "SEC_07_Entorno_50km_y_Horizonte",
        "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
}

_PRESET_MEMORY_PRUNE: dict[str, frozenset[str]] = {
    "VIDEO2_PARTE_1": frozenset({
        "M3_Comedor_Integrado",
        "SEC_04B_Comedor_Interior",
        "04_Cancha_FIBA_y_Cubierta",
        "Comedor_Mobiliario_Mesas_Sillas",
        "Comedor_Cocina_Equipamiento",
        "Comedor_Sanitarios_Equipamiento",
        "M2_TWR_Interior_Realista",
        "M2_TWR_Iluminacion_y_Camaras",
        "SEC_02D_Piso3_Torre_TWR",
    }),
    "VIDEO2_PARTE_2": frozenset({
        "PB_Ala_Este_02B_Integrada",
        "PB_02B_Techos_LED",
        "SEC_02A_PB_Ala_Este",
        "M6_PB_RAO_Corregido",
        "M1_PA_Planta_Alta_Integrada",
        "SEC_02B_PA_Planta_Alta",
        "M5_APP_Simulador_Interior",
        "M5_APP_Reforma_Arquitectonica",
        "M5_APP_Iluminacion_y_Camaras",
        "M1_Piso2_APP_Integrado",
        "SEC_02C_Piso2_Simulador_APP",
    }),
}


def _load_sectores_module():
    """Carga scripts/iuac_core/sectores.py via importlib si esta disponible junto al repo."""
    import importlib.util

    cached = sys.modules.get("iuac_core_sectores_video")
    if cached is not None:
        return cached
    here = Path(__file__).resolve()
    candidates = [
        here.parents[1] / "scripts" / "iuac_core" / "sectores.py",
        here.parent / "sectores.py",
        Path("/content/scripts/iuac_core/sectores.py"),
    ]
    for cand in candidates:
        if cand.is_file():
            try:
                spec = importlib.util.spec_from_file_location("iuac_core_sectores_video", str(cand))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    sys.modules["iuac_core_sectores_video"] = mod
                    spec.loader.exec_module(mod)
                    return mod
            except Exception as exc:
                print(f"[video_render] WARN no se pudo cargar sectores.py ({cand}): {exc}")
    return None


def _sun_protected_cols() -> set[str]:
    protected: set[str] = set()
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun is not None:
        for col in sun.users_collection:
            protected.add(col.name)
    iuac_root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    if iuac_root is not None:
        for col in iuac_root.users_collection:
            protected.add(col.name)
    return protected


def _find_marker_cam_name(scene: bpy.types.Scene, frame: int) -> str:
    markers = [m for m in scene.timeline_markers if m.camera is not None and m.frame <= frame]
    if markers:
        best = max(markers, key=lambda m: m.frame)
        return best.camera.name
    return scene.camera.name if scene.camera else ""


def classify_zone(frame: int, cam_name: str = "") -> str:
    cn = (cam_name or "").upper()
    if "V1_S03" in cn or "V2_C1_" in cn or (337 <= frame <= 528) or (2001 <= frame <= 2840):
        return "INTERIOR_PB"
    if "V1_S04" in cn or "V2_C2_" in cn or (529 <= frame <= 696) or (2841 <= frame <= 3680):
        return "INTERIOR_PA"
    if "V1_S05" in cn or "V2_C3_S01" in cn or (697 <= frame <= 888) or (3681 <= frame <= 4120):
        return "INTERIOR_APP"
    if "V1_S07" in cn or "V2_C4_" in cn or (1033 <= frame <= 1248) or (4401 <= frame <= 5000):
        return "INTERIOR_TWR"
    if "V2_C6_S01" in cn or (5721 <= frame <= 6120):
        return "COMEDOR_INTERIOR"
    return "EXTERIOR_SVBC_M3"


def _should_exclude_col(col_name: str, zone: str, protected: set[str]) -> bool:
    if col_name in protected:
        return False
    if col_name in _ZONE_EXACT_EXCLUDES.get(zone, frozenset()):
        return True
    if zone in ("INTERIOR_PB", "INTERIOR_PA", "INTERIOR_APP"):
        if col_name.startswith(("Comedor_", "M3_", "INTB_")):
            return True
    return False


def _snapshot_collection_visibility(
    layer_col: bpy.types.LayerCollection,
) -> tuple[dict[str, bool], dict[str, bool]]:
    """Guarda el estado original de exclude / hide_render para NUNCA reactivar colecciones ocultas."""
    orig_exclude: dict[str, bool] = {}
    orig_hide: dict[str, bool] = {}

    def _walk(lc: bpy.types.LayerCollection) -> None:
        col = lc.collection
        orig_exclude[col.name] = bool(lc.exclude)
        orig_hide[col.name] = bool(col.hide_render)
        for ch in lc.children:
            _walk(ch)

    _walk(layer_col)
    return orig_exclude, orig_hide


def _apply_layer_excludes(
    layer_col: bpy.types.LayerCollection,
    zone: str,
    protected: set[str],
    orig_exclude: dict[str, bool],
    orig_hide: dict[str, bool],
    parent_excluded: bool = False,
) -> int:
    sectores_mod = _load_sectores_module()
    if sectores_mod is not None and not parent_excluded:
        try:
            res = sectores_mod.aplicar_perfil_sector(
                bpy.context.scene,
                zone,
                view_layer=bpy.context.view_layer,
                orig_exclude=orig_exclude,
                protected_cols=protected,
                sync_compositor=True,
            )
            return int(res.get("colecciones_modificadas", 0))
        except Exception as exc:
            print(f"[video_render] WARN sectores.py fallo ({exc}); usando fallback interno")

    col = layer_col.collection
    exclude_here = parent_excluded or _should_exclude_col(col.name, zone, protected)
    if col.name in protected:
        exclude_here = False
    eff_exclude = orig_exclude.get(col.name, False) or exclude_here
    eff_hide = orig_hide.get(col.name, False) or exclude_here
    changed = 0
    if layer_col.exclude != eff_exclude:
        layer_col.exclude = eff_exclude
        changed += 1
    if col.hide_render != eff_hide:
        col.hide_render = eff_hide
    for ch in layer_col.children:
        changed += _apply_layer_excludes(
            ch, zone, protected, orig_exclude, orig_hide, parent_excluded=eff_exclude
        )
    return changed


def _check_png_brightness(png_path: Path) -> tuple[float, float]:
    """Devuelve (mean, max) aproximados en [0, 1] muestreando ~2000 píxeles RGB."""
    img = bpy.data.images.load(str(png_path), check_existing=False)
    try:
        px = img.pixels[:]
        total_px = len(px) // 4
        if total_px <= 0:
            return 0.0, 0.0
        step = max(1, total_px // 2000)
        s = 0.0
        mx = 0.0
        cnt = 0
        for i in range(0, total_px, step):
            base = i * 4
            r, g, b = px[base], px[base + 1], px[base + 2]
            v = (r + g + b) / 3.0
            s += v
            if r > mx:
                mx = r
            if g > mx:
                mx = g
            if b > mx:
                mx = b
            cnt += 1
        return (s / cnt if cnt else 0.0), mx
    finally:
        bpy.data.images.remove(img)


def prune_unused_collections_in_memory(preset: str, protected: set[str]) -> int:
    """Elimina EN MEMORIA colecciones que este preset jamás visita para ahorrar RAM T4."""
    targets = _PRESET_MEMORY_PRUNE.get(preset)
    if not targets:
        return 0
    removed = 0
    for col_name in sorted(targets):
        if col_name in protected:
            continue
        col = bpy.data.collections.get(col_name)
        if col is None:
            continue
        for ch in list(col.children_recursive):
            for ob in list(ch.objects):
                bpy.data.objects.remove(ob, do_unlink=True)
            if ch.name in bpy.data.collections:
                bpy.data.collections.remove(ch)
        for ob in list(col.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(col)
        removed += 1
    if removed > 0:
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            pass
        _trim_ram()
    rss, peak = _mem_mb()
    print(f"[video_render] Poda en memoria ({preset}): {removed} colecciones eliminadas | RAM RSS={rss} MB | Peak={peak} MB")
    return removed


def clean_zero_byte_pngs(output_dir: Path) -> int:
    removed = 0
    for p in output_dir.glob("*.png"):
        try:
            if p.is_file() and p.stat().st_size == 0:
                p.unlink()
                removed += 1
        except Exception:
            pass
    return removed


def configure_cycles_gpu(scene: bpy.types.Scene, preferred_backend: str = "AUTO") -> tuple[str, list[str]]:
    prefs = bpy.context.preferences
    cycles_addon = prefs.addons.get("cycles")
    if cycles_addon is None:
        raise RuntimeError("El addon 'cycles' no está habilitado.")
    cycles_prefs = cycles_addon.preferences

    if preferred_backend == "CUDA":
        candidates = ("CUDA",)
    elif preferred_backend == "OPTIX":
        candidates = ("OPTIX", "CUDA")
    else:
        candidates = ("OPTIX", "CUDA")

    selected = None
    active_gpus: list[str] = []
    for backend in candidates:
        try:
            cycles_prefs.compute_device_type = backend
            cycles_prefs.get_devices()
        except Exception as exc:
            print(f"[video_render] Backend {backend} no disponible: {exc}")
            continue
        gpus = [d for d in cycles_prefs.devices if d.type != "CPU"]
        if not gpus:
            print(f"[video_render] Backend {backend} sin GPUs.")
            continue
        for dev in cycles_prefs.devices:
            if dev.type == "CPU":
                dev.use = False
            else:
                dev.use = True
                active_gpus.append(f"{dev.name} ({dev.type})")
        selected = backend
        break

    scene.render.engine = "CYCLES"
    if selected and active_gpus:
        scene.cycles.device = "GPU"
        return selected, active_gpus

    cycles_prefs.compute_device_type = "NONE"
    cycles_prefs.get_devices()
    for dev in cycles_prefs.devices:
        dev.use = dev.type == "CPU"
    scene.cycles.device = "CPU"
    print("[video_render][AVISO] No hay GPU OPTIX/CUDA; usando CPU.", file=sys.stderr)
    return "CPU", []


def apply_zone_cycles_profile(
    scene: bpy.types.Scene,
    zone: str,
    base_tex_limit: str,
    grain_mode: str,
    is_rife: bool,
) -> None:
    is_ext = (zone == "EXTERIOR_SVBC_M3")
    if is_ext:
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 3
        scene.cycles.glossy_bounces = 3
        scene.cycles.transmission_bounces = 4
        scene.cycles.transparent_max_bounces = 12
        if hasattr(scene.cycles, "volume_bounces"):
            scene.cycles.volume_bounces = 0
        if hasattr(scene.cycles, "use_light_tree"):
            scene.cycles.use_light_tree = False
        scene.cycles.tile_size = 1024
        scene.cycles.texture_limit_render = base_tex_limit
    else:
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 5
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 6
        scene.cycles.transparent_max_bounces = 12
        if hasattr(scene.cycles, "volume_bounces"):
            scene.cycles.volume_bounces = 0
        if hasattr(scene.cycles, "use_light_tree"):
            # Benchmark Tesla T4 2026-12-26: lt=False + tile=1024 gano en pb_02b (-9.7%)
            scene.cycles.use_light_tree = (zone not in ("INTERIOR_PB",))
        scene.cycles.tile_size = 1024
        # En Colab T4 (12.7 GB RAM), PB_02B debe usar 1024 para evitar OOM
        scene.cycles.texture_limit_render = "1024" if zone == "INTERIOR_PB" else base_tex_limit

    if scene.use_nodes and scene.node_tree:
        gm = scene.node_tree.nodes.get("IUAC_LD2_GrainMix")
        if gm is not None:
            want_grain = (grain_mode == "on") or (grain_mode == "auto" and not is_rife)
            gm.mute = not want_grain
            if want_grain:
                gm.blend_type = "OVERLAY" if is_ext else "LINEAR_LIGHT"
                gm.inputs[0].default_value = 0.012 if is_ext else 0.015


def configure_render(
    scene: bpy.types.Scene,
    engine: str,
    cfg: dict[str, Any],
    samples: int,
    noise_threshold: float,
    overwrite: bool,
    simplify_subdiv: int = 0,
    texture_limit: str = "1024",
    preferred_backend: str = "AUTO",
    view_transform: str = "AgX",
    look: str = "AgX - Medium High Contrast",
    use_motion_blur: bool = True,
    res_x: int = 1920,
    res_y: int = 1080,
    filter_width: float = 1.12,
    tile_size: int = 512,
    shutter: float = 0.5,
) -> tuple[str, str]:
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.render.fps_base = 1.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    try:
        scene.view_settings.view_transform = view_transform
        try:
            scene.view_settings.look = look
        except Exception:
            scene.view_settings.look = "None"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "None"
    scene.render.use_motion_blur = bool(use_motion_blur)
    scene.render.motion_blur_shutter = float(shutter)
    scene.render.use_overwrite = overwrite
    scene.render.use_placeholder = not overwrite
    scene.render.use_persistent_data = True
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = max(0, simplify_subdiv)
    scene.render.simplify_subdivision_render = max(0, simplify_subdiv)
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2

    if engine == "EEVEE":
        scene.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
        if hasattr(scene.eevee, "use_gtao"):
            scene.eevee.use_gtao = True
            scene.eevee.use_ssr = True
            scene.eevee.use_soft_shadows = True
        scene.eevee.taa_render_samples = max(8, samples if samples > 0 else 32)
        return "EEVEE", "NONE"

    backend, gpus = configure_cycles_gpu(scene, preferred_backend=preferred_backend)
    scene.cycles.samples = max(1, samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = max(0.001, noise_threshold)
    if hasattr(scene.cycles, "adaptive_min_samples"):
        scene.cycles.adaptive_min_samples = min(16, max(1, samples))
    scene.cycles.use_animated_seed = True
    if hasattr(scene.cycles, "pixel_filter_type"):
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    if hasattr(scene.cycles, "filter_width"):
        scene.cycles.filter_width = float(filter_width)
    scene.cycles.max_bounces = int(cfg["max_bounces"])
    scene.cycles.diffuse_bounces = int(cfg["diffuse_bounces"])
    scene.cycles.glossy_bounces = int(cfg["glossy_bounces"])
    scene.cycles.transmission_bounces = int(cfg["transmission_bounces"])
    scene.cycles.transparent_max_bounces = int(cfg["transparent_max_bounces"])
    if hasattr(scene.cycles, "volume_bounces"):
        scene.cycles.volume_bounces = 0
    scene.cycles.use_auto_tile = True
    scene.cycles.tile_size = int(tile_size)
    scene.cycles.texture_limit_render = texture_limit
    scene.cycles.use_light_tree = True
    scene.cycles.debug_use_spatial_splits = False
    scene.cycles.use_denoising = True
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(scene.cycles, "denoising_prefilter"):
        scene.cycles.denoising_prefilter = "ACCURATE"

    # OPENIMAGEDENOISE (acelerado en GPU en Blender 4.5.9 LTS, estable en 3.6)
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = (bpy.app.version >= (4, 1, 0))
        denoiser_used = "OPENIMAGEDENOISE"
    except Exception:
        scene.cycles.use_denoising = False
        denoiser_used = "OFF"

    rss, peak = _mem_mb()
    print(
        f"[video_render] Blender {bpy.app.version_string} | {scene.view_settings.view_transform}/{scene.view_settings.look} | "
        f"CYCLES {backend} GPUs={gpus} | Denoiser={denoiser_used} (RGB_ALBEDO_NORMAL) | "
        f"Res={res_x}x{res_y} | Filter={filter_width} | Tile={tile_size} | "
        f"Samples={scene.cycles.samples} | Noise={scene.cycles.adaptive_threshold} | "
        f"Bounces={scene.cycles.max_bounces}/{scene.cycles.diffuse_bounces}/{scene.cycles.glossy_bounces}/{scene.cycles.transmission_bounces}/{scene.cycles.transparent_max_bounces} | "
        f"TexLimit={scene.cycles.texture_limit_render} | LightTree={scene.cycles.use_light_tree} | "
        f"MotionBlur={scene.render.use_motion_blur}(shutter={shutter}) | RAM RSS={rss} MB | Peak={peak} MB"
    )
    return backend, denoiser_used


def sync_marker_camera(scene: bpy.types.Scene, frame: int) -> str:
    """Garantiza que la cámara activa coincida con el timeline_marker vigente."""
    markers = [m for m in scene.timeline_markers if m.camera is not None and m.frame <= frame]
    if markers:
        best = max(markers, key=lambda m: m.frame)
        if scene.camera != best.camera:
            scene.camera = best.camera
        return best.camera.name
    return scene.camera.name if scene.camera else "NONE"


def write_progress(path: Path, payload: dict[str, Any]) -> None:
    payload["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def build_frame_list(cfg: dict[str, Any], args: argparse.Namespace) -> list[int]:
    if args.start > 0 or args.end > 0:
        f_start = args.start if args.start > 0 else int(cfg["start"])
        f_end = args.end if args.end > 0 else int(cfg["end"])
        if f_end < f_start:
            raise ValueError(f"Rango inválido: {f_start}..{f_end}")
        return list(range(f_start, f_end + 1, max(1, args.step)))
    if cfg.get("frames") is not None:
        return [int(f) for f in cfg["frames"]]
    return list(range(int(cfg["start"]), int(cfg["end"]) + 1, max(1, args.step)))


def main() -> int:
    args = parse_args()
    cfg = PRESETS[args.preset]
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    progress_path = (
        Path(args.progress_json).resolve()
        if args.progress_json.strip()
        else output_dir / f"progress_{args.preset}.json"
    )

    removed_empty = clean_zero_byte_pngs(output_dir)
    if removed_empty:
        print(f"[video_render] Limpiados {removed_empty} placeholders PNG de 0 bytes.")

    scene = bpy.context.scene
    protected_cols = set(PROTECTED_COLS) | _sun_protected_cols()
    orig_exclude, orig_hide = _snapshot_collection_visibility(bpy.context.view_layer.layer_collection)
    samples = args.samples if args.samples > 0 else int(cfg["samples"])
    noise_th = args.noise_threshold if args.noise_threshold > 0 else float(cfg["noise_threshold"])
    if args.rife_mode:
        args.step = max(2, int(args.step))
    eff_shutter = args.shutter if args.shutter > 0 else (0.25 if (args.rife_mode or args.step >= 2) else 0.50)
    is_rife_clean = bool(args.rife_mode or args.step >= 2)
    backend, denoiser = configure_render(
        scene, args.engine, cfg, samples, noise_th, args.overwrite,
        args.simplify_subdiv, args.texture_limit, args.backend,
        args.view_transform, args.look, (not args.no_motion_blur),
        args.res_x, args.res_y, args.filter_width, args.tile_size, eff_shutter,
    )

    if args.start == 0 and args.end == 0:
        prune_unused_collections_in_memory(args.preset, protected_cols)

    frames = build_frame_list(cfg, args)
    total = len(frames)
    completed = 0
    skipped = 0
    brightness_verified = False
    t0 = time.time()
    render_times: list[float] = []
    current_zone: str | None = None

    write_progress(
        progress_path,
        {
            "preset": args.preset,
            "status": "running",
            "completed": 0,
            "skipped": 0,
            "total": total,
            "percent": 0.0,
            "elapsed_s": 0.0,
            "sec_per_frame": 0.0,
            "eta_min": 0.0,
            "last_frame": None,
            "engine": args.engine,
            "backend": backend,
            "denoiser": denoiser,
            "output_dir": str(output_dir),
        },
    )

    for idx, frame in enumerate(frames, start=1):
        out_file = output_dir / f"frame_{frame:04d}.png"
        if (not args.overwrite) and out_file.is_file() and out_file.stat().st_size > 0:
            skipped += 1
            if idx % 10 == 0 or idx == total:
                elapsed = time.time() - t0
                avg = (sum(render_times) / len(render_times)) if render_times else 0.0
                rem = total - (completed + skipped)
                write_progress(
                    progress_path,
                    {
                        "preset": args.preset,
                        "status": "running",
                        "completed": completed,
                        "skipped": skipped,
                        "total": total,
                        "percent": round(100.0 * (completed + skipped) / max(1, total), 2),
                        "elapsed_s": round(elapsed, 1),
                        "sec_per_frame": round(avg, 2),
                        "eta_min": round((avg * rem) / 60.0, 2) if avg > 0 else 0.0,
                        "last_frame": frame,
                        "engine": args.engine,
                        "backend": backend,
                        "denoiser": denoiser,
                        "output_dir": str(output_dir),
                    },
                )
            continue

        scene.frame_set(frame)
        cam_name = sync_marker_camera(scene, frame)
        zone = classify_zone(frame, cam_name)
        if zone != current_zone:
            changed = _apply_layer_excludes(
                bpy.context.view_layer.layer_collection, zone, protected_cols, orig_exclude, orig_hide
            )
            if args.engine == "CYCLES":
                apply_zone_cycles_profile(scene, zone, args.texture_limit, args.grain_mode, is_rife_clean)
            current_zone = zone
            _trim_ram()
            rss, peak = _mem_mb()
            print(
                f"[video_render] Zona -> {zone} (frame {frame}, cols_actualizadas={changed}, "
                f"light_tree={getattr(scene.cycles, 'use_light_tree', None)}, tex={getattr(scene.cycles, 'texture_limit_render', None)}) "
                f"| RAM RSS={rss} MB | Peak={peak} MB"
            )

        # Si el siguiente frame pendiente cambia de zona, liberar BVH/texturas persistentes al cerrar este frame
        next_zone = zone
        for nf in frames[idx:]:
            nf_out = output_dir / f"frame_{nf:04d}.png"
            if args.overwrite or not (nf_out.is_file() and nf_out.stat().st_size > 0):
                next_zone = classify_zone(nf, _find_marker_cam_name(scene, nf))
                break
        scene.render.use_persistent_data = (next_zone == zone) and not (zone == "INTERIOR_PB" and args.res_x >= 2000)
        scene.render.filepath = str(out_file)

        tf = time.time()
        try:
            bpy.ops.render.render(write_still=True)
        except Exception as exc:
            write_progress(
                progress_path,
                {
                    "preset": args.preset,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "completed": completed,
                    "skipped": skipped,
                    "total": total,
                    "percent": round(100.0 * (completed + skipped) / max(1, total), 2),
                    "elapsed_s": round(time.time() - t0, 1),
                    "last_frame": frame,
                    "engine": args.engine,
                    "backend": backend,
                    "denoiser": denoiser,
                    "output_dir": str(output_dir),
                },
            )
            raise

        dt = time.time() - tf
        if not brightness_verified and out_file.is_file() and out_file.stat().st_size > 0:
            mean_v, max_v = _check_png_brightness(out_file)
            print(f"[video_render] Brillo F{frame:04d}: mean={mean_v:.4f} max={max_v:.4f} ({backend}/{denoiser})")
            if max_v < 0.02 and args.engine == "CYCLES" and backend == "OPTIX":
                print("[video_render][AVISO] Frame negro en OPTIX; cambiando automáticamente a CUDA + OPENIMAGEDENOISE...")
                out_file.unlink(missing_ok=True)
                backend, gpus = configure_cycles_gpu(scene, preferred_backend="CUDA")
                scene.cycles.denoiser = "OPENIMAGEDENOISE"
                denoiser = "OPENIMAGEDENOISE"
                scene.render.use_persistent_data = False
                tf_retry = time.time()
                bpy.ops.render.render(write_still=True)
                dt = time.time() - tf_retry
                mean_v, max_v = _check_png_brightness(out_file)
                print(f"[video_render] Brillo F{frame:04d} (reintento {backend}/{denoiser}): mean={mean_v:.4f} max={max_v:.4f}")
                scene.render.use_persistent_data = (next_zone == zone) and not (zone == "INTERIOR_PB" and args.res_x >= 2000)
            if max_v < 0.02:
                raise RuntimeError(
                    f"Frame {frame} salió negro (mean={mean_v:.4f}, max={max_v:.4f}) incluso en {backend}/{denoiser}. "
                    "Abortando para no desperdiciar GPU."
                )
            brightness_verified = True

        render_times.append(dt)
        completed += 1
        if completed == 1 or idx % 10 == 0 or idx == total:
            elapsed = time.time() - t0
            avg = sum(render_times) / len(render_times)
            rem = total - (completed + skipped)
            eta_min = (avg * rem) / 60.0
            rss, peak = _mem_mb()
            print(
                f"[video_render] {args.preset} frame {frame} ({cam_name}) "
                f"| {completed+skipped}/{total} ({100.0*(completed+skipped)/total:.1f}%) "
                f"| {dt:.2f}s/f (avg {avg:.2f}s) | ETA {eta_min:.1f} min | RAM RSS={rss} MB | Peak={peak} MB"
            )
            write_progress(
                progress_path,
                {
                    "preset": args.preset,
                    "status": "running",
                    "completed": completed,
                    "skipped": skipped,
                    "total": total,
                    "percent": round(100.0 * (completed + skipped) / max(1, total), 2),
                    "elapsed_s": round(elapsed, 1),
                    "sec_per_frame": round(avg, 2),
                    "eta_min": round(eta_min, 2),
                    "last_frame": frame,
                    "engine": args.engine,
                    "backend": backend,
                    "denoiser": denoiser,
                    "output_dir": str(output_dir),
                },
            )

    elapsed = time.time() - t0
    avg = (sum(render_times) / len(render_times)) if render_times else 0.0
    write_progress(
        progress_path,
        {
            "preset": args.preset,
            "status": "done",
            "completed": completed,
            "skipped": skipped,
            "total": total,
            "percent": 100.0,
            "elapsed_s": round(elapsed, 1),
            "sec_per_frame": round(avg, 2),
            "eta_min": 0.0,
            "last_frame": frames[-1] if frames else None,
            "engine": args.engine,
            "backend": backend,
            "denoiser": denoiser,
            "output_dir": str(output_dir),
        },
    )
    print(f"[video_render] COMPLETADO {args.preset}: render={completed}, omitidos={skipped}, tiempo={elapsed:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
