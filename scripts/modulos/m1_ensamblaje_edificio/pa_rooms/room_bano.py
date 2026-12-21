"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/room_bano.py

Reconstrucción arquitectónica y fotogramétrica de Planta Alta Ala PA2 — Baño Uso Múltiple
(`m1_wing="PA2"`, `m1_room="bano"`), calibrada contra el Banco de Fotos real
(`19_bano_1.jpeg`, `20_bano_2.jpeg`) y `planta_alta_colab.blend` en escala exacta 1:1
y cero colisiones AABB.
"""
from __future__ import annotations

import math
from typing import Any

import bmesh
import bpy
from mathutils import Vector

from .photogrammetry_base import (
    PAAssetLibrary,
    add_box,
    add_ceiling_light,
    add_cyl,
    add_door_assembly,
    add_pleated_curtain,
    add_wall_with_openings,
    check_room_aabb_collisions,
    clone_obj_to_room,
    get_or_reuse_mat,
    make_pbr_mat,
    place_real_asset_mesh,
    tag_obj,
)

WING = "PA2"
ROOM = "bano"

# Cotas exactas de cavidad interior PA2 / Baño (1.90 x 2.04 x 2.95 m)
X_WEST = -23.25
X_EAST = -21.35
Y_SOUTH = 0.56
Y_NORTH = 2.60
Z_FLOOR = 4.462
Z_DADO_TILE = 7.062
Z_CEIL = 7.412

X_MARBLE_FACE = -21.425


def _get_bano_tile_mat(lib: PAAssetLibrary) -> bpy.types.Material:
    """
    `PA_Pared_Bano_Blanca_BK` trae un nodo `ShaderNodeMath(GREATER_THAN, 2.60)` sobre
    `Geometry.Position.Z` heredado del origen Z=0 de colab. Al elevar el umbral a
    `Z_DADO_TILE` (7.062 m) en una copia local del material se preservan íntegros los
    mapas 4K de baldosa cerámica 20x20 cm entre Z=4.462 y Z=7.062.
    """
    mat_name = "M1_PA_Wall_Bano_Tile_Z706"
    existing = bpy.data.materials.get(mat_name)
    if existing is not None:
        return existing
    base = lib.mats["wall_bano_tile"]
    mat = base.copy()
    mat.name = mat_name
    if mat.use_nodes and mat.node_tree:
        for node in mat.node_tree.nodes:
            if node.type == "MATH" and getattr(node, "operation", "") == "GREATER_THAN":
                if len(node.inputs) > 1 and not node.inputs[1].is_linked:
                    if float(node.inputs[1].default_value) < Z_DADO_TILE:
                        node.inputs[1].default_value = Z_DADO_TILE
    return mat


def _clone_assembly_rot0(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    parts: list[tuple[str, str, tuple[float, float, float]]],
    ref_pos: tuple[float, float, float],
    dst_pos: tuple[float, float, float],
    role: str,
    collision_group: str,
) -> list[bpy.types.Object]:
    """
    Clona un conjunto multi-parte de `planta_alta_colab.blend` en su orientación cardinal
    nativa (rot_z = 0°, puerta Norte / ventana Sur / mármol Este) trasladado a `dst_pos`.
    """
    created: list[bpy.types.Object] = []
    rx, ry, rz = ref_pos
    tx, ty, tz = dst_pos

    for dst_name, src_name, colab_offset in parts:
        src = lib.get_obj(src_name)
        if src is None or src.type != "MESH" or src.data is None or len(src.data.vertices) == 0:
            continue
        mw = src.matrix_world
        pts = [mw @ v.co for v in src.data.vertices]
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        zs = [p.z for p in pts]
        piv_x = 0.5 * (min(xs) + max(xs)) + colab_offset[0]
        piv_y = 0.5 * (min(ys) + max(ys)) + colab_offset[1]
        piv_z = min(zs) + colab_offset[2]

        dx, dy, dz = piv_x - rx, piv_y - ry, piv_z - rz
        target_pos = (tx + dx, ty + dy, tz + dz)

        ob = clone_obj_to_room(
            col_pa,
            dst_name,
            lib,
            src_name,
            target_pos=target_pos,
            rot_z=0.0,
            wing=WING,
            room=ROOM,
            role=role,
            anchor="bottom_center",
            collision_group=collision_group,
        )
        if ob is not None:
            created.append(ob)
    return created


def _make_bano_bitmap_mat(mat_name: str, img_name: str, w: int, h: int, kind: str) -> bpy.types.Material:
    """Genera textura 2D procedural empaquetada sin Pillow para carteles/hojas reales."""
    existing_mat = bpy.data.materials.get(mat_name)
    if existing_mat is not None:
        return existing_mat

    img = bpy.data.images.get(img_name)
    if img is None:
        import os
        import struct
        import tempfile
        import zlib

        px = [0.95, 0.95, 0.93, 1.0] * (w * h)

        def _fill_rect(x0: int, y0: int, x1: int, y1: int, rgba: tuple[float, float, float, float]) -> None:
            for yy in range(max(0, y0), min(h, y1)):
                for xx in range(max(0, x0), min(w, x1)):
                    idx = (yy * w + xx) * 4
                    px[idx : idx + 4] = rgba

        if kind == "danado":
            # Papel blanco con borde fino gris y rotulación clara "Dañado" centrada (y crece hacia arriba)
            _fill_rect(0, 0, w, 4, (0.65, 0.65, 0.65, 1.0))
            _fill_rect(0, h - 4, w, h, (0.65, 0.65, 0.65, 1.0))
            _fill_rect(0, 0, 4, h, (0.65, 0.65, 0.65, 1.0))
            _fill_rect(w - 4, 0, w, h, (0.65, 0.65, 0.65, 1.0))
            ink = (0.06, 0.06, 0.08, 1.0)
            glyphs = {
                "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
                "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
                "n": ["00000", "00000", "10110", "11001", "10001", "10001", "10001"],
                "d": ["00001", "00001", "01101", "10011", "10001", "10001", "01111"],
                "o": ["00000", "00000", "01110", "10001", "10001", "10001", "01110"],
            }
            word = "Danado"
            sx = 22
            scale_x, scale_y = 6, 7
            step_x = 36
            top_y = h - 40
            for gi, ch in enumerate(word):
                if ch == "n" and gi == 2:
                    # Tilde '~' nítida sobre ñ
                    _fill_rect(sx + gi * step_x + 3, top_y - 9, sx + gi * step_x + 16, top_y - 4, ink)
                    _fill_rect(sx + gi * step_x + 14, top_y - 12, sx + gi * step_x + 27, top_y - 7, ink)
                rows = glyphs[ch]
                for ry, row_s in enumerate(rows):
                    for rx, bit in enumerate(row_s):
                        if bit == "1":
                            gx0 = sx + gi * step_x + rx * scale_x
                            gy1 = top_y - ry * scale_y
                            _fill_rect(gx0, gy1 - scale_y, gx0 + scale_x, gy1, ink)
        else:
            # Hoja blanca plastificada con encabezado azul/rojo y renglones de normas del baño
            _fill_rect(0, 0, w, 3, (0.72, 0.72, 0.72, 1.0))
            _fill_rect(0, h - 3, w, h, (0.72, 0.72, 0.72, 1.0))
            _fill_rect(18, h - 36, w - 18, h - 22, (0.08, 0.22, 0.54, 1.0))
            _fill_rect(26, h - 46, w - 26, h - 40, (0.72, 0.12, 0.12, 1.0))
            for li in range(9):
                yy = h - 68 - li * 22
                w_line = int((w - 52) * (0.95 if li % 3 != 2 else 0.68))
                _fill_rect(24, yy - 5, 24 + w_line, yy, (0.20, 0.22, 0.26, 1.0))

        def _png_chunk(tag: bytes, payload: bytes) -> bytes:
            body = tag + payload
            return struct.pack("!I", len(payload)) + body + struct.pack("!I", zlib.crc32(body) & 0xFFFFFFFF)

        raw_rows = bytearray()
        for yy in range(h - 1, -1, -1):
            raw_rows.append(0)
            row_off = yy * w * 4
            for xx in range(w):
                idx = row_off + xx * 4
                raw_rows.append(max(0, min(255, int(px[idx] * 255.0 + 0.5))))
                raw_rows.append(max(0, min(255, int(px[idx + 1] * 255.0 + 0.5))))
                raw_rows.append(max(0, min(255, int(px[idx + 2] * 255.0 + 0.5))))
        ihdr = struct.pack("!IIBBBBB", w, h, 8, 2, 0, 0, 0)
        png_bytes = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(bytes(raw_rows), 6)) + _png_chunk(b"IEND", b"")

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tmp_png = tf.name
            tf.write(png_bytes)
        try:
            img = bpy.data.images.load(tmp_png, check_existing=False)
            img.name = img_name
            img.colorspace_settings.name = "sRGB"
            img.pack()
        finally:
            if os.path.exists(tmp_png):
                os.remove(tmp_png)
        assert img.packed_file is not None, f"Fallo pack() en {img_name}"

    mat = bpy.data.materials.new(name=mat_name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.62
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _add_uv_sign_box(
    col_pa: bpy.types.Collection,
    name: str,
    bounds: tuple[float, float, float, float, float, float],
    face_normal: str,
    mat: bpy.types.Material,
    collision_group: str,
) -> bpy.types.Object:
    """Caja delgada con UV 0..1 orientada para que el texto sea legible desde el interior."""
    x0, x1, y0, y1, z0, z1 = bounds
    bm = bmesh.new()
    verts = [
        bm.verts.new((x0, y0, z0)),
        bm.verts.new((x1, y0, z0)),
        bm.verts.new((x1, y1, z0)),
        bm.verts.new((x0, y1, z0)),
        bm.verts.new((x0, y0, z1)),
        bm.verts.new((x1, y0, z1)),
        bm.verts.new((x1, y1, z1)),
        bm.verts.new((x0, y1, z1)),
    ]
    for fidx in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([verts[i] for i in fidx])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        for lp in face.loops:
            co = lp.vert.co
            v_coord = (co.z - z0) / max(1e-6, z1 - z0)
            if face_normal == "+X":
                u_coord = (co.y - y0) / max(1e-6, y1 - y0)
            elif face_normal == "+Y":
                u_coord = (x1 - co.x) / max(1e-6, x1 - x0)
            else:
                u_coord = (co.x - x0) / max(1e-6, x1 - x0)
            lp[uv_layer].uv = (u_coord, v_coord)
    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col_pa.objects.link(ob)
    return tag_obj(ob, WING, ROOM, "fixture", collision_group=collision_group)


def build_bano(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    stats: dict[str, Any],
) -> dict[str, Any]:
    """Construye Baño Uso Múltiple (PA2) hermético, con materiales reales y cero colisiones AABB."""
    created: list[bpy.types.Object] = []

    mat_wall = lib.mats["wall_white"]
    mat_tile = _get_bano_tile_mat(lib)
    mat_floor = lib.mats["floor_bano"]
    mat_ceil = lib.mats["ceiling_smooth"]
    mat_marmol = lib.mats["wall_bano_marmol"]
    mat_liston = get_or_reuse_mat(
        "PA_Liston_Ocre_Marmol",
        lambda: make_pbr_mat("M1_PA_Liston_Ocre_Marmol", (0.58, 0.43, 0.20, 1.0), roughness=0.32),
    )
    mat_espejo = make_pbr_mat("M1_PA_Espejo_Bano_Crisp", (0.85, 0.88, 0.90, 1.0), roughness=0.01, metallic=0.98)
    mat_alu = lib.mats["alu_silver"]
    mat_frosted = lib.mats["vidrio_frosted"]
    mat_chrome = lib.mats["chrome"]
    mat_pvc = lib.mats["pvc_white"]

    # 1. Piso cerámica marrón traba ladrillo
    created.append(
        add_box(
            col_pa,
            "PA2_Bano_Piso",
            (X_WEST - 0.02, X_EAST + 0.02, Y_SOUTH - 0.02, Y_NORTH + 0.02, 4.440, Z_FLOOR),
            mat_floor,
            WING,
            ROOM,
            role="floor",
            uv_tile=0.35,
        )
    )

    # 2. Cielorraso blanco liso + luminaria cuadrada centrada (prefijos Techo_* / Panel_L_*)
    created.append(
        add_box(
            col_pa,
            "Techo_PA2_Bano",
            (X_WEST - 0.02, X_EAST + 0.02, Y_SOUTH - 0.02, Y_NORTH + 0.02, Z_CEIL, 7.452),
            mat_ceil,
            WING,
            ROOM,
            role="ceiling",
            uv_tile=1.0,
        )
    )
    created.extend(
        add_ceiling_light(
            col_pa,
            "Panel_L_Bano_1",
            pos=(-22.30, 1.58, Z_CEIL),
            style="square_surface",
            sx=0.56,
            sy=0.56,
            energy=62.0,
            lib=lib,
            wing=WING,
            room=ROOM,
            warm=False,
        )
    )

    # 3. Muros perimetrales (Oeste liso cerámico, Norte con puerta+montante Int3B,
    #    Sur con ventana alta alineada a PA_Ventana_Jefatura_1, Este con mármol + listón)
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA2_Bano_Muro_Oeste",
            axis="X",
            fixed_coord=X_WEST + 0.03,
            thickness=0.06,
            s0=Y_SOUTH,
            s1=Y_NORTH,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            dado_mat=mat_tile,
            dado_z=Z_DADO_TILE,
            dado_uv_tile=0.40,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA2_Bano_Muro_Sur",
            axis="Y",
            fixed_coord=Y_SOUTH + 0.03,
            thickness=0.06,
            s0=X_WEST + 0.06,
            s1=X_EAST - 0.06,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[
                {
                    "s0": -22.54,
                    "s1": -21.56,
                    "z0": 6.50,
                    "z1": 6.98,
                    "tag": "WinS",
                }
            ],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            dado_mat=mat_tile,
            dado_z=Z_DADO_TILE,
            dado_uv_tile=0.40,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA2_Bano_Muro_Este",
            axis="X",
            fixed_coord=X_EAST - 0.03,
            thickness=0.06,
            s0=Y_SOUTH,
            s1=Y_NORTH,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
        )
    )
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA2_Bano_Muro_Norte",
            axis="Y",
            fixed_coord=Y_NORTH - 0.03,
            thickness=0.06,
            s0=X_WEST + 0.06,
            s1=X_EAST - 0.06,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[
                {
                    "s0": -23.01,
                    "s1": -22.14,
                    "z0": Z_FLOOR,
                    "z1": 6.46,
                    "tag": "Entry",
                },
                {
                    "s0": -23.01,
                    "s1": -22.14,
                    "z0": 6.60,
                    "z1": 7.14,
                    "tag": "Transom",
                },
            ],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
            dado_mat=mat_tile,
            dado_z=Z_DADO_TILE,
            dado_uv_tile=0.40,
        )
    )

    # Garganta interior blanca hacia el marco desplazado de Int3B_Puerta_Bano (sin duplicar hoja/celosía)
    created.append(add_box(col_pa, "PA2_Bano_Garganta_O", (-23.05, -23.01, Y_NORTH, Y_NORTH + 0.04, Z_FLOOR, 6.50), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "PA2_Bano_Garganta_E", (-22.14, -22.10, Y_NORTH, Y_NORTH + 0.04, Z_FLOOR, 6.50), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "PA2_Bano_Garganta_T", (-23.01, -22.14, Y_NORTH, Y_NORTH + 0.04, 6.46, 6.50), mat_wall, WING, ROOM, "lining_wall"))

    # Zócalo de mármol gris-dorado en muro Este (X_MARBLE_FACE = -21.425) + listón ocre + hoja normas
    created.append(
        add_box(
            col_pa,
            "PA2_Bano_Zocalo_Marmol_Este",
            (X_MARBLE_FACE, X_EAST - 0.06, Y_SOUTH + 0.06, Y_NORTH - 0.06, Z_FLOOR, 5.750),
            mat_marmol,
            WING,
            ROOM,
            role="lining_wall",
            uv_tile=0.80,
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA2_Bano_Cenefa_Marmol_Este",
            (X_MARBLE_FACE, X_EAST - 0.06, Y_SOUTH + 0.06, Y_NORTH - 0.06, 5.750, 5.766),
            mat_liston,
            WING,
            ROOM,
            role="lining_wall",
            uv_tile=0.80,
        )
    )
    mat_normas = _make_bano_bitmap_mat("M1_PA_Bano_Hoja_Normas_Mat", "M1_Bano_Hoja_Normas_Img", 256, 320, "normas")
    created.append(
        _add_uv_sign_box(
            col_pa,
            "PA2_Bano_Hoja_Normas",
            (X_MARBLE_FACE - 0.004, X_MARBLE_FACE - 0.001, 0.68, 0.90, 5.34, 5.64),
            "-X",
            mat_normas,
            "Bano_Hoja_Normas",
        )
    )

    # 4. Ventana alta Sur con derrames a PA_Ventana_Jefatura_1 + marco aluminio + vidrio esmerilado + cortina azul
    wx0, wx1 = -22.54, -21.56
    wy0, wy1 = 0.44, 0.48
    wz0, wz1 = 6.50, 6.98
    wf = 0.030
    cg_win = "Bano_WinS"
    created.append(add_box(col_pa, "Bano_WinS_Derr_O", (wx0 - 0.03, wx0, 0.405, Y_SOUTH, wz0, wz1), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "Bano_WinS_Derr_E", (wx1, wx1 + 0.03, 0.405, Y_SOUTH, wz0, wz1), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "Bano_WinS_Derr_Bot", (wx0, wx1, 0.405, Y_SOUTH, wz0 - 0.03, wz0), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "Bano_WinS_Derr_Top", (wx0, wx1, 0.405, Y_SOUTH, wz1, wz1 + 0.03), mat_wall, WING, ROOM, "lining_wall"))
    created.append(add_box(col_pa, "Bano_WinS_Marco_Bot", (wx0, wx1, wy0, wy1, wz0, wz0 + wf), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinS_Marco_Top", (wx0, wx1, wy0, wy1, wz1 - wf, wz1), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinS_Marco_O", (wx0, wx0 + wf, wy0, wy1, wz0 + wf, wz1 - wf), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinS_Marco_E", (wx1 - wf, wx1, wy0, wy1, wz0 + wf, wz1 - wf), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinS_Parteluz", (-22.065, -22.035, wy0 + 0.005, wy1 - 0.005, wz0 + wf, wz1 - wf), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinS_Vidrio_O", (wx0 + wf, -22.065, wy0 + 0.014, wy1 - 0.014, wz0 + wf, wz1 - wf), mat_frosted, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinS_Vidrio_E", (-22.035, wx1 - wf, wy0 + 0.014, wy1 - 0.014, wz0 + wf, wz1 - wf), mat_frosted, WING, ROOM, "fixture", collision_group=cg_win))

    created.extend(
        add_pleated_curtain(
            col_pa,
            "PA2_Bano_Cortina_Sur",
            x0=-22.54,
            x1=-21.56,
            y_center=0.66,
            z0=6.42,
            z1=7.02,
            lib=lib,
            wing=WING,
            room=ROOM,
            mat_key="cortina_bano",
            axis="Y",
        )
    )

    # 5. Sanitarios en muro Este (cara mármol X_MARBLE_FACE = -21.425, mirando -X)
    # 5A. Lavamanos suspendido + grifería + sifón PVC (`Bano_Lavamanos`)
    sink_parts = [
        ("PA2_Bano_LavSusp_Oval_washbasin", "Bano_LavSusp_Oval_washbasin_.white..001", (0.0, 0.0, 0.0)),
        ("PA2_Bano_LavSusp_Faucet_foot", "Bano_LavSusp_Faucet_-_foot.001", (-0.016, 0.0, 0.0)),
        ("PA2_Bano_LavSusp_Faucet", "Bano_LavSusp_Faucet_.001", (-0.016, 0.0, 0.0)),
        ("PA2_Bano_LavSusp_lower_sink_drain", "Bano_LavSusp_lower_sink_drain.001", (-0.1818, 0.0461, 0.0375)),
        ("PA2_Bano_Lav_Sifon_Horiz", "Bano_Lav_Sifon_Horiz", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Lav_Sifon_Roseta", "Bano_Lav_Sifon_Roseta", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Lav_Sifon_Vaso", "Bano_Lav_Sifon_Vaso", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Lav_Sifon_Vert", "Bano_Lav_Sifon_Vert", (0.0, 0.0, 0.0)),
    ]
    created.extend(
        _clone_assembly_rot0(
            col_pa,
            lib,
            sink_parts,
            ref_pos=(-14.6090, -3.9600, 0.0),
            dst_pos=(X_MARBLE_FACE, 2.04, 4.450),
            role="fixture",
            collision_group="Bano_Lavamanos",
        )
    )

    # 5B. Espejo sobre lavamanos (Y[1.70, 2.38], Z[5.56, 6.30])
    cg_esp = "Bano_Espejo"
    ef = 0.022
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Marco_Bot", (X_MARBLE_FACE - 0.020, X_MARBLE_FACE, 1.70, 2.38, 5.560, 5.560 + ef), mat_alu, WING, ROOM, "fixture", collision_group=cg_esp))
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Marco_Top", (X_MARBLE_FACE - 0.020, X_MARBLE_FACE, 1.70, 2.38, 6.300 - ef, 6.300), mat_alu, WING, ROOM, "fixture", collision_group=cg_esp))
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Marco_S", (X_MARBLE_FACE - 0.020, X_MARBLE_FACE, 1.70, 1.70 + ef, 5.560 + ef, 6.300 - ef), mat_alu, WING, ROOM, "fixture", collision_group=cg_esp))
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Marco_N", (X_MARBLE_FACE - 0.020, X_MARBLE_FACE, 2.38 - ef, 2.38, 5.560 + ef, 6.300 - ef), mat_alu, WING, ROOM, "fixture", collision_group=cg_esp))
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Vidrio", (X_MARBLE_FACE - 0.013, X_MARBLE_FACE - 0.001, 1.70 + ef, 2.38 - ef, 5.560 + ef, 6.300 - ef), mat_espejo, WING, ROOM, "fixture", collision_group=cg_esp))

    # 5C. Portapapel cerámico + rollo (`Bano_Portapapel`, Y=1.56, Z=5.24)
    portapapel_parts = [
        ("PA2_Bano_Portapapel_Ceram", "Bano_Portapapel_Ceram", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Portapapel_Rollo", "Bano_Portapapel_Rollo", (-0.006, 0.0, 0.0)),
    ]
    created.extend(
        _clone_assembly_rot0(
            col_pa,
            lib,
            portapapel_parts,
            ref_pos=(-14.6090, -4.5200, 0.7900),
            dst_pos=(X_MARBLE_FACE, 1.56, 5.24),
            role="fixture",
            collision_group="Bano_Portapapel",
        )
    )

    # 5D. Poceta WC (`Bano_WC`, Y=1.18, tanque adosado a X=-21.430, taza hacia -X)
    wc_parts = [
        ("PA2_Bano_WC_Real_toilet2", "Bano_WC_Real_toilet2", (0.0, 0.0, 0.0)),
        ("PA2_Bano_WC_Real_toilet2_Base", "Bano_WC_Real_toilet2.001", (0.0, 0.0, 0.0)),
        ("PA2_Bano_WC_Real_Button", "Bano_WC_Real_Button", (0.0, 0.0, 0.0)),
    ]
    created.extend(
        _clone_assembly_rot0(
            col_pa,
            lib,
            wc_parts,
            ref_pos=(-14.6110, -5.0600, 0.0),
            dst_pos=(X_MARBLE_FACE - 0.005, 1.18, Z_FLOOR),
            role="fixture",
            collision_group="Bano_WC",
        )
    )

    # 6. Urinario en muro Sur bajo la ventana + letrero "Dañado" (`Bano_Urinario`)
    urin_parts = [
        ("PA2_Bano_Urinario_Sur", "Bano_Urinario_Sur", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Urin_Valvula", "Bano_Urin_Valvula", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Urin_Sifon_H", "Bano_Urin_Sifon_H", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Urin_Sifon_U", "Bano_Urin_Sifon_U", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Urin_Sifon_V", "Bano_Urin_Sifon_V", (0.0, 0.0, 0.0)),
    ]
    created.extend(
        _clone_assembly_rot0(
            col_pa,
            lib,
            urin_parts,
            ref_pos=(-15.7200, -5.7980, 0.2950),
            dst_pos=(-22.28, 0.625, 4.757),
            role="fixture",
            collision_group="Bano_Urinario",
        )
    )
    mat_danado = _make_bano_bitmap_mat("M1_PA_Bano_Cartel_Danado_Mat", "M1_Bano_Cartel_Danado_Img", 256, 128, "danado")
    created.append(
        _add_uv_sign_box(
            col_pa,
            "Bano_Cartel_Danado",
            (-22.39, -22.17, 0.622, 0.635, 5.48, 5.62),
            "+Y",
            mat_danado,
            "Bano_Urinario",
        )
    )

    # 7. Ducha en esquina Suroeste (X[-23.19, -22.61], Y[0.62, 1.54])
    cg_ducha = "Bano_Ducha_Murete"
    created.append(
        add_box(
            col_pa,
            "PA2_Bano_Ducha_Murete",
            (X_WEST + 0.06, -22.61, 1.44, 1.54, Z_FLOOR, 6.54),
            mat_tile,
            WING,
            ROOM,
            role="fixture",
            uv_tile=0.40,
            collision_group=cg_ducha,
        )
    )
    created.append(
        add_box(
            col_pa,
            "PA2_Bano_Ducha_Brocal",
            (-22.71, -22.61, Y_SOUTH + 0.06, 1.44, Z_FLOOR, 4.572),
            mat_tile,
            WING,
            ROOM,
            role="fixture",
            uv_tile=0.40,
            collision_group=cg_ducha,
        )
    )
    # Grifería mezcladora real (bk_shower_mixer), brazo y regadera en muro Oeste (X=-23.19, Y=1.04)
    mezcladora = place_real_asset_mesh(
        col_pa,
        "PA2_Bano_Ducha_Mezcladora",
        "bk_shower_mixer",
        (X_WEST + 0.06, X_WEST + 0.105, 0.92, 1.16, 5.52, 5.68),
        rot_euler=(0.5 * math.pi, 0.5 * math.pi, 0.5 * math.pi),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="uniform",
        align_x="min",
        collision_group=cg_ducha,
    )
    if mezcladora is not None:
        created.append(mezcladora)
    created.append(
        add_cyl(
            col_pa,
            "PA2_Bano_Ducha_Escudo",
            (X_WEST + 0.06, 1.04, 6.510),
            (X_WEST + 0.075, 1.04, 6.510),
            0.030,
            mat_chrome,
            WING,
            ROOM,
            role="fixture",
            segs=18,
            collision_group=cg_ducha,
        )
    )
    created.append(
        add_cyl(
            col_pa,
            "PA2_Bano_Ducha_Brazo",
            (X_WEST + 0.06, 1.04, 6.510),
            (-22.90, 1.04, 6.510),
            0.013,
            mat_chrome,
            WING,
            ROOM,
            role="fixture",
            segs=16,
            collision_group=cg_ducha,
        )
    )
    regadera = clone_obj_to_room(
        col_pa,
        "PA2_Bano_Ducha_Regadera",
        lib,
        "Bano_Ducha_Regadera",
        target_pos=(-22.90, 1.04, 6.440),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="fixture",
        anchor="bottom_center",
        collision_group=cg_ducha,
    )
    if regadera is not None:
        created.append(regadera)

    desague = clone_obj_to_room(
        col_pa,
        "PA2_Bano_Ducha_Desague",
        lib,
        "Bano_Ducha_Desague",
        target_pos=(-22.88, 1.04, Z_FLOOR),
        rot_z=0.0,
        wing=WING,
        room=ROOM,
        role="floor",
        anchor="bottom_center",
    )
    if desague is not None:
        created.append(desague)

    bpy.context.view_layer.update()
    collisions = check_room_aabb_collisions(col_pa, ROOM, margin=-0.008)
    assert not collisions, f"Colisiones AABB detectadas en Baño PA2: {collisions}"

    summary = {
        "wing": WING,
        "room": ROOM,
        "objects_created": len(created),
        "cavity_bounds": {
            "x": [X_WEST, X_EAST],
            "y": [Y_SOUTH, Y_NORTH],
            "z": [Z_FLOOR, Z_CEIL],
        },
        "outer_envelope": [-23.28, -21.32, 0.405, 2.66, 4.440, 7.452],
        "lights_count": 1,
        "aabb_collisions": len(collisions),
        "collisions": collisions,
    }
    stats.setdefault("pa_rooms", {})[ROOM] = summary
    return summary
