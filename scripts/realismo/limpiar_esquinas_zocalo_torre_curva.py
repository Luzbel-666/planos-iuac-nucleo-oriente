"""Recorta la isla de cimentacion de la torre curva dentro de `INT_FINAL_Zocalo_Fundacion`
de un bloque rectangular (cuyas esquinas sobresalian ~67 cm fuera de la mini-acera curva)
a una losa en D / semicircular inscrita limpiamente bajo el muro azul curvo (`R = 3.030 m < 3.090 m`),
y asienta el borde inferior de `Torre_Zocalo_Lavado_Curvo` y `Torre_Zocalo_Lavado_FlancoDer`
a `L_Z = -0.155 m` para eliminar cualquier micro-brecha contra el asfalto 4K ondulado.

Garantias:
- Idempotente (seguro al re-ejecutar), Blender 3.6 LTS + 4.5 LTS.
- Conserva intactas las otras 3 islas de `INT_FINAL_Zocalo_Fundacion` (`B.xmax = 20.650 <= 20.66`).
- Conserva soporte completo de cimentacion bajo todo el interior de la torre (`R_int = 2.75 m < 3.03 m`).
- No modifica materiales bloqueados, luces exteriores ni colecciones de escena.
- Guardado atomico `.tmp.blend` -> `os.replace(..., compress=True)` (salvo `--dry-run`).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import deque
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Vector

ROOT_OBJ_NAME = "INT_FINAL_Edificio_IUAC_Root"
FOUNDATION_OBJ_NAME = "INT_FINAL_Zocalo_Fundacion"
PLINTH_NAMES: tuple[str, ...] = (
    "Torre_Zocalo_Lavado_Curvo",
    "Torre_Zocalo_Lavado_FlancoDer",
)

# Geometria exacta en Local-B de la torre curva (centro de Torre_Anillo_Base_Curvo y Torre_Zocalo_Lavado_Curvo)
TOWER_CX = -3.090
TOWER_CY = -1.800
TOWER_FOUND_RADIUS = 3.030  # < 3.090 (muro azul exterior) y > 2.750 (piso interior torre)
TOWER_FOUND_Y_NORTH = 0.400
TOWER_FOUND_Z_BOT = -0.250
TOWER_FOUND_Z_TOP = -0.002
TOWER_FOUND_ARC_SEGS = 48

PLINTH_GROUND_Z = -0.155  # 1.0 cm bajo la depresion minima local del asfalto (-0.145)

LOCKED_MATERIALS = (
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(
        description="Elimina las esquinas cuadradas sobresalientes de cimentacion en la torre curva."
    )
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=str, default="")
    return ap.parse_args(argv)


def _snapshot_mat_sig(mat: bpy.types.Material | None) -> dict[str, Any] | str:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return "MISSING_OR_NO_NODES"
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    binfo: dict[str, Any] = {}
    if bsdf:
        for sn in ("Base Color", "Roughness", "Metallic", "Clearcoat", "Coat Weight", "Normal"):
            s = bsdf.inputs.get(sn)
            if s is None:
                continue
            if s.is_linked:
                lk = s.links[0]
                binfo[sn] = f"LINK:{lk.from_node.name}({lk.from_node.type}).{lk.from_socket.name}"
            elif sn == "Base Color":
                binfo[sn] = [round(float(x), 4) for x in s.default_value]
            elif sn != "Normal":
                binfo[sn] = round(float(s.default_value), 4)
    return {"bsdf": binfo, "node_count": len(nt.nodes), "link_count": len(nt.links)}


def _save_atomic(path: Path) -> int:
    tmp = path.with_suffix(".tmp.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp), compress=True)
    os.replace(str(tmp), str(path))
    return int(path.stat().st_size)


def _find_islands(bm: bmesh.types.BMesh) -> list[list[bmesh.types.BMVert]]:
    visited: set[int] = set()
    islands: list[list[bmesh.types.BMVert]] = []
    bm.verts.ensure_lookup_table()
    for v in bm.verts:
        if v.index in visited:
            continue
        comp: list[bmesh.types.BMVert] = []
        q = deque([v])
        visited.add(v.index)
        while q:
            cur = q.popleft()
            comp.append(cur)
            for e in cur.link_edges:
                oth = e.other_vert(cur)
                if oth.index not in visited:
                    visited.add(oth.index)
                    q.append(oth)
        islands.append(comp)
    return islands


def _reshape_tower_foundation(
    ob: bpy.types.Object,
    R: Any,
    Rinv: Any,
) -> dict[str, Any]:
    mw = ob.matrix_world.copy()
    mwinv = mw.inverted()
    to_b = Rinv @ mw
    from_b = mwinv @ R

    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    islands = _find_islands(bm)
    if len(islands) != 4:
        bm.free()
        raise RuntimeError(
            f"{FOUNDATION_OBJ_NAME} esperaba 4 islas conectadas, encontro {len(islands)}"
        )

    # Identificar la unica isla que se proyecta al sur bajo la torre curva (L_Y < -1.0)
    tower_idx = None
    islands_before = []
    for idx, comp in enumerate(islands):
        pts = [to_b @ v.co for v in comp]
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        zs = [p.z for p in pts]
        info = {
            "idx": idx,
            "verts": len(comp),
            "L_X": [round(min(xs), 4), round(max(xs), 4)],
            "L_Y": [round(min(ys), 4), round(max(ys), 4)],
            "L_Z": [round(min(zs), 4), round(max(zs), 4)],
        }
        islands_before.append(info)
        if min(ys) < -1.0:
            if tower_idx is not None:
                bm.free()
                raise RuntimeError("Mas de una isla de cimentacion se extiende al sur de L_Y=-1.0")
            tower_idx = idx

    if tower_idx is None:
        bm.free()
        raise RuntimeError("No se encontro la isla de cimentacion de la torre curva (L_Y < -1.0)")

    tower_verts = islands[tower_idx]
    tower_vert_set = set(tower_verts)
    tower_faces = [f for f in bm.faces if all(v in tower_vert_set for v in f.verts)]
    mat_idx = tower_faces[0].material_index if tower_faces else 0

    # Eliminar exclusivamente la isla de la torre (conserva intactas las otras 3 islas)
    bmesh.ops.delete(bm, geom=tower_verts, context="VERTS")

    # Construir perimetro en D (CCW visto desde +Z):
    # NE -> NW -> arco semicircular de pi (Oeste) a 2*pi (Este)
    ring_2d: list[tuple[float, float]] = [
        (TOWER_CX + TOWER_FOUND_RADIUS, TOWER_FOUND_Y_NORTH),
        (TOWER_CX - TOWER_FOUND_RADIUS, TOWER_FOUND_Y_NORTH),
    ]
    for k in range(TOWER_FOUND_ARC_SEGS + 1):
        ang = math.pi + math.pi * (k / TOWER_FOUND_ARC_SEGS)
        x = TOWER_CX + TOWER_FOUND_RADIUS * math.cos(ang)
        y = TOWER_CY + TOWER_FOUND_RADIUS * math.sin(ang)
        ring_2d.append((x, y))

    bot_verts = [
        bm.verts.new(from_b @ Vector((x, y, TOWER_FOUND_Z_BOT))) for x, y in ring_2d
    ]
    top_verts = [
        bm.verts.new(from_b @ Vector((x, y, TOWER_FOUND_Z_TOP))) for x, y in ring_2d
    ]

    new_faces: list[bmesh.types.BMFace] = []
    n = len(ring_2d)
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((bot_verts[i], bot_verts[j], top_verts[j], top_verts[i]))
        f.material_index = mat_idx
        f.smooth = False
        new_faces.append(f)

    # Tapa superior (+Z) e inferior (-Z) sobre poligono estrictamente convexo
    f_top = bm.faces.new(top_verts)
    f_top.material_index = mat_idx
    f_top.smooth = False
    new_faces.append(f_top)

    f_bot = bm.faces.new(list(reversed(bot_verts)))
    f_bot.material_index = mat_idx
    f_bot.smooth = False
    new_faces.append(f_bot)

    bmesh.ops.recalc_face_normals(bm, faces=new_faces)

    # Asignar UVs planas consistentes si la malla tiene capa UV
    uv_layer = bm.loops.layers.uv.active
    if uv_layer is not None:
        for f in new_faces:
            fn_b = (to_b.to_3x3() @ f.normal).normalized()
            for loop in f.loops:
                pb = to_b @ loop.vert.co
                if abs(fn_b.z) > 0.5:
                    loop[uv_layer].uv = (pb.x * 0.25, pb.y * 0.25)
                elif abs(fn_b.x) > abs(fn_b.y):
                    loop[uv_layer].uv = (pb.y * 0.25, pb.z * 0.25)
                else:
                    loop[uv_layer].uv = (pb.x * 0.25, pb.z * 0.25)

    # Validar orientacion de normales en Local-B
    rot_b = to_b.to_3x3()
    top_n_z = (rot_b @ f_top.normal).normalized().z
    bot_n_z = (rot_b @ f_bot.normal).normalized().z
    if top_n_z < 0.99 or bot_n_z > -0.99:
        bm.free()
        raise RuntimeError(f"Normales invalidas en nueva isla D: top_z={top_n_z:.4f}, bot_z={bot_n_z:.4f}")

    bm.normal_update()
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()

    # Re-auditar islas finales y cotas
    bm_chk = bmesh.new()
    bm_chk.from_mesh(ob.data)
    islands_chk = _find_islands(bm_chk)
    islands_after = []
    for idx, comp in enumerate(islands_chk):
        pts = [to_b @ v.co for v in comp]
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        zs = [p.z for p in pts]
        islands_after.append({
            "idx": idx,
            "verts": len(comp),
            "L_X": [round(min(xs), 4), round(max(xs), 4)],
            "L_Y": [round(min(ys), 4), round(max(ys), 4)],
            "L_Z": [round(min(zs), 4), round(max(zs), 4)],
        })
    bm_chk.free()

    # Invariantes geometricos estrictos
    all_pts = [to_b @ v.co for v in ob.data.vertices]
    xmax = max(p.x for p in all_pts)
    if xmax > 20.66:
        raise RuntimeError(f"INT_FINAL_Zocalo_Fundacion B.xmax={xmax:.4f} > 20.66")

    protruding_curve = [
        (round(p.x, 4), round(p.y, 4), round(p.z, 4))
        for p in all_pts
        if p.y < TOWER_CY - 1e-4 and math.hypot(p.x - TOWER_CX, p.y - TOWER_CY) > TOWER_FOUND_RADIUS + 0.005
    ]
    if protruding_curve:
        raise RuntimeError(f"Vertices sobresaliendo del radio curvo: {protruding_curve[:5]}")

    return {
        "verts_after": len(ob.data.vertices),
        "polys_after": len(ob.data.polygons),
        "B_xmax": round(xmax, 4),
        "islands_before": islands_before,
        "islands_after": islands_after,
    }


def _ground_curved_plinths(R: Any, Rinv: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for nm in PLINTH_NAMES:
        ob = bpy.data.objects.get(nm)
        if ob is None or ob.type != "MESH" or ob.data is None:
            raise RuntimeError(f"Falta zocalo curvo requerido: {nm}")
        v0, p0 = len(ob.data.vertices), len(ob.data.polygons)
        mw = ob.matrix_world.copy()
        mwinv = mw.inverted()
        moved = 0
        for v in ob.data.vertices:
            p = Rinv @ (mw @ v.co)
            if p.z < 0.0 and abs(p.z - PLINTH_GROUND_Z) > 1e-5:
                v.co = mwinv @ (R @ Vector((p.x, p.y, PLINTH_GROUND_Z)))
                moved += 1
        ob.data.update()
        v1, p1 = len(ob.data.vertices), len(ob.data.polygons)
        if (v0, p0) != (v1, p1):
            raise RuntimeError(f"Topologia cambio en {nm}: {(v0, p0)} -> {(v1, p1)}")
        pts = [Rinv @ (mw @ v.co) for v in ob.data.vertices]
        out[nm] = {
            "verts": v1,
            "polys": p1,
            "moved": moved,
            "L_Z": [round(min(p.z for p in pts), 4), round(max(p.z for p in pts), 4)],
        }
    return out


def _verify_raycasts(scene: bpy.types.Scene, R: Any, Rinv: Any) -> dict[str, Any]:
    vl = scene.view_layers.get("VL_Exterior_Aereo_50km")
    if vl is not None:
        bpy.context.window.view_layer = vl
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()

    # 1. Perimetro exterior completo de la mini-acera curva (R = 3.68, 3.90, 4.20 m)
    ext_foundation_hits: list[dict[str, Any]] = []
    ext_total = 0
    min_asphalt_z = 999.0
    for r in (3.68, 3.90, 4.20):
        for deg in range(-178, -1, 8):
            rad = math.radians(deg)
            lp = Vector((TOWER_CX + r * math.cos(rad), TOWER_CY + r * math.sin(rad), 0.50))
            wp = R @ lp
            ok, loc, _nrm, _idx, obj, _mat = scene.ray_cast(deps, wp, Vector((0, 0, -1)), distance=2.0)
            ext_total += 1
            if ok and obj is not None:
                hl = Rinv @ loc
                if obj.name == FOUNDATION_OBJ_NAME:
                    ext_foundation_hits.append({"r": r, "deg": deg, "z": round(hl.z, 4)})
                if r == 3.68 and obj.name == "Asfalto_Explanada_Frontal_Este":
                    min_asphalt_z = min(min_asphalt_z, float(hl.z))

    if ext_foundation_hits:
        raise RuntimeError(
            f"Todavia hay {len(ext_foundation_hits)} impactos en {FOUNDATION_OBJ_NAME} fuera de la curva: "
            f"{ext_foundation_hits[:5]}"
        )
    if min_asphalt_z < PLINTH_GROUND_Z + 0.002:
        raise RuntimeError(
            f"Asfalto local ({min_asphalt_z:.4f}) por debajo del fondo del zocalo ({PLINTH_GROUND_Z:.4f})"
        )

    # 2. Tapa de la mini-acera curva (R = 3.35 m) debe estar 100% limpia
    plinth_top_hits = 0
    plinth_top_total = 0
    for deg in range(-175, -4, 7):
        rad = math.radians(deg)
        lp = Vector((TOWER_CX + 3.35 * math.cos(rad), TOWER_CY + 3.35 * math.sin(rad), 0.50))
        ok, loc, _nrm, _idx, obj, _mat = scene.ray_cast(deps, R @ lp, Vector((0, 0, -1)), distance=2.0)
        plinth_top_total += 1
        if ok and obj is not None and obj.name == "Torre_Zocalo_Lavado_Curvo":
            plinth_top_hits += 1
    if plinth_top_hits != plinth_top_total:
        raise RuntimeError(f"Tapa de Torre_Zocalo_Lavado_Curvo incompleta: {plinth_top_hits}/{plinth_top_total}")

    # 3. Interior de la torre: piso superior intacto Y cimentacion de respaldo presente bajo el piso
    interior_probes = [
        (-3.09, -1.80), (-3.09, -3.50), (-3.09, -4.40),
        (-5.20, -2.50), (-1.00, -2.50), (-3.09, -0.50),
        (-5.50, -0.50), (-0.50, -0.50),
    ]
    floor_hits = {}
    subfloor_found_hits = 0
    for lx, ly in interior_probes:
        ok, loc, _nrm, _idx, obj, _mat = scene.ray_cast(
            deps, R @ Vector((lx, ly, 0.50)), Vector((0, 0, -1)), distance=2.0
        )
        hl = Rinv @ loc if ok else Vector((0, 0, -99))
        floor_hits[f"({lx:.2f},{ly:.2f})"] = f"{obj.name if ok else 'NONE'}@{hl.z:.3f}"
        # Rayo desde justo debajo del piso PB (-0.001) para confirmar soporte de fundacion
        ok2, loc2, _nrm2, _idx2, obj2, _mat2 = scene.ray_cast(
            deps, R @ Vector((lx, ly, -0.0005)), Vector((0, 0, -1)), distance=1.0
        )
        if ok2 and obj2 is not None and obj2.name == FOUNDATION_OBJ_NAME:
            subfloor_found_hits += 1

    if subfloor_found_hits != len(interior_probes):
        raise RuntimeError(
            f"Cimentacion bajo interior de torre incompleta: {subfloor_found_hits}/{len(interior_probes)}"
        )

    return {
        "exterior_curve_rays": ext_total,
        "exterior_foundation_hits": len(ext_foundation_hits),
        "min_asphalt_z_at_r368": round(min_asphalt_z, 4),
        "plinth_embed_mm": round((min_asphalt_z - PLINTH_GROUND_Z) * 1000.0, 2),
        "plinth_top_hits": f"{plinth_top_hits}/{plinth_top_total}",
        "interior_floor_hits": floor_hits,
        "interior_subfloor_foundation_hits": f"{subfloor_found_hits}/{len(interior_probes)}",
    }


def main() -> int:
    args = _parse_args()
    scene = bpy.context.scene
    blend_path = Path(bpy.data.filepath) if bpy.data.filepath else None

    root = bpy.data.objects.get(ROOT_OBJ_NAME)
    if root is None:
        raise RuntimeError(f"Falta objeto raiz: {ROOT_OBJ_NAME}")
    R = root.matrix_world.copy()
    Rinv = R.inverted()

    found_obj = bpy.data.objects.get(FOUNDATION_OBJ_NAME)
    if found_obj is None or found_obj.type != "MESH" or found_obj.data is None:
        raise RuntimeError(f"Falta objeto cimentacion: {FOUNDATION_OBJ_NAME}")

    mats_before = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    lights_before = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)

    found_report = _reshape_tower_foundation(found_obj, R, Rinv)
    plinth_report = _ground_curved_plinths(R, Rinv)
    ray_report = _verify_raycasts(scene, R, Rinv)

    mats_after = {nm: _snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    mat_diffs = [nm for nm in LOCKED_MATERIALS if mats_before[nm] != mats_after[nm]]
    if mat_diffs:
        raise RuntimeError(f"Materiales bloqueados alterados: {mat_diffs}")

    lights_after = sum(1 for o in bpy.data.objects if o.type == "LIGHT" and not o.hide_render)
    if lights_after != lights_before:
        raise RuntimeError(f"Cambio conteo de luces renderizables: {lights_before} -> {lights_after}")

    unpacked = [
        im.name
        for im in bpy.data.images
        if im.source == "FILE" and im.packed_file is None and im.filepath
    ]
    if unpacked:
        raise RuntimeError(f"Imagenes FILE sin empaquetar: {unpacked[:10]}")

    saved_bytes = None
    if not args.dry_run and blend_path is not None:
        saved_bytes = _save_atomic(blend_path)

    report = {
        "status": "OK",
        "dry_run": bool(args.dry_run),
        "blend": str(blend_path) if blend_path else None,
        "saved_bytes": saved_bytes,
        "foundation": found_report,
        "plinths": plinth_report,
        "raycasts": ray_report,
        "locked_material_diffs": mat_diffs,
        "lights_renderable": lights_after,
        "unpacked_file_images": len(unpacked),
    }
    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps(report, indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
