"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_depositos.py

Reconstrucción arquitectónica y fotogramétrica 1:1 del sector PA5A — Depósito 1 (Sur)
y Depósito 2 (Norte) en coordenadas exactas del edificio integrado (Módulo M1, Planta Alta).

Referencias fotográficas reales (Banco de Fotos):
  - /tmp/pa_docx_photos/21_depositos_1.jpg (Depósito 1: zócalo cerámica blanca 20x20,
    pared superior turquesa, techo negro, parche ocre en piso, sacos de cemento, escobas,
    rollo de malla galvanizada, cuñetes negro/blanco, mangueras azules, ventana alta Este,
    pupitres apilados, manguera verde enrollada, butaca naranja/negra, 3 botellones, unidad A/C).
  - /tmp/pa_docx_photos/22_depositos_2.jpeg (Depósito 2: techo modular 0.60x1.20, muros blancos
    con rodapié negro al Oeste/Norte/Este, zócalo cerámica blanca en muro divisor Sur, armario
    doble gris carbón + maletero al Este, archivero gris alto + puerta madera apoyada al Norte,
    mini-nevera + microondas crema, cuñete blanco + tablones + caja oscura, balón naranja,
    galón blanco y caja alta de cartón al Sur).

Exclusión estricta: NO usa estantes metálicos/madera ni cajas GALLER (no existen en las fotos).
"""
from __future__ import annotations

import math
from typing import Any

import bmesh
import bpy
from mathutils import Matrix, Vector

from .photogrammetry_base import (
    PAAssetLibrary,
    add_box,
    add_ceiling_light,
    add_cyl,
    add_modular_ceiling,
    add_wall_with_openings,
    check_room_aabb_collisions,
    get_or_reuse_mat,
    make_pbr_mat,
    place_real_asset_mesh,
    spawn_tpl,
    tag_obj,
    world_bbox_room,
)

WING = "PA5A"
ROOM = "depositos"

Z_FLOOR = 4.620
Z_CEIL_DEP1 = 7.670
Z_CEIL_DEP2 = 7.100
Z_DADO = 6.100
WALL_T = 0.060


def _add_kraft_sack(
    col: bpy.types.Collection,
    name: str,
    bounds: tuple[float, float, float, float, float, float],
    mat: bpy.types.Material,
    collision_group: str,
) -> bpy.types.Object:
    """Crea un saco de cemento tipo almohada biselado dentro de `bounds`."""
    x0, x1, y0, y1, z0, z1 = bounds
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    hx, hy, hz = 0.5 * (x1 - x0), 0.5 * (y1 - y0), 0.5 * (z1 - z0)

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)

    for v in bm.verts:
        nx, ny, nz = v.co.x * 2.0, v.co.y * 2.0, v.co.z * 2.0
        bulge_xy = 1.0 - 0.14 * (nz * nz)
        pinch_z = 1.0 - 0.24 * max(0.0, nx * nx + ny * ny - 0.35)
        px = max(-1.0, min(1.0, nx * bulge_xy)) * hx
        py = max(-1.0, min(1.0, ny * bulge_xy)) * hy
        pz = max(-1.0, min(1.0, nz * max(0.55, pinch_z))) * hz
        v.co = Vector((px, py, pz))

    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)

    ob = bpy.data.objects.new(name, me)
    ob.location = (cx, cy, cz)
    col.objects.link(ob)
    return tag_obj(ob, WING, ROOM, "furniture", collision_group=collision_group)


def _add_hose_coil(
    col: bpy.types.Collection,
    name: str,
    center_xy: tuple[float, float],
    z_base: float,
    major_r: float,
    tube_r: float,
    turns: int,
    mat: bpy.types.Material,
    collision_group: str,
) -> bpy.types.Object:
    """Genera una manguera verde enrollada en anillos apilados sin salirse del bbox."""
    cx, cy = center_xy
    bm = bmesh.new()
    segs_u = 32
    segs_v = 10

    for t_idx in range(turns):
        r_ring = major_r - 0.008 * (t_idx % 2)
        zc = z_base + tube_r + t_idx * (1.85 * tube_r)
        rings: list[list[bmesh.types.BMVert]] = []
        for iu in range(segs_u):
            ang_u = (2.0 * math.pi * iu) / segs_u
            cu, su = math.cos(ang_u), math.sin(ang_u)
            loop_vs: list[bmesh.types.BMVert] = []
            for iv in range(segs_v):
                ang_v = (2.0 * math.pi * iv) / segs_v
                cv, sv = math.cos(ang_v), math.sin(ang_v)
                rr = r_ring + tube_r * cv
                vx = cx + rr * cu
                vy = cy + rr * su
                vz = zc + tube_r * sv
                loop_vs.append(bm.verts.new((vx, vy, vz)))
            rings.append(loop_vs)
        for iu in range(segs_u):
            iu_next = (iu + 1) % segs_u
            for iv in range(segs_v):
                iv_next = (iv + 1) % segs_v
                bm.faces.new(
                    (
                        rings[iu][iv],
                        rings[iu_next][iv],
                        rings[iu_next][iv_next],
                        rings[iu][iv_next],
                    )
                )

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)

    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return tag_obj(ob, WING, ROOM, "furniture", collision_group=collision_group)


def _add_conduit_arch(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y_center: float,
    z_base: float,
    z_top: float,
    tube_r: float,
    mat: bpy.types.Material,
    collision_group: str,
) -> bpy.types.Object:
    """Crea un arco tubular de manguera/conduit azul apoyado en el muro Norte."""
    cx = 0.5 * (x0 + x1)
    rx = 0.5 * (x1 - x0) - tube_r
    rz = (z_top - z_base) - tube_r
    segs_u = 24
    segs_v = 10

    bm = bmesh.new()
    rings: list[list[bmesh.types.BMVert]] = []
    for iu in range(segs_u + 1):
        theta = math.pi * (iu / segs_u)
        px = cx + rx * math.cos(theta)
        pz = z_base + rz * math.sin(theta)
        tx = -rx * math.sin(theta)
        tz = rz * math.cos(theta)
        tangent = Vector((tx, 0.0, tz)).normalized()
        normal = Vector((tangent.z, 0.0, -tangent.x)).normalized()
        binormal = Vector((0.0, 1.0, 0.0))

        loop_vs: list[bmesh.types.BMVert] = []
        for iv in range(segs_v):
            ang_v = (2.0 * math.pi * iv) / segs_v
            offset = (normal * math.cos(ang_v) + binormal * math.sin(ang_v)) * tube_r
            loop_vs.append(bm.verts.new((px + offset.x, y_center + offset.y, pz + offset.z)))
        rings.append(loop_vs)

    for iu in range(segs_u):
        for iv in range(segs_v):
            iv_next = (iv + 1) % segs_v
            bm.faces.new(
                (
                    rings[iu][iv],
                    rings[iu + 1][iv],
                    rings[iu + 1][iv_next],
                    rings[iu][iv_next],
                )
            )
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)

    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return tag_obj(ob, WING, ROOM, "fixture", collision_group=collision_group)


def _add_leaning_wood_door(
    col: bpy.types.Collection,
    name: str,
    mat_wood: bpy.types.Material,
    mat_chrome: bpy.types.Material,
    collision_group: str,
) -> list[bpy.types.Object]:
    """Puerta de madera nogal apoyada ligeramente inclinada contra muro Norte de Depósito 2."""
    created: list[bpy.types.Object] = []
    x0, x1 = -1.08, -0.72
    z0, z1 = Z_FLOOR, 6.580
    thk = 0.042
    # Base más adelantada (Y=23.160..23.202), corona apoyada cerca del muro (Y=23.188..23.230)
    y_bot_f, y_bot_b = 23.160, 23.160 + thk
    y_top_f, y_top_b = 23.230 - thk, 23.230

    bm = bmesh.new()
    v0 = bm.verts.new((x0, y_bot_f, z0))
    v1 = bm.verts.new((x1, y_bot_f, z0))
    v2 = bm.verts.new((x1, y_bot_b, z0))
    v3 = bm.verts.new((x0, y_bot_b, z0))
    v4 = bm.verts.new((x0, y_top_f, z1))
    v5 = bm.verts.new((x1, y_top_f, z1))
    v6 = bm.verts.new((x1, y_top_b, z1))
    v7 = bm.verts.new((x0, y_top_b, z1))

    bm.faces.new((v0, v3, v2, v1))
    bm.faces.new((v4, v5, v6, v7))
    bm.faces.new((v0, v1, v5, v4))
    bm.faces.new((v2, v3, v7, v6))
    bm.faces.new((v0, v4, v7, v3))
    bm.faces.new((v1, v2, v6, v5))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()

    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    me.materials.append(mat_wood)

    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    created.append(tag_obj(ob, WING, ROOM, "furniture", collision_group=collision_group))

    # Pomo metálico pequeño en cara frontal (-Y) a media altura
    created.append(
        add_cyl(
            col,
            f"{name}_Pomo",
            (-1.02, 23.150, 5.56),
            (-1.02, 23.175, 5.56),
            0.016,
            mat_chrome,
            WING,
            ROOM,
            "furniture",
            segs=12,
            collision_group=collision_group,
        )
    )
    return created


def build_depositos(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    stats: dict[str, Any],
) -> dict[str, Any]:
    """Construye Ala PA5A — Depósito 1 (Sur) y Depósito 2 (Norte) cerrados y sin colisiones."""
    created: list[bpy.types.Object] = []

    mat_floor = lib.mats["floor_ceramica"]
    mat_wall_white = lib.mats["wall_white"]
    mat_tile = lib.mats["wall_bano_tile"]
    mat_teal = lib.mats["wall_teal_dep1"]
    mat_bb = lib.mats["baseboard_black"]
    mat_ceil_dep1 = lib.mats["ceiling_black_dep1"]
    mat_ceil_tile = lib.mats["ceiling_tile"]
    mat_ceil_grid = lib.mats["ceiling_grid"]
    mat_alu = lib.mats["alu_silver"]
    mat_glass = lib.mats["vidrio_claro"]
    mat_metal = lib.mats["metal_black"]
    mat_pvc = lib.mats["pvc_white"]
    mat_wood_nogal = lib.mats["door_nogal"]
    mat_carbon = lib.mats["armario_carbon"]
    mat_sand_bag = lib.mats["sand_bag"]
    mat_green_hose = lib.mats["green_hose"]
    mat_box_brown = lib.mats["box_brown"]
    mat_chrome = lib.mats["chrome"]

    mat_ocre = get_or_reuse_mat(
        "PA_Parche_Ocre_Dep1",
        lambda: make_pbr_mat("M1_PA_Parche_Ocre_Dep1", (0.58, 0.42, 0.14, 1.0), roughness=0.42),
    )
    mat_malla = make_pbr_mat("M1_PA_Malla_Galvanizada_Fina", (0.62, 0.64, 0.66, 1.0), roughness=0.44, metallic=0.62)
    mat_conduit_azul = get_or_reuse_mat(
        "PA_Botellon_Agua_Azul",
        lambda: make_pbr_mat("M1_PA_Conduit_Azul_Dep1", (0.04, 0.28, 0.72, 1.0), roughness=0.35),
    )
    mat_abs_white = get_or_reuse_mat("PA_ABS_Blanco", lambda: mat_pvc)
    mat_tapiz_naranja = get_or_reuse_mat(
        "PA_Tapiz_Naranja_Dep1",
        lambda: make_pbr_mat("M1_PA_Tapiz_Naranja_Dep1", (0.78, 0.28, 0.05, 1.0), roughness=0.72),
    )
    mat_tela_negra = get_or_reuse_mat(
        "PA_Silla_Tela_Negra",
        lambda: make_pbr_mat("M1_PA_Silla_Tela_Negra", (0.06, 0.06, 0.07, 1.0), roughness=0.82),
    )
    mat_pupitre_grey = get_or_reuse_mat(
        "PA_Tope_Pupitre_Gris",
        lambda: make_pbr_mat("M1_PA_Tope_Pupitre_Gris", (0.68, 0.70, 0.72, 1.0), roughness=0.48),
    )
    mat_armario_gris = get_or_reuse_mat(
        "PA_Armario_Gris_Claro",
        lambda: make_pbr_mat("M1_PA_Armario_Gris_Claro", (0.56, 0.58, 0.60, 1.0), roughness=0.45, metallic=0.25),
    )
    mat_wood_miel = get_or_reuse_mat("PA_Madera_Pupitre_Miel", lambda: lib.mats["cubiculo_wood"])
    mat_wood_roble = get_or_reuse_mat("PA_Madera_Escritorio_Charlie", lambda: lib.mats["cubiculo_wood"])

    # =======================================================================
    # 1. DEPÓSITO 1 (SUR): X[-3.62, +0.04], Y[19.34, 21.18], Z[4.620, 7.670]
    # =======================================================================
    # 1A. Piso cerámica 45x45 cm + parche ocre
    created.append(
        add_box(
            col_pa,
            "fl_dep1",
            (-3.66, 0.08, 19.30, 21.22, 4.598, Z_FLOOR),
            mat_floor,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA5A_Dep1_Parche_Ocre",
            (-1.85, -0.35, 19.45, 20.30, 4.621, 4.624),
            mat_ocre,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )

    # 1B. Techo negro mate + 1 luminaria LED redonda (Panel_L_Dep1_1)
    created.append(
        add_box(
            col_pa,
            "Techo_Dep1",
            (-3.66, 0.08, 19.30, 21.22, Z_CEIL_DEP1, Z_CEIL_DEP1 + 0.040),
            mat_ceil_dep1,
            WING,
            ROOM,
            role="ceiling",
        )
    )
    created.extend(
        add_ceiling_light(
            col_pa,
            "Panel_L_Dep1_1",
            pos=(-1.80, 20.26, Z_CEIL_DEP1),
            style="round_surface",
            sx=0.28,
            sy=0.28,
            energy=65.0,
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )

    # 1C. Muros cerrados con zócalo cerámico blanco 20x20 (Z<=6.10) + pintura turquesa (Z[6.10, 7.670])
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA5A_Dep1_MuroO",
            axis="X",
            fixed_coord=-3.65,
            thickness=WALL_T,
            s0=19.30,
            s1=21.22,
            z0=Z_FLOOR,
            z1=Z_CEIL_DEP1,
            openings=[{"s0": 19.65, "s1": 20.55, "z0": Z_FLOOR, "z1": 6.62, "tag": "Entry", "skip_baseboard": True}],
            mat_wall=mat_teal,
            wing=WING,
            room=ROOM,
            dado_mat=mat_tile,
            dado_z=Z_DADO,
            dado_uv_tile=0.40,
        )
    )
    # Revestimiento blanco en garganta de puerta Oeste Dep1 (X[-3.680, -3.615])
    created.append(add_box(col_pa, "PA5A_Dep1_Marco_S", (-3.680, -3.615, 19.650, 19.690, Z_FLOOR, 6.620), mat_pvc, WING, ROOM, "door"))
    created.append(add_box(col_pa, "PA5A_Dep1_Marco_N", (-3.680, -3.615, 20.510, 20.550, Z_FLOOR, 6.620), mat_pvc, WING, ROOM, "door"))
    created.append(add_box(col_pa, "PA5A_Dep1_Marco_T", (-3.680, -3.615, 19.690, 20.510, 6.580, 6.620), mat_pvc, WING, ROOM, "door"))

    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA5A_Dep1_MuroS",
            axis="Y",
            fixed_coord=19.31,
            thickness=WALL_T,
            s0=-3.66,
            s1=0.08,
            z0=Z_FLOOR,
            z1=Z_CEIL_DEP1,
            openings=[],
            mat_wall=mat_teal,
            wing=WING,
            room=ROOM,
            dado_mat=mat_tile,
            dado_z=Z_DADO,
            dado_uv_tile=0.40,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA5A_Dep1_MuroN",
            axis="Y",
            fixed_coord=21.21,
            thickness=WALL_T,
            s0=-3.66,
            s1=0.08,
            z0=Z_FLOOR,
            z1=Z_CEIL_DEP1,
            openings=[],
            mat_wall=mat_teal,
            wing=WING,
            room=ROOM,
            dado_mat=mat_tile,
            dado_z=Z_DADO,
            dado_uv_tile=0.40,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA5A_Dep1_MuroE",
            axis="X",
            fixed_coord=0.07,
            thickness=WALL_T,
            s0=19.30,
            s1=21.22,
            z0=Z_FLOOR,
            z1=Z_CEIL_DEP1,
            openings=[{"s0": 19.85, "s1": 20.75, "z0": 6.35, "z1": 6.78, "tag": "WinE"}],
            mat_wall=mat_teal,
            wing=WING,
            room=ROOM,
            dado_mat=mat_tile,
            dado_z=Z_DADO,
            dado_uv_tile=0.40,
        )
    )

    # Derrames blancos X[0.04, 0.16], marco aluminio y vidrio en ventana Este Dep1
    wx0, wx1 = 0.040, 0.160
    wy0, wy1 = 19.850, 20.750
    wz0, wz1 = 6.350, 6.780
    rt = 0.025
    created.append(add_box(col_pa, "PA5A_Dep1_WinE_Derrame_Inf", (wx0, wx1, wy0, wy1, wz0, wz0 + rt), mat_wall_white, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "PA5A_Dep1_WinE_Derrame_Sup", (wx0, wx1, wy0, wy1, wz1 - rt, wz1), mat_wall_white, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "PA5A_Dep1_WinE_Derrame_S", (wx0, wx1, wy0, wy0 + rt, wz0 + rt, wz1 - rt), mat_wall_white, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "PA5A_Dep1_WinE_Derrame_N", (wx0, wx1, wy1 - rt, wy1, wz0 + rt, wz1 - rt), mat_wall_white, WING, ROOM, "lining_wall"))

    cg_win = "Dep1_Ventana_E"
    ft = 0.025
    created.append(add_box(col_pa, "PA5A_Dep1_WinE_Marco_Inf", (0.065, 0.115, wy0 + rt, wy1 - rt, wz0 + rt, wz0 + rt + ft), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "PA5A_Dep1_WinE_Marco_Sup", (0.065, 0.115, wy0 + rt, wy1 - rt, wz1 - rt - ft, wz1 - rt), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "PA5A_Dep1_WinE_Marco_S", (0.065, 0.115, wy0 + rt, wy0 + rt + ft, wz0 + rt + ft, wz1 - rt - ft), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "PA5A_Dep1_WinE_Marco_N", (0.065, 0.115, wy1 - rt - ft, wy1 - rt, wz0 + rt + ft, wz1 - rt - ft), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    for b_idx, by_c in enumerate((20.02, 20.20, 20.38, 20.56), start=1):
        created.append(add_box(col_pa, f"PA5A_Dep1_WinE_Barrote_{b_idx}", (0.052, 0.062, by_c - 0.006, by_c + 0.006, wz0 + rt, wz1 - rt), mat_metal, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "PA5A_Dep1_WinE_Vidrio", (0.085, 0.095, wy0 + rt + ft, wy1 - rt - ft, wz0 + rt + ft, wz1 - rt - ft), mat_glass, WING, ROOM, "fixture", collision_group=cg_win))

    # 1D. Mobiliario y props de Depósito 1 (21_depositos_1.jpg, 0 colisiones AABB)
    # 3 sacos kraft apilados en esquina NW cerca de la puerta (Y=21.14 muro Norte)
    created.append(_add_kraft_sack(col_pa, "PA5A_Dep1_Saco_1", (-3.40, -2.85, 20.70, 21.12, 4.620, 4.750), mat_sand_bag, "Dep1_Sacos"))
    created.append(_add_kraft_sack(col_pa, "PA5A_Dep1_Saco_2", (-3.38, -2.88, 20.68, 21.08, 4.750, 4.885), mat_sand_bag, "Dep1_Sacos"))
    created.append(_add_kraft_sack(col_pa, "PA5A_Dep1_Saco_3", (-3.36, -2.90, 20.66, 21.04, 4.885, 5.020), mat_sand_bag, "Dep1_Sacos"))

    # 2 escobas de madera apoyadas junto al muro Norte (separadas 2.7 cm en Y -> 0 colisión)
    for idx_b, (bx, by) in enumerate(((-2.55, 21.08), (-2.52, 20.94)), start=1):
        ob_b = spawn_tpl(
            col_pa,
            f"PA5A_Dep1_Escoba_{idx_b}",
            lib,
            "PA_Tpl_Escoba_Madera",
            pos=(bx, by, Z_FLOOR),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group=f"Dep1_Escoba_{idx_b}",
        )
        if ob_b is not None:
            created.append(ob_b)

    # Regleta blanca horizontal montada al borde superior del zócalo cerámico (Z=6.12)
    created.append(
        add_box(
            col_pa,
            "PA5A_Dep1_Regleta_Norte",
            (-2.20, -1.45, 21.135, 21.180, 6.110, 6.160),
            mat_abs_white,
            WING,
            ROOM,
            role="fixture",
            collision_group="Dep1_Regleta_Norte",
        )
    )

    # Rollo de malla galvanizada vertical calada (textura hexagonal transparente fiel a 21_depositos_1.jpg)
    mat_malla_hex = bpy.data.materials.get("M1_PA_Malla_Galvanizada_Calada")
    if mat_malla_hex is None:
        mat_malla_hex = bpy.data.materials.new(name="M1_PA_Malla_Galvanizada_Calada")
        mat_malla_hex.use_nodes = True
        nt_m = mat_malla_hex.node_tree
        nt_m.nodes.clear()
        out_m = nt_m.nodes.new("ShaderNodeOutputMaterial")
        bsdf_m = nt_m.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf_m.inputs["Base Color"].default_value = (0.48, 0.50, 0.52, 1.0)
        bsdf_m.inputs["Metallic"].default_value = 0.78
        bsdf_m.inputs["Roughness"].default_value = 0.34
        tc_m = nt_m.nodes.new("ShaderNodeTexCoord")
        vor_m = nt_m.nodes.new("ShaderNodeTexVoronoi")
        vor_m.feature = "DISTANCE_TO_EDGE"
        vor_m.inputs["Scale"].default_value = 26.0
        vor_m.inputs["Randomness"].default_value = 0.35
        lt_m = nt_m.nodes.new("ShaderNodeMath")
        lt_m.operation = "LESS_THAN"
        lt_m.inputs[1].default_value = 0.24
        nt_m.links.new(tc_m.outputs["Object"], vor_m.inputs["Vector"])
        nt_m.links.new(vor_m.outputs["Distance"], lt_m.inputs[0])
        nt_m.links.new(lt_m.outputs["Value"], bsdf_m.inputs["Alpha"])
        nt_m.links.new(bsdf_m.outputs["BSDF"], out_m.inputs["Surface"])

    roll_ob = add_cyl(
        col_pa,
        "PA5A_Dep1_RolloMalla",
        (-2.08, 20.96, Z_FLOOR),
        (-2.08, 20.96, 5.660),
        0.140,
        mat_malla_hex,
        WING,
        ROOM,
        role="furniture",
        segs=24,
        collision_group="Dep1_RolloMalla",
    )
    bm_roll = bmesh.new()
    bm_roll.from_mesh(roll_ob.data)
    bm_roll.faces.ensure_lookup_table()
    cap_faces = [f for f in bm_roll.faces if abs(f.normal.z) > 0.8]
    if cap_faces:
        bmesh.ops.delete(bm_roll, geom=cap_faces, context="FACES")
        bm_roll.normal_update()
        bm_roll.to_mesh(roll_ob.data)
        roll_ob.data.update()
    bm_roll.free()
    created.append(roll_ob)

    # 2 pares de cuñetes de pintura negro/blanco apilados (stack_on limpio)
    cunete_pairs = [
        ("1", -1.60, "PA_Tpl_Cunete_Negro", "PA_Tpl_Cunete_Blanco"),
        ("2", -1.25, "PA_Tpl_Cunete_Blanco", "PA_Tpl_Cunete_Negro"),
    ]
    for p_tag, cx_c, tpl_bot, tpl_top in cunete_pairs:
        grp_bot = f"Dep1_Cunete_{p_tag}_Bot"
        grp_top = f"Dep1_Cunete_{p_tag}_Top"
        ob_bot = spawn_tpl(
            col_pa,
            f"PA5A_Dep1_Cunete_{p_tag}_Bot",
            lib,
            tpl_bot,
            pos=(cx_c, 20.98, Z_FLOOR),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group=grp_bot,
        )
        if ob_bot is not None:
            created.append(ob_bot)
        ob_top = spawn_tpl(
            col_pa,
            f"PA5A_Dep1_Cunete_{p_tag}_Top",
            lib,
            tpl_top,
            pos=(cx_c, 20.98, 4.990),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=4.990,
            collision_group=grp_top,
            stack_on=grp_bot,
        )
        if ob_top is not None:
            created.append(ob_top)

    # Arcos de conduit/manguera azul junto al muro Norte detrás de los cuñetes
    created.append(
        _add_conduit_arch(
            col_pa,
            "PA5A_Dep1_Conduit_Azul_1",
            -1.80,
            -1.02,
            21.132,
            5.10,
            5.95,
            0.011,
            mat_conduit_azul,
            "Dep1_Conduit_Azules",
        )
    )
    created.append(
        _add_conduit_arch(
            col_pa,
            "PA5A_Dep1_Conduit_Azul_2",
            -1.72,
            -0.95,
            21.149,
            5.10,
            5.86,
            0.010,
            mat_conduit_azul,
            "Dep1_Conduit_Azules",
        )
    )

    # 2 pupitres reales (PA_Tpl_Pupitre_grey) apilados en esquina NE de Depósito 1
    cg_pup = "Dep1_Pupitres"
    pup_base = spawn_tpl(
        col_pa,
        "PA5A_Dep1_Pupitre_Base",
        lib,
        "PA_Tpl_Pupitre_grey",
        pos=(-0.33, 20.935, Z_FLOOR),
        rot_z=0.5 * math.pi,
        wing=WING,
        room=ROOM,
        role="furniture",
        scale=(0.70, 0.72, 0.70),
        ground_z=Z_FLOOR,
        collision_group=cg_pup,
    )
    base_max_z = Z_FLOOR + 0.56
    if pup_base is not None:
        bpy.context.view_layer.update()
        bb_b = world_bbox_room(pup_base)
        if bb_b is not None:
            bx0, bx1, by0, by1, bz0, _bz1 = bb_b
            pup_base.location.x += (-0.33) - 0.5 * (bx0 + bx1)
            pup_base.location.y += 20.935 - 0.5 * (by0 + by1)
            pup_base.location.z += Z_FLOOR - bz0
            bpy.context.view_layer.update()
            bb_b2 = world_bbox_room(pup_base)
            if bb_b2 is not None:
                base_max_z = bb_b2[5]
        created.append(pup_base)

    pup_sup = spawn_tpl(
        col_pa,
        "PA5A_Dep1_Pupitre_Sup",
        lib,
        "PA_Tpl_Pupitre_grey",
        pos=(-0.33, 20.935, base_max_z + 0.002),
        rot_z=0.5 * math.pi,
        wing=WING,
        room=ROOM,
        role="furniture",
        scale=(0.68, 0.70, 0.68),
        ground_z=base_max_z + 0.002,
        collision_group=cg_pup,
    )
    if pup_sup is not None:
        pup_sup.rotation_euler = (math.pi, 0.0, 0.5 * math.pi)
        bpy.context.view_layer.update()
        bb_s = world_bbox_room(pup_sup)
        if bb_s is not None:
            sx0, sx1, sy0, sy1, sz0, _sz1 = bb_s
            pup_sup.location.x += (-0.33) - 0.5 * (sx0 + sx1)
            pup_sup.location.y += 20.935 - 0.5 * (sy0 + sy1)
            pup_sup.location.z += (base_max_z + 0.002) - sz0
        created.append(pup_sup)

    # Rollo de manguera verde junto al pupitre apilado (despejado de pupitres, botellón y cuñetes)
    created.append(
        _add_hose_coil(
            col_pa,
            "PA5A_Dep1_Manguera_Verde",
            center_xy=(-0.92, 20.72),
            z_base=Z_FLOOR,
            major_r=0.155,
            tube_r=0.017,
            turns=4,
            mat=mat_green_hose,
            collision_group="Dep1_Manguera",
        )
    )

    # Butaca naranja/negra real (bk_waiting_armchair) contra muro Este mirando -X
    butaca_dep1 = place_real_asset_mesh(
        col_pa,
        "PA5A_Dep1_Butaca",
        "bk_waiting_armchair",
        (-0.610, -0.020, 20.080, 20.660, Z_FLOOR, 5.450),
        rot_euler=(0.0, 0.0, -0.5 * math.pi),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="uniform",
        align_z="min",
        collision_group="Dep1_Butaca",
        tint_kwargs={
            "mat_prefix": "M1_Dep1_Butaca_",
            "tint_rgba": (0.72, 0.28, 0.04, 1.0),
            "tint_mix": 0.72,
            "tint_roughness": 0.62,
        },
    )
    if butaca_dep1 is not None:
        created.append(butaca_dep1)

    # 3 botellones de agua azules
    for idx_j, (jx, jy) in enumerate(((-0.92, 19.95), (-0.60, 19.88), (-0.98, 20.32)), start=1):
        ob_j = spawn_tpl(
            col_pa,
            f"PA5A_Dep1_Botellon_{idx_j}",
            lib,
            "PA_Tpl_Botellon_Azul",
            pos=(jx, jy, Z_FLOOR),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group=f"Dep1_Botellon_{idx_j}",
        )
        if ob_j is not None:
            created.append(ob_j)

    # Unidad condensadora A/C blanca/crema en lado Sur con rejilla ranurada 6x2 en cara -X
    ac_ext = spawn_tpl(
        col_pa,
        "PA5A_Dep1_ConsolaAC",
        lib,
        "PA_Tpl_Outdoor_AC_BK",
        pos=(-1.35, 19.56, Z_FLOOR),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="Dep1_ConsolaAC",
    )
    if ac_ext is not None:
        created.append(ac_ext)
        mat_ac_crema = make_pbr_mat("M1_PA_Dep1_ConsolaAC_Crema", (0.86, 0.84, 0.78, 1.0), roughness=0.45, metallic=0.15)
        cg_ac = "Dep1_ConsolaAC"
        created.append(add_box(col_pa, "PA5A_Dep1_ConsolaAC_Tapa", (-1.808, -0.892, 19.400, 19.720, 5.381, 5.394), mat_ac_crema, WING, ROOM, "furniture", collision_group=cg_ac))
        created.append(add_box(col_pa, "PA5A_Dep1_ConsolaAC_MarcoO", (-1.815, -1.807, 19.43, 19.69, 4.74, 5.26), mat_ac_crema, WING, ROOM, "furniture", collision_group=cg_ac))
        for col_i, ys0 in enumerate((19.455, 19.575)):
            for slot_i in range(6):
                zs0 = 4.775 + slot_i * 0.078
                created.append(
                    add_box(
                        col_pa,
                        f"PA5A_Dep1_ConsolaAC_Slot_{col_i}_{slot_i}",
                        (-1.820, -1.815, ys0, ys0 + 0.090, zs0, zs0 + 0.028),
                        mat_metal,
                        WING,
                        ROOM,
                        "furniture",
                        collision_group=cg_ac,
                    )
                )

    # =======================================================================
    # 2. DEPÓSITO 2 (NORTE): X[-3.62, +0.04], Y[21.30, 23.26], Z[4.620, 7.100]
    # =======================================================================
    # 2A. Piso cerámica 45x45 cm
    created.append(
        add_box(
            col_pa,
            "fl_dep2",
            (-3.66, 0.08, 21.26, 23.30, 4.598, Z_FLOOR),
            mat_floor,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )

    # 2B. Techo modular acústico 0.60x1.20 (Z=7.100) + 1 luminaria LED redonda (Panel_L_Dep2_1)
    created.extend(
        add_modular_ceiling(
            col_pa,
            "Techo_Dep2",
            x0=-3.66,
            x1=0.08,
            y0=21.26,
            y1=23.30,
            z=Z_CEIL_DEP2,
            mat_tile=mat_ceil_tile,
            mat_grid=mat_ceil_grid,
            wing=WING,
            room=ROOM,
            tile_x=0.60,
            tile_y=1.20,
        )
    )
    created.extend(
        add_ceiling_light(
            col_pa,
            "Panel_L_Dep2_1",
            pos=(-1.80, 22.28, Z_CEIL_DEP2),
            style="round_surface",
            sx=0.28,
            sy=0.28,
            energy=65.0,
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )

    # 2C. Muros cerrados de Depósito 2
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA5A_Dep2_MuroO",
            axis="X",
            fixed_coord=-3.65,
            thickness=WALL_T,
            s0=21.26,
            s1=23.30,
            z0=Z_FLOOR,
            z1=Z_CEIL_DEP2,
            openings=[{"s0": 22.15, "s1": 23.05, "z0": Z_FLOOR, "z1": 6.62, "tag": "Entry", "skip_baseboard": True}],
            mat_wall=mat_wall_white,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )
    created.append(add_box(col_pa, "PA5A_Dep2_Marco_S", (-3.680, -3.615, 22.150, 22.190, Z_FLOOR, 6.620), mat_metal, WING, ROOM, "door"))
    created.append(add_box(col_pa, "PA5A_Dep2_Marco_N", (-3.680, -3.615, 23.010, 23.050, Z_FLOOR, 6.620), mat_metal, WING, ROOM, "door"))
    created.append(add_box(col_pa, "PA5A_Dep2_Marco_T", (-3.680, -3.615, 22.190, 23.010, 6.580, 6.620), mat_metal, WING, ROOM, "door"))

    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA5A_Dep2_MuroN",
            axis="Y",
            fixed_coord=23.29,
            thickness=WALL_T,
            s0=-3.66,
            s1=0.08,
            z0=Z_FLOOR,
            z1=Z_CEIL_DEP2,
            openings=[],
            mat_wall=mat_wall_white,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA5A_Dep2_MuroE",
            axis="X",
            fixed_coord=0.07,
            thickness=WALL_T,
            s0=21.26,
            s1=23.30,
            z0=Z_FLOOR,
            z1=Z_CEIL_DEP2,
            openings=[],
            mat_wall=mat_wall_white,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA5A_Dep2_MuroS",
            axis="Y",
            fixed_coord=21.27,
            thickness=WALL_T,
            s0=-3.66,
            s1=0.08,
            z0=Z_FLOOR,
            z1=Z_CEIL_DEP2,
            openings=[],
            mat_wall=mat_wall_white,
            wing=WING,
            room=ROOM,
            dado_mat=mat_tile,
            dado_z=Z_DADO,
            dado_uv_tile=0.40,
        )
    )

    # 2D. Mobiliario y props de Depósito 2 (22_depositos_2.jpeg, 0 colisiones AABB)
    # Armario doble gris carbón real (bk_storage_cabinet) al Este + maletero superior real apilado
    armario_dep2 = place_real_asset_mesh(
        col_pa,
        "PA5A_Dep2_Armario",
        "bk_storage_cabinet",
        (-0.535, 0.020, 21.950, 23.180, Z_FLOOR, 6.500),
        rot_euler=(0.0, 0.0, -0.5 * math.pi),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="stretch",
        align_x="max",
        align_z="min",
        collision_group="Dep2_Armario",
        tint_kwargs={
            "mat_prefix": "M1_Dep2_Armario_",
            "tint_rgba": (0.14, 0.15, 0.16, 1.0),
            "tint_mix": 0.78,
            "tint_roughness": 0.50,
        },
    )
    if armario_dep2 is not None:
        created.append(armario_dep2)

    maletero_dep2 = place_real_asset_mesh(
        col_pa,
        "PA5A_Dep2_Maletero",
        "bk_wall_cabinet",
        (-0.555, 0.020, 21.930, 23.200, 6.505, 7.060),
        rot_euler=(0.0, 0.0, -0.5 * math.pi),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="stretch",
        align_x="max",
        align_z="min",
        collision_group="Dep2_Maletero",
        stack_on="Dep2_Armario",
        tint_kwargs={
            "mat_prefix": "M1_Dep2_Maletero",
            "saturation": 0.0,
            "value_mult": 1.0,
            "tint_rgba": (0.15, 0.16, 0.17, 1.0),
            "tint_mix": 1.0,
            "blend_type": "MULTIPLY",
            "tint_roughness": 0.50,
        },
    )
    if maletero_dep2 is not None:
        created.append(maletero_dep2)

    # Gabinete metálico gris oscuro alto real (bk_storage_cabinet) en muro Norte (despeja puerta apoyada)
    archivero_dep2 = place_real_asset_mesh(
        col_pa,
        "PA5A_Dep2_Archivero_N",
        "bk_storage_cabinet",
        (-3.050, -2.400, 22.870, 23.220, Z_FLOOR, 6.460),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="stretch",
        align_y="max",
        align_z="min",
        collision_group="Dep2_Archivero_N",
        tint_kwargs={
            "mat_prefix": "M1_Dep2_ArchiveroN_",
            "tint_rgba": (0.25, 0.27, 0.30, 1.0),
            "tint_mix": 0.82,
            "tint_roughness": 0.46,
        },
    )
    if archivero_dep2 is not None:
        created.append(archivero_dep2)

    # Puerta de madera nogal apoyada en muro Norte
    created.extend(
        _add_leaning_wood_door(
            col_pa,
            "PA5A_Dep2_Puerta_Apoyada",
            mat_wood_nogal,
            mat_chrome,
            "Dep2_PuertaApoyada",
        )
    )

    # Mini-nevera blanca + microondas crema apilado encima (muro Sur)
    mini_fridge = spawn_tpl(
        col_pa,
        "PA5A_Dep2_MiniNevera",
        lib,
        "Comedor_Tpl_MiniFreezer_Vert_BK",
        pos=(-0.95, 21.33, Z_FLOOR),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="Dep2_MiniNevera",
    )
    if mini_fridge is not None:
        created.append(mini_fridge)

    microwave = spawn_tpl(
        col_pa,
        "PA5A_Dep2_Microondas",
        lib,
        "PA_Tpl_Microondas_Crema_Dep2",
        pos=(-0.95, 21.36, 5.492),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="furniture",
        ground_z=5.492,
        collision_group="Dep2_Microondas",
        stack_on="Dep2_MiniNevera",
    )
    if microwave is not None:
        created.append(microwave)

    # Cuñete blanco + tablones de madera + caja oscura apilados encima
    cunete_dep2 = spawn_tpl(
        col_pa,
        "PA5A_Dep2_Cunete_Blanco",
        lib,
        "PA_Tpl_Cunete_Blanco",
        pos=(-1.62, 21.52, Z_FLOOR),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="Dep2_Cunete",
    )
    if cunete_dep2 is not None:
        created.append(cunete_dep2)

    cg_stack = "Dep2_Cunete_Stack"
    created.append(add_box(col_pa, "PA5A_Dep2_Tablon_1", (-1.92, -1.30, 21.35, 21.73, 4.992, 5.060), mat_wood_miel, WING, ROOM, "furniture", uv_tile=0.60, collision_group=cg_stack, stack_on="Dep2_Cunete"))
    created.append(add_box(col_pa, "PA5A_Dep2_Tablon_2", (-1.90, -1.32, 21.36, 21.72, 5.060, 5.125), mat_wood_roble, WING, ROOM, "furniture", uv_tile=0.60, collision_group=cg_stack, stack_on="Dep2_Cunete"))
    caja_osc = place_real_asset_mesh(
        col_pa,
        "PA5A_Dep2_Caja_Oscura",
        "ph_cardboard_box_01",
        (-1.86, -1.36, 21.38, 21.70, 5.125, 5.380),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="stretch",
        align_z="min",
        collision_group=cg_stack,
        stack_on="Dep2_Cunete",
        tint_kwargs={
            "mat_prefix": "M1_Dep2_CajaOsc",
            "saturation": 0.08,
            "value_mult": 0.35,
            "tint_rgba": (0.14, 0.14, 0.15, 1.0),
            "tint_mix": 0.55,
        },
    )
    if caja_osc is not None:
        created.append(caja_osc)
    caja_sup = place_real_asset_mesh(
        col_pa,
        "PA5A_Dep2_Caja_Sup",
        "bk_cardboard_box_02",
        (-1.76, -1.44, 21.42, 21.64, 5.380, 5.580),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="stretch",
        align_z="min",
        collision_group=cg_stack,
        stack_on="Dep2_Cunete",
    )
    if caja_sup is not None:
        created.append(caja_sup)

    # Balón de baloncesto naranja con costuras negras procedurales
    mat_balon = bpy.data.materials.get("M1_PA_Balon_Basket_Mat")
    if mat_balon is None:
        mat_balon = bpy.data.materials.new(name="M1_PA_Balon_Basket_Mat")
        mat_balon.use_nodes = True
        nt_b = mat_balon.node_tree
        nt_b.nodes.clear()
        n_out = nt_b.nodes.new("ShaderNodeOutputMaterial")
        n_bsdf = nt_b.nodes.new("ShaderNodeBsdfPrincipled")
        n_bsdf.inputs["Roughness"].default_value = 0.58
        n_tc = nt_b.nodes.new("ShaderNodeTexCoord")
        n_sep = nt_b.nodes.new("ShaderNodeSeparateXYZ")
        nt_b.links.new(n_tc.outputs["Object"], n_sep.inputs["Vector"])
        rib_masks = []
        for ax_out in ("X", "Y", "Z"):
            n_abs = nt_b.nodes.new("ShaderNodeMath")
            n_abs.operation = "ABSOLUTE"
            nt_b.links.new(n_sep.outputs[ax_out], n_abs.inputs[0])
            n_lt = nt_b.nodes.new("ShaderNodeMath")
            n_lt.operation = "LESS_THAN"
            n_lt.inputs[1].default_value = 0.006
            nt_b.links.new(n_abs.outputs["Value"], n_lt.inputs[0])
            rib_masks.append(n_lt)
        n_max1 = nt_b.nodes.new("ShaderNodeMath")
        n_max1.operation = "MAXIMUM"
        nt_b.links.new(rib_masks[0].outputs["Value"], n_max1.inputs[0])
        nt_b.links.new(rib_masks[1].outputs["Value"], n_max1.inputs[1])
        n_max2 = nt_b.nodes.new("ShaderNodeMath")
        n_max2.operation = "MAXIMUM"
        nt_b.links.new(n_max1.outputs["Value"], n_max2.inputs[0])
        nt_b.links.new(rib_masks[2].outputs["Value"], n_max2.inputs[1])
        n_mix = nt_b.nodes.new("ShaderNodeMixRGB")
        n_mix.inputs["Color1"].default_value = (0.76, 0.24, 0.03, 1.0)
        n_mix.inputs["Color2"].default_value = (0.04, 0.04, 0.04, 1.0)
        nt_b.links.new(n_max2.outputs["Value"], n_mix.inputs["Fac"])
        nt_b.links.new(n_mix.outputs["Color"], n_bsdf.inputs["Base Color"])
        nt_b.links.new(n_bsdf.outputs["BSDF"], n_out.inputs["Surface"])

    bm_ball = bmesh.new()
    bmesh.ops.create_uvsphere(bm_ball, u_segments=24, v_segments=16, radius=0.1205)
    bmesh.ops.recalc_face_normals(bm_ball, faces=bm_ball.faces)
    me_ball = bpy.data.meshes.new("PA5A_Dep2_Balon_Basket_m")
    bm_ball.to_mesh(me_ball)
    bm_ball.free()
    for p in me_ball.polygons:
        p.use_smooth = True
    me_ball.materials.append(mat_balon)
    ob_ball = bpy.data.objects.new("PA5A_Dep2_Balon_Basket", me_ball)
    ob_ball.location = (-1.64, 21.90, Z_FLOOR + 0.1205)
    ob_ball.rotation_euler = (0.35, 0.48, 0.22)
    col_pa.objects.link(ob_ball)
    created.append(tag_obj(ob_ball, WING, ROOM, "furniture", collision_group="Dep2_Balon_Basket"))

    # Galón blanco en piso junto al muro Sur
    galon = spawn_tpl(
        col_pa,
        "PA5A_Dep2_Galon_Blanco",
        lib,
        "Serv_Tpl_gallon_cleaner",
        pos=(-2.08, 21.62, Z_FLOOR),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="Dep2_Galon_Blanco",
    )
    if galon is not None:
        created.append(galon)

    # Caja alta real de cartón corrugado (bk_cardboard_box_02) junto al muro Sur + rollo superior (22_depositos_2.jpeg)
    cg_caja_alta = "Dep2_Caja_Alta"
    caja_alta = place_real_asset_mesh(
        col_pa,
        "PA5A_Dep2_Caja_Alta",
        "bk_cardboard_box_02",
        (-2.95, -2.35, 21.34, 21.72, Z_FLOOR, 5.490),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="stretch",
        align_z="min",
        collision_group=cg_caja_alta,
    )
    if caja_alta is not None:
        created.append(caja_alta)
    created.append(
        add_cyl(
            col_pa,
            "PA5A_Dep2_Caja_Alta_Rollo",
            (-2.73, 21.53, 5.555),
            (-2.41, 21.53, 5.555),
            0.065,
            mat_pvc,
            WING,
            ROOM,
            "furniture",
            segs=24,
            collision_group=cg_caja_alta,
        )
    )

    bpy.context.view_layer.update()
    collisions = check_room_aabb_collisions(col_pa, ROOM, margin=-0.008)
    assert not collisions, f"Colisiones detectadas en Depósitos: {collisions}"

    summary = {
        "wing": WING,
        "room": ROOM,
        "objects_created": len(created),
        "dep1_bounds": [-3.62, 0.04, 19.34, 21.18, Z_FLOOR, Z_CEIL_DEP1],
        "dep2_bounds": [-3.62, 0.04, 21.30, 23.26, Z_FLOOR, Z_CEIL_DEP2],
        "outer_envelope": [-3.68, 0.16, 19.28, 23.32, 4.598, Z_CEIL_DEP1 + 0.04],
        "aabb_collisions": len(collisions),
        "collisions": collisions,
    }
    stats.setdefault("pa_rooms", {})[ROOM] = summary
    return summary
