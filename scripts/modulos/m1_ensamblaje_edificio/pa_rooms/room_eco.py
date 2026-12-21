"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_eco.py

Reconstrucción arquitectónica y fotogramétrica 1:1 del Ala PA6 — Aula Eco
(Eco Principal + Eco Anexo) en coordenadas exactas del edificio integrado
(Módulo M1, Planta Alta).

Referencias fotográficas reales (Banco de Fotos):
  - 14_aula_eco_1.jpeg
  - 15_aula_eco_2.jpg
  - 16_pasillo_delta_eco.jpeg
"""
from __future__ import annotations

import math
from typing import Any

import bpy

from .photogrammetry_base import (
    PAAssetLibrary,
    add_box,
    add_ceiling_light,
    add_cyl,
    add_door_assembly,
    add_modular_ceiling,
    add_wall_with_openings,
    add_whiteboard,
    boost_graphic_material,
    clone_obj_to_room,
    place_real_asset_mesh,
    spawn_tpl,
)

WING = "PA6"
ROOM = "eco"

Z_FLOOR = 4.620
Z_CEIL = 7.080
X_DIV = -13.22
WALL_T = 0.08
DIV_WALL_T = 0.10
BB_H = 0.10
BB_T = 0.015


def _clone_framed_poster(
    col: bpy.types.Collection,
    lib: PAAssetLibrary,
    base_name: str,
    src_base: str,
    target_center_xy: tuple[float, float],
    target_z0: float,
    wall_face_coord: float,
    wall_axis: str,
    face_dir: int,
    created: list[bpy.types.Object],
) -> None:
    """Clona un cuadro/lámina con su marco de 4 listones manteniendo UVs e imagen."""
    src_main = lib.get_obj(src_base)
    if src_main is None:
        return

    suffixes = ["", "_FB", "_FL", "_FR", "_FT"]
    part_objs = [lib.get_obj(f"{src_base}{s}") for s in suffixes]
    valid_parts = [p for p in part_objs if p is not None and p.type == "MESH" and p.data]
    if not valid_parts:
        return

    xs, ys, zs = [], [], []
    for p in valid_parts:
        mw = p.matrix_world
        for v in p.data.vertices:
            wp = mw @ v.co
            xs.append(wp.x)
            ys.append(wp.y)
            zs.append(wp.z)
    orig_x0, orig_x1 = min(xs), max(xs)
    orig_y0, orig_y1 = min(ys), max(ys)
    orig_z0 = min(zs)
    orig_cx = 0.5 * (orig_x0 + orig_x1)
    orig_cy = 0.5 * (orig_y0 + orig_y1)

    gap = 0.005
    if wall_axis == "X":
        if face_dir > 0:
            dx = (wall_face_coord + gap) - orig_x0
        else:
            dx = (wall_face_coord - gap) - orig_x1
        dy = target_center_xy[1] - orig_cy
    else:
        dx = target_center_xy[0] - orig_cx
        if face_dir > 0:
            dy = (wall_face_coord + gap) - orig_y0
        else:
            dy = (wall_face_coord - gap) - orig_y1
    dz = target_z0 - orig_z0

    for suf, p in zip(suffixes, part_objs):
        if p is None:
            continue
        ob = clone_obj_to_room(
            col,
            f"{base_name}{suf}",
            lib,
            f"{src_base}{suf}",
            delta=(dx, dy, dz),
            wing=WING,
            room=ROOM,
            role="fixture",
            collision_group=base_name,
        )
        if ob is not None:
            if suf == "" and ob.type == "MESH" and ob.data is not None:
                if ob.data.users > 1:
                    ob.data = ob.data.copy()
                for idx_m, m in enumerate(ob.data.materials):
                    if m is not None and "Aluminio" not in m.name and "Marco" not in m.name:
                        ob.data.materials[idx_m] = boost_graphic_material(m)
            created.append(ob)


def _add_strip_window(
    col: bpy.types.Collection,
    lib: PAAssetLibrary,
    created: list[bpy.types.Object],
) -> None:
    """Ventana alta horizontal (StripWin) en muro Norte de Eco Principal."""
    x0, x1 = -9.40, -7.80
    z0, z1 = 6.38, 6.68
    mat_wall = lib.mats["wall_white"]
    mat_alu = lib.mats["alu_silver"]
    mat_glass = lib.mats["vidrio_frosted"]

    # Derrames limpios blancos (Y[30.38, 30.48])
    created.append(add_box(col, "Eco_StripWin_Derrame_Inf", (x0, x1, 30.38, 30.48, z0 - 0.02, z0), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col, "Eco_StripWin_Derrame_Sup", (x0, x1, 30.38, 30.48, z1, z1 + 0.02), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col, "Eco_StripWin_Derrame_O", (x0 - 0.02, x0, 30.38, 30.48, z0 - 0.02, z1 + 0.02), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col, "Eco_StripWin_Derrame_E", (x1, x1 + 0.02, 30.38, 30.48, z0 - 0.02, z1 + 0.02), mat_wall, WING, ROOM, "lining_wall"))

    # Marco de aluminio + 2 parteluces (3 paños visibles en 15_aula_eco_2.jpg)
    cg = "Eco_StripWin"
    created.append(add_box(col, "Eco_StripWin_Marco_Inf", (x0, x1, 30.40, 30.48, z0, z0 + 0.03), mat_alu, WING, ROOM, "fixture", collision_group=cg))
    created.append(add_box(col, "Eco_StripWin_Marco_Sup", (x0, x1, 30.40, 30.48, z1 - 0.03, z1), mat_alu, WING, ROOM, "fixture", collision_group=cg))
    created.append(add_box(col, "Eco_StripWin_Marco_O", (x0, x0 + 0.03, 30.40, 30.48, z0 + 0.03, z1 - 0.03), mat_alu, WING, ROOM, "fixture", collision_group=cg))
    created.append(add_box(col, "Eco_StripWin_Marco_E", (x1 - 0.03, x1, 30.40, 30.48, z0 + 0.03, z1 - 0.03), mat_alu, WING, ROOM, "fixture", collision_group=cg))
    created.append(add_box(col, "Eco_StripWin_Parteluz_1", (-8.88, -8.85, 30.41, 30.47, z0 + 0.03, z1 - 0.03), mat_alu, WING, ROOM, "fixture", collision_group=cg))
    created.append(add_box(col, "Eco_StripWin_Parteluz_2", (-8.35, -8.32, 30.41, 30.47, z0 + 0.03, z1 - 0.03), mat_alu, WING, ROOM, "fixture", collision_group=cg))
    created.append(add_box(col, "Eco_StripWin_Vidrio", (x0 + 0.03, x1 - 0.03, 30.435, 30.450, z0 + 0.03, z1 - 0.03), mat_glass, WING, ROOM, "fixture", collision_group=cg))


def _add_east_double_door(
    col: bpy.types.Collection,
    lib: PAAssetLibrary,
    created: list[bpy.types.Object],
) -> None:
    """Puerta doble cerrada de nogal oscuro en muro Este (X=-6.34, Y[28.60, 29.80])."""
    mat_nogal = lib.mats["door_nogal"]
    mat_black = lib.mats["metal_black"]
    mat_chrome = lib.mats["chrome"]

    # Marco perimetral oscuro (cubre la garganta X[-6.38, -6.30] sobresaliendo 1.5 cm al interior)
    mat_nogal_eco = mat_nogal
    created.append(add_box(col, "Eco_PuertaEste_Marco_S", (-6.395, -6.295, 28.60, 28.64, Z_FLOOR, 6.680), mat_nogal_eco, WING, ROOM, "door", collision_group="Eco_PuertaEste_Frame"))
    created.append(add_box(col, "Eco_PuertaEste_Marco_N", (-6.395, -6.295, 29.76, 29.80, Z_FLOOR, 6.680), mat_nogal_eco, WING, ROOM, "door", collision_group="Eco_PuertaEste_Frame"))
    created.append(add_box(col, "Eco_PuertaEste_Marco_Top", (-6.395, -6.295, 28.60, 29.80, 6.680, 6.720), mat_nogal_eco, WING, ROOM, "door", collision_group="Eco_PuertaEste_Frame"))

    # Dos hojas cerradas que se encuentran en Y=29.20 + sello posterior anti-luz + umbral claro inferior
    created.append(add_box(col, "Eco_PuertaEste_Umbral", (-6.392, -6.318, 28.60, 29.80, Z_FLOOR, Z_FLOOR + 0.032), lib.mats["door_marmol"], WING, ROOM, "door", collision_group="Eco_PuertaEste_Frame"))
    created.append(add_box(col, "Eco_PuertaEste_Hoja_S", (-6.368, -6.322, 28.640, 29.197, Z_FLOOR + 0.034, 6.678), mat_nogal_eco, WING, ROOM, "door", collision_group="Eco_PuertaEste_Leaf"))
    created.append(add_box(col, "Eco_PuertaEste_Hoja_N", (-6.368, -6.322, 29.203, 29.760, Z_FLOOR + 0.034, 6.678), mat_nogal_eco, WING, ROOM, "door", collision_group="Eco_PuertaEste_Leaf"))
    created.append(add_box(col, "Eco_PuertaEste_Astragal", (-6.374, -6.316, 29.193, 29.207, Z_FLOOR + 0.034, 6.678), mat_black, WING, ROOM, "door", collision_group="Eco_PuertaEste_Leaf"))
    created.append(add_box(col, "Eco_PuertaEste_Tope_Sello", (-6.322, -6.302, 28.636, 29.764, Z_FLOOR, 6.682), mat_nogal_eco, WING, ROOM, "door", collision_group="Eco_PuertaEste_Frame"))

    # Manija realista cromada/cuero en hoja Sur (visible en 15_aula_eco_2.jpg)
    pomo_eco = place_real_asset_mesh(
        col,
        "Eco_PuertaEste_Pomo_V",
        "bk_door_lever",
        (-6.435, -6.368, 29.02, 29.20, 5.55, 5.62),
        rot_euler=(0.5 * math.pi, 0.0, -0.5 * math.pi),
        wing=WING,
        room=ROOM,
        role="door",
        fit_mode="uniform",
        align_x="max",
        align_y="center",
        align_z="center",
        collision_group="Eco_PuertaEste_Leaf",
    )
    if pomo_eco is not None:
        created.append(pomo_eco)


def _add_north_equipment(
    col: bpy.types.Collection,
    lib: PAAssetLibrary,
    created: list[bpy.types.Object],
) -> None:
    """Mobiliario y equipamiento real del muro Norte de Eco Principal (15_aula_eco_2.jpg)."""
    mat_black = lib.mats["metal_black"]
    mat_alu = lib.mats["alu_silver"]
    mat_yellow = lib.mats["cabinet_yellow"]
    mat_crema = lib.mats["tabique_crema"]

    # 1. Tablero eléctrico negro real (bk_electrical_panel) superior NW (X[-12.95, -12.38], Y[30.34, 30.418], Z[6.46, 6.80])
    caja_eco = place_real_asset_mesh(
        col,
        "Eco_CajaElectrica_N",
        "bk_electrical_panel",
        (-12.95, -12.38, 30.34, 30.418, 6.46, 6.80),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="stretch",
        align_y="max",
        collision_group="Eco_CajaElectrica_N",
        tint_kwargs={
            "mat_prefix": "M1_Eco_CajaElec_",
            "tint_rgba": (0.06, 0.065, 0.07, 1.0),
            "tint_mix": 0.82,
        },
    )
    if caja_eco is not None:
        created.append(caja_eco)

    # 2. Split A/C Norte Eco Principal + caja termostato lateral
    ac_p = spawn_tpl(
        col,
        "Eco_PA6_SplitAC_N",
        lib,
        "PA_Tpl_Split_AC",
        pos=(-10.50, 30.415, 6.60),
        rot_z=math.pi,
        wing=WING,
        room=ROOM,
        role="fixture",
        collision_group="Eco_PA6_SplitAC_N",
    )
    if ac_p is not None:
        created.append(ac_p)
    created.append(
        add_box(
            col,
            "Eco_PA6_Termostato_N",
            (-11.08, -10.96, 30.39, 30.418, 6.30, 6.42),
            lib.mats["pvc_white"],
            WING,
            ROOM,
            role="fixture",
            collision_group="Eco_PA6_Termostato_N",
        )
    )

    # 3. Banner cuadrado IUAC bajo el Split A/C
    _clone_framed_poster(
        col,
        lib,
        "Eco_PA6_Banner_IUAC",
        "Eco_Banner_IUAC",
        target_center_xy=(-10.55, 30.408),
        target_z0=5.82,
        wall_face_coord=30.42,
        wall_axis="Y",
        face_dir=-1,
        created=created,
    )

    # 4. Mesón de trabajo negro de 2 cuerpos desplazado al Este (X[-8.70, -6.48], Y[29.75, 30.35])
    cg_meson = "Eco_Meson"
    created.append(add_box(col, "Eco_Meson_Tablero_O", (-8.70, -7.595, 29.75, 30.35, 5.34, 5.38), mat_black, WING, ROOM, "furniture", collision_group=cg_meson))
    created.append(add_box(col, "Eco_Meson_Tablero_E", (-7.585, -6.48, 29.75, 30.35, 5.34, 5.38), mat_black, WING, ROOM, "furniture", collision_group=cg_meson))
    for idx_x, lx0 in enumerate((-8.68, -7.61, -6.52), start=1):
        for idx_y, ly0 in enumerate((29.77, 30.29), start=1):
            created.append(add_box(col, f"Eco_Meson_Pata_{idx_x}_{idx_y}", (lx0, lx0 + 0.04, ly0, ly0 + 0.04, Z_FLOOR, 5.34), mat_black, WING, ROOM, "furniture", collision_group=cg_meson))
    created.append(add_box(col, "Eco_Meson_Frente_Faldilla", (-8.68, -6.48, 29.77, 29.80, 5.26, 5.34), mat_black, WING, ROOM, "furniture", collision_group=cg_meson))
    created.append(add_box(col, "Eco_Meson_Travesano_Fondo", (-8.68, -6.48, 30.29, 30.33, 4.78, 4.82), mat_black, WING, ROOM, "furniture", collision_group=cg_meson))
    # Módulo cajonero crema/gris bajo la sección derecha-centro del mesón (visible en 15_aula_eco_2.jpg)
    created.append(add_box(col, "Eco_Meson_GabBajo_Cuerpo", (-8.08, -7.62, 29.78, 30.28, Z_FLOOR, 5.26), mat_crema, WING, ROOM, "furniture", collision_group=cg_meson))
    created.append(add_box(col, "Eco_Meson_GabBajo_Junta", (-8.08, -7.62, 29.774, 29.780, 4.94, 4.955), mat_black, WING, ROOM, "furniture", collision_group=cg_meson))

    # 5. Gabinete metálico amarillo real de doble puerta (bk_wall_cabinet) en esquina NE (V15 requiere MESH + Amarillo)
    gab_eco = place_real_asset_mesh(
        col,
        "Eco_PA6_GabAmarillo",
        "bk_wall_cabinet",
        (-7.40, -6.48, 30.08, 30.40, 5.46, 6.32),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="stretch",
        align_y="max",
        collision_group="Eco_PA6_GabAmarillo",
        tint_kwargs={
            "mat_prefix": "M1_Amarillo_Eco",
            "saturation": 0.0,
            "value_mult": 1.35,
            "tint_rgba": (0.95, 0.72, 0.03, 1.0),
            "tint_mix": 1.0,
            "blend_type": "MULTIPLY",
            "tint_roughness": 0.42,
        },
    )
    if gab_eco is not None:
        created.append(gab_eco)

    # 6. Rejilla de ventilación metálica oscura bajo el gabinete amarillo (X[-7.38, -6.48], Z[4.70, 5.26])
    cg_rej = "Eco_PA6_Rejilla_NE"
    created.append(add_box(col, "Eco_PA6_Rejilla_NE_Fondo", (-7.36, -6.50, 30.406, 30.418, 4.71, 5.25), mat_black, WING, ROOM, "fixture", collision_group=cg_rej))
    created.append(add_box(col, "Eco_PA6_Rejilla_NE_Marco_B", (-7.38, -6.48, 30.38, 30.418, 4.70, 4.725), mat_black, WING, ROOM, "fixture", collision_group=cg_rej))
    created.append(add_box(col, "Eco_PA6_Rejilla_NE_Marco_T", (-7.38, -6.48, 30.38, 30.418, 5.235, 5.26), mat_black, WING, ROOM, "fixture", collision_group=cg_rej))
    created.append(add_box(col, "Eco_PA6_Rejilla_NE_Marco_O", (-7.38, -7.355, 30.38, 30.418, 4.725, 5.235), mat_black, WING, ROOM, "fixture", collision_group=cg_rej))
    created.append(add_box(col, "Eco_PA6_Rejilla_NE_Marco_E", (-6.505, -6.48, 30.38, 30.418, 4.725, 5.235), mat_black, WING, ROOM, "fixture", collision_group=cg_rej))
    for i in range(8):
        lz0 = 4.755 + i * 0.060
        created.append(add_box(col, f"Eco_PA6_Rejilla_NE_Lama_{i + 1}", (-7.355, -6.505, 30.384, 30.406, lz0, lz0 + 0.022), mat_alu, WING, ROOM, "fixture", collision_group=cg_rej))


def build_eco(col_pa: bpy.types.Collection, lib: PAAssetLibrary, stats: dict[str, Any]) -> dict[str, Any]:
    """Construye Ala PA6 — Aula Eco (Eco Principal + Eco Anexo) sin colisiones."""
    created: list[bpy.types.Object] = []
    mat_wall = lib.mats["wall_white"]
    mat_bb = lib.mats["baseboard_black"]

    # 1. Piso cerámico 45×45 cm continuo para ambos sub-espacios
    created.append(
        add_box(
            col_pa,
            "Eco_PA6_Piso",
            (-20.02, -6.34, 25.74, 30.46, 4.598, Z_FLOOR),
            lib.mats["floor_ceramica"],
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )

    # 2. Cielo raso modular 60×120 cm (Techo_*) + 8 luminarias circulares LED (Panel_L_*)
    created.extend(
        add_modular_ceiling(
            col_pa,
            "Techo_PA6_Eco",
            -20.02,
            -6.34,
            25.74,
            30.46,
            Z_CEIL,
            lib.mats["ceiling_tile"],
            lib.mats["ceiling_grid"],
            WING,
            ROOM,
            tile_x=0.60,
            tile_y=1.20,
        )
    )
    light_positions = [
        ("Panel_L_PA6_Eco_P1", (-11.45, 27.00, Z_CEIL)),
        ("Panel_L_PA6_Eco_P2", (-11.45, 29.20, Z_CEIL)),
        ("Panel_L_PA6_Eco_P3", (-8.10, 27.00, Z_CEIL)),
        ("Panel_L_PA6_Eco_P4", (-8.10, 29.20, Z_CEIL)),
        ("Panel_L_PA6_Eco_A1", (-18.30, 27.00, Z_CEIL)),
        ("Panel_L_PA6_Eco_A2", (-18.30, 29.20, Z_CEIL)),
        ("Panel_L_PA6_Eco_A3", (-14.95, 27.00, Z_CEIL)),
        ("Panel_L_PA6_Eco_A4", (-14.95, 29.20, Z_CEIL)),
    ]
    for lname, lpos in light_positions:
        created.extend(add_ceiling_light(col_pa, lname, lpos, "round_surface", 0.30, 0.30, 75.0, lib, WING, ROOM))

    # 3. Muros perimetrales y divisor (100% pintura blanca lisa + rodapié negro)
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Eco_MuroE",
            "X",
            -6.34,
            WALL_T,
            25.74,
            30.46,
            Z_FLOOR,
            Z_CEIL,
            [{"s0": 28.60, "s1": 29.80, "z0": Z_FLOOR, "z1": 6.72, "tag": "DoorE", "skip_baseboard": True}],
            mat_wall,
            WING,
            ROOM,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Eco_MuroO",
            "X",
            -20.02,
            WALL_T,
            25.74,
            30.46,
            Z_FLOOR,
            Z_CEIL,
            [],
            mat_wall,
            WING,
            ROOM,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Eco_MuroS",
            "Y",
            25.74,
            WALL_T,
            -20.06,
            -6.30,
            Z_FLOOR,
            Z_CEIL,
            [],
            mat_wall,
            WING,
            ROOM,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Eco_MuroN",
            "Y",
            30.46,
            WALL_T,
            -20.06,
            -6.30,
            Z_FLOOR,
            Z_CEIL,
            [{"s0": -9.40, "s1": -7.80, "z0": 6.38, "z1": 6.68, "tag": "StripWin"}],
            mat_wall,
            WING,
            ROOM,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Eco_MuroDiv",
            "X",
            X_DIV,
            DIV_WALL_T,
            25.74,
            30.46,
            Z_FLOOR,
            Z_CEIL,
            [{"s0": 25.92, "s1": 26.82, "z0": Z_FLOOR, "z1": 6.68, "tag": "DoorDiv", "skip_baseboard": True}],
            lib.mats["tabique_madera"],
            WING,
            ROOM,
            role="partition",
            wall_uv_tile=1.15,
        )
    )

    # Carpintería de nogal oscuro en ambas caras del tabique de madera (zócalo, corona y listones)
    mat_div_trim = lib.mats["door_nogal"]
    x_e0, x_e1 = X_DIV + 0.050, X_DIV + 0.062
    x_w0, x_w1 = X_DIV - 0.062, X_DIV - 0.050
    trim_specs = [
        ("Eco_PA6_DivMad_ZocaloE", (x_e0, x_e1, 26.84, 30.405, Z_FLOOR, Z_FLOOR + 0.09)),
        ("Eco_PA6_DivMad_ZocaloE_S", (x_e0, x_e1, 25.795, 25.90, Z_FLOOR, Z_FLOOR + 0.09)),
        ("Eco_PA6_DivMad_CoronaE", (x_e0, x_e1, 25.795, 30.405, Z_CEIL - 0.06, Z_CEIL)),
        ("Eco_PA6_DivMad_ZocaloW", (x_w0, x_w1, 26.84, 30.405, Z_FLOOR, Z_FLOOR + 0.09)),
        ("Eco_PA6_DivMad_ZocaloW_S", (x_w0, x_w1, 25.795, 25.90, Z_FLOOR, Z_FLOOR + 0.09)),
        ("Eco_PA6_DivMad_CoronaW", (x_w0, x_w1, 25.795, 30.405, Z_CEIL - 0.06, Z_CEIL)),
    ]
    for bi_m, by_m in enumerate((27.72, 28.62, 29.52), start=1):
        trim_specs.append((f"Eco_PA6_DivMad_ListonE_{bi_m}", (x_e0, x_e1, by_m - 0.018, by_m + 0.018, Z_FLOOR + 0.092, Z_CEIL - 0.062)))
        trim_specs.append((f"Eco_PA6_DivMad_ListonW_{bi_m}", (x_w0, x_w1, by_m - 0.018, by_m + 0.018, Z_FLOOR + 0.092, Z_CEIL - 0.062)))
    for tname, tbnds in trim_specs:
        created.append(add_box(col_pa, tname, tbnds, mat_div_trim, WING, ROOM, role="partition"))

    # Rodapiés negros exactos en caras interiores perimetrales sin invadir vanos ni tabique de madera
    bb_z1 = Z_FLOOR + BB_H
    baseboards = [
        ("Eco_Rod_P_S", (-13.17, -6.38, 25.78, 25.78 + BB_T, Z_FLOOR, bb_z1)),
        ("Eco_Rod_P_N", (-13.17, -6.38, 30.42 - BB_T, 30.42, Z_FLOOR, bb_z1)),
        ("Eco_Rod_P_E_S", (-6.38 - BB_T, -6.38, 25.78, 28.60, Z_FLOOR, bb_z1)),
        ("Eco_Rod_P_E_N", (-6.38 - BB_T, -6.38, 29.80, 30.42, Z_FLOOR, bb_z1)),
        ("Eco_Rod_A_S", (-19.98, -13.27, 25.78, 25.78 + BB_T, Z_FLOOR, bb_z1)),
        ("Eco_Rod_A_N", (-19.98, -13.27, 30.42 - BB_T, 30.42, Z_FLOOR, bb_z1)),
        ("Eco_Rod_A_O", (-19.98, -19.98 + BB_T, 25.78, 30.42, Z_FLOOR, bb_z1)),
    ]
    for bname, bbnds in baseboards:
        created.append(add_box(col_pa, bname, bbnds, mat_bb, WING, ROOM, "baseboard"))

    # 4. Ventana alta StripWin y Puertas de nogal oscuro
    _add_strip_window(col_pa, lib, created)
    _add_east_double_door(col_pa, lib, created)
    created.extend(
        add_door_assembly(
            col_pa,
            "Eco_Puerta_Div",
            axis="X",
            fixed_coord=X_DIV,
            hinge_pos=25.92,
            width=0.90,
            z0=Z_FLOOR,
            z1=6.68,
            open_deg=26.0,
            swing_sign=1,
            dir_sign=1,
            mat_leaf=lib.mats["door_nogal"],
            mat_frame=lib.mats["door_nogal"],
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )

    # 5. Eco Principal: equipamiento Norte, gráficos en muro divisor, pizarra y estación docente
    _add_north_equipment(col_pa, lib, created)

    _clone_framed_poster(
        col_pa,
        lib,
        "Eco_PA6_Mapa_Div1",
        "Eco_Mapa_Div1",
        target_center_xy=(-13.156, 27.27),
        target_z0=5.86,
        wall_face_coord=X_DIV + 0.050,
        wall_axis="X",
        face_dir=1,
        created=created,
    )
    _clone_framed_poster(
        col_pa,
        lib,
        "Eco_PA6_LaminaAmarilla_Div2",
        "Eco_LaminaAmarilla_Div2",
        target_center_xy=(-13.156, 28.17),
        target_z0=5.71,
        wall_face_coord=X_DIV + 0.050,
        wall_axis="X",
        face_dir=1,
        created=created,
    )
    _clone_framed_poster(
        col_pa,
        lib,
        "Eco_PA6_Mapa_Div3",
        "Eco_Mapa_Div1",
        target_center_xy=(-13.156, 29.07),
        target_z0=5.86,
        wall_face_coord=X_DIV + 0.050,
        wall_axis="X",
        face_dir=1,
        created=created,
    )

    created.extend(
        add_whiteboard(
            col_pa,
            "Eco_Pizarra_Principal",
            pos=(-9.95, 25.785, 6.16),
            normal_axis="+Y",
            w=2.20,
            h=1.10,
            lib=lib,
            wing=WING,
            room=ROOM,
            frame_kind="wood",
        )
    )

    # Estación docente (esquina SE de Eco Principal — escritorio metal gris oscuro despejado)
    m_desk_eco = bpy.data.materials.get("PA_Metal_Escritorio_Eco")
    if m_desk_eco is not None and m_desk_eco.use_nodes:
        bsdf_de = next((n for n in m_desk_eco.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf_de is not None and not bsdf_de.inputs["Base Color"].is_linked:
            bsdf_de.inputs["Base Color"].default_value = (0.055, 0.060, 0.068, 1.0)
            bsdf_de.inputs["Roughness"].default_value = 0.44
            bsdf_de.inputs["Metallic"].default_value = 0.18

    desk = spawn_tpl(
        col_pa,
        "Eco_PA6_EscritorioDocente",
        lib,
        "PA_Tpl_Escritorio_Metal_Eco",
        pos=(-7.10, 27.05, Z_FLOOR),
        rot_z=math.pi,
        wing=WING,
        room=ROOM,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="Eco_PA6_EscritorioDocente",
    )
    if desk is not None:
        created.append(desk)

    chair_doc = spawn_tpl(
        col_pa,
        "Eco_PA6_SillaDocente",
        lib,
        "Silla_Docente_Aula",
        pos=(-7.10, 26.25, Z_FLOOR),
        rot_z=math.pi,
        wing=WING,
        room=ROOM,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="Eco_PA6_SillaDocente",
    )
    if chair_doc is not None:
        created.append(chair_doc)

    papelera = spawn_tpl(
        col_pa,
        "Eco_PA6_Papelera",
        lib,
        "PA_Tpl_Papelera_BK",
        pos=(-6.56, 26.02, Z_FLOOR),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="Eco_PA6_Papelera",
    )
    if papelera is not None:
        created.append(papelera)

    lapicero = spawn_tpl(
        col_pa,
        "Eco_PA6_Lapicero",
        lib,
        "PA_Tpl_Lapicero_BK",
        pos=(-6.72, 27.22, Z_FLOOR + 0.760),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="furniture",
        ground_z=Z_FLOOR + 0.760,
        collision_group="Eco_PA6_Lapicero",
        stack_on="Eco_PA6_EscritorioDocente",
    )
    if lapicero is not None:
        created.append(lapicero)

    carpeta_eco = place_real_asset_mesh(
        col_pa,
        "Eco_PA6_Carpeta_Doc",
        "ph_binder_notebook",
        (-7.15, -6.92, 27.12, 27.32, Z_FLOOR + 0.760, Z_FLOOR + 0.800),
        rot_euler=(0.0, 0.0, 0.20),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="uniform",
        align_z="min",
        collision_group="Eco_PA6_Carpeta_Doc",
        stack_on="Eco_PA6_EscritorioDocente",
    )
    if carpeta_eco is not None:
        created.append(carpeta_eco)

    # 12 pupitres en Eco Principal (4 cols × 3 filas mirando -Y hacia pizarra Sur, 1 blanco atrás-centro)
    cols_p = [-11.95, -10.95, -9.95, -8.95]
    rows_p = [27.10, 28.05, 29.00]
    idx_p = 0
    for ci, px in enumerate(cols_p):
        for ri, py in enumerate(rows_p):
            idx_p += 1
            tpl_p = "PA_Tpl_Pupitre_white" if (ci == 2 and ri == 2) else "PA_Tpl_Pupitre_wood"
            ob_p = spawn_tpl(
                col_pa,
                f"Eco_Pupitre_P_{idx_p:02d}",
                lib,
                tpl_p,
                pos=(px, py, Z_FLOOR),
                rot_z=math.pi,
                wing=WING,
                room=ROOM,
                role="furniture",
                ground_z=Z_FLOOR,
                collision_group=f"Eco_Pupitre_P_{idx_p:02d}",
            )
            if ob_p is not None:
                created.append(ob_p)

    # 6. Eco Anexo (Oeste): pizarra Sur, mapa Oeste, Split A/C Norte y 9 pupitres
    created.extend(
        add_whiteboard(
            col_pa,
            "Eco_Pizarra_Anexo",
            pos=(-16.60, 25.785, 6.16),
            normal_axis="+Y",
            w=1.80,
            h=1.06,
            lib=lib,
            wing=WING,
            room=ROOM,
            frame_kind="wood",
        )
    )

    _clone_framed_poster(
        col_pa,
        lib,
        "Eco_PA6_Mapa_W1",
        "Eco_Mapa_W1",
        target_center_xy=(-19.966, 28.075),
        target_z0=5.80,
        wall_face_coord=-19.98,
        wall_axis="X",
        face_dir=1,
        created=created,
    )

    ac_a = spawn_tpl(
        col_pa,
        "Eco_PA6_SplitAC_Anexo",
        lib,
        "PA_Tpl_Split_AC",
        pos=(-16.60, 30.415, 6.78),
        rot_z=math.pi,
        wing=WING,
        room=ROOM,
        role="fixture",
        collision_group="Eco_PA6_SplitAC_Anexo",
    )
    if ac_a is not None:
        created.append(ac_a)

    cols_a = [-18.55, -16.85, -15.15]
    rows_a = [27.10, 28.15, 29.20]
    idx_a = 0
    for px in cols_a:
        for py in rows_a:
            idx_a += 1
            ob_a = spawn_tpl(
                col_pa,
                f"Eco_Pupitre_A_{idx_a:02d}",
                lib,
                "PA_Tpl_Pupitre_wood",
                pos=(px, py, Z_FLOOR),
                rot_z=math.pi,
                wing=WING,
                room=ROOM,
                role="furniture",
                ground_z=Z_FLOOR,
                collision_group=f"Eco_Pupitre_A_{idx_a:02d}",
            )
            if ob_a is not None:
                created.append(ob_a)

    summary = {
        "wing": WING,
        "room": ROOM,
        "objects_created": len(created),
        "subspaces": {
            "eco_principal": {
                "clear_bounds": [-13.17, -6.38, 25.78, 30.42, Z_FLOOR, Z_CEIL],
                "desks": idx_p,
                "whiteboard": "Eco_Pizarra_Principal",
            },
            "eco_anexo": {
                "clear_bounds": [-19.98, -13.27, 25.78, 30.42, Z_FLOOR, Z_CEIL],
                "desks": idx_a,
                "whiteboard": "Eco_Pizarra_Anexo",
            },
        },
        "outer_envelope": [-20.06, -6.30, 25.70, 30.50, 4.598, 7.120],
        "lights": len(light_positions),
        "total_desks": idx_p + idx_a,
    }
    stats.setdefault("rooms", {})[ROOM] = summary
    return summary
