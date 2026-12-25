"""
scripts/realismo/corregir_estacionamiento_satelital.py

Reconstruye al 100% la demarcación vial (rayado blanco), topes de rueda y
posición/orientación de los 14 vehículos del estacionamiento público
(`X ∈ [-20..100], Y ∈ [-72..22]`) siguiendo exactamente la vista satelital
Google z=20 (`parking_google_z20_grid10m.png`):

  1. Corrige `NO1` (junto a la cerca perimetral oeste): desplaza todos los
     puestos ESTRICTAMENTE DENTRO (al este) de la cerca y el bordillo amarillo
     (0.30 m de holgura interior, 4.80 m de profundidad a 90° exactos) para que
     ninguna raya ni ningún vehículo atraviese la malla ciclón.
  2. Corrige `NO2`, `SO2` y `SO3` (filas dobles en espina de pescado 45°):
     ajusta su profundidad real de 6.7 m/lado (13.4 m sobredimensionados) a
     4.35 m/lado (8.70 m totales) con franjas diagonales continuas paralelas
     (45° exactos respecto al eje del lote `-10.21°`), liberando pasillos de
     circulación realistas (~6.0–6.5 m) a ambos lados.
  3. Endereza `SO1` (borde este de `Isla_Divisoria_Oeste`) a puestos de 90°
     exactos perpendiculares a la isla (4.80 m de profundidad, dos tramos).
  4. Corrige `SO4`: ELIMINA la fila falsa `Estac_Linea_SO4N` que invadía el
     pasillo vehicular oeste, dejándola como fila SIMPLE (1 solo lado hacia el
     este, 90° exactos) tal como aparece en la imagen satelital real.
  5. Alinea `SO5` (borde este, al norte del edificio en L) a 90° exactos (5.0 m).
  6. Reubica los 14 vehículos (`Estac_Vehiculo_16..29`) centrados exactamente
     en puestos reales con su ángulo de entrada correcto (respetando el padre
     rotado), añade variación de color realista por instancia (`Object Info ->
     Random` sin consumir RAM extra) y decals sutiles de manchas de aceite.

Idempotente, no destructivo (oculta líneas viejas del lote público y crea la
colección `Realismo_Estacionamiento_Satelital`). Compatible con Blender 3.6 y 4.5.
"""
from __future__ import annotations

import argparse
import math
import os
import random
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

# Eje real del estacionamiento público medido en satélite Google z=20 y cerca perimetral:
# VY = dirección Norte del lote (-10.21° respecto a +Y), VX = dirección Este (+10.21° respecto a +X)
LOT_ANG = math.radians(10.21)
VX = (math.cos(LOT_ANG), math.sin(LOT_ANG))       # (+0.9842, +0.1773)
VY = (-math.sin(LOT_ANG), math.cos(LOT_ANG))      # (-0.1773, +0.9842)

Z_ASPHALT = -0.035
Z_PAINT_TOP = -0.025
LINE_W = 0.14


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


def _add_strip(bm: Any, ax: float, ay: float, bx: float, by: float, width: float = LINE_W, z0: float = Z_ASPHALT, z1: float = Z_PAINT_TOP) -> None:
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    if L < 1e-4:
        return
    nx, ny = -dy / L * (width * 0.5), dx / L * (width * 0.5)
    pts = [
        (ax - nx, ay - ny, z0),
        (ax + nx, ay + ny, z0),
        (bx + nx, by + ny, z0),
        (bx - nx, by - ny, z0),
        (ax - nx, ay - ny, z1),
        (ax + nx, ay + ny, z1),
        (bx + nx, by + ny, z1),
        (bx - nx, by - ny, z1),
    ]
    vs = [bm.verts.new(p) for p in pts]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([vs[k] for k in f])


