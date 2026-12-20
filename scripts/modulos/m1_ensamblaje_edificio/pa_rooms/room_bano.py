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

# Cotas exactas de cavidad interior PA2 / Baño (2.54 x 1.90 x 2.95 m)
X_WEST = -25.90
X_EAST = -23.36
Y_SOUTH = 2.12
Y_NORTH = 4.02
Z_FLOOR = 4.462
Z_DADO_TILE = 7.062
Z_CEIL = 7.412

Y_MARBLE_FACE = 2.135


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


def _clone_assembly_rot_neg90(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    parts: list[tuple[str, str, tuple[float, float, float]]],
    ref_pos: tuple[float, float, float],
    dst_pos: tuple[float, float, float],
    role: str,
    collision_group: str,
) -> list[bpy.types.Object]:
    """
    Clona un conjunto multi-parte de `planta_alta_colab.blend` rotando -90° en Z
    alrededor de `ref_pos` y ubicándolo en `dst_pos`, manteniendo todas las piezas
    solidarias y sin deformar escalas.
    """
    created: list[bpy.types.Object] = []
    rx, ry, rz = ref_pos
    tx, ty, tz = dst_pos
    rot_z = -0.5 * math.pi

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
        target_pos = (tx + dy, ty - dx, tz + dz)

        ob = clone_obj_to_room(
            col_pa,
            dst_name,
            lib,
            src_name,
            target_pos=target_pos,
            rot_z=rot_z,
            wing=WING,
            room=ROOM,
            role=role,
            anchor="bottom_center",
            collision_group=collision_group,
        )
        if ob is not None:
            created.append(ob)
    return created


def _add_tilted_box(
    col_pa: bpy.types.Collection,
    name: str,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    rot_y: float,
    mat: bpy.types.Material,
    role: str,
    collision_group: str,
) -> bpy.types.Object:
    """Crea una lama rectangular inclinada en eje Y (para celosía de montante)."""
    sx, sy, sz = size
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    bm.normal_update()
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.location = center
    ob.rotation_euler = (0.0, rot_y, 0.0)
    col_pa.objects.link(ob)
    return tag_obj(ob, WING, ROOM, role, collision_group=collision_group)


