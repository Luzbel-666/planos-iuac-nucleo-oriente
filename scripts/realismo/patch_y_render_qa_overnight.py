"""
scripts/realismo/patch_y_render_qa_overnight.py

Orquestador unificado para aplicar los módulos auditados sobre `09_MAESTRO_REALISMO.blend`
y renderizar las 16 vistas QA en Blender 4.5.9 LTS + AgX + OptiX (Colab T4) o
aplicar localmente en Blender 3.6.23 LTS (--apply-only).

Uso en Colab T4:
    /content/blender45/blender -b --factory-startup /content/09_MAESTRO_REALISMO.blend \
      --python-exit-code 1 \
      --python /content/scripts_overnight/patch_y_render_qa_overnight.py -- \
      --scripts-dir /content/scripts_overnight \
      --out-blend /content/09_MAESTRO_REALISMO_PATCHED.blend \
      --out-dir /content/qa_out \
      --res 1280x720 --spp 64 --skip-50km
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector

FACADE_COLS = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)


def _peak_ram_mib() -> float:
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return -1.0


def _facade_fingerprint() -> dict[str, str]:
    out = {}
    for cn in FACADE_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        h = hashlib.md5()
        for o in sorted(col.objects, key=lambda x: x.name):
            if o.type == "MESH" and o.data is not None:
                h.update(f"{o.name}:{len(o.data.vertices)}:{len(o.data.polygons)};".encode("utf-8"))
        out[cn] = h.hexdigest()
    return out


def _check_terracotta_roof() -> dict[str, Any]:
    m = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    if m is None or not m.use_nodes:
        return {"found": False}
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return {"found": True, "bsdf": False}
    bc = bsdf.inputs["Base Color"]
    return {
        "found": True,
        "linked": bc.is_linked,
        "rgba": [round(float(v), 4) for v in bc.default_value],
    }


def _vialidad_anti_regression_guard() -> dict[str, Any]:
    """Salvaguarda anti-regresión (VIAL_W3): verifica inmutables, barreras SEG-03 y normales -Z."""
    issues: list[str] = []
    pistas = bpy.data.objects.get("SVBC_Pistas_15_33_y_02_20")
    if pistas is None or pistas.location.length > 0.001 or abs(pistas.rotation_euler.z) > 0.001:
        issues.append("SVBC_Pistas_15_33_y_02_20 desplazada o ausente")
    iuac_root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    if iuac_root is None or (iuac_root.location - Vector((-47.140, 16.390, 0.105))).length > 0.002:
        issues.append("INT_FINAL_Edificio_IUAC_Root desplazado o ausente")
    for bname in ("Barrera_Brazo_Blanco", "Barrera_Guardia_Brazo_Blanco", "Barrera_Salida_Sur_Brazo_Blanco"):
        bo = bpy.data.objects.get(bname)
        if bo is None or bo.hide_render:
            issues.append(f"Barrera SEG-03 ausente u oculta: {bname}")
    neg_z_meshes = []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.data is None or o.hide_render:
            continue
        if o.name in (
            "Asfalto_Linea_Borde_Der",
            "Brocal_Borde_Oeste_Estac_Bismarckia",
            "Estac_NO_Brocal_Empalme_MiniPlaza",
            "M3_Relleno_Borde_FoodKart_Deportiva",
            "Via_Asfalto_Noroeste_Hangares",
            "SVBC_Lineas_Rodaje",
        ) or o.name.startswith("B3_SEG09C_"):
            rm = o.matrix_world.to_3x3()
            zs = [(o.matrix_world @ Vector(c)).z for c in o.bound_box]
            dz = max(zs) - min(zs)
            n_neg = 0
            for p in o.data.polygons:
                wn = rm @ p.normal
                if wn.length > 1e-9 and wn.normalized().z < -0.5:
                    if dz < 0.005 or (o.matrix_world @ p.center).z > (min(zs) + 0.65 * dz):
                        n_neg += 1
            if n_neg > 0:
                neg_z_meshes.append(f"{o.name}({n_neg})")
    if neg_z_meshes:
        issues.append("Normales -Z detectadas: " + ", ".join(neg_z_meshes))
    return {"ok": len(issues) == 0, "issues": issues, "neg_z_meshes": neg_z_meshes}


def _load_mod(path: Path, mod_name: str):
    spec = importlib.util.spec_from_file_location(mod_name, str(path))
    assert spec and spec.loader, f"No se pudo cargar {path}"
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--scripts-dir", required=True)
    p.add_argument("--out-blend", default="")
    p.add_argument("--out-dir", default="/content/qa_out")
    p.add_argument("--res", default="1280x720")
    p.add_argument("--spp", type=int, default=64)
    p.add_argument("--tex-limit", default="1024")
    p.add_argument("--only", default="")
    p.add_argument("--skip-patch", action="store_true")
    p.add_argument("--skip-50km", action="store_true")
    p.add_argument("--npz-path", default="")
    p.add_argument("--apply-only", action="store_true")
    p.add_argument("--run-vialidad-bloque3", action="store_true")
    p.add_argument("--validate-vialidad-gate", action="store_true")
    return p.parse_args(argv)


def _host_ram_gib() -> float:
    """Devuelve RAM total del host en GiB (/proc/meminfo); -1.0 si no disponible."""
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / (1024.0 * 1024.0)
    except Exception:
        pass
    return -1.0


def _load_sectores_module(scripts_dir: Path | None = None):
    """Carga scripts/iuac_core/sectores.py via importlib sin requerir __init__.py."""
    cached = sys.modules.get("iuac_core_sectores_wc")
    if cached is not None:
        return cached
    candidates: list[Path] = []
    if scripts_dir is not None:
        candidates.extend([
            scripts_dir / "iuac_core" / "sectores.py",
            scripts_dir.parent / "iuac_core" / "sectores.py",
            scripts_dir / "sectores.py",
        ])
    here = Path(__file__).resolve()
    candidates.extend([
        here.parents[1] / "iuac_core" / "sectores.py",
        here.parents[2] / "scripts" / "iuac_core" / "sectores.py",
    ])
    for cand in candidates:
        if cand.is_file():
            try:
                return _load_mod(cand, "iuac_core_sectores_wc")
            except Exception as exc:
                print(f"[QA] WARN no se pudo cargar sectores.py ({cand}): {exc}", flush=True)
    return None


def _setup_cycles_and_agx(res_x: int, res_y: int, spp: int, tex_limit: str = "1024") -> tuple[str, bool]:
    scene = bpy.context.scene
    if bpy.app.version >= (4, 0, 0):
        scene.view_settings.view_transform = "AgX"
        try:
            scene.view_settings.look = "AgX - Medium High Contrast"
        except Exception:
            scene.view_settings.look = "None"
        scene.view_settings.exposure = 0.0
        scene.view_settings.gamma = 1.0
    print(
        f"[QA] Blender={bpy.app.version_string} | CM={scene.view_settings.view_transform} | "
        f"{scene.view_settings.look}",
        flush=True,
    )

    prefs = bpy.context.preferences.addons["cycles"].preferences
    backend_used = "CPU"
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == backend]
            if gpus:
                for d in prefs.devices:
                    d.use = (d.type == backend)
                backend_used = backend
                break
        except Exception:
            pass

    host_ram_gib = _host_ram_gib()
    low_ram = (0.0 < host_ram_gib < 20.0)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU" if backend_used != "CPU" else "CPU"
    scene.cycles.samples = spp
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        if hasattr(scene.cycles, "denoising_prefilter"):
            scene.cycles.denoising_prefilter = "ACCURATE"
        if hasattr(scene.cycles, "denoising_use_gpu"):
            scene.cycles.denoising_use_gpu = (backend_used != "CPU")
    except Exception as e:
        print(f"[QA] WARN OIDN: {e}", flush=True)
    if hasattr(scene.cycles, "use_light_tree"):
        scene.cycles.use_light_tree = True
    if hasattr(scene.cycles, "texture_limit_render"):
        scene.cycles.texture_limit_render = tex_limit
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 12
    scene.render.use_simplify = True
    scene.render.simplify_subdivision_render = 0
    scene.render.use_persistent_data = (not low_ram)
    scene.render.threads_mode = "AUTO"
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    if scene.view_layers:
        scene.view_layers[0].use_pass_mist = True
    print(
        f"[QA] HostRAM={host_ram_gib:.1f} GiB | low_ram={low_ram} | "
        f"persistent_data={scene.render.use_persistent_data} | "
        f"oidn_gpu={getattr(scene.cycles, 'denoising_use_gpu', 'n/a')}",
        flush=True,
    )
    return backend_used, low_ram


def _col_lc_map(lc, out: dict[str, Any]) -> None:
    out[lc.name] = lc
    for ch in lc.children:
        _col_lc_map(ch, out)


_FALLBACK_EXCLUDE_EXACT: dict[str, frozenset[str]] = {
    "exterior": frozenset({
        "PB_Ala_Este_02B_Integrada", "PB_02B_Techos_LED",
        "M6_PB_RAO_Corregido", "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada", "M5_APP_Simulador_Interior",
        "M5_APP_Reforma_Arquitectonica", "M5_APP_Iluminacion_y_Camaras",
        "M1_Piso2_APP_Integrado", "M2_TWR_Interior_Realista",
        "M2_TWR_Iluminacion_y_Camaras", "07b_Int_Recorrido_Aeropuerto",
        "M3_Comedor_Integrado", "SEC_02_Interiores_IUAC",
        "SEC_04B_Comedor_Interior", "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
    "pb": frozenset({
        "M1_PA_Planta_Alta_Integrada", "M5_APP_Simulador_Interior",
        "M5_APP_Reforma_Arquitectonica", "M5_APP_Iluminacion_y_Camaras",
        "M1_Piso2_APP_Integrado", "M2_TWR_Interior_Realista",
        "M2_TWR_Iluminacion_y_Camaras", "M3_Comedor_Integrado",
        "SEC_02B_PA_Planta_Alta", "SEC_02C_Piso2_Simulador_APP",
        "SEC_02D_Piso3_Torre_TWR", "SEC_04_Macro_Zona_Deportiva_y_Comedor",
        "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",
        "SEC_06_Vegetacion_y_Suelos_Cercanos",
        "SEC_07_Entorno_50km_y_Horizonte", "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
    "pa": frozenset({
        "PB_Ala_Este_02B_Integrada", "PB_02B_Techos_LED",
        "M6_PB_RAO_Corregido", "M1_PB_Ala_Este_Integrada",
        "M5_APP_Simulador_Interior", "M5_APP_Reforma_Arquitectonica",
        "M5_APP_Iluminacion_y_Camaras", "M1_Piso2_APP_Integrado",
        "M2_TWR_Interior_Realista", "M2_TWR_Iluminacion_y_Camaras",
        "M3_Comedor_Integrado", "SEC_02A_PB_Ala_Este",
        "SEC_02C_Piso2_Simulador_APP", "SEC_02D_Piso3_Torre_TWR",
        "SEC_03_Vialidad_Estacionamiento_y_Accesos",
        "SEC_04_Macro_Zona_Deportiva_y_Comedor",
        "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",
        "SEC_06_Vegetacion_y_Suelos_Cercanos",
        "SEC_07_Entorno_50km_y_Horizonte", "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
    "app": frozenset({
        "PB_Ala_Este_02B_Integrada", "PB_02B_Techos_LED",
        "M6_PB_RAO_Corregido", "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada", "M2_TWR_Interior_Realista",
        "M2_TWR_Iluminacion_y_Camaras", "07b_Int_Recorrido_Aeropuerto",
        "M3_Comedor_Integrado", "SEC_02A_PB_Ala_Este",
        "SEC_02B_PA_Planta_Alta", "SEC_02D_Piso3_Torre_TWR",
        "SEC_02E_Recorrido_Comun", "SEC_03_Vialidad_Estacionamiento_y_Accesos",
        "SEC_04_Macro_Zona_Deportiva_y_Comedor",
        "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves",
        "SEC_06_Vegetacion_y_Suelos_Cercanos",
        "SEC_07_Entorno_50km_y_Horizonte", "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
    "twr": frozenset({
        "PB_Ala_Este_02B_Integrada", "PB_02B_Techos_LED",
        "M6_PB_RAO_Corregido", "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada", "M5_APP_Simulador_Interior",
        "M5_APP_Reforma_Arquitectonica", "M5_APP_Iluminacion_y_Camaras",
        "M1_Piso2_APP_Integrado", "07b_Int_Recorrido_Aeropuerto",
        "M3_Comedor_Integrado", "SEC_02A_PB_Ala_Este",
        "SEC_02B_PA_Planta_Alta", "SEC_02C_Piso2_Simulador_APP",
        "SEC_02E_Recorrido_Comun", "SEC_04B_Comedor_Interior",
        "SEC_09_Plantillas_Tecnicas_Ocultas",
    }),
}


def _set_mode_visibility(
    mode: str,
    extra_hide_objs: list[str] | None = None,
    scripts_dir: Path | None = None,
) -> list[tuple[Any, bool]]:
    """
    Aplica visibilidad por sector mediante scripts/iuac_core/sectores.py (con fallback
    seguro para escenas sin jerarquia SEC_*). Devuelve lista de restauracion
    (obj, old_hide_render) sin alterar permanentemente el .blend.
    """
    scene = bpy.context.scene
    sectores_mod = _load_sectores_module(scripts_dir)
    if sectores_mod is not None:
        try:
            res = sectores_mod.aplicar_perfil_sector(
                scene,
                mode,
                view_layer=scene.view_layers[0],
            )
            print(
                f"[QA_CULL] mode={mode} -> {res['view_layer_perfil']} "
                f"(sec={res['usa_jerarquia_sec']}, mod={res['colecciones_modificadas']})",
                flush=True,
            )
        except Exception as exc:
            print(f"[QA_CULL] WARN sectores.py fallo para mode={mode}: {exc}; usando fallback", flush=True)
            sectores_mod = None

    if sectores_mod is None:
        lc_map: dict[str, Any] = {}
        _col_lc_map(scene.view_layers[0].layer_collection, lc_map)
        exc_exact = _FALLBACK_EXCLUDE_EXACT.get(mode, frozenset())
        protected = {"Scene Collection", "00_Slot_Edificio_IUAC_M1_M2", "00_Camaras_y_Referencia"}
        for cname, lc in lc_map.items():
            if cname in protected:
                lc.exclude = False
                continue
            cl = cname.lower()
            if cname in exc_exact:
                lc.exclude = True
            elif mode == "exterior":
                lc.exclude = any(k in cl for k in ("m1_pa_", "m5_", "m6_", "m2_twr_interior", "07b_int_", "pb_ala_este_02b", "pb_02b_techos"))
            elif mode in ("pb", "pa", "app"):
                lc.exclude = any(k in cl for k in (
                    "entorno_50km", "grama_3d", "terreno_modulos", "pantano", "cerros",
                    "hangar", "m4_", "m3_", "bismarckia", "cerca", "garita", "vias_acceso",
                    "carport", "vehic", "auto", "estacionamiento", "deportiv", "horizonte",
                    "conas", "postes", "flora", "arbol", "palma",
                ))
            else:
                lc.exclude = False
        # Garantizar que PB_Ala_Este_02B_Integrada y PB_02B_Techos_LED queden activas en modo pb
        if mode == "pb":
            for keep_cn in ("PB_Ala_Este_02B_Integrada", "PB_02B_Techos_LED", "SEC_02A_PB_Ala_Este"):
                if keep_cn in lc_map:
                    lc_map[keep_cn].exclude = False

    # Para tomas interiores/cutaway, asegurar 02_Techos_LED (legado) y manejar PB_02B_Techos_LED
    t_led = bpy.data.objects.get("02_Techos_LED")
    pb_led_col = bpy.data.collections.get("PB_02B_Techos_LED")
    restores: list[tuple[Any, bool]] = []

    def temp_hide(o: Any, hide: bool = True) -> None:
        if o is None:
            return
        restores.append((o, o.hide_render))
        o.hide_render = hide

    if t_led is not None:
        if mode == "pb":
            temp_hide(t_led, False)
            for ch in t_led.children_recursive:
                if ch.type == "MESH":
                    # Respetar techos/tiras antiguas ocultadas en auditoria PB (ej. Kilo!)
                    if ch.get("m6_v2_hidden", False):
                        temp_hide(ch, True)
                    else:
                        temp_hide(ch, False)
        elif mode == "exterior":
            temp_hide(t_led, True)

    if extra_hide_objs:
        for nm in extra_hide_objs:
            if nm == "02_Techos_LED":
                if t_led is not None:
                    temp_hide(t_led, True)
                    for ch in t_led.children_recursive:
                        if ch.type == "MESH":
                            temp_hide(ch, True)
                if pb_led_col is not None:
                    for ch in pb_led_col.all_objects:
                        if ch.type == "MESH":
                            temp_hide(ch, True)
            elif "*" in nm:
                for ob in bpy.data.objects:
                    if fnmatch.fnmatch(ob.name, nm):
                        temp_hide(ob, True)
            else:
                o = bpy.data.objects.get(nm)
                if o is not None:
                    temp_hide(o, True)
    bpy.context.view_layer.update()
    return restores



def _restore_visibility(restores: list[tuple[Any, bool]]) -> None:
    for o, old_hr in restores:
        try:
            o.hide_render = old_hr
        except Exception:
            pass


def _make_cam(name: str, loc: Vector, target: Vector, lens: float = 28.0, clip_end: float = 60000.0):
    cd = bpy.data.cameras.get(name) or bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.08
    cd.clip_end = clip_end
    co = bpy.data.objects.get(name)
    if co is None:
        co = bpy.data.objects.new(name, cd)
        bpy.context.scene.collection.objects.link(co)
    co.data = cd
    co.location = loc
    co.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()
    return co


def _add_temp_point_light(name: str, loc: Vector, energy: float = 250.0, radius: float = 0.6) -> Any:
    ld = bpy.data.lights.new(name, type="POINT")
    ld.energy = energy
    ld.shadow_soft_size = radius
    ld.color = (1.0, 0.96, 0.90)
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    bpy.context.scene.collection.objects.link(lo)
    return lo


def _obj_world_center(name: str) -> Vector | None:
    o = bpy.data.objects.get(name)
    if o is None or not o.bound_box:
        return None
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return sum(pts, Vector((0, 0, 0))) / len(pts)


def _col_world_bbox(name: str):
    col = bpy.data.collections.get(name)
    if col is None:
        return None
    pts = []
    for o in col.objects:
        if o.type == "MESH" and o.bound_box:
            for c in o.bound_box:
                pts.append(o.matrix_world @ Vector(c))
    if not pts:
        return None
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def main() -> None:
    args = _parse_args()
    sdir = Path(args.scripts_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res_x, res_y = (int(x) for x in args.res.lower().split("x"))

    print(f"[RAM] Load peak={_peak_ram_mib():.1f} MiB", flush=True)
    fp_before = _facade_fingerprint()
    roof_before = _check_terracotta_roof()

    patch_report: dict[str, Any] = {}
    if not args.skip_patch:
        t0 = time.time()
        # Modulo 1: 3 anotaciones sobre 06_qa_aerea_aeropuerto_golden.png
        m1 = _load_mod(sdir / "corregir_3_anotaciones_aerea_06.py", "mod_aerea06")
        if hasattr(m1, "aplicar_correcciones_aerea_06"):
            patch_report["m1_aerea06"] = m1.aplicar_correcciones_aerea_06(bpy)
        elif hasattr(m1, "aplicar_todas_las_correcciones"):
            patch_report["m1_aerea06"] = m1.aplicar_todas_las_correcciones(bpy)
        print(f"[PATCH] M1 aerea06 OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)

        # Modulo 2: PB Este (02_Techos_LED + Recepcion + Segunda Entrada + Direccion + Baño Norte 7.75x6)
        t0 = time.time()
        m2 = _load_mod(sdir / "auditar_y_corregir_pb_este.py", "mod_pb_este")
        patch_report["m2_pb_este"] = m2.auditar_y_corregir_pb_este(bpy, signs_dir=str(sdir / "signs"))
        print(f"[PATCH] M2 pb_este OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)

        # Modulo 3: PA Recuperada (Aula Delta 3.51x3.95 + Vestibulo Norte + forros blancos + auditoria salones)
        t0 = time.time()
        m3 = _load_mod(sdir / "auditar_y_corregir_pa_delta_y_salones.py", "mod_pa_delta")
        if hasattr(m3, "auditar_y_corregir_pa_delta"):
            patch_report["m3_pa_delta"] = m3.auditar_y_corregir_pa_delta(bpy, signs_dir=str(sdir / "signs"))
        elif hasattr(m3, "main"):
            patch_report["m3_pa_delta"] = m3.main()
        print(f"[PATCH] M3 pa_delta OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)

        # Modulo 4: Hangares Norte (oficinas acristaladas + 20 aeronaves instanciadas + GSE + Carport Guardia + CONAS)
        t0 = time.time()
        m4 = _load_mod(sdir / "mejorar_hangares_norte_y_conas.py", "mod_hangares")
        patch_report["m4_hangares"] = m4.mejorar_hangares_norte_y_conas(bpy, signs_dir=str(sdir / "signs"))
        print(f"[PATCH] M4 hangares OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)

        # Modulo 5: Entorno 50 km (si el script y .npz existen y no --skip-50km)
        m5_path = sdir / "construir_entorno_urbano_y_bosques_50km.py"
        if not args.skip_50km and m5_path.is_file():
            t0 = time.time()
            m5 = _load_mod(m5_path, "mod_50km")
            npz_p = args.npz_path or str(sdir / "entorno_50km_data.npz")
            if Path(npz_p).is_file():
                if hasattr(m5, "build_entorno_50km"):
                    patch_report["m5_50km"] = m5.build_entorno_50km(npz_p)
                elif hasattr(m5, "construir_entorno_50km"):
                    patch_report["m5_50km"] = m5.construir_entorno_50km(bpy, npz_p)
                elif hasattr(m5, "main"):
                    sys.argv = [str(m5_path), "--", "--data", npz_p]
                    patch_report["m5_50km"] = m5.main()
                print(f"[PATCH] M5 50km OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)
            else:
                print(f"[PATCH] M5 50km SKIP (falta {npz_p})", flush=True)

        # Modulo 6: Mezcla organica del parche marron/verde (Suelo_Terroso_Hangares_Oeste)
        m6_path = sdir / "mezclar_parche_marron_con_verde.py"
        if m6_path.is_file():
            t0 = time.time()
            m6 = _load_mod(m6_path, "mod_parche_verde")
            patch_report["m6_parche_verde"] = m6.mezclar_parche_marron_con_verde(bpy)
            print(f"[PATCH] M6 parche_verde OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)

        # Modulo 7: Auditoria satelital Zona A (M3_Ctx_Galpon_Orfa_SO) y Zona B (Oeste Anexo SVBC)
        m7_path = sdir / "corregir_zona_orfa_y_suelo_anexo_06.py"
        if m7_path.is_file():
            t0 = time.time()
            m7 = _load_mod(m7_path, "mod_orfa_anexo_06")
            patch_report["m7_orfa_anexo_06"] = m7.corregir_zona_orfa_y_suelo_anexo_06(bpy)
            print(f"[PATCH] M7 orfa_anexo_06 OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)

        # Modulo 8: Auditoria y mejora Poly Haven 2K PBR de Zona Deportiva y alrededores
        m8_path = sdir / "auditar_y_mejorar_zona_deportiva_polyhaven.py"
        if m8_path.is_file():
            t0 = time.time()
            m8 = _load_mod(m8_path, "mod_zona_deportiva_ph")
            patch_report["m8_zona_deportiva_ph"] = m8.auditar_y_mejorar_zona_deportiva_polyhaven(bpy)
            print(f"[PATCH] M8 zona_deportiva_ph OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)

        # Modulo 9: Sustitucion de palmeras (terminal hacia afuera, zona deportiva y carretera) por Date Palm instanciada
        m9_path = sdir / "sustituir_palmeras_date_palm_svbc.py"
        if m9_path.is_file():
            t0 = time.time()
            m9 = _load_mod(m9_path, "mod_date_palm_svbc")
            patch_report["m9_date_palm_svbc"] = m9.sustituir_palmeras_date_palm_svbc(bpy)
            print(f"[PATCH] M9 date_palm_svbc OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)

        # Modulo 10: Contenedores FoodKart 3D + cierre borde ortofoto + malla ciclonica
        m10_path = sdir / "mejorar_foodkart_y_cerca_deportiva.py"
        if m10_path.is_file():
            t0 = time.time()
            m10 = _load_mod(m10_path, "mod_foodkart_cerca")
            patch_report["m10_foodkart_cerca"] = m10.mejorar_foodkart_y_cerca_deportiva(bpy)
            print(f"[PATCH] M10 foodkart_cerca OK ({time.time()-t0:.1f}s) RAM={_peak_ram_mib():.1f} MiB", flush=True)

    # Salvaguarda anti-regresión vial (VIAL_W3)
    vial_guard = _vialidad_anti_regression_guard()
    patch_report["vialidad_guard"] = vial_guard
    print(f"[VERIFY] VIALIDAD_GUARD_OK={vial_guard['ok']} issues={vial_guard['issues']}", flush=True)

    # Verificar integridad absoluta de fachadas y techo terracota
    fp_after = _facade_fingerprint()
    roof_after = _check_terracotta_roof()
    facade_match = (fp_before == fp_after)
    print(f"[VERIFY] FACADE_INTACT={facade_match} | ROOF_BEFORE={roof_before} | ROOF_AFTER={roof_after}", flush=True)
    if not facade_match:
        print(f"[VERIFY] WARN DIFF: before={fp_before} after={fp_after}", flush=True)
        raise RuntimeError("ABORTADO: cambió el fingerprint de las fachadas del aeropuerto!")

    if args.out_blend:
        t0 = time.time()
        bpy.ops.wm.save_as_mainfile(filepath=args.out_blend, compress=True)
        print(f"[SAVE] {args.out_blend} ({Path(args.out_blend).stat().st_size/1048576:.1f} MiB) in {time.time()-t0:.1f}s", flush=True)

    # Hooks opcionales CLI para ejecutar Bloque 3 / Validador sobre el .blend guardado
    if args.run_vialidad_bloque3 and args.out_blend:
        import subprocess
        b3_script = sdir / "reconstruir_vialidad_bloque3_vias_nuevas_y_flota.py"
        if b3_script.is_file():
            subprocess.run([bpy.app.binary_path, "-b", args.out_blend, "--python-exit-code", "1", "--python", str(b3_script), "--", "--output", args.out_blend], check=True)
    if args.validate_vialidad_gate and args.out_blend:
        import subprocess
        val_script = sdir / "validar_gate_vialidad_svbc.py"
        if val_script.is_file():
            res = subprocess.run([bpy.app.binary_path, "-b", args.out_blend, "--python", str(val_script), "--", "--out-json", str(out_dir / "validador_gate.json"), "--out-md", str(out_dir / "validador_gate.md")], check=False)
            print(f"[VERIFY] VALIDADOR_EXIT={res.returncode}", flush=True)

    if args.apply_only:
        with open(out_dir / "patch_report.json", "w", encoding="utf-8") as f:
            json.dump(patch_report, f, indent=2, ensure_ascii=False)
        return

    # --- Render QA en Blender 4.5.9 LTS + AgX + OptiX ---
    backend, low_ram = _setup_cycles_and_agx(res_x, res_y, args.spp, tex_limit=args.tex_limit)
    print(f"[QA] Cycles backend={backend} low_ram={low_ram} res={res_x}x{res_y} spp={args.spp} tex={args.tex_limit}", flush=True)

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None
    R = root.matrix_world

    def bw(x: float, y: float, z: float) -> Vector:
        return R @ Vector((x, y, z))

    # Coordenadas dinámicas para casilla/barrera, módulos técnicos, hangares y Guardia (en local B!)
    bar_c = _obj_world_center("Barrera_Guardia") or Vector((-29.5, 42.0, 1.0))
    mod_c = _obj_world_center("M4_Edif_H1_Modulo_Tecnico_1") or Vector((118.0, 62.0, 2.0))
    ri_b = R.inverted()
    guard_col = bpy.data.collections.get("04_Ext_Ala_Izquierda_Guardia")
    g_pts_b = []
    if guard_col is not None:
        for go in guard_col.objects:
            if go.type == "MESH" and go.bound_box:
                for gc in go.bound_box:
                    g_pts_b.append(ri_b @ (go.matrix_world @ Vector(gc)))
    if g_pts_b:
        gx0_b, gx1_b = min(p.x for p in g_pts_b), max(p.x for p in g_pts_b)
        gy0_b, gy1_b = min(p.y for p in g_pts_b), max(p.y for p in g_pts_b)
    else:
        gx0_b, gx1_b, gy0_b, gy1_b = -68.0, -32.0, 0.0, 26.0
    # H1 R2_SSE apron center in world
    import math
    h1_a = math.radians(-12.80)
    hu = Vector((math.cos(h1_a), math.sin(h1_a), 0.0))
    hv = Vector((-math.sin(h1_a), math.cos(h1_a), 0.0))
    def h1w(u, v, z): return hu * u + hv * v + Vector((0, 0, z))

    # Lista completa de 23 vistas QA (incluye 5 nuevas para 0 puntos ciegos):
    # (filename, mode, loc, target, lens, exposure, spp_mult, hide_objs, temp_lights)
    shots = [
        # --- ZONA DEPORTIVA (4) ---
        ("01_qa_grama3d_cercana.png", "exterior", Vector((263.8, 281.8, 1.48)), Vector((278.5, 305.5, 2.20)), 28.0, 0.0, 1.0, [], []),
        ("02_qa_grama3d_cancha_mediana.png", "exterior", Vector((240.0, 261.0, 18.5)), Vector((279.0, 309.0, 2.2)), 26.0, 0.0, 1.0, [], []),
        ("02b_qa_deportiva_estac_comedor.png", "exterior", Vector((244.0, 182.0, 14.5)), Vector((272.0, 278.0, 2.2)), 26.0, 0.0, 1.0, [], []),
        ("02c_qa_deportiva_caney_plaza_detalle.png", "exterior", Vector((255.0, 266.0, 3.6)), Vector((268.0, 286.0, 1.8)), 26.0, 0.0, 1.0, [], []),
        # --- EXTERIORES (9) ---
        ("06_qa_aerea_aeropuerto_golden.png", "exterior", Vector((-65.0, -55.0, 32.0)), Vector((15.0, 45.0, 4.0)), 26.0, 0.0, 1.25, [], []),
        ("06b_qa_orfa_carretera.png", "exterior", Vector((115.0, -5.0, 28.0)), Vector((215.0, 62.0, 3.0)), 32.0, 0.0, 1.0, [], []),
        ("06c_qa_suelo_anexo_oeste.png", "exterior", Vector((-26.0, 10.0, 14.0)), Vector((4.0, 42.0, 1.5)), 30.0, 0.0, 1.0, [], []),
        ("07_qa_portada_fachada_baer.png", "exterior", bw(-6.0, -42.0, 2.8), bw(-4.0, 2.0, 4.6), 24.0, 0.0, 1.25, [], []),
        ("16_qa_casilla_barrera_estac.png", "exterior", bar_c + Vector((16.0, -18.0, 9.5)), bar_c + Vector((0.0, 1.5, 0.2)), 32.0, 0.0, 1.0, [], []),
        ("16b_qa_estacionamiento_derecho_rayado.png", "exterior", Vector((24.0, -32.0, 62.0)), Vector((24.0, -24.0, 0.0)), 28.0, 0.0, 1.0, [], []),
        ("18_qa_modulos_tecnicos_este.png", "exterior", mod_c + Vector((-34.0, -28.0, 16.0)), mod_c + Vector((6.0, 2.0, 1.0)), 28.0, 0.0, 1.0, [], []),
        ("19_qa_hangares_norte_aviones_oficinas.png", "exterior", h1w(44.0, 184.0, 4.0), h1w(44.0, 228.0, 2.4), 24.0, 0.0, 1.25, [], []),
        ("19b_qa_hangares_norte_vista_completa.png", "exterior", h1w(56.0, 75.0, 68.0), h1w(56.0, 232.0, 2.0), 26.0, 0.0, 1.0, [], []),
        ("20_qa_entorno_50km_aerea_alta.png", "exterior", Vector((220.0, -480.0, 380.0)), Vector((-120.0, 900.0, 10.0)), 24.0, 0.0, 1.0, [], []),
        ("31_qa_conas_gaes52_sede.png", "exterior", Vector((-2048.0, 4748.0, 22.0)), Vector((-2015.5, 4791.1, 4.2)), 30.0, 0.0, 1.0, [], []),
        # --- PB ESTE (10) ---
        ("21_qa_pb_cutaway_cenital.png", "pb", bw(16.8, -11.5, 46.0), bw(16.8, 19.5, 0.8), 26.0, 0.0, 1.0, [
            "02_Techos_LED", "PB_Losa_Cubierta*", "PB_Azotea_*", "Azotea_Este_*", "Azotea_Canal_*",
            "Azotea_Muro_Div*", "M6_HallSur_Tragaluz_*",
            "Mesh_1164", "Mesh_1008", "Mesh_1016", "RecP_Plafon_*",
            "M6V2_RecP_Techo_Ext_E", "M6V2_RecP_LED_E", "M6V2_BN_Techo", "M6V2_BN_LED_*",
            "M6V2_NE_*Techo*", "M6V2_NE_*LED*", "M6_Techo_*", "PA_*", "Nave_Central_*",
        ], []),
        ("21b_qa_pb_aula_kilo_interior.png", "pb", bw(20.25, 18.2, 1.65), bw(20.25, 26.6, 1.25), 21.0, 0.0, 1.0, [], [(bw(19.6, 21.0, 2.75), 65.0), (bw(21.4, 24.5, 2.75), 65.0)]),
        ("22_qa_pb_entrada_exterior.png", "pb", bw(8.60, -5.80, 1.65), bw(8.10, 4.40, 1.45), 24.0, 0.0, 1.0, [], []),
        ("23_qa_pb_recepcion_y_portal.png", "pb", bw(7.80, 1.05, 1.60), bw(6.45, 7.20, 1.42), 20.0, -0.15, 1.25, [], [(bw(6.8, 2.8, 2.65), 80.0), (bw(6.2, 6.8, 2.65), 65.0)]),
        ("24_qa_pb_primer_y_segundo_pasillo.png", "pb", bw(5.60, 15.95, 1.62), bw(19.50, 15.95, 1.50), 22.0, -0.20, 1.25, [], [(bw(6.8, 16.0, 2.65), 60.0), (bw(12.0, 16.0, 2.75), 65.0), (bw(21.0, 16.0, 2.75), 75.0), (bw(25.8, 16.0, 2.70), 80.0)]),
        ("25_qa_pb_banos_norte_775x6.png", "pb", bw(21.48, 26.61, 10.50), bw(21.48, 33.01, 0.70), 24.0, 0.1, 1.0, [
            "PB_Losa_Cubierta*", "PB_Azotea_*", "Azotea_Este_*", "Azotea_Canal_*",
            "M6V2_BN_Techo", "M6V2_BN_LED_*", "M6V2_NE_*Techo*", "M6V2_NE_*LED*", "Mesh_1164",
        ], [(bw(19.58, 33.01, 3.8), 90.0), (bw(23.58, 33.01, 3.8), 90.0)]),
        ("25b_qa_pb_bano_norte_interior.png", "pb", bw(21.73, 30.86, 1.55), bw(24.18, 33.31, 1.15), 20.0, -0.05, 1.0, [], [(bw(23.38, 32.01, 2.75), 80.0), (bw(23.38, 34.61, 2.75), 65.0)]),
        ("25c_qa_pb_banos_dc_56.png", "pb", bw(22.95, 10.65, 1.50), bw(22.95, 14.35, 1.15), 20.0, -0.10, 1.0, [], [(bw(21.2, 12.2, 2.40), 75.0), (bw(24.0, 12.2, 2.40), 75.0)]),
        ("26_qa_pb_aulas_y_direccion.png", "pb", bw(10.60, 10.60, 1.72), bw(10.50, 6.60, 1.35), 20.0, -0.15, 1.0, [], [(bw(10.3, 8.9, 2.6), 65.0), (bw(11.2, 7.7, 2.6), 55.0)]),
        ("26b_qa_pb_cuartico_y_avion.png", "pb", bw(11.05, 6.18, 1.54), bw(11.66, 7.95, 1.15), 20.0, -0.10, 1.0, [], [(bw(11.20, 7.95, 2.70), 95.0)]),
        # --- PA & CONAS (4) ---
        ("27_qa_pa_vestibulo_delta_eco.png", "pa", bw(-4.95, 26.65, 6.18), bw(-4.62, 29.90, 5.75), 19.0, -0.15, 1.0, [], [(bw(-4.9, 28.6, 6.8), 75.0)]),
        ("28_qa_pa_aula_delta_interior.png", "pa", bw(-3.55, 30.85, 6.22), bw(-1.35, 27.65, 5.70), 19.0, -0.15, 1.0, [], [(bw(-2.1, 29.4, 6.95), 85.0)]),
        ("29_qa_pa_cutaway_general.png", "pa", bw(-4.2, 22.0, 19.0), bw(-4.0, 29.0, 5.4), 24.0, 0.1, 1.0, [
            "VestN_Techo*", "VestN_LED_*", "DeltaV2_Techo", "Techo_Delta_*", "Panel_L_Delta_*", "Techo_PA6_Eco_*",
            "PB_Losa_Cubierta*", "PB_Azotea_*", "PA_Losa_Cubierta*", "PA_Airside_Aula_Eco", "PA_Area_Descanso_2_Cubierta",
            "Int7_*", "Int6_*", "M1_P2_*", "M5_*", "Torre_Antigua_*", "Torre_Este_*", "TWR_*",
            "Baranda_*", "Escalera_*", "Piso2_*", "Piso3_*",
        ], []),
        ("30_qa_guardia_carport_y_conas.png", "exterior", bw(gx0_b - 18.0, gy0_b - 22.0, 6.5), bw(gx0_b - 2.0, 0.5 * (gy0_b + gy1_b), 2.2), 26.0, 0.0, 1.0, [], []),
    ]

    only_set = {x.strip() for x in args.only.split(",") if x.strip()}
    scene = bpy.context.scene
    render_stats = []
    prev_sig: tuple[str, tuple[str, ...]] | None = None
    for fn, mode, loc, tgt, lens, exp, spp_m, hide_objs, t_lights in shots:
        if only_set and not any(tok in fn for tok in only_set):
            continue
        t0 = time.time()
        cur_sig = (mode, tuple(sorted(hide_objs)))
        # Desactivar persistent_data en hosts <20 GiB RAM o al cambiar de modo / hide_objs
        scene.render.use_persistent_data = (not low_ram) and (prev_sig is None or prev_sig == cur_sig)
        restores = _set_mode_visibility(mode, hide_objs, scripts_dir=sdir)
        temp_l_objs = [_add_temp_point_light(f"_tmp_qa_{i}_{fn}", lp, en) for i, (lp, en) in enumerate(t_lights)]
        old_exp = scene.view_settings.exposure
        old_spp = scene.cycles.samples
        scene.view_settings.exposure = exp
        scene.cycles.samples = max(24, int(round(args.spp * spp_m)))
        scene.camera = _make_cam("Cam_QA_" + fn.replace(".png", ""), loc, tgt, lens=lens)
        scene.render.filepath = str(out_dir / fn)
        bpy.ops.render.render(write_still=True)
        for lo in temp_l_objs:
            bpy.data.objects.remove(lo, do_unlink=True)
        _restore_visibility(restores)
        scene.view_settings.exposure = old_exp
        scene.cycles.samples = old_spp
        prev_sig = cur_sig
        sz_kb = (out_dir / fn).stat().st_size // 1024
        dt = time.time() - t0
        ram = _peak_ram_mib()
        render_stats.append({"file": fn, "sec": round(dt, 1), "kb": sz_kb, "peak_ram_mib": round(ram, 1)})
        print(f"[QA_DONE] {fn} -> {dt:.1f}s ({sz_kb} KB) peak_ram={ram:.1f} MiB", flush=True)

    with open(out_dir / "qa_summary.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "facade_intact": facade_match,
                "roof_before": roof_before,
                "roof_after": roof_after,
                "backend": backend,
                "peak_ram_mib": round(_peak_ram_mib(), 1),
                "patch_report": patch_report,
                "renders": render_stats,
            },
            f,
            indent=2,
            ensure_ascii=False,
        )
    print(f"[ALL_DONE] renders={len(render_stats)} peak_ram={_peak_ram_mib():.1f} MiB", flush=True)


if __name__ == "__main__":
    main()
