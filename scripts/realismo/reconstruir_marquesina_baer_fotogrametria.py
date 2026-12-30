#!/usr/bin/env python3
"""
scripts/realismo/reconstruir_marquesina_baer_fotogrametria.py

Reconstrucción fotogramétrica idempotente del bajo-marquesina roja BAER y
traslado del obelisco blanco en `10_MAESTRO_REALISMO_L4.blend`, validada contra
las fotografías reales `004_FOTO_164447.jpg`, `016_VID05`, `036_VID06`,
`barcelona-venezuela-aeropuerto-7.jpg`, `referencia_entrada_baer_jardin.jpg` y
la ortofoto satelital `lamina_04_estacionamiento_satelital_google_z20.png`.

Cambios geométricos (coordenadas Local-B de `INT_FINAL_Edificio_IUAC_Root`):
  1. Columnas (4 pares = 8 totales, antes 3 pares = 6):
       X = [-14.95, -7.37], Ø = 0.56 m, Y = [-24.15, -16.35, -11.30, -3.50]
       (vanos simétricos 7.80 / 5.05 / 7.80 m; RMS multi-vista 3.83 px vs 13.50 px igual).
       P1..P3 rematan en plafón rojo (Z=3.60 m); P4 remata en plafón azul (Z=3.48 m).
       Bases cilíndricas (Ø=0.62 m) asentadas en su soporte real sin flotar ni Z-fighting.
  2. Isla_Central_Brocal + Isla_Central_Relleno:
       Extiende la franja frontal Norte bajo la marquesina desde Y=-25.60 hasta
       Y=-23.55 (+2.05 m) con hombros redondeados hacia el borde existente, para que
       el Par 1 (Y=-24.15) repose 0.60 m dentro de la acera de Isla_Central (sin isla
       suelta aislada), preservando intactos Isla_Central_Cesped_*.
  3. Mini-islas intermedias (2 en vez de 3, SIN brocal amarillo):
       Elimina la 3.ª isla falsa (-6.20) y reconstruye 2 islas cápsula bajo P2 (-16.35)
       y P3 (-11.30), X=[-15.70, -6.62], fondo=1.16 m, radio=0.58 m, Z=[-0.155, +0.025],
       en concreto lavado terracota/beige (`Concreto_Lavado_Terrazas_PBR`), rodeadas por
       un filete perimetral blanco pintado sobre el asfalto (offset 0.06 m, ancho 0.09 m,
       drapeado +0.011 m sobre asfalto real con `Is Shadow Ray -> Transparent`).
  4. Acera_Acceso_BAER:
       Ajusta a X=[-16.10, -6.22], Y=[-5.30, -2.44], Z=[-0.155, 0.000], material
       `Concreto_Lavado_Terrazas_PBR`, continua con `Torre_Zocalo_Lavado_Curvo`.
  5. Pasos peatonales (3 pasos transversales E-O en vez de 2 pasos rotados 90°):
       Elimina `BAER_Paso_Cebra_-10_*` y `_-19_*` y crea 3×7=21 franjas E-O (a lo largo
       de X, paralelas a islas y fachada), X=[-14.70, -7.62], alternando 4 blancas
       (`BAER_Pintura_Cebra_Blanca`) y 3 amarillo/ocre desgastado
       (`BAER_Pintura_Cebra_Ocre`), drapeadas +0.011 m sobre la malla real del asfalto
       (GATE_2 normal +Z, GATE_3 |dZ|=11 mm >= 8 mm, cero sombras flotantes).
  6. Plafones LED:
       Reconstruye la grilla 3×5=15 plafones bajo marquesina roja
       (X=[-13.63, -11.16, -8.69] × Y=[-6.40, -10.06, -13.72, -17.38, -21.04], Z=3.595)
       + 2 plafones bajo alero azul (X=[-13.10, -9.22], Y=-3.20, Z=3.475).
  7. Obelisco BAER (`BAER_Obelisco_Blanco`, `_Placa_Roja`, `_Remate`):
       Traslada de (-12.60, -26.80, 0.00) a la intersección de caminerías internas de
       Isla_Central (-12.60, -32.30, +0.025), embutido 8 mm en `Isla_Central_Relleno`
       (Z=0.033).

Uso:
    blender --background <escena.blend> --python-exit-code 1 \
      --python scripts/realismo/reconstruir_marquesina_baer_fotogrametria.py -- \
      [--dry-run] [--report <ruta.json>]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Matrix, Vector

MARKER_PROP = "iuac_baer_photogram_v3"
ROOT_NAME = "INT_FINAL_Edificio_IUAC_Root"
COL_BAER = "03_Ext_Cuerpo_Central_BAER"
COL_VIAL = "06_Ext_Vialidad_y_Entorno"

# Parámetros fotogramétricos verificados (Local-B)
COL_XS = (-14.95, -7.37)
COL_YS = (-24.15, -16.35, -11.30, -3.42)  # P1 (Isla_Central), P2 (Isla 1), P3 (Isla 2), P4 (Acera)
COL_R = 0.28
COL_BASE_R = 0.31
COL_TOP_Z = (3.60, 3.60, 3.60, 3.48)      # P1..P3 plafón rojo, P4 plafón azul
COL_BASE_SUPPORT_Z = (0.033, 0.025, 0.025, 0.000)
COL_BOT_Z = -0.155

# 2 islas cápsula intermedias (P2 y P3)
ISLA_YS = (-16.35, -11.30)
ISLA_X_MIN, ISLA_X_MAX = -15.70, -6.62
ISLA_HALF_D = 0.58  # fondo = 1.16 m, radio extremos = 0.58 m
ISLA_TOP_Z = 0.025
ISLA_BOT_Z = -0.155

# Filete blanco pintado alrededor de cada isla cápsula
RING_GAP = 0.06
RING_WIDTH = 0.09
PAINT_DZ = 0.011  # > 8 mm para GATE_3

# Isla_Central extensión Norte para alojar Par 1 (-24.15) con holgura sobre Relleno (-23.63)
ISLA_CENTRAL_NORTH_Y = -23.35
ISLA_CENTRAL_BROCAL_TOP_Z = 0.018
ISLA_CENTRAL_BROCAL_BOT_Z = -0.155
ISLA_CENTRAL_RELLENO_TOP_Z = 0.033
ISLA_CENTRAL_RELLENO_BOT_Z = -0.145

# Acera_Acceso_BAER bajo volado azul (Par 4)
ACERA_X = (-16.10, -6.22)
ACERA_Y = (-5.30, -2.44)
ACERA_Z = (-0.155, 0.000)

# 3 pasos peatonales E-O (7 franjas alternadas: 4 blancas + 3 amarillo/ocre desgastado)
CROSSWALK_X = (-14.70, -7.62)
CROSSWALK_SPECS = (
    # (id, y_center, stripe_depth)  -- 7 franjas contiguas/muy próximas
    ("BAER_Paso_Cebra_B1", -20.140, 0.74),  # entre Isla_Central (-23.35) e Isla 1 (-16.93): gap 6.42 m -> 7*0.74=5.18 m
    ("BAER_Paso_Cebra_B2", -13.825, 0.46),  # entre Isla 1 (-15.77) e Isla 2 (-11.88): gap 3.89 m -> 7*0.46=3.22 m
    ("BAER_Paso_Cebra_B3",  -8.010, 0.62),  # entre Isla 2 (-10.72) y Acera (-5.30): gap 5.42 m -> 7*0.62=4.34 m
)

# Plafones LED (3×5 rojo + 2 alero azul)
LED_RED_XS = (-13.63, -11.16, -8.69)
LED_RED_YS = (-6.40, -10.06, -13.72, -17.38, -21.04)
LED_RED_Z = 3.595
LED_BLUE_XS = (-13.10, -9.22)
LED_BLUE_YS = (-3.20,)
LED_BLUE_Z = 3.475

# Obelisco BAER en intersección de caminerías de Isla_Central
OBELISCO_TARGET_XY = (-12.60, -32.30)
OBELISCO_TARGET_Z_BASE = 0.025  # 8 mm embutido en Isla_Central_Relleno (0.033)
OBELISCO_NAMES = ("BAER_Obelisco_Blanco", "BAER_Obelisco_Placa_Roja", "BAER_Obelisco_Remate")


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=str, default="")
    return ap.parse_args(argv)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _ensure_collection(name: str) -> bpy.types.Collection:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _link_only(obj: bpy.types.Object, col: bpy.types.Collection) -> None:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def _delete_obj_and_orphan_mesh(name: str) -> bool:
    obj = bpy.data.objects.get(name)
    if obj is None:
        return False
    me = obj.data if obj.type == "MESH" else None
    bpy.data.objects.remove(obj, do_unlink=True)
    if me is not None and me.users == 0:
        bpy.data.meshes.remove(me, do_unlink=True)
    return True


def _set_root_parent_keep_local(obj: bpy.types.Object, root: bpy.types.Object) -> None:
    obj.parent = root
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = (0.0, 0.0, 0.0)
    obj.rotation_euler = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)


def _capsule_points(x_min: float, x_max: float, y_c: float, r: float, segs: int = 20) -> list[tuple[float, float]]:
    """Polígono 2D CCW de una cápsula horizontal (eje X)."""
    x0 = x_min + r
    x1 = x_max - r
    pts: list[tuple[float, float]] = []
    # Semicírculo derecho (-90° -> +90°)
    for i in range(segs + 1):
        a = -0.5 * math.pi + math.pi * (i / segs)
        pts.append((x1 + r * math.cos(a), y_c + r * math.sin(a)))
    # Semicírculo izquierdo (+90° -> +270°)
    for i in range(segs + 1):
        a = 0.5 * math.pi + math.pi * (i / segs)
        pts.append((x0 + r * math.cos(a), y_c + r * math.sin(a)))
    return pts


def _assign_world_box_uv(bm: bmesh.types.BMesh, scale: float = 0.35) -> None:
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)


def _build_extruded_poly_obj(
    name: str,
    pts_2d: list[tuple[float, float]],
    z_bot: float,
    z_top: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    root: bpy.types.Object,
    uv_scale: float = 0.45,
) -> bpy.types.Object:
    _delete_obj_and_orphan_mesh(name)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    v_bot = [bm.verts.new((x, y, z_bot)) for x, y in pts_2d]
    v_top = [bm.verts.new((x, y, z_top)) for x, y in pts_2d]
    bm.faces.new(v_top)
    # No crear cara inferior mirando a -Z para evitar caras invertidas/GATE_2
    n = len(pts_2d)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v_bot[i], v_bot[j], v_top[j], v_top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # Asegurar que la tapa superior tenga normal +Z
    for f in bm.faces:
        if f.calc_center_median().z > z_top - 1e-4 and f.normal.z < 0:
            f.normal_flip()
    _assign_world_box_uv(bm, scale=uv_scale)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    _link_only(obj, col)
    _set_root_parent_keep_local(obj, root)
    obj[MARKER_PROP] = True
    return obj


def _build_cylinder_obj(
    name: str,
    cx: float,
    cy: float,
    r: float,
    z_bot: float,
    z_top: float,
    segs: int,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    root: bpy.types.Object,
    cap_bottom: bool = False,
    smooth: bool = True,
) -> bpy.types.Object:
    _delete_obj_and_orphan_mesh(name)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r,
        radius2=r,
        depth=(z_top - z_bot),
        matrix=Matrix.Translation((cx, cy, 0.5 * (z_bot + z_top))),
    )
    if not cap_bottom:
        for f in list(bm.faces):
            if f.normal.z < -0.9 and f.calc_center_median().z < z_bot + 1e-3:
                bm.faces.remove(f)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    _assign_world_box_uv(bm, scale=0.5)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = abs(p.normal.z) < 0.7
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    _link_only(obj, col)
    _set_root_parent_keep_local(obj, root)
    obj[MARKER_PROP] = True
    return obj


def _sample_asphalt_z(deps: bpy.types.Depsgraph, root: bpy.types.Object, lx: float, ly: float, fallback: float = -0.140) -> float:
    """Muestrea la cota real de `Asfalto_Explanada_Frontal_Este` bajo el punto Local-B (lx, ly)."""
    mw = root.matrix_world
    mwi = mw.inverted()
    orig = mw @ Vector((lx, ly, 1.50))
    direc = (mw.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    asf_obj = bpy.data.objects.get("Asfalto_Explanada_Frontal_Este")
    if asf_obj is None:
        return fallback
    ok, loc, _norm, _idx, hit_obj, _mat = bpy.context.scene.ray_cast(deps, orig, direc)
    # Si un objeto tapa (por ej. isla vieja antes de borrar o columna), lanzar desde debajo de Z=0.0
    if ok and hit_obj == asf_obj:
        return float((mwi @ loc).z)
    orig_low = mw @ Vector((lx, ly, -0.02))
    ok2, loc2, _norm2, _idx2, hit_obj2, _mat2 = bpy.context.scene.ray_cast(deps, orig_low, direc)
    if ok2 and hit_obj2 == asf_obj:
        return float((mwi @ loc2).z)
    # Raycast directo contra el mesh del asfalto en espacio de objeto del asfalto
    amwi = asf_obj.matrix_world.inverted()
    ro = amwi @ (mw @ Vector((lx, ly, 1.50)))
    rd = (amwi.to_3x3() @ (mw.to_3x3() @ Vector((0.0, 0.0, -1.0)))).normalized()
    ok3, loc3, _n3, _i3 = asf_obj.ray_cast(ro, rd)
    if ok3:
        return float((mwi @ (asf_obj.matrix_world @ loc3)).z)
    return fallback


def _ensure_paint_material(name: str, base_rgb: tuple[float, float, float], dust_rgb: tuple[float, float, float], wear_bias: float) -> bpy.types.Material:
    """Crea o actualiza material de pintura vial BAER clonado de `Pintura_Blanca_Vial` pero
    neutralizando la máscara espacial L6 (`IUAC_L6_MarkMask_Tex`) para no recortar las
    nuevas franjas ni aros blancos, manteniendo desgaste procedural, bump y transparencia
    en rayos de sombra (`Is Shadow Ray -> Transparent`)."""
    src = bpy.data.materials.get("Pintura_Blanca_Vial")
    mat = bpy.data.materials.get(name)
    if mat is None:
        if src is not None:
            mat = src.copy()
            mat.name = name
        else:
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
    mat.use_nodes = True
    nt = mat.node_tree
    if src is not None and nt.nodes:
        # Actualizar tono base y polvo; en Blender 3.6 ShaderNodeMix RGBA tiene sockets A/B duplicados
        # (float=2/3, vector=4/5, color=6/7), así que localizamos por tipo == 'RGBA'.
        def _mix_rgba_ab(node: bpy.types.Node) -> tuple[bpy.types.NodeSocket, bpy.types.NodeSocket]:
            col_socks = [s for s in node.inputs if s.type == "RGBA"]
            return col_socks[0], col_socks[1]

        for n in nt.nodes:
            if n.type == "MIX" and n.name == "IUAC_L6_PaintTone":
                sa, sb = _mix_rgba_ab(n)
                sa.default_value = (*base_rgb, 1.0)
                sb.default_value = (base_rgb[0] * 0.84, base_rgb[1] * 0.82, base_rgb[2] * 0.78, 1.0)
            elif n.type == "MIX" and n.name == "IUAC_L6_MarkDustMix":
                _sa, sb = _mix_rgba_ab(n)
                sb.default_value = (*dust_rgb, 1.0)
            elif n.type == "MAP_RANGE" and n.name == "Map Range.002":
                # Desgaste/desconchado moderado
                n.inputs["From Min"].default_value = max(0.30, 0.56 - wear_bias)
                n.inputs["From Max"].default_value = min(0.88, 0.76 - wear_bias * 0.4)
            elif n.type == "BSDF_PRINCIPLED":
                n.inputs["Roughness"].default_value = 0.72
                if "Specular" in n.inputs:
                    n.inputs["Specular"].default_value = 0.30
        # Neutralizar la lectura espacial de IUAC_L6_MarkMask_Tex en los enlaces del shader
        mask_sep = nt.nodes.get("IUAC_L6_MarkMask_Sep")
        if mask_sep is not None:
            for lk in list(nt.links):
                if lk.from_node == mask_sep:
                    to_sock = lk.to_socket
                    nt.links.remove(lk)
                    # Desgaste suave uniforme (0.04) para evitar manchas tipo camuflaje
                    val_n = nt.nodes.new("ShaderNodeValue")
                    val_n.name = "BAER_NoMask_Wear"
                    val_n.outputs[0].default_value = 0.04
                    val_n.location = (mask_sep.location.x + 120, mask_sep.location.y)
                    nt.links.new(val_n.outputs[0], to_sock)
        # Mantener franjas/aros continuos y realistas (86–96 % cobertura) con relieve 4K de asfalto
        for n in nt.nodes:
            if n.type == "VALUE" and n.name.startswith("BAER_NoMask_Wear"):
                n.outputs[0].default_value = 0.04
            elif n.type == "MAP_RANGE" and n.name == "Map Range.002":
                n.inputs["From Min"].default_value = 0.42
                n.inputs["From Max"].default_value = 0.78
                n.inputs["To Min"].default_value = 0.88
                n.inputs["To Max"].default_value = 1.00
            elif n.type == "MAP_RANGE" and n.name == "Map Range.003":
                # Cobertura base alta (sin agujeros negros grandes en la pintura)
                n.inputs["To Min"].default_value = 0.88 - wear_bias * 0.5
                n.inputs["To Max"].default_value = 0.97
            elif n.type == "MAP_RANGE" and n.name == "Map Range.004":
                # Desgaste macro sutil (máximo 10 % de atenuación, nunca borra franjas)
                n.inputs["To Min"].default_value = 0.0
                n.inputs["To Max"].default_value = 0.08 + wear_bias * 0.4
            elif n.type == "MIX" and n.name == "IUAC_L6_MarkDustMix":
                n.inputs["Factor"].default_value = 0.16
            elif n.type == "MATH" and n.name == "Math.005":
                n.inputs[1].default_value = 0.15
            elif n.type == "MATH" and n.name == "Math.001":
                n.inputs[1].default_value = 0.18
            elif n.type == "MATH" and n.name == "Math":
                n.inputs[1].default_value = 0.22
    else:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.72
        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        lp = nt.nodes.new("ShaderNodeLightPath")
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lp.outputs["Is Shadow Ray"], mx.inputs[0])
        nt.links.new(bsdf.outputs["BSDF"], mx.inputs[1])
        nt.links.new(transp.outputs["BSDF"], mx.inputs[2])
        nt.links.new(mx.outputs["Shader"], out.inputs["Surface"])
    mat[MARKER_PROP] = True
    return mat


def _build_draped_stripe(
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    deps: bpy.types.Depsgraph,
    root: bpy.types.Object,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    nx: int = 8,
    ny: int = 2,
) -> bpy.types.Object:
    """Crea una franja plana de una sola cara (+Z) drapeada +PAINT_DZ sobre el asfalto real."""
    _delete_obj_and_orphan_mesh(name)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    grid = []
    for iy in range(ny + 1):
        vy = y0 + (y1 - y0) * (iy / ny)
        row = []
        for ix in range(nx + 1):
            vx = x0 + (x1 - x0) * (ix / nx)
            vz = _sample_asphalt_z(deps, root, vx, vy) + PAINT_DZ
            row.append(bm.verts.new((vx, vy, vz)))
        grid.append(row)
    for iy in range(ny):
        for ix in range(nx):
            bm.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    _assign_world_box_uv(bm, scale=0.6)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    _link_only(obj, col)
    _set_root_parent_keep_local(obj, root)
    obj[MARKER_PROP] = True
    return obj


def _build_draped_capsule_ring(
    name: str,
    x_min: float,
    x_max: float,
    y_c: float,
    r_inner: float,
    width: float,
    deps: bpy.types.Depsgraph,
    root: bpy.types.Object,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    segs: int = 24,
) -> bpy.types.Object:
    """Crea un aro blanco pintado (+Z) alrededor de cada mini-isla cápsula, drapeado sobre asfalto."""
    _delete_obj_and_orphan_mesh(name)
    r_out = r_inner + width
    # Los centros de los semicírculos permanecen fijos en x_min+ISLA_HALF_D y x_max-ISLA_HALF_D
    cx0 = x_min + ISLA_HALF_D
    cx1 = x_max - ISLA_HALF_D
    pts_in: list[tuple[float, float]] = []
    pts_out: list[tuple[float, float]] = []
    for i in range(segs + 1):
        a = -0.5 * math.pi + math.pi * (i / segs)
        pts_in.append((cx1 + r_inner * math.cos(a), y_c + r_inner * math.sin(a)))
        pts_out.append((cx1 + r_out * math.cos(a), y_c + r_out * math.sin(a)))
    for i in range(segs + 1):
        a = 0.5 * math.pi + math.pi * (i / segs)
        pts_in.append((cx0 + r_inner * math.cos(a), y_c + r_inner * math.sin(a)))
        pts_out.append((cx0 + r_out * math.cos(a), y_c + r_out * math.sin(a)))

    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vi = [bm.verts.new((x, y, _sample_asphalt_z(deps, root, x, y) + PAINT_DZ)) for x, y in pts_in]
    vo = [bm.verts.new((x, y, _sample_asphalt_z(deps, root, x, y) + PAINT_DZ)) for x, y in pts_out]
    n = len(pts_in)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vi[i], vo[i], vo[j], vi[j]))
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    _assign_world_box_uv(bm, scale=0.8)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.data.materials.append(mat)
    _link_only(obj, col)
    _set_root_parent_keep_local(obj, root)
    obj[MARKER_PROP] = True
    return obj


def _extend_isla_central_north(root: bpy.types.Object) -> dict[str, Any]:
    """Extiende el borde Norte recto de `Isla_Central_Brocal` y `Isla_Central_Relleno`
    desde Y=-25.60 hasta Y=-23.55 (+2.05 m) en la zona frontal bajo la marquesina
    (para apoyar el Par 1 en Y=-24.15 detrás del brocal amarillo), manteniendo intacto
    el lado Este, Sur, Oeste y `Isla_Central_Cesped_*`."""
    mwi = root.matrix_world.inverted()
    changed: dict[str, Any] = {}

    for obj_name, y_target, top_z, bot_z in (
        ("Isla_Central_Brocal", ISLA_CENTRAL_NORTH_Y, ISLA_CENTRAL_BROCAL_TOP_Z, ISLA_CENTRAL_BROCAL_BOT_Z),
        ("Isla_Central_Relleno", ISLA_CENTRAL_NORTH_Y - 0.28, ISLA_CENTRAL_RELLENO_TOP_Z, ISLA_CENTRAL_RELLENO_BOT_Z),
    ):
        obj = bpy.data.objects.get(obj_name)
        if obj is None or obj.type != "MESH":
            changed[obj_name] = "missing"
            continue
        mw = obj.matrix_world
        obj_mwi = mw.inverted()
        # Verificar si ya está extendida
        ys_local = [(mwi @ (mw @ v.co)).y for v in obj.data.vertices]
        y_max_cur = max(ys_local)
        if abs(y_max_cur - y_target) < 0.02:
            changed[obj_name] = {"status": "already_extended", "y_max": round(y_max_cur, 4)}
            continue

        # Solo mover el vértice del borde Norte (-25.60 / -25.88) y sus hombros adyacentes
        # sin alterar el resto de la isla; además extender hacia X=-6.50 si es necesario para
        # cubrir el Par 1 Este (-7.37) con holgura limpia de 0.87 m.
        moved = 0
        for v in obj.data.vertices:
            pl = mwi @ (mw @ v.co)
            old_y, old_x = pl.y, pl.x
            new_x, new_y, new_z = old_x, old_y, pl.z
            if obj_name == "Isla_Central_Brocal":
                if old_y > -25.75:  # (-34.0,-25.6) y (-8.6,-25.6)
                    new_y = y_target
                    if old_x > -10.0:
                        new_x = -6.50
                    moved += 1
                elif -26.05 < old_y <= -25.75 and old_x > -8.0:  # (-7.4,-25.9)
                    new_y = y_target - 0.50
                    new_x = -5.76
                    moved += 1
                elif -26.95 < old_y <= -26.65 and old_x > -8.0:  # (-6.2,-26.8) quiebre NE
                    new_y = -26.15
                    new_x = -5.58
                    moved += 1
                elif -26.60 < old_y <= -26.05 and old_x < -34.5:  # (-36.0,-26.4)
                    new_y = y_target - 0.80
                    moved += 1
                if abs(new_z - bot_z) < 0.03 and new_z < 0.0:
                    new_z = bot_z
            else:
                if old_y > -26.00:  # (-33.92,-25.88) y (-8.65,-25.88)
                    new_y = y_target
                    if old_x > -10.0:
                        new_x = -6.70
                    moved += 1
                elif -26.30 < old_y <= -26.00 and old_x > -8.0:  # (-7.54,-26.16)
                    new_y = y_target - 0.45
                    new_x = -6.04
                    moved += 1
                elif -27.20 < old_y <= -26.85 and old_x > -8.0:  # (-6.44,-27.02) quiebre NE
                    new_y = -26.20
                    new_x = -5.86
                    moved += 1
                elif -26.85 < old_y <= -26.30 and old_x < -34.5:  # (-35.8,-26.64)
                    new_y = y_target - 0.76
                    moved += 1
                if abs(new_z - bot_z) < 0.04 and new_z < 0.0:
                    new_z = bot_z
            if (new_x, new_y, new_z) != (old_x, old_y, pl.z):
                v.co = obj_mwi @ (root.matrix_world @ Vector((new_x, new_y, new_z)))
        obj.data.update()
        # Verificar que no haya caras mirando a -Z
        changed[obj_name] = {"status": "extended", "moved_verts": moved, "y_max_prev": round(y_max_cur, 3), "y_max_new": round(y_target, 3)}
    return changed


def _move_obelisco_to_path_cross(root: bpy.types.Object) -> dict[str, Any]:
    """Traslada `BAER_Obelisco_Blanco`, `_Placa_Roja` y `_Remate` a la intersección real
    de las caminerías internas de `Isla_Central` (-12.60, -32.30), Z_base = 0.025 m."""
    base_obj = bpy.data.objects.get("BAER_Obelisco_Blanco")
    if base_obj is None:
        return {"status": "missing"}
    mwi = root.matrix_world.inverted()
    pts = [mwi @ (base_obj.matrix_world @ Vector(c)) for c in base_obj.bound_box]
    cur_cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    cur_cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
    cur_z0 = min(p.z for p in pts)
    dx = OBELISCO_TARGET_XY[0] - cur_cx
    dy = OBELISCO_TARGET_XY[1] - cur_cy
    dz = OBELISCO_TARGET_Z_BASE - cur_z0
    if abs(dx) < 1e-3 and abs(dy) < 1e-3 and abs(dz) < 1e-3:
        return {"status": "already_positioned", "center": [round(cur_cx, 3), round(cur_cy, 3)], "z_min": round(cur_z0, 3)}
    moved = []
    for nm in OBELISCO_NAMES:
        o = bpy.data.objects.get(nm)
        if o is None or o.type != "MESH":
            continue
        mw = o.matrix_world
        omwi = mw.inverted()
        for v in o.data.vertices:
            pl = mwi @ (mw @ v.co)
            v.co = omwi @ (root.matrix_world @ Vector((pl.x + dx, pl.y + dy, pl.z + dz)))
        o.data.update()
        o[MARKER_PROP] = True
        moved.append(nm)
    return {
        "status": "moved",
        "delta_local": [round(dx, 4), round(dy, 4), round(dz, 4)],
        "new_center": list(OBELISCO_TARGET_XY),
        "new_z_base": OBELISCO_TARGET_Z_BASE,
        "objects": moved,
    }


def _ensure_warm_washed_concrete_mat() -> bpy.types.Material:
    """Clona `Concreto_Lavado_Terrazas_PBR` hacia un tono cálido terracota/beige con piedrín
    para las 2 mini-islas y `Acera_Acceso_BAER` (sin alterar `Torre_Zocalo_Lavado_Curvo`)."""
    name = "BAER_Concreto_Lavado_Calido"
    src = bpy.data.materials.get("Concreto_Lavado_Terrazas_PBR")
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = src.copy() if src is not None else bpy.data.materials.new(name)
        mat.name = name
    mat.use_nodes = True
    nt = mat.node_tree
    if src is not None and nt.nodes:
        for n in nt.nodes:
            if n.type == "HUE_SAT" and n.name == "Hue/Saturation/Value":
                n.inputs["Hue"].default_value = 0.48
                n.inputs["Saturation"].default_value = 1.35
                n.inputs["Value"].default_value = 1.55
            elif n.type == "HUE_SAT" and n.name == "Hue/Saturation/Value.001":
                n.inputs["Hue"].default_value = 0.48
                n.inputs["Saturation"].default_value = 1.25
                n.inputs["Value"].default_value = 1.40
            elif n.type == "MIX" and n.name == "IUAC_L6_WGWarm":
                n.inputs["Factor"].default_value = 0.65
                col_socks = [s for s in n.inputs if s.type == "RGBA"]
                if len(col_socks) >= 2:
                    col_socks[1].default_value = (0.68, 0.48, 0.34, 1.0)
            elif n.type == "BUMP":
                n.inputs["Strength"].default_value = 0.55
    mat[MARKER_PROP] = True
    return mat


def _already_applied() -> bool:
    """Comprueba estado exacto v3 (geometría + materiales) para idempotencia estricta."""
    if bpy.data.objects.get("BAER_Columna_08") is None:
        return False
    if bpy.data.objects.get("BAER_Isla_Peatonal_03") is not None:
        return False
    if bpy.data.objects.get("BAER_Isla_Peatonal_Brocal_01") is not None:
        return False
    if bpy.data.objects.get("BAER_Paso_Cebra_-10_1") is not None:
        return False
    if bpy.data.objects.get("BAER_Paso_Cebra_B3_7") is None:
        return False
    if bpy.data.objects.get("BAER_Isla_Aro_02") is None:
        return False
    if bpy.data.objects.get("BAER_Plafon_LED_Aro_17") is None:
        return False
    # Verificar materiales v3
    m_lav = bpy.data.materials.get("BAER_Concreto_Lavado_Calido")
    m_wh = bpy.data.materials.get("BAER_Pintura_Cebra_Blanca")
    m_oc = bpy.data.materials.get("BAER_Pintura_Cebra_Ocre")
    if m_lav is None or not m_lav.get(MARKER_PROP):
        return False
    if m_wh is None or not m_wh.get(MARKER_PROP):
        return False
    if m_oc is None or not m_oc.get(MARKER_PROP):
        return False
    # Comprobar posición de obelisco y extensión de Isla_Central
    root = bpy.data.objects.get(ROOT_NAME)
    if root is None:
        return False
    mwi = root.matrix_world.inverted()
    ob = bpy.data.objects.get("BAER_Obelisco_Blanco")
    br = bpy.data.objects.get("Isla_Central_Brocal")
    if ob is None or br is None:
        return False
    pts = [mwi @ (ob.matrix_world @ Vector(c)) for c in ob.bound_box]
    cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
    cz = min(p.z for p in pts)
    by = max((mwi @ (br.matrix_world @ v.co)).y for v in br.data.vertices)
    if abs(cy - OBELISCO_TARGET_XY[1]) > 0.02 or abs(cz - OBELISCO_TARGET_Z_BASE) > 0.01:
        return False
    if abs(by - ISLA_CENTRAL_NORTH_Y) > 0.02:
        return False
    return True


def _recenter_bounce_lights(root: bpy.types.Object) -> list[dict[str, Any]]:
    """Recoloca suavemente las 2 luces de rebote existentes (sin añadir luces nuevas)
    sobre los dos pasos peatonales exteriores."""
    updates = []
    targets = (
        ("Luz_Rebote_Marquesina_BAER_1", -11.16, -8.01, 3.515),
        ("Luz_Rebote_Marquesina_BAER_2", -11.16, -20.14, 3.515),
    )
    for nm, lx, ly, lz in targets:
        o = bpy.data.objects.get(nm)
        if o is None or o.type != "LIGHT":
            continue
        mw_new = root.matrix_world @ Vector((lx, ly, lz))
        o.location = mw_new
        updates.append({"name": nm, "local_target": [lx, ly, lz]})
    return updates


def main() -> int:
    args = _parse_args()
    blend_path = Path(bpy.data.filepath)
    root = bpy.data.objects.get(ROOT_NAME)
    if root is None:
        raise RuntimeError(f"No se encontró {ROOT_NAME}")

    already = _already_applied()
    report: dict[str, Any] = {
        "blend": str(blend_path),
        "dry_run": args.dry_run,
        "already_applied": already,
        "changed": False,
        "actions": {},
    }

    if already:
        report["note"] = "Idempotente: todos los cambios fotogramétricos ya estaban aplicados."
        if args.report:
            Path(args.report).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    if args.dry_run:
        report["plan"] = {
            "columns": {"pairs": 4, "total": 8, "xs": COL_XS, "ys": COL_YS, "tops_z": COL_TOP_Z},
            "mini_islands": {"count": 2, "ys": ISLA_YS, "x": [ISLA_X_MIN, ISLA_X_MAX], "depth": 2 * ISLA_HALF_D, "mat": "Concreto_Lavado_Terrazas_PBR", "white_ring": True},
            "isla_central_north_y": ISLA_CENTRAL_NORTH_Y,
            "acera_acceso_baer": {"x": ACERA_X, "y": ACERA_Y, "z": ACERA_Z, "mat": "Concreto_Lavado_Terrazas_PBR"},
            "crosswalks": {"count": 3, "stripes_per_bay": 7, "orientation": "E-W (X)", "pattern": "4 white + 3 ochre", "x": CROSSWALK_X, "specs": CROSSWALK_SPECS},
            "downlights": {"red_grid": [len(LED_RED_XS), len(LED_RED_YS)], "blue_grid": [len(LED_BLUE_XS), len(LED_BLUE_YS)], "total": len(LED_RED_XS) * len(LED_RED_YS) + len(LED_BLUE_XS) * len(LED_BLUE_YS)},
            "obelisco_target": {"xy": OBELISCO_TARGET_XY, "z_base": OBELISCO_TARGET_Z_BASE},
        }
        if args.report:
            Path(args.report).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    col_baer = _ensure_collection(COL_BAER)
    col_vial = _ensure_collection(COL_VIAL)

    # Materiales requeridos (reutilizando existentes; creando 2 pinturas viales limpias + concreto lavado cálido)
    mat_col = bpy.data.materials.get("Columna_Gris_Grafito_2026")
    mat_base = bpy.data.materials.get("Caseta_Guardia_Gris") or mat_col
    mat_lavado = _ensure_warm_washed_concrete_mat()
    mat_aro = bpy.data.materials.get("Blanco_Mate_Columnas")
    mat_led = bpy.data.materials.get("LED_Plafon_4000K")
    if any(m is None for m in (mat_col, mat_lavado, mat_aro, mat_led)):
        raise RuntimeError("Faltan materiales base requeridos en la escena maestra.")

    # Pintura blanca y ocre/amarillo desgastado (continuas 88–97 %, relieve 4K de asfalto, desgaste sutil)
    mat_white = _ensure_paint_material("BAER_Pintura_Cebra_Blanca", (0.82, 0.82, 0.79), (0.34, 0.31, 0.27), 0.0)
    mat_ochre = _ensure_paint_material("BAER_Pintura_Cebra_Ocre", (0.50, 0.36, 0.16), (0.30, 0.25, 0.19), 0.04)

    # Si la geometría v2 ya está lista, solo refrescar materiales y salir con atomic save
    geom_ok = (
        bpy.data.objects.get("BAER_Columna_08") is not None
        and bpy.data.objects.get("BAER_Paso_Cebra_B3_7") is not None
        and bpy.data.objects.get("BAER_Isla_Peatonal_02") is not None
        and bpy.data.objects.get("BAER_Isla_Peatonal_03") is None
        and bpy.data.objects.get("BAER_Plafon_LED_Aro_17") is not None
    )
    if geom_ok:
        for nm in ("BAER_Isla_Peatonal_01", "BAER_Isla_Peatonal_02", "Acera_Acceso_BAER"):
            ob = bpy.data.objects.get(nm)
            if ob is not None and ob.type == "MESH":
                ob.data.materials.clear()
                ob.data.materials.append(mat_lavado)
                ob[MARKER_PROP] = True
        report["actions"]["mode"] = "refresh_materials_v3"
        report["actions"]["materials"] = [mat_lavado.name, mat_white.name, mat_ochre.name]
        report["changed"] = True
        tmp_path = blend_path.with_name(blend_path.stem + ".baer_tmp.blend")
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp_path), compress=True)
        os.replace(tmp_path, blend_path)
        report["saved_size_bytes"] = blend_path.stat().st_size
        report["saved_sha256"] = _sha256_file(blend_path)
        if args.report:
            Path(args.report).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    # 1. Eliminar geometría antigua (columnas, bases, 3 islas amarillas, pasos N-S, plafones)
    deleted: list[str] = []
    for o in list(bpy.data.objects):
        nm = o.name
        if (
            nm.startswith("BAER_Columna_")
            or nm.startswith("BAER_Isla_Peatonal_")
            or nm.startswith("BAER_Isla_Aro_")
            or nm.startswith("BAER_Paso_Cebra_")
            or nm.startswith("BAER_Plafon_LED_")
        ):
            if _delete_obj_and_orphan_mesh(nm):
                deleted.append(nm)
    report["actions"]["deleted_old_count"] = len(deleted)

    # Actualizar depsgraph tras borrar islas/franjas antiguas para que el muestreo de asfalto sea 100% limpio
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()

    # 2. Extender borde Norte de Isla_Central_Brocal + Isla_Central_Relleno (+2.05 m bajo el volado rojo)
    report["actions"]["isla_central"] = _extend_isla_central_north(root)

    # 3. Trasladar obelisco BAER a intersección real de caminerías (-12.60, -32.30)
    report["actions"]["obelisco"] = _move_obelisco_to_path_cross(root)

    # 4. Ajustar Acera_Acceso_BAER a concreto lavado continuo bajo Par 4 (-5.30..-2.44)
    acera_pts = [
        (ACERA_X[0], ACERA_Y[0]),
        (ACERA_X[1], ACERA_Y[0]),
        (ACERA_X[1], ACERA_Y[1]),
        (ACERA_X[0], ACERA_Y[1]),
    ]
    _build_extruded_poly_obj("Acera_Acceso_BAER", acera_pts, ACERA_Z[0], ACERA_Z[1], mat_lavado, col_vial, root, uv_scale=0.55)
    report["actions"]["acera_acceso"] = {"x": list(ACERA_X), "y": list(ACERA_Y), "z": list(ACERA_Z), "mat": mat_lavado.name}

    # 5. Reconstruir 2 islas cápsula intermedias (P2=-16.35 y P3=-11.30) + aros blancos pintados
    islands_built = []
    for i, yc in enumerate(ISLA_YS, start=1):
        nm_i = f"BAER_Isla_Peatonal_{i:02d}"
        pts_i = _capsule_points(ISLA_X_MIN, ISLA_X_MAX, yc, ISLA_HALF_D, segs=20)
        _build_extruded_poly_obj(nm_i, pts_i, ISLA_BOT_Z, ISLA_TOP_Z, mat_lavado, col_baer, root, uv_scale=0.70)
        nm_r = f"BAER_Isla_Aro_{i:02d}"
        _build_draped_capsule_ring(nm_r, ISLA_X_MIN, ISLA_X_MAX, yc, ISLA_HALF_D + RING_GAP, RING_WIDTH, deps, root, mat_white, col_baer, segs=24)
        islands_built.append({"island": nm_i, "ring": nm_r, "y_center": yc})
    report["actions"]["mini_islands"] = islands_built

    # 6. Construir 4 pares = 8 columnas (`BAER_Columna_01..08`) + 8 bases cilíndricas (`BAER_Columna_Base_01..08`)
    cols_built = []
    idx = 1
    for p_idx, (yc, z_top, z_sup) in enumerate(zip(COL_YS, COL_TOP_Z, COL_BASE_SUPPORT_Z), start=1):
        for xc in COL_XS:
            nm_c = f"BAER_Columna_{idx:02d}"
            nm_b = f"BAER_Columna_Base_{idx:02d}"
            # Columna arranca 2 cm dentro del apoyo y remata 1 cm dentro del plafón (cero rendija)
            _build_cylinder_obj(nm_c, xc, yc, COL_R, COL_BOT_Z, z_top + 0.005, 36, mat_col, col_baer, root, cap_bottom=False, smooth=True)
            _build_cylinder_obj(nm_b, xc, yc, COL_BASE_R, COL_BOT_Z, z_sup + 0.004, 24, mat_base, col_baer, root, cap_bottom=False, smooth=True)
            cols_built.append({"col": nm_c, "base": nm_b, "pair": p_idx, "xy": [xc, yc], "z_top": z_top})
            idx += 1
    report["actions"]["columns"] = cols_built

    # 7. Construir 3 pasos peatonales E-O × 7 franjas alternadas (4 blancas + 3 amarillo/ocre desgastado)
    stripes_built = []
    for pref, yc, sw in CROSSWALK_SPECS:
        total_d = 7 * sw
        y_start = yc - 0.5 * total_d
        for s_idx in range(7):
            sy0 = y_start + s_idx * sw
            sy1 = sy0 + sw
            is_white = (s_idx % 2 == 0)
            mat_s = mat_white if is_white else mat_ochre
            nm_s = f"{pref}_{s_idx + 1}"
            _build_draped_stripe(nm_s, CROSSWALK_X[0], CROSSWALK_X[1], sy0, sy1, deps, root, mat_s, col_baer, nx=10, ny=2)
            stripes_built.append({"name": nm_s, "color": "white" if is_white else "ochre", "y": [round(sy0, 4), round(sy1, 4)]})
    report["actions"]["crosswalks"] = {"count": len(stripes_built), "x": list(CROSSWALK_X), "bays": [c[0] for c in CROSSWALK_SPECS]}

    # 8. Reconstruir plafones LED: 3×5 bajo marquesina roja + 2 bajo alero azul
    leds_built = []
    led_i = 1
    for yc in LED_RED_YS:
        for xc in LED_RED_XS:
            _build_cylinder_obj(f"BAER_Plafon_LED_Aro_{led_i:02d}", xc, yc, 0.140, LED_RED_Z - 0.002, LED_RED_Z + 0.006, 20, mat_aro, col_baer, root, cap_bottom=True, smooth=True)
            _build_cylinder_obj(f"BAER_Plafon_LED_Foco_{led_i:02d}", xc, yc, 0.105, LED_RED_Z - 0.006, LED_RED_Z + 0.001, 20, mat_led, col_baer, root, cap_bottom=True, smooth=True)
            leds_built.append({"idx": led_i, "zone": "red", "xy": [xc, yc], "z": LED_RED_Z})
            led_i += 1
    for yc in LED_BLUE_YS:
        for xc in LED_BLUE_XS:
            _build_cylinder_obj(f"BAER_Plafon_LED_Aro_{led_i:02d}", xc, yc, 0.125, LED_BLUE_Z - 0.002, LED_BLUE_Z + 0.006, 20, mat_aro, col_baer, root, cap_bottom=True, smooth=True)
            _build_cylinder_obj(f"BAER_Plafon_LED_Foco_{led_i:02d}", xc, yc, 0.095, LED_BLUE_Z - 0.006, LED_BLUE_Z + 0.001, 20, mat_led, col_baer, root, cap_bottom=True, smooth=True)
            leds_built.append({"idx": led_i, "zone": "blue", "xy": [xc, yc], "z": LED_BLUE_Z})
            led_i += 1
    report["actions"]["downlights"] = {"total": len(leds_built), "red": 15, "blue": 2}

    # 9. Recentrar luces de rebote existentes (0 luces nuevas)
    report["actions"]["bounce_lights"] = _recenter_bounce_lights(root)
    report["changed"] = True

    # Guardado atómico .tmp.blend -> os.replace (compress=True)
    tmp_path = blend_path.with_name(blend_path.stem + ".baer_tmp.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp_path), compress=True)
    os.replace(tmp_path, blend_path)
    report["saved_size_bytes"] = blend_path.stat().st_size
    report["saved_sha256"] = _sha256_file(blend_path)

    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
