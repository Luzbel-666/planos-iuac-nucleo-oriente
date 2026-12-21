"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_coordinacion.py

Reconstrucción arquitectónica, fotogramétrica y mobiliario 1:1 del Ala PA3:
  1. Coordinación (Docencia y Control de Estudios):
     X[-27.42, -22.92], Y[19.50, 23.34], Z[4.462, 7.462] (4.50 × 3.84 × 3.00 m),
     calibrada contra 04_coordinacion_1.jpeg y 05_coordinacion_2.jpeg.
  2. Zona Noroeste:
     X[-27.46, -23.74], Y[14.38, 19.36], Z[4.462, 7.320] (3.72 × 4.98 × 2.858 m),
     con dos vanos de puerta en muro Este alineados a Int4_GNB_Puerta_O1 y O2.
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
    add_security_grille_door,
    add_wall_with_openings,
    check_room_aabb_collisions,
    get_or_reuse_mat,
    make_pbr_mat,
    place_real_asset_mesh,
    spawn_real_asset_tpl,
    spawn_tpl,
    tag_obj,
)

WING = "PA3"
ROOM_COORD = "coordinacion"
ROOM_NW = "zona_noroeste"

Z_FLOOR = 4.462
Z_COORD_CEIL = 8.000
Z_NW_CEIL = 7.320


