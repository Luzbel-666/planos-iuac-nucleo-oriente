"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_charlie.py

Reconstrucción arquitectónica y fotogramétrica de Wing PA4 — Aula Charlie
(Banco de Fotos: 10_aula_charlie_1.jpeg, 11_aula_charlie_2.jpeg) en coordenadas
exactas de Fachada 360 (Blender 3.6.23 LTS, escala 1:1, cero colisiones).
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
    add_wall_with_openings,
    add_whiteboard,
    check_room_aabb_collisions,
    clone_obj_to_room,
    get_or_reuse_mat,
    make_pbr_mat,
    place_real_asset_mesh,
    spawn_tpl,
    world_bbox_room,
)

WING = "PA4"
ROOM = "charlie"

Z_FLOOR = 4.462
Z_CEIL = 7.062

# Límites interiores herméticos dentro de PA4 (con holgura anti Z-fighting / anti-bleed en nichos Sur)
X_WALL_W = -3.81   # thick 0.060 -> [-3.840, -3.780] (cara interior X = -3.780)
X_WALL_E = 4.402   # thick 0.060 -> [ 4.372,  4.432] (cara interior X =  4.372, cubre cara tallada X=4.380 sin Z-fighting)
Y_WALL_S = 4.974   # thick 0.024 -> [ 4.962,  4.986] (cubre Y=4.980 y respeta nichos exteriores Y<=4.958)
Y_WALL_N = 8.222   # thick 0.100 -> [ 8.172,  8.272] (cubre cara tallada Y=8.180 y extiende hasta 8.272)


