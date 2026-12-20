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
Z_COORD_CEIL = 7.462
Z_NW_CEIL = 7.320


def _add_coord_door_sign(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
) -> bpy.types.Object:
    """Coloca el cartel 'IUAC DOCENCIA Y CONTROL DE ESTUDIOS' en la cara Sur (-Y) de la hoja."""
    mat_sign = bpy.data.materials.get("Mat_CartelPuerta_Coord") or lib.mats["pvc_white"]
    # Hoja cerrada en X[-23.75, -22.99], Y[19.459, 19.501], Z[4.467, 6.525]
    x0, x1 = -23.50, -23.24
    y0, y1 = 19.4555, 19.4588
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
    # 1. Piso cerámica 45×45, techo liso y 2 luminarias downlight
    # ------------------------------------------------------------------
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Piso",
            (-27.48, -22.88, 19.44, 23.40, 4.440, Z_FLOOR),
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
            (-27.48, -22.88, 19.44, 23.40, Z_COORD_CEIL, Z_COORD_CEIL + 0.04),
            mat_ceil_smooth,
            WING,
            ROOM_COORD,
            role="ceiling",
        )
    )
    for idx_l, lx in enumerate((-26.10, -24.20), start=1):
        created.extend(
            add_ceiling_light(
                col_pa,
                f"Panel_L_Coord_{idx_l}",
                pos=(lx, 21.42, Z_COORD_CEIL),
                style="round_surface",
                sx=0.30,
                sy=0.30,
                energy=65.0,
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
            "s0": 20.48,
            "s1": 21.14,
            "z0": 5.74,
            "z1": 6.58,
            "tag": "Niche1",
            "recess_depth": 0.14,
            "recess_dir": -1,
            "recess_back_t": 0.025,
            "recess_trim_t": 0.03,
        },
        {
            "s0": 21.46,
            "s1": 22.16,
            "z0": 5.74,
            "z1": 6.58,
            "tag": "Niche2",
            "recess_depth": 0.14,
            "recess_dir": -1,
            "recess_back_t": 0.025,
            "recess_trim_t": 0.03,
        },
        {
            "s0": 22.46,
            "s1": 23.10,
            "z0": 5.74,
            "z1": 6.58,
            "tag": "Niche3",
            "recess_depth": 0.14,
            "recess_dir": -1,
            "recess_back_t": 0.025,
            "recess_trim_t": 0.03,
        },
    ]
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA3_Coord_Muro_O",
            axis="X",
            fixed_coord=-27.45,
            thickness=0.06,
            s0=19.44,
            s1=23.40,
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
            fixed_coord=23.37,
            thickness=0.06,
            s0=-27.48,
            s1=-22.88,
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
            fixed_coord=-22.89,
            thickness=0.06,
            s0=19.44,
            s1=23.40,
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
            fixed_coord=19.47,
            thickness=0.06,
            s0=-27.48,
            s1=-22.88,
            z0=Z_FLOOR,
            z1=Z_COORD_CEIL,
            openings=[
                {
                    "s0": -23.78,
                    "s1": -22.96,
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
    # 3. Entrada SE: reja blanca exterior + puerta marmolada cerrada con rejilla y cartel
    # ------------------------------------------------------------------
    created.append(
        add_security_grille_door(
            col_pa,
            "PA3_Coord_Reja_Ext",
            axis="Y",
            fixed_coord=19.42,
            hinge_pos=-22.96,
            width=0.82,
            z0=Z_FLOOR,
            z1=6.56,
            open_deg=80.0,
            swing_sign=1,
            dir_sign=-1,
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
            fixed_coord=19.48,
            hinge_pos=-22.96,
            width=0.82,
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
        pos=(-27.52, 20.84, 5.742),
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
        pos=(-27.415, 21.81, 6.78),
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
            (-27.41, -27.36, 22.18, 22.26, 6.46, 6.56),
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
            (-27.385, 22.20, 6.56),
            (-27.385, 22.20, 6.630),
            0.005,
            mat_pvc,
            WING,
            ROOM_COORD,
            role="fixture",
            segs=8,
            collision_group="PA3_Coord_ProtectorAC",
        )
    )

    for idx_p, (py, rz) in enumerate(((22.66, 0.0), (22.94, math.pi)), start=1):
        pl = spawn_tpl(
            col_pa,
            f"PA3_Coord_Nicho3_Planta_{idx_p}",
            lib,
            "PA_Tpl_Planta_Maceta_Peq",
            pos=(-27.515, py, 5.745),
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

    # Muro Norte: canaleta vertical + horizontal + aplique circular luminoso raso (45 W)
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Canaleta_N",
            (-25.57, -25.53, 23.315, 23.34, 4.80, 6.84),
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
            (-26.96, -25.57, 23.315, 23.34, 4.88, 4.91),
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
            (-25.55, 23.318, 6.88),
            (-25.55, 23.340, 6.88),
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
    lo_sconce.location = (-25.55, 23.28, 6.88)
    lo_sconce.rotation_euler = (-0.5 * math.pi, 0.0, 0.0)
    col_pa.objects.link(lo_sconce)
    created.append(tag_obj(lo_sconce, WING, ROOM_COORD, "light"))

    # ------------------------------------------------------------------
    # 5. Mobiliario y equipos apilados (role="furniture", cero colisiones)
    # ------------------------------------------------------------------
    # 5A. Cubículo madera SW
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Cubiculo_Mesa",
            (-27.38, -26.32, 19.65, 20.48, 5.182, 5.212),
            mat_cubiculo,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_Cubiculo",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Cubiculo_PataO",
            (-27.38, -27.35, 19.68, 20.45, Z_FLOOR, 5.182),
            mat_cubiculo,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_Cubiculo",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Cubiculo_Este",
            (-26.32, -26.26, 19.60, 20.50, Z_FLOOR, 5.90),
            mat_cubiculo,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_Cubiculo",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Cubiculo_Norte",
            (-27.38, -26.26, 20.50, 20.56, Z_FLOOR, 5.90),
            mat_cubiculo,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_Cubiculo",
        )
    )
    mat_bolsa_negra = make_pbr_mat("M1_PA_Coord_Bolsa_Negra", (0.025, 0.025, 0.028, 1.0), roughness=0.38)
    bolsa_cub = place_real_asset_mesh(
        col_pa,
        "PA3_Coord_Bolsa_Cubiculo",
        "bk_backpack_black",
        (-27.02, -26.60, 20.26, 20.54, 5.902, 6.34),
        rot_euler=(0.0, 0.0, 0.25),
        wing=WING,
        room=ROOM_COORD,
        role="furniture",
        fit_mode="uniform",
        align_z="min",
        collision_group="PA3_Coord_Bolsa_Cubiculo",
        stack_on="PA3_Coord_Cubiculo",
    )
    if bolsa_cub is not None:
        created.append(bolsa_cub)

    # 5B. 2 sillas giratorias azules frente al cubículo
    for idx_s, sx in enumerate((-27.00, -26.25), start=1):
        sa = spawn_tpl(
            col_pa,
            f"PA3_Coord_SillaAzul_{idx_s}",
            lib,
            "PA_Tpl_Silla_Giratoria_Azul",
            pos=(sx, 20.95, Z_FLOOR),
            rot_z=math.pi,
            wing=WING,
            room=ROOM_COORD,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group=f"PA3_Coord_SillaAzul_{idx_s}",
        )
        if sa is not None:
            created.append(sa)

    # 5C. Gabinete bajo gris + impresora Brother (puertas y bandeja mirando al Este +X)
    gab = spawn_tpl(
        col_pa,
        "PA3_Coord_GabGris",
        lib,
        "PA_Tpl_Cabinet_Low_BK",
        pos=(-27.18, 21.82, Z_FLOOR),
        rot_z=-0.5 * math.pi,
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
        pos=(-27.18, 21.82, Z_FLOOR + 1.000),
        rot_z=0.5 * math.pi,
        wing=WING,
        room=ROOM_COORD,
        role="furniture",
        ground_z=Z_FLOOR + 1.000,
        collision_group="PA3_Coord_Impresora",
        stack_on="PA3_Coord_GabGris",
    )
    if printer is not None:
        created.append(printer)

    # 5D. Estación PC Noroeste (mármol + monitor Dell + teclado + silla ejec + silla aux)
    # Desplazada +0.09 m en X respecto a -26.63 para despejar PA3_Coord_GabGris (>= 5.7 cm en X).
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_DeskNO_Top",
            (-26.95, -26.13, 22.66, 23.22, 5.182, 5.212),
            mat_marmol,
            WING,
            ROOM_COORD,
            role="furniture",
            uv_tile=0.80,
            collision_group="PA3_Coord_DeskNO",
        )
    )
    for tag_l, (lx0, lx1, ly0, ly1) in (
        ("SO", (-26.93, -26.90, 22.68, 22.71)),
        ("SE", (-26.18, -26.15, 22.68, 22.71)),
        ("NO", (-26.93, -26.90, 23.17, 23.20)),
        ("NE", (-26.18, -26.15, 23.17, 23.20)),
    ):
        created.append(
            add_box(
                col_pa,
                f"PA3_Coord_DeskNO_Pata_{tag_l}",
                (lx0, lx1, ly0, ly1, Z_FLOOR, 5.182),
                mat_metal,
                WING,
                ROOM_COORD,
                role="furniture",
                collision_group="PA3_Coord_DeskNO",
            )
        )
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_DeskNO_Mod",
            (-26.90, -26.18, 23.18, 23.20, 4.882, 5.182),
            mat_grey_light,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_DeskNO",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_DeskNO_Shelf",
            (-26.90, -26.18, 22.72, 23.18, 5.022, 5.042),
            mat_grey_mid,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_DeskNO",
        )
    )

    for nm, tpl_n, pos, rz, st in (
        ("PA3_Coord_Monitor_NO", "Coord_Tpl_monitor_dell_24", (-26.54, 23.04, 5.212), 0.0, "PA3_Coord_DeskNO"),
        ("PA3_Coord_Teclado_NO", "Coord_Tpl_keyboard_mouse_black", (-26.54, 22.82, 5.212), 0.0, "PA3_Coord_DeskNO"),
        ("PA3_Coord_SillaExec_NO", "Coord_Tpl_chair_exec", (-26.54, 22.25, Z_FLOOR), math.pi, None),
        ("PA3_Coord_SillaAux_NO", "Coord_Tpl_chair_visitor_alt", (-25.82, 22.92, Z_FLOOR), -0.5 * math.pi, None),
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

    # 5E. Escritorio central real (bk_metal_desk, tope Z=5.212) + silla giratoria real + accesorios
    desk_c = place_real_asset_mesh(
        col_pa,
        "PA3_Coord_DeskC",
        "bk_metal_desk",
        (-25.46, -24.84, 21.46, 22.62, Z_FLOOR, 5.212),
        rot_euler=(0.0, 0.0, 0.5 * math.pi),
        wing=WING,
        room=ROOM_COORD,
        role="furniture",
        fit_mode="stretch",
        align_z="min",
        collision_group="PA3_Coord_DeskC",
    )
    if desk_c is not None:
        created.append(desk_c)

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

    silla_c = spawn_real_asset_tpl(
        col_pa,
        "PA3_Coord_SillaNegra_C",
        "bk_office_swivel_chair",
        (-24.78, -24.16, 21.73, 22.35, Z_FLOOR, Z_FLOOR + 1.12),
        rot_euler=(0.0, 0.0, -0.5 * math.pi),
        wing=WING,
        room=ROOM_COORD,
        role="furniture",
        fit_mode="uniform",
        align_z="min",
        collision_group="PA3_Coord_SillaNegra_C",
    )
    if silla_c is not None:
        created.append(silla_c)

    for nm, tpl_n, pos, rz, st in (
        ("PA3_Coord_Laptop", "PA_Tpl_Laptop_14", (-25.14, 22.04, 5.212), 0.5 * math.pi, "PA3_Coord_DeskC"),
        ("PA3_Coord_BandejaDoc", "PA_Tpl_BandejaDoc_BK", (-25.16, 21.66, 5.212), -0.5 * math.pi, "PA3_Coord_DeskC"),
        ("PA3_Coord_Carpetas", "PA_Tpl_Carpetas_BK", (-25.04, 22.46, 5.212), 0.0, "PA3_Coord_DeskC"),
        ("PA3_Coord_Lapicero", "PA_Tpl_Lapicero_BK", (-25.24, 22.44, 5.212), 0.0, "PA3_Coord_DeskC"),
        ("PA3_Coord_Papelera", "PA_Tpl_Papelera_BK", (-24.75, 22.98, Z_FLOOR), 0.0, None),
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

    # 5F. Locker NE + estación de café Este
    locker = spawn_tpl(
        col_pa,
        "PA3_Coord_LockerNE",
        lib,
        "PA_Tpl_Locker_BK",
        pos=(-23.18, 22.64, Z_FLOOR),
        rot_z=0.5 * math.pi,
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
                (-23.428, -23.418, 22.634, 22.646, 4.50, 6.32),
                mat_metal,
                WING,
                ROOM_COORD,
                role="furniture",
                collision_group="PA3_Coord_LockerNE",
            )
        )
        for tag_m, my0, my1 in (("S", 22.58, 22.60), ("N", 22.68, 22.70)):
            created.append(
                add_box(
                    col_pa,
                    f"PA3_Coord_LockerNE_Manija_{tag_m}",
                    (-23.442, -23.418, my0, my1, 5.26, 5.42),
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
            (-23.44, -22.94, 20.78, 21.94, 5.212, 5.242),
            mat_grey_light,
            WING,
            ROOM_COORD,
            role="furniture",
            collision_group="PA3_Coord_Cafe_Mesa",
        )
    )
    for tag_c, (lx0, lx1, ly0, ly1) in (
        ("SO", (-23.42, -23.39, 20.80, 20.83)),
        ("SE", (-22.99, -22.96, 20.80, 20.83)),
        ("NO", (-23.42, -23.39, 21.89, 21.92)),
        ("NE", (-22.99, -22.96, 21.89, 21.92)),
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
        ("PA3_Coord_Botellon", "PA_Tpl_Botellon_Azul", (-23.19, 20.94, 5.242), 0.0, "PA3_Coord_Cafe_Mesa"),
        ("PA3_Coord_Cafetera", "Coord_Tpl_Cafetera_BK", (-23.19, 21.20, 5.242), 0.5 * math.pi, "PA3_Coord_Cafe_Mesa"),
        ("PA3_Coord_Microondas", "Coord_Tpl_Microondas_BK", (-23.19, 21.62, 5.242), -0.5 * math.pi, "PA3_Coord_Cafe_Mesa"),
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

    # Paño azul rey sobre el microondas (Z=5.528..5.536) + 3 tazas + termo negro
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_Mantel_Azul",
            (-23.36, -23.02, 21.41, 21.83, 5.528, 5.536),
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
            (-23.28, 21.49, 0.40),
            (-23.10, 21.49, 1.20),
            (-23.28, 21.69, 2.30),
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
        (-23.15, -23.05, 21.67, 21.77, 5.536, 5.806),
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

    # Líneas sutiles de junta/cableado sobre el piso (role="floor", despejan muebles y sillas)
    mat_canal_coord = make_pbr_mat("M1_PA_Coord_CanalPiso", (0.28, 0.25, 0.22, 1.0), roughness=0.72)
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_CanalPiso_1",
            (-25.875, -25.845, 19.54, 22.62, Z_FLOOR, Z_FLOOR + 0.003),
            mat_canal_coord,
            WING,
            ROOM_COORD,
            role="floor",
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA3_Coord_CanalPiso_2",
            (-25.84, -23.50, 20.125, 20.155, Z_FLOOR, Z_FLOOR + 0.003),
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
                "interior_bounds": [-27.42, -22.92, 19.50, 23.34, Z_FLOOR, Z_COORD_CEIL],
                "outer_bounds": [-27.645, -22.86, 19.44, 23.40, 4.440, Z_COORD_CEIL + 0.04],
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
