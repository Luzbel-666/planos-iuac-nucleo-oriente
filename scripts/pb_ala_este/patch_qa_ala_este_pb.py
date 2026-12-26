"""
Parche rapido de QA sobre escenas/escena_ala_este_planta_baja.blend:
1. Ajusta Bano_Ducha_001..003 dentro de X >= 15.58, Y <= 35.18.
2. Recorta Rodapies_Faltantes_Globales en X <= 15.55 a Y <= 34.72 (y en X > 15.55 a Y <= 35.28).
3. Baja 0.003 m los vertices superiores de Mesh_37 (Z=0.24 -> 0.237) para eliminar Z-fighting con Mesh_32.
4. Guarda con compress=True y verifica bounds + parents de Coord_Tpl_chair_visitor_alt.
"""
from __future__ import annotations

from pathlib import Path
import bpy
from mathutils import Vector

BLEND_PATH = Path(r"c:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC\escenas\escena_ala_este_planta_baja.blend")


def world_bbox_tree(root: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
    objs = []
    q = [root]
    while q:
        cur = q.pop()
        objs.append(cur)
        for ch in cur.children:
            q.append(ch)
    xs, ys, zs = [], [], []
    for o in objs:
        if o.type == "MESH" and o.data and len(o.data.vertices) > 0:
            mw = o.matrix_world
            for c in o.bound_box:
                p = mw @ Vector(c)
                xs.append(p.x)
                ys.append(p.y)
                zs.append(p.z)
    if not xs:
        p = root.matrix_world.translation
        return p.x, p.x, p.y, p.y, p.z, p.z
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


def world_bbox_obj(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float]:
    mw = obj.matrix_world
    pts = [mw @ Vector(c) for c in obj.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def ensure_single_user(obj: bpy.types.Object) -> None:
    if obj.type == "MESH" and obj.data and obj.data.users > 1:
        obj.data = obj.data.copy()


def main() -> None:
    size_before = BLEND_PATH.stat().st_size / 1e6
    bpy.context.view_layer.update()

    # 1. Bano_Ducha_001..003
    for nm in ("Bano_Ducha_001", "Bano_Ducha_002", "Bano_Ducha_003"):
        o = bpy.data.objects.get(nm)
        if not o:
            print(f"[QA_PATCH] WARN missing {nm}")
            continue
        x0, x1, y0, y1, z0, z1 = world_bbox_tree(o)
        dx = (15.60 - x0) if x0 < 15.58 else 0.0
        dy = (35.15 - y1) if y1 > 35.18 else 0.0
        if abs(dx) > 1e-6 or abs(dy) > 1e-6:
            o.matrix_world.translation.x += dx
            o.matrix_world.translation.y += dy
            bpy.context.view_layer.update()
        nx0, nx1, ny0, ny1, nz0, nz1 = world_bbox_tree(o)
        print(f"[QA_PATCH] {nm}: ({x0:.2f},{x1:.2f},{y0:.2f},{y1:.2f}) -> ({nx0:.2f},{nx1:.2f},{ny0:.2f},{ny1:.2f}) delta=({dx:.3f},{dy:.3f})")

    # 2. Rodapies_Faltantes_Globales
    rod = bpy.data.objects.get("Rodapies_Faltantes_Globales")
    if rod and rod.type == "MESH" and rod.data:
        ensure_single_user(rod)
        mw = rod.matrix_world.copy()
        mw_inv = mw.inverted()
        changed_w = 0
        changed_e = 0
        for v in rod.data.vertices:
            p = mw @ v.co
            if p.x <= 15.55 and p.y > 34.72:
                p.y = 34.72
                v.co = mw_inv @ p
                changed_w += 1
            elif p.x > 15.55 and p.y > 35.28:
                p.y = 35.28
                v.co = mw_inv @ p
                changed_e += 1
        if changed_w or changed_e:
            rod.data.update()
        bpy.context.view_layer.update()
        max_y_all = max((mw @ v.co).y for v in rod.data.vertices)
        max_y_w = max(((mw @ v.co).y for v in rod.data.vertices if (mw @ v.co).x <= 15.55), default=0.0)
        print(f"[QA_PATCH] Rodapies: changed_w={changed_w}, changed_e={changed_e}, max_y_w={max_y_w:.3f}, max_y_all={max_y_all:.3f}")
    else:
        raise RuntimeError("Missing Rodapies_Faltantes_Globales")

    # 3. Mesh_37: eliminar Z-fighting con Mesh_32 en Z=0.24
    m37 = bpy.data.objects.get("Mesh_37")
    if m37 and m37.type == "MESH" and m37.data:
        ensure_single_user(m37)
        mw = m37.matrix_world.copy()
        mw_inv = mw.inverted()
        changed_z = 0
        for v in m37.data.vertices:
            p = mw @ v.co
            if p.z > 0.20:
                p.z -= 0.003
                v.co = mw_inv @ p
                changed_z += 1
        if changed_z:
            m37.data.update()
        bpy.context.view_layer.update()
        _, _, _, _, z0, z1 = world_bbox_obj(m37)
        print(f"[QA_PATCH] Mesh_37: changed_z={changed_z}, zmin={z0:.4f}, zmax={z1:.4f}")
    else:
        raise RuntimeError("Missing Mesh_37")

    # Verificaciones
    d1 = bpy.data.objects.get("Bano_Ducha_001")
    d1_bb = world_bbox_tree(d1)
    assert d1_bb[0] >= 15.58, f"Bano_Ducha_001 xmin={d1_bb[0]:.3f} < 15.58"
    assert d1_bb[3] <= 35.18, f"Bano_Ducha_001 ymax={d1_bb[3]:.3f} > 35.18"
    assert max_y_all <= 35.30, f"Rodapies max_y_all={max_y_all:.3f} > 35.30"
    assert max_y_w <= 34.75, f"Rodapies max_y_w={max_y_w:.3f} > 34.75"
    assert 0.236 <= z1 <= 0.238, f"Mesh_37 zmax={z1:.4f} fuera de [0.236, 0.238]"

    # Info diagnostica de Coord_Tpl_chair_visitor_alt parents
    tpl = bpy.data.collections.get("Coord_Tpl_chair_visitor_alt")
    if tpl:
        parented = [(o.name, o.parent.name if o.parent else None) for o in tpl.objects if o.parent is not None]
        print(f"[QA_PATCH] Coord_Tpl_chair_visitor_alt objs={len(tpl.objects)}, parented={parented}")

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH), compress=True)
    size_after = BLEND_PATH.stat().st_size / 1e6
    print(f"[QA_PATCH] SAVED OK: {size_before:.2f} MB -> {size_after:.2f} MB")


if __name__ == "__main__":
    main()
