"""
scripts/realismo/construir_cerca_perimetral_hangares.py

Construye de forma 100% idempotente la cerca perimetral de seguridad aeroportuaria
(zona estéril / airside) que divide todo el complejo de Hangares de su entorno
(estacionamiento Bismarckia, zona terrosa, canal pantanoso, edificios técnicos y
Av. Aeropuerto) y conecta EN LÍNEA RECTA EXACTA con la cerca existente de la
Zona Deportiva (`M3_Cerca_Aeropuerto_Norte`, desde `Poste_00` hasta `Poste_68`).

Basado en:
  - Satélite Google z=19 (`hangares_deportiva_fence_z19.png`).
  - Foto real en sitio (`045_Panoramica_Estacionamiento_Principal__VID09_00m07s83.jpg`):
    portón vehicular blanco con pórtico metálico elevado, base amarilla y letrero
    amarillo "ZONA DE SEGURIDAD RESTRINGIDA" + cerca perimetral metálica galvanizada
    con malla ciclón y corona de alambre de púas.
  - Coordenadas reales de `HANAGARES_1` y `M3_Cerca_Aeropuerto_Norte_Poste_00..68`.

Incluye:
  1. Portón vehicular airside blanco de doble hoja con pórtico superior reticulado,
     barrera/base amarilla y letrero amarillo de seguridad cruzando la vía de acceso
     al norte del estacionamiento de Bismarckias (`(-41.5, 89.2)` -> `(-32.0, 85.4)`).
  2. Cerca perimetral continua (brocal/cimiento de concreto anti-flotación adaptado
     al relieve por raycast, postes galvanizados cada ~3.2 m, 3 largueros horizontales
     a las alturas exactas `Z=+0.365, +1.35, +2.445` de `M3_Cerca_Aeropuerto_Norte`,
     malla ciclón romboidal metálica legible desde el aire, brazos en ángulo de 45°
     hacia el exterior y 3 hilos tensados de alambre de púas hasta `Z=+2.88 m`):
       - Tramo Terminal NE -> Portón Airside -> esquina NE del Estac. Bismarckia.
       - Tramo Oeste (frontera tierra/pantano) subiendo hasta la esquina SO de Hangar 1.
       - Tramo Sur completo de Hangar 1 (`~2 m` fuera de la losa de Hangar 1, al norte
         del canal pantanoso y de los edificios técnicos landside).
       - Tramo Este de Hangar 1 subiendo colineal (`dx/dy = +0.22114`) hasta empalmar
         al milímetro con `M3_Cerca_Aeropuerto_Norte_Poste_00 (195.785, 171.460)`.
  3. Completado de `M3_Cerca_Aeropuerto_Norte` (`Poste_00..68`, `406 m` hasta la Zona
     Deportiva): añade la malla ciclón, cimiento continuo y corona de brazos + 3 hilos
     de alambre de púas que le faltaban para formar una sola barrera perimetral continua.
  4. Desplaza suavemente (sin borrar) cualquier arbusto/árbol suelto cuyo tronco quede
     a menos de 1.5 m de la traza de la cerca para cero intersecciones.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS (atomic save, pack_all).
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

# Puntos exactos de la traza perimetral (verificados contra satélite z=19, foto 045 y Blender):
#   P0 -> P1: borde NE del terminal hasta el portón airside
#   P1 -> P2: PORTÓN VEHICULAR AIRSIDE BLANCO (cruzando INTB_Via_Oeste_H1, foto 045!)
#   P2 -> P3: borde norte del estacionamiento Bismarckia
#   P3 -> P4: borde oeste del pantano subiendo a la esquina SO de Hangar 1
#   P4 -> P5: borde sur de Hangar 1 (bahías 1..4, ~2.1 m fuera de la losa de concreto)
#   P5 -> P6: cierre sur-este (norte de M4_Edif_H1_Modulo_Tecnico_2 y Av. Aeropuerto)
#   P6 -> P7: tramo este de Hangar 1, colineal exacto (dx/dy=+0.22114) hacia Poste_00!
#   P7 -> P8: extensión de malla ciclón + púas + zócalo sobre M3_Cerca_Aeropuerto_Norte hasta Zona Deportiva
P0_EXT = (-92.00, 102.50)
P0 = (-60.00, 96.00)
GATE_W = (-47.70, 93.90)   # Poste 1: extremo oeste del bolsillo abierto corredizo
GATE_M = (-41.00, 91.90)   # Poste 2: borde oeste de la vía de concreto (vano abierto = 7.00 m)
GATE_E = (-33.80, 89.70)   # Poste 3: borde este de la vía de concreto (hoja corrediza = 7.53 m)
P3 = (-12.50, 83.20)
P4 = (-1.20, 119.50)
P5 = (137.00, 89.20)
P6 = (177.20, 87.40)
P7 = (195.785, 171.460)   # M3_Cerca_Aeropuerto_Norte_Poste_00 (exacto!)
P8 = (283.450, 567.880)   # M3_Cerca_Aeropuerto_Norte_Poste_68 (Zona Deportiva!)

# Cerca perimetral landside del borde oeste del estac. Bismarckia (fotos 049/051/055 y 166)
# Orden inverso (casilla -> sur) para que la normal derecha apunte al OESTE/NORTE (exterior).
WEST_FENCE_SEGS = [
    ((-50.08, 90.41), (-56.60, 92.20)),
    ((-56.60, 92.20), (-56.60, 50.00)),
]

# Alturas idénticas a M3_Cerca_Aeropuerto_Norte para empalme 100% continuo
RAIL_Z = (0.365, 1.350, 2.445)
POST_TOP_Z = 2.520
MESH_BOT_Z = 0.080
MESH_TOP_Z = 2.445
ARM_LEN = 0.46        # brazo a 45° hacia el exterior (landside)
BARB_FRACS = (0.33, 0.67, 1.00)


def _ensure_collection(bpy: Any, name: str, clear_existing: bool = True) -> Any:
    col = bpy.data.collections.get(name)
    if col is not None and clear_existing:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    elif col.name not in [c.name for c in bpy.context.scene.collection.children]:
        bpy.context.scene.collection.children.link(col)
    col.hide_viewport = False
    col.hide_render = False
    return col


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _make_galv_steel_mat(bpy: Any) -> Any:
    """Acero galvanizado / pintado gris claro realista (empalma con M3_Metal_Cerca_Galv)."""
    name = "Mat_Cerca_Airside_Acero_Galv"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    bsdf.inputs["Metallic"].default_value = 0.78
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.62
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-520, 0)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-280, 120)
    ns.inputs["Scale"].default_value = 3.2
    ns.inputs["Detail"].default_value = 6.0
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-40, 180)
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.44, 0.46, 0.48, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (0.68, 0.70, 0.72, 1.0)
    nt.links.new(ns.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = (-40, -60)
    mr.inputs["To Min"].default_value = 0.30
    mr.inputs["To Max"].default_value = 0.56
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (60, -240)
    bmp.inputs["Strength"].default_value = 0.08
    bmp.inputs["Distance"].default_value = 0.01
    nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _make_chainlink_mat(bpy: Any) -> Any:
    """Malla ciclón galvanizada romboidal 100% transparente en huecos (alpha=0).
    Sin velo LayerWeight para que nunca parezca un muro blanco opaco desde vista aérea."""
    name = "Mat_Cerca_Airside_Malla_Ciclon"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (680, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (360, 0)
    bsdf.inputs["Base Color"].default_value = (0.15, 0.16, 0.17, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.45
    bsdf.inputs["Roughness"].default_value = 0.52
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    uv = nt.nodes.new("ShaderNodeTexCoord")
    uv.location = (-680, 0)

    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-440, 0)
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(45.0))
    mp.inputs["Scale"].default_value = (9.5, 9.5, 1.0)
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])

    brk = nt.nodes.new("ShaderNodeTexBrick")
    brk.location = (-160, 40)
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Brick Width"].default_value = 0.85
    brk.inputs["Row Height"].default_value = 0.85
    brk.inputs["Mortar Size"].default_value = 0.048
    brk.inputs["Mortar Smooth"].default_value = 0.01
    brk.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)
    brk.inputs["Color2"].default_value = (0.0, 0.0, 0.0, 1.0)
    brk.inputs["Mortar"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(mp.outputs["Vector"], brk.inputs["Vector"])
    nt.links.new(brk.outputs["Fac"], bsdf.inputs["Alpha"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (100, -220)
    bmp.inputs["Strength"].default_value = 0.35
    bmp.inputs["Distance"].default_value = 0.012
    nt.links.new(brk.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    if hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    return mat


def _make_gate_sign_mat(bpy: Any) -> Any:
    """Textura PNG real empaquetada para el letrero amarillo del portón airside (fotos 045-048 / 166)."""
    name = "Mat_Porton_Airside_Letrero_Texto"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    bsdf.inputs["Roughness"].default_value = 0.40
    bsdf.inputs["Metallic"].default_value = 0.04
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_img = None
    ext_png = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "letreros" / "Letrero_Porton_Airside_SVBC.png"
    if ext_png.is_file():
        old_im = bpy.data.images.get("Letrero_Porton_Airside_SVBC.png")
        if old_im is not None:
            bpy.data.images.remove(old_im, do_unlink=True)
        tex_img = bpy.data.images.load(str(ext_png), check_existing=False)
        tex_img.name = "Letrero_Porton_Airside_SVBC.png"
        tex_img.colorspace_settings.name = "sRGB"
        tex_img.pack()
    else:
        try:
            from PIL import Image, ImageDraw, ImageFont

            W, H = 1024, 456
            im = Image.new("RGB", (W, H), (229, 182, 24))
            dr = ImageDraw.Draw(im)
            dr.rectangle([16, 16, W - 16, H - 16], outline=(24, 24, 22), width=10)
            dr.rectangle([34, 34, W - 34, H - 34], outline=(24, 24, 22), width=4)

            font_paths = [
                r"C:\Windows\Fonts\arialbd.ttf",
                r"C:\Windows\Fonts\calibrib.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ]
            fnt_big = fnt_med = None
            for fp in font_paths:
                if os.path.isfile(fp):
                    fnt_big = ImageFont.truetype(fp, 74)
                    fnt_med = ImageFont.truetype(fp, 62)
                    break
            if fnt_big is None:
                fnt_big = ImageFont.load_default()
                fnt_med = fnt_big

            lines = [
                ("ZONA DE SEGURIDAD", fnt_big, 76),
                ("RESTRINGIDA", fnt_big, 166),
                ("ACCESO SOLO PERSONAL", fnt_med, 268),
                ("AUTORIZADO", fnt_med, 344),
            ]
            for txt, fnt, yy in lines:
                bb = dr.textbbox((0, 0), txt, font=fnt)
                tw = bb[2] - bb[0]
                dr.text(((W - tw) * 0.5, yy), txt, fill=(20, 20, 18), font=fnt)

            fd, tmp_png = tempfile.mkstemp(prefix="porton_letrero_svbc_", suffix=".png")
            os.close(fd)
            try:
                im.save(tmp_png, format="PNG")
                old_im = bpy.data.images.get("Letrero_Porton_Airside_SVBC.png")
                if old_im is not None:
                    bpy.data.images.remove(old_im, do_unlink=True)
                tex_img = bpy.data.images.load(tmp_png, check_existing=False)
                tex_img.name = "Letrero_Porton_Airside_SVBC.png"
                tex_img.colorspace_settings.name = "sRGB"
                tex_img.pack()
            finally:
                if os.path.exists(tmp_png):
                    os.remove(tmp_png)
        except Exception as exc:
            print(f"[cerca_hangares] AVISO PIL letrero ({exc}); usando color amarillo plano.", flush=True)

    if tex_img is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.location = (-80, 0)
        tn.image = tex_img
        tn.extension = "CLIP"
        nt.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.88, 0.64, 0.04, 1.0)
    return mat


def _make_simple_pbr_mat(bpy: Any, name: str, rgba: tuple[float, float, float, float], rough: float, met: float) -> Any:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = met
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _sample_ground_z(bpy: Any, depsgraph: Any, x: float, y: float) -> float:
    """Raycast hacia el suelo real ignorando vegetación y objetos altos."""
    from mathutils import Vector

    ignore_prefixes = (
        "M4_Veg_", "Realismo_Grama", "Vegetacion_", "M3_Cerca_", "Realismo_Cerca_",
        "M4_Prop_", "Torre_Iluminacion_", "HANAGARES_", "M4_Aircraft_",
    )
    # Probar descendiendo desde Z=1.5m (por debajo de copas) y filtrar si pega con un objeto no-terreno
    z_try = 1.2
    for _ in range(4):
        hit, loc, _, _, obj, _ = bpy.context.scene.ray_cast(
            depsgraph, Vector((x, y, z_try)), Vector((0.0, 0.0, -1.0)), distance=6.0
        )
        if not hit:
            return -0.08
        if obj is not None and any(obj.name.startswith(p) for p in ignore_prefixes):
            z_try = loc.z - 0.05
            continue
        return max(-0.22, min(0.16, loc.z))
    return -0.08


def _add_tube(bm: Any, p_a: tuple[float, float, float], p_b: tuple[float, float, float], radius: float, segs: int = 8) -> None:
    import bmesh
    from mathutils import Matrix, Vector

    va = Vector(p_a)
    vb = Vector(p_b)
    dv = vb - va
    L = dv.length
    if L < 1e-4:
        return
    mid = (va + vb) * 0.5
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized()).to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=L)
    bmesh.ops.transform(bm, matrix=Matrix.Translation(mid) @ rot, verts=ret["verts"])


def _add_box_seg(bm: Any, ax: float, ay: float, bx: float, by: float, hw: float, z0: float, z1: float) -> None:
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    if L < 1e-4:
        return
    nx, ny = -dy / L * hw, dx / L * hw
    pts = [
        (ax - nx, ay - ny, z0), (ax + nx, ay + ny, z0), (bx + nx, by + ny, z0), (bx - nx, by - ny, z0),
        (ax - nx, ay - ny, z1), (ax + nx, ay + ny, z1), (bx + nx, by + ny, z1), (bx - nx, by - ny, z1),
    ]
    vs = [bm.verts.new(p) for p in pts]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([vs[k] for k in f])


def _add_chainlink_panel(bm: Any, uv_layer: Any, ax: float, ay: float, bx: float, by: float, z0: float, z1: float, u_start: float) -> float:
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    if L < 1e-4:
        return u_start
    h = z1 - z0
    # UNA sola cara quad por tramo para evitar duplicar densidad de opacidad en vista aérea
    v0 = bm.verts.new((ax, ay, z0))
    v1 = bm.verts.new((bx, by, z0))
    v2 = bm.verts.new((bx, by, z1))
    v3 = bm.verts.new((ax, ay, z1))
    f = bm.faces.new((v0, v1, v2, v3))
    uvs = [(u_start, 0.0), (u_start + L, 0.0), (u_start + L, h), (u_start, h)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    return u_start + L


def _add_sign_panel(
    bm: Any,
    uv_layer: Any,
    p_a: tuple[float, float],
    p_b: tuple[float, float],
    nx: float,
    ny: float,
    z0: float,
    z1: float,
) -> None:
    """Agrega ambas caras del letrero con UVs [0..1] correctos para lectura desde sur y norte."""
    # Cara sur (+n)
    ox, oy = nx * 0.032, ny * 0.032
    v0 = bm.verts.new((p_a[0] + ox, p_a[1] + oy, z0))
    v1 = bm.verts.new((p_b[0] + ox, p_b[1] + oy, z0))
    v2 = bm.verts.new((p_b[0] + ox, p_b[1] + oy, z1))
    v3 = bm.verts.new((p_a[0] + ox, p_a[1] + oy, z1))
    f_s = bm.faces.new((v0, v1, v2, v3))
    for loop, uv in zip(f_s.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[uv_layer].uv = uv
    # Cara norte (-n)
    ox2, oy2 = -nx * 0.032, -ny * 0.032
    w0 = bm.verts.new((p_b[0] + ox2, p_b[1] + oy2, z0))
    w1 = bm.verts.new((p_a[0] + ox2, p_a[1] + oy2, z0))
    w2 = bm.verts.new((p_a[0] + ox2, p_a[1] + oy2, z1))
    w3 = bm.verts.new((p_b[0] + ox2, p_b[1] + oy2, z1))
    f_n = bm.faces.new((w0, w1, w2, w3))
    for loop, uv in zip(f_n.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        loop[uv_layer].uv = uv


def _nudge_veg_off_fence(bpy: Any, segs: list[tuple[tuple[float, float], tuple[float, float]]]) -> int:
    """Desplaza suavemente (sin eliminar) vegetación M4_Veg_* que se superpone directamente sobre la cerca."""
    from mathutils import Vector

    nudged = 0
    for o in bpy.data.objects:
        if o.hide_render or not o.name.startswith("M4_Veg_"):
            continue
        p = o.matrix_world.translation
        px, py = p.x, p.y
        if px < -96.0 or px > 290.0 or py < 48.0 or py > 575.0:
            continue
        best_d = 999.0
        best_out = (0.0, 0.0)
        for (ax, ay), (bx, by) in segs:
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            if l2 < 1e-6:
                continue
            t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
            qx, qy = ax + t * dx, ay + t * dy
            d = math.hypot(px - qx, py - qy)
            if d < best_d:
                best_d = d
                L = math.sqrt(l2)
                # Vector exterior (derecha del sentido P0->P8 = lado sur/este = landside!)
                best_out = (dy / L, -dx / L)
        if best_d < 1.65:
            shift = 2.15 - best_d
            o.location.x += best_out[0] * shift
            o.location.y += best_out[1] * shift
            nudged += 1
    return nudged


def construir_cerca_perimetral_hangares(bpy: Any) -> dict[str, Any]:
    import bmesh

    col = _ensure_collection(bpy, "Realismo_Cerca_Perimetral_Hangares", clear_existing=True)
    depsgraph = bpy.context.evaluated_depsgraph_get()

    mat_galv = _make_galv_steel_mat(bpy)
    mat_malla = _make_chainlink_mat(bpy)
    mat_conc = _make_simple_pbr_mat(
        bpy, "Mat_Cerca_Airside_Zocalo_Concreto", (0.34, 0.33, 0.31, 1.0), 0.88, 0.0
    )
    mat_gate_white = _make_simple_pbr_mat(bpy, "Mat_Porton_Airside_Blanco", (0.86, 0.87, 0.88, 1.0), 0.34, 0.22)
    mat_gate_yellow = bpy.data.materials.get("Amarillo_Brocal_Vial") or _make_simple_pbr_mat(
        bpy, "Mat_Porton_Airside_Amarillo_Seguridad", (0.88, 0.64, 0.04, 1.0), 0.44, 0.04
    )
    mat_sign = _make_gate_sign_mat(bpy)
    mat_barb = _make_simple_pbr_mat(bpy, "Mat_Cerca_Airside_Alambre_Puas", (0.30, 0.32, 0.34, 1.0), 0.35, 0.88)

    bm_steel = bmesh.new()
    bm_malla = bmesh.new()
    uv_malla = bm_malla.loops.layers.uv.new("UVMap")
    bm_curb = bmesh.new()
    bm_barb = bmesh.new()
    bm_gate_w = bmesh.new()
    bm_gate_y = bmesh.new()
    bm_sign = bmesh.new()
    uv_sign = bm_sign.loops.layers.uv.new("UVMap")

    # Segmentos de cerca nueva airside (P0_EXT -> P8 en sentido horario de airside: derecha = landside!)
    new_fence_segs = [
        (P0_EXT, P0),
        (P0, GATE_W),
        (GATE_E, P3),
        (P3, P4),
        (P4, P5),
        (P5, P6),
        (P6, P7),
    ]
    # Segmento existente M3_Cerca_Aeropuerto_Norte (ya tiene postes y largueros -> solo completamos malla + zócalo + púas!)
    existing_seg = (P7, P8)

    u_acc = 0.0
    total_posts = 0
    total_len = 0.0

    def add_barbed_crown(ax: float, ay: float, bx: float, by: float, out_x: float, out_y: float, spacing: float, top_z: float = POST_TOP_Z, add_arms: bool = True):
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        n_sp = max(1, int(round(L / spacing)))
        arm_dx = out_x * (ARM_LEN * 0.7071)
        arm_dy = out_y * (ARM_LEN * 0.7071)
        arm_dz = ARM_LEN * 0.7071
        if add_arms:
            for k in range(n_sp + 1):
                t = k / n_sp
                px, py = ax + dx * t, ay + dy * t
                _add_tube(bm_steel, (px, py, top_z - 0.03), (px + arm_dx, py + arm_dy, top_z + arm_dz), 0.022, segs=6)
        # 3 hilos continuos de alambre de púas
        for bf in BARB_FRACS:
            ox, oy, oz = arm_dx * bf, arm_dy * bf, top_z + arm_dz * bf
            _add_tube(bm_barb, (ax + ox, ay + oy, oz), (bx + ox, by + oy, oz), 0.008, segs=4)

    def build_fence_seg(ax: float, ay: float, bx: float, by: float, skip_end_post: bool, rail_z: tuple[float, ...], post_top_z: float, mesh_top_z: float, yellow_curb: bool):
        nonlocal u_acc, total_posts, total_len
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        total_len += L
        ux, uy = dx / L, dy / L
        out_x, out_y = uy, -ux

        n_sp = max(2, int(round(L / 3.2)))
        prev_xy = None
        for k in range(n_sp + 1):
            t = k / n_sp
            px, py = ax + dx * t, ay + dy * t
            gz = _sample_ground_z(bpy, depsgraph, px, py)
            is_end = (skip_end_post and k == n_sp)
            if not is_end:
                is_corner = (k == 0 or k == n_sp)
                rad = 0.048 if is_corner else 0.036
                _add_tube(bm_steel, (px, py, gz - 0.25), (px, py, post_top_z), rad, segs=10)
                if not yellow_curb:
                    _add_box_seg(bm_curb, px - ux * 0.12, py - uy * 0.12, px + ux * 0.12, py + uy * 0.12, 0.12, gz - 0.22, max(0.05, gz + 0.10))
                total_posts += 1
            if prev_xy is not None:
                p_ax, p_ay, p_gz = prev_xy
                if yellow_curb:
                    _add_box_seg(bm_gate_y, p_ax, p_ay, px, py, 0.14, -0.04, 0.14)
                else:
                    z_top_c = max(0.05, max(p_gz, gz) + 0.09)
                    z_bot_c = min(p_gz, gz) - 0.26
                    _add_box_seg(bm_curb, p_ax, p_ay, px, py, 0.095, z_bot_c, z_top_c)
            prev_xy = (px, py, gz)

        for rz in rail_z:
            _add_tube(bm_steel, (ax, ay, rz), (bx, by, rz), 0.024, segs=8)

        u_acc = _add_chainlink_panel(bm_malla, uv_malla, ax, ay, bx, by, MESH_BOT_Z, mesh_top_z, u_acc)
        add_barbed_crown(ax, ay, bx, by, out_x, out_y, spacing=3.2, top_z=post_top_z, add_arms=True)

    for seg_idx, ((ax, ay), (bx, by)) in enumerate(new_fence_segs):
        is_last_p7 = (seg_idx == len(new_fence_segs) - 1)
        is_park_border = ((ax, ay) == GATE_E and (bx, by) == P3)
        build_fence_seg(ax, ay, bx, by, is_last_p7, RAIL_Z, POST_TOP_Z, MESH_TOP_Z, yellow_curb=is_park_border)

    # Cerca perimetral oeste del estac. Bismarckia (fotos 049/051/055 y 166), h=2.35 m sobre brocal amarillo
    for (ax, ay), (bx, by) in WEST_FENCE_SEGS:
        build_fence_seg(ax, ay, bx, by, False, (0.365, 1.300, 2.275), 2.350, 2.275, yellow_curb=True)

    # Completar la cerca existente de la Zona Deportiva (M3_Cerca_Aeropuerto_Norte: P7 -> P8, 406 m)
    ex_ax, ex_ay = existing_seg[0]
    ex_bx, ex_by = existing_seg[1]
    ex_dx, ex_dy = ex_bx - ex_ax, ex_by - ex_ay
    ex_L = math.hypot(ex_dx, ex_dy)
    ex_ux, ex_uy = ex_dx / ex_L, ex_dy / ex_L
    ex_out_x, ex_out_y = ex_uy, -ex_ux  # hacia el Este (Zona Deportiva / Comedor / IUAC!)

    u_acc = _add_chainlink_panel(bm_malla, uv_malla, ex_ax, ex_ay, ex_bx, ex_by, MESH_BOT_Z, MESH_TOP_Z, u_acc)
    _add_box_seg(bm_curb, ex_ax, ex_ay, ex_bx, ex_by, 0.095, -0.22, 0.09)
    add_barbed_crown(ex_ax, ex_ay, ex_bx, ex_by, ex_out_x, ex_out_y, spacing=ex_L / 68.0, top_z=POST_TOP_Z, add_arms=True)

    # ==========================================================================
    # PORTÓN VEHICULAR AIRSIDE BLANCO DE 2 VANOS CORREDIZO (fotos 045-048 + 166!)
    #   Vano izquierdo (GATE_W -> GATE_M, 7.00 m): ABIERTO (bolsillo de deslizamiento)
    #   Vano derecho   (GATE_M -> GATE_E, 7.53 m): HOJA CORREDIZA + 2 A-FRAMES + LETRERO
    # ==========================================================================
    gx0, gy0 = GATE_W
    gm_x, gm_y = GATE_M
    gx1, gy1 = GATE_E
    full_dx, full_dy = gx1 - gx0, gy1 - gy0
    full_L = math.hypot(full_dx, full_dy)

    rdx, rdy = gx1 - gm_x, gy1 - gm_y
    gL = math.hypot(rdx, rdy)
    gux, guy = rdx / gL, rdy / gL
    gnx, gny = guy, -gux  # normal hacia landside (sur)

    # 1. Tres columnas principales blancas del pórtico elevado (h=3.92 m)
    for px, py in (GATE_W, GATE_M, GATE_E):
        _add_tube(bm_gate_w, (px, py, -0.15), (px, py, 3.92), 0.068, segs=12)
    # Viga-riel superior continua (Z=3.72 m) + tubo de refuerzo paralelo (Z=3.84 m) con separadores limpios
    _add_tube(bm_gate_w, (gx0, gy0, 3.72), (gx1, gy1, 3.72), 0.055, segs=10)
    _add_tube(bm_gate_w, (gx0, gy0, 3.84), (gx1, gy1, 3.84), 0.028, segs=8)
    for k in range(1, 12):
        t = k / 12.0
        sx, sy = gx0 + full_dx * t, gy0 + full_dy * t
        _add_tube(bm_gate_w, (sx, sy, 3.72), (sx, sy, 3.84), 0.018, segs=6)

    # Vano izquierdo: ABIERTO (solo barandal/guía fino bajo en el 40% izquierdo junto al porche, fiel a 166)
    _add_tube(bm_gate_w, (gx0, gy0, 0.95), (gx0 + (gm_x - gx0) * 0.40, gy0 + (gm_y - gy0) * 0.40, 0.95), 0.026, segs=8)

    # 2. Hoja corrediza única blanca en vano derecho (GATE_M -> GATE_E, Z=0.16..2.32 m)
    for z_bar in (0.16, 1.24, 2.32):
        _add_tube(bm_gate_w, (gm_x + rdx * 0.015, gm_y + rdy * 0.015, z_bar), (gm_x + rdx * 0.985, gm_y + rdy * 0.985, z_bar), 0.036, segs=8)
    for frac in (0.015, 0.985):
        _add_tube(bm_gate_w, (gm_x + rdx * frac, gm_y + rdy * frac, 0.16), (gm_x + rdx * frac, gm_y + rdy * frac, 2.32), 0.038, segs=8)
    # Barrotes verticales blancos cada ~0.18 m
    n_pickets = int(round(gL / 0.18))
    for k in range(1, n_pickets):
        t = k / n_pickets
        px, py = gm_x + rdx * t, gm_y + rdy * t
        _add_tube(bm_gate_w, (px, py, 0.16), (px, py, 2.32), 0.014, segs=6)

    # Dos tirantes triangulares blancos ("A-frames") colgando la hoja de la viga-riel superior (fotos 045-048 / 166!)
    for t_apex, t_l, t_r in ((0.25, 0.18, 0.32), (0.75, 0.68, 0.82)):
        ax, ay = gm_x + rdx * t_apex, gm_y + rdy * t_apex
        lx, ly = gm_x + rdx * t_l, gm_y + rdy * t_l
        rx, ry = gm_x + rdx * t_r, gm_y + rdy * t_r
        _add_tube(bm_gate_w, (lx, ly, 2.32), (ax, ay, 3.70), 0.030, segs=8)
        _add_tube(bm_gate_w, (rx, ry, 2.32), (ax, ay, 3.70), 0.030, segs=8)
        _add_tube(bm_gate_w, (ax, ay, 3.60), (ax, ay, 3.76), 0.044, segs=8)  # carrito colgante

    # 3. Brocal/umbral amarillo SOLO bajo el vano derecho (GATE_M -> GATE_E)
    _add_box_seg(bm_gate_y, gm_x, gm_y, gx1, gy1, 0.22, -0.05, 0.11)

    # 4. Letrero amarillo con texto legible (2.60 m x 1.15 m, Z=0.72..1.87 m) centrado en la hoja derecha
    sign_hw = 1.30
    mc_x, mc_y = gm_x + rdx * 0.5, gm_y + rdy * 0.5
    s_ax, s_ay = mc_x - gux * sign_hw, mc_y - guy * sign_hw
    s_bx, s_by = mc_x + gux * sign_hw, mc_y + guy * sign_hw
    _add_box_seg(bm_gate_y, s_ax, s_ay, s_bx, s_by, 0.025, 0.72, 1.87)
    _add_sign_panel(bm_sign, uv_sign, (s_ax, s_ay), (s_bx, s_by), gnx, gny, 0.72, 1.87)

    # Crear objetos finales limpios
    def finalize(bm: Any, name: str, mat: Any) -> Any:
        bm.normal_update()
        me = bpy.data.meshes.new(name + "_Mesh")
        bm.to_mesh(me)
        bm.free()
        o = bpy.data.objects.new(name, me)
        o.data.materials.append(mat)
        col.objects.link(o)
        return o

    o_st = finalize(bm_steel, "Cerca_Perimetral_Hangares_Postes_Rieles", mat_galv)
    o_ml = finalize(bm_malla, "Cerca_Perimetral_Hangares_Malla_Ciclon", mat_malla)
    o_cb = finalize(bm_curb, "Cerca_Perimetral_Hangares_Zocalo_Concreto", mat_conc)
    o_bb = finalize(bm_barb, "Cerca_Perimetral_Hangares_Alambre_Puas", mat_barb)
    o_gw = finalize(bm_gate_w, "Porton_Airside_Hangares_Estructura_Blanca", mat_gate_white)
    o_gy = finalize(bm_gate_y, "Porton_Airside_Hangares_Letrero_Amarillo", mat_gate_yellow)
    o_sg = finalize(bm_sign, "Porton_Airside_Hangares_Letrero_Texto", mat_sign)

    # Desplazar vegetación suelta que intercepte la cerca
    nudged = _nudge_veg_off_fence(bpy, new_fence_segs + WEST_FENCE_SEGS + [existing_seg])

    polys_tot = sum(len(o.data.polygons) for o in (o_st, o_ml, o_cb, o_bb, o_gw, o_gy, o_sg))
    print(
        f"[cerca_hangares] OK | tramos_nuevos={total_len:.1f}m + ext_M3_Deportiva={ex_L:.1f}m | "
        f"postes={total_posts} | porton_2vanos={full_L:.1f}m (hoja={gL:.2f}m) | veg_apartada={nudged} | polys={polys_tot:,}",
        flush=True,
    )
    return {
        "new_len_m": round(total_len, 1),
        "deportiva_ext_m": round(ex_L, 1),
        "posts": total_posts,
        "gate_total_m": round(full_L, 2),
        "gate_leaf_m": round(gL, 2),
        "veg_nudged": nudged,
        "polys": polys_tot,
    }


def run_in_blender(blend_path: Path) -> int:
    import bpy

    t0 = time.time()
    print(f"[cerca_hangares] Abriendo {blend_path} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    mb_before = blend_path.stat().st_size / (1024 * 1024)

    stats = construir_cerca_perimetral_hangares(bpy)

    bpy.ops.file.pack_all()
    unpacked = [i.name for i in bpy.data.images if i.source == "FILE" and i.packed_file is None]
    webp = [i.name for i in bpy.data.images if ".webp" in (i.filepath or "").lower() or ".webp" in i.name.lower()]

    tmp_fd, tmp_name = tempfile.mkstemp(prefix="cerca_hangares_", suffix=".blend")
    os.close(tmp_fd)
    try:
        bpy.ops.wm.save_as_mainfile(filepath=tmp_name, compress=True)
        shutil.copy2(tmp_name, str(blend_path))
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

    mb_after = blend_path.stat().st_size / (1024 * 1024)
    print(
        f"[cerca_hangares] LISTO | {mb_before:.1f} -> {mb_after:.1f} MB | "
        f"unpacked={len(unpacked)} | webp={len(webp)} | {time.time() - t0:.1f}s | {stats}",
        flush=True,
    )
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=str(MASTER_REALISMO))
    ap.add_argument("--blender", default=str(DEFAULT_BLENDER))
    ap.add_argument("--in-blender", action="store_true")
    args = ap.parse_args(argv)

    if args.in_blender:
        return run_in_blender(Path(args.blend))

    cmd = [
        args.blender, "--background", "--factory-startup",
        "--python", str(Path(__file__).resolve()), "--",
        "--in-blender", "--blend", args.blend,
    ]
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
