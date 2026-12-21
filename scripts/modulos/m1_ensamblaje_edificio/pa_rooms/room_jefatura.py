"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_jefatura.py

Reconstrucción arquitectónica y fotogramétrica de Wing PA2 — Jefatura de Núcleo
(`m1_wing="PA2"`, `m1_room="jefatura"`), calibrada contra el Banco de Fotos
(`02_jefatura_1.jpeg`, `03_jefatura_2.jpeg`) y `planta_alta_colab.blend`
(Blender 3.6.23 LTS, escala 1:1, cero colisiones AABB).
"""
from __future__ import annotations

import math
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Vector

from .photogrammetry_base import (
    PAAssetLibrary,
    add_box,
    add_ceiling_light,
    add_door_assembly,
    add_modular_ceiling,
    add_security_grille_door,
    add_wall_with_openings,
    add_whiteboard,
    check_room_aabb_collisions,
    clone_obj_to_room,
    get_or_reuse_mat,
    make_pbr_mat,
    place_real_asset_mesh,
    spawn_tpl,
    tag_obj,
)

WING = "PA2"
ROOM = "jefatura"

# Cavidad interior PA2 / Jefatura (2.00 x 1.98 x 2.32 m)
X_WEST = -26.40
X_EAST = -24.40
Y_SOUTH = 0.62
Y_NORTH = 2.60
Z_FLOOR = 4.462
Z_CEIL = 6.782


def _recalc_mesh_normals(obj: bpy.types.Object | None) -> None:
    """Recalcula normales exteriores tras hornear mallas con escala negativa."""
    if obj is None or obj.type != "MESH" or obj.data is None:
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def _clone_part_around_pivot(
    col_pa: bpy.types.Collection,
    name: str,
    lib: PAAssetLibrary,
    src_name: str,
    src_pivot: Vector,
    dst_pivot: Vector,
    rot_z: float,
    role: str = "fixture",
    collision_group: str | None = None,
    stack_on: str | None = None,
) -> bpy.types.Object | None:
    """Clona un sub-componente horneando rotación Z en torno a un pivote compartido."""
    src = lib.get_obj(src_name)
    if src is None or src.type != "MESH" or src.data is None:
        return None

    me = src.data.copy()
    me.name = f"{name}_m"
    ob = bpy.data.objects.new(name, me)

    mw = src.matrix_world
    rot_mat = Euler((0.0, 0.0, rot_z), "XYZ").to_matrix()
    for v in me.vertices:
        wp = mw @ v.co
        v.co = rot_mat @ (wp - src_pivot)
    me.update()

    if src.matrix_world.to_3x3().determinant() < 0.0 and len(me.polygons) > 0:
        bm_rev = bmesh.new()
        bm_rev.from_mesh(me)
        bmesh.ops.reverse_faces(bm_rev, faces=bm_rev.faces)
        bmesh.ops.recalc_face_normals(bm_rev, faces=bm_rev.faces)
        bm_rev.normal_update()
        bm_rev.to_mesh(me)
        bm_rev.free()
        me.update()

    ob.location = dst_pivot
    ob.rotation_euler = (0.0, 0.0, 0.0)
    ob.scale = (1.0, 1.0, 1.0)
    col_pa.objects.link(ob)
    return tag_obj(ob, WING, ROOM, role, collision_group=collision_group or name, stack_on=stack_on)


def _build_jef_desk(
    col_pa: bpy.types.Collection,
    mat_orange: bpy.types.Material,
    mat_metal_grey: bpy.types.Material,
) -> list[bpy.types.Object]:
    """
    Construye escritorio central naranja-madera (`Jef_Desk`) orientado E-O hacia +Y:
    X[-26.18, -25.08], Y[1.45, 1.95], Z[4.462, 5.212].
    """
    cg = "Jef_Desk"
    objs: list[bpy.types.Object] = []

    # Tablero principal + remates perimetrales gris claro (Z[5.184, 5.212])
    objs.append(
        add_box(
            col_pa,
            "PA2_Jef_Desk_Top",
            (-26.17, -25.09, 1.46, 1.94, 5.184, 5.212),
            mat_orange,
            WING,
            ROOM,
            role="furniture",
            uv_tile=0.80,
            collision_group=cg,
        )
    )
    edge_specs = (
        ("EdgeW", (-26.18, -26.17, 1.45, 1.95, 5.184, 5.212)),
        ("EdgeE", (-25.09, -25.08, 1.45, 1.95, 5.184, 5.212)),
        ("EdgeS", (-26.17, -25.09, 1.45, 1.46, 5.184, 5.212)),
        ("EdgeN", (-26.17, -25.09, 1.94, 1.95, 5.184, 5.212)),
    )
    for tag, bnd in edge_specs:
        objs.append(
            add_box(
                col_pa,
                f"PA2_Jef_Desk_{tag}",
                bnd,
                mat_metal_grey,
                WING,
                ROOM,
                role="furniture",
                collision_group=cg,
            )
        )

    # Faldón frontal naranja hacia visitante (+Y)
    objs.append(
        add_box(
            col_pa,
            "PA2_Jef_Desk_Modesty",
            (-26.11, -25.15, 1.875, 1.900, 4.702, 5.184),
            mat_orange,
            WING,
            ROOM,
            role="furniture",
            uv_tile=0.80,
            collision_group=cg,
        )
    )

    # Dos columnas laterales y patines de piso metálicos gris claro (Oeste y Este)
    for side_tag, x0, x1 in (("O", -26.14, -26.08), ("E", -25.18, -25.12)):
        objs.append(
            add_box(
                col_pa,
                f"PA2_Jef_Desk_Col_{side_tag}",
                (x0, x1, 1.67, 1.73, 4.504, 5.184),
                mat_metal_grey,
                WING,
                ROOM,
                role="furniture",
                collision_group=cg,
            )
        )
        objs.append(
            add_box(
                col_pa,
                f"PA2_Jef_Desk_Foot_{side_tag}",
                (x0, x1, 1.48, 1.92, 4.462, 4.504),
                mat_metal_grey,
                WING,
                ROOM,
                role="furniture",
                collision_group=cg,
            )
        )

    return objs


def build_jefatura(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    stats: dict[str, Any],
) -> dict[str, Any]:
    """Construye Jefatura de Núcleo (PA2) cerrada, sin estuco azul y con 0 colisiones AABB."""
    created: list[bpy.types.Object] = []

    def _track(res: bpy.types.Object | list[bpy.types.Object] | None) -> None:
        if res is None:
            return
        if isinstance(res, list):
            created.extend(o for o in res if o is not None)
        else:
            created.append(res)

    mat_wall = lib.mats["wall_white"]
    mat_bb = lib.mats["baseboard_black"]
    mat_floor = lib.mats["floor_ceramica"]
    mat_strip = lib.mats["floor_jef_strip"]
    mat_pvc = lib.mats["pvc_white"]
    mat_alu = lib.mats["alu_silver"]
    mat_orange = get_or_reuse_mat(
        "PA_Escritorio_Naranja_Jef",
        lambda: make_pbr_mat("M1_PA_Escritorio_Naranja_Jef", (0.50, 0.16, 0.045, 1.0), roughness=0.32),
    )
    mat_metal_grey = get_or_reuse_mat(
        "PA_Metal_Gris_Claro",
        lambda: make_pbr_mat("M1_PA_Metal_Gris_Claro", (0.58, 0.60, 0.62, 1.0), roughness=0.36, metallic=0.35),
    )

    # ------------------------------------------------------------------
    # 1. Piso cerámica beige 45x45 + franja beige derecha (Este, X[-24.94, -24.44])
    # ------------------------------------------------------------------
    _track(
        add_box(
            col_pa,
            "fl_pa2_jefatura",
            (X_WEST - 0.02, X_EAST + 0.02, Y_SOUTH - 0.02, Y_NORTH + 0.02, 4.440, Z_FLOOR),
            mat_floor,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )
    _track(
        add_box(
            col_pa,
            "PA2_Jef_Franja_Piso_Este",
            (-24.94, X_EAST - 0.04, Y_SOUTH + 0.04, Y_NORTH - 0.04, 4.461, 4.464),
            mat_strip,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )

    # ------------------------------------------------------------------
    # 2. Cielo raso modular 0.60x1.20 (Z=6.782) + LED circular centrado
    # ------------------------------------------------------------------
    _track(
        add_modular_ceiling(
            col_pa,
            "Techo_Jefatura",
            X_WEST - 0.02,
            X_EAST + 0.02,
            Y_SOUTH - 0.02,
            Y_NORTH + 0.02,
            Z_CEIL,
            lib.mats["ceiling_tile"],
            lib.mats["ceiling_grid"],
            WING,
            ROOM,
            tile_x=0.60,
            tile_y=1.20,
        )
    )
    _track(
        add_ceiling_light(
            col_pa,
            "Panel_L_Jef_1",
            pos=(-25.40, 1.61, Z_CEIL),
            style="round_surface",
            sx=0.28,
            sy=0.28,
            energy=75.0,
            lib=lib,
            wing=WING,
            room=ROOM,
            warm=False,
        )
    )

    # ------------------------------------------------------------------
    # 3. Muros perimetrales blancos + rodapié negro + derrames garganta Norte
    # ------------------------------------------------------------------
    _track(
        add_wall_with_openings(
            col_pa,
            "PA2_Jef_Muro_O",
            axis="X",
            fixed_coord=X_WEST + 0.02,
            thickness=0.04,
            s0=Y_SOUTH,
            s1=Y_NORTH,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )
    _track(
        add_wall_with_openings(
            col_pa,
            "PA2_Jef_Muro_S",
            axis="Y",
            fixed_coord=Y_SOUTH + 0.02,
            thickness=0.04,
            s0=X_WEST + 0.04,
            s1=X_EAST - 0.04,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )
    _track(
        add_wall_with_openings(
            col_pa,
            "PA2_Jef_Muro_E",
            axis="X",
            fixed_coord=X_EAST - 0.02,
            thickness=0.04,
            s0=Y_SOUTH,
            s1=Y_NORTH,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )
    _track(
        add_wall_with_openings(
            col_pa,
            "PA2_Jef_Muro_N",
            axis="Y",
            fixed_coord=Y_NORTH - 0.02,
            thickness=0.04,
            s0=X_WEST + 0.04,
            s1=X_EAST - 0.04,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[
                {
                    "s0": -25.40,
                    "s1": -24.55,
                    "z0": Z_FLOOR,
                    "z1": 6.52,
                    "tag": "Entry",
                    "skip_baseboard": True,
                }
            ],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )

    # Derrames / jambas blancas de garganta Norte Y[2.60, 2.68] conectando a Pasillo Principal
    _track(
        add_box(
            col_pa,
            "PA2_Jef_Garganta_O",
            (-25.425, -25.40, Y_NORTH, Y_NORTH + 0.08, Z_FLOOR, 6.52),
            mat_wall,
            WING,
            ROOM,
            role="lining_wall",
        )
    )
    _track(
        add_box(
            col_pa,
            "PA2_Jef_Garganta_E",
            (-24.55, -24.525, Y_NORTH, Y_NORTH + 0.08, Z_FLOOR, 6.52),
            mat_wall,
            WING,
            ROOM,
            role="lining_wall",
        )
    )
    _track(
        add_box(
            col_pa,
            "PA2_Jef_Garganta_Dintel",
            (-25.425, -24.525, Y_NORTH - 0.04, Y_NORTH + 0.08, 6.52, 6.55),
            mat_wall,
            WING,
            ROOM,
            role="lining_wall",
        )
    )

    # ------------------------------------------------------------------
    # 4. Reja exterior blanca (abre +160° al pasillo) y puerta mármol (abre +78° adentro al muro Este)
    # ------------------------------------------------------------------
    _track(
        add_security_grille_door(
            col_pa,
            "PA2_Jef_Reja_Entrada",
            axis="Y",
            fixed_coord=2.68,
            hinge_pos=-25.40,
            width=0.85,
            z0=Z_FLOOR,
            z1=6.52,
            open_deg=160.0,
            swing_sign=-1,
            dir_sign=1,
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )
    _track(
        add_door_assembly(
            col_pa,
            "PA2_Jef_Puerta_Entrada",
            axis="Y",
            fixed_coord=2.56,
            hinge_pos=-24.55,
            width=0.85,
            z0=Z_FLOOR,
            z1=6.52,
            open_deg=78.0,
            swing_sign=1,
            dir_sign=-1,
            mat_leaf=lib.mats["door_marmol"],
            mat_frame=mat_pvc,
            lib=lib,
            wing=WING,
            room=ROOM,
            louver_bot=True,
        )
    )

    # ------------------------------------------------------------------
    # 5. Elementos fijos en muros (Poster Este, Pizarra + Logos Sur, Caja/Canaleta/Avisos Oeste)
    # ------------------------------------------------------------------
    # 5A. Poster IUAC en muro Este (X=-24.44, mirando -X)
    poster_ob = clone_obj_to_room(
        col_pa,
        "PA2_Jef_Poster_IUAC",
        lib,
        "Jef_Poster_IUAC",
        target_pos=(-24.455, 1.56, 6.00),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="fixture",
        anchor="center",
        collision_group="Jef_Poster_IUAC",
    )
    _recalc_mesh_normals(poster_ob)
    _track(poster_ob)

    for tag, bnd in (
        ("FB", (-24.462, -24.446, 1.28, 1.84, 5.60, 5.62)),
        ("FT", (-24.462, -24.446, 1.28, 1.84, 6.38, 6.40)),
        ("FS", (-24.462, -24.446, 1.28, 1.30, 5.62, 6.38)),
        ("FN", (-24.462, -24.446, 1.82, 1.84, 5.62, 6.38)),
    ):
        _track(
            add_box(
                col_pa,
                f"PA2_Jef_Poster_IUAC_{tag}",
                bnd,
                mat_alu,
                WING,
                ROOM,
                role="fixture",
                collision_group="Jef_Poster_IUAC",
            )
        )

    # 5B. Pizarra acrílica en muro Sur (Y=0.66, mirando +Y, X[-25.57, -24.51])
    if lib.get_obj("Jef_Pizarra") is not None:
        src_piz_piv = Vector((-18.58, -5.781, 1.500))
        dst_piz_piv = Vector((-25.04, 0.675, 5.96))
        for suf in ("", "_FB", "_FL", "_FR", "_FT", "_Bandeja"):
            _track(
                _clone_part_around_pivot(
                    col_pa,
                    f"PA2_Jef_Pizarra{suf}",
                    lib,
                    f"Jef_Pizarra{suf}",
                    src_piz_piv,
                    dst_piz_piv,
                    rot_z=0.0,
                    role="fixture",
                    collision_group="Jef_Pizarra",
                )
            )
        _track(
            _clone_part_around_pivot(
                col_pa,
                "PA2_Jef_Pizarra_Borrador",
                lib,
                "Jef_Pizarra_Borrador",
                src_piz_piv,
                dst_piz_piv,
                rot_z=0.0,
                role="fixture",
                collision_group="Jef_Pizarra_Borrador",
                stack_on="Jef_Pizarra",
            )
        )
    else:
        _track(
            add_whiteboard(
                col_pa,
                "Jef_Pizarra",
                pos=(-25.04, 0.675, 5.96),
                normal_axis="+Y",
                w=1.06,
                h=0.72,
                lib=lib,
                wing=WING,
                room=ROOM,
                frame_kind="alu",
            )
        )

    # 5C. Logos 3D INAC / IUAC en muro Sur al Oeste de la pizarra
    _track(
        spawn_tpl(
            col_pa,
            "PA2_Jef_Logos_INAC_IUAC",
            lib,
            "Logos_Recepcion_3D",
            pos=(-25.96, 0.675, 6.06),
            rot_z=math.pi,
            wing=WING,
            room=ROOM,
            role="fixture",
            scale=0.26,
            collision_group="PA2_Jef_Logos_INAC_IUAC",
        )
    )

    # 5C-bis. Accesorios fotogramétricos reales: cartera negra en silla Este, mochila SO, cables Oeste/piso
    from .photogrammetry_base import add_cyl

    mat_cord_yel = make_pbr_mat("M1_PA_Jef_Cable_Amarillo", (0.85, 0.62, 0.02, 1.0), roughness=0.44)
    cartera_ob = place_real_asset_mesh(
        col_pa,
        "PA2_Jef_Cartera",
        "bk_leather_handbag",
        (-24.84, -24.60, 1.12, 1.36, 4.904, 5.14),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="uniform",
        align_z="min",
        collision_group="PA2_Jef_Cartera",
        stack_on="PA2_Jef_SillaVis_Este",
        tint_kwargs={
            "mat_prefix": "M1_Jef_Cartera",
            "saturation": 0.05,
            "value_mult": 0.14,
            "tint_roughness": 0.44,
            "skip_keywords": ("Metal", "Zipper"),
        },
    )
    if cartera_ob is not None:
        _track(cartera_ob)

    mochila_ob = place_real_asset_mesh(
        col_pa,
        "PA2_Jef_Mochila_Negra",
        "bk_backpack_black",
        (-26.32, -26.06, 0.72, 0.96, Z_FLOOR, 4.84),
        rot_euler=(0.0, 0.0, 1.85),
        wing=WING,
        room=ROOM,
        role="furniture",
        fit_mode="uniform",
        align_z="min",
        collision_group="PA2_Jef_Mochila",
    )
    if mochila_ob is not None:
        _track(mochila_ob)

    # Cable negro colgando en muro Oeste desde tablero eléctrico hacia tomacorriente
    _track(
        add_cyl(
            col_pa,
            "PA2_Jef_Cable_O_Vert",
            (-26.340, 1.75, 6.46),
            (-26.340, 1.73, 4.86),
            0.006,
            lib.mats["wire_black"],
            WING,
            ROOM,
            role="fixture",
            collision_group="Jef_Elec_O",
        )
    )
    _track(
        add_cyl(
            col_pa,
            "PA2_Jef_Cable_O_Toma",
            (-26.340, 1.73, 4.86),
            (-26.340, 1.64, 4.83),
            0.006,
            lib.mats["wire_black"],
            WING,
            ROOM,
            role="fixture",
            collision_group="Jef_Elec_O",
        )
    )

    cord_pts = [
        (-26.28, 1.60, Z_FLOOR + 0.009),
        (-25.98, 1.88, Z_FLOOR + 0.009),
        (-25.60, 1.80, Z_FLOOR + 0.009),
        (-25.25, 1.48, Z_FLOOR + 0.009),
        (-25.10, 1.24, Z_FLOOR + 0.009),
    ]
    for i_c in range(len(cord_pts) - 1):
        _track(
            add_cyl(
                col_pa,
                f"PA2_Jef_Cable_Amarillo_{i_c+1}",
                cord_pts[i_c],
                cord_pts[i_c + 1],
                0.009,
                mat_cord_yel,
                WING,
                ROOM,
                role="floor",
                segs=10,
            )
        )

    # 5D. Muro Oeste (X=-26.36): Tablero eléctrico real, canaleta vertical, tomacorriente real y 2 avisos
    caja_jef = place_real_asset_mesh(
        col_pa,
        "PA2_Jef_Caja_O",
        "bk_electrical_panel",
        (-26.360, -26.295, 1.38, 1.78, 6.18, 6.48),
        rot_euler=(0.0, 0.0, 0.5 * math.pi),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="stretch",
        align_x="min",
        collision_group="Jef_Elec_O",
        tint_kwargs={
            "mat_prefix": "M1_Jef_CajaElec_",
            "tint_rgba": (0.86, 0.87, 0.89, 1.0),
            "tint_mix": 0.45,
        },
    )
    if caja_jef is not None:
        _track(caja_jef)
    _track(
        add_box(
            col_pa,
            "PA2_Jef_Canaleta_O",
            (-26.360, -26.342, 1.565, 1.595, 4.88, 6.18),
            mat_pvc,
            WING,
            ROOM,
            role="fixture",
            collision_group="Jef_Elec_O",
        )
    )
    toma_jef = place_real_asset_mesh(
        col_pa,
        "PA2_Jef_Toma_O",
        "bk_wall_outlet",
        (-26.360, -26.322, 1.52, 1.64, 4.76, 4.88),
        rot_euler=(0.5 * math.pi, 0.0, 0.5 * math.pi),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="stretch",
        align_x="min",
        collision_group="Jef_Elec_O",
    )
    if toma_jef is not None:
        _track(toma_jef)
    _track(
        add_box(
            col_pa,
            "PA2_Jef_Aviso_N_1",
            (-26.360, -26.345, 1.98, 2.24, 6.02, 6.30),
            mat_pvc,
            WING,
            ROOM,
            role="fixture",
            collision_group="Jef_Aviso_N_1",
        )
    )
    _track(
        add_box(
            col_pa,
            "PA2_Jef_Aviso_N_2",
            (-26.360, -26.345, 1.98, 2.24, 5.70, 5.98),
            mat_pvc,
            WING,
            ROOM,
            role="fixture",
            collision_group="Jef_Aviso_N_2",
        )
    )

    # ------------------------------------------------------------------
    # 6. Mobiliario central y accesorios (escala 1:1, cero colisiones AABB)
    # ------------------------------------------------------------------
    _track(_build_jef_desk(col_pa, mat_orange, mat_metal_grey))

    # Silla ejecutiva negra detrás del escritorio mirando +Y (frente local -Y -> rot_z=pi)
    _track(
        spawn_tpl(
            col_pa,
            "PA2_Jef_SillaExec",
            lib,
            "Coord_Tpl_chair_exec",
            pos=(-25.58, 1.085, Z_FLOOR),
            rot_z=math.pi,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group="PA2_Jef_SillaExec",
        )
    )

    # Silla visitante frente al escritorio mirando -Y (frente local +Y -> rot_z=pi)
    _track(
        spawn_tpl(
            col_pa,
            "PA2_Jef_SillaVis_Frente",
            lib,
            "PA_Tpl_Silla_Escolar",
            pos=(-25.70, 2.27, Z_FLOOR),
            rot_z=math.pi,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group="PA2_Jef_SillaVis_Frente",
        )
    )

    # Silla visitante lateral Este mirando -X (rot_z=+pi/2)
    _track(
        spawn_tpl(
            col_pa,
            "PA2_Jef_SillaVis_Este",
            lib,
            "PA_Tpl_Silla_Escolar",
            pos=(-24.72, 1.24, Z_FLOOR),
            rot_z=0.5 * math.pi,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group="PA2_Jef_SillaVis_Este",
        )
    )

    # Accesorios sobre tablero de escritorio (Z=5.212, stack_on="Jef_Desk")
    _track(
        spawn_tpl(
            col_pa,
            "PA2_Jef_BandejaDoc",
            lib,
            "PA_Tpl_BandejaDoc_BK",
            pos=(-25.35, 1.70, 5.212),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=5.212,
            collision_group="PA2_Jef_BandejaDoc",
            stack_on="Jef_Desk",
        )
    )
    _track(
        spawn_tpl(
            col_pa,
            "PA2_Jef_Carpetas",
            lib,
            "PA_Tpl_Carpetas_BK",
            pos=(-25.92, 1.80, 5.212),
            rot_z=0.5 * math.pi,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=5.212,
            collision_group="PA2_Jef_Carpetas",
            stack_on="Jef_Desk",
        )
    )
    _track(
        spawn_tpl(
            col_pa,
            "PA2_Jef_Lapicero",
            lib,
            "PA_Tpl_Lapicero_BK",
            pos=(-25.94, 1.58, 5.212),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=5.212,
            collision_group="PA2_Jef_Lapicero",
            stack_on="Jef_Desk",
        )
    )

    # Papelera en esquina Noroeste
    _track(
        spawn_tpl(
            col_pa,
            "PA2_Jef_Papelera",
            lib,
            "PA_Tpl_Papelera_BK",
            pos=(-26.20, 2.34, Z_FLOOR),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group="PA2_Jef_Papelera",
        )
    )

    bpy.context.view_layer.update()
    collisions = check_room_aabb_collisions(col_pa, ROOM, margin=-0.008)
    assert not collisions, f"Colisiones detectadas en Jefatura: {collisions}"

    summary = {
        "wing": WING,
        "room": ROOM,
        "objects_created": len(created),
        "cavity_bounds": {
            "x": [X_WEST, X_EAST],
            "y": [Y_SOUTH, Y_NORTH],
            "z": [Z_FLOOR, Z_CEIL],
        },
        "outer_envelope": [X_WEST - 0.02, X_EAST + 0.02, Y_SOUTH - 0.02, Y_NORTH + 0.36, 4.440, Z_CEIL + 0.04],
        "lights_count": 1,
        "aabb_collisions": len(collisions),
        "collisions": collisions,
    }
    stats.setdefault("pa_rooms", {})[ROOM] = summary
    return summary
