"""
scripts/realismo/aplicar_lookdev_postes_y_correcciones.py

Aplica en `09_MAESTRO_REALISMO.blend` (Blender 3.6.23 LTS, no destructivo):
  1. Corrige la posición de las 13 palmeras `Bismarckia nobilis` usando
     `matrix_world.translation` (antes usaba `location` local heredado de
     `INT_FINAL_Edificio_IUAC_Root`) y las asienta en el césped de su isla real.
  2. Modela e instala los postes metálicos blancos/plata en forma de "Y" curva
     doble látigo (`_Tpl_Poste_Y_Curva_SVBC`, ~8.8 m) reemplazando los 46 postes
     solares negros dobles (`M3_Av_Luminaria_*_A/B`) y látigo simple (~6.8 m)
     reemplazando las 16 farolas victorianas (`Estac_Farola_Vial_*`).
  3. Hora Dorada (~4:45 PM): HDRI `qwantani_late_afternoon_puresky_2k.exr` +
     `Sol_SVBC_Barcelona` a 19° de elevación.
  4. Bruma atmosférica costera (`Mist` pass, costo 0) + Compositor
     cinematográfico (`Glare / Fog Glow`, `Color Balance`, micro aberración).
  5. Asfalto PBR realista (`asphalt_03` 2K) con doble escala anti-tiling +
     suavizado de bordes de tierra seca (`M3_Grama_Silvestre` y `GN_IUAC_Grama3D_*`).
  6. Mejora de follaje (`M Broadleaf Dense Tree Leaf*` con translucidez y
     variación `Object Info -> Random`) y arbustos (`shrub_02` / `shrub_04`).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_ASSETS_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

TARGET_PALM_HEIGHT = 4.80
MACRO_NOISE_SCALE = 0.042
MACRO_NOISE_DETAIL = 5.0
MACRO_NOISE_ROUGH = 0.60

BISMARCKIA_SLOTS: list[tuple[str, str | None, float | None, float]] = [
    ("Entorno_Palma_Bismarckia_Der1_Copa", "Entorno_Palma_Bismarckia_Der1_Tronco_PBR", None, 0.12),
    ("Entorno_Palma_Bismarckia_Der2_Copa", "Entorno_Palma_Bismarckia_Der2_Tronco_PBR", None, 0.12),
    ("Entorno_Palma_Bismarckia_Der3_Copa", "Entorno_Palma_Bismarckia_Der3_Tronco_PBR", None, 0.12),
    ("Entorno_Palma_Bismarckia_Der4_Copa", "Entorno_Palma_Bismarckia_Der4_Tronco_PBR", None, 0.12),
    ("Entorno_Palma_Bismarckia_Der5_Copa", "Entorno_Palma_Bismarckia_Der5_Tronco_PBR", None, 0.12),
    ("Entorno_Palma_Bismarckia_Der6_Copa", "Entorno_Palma_Bismarckia_Der6_Tronco_PBR", None, 0.12),
    ("Entorno_Palma_Bismarckia_Der7_Copa", "Entorno_Palma_Bismarckia_Der7_Tronco_PBR", None, 0.12),
    ("Entorno_Palma_Bismarckia_Der8_Copa", "Entorno_Palma_Bismarckia_Der8_Tronco_PBR", None, 0.12),
    ("Entorno_Palma_Bismarckia_Izq_Copa", "Entorno_Palma_Bismarckia_Izq_Tronco_PBR", None, 0.12),
    ("Entorno_Palma_IslaCentral_Copa", "Entorno_Palma_IslaCentral_Tronco_PBR", 0.62, 0.12),
    ("Entorno_Palma_IslaCentral_Brote_Copa", None, 0.36, 0.13),
    ("Jardin_Guardia_Palma_Bismarckia_Copa", "Jardin_Guardia_Palma_Bismarckia_Tronco_PBR", None, 0.12),
    ("Jardin_Guardia_Palma_Bismarckia_Sur_Copa", "Jardin_Guardia_Palma_Bismarckia_Sur_Tronco_PBR", None, 0.12),
]

ASPHALT_MATS = [
    "Ext_Asfalto_Aeropuerto_PBR",
    "Ext_Asfalto_Bahias_PBR",
    "M3_Asfalto_Vial_PBR",
    "M3_Asfalto_Interseccion_PBR",
    "Mat_Pista_Asfalto_SVBC",
    "Mat_Rodaje_Asfalto_SVBC",
]


def _get_bsdf(mat: Any) -> Any:
    if not mat.use_nodes or mat.node_tree is None:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _load_image(bpy: Any, path: Path, colorspace: str) -> Any:
    ex = bpy.data.images.get(path.name)
    if ex is not None:
        try:
            ex.colorspace_settings.name = colorspace
        except Exception:
            pass
        return ex
    img = bpy.data.images.load(str(path), check_existing=True)
    img.name = path.name
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    return img


# ---------------------------------------------------------------------------
# 1. Corregir posición mundial de las 13 palmeras Bismarckia nobilis
# ---------------------------------------------------------------------------
def fix_bismarckia_world_positions(bpy: Any) -> int:
    tpl_col = bpy.data.collections.get("_Tpl_Bismarckia_Nobilis_Real")
    if tpl_col is None:
        print("[bismarckia] WARN: falta _Tpl_Bismarckia_Nobilis_Real, se omite reposicionamiento.", flush=True)
        return 0

    out_col = bpy.data.collections.get("Realismo_Palmas_Bismarckia")
    if out_col is not None:
        for o in list(out_col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        out_col = bpy.data.collections.new("Realismo_Palmas_Bismarckia")
        bpy.context.scene.collection.children.link(out_col)

    # Ocultar para que el raycast solo toque suelo/islas reales
    out_col.hide_viewport = True
    out_col.hide_render = True
    deps = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene

    from mathutils import Vector  # type: ignore

    rng = random.Random(2026)
    placed = 0
    for idx, (copa_nm, tronco_nm, fixed_sc, fallback_z) in enumerate(BISMARCKIA_SLOTS, start=1):
        copa = bpy.data.objects.get(copa_nm)
        if copa is None:
            print(f"[bismarckia] WARN: no existe {copa_nm}", flush=True)
            continue

        # Coordenadas MUNDIALES (no .location local!)
        wpos = copa.matrix_world.translation
        wx, wy = float(wpos.x), float(wpos.y)
        ground_z = fallback_z
        tronco_h = max(0.3, float(wpos.z) - fallback_z)

        if tronco_nm:
            tronco = bpy.data.objects.get(tronco_nm)
            if tronco is not None and tronco.type == "MESH" and len(tronco.data.vertices) > 0:
                pts = [tronco.matrix_world @ v.co for v in tronco.data.vertices]
                xs = [p.x for p in pts]
                ys = [p.y for p in pts]
                zs = [p.z for p in pts]
                wx = 0.5 * (min(xs) + max(xs))
                wy = 0.5 * (min(ys) + max(ys))
                ground_z = min(zs)
                tronco_h = max(0.3, max(zs) - ground_z)
                tronco.hide_render = True
                tronco.hide_viewport = True

        # Raycast de confirmación sobre el terreno/isla real
        hit_name = "fallback"
        ok, loc, _nrm, _fi, hit_obj, _mat = scene.ray_cast(
            deps, Vector((wx, wy, 1.8)), Vector((0.0, 0.0, -1.0)), distance=5.0
        )
        if ok and hit_obj is not None and "bismarckia" not in hit_obj.name.lower() and "palma" not in hit_obj.name.lower():
            ground_z = float(loc.z)
            hit_name = hit_obj.name

        # Asentar 2 cm dentro del suelo/césped de la isla para cero flotación
        final_z = ground_z - 0.02

        copa.hide_render = True
        copa.hide_viewport = True

        if fixed_sc is not None:
            sc = fixed_sc
        else:
            raw_sc = (tronco_h + 2.35) / TARGET_PALM_HEIGHT
            sc = max(0.90, min(1.15, raw_sc)) * rng.uniform(0.96, 1.04)

        inst = bpy.data.objects.new(f"Realismo_Bismarckia_{idx:02d}", None)
        inst.instance_type = "COLLECTION"
        inst.instance_collection = tpl_col
        inst.location = (wx, wy, final_z)
        inst.rotation_euler = (0.0, 0.0, rng.uniform(0.0, 2.0 * math.pi))
        inst.scale = (sc, sc, sc)
        inst.hide_render = False
        inst.hide_viewport = False
        out_col.objects.link(inst)
        placed += 1
        print(
            f"[bismarckia] #{idx:02d} {copa_nm} -> WORLD=({wx:.2f}, {wy:.2f}, z={final_z:.3f}) "
            f"on={hit_name} sc={sc:.2f}",
            flush=True,
        )

    out_col.hide_viewport = False
    out_col.hide_render = False
    return placed


# ---------------------------------------------------------------------------
# 2. Postes metálicos blancos en forma de "Y" curva (Aeropuerto SVBC)
# ---------------------------------------------------------------------------
def _make_pole_material(bpy: Any, name: str, color: tuple[float, float, float], metallic: float, roughness: float, emission_strength: float = 0.0) -> Any:
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (320, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 0)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.5
    if emission_strength > 0.0:
        em = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
        if em is not None:
            em.default_value = (*color, 1.0)
        es = bsdf.inputs.get("Emission Strength")
        if es is not None:
            es.default_value = emission_strength
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _bezier_eval(p0: Any, p1: Any, p2: Any, p3: Any, t: float) -> Any:
    u = 1.0 - t
    return (u**3) * p0 + 3.0 * (u**2) * t * p1 + 3.0 * u * (t**2) * p2 + (t**3) * p3


def _add_tube_along_points(bm: Any, pts: list[Any], radii: list[float], segs: int, mat_idx: int) -> None:
    from mathutils import Vector  # type: ignore

    rings = []
    for i, p in enumerate(pts):
        if i == 0:
            tangent = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tangent = (pts[-1] - pts[-2]).normalized()
        else:
            tangent = (pts[i + 1] - pts[i - 1]).normalized()
        ref = Vector((0.0, 1.0, 0.0))
        if abs(tangent.dot(ref)) > 0.92:
            ref = Vector((1.0, 0.0, 0.0))
        side = tangent.cross(ref).normalized()
        up = side.cross(tangent).normalized()
        r = radii[i]
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            v = bm.verts.new(p + (side * math.cos(ang) + up * math.sin(ang)) * r)
            ring.append(v)
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            try:
                f = bm.faces.new([r0[s], r0[sn], r1[sn], r1[s]])
                f.smooth = True
                f.material_index = mat_idx
            except ValueError:
                pass
    # Tapa final
    try:
        f_end = bm.faces.new(rings[-1])
        f_end.material_index = mat_idx
    except ValueError:
        pass


def _add_cobra_luminaire(bm: Any, tip: Any, sign_x: float, mat_body_idx: int, mat_led_idx: int) -> None:
    from mathutils import Matrix  # type: ignore

    cx = tip.x + sign_x * 0.28
    cz = tip.z + 0.015
    # Carcasa aerodinámica delgada
    res = bm_create_box = __import__("bmesh").ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((cx, tip.y, cz)) @ Matrix.Diagonal((0.62, 0.22, 0.08, 1.0)),
    )
    for v in bm_create_box["verts"]:
        for f in v.link_faces:
            f.material_index = mat_body_idx
            f.smooth = True
    # Lente LED inferior
    res2 = __import__("bmesh").ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((cx, tip.y, cz - 0.043)) @ Matrix.Diagonal((0.48, 0.16, 0.016, 1.0)),
    )
    for v in res2["verts"]:
        for f in v.link_faces:
            f.material_index = mat_led_idx


def _build_curved_y_pole_template(bpy: Any, bmesh: Any, col_name: str, double_arm: bool) -> Any:
    from mathutils import Matrix, Vector  # type: ignore

    mat_white = _make_pole_material(bpy, "Mat_Poste_SVBC_BlancoMetal", (0.86, 0.87, 0.88), 0.35, 0.34)
    mat_base = _make_pole_material(bpy, "Mat_Poste_SVBC_BaseAcero", (0.55, 0.57, 0.59), 0.75, 0.40)
    mat_led = _make_pole_material(bpy, "Mat_Poste_SVBC_LED_Glow", (1.0, 0.90, 0.72), 0.0, 0.15, emission_strength=4.0)

    old_col = bpy.data.collections.get(col_name)
    if old_col is not None:
        for o in list(old_col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old_col)
    col = bpy.data.collections.new(col_name)
    col.use_fake_user = True

    bm = bmesh.new()

    # 1. Placa base cuadrada con acero galvanizado
    res_base = bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, 0.07)) @ Matrix.Diagonal((0.42, 0.42, 0.14, 1.0)),
    )
    for v in res_base["verts"]:
        for f in v.link_faces:
            f.material_index = 1

    # 2. Cuello inferior y fuste cónico
    shaft_h = 5.60 if double_arm else 4.40
    neck_pts = [Vector((0.0, 0.0, 0.14)), Vector((0.0, 0.0, 0.95))]
    neck_r = [0.135 if double_arm else 0.115, 0.105 if double_arm else 0.090]
    _add_tube_along_points(bm, neck_pts, neck_r, segs=16, mat_idx=0)

    shaft_pts = [
        Vector((0.0, 0.0, 0.95)),
        Vector((0.0, 0.0, shaft_h * 0.55)),
        Vector((0.0, 0.0, shaft_h)),
    ]
    shaft_r = [0.105 if double_arm else 0.090, 0.084 if double_arm else 0.072, 0.068 if double_arm else 0.056]
    _add_tube_along_points(bm, shaft_pts, shaft_r, segs=16, mat_idx=0)

    # 3. Brazos curvos en forma de "Y" suave
    signs = (-1.0, 1.0) if double_arm else (1.0,)
    steps = 16
    for sx in signs:
        if double_arm:
            p0 = Vector((0.0, 0.0, 5.45))
            p1 = Vector((0.0, 0.0, 7.20))
            p2 = Vector((sx * 0.85, 0.0, 8.45))
            p3 = Vector((sx * 2.35, 0.0, 8.75))
            r0, r1 = 0.062, 0.036
        else:
            p0 = Vector((0.0, 0.0, 4.28))
            p1 = Vector((0.0, 0.0, 5.65))
            p2 = Vector((sx * 0.65, 0.0, 6.55))
            p3 = Vector((sx * 1.85, 0.0, 6.80))
            r0, r1 = 0.052, 0.032

        pts = [_bezier_eval(p0, p1, p2, p3, i / steps) for i in range(steps + 1)]
        radii = [r0 + (r1 - r0) * (i / steps) for i in range(steps + 1)]
        _add_tube_along_points(bm, pts, radii, segs=12, mat_idx=0)
        _add_cobra_luminaire(bm, p3, sx, mat_body_idx=0, mat_led_idx=2)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    mesh = bpy.data.meshes.new(f"{col_name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat_white)
    mesh.materials.append(mat_base)
    mesh.materials.append(mat_led)
    mesh.update()

    obj = bpy.data.objects.new(f"{col_name}_Obj", mesh)
    col.objects.link(obj)
    return col


def replace_airport_lamps(bpy: Any, bmesh: Any) -> tuple[int, int]:
    tpl_y = _build_curved_y_pole_template(bpy, bmesh, "_Tpl_Poste_Y_Curva_SVBC", double_arm=True)
    tpl_s = _build_curved_y_pole_template(bpy, bmesh, "_Tpl_Poste_Latigo_Simple_SVBC", double_arm=False)

    old_col = bpy.data.collections.get("Realismo_Postes_Aeropuerto")
    if old_col is not None:
        for o in list(old_col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old_col)
    out_col = bpy.data.collections.new("Realismo_Postes_Aeropuerto")
    bpy.context.scene.collection.children.link(out_col)

    # Agrupar las 46 instancias solares de mediana en 23 parejas espalda-con-espalda
    solar_insts = [
        o for o in bpy.data.objects
        if o.type == "EMPTY" and o.instance_collection and o.instance_collection.name == "_Tpl_M3_bk_solar_street_light"
    ]
    groups: dict[str, list[Any]] = defaultdict(list)
    for o in solar_insts:
        key = re.sub(r"_[AB]$", "", o.name)
        groups[key].append(o)

    n_y = 0
    for key, objs in sorted(groups.items()):
        for o in objs:
            o.hide_render = True
            o.hide_viewport = True
        wlocs = [o.matrix_world.translation for o in objs]
        mx = sum(p.x for p in wlocs) / len(wlocs)
        my = sum(p.y for p in wlocs) / len(wlocs)
        mz = min(p.z for p in wlocs) - 0.03
        rot_z = objs[0].matrix_world.to_euler().z
        inst = bpy.data.objects.new(f"Realismo_PosteY_{key}", None)
        inst.instance_type = "COLLECTION"
        inst.instance_collection = tpl_y
        inst.location = (mx, my, mz)
        inst.rotation_euler = (0.0, 0.0, rot_z)
        inst.scale = (1.0, 1.0, 1.0)
        out_col.objects.link(inst)
        n_y += 1

    # Reemplazar las 16 farolas victorianas negras por látigo simple blanco/plata
    vic_insts = [
        o for o in bpy.data.objects
        if o.type == "EMPTY" and o.instance_collection and o.instance_collection.name == "_Tpl_ph_street_lamp"
    ]
    n_s = 0
    for o in sorted(vic_insts, key=lambda x: x.name):
        o.hide_render = True
        o.hide_viewport = True
        p = o.matrix_world.translation
        rot_z = o.matrix_world.to_euler().z
        inst = bpy.data.objects.new(f"Realismo_PosteLatigo_{o.name}", None)
        inst.instance_type = "COLLECTION"
        inst.instance_collection = tpl_s
        inst.location = (p.x, p.y, p.z - 0.02)
        inst.rotation_euler = (0.0, 0.0, rot_z)
        inst.scale = (1.0, 1.0, 1.0)
        out_col.objects.link(inst)
        n_s += 1

    print(f"[postes] Reemplazados: {len(solar_insts)} solares -> {n_y} postes 'Y' curva | {n_s} farolas -> látigo simple", flush=True)
    return n_y, n_s


# ---------------------------------------------------------------------------
# 3. Hora Dorada + Bruma Mist + Compositor Cinematográfico
# ---------------------------------------------------------------------------
def setup_golden_hour_and_compositor(bpy: Any, assets_dir: Path) -> None:
    scene = bpy.context.scene
    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("World")
        scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    hdri_p = assets_dir / "hdris" / "qwantani_late_afternoon_puresky_2k.exr"
    if not hdri_p.is_file():
        cands = list((assets_dir / "hdris").glob("*.exr"))
        if cands:
            hdri_p = cands[0]

    n_tc = nt.nodes.new("ShaderNodeTexCoord")
    n_tc.location = (-860, 0)
    n_map = nt.nodes.new("ShaderNodeMapping")
    n_map.location = (-660, 0)
    n_map.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(-38.0))
    nt.links.new(n_tc.outputs["Generated"], n_map.inputs["Vector"])

    n_env = nt.nodes.new("ShaderNodeTexEnvironment")
    n_env.location = (-420, 0)
    if hdri_p.is_file():
        n_env.image = _load_image(bpy, hdri_p, "Linear" if bpy.app.version[0] < 4 else "Linear Rec.709")
        print(f"[world] HDRI hora dorada cargado: {hdri_p.name}", flush=True)
    else:
        print(f"[world] WARN: HDRI no encontrado en {hdri_p}", flush=True)
    nt.links.new(n_map.outputs["Vector"], n_env.inputs["Vector"])

    n_lp = nt.nodes.new("ShaderNodeLightPath")
    n_lp.location = (-160, 260)
    n_bg_lit = nt.nodes.new("ShaderNodeBackground")
    n_bg_lit.location = (-120, 40)
    n_bg_lit.inputs["Strength"].default_value = 0.95
    nt.links.new(n_env.outputs["Color"], n_bg_lit.inputs["Color"])

    n_bg_cam = nt.nodes.new("ShaderNodeBackground")
    n_bg_cam.location = (-120, -140)
    n_bg_cam.inputs["Strength"].default_value = 1.18
    nt.links.new(n_env.outputs["Color"], n_bg_cam.inputs["Color"])

    n_mix = nt.nodes.new("ShaderNodeMixShader")
    n_mix.location = (140, 0)
    nt.links.new(n_lp.outputs["Is Camera Ray"], n_mix.inputs["Fac"])
    nt.links.new(n_bg_lit.outputs["Background"], n_mix.inputs[1])
    nt.links.new(n_bg_cam.outputs["Background"], n_mix.inputs[2])

    n_out = nt.nodes.new("ShaderNodeOutputWorld")
    n_out.location = (360, 0)
    nt.links.new(n_mix.outputs["Shader"], n_out.inputs["Surface"])

    # Sol de hora dorada (~19° elevación -> rot_x = 71°)
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun is not None and sun.type == "LIGHT" and sun.data.type == "SUN":
        sun.rotation_euler = (math.radians(71.0), 0.0, math.radians(-58.0))
        sun.data.color = (1.0, 0.83, 0.62)
        sun.data.energy = 5.4
        sun.data.angle = math.radians(1.3)
        sun.hide_render = False
        sun.hide_viewport = False
        print("[sun] Sol_SVBC_Barcelona ajustado a hora dorada (19° elev, energy=5.4, cálido)", flush=True)

    # Mist Pass (bruma atmosférica costera / smog sutil, costo 0 de render)
    scene.view_layers[0].use_pass_mist = True
    world.mist_settings.use_mist = True
    world.mist_settings.start = 28.0
    world.mist_settings.depth = 520.0
    world.mist_settings.falloff = "QUADRATIC"

    # Compositor cinematográfico
    scene.use_nodes = True
    cnt = scene.node_tree
    cnt.nodes.clear()

    c_rl = cnt.nodes.new("CompositorNodeRLayers")
    c_rl.location = (-720, 0)

    c_mr = cnt.nodes.new("CompositorNodeMapRange")
    c_mr.location = (-460, -240)
    c_mr.use_clamp = True
    c_mr.inputs["From Min"].default_value = 0.0
    c_mr.inputs["From Max"].default_value = 1.0
    c_mr.inputs["To Min"].default_value = 0.0
    c_mr.inputs["To Max"].default_value = 0.46
    cnt.links.new(c_rl.outputs["Mist"], c_mr.inputs["Value"])

    c_mist = cnt.nodes.new("CompositorNodeMixRGB")
    c_mist.location = (-220, 0)
    c_mist.blend_type = "MIX"
    c_mist.inputs[2].default_value = (0.80, 0.73, 0.65, 1.0)
    cnt.links.new(c_mr.outputs["Value"], c_mist.inputs["Fac"])
    cnt.links.new(c_rl.outputs["Image"], c_mist.inputs[1])

    c_glare = cnt.nodes.new("CompositorNodeGlare")
    c_glare.location = (20, 0)
    c_glare.glare_type = "FOG_GLOW"
    c_glare.quality = "HIGH"
    c_glare.threshold = 1.35
    c_glare.mix = -0.82
    c_glare.size = 7
    cnt.links.new(c_mist.outputs["Image"], c_glare.inputs["Image"])

    c_cb = cnt.nodes.new("CompositorNodeColorBalance")
    c_cb.location = (260, 0)
    c_cb.correction_method = "LIFT_GAMMA_GAIN"
    c_cb.lift = (0.988, 0.994, 1.010)
    c_cb.gamma = (1.0, 1.0, 1.0)
    c_cb.gain = (1.030, 1.005, 0.968)
    cnt.links.new(c_glare.outputs["Image"], c_cb.inputs["Image"])

    c_ld = cnt.nodes.new("CompositorNodeLensdist")
    c_ld.location = (500, 0)
    c_ld.use_fit = True
    c_ld.inputs["Distort"].default_value = 0.0
    c_ld.inputs["Dispersion"].default_value = 0.002
    cnt.links.new(c_cb.outputs["Image"], c_ld.inputs["Image"])

    c_out = cnt.nodes.new("CompositorNodeComposite")
    c_out.location = (740, 0)
    cnt.links.new(c_ld.outputs["Image"], c_out.inputs["Image"])

    # Color management según versión de Blender
    if bpy.app.version[0] >= 4:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    else:
        scene.view_settings.view_transform = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    print(f"[comp] Mist + Glare + ColorBalance + LensDist OK | CM={scene.view_settings.view_transform} / {scene.view_settings.look}", flush=True)


# ---------------------------------------------------------------------------
# 4. Asfalto PBR realista + suavizado de tierra seca
# ---------------------------------------------------------------------------
def upgrade_asphalt_materials(bpy: Any, assets_dir: Path) -> int:
    ad = assets_dir / "asphalt_03"
    diff_p = ad / "asphalt_03_diff_2k.jpg"
    nor_p = ad / "asphalt_03_nor_gl_2k.jpg"
    rough_p = ad / "asphalt_03_rough_2k.jpg"
    if not (diff_p.is_file() and nor_p.is_file() and rough_p.is_file()):
        print(f"[asphalt] WARN: faltan mapas en {ad}", flush=True)
        return 0

    img_d = _load_image(bpy, diff_p, "sRGB")
    img_n = _load_image(bpy, nor_p, "Non-Color")
    img_r = _load_image(bpy, rough_p, "Non-Color")

    count = 0
    for mn in ASPHALT_MATS:
        mat = bpy.data.materials.get(mn)
        if mat is None or not mat.use_nodes or mat.node_tree is None:
            continue
        nt = mat.node_tree
        bsdf = _get_bsdf(mat)
        if bsdf is None:
            continue
        for n in list(nt.nodes):
            if n.name.startswith("IUAC_Asphalt_"):
                nt.nodes.remove(n)
        for sn in ("Base Color", "Roughness", "Normal"):
            inp = bsdf.inputs.get(sn)
            if inp is not None:
                for lk in list(inp.links):
                    nt.links.remove(lk)

        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = "IUAC_Asphalt_Geom"
        geom.location = (bx - 1500, by)

        map_a = nt.nodes.new("ShaderNodeMapping")
        map_a.name = "IUAC_Asphalt_MapA"
        map_a.location = (bx - 1280, by + 200)
        map_a.inputs["Scale"].default_value = (0.42, 0.42, 0.42)
        nt.links.new(geom.outputs["Position"], map_a.inputs["Vector"])

        map_b = nt.nodes.new("ShaderNodeMapping")
        map_b.name = "IUAC_Asphalt_MapB"
        map_b.location = (bx - 1280, by - 100)
        map_b.inputs["Scale"].default_value = (0.16, 0.16, 0.16)
        map_b.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(41.0))
        nt.links.new(geom.outputs["Position"], map_b.inputs["Vector"])

        n_tile = nt.nodes.new("ShaderNodeTexNoise")
        n_tile.name = "IUAC_Asphalt_TileN"
        n_tile.location = (bx - 1060, by - 360)
        n_tile.inputs["Scale"].default_value = 0.08
        n_tile.inputs["Detail"].default_value = 3.0
        nt.links.new(geom.outputs["Position"], n_tile.inputs["Vector"])

        def _pair(lbl: str, img: Any, yoff: float) -> Any:
            ta = nt.nodes.new("ShaderNodeTexImage")
            ta.name = f"IUAC_Asphalt_{lbl}_A"
            ta.location = (bx - 1060, by + yoff + 110)
            ta.image = img
            nt.links.new(map_a.outputs["Vector"], ta.inputs["Vector"])

            tb = nt.nodes.new("ShaderNodeTexImage")
            tb.name = f"IUAC_Asphalt_{lbl}_B"
            tb.location = (bx - 1060, by + yoff - 110)
            tb.image = img
            nt.links.new(map_b.outputs["Vector"], tb.inputs["Vector"])

            mx = nt.nodes.new("ShaderNodeMixRGB")
            mx.name = f"IUAC_Asphalt_{lbl}_Mix"
            mx.location = (bx - 780, by + yoff)
            nt.links.new(n_tile.outputs["Fac"], mx.inputs["Fac"])
            nt.links.new(ta.outputs["Color"], mx.inputs["Color1"])
            nt.links.new(tb.outputs["Color"], mx.inputs["Color2"])
            return mx.outputs["Color"]

        col_d = _pair("Diff", img_d, 280)
        col_r = _pair("Rough", img_r, -20)
        col_n = _pair("Nor", img_n, -320)

        # Desgaste macro de rodadura
        n_wear = nt.nodes.new("ShaderNodeTexNoise")
        n_wear.name = "IUAC_Asphalt_WearN"
        n_wear.location = (bx - 780, by + 500)
        n_wear.inputs["Scale"].default_value = 0.055
        n_wear.inputs["Detail"].default_value = 5.0
        n_wear.inputs["Roughness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], n_wear.inputs["Vector"])

        mr_val = nt.nodes.new("ShaderNodeMapRange")
        mr_val.name = "IUAC_Asphalt_ValR"
        mr_val.location = (bx - 560, by + 500)
        mr_val.inputs["From Min"].default_value = 0.25
        mr_val.inputs["From Max"].default_value = 0.75
        mr_val.inputs["To Min"].default_value = 0.55
        mr_val.inputs["To Max"].default_value = 0.82
        nt.links.new(n_wear.outputs["Fac"], mr_val.inputs["Value"])

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "IUAC_Asphalt_HSV"
        hsv.location = (bx - 320, by + 260)
        hsv.inputs["Saturation"].default_value = 0.80
        nt.links.new(mr_val.outputs["Result"], hsv.inputs["Value"])
        nt.links.new(col_d, hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = "IUAC_Asphalt_RoughR"
        mr_r.location = (bx - 320, by - 20)
        mr_r.inputs["To Min"].default_value = 0.40
        mr_r.inputs["To Max"].default_value = 0.86
        nt.links.new(col_r, mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.name = "IUAC_Asphalt_NMap"
        nmap.location = (bx - 320, by - 260)
        nmap.inputs["Strength"].default_value = 0.72
        nt.links.new(col_n, nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

        sp = _spec_input(bsdf)
        if sp is not None and not sp.is_linked:
            sp.default_value = 0.35
        count += 1

    print(f"[asphalt] Materiales PBR actualizados: {count}/{len(ASPHALT_MATS)}", flush=True)
    return count


def soften_dry_ground_transitions(bpy: Any) -> None:
    mat = bpy.data.materials.get("M3_Grama_Silvestre")
    if mat and mat.use_nodes and mat.node_tree:
        nt = mat.node_tree
        ramp = nt.nodes.get("IUAC_Grama_Macro_Ramp")
        if ramp is not None:
            ramp.color_ramp.elements[0].position = 0.26
            ramp.color_ramp.elements[1].position = 0.72
        dry_hsv = nt.nodes.get("IUAC_Grama_Dry_HSV")
        if dry_hsv is not None:
            dry_hsv.inputs["Value"].default_value = 0.74
            dry_hsv.inputs["Saturation"].default_value = 0.90
        geom = nt.nodes.get("IUAC_Grama_Geom")
        n_mac = nt.nodes.get("IUAC_Grama_Macro_Noise")
        if geom and n_mac and ramp and nt.nodes.get("IUAC_Grama_MicroBreak") is None:
            nb = nt.nodes.new("ShaderNodeTexNoise")
            nb.name = "IUAC_Grama_MicroBreak"
            nb.location = (n_mac.location.x, n_mac.location.y - 200)
            nb.inputs["Scale"].default_value = 0.22
            nb.inputs["Detail"].default_value = 4.0
            nt.links.new(geom.outputs["Position"], nb.inputs["Vector"])
            mx = nt.nodes.new("ShaderNodeMix")
            mx.name = "IUAC_Grama_MacroBreakMix"
            mx.data_type = "FLOAT"
            mx.inputs["Factor"].default_value = 0.28
            mx.location = (ramp.location.x - 160, ramp.location.y)
            nt.links.new(n_mac.outputs["Fac"], mx.inputs["A"])
            nt.links.new(nb.outputs["Fac"], mx.inputs["B"])
            nt.links.new(mx.outputs["Result"], ramp.inputs["Fac"])
        print("[ground] Transición de tierra seca suavizada en M3_Grama_Silvestre", flush=True)

    for ng_name in ("GN_IUAC_Grama3D_Hero", "GN_IUAC_Grama3D_Pradera"):
        ng = bpy.data.node_groups.get(ng_name)
        if not ng:
            continue
        for n in ng.nodes:
            if n.type == "COMPARE" and n.operation == "LESS_EQUAL":
                n.inputs["B"].default_value = 0.68
            elif n.type == "MAP_RANGE":
                n.inputs["From Min"].default_value = 0.40
                n.inputs["From Max"].default_value = 0.68
                n.inputs["To Min"].default_value = 1.05
                n.inputs["To Max"].default_value = 0.38
        print(f"[gn] Umbral suavizado en {ng_name} (0.68)", flush=True)


# ---------------------------------------------------------------------------
# 5. Mejora de hojas (translucidez + variación) y arbustos Poly Haven
# ---------------------------------------------------------------------------
def enhance_tree_leaves_and_shrubs(bpy: Any, assets_dir: Path) -> None:
    leaf_count = 0
    for mat in bpy.data.materials:
        if "broadleaf dense tree leaf" not in mat.name.lower():
            continue
        if not mat.use_nodes or mat.node_tree is None:
            continue
        nt = mat.node_tree
        bsdf = _get_bsdf(mat)
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if bsdf is None or out is None:
            continue
        if nt.nodes.get("IUAC_Leaf_Trans"):
            continue
        base_inp = bsdf.inputs.get("Base Color")
        if base_inp and base_inp.is_linked:
            src_sock = base_inp.links[0].from_socket
            oi = nt.nodes.new("ShaderNodeObjectInfo")
            oi.name = "IUAC_Leaf_ObjInfo"
            oi.location = (bsdf.location.x - 620, bsdf.location.y + 240)
            mr_h = nt.nodes.new("ShaderNodeMapRange")
            mr_h.name = "IUAC_Leaf_HueR"
            mr_h.location = (bsdf.location.x - 420, bsdf.location.y + 260)
            mr_h.inputs["To Min"].default_value = 0.47
            mr_h.inputs["To Max"].default_value = 0.53
            nt.links.new(oi.outputs["Random"], mr_h.inputs["Value"])
            hsv = nt.nodes.new("ShaderNodeHueSaturation")
            hsv.name = "IUAC_Leaf_HSV"
            hsv.location = (bsdf.location.x - 220, bsdf.location.y + 180)
            hsv.inputs["Saturation"].default_value = 1.05
            hsv.inputs["Value"].default_value = 1.02
            nt.links.new(mr_h.outputs["Result"], hsv.inputs["Hue"])
            nt.links.new(src_sock, hsv.inputs["Color"])
            nt.links.new(hsv.outputs["Color"], base_inp)

        bsdf.inputs["Roughness"].default_value = 0.52
        tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
        tr.name = "IUAC_Leaf_Trans"
        tr.location = (bsdf.location.x, bsdf.location.y - 220)
        tr.inputs["Color"].default_value = (0.34, 0.46, 0.14, 1.0)
        mix_s = nt.nodes.new("ShaderNodeMixShader")
        mix_s.name = "IUAC_Leaf_MixS"
        mix_s.location = (bsdf.location.x + 280, bsdf.location.y)
        mix_s.inputs["Fac"].default_value = 0.26
        nt.links.new(bsdf.outputs["BSDF"], mix_s.inputs[1])
        nt.links.new(tr.outputs["BSDF"], mix_s.inputs[2])
        nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])
        leaf_count += 1
    print(f"[foliage] Materiales de hojas mejorados con translucidez/random: {leaf_count}", flush=True)

    # Reemplazar geometría de _Tpl_shrub_bush y _Tpl_shrub_bush.001 con Poly Haven shrub_02 / shrub_04
    for tpl_name, ph_name in (("_Tpl_shrub_bush", "shrub_02"), ("_Tpl_shrub_bush.001", "shrub_04")):
        tpl_col = bpy.data.collections.get(tpl_name)
        ph_blend = assets_dir / ph_name / f"{ph_name}_2k.blend"
        if tpl_col is None or not ph_blend.is_file():
            continue
        # Medir altura original para conservar escala
        orig_h = 0.9
        orig_meshes = [o for o in tpl_col.objects if o.type == "MESH" and len(o.data.vertices) > 0]
        if orig_meshes:
            zs = [(o.matrix_world @ v.co).z for o in orig_meshes for v in o.data.vertices]
            orig_h = max(0.35, max(zs) - min(zs))
        with bpy.data.libraries.load(str(ph_blend), link=False) as (data_from, data_to):
            data_to.objects = [n for n in data_from.objects if "geometry_nodes" not in n.lower()]
        imported = [o for o in data_to.objects if o is not None and o.type == "MESH" and o.data and len(o.data.vertices) > 0]
        if not imported:
            continue
        # Usar el mesh más detallado (el arbusto principal)
        best = max(imported, key=lambda o: len(o.data.polygons))
        for o in imported:
            if o != best:
                bpy.data.objects.remove(o, do_unlink=True)
        # Normalizar base Z=0 y altura original
        import bmesh as _bm  # type: ignore
        from mathutils import Matrix  # type: ignore
        bm = _bm.new()
        bm.from_mesh(best.data)
        zs = [v.co.z for v in bm.verts]
        zmin, zmax = min(zs), max(zs)
        h = max(1e-4, zmax - zmin)
        sc = orig_h / h
        bm.transform(Matrix.Diagonal((sc, sc, sc, 1.0)) @ Matrix.Translation((0.0, 0.0, -zmin)))
        bm.to_mesh(best.data)
        bm.free()
        best.data.update()
        # Ocultar arbustos viejos dentro de la plantilla y enlazar el nuevo
        for o in list(tpl_col.objects):
            o.hide_render = True
            o.hide_viewport = True
        tpl_col.objects.link(best)
        best.hide_render = False
        best.hide_viewport = False
        print(f"[shrubs] {tpl_name} -> Poly Haven {ph_name} ({len(best.data.polygons)} polys, h={orig_h:.2f}m)", flush=True)


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    assets_dir = Path(args.assets_dir).resolve()

    print(f"[worker] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = round(in_blend.stat().st_size / (1024 * 1024), 2)

    fix_bismarckia_world_positions(bpy)
    replace_airport_lamps(bpy, bmesh)
    setup_golden_hour_and_compositor(bpy, assets_dir)
    upgrade_asphalt_materials(bpy, assets_dir)
    soften_dry_ground_transitions(bpy)
    enhance_tree_leaves_and_shrubs(bpy, assets_dir)

    try:
        bpy.ops.file.pack_all()
    except Exception as exc:
        print(f"[pack] WARN: {exc}", flush=True)

    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and img.users > 0
    ]
    webp_imgs = [
        img.name for img in bpy.data.images
        if img.name.lower().endswith(".webp") or (img.filepath and img.filepath.lower().endswith(".webp"))
    ]
    print(f"[audit] unpacked={len(unpacked)} ({unpacked[:5]}) | webp={len(webp_imgs)}", flush=True)

    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = round(out_blend.stat().st_size / (1024 * 1024), 2)
    print(f"[worker] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | {time.time() - t0:.1f}s", flush=True)
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    assets_dir = Path(args.assets_dir).resolve() if args.assets_dir else DEFAULT_ASSETS_DIR

    with tempfile.TemporaryDirectory(prefix="iuac_lookdev_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER),
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            "--blender-worker",
            "--input",
            str(in_blend),
            "--output",
            str(tmp_out),
            "--assets-dir",
            str(assets_dir),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            print(f"[ERROR] rc={proc.returncode}", file=sys.stderr)
            return 1
        part = in_blend.with_name(f"{in_blend.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(in_blend))
        print(f"[controller] Guardado -> {in_blend} ({in_blend.stat().st_size / 1048576:.1f} MB)")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    p.add_argument("--assets-dir", default=str(DEFAULT_ASSETS_DIR))
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