def _add_coord_door_sign(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
) -> bpy.types.Object:
    """Coloca el cartel 'IUAC DOCENCIA Y CONTROL DE ESTUDIOS' en la cara Sur (-Y) de la hoja."""
    mat_sign = bpy.data.materials.get("Mat_CartelPuerta_Coord") or lib.mats["pvc_white"]
    # Hoja cerrada en X[-25.05, -24.21], Y[4.689, 4.731], Z[4.467, 6.515]
    x0, x1 = -24.76, -24.50
    y0, y1 = 4.6855, 4.6888
    z0, z1 = Z_FLOOR + 1.450, Z_FLOOR + 1.635

    bm = bmesh.new()
    v_bl_f = bm.verts.new((x0, y0, z0))
    v_br_f = bm.verts.new((x1, y0, z0))
    v_tr_f = bm.verts.new((x1, y0, z1))
    v_tl_f = bm.verts.new((x0, y0, z1))
    v_bl_b = bm.verts.new((x0, y1, z0))
    v_br_b = bm.verts.new((x1, y1, z0))
    v_tr_b = bm.verts.new((x1, y1, z1))
    v_tl_b = bm.verts.new((x0, y1, z1))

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

    me = bpy.data.meshes.new("PA3_Coord_Puerta_Cartel_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_sign)

    ob = bpy.data.objects.new("PA3_Coord_Puerta_Cartel", me)
    col_pa.objects.link(ob)
    return tag_obj(ob, WING, ROOM_COORD, "door", collision_group="PA3_Coord_Puerta_Leaf")


def _build_coord_room(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
) -> list[bpy.types.Object]:
    created: list[bpy.types.Object] = []

    mat_floor = lib.mats["floor_ceramica"]
    mat_ceil_smooth = lib.mats["ceiling_smooth"]
    mat_wall = lib.mats["wall_white"]
    mat_bb = lib.mats["baseboard_black"]
    mat_pvc = lib.mats["pvc_white"]
    mat_metal = lib.mats["metal_black"]
    mat_cubiculo = lib.mats["cubiculo_wood"]
    mat_marmol = lib.mats["door_marmol"]
    mat_led = lib.mats["led_neutro"]

    mat_wood_miel = get_or_reuse_mat(
        "PA_Madera_Pupitre_Miel",
        lambda: make_pbr_mat("M1_PA_Coord_Madera_Miel", (0.64, 0.44, 0.22, 1.0), roughness=0.45),
    )
    mat_grey_light = get_or_reuse_mat(
        "PA_Armario_Gris_Claro",
        lambda: make_pbr_mat("M1_PA_Coord_Gris_Claro", (0.68, 0.69, 0.71, 1.0), roughness=0.48),
    )
    mat_grey_mid = get_or_reuse_mat(
        "PA_Gabinete_Gris_Medio",
        lambda: make_pbr_mat("M1_PA_Coord_Gris_Medio", (0.42, 0.44, 0.46, 1.0), roughness=0.50),
    )
    mat_cloth_blue = get_or_reuse_mat(
        "PA_Silla_Tela_AzulRey",
        lambda: make_pbr_mat("M1_PA_Coord_Mantel_Azul", (0.06, 0.16, 0.56, 1.0), roughness=0.82),
    )

    # ------------------------------------------------------------------
    # 1. Piso cerámica 45×45, techo liso Z=8.000 y 2 luminarias downlight
    # ------------------------------------------------------------------
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Piso",
            (-27.80, -23.82, 4.68, 8.66, 4.440, Z_FLOOR),
            mat_floor,
            WING,
            ROOM_COORD,
            role="floor",
            uv_tile=0.45,
        )
    )
    created.append(
        add_box(
            col_pa,
            "Techo_Coord",
            (-27.80, -23.82, 4.68, 8.66, Z_COORD_CEIL, Z_COORD_CEIL + 0.04),
            mat_ceil_smooth,
            WING,
            ROOM_COORD,
            role="ceiling",
        )
    )
    for idx_l, lx in enumerate((-26.55, -24.95), start=1):
        created.extend(
            add_ceiling_light(
                col_pa,
                f"Panel_L_Coord_{idx_l}",
                pos=(lx, 6.67, Z_COORD_CEIL),
                style="round_surface",
                sx=0.30,
                sy=0.30,
                energy=78.0,
                lib=lib,
                wing=WING,
                room=ROOM_COORD,
            )
        )

    # ------------------------------------------------------------------
    # 2. Muros perimetrales blancos + rodapié negro + 3 nichos reales Oeste
    # ------------------------------------------------------------------
    west_niches = [
        {
            "s0": 5.35,
            "s1": 6.05,
            "z0": 5.74,
            "z1": 6.58,
            "tag": "Niche1",
            "recess_depth": 0.10,
            "recess_dir": -1,
            "recess_back_t": 0.02,
            "recess_trim_t": 0.025,
        },
        {
            "s0": 6.35,
            "s1": 7.05,
            "z0": 5.74,
            "z1": 6.58,
            "tag": "Niche2",
            "recess_depth": 0.10,
            "recess_dir": -1,
            "recess_back_t": 0.02,
            "recess_trim_t": 0.025,
        },
        {
            "s0": 7.35,
            "s1": 8.05,
            "z0": 5.74,
            "z1": 6.58,
            "tag": "Niche3",
            "recess_depth": 0.10,
            "recess_dir": -1,
            "recess_back_t": 0.02,
            "recess_trim_t": 0.025,
        },
    ]
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA3_Coord_Muro_O",
            axis="X",
            fixed_coord=-27.77,
            thickness=0.06,
            s0=4.68,
            s1=8.66,
            z0=Z_FLOOR,
            z1=Z_COORD_CEIL,
            openings=west_niches,
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM_COORD,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA3_Coord_Muro_N",
            axis="Y",
            fixed_coord=8.63,
            thickness=0.06,
            s0=-27.74,
            s1=-23.88,
            z0=Z_FLOOR,
            z1=Z_COORD_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM_COORD,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA3_Coord_Muro_E",
            axis="X",
            fixed_coord=-23.85,
            thickness=0.06,
            s0=4.68,
            s1=8.66,
            z0=Z_FLOOR,
            z1=Z_COORD_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM_COORD,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA3_Coord_Muro_S",
            axis="Y",
            fixed_coord=4.71,
            thickness=0.06,
            s0=-27.74,
            s1=-23.88,
            z0=Z_FLOOR,
            z1=Z_COORD_CEIL,
            openings=[
                {
                    "s0": -25.08,
                    "s1": -24.18,
                    "z0": Z_FLOOR,
                    "z1": 6.56,
                    "tag": "Entry",
                    "skip_baseboard": True,
                }
            ],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM_COORD,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )

    # ------------------------------------------------------------------
    # 3. Entrada SE hacia Pasillo Principal: reja blanca exterior + puerta marmolada + cartel
    # ------------------------------------------------------------------
    created.append(
        add_security_grille_door(
            col_pa,
            "PA3_Coord_Reja_Ext",
            axis="Y",
            fixed_coord=4.50,
            hinge_pos=-25.08,
            width=0.90,
            z0=Z_FLOOR,
            z1=6.56,
            open_deg=162.0,
            swing_sign=1,
            dir_sign=1,
            lib=lib,
            wing=WING,
            room=ROOM_COORD,
        )
    )
    created.extend(
        add_door_assembly(
            col_pa,
            "PA3_Coord_Puerta",
            axis="Y",
            fixed_coord=4.71,
            hinge_pos=-24.18,
            width=0.90,
            z0=Z_FLOOR,
            z1=6.56,
            open_deg=0.0,
            swing_sign=-1,
            dir_sign=-1,
            mat_leaf=mat_marmol,
            mat_frame=mat_pvc,
            lib=lib,
            wing=WING,
            room=ROOM_COORD,
            louver_bot=True,
        )
    )
    created.append(_add_coord_door_sign(col_pa, lib))

    # ------------------------------------------------------------------
    # 4. Equipos y props en nichos Oeste y muro Norte (role="fixture")
    # ------------------------------------------------------------------
    libros = spawn_tpl(
        col_pa,
        "PA3_Coord_Nicho1_Libros",
        lib,
        "PA_Tpl_Libros_BK",
        pos=(-27.79, 5.70, 5.742),
        rot_z=-0.5 * math.pi,
        wing=WING,
        room=ROOM_COORD,
        role="fixture",
        ground_z=5.742,
        collision_group="PA3_Coord_Nicho1_Libros",
    )
    if libros is not None:
        created.append(libros)

    ac_obj = spawn_tpl(
        col_pa,
        "PA3_Coord_SplitAC",
        lib,
        "PA_Tpl_Split_AC",
        pos=(-27.735, 6.70, 6.95),
        rot_z=-0.5 * math.pi,
        wing=WING,
        room=ROOM_COORD,
        role="fixture",
        collision_group="PA3_Coord_SplitAC",
    )
    if ac_obj is not None:
        created.append(ac_obj)

    created.append(
        add_box(
            col_pa,
            "PA3_Coord_ProtectorAC",
            (-27.73, -27.68, 7.12, 7.20, 6.63, 6.73),
            mat_metal,
            WING,
            ROOM_COORD,
            role="fixture",
            collision_group="PA3_Coord_ProtectorAC",
        )
    )
    created.append(
        add_cyl(
            col_pa,
            "PA3_Coord_ProtectorAC_Cable",
            (-27.705, 7.14, 6.73),
            (-27.705, 7.14, 6.80),
            0.005,
            mat_pvc,
            WING,
            ROOM_COORD,
            role="fixture",
            segs=8,
            collision_group="PA3_Coord_ProtectorAC",
        )
    )

    for idx_p, (py, rz) in enumerate(((7.56, 0.0), (7.84, math.pi)), start=1):
        pl = spawn_tpl(
            col_pa,
            f"PA3_Coord_Nicho3_Planta_{idx_p}",
            lib,
            "PA_Tpl_Planta_Maceta_Peq",
            pos=(-27.79, py, 5.745),
            rot_z=rz,
            wing=WING,
            room=ROOM_COORD,
            role="fixture",
            scale=0.58,
            ground_z=5.745,
            collision_group=f"PA3_Coord_Nicho3_Planta_{idx_p}",
        )
        if pl is not None:
            created.append(pl)

    # Muro Norte (Y=8.60): canaleta vertical + horizontal + aplique circular luminoso raso
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Canaleta_N",
            (-26.17, -26.13, 8.575, 8.600, 4.80, 7.08),
            mat_pvc,
            WING,
            ROOM_COORD,
            role="fixture",
            collision_group="PA3_Coord_Aplique_Norte",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Canaleta_HorizN",
            (-27.36, -26.17, 8.575, 8.600, 4.88, 4.91),
            mat_pvc,
            WING,
            ROOM_COORD,
            role="fixture",
            collision_group="PA3_Coord_Aplique_Norte",
        )
    )
    created.append(
        add_cyl(
            col_pa,
            "PA3_Coord_Aplique_Norte",
            (-26.15, 8.578, 7.12),
            (-26.15, 8.600, 7.12),
            0.12,
            mat_led,
            WING,
            ROOM_COORD,
            role="fixture",
            segs=24,
            collision_group="PA3_Coord_Aplique_Norte",
        )
    )
    ld_sconce = bpy.data.lights.new(name="PA3_Coord_Aplique_Norte_Luz", type="AREA")
    ld_sconce.shape = "DISK"
    ld_sconce.size = 0.20
    ld_sconce.energy = 45.0
    ld_sconce.color = (0.98, 0.98, 1.0)
    lo_sconce = bpy.data.objects.new("PA3_Coord_Aplique_Norte_Luz", ld_sconce)
    lo_sconce.location = (-26.15, 8.54, 7.12)
    lo_sconce.rotation_euler = (-0.5 * math.pi, 0.0, 0.0)
    col_pa.objects.link(lo_sconce)
    created.append(tag_obj(lo_sconce, WING, ROOM_COORD, "light"))

    # ------------------------------------------------------------------
    # 5. Mobiliario ergonómico optimizado para 4 personas (0 colisiones)
    #    Distribución perimetral (2 puestos Oeste + 2 puestos Este) con
    #    pasillo central libre de 1.16 m, centro de apoyo al Norte y
    #    vestíbulo despejado de 0.78 m en la entrada SE.
    # ------------------------------------------------------------------
    m_silla_blk = bpy.data.materials.get("PA_Silla_Tela_Negra")
    if m_silla_blk is not None and m_silla_blk.use_nodes:
        bsdf_sb = next((n for n in m_silla_blk.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf_sb is not None:
            bsdf_sb.inputs["Base Color"].default_value = (0.015, 0.016, 0.018, 1.0)
            bsdf_sb.inputs["Roughness"].default_value = 0.86
            if "Specular" in bsdf_sb.inputs:
                bsdf_sb.inputs["Specular"].default_value = 0.14
    m_locker_gr = bpy.data.materials.get("PA_Armario_Gris_Claro")
    if m_locker_gr is not None and m_locker_gr.use_nodes:
        bsdf_lg = next((n for n in m_locker_gr.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf_lg is not None and not bsdf_lg.inputs["Base Color"].is_linked:
            bsdf_lg.inputs["Base Color"].default_value = (0.50, 0.52, 0.55, 1.0)
            bsdf_lg.inputs["Roughness"].default_value = 0.46

    # 5A. Bancada Oeste: Puesto 1 (Sur) y Puesto 2 (Norte) mirando hacia Oeste (-X)
    for idx_w, (desk_n, chair_n, y0_d, y1_d, y_mid) in enumerate(
        (
            ("PA3_Coord_Desk1", "PA3_Coord_Silla1", 4.92, 6.22, 5.57),
            ("PA3_Coord_Desk2", "PA3_Coord_Silla2", 6.32, 7.62, 6.97),
        ),
        start=1,
    ):
        d_ob = place_real_asset_mesh(
            col_pa,
            desk_n,
            "bk_metal_desk",
            (-27.71, -27.09, y0_d, y1_d, Z_FLOOR, 5.212),
            rot_euler=(0.0, 0.0, 0.5 * math.pi),
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            fit_mode="stretch",
            align_z="min",
            collision_group=desk_n,
        )
        if d_ob is not None:
            created.append(d_ob)

        s_ob = spawn_real_asset_tpl(
            col_pa,
            chair_n,
            "bk_office_swivel_chair",
            (-27.01, -26.39, y_mid - 0.31, y_mid + 0.31, Z_FLOOR, Z_FLOOR + 1.12),
            rot_euler=(0.0, 0.0, -0.5 * math.pi),
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            fit_mode="uniform",
            align_z="min",
            collision_group=chair_n,
        )
        if s_ob is not None:
            created.append(s_ob)

        for nm, tpl_n, pos, rz in (
            (f"PA3_Coord_Monitor_{idx_w}", "Coord_Tpl_monitor_dell_24", (-27.52, y_mid, 5.212), 0.5 * math.pi),
            (f"PA3_Coord_Teclado_{idx_w}", "Coord_Tpl_keyboard_mouse_black", (-27.24, y_mid, 5.212), 0.5 * math.pi),
        ):
            eq = spawn_tpl(
                col_pa,
                nm,
                lib,
                tpl_n,
                pos=pos,
                rot_z=rz,
                wing=WING,
                room=ROOM_COORD,
                role="furniture",
                ground_z=5.212,
                collision_group=nm,
                stack_on=desk_n,
            )
            if eq is not None:
                created.append(eq)

    for nm, tpl_n, pos, rz, st in (
        ("PA3_Coord_Lapicero_1", "PA_Tpl_Lapicero_BK", (-27.46, 5.10, 5.212), 0.0, "PA3_Coord_Desk1"),
        ("PA3_Coord_BandejaDoc_1", "PA_Tpl_BandejaDoc_BK", (-27.40, 6.04, 5.212), 0.5 * math.pi, "PA3_Coord_Desk1"),
        ("PA3_Coord_Carpetas_2", "PA_Tpl_Carpetas_BK", (-27.48, 7.46, 5.212), 0.0, "PA3_Coord_Desk2"),
        ("PA3_Coord_Taza_W2", "Coord_Tpl_coffee_mug", (-27.24, 6.48, 5.212), 0.4, "PA3_Coord_Desk2"),
    ):
        acc = spawn_tpl(
            col_pa,
            nm,
            lib,
            tpl_n,
            pos=pos,
            rot_z=rz,
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            ground_z=5.212,
            collision_group=nm,
            stack_on=st,
        )
        if acc is not None:
            created.append(acc)

    # Divisor acústico de madera entre Puesto 1 y Puesto 2
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Divisor_W",
            (-27.69, -27.11, 6.255, 6.285, Z_FLOOR, 5.620),
            mat_cubiculo,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_Divisor_W",
        )
    )

    # 5B. Bancada Este: Puesto 3 (Sur, tras vestíbulo de entrada) y Puesto 4 (Norte) mirando hacia Este (+X)
    for idx_e, (desk_n, chair_n, y0_d, y1_d, y_chair) in enumerate(
        (
            ("PA3_Coord_Desk3", "PA3_Coord_Silla3", 5.54, 6.74, 6.14),
            ("PA3_Coord_Desk4", "PA3_Coord_Silla4", 6.84, 8.04, 7.44),
        ),
        start=3,
    ):
        d_ob = place_real_asset_mesh(
            col_pa,
            desk_n,
            "bk_metal_desk",
            (-24.53, -23.91, y0_d, y1_d, Z_FLOOR, 5.212),
            rot_euler=(0.0, 0.0, -0.5 * math.pi),
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            fit_mode="stretch",
            align_z="min",
            collision_group=desk_n,
        )
        if d_ob is not None:
            created.append(d_ob)

        s_ob = spawn_real_asset_tpl(
            col_pa,
            chair_n,
            "bk_office_swivel_chair",
            (-25.23, -24.61, y_chair - 0.31, y_chair + 0.31, Z_FLOOR, Z_FLOOR + 1.12),
            rot_euler=(0.0, 0.0, 0.5 * math.pi),
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            fit_mode="uniform",
            align_z="min",
            collision_group=chair_n,
        )
        if s_ob is not None:
            created.append(s_ob)

    for nm, tpl_n, pos, rz, st in (
        ("PA3_Coord_Monitor_3", "Coord_Tpl_monitor_dell_24", (-24.10, 6.04, 5.212), -0.5 * math.pi, "PA3_Coord_Desk3"),
        ("PA3_Coord_Teclado_3", "Coord_Tpl_keyboard_mouse_black", (-24.38, 6.04, 5.212), -0.5 * math.pi, "PA3_Coord_Desk3"),
        ("PA3_Coord_Lapicero_3", "PA_Tpl_Lapicero_BK", (-24.16, 5.66, 5.212), 0.0, "PA3_Coord_Desk3"),
        ("PA3_Coord_BandejaDoc_3", "PA_Tpl_BandejaDoc_BK", (-24.22, 6.55, 5.212), -0.5 * math.pi, "PA3_Coord_Desk3"),
        ("PA3_Coord_Laptop_4", "PA_Tpl_Laptop_14", (-24.24, 7.44, 5.212), -0.5 * math.pi, "PA3_Coord_Desk4"),
        ("PA3_Coord_BandejaDoc_4", "PA_Tpl_BandejaDoc_BK", (-24.22, 7.05, 5.212), -0.5 * math.pi, "PA3_Coord_Desk4"),
        ("PA3_Coord_Carpetas_4", "PA_Tpl_Carpetas_BK", (-24.16, 7.82, 5.212), 0.5 * math.pi, "PA3_Coord_Desk4"),
        ("PA3_Coord_Lapicero_4", "PA_Tpl_Lapicero_BK", (-24.14, 7.95, 5.212), 0.0, "PA3_Coord_Desk4"),
    ):
        acc = spawn_tpl(
            col_pa,
            nm,
            lib,
            tpl_n,
            pos=pos,
            rot_z=rz,
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            ground_z=5.212,
            collision_group=nm,
            stack_on=st,
        )
        if acc is not None:
            created.append(acc)

    # Divisor acústico de madera entre Puesto 3 y Puesto 4 + pizarra acrílica mural sobre bancada Este
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Divisor_E",
            (-24.51, -23.93, 6.775, 6.805, Z_FLOOR, 5.620),
            mat_cubiculo,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_Divisor_E",
        )
    )
    pizarra = spawn_tpl(
        col_pa,
        "PA3_Coord_Pizarra_E",
        lib,
        "Coord_Tpl_Pizarra_Acrilica",
        pos=(-23.880, 6.80, 6.240),
        rot_z=0.5 * math.pi,
        wing=WING,
        room=ROOM_COORD,
        role="fixture",
        collision_group="PA3_Coord_Pizarra_E",
    )
    if pizarra is not None:
        created.append(pizarra)

    # 5C. Centro de apoyo compartido en muro Norte (Y[8.08..8.56], orientado al Sur -Y)
    gab = spawn_tpl(
        col_pa,
        "PA3_Coord_GabGris",
        lib,
        "PA_Tpl_Cabinet_Low_BK",
        pos=(-27.27, 8.34, Z_FLOOR),
        rot_z=0.0,
        wing=WING,
        room=ROOM_COORD,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="PA3_Coord_GabGris",
    )
    if gab is not None:
        created.append(gab)

    printer = spawn_tpl(
        col_pa,
        "PA3_Coord_Impresora",
        lib,
        "Template_Printer_Brother",
        pos=(-27.27, 8.34, Z_FLOOR + 1.000),
        rot_z=0.0,
        wing=WING,
        room=ROOM_COORD,
        role="furniture",
        ground_z=Z_FLOOR + 1.000,
        collision_group="PA3_Coord_Impresora",
        stack_on="PA3_Coord_GabGris",
    )
    if printer is not None:
        created.append(printer)

    locker = spawn_tpl(
        col_pa,
        "PA3_Coord_LockerNE",
        lib,
        "PA_Tpl_Locker_BK",
        pos=(-26.26, 8.32, Z_FLOOR),
        rot_z=math.pi,
        wing=WING,
        room=ROOM_COORD,
        role="furniture",
        ground_z=Z_FLOOR,
        collision_group="PA3_Coord_LockerNE",
    )
    if locker is not None:
        created.append(locker)
        created.append(
            add_box(
                col_pa,
                "PA3_Coord_LockerNE_Junta",
                (-26.266, -26.254, 8.074, 8.082, 4.50, 6.32),
                mat_metal,
                WING,
                ROOM_COORD,
                role="furniture",
                collision_group="PA3_Coord_LockerNE",
            )
        )
        for tag_m, mx0, mx1 in (("O", -26.32, -26.30), ("E", -26.22, -26.20)):
            created.append(
                add_box(
                    col_pa,
                    f"PA3_Coord_LockerNE_Manija_{tag_m}",
                    (mx0, mx1, 8.068, 8.082, 5.26, 5.42),
                    mat_metal,
                    WING,
                    ROOM_COORD,
                    role="furniture",
                    collision_group="PA3_Coord_LockerNE",
                )
            )

    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Cafe_MesaTop",
            (-25.74, -24.56, 8.08, 8.56, 5.212, 5.242),
            mat_grey_light,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_Cafe_Mesa",
        )
    )
    for tag_c, (lx0, lx1, ly0, ly1) in (
        ("SO", (-25.72, -25.69, 8.10, 8.13)),
        ("SE", (-24.61, -24.58, 8.10, 8.13)),
        ("NO", (-25.72, -25.69, 8.51, 8.54)),
        ("NE", (-24.61, -24.58, 8.51, 8.54)),
    ):
        created.append(
            add_box(
                col_pa,
                f"PA3_Coord_Cafe_Pata_{tag_c}",
                (lx0, lx1, ly0, ly1, Z_FLOOR, 5.212),
                mat_metal,
                WING,
                ROOM_COORD,
                role="furniture",
                collision_group="PA3_Coord_Cafe_Mesa",
            )
        )

    for nm, tpl_n, pos, rz, st in (
        ("PA3_Coord_Botellon", "PA_Tpl_Botellon_Azul", (-25.56, 8.32, 5.242), 0.0, "PA3_Coord_Cafe_Mesa"),
        ("PA3_Coord_Cafetera", "Coord_Tpl_Cafetera_BK", (-25.24, 8.32, 5.242), 0.0, "PA3_Coord_Cafe_Mesa"),
        ("PA3_Coord_Microondas", "Coord_Tpl_Microondas_BK", (-24.84, 8.32, 5.242), 0.0, "PA3_Coord_Cafe_Mesa"),
    ):
        ob = spawn_tpl(
            col_pa,
            nm,
            lib,
            tpl_n,
            pos=pos,
            rot_z=rz,
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            ground_z=pos[2],
            collision_group=nm,
            stack_on=st,
        )
        if ob is not None:
            created.append(ob)

    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Mantel_Azul",
            (-25.04, -24.64, 8.15, 8.49, 5.528, 5.536),
            mat_cloth_blue,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_Microondas",
            stack_on="PA3_Coord_Cafe_Mesa",
        )
    )
    for idx_t, (tx, ty, rz) in enumerate(
        (
            (-24.96, 8.23, 0.40),
            (-24.74, 8.23, 1.20),
            (-24.96, 8.41, 2.30),
        ),
        start=1,
    ):
        mug = spawn_tpl(
            col_pa,
            f"PA3_Coord_Taza_{idx_t}",
            lib,
            "Coord_Tpl_coffee_mug",
            pos=(tx, ty, 5.536),
            rot_z=rz,
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            ground_z=5.536,
            collision_group=f"PA3_Coord_Taza_{idx_t}",
            stack_on="PA3_Coord_Microondas",
        )
        if mug is not None:
            created.append(mug)

    termo_ob = place_real_asset_mesh(
        col_pa,
        "PA3_Coord_Termo",
        "bk_thermos",
        (-24.80, -24.70, 8.35, 8.45, 5.536, 5.806),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM_COORD,
        role="furniture",
        fit_mode="uniform",
        align_z="min",
        collision_group="PA3_Coord_Termo",
        stack_on="PA3_Coord_Microondas",
        tint_kwargs={
            "mat_prefix": "M1_Coord_Termo_",
            "tint_rgba": (0.04, 0.04, 0.045, 1.0),
            "tint_mix": 0.85,
            "tint_roughness": 0.40,
        },
    )
    if termo_ob is not None:
        created.append(termo_ob)

    # 5D. Papeleras, mochila en pared Sur y canalización central de piso (role="floor")
    for idx_p, px, py in ((1, -27.48, 7.86), (2, -24.22, 8.34)):
        pap = spawn_tpl(
            col_pa,
            f"PA3_Coord_Papelera_{idx_p}",
            lib,
            "PA_Tpl_Papelera_BK",
            pos=(px, py, Z_FLOOR),
            rot_z=0.0,
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group=f"PA3_Coord_Papelera_{idx_p}",
        )
        if pap is not None:
            created.append(pap)

    bolsa_cub = place_real_asset_mesh(
        col_pa,
        "PA3_Coord_Bolsa_Cubiculo",
        "bk_backpack_black",
        (-25.80, -25.44, 4.79, 5.05, Z_FLOOR, Z_FLOOR + 0.44),
        rot_euler=(0.0, 0.0, 0.0),
        wing=WING,
        room=ROOM_COORD,
        role="furniture",
        fit_mode="uniform",
        align_z="min",
        collision_group="PA3_Coord_Bolsa_Cubiculo",
    )
    if bolsa_cub is not None:
        created.append(bolsa_cub)

    mat_canal_coord = make_pbr_mat("M1_PA_Coord_CanalPiso", (0.28, 0.25, 0.22, 1.0), roughness=0.72)
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_CanalPiso_1",
            (-25.835, -25.805, 5.20, 8.05, Z_FLOOR, Z_FLOOR + 0.003),
            mat_canal_coord,
            WING,
            ROOM_COORD,
            role="floor",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_CanalPiso_2O",
            (-27.08, -25.836, 6.26, 6.29, Z_FLOOR, Z_FLOOR + 0.003),
            mat_canal_coord,
            WING,
            ROOM_COORD,
            role="floor",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_CanalPiso_2E",
            (-25.804, -24.54, 6.26, 6.29, Z_FLOOR, Z_FLOOR + 0.003),
            mat_canal_coord,
            WING,
            ROOM_COORD,
            role="floor",
        )
    )

    return created