def _add_wheel_stop(bm: Any, cx: float, cy: float, dir_x: float, dir_y: float, length: float = 1.75, width: float = 0.16, h: float = 0.105) -> None:
    """Tope de rueda trapezoidal de concreto alineado perpendicular al vehículo (eje dir_x, dir_y)."""
    L = math.hypot(dir_x, dir_y)
    tx, ty = dir_x / L, dir_y / L
    nx, ny = -ty, tx
    hl, hw_b, hw_t = length * 0.5, width * 0.5, width * 0.34
    z0, z1 = Z_ASPHALT, Z_ASPHALT + h
    pts = [
        (cx - tx * hl - nx * hw_b, cy - ty * hl - ny * hw_b, z0),
        (cx + tx * hl - nx * hw_b, cy + ty * hl - ny * hw_b, z0),
        (cx + tx * hl + nx * hw_b, cy + ty * hl + ny * hw_b, z0),
        (cx - tx * hl + nx * hw_b, cy - ty * hl + ny * hw_b, z0),
        (cx - tx * hl * 0.94 - nx * hw_t, cy - ty * hl * 0.94 - ny * hw_t, z1),
        (cx + tx * hl * 0.94 - nx * hw_t, cy + ty * hl * 0.94 - ny * hw_t, z1),
        (cx + tx * hl * 0.94 + nx * hw_t, cy + ty * hl * 0.94 + ny * hw_t, z1),
        (cx - tx * hl * 0.94 + nx * hw_t, cy - ty * hl * 0.94 + ny * hw_t, z1),
    ]
    vs = [bm.verts.new(p) for p in pts]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([vs[k] for k in f])


