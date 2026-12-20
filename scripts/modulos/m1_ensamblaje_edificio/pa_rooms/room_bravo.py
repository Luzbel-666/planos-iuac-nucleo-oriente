"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_bravo.py

Reconstrucción arquitectónica y fotogramétrica de Ala PA1, Aula BRAVO
(`m1_wing="PA1"`, `m1_room="bravo"`) basada en el Banco de Fotos
(`08_aula_bravo_1.jpg`, `09_pasillo_alfa_bravo.jpeg`) y la escena colab
(`planta_alta_colab.blend`) en escala exacta 1:1 y cero colisiones.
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
    place_real_asset_mesh,
    spawn_tpl,
)

WING = "PA1"
ROOM = "bravo"

Z_FLOOR = 4.462
Z_CEIL = 6.962

CAVITY_BOUNDS = (-12.06, -6.55, -1.26, 2.10, Z_FLOOR, Z_CEIL)


def build_bravo(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    stats: dict[str, Any],
) -> dict[str, Any]:
    """Construye Aula Bravo (PA1) completa sin caras azules expuestas ni colisiones."""
    created: list[bpy.types.Object] = []

    def _track(res: bpy.types.Object | list[bpy.types.Object] | None) -> None:
        if res is None:
            return
        if isinstance(res, list):
            created.extend(res)
        else:
            created.append(res)

    # 1. Piso cerámica beige 45x45 + 2 canaletas grises N-S en el piso (08_aula_bravo_1.jpg)
    _track(
        add_box(
            col_pa,
            "Bravo_Piso",
            (-12.098, -6.47, -1.32, 2.13, 4.440, Z_FLOOR),
            lib.mats["floor_ceramica"],
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )
    mat_canal_piso = make_pbr_mat(
        "M1_PA_Bravo_CanalPiso_Grey", (0.18, 0.19, 0.20, 1.0), roughness=0.64
    )
    _track(
        add_box(
            col_pa,
            "Bravo_Canal_Piso_1",
            (-10.22, -10.16, 0.12, 1.92, 4.461, 4.465),
            mat_canal_piso,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.50,
        )
    )
    _track(
        add_box(
            col_pa,
            "Bravo_Canal_Piso_2",
            (-9.52, -9.46, -1.18, 0.55, 4.461, 4.465),
            mat_canal_piso,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.50,
        )
    )

    # 2. Techo modular acústico 0.60x1.20 + 2 tubos LED lineales E-O
    _track(
        add_modular_ceiling(
            col_pa,
            "Techo_Bravo",
            x0=-12.058,
            x1=-6.47,
            y0=-1.32,
            y1=2.13,
            z=Z_CEIL,
            mat_tile=lib.mats["ceiling_tile"],
            mat_grid=lib.mats["ceiling_grid"],
            wing=WING,
            room=ROOM,
            tile_x=0.60,
            tile_y=1.20,
        )
    )
    _track(
        add_ceiling_light(
            col_pa,
            "Panel_L_Bravo_1",
            pos=(-10.30, 0.42, Z_CEIL),
            style="linear",
            sx=1.20,
            sy=0.14,
            energy=95.0,
            lib=lib,
            wing=WING,
            room=ROOM,
            warm=False,
            rot_z=0.0,
        )
    )
    _track(
        add_ceiling_light(
            col_pa,
            "Panel_L_Bravo_2",
            pos=(-7.90, 0.42, Z_CEIL),
            style="linear",
            sx=1.20,
            sy=0.14,
            energy=95.0,
            lib=lib,
            wing=WING,
            room=ROOM,
            warm=False,
            rot_z=0.0,
        )
    )

    # 3. Muros perimetrales interiores blancos + rodapié negro (límite Oeste abierto a Pasillo AB)
    _track(
        add_wall_with_openings(
            col_pa,
            "Bravo_Muro_Norte",
            axis="Y",
            fixed_coord=2.13,
            thickness=0.06,
            s0=-12.058,
            s1=-6.47,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=lib.mats["wall_white"],
            wing=WING,
            room=ROOM,
            role="lining_wall",
            baseboard_mat=lib.mats["baseboard_black"],
            baseboard_side=-1,
        )
    )
    _track(
        add_wall_with_openings(
            col_pa,
            "Bravo_Muro_Este",
            axis="X",
            fixed_coord=-6.51,
            thickness=0.08,
            s0=-1.34,
            s1=2.16,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=lib.mats["wall_white"],
            wing=WING,
            room=ROOM,
            role="lining_wall",
            baseboard_mat=lib.mats["baseboard_black"],
            baseboard_side=-1,
        )
    )
    south_openings = [
        {"s0": -11.90, "s1": -10.05, "z0": 5.45, "z1": 6.85, "tag": "Win4"},
        {"s0": -9.65, "s1": -7.80, "z0": 5.45, "z1": 6.85, "tag": "Win5"},
    ]
    _track(
        add_wall_with_openings(
            col_pa,
            "Bravo_Muro_Sur",
            axis="Y",
            fixed_coord=-1.30,
            thickness=0.08,
            s0=-12.058,
            s1=-6.47,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=south_openings,
            mat_wall=lib.mats["wall_white"],
            wing=WING,
            room=ROOM,
            role="lining_wall",
            baseboard_mat=lib.mats["baseboard_black"],
            baseboard_side=1,
        )
    )

    # Derrames perimetrales blancos Y[-1.36, -1.26] para sellar estuco azul en Win4 y Win5
    for op in south_openings:
        tag = op["tag"]
        wx0, wx1 = op["s0"], op["s1"]
        wz0, wz1 = op["z0"], op["z1"]
        jt = 0.03
        _track(add_box(col_pa, f"Bravo_Derrame_{tag}_Sill", (wx0, wx1, -1.36, -1.26, wz0, wz0 + jt), lib.mats["wall_white"], WING, ROOM, role="lining_wall"))
        _track(add_box(col_pa, f"Bravo_Derrame_{tag}_Head", (wx0, wx1, -1.36, -1.26, wz1 - jt, wz1), lib.mats["wall_white"], WING, ROOM, role="lining_wall"))
        _track(add_box(col_pa, f"Bravo_Derrame_{tag}_JambW", (wx0, wx0 + jt, -1.36, -1.26, wz0 + jt, wz1 - jt), lib.mats["wall_white"], WING, ROOM, role="lining_wall"))
        _track(add_box(col_pa, f"Bravo_Derrame_{tag}_JambE", (wx1 - jt, wx1, -1.36, -1.26, wz0 + jt, wz1 - jt), lib.mats["wall_white"], WING, ROOM, role="lining_wall"))

    # 4. Cortinas azules plisadas y Split A/C en muro Sur
    _track(
        add_pleated_curtain(
            col_pa,
            "Bravo_Cortina_Sur_Win4",
            x0=-11.90,
            x1=-10.05,
            y_center=-1.290,
            z0=5.35,
            z1=6.83,
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )
    _track(
        add_pleated_curtain(
            col_pa,
            "Bravo_Cortina_Sur_Win5",
            x0=-9.65,
            x1=-7.80,
            y_center=-1.290,
            z0=5.35,
            z1=6.83,
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )
    _track(
        spawn_tpl(
            col_pa,
            "Bravo_SplitAC",
            lib,
            "PA_Tpl_Split_AC",
            pos=(-7.25, -1.255, 6.74),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="fixture",
            collision_group="Bravo_SplitAC",
        )
    )

    # 5. Pizarra acrílica marco madera en muro Este
    _track(
        add_whiteboard(
            col_pa,
            "Bravo_Pizarra",
            pos=(-6.55, 0.42, 6.02),
            normal_axis="-X",
            w=2.20,
            h=1.12,
            lib=lib,
            wing=WING,
            room=ROOM,
            frame_kind="wood",
        )
    )

    # 6. Tablero eléctrico real (bk_electrical_panel) en muro Norte y soporte negro de TV
    panel_br = place_real_asset_mesh(
        col_pa,
        "Bravo_Caja_Elec_N",
        "bk_electrical_panel",
        (-10.88, -10.39, 2.035, 2.10, 5.99, 6.49),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="stretch",
        align_y="max",
        collision_group="Bravo_Caja_Elec_N",
        tint_kwargs={
            "mat_prefix": "M1_Bravo_CajaElec_",
            "tint_rgba": (0.86, 0.87, 0.89, 1.0),
            "tint_mix": 0.48,
        },
    )
    if panel_br is not None:
        _track(panel_br)
    _track(
        add_box(
            col_pa,
            "Bravo_Soporte_TV_Base",
            (-10.12, -9.94, 2.088, 2.100, 6.20, 6.30),
            lib.mats["metal_black"],
            WING,
            ROOM,
            role="fixture",
            collision_group="Bravo_Soporte_TV",
        )
    )
    _track(
        add_box(
            col_pa,
            "Bravo_Soporte_TV_Brazo",
            (-10.055, -10.005, 2.035, 2.088, 6.235, 6.265),
            lib.mats["metal_black"],
            WING,
            ROOM,
            role="fixture",
            collision_group="Bravo_Soporte_TV",
        )
    )
    _track(
        add_box(
            col_pa,
            "Bravo_Soporte_TV_Placa",
            (-10.14, -9.92, 2.020, 2.035, 6.205, 6.295),
            lib.mats["metal_black"],
            WING,
            ROOM,
            role="fixture",
            collision_group="Bravo_Soporte_TV",
        )
    )

    # 7. Papelera gris en esquina Noroeste visible junto a columna Oeste
    _track(
        spawn_tpl(
            col_pa,
            "Bravo_Papelera_NO",
            lib,
            "PA_Tpl_Papelera_BK",
            pos=(-11.86, 0.92, Z_FLOOR),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group="Bravo_Papelera_NO",
        )
    )

    # 8. 18 pupitres individuales apareados en Y con pasillos abiertos dejando ver
    #    las dos canaletas grises del piso (08_aula_bravo_1.jpg)
    desk_rot_z = -math.pi * 0.5
    desk_specs: list[tuple[str, float, float, str]] = [
        # Par Norte (Y = 1.78, 1.13) — 5 columnas espaciadas X = -11.00 .. -7.00
        ("Bravo_Pupitre_01", -11.00, 1.78, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_02", -11.00, 1.13, "PA_Tpl_Pupitre_grey"),
        ("Bravo_Pupitre_03", -10.00, 1.78, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_04", -10.00, 1.13, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_05", -9.00, 1.78, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_06", -9.00, 1.13, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_07", -8.00, 1.78, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_08", -8.00, 1.13, "PA_Tpl_Pupitre_grey"),
        ("Bravo_Pupitre_09", -7.00, 1.78, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_10", -7.00, 1.13, "PA_Tpl_Pupitre_white"),
        # Par Sur (Y = -0.22, -0.87) — 4 columnas con amplio pasillo central Y[-0.22..1.13]
        ("Bravo_Pupitre_11", -10.00, -0.22, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_12", -10.00, -0.87, "PA_Tpl_Pupitre_grey"),
        ("Bravo_Pupitre_13", -9.00, -0.22, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_14", -9.00, -0.87, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_15", -8.00, -0.22, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_16", -8.00, -0.87, "PA_Tpl_Pupitre_wood"),
        ("Bravo_Pupitre_17", -7.00, -0.22, "PA_Tpl_Pupitre_white"),
        ("Bravo_Pupitre_18", -7.00, -0.87, "PA_Tpl_Pupitre_grey"),
    ]
    desks_created = 0
    for dname, dx, dy, tpl_name in desk_specs:
        ob = spawn_tpl(
            col_pa,
            dname,
            lib,
            tpl_name,
            pos=(dx, dy, Z_FLOOR),
            rot_z=desk_rot_z,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group=dname,
        )
        if ob is not None:
            _track(ob)
            desks_created += 1

    summary = {
        "wing": WING,
        "room": ROOM,
        "interior_bounds": list(CAVITY_BOUNDS),
        "objects_created": len(created),
        "desks_count": desks_created,
        "lights_count": 2,
        "windows": ["Win4", "Win5"],
    }
    stats.setdefault("rooms", {})[ROOM] = summary
    return summary
