"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_alfa.py

Reconstrucción arquitectónica y fotogramétrica de Planta Alta Ala PA1 — Aula Alfa
(`m1_wing="PA1"`, `m1_room="alfa"`), a partir del Banco de Fotos real
(`06_aula_alfa_1.jpeg`, `07_aula_alfa_2.jpeg`) y `planta_alta_colab.blend`.
"""
from __future__ import annotations

import math
from typing import Any

import bpy

from .photogrammetry_base import (
    PAAssetLibrary,
    add_box,
    add_ceiling_light,
    add_modular_ceiling,
    add_pleated_curtain,
    add_wall_with_openings,
    add_whiteboard,
    get_or_reuse_mat,
    make_pbr_mat,
    spawn_tpl,
)

WING_ID = "PA1"
ROOM_ID = "alfa"

# Cotas exactas de la cavidad interior PA1 / Aula Alfa en Fachada 360
X_WEST = -19.78
X_EAST_OPEN = -14.38
X_EAST_SEAM = -14.34
Y_SOUTH = -1.26
Y_NORTH = 2.10
Z_FLOOR = 4.462
Z_CEIL = 6.962


def _add_window_reveal(
    col_pa: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    z0: float,
    z1: float,
    mat_wall: bpy.types.Material,
) -> list[bpy.types.Object]:
    """Derrames perimetrales blancos Y[-1.36, -1.26] para ocultar el estuco azul en Win1/Win2."""
    rt = 0.024
    y0, y1 = -1.36, -1.26
    objs: list[bpy.types.Object] = []
    objs.append(add_box(col_pa, f"{name}_Sill", (x0, x1, y0, y1, z0, z0 + rt), mat_wall, WING_ID, ROOM_ID, "lining_wall"))
    objs.append(add_box(col_pa, f"{name}_Head", (x0, x1, y0, y1, z1 - rt, z1), mat_wall, WING_ID, ROOM_ID, "lining_wall"))
    objs.append(add_box(col_pa, f"{name}_JambO", (x0, x0 + rt, y0, y1, z0 + rt, z1 - rt), mat_wall, WING_ID, ROOM_ID, "lining_wall"))
    objs.append(add_box(col_pa, f"{name}_JambE", (x1 - rt, x1, y0, y1, z0 + rt, z1 - rt), mat_wall, WING_ID, ROOM_ID, "lining_wall"))
    return objs


def _add_atril(
    col_pa: bpy.types.Collection,
    mat_wood: bpy.types.Material,
    mat_metal: bpy.types.Material,
) -> list[bpy.types.Object]:
    """Construye el atril docente (`Alfa_Atril`) con 4 patas negras y tope de madera miel."""
    x0, x1 = -19.56, -19.10
    y0, y1 = 0.80, 1.32
    z0 = Z_FLOOR
    z_top_bot = 5.338
    z1 = 5.362
    lw = 0.024
    inset = 0.010

    objs: list[bpy.types.Object] = []
    legs = (
        ("SO", x0 + inset, y0 + inset),
        ("SE", x1 - inset - lw, y0 + inset),
        ("NO", x0 + inset, y1 - inset - lw),
        ("NE", x1 - inset - lw, y1 - inset - lw),
    )
    for tag, lx0, ly0 in legs:
        objs.append(
            add_box(
                col_pa,
                f"PA1_Alfa_Atril_Pata_{tag}",
                (lx0, lx0 + lw, ly0, ly0 + lw, z0, z_top_bot),
                mat_metal,
                WING_ID,
                ROOM_ID,
                "furniture",
                collision_group="PA1_Alfa_Atril",
            )
        )

    # Faldón superior perimetral metálico fino bajo el tablero
    apron_h = 0.024
    objs.append(
        add_box(
            col_pa,
            "PA1_Alfa_Atril_Fald_O",
            (x0 + inset, x0 + inset + lw, y0 + inset + lw, y1 - inset - lw, z_top_bot - apron_h, z_top_bot),
            mat_metal,
            WING_ID,
            ROOM_ID,
            "furniture",
            collision_group="PA1_Alfa_Atril",
        )
    )
    objs.append(
        add_box(
            col_pa,
            "PA1_Alfa_Atril_Fald_E",
            (x1 - inset - lw, x1 - inset, y0 + inset + lw, y1 - inset - lw, z_top_bot - apron_h, z_top_bot),
            mat_metal,
            WING_ID,
            ROOM_ID,
            "furniture",
            collision_group="PA1_Alfa_Atril",
        )
    )
    objs.append(
        add_box(
            col_pa,
            "PA1_Alfa_Atril_Fald_S",
            (x0 + inset + lw, x1 - inset - lw, y0 + inset, y0 + inset + lw, z_top_bot - apron_h, z_top_bot),
            mat_metal,
            WING_ID,
            ROOM_ID,
            "furniture",
            collision_group="PA1_Alfa_Atril",
        )
    )
    objs.append(
        add_box(
            col_pa,
            "PA1_Alfa_Atril_Fald_N",
            (x0 + inset + lw, x1 - inset - lw, y1 - inset - lw, y1 - inset, z_top_bot - apron_h, z_top_bot),
            mat_metal,
            WING_ID,
            ROOM_ID,
            "furniture",
            collision_group="PA1_Alfa_Atril",
        )
    )

    objs.append(
        add_box(
            col_pa,
            "PA1_Alfa_Atril_Top",
            (x0, x1, y0, y1, z_top_bot, z1),
            mat_wood,
            WING_ID,
            ROOM_ID,
            "furniture",
            uv_tile=0.50,
            collision_group="PA1_Alfa_Atril",
        )
    )
    return objs


def build_alfa(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    stats: dict[str, Any],
) -> dict[str, Any]:
    """Construye Aula Alfa (PA1) completa, cerrada y sin colisiones."""
    created: list[bpy.types.Object] = []

    mat_wall = lib.mats["wall_white"]
    mat_bb = lib.mats["baseboard_black"]
    mat_floor = lib.mats["floor_ceramica"]
    mat_ceil_tile = lib.mats["ceiling_tile"]
    mat_ceil_grid = lib.mats["ceiling_grid"]
    mat_metal = lib.mats["metal_black"]
    mat_wood_miel = get_or_reuse_mat(
        "PA_Madera_Pupitre_Miel",
        lambda: lib.mats["cubiculo_wood"],
    )
    mat_eraser = get_or_reuse_mat(
        ("RecP_Metal_Negro_Mate", "M1_PA_Borrador_Oscuro"),
        lambda: make_pbr_mat("M1_PA_Borrador_Oscuro", (0.08, 0.08, 0.09, 1.0), roughness=0.75),
    )

    # 1. Piso cerámica beige 45x45
    created.append(
        add_box(
            col_pa,
            "fl_pa1_alfa",
            (-19.84, -14.342, -1.32, 2.13, 4.440, Z_FLOOR),
            mat_floor,
            WING_ID,
            ROOM_ID,
            role="floor",
            uv_tile=0.45,
        )
    )

    # 2. Cielo raso modular acústico y 2 luminarias LED centradas
    # Prefijos `Techo_` y `Panel_L_` compatibles con corte cutaway_pa de qa_render_m1.py
    created.extend(
        add_modular_ceiling(
            col_pa,
            "Techo_Alfa",
            -19.84,
            -14.382,
            -1.32,
            2.13,
            Z_CEIL,
            mat_ceil_tile,
            mat_ceil_grid,
            WING_ID,
            ROOM_ID,
            tile_x=0.60,
            tile_y=1.20,
        )
    )
    for idx_l, lx in enumerate((-18.28, -15.88), start=1):
        created.extend(
            add_ceiling_light(
                col_pa,
                f"Panel_L_Alfa_{idx_l}",
                (lx, 0.42, Z_CEIL),
                style="square_surface",
                sx=0.34,
                sy=0.34,
                energy=95.0,
                lib=lib,
                wing=WING_ID,
                room=ROOM_ID,
            )
        )

    # 3. Muros interiores cerrados (Oeste, Norte, Sur con Win1/Win2 + derrames blancos)
    # Límite Este (X=-14.38) permanece abierto hacia tabique crema/vidrio de Pasillo AB en X=-14.34.
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Alfa_Muro_Oeste",
            axis="X",
            fixed_coord=-19.82,
            thickness=0.08,
            s0=-1.34,
            s1=2.16,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING_ID,
            room=ROOM_ID,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Alfa_Muro_Norte",
            axis="Y",
            fixed_coord=2.13,
            thickness=0.06,
            s0=-19.82,
            s1=-14.382,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING_ID,
            room=ROOM_ID,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )
    south_openings = [
        {"s0": -18.65, "s1": -16.80, "z0": 5.45, "z1": 6.85, "tag": "Win1"},
        {"s0": -16.40, "s1": -14.55, "z0": 5.45, "z1": 6.85, "tag": "Win2"},
    ]
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Alfa_Muro_Sur",
            axis="Y",
            fixed_coord=-1.30,
            thickness=0.08,
            s0=-19.82,
            s1=-14.382,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=south_openings,
            mat_wall=mat_wall,
            wing=WING_ID,
            room=ROOM_ID,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )
    created.extend(_add_window_reveal(col_pa, "Alfa_Win1_Derrame", -18.65, -16.80, 5.45, 6.85, mat_wall))
    created.extend(_add_window_reveal(col_pa, "Alfa_Win2_Derrame", -16.40, -14.55, 5.45, 6.85, mat_wall))

    # 4. Equipos y cortinas en fachada Sur (despejados >= 2 cm del Split AC)
    # Split AC centrado en el pilar blanco (-16.60), spans X[-17.005, -16.195], Y[-1.255, -1.027], Z[6.613, 6.927]
    split_ac = spawn_tpl(
        col_pa,
        "PA1_Alfa_SplitAC_1",
        lib,
        "PA_Tpl_Split_AC",
        pos=(-16.60, -1.255, 6.77),
        rot_z=0.0,
        wing=WING_ID,
        room=ROOM_ID,
        role="fixture",
        collision_group="PA1_Alfa_SplitAC_1",
    )
    if split_ac is not None:
        created.append(split_ac)

    # Ducto vertical del Split A/C hacia cielo raso
    created.append(
        add_box(
            col_pa,
            "PA1_Alfa_SplitAC_Duct",
            (-16.24, -16.20, -1.25, -1.21, 6.72, 6.96),
            lib.mats["pvc_white"],
            WING_ID,
            ROOM_ID,
            role="fixture",
            collision_group="PA1_Alfa_SplitAC_1",
        )
    )

    # Cortinas plisadas azules alojadas en el derrame (y_center=-1.290, cubre todo el vano sin vidrio expuesto ni tocar Split AC)
    created.extend(
        add_pleated_curtain(
            col_pa,
            "PA1_Alfa_Cortina_Sur_1",
            -18.65,
            -16.81,
            -1.290,
            5.35,
            6.83,
            lib,
            WING_ID,
            ROOM_ID,
            mat_key="cortina_azul",
            axis="Y",
        )
    )
    created.extend(
        add_pleated_curtain(
            col_pa,
            "PA1_Alfa_Cortina_Sur_2",
            -16.39,
            -14.55,
            -1.290,
            5.35,
            6.83,
            lib,
            WING_ID,
            ROOM_ID,
            mat_key="cortina_azul",
            axis="Y",
        )
    )

    # 5. Frente docente en muro Oeste (pizarra aluminio, borrador, TV pared, atril y papelera)
    created.extend(
        add_whiteboard(
            col_pa,
            "PA1_Alfa_Pizarra",
            pos=(-19.775, -0.22, 6.00),
            normal_axis="+X",
            w=1.76,
            h=1.04,
            lib=lib,
            wing=WING_ID,
            room=ROOM_ID,
            frame_kind="alu",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA1_Alfa_Pizarra_Borrador",
            (-19.742, -19.708, -0.36, -0.24, 5.480, 5.512),
            mat_eraser,
            WING_ID,
            ROOM_ID,
            role="fixture",
            collision_group="PA1_Alfa_Pizarra_Borrador",
            stack_on="PA1_Alfa_Pizarra",
        )
    )

    tv_wall = spawn_tpl(
        col_pa,
        "PA1_Alfa_TV_Pantalla",
        lib,
        "PA_Tpl_TV_Wall_BK",
        pos=(-19.775, 1.50, 6.28),
        rot_z=-0.5 * math.pi,
        wing=WING_ID,
        room=ROOM_ID,
        role="fixture",
        collision_group="PA1_Alfa_TV_Pantalla",
    )
    if tv_wall is not None:
        created.append(tv_wall)

    created.extend(_add_atril(col_pa, mat_wood_miel, mat_metal))

    papelera = spawn_tpl(
        col_pa,
        "PA1_Alfa_Papelera",
        lib,
        "PA_Tpl_Papelera_BK",
        pos=(-19.35, 1.88, Z_FLOOR),
        rot_z=0.0,
        wing=WING_ID,
        room=ROOM_ID,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="PA1_Alfa_Papelera",
    )
    if papelera is not None:
        created.append(papelera)

    # 6. 16 Pupitres estudiantiles (4 columnas X x 4 filas Y, mirando -X hacia pizarra)
    # Pitch X = 0.95 m (>= 0.90 m), pitch lateral filas 1-3 = 0.66 m (>= 0.65 m), pasillo central = 0.58 m
    x_cols = (-18.70, -17.75, -16.80, -15.85)
    y_rows = (-0.84, -0.18, 0.48, 1.66)
    grey_slots = {(1, 0), (2, 1)}  # (col_idx, row_idx): Pupitre_05 y Pupitre_10 grises
    white_slots = {(3, 0)}         # Primer pupitre delantero izquierdo blanco (foto 07)

    desk_idx = 1
    grey_count = 0
    wood_count = 0
    for c_idx, px in enumerate(x_cols):
        for r_idx, py in enumerate(y_rows):
            if (c_idx, r_idx) in white_slots:
                tpl_name = "PA_Tpl_Pupitre_white"
                grey_count += 1
            elif (c_idx, r_idx) in grey_slots:
                tpl_name = "PA_Tpl_Pupitre_grey"
                grey_count += 1
            else:
                tpl_name = "PA_Tpl_Pupitre_wood"
                wood_count += 1
            ob = spawn_tpl(
                col_pa,
                f"PA1_Alfa_Pupitre_{desk_idx:02d}",
                lib,
                tpl_name,
                pos=(px, py, Z_FLOOR),
                rot_z=0.5 * math.pi,
                wing=WING_ID,
                room=ROOM_ID,
                role="furniture",
                ground_z=Z_FLOOR,
                collision_group=f"PA1_Alfa_Pupitre_{desk_idx:02d}",
            )
            if ob is not None:
                created.append(ob)
            desk_idx += 1

    room_summary = {
        "wing": WING_ID,
        "room": ROOM_ID,
        "object_count": len(created),
        "cavity_bounds": {
            "x": [X_WEST, X_EAST_OPEN],
            "y": [Y_SOUTH, Y_NORTH],
            "z": [Z_FLOOR, Z_CEIL],
        },
        "desks": {
            "total": wood_count + grey_count,
            "wood": wood_count,
            "grey": grey_count,
            "x_cols": list(x_cols),
            "y_rows": list(y_rows),
            "pitch_x_m": 0.95,
            "lateral_pitch_rows_1_3_m": 0.66,
            "aisle_width_m": 0.58,
        },
    }
    stats.setdefault("pa_rooms", {})[ROOM_ID] = room_summary
    return room_summary
