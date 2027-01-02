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
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import bpy  # type: ignore
except ImportError:
    bpy = None  # Allows pure-Python helpers (e.g. frame_rel_path) to be tested without Blender


def frame_rel_path(frame_num: int, shard_size: int = 0) -> Path:
    """Devuelve la ruta relativa de un frame, con sharding part_XX/frame_XXXXX.png si shard_size > 0."""
    f = int(frame_num)
    ss = int(shard_size or 0)
    if ss > 0:
        part_idx = max(0, (f - 1) // ss)
        return Path(f"part_{part_idx:02d}") / f"frame_{f:05d}.png"
    return Path(f"frame_{f:04d}.png")


def _copy_atomic_retry(src: Path, dst: Path, retries: int = 3, base_delay: float = 1.0) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            tmp = dst.with_suffix(dst.suffix + f".{os.getpid()}.part")
            shutil.copy2(src, tmp)
            if tmp.stat().st_size != src.stat().st_size:
                tmp.unlink(missing_ok=True)
                raise IOError(f"Incomplete copy: {src} -> {dst}")
            os.replace(tmp, dst)
            return
        except OSError as exc:
            last_exc = exc
            if attempt + 1 < retries:
                time.sleep(base_delay * (2 ** attempt))
    if last_exc is not None:
        raise last_exc


VL_MAP_10: dict[str, str] = {
    "exterior_day": "VL_Exterior_Aereo_50km",
    "exterior_golden": "VL_Exterior_Aereo_50km",
    "staircase_fpv": "VL_Interior_PA",
    "planta_alta": "VL_Interior_PA",
    "pb_02b": "VL_Interior_PB_Ala_Este",
    "pb_02b_extview": "VL_Interior_PB_Ala_Este",
    "app_m5": "VL_Interior_APP",
    "twr_transition": "VL_Interior_TWR",
    "twr_sim": "VL_Interior_TWR",
    "twr_real_golden": "VL_Interior_TWR",
}

PRESETS: dict[str, dict[str, Any]] = {
    "VIDEO_CONTINUO_AUTO_QUEUE": {
        "subdir": "recorrido_continuo_720p_256_512spp_30fps",
        "start": 1,
        "end": 9772,
        "frames": None,
        "samples": 256,
        "noise_threshold": 0.010,
        "max_bounces": 10,
        "diffuse_bounces": 4,
        "glossy_bounces": 5,
        "transmission_bounces": 8,
        "transparent_max_bounces": 16,
    },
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
    p.add_argument("--existing-dir", default="", help="Directorio adicional donde verificar frames ya terminados para omitir.")
    p.add_argument("--engine", choices=["CYCLES", "EEVEE"], default="CYCLES")
    p.add_argument("--start", type=int, default=0, help="Override frame inicial (0 = preset).")
    p.add_argument("--end", type=int, default=0, help="Override frame final (0 = preset).")
    p.add_argument("--samples", type=int, default=0, help="Override muestras (0 = preset).")
    p.add_argument("--noise-threshold", type=float, default=0.0, help="Override noise threshold (0 = preset).")
    p.add_argument("--adaptive-min-samples", type=int, default=0, help="Override adaptive_min_samples (0 = auto).")
    p.add_argument("--fps", type=int, default=0, help="Override fps (0 = preservar fps de la escena).")
    p.add_argument("--step", type=int, default=1, help="Paso de frames (default: 1; use 2 en --rife-mode).")
    p.add_argument("--res-x", type=int, default=1920, help="Resolución horizontal (default: 1920).")
    p.add_argument("--res-y", type=int, default=1080, help="Resolución vertical (default: 1080).")
    p.add_argument("--meta-json", default="", help="Ruta a video_continuo_30fps_meta.json para mapeo frame->zona.")
    p.add_argument("--zone-override", default="", help="Fuerza una de las 10 zonas reales para todo el chunk.")
    p.add_argument("--golden-hdri", default="", help="Ruta a HDRI Golden EXR para twr_real_golden / exterior_golden.")
    p.add_argument("--sync-drive-dir", default="", help="Destino Google Drive para sync atomico periodico.")
    p.add_argument("--sync-every", type=int, default=4, help="Sincronizar frames nuevos a Drive cada N frames.")
    p.add_argument("--shard-size", type=int, default=0, help="Si >0, guarda en part_XX/frame_XXXXX.png.")
    p.add_argument("--filter-width", type=float, default=1.00, help="Blackman-Harris pixel filter width (default: 1.00).")
    p.add_argument("--tile-size", type=int, default=0, help="Cycles auto-tile size (0=auto: 512 en >=3200px, 1024 en <=2560px).")
    p.add_argument("--shutter", type=float, default=0.0, help="Motion blur shutter (0=auto: 0.25 en RIFE/step>=2, 0.50 en step=1).")
    p.add_argument("--rife-mode", action="store_true", help="Fuerza step>=2, shutter=0.25 y apaga grano compositor pre-RIFE.")
    p.add_argument("--grain-mode", choices=["auto", "off", "on"], default="auto", help="Control del nodo IUAC_LD2_GrainMix.")
    p.add_argument("--simplify-subdiv", type=int, default=0, help="Límite SUBSURF en render para estabilidad T4 (default: 0).")
    p.add_argument(
        "--texture-limit",
        choices=["OFF", "NONE", "256", "512", "1024", "2048", "4096"],
        default="OFF",
        help="Límite de texturas en Cycles (default: OFF para paquete desempaquetado L8).",
    )
    p.add_argument(
        "--view-transform",
        choices=["AgX"],
        default="AgX",
        help="Color management transform obligatorio: AgX en Blender 4.5+.",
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
        default="OPTIX",
        help="Backend GPU Cycles (default: OPTIX con fallback sin pérdida a CUDA).",
    )
    p.add_argument("--prune-excluded", action="store_true", help="Poda en memoria colecciones excluidas si el chunk es mono-zona.")
    p.add_argument("--prune-single-zone", action="store_true", help="Alias de --prune-excluded para chunks homogéneos.")
    p.add_argument("--no-placeholder", action="store_true", help="Desactiva use_placeholder=True para evitar PNGs de 0 bytes.")
    p.add_argument("--frustum-cull", action="store_true", help="Aplica frustum culling seguro (unión cada ~10 frames en chunks mono-zona).")
    p.add_argument("--frustum-margin", type=float, default=0.30, help="Margen de seguridad del frustum culling (default: 0.30).")
    p.add_argument("--tex4k-dir", default="", help="Carpeta de texturas Hero 4K para swap dinámico en memoria.")
    p.add_argument("--max-4k-vram-mb", type=float, default=2800.0, help="Presupuesto extra VRAM para Swap 4K.")
    p.add_argument("--enable-b45-lookdev", action="store_true", help="Activa hook Principled BSDF v2 / Thin Film / weathering en memoria.")
    p.add_argument("--sky-mode", choices=["auto", "hdri4k", "nishita"], default="auto")
    p.add_argument("--handoff-path", default="", help="Ruta alternativa para T4_HANDOFF_NEEDED.json.")
    p.add_argument("--worker-id", default="colab_video_render")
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


def _load_iuac_module(mod_name: str, rel_subpath: str):
    import importlib.util

    cached = sys.modules.get(mod_name)
    if cached is not None:
        return cached
    here = Path(__file__).resolve()
    candidates = [
        here.parents[1] / rel_subpath,
        Path("/content/iuac_repo") / rel_subpath,
        Path("/content") / rel_subpath,
        Path("/content/drive/MyDrive/Planos IUAC") / rel_subpath,
    ]
    for cand in candidates:
        if cand.is_file():
            try:
                spec = importlib.util.spec_from_file_location(mod_name, str(cand))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    sys.modules[mod_name] = mod
                    spec.loader.exec_module(mod)
                    return mod
            except Exception as exc:
                print(f"[video_render] WARN no se pudo cargar {cand}: {exc}")
    return None


def _load_sectores_module():
    """Carga scripts/iuac_core/sectores.py via importlib si esta disponible junto al repo."""
    return _load_iuac_module("iuac_core_sectores_video", "scripts/iuac_core/sectores.py")


def _prune_excluded_in_memory_for_vl(target_vl: bpy.types.LayerCollection | None = None, protected: set[str] | None = None) -> tuple[int, int]:
    """Elimina en memoria objetos no alcanzables desde el ViewLayer activo (preservando instancias y GN)."""
    n_objs_before = len(bpy.data.objects)
    n_imgs_before = len(bpy.data.images)
    protected_objs: set[bpy.types.Object] = set()
    root_lc = target_vl if target_vl is not None else bpy.context.view_layer.layer_collection

    def _walk(lc: bpy.types.LayerCollection, parent_ex: bool = False) -> None:
        eff_ex = parent_ex or bool(lc.exclude)
        if not eff_ex and not lc.collection.hide_render:
            for o in lc.collection.objects:
                protected_objs.add(o)
        for ch in lc.children:
            _walk(ch, eff_ex)

    _walk(root_lc, False)
    for nm in ("INT_FINAL_Edificio_IUAC_Root", "Sol_SVBC_Barcelona", "SVBC_Pistas_15_33_y_02_20"):
        o = bpy.data.objects.get(nm)
        if o is not None and (nm != "SVBC_Pistas_15_33_y_02_20" or not (protected is None)):
            protected_objs.add(o)
    for o in bpy.data.objects:
        if o.type == "CAMERA" or o.name.startswith(("SB_TWR_", "M2_Sim_", "M2_EB810E_", "M2_Silla_Evaluador_")):
            protected_objs.add(o)

    template_cols: set[bpy.types.Collection] = set()
    seen_cols: set[bpy.types.Collection] = set()
    seen_objs: set[bpy.types.Object] = set()
    seen_ngs: set[bpy.types.NodeTree] = set()

    def _scan_nt(nt: bpy.types.NodeTree | None) -> None:
        if nt is None or nt in seen_ngs:
            return
        seen_ngs.add(nt)
        for nd in nt.nodes:
            for attr in ("object", "collection"):
                ref = getattr(nd, attr, None)
                if isinstance(ref, bpy.types.Object):
                    protected_objs.add(ref)
                elif isinstance(ref, bpy.types.Collection):
                    template_cols.add(ref)
            for inp in nd.inputs:
                dv = getattr(inp, "default_value", None)
                if isinstance(dv, bpy.types.Object):
                    protected_objs.add(dv)
                elif isinstance(dv, bpy.types.Collection):
                    template_cols.add(dv)
            if nd.type == "GROUP" and getattr(nd, "node_tree", None) is not None:
                _scan_nt(nd.node_tree)

    changed = True
    while changed:
        changed = False
        for c in list(template_cols):
            if c in seen_cols:
                continue
            seen_cols.add(c)
            changed = True
            for ch in c.children:
                template_cols.add(ch)
            for o in c.objects:
                protected_objs.add(o)
        for o in list(protected_objs):
            if o in seen_objs:
                continue
            seen_objs.add(o)
            changed = True
            if o.parent is not None:
                protected_objs.add(o.parent)
            if o.type == "EMPTY" and getattr(o, "instance_collection", None) is not None:
                template_cols.add(o.instance_collection)
            for mod in o.modifiers:
                if mod.type == "NODES":
                    for k in mod.keys():
                        val = mod[k]
                        if isinstance(val, bpy.types.Object):
                            protected_objs.add(val)
                        elif isinstance(val, bpy.types.Collection):
                            template_cols.add(val)
                    _scan_nt(getattr(mod, "node_group", None))

    to_remove = [o for o in bpy.data.objects if o not in protected_objs]
    if to_remove:
        if hasattr(bpy.data, "batch_remove"):
            bpy.data.batch_remove(to_remove)
        else:
            for o in to_remove:
                bpy.data.objects.remove(o, do_unlink=True)
    for _ in range(2):
        try:
            bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            break
    _trim_ram()
    rss, peak = _mem_mb()
    print(
        f"[video_render] PRUNE_EXCLUDED_VL: objs={n_objs_before}->{len(bpy.data.objects)} "
        f"imgs={n_imgs_before}->{len(bpy.data.images)} | RAM={rss}/{peak} MB"
    )
    return n_objs_before - len(bpy.data.objects), n_imgs_before - len(bpy.data.images)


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


def _load_meta_zone_lookup(meta_json_path: str) -> list[tuple[int, int, str]]:
    if not meta_json_path:
        return []
    mp = Path(meta_json_path)
    if not mp.is_file():
        return []
    try:
        data = json.loads(mp.read_text(encoding="utf-8"))
        out: list[tuple[int, int, str]] = []
        for b in data.get("blocks", []):
            z = str(b.get("zone") or "").strip().lower()
            if z:
                out.append((int(b["start"]), int(b["end"]), z))
        return out
    except Exception as exc:
        print(f"[video_render] WARN no se pudo leer --meta-json ({exc})")
        return []


def _load_twr_blinds_closed_frame(meta_json_path: str) -> int | None:
    if not meta_json_path:
        return None
    mp = Path(meta_json_path)
    if not mp.is_file():
        return None
    try:
        data = json.loads(mp.read_text(encoding="utf-8"))
        val = (data.get("twr_transition") or {}).get("frames", {}).get("blinds_closed")
        return int(val) if val is not None else None
    except Exception:
        return None


def _exclude_collection_names(root_lc: bpy.types.LayerCollection, names: set[str]) -> None:
    def _walk(lc):
        if lc.collection.name in names:
            lc.exclude = True
            lc.collection.hide_render = True
            return
        for ch in lc.children:
            _walk(ch)

    _walk(root_lc)


_TWR_BLACKOUT_EXT_EXCLUDES: set[str] = {
    "SEC_03_Vialidad_Estacionamiento_y_Accesos",
    "SEC_04_Macro_Zona_Deportiva_y_Comedor",
    "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",
    "SEC_06_Vegetacion_y_Suelos_Cercanos",
    "SEC_07_Entorno_50km_y_Horizonte",
    "01_Ext_Ala_Derecha_IUAC",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
}


def _unexclude_branch(target_vl: bpy.types.LayerCollection, col_name: str) -> None:
    c = bpy.data.collections.get(col_name)
    if c is not None:
        c.hide_viewport = False
        c.hide_render = False
    on_path: set[str] = set()

    def _find(lc):
        hit = (lc.collection.name == col_name)
        for ch in lc.children:
            if _find(ch):
                hit = True
        if hit:
            on_path.add(lc.collection.name)
        return hit

    _find(target_vl)
    if not on_path:
        return

    def _apply(lc):
        cn = lc.collection.name
        if cn == col_name:
            lc.exclude = False
            lc.collection.hide_render = False
            return
        if cn in on_path:
            if lc.exclude:
                lc.exclude = False
                lc.collection.hide_render = False
                for ch in lc.children:
                    if ch.collection.name not in on_path:
                        ch.exclude = True
            for ch in lc.children:
                if ch.collection.name in on_path:
                    _apply(ch)

    _apply(target_vl)


def _snapshot_world_env(scene: bpy.types.Scene) -> dict[str, Any]:
    snap: dict[str, Any] = {"nodes": [], "sun": None, "mix_node": None, "bg_sky": None, "sky_hsv": None, "mapping": None}
    wnt = scene.world.node_tree if (scene.world and scene.world.use_nodes and scene.world.node_tree) else None
    if wnt is not None:
        for nd in wnt.nodes:
            if nd.type == "TEX_ENVIRONMENT":
                snap["nodes"].append((nd, nd.image))
            elif nd.type == "MAPPING" and snap["mapping"] is None:
                snap["mapping"] = (nd, tuple(nd.inputs["Rotation"].default_value))
            elif nd.type == "MIX_SHADER" and snap["mix_node"] is None:
                snap["mix_node"] = nd
                fac_in = nd.inputs["Fac"]
                snap["mix_fac_val"] = float(fac_in.default_value)
                snap["mix_fac_link"] = (fac_in.links[0].from_node, fac_in.links[0].from_socket.name) if fac_in.is_linked else None
                if nd.inputs[2].is_linked and nd.inputs[2].links[0].from_node.type == "BACKGROUND":
                    bg2 = nd.inputs[2].links[0].from_node
                    snap["bg_sky"] = (bg2, float(bg2.inputs["Strength"].default_value))
            elif nd.type == "BACKGROUND" and nd.name == "Background":
                snap["bg"] = (nd, float(nd.inputs["Strength"].default_value))
            elif nd.type == "HUE_SAT" and "SkyHSV" in nd.name:
                snap["sky_hsv"] = (
                    nd,
                    float(nd.inputs["Saturation"].default_value),
                    float(nd.inputs["Value"].default_value),
                )
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun is not None and sun.type == "LIGHT":
        snap["sun"] = (
            sun,
            sun.rotation_euler.copy(),
            float(sun.data.energy),
            tuple(sun.data.color),
            float(sun.data.angle),
        )
    return snap


TWR_BLIND_PIVOT_SPECS: tuple[tuple[str, str, float], ...] = (
    ("M2_Sim_Pantalla_Oeste", "SB_TWR_BlindPivot_Top", 15.812),
    ("M2_Sim_Pantalla_Norte", "SB_TWR_BlindPivot_Top", 15.812),
    ("M2_Sim_Pantalla_Este", "SB_TWR_BlindPivot_Top", 15.812),
    ("M2_Sim_Blackout_Sur", "SB_TWR_BlindPivot_Top", 15.812),
    ("M2_Sim_Blackout_Sobrepuerta", "SB_TWR_BlindPivot_Top", 15.812),
    ("M2_Sim_Estor_Puerta_Oeste", "SB_TWR_DoorBlindPivot", 14.945),
)


def _mat4_apply(mat4: Any, pt: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = float(pt[0]), float(pt[1]), float(pt[2])
    return (
        float(mat4[0][0]) * x + float(mat4[0][1]) * y + float(mat4[0][2]) * z + float(mat4[0][3]),
        float(mat4[1][0]) * x + float(mat4[1][1]) * y + float(mat4[1][2]) * z + float(mat4[1][3]),
        float(mat4[2][0]) * x + float(mat4[2][1]) * y + float(mat4[2][2]) * z + float(mat4[2][3]),
    )


def _dist3(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def _avg_mesh_co(ob: Any) -> tuple[float, float, float]:
    verts = ob.data.vertices
    n = len(verts)
    sx = sy = sz = 0.0
    for v in verts:
        sx += float(v.co[0])
        sy += float(v.co[1])
        sz += float(v.co[2])
    inv = 1.0 / float(n)
    return (sx * inv, sy * inv, sz * inv)


def repair_twr_blind_pivots_if_misplaced(scene: Any, bpy_mod: Any = None) -> dict[str, Any]:
    """
    Repara en memoria e idempotentemente las 6 persianas/pantallas TWR si quedaron
    doblemente invertidas por `_rebase_blind_to_pivot` sobre colecciones excluidas.
    No modifica el `.blend` en disco ni altera otros objetos.
    """
    bmod = bpy_mod if bpy_mod is not None else bpy
    report: dict[str, Any] = {"repaired": [], "already_ok": [], "skipped": []}
    if bmod is None:
        return report

    root = bmod.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    ref = bmod.data.objects.get("TWR_Cristales_Inclinados_360")
    if root is None or ref is None or getattr(ref, "type", None) != "MESH" or len(ref.data.vertices) == 0:
        report["skipped"].append("missing_root_or_ref")
        return report

    R = root.matrix_world.copy() if hasattr(root.matrix_world, "copy") else root.matrix_world
    ref_local = _avg_mesh_co(ref)
    ref_w = _mat4_apply(R, ref_local)

    for name, piv_name, z_piv_default in TWR_BLIND_PIVOT_SPECS:
        ob = bmod.data.objects.get(name)
        piv = bmod.data.objects.get(piv_name)
        if (
            ob is None
            or piv is None
            or getattr(ob, "type", None) != "MESH"
            or getattr(ob, "data", None) is None
            or len(ob.data.vertices) == 0
            or getattr(ob, "parent", None) is not piv
        ):
            report["skipped"].append(name)
            continue

        plz = float(piv.location[2])
        z_piv = plz if abs(plz) > 1.0 else float(z_piv_default)
        v_avg = _avg_mesh_co(ob)
        cur_w = _mat4_apply(R, (v_avg[0], v_avg[1], v_avg[2] + z_piv))
        d_before = _dist3(cur_w, ref_w)
        if d_before <= 10.0:
            report["already_ok"].append(name)
            continue

        v_orig_avg = _mat4_apply(R, (v_avg[0], v_avg[1], v_avg[2] + z_piv))
        fixed_w = _mat4_apply(R, v_orig_avg)
        d_after = _dist3(fixed_w, ref_w)
        if d_after >= 10.0:
            report["skipped"].append(f"{name}:candidate_dist={d_after:.2f}m")
            continue

        if int(getattr(ob.data, "users", 1) or 1) > 1:
            ob.data = ob.data.copy()

        zmin = 1e9
        zmax = -1e9
        for v in ob.data.vertices:
            vx, vy, vz = float(v.co[0]), float(v.co[1]), float(v.co[2])
            p_lb = (vx, vy, vz + z_piv)
            v_orig = _mat4_apply(R, p_lb)
            fz = v_orig[2] - z_piv
            v.co = (v_orig[0], v_orig[1], fz)
            if fz < zmin:
                zmin = fz
            if fz > zmax:
                zmax = fz
        ob.data.update()
        msg = {
            "name": name,
            "pivot": piv_name,
            "z_piv": round(z_piv, 3),
            "dist_before_m": round(d_before, 3),
            "dist_after_m": round(d_after, 3),
            "z_piv_local": [round(zmin, 3), round(zmax, 3)],
        }
        report["repaired"].append(msg)
        print(
            f"[video_render] REPAIR_TWR_BLIND: {name} dist={d_before:.2f}m->{d_after:.2f}m "
            f"z_piv_local=[{zmin:.3f},{zmax:.3f}]"
        )
    return report


def _apply_golden_world(scene: bpy.types.Scene, snap: dict[str, Any], active: bool, golden_hdri_arg: str, rot_z_deg: float = 120.0) -> None:
    import math
    from mathutils import Vector

    wnt = scene.world.node_tree if (scene.world and scene.world.use_nodes and scene.world.node_tree) else None
    if wnt is not None:
        for nd in list(wnt.nodes):
            if nd.name.startswith("IUAC_VID_GoldSky_"):
                wnt.nodes.remove(nd)
    resolved_hdri: Path | None = None
    if active:
        cands = []
        if golden_hdri_arg:
            cands.append(Path(golden_hdri_arg))
        cands.extend([
            Path("/content/pool_cache/textures_4k_hero/hdris/evening_road_01_puresky_4k_half16_zip.exr"),
            Path("/content/l4_assets/evening_road_01_puresky_4k.exr"),
            Path("/content/l4_assets/evening_road_01_puresky_2k.exr"),
        ])
        resolved_hdri = next((p for p in cands if p.is_file() and p.stat().st_size > 1_000_000), None)

    if active and resolved_hdri is not None:
        img = bpy.data.images.load(str(resolved_hdri), check_existing=True)
        for cs in ("Linear Rec.709", "Linear", "Non-Color"):
            try:
                img.colorspace_settings.name = cs
                break
            except Exception:
                pass
        for n, _orig in snap["nodes"]:
            n.image = img
        if snap.get("mix_node") is not None and wnt is not None:
            if snap.get("bg_sky") is not None:
                wnt.links.new(snap["bg_sky"][0].outputs["Background"], snap["mix_node"].inputs[2])
            fac_in = snap["mix_node"].inputs["Fac"]
            if snap.get("mix_fac_link") is not None and not fac_in.is_linked:
                fn, fs = snap["mix_fac_link"]
                wnt.links.new(fn.outputs[fs], fac_in)
        if "bg" in snap:
            snap["bg"][0].inputs["Strength"].default_value = 0.72
        if snap.get("bg_sky") is not None:
            snap["bg_sky"][0].inputs["Strength"].default_value = 1.55
        if snap.get("sky_hsv") is not None:
            hsv_nd = snap["sky_hsv"][0]
            hsv_nd.inputs["Saturation"].default_value = 1.04
            hsv_nd.inputs["Value"].default_value = 0.96
        if snap.get("mapping") is not None:
            rx, ry, _ = snap["mapping"][1]
            snap["mapping"][0].inputs["Rotation"].default_value = (rx, ry, math.radians(rot_z_deg))
        if snap.get("sun") is not None:
            sun = snap["sun"][0]
            sun_dir_to_sky = Vector((-0.94, -0.14, 0.215)).normalized()
            sun.rotation_euler = (-sun_dir_to_sky).to_track_quat("-Z", "Y").to_euler()
            sun.data.energy = 5.8
            sun.data.color = (1.0, 0.74, 0.45)
            sun.data.angle = math.radians(0.55)
        print(f"[video_render] GOLDEN_HDRI={resolved_hdri.name} rot_z={rot_z_deg:.1f}deg")
    elif active and wnt is not None:
        sky = wnt.nodes.new("ShaderNodeTexSky")
        sky.name = "IUAC_VID_GoldSky_Nishita"
        sky.sky_type = "NISHITA"
        sky.sun_disc = True
        sky.sun_elevation = math.radians(11.5)
        sky.sun_rotation = math.radians(rot_z_deg)
        sky.air_density = 1.1
        sky.dust_density = 1.0
        sky.ozone_density = 1.8
        bg_n = wnt.nodes.new("ShaderNodeBackground")
        bg_n.name = "IUAC_VID_GoldSky_BG"
        bg_n.inputs["Strength"].default_value = 0.85
        wnt.links.new(sky.outputs["Color"], bg_n.inputs["Color"])
        if "bg" in snap:
            wnt.links.new(sky.outputs["Color"], snap["bg"][0].inputs["Color"])
            snap["bg"][0].inputs["Strength"].default_value = 0.75
        if snap.get("mix_node") is not None:
            wnt.links.new(bg_n.outputs["Background"], snap["mix_node"].inputs[2])
        if snap.get("sun") is not None:
            sun = snap["sun"][0]
            sun_dir_to_sky = Vector((-0.94, -0.14, 0.215)).normalized()
            sun.rotation_euler = (-sun_dir_to_sky).to_track_quat("-Z", "Y").to_euler()
            sun.data.energy = 6.2
            sun.data.color = (1.0, 0.78, 0.52)
            sun.data.angle = math.radians(0.60)
        print("[video_render] GOLDEN_FALLBACK=NISHITA")


def apply_10zone_vl(
    scene: bpy.types.Scene,
    zone: str,
    protected: set[str],
    orig_exclude: dict[str, bool],
    orig_hide: dict[str, bool],
    *,
    all_blinds_closed: bool = False,
) -> int:
    vl_name = VL_MAP_10[zone]
    target_vl = scene.view_layers.get(vl_name) or scene.view_layers[0]
    for vl in scene.view_layers:
        vl.use = (vl.name == target_vl.name)
    try:
        bpy.context.window.view_layer = target_vl
    except Exception:
        pass
    sectores_mod = _load_sectores_module()
    changed = 0
    if sectores_mod is not None and any(vl.name.startswith("VL_") for vl in scene.view_layers):
        try:
            res = sectores_mod.aplicar_perfil_sector(
                scene,
                target_vl.name,
                view_layer=target_vl,
                sync_compositor=True,
            )
            changed = int(res.get("colecciones_modificadas", 0))
        except Exception as exc:
            print(f"[video_render] WARN aplicar_perfil_sector ({exc}); fallback legacy")
            changed = _apply_layer_excludes(target_vl.layer_collection, classify_zone(1, ""), protected, orig_exclude, orig_hide)
    else:
        changed = _apply_layer_excludes(target_vl.layer_collection, classify_zone(1, ""), protected, orig_exclude, orig_hide)

    root_lc = target_vl.layer_collection
    if zone in ("exterior_day", "exterior_golden"):
        for nm in ("SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista", "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL"):
            _unexclude_branch(root_lc, nm)
    elif zone == "staircase_fpv":
        for nm in (
            "SEC_01_Edificio_IUAC_Fachada_y_Estructura", "03_Ext_Cuerpo_Central_BAER",
            "SEC_02E_Recorrido_Comun", "07b_Int_Recorrido_Aeropuerto",
            "SEC_03_Vialidad_Estacionamiento_y_Accesos", "Realismo_Palmas_Bismarckia",
            "Realismo_Estacionamiento_Satelital",
        ):
            _unexclude_branch(root_lc, nm)
    elif zone == "planta_alta":
        for nm in ("SEC_02E_Recorrido_Comun", "07b_Int_Recorrido_Aeropuerto"):
            _unexclude_branch(root_lc, nm)
    elif zone == "pb_02b":
        for nm in ("Realismo_Palmas_Bismarckia", "Realismo_Estacionamiento_Satelital"):
            _unexclude_branch(root_lc, nm)
    elif zone == "pb_02b_extview":
        for nm in (
            "01_Terreno_Satelital_SVBC", "M4_SVBC_Terreno_AltaRes",
            "SEC_03_Vialidad_Estacionamiento_y_Accesos", "06_Ext_Vialidad_y_Entorno",
            "B1_Vialidad_Reconstruida_WGS84", "Realismo_Vialidad_Acceso_Terminal",
            "Realismo_Estacionamiento_Satelital", "Realismo_Palmas_Bismarckia",
            "Realismo_Grama_3D_PolyHaven", "03_Ext_Cuerpo_Central_BAER",
            "05_Ext_Fachada_Airside", "04_Hangares_y_Base_Aerea",
            "Realismo_Horizonte_SVBC", "Realismo_Vehiculos_SVBC",
        ):
            _unexclude_branch(root_lc, nm)
    elif zone == "app_m5":
        for nm in ("SEC_02E_Recorrido_Comun", "07b_Int_Recorrido_Aeropuerto"):
            _unexclude_branch(root_lc, nm)
    elif zone in ("twr_transition", "twr_sim", "twr_real_golden"):
        for nm in (
            "SEC_01_Edificio_IUAC_Fachada_y_Estructura", "02_Ext_Torre_Vidrio_y_TWR",
            "SEC_02D_Piso3_Torre_TWR", "M2_TWR_Interior_Realista",
            "M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR",
        ):
            _unexclude_branch(root_lc, nm)
        # NO sobrescribir hide_render de objetos animados (persianas/proyectores/estado REAL/SIM)!
        for cname in ("M2_Sim_Hardware_Fijo", "M2_Sim_Estado_REAL", "M2_Sim_Estado_SIMULADOR"):
            col = bpy.data.collections.get(cname)
            if col is not None:
                col.hide_viewport = False
                col.hide_render = False
        def _ex_twr_vol(lc):
            if lc.collection.name == "Realismo_Volumetria_Hero":
                lc.exclude = True
                lc.collection.hide_render = True
                return
            for ch in lc.children:
                _ex_twr_vol(ch)
        _ex_twr_vol(root_lc)
        for vo in bpy.data.objects:
            if "iuac_ld2_vol_" in vo.name.lower() or vo.name == "IUAC_LD2_CloudGobo":
                vo.hide_render = True
        if zone == "twr_sim" or (zone == "twr_transition" and all_blinds_closed):
            # Persianas blackout y puerta TWR 100% cerradas: podar exteriores totalmente ocluidos (~2.5 GB RAM)
            _exclude_collection_names(root_lc, _TWR_BLACKOUT_EXT_EXCLUDES)
            print(f"[video_render] TWR blackout cerrado ({zone}): sectores exteriores excluidos sin perdida.")
        elif zone == "twr_transition":
            # Durante bajada de persianas (mirando Norte), excluir solo el sector Sur detras de camara
            _exclude_collection_names(root_lc, {"SEC_04_Macro_Zona_Deportiva_y_Comedor"})

    def _ex_tpl(lc):
        if lc.collection.name == "SEC_09_Plantillas_Tecnicas_Ocultas":
            lc.exclude = True
            lc.collection.hide_render = True
            return
        for ch in lc.children:
            _ex_tpl(ch)
    _ex_tpl(root_lc)
    target_vl.update()
    return changed


def classify_zone(
    frame: int,
    cam_name: str = "",
    *,
    zone_override: str = "",
    meta_ranges: list[tuple[int, int, str]] | None = None,
) -> str:
    zo = str(zone_override or "").strip().lower()
    if zo in VL_MAP_10:
        return zo
    if meta_ranges:
        for lo, hi, z in meta_ranges:
            if lo <= frame <= hi:
                return z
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
    for p in output_dir.rglob("*.png"):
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

    raise RuntimeError("No hay GPU OPTIX/CUDA disponible — abortando (prohibido fallback CPU).")


def apply_zone_cycles_profile(
    scene: bpy.types.Scene,
    zone: str,
    base_tex_limit: str,
    grain_mode: str,
    is_rife: bool,
    tile_override: int | None = None,
) -> None:
    is_ext = (zone in ("EXTERIOR_SVBC_M3", "exterior_day", "exterior_golden"))
    eff_tile = int(tile_override) if tile_override and tile_override > 0 else (512 if scene.render.resolution_x >= 3200 else 1024)
    eff_tex = "OFF" if str(base_tex_limit).upper() in ("", "NONE", "OFF", "0") else str(base_tex_limit).upper()
    if is_ext:
        scene.cycles.max_bounces = 10
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 5
        scene.cycles.transmission_bounces = 8
        scene.cycles.transparent_max_bounces = 16
        if hasattr(scene.cycles, "volume_bounces"):
            scene.cycles.volume_bounces = 0
        if hasattr(scene.cycles, "use_light_tree"):
            scene.cycles.use_light_tree = True
        scene.cycles.tile_size = eff_tile
        scene.cycles.texture_limit_render = eff_tex
    else:
        scene.cycles.max_bounces = 12
        scene.cycles.diffuse_bounces = 6
        scene.cycles.glossy_bounces = 6
        scene.cycles.transmission_bounces = 10
        scene.cycles.transparent_max_bounces = 16
        if hasattr(scene.cycles, "volume_bounces"):
            scene.cycles.volume_bounces = 0
        if hasattr(scene.cycles, "use_light_tree"):
            scene.cycles.use_light_tree = (zone not in ("INTERIOR_PB", "pb_02b", "pb_02b_extview"))
        scene.cycles.tile_size = eff_tile
        scene.cycles.texture_limit_render = eff_tex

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
    texture_limit: str = "OFF",
    preferred_backend: str = "OPTIX",
    view_transform: str = "AgX",
    look: str = "AgX - Medium High Contrast",
    use_motion_blur: bool = True,
    res_x: int = 1920,
    res_y: int = 1080,
    filter_width: float = 1.00,
    tile_size: int = 0,
    shutter: float = 0.5,
    no_placeholder: bool = False,
    fps: int = 0,
    adaptive_min_samples: int = 0,
) -> tuple[str, str]:
    if engine == "CYCLES" and tuple(bpy.app.version) < (4, 5, 0):
        raise RuntimeError(
            f"Regla inviolable: colab_video_render.py requiere Blender >= 4.5.0 para AgX/OIDN GPU; "
            f"detectado {bpy.app.version_string}."
        )
    eff_tex = "OFF" if str(texture_limit).upper() in ("", "NONE", "OFF", "0") else str(texture_limit).upper()
    eff_tile = int(tile_size) if int(tile_size) > 0 else (512 if int(res_x) >= 3200 else 1024)
    scene.render.resolution_x = int(res_x)
    scene.render.resolution_y = int(res_y)
    scene.render.resolution_percentage = 100
    if int(fps) > 0:
        scene.render.fps = int(fps)
        scene.render.fps_base = 1.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = view_transform
    if scene.view_settings.view_transform != "AgX":
        raise RuntimeError(
            f"Regla inviolable: view_transform debe ser 'AgX', activo '{scene.view_settings.view_transform}' (prohibido fallback Filmic)."
        )
    try:
        scene.view_settings.look = look
    except Exception:
        scene.view_settings.look = "None"
    scene.render.use_motion_blur = bool(use_motion_blur)
    scene.render.motion_blur_shutter = float(shutter)
    scene.render.use_overwrite = overwrite
    scene.render.use_placeholder = False if no_placeholder else (not overwrite)
    scene.render.use_persistent_data = False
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
        if int(adaptive_min_samples) > 0:
            scene.cycles.adaptive_min_samples = min(max(1, samples), int(adaptive_min_samples))
        else:
            scene.cycles.adaptive_min_samples = min(24, max(1, samples))
    scene.cycles.use_animated_seed = True
    if hasattr(scene.cycles, "pixel_filter_type"):
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    if hasattr(scene.cycles, "filter_width"):
        scene.cycles.filter_width = float(filter_width)
    if hasattr(scene.cycles, "sample_clamp_direct"):
        scene.cycles.sample_clamp_direct = 0.0
    if hasattr(scene.cycles, "sample_clamp_indirect"):
        scene.cycles.sample_clamp_indirect = 10.0
    if hasattr(scene.cycles, "caustics_reflective"):
        scene.cycles.caustics_reflective = False
    if hasattr(scene.cycles, "caustics_refractive"):
        scene.cycles.caustics_refractive = False
    if hasattr(scene.cycles, "blur_glossy"):
        scene.cycles.blur_glossy = 0.5
    scene.cycles.max_bounces = max(10, int(cfg["max_bounces"]))
    scene.cycles.diffuse_bounces = max(4, int(cfg["diffuse_bounces"]))
    scene.cycles.glossy_bounces = max(5, int(cfg["glossy_bounces"]))
    scene.cycles.transmission_bounces = max(8, int(cfg["transmission_bounces"]))
    scene.cycles.transparent_max_bounces = max(16, int(cfg["transparent_max_bounces"]))
    if hasattr(scene.cycles, "volume_bounces"):
        scene.cycles.volume_bounces = 0
    scene.cycles.use_auto_tile = True
    scene.cycles.tile_size = eff_tile
    scene.cycles.texture_limit_render = eff_tex
    scene.cycles.use_light_tree = True
    scene.cycles.debug_use_spatial_splits = False
    scene.cycles.use_denoising = True
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(scene.cycles, "denoising_prefilter"):
        scene.cycles.denoising_prefilter = "ACCURATE"
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    if hasattr(scene.cycles, "denoising_use_gpu"):
        scene.cycles.denoising_use_gpu = (bpy.app.version >= (4, 1, 0))
    denoiser_used = "OPENIMAGEDENOISE"

    rss, peak = _mem_mb()
    print(
        f"[video_render] Blender {bpy.app.version_string} | {scene.view_settings.view_transform}/{scene.view_settings.look} | "
        f"CYCLES {backend} GPUs={gpus} | Denoiser={denoiser_used} (RGB_ALBEDO_NORMAL, GPU) | "
        f"Res={res_x}x{res_y} | Filter={filter_width} | Tile={eff_tile} | "
        f"Samples={scene.cycles.samples} | Noise={scene.cycles.adaptive_threshold} | "
        f"TexLimit={scene.cycles.texture_limit_render} | Placeholder={scene.render.use_placeholder} | "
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
    existing_dir = Path(args.existing_dir).resolve() if str(args.existing_dir).strip() else None
    sync_drive_dir = Path(args.sync_drive_dir).resolve() if str(args.sync_drive_dir).strip() else None
    shard_size = max(0, int(args.shard_size))
    sync_every = max(1, int(args.sync_every))
    meta_ranges = _load_meta_zone_lookup(str(args.meta_json or ""))
    twr_blinds_closed = _load_twr_blinds_closed_frame(str(args.meta_json or ""))
    zone_override = str(args.zone_override or "").strip().lower()
    progress_path = (
        Path(args.progress_json).resolve()
        if args.progress_json.strip()
        else output_dir / f"progress_{args.preset}.json"
    )
    handoff_path = (
        Path(args.handoff_path).resolve()
        if str(args.handoff_path).strip()
        else (sync_drive_dir.parent if sync_drive_dir else output_dir.parent) / "T4_HANDOFF_NEEDED.json"
    )

    rp_mod = _load_iuac_module("iuac_core_rp_video", "scripts/iuac_core/render_profile.py")
    fc_mod = _load_iuac_module("iuac_core_fc_video", "scripts/iuac_core/frustum_culling.py")
    ts_mod = _load_iuac_module("iuac_core_ts_video", "scripts/iuac_core/texture_swap_4k.py")
    hk_mod = _load_iuac_module("iuac_core_hk_video", "scripts/iuac_core/lookdev_b45_hook.py")

    removed_empty = clean_zero_byte_pngs(output_dir)
    if removed_empty:
        print(f"[video_render] Limpiados {removed_empty} placeholders PNG de 0 bytes.")

    scene = bpy.context.scene
    twr_rep = repair_twr_blind_pivots_if_misplaced(scene)
    if twr_rep["repaired"]:
        print(f"[video_render] TWR_BLINDS_REPAIRED={len(twr_rep['repaired'])}")
    world_snap = _snapshot_world_env(scene)
    protected_cols = set(PROTECTED_COLS) | _sun_protected_cols()
    orig_exclude, orig_hide = _snapshot_collection_visibility(bpy.context.view_layer.layer_collection)
    samples = args.samples if args.samples > 0 else int(cfg["samples"])
    noise_th = args.noise_threshold if args.noise_threshold > 0 else float(cfg["noise_threshold"])
    if args.rife_mode:
        args.step = max(2, int(args.step))
    eff_shutter = args.shutter if args.shutter > 0 else (0.25 if (args.rife_mode or args.step >= 2) else 0.50)
    is_rife_clean = bool(args.rife_mode or args.step >= 2)
    eff_tex_limit = "OFF" if str(args.texture_limit).upper() in ("", "NONE", "OFF", "0") else str(args.texture_limit).upper()
    tile_override = int(args.tile_size) if int(args.tile_size) > 0 else None

    backend, denoiser = configure_render(
        scene, args.engine, cfg, samples, noise_th, args.overwrite,
        args.simplify_subdiv, eff_tex_limit, args.backend,
        args.view_transform, args.look, (not args.no_motion_blur),
        args.res_x, args.res_y, args.filter_width, int(args.tile_size), eff_shutter,
        no_placeholder=bool(args.no_placeholder),
        fps=int(args.fps),
        adaptive_min_samples=int(args.adaptive_min_samples),
    )

    if args.start == 0 and args.end == 0:
        prune_unused_collections_in_memory(args.preset, protected_cols)

    frames = build_frame_list(cfg, args)
    total = len(frames)
    completed = 0
    skipped = 0
    completed_frames: list[str] = []
    unsynced_pairs: list[tuple[Path, Path]] = []
    t0 = time.time()
    render_times: list[float] = []
    current_zone: str | None = None

    def _sync_pending_to_drive(force: bool = False) -> None:
        if sync_drive_dir is None or not unsynced_pairs:
            return
        if not force and len(unsynced_pairs) < sync_every:
            return
        for src_p, dst_p in unsynced_pairs:
            if src_p.is_file() and src_p.stat().st_size > 10_000:
                _copy_atomic_retry(src_p, dst_p, retries=3, base_delay=1.0)
        print(f"[video_render] SYNC_DRIVE: {len(unsynced_pairs)} frames -> {sync_drive_dir}")
        unsynced_pairs.clear()

    def _frame_exists_valid(frame_num: int) -> bool:
        rel_p = frame_rel_path(frame_num, shard_size)
        bases = [output_dir]
        if existing_dir is not None and existing_dir not in bases:
            bases.append(existing_dir)
        if sync_drive_dir is not None and sync_drive_dir not in bases:
            bases.append(sync_drive_dir)
        for base in bases:
            cand = base / rel_p
            if cand.is_file() and cand.stat().st_size > 10_000:
                return True
        return False

    # Analizar zonas del chunk para poda/frustum culling/persistent_data seguro
    frame_zones = [
        classify_zone(f, _find_marker_cam_name(scene, f), zone_override=zone_override, meta_ranges=meta_ranges)
        for f in frames
    ]
    unique_zones = sorted(set(frame_zones))
    is_single_zone = len(unique_zones) == 1
    want_prune = bool(args.prune_excluded or args.prune_single_zone)
    in_frustum_imgs: set[str] | None = None

    all_blinds_closed = (twr_blinds_closed is not None and bool(frames) and min(frames) >= int(twr_blinds_closed))

    if is_single_zone and want_prune:
        only_zone = unique_zones[0]
        if only_zone in VL_MAP_10:
            changed = apply_10zone_vl(scene, only_zone, protected_cols, orig_exclude, orig_hide, all_blinds_closed=all_blinds_closed)
            if only_zone in ("twr_real_golden", "exterior_golden"):
                _apply_golden_world(scene, world_snap, True, str(args.golden_hdri or ""))
        else:
            changed = _apply_layer_excludes(
                bpy.context.view_layer.layer_collection, only_zone, protected_cols, orig_exclude, orig_hide
            )
        if args.engine == "CYCLES":
            apply_zone_cycles_profile(scene, only_zone, eff_tex_limit, args.grain_mode, is_rife_clean, tile_override=tile_override)
        current_zone = only_zone
        _prune_excluded_in_memory_for_vl(bpy.context.view_layer.layer_collection, protected_cols)
        print(f"[video_render] Chunk mono-zona '{only_zone}' podado (cols_mod={changed}).")

        # SB_TWR_*, M2_Sim_*, M2_EB810E_*, M2_Silla_Evaluador_* estan protegidos en STRUCTURAL_NAME_TOKENS
        allow_fc = bool(args.frustum_cull and fc_mod is not None)
        if allow_fc:
            sample_idxs = sorted(set(list(range(0, len(frames), 10)) + [len(frames) - 1]))
            sample_frames = [frames[i] for i in sample_idxs]
            cams_used: list[Any] = []
            for sf in sample_frames:
                scene.frame_set(sf)
                cn = sync_marker_camera(scene, sf)
                co = bpy.data.objects.get(cn)
                if co is not None and co.type == "CAMERA" and co not in cams_used:
                    cams_used.append(co)
            if cams_used:
                fc_res = fc_mod.apply_safe_frustum_culling(
                    bpy,
                    scene,
                    cameras=cams_used,
                    frame_samples=sample_frames,
                    margin=float(args.frustum_margin),
                )
                in_frustum_imgs = set(fc_res.get("in_frustum_images", []))
                print(
                    f"[video_render] FRUSTUM_CULL_UNION (samples={len(sample_frames)}, cams={len(cams_used)}): "
                    f"in={fc_res['in_frustum_count']} keep={fc_res['reflection_shadow_keep_count']} "
                    f"pruned={fc_res['safe_pruned_count']} saved={fc_res['est_ram_saved_mb']}MB"
                )

    if str(args.tex4k_dir).strip() and ts_mod is not None:
        t4k = Path(args.tex4k_dir)
        if t4k.is_dir():
            sw_res = ts_mod.apply_hero_4k_swap(
                bpy,
                tex4k_dir=t4k,
                max_extra_vram_mb=float(args.max_4k_vram_mb),
                zone=unique_zones[0] if is_single_zone else "multi",
                in_frustum_images=in_frustum_imgs,
            )
            print(
                f"[video_render] SWAP_4K: swapped={sw_res['swapped_count']} "
                f"+vram={sw_res['est_added_vram_mb']}MB rss={sw_res['rss_mb_after']}MB"
            )

    if args.enable_b45_lookdev and hk_mod is not None:
        hk_res = hk_mod.apply_b45_lookdev_hook(bpy, scene, sky_mode=str(args.sky_mode))
        print(f"[video_render] B45_HOOK: {json.dumps(hk_res)}")

    if not is_single_zone:
        scene.render.use_persistent_data = False
        print(f"[video_render] Chunk multi-zona ({unique_zones}): use_persistent_data=False para evitar pico +3.65 GB.")

    def _validate_rendered_png(png_p: Path) -> tuple[bool, str]:
        if not png_p.is_file() or png_p.stat().st_size <= 10_000:
            return False, "TOO_SMALL_OR_MISSING"
        if rp_mod is not None and hasattr(rp_mod, "verify_rendered_png"):
            try:
                vr = rp_mod.verify_rendered_png(png_p)
                if not bool(vr.get("ok", True)):
                    return False, str(vr.get("status") or vr.get("issues") or "QA_FAIL")
                return True, f"OK(luma={vr.get('mean_luma', -1)},mag={vr.get('magenta_pct', -1)})"
            except Exception as exc:
                print(f"[video_render] WARN verify_rendered_png fallback ({exc})")
        mean_v, max_v = _check_png_brightness(png_p)
        if max_v < 0.02:
            return False, f"BLACK_FRAME(mean={mean_v:.4f},max={max_v:.4f})"
        return True, f"OK(mean={mean_v:.4f},max={max_v:.4f})"

    def _emit_video_handoff(frame_num: int, exc_text: str, exhausted: bool) -> None:
        pending = [frame_rel_path(f, shard_size).as_posix() for f in frames if not _frame_exists_valid(f)]
        if rp_mod is not None:
            cls = rp_mod.classify_t4_failure(
                return_code=-9 if "oom" in exc_text.lower() or "memory" in exc_text.lower() else 1,
                error_text=exc_text,
                gpu_healthy=True,
                exhausted_lossless_retries=exhausted,
            )
            act = cls["action"] if cls["action"] in ("SWAP_NEW_T4", "ESCALATE_HIGHER_RAM_GPU") else "SWAP_NEW_T4"
            rp_mod.write_t4_handoff_file(
                handoff_path,
                action=act,
                reason=cls["reason"],
                worker_id=str(args.worker_id),
                completed_items=completed_frames,
                pending_items=pending,
                last_error=exc_text,
                resume_command=f"colab_video_render.py --preset {args.preset} --start {frame_num} --end {frames[-1]} --step {args.step} --texture-limit {eff_tex_limit}",
                ram_peak_mb=_mem_mb()[1],
            )
            print(f"{cls['alert_tag']} action={act} reason={cls['reason']} -> {handoff_path}")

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
            "view_transform": scene.view_settings.view_transform,
            "fps": scene.render.fps,
            "samples": samples,
            "tex_limit": eff_tex_limit,
            "single_zone": is_single_zone,
            "zone": unique_zones[0] if is_single_zone else "multi",
            "shard_size": shard_size,
            "output_dir": str(output_dir),
        },
    )

    for idx, frame in enumerate(frames, start=1):
        rel_p = frame_rel_path(frame, shard_size)
        out_file = output_dir / rel_p
        out_file.parent.mkdir(parents=True, exist_ok=True)
        if (not args.overwrite) and _frame_exists_valid(frame):
            skipped += 1
            completed_frames.append(rel_p.as_posix())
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
        zone = classify_zone(frame, cam_name, zone_override=zone_override, meta_ranges=meta_ranges)
        if zone != current_zone:
            if zone in VL_MAP_10:
                changed = apply_10zone_vl(scene, zone, protected_cols, orig_exclude, orig_hide)
                if zone in ("twr_real_golden", "exterior_golden"):
                    _apply_golden_world(scene, world_snap, True, str(args.golden_hdri or ""))
            else:
                changed = _apply_layer_excludes(
                    bpy.context.view_layer.layer_collection, zone, protected_cols, orig_exclude, orig_hide
                )
            if args.engine == "CYCLES":
                apply_zone_cycles_profile(scene, zone, eff_tex_limit, args.grain_mode, is_rife_clean, tile_override=tile_override)
            current_zone = zone
            _trim_ram()
            rss, peak = _mem_mb()
            print(
                f"[video_render] Zona -> {zone} (frame {frame}, cols_actualizadas={changed}, "
                f"light_tree={getattr(scene.cycles, 'use_light_tree', None)}, tex={getattr(scene.cycles, 'texture_limit_render', None)}) "
                f"| RAM RSS={rss} MB | Peak={peak} MB"
            )

        # Mono-zona permite use_persistent_data=True; multi-zona SIEMPRE False
        scene.render.use_persistent_data = bool(is_single_zone)
        scene.render.filepath = str(out_file)

        tf = time.time()
        try:
            bpy.ops.render.render(write_still=True)
        except Exception as exc:
            # Escalera sin perdida en la misma sesion: OPTIX -> CUDA -> CUDA+tile=256
            recovered = False
            if args.engine == "CYCLES":
                for r_bk, r_tile in (("CUDA", tile_override or scene.cycles.tile_size), ("CUDA", 256)):
                    try:
                        print(f"[video_render][REINTENTO_SIN_PERDIDA] frame={frame} bk={r_bk} tile={r_tile} ({exc})")
                        backend, _ = configure_cycles_gpu(scene, preferred_backend=r_bk)
                        scene.cycles.denoiser = "OPENIMAGEDENOISE"
                        scene.cycles.tile_size = int(r_tile)
                        scene.render.use_persistent_data = False
                        bpy.ops.render.render(write_still=True)
                        recovered = True
                        break
                    except Exception as exc2:
                        exc = exc2
            if not recovered:
                _sync_pending_to_drive(force=True)
                _emit_video_handoff(frame, f"{type(exc).__name__}: {exc}", exhausted=True)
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
        ok_png, msg_png = _validate_rendered_png(out_file)
        if not ok_png and args.engine == "CYCLES" and backend == "OPTIX":
            print(f"[video_render][AVISO] QA fallo en F{frame:05d} ({msg_png}) en OPTIX; reintentando en CUDA + OIDN...")
            out_file.unlink(missing_ok=True)
            backend, _ = configure_cycles_gpu(scene, preferred_backend="CUDA")
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
            denoiser = "OPENIMAGEDENOISE"
            scene.render.use_persistent_data = False
            tf_retry = time.time()
            bpy.ops.render.render(write_still=True)
            dt = time.time() - tf_retry
            scene.render.use_persistent_data = bool(is_single_zone)
            ok_png, msg_png = _validate_rendered_png(out_file)
        if not ok_png:
            _sync_pending_to_drive(force=True)
            raise RuntimeError(
                f"Frame {frame} fallo QA post-render ({msg_png}) incluso en {backend}/{denoiser}. Abortando sin degradar calidad."
            )

        render_times.append(dt)
        completed += 1
        completed_frames.append(rel_p.as_posix())
        if sync_drive_dir is not None and sync_drive_dir != output_dir:
            unsynced_pairs.append((out_file, sync_drive_dir / rel_p))
            _sync_pending_to_drive(force=False)
        if completed == 1 or idx % 10 == 0 or idx == total:
            elapsed = time.time() - t0
            avg = sum(render_times) / len(render_times)
            rem = total - (completed + skipped)
            eta_min = (avg * rem) / 60.0
            rss, peak = _mem_mb()
            print(
                f"[video_render] {args.preset} frame {frame} ({cam_name}) "
                f"| {completed+skipped}/{total} ({100.0*(completed+skipped)/total:.1f}%) "
                f"| {dt:.2f}s/f (avg {avg:.2f}s) | {msg_png} | ETA {eta_min:.1f} min | RAM RSS={rss} MB | Peak={peak} MB"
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

    _sync_pending_to_drive(force=True)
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