def _add_east_wall_and_openings(
    col_pa: bpy.types.Collection,
    lib: PAAssetLibrary,
    mat_tile: bpy.types.Material,
    mat_wall: bpy.types.Material,
) -> list[bpy.types.Object]:
    """
    Construye el muro Este (X=-23.32, thk=0.08 -> X[-23.36, -23.28]) con ambos vanos
    apilados en Y[2.28, 3.08] (Puerta Z[4.462, 6.52] + Montante Z[6.68, 7.12]) sin
    solapes, más la puerta gris con rejilla inferior y el montante de 5 lamas.
    """
    created: list[bpy.types.Object] = []
    x0, x1 = -23.36, -23.28

    # Paños sólidos Sur y Norte (cerámica hasta 7.062, pintura blanca 7.062..7.412)
    wall_boxes: list[tuple[str, tuple[float, float, float, float, float, float], bpy.types.Material, float]] = [
        ("PA2_Bano_Muro_Este_SegS_Dado", (x0, x1, 2.06, 2.28, Z_FLOOR, Z_DADO_TILE), mat_tile, 0.40),
        ("PA2_Bano_Muro_Este_SegS_Sup", (x0, x1, 2.06, 2.28, Z_DADO_TILE, Z_CEIL), mat_wall, 1.0),
        ("PA2_Bano_Muro_Este_SegN_Dado", (x0, x1, 3.08, 4.05, Z_FLOOR, Z_DADO_TILE), mat_tile, 0.40),
        ("PA2_Bano_Muro_Este_SegN_Sup", (x0, x1, 3.08, 4.05, Z_DADO_TILE, Z_CEIL), mat_wall, 1.0),
        # Banda cerámica entre puerta (6.52) y montante (6.68)
        ("PA2_Bano_Muro_Este_Banda_EntryTransom", (x0, x1, 2.28, 3.08, 6.52, 6.68), mat_tile, 0.40),
        # Dintel blanco sobre montante (7.12..7.412)
        ("PA2_Bano_Muro_Este_Dint_Transom", (x0, x1, 2.28, 3.08, 7.12, Z_CEIL), mat_wall, 1.0),
    ]
    for bname, bnds, bmat, uvt in wall_boxes:
        created.append(add_box(col_pa, bname, bnds, bmat, WING, ROOM, "lining_wall", uv_tile=uvt))

    # Puerta de acceso gris satinada cerrada con rejilla inferior (19_bano_1.jpeg)
    created.extend(
        add_door_assembly(
            col_pa,
            "Bano_Puerta_Entrada",
            axis="X",
            fixed_coord=-23.34,
            hinge_pos=2.28,
            width=0.80,
            z0=Z_FLOOR,
            z1=6.52,
            open_deg=0.0,
            swing_sign=1,
            dir_sign=1,
            mat_leaf=lib.mats["door_gris"],
            mat_frame=lib.mats["alu_silver"],
            lib=lib,
            wing=WING,
            room=ROOM,
            louver_bot=True,
        )
    )

    # Montante superior con celosía de 5 lamas inclinadas (`Bano_Transom_Louver`)
    tx0, tx1 = -23.36, -23.26
    ty0, ty1 = 2.28, 3.08
    tz0, tz1 = 6.68, 7.12
    ft = 0.028
    mat_alu = lib.mats["alu_silver"]
    mat_slat = lib.mats["door_gris"]
    cg = "Bano_Transom"

    created.append(add_box(col_pa, "Bano_Transom_Louver_Marco_Bot", (tx0, tx1, ty0, ty1, tz0, tz0 + ft), mat_alu, WING, ROOM, "fixture", collision_group=cg))
    created.append(add_box(col_pa, "Bano_Transom_Louver_Marco_Top", (tx0, tx1, ty0, ty1, tz1 - ft, tz1), mat_alu, WING, ROOM, "fixture", collision_group=cg))
    created.append(add_box(col_pa, "Bano_Transom_Louver_Marco_S", (tx0, tx1, ty0, ty0 + ft, tz0 + ft, tz1 - ft), mat_alu, WING, ROOM, "fixture", collision_group=cg))
    created.append(add_box(col_pa, "Bano_Transom_Louver_Marco_N", (tx0, tx1, ty1 - ft, ty1, tz0 + ft, tz1 - ft), mat_alu, WING, ROOM, "fixture", collision_group=cg))

    slat_z0 = tz0 + ft
    slat_span_z = (tz1 - ft) - slat_z0
    slat_len_y = (ty1 - ft) - (ty0 + ft)
    slat_yc = 0.5 * (ty0 + ty1)
    slat_xc = 0.5 * (tx0 + tx1)
    tilt_rad = math.radians(28.0)
    for i in range(5):
        sz_c = slat_z0 + (i + 0.5) * (slat_span_z / 5.0)
        created.append(
            _add_tilted_box(
                col_pa,
                f"Bano_Transom_Louver_Lama_{i + 1}",
                center=(slat_xc, slat_yc, sz_c),
                size=(0.056, slat_len_y, 0.012),
                rot_y=tilt_rad,
                mat=mat_slat,
                role="fixture",
                collision_group=cg,
            )
        )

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
    """Construye Baño Uso Múltiple (PA2) hermético, con materiales reales y cero colisiones."""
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
    mat_win_daylight = make_pbr_mat(
        "M1_PA_Bano_Win_Daylight",
        (0.84, 0.93, 1.0, 1.0),
        roughness=0.45,
        emission=(0.82, 0.92, 1.0, 1.0),
        emission_strength=3.2,
    )
    mat_chrome = lib.mats["chrome"]
    mat_pvc = lib.mats["pvc_white"]

    # 1. Piso cerámica marrón traba ladrillo
    created.append(
        add_box(
            col_pa,
            "PA2_Bano_Piso",
            (-25.96, -23.28, 2.06, 4.05, 4.440, Z_FLOOR),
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
            (-25.96, -23.28, 2.06, 4.05, Z_CEIL, 7.452),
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
            pos=(-24.65, 3.07, Z_CEIL),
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

    # 3. Muros perimetrales (Oeste con ventana rehundida, Norte, Sur liso blanco con mármol + listón, Este)
    created.extend(
        add_wall_with_openings(
            col_pa,
            "PA2_Bano_Muro_Oeste",
            axis="X",
            fixed_coord=-25.93,
            thickness=0.06,
            s0=2.06,
            s1=4.05,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[
                {
                    "s0": 2.60,
                    "s1": 3.92,
                    "z0": 6.22,
                    "z1": 6.92,
                    "tag": "WinW",
                    "recess_depth": 0.12,
                    "recess_dir": -1,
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
            "PA2_Bano_Muro_Norte",
            axis="Y",
            fixed_coord=4.035,
            thickness=0.03,
            s0=-25.96,
            s1=-23.30,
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
            fixed_coord=2.09,
            thickness=0.06,
            s0=-25.96,
            s1=-23.30,
            z0=Z_FLOOR,
            z1=Z_CEIL,
            openings=[],
            mat_wall=mat_wall,
            wing=WING,
            room=ROOM,
        )
    )

    # Zócalo de mármol gris-dorado en muro Sur (Z[4.462, 5.750]) + listón ocre (Z[5.750, 5.766]) + hoja de normas
    created.append(
        add_box(
            col_pa,
            "PA2_Bano_Zocalo_Marmol_Sur",
            (X_WEST, X_EAST, Y_SOUTH, Y_MARBLE_FACE, Z_FLOOR, 5.750),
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
            "PA2_Bano_Cenefa_Marmol_Sur",
            (X_WEST, X_EAST, Y_SOUTH, 2.134, 5.750, 5.766),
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
            (-25.72, -25.50, 2.136, 2.140, 5.34, 5.64),
            "+Y",
            mat_normas,
            "Bano_Hoja_Normas",
        )
    )

    # Muro Este + puerta gris + montante superior
    created.extend(_add_east_wall_and_openings(col_pa, lib, mat_tile, mat_wall))

    # 4. Ventana alta Oeste rehundida (marco aluminio, vidrio esmerilado, retroiluminación, cortina)
    wx0, wx1 = -26.04, -26.00
    wy0, wy1 = 2.60, 3.92
    wz0, wz1 = 6.22, 6.92
    wf = 0.035
    cg_win = "Bano_WinW"
    created.append(add_box(col_pa, "Bano_WinW_Marco_Bot", (wx0, wx1, wy0, wy1, wz0, wz0 + wf), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinW_Marco_Top", (wx0, wx1, wy0, wy1, wz1 - wf, wz1), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinW_Marco_S", (wx0, wx1, wy0, wy0 + wf, wz0 + wf, wz1 - wf), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinW_Marco_N", (wx0, wx1, wy1 - wf, wy1, wz0 + wf, wz1 - wf), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinW_Parteluz", (-26.035, -26.005, 3.245, 3.275, wz0 + wf, wz1 - wf), mat_alu, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinW_Vidrio_S", (-26.026, -26.014, wy0 + wf, 3.245, wz0 + wf, wz1 - wf), mat_frosted, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinW_Vidrio_N", (-26.026, -26.014, 3.275, wy1 - wf, wz0 + wf, wz1 - wf), mat_frosted, WING, ROOM, "fixture", collision_group=cg_win))
    created.append(add_box(col_pa, "Bano_WinW_Backlight", (-26.052, -26.042, wy0 + 0.01, wy1 - 0.01, wz0 + 0.01, wz1 - 0.01), mat_win_daylight, WING, ROOM, "fixture", collision_group=cg_win))

    created.extend(
        add_pleated_curtain(
            col_pa,
            "Bano_Cortina_Oeste",
            x0=2.60,
            x1=3.92,
            y_center=-25.86,
            z0=6.18,
            z1=6.95,
            lib=lib,
            wing=WING,
            room=ROOM,
            mat_key="cortina_bano",
            axis="X",
        )
    )

    # 5. Sanitarios en muro Sur (cara mármol Y = 2.135)
    # 5A. Lavamanos suspendido + grifería + sifón PVC (`Bano_Lavamanos`, borde Z=5.280)
    sink_parts = [
        ("PA2_Bano_LavSusp_Oval_washbasin", "Bano_LavSusp_Oval_washbasin_.white..001", (0.0, 0.0, 0.0)),
        ("PA2_Bano_LavSusp_Faucet_foot", "Bano_LavSusp_Faucet_-_foot.001", (-0.016, 0.0, 0.0)),
        ("PA2_Bano_LavSusp_Faucet", "Bano_LavSusp_Faucet_.001", (-0.016, 0.0, 0.0)),
        # Recoloca el desagüe cromado en el fondo central del cuenco ovalado (y limpia penetración en muro)
        ("PA2_Bano_LavSusp_lower_sink_drain", "Bano_LavSusp_lower_sink_drain.001", (-0.1818, 0.0461, 0.0375)),
        ("PA2_Bano_Lav_Sifon_Horiz", "Bano_Lav_Sifon_Horiz", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Lav_Sifon_Roseta", "Bano_Lav_Sifon_Roseta", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Lav_Sifon_Vaso", "Bano_Lav_Sifon_Vaso", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Lav_Sifon_Vert", "Bano_Lav_Sifon_Vert", (0.0, 0.0, 0.0)),
    ]
    created.extend(
        _clone_assembly_rot_neg90(
            col_pa,
            lib,
            sink_parts,
            ref_pos=(-14.6090, -3.9600, 0.0),
            dst_pos=(-24.16, Y_MARBLE_FACE, 4.450),
            role="fixture",
            collision_group="Bano_Lavamanos",
        )
    )

    # 5B. Espejo sobre lavamanos (X[-24.50, -23.82], Y[2.135, 2.155], Z[5.56, 6.30])
    cg_esp = "Bano_Espejo"
    ef = 0.022
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Marco_Bot", (-24.50, -23.82, 2.135, 2.155, 5.560, 5.560 + ef), mat_alu, WING, ROOM, "fixture", collision_group=cg_esp))
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Marco_Top", (-24.50, -23.82, 2.135, 2.155, 6.300 - ef, 6.300), mat_alu, WING, ROOM, "fixture", collision_group=cg_esp))
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Marco_O", (-24.50, -24.50 + ef, 2.135, 2.155, 5.560 + ef, 6.300 - ef), mat_alu, WING, ROOM, "fixture", collision_group=cg_esp))
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Marco_E", (-23.82 - ef, -23.82, 2.135, 2.155, 5.560 + ef, 6.300 - ef), mat_alu, WING, ROOM, "fixture", collision_group=cg_esp))
    created.append(add_box(col_pa, "PA2_Bano_Espejo_Vidrio", (-24.50 + ef, -23.82 - ef, 2.136, 2.148, 5.560 + ef, 6.300 - ef), mat_espejo, WING, ROOM, "fixture", collision_group=cg_esp))

    # 5C. Portapapel cerámico + rollo (`Bano_Portapapel`, X=-24.64, Z=5.24)
    portapapel_parts = [
        ("PA2_Bano_Portapapel_Ceram", "Bano_Portapapel_Ceram", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Portapapel_Rollo", "Bano_Portapapel_Rollo", (-0.006, 0.0, 0.0)),
    ]
    created.extend(
        _clone_assembly_rot_neg90(
            col_pa,
            lib,
            portapapel_parts,
            ref_pos=(-14.6090, -4.5200, 0.7900),
            dst_pos=(-24.64, Y_MARBLE_FACE, 5.24),
            role="fixture",
            collision_group="Bano_Portapapel",
        )
    )

    # 5D. Poceta WC (`Bano_WC`, X=-25.14, tanque adosado a Y=2.14, taza hacia +Y hasta ~2.76)
    wc_parts = [
        ("PA2_Bano_WC_Real_toilet2", "Bano_WC_Real_toilet2", (0.0, 0.0, 0.0)),
        ("PA2_Bano_WC_Real_toilet2_Base", "Bano_WC_Real_toilet2.001", (0.0, 0.0, 0.0)),
        ("PA2_Bano_WC_Real_Button", "Bano_WC_Real_Button", (0.0, 0.0, 0.0)),
    ]
    created.extend(
        _clone_assembly_rot_neg90(
            col_pa,
            lib,
            wc_parts,
            ref_pos=(-14.6110, -5.0600, 0.0),
            dst_pos=(-25.14, 2.140, Z_FLOOR),
            role="fixture",
            collision_group="Bano_WC",
        )
    )

    # 6. Urinario en muro Oeste bajo la ventana + letrero "Dañado" (`Bano_Urinario`)
    urin_parts = [
        ("PA2_Bano_Urinario_Sur", "Bano_Urinario_Sur", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Urin_Valvula", "Bano_Urin_Valvula", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Urin_Sifon_H", "Bano_Urin_Sifon_H", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Urin_Sifon_U", "Bano_Urin_Sifon_U", (0.0, 0.0, 0.0)),
        ("PA2_Bano_Urin_Sifon_V", "Bano_Urin_Sifon_V", (0.0, 0.0, 0.0)),
    ]
    created.extend(
        _clone_assembly_rot_neg90(
            col_pa,
            lib,
            urin_parts,
            ref_pos=(-15.7200, -5.7980, 0.2950),
            dst_pos=(-25.895, 3.435, 4.757),
            role="fixture",
            collision_group="Bano_Urinario",
        )
    )
    mat_danado = _make_bano_bitmap_mat("M1_PA_Bano_Cartel_Danado_Mat", "M1_Bano_Cartel_Danado_Img", 256, 128, "danado")
    created.append(
        _add_uv_sign_box(
            col_pa,
            "Bano_Cartel_Danado",
            (-25.898, -25.885, 3.32, 3.54, 5.48, 5.62),
            "+X",
            mat_danado,
            "Bano_Urinario",
        )
    )

    # 7. Ducha en esquina Noreste (X[-24.48, -23.36], Y[3.16, 4.02])
    cg_ducha = "Bano_Ducha_Murete"
    created.append(
        add_box(
            col_pa,
            "PA2_Bano_Ducha_Murete",
            (-24.48, -24.36, 3.16, 4.02, Z_FLOOR, 6.54),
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
            (-24.36, -23.36, 3.16, 3.28, Z_FLOOR, 4.572),
            mat_tile,
            WING,
            ROOM,
            role="fixture",
            uv_tile=0.40,
            collision_group=cg_ducha,
        )
    )
    # Grifería mezcladora real (bk_shower_mixer), brazo y regadera en muro Norte (Y=4.02, X=-23.88)
    mezcladora = place_real_asset_mesh(
        col_pa,
        "PA2_Bano_Ducha_Mezcladora",
        "bk_shower_mixer",
        (-24.00, -23.76, 3.975, 4.020, 5.52, 5.68),
        rot_euler=(0.5 * math.pi, 0.5 * math.pi, 0.0),
        wing=WING,
        room=ROOM,
        role="fixture",
        fit_mode="uniform",
        align_y="max",
        collision_group=cg_ducha,
    )
    if mezcladora is not None:
        created.append(mezcladora)
    created.append(
        add_cyl(
            col_pa,
            "PA2_Bano_Ducha_Escudo",
            (-23.88, 4.005, 6.510),
            (-23.88, 4.020, 6.510),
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
            (-23.88, 3.74, 6.510),
            (-23.88, 4.02, 6.510),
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
        target_pos=(-23.88, 3.74, 6.440),
        rot_z=-0.5 * math.pi,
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
        target_pos=(-23.90, 3.64, Z_FLOOR),
        rot_z=-0.5 * math.pi,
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
        "outer_envelope": [-26.12, -23.26, 2.06, 4.08, 4.440, 7.452],
        "lights_count": 1,
        "aabb_collisions": len(collisions),
        "collisions": collisions,
    }
    stats.setdefault("pa_rooms", {})[ROOM] = summary
    return summary
