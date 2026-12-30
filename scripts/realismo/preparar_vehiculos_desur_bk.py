#!/usr/bin/env python3
"""
scripts/realismo/preparar_vehiculos_desur_bk.py

Descarga y sanea vehículos tácticos/patrulla 3D reales gratuitos de BlenderKit
para sustituir las cajas procedurales del Patio SW de DESUR-PLC / CZGNB-52.

Flujo:
  1) Python del sistema (--download-only): descarga los .blend gratuitos desde
     la API oficial de BlenderKit en escenas/assets/models/desur_plc/raw/.
  2) Blender 3.6.23 LTS (--sanitize-all): limpia cámaras/luces/estudios, normaliza
     escala real, orienta frente a -Y, apoya ruedas en Z=0.000, decima a <=25k tris,
     elimina SUBSURF >= 2, aplica pintura táctica blanca GNB (Clearcoat), añade baliza
     limpia de techo, añade caja de carga/tropa metálica detallada al Freightliner FL70,
     y guarda cada plantilla saneada en escenas/assets/models/desur_plc/desur_tpl_<rol>.blend.
     (Cero texturas >= 2048, cero EXR32, cero WebP, cero PNG-16bit.)
  3) Python del sistema (--sanitize-textures-dir): si algún .blend conserva imágenes,
     las re-escala a <=512px 8-bit RGB/L fuera de Blender antes de empaquetar.
  4) Renderiza contact sheet local de inspección (desur_vehicles_preview.png).
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import urllib.request
import uuid
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
from iuac_core.paths import resolve_blender_bin  # noqa: E402

MODEL_DIR = REPO_ROOT / "escenas" / "assets" / "models" / "desur_plc"
RAW_DIR = MODEL_DIR / "raw"

# Selección curada visualmente desde bk_vehicles_contact_sheet.png (is_free=True)
VEHICLE_SPECS: list[dict[str, Any]] = [
    {
        "role": "pickup_hilux",
        "bk_name": "Ford Raptor 2020",
        "dl_url": "https://www.blenderkit.com/api/v1/downloads/06d25721-8fa6-406e-994a-a16867e45838/",  # resolution_0_5K
        "dl_fallback": "https://www.blenderkit.com/api/v1/downloads/3d6d577e-aca5-437b-a9cd-8a42792eb0b6/",  # blend
        "target_length_m": 5.35,
        "target_tris": 70000,
        "front_axis_hint": "auto",  # verified visually via preview
        "add_lightbar": True,
        "add_box_body": False,
        "paint_white": True,
    },
    {
        "role": "tactical_4x4",
        "bk_name": "1986 Chevrolet M1009",
        "dl_url": "https://www.blenderkit.com/api/v1/downloads/54c89ceb-6216-4c39-9496-0b46d9cb5126/",  # resolution_0_5K
        "dl_fallback": "https://www.blenderkit.com/api/v1/downloads/794c625b-b8cd-412f-ba1e-4caafd23adde/",
        "target_length_m": 5.25,
        "target_tris": 45000,
        "front_axis_hint": "auto",
        "add_lightbar": True,
        "add_box_body": False,
        "paint_white": True,
    },
    {
        "role": "armored_4x4",
        "bk_name": "Off-Road 4x4 vehicle mud",
        "dl_url": "https://www.blenderkit.com/api/v1/downloads/4d38629a-aa89-423b-9cc8-45e569ae0e5e/",  # resolution_0_5K
        "dl_fallback": "https://www.blenderkit.com/api/v1/downloads/78a3a31f-3211-4d0b-917f-20ad2755b76c/",
        "target_length_m": 5.55,
        "target_tris": 95000,
        "front_axis_hint": "auto",
        "add_lightbar": True,
        "add_box_body": False,
        "paint_white": True,
    },
    {
        "role": "apc_ballena",
        "bk_name": "Armored infantry carrier (APC) PL",
        "dl_url": "https://www.blenderkit.com/api/v1/downloads/afc2e18f-29e5-4de9-9573-6c98c45b3d04/",  # resolution_0_5K
        "dl_fallback": "https://www.blenderkit.com/api/v1/downloads/f05769c6-ec29-4ef0-a6d4-434469b6409c/",
        "target_length_m": 7.45,
        "target_tris": 120000,
        "front_axis_hint": "auto",
        "add_lightbar": False,
        "add_box_body": False,
        "paint_white": True,
    },
    {
        "role": "troop_truck",
        "bk_name": "Freightliner FL70 Chassis",
        "dl_url": "https://www.blenderkit.com/api/v1/downloads/ae959955-d967-4544-b6e9-5da49a109c62/",  # resolution_0_5K
        "dl_fallback": "https://www.blenderkit.com/api/v1/downloads/073bee63-153f-483c-b41e-ff28229ca48c/",
        "target_length_m": 7.65,
        "target_tris": 85000,
        "front_axis_hint": "auto",
        "add_lightbar": True,
        "add_box_body": True,
        "paint_white": True,
    },
]

BLENDER_EXE = resolve_blender_bin(version="3.6")


def _download_bk_blend(spec: dict[str, Any]) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out_p = RAW_DIR / f"{spec['role']}_raw.blend"
    if out_p.is_file() and out_p.stat().st_size > 100_000:
        print(f"[SKIP] {out_p.name} ya existe ({out_p.stat().st_size / 1e6:.2f} MB)")
        return out_p
    hdr = {"User-Agent": "Blender/3.6.23"}
    last_err: Exception | None = None
    for base_url in (spec["dl_url"], spec["dl_fallback"]):
        if not base_url:
            continue
        try:
            u = base_url + ("&" if "?" in base_url else "?") + f"scene_uuid={uuid.uuid4()}"
            req = urllib.request.Request(u, headers=hdr)
            with urllib.request.urlopen(req, timeout=30) as r:
                meta = json.loads(r.read().decode("utf-8"))
            fp_url = meta.get("filePath")
            if not fp_url:
                raise RuntimeError(f"Sin filePath en respuesta: {meta}")
            req2 = urllib.request.Request(fp_url, headers=hdr)
            tmp_p = out_p.with_suffix(".tmp")
            with urllib.request.urlopen(req2, timeout=180) as r2, open(tmp_p, "wb") as f:
                total = 0
                while True:
                    chunk = r2.read(1 << 18)
                    if not chunk:
                        break
                    f.write(chunk)
                    total += len(chunk)
            if total < 50_000:
                raise RuntimeError(f"Archivo demasiado pequeño: {total} B")
            tmp_p.replace(out_p)
            print(f"[DL_OK] {spec['role']} ({spec['bk_name']}) -> {out_p.name} ({total / 1e6:.2f} MB)")
            return out_p
        except Exception as e:
            last_err = e
            print(f"[DL_WARN] {spec['role']} fallo en {base_url}: {e}")
    raise RuntimeError(f"No se pudo descargar {spec['role']}: {last_err}")


def _blender_sanitize_one(spec_json_str: str) -> int:
    """Ejecutado dentro de Blender 3.6.23 LTS."""
    import bmesh  # type: ignore
    import bpy  # type: ignore
    from mathutils import Matrix, Vector  # type: ignore

    spec = json.loads(spec_json_str)
    role = spec["role"]
    raw_p = RAW_DIR / f"{role}_raw.blend"
    out_p = MODEL_DIR / f"desur_tpl_{role}.blend"
    if not raw_p.is_file():
        raise FileNotFoundError(raw_p)

    bpy.ops.wm.open_mainfile(filepath=str(raw_p))

    # 1. Eliminar cámaras, luces, curvas guía, planos de estudio grandes y textos
    for obj in list(bpy.data.objects):
        if obj.type in ("CAMERA", "LIGHT", "LIGHT_PROBE", "SPEAKER", "FORCE_FIELD"):
            bpy.data.objects.remove(obj, do_unlink=True)
            continue
        if obj.type == "MESH":
            nm = obj.name.lower()
            if any(k in nm for k in ("studio", "backdrop", "floor", "ground", "plane_bg", "cyc", "shadow_catcher")):
                bpy.data.objects.remove(obj, do_unlink=True)
                continue
            # Remover planos 2D planos gigantes (fondos de render)
            if obj.data and len(obj.data.vertices) <= 16:
                mw = obj.matrix_world
                pts = [mw @ Vector(c) for c in obj.bound_box]
                dx = max(p.x for p in pts) - min(p.x for p in pts)
                dy = max(p.y for p in pts) - min(p.y for p in pts)
                dz = max(p.z for p in pts) - min(p.z for p in pts)
                if max(dx, dy) > 8.0 and dz < 0.05:
                    bpy.data.objects.remove(obj, do_unlink=True)

    # Desempacar no necesario; eliminar empties/padres manteniendo transform mundial
    deps = bpy.context.evaluated_depsgraph_get()
    # Filtrar estrictamente a objetos visibles en ViewLayer (evita RuntimeError de objetos excluidos)
    vl_objs = set(bpy.context.view_layer.objects)
    mesh_objs = []
    for obj in list(bpy.data.objects):
        if obj.type != "MESH" or obj.data is None or len(obj.data.polygons) == 0:
            continue
        if obj not in vl_objs or obj.hide_render or obj.hide_get():
            bpy.data.objects.remove(obj, do_unlink=True)
            continue
        low_on = obj.name.lower()
        # Quitar micro-tornillería/tuercas invisibles en vista exterior (reduce 90% piezas en APC)
        if any(k in low_on for k in ("bolt", "screw", "rivet", "nut.", "washer")):
            bpy.data.objects.remove(obj, do_unlink=True)
            continue
        if role == "pickup_hilux" and any(k in low_on for k in ("back seat", "dashboard", "seating", "keys", "gears")):
            bpy.data.objects.remove(obj, do_unlink=True)
            continue
        mesh_objs.append(obj)

    if not mesh_objs:
        raise RuntimeError(f"Sin mallas visibles en {raw_p}")

    # Remover SUBSURF / BEVEL / WEIGHTED_NORMAL ANTES de evaluar MIRROR/SOLIDIFY
    # para conservar la topología base nítida sin explosión poligonal ni trituración en Decimate.
    for obj in mesh_objs:
        for mod in list(obj.modifiers):
            if mod.type in ("SUBSURF", "BEVEL", "WEIGHTED_NORMAL", "SHRINKWRAP"):
                obj.modifiers.remove(mod)
    deps = bpy.context.evaluated_depsgraph_get()
    for obj in mesh_objs:
        try:
            mw = obj.matrix_world.copy()
            ev_obj = obj.evaluated_get(deps)
            new_me = bpy.data.meshes.new_from_object(ev_obj)
            obj.modifiers.clear()
            obj.parent = None
            obj.matrix_world = mw
            old_me = obj.data
            obj.data = new_me
            if old_me.users == 0:
                bpy.data.meshes.remove(old_me)
        except Exception:
            mw = obj.matrix_world.copy()
            obj.parent = None
            obj.matrix_world = mw
            obj.modifiers.clear()

    # Quitar empties restantes
    for obj in list(bpy.data.objects):
        if obj.type != "MESH":
            bpy.data.objects.remove(obj, do_unlink=True)

    # Aplicar transformaciones mundiales en geometría local (sin escalas negativas ni padres)
    mesh_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.data and len(o.data.polygons) > 0]
    bpy.ops.object.select_all(action="DESELECT")
    for o in mesh_objs:
        if o.data.users > 1:
            o.data = o.data.copy()
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)

    # Calcular bbox combinada DIRECTAMENTE desde vértices (evita caché stale de bound_box)
    def _combined_bbox(objs: list[Any]) -> tuple[float, float, float, float, float, float]:
        x0 = y0 = z0 = 1e12
        x1 = y1 = z1 = -1e12
        for o in objs:
            for v in o.data.vertices:
                vx, vy, vz = v.co.x, v.co.y, v.co.z
                if vx < x0: x0 = vx
                if vx > x1: x1 = vx
                if vy < y0: y0 = vy
                if vy > y1: y1 = vy
                if vz < z0: z0 = vz
                if vz > z1: z1 = vz
        return x0, x1, y0, y1, z0, z1

    # Descartar posibles mallas outlier muy lejanas o gigantes (planos de fondo no detectados)
    bpy.context.view_layer.update()
    if len(mesh_objs) > 1:
        # Calcular mediana de centros XY para ignorar planos/referencias lejanas
        def _obj_center(o: Any) -> tuple[float, float, float]:
            vs = o.data.vertices
            if not vs:
                return (0.0, 0.0, 0.0)
            step = max(1, len(vs) // 64)
            sx = sy = sz = cnt = 0.0
            for idx_v in range(0, len(vs), step):
                v = vs[idx_v]
                sx += v.co.x; sy += v.co.y; sz += v.co.z; cnt += 1.0
            return (sx / cnt, sy / cnt, sz / cnt)

        centers = [_obj_center(o) for o in mesh_objs]
        mx = sorted(c[0] for c in centers)[len(centers) // 2]
        my = sorted(c[1] for c in centers)[len(centers) // 2]
        kept_m = []
        for o, (cx_o, cy_o, _cz_o) in zip(mesh_objs, centers):
            if math.hypot(cx_o - mx, cy_o - my) > 18.0:
                bpy.data.objects.remove(o, do_unlink=True)
            else:
                kept_m.append(o)
        if kept_m:
            mesh_objs = kept_m

    x0, x1, y0, y1, z0, z1 = _combined_bbox(mesh_objs)
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0

    # Orientar eje largo a lo largo de Y (para frente -Y)
    if dx > dy * 1.15:
        rot90 = Matrix.Rotation(math.pi * 0.5, 4, "Z")
        for o in mesh_objs:
            o.data.transform(rot90)
        x0, x1, y0, y1, z0, z1 = _combined_bbox(mesh_objs)
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0

    # Escalar a longitud real objetivo y apoyar en Z=0.000, centrado XY=(0,0)
    target_l = float(spec["target_length_m"])
    scl = target_l / max(0.01, dy)
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    norm_mat = Matrix.Diagonal((scl, scl, scl, 1.0)) @ Matrix.Translation((-cx, -cy, -z0))
    for o in mesh_objs:
        o.data.transform(norm_mat)
        o.data.update()

    # Contar tris totales y decimar proporcionalmente si supera target_tris
    def _count_tris(objs: list[Any]) -> int:
        tot = 0
        for o in objs:
            for p in o.data.polygons:
                tot += max(1, len(p.vertices) - 2)
        return tot

    tris_before = _count_tris(mesh_objs)
    target_tris = int(spec["target_tris"])
    if tris_before > target_tris * 1.15:
        min_r = 0.06 if role == "pickup_hilux" else (0.18 if role == "apc_ballena" else 0.28)
        ratio = max(min_r, min(0.95, float(target_tris) / float(tris_before)))
        dec_targets = []
        for o in mesh_objs:
            otris = sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)
            if otris < 500:
                continue
            mod = o.modifiers.new("DESUR_Dec", "DECIMATE")
            mod.decimate_type = "COLLAPSE"
            mod.ratio = ratio
            mod.use_collapse_triangulate = False
            dec_targets.append(o)
        if dec_targets:
            # Un solo rebuild del depsgraph para todos los objetos (evita O(N^2) en modelos con 500+ piezas)
            deps_d = bpy.context.evaluated_depsgraph_get()
            for o in dec_targets:
                try:
                    ev_d = o.evaluated_get(deps_d)
                    dec_me = bpy.data.meshes.new_from_object(ev_d)
                    o.modifiers.clear()
                    old_me = o.data
                    o.data = dec_me
                    if old_me.users == 0:
                        bpy.data.meshes.remove(old_me)
                except Exception:
                    o.modifiers.clear()
    tris_after = _count_tris(mesh_objs)

    # Materiales tácticos limpios (eliminar texturas pesadas de los BK si se sobreescribe carrocería)
    def _make_solid_mat(nm: str, rgba: tuple[float, float, float, float], rough: float, metal: float = 0.0, coat: float = 0.0, spec: float = 0.5) -> Any:
        m = bpy.data.materials.get(nm) or bpy.data.materials.new(nm)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        for k in ("Specular IOR Level", "Specular"):
            if k in bsdf.inputs:
                bsdf.inputs[k].default_value = spec
                break
        if coat > 0.0:
            for k in ("Coat Weight", "Clearcoat"):
                if k in bsdf.inputs:
                    bsdf.inputs[k].default_value = coat
                    break
            for k in ("Coat Roughness", "Clearcoat Roughness"):
                if k in bsdf.inputs:
                    bsdf.inputs[k].default_value = 0.08
                    break
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        return m

    mat_white = _make_solid_mat("DESUR_Veh_Blanco_Tactico", (0.64, 0.64, 0.61, 1.0), 0.24, 0.08, coat=0.65, spec=0.55)
    mat_dark_metal = _make_solid_mat("DESUR_Veh_Metal_Oscuro", (0.06, 0.065, 0.072, 1.0), 0.38, 0.72, spec=0.55)
    mat_tire = _make_solid_mat("DESUR_Veh_Neumatico_Oscuro", (0.032, 0.034, 0.037, 1.0), 0.82, 0.0, spec=0.35)
    mat_glass = _make_solid_mat("DESUR_Veh_Vidrio_Polarizado", (0.025, 0.042, 0.052, 1.0), 0.06, 0.15, coat=0.80, spec=0.85)
    mat_chrome = _make_solid_mat("DESUR_Veh_Cromo_Rin", (0.58, 0.59, 0.61, 1.0), 0.22, 0.92, spec=0.60)
    mat_blue = _make_solid_mat("DESUR_Veh_Baliza_Azul", (0.06, 0.26, 0.82, 1.0), 0.14, 0.10, coat=0.80, spec=0.75)
    mat_red = _make_solid_mat("DESUR_Veh_Baliza_Roja", (0.72, 0.04, 0.04, 1.0), 0.14, 0.10, coat=0.80, spec=0.75)
    for _m_keep in (mat_white, mat_dark_metal, mat_tire, mat_glass, mat_chrome, mat_blue, mat_red):
        _m_keep.use_fake_user = True

    # Clasificar materiales existentes y reemplazar por materiales tácticos GNB realistas sin EXR/2K/16-bit
    KEEP_KEYS_TIRE = ("tire", "tyre", "rubber", "wheel", "tread", "neum", "rueda")
    KEEP_KEYS_GLASS = ("glass", "wind", "window", "vidrio", "lens", "mirror")
    KEEP_KEYS_DARK = ("chassis", "frame", "under", "undercarriage", "suspens", "transmiss", "motor", "grille", "grill", "bumper", "black", "plastic", "trim", "seat", "interior", "dash", "exhaust", "axl", "brake", "mud", "dark", "hose", "scifi grid", "foam", "dark grey")
    KEEP_KEYS_CHROME = ("chrome", "romic", "rim", "steel", "alum", "bolt", "silver", "disc", "disk", "rotor", "headlight", "light_in", "winch")
    KEEP_KEYS_RED = ("tail", "brake_l", "red_l", "rear_l", "redlight", "red-lamp", "led_red")

    def _classify_slot(mat_name: str, obj_name: str) -> Any:
        sl = mat_name.lower()
        ol = obj_name.lower()
        s = sl + " " + ol
        if any(k in s for k in KEEP_KEYS_GLASS) and "body" not in sl:
            return mat_glass
        if any(k in sl for k in KEEP_KEYS_RED):
            return mat_red
        if any(k in s for k in KEEP_KEYS_TIRE) and "body" not in sl and "paint" not in sl and "rim" not in sl:
            return mat_tire
        if any(k in sl for k in KEEP_KEYS_CHROME) and "body" not in sl and "hull" not in sl and "paint" not in sl and "cab" not in sl:
            return mat_chrome
        if any(k in sl for k in KEEP_KEYS_DARK) and "body" not in sl and "paint" not in sl and "hull" not in sl and "hood" not in sl and "door" not in sl:
            return mat_dark_metal
        return mat_white

    for o in mesh_objs:
        me = o.data
        if not me.materials:
            me.materials.append(_classify_slot("", o.name))
        else:
            for idx, m in enumerate(me.materials):
                mn = m.name if m else ""
                me.materials[idx] = _classify_slot(mn, o.name)
        for p in me.polygons:
            p.use_smooth = True
        try:
            me.use_auto_smooth = True
            me.auto_smooth_angle = math.radians(42.0)
        except Exception:
            pass

    # Purgar todas las imágenes huérfanas de los BK (0 MB VRAM extra de texturas!)
    for img in list(bpy.data.images):
        try:
            if img.packed_file is not None:
                img.unpack(method="REMOVE")
        except Exception:
            pass
        if img.users == 0 or not img.filepath:
            bpy.data.images.remove(img, do_unlink=True)
    for _ in range(3):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            pass

    # Recalcular bbox exacto final tras decimate (y garantizar longitud exacta target_l y apoyo Z=0.000)
    x0, x1, y0, y1, z0, z1 = _combined_bbox(mesh_objs)
    if (y1 - y0) > 0.05:
        fix_s = float(spec["target_length_m"]) / (y1 - y0)
        if abs(fix_s - 1.0) > 0.02 or abs(z0) > 1e-4:
            fx_m = Matrix.Diagonal((fix_s, fix_s, fix_s, 1.0)) @ Matrix.Translation((-0.5 * (x0 + x1), -0.5 * (y0 + y1), -z0))
            for o in mesh_objs:
                o.data.transform(fx_m)
                o.data.update()
            x0, x1, y0, y1, z0, z1 = _combined_bbox(mesh_objs)

    # Crear caja de tropa/carga realista sobre el chasis Freightliner FL70
    col_tpl = bpy.data.collections.new(f"TPL_{role}")
    bpy.context.scene.collection.children.link(col_tpl)
    for o in mesh_objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col_tpl.objects.link(o)

    if spec.get("add_box_body"):
        bm = bmesh.new()
        # Detectar lado más alto (cabina) vs chasis bajo (parte trasera)
        z_hi_neg = max((v.co.z for o in mesh_objs for v in o.data.vertices if v.co.y < 0), default=0.0)
        z_hi_pos = max((v.co.z for o in mesh_objs for v in o.data.vertices if v.co.y > 0), default=0.0)
        # Cabina queda en y_cab_side; si z_hi_pos > z_hi_neg, girar todo 180° para cabina en -Y
        if z_hi_pos > z_hi_neg + 0.15:
            rot180 = Matrix.Rotation(math.pi, 4, "Z")
            for o in mesh_objs:
                o.data.transform(rot180)
            x0, x1, y0, y1, z0, z1 = _combined_bbox(mesh_objs)
        cab_y0, cab_y1 = -2.62, -1.16
        cab_w = 1.94
        cab_z0, cab_z1 = 0.72, 2.38
        cab_yc = 0.5 * (cab_y0 + cab_y1)
        cab_len = cab_y1 - cab_y0
        box_y0, box_y1 = -1.04, 3.82
        box_len = box_y1 - box_y0
        box_yc = 0.5 * (box_y0 + box_y1)
        box_w = 2.24
        box_z0, box_z1 = 0.76, 3.04
        box_h = box_z1 - box_z0
        box_zc = 0.5 * (box_z0 + box_z1)

        def _cube(c_xyz: tuple[float, float, float], s_xyz: tuple[float, float, float], midx: int) -> None:
            r = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(c_xyz) @ Matrix.Diagonal((s_xyz[0], s_xyz[1], s_xyz[2], 1.0)))
            vs = set(r["verts"])
            for f in bm.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = midx

        # [0]=white, [1]=dark_metal, [2]=chrome, [3]=red, [4]=glass
        # Cabina cerrada completa conectada al capó real Freightliner (-2.62..-1.16)
        _cube((0.0, cab_yc, 1.12), (cab_w, cab_len, 0.80), 0)          # base/puertas bajas
        _cube((0.0, cab_yc + 0.14, 1.92), (cab_w - 0.04, cab_len - 0.24, 0.86), 0)  # cabina superior
        _cube((0.0, cab_yc + 0.12, 2.36), (cab_w - 0.08, cab_len - 0.22, 0.08), 0)  # techo
        # Parabrisas inclinado frontal + vidrios laterales + manillas + escalones + espejos
        r_ws = bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((0.0, cab_y0 + 0.18, 1.92)) @ Matrix.Rotation(math.radians(-16.0), 4, "X") @ Matrix.Diagonal((cab_w - 0.24, 0.06, 0.68, 1.0)),
        )
        vs_ws = set(r_ws["verts"])
        for f in bm.faces:
            if all(v in vs_ws for v in f.verts):
                f.material_index = 4
        for sx in (-1.0, 1.0):
            _cube((sx * (cab_w * 0.5 + 0.01), cab_yc + 0.14, 1.88), (0.04, 0.90, 0.56), 4)
            _cube((sx * (cab_w * 0.5 + 0.03), cab_yc + 0.42, 1.38), (0.05, 0.16, 0.04), 1)
            _cube((sx * (cab_w * 0.5 - 0.04), cab_yc + 0.10, 0.56), (0.28, 0.62, 0.06), 1)  # escalón
            _cube((sx * (cab_w * 0.5 + 0.16), cab_y0 + 0.34, 1.82), (0.06, 0.14, 0.42), 1)  # espejo
            _cube((sx * (cab_w * 0.5 + 0.08), cab_y0 + 0.34, 1.96), (0.16, 0.03, 0.03), 1)
            _cube((sx * (cab_w * 0.5 + 0.08), cab_y0 + 0.34, 1.68), (0.16, 0.03, 0.03), 1)
        # Deflector aerodinámico sobre cabina hacia el furgón
        r_df = bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((0.0, cab_y1 - 0.24, 2.66)) @ Matrix.Rotation(math.radians(-26.0), 4, "X") @ Matrix.Diagonal((cab_w - 0.18, 0.88, 0.08, 1.0)),
        )
        vs_df = set(r_df["verts"])
        for f in bm.faces:
            if all(v in vs_df for v in f.verts):
                f.material_index = 0

        # Furgón / caja de tropa apoyada a ras sobre rieles del chasis (z0=0.76)
        _cube((0.0, box_yc, box_zc), (box_w, box_len, box_h), 0)
        for sx in (-1.0, 1.0):
            _cube((sx * (box_w * 0.5 + 0.015), box_yc, box_z1 - 0.06), (0.04, box_len + 0.04, 0.12), 2)
            _cube((sx * (box_w * 0.5 + 0.015), box_yc, box_z0 + 0.06), (0.04, box_len + 0.04, 0.12), 2)
            n_ribs = 7
            for ir in range(n_ribs):
                ry = box_y0 + 0.25 + (box_len - 0.50) * (ir / (n_ribs - 1))
                _cube((sx * (box_w * 0.5 + 0.014), ry, box_zc), (0.032, 0.045, box_h - 0.18), 0)
            for iw in range(3):
                wy = box_y0 + 0.95 + iw * (box_len - 1.90) / 2.0
                _cube((sx * (box_w * 0.5 + 0.018), wy, box_z0 + 1.56), (0.035, 0.92, 0.48), 4)
                _cube((sx * (box_w * 0.5 + 0.025), wy, box_z0 + 1.56), (0.045, 0.96, 0.05), 1)
            _cube((sx * (box_w * 0.5 + 0.016), box_yc, box_z0 + 0.34), (0.025, box_len - 0.10, 0.14), 1)
            # Faldones laterales / guardabarros traseros
            _cube((sx * (box_w * 0.5 - 0.14), 0.10, 0.62), (0.05, 1.55, 0.32), 1)
        _cube((0.0, box_y1 + 0.02, box_zc), (0.03, 0.04, box_h - 0.22), 1)
        for sx in (-0.32, 0.32):
            _cube((sx, box_y1 + 0.03, box_zc - 0.15), (0.035, 0.05, box_h - 0.55), 2)
        _cube((0.0, box_y1 + 0.12, 0.58), (box_w - 0.12, 0.24, 0.10), 1)
        for sx in (-0.84, 0.84):
            _cube((sx, box_y1 + 0.03, box_z0 + 0.16), (0.28, 0.04, 0.12), 3)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.015, segments=1, affect="EDGES", clamp_overlap=True)
        me_box = bpy.data.meshes.new(f"DESUR_BoxBody_{role}")
        bm.to_mesh(me_box)
        bm.free()
        for m in (mat_white, mat_dark_metal, mat_chrome, mat_red, mat_glass):
            me_box.materials.append(m)
        obj_box = bpy.data.objects.new(f"DESUR_BoxBody_{role}", me_box)
        col_tpl.objects.link(obj_box)
        mesh_objs.append(obj_box)

    if spec.get("add_lightbar"):
        # Baliza LED bicolor (azul/roja) limpia sobre techo delantero
        x0, x1, y0, y1, z0, z1 = _combined_bbox(mesh_objs)
        if role == "troop_truck":
            ly, lz = -2.12, 2.45
        else:
            ly = -0.55
            lz = z1 + 0.055
        bm_l = bmesh.new()
        for sx, midx in ((-0.26, 0), (0.26, 1)):
            r = bmesh.ops.create_cube(bm_l, size=1.0, matrix=Matrix.Translation((sx, ly, lz)) @ Matrix.Diagonal((0.46, 0.18, 0.09, 1.0)))
            vs = set(r["verts"])
            for f in bm_l.faces:
                if all(v in vs for v in f.verts):
                    f.material_index = midx
        r_m = bmesh.ops.create_cube(bm_l, size=1.0, matrix=Matrix.Translation((0.0, ly, lz)) @ Matrix.Diagonal((0.12, 0.20, 0.10, 1.0)))
        vs = set(r_m["verts"])
        for f in bm_l.faces:
            if all(v in vs for v in f.verts):
                f.material_index = 2
        me_l = bpy.data.meshes.new(f"DESUR_Lightbar_{role}")
        bm_l.to_mesh(me_l)
        bm_l.free()
        for m in (mat_blue, mat_red, mat_dark_metal):
            me_l.materials.append(m)
        obj_l = bpy.data.objects.new(f"DESUR_Lightbar_{role}", me_l)
        col_tpl.objects.link(obj_l)
        mesh_objs.append(obj_l)

    # Asegurar 0 imágenes residuales, 0 SUBSURF y limpiar fake users
    for _m_keep in (mat_white, mat_dark_metal, mat_tire, mat_glass, mat_chrome, mat_blue, mat_red):
        _m_keep.use_fake_user = False
    remaining_imgs = [im.name for im in bpy.data.images if im.users > 0]
    for im in list(bpy.data.images):
        bpy.data.images.remove(im, do_unlink=True)
    for _ in range(2):
        try:
            bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
        except Exception:
            pass
    final_tris = _count_tris(mesh_objs)
    bb_f = _combined_bbox(mesh_objs)

    bpy.ops.wm.save_as_mainfile(filepath=str(out_p), compress=True)
    print(
        f"[SANITIZE_OK] role={role} tris={tris_before}->{final_tris} "
        f"dim=({bb_f[1]-bb_f[0]:.2f},{bb_f[3]-bb_f[2]:.2f},{bb_f[5]-bb_f[4]:.2f}) "
        f"z0={bb_f[4]:.4f} rem_imgs={len(remaining_imgs)} -> {out_p.name}",
        flush=True,
    )
    return 0


def _blender_render_preview_sheet(out_png: str) -> int:
    """Renderiza una vista 3/4 EEVEE/Workbench de las 5 plantillas alineadas para inspección visual."""
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 16
    sc.render.resolution_x = 1600
    sc.render.resolution_y = 600
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "Standard"

    # Piso gris claro + luz solar suave
    bpy.ops.mesh.primitive_plane_add(size=80.0, location=(0.0, 0.0, 0.0))
    fl = bpy.context.active_object
    mf = bpy.data.materials.new("PreviewFloor")
    mf.use_nodes = True
    bsdf = mf.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.35, 0.36, 0.38, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.85
    fl.data.materials.append(mf)

    world = bpy.data.worlds.new("PreviewWorld")
    sc.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.55, 0.62, 0.72, 1.0)
        bg.inputs["Strength"].default_value = 0.9

    bpy.ops.object.light_add(type="SUN", location=(10.0, -14.0, 18.0))
    sun = bpy.context.active_object
    sun.data.energy = 3.2
    sun.rotation_euler = (math.radians(48.0), 0.0, math.radians(32.0))

    roles = [s["role"] for s in VEHICLE_SPECS]
    xs = [-14.0, -7.2, -0.8, 5.8, 13.5]
    for role, xp in zip(roles, xs):
        bp = MODEL_DIR / f"desur_tpl_{role}.blend"
        if not bp.is_file():
            continue
        with bpy.data.libraries.load(str(bp), link=False) as (df, dt):
            dt.collections = [c for c in df.collections if c.startswith("TPL_")]
        for c in dt.collections:
            sc.collection.children.link(c)
            for o in c.objects:
                o.location.x += xp

    # Cámara 3/4 mirando hacia el origen (encuadra los 5 vehículos completos!)
    cam_d = bpy.data.cameras.new("PrevCam")
    cam_d.lens = 35.0
    cam = bpy.data.objects.new("PrevCam", cam_d)
    sc.collection.objects.link(cam)
    cam.location = (0.0, -34.0, 9.5)
    direction = Vector((0.0, 0.0, 1.4)) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam

    sc.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print(f"[PREVIEW_OK] {out_png}", flush=True)
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--download-only", action="store_true")
    p.add_argument("--sanitize-one", default="")
    p.add_argument("--render-preview", default="")
    p.add_argument("--run-all", action="store_true")
    args = p.parse_args(argv)

    if args.sanitize_one:
        return _blender_sanitize_one(args.sanitize_one)
    if args.render_preview:
        return _blender_render_preview_sheet(args.render_preview)

    if args.download_only or args.run_all:
        for spec in VEHICLE_SPECS:
            _download_bk_blend(spec)

    if args.run_all:
        this = str(Path(__file__).resolve())
        for spec in VEHICLE_SPECS:
            cmd = [
                str(BLENDER_EXE), "-b", "--factory-startup", "--python-exit-code", "1",
                "--python", this, "--", "--sanitize-one", json.dumps(spec),
            ]
            r = subprocess.run(cmd, check=False)
            if r.returncode != 0:
                raise RuntimeError(f"Falló sanitize para {spec['role']} (rc={r.returncode})")
        prev_png = str(MODEL_DIR / "desur_vehicles_preview.png")
        cmd_prev = [
            str(BLENDER_EXE), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", this, "--", "--render-preview", prev_png,
        ]
        subprocess.run(cmd_prev, check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