def _build_zona_noroeste(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
) -> list[bpy.types.Object]:
    created: list[bpy.types.Object] = []

    mat_floor = lib.mats["floor_ceramica"]
    mat_ceil_smooth = lib.mats["ceiling_smooth"]
    mat_wall = lib.mats["wall_white"]
    mat_nw_dado = make_pbr_mat("M1_PA_ZonaNW_Dado_Gris", (0.46, 0.48, 0.50, 1.0), roughness=0.58)
    mat_bb = lib.mats["baseboard_black"]
    mat_metal = lib.mats["metal_black"]
    mat_nw_door = lib.mats["door_gris"]
    mat_chrome = lib.mats["chrome"]
    mat_pvc = lib.mats["pvc_white"]
    mat_transom_blue = make_pbr_mat("M1_PA_ZonaNW_Transom_Azul", (0.12, 0.30, 0.52, 1.0), roughness=0.45)
    mat_decal_red = make_pbr_mat("M1_PA_ZonaNW_Decal_Rojo", (0.72, 0.08, 0.08, 1.0), roughness=0.42)
    z_dado_nw = 5.950

    # Piso cerámica 45×45 y techo liso + tubo fluorescente lineal
    created.append(
        add_box(
            col_pa,
            "PA3_ZonaNW_Piso",
            (-27.52, -23.72, 14.32, 19.42, 4.440, Z_FLOOR),
            mat_floor,
            WING,
            ROOM_NW,
            role="floor",
            uv_tile=0.45,
        )
    )
    created.append(
        add_box(
            col_pa,
            "Techo_ZonaNW",
            (-27.52, -23.72, 14.32, 19.42, Z_NW_CEIL, Z_NW_CEIL + 0.04),
            mat_ceil_smooth,
            WING,
            ROOM_NW,
            role="ceiling",
        )
    )
    created.extend(
        add_ceiling_light(
            col_pa,
            "Panel_L_ZonaNW_1",
            pos=(-25.60, 16.87, Z_NW_CEIL),
            style="linear",
            sx=1.20,
            sy=0.14,
            energy=65.0,
            lib=lib,
            wing=WING,
            room=ROOM_NW,
            warm=False,
        )
    )

    # Muros perimetrales con zócalo inferior gris + pintura superior blanca + rodapié negro
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA3_ZonaNW_Muro_O",
            axis="X",
            fixed_coord=-27.49,
            thickness=0.06,
            s0=14.32,
            s1=19.42,
            z0=Z_FLOOR,
            z1=Z_NW_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM_NW,
            dado_mat=mat_nw_dado,
            dado_z=z_dado_nw,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA3_ZonaNW_Muro_N",
            axis="Y",
            fixed_coord=19.39,
            thickness=0.06,
            s0=-27.52,
            s1=-23.72,
            z0=Z_FLOOR,
            z1=Z_NW_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM_NW,
            dado_mat=mat_nw_dado,
            dado_z=z_dado_nw,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA3_ZonaNW_Muro_S",
            axis="Y",
            fixed_coord=14.35,
            thickness=0.06,
            s0=-27.52,
            s1=-23.72,
            z0=Z_FLOOR,
            z1=Z_NW_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM_NW,
            dado_mat=mat_nw_dado,
            dado_z=z_dado_nw,
            baseboard_mat=mat_bb,
            baseboard_side=1,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA3_ZonaNW_Muro_E",
            axis="X",
            fixed_coord=-23.73,
            thickness=0.02,
            s0=14.32,
            s1=19.42,
            z0=Z_FLOOR,
            z1=Z_NW_CEIL,
            openings=[
                {"s0": 15.10, "s1": 16.05, "z0": Z_FLOOR, "z1": 6.50, "tag": "O1", "skip_baseboard": True},
                {"s0": 17.10, "s1": 18.05, "z0": Z_FLOOR, "z1": 6.50, "tag": "O2", "skip_baseboard": True},
            ],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM_NW,
            dado_mat=mat_nw_dado,
            dado_z=z_dado_nw,
            baseboard_mat=mat_bb,
            baseboard_side=-1,
        )
    )

    # Pilastras estructurales interiores (Oeste medio, esquina NW y esquina NE; Y <= 19.344)
    for p_tag, px0, px1, py0, py1 in (
        ("MidO", -27.445, -27.345, 16.72, 17.02),
        ("EsqNW", -27.445, -27.305, 19.20, 19.344),
        ("EsqNE", -23.895, -23.755, 19.20, 19.344),
    ):
        created.append(add_box(col_pa, f"PA3_ZonaNW_Pilastra_{p_tag}_Dado", (px0, px1, py0, py1, Z_FLOOR, z_dado_nw), mat_nw_dado, WING, ROOM_NW, role="lining_wall"))
        created.append(add_box(col_pa, f"PA3_ZonaNW_Pilastra_{p_tag}_Sup", (px0, px1, py0, py1, z_dado_nw, Z_NW_CEIL), mat_wall, WING, ROOM_NW, role="lining_wall"))

    # Puerta GNB cerrada gris en muro Norte interior (Y <= 19.344) + calcomanías y montante azul
    cg_gnb = "PA3_ZonaNW_PuertaGNB_N"
    created.append(add_box(col_pa, "PA3_ZonaNW_PuertaGNB_MarcoO", (-25.95, -25.91, 19.300, 19.344, Z_FLOOR, 6.50), mat_metal, WING, ROOM_NW, role="door", collision_group=cg_gnb))
    created.append(add_box(col_pa, "PA3_ZonaNW_PuertaGNB_MarcoE", (-24.99, -24.95, 19.300, 19.344, Z_FLOOR, 6.50), mat_metal, WING, ROOM_NW, role="door", collision_group=cg_gnb))
    created.append(add_box(col_pa, "PA3_ZonaNW_PuertaGNB_MarcoT", (-25.91, -24.99, 19.300, 19.344, 6.460, 6.50), mat_metal, WING, ROOM_NW, role="door", collision_group=cg_gnb))
    created.append(add_box(col_pa, "PA3_ZonaNW_PuertaGNB_Hoja", (-25.91, -24.99, 19.310, 19.342, Z_FLOOR + 0.005, 6.460), mat_nw_door, WING, ROOM_NW, role="door", collision_group=cg_gnb))
    created.append(add_box(col_pa, "PA3_ZonaNW_PuertaGNB_Decal_Rojo", (-25.60, -25.30, 19.306, 19.310, 5.95, 6.12), mat_decal_red, WING, ROOM_NW, role="door", collision_group=cg_gnb))
    created.append(add_box(col_pa, "PA3_ZonaNW_PuertaGNB_Decal_Blanco", (-25.58, -25.32, 19.306, 19.310, 5.72, 5.88), mat_pvc, WING, ROOM_NW, role="door", collision_group=cg_gnb))
    created.append(add_cyl(col_pa, "PA3_ZonaNW_PuertaGNB_Manija", (-25.84, 19.275, 5.45), (-25.84, 19.310, 5.45), 0.018, mat_chrome, WING, ROOM_NW, role="door", segs=12, collision_group=cg_gnb))
    created.append(add_box(col_pa, "PA3_ZonaNW_PuertaGNB_TransomAzul", (-25.95, -24.95, 19.312, 19.342, 6.54, 6.86), mat_transom_blue, WING, ROOM_NW, role="fixture", collision_group=cg_gnb))
    for l_idx, lz in enumerate((6.60, 6.67, 6.74, 6.81), start=1):
        created.append(add_box(col_pa, f"PA3_ZonaNW_PuertaGNB_Lama_{l_idx}", (-25.93, -24.97, 19.305, 19.312, lz, lz + 0.015), mat_metal, WING, ROOM_NW, role="fixture", collision_group=cg_gnb))

    # Marcos metálicos oscuros interiores alineados a Int4_GNB_Puerta_O1 y O2
    for tag_d, y0, y1 in (("O1", 15.10, 16.05), ("O2", 17.10, 18.05)):
        cg = f"PA3_ZonaNW_Marco_{tag_d}"
        created.append(
            add_box(
                col_pa,
                f"PA3_ZonaNW_Marco_{tag_d}_S",
                (-23.745, -23.720, y0, y0 + 0.045, Z_FLOOR, 6.50),
                mat_metal,
                WING,
                ROOM_NW,
                role="door",
                collision_group=cg,
            )
        )
        created.append(
            add_box(
                col_pa,
                f"PA3_ZonaNW_Marco_{tag_d}_N",
                (-23.745, -23.720, y1 - 0.045, y1, Z_FLOOR, 6.50),
                mat_metal,
                WING,
                ROOM_NW,
                role="door",
                collision_group=cg,
            )
        )
        created.append(
            add_box(
                col_pa,
                f"PA3_ZonaNW_Marco_{tag_d}_T",
                (-23.745, -23.720, y0 + 0.045, y1 - 0.045, 6.455, 6.50),
                mat_metal,
                WING,
                ROOM_NW,
                role="door",
                collision_group=cg,
            )
        )

    return created


