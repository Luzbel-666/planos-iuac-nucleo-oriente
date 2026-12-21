"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/__init__.py

Subpaquete de reconstrucción arquitectónica y fotogramétrica de Planta Alta
(Áreas Recuperadas IUAC Núcleo Oriente) a partir del Banco de Fotos real.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import bpy

from .photogrammetry_base import (
    PAAssetLibrary,
    check_room_aabb_collisions,
)


def _apply_jefatura_notice_textures() -> None:
    """Genera hojas impresas reales (header IUAC + renglones) para PA2_Jef_Aviso_N_1 y _2."""
    import os
    import struct
    import tempfile
    import zlib
    import bmesh

    for idx_a, (obj_name, hdr_col) in enumerate(
        (
            ("PA2_Jef_Aviso_N_1", (0.10, 0.24, 0.56, 1.0)),
            ("PA2_Jef_Aviso_N_2", (0.68, 0.14, 0.14, 1.0)),
        ),
        start=1,
    ):
        ob = bpy.data.objects.get(obj_name)
        if ob is None or ob.type != "MESH" or ob.data is None:
            continue
        mat_name = f"M1_PA_Jef_Aviso_Mat_{idx_a}"
        img_name = f"M1_Jef_Aviso_Img_{idx_a}"
        mat = bpy.data.materials.get(mat_name)
        if mat is None:
            w, h = 192, 208
            img = bpy.data.images.get(img_name)
            if img is None:
                px = [0.95, 0.95, 0.93, 1.0] * (w * h)

                def _rect(x0: int, y0: int, x1: int, y1: int, rgba: tuple[float, float, float, float]) -> None:
                    for yy in range(max(0, y0), min(h, y1)):
                        for xx in range(max(0, x0), min(w, x1)):
                            ii = (yy * w + xx) * 4
                            px[ii : ii + 4] = rgba

                _rect(0, 0, w, 3, (0.68, 0.68, 0.68, 1.0))
                _rect(0, h - 3, w, h, (0.68, 0.68, 0.68, 1.0))
                _rect(14, h - 30, w - 14, h - 16, hdr_col)
                _rect(22, h - 38, w - 22, h - 33, (0.72, 0.16, 0.16, 1.0))
                for li in range(8):
                    yy = h - 56 - li * 16
                    rw = int((w - 38) * (0.92 if li % 3 != 2 else 0.64))
                    _rect(18, yy - 5, 18 + rw, yy, (0.20, 0.22, 0.26, 1.0))
                _rect(54, 18, w - 54, 28, hdr_col)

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

            mat = bpy.data.materials.new(name=mat_name)
            mat.use_nodes = True
            nt = mat.node_tree
            nt.nodes.clear()
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            bsdf.inputs["Roughness"].default_value = 0.60
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = img
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

        me = ob.data
        bm = bmesh.new()
        bm.from_mesh(me)
        xs = [v.co.x for v in bm.verts]
        ys = [v.co.y for v in bm.verts]
        zs = [v.co.z for v in bm.verts]
        dx = max(xs) - min(xs)
        dy = max(ys) - min(ys)
        u_vals = ys if dy >= dx else xs
        u0, u1 = min(u_vals), max(u_vals)
        z0, z1 = min(zs), max(zs)
        uv_l = bm.loops.layers.uv.verify()
        for f in bm.faces:
            for lp in f.loops:
                u_coord = lp.vert.co.y if dy >= dx else lp.vert.co.x
                lp[uv_l].uv = ((u_coord - u0) / max(1e-6, u1 - u0), (lp.vert.co.z - z0) / max(1e-6, z1 - z0))
        bm.to_mesh(me)
        bm.free()
        me.materials.clear()
        me.materials.append(mat)
        me.update()


def build_all_pa_rooms(
    col_pa: bpy.types.Collection,
    pa_blend_path: Path,
    stats: dict[str, Any],
) -> dict[str, Any]:
    """
    Construye todas las aulas y espacios cerrados de Planta Alta en coordenadas
    exactas del edificio ensamblado (Fachada 360), usando escala 1:1 y cero colisiones.
    """
    from . import (
        room_alfa,
        room_bano,
        room_bravo,
        room_charlie,
        room_coordinacion,
        room_delta,
        room_depositos,
        room_eco,
        room_jefatura,
        room_pasillo_ab,
    )

    lib = PAAssetLibrary(pa_blend_path)
    room_builders = [
        ("alfa", room_alfa.build_alfa),
        ("pasillo_ab", room_pasillo_ab.build_pasillo_ab),
        ("bravo", room_bravo.build_bravo),
        ("jefatura", room_jefatura.build_jefatura),
        ("bano", room_bano.build_bano),
        ("coordinacion", room_coordinacion.build_coordinacion),
        ("charlie", room_charlie.build_charlie),
        ("depositos", room_depositos.build_depositos),
        ("delta", room_delta.build_delta),
        ("eco", room_eco.build_eco),
    ]

    rooms_summary: dict[str, Any] = {}
    used_tpl_cols: set[bpy.types.Collection] = set()
    try:
        for room_key, builder in room_builders:
            res = builder(col_pa, lib, stats)
            if room_key == "jefatura":
                _apply_jefatura_notice_textures()
            rooms_summary[room_key] = res
            for o in col_pa.objects:
                if o.type == "EMPTY" and o.instance_collection is not None:
                    used_tpl_cols.add(o.instance_collection)
    finally:
        lib.release(keep_collections=used_tpl_cols)

    bpy.context.view_layer.update()

    # Auditoría automática de colisiones por espacio
    room_ids = sorted({o.get("m1_room", "") for o in col_pa.objects if o.get("m1_room")})
    collisions_by_room: dict[str, list[Any]] = {}
    for rid in room_ids:
        hits = check_room_aabb_collisions(col_pa, rid, margin=-0.008)
        if hits:
            collisions_by_room[rid] = hits

    return {
        "rooms": rooms_summary,
        "room_count": len(room_ids),
        "collisions_by_room": collisions_by_room,
    }
