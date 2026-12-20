"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_pasillo_ab.py

Reconstrucción arquitectónica y fotogramétrica de Planta Alta Ala PA1 — Pasillo AB
(`m1_wing="PA1"`, `m1_room="pasillo_ab"`), distribuidor central entre Aula Alfa
y Aula Bravo a partir del Banco de Fotos real (`09_pasillo_alfa_bravo.jpeg`,
`06_aula_alfa_1.jpeg`) y `planta_alta_colab.blend`.
"""
from __future__ import annotations

import math
from typing import Any

import bmesh
import bpy

from .photogrammetry_base import (
    PAAssetLibrary,
    add_box,
    add_ceiling_light,
    add_cyl,
    add_door_assembly,
    add_modular_ceiling,
    add_pleated_curtain,
    add_wall_with_openings,
    check_room_aabb_collisions,
    clone_obj_to_room,
    place_real_asset_mesh,
    spawn_tpl,
    tag_obj,
)

WING = "PA1"
ROOM = "pasillo_ab"

# Cotas exactas de la cavidad interior PA1 / Pasillo AB (2.16 x 3.36 x 2.50 m)
X_WEST_PART = -14.34
X_EAST_PART = -12.10
X_IN_WEST = -14.30
X_IN_EAST = -12.14
Y_SOUTH = -1.26
Y_NORTH = 2.10
Z_FLOOR = 4.462
Z_CEIL = 6.962


def _recalc_mesh_normals(obj: bpy.types.Object | None) -> None:
    """Recalcula normales exteriores tras hornear mallas con determinante negativo."""
    if obj is None or obj.type != "MESH" or obj.data is None or len(obj.data.polygons) == 0:
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def _add_window_reveal(
    col_pa: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    z0: float,
    z1: float,
    mat_wall: bpy.types.Material,
) -> list[bpy.types.Object]:
    """Derrames perimetrales blancos Y[-1.36, -1.26] alrededor de Win3 sin estuco azul."""
    rt = 0.024
    y0, y1 = -1.36, -1.26
    objs: list[bpy.types.Object] = []
    objs.append(add_box(col_pa, f"{name}_Sill", (x0, x1, y0, y1, z0, z0 + rt), mat_wall, WING, ROOM, "lining_wall"))
    objs.append(add_box(col_pa, f"{name}_Head", (x0, x1, y0, y1, z1 - rt, z1), mat_wall, WING, ROOM, "lining_wall"))
    objs.append(add_box(col_pa, f"{name}_JambO", (x0, x0 + rt, y0, y1, z0 + rt, z1 - rt), mat_wall, WING, ROOM, "lining_wall"))
    objs.append(add_box(col_pa, f"{name}_JambE", (x1 - rt, x1, y0, y1, z0 + rt, z1 - rt), mat_wall, WING, ROOM, "lining_wall"))
    return objs


def _add_door_sign_plaque(
    col_pa: bpy.types.Collection,
    name: str,
    mat_name: str,
    fallback_mat: bpy.types.Material,
    pivot: tuple[float, float, float],
    rz: float,
    local_face: str,
    u_range: tuple[float, float],
    z_range: tuple[float, float],
    collision_group: str,
) -> bpy.types.Object:
    """Crea cartel adhesivo institucional en la hoja de puerta manteniendo UV 1:1."""
    mat_sign = bpy.data.materials.get(mat_name) or fallback_mat
    u0, u1 = u_range
    z0, z1 = z_range
    bm = bmesh.new()

    if local_face == "+Y":
        y0, y1 = 0.0212, 0.0242
        # Mirando desde +X/+Y hacia -Y: izquierda=+X (u1), derecha=-X (u0)
        v_bl_f = bm.verts.new((u1, y1, z0))
        v_br_f = bm.verts.new((u0, y1, z0))
        v_tr_f = bm.verts.new((u0, y1, z1))
        v_tl_f = bm.verts.new((u1, y1, z1))
        v_bl_b = bm.verts.new((u1, y0, z0))
        v_br_b = bm.verts.new((u0, y0, z0))
        v_tr_b = bm.verts.new((u0, y0, z1))
        v_tl_b = bm.verts.new((u1, y0, z1))
    elif local_face == "+X":
        x0, x1 = 0.0212, 0.0242
        # Mirando desde +X hacia -X: izquierda=-Y (u0), derecha=+Y (u1)
        v_bl_f = bm.verts.new((x1, u0, z0))
        v_br_f = bm.verts.new((x1, u1, z0))
        v_tr_f = bm.verts.new((x1, u1, z1))
        v_tl_f = bm.verts.new((x1, u0, z1))
        v_bl_b = bm.verts.new((x0, u0, z0))
        v_br_b = bm.verts.new((x0, u1, z0))
        v_tr_b = bm.verts.new((x0, u1, z1))
        v_tl_b = bm.verts.new((x0, u0, z1))
    else:
        # local_face == "-X": mirando desde -X hacia +X: izquierda=+Y (u1), derecha=-Y (u0)
        x0, x1 = -0.0242, -0.0212
        v_bl_f = bm.verts.new((x0, u1, z0))
        v_br_f = bm.verts.new((x0, u0, z0))
        v_tr_f = bm.verts.new((x0, u0, z1))
        v_tl_f = bm.verts.new((x0, u1, z1))
        v_bl_b = bm.verts.new((x1, u1, z0))
        v_br_b = bm.verts.new((x1, u0, z0))
        v_tr_b = bm.verts.new((x1, u0, z1))
        v_tl_b = bm.verts.new((x1, u1, z1))

    f_front = bm.faces.new((v_bl_f, v_br_f, v_tr_f, v_tl_f))
    bm.faces.new((v_br_b, v_bl_b, v_tl_b, v_tr_b))
    bm.faces.new((v_bl_b, v_bl_f, v_tl_f, v_tl_b))
    bm.faces.new((v_br_f, v_br_b, v_tr_b, v_tr_f))
    bm.faces.new((v_tl_f, v_tr_f, v_tr_b, v_tl_b))
    bm.faces.new((v_bl_b, v_br_b, v_br_f, v_bl_f))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    uv_layer = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        if face == f_front:
            for loop, uv in zip(face.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
                loop[uv_layer].uv = uv
        else:
            for loop in face.loops:
                loop[uv_layer].uv = (0.0, 0.0)

    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_sign)

    ob = bpy.data.objects.new(name, me)
    ob.location = pivot
    ob.rotation_euler = (0.0, 0.0, rz)
    col_pa.objects.link(ob)
    return tag_obj(ob, WING, ROOM, "door", collision_group=collision_group)


def _build_west_partition(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
) -> list[bpy.types.Object]:
    """Tabique modular crema-aluminio Oeste (X=-14.34) entre Alfa y Pasillo AB."""
    created: list[bpy.types.Object] = []
    mat_crema = lib.mats["tabique_crema"]
    mat_alu = lib.mats["alu_silver"]
    mat_glass = lib.mats["vidrio_claro"]
    mat_bb = lib.mats["baseboard_black"]

    # Puerta crema hacia Aula Alfa en Y[1.15, 2.00], abriendo -X hacia Alfa (55 deg)
    created.extend(
        add_door_assembly(
            col_pa,
            "PasAB_Puerta_Alfa",
            axis="X",
            fixed_coord=X_WEST_PART,
            hinge_pos=2.00,
            width=0.85,
            z0=Z_FLOOR,
            z1=6.53,
            open_deg=55.0,
            swing_sign=1,
            dir_sign=-1,
            mat_leaf=lib.mats["door_crema"],
            mat_frame=mat_alu,
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )
    created.append(
        _add_door_sign_plaque(
            col_pa,
            "PasAB_Puerta_Alfa_Cartel",
            "Mat_CartelPuerta_Alfa",
            lib.mats["pvc_white"],
            pivot=(X_WEST_PART, 1.97, Z_FLOOR + 0.005),
            rz=-math.radians(55.0),
            local_face="+X",
            u_range=(-0.525, -0.265),
            z_range=(1.445, 1.625),
            collision_group="PasAB_Puerta_Alfa_Leaf",
        )
    )

    # Paneles inferiores opacos crema (X[-14.37, -14.31], Z[4.462, 5.44])
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_O_PanelInf_S",
            (-14.37, -14.31, -1.30, 1.15, Z_FLOOR, 5.44),
            mat_crema,
            WING,
            ROOM,
            "lining_wall",
            uv_tile=0.80,
        )
    )
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_O_PanelInf_N",
            (-14.37, -14.31, 2.00, 2.13, Z_FLOOR, 5.44),
            mat_crema,
            WING,
            ROOM,
            "lining_wall",
            uv_tile=0.80,
        )
    )

    # Rodapiés negros en AMBOS lados (Alfa -X y Pasillo AB +X), respetando rodapiés N/S
    bb_z1 = Z_FLOOR + 0.10
    for side_tag, bx0, bx1 in (("Alfa", -14.385, -14.37), ("PasAB", -14.31, -14.295)):
        created.append(
            add_box(
                col_pa,
                f"PasAB_Tabique_O_Rod_{side_tag}_S",
                (bx0, bx1, -1.245, 1.15, Z_FLOOR, bb_z1),
                mat_bb,
                WING,
                ROOM,
                "baseboard",
            )
        )
        created.append(
            add_box(
                col_pa,
                f"PasAB_Tabique_O_Rod_{side_tag}_N",
                (bx0, bx1, 2.00, 2.085, Z_FLOOR, bb_z1),
                mat_bb,
                WING,
                ROOM,
                "baseboard",
            )
        )

    # Dintel superior crema sobre travesaño (Z[6.56, 6.93], Y[-1.30, 2.13])
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_O_PanelSup",
            (-14.37, -14.31, -1.30, 2.13, 6.56, 6.93),
            mat_crema,
            WING,
            ROOM,
            "lining_wall",
            uv_tile=0.80,
        )
    )

    # Montantes verticales de aluminio (X[-14.38, -14.30], Z[4.462, 6.962])
    mullion_spans_y = (
        ("P1", -1.28, -1.24),
        ("P2", -0.47, -0.43),
        ("P3", 0.33, 0.37),
        ("P4", 1.11, 1.15),
        ("P5", 2.00, 2.04),
        ("P6", 2.06, 2.10),
    )
    for tag, my0, my1 in mullion_spans_y:
        created.append(
            add_box(
                col_pa,
                f"PasAB_Tabique_O_Post_{tag}",
                (-14.38, -14.30, my0, my1, Z_FLOOR, Z_CEIL),
                mat_alu,
                WING,
                ROOM,
                "lining_wall",
            )
        )

    # Rieles horizontales de aluminio
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_O_RailSil",
            (-14.38, -14.30, -1.24, 1.11, 5.44, 5.48),
            mat_alu,
            WING,
            ROOM,
            "lining_wall",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_O_RailHdr",
            (-14.38, -14.30, -1.26, 2.10, 6.53, 6.56),
            mat_alu,
            WING,
            ROOM,
            "lining_wall",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_O_RailTop",
            (-14.38, -14.30, -1.26, 2.10, 6.93, Z_CEIL),
            mat_alu,
            WING,
            ROOM,
            "lining_wall",
        )
    )

    # 3 paños de vidrio claro entre montantes (Z[5.48, 6.53])
    for idx_g, (gy0, gy1) in enumerate(((-1.24, -0.47), (-0.43, 0.33), (0.37, 1.11)), start=1):
        created.append(
            add_box(
                col_pa,
                f"PasAB_Tabique_O_Vidrio_{idx_g}",
                (-14.348, -14.332, gy0, gy1, 5.48, 6.53),
                mat_glass,
                WING,
                ROOM,
                "lining_wall",
            )
        )

    return created


def _build_east_partition(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
) -> list[bpy.types.Object]:
    """Tabique modular crema-aluminio Este (X=-12.10) entre Pasillo AB y Bravo."""
    created: list[bpy.types.Object] = []
    mat_crema = lib.mats["tabique_crema"]
    mat_alu = lib.mats["alu_silver"]
    mat_glass = lib.mats["vidrio_claro"]
    mat_bb = lib.mats["baseboard_black"]

    # Puerta crema hacia Aula Bravo en Y[-0.20, 0.65], bisagra Sur (-0.20),
    # abriendo +X hacia zona SO despejada de Bravo (swing_sign=-1, dir_sign=1 -> rz=-55 deg)
    created.extend(
        add_door_assembly(
            col_pa,
            "PasAB_Puerta_Bravo",
            axis="X",
            fixed_coord=X_EAST_PART,
            hinge_pos=-0.20,
            width=0.85,
            z0=Z_FLOOR,
            z1=6.53,
            open_deg=55.0,
            swing_sign=-1,
            dir_sign=1,
            mat_leaf=lib.mats["door_crema"],
            mat_frame=mat_alu,
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )
    created.append(
        _add_door_sign_plaque(
            col_pa,
            "PasAB_Puerta_Bravo_Cartel",
            "Mat_CartelPuerta_Bravo",
            lib.mats["pvc_white"],
            pivot=(X_EAST_PART, -0.17, Z_FLOOR + 0.005),
            rz=-math.radians(55.0),
            local_face="-X",
            u_range=(0.265, 0.525),
            z_range=(1.445, 1.625),
            collision_group="PasAB_Puerta_Bravo_Leaf",
        )
    )

    # Paneles inferiores opacos crema (X[-12.13, -12.07], Z[4.462, 5.44])
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_E_PanelInf_S",
            (-12.13, -12.07, -1.30, -0.20, Z_FLOOR, 5.44),
            mat_crema,
            WING,
            ROOM,
            "lining_wall",
            uv_tile=0.80,
        )
    )
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_E_PanelInf_N",
            (-12.13, -12.07, 0.65, 2.13, Z_FLOOR, 5.44),
            mat_crema,
            WING,
            ROOM,
            "lining_wall",
            uv_tile=0.80,
        )
    )

    # Rodapiés negros en AMBOS lados (Pasillo AB -X y Bravo +X), respetando rodapiés N/S
    bb_z1 = Z_FLOOR + 0.10
    for side_tag, bx0, bx1 in (("PasAB", -12.145, -12.13), ("Bravo", -12.07, -12.055)):
        created.append(
            add_box(
                col_pa,
                f"PasAB_Tabique_E_Rod_{side_tag}_S",
                (bx0, bx1, -1.245, -0.20, Z_FLOOR, bb_z1),
                mat_bb,
                WING,
                ROOM,
                "baseboard",
            )
        )
        created.append(
            add_box(
                col_pa,
                f"PasAB_Tabique_E_Rod_{side_tag}_N",
                (bx0, bx1, 0.65, 2.085, Z_FLOOR, bb_z1),
                mat_bb,
                WING,
                ROOM,
                "baseboard",
            )
        )

    # Dintel superior crema sobre travesaño (Z[6.56, 6.93], Y[-1.30, 2.13])
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_E_PanelSup",
            (-12.13, -12.07, -1.30, 2.13, 6.56, 6.93),
            mat_crema,
            WING,
            ROOM,
            "lining_wall",
            uv_tile=0.80,
        )
    )

    # Montantes verticales de aluminio (Y=-1.26, -0.20, 0.65, 1.38, 2.10)
    mullion_spans_y = (
        ("P1", -1.28, -1.24),
        ("P2", -0.24, -0.20),
        ("P3", 0.65, 0.69),
        ("P4", 1.36, 1.40),
        ("P5", 2.06, 2.10),
    )
    for tag, my0, my1 in mullion_spans_y:
        created.append(
            add_box(
                col_pa,
                f"PasAB_Tabique_E_Post_{tag}",
                (-12.14, -12.06, my0, my1, Z_FLOOR, Z_CEIL),
                mat_alu,
                WING,
                ROOM,
                "lining_wall",
            )
        )

    # Rieles horizontales de aluminio
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_E_RailSilS",
            (-12.14, -12.06, -1.24, -0.24, 5.44, 5.48),
            mat_alu,
            WING,
            ROOM,
            "lining_wall",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_E_RailSilN",
            (-12.14, -12.06, 0.69, 2.06, 5.44, 5.48),
            mat_alu,
            WING,
            ROOM,
            "lining_wall",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_E_RailHdr",
            (-12.14, -12.06, -1.26, 2.10, 6.53, 6.56),
            mat_alu,
            WING,
            ROOM,
            "lining_wall",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PasAB_Tabique_E_RailTop",
            (-12.14, -12.06, -1.26, 2.10, 6.93, Z_CEIL),
            mat_alu,
            WING,
            ROOM,
            "lining_wall",
        )
    )

    # 3 paños de vidrio claro (Z[5.48, 6.53])
    for idx_g, (gy0, gy1) in enumerate(((-1.24, -0.24), (0.69, 1.36), (1.40, 2.06)), start=1):
        created.append(
            add_box(
                col_pa,
                f"PasAB_Tabique_E_Vidrio_{idx_g}",
                (-12.108, -12.092, gy0, gy1, 5.48, 6.53),
                mat_glass,
                WING,
                ROOM,
                "lining_wall",
            )
        )

    return created


def build_pasillo_ab(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    stats: dict[str, Any],
) -> dict[str, Any]:
    """Construye Pasillo AB (PA1) completo, cerrado, fiel a las fotos y sin colisiones."""
    created: list[bpy.types.Object] = []

    mat_wall = lib.mats["wall_white"]
    mat_bb = lib.mats["baseboard_black"]
    mat_floor = lib.mats["floor_ceramica"]
    mat_ceil_tile = lib.mats["ceiling_tile"]
    mat_ceil_grid = lib.mats["ceiling_grid"]

    # 1. Piso cerámica beige 45x45
    created.append(
        add_box(
            col_pa,
            "PasAB_Piso",
            (X_WEST_PART, X_EAST_PART, -1.32, 2.13, 4.440, Z_FLOOR),
            mat_floor,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )

    # 2. Techo modular acústico 0.60x1.20 + 2 luminarias lineales N-S centradas
    created.extend(
        add_modular_ceiling(
            col_pa,
            "Techo_PasAB",
            -14.30,
            -12.14,
            -1.32,
            2.13,
            Z_CEIL,
            mat_ceil_tile,
            mat_ceil_grid,
            WING,
            ROOM,
            tile_x=0.60,
            tile_y=1.20,
        )
    )
    for idx_l, ly in enumerate((-0.10, 1.25), start=1):
        created.extend(
            add_ceiling_light(
                col_pa,
                f"Panel_L_PasAB_{idx_l}",
                (-13.22, ly, Z_CEIL),
                style="linear",
                sx=1.20,
                sy=0.14,
                energy=95.0,
                lib=lib,
                wing=WING,
                room=ROOM,
                warm=False,
                rot_z=0.5 * math.pi,
            )
        )

    # 3. Muros Norte y Sur (pintura blanca + rodapié negro) + puerta acceso Norte + derrame Win3
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PasAB_Muro_Norte",
            axis="Y",
            fixed_coord=2.13,
            thickness=0.06,
            s0=-14.38,
            s1=-12.06,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[{"s0": -13.45, "s1": -12.45, "z0": Z_FLOOR, "z1": 6.55, "tag": "AccesoAB", "skip_baseboard": True}],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )
    # Sellado de holgura perimetral entre vano AccesoAB [-13.45..-12.45, Z..6.55] y marco [-13.42..-12.48, Z..6.53]
    created.append(add_box(col_pa, "PasAB_AccesoAB_Tapajunta_O", (-13.45, -13.42, 2.095, 2.165, Z_FLOOR, 6.55), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "PasAB_AccesoAB_Tapajunta_E", (-12.48, -12.45, 2.095, 2.165, Z_FLOOR, 6.55), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "PasAB_AccesoAB_Tapajunta_T", (-13.42, -12.48, 2.095, 2.165, 6.53, 6.55), mat_wall, WING, ROOM, "lining_wall"))

    # Puerta mármol Carrara acceso Norte abriendo -Y hacia interior de Pasillo AB (80 deg)
    # dejando despejado X=-12.95 para raycast V06 INT3B_to_PA1_Alfa
    created.extend(
        add_door_assembly(
            col_pa,
            "PasAB_Puerta_AccesoAB",
            axis="Y",
            fixed_coord=2.13,
            hinge_pos=-13.42,
            width=0.94,
            z0=Z_FLOOR,
            z1=6.53,
            open_deg=80.0,
            swing_sign=1,
            dir_sign=1,
            mat_leaf=lib.mats["door_marmol"],
            mat_frame=lib.mats["alu_silver"],
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )
    created.append(
        _add_door_sign_plaque(
            col_pa,
            "PasAB_Puerta_AccesoAB_Cartel",
            "Mat_CartelPuerta_AccesoAB",
            lib.mats["pvc_white"],
            pivot=(-13.39, 2.13, Z_FLOOR + 0.005),
            rz=-math.radians(80.0),
            local_face="+Y",
            u_range=(0.31, 0.57),
            z_range=(1.445, 1.625),
            collision_group="PasAB_Puerta_AccesoAB_Leaf",
        )
    )

    created.extend(
        add_wall_with_openings(
            col_pa,
            "PasAB_Muro_Sur",
            axis="Y",
            fixed_coord=-1.30,
            thickness=0.08,
            s0=-14.38,
            s1=-12.06,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[{"s0": -14.15, "s1": -12.30, "z0": 5.45, "z1": 6.85, "tag": "Win3"}],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )
    created.extend(_add_window_reveal(col_pa, "PasAB_Win3_Derrame", -14.15, -12.30, 5.45, 6.85, mat_wall))

    # 4. Tabiques divisorios crema-aluminio-vidrio Oeste (Alfa) y Este (Bravo)
    created.extend(_build_west_partition(col_pa, lib))
    created.extend(_build_east_partition(col_pa, lib))

    # 5. Mobiliario y equipamiento real sin colisiones (09_pasillo_alfa_bravo.jpeg)
    # 5A. Cortina azul plisada centrada en el derrame de ventana Sur Win3 + marco perimetral aluminio
    created.extend(
        add_pleated_curtain(
            col_pa,
            "PA1_PasAB_Cortina_Sur",
            x0=-14.12,
            x1=-12.33,
            y_center=-1.290,
            z0=5.62,
            z1=6.72,
            lib=lib,
            wing=WING,
            room=ROOM,
            mat_key="cortina_azul",
            axis="Y",
        )
    )
    mat_win_fr = lib.mats["alu_silver"]
    for m_name, mb in (
        ("PA1_PasAB_WinSur_Marco_Inf", (-14.14, -12.31, -1.31, -1.27, 5.60, 5.63)),
        ("PA1_PasAB_WinSur_Marco_Sup", (-14.14, -12.31, -1.31, -1.27, 6.71, 6.74)),
        ("PA1_PasAB_WinSur_Marco_O", (-14.14, -14.11, -1.31, -1.27, 5.60, 6.74)),
        ("PA1_PasAB_WinSur_Marco_E", (-12.34, -12.31, -1.31, -1.27, 5.60, 6.74)),
    ):
        created.append(add_box(col_pa, m_name, mb, mat_win_fr, WING, ROOM, "structure"))

    # 5B. 2 Dispensadores de agua lado a lado al Sur-Oeste mirando Norte (+Y), fidelidad 1:1 con 09_pasillo_alfa_bravo.jpeg
    for idx_d, dx in enumerate((-14.08, -13.68), start=1):
        disp = spawn_tpl(
            col_pa,
            f"PA1_PasAB_Dispensador_{idx_d}",
            lib,
            "PA_Tpl_Dispensador_Agua",
            pos=(dx, -0.96, Z_FLOOR),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group=f"PasAB_Dispensador_{idx_d}",
        )
        if disp is not None:
            created.append(disp)

    # Ventilador de pedestal cromado con cabezal real BlenderKit (bk_electric_fan) mirando +Y
    mat_fan = lib.mats["pvc_white"]
    cg_fan = "PasAB_Ventilador"
    fx, fy = -13.22, -1.02
    created.append(add_cyl(col_pa, "PA1_PasAB_Vent_Base", (fx, fy, Z_FLOOR), (fx, fy, Z_FLOOR + 0.035), 0.13, mat_fan, WING, ROOM, "furniture", collision_group=cg_fan))
    created.append(add_cyl(col_pa, "PA1_PasAB_Vent_Post", (fx, fy, Z_FLOOR + 0.035), (fx, fy, 5.44), 0.014, lib.mats["alu_silver"], WING, ROOM, "furniture", collision_group=cg_fan))
    fan_head = place_real_asset_mesh(
        col_pa,
        "PA1_PasAB_Vent_Cabezal",
        "bk_electric_fan",
        (fx - 0.19, fx + 0.19, fy - 0.12, fy + 0.12, 5.44, 5.87),
        rot_euler=(0.0, 0.0, math.pi),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="uniform",
        align_z="min",
        collision_group=cg_fan,
    )
    if fan_head is not None:
        created.append(fan_head)

    # 5C. Pizarra trípode clonada de colab y posicionada al Sur-Este sin colisiones (lado izquierdo en vista hacia el Sur)
    # En colab ocupa X[-7.3657, -6.6290], Y[-7.8498, -7.3701], Z[-0.0021, 1.5400]
    trip_delta = (-12.56 - (-6.9974), -0.88 - (-7.6100), Z_FLOOR - (-0.0021))
    trip_parts = (
        "PasAB_Pizarra_Tripode",
        "PasAB_Pizarra_Tripode_FB",
        "PasAB_Pizarra_Tripode_FL",
        "PasAB_Pizarra_Tripode_FR",
        "PasAB_Pizarra_Tripode_FT",
        "PasAB_Pizarra_Tripode_Top",
        "PasAB_TripLeg_1",
        "PasAB_TripLeg_2",
        "PasAB_TripLeg_3",
    )
    for part in trip_parts:
        ob_t = clone_obj_to_room(
            col_pa,
            f"PA1_{part}",
            lib,
            part,
            wing=WING,
            room=ROOM,
            role="furniture",
            delta=trip_delta,
            collision_group="PasAB_Tripode",
        )
        if ob_t is not None:
            _recalc_mesh_normals(ob_t)
            created.append(ob_t)

    # 5D. Cartelera institucional IUAC al ras de la cara interior (-X) del tabique Este
    # En colab ocupa X[-6.6830, -6.6610], Y[-5.3440, -4.2960], Z[1.1760, 1.9040]
    cart_delta = (-12.145 - (-6.6610), 1.33 - (-4.8200), 6.00 - 1.5400)
    for suffix in ("", "_FB", "_FL", "_FR", "_FT"):
        src_c = f"PasAB_Cartelera_IUAC{suffix}"
        ob_c = clone_obj_to_room(
            col_pa,
            f"PA1_{src_c}",
            lib,
            src_c,
            wing=WING,
            room=ROOM,
            role="fixture",
            delta=cart_delta,
            collision_group="PasAB_Cartelera_IUAC",
        )
        if ob_c is not None:
            _recalc_mesh_normals(ob_c)
            created.append(ob_c)

    bpy.context.view_layer.update()
    collisions = check_room_aabb_collisions(col_pa, ROOM, margin=-0.008)
    assert not collisions, f"Colisiones detectadas en Pasillo AB: {collisions}"

    summary = {
        "wing": WING,
        "room": ROOM,
        "object_count": len(created),
        "cavity_bounds": {
            "x": [X_IN_WEST, X_IN_EAST],
            "y": [Y_SOUTH, Y_NORTH],
            "z": [Z_FLOOR, Z_CEIL],
        },
        "aabb_collisions": len(collisions),
        "collisions": collisions,
    }
    stats.setdefault("pa_rooms", {})[ROOM] = summary
    return summary