def build_charlie(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    stats: dict[str, Any],
) -> dict[str, Any]:
    created_names: list[str] = []

    def _track(res: bpy.types.Object | list[bpy.types.Object] | None) -> None:
        if res is None:
            return
        if isinstance(res, list):
            for ob in res:
                if ob is not None:
                    created_names.append(ob.name)
        else:
            created_names.append(res.name)

    mat_floor = lib.mats["floor_ceramica"]
    mat_wall = lib.mats["wall_white"]
    mat_rod = make_pbr_mat("M1_PA_Rodapie_Rojo_Charlie_Vivo", (0.58, 0.035, 0.035, 1.0), roughness=0.42)
    mat_pvc = lib.mats["pvc_white"]
    mat_metal_blk = lib.mats["metal_black"]
    mat_abs_white = get_or_reuse_mat("PA_ABS_Blanco", lambda: mat_pvc)
    mat_desk_wood = get_or_reuse_mat("PA_Madera_Escritorio_Charlie", lambda: lib.mats["cubiculo_wood"])

    # ------------------------------------------------------------------
    # 1. Pisos (cerámica 45x45 cm) y Cielorrasos modulares (Z = 7.062 m)
    # ------------------------------------------------------------------
    _track(
        add_box(
            col_pa,
            "PA4_Charlie_Piso",
            (-3.82, 4.42, 4.962, 8.26, 4.440, Z_FLOOR),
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
            "PA4_Charlie_Piso_Garganta",
            (-3.55, -2.40, 4.54, 4.962, 4.440, Z_FLOOR),
            mat_floor,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.45,
        )
    )

    # Prefijo Techo_cl_* compatible con cutaway_building/cutaway_pb/cutaway_pa de qa_render_m1.py
    _track(
        add_modular_ceiling(
            col_pa,
            "Techo_cl_PA4_Charlie",
            -3.82,
            4.42,
            4.962,
            8.26,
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
        add_box(
            col_pa,
            "Techo_cl_PA4_Charlie_Garganta",
            (-3.55, -2.40, 4.54, 4.962, Z_CEIL, Z_CEIL + 0.04),
            lib.mats["ceiling_tile"],
            WING,
            ROOM,
            role="ceiling",
            uv_tile=0.60,
        )
    )

    # 2 tubos LED lineales E-W centrados sobre el pasillo central (foto 11; prefijo Panel_L_* para cutaway_pa)
    for idx_l, lx in enumerate((-1.35, 1.95), start=1):
        _track(
            add_ceiling_light(
                col_pa,
                f"Panel_L_PA4_Chr{idx_l}",
                (lx, 6.58, Z_CEIL),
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

    # ------------------------------------------------------------------
    # 2. Muros blancos lisos + rodapié rojo + garganta y puerta azul pizarra
    # ------------------------------------------------------------------
    _track(
        add_wall_with_openings(
            col_pa,
            "PA4_Charlie_Muro_O",
            axis="X",
            fixed_coord=X_WALL_W,
            thickness=0.06,
            s0=4.986,
            s1=8.172,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_rod,
            baseboard_side=1,
            baseboard_h=0.10,
        )
    )
    _track(
        add_wall_with_openings(
            col_pa,
            "PA4_Charlie_Muro_E",
            axis="X",
            fixed_coord=X_WALL_E,
            thickness=0.06,
            s0=4.986,
            s1=8.172,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_rod,
            baseboard_side=-1,
            baseboard_h=0.10,
        )
    )
    _track(
        add_wall_with_openings(
            col_pa,
            "PA4_Charlie_Muro_N",
            axis="Y",
            fixed_coord=Y_WALL_N,
            thickness=0.10,
            s0=-3.84,
            s1=4.432,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_rod,
            baseboard_side=-1,
            baseboard_h=0.10,
        )
    )
    _track(
        add_wall_with_openings(
            col_pa,
            "PA4_Charlie_Muro_S",
            axis="Y",
            fixed_coord=Y_WALL_S,
            thickness=0.024,
            s0=-3.84,
            s1=4.432,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[
                {
                    "s0": -3.40,
                    "s1": -2.50,
                    "z0": Z_FLOOR,
                    "z1": 6.55,
                    "tag": "Entry",
                    "skip_baseboard": True,
                }
            ],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            baseboard_mat=mat_rod,
            baseboard_side=1,
            baseboard_h=0.10,
        )
    )

    # Revestimiento blanco de garganta de acceso (Y = 4.54 .. 4.962) + dintel + rodapié rojo
    _track(
        add_box(
            col_pa,
            "PA4_Charlie_Garganta_W",
            (-3.48, -3.40, 4.54, 4.962, Z_FLOOR, Z_CEIL),
            mat_wall,
            WING,
            ROOM,
            role="lining_wall",
        )
    )
    _track(
        add_box(
            col_pa,
            "PA4_Charlie_Garganta_E",
            (-2.50, -2.42, 4.54, 4.962, Z_FLOOR, Z_CEIL),
            mat_wall,
            WING,
            ROOM,
            role="lining_wall",
        )
    )
    _track(
        add_box(
            col_pa,
            "PA4_Charlie_Garganta_Dintel",
            (-3.48, -2.42, 4.54, 4.962, 6.55, Z_CEIL),
            mat_wall,
            WING,
            ROOM,
            role="lining_wall",
        )
    )
    _track(
        add_box(
            col_pa,
            "PA4_Charlie_Garganta_Rod_W",
            (-3.40, -3.385, 4.665, 4.986, Z_FLOOR, Z_FLOOR + 0.10),
            mat_rod,
            WING,
            ROOM,
            role="baseboard",
        )
    )
    _track(
        add_box(
            col_pa,
            "PA4_Charlie_Garganta_Rod_E",
            (-2.515, -2.50, 4.665, 4.986, Z_FLOOR, Z_FLOOR + 0.10),
            mat_rod,
            WING,
            ROOM,
            role="baseboard",
        )
    )

    # Puerta interior gris pizarra oscuro (abierta 75° hacia el interior Norte sin tocar paso V06 ni mobiliario)
    from . import photogrammetry_base as _pb

    mat_door_charlie = make_pbr_mat(
        "M1_PA_Charlie_Puerta_Pizarra",
        (0.20, 0.23, 0.26, 1.0),
        roughness=0.45,
    )
    door_objs = add_door_assembly(
        col_pa,
        "PA4_Charlie_Puerta_Entrada",
        axis="Y",
        fixed_coord=4.61,
        hinge_pos=-3.38,
        width=0.86,
        z0=Z_FLOOR,
        z1=6.55,
        open_deg=75.0,
        swing_sign=-1,
        dir_sign=1,
        mat_leaf=mat_door_charlie,
        mat_frame=mat_metal_blk,
        lib=lib,
        wing=WING,
        room=ROOM,
    )
    _track(door_objs)
    leaf_obj = next((o for o in door_objs if o.name.endswith("_Hoja")), None)
    if leaf_obj is not None:
        import os
        import struct
        import tempfile
        import zlib
        import bmesh

        mat_sign = bpy.data.materials.get("Mat_CartelPuerta_Charlie")
        if mat_sign is None:
            mat_sign = bpy.data.materials.get("M1_PA_Charlie_Cartel_Mat")
        if mat_sign is None:
            w, h = 256, 144
            img_name = "M1_Charlie_Cartel_Img"
            img = bpy.data.images.get(img_name)
            if img is None:
                px = [0.94, 0.94, 0.92, 1.0] * (w * h)

                def _rect(x0: int, y0: int, x1: int, y1: int, rgba: tuple[float, float, float, float]) -> None:
                    for yy in range(max(0, y0), min(h, y1)):
                        for xx in range(max(0, x0), min(w, x1)):
                            idx = (yy * w + xx) * 4
                            px[idx : idx + 4] = rgba

                _rect(0, 0, w, 5, (0.14, 0.22, 0.48, 1.0))
                _rect(0, h - 5, w, h, (0.14, 0.22, 0.48, 1.0))
                _rect(0, 0, 5, h, (0.68, 0.12, 0.12, 1.0))
                _rect(w - 5, 0, w, h, (0.68, 0.12, 0.12, 1.0))
                # IUAC header pill + red emblem bars
                _rect(82, h - 38, 174, h - 16, (0.68, 0.12, 0.12, 1.0))
                _rect(90, h - 33, 166, h - 21, (0.95, 0.95, 0.93, 1.0))
                # Dark bitmap glyphs "AULA" (top) and "CHARLIE" (mid)
                glyphs = {
                    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
                    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
                    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
                    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
                    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
                    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
                    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
                    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
                }

                def _draw_word(word: str, sx: int, top_y: int, sc: int, step: int, col: tuple[float, float, float, float]) -> None:
                    for gi, ch in enumerate(word):
                        rows = glyphs[ch]
                        for ry, rs in enumerate(rows):
                            for rx, bit in enumerate(rs):
                                if bit == "1":
                                    gx0 = sx + gi * step + rx * sc
                                    gy1 = top_y - ry * sc
                                    _rect(gx0, gy1 - sc, gx0 + sc, gy1, col)

                _draw_word("AULA", 62, h - 52, 4, 34, (0.06, 0.06, 0.08, 1.0))
                _draw_word("CHARLIE", 26, h - 88, 4, 30, (0.14, 0.24, 0.52, 1.0))
                _rect(44, 16, w - 44, 24, (0.14, 0.22, 0.48, 1.0))

                def _chunk(tag: bytes, payload: bytes) -> bytes:
                    body = tag + payload
                    return struct.pack("!I", len(payload)) + body + struct.pack("!I", zlib.crc32(body) & 0xFFFFFFFF)

                raw = bytearray()
                for yy in range(h - 1, -1, -1):
                    raw.append(0)
                    ro = yy * w * 4
                    for xx in range(w):
                        ii = ro + xx * 4
                        raw.append(max(0, min(255, int(px[ii] * 255.0 + 0.5))))
                        raw.append(max(0, min(255, int(px[ii + 1] * 255.0 + 0.5))))
                        raw.append(max(0, min(255, int(px[ii + 2] * 255.0 + 0.5))))
                ihdr = struct.pack("!IIBBBBB", w, h, 8, 2, 0, 0, 0)
                png_b = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + _chunk(b"IEND", b"")
                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                    tmp_png = tf.name
                    tf.write(png_b)
                try:
                    img = bpy.data.images.load(tmp_png, check_existing=False)
                    img.name = img_name
                    img.colorspace_settings.name = "sRGB"
                    img.pack()
                finally:
                    if os.path.exists(tmp_png):
                        os.remove(tmp_png)

            mat_sign = bpy.data.materials.new(name="M1_PA_Charlie_Cartel_Mat")
            mat_sign.use_nodes = True
            nt_s = mat_sign.node_tree
            nt_s.nodes.clear()
            out_s = nt_s.nodes.new("ShaderNodeOutputMaterial")
            bsdf_s = nt_s.nodes.new("ShaderNodeBsdfPrincipled")
            bsdf_s.inputs["Roughness"].default_value = 0.42
            tex_s = nt_s.nodes.new("ShaderNodeTexImage")
            tex_s.image = img
            nt_s.links.new(tex_s.outputs["Color"], bsdf_s.inputs["Base Color"])
            nt_s.links.new(bsdf_s.outputs["BSDF"], out_s.inputs["Surface"])

        for sname, y_off0, y_off1, rev in (
            ("PA4_Charlie_Puerta_Cartel", -0.024, -0.0215, False),
            ("PA4_Charlie_Puerta_Cartel_Int", 0.0215, 0.024, True),
        ):
            bm_s = bmesh.new()
            sx0, sx1, sz0, sz1 = 0.22, 0.58, 1.38, 1.58
            vs = [
                bm_s.verts.new((sx0, y_off0, sz0)),
                bm_s.verts.new((sx1, y_off0, sz0)),
                bm_s.verts.new((sx1, y_off1, sz0)),
                bm_s.verts.new((sx0, y_off1, sz0)),
                bm_s.verts.new((sx0, y_off0, sz1)),
                bm_s.verts.new((sx1, y_off0, sz1)),
                bm_s.verts.new((sx1, y_off1, sz1)),
                bm_s.verts.new((sx0, y_off1, sz1)),
            ]
            for fidx in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                bm_s.faces.new([vs[i] for i in fidx])
            bmesh.ops.recalc_face_normals(bm_s, faces=bm_s.faces)
            uv_l = bm_s.loops.layers.uv.new("UVMap")
            for face in bm_s.faces:
                for lp in face.loops:
                    co = lp.vert.co
                    uu = ((sx1 - co.x) if rev else (co.x - sx0)) / (sx1 - sx0)
                    vv = (co.z - sz0) / (sz1 - sz0)
                    lp[uv_l].uv = (uu, vv)
            me_s = bpy.data.meshes.new(f"{sname}_m")
            bm_s.to_mesh(me_s)
            bm_s.free()
            me_s.materials.append(mat_sign)
            ob_s = bpy.data.objects.new(sname, me_s)
            ob_s.parent = leaf_obj
            col_pa.objects.link(ob_s)
            _track(_pb.tag_obj(ob_s, WING, ROOM, "door", collision_group="PA4_Charlie_Puerta_Entrada_Leaf"))

    # ------------------------------------------------------------------
    # 3. Equipos y detalles en Muro Sur (Y = 4.986 cara interior)
    # ------------------------------------------------------------------
    tablero_ch = place_real_asset_mesh(
        col_pa,
        "PA4_Charlie_TableroElec",
        "bk_electrical_panel",
        (-1.50, -1.12, 4.986, 5.056, 5.782, 6.222),
        rot_euler=(0.0, 0.0, math.pi),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="stretch",
        align_y="min",
        collision_group="PA4_Charlie_TableroElec",
        tint_kwargs={
            "mat_prefix": "M1_Charlie_Tablero_",
            "tint_rgba": (0.85, 0.87, 0.89, 1.0),
            "tint_mix": 0.50,
        },
    )
    if tablero_ch is not None:
        _track(tablero_ch)
    aviso_ob = clone_obj_to_room(
        col_pa,
        "PA4_Charlie_Aviso_Voltaje",
        lib,
        "Charlie_Aviso_Voltaje",
        target_pos=(-1.31, 4.990, 6.40),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="fixture",
        anchor="center",
        collision_group="PA4_Charlie_Aviso_Voltaje",
    )
    if aviso_ob is not None and aviso_ob.type == "MESH" and aviso_ob.data:
        bm_av = bmesh.new()
        bm_av.from_mesh(aviso_ob.data)
        bmesh.ops.recalc_face_normals(bm_av, faces=bm_av.faces)
        bm_av.normal_update()
        bm_av.to_mesh(aviso_ob.data)
        bm_av.free()
        aviso_ob.data.update()
    _track(aviso_ob)

    # 3 ventanas cegadas blancas 2x2 alineadas a PA_Charlie_Nicho_Fondo_1..3
    for widx, (wx0, wx1) in enumerate(((0.46, 1.34), (1.62, 2.50), (2.78, 3.66)), start=1):
        cg = f"PA4_Charlie_VentCiega_{widx}"
        mx = 0.5 * (wx0 + wx1)
        _track(
            add_box(
                col_pa,
                f"PA4_Charlie_VentCiega_{widx}",
                (wx0 + 0.01, wx1 - 0.01, 4.986, 5.000, 5.71, 6.65),
                mat_wall,
                WING,
                ROOM,
                role="fixture",
                collision_group=cg,
            )
        )
        _track(
            add_box(
                col_pa,
                f"PA4_Charlie_VC_{widx}_B",
                (wx0, wx1, 4.996, 5.016, 5.70, 5.74),
                mat_pvc,
                WING,
                ROOM,
                role="fixture",
                collision_group=cg,
            )
        )
        _track(
            add_box(
                col_pa,
                f"PA4_Charlie_VC_{widx}_T",
                (wx0, wx1, 4.996, 5.016, 6.62, 6.66),
                mat_pvc,
                WING,
                ROOM,
                role="fixture",
                collision_group=cg,
            )
        )
        _track(
            add_box(
                col_pa,
                f"PA4_Charlie_VC_{widx}_L",
                (wx0, wx0 + 0.04, 4.996, 5.016, 5.74, 6.62),
                mat_pvc,
                WING,
                ROOM,
                role="fixture",
                collision_group=cg,
            )
        )
        _track(
            add_box(
                col_pa,
                f"PA4_Charlie_VC_{widx}_R",
                (wx1 - 0.04, wx1, 4.996, 5.016, 5.74, 6.62),
                mat_pvc,
                WING,
                ROOM,
                role="fixture",
                collision_group=cg,
            )
        )
        _track(
            add_box(
                col_pa,
                f"PA4_Charlie_VC_{widx}_MH",
                (wx0 + 0.04, wx1 - 0.04, 4.996, 5.011, 6.162, 6.198),
                mat_pvc,
                WING,
                ROOM,
                role="fixture",
                collision_group=cg,
            )
        )
        _track(
            add_box(
                col_pa,
                f"PA4_Charlie_VC_{widx}_MV",
                (mx - 0.018, mx + 0.018, 4.996, 5.013, 5.74, 6.62),
                mat_pvc,
                WING,
                ROOM,
                role="fixture",
                collision_group=cg,
            )
        )

    # ------------------------------------------------------------------
    # 4. Muro Este (Split A/C) y Muro Oeste (Pizarra + Estación Docente NO)
    # ------------------------------------------------------------------
    _track(
        spawn_tpl(
            col_pa,
            "PA4_Charlie_SplitAC_1",
            lib,
            "PA_Tpl_Split_AC",
            pos=(4.370, 6.58, 6.82),
            rot_z=math.pi / 2,
            wing=WING,
            room=ROOM,
            role="fixture",
            collision_group="PA4_Charlie_SplitAC_1",
        )
    )

    _track(
        add_whiteboard(
            col_pa,
            "PA4_Charlie_Pizarra",
            pos=(-3.778, 6.58, 6.02),
            normal_axis="+X",
            w=1.76,
            h=1.04,
            lib=lib,
            wing=WING,
            room=ROOM,
            frame_kind="alu",
        )
    )

    # Escritorio docente caoba real (Escritorio_Docente_Aula de planta_alta_colab.blend) en esquina NO
    esc_doc = spawn_tpl(
        col_pa,
        "PA4_Charlie_EscDoc",
        lib,
        "Escritorio_Docente_Aula",
        pos=(-2.79, 7.565, Z_FLOOR),
        rot_z=-0.5 * math.pi,
        wing=WING,
        room=ROOM,
        role="furniture",
        scale=(1.03 / 1.397, 0.62 / 0.6837, 0.750 / 0.7671),
        ground_z=Z_FLOOR,
        collision_group="PA4_Charlie_EscDoc",
    )
    if esc_doc is not None:
        bpy.context.view_layer.update()
        bb_ed = world_bbox_room(esc_doc)
        if bb_ed is not None:
            ex0, ex1, ey0, ey1, ez0, _ez1 = bb_ed
            esc_doc.location.x += (-2.79) - 0.5 * (ex0 + ex1)
            esc_doc.location.y += 7.565 - 0.5 * (ey0 + ey1)
            esc_doc.location.z += Z_FLOOR - ez0
        _track(esc_doc)

    _track(
        spawn_tpl(
            col_pa,
            "PA4_Charlie_SillaDocente",
            lib,
            "PA_Tpl_Silla_Escolar",
            pos=(-3.42, 7.56, Z_FLOOR),
            rot_z=-math.pi / 2,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group="PA4_Charlie_SillaDocente",
        )
    )
    _track(
        spawn_tpl(
            col_pa,
            "PA4_Charlie_Papelera",
            lib,
            "PA_Tpl_Papelera_BK",
            pos=(-3.42, 7.98, Z_FLOOR),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=Z_FLOOR,
            collision_group="PA4_Charlie_Papelera",
        )
    )
    _track(
        spawn_tpl(
            col_pa,
            "PA4_Charlie_Lapicero",
            lib,
            "PA_Tpl_Lapicero_BK",
            pos=(-2.78, 7.88, 5.212),
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role="furniture",
            ground_z=5.212,
            collision_group="PA4_Charlie_Lapicero",
            stack_on="PA4_Charlie_EscDoc",
        )
    )

    # ------------------------------------------------------------------
    # 5. 20 Pupitres en 5 columnas x 4 filas mirando al Oeste (-X)
    # ------------------------------------------------------------------
    x_cols = (-1.65, -0.60, 0.45, 1.50, 2.55)
    y_rows = (7.83, 7.18, 5.98, 5.33)  # pares Norte (7.83, 7.18) y Sur (5.98, 5.33) con pasillo central 0.60 m
    white_slots = {(1, 1), (3, 0), (0, 2), (4, 3)}
    grey_slots = {(2, 2), (1, 3), (3, 1)}
    desk_idx = 0
    for c_idx, cx in enumerate(x_cols):
        for r_idx, cy in enumerate(y_rows):
            desk_idx += 1
            if (c_idx, r_idx) in white_slots:
                tpl_name = "PA_Tpl_Pupitre_white"
            elif (c_idx, r_idx) in grey_slots:
                tpl_name = "PA_Tpl_Pupitre_grey"
            else:
                tpl_name = "PA_Tpl_Pupitre_wood"
            dname = f"PA4_Charlie_Pupitre_{desk_idx:02d}"
            _track(
                spawn_tpl(
                    col_pa,
                    dname,
                    lib,
                    tpl_name,
                    pos=(cx, cy, Z_FLOOR),
                    rot_z=math.pi / 2,
                    wing=WING,
                    room=ROOM,
                    role="furniture",
                    ground_z=Z_FLOOR,
                    collision_group=dname,
                )
            )

    bpy.context.view_layer.update()
    collisions = check_room_aabb_collisions(col_pa, ROOM, margin=-0.008)
    assert not collisions, f"Colisiones detectadas en Aula Charlie: {collisions}"

    summary = {
        "wing": WING,
        "room": ROOM,
        "objects_created": len(created_names),
        "desks_count": desk_idx,
        "interior_bounds": [
            round(X_WALL_W + 0.03, 4),
            round(X_WALL_E - 0.03, 4),
            round(Y_WALL_S + 0.012, 4),
            round(Y_WALL_N - 0.05, 4),
            Z_FLOOR,
            Z_CEIL,
        ],
        "collisions": collisions,
    }
    stats.setdefault("pa_rooms", {})[ROOM] = summary
    return summary