def build_coordinacion(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    stats: dict[str, Any],
) -> dict[str, Any]:
    """Construye Ala PA3 completa: Coordinación + Zona Noroeste sin colisiones."""
    coord_objs = _build_coord_room(col_pa, lib)
    nw_objs = _build_zona_noroeste(col_pa, lib)

    bpy.context.view_layer.update()
    coord_hits = check_room_aabb_collisions(col_pa, ROOM_COORD, margin=-0.008)
    nw_hits = check_room_aabb_collisions(col_pa, ROOM_NW, margin=-0.008)
    assert not coord_hits, f"Colisiones detectadas en Coordinación: {coord_hits}"
    assert not nw_hits, f"Colisiones detectadas en Zona Noroeste: {nw_hits}"

    summary = {
        "wing": WING,
        "room": ROOM_COORD,
        "subspaces": {
            ROOM_COORD: {
                "interior_bounds": [-27.80, -23.82, 4.68, 8.66, Z_FLOOR, Z_COORD_CEIL],
                "outer_bounds": [-27.86, -23.80, 4.62, 8.68, 4.440, Z_COORD_CEIL + 0.04],
                "objects_created": len(coord_objs),
                "aabb_collisions": len(coord_hits),
                "collisions": coord_hits,
            },
            ROOM_NW: {
                "interior_bounds": [-27.46, -23.74, 14.38, 19.36, Z_FLOOR, Z_NW_CEIL],
                "outer_bounds": [-27.52, -23.72, 14.32, 19.42, 4.440, Z_NW_CEIL + 0.04],
                "objects_created": len(nw_objs),
                "aabb_collisions": len(nw_hits),
                "collisions": nw_hits,
            },
        },
        "objects_created": len(coord_objs) + len(nw_objs),
        "aabb_collisions": len(coord_hits) + len(nw_hits),
    }
    stats.setdefault("pa_rooms", {})[ROOM_COORD] = summary
    return summary