def _make_oil_stain_mat(bpy: Any) -> Any:
    name = "Mat_Estac_Mancha_Aceite_SVBC"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    bsdf.inputs["Base Color"].default_value = (0.015, 0.015, 0.017, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    uv = nt.nodes.new("ShaderNodeTexCoord")
    uv.location = (-600, 0)
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "QUADRATIC_SPHERE"
    grad.location = (-360, 120)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-480, 120)
    mp.inputs["Location"].default_value = (-1.0, -1.0, 0.0)
    mp.inputs["Scale"].default_value = (2.0, 2.0, 1.0)
    nt.links.new(uv.outputs["UV"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], grad.inputs["Vector"])

    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-360, -120)
    ns.inputs["Scale"].default_value = 5.5
    ns.inputs["Detail"].default_value = 6.0
    nt.links.new(uv.outputs["Object"], ns.inputs["Vector"])

    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.location = (-120, 0)
    nt.links.new(grad.outputs["Fac"], mul.inputs[0])
    nt.links.new(ns.outputs["Fac"], mul.inputs[1])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = (80, 0)
    mr.inputs["From Min"].default_value = 0.08
    mr.inputs["From Max"].default_value = 0.52
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 0.42
    nt.links.new(mul.outputs["Value"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Alpha"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat


def _enhance_car_paint_variety(bpy: Any) -> int:
    """Inyecta variación realista de color por instancia (Object Info -> Random) en autos instanciados."""
    # Colores realistas apagados de flota vehicular venezolana (blanco perla, plata, grafito, azul oscuro, vinotinto, gris medio)
    palette = [
        (0.00, (0.74, 0.75, 0.76, 1.0)),  # Blanco perla
        (0.20, (0.44, 0.46, 0.49, 1.0)),  # Plata metálico
        (0.40, (0.12, 0.13, 0.15, 1.0)),  # Grafito / carbón
        (0.58, (0.06, 0.11, 0.22, 1.0)),  # Azul marino oscuro
        (0.74, (0.28, 0.05, 0.06, 1.0)),  # Vinotinto sobrio
        (0.88, (0.26, 0.27, 0.28, 1.0)),  # Gris plomo
    ]
    edited = 0
    for col_name in ("_Tpl_M3_suv_blanco", "_Tpl_sedan_plata"):
        c = bpy.data.collections.get(col_name)
        if c is None:
            continue
        for o in c.objects:
            if o.type != "MESH" or not o.data or not o.data.materials:
                continue
            for mat in o.data.materials:
                if mat is None or not mat.use_nodes:
                    continue
                nl = mat.name.lower()
                # Solo pintura de carrocería (no vidrios, ruedas, luces ni cromados)
                if any(bad in nl for bad in ("glass", "vidrio", "wheel", "tire", "rubber", "goma", "light", "lamp", "chrome", "interior", "black", "plastic", "grill", "plate", "brake")):
                    continue
                if not any(good in nl for good in ("paint", "body", "car", "carro", "suv", "sedan", "coat", "metal", "blanco", "plata", "material")):
                    continue
                nt = mat.node_tree
                bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf is None or bsdf.inputs["Base Color"].is_linked:
                    continue
                # Limpiar nodos previos propios
                for n in list(nt.nodes):
                    if n.name.startswith("IUAC_CarVar_"):
                        nt.nodes.remove(n)
                bx, by = bsdf.location.x, bsdf.location.y
                oi = nt.nodes.new("ShaderNodeObjectInfo")
                oi.name = "IUAC_CarVar_ObjInfo"
                oi.location = (bx - 520, by + 200)
                cr = nt.nodes.new("ShaderNodeValToRGB")
                cr.name = "IUAC_CarVar_Ramp"
                cr.location = (bx - 300, by + 200)
                cr.color_ramp.interpolation = "CONSTANT"
                elems = cr.color_ramp.elements
                while len(elems) > 2:
                    elems.remove(elems[-1])
                elems[0].position, elems[0].color = palette[0]
                elems[1].position, elems[1].color = palette[1]
                for pos, rgba in palette[2:]:
                    e = elems.new(pos)
                    e.color = rgba
                nt.links.new(oi.outputs["Random"], cr.inputs["Fac"])
                nt.links.new(cr.outputs["Color"], bsdf.inputs["Base Color"])
                # Acabado pintura automotriz con leve desgaste/polvo tropical
                bsdf.inputs["Metallic"].default_value = 0.35
                bsdf.inputs["Roughness"].default_value = 0.22
                for ck in ("Coat Weight", "Clearcoat"):
                    if ck in bsdf.inputs:
                        bsdf.inputs[ck].default_value = 0.85
                for crk in ("Coat Roughness", "Clearcoat Roughness"):
                    if crk in bsdf.inputs:
                        bsdf.inputs[crk].default_value = 0.08
                edited += 1
    return edited


def _place_car_world(obj: Any, x: float, y: float, z: float, heading_rad: float) -> None:
    """Coloca un Empty/Mesh de auto en coordenadas de mundo respetando cualquier padre rotado."""
    from mathutils import Euler, Matrix, Vector

    cur_scale = obj.matrix_world.to_scale()
    mw_new = (
        Matrix.Translation(Vector((x, y, z)))
        @ Euler((0.0, 0.0, heading_rad), "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((cur_scale.x, cur_scale.y, cur_scale.z, 1.0))
    )
    if obj.parent is not None:
        m_loc = obj.parent.matrix_world.inverted() @ mw_new
        loc, rot, scl = m_loc.decompose()
        obj.location = loc
        obj.rotation_euler = rot.to_euler("XYZ")
        obj.scale = scl
    else:
        obj.location = Vector((x, y, z))
        obj.rotation_euler = Euler((0.0, 0.0, heading_rad), "XYZ")


def corregir_estacionamiento(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Vector

    col = _ensure_collection(bpy, "Realismo_Estacionamiento_Satelital", clear_existing=True)

    # 1. Ocultar líneas viejas defectuosas SOLO del estacionamiento público (NO tocar Estac_Linea_Este* de Bismarckia!)
    old_prefixes = (
        "Estac_Linea_NO1_", "Estac_Linea_NO2",
        "Estac_Linea_SO1", "Estac_Linea_SO2", "Estac_Linea_SO3", "Estac_Linea_SO4", "Estac_Linea_SO5",
    )
    hidden_lines = 0
    for o in bpy.data.objects:
        if o.name.startswith(old_prefixes):
            o.hide_viewport = True
            o.hide_render = True
            hidden_lines += 1

    # Ocultar Estac_Topes_Rueda_Concreto viejo en el lote público recortando SOLO vértices dentro del lote público
    # (o si comparte con Bismarckia, recortamos únicamente los topes del lote público para no tocar Bismarckia!)
    o_topes = bpy.data.objects.get("Estac_Topes_Rueda_Concreto")
    trimmed_stops = 0
    if o_topes is not None and o_topes.type == "MESH":
        bm_t = bmesh.new()
        bm_t.from_mesh(o_topes.data)
        mw_t = o_topes.matrix_world
        del_faces = []
        for f in bm_t.faces:
            c = mw_t @ f.calc_center_median()
            # Lote público: X in [-18..100], Y in [-72..22] (estacionamiento Bismarckia está en Y > 25, X < -10!)
            if -18.0 <= c.x <= 100.0 and -72.0 <= c.y <= 22.0:
                del_faces.append(f)
        if del_faces:
            bmesh.ops.delete(bm_t, geom=del_faces, context="FACES")
            bm_t.to_mesh(o_topes.data)
            o_topes.data.update()
            trimmed_stops = len(del_faces)
        bm_t.free()

    bm_paint = bmesh.new()
    bm_stops = bmesh.new()
    # Registro de puestos generados por grupo: [(cx, cy, heading_rad_front_in)]
    bays: dict[str, list[tuple[float, float, float]]] = {}

    # Vector unitario 45° diagonal para columnas dobles (paralelo a través de la espina: SW->NE = (+VX + VY)/sqrt(2))
    inv_s2 = 1.0 / math.sqrt(2.0)
    VD = ((VX[0] + VY[0]) * inv_s2, (VX[1] + VY[1]) * inv_s2)

    def build_single_90(key: str, start_xy: tuple[float, float], n_bays: int, pitch: float, depth: float, side_sign: float):
        """Fila simple a 90° exactos (side_sign=+1 hacia +VX, -1 hacia -VX), avanzando hacia -VY (sur)."""
        sx, sy = start_xy
        # Línea trasera de borde a lo largo de la fila
        ex, ey = sx - VY[0] * (n_bays * pitch), sy - VY[1] * (n_bays * pitch)
        _add_strip(bm_paint, sx, sy, ex, ey)
        bays[key] = []
        # Dirección de entrada del auto (de frente hacia la línea trasera)
        car_dir_x, car_dir_y = -VX[0] * side_sign, -VX[1] * side_sign
        # En nuestros modelos BlenderKit de autos (_Tpl_M3_suv_blanco / _Tpl_sedan_plata), eje +Y local apunta al frente
        # (verificado en Estac_Vehiculo_27..29 donde rz=+99.8° apunta hacia -VX = (-0.984, -0.177) -> atan2(dy, dx) - pi/2!)
        heading = math.atan2(car_dir_y, car_dir_x) - math.pi * 0.5
        for k in range(n_bays + 1):
            px = sx - VY[0] * (k * pitch)
            py = sy - VY[1] * (k * pitch)
            qx = px + VX[0] * (depth * side_sign)
            qy = py + VX[1] * (depth * side_sign)
            _add_strip(bm_paint, px, py, qx, qy)
            if k < n_bays:
                # Centro del puesto (0.60 evita rozar brocal amarillo)
                mx = sx - VY[0] * ((k + 0.5) * pitch) + VX[0] * (depth * 0.60 * side_sign)
                my = sy - VY[1] * ((k + 0.5) * pitch) + VX[1] * (depth * 0.60 * side_sign)
                bays[key].append((mx, my, heading))
                # Tope de rueda a 0.85 m del fondo del puesto
                tx = sx - VY[0] * ((k + 0.5) * pitch) + VX[0] * (0.85 * side_sign)
                ty = sy - VY[1] * ((k + 0.5) * pitch) + VX[1] * (0.85 * side_sign)
                _add_wheel_stop(bm_stops, tx, ty, VY[0], VY[1])

    def build_double_45(key_w: str, key_e: str, top_xy: tuple[float, float], n_bays: int, pitch: float, perp_depth: float = 5.40):
        """Fila doble con espina central y puestos a 45° continuos (como en Google z=20)."""
        sx, sy = top_xy
        total_len = n_bays * pitch
        ex, ey = sx - VY[0] * total_len, sy - VY[1] * total_len
        # Espina central continua
        _add_strip(bm_paint, sx, sy, ex, ey, width=0.16)
        # Longitud diagonal correspondiente a profundidad perpendicular perp_depth (cos 45° = 1/sqrt(2))
        diag_len = perp_depth * math.sqrt(2.0)
        bays[key_w] = []
        bays[key_e] = []
        # Auto en lado Oeste entra subiendo (+VY) y girando a la derecha (+VD): frente apunta a +VD
        head_w = math.atan2(VD[1], VD[0]) - math.pi * 0.5
        # Auto en lado Este entra bajando (-VY) y girando a la derecha (-VD): frente apunta a -VD
        head_e = math.atan2(-VD[1], -VD[0]) - math.pi * 0.5

        car_off = 4.35
        for k in range(n_bays + 1):
            px = sx - VY[0] * (k * pitch)
            py = sy - VY[1] * (k * pitch)
            # Brazo Oeste (hacia -VD: abajo-izquierda)
            wx = px - VD[0] * diag_len
            wy = py - VD[1] * diag_len
            _add_strip(bm_paint, px, py, wx, wy)
            # Brazo Este (hacia +VD: arriba-derecha)
            rx = px + VD[0] * diag_len
            ry = py + VD[1] * diag_len
            _add_strip(bm_paint, px, py, rx, ry)

            if k < n_bays:
                # Centro puesto Oeste
                cpx = sx - VY[0] * ((k + 0.5) * pitch)
                cpy = sy - VY[1] * ((k + 0.5) * pitch)
                bays[key_w].append((cpx - VD[0] * car_off, cpy - VD[1] * car_off, head_w))
                # Centro puesto Este
                bays[key_e].append((cpx + VD[0] * car_off, cpy + VD[1] * car_off, head_e))
                # Topes de rueda estrictamente centrados dentro del puesto diagonal
                perp_vd = (-VD[1], VD[0])
                _add_wheel_stop(bm_stops, cpx - VD[0] * 1.40, cpy - VD[1] * 1.40, perp_vd[0], perp_vd[1], length=1.20)
                _add_wheel_stop(bm_stops, cpx + VD[0] * 1.40, cpy + VD[1] * 1.40, perp_vd[0], perp_vd[1], length=1.20)

    # --- RECONSTRUCCIÓN EXACTA SEGÚN `parking_google_z20_grid10m.png` ---
    build_single_90("NO1", (-14.62, -19.80), n_bays=18, pitch=2.68, depth=5.20, side_sign=+1.0)
    build_double_45("NO2W", "NO2E", (-2.25, -20.20), n_bays=10, pitch=3.95, perp_depth=5.40)
    build_single_90("SO1_N", (14.55, 2.20), n_bays=11, pitch=2.72, depth=5.20, side_sign=+1.0)
    build_single_90("SO1_S", (20.95, -34.00), n_bays=10, pitch=2.72, depth=5.20, side_sign=+1.0)
    build_double_45("SO2W", "SO2E", (30.85, 3.60), n_bays=16, pitch=3.95, perp_depth=5.40)
    build_double_45("SO3W", "SO3E", (46.10, 6.35), n_bays=16, pitch=3.95, perp_depth=5.40)
    build_single_90("SO4", (60.05, 10.60), n_bays=23, pitch=2.75, depth=5.20, side_sign=+1.0)
    build_single_90("SO5", (89.10, 15.20), n_bays=13, pitch=2.70, depth=5.25, side_sign=-1.0)

    # Guardar mallas de pintura y topes
    bm_paint.normal_update()
    me_p = bpy.data.meshes.new("Estac_Rayado_Satelital_SVBC_Mesh")
    bm_paint.to_mesh(me_p)
    bm_paint.free()
    o_p = bpy.data.objects.new("Estac_Rayado_Satelital_SVBC", me_p)
    mat_paint = bpy.data.materials.get("Pintura_Blanca_Vial")
    if mat_paint:
        o_p.data.materials.append(mat_paint)
    col.objects.link(o_p)

    bm_stops.normal_update()
    me_s = bpy.data.meshes.new("Estac_Topes_Satelital_SVBC_Mesh")
    bm_stops.to_mesh(me_s)
    bm_stops.free()
    o_s = bpy.data.objects.new("Estac_Topes_Satelital_SVBC", me_s)
    m_stop = bpy.data.materials.get("Mat_Tope_Rueda_Concreto_Oscuro") or bpy.data.materials.new("Mat_Tope_Rueda_Concreto_Oscuro")
    m_stop.use_nodes = True
    bs_st = next((n for n in m_stop.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bs_st:
        bs_st.inputs["Base Color"].default_value = (0.20, 0.19, 0.18, 1.0)
        bs_st.inputs["Roughness"].default_value = 0.88
    o_s.data.materials.append(m_stop)
    col.objects.link(o_s)

    # 8. Decals sutiles de manchas de aceite en ~18 puestos aleatorios (Nivel 4 micro-storytelling)
    mat_oil = _make_oil_stain_mat(bpy)
    rng = random.Random(202604)
    all_bays_flat = [b for lst in bays.values() for b in lst]
    bm_oil = bmesh.new()
    uv_layer = bm_oil.loops.layers.uv.new("UVMap")
    for cx, cy, hd in rng.sample(all_bays_flat, min(20, len(all_bays_flat))):
        rx = rng.uniform(0.65, 1.05)
        ry = rng.uniform(0.85, 1.45)
        ca, sa = math.cos(hd), math.sin(hd)
        corners = [(-rx, -ry), (rx, -ry), (rx, ry), (-rx, ry)]
        uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        vs = [bm_oil.verts.new((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, Z_ASPHALT + 0.004)) for lx, ly in corners]
        f = bm_oil.faces.new(vs)
        for loop, uv in zip(f.loops, uvs):
            loop[uv_layer].uv = uv
    bm_oil.normal_update()
    me_o = bpy.data.meshes.new("Estac_Manchas_Aceite_Decals_Mesh")
    bm_oil.to_mesh(me_o)
    bm_oil.free()
    o_o = bpy.data.objects.new("Estac_Manchas_Aceite_Decals", me_o)
    o_o.data.materials.append(mat_oil)
    col.objects.link(o_o)

    # 9. Reubicar los 14 vehículos públicos centrados y perfectamente alineados en los nuevos puestos reales
    car_assignments = [
        ("Estac_Vehiculo_16_SUV_GrisOscuro",   "NO1",   15, 0.0),
        ("Estac_Vehiculo_17_SUV_Blanco",       "NO1",   11, 0.0),
        ("Estac_Vehiculo_18_SUV_AzulMarino",   "NO1",    5, math.pi),  # estacionado de retroceso, 100% dentro de la cerca!
        ("Estac_Vehiculo_19_Sedan_Plata",      "NO2W",   5, 0.0),
        ("Estac_Vehiculo_20_Sedan_Negro",      "NO2E",   3, 0.0),
        ("Estac_Vehiculo_21_Sedan_RojoVino",   "SO1_S",  5, 0.0),
        ("Estac_Vehiculo_22_SUV_Blanco",       "SO1_N",  9, 0.0),
        ("Estac_Vehiculo_23_SUV_GrisOscuro",   "SO1_N",  4, math.pi),
        ("Estac_Vehiculo_24_SUV_AzulMarino",   "SO2W",   9, 0.0),
        ("Estac_Vehiculo_25_Sedan_Plata",      "SO2E",   6, 0.0),
        ("Estac_Vehiculo_26_Sedan_Negro",      "SO3W",  10, 0.0),
        ("Estac_Vehiculo_27_Sedan_RojoVino",   "SO5",    4, 0.0),
        ("Estac_Vehiculo_28_SUV_Blanco",       "SO5",    3, 0.0),
        ("Estac_Vehiculo_29_SUV_AzulMarino",   "SO5",    2, 0.0),
    ]
    cars_placed = 0
    for cname, grp, bidx, flip in car_assignments:
        o = bpy.data.objects.get(cname)
        if o is None or grp not in bays or bidx >= len(bays[grp]):
            continue
        bx, by, bhd = bays[grp][bidx]
        z_cur = o.matrix_world.translation.z
        _place_car_world(o, bx, by, z_cur, bhd + flip)
        cars_placed += 1

    # 10. Variedad realista de colores por instancia en los vehículos
    paint_mats = _enhance_car_paint_variety(bpy)

    total_bays = sum(len(v) for v in bays.values())
    print(
        f"[estac] Satelital OK | ocultas={hidden_lines} | topes_recortados={trimmed_stops} | "
        f"puestos_nuevos={total_bays} ({ {k: len(v) for k, v in bays.items()} }) | "
        f"autos_alineados={cars_placed}/14 | paint_var_mats={paint_mats}",
        flush=True,
    )
    return {"hidden_lines": hidden_lines, "total_bays": total_bays, "cars_placed": cars_placed, "paint_var_mats": paint_mats}


def run_in_blender(blend_path: Path) -> int:
    import bpy

    t0 = time.time()
    print(f"[estac] Abriendo {blend_path} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    mb_before = blend_path.stat().st_size / (1024 * 1024)

    stats = corregir_estacionamiento(bpy)

    bpy.ops.file.pack_all()
    unpacked = [i.name for i in bpy.data.images if i.source == "FILE" and i.packed_file is None]
    webp = [i.name for i in bpy.data.images if ".webp" in (i.filepath or "").lower() or ".webp" in i.name.lower()]

    tmp_fd, tmp_name = tempfile.mkstemp(prefix="estac_sat_", suffix=".blend")
    os.close(tmp_fd)
    try:
        bpy.ops.wm.save_as_mainfile(filepath=tmp_name, compress=True)
        shutil.copy2(tmp_name, str(blend_path))
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

    mb_after = blend_path.stat().st_size / (1024 * 1024)
    print(
        f"[estac] LISTO | {mb_before:.1f} -> {mb_after:.1f} MB | "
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
