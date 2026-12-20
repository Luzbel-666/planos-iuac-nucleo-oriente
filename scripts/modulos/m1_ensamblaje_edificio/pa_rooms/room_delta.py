"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_delta.py

Reconstrucción arquitectónica, fotogramétrica y mobiliario 1:1 del sector PA5B:
  1. Vestíbulo Norte: X[-5.76, -4.05], Y[26.46, 27.45], Z[4.620, 7.040]
     detrás de Int5A_Puerta_Marmol_Norte (Y=26.34, X[-5.78, -4.18]).
  2. Aula Delta: X[-5.45, -1.75], Y[27.45, 31.40], Z[4.620, 7.300] (3.70 × 3.95 × 2.68 m)
     calibrada contra 12_aula_delta_1.jpeg y 13_aula_delta_2.jpeg.
"""
from __future__ import annotations

import math
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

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
    check_room_aabb_collisions,
    clone_obj_to_room,
    place_real_asset_mesh,
    spawn_tpl,
    tag_obj,
)

WING = "PA5B"
ROOM = "delta"
Z_FLOOR = 4.620
Z_VEST_CEIL = 7.040
Z_DELTA_CEIL = 7.300


def _recalc_mesh_normals(obj: bpy.types.Object | None) -> None:
    """Recalcula normales exteriores tras hornear mallas fuente con escala negativa."""
    if obj is None or obj.type != "MESH" or obj.data is None:
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def _add_door_sign_plaque(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    pivot: tuple[float, float, float],
    rz: float,
    wing: str,
    room: str,
) -> bpy.types.Object:
    """Coloca el cartel adhesivo 'AULA DELTA' en la cara exterior (-Y local) de la hoja."""
    mat_sign = bpy.data.materials.get("Mat_CartelPuerta_Delta") or lib.mats["pvc_white"]
    x0, x1 = -0.55, -0.29
    y0, y1 = -0.0245, -0.0212
    z0, z1 = 1.450, 1.635

    bm = bmesh.new()
    # Vértices en espacio local de la hoja (origen en la bisagra)
    v_bl_f = bm.verts.new((x0, y0, z0))
    v_br_f = bm.verts.new((x1, y0, z0))
    v_tr_f = bm.verts.new((x1, y0, z1))
    v_tl_f = bm.verts.new((x0, y0, z1))
    v_bl_b = bm.verts.new((x0, y1, z0))
    v_br_b = bm.verts.new((x1, y1, z0))
    v_tr_b = bm.verts.new((x1, y1, z1))
    v_tl_b = bm.verts.new((x0, y1, z1))

    f_front = bm.faces.new((v_bl_f, v_br_f, v_tr_f, v_tl_f))  # normal -Y local (hacia Vestíbulo)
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

    me = bpy.data.meshes.new("Delta_Puerta_Cartel_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_sign)

    ob = bpy.data.objects.new("Delta_Puerta_Cartel", me)
    ob.location = pivot
    ob.rotation_euler = (0.0, 0.0, rz)
    col_pa.objects.link(ob)
    return tag_obj(ob, wing, room, "door", collision_group="Delta_Puerta_Leaf")


def build_delta(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    stats: dict[str, Any],
) -> dict[str, Any]:
    created: list[bpy.types.Object] = []

    mat_floor = lib.mats["floor_ceramica"]
    mat_wall = lib.mats["wall_white"]
    mat_baseboard = lib.mats["baseboard_black"]
    mat_ceil_smooth = lib.mats["ceiling_smooth"]
    mat_ceil_tile = lib.mats["ceiling_tile"]
    mat_ceil_grid = lib.mats["ceiling_grid"]
    mat_pvc = lib.mats["pvc_white"]
    mat_metal = lib.mats["metal_black"]

    # -----------------------------------------------------------------------
    # 1. Pisos 45×45 cm cerámica beige (sin solape coplanar en Y=27.42)
    # -----------------------------------------------------------------------
    created.append(
        add_box(
            col_pa,
            "fl_delta_vestibulo",
            (-5.78, -4.02, 26.38, 27.42, 4.598, Z_FLOOR),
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
            "fl_delta_aula",
            (-5.50, -1.70, 27.42, 31.45, 4.598, Z_FLOOR),
            mat_floor,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )

    # -----------------------------------------------------------------------
    # 2. Techos y luminarias (prefijos Techo_* / Panel_L_* para cutaway_pa)
    # -----------------------------------------------------------------------
    created.append(
        add_box(
            col_pa,
            "Techo_Delta_Vestibulo",
            (-5.78, -4.02, 26.38, 27.45, Z_VEST_CEIL, Z_VEST_CEIL + 0.04),
            mat_ceil_smooth,
            WING,
            ROOM,
            role="ceiling",
        )
    )
    created.extend(
        add_ceiling_light(
            col_pa,
            "Panel_L_Delta_Vest",
            pos=(-4.90, 26.95, Z_VEST_CEIL),
            style="round_surface",
            sx=0.24,
            sy=0.24,
            energy=45.0,
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )

    created.extend(
        add_modular_ceiling(
            col_pa,
            "Techo_Delta",
            x0=-5.50,
            x1=-1.75,
            y0=27.42,
            y1=31.45,
            z=Z_DELTA_CEIL,
            mat_tile=mat_ceil_tile,
            mat_grid=mat_ceil_grid,
            wing=WING,
            room=ROOM,
            tile_x=0.60,
            tile_y=1.20,
        )
    )
    for idx_l, ly in enumerate((28.60, 30.25), start=1):
        created.extend(
            add_ceiling_light(
                col_pa,
                f"Panel_L_Delta_{idx_l}",
                pos=(-3.60, ly, Z_DELTA_CEIL),
                style="linear",
                sx=1.20,
                sy=0.14,
                energy=95.0,
                lib=lib,
                wing=WING,
                room=ROOM,
                rot_z=0.5 * math.pi,
            )
        )

    # -----------------------------------------------------------------------
    # 3. Muros interiores cerrados (cero estuco azul interior) + rodapiés
    # -----------------------------------------------------------------------
    # 3A. Vestíbulo Norte (Z[4.620, 7.040])
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Delta_Vestibulo_MuroO",
            axis="X",
            fixed_coord=-5.76,
            thickness=0.06,
            s0=26.38,
            s1=27.45,
            z0=Z_FLOOR,
            z1=Z_VEST_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_baseboard,
            baseboard_side=1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Delta_Vestibulo_MuroE",
            axis="X",
            fixed_coord=-4.05,
            thickness=0.06,
            s0=26.38,
            s1=27.45,
            z0=Z_FLOOR,
            z1=Z_VEST_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_baseboard,
            baseboard_side=-1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Delta_Vestibulo_MuroS",
            axis="Y",
            fixed_coord=26.42,
            thickness=0.06,
            s0=-5.76,
            s1=-4.05,
            z0=Z_FLOOR,
            z1=Z_VEST_CEIL,
            openings=[
                {"s0": -5.73, "s1": -4.22, "z0": Z_FLOOR, "z1": 6.68, "tag": "VestEntry", "skip_baseboard": True}
            ],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_baseboard,
            baseboard_side=1,
        )
    )
    # Cierre esquina Noroeste del Vestíbulo (X[-5.76, -5.52]) + rodapiés cara Norte del Vestíbulo
    created.append(
        add_box(
            col_pa,
            "Delta_Vestibulo_Cierre_NO",
            (-5.76, -5.52, 27.42, 27.48, Z_FLOOR, Z_VEST_CEIL),
            mat_wall,
            WING,
            ROOM,
            role="lining_wall",
        )
    )
    created.append(
        add_box(
            col_pa,
            "Delta_Vestibulo_Rod_NO",
            (-5.73, -5.35, 27.405, 27.42, Z_FLOOR, Z_FLOOR + 0.10),
            mat_baseboard,
            WING,
            ROOM,
            role="baseboard",
        )
    )
    created.append(
        add_box(
            col_pa,
            "Delta_Vestibulo_Rod_NE",
            (-4.45, -4.08, 27.405, 27.42, Z_FLOOR, Z_FLOOR + 0.10),
            mat_baseboard,
            WING,
            ROOM,
            role="baseboard",
        )
    )

    # 3B. Aula Delta (Z[4.620, 7.300])
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Delta_MuroO",
            axis="X",
            fixed_coord=-5.49,
            thickness=0.08,
            s0=27.41,
            s1=31.45,
            z0=Z_FLOOR,
            z1=Z_DELTA_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_baseboard,
            baseboard_side=1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Delta_MuroN",
            axis="Y",
            fixed_coord=31.44,
            thickness=0.08,
            s0=-5.53,
            s1=-1.68,
            z0=Z_FLOOR,
            z1=Z_DELTA_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_baseboard,
            baseboard_side=-1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Delta_MuroS",
            axis="Y",
            fixed_coord=27.45,
            thickness=0.06,
            s0=-5.53,
            s1=-1.68,
            z0=Z_FLOOR,
            z1=Z_DELTA_CEIL,
            openings=[
                {"s0": -5.35, "s1": -4.45, "z0": Z_FLOOR, "z1": 6.66, "tag": "Entry", "skip_baseboard": True}
            ],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_baseboard,
            baseboard_side=1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "Delta_MuroE",
            axis="X",
            fixed_coord=-1.71,
            thickness=0.08,
            s0=27.41,
            s1=31.45,
            z0=Z_FLOOR,
            z1=Z_DELTA_CEIL,
            openings=[
                {
                    "s0": 27.95,
                    "s1": 31.25,
                    "z0": 6.28,
                    "z1": Z_DELTA_CEIL,
                    "tag": "AlcoveE",
                    "recess_depth": 0.18,
                    "recess_back_t": 0.02,
                    "recess_dir": 1,
                }
            ],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_baseboard,
            baseboard_side=-1,
        )
    )
    # Tapa superior del espesor del muro Este sobre el nicho rehundido (X[-1.75, -1.67], Z[7.30, 7.33])
    created.append(
        add_box(
            col_pa,
            "Delta_MuroE_AlcoveTopCap",
            (-1.75, -1.67, 27.92, 31.28, Z_DELTA_CEIL, Z_DELTA_CEIL + 0.03),
            mat_wall,
            WING,
            ROOM,
            role="lining_wall",
        )
    )

    # -----------------------------------------------------------------------
    # 4. Puerta marmolada abriendo hacia adentro (+Y, -65° desde bisagra Este X=-4.45)
    # -----------------------------------------------------------------------
    created.extend(
        add_door_assembly(
            col_pa,
            "Delta_Puerta",
            axis="Y",
            fixed_coord=27.45,
            hinge_pos=-4.45,
            width=0.90,
            z0=Z_FLOOR,
            z1=6.66,
            open_deg=65.0,
            swing_sign=-1,
            dir_sign=-1,
            mat_leaf=lib.mats["door_marmol"],
            mat_frame=mat_pvc,
            lib=lib,
            wing=WING,
            room=ROOM,
        )
    )
    created.append(
        _add_door_sign_plaque(
            col_pa,
            lib,
            pivot=(-4.48, 27.45, Z_FLOOR + 0.005),
            rz=-math.radians(65.0),
            wing=WING,
            room=ROOM,
        )
    )

    # -----------------------------------------------------------------------
    # 5. Muro Sur: pizarra madera, bajante PVC, carta aeronáutica y toma eléctrica
    # -----------------------------------------------------------------------
    created.extend(
        add_whiteboard(
            col_pa,
            "Delta_Pizarra",
            pos=(-2.78, 27.485, 6.24),
            normal_axis="+Y",
            w=1.24,
            h=1.22,
            lib=lib,
            wing=WING,
            room=ROOM,
            frame_kind="wood",
        )
    )
    created.append(
        add_box(
            col_pa,
            "Delta_Pizarra_Borrador",
            (-2.82, -2.71, 27.515, 27.550, 5.630, 5.660),
            mat_metal,
            WING,
            ROOM,
            role="fixture",
            collision_group="Delta_Pizarra",
        )
    )
    toma_s = place_real_asset_mesh(
        col_pa,
        "Delta_Toma_Sur",
        "bk_wall_outlet",
        (-3.18, -3.06, 27.480, 27.518, 4.960, 5.040),
        rot_euler=(-0.5 * math.pi, 0.0, 0.0),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="stretch",
        align_y="min",
        collision_group="Delta_Toma_Sur",
    )
    if toma_s is not None:
        created.append(toma_s)

    # Bajante vertical PVC blanco + acople (despejando hoja puerta X <= -4.45 y carta X >= -4.128)
    created.append(
        add_cyl(
            col_pa,
            "PA5B_Delta_Bajante_PVC",
            (-4.28, 27.54, Z_FLOOR),
            (-4.28, 27.54, Z_DELTA_CEIL),
            0.050,
            mat_pvc,
            WING,
            ROOM,
            role="fixture",
            segs=20,
            collision_group="Delta_Bajante",
        )
    )
    created.append(
        add_cyl(
            col_pa,
            "PA5B_Delta_Bajante_Acople",
            (-4.28, 27.54, 5.640),
            (-4.28, 27.54, 5.740),
            0.068,
            mat_pvc,
            WING,
            ROOM,
            role="fixture",
            segs=20,
            collision_group="Delta_Bajante",
        )
    )

    # Carta Aeronáutica de Venezuela con marco aluminio montada delante del bajante PVC
    carta_delta = (-7.63, 8.446, 4.620)
    carta_obj = clone_obj_to_room(
        col_pa,
        "PA5B_Delta_Carta_Aeronautica",
        lib,
        "Delta_Carta_Aeronautica",
        target_pos=(-4.15, 27.632, 5.81),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="fixture",
        anchor="bottom_center",
        collision_group="Delta_Carta",
    )
    _recalc_mesh_normals(carta_obj)
    if carta_obj is not None:
        if carta_obj.type == "MESH" and carta_obj.data is not None:
            if carta_obj.data.users > 1:
                carta_obj.data = carta_obj.data.copy()
            for idx_m, m in enumerate(carta_obj.data.materials):
                if m is not None and "Aluminio" not in m.name and "Marco" not in m.name:
                    carta_obj.data.materials[idx_m] = boost_graphic_material(m)
        created.append(carta_obj)
    for tag_st, sx0 in (("O", -4.40), ("E", -3.90)):
        created.append(
            add_box(
                col_pa,
                f"PA5B_Delta_Carta_Soporte_{tag_st}",
                (sx0 - 0.015, sx0 + 0.015, 27.49, 27.624, 6.13, 6.17),
                mat_metal,
                WING,
                ROOM,
                role="lining_wall",
            )
        )

    for suffix in ("FB", "FL", "FR", "FT"):
        src_n = f"Delta_Carta_Aeronautica_{suffix}"
        fr_obj = clone_obj_to_room(
            col_pa,
            f"PA5B_{src_n}",
            lib,
            src_n,
            wing=WING,
            room=ROOM,
            role="fixture",
            delta=carta_delta,
            collision_group="Delta_Carta",
        )
        _recalc_mesh_normals(fr_obj)
        if fr_obj is not None:
            created.append(fr_obj)

    # -----------------------------------------------------------------------
    # 6. Muro Este: Split A/C en nicho rehundido, protector, caja eléctrica, tuberías y silla
    # -----------------------------------------------------------------------
    ac_obj = spawn_tpl(
        col_pa,
        "Delta_SplitAC",
        lib,
        "PA_Tpl_Split_AC",
        pos=(-1.492, 29.55, 6.82),
        rot_z=0.5 * math.pi,
        wing=WING,
        room=ROOM,
        role="fixture",
        scale=None,
        collision_group="Delta_SplitAC",
    )
    if ac_obj is not None:
        created.append(ac_obj)

    # Protector negro montado sobre pared fondo del nicho (X=-1.49) bajo extremo Sur del Split A/C
    created.append(
        add_box(
            col_pa,
            "PA5B_Delta_ProtectorAC",
            (-1.545, -1.490, 29.16, 29.26, 6.36, 6.50),
            mat_metal,
            WING,
            ROOM,
            role="fixture",
            collision_group="Delta_ProtectorAC",
        )
    )
    created.append(
        add_cyl(
            col_pa,
            "PA5B_Delta_Cable_AC",
            (-1.510, 29.21, 6.50),
            (-1.510, 29.21, 6.662),
            0.006,
            mat_pvc,
            WING,
            ROOM,
            role="fixture",
            segs=8,
            collision_group="Delta_ProtectorAC",
        )
    )

    from . import photogrammetry_base as _pb

    mat_caja_borde = _pb.make_pbr_mat("M1_PA_Delta_Caja_Marco", (0.76, 0.77, 0.79, 1.0), roughness=0.45)
    mat_canal_gris = _pb.make_pbr_mat("M1_PA_Delta_Canal_Gris", (0.28, 0.30, 0.32, 1.0), roughness=0.52)
    caja_delta = place_real_asset_mesh(
        col_pa,
        "PA5B_Delta_CajaElec_E",
        "bk_electrical_panel",
        (-1.815, -1.748, 27.625, 27.975, 5.165, 5.575),
        rot_euler=(0.0, 0.0, -0.5 * math.pi),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="stretch",
        align_x="max",
        collision_group="Delta_CajaElec",
        tint_kwargs={
            "mat_prefix": "M1_Delta_CajaElec_",
            "tint_rgba": (0.82, 0.84, 0.86, 1.0),
            "tint_mix": 0.48,
        },
    )
    if caja_delta is not None:
        created.append(caja_delta)
    created.append(
        add_box(
            col_pa,
            "PA5B_Delta_Canaleta_E",
            (-1.78, -1.75, 28.10, 31.38, 5.68, 5.71),
            mat_pvc,
            WING,
            ROOM,
            role="fixture",
            collision_group="Delta_Canaleta_E",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA5B_Delta_Caja_E",
            (-1.79, -1.75, 28.50, 28.62, 5.64, 5.76),
            mat_pvc,
            WING,
            ROOM,
            role="fixture",
            collision_group="Delta_Canaleta_E",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA5B_Delta_Tuberia_E1",
            (-1.795, -1.75, 27.48, 31.39, 4.78, 4.835),
            mat_canal_gris,
            WING,
            ROOM,
            role="fixture",
            collision_group="Delta_Tuberia_E",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA5B_Delta_Tuberia_E2",
            (-1.795, -1.75, 27.48, 31.39, 4.845, 4.895),
            mat_metal,
            WING,
            ROOM,
            role="fixture",
            collision_group="Delta_Tuberia_E",
        )
    )

    silla_aux = spawn_tpl(
        col_pa,
        "PA5B_Delta_SillaAux_SE",
        lib,
        "PA_Tpl_Silla_Escolar",
        pos=(-2.06, 27.84, Z_FLOOR),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="furniture",
        scale=None,
        ground_z=Z_FLOOR,
        collision_group="Delta_SillaAux_SE",
    )
    if silla_aux is not None:
        created.append(silla_aux)

    # -----------------------------------------------------------------------
    # 7. 11 pupitres estudiantes mirando hacia pizarra Sur (-Y, rot_z=pi)
    # -----------------------------------------------------------------------
    desk_specs: list[tuple[str, float, float, str]] = []
    # Bloque Este 3×3 (fila central con 2 topes grises según 12_aula_delta_1 y 13_aula_delta_2)
    grey_slots = {(-3.46, 29.66), (-2.18, 29.66)}
    idx_d = 1
    for cx in (-3.46, -2.82, -2.18):
        for cy in (28.72, 29.66, 30.60):
            tpl = "PA_Tpl_Pupitre_grey" if (cx, cy) in grey_slots else "PA_Tpl_Pupitre_wood"
            desk_specs.append((f"Delta_Pupitre_{idx_d:02d}", cx, cy, tpl))
            idx_d += 1
    # Columna Oeste (2 pupitres al norte del abatimiento de puerta)
    for cy in (29.76, 30.72):
        desk_specs.append((f"Delta_Pupitre_{idx_d:02d}", -4.72, cy, "PA_Tpl_Pupitre_wood"))
        idx_d += 1

    for d_name, dx, dy, tpl_name in desk_specs:
        ob_d = spawn_tpl(
            col_pa,
            d_name,
            lib,
            tpl_name,
            pos=(dx, dy, Z_FLOOR),
            rot_z=math.pi,
            wing=WING,
            room=ROOM,
            role="furniture",
            scale=None,
            ground_z=Z_FLOOR,
            collision_group=d_name,
        )
        if ob_d is not None:
            created.append(ob_d)

    bpy.context.view_layer.update()
    collisions = check_room_aabb_collisions(col_pa, ROOM, margin=-0.008)

    summary = {
        "wing": WING,
        "room": ROOM,
        "objects_created": len(created),
        "desks_count": len(desk_specs),
        "vestibulo_bounds": [-5.76, -4.05, 26.42, 27.45, Z_FLOOR, Z_VEST_CEIL],
        "aula_bounds": [-5.45, -1.75, 27.48, 31.40, Z_FLOOR, Z_DELTA_CEIL],
        "aabb_collisions": len(collisions),
        "collisions": collisions,
    }
    stats.setdefault("pa_rooms", {})[ROOM] = summary
    return summary
