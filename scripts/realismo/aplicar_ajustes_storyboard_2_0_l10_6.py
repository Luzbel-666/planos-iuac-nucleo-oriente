#!/usr/bin/env python3
"""
scripts/realismo/aplicar_ajustes_storyboard_2_0_l10_6.py

Aplica los ajustes locales (0 CU, Blender 3.6.23 LTS) solicitados en la revision
de Storyboard 2.0 (25 anotaciones + balance de iluminacion exterior) sobre
`10_MAESTRO_REALISMO_L10_5_GN_Y_GALPONES.blend` (ESTRICTAMENTE SOLO LECTURA)
y guarda un nuevo maestro versionado:
  `escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L10_6_SB2_POLISH.blend`

NO sobrescribe ningun maestro protegido. 100% idempotente.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.door_rig import rig_and_open_all_storyboard_doors  # noqa: E402
from iuac_core.mesh_ops import enforce_up_z_normals, safe_save_blend  # noqa: E402
from iuac_core.roof_membrane import (  # noqa: E402
    DEFAULT_MAT_NAME as ROOF_REAL_MAT_NAME,
    EXPECTED_2K_FILES as ROOF_REAL_2K_FILES,
    assign_terminal_roof_faces,
    build_terminal_roof_material,
)

SRC_DEFAULT = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L10_5_GN_Y_GALPONES.blend"
DST_DEFAULT = REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L10_6_SB2_POLISH.blend"
TEX_L10_6 = REPO_ROOT / "escenas" / "assets" / "texturas_l10_6"
HERO_DIR = REPO_ROOT / "escenas" / "assets" / "textures_4k_hero"
BENCH_4SEAT_ASSET = (
    REPO_ROOT
    / "escenas"
    / "assets"
    / "models"
    / "waiting-chair-4-seater_60a2c01e-083c-4127-b911-fa5b6915ce24"
    / "waiting_chair_4_seater_b36.glb"
)
REPORT_DEFAULT = REPO_ROOT / "renders" / "trabajo" / "qa_l10_6_local_precheck" / "aplicacion_l10_6_report.json"


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", default=str(DST_DEFAULT))
    ap.add_argument("--report-json", default=str(REPORT_DEFAULT))
    return ap.parse_args(argv)


def _get_or_create_box(
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat: bpy.types.Material | None,
    col: bpy.types.Collection,
    root: bpy.types.Object,
    uv_scale_m: float | None = None,
) -> bpy.types.Object:
    old = bpy.data.objects.get(name)
    if old is not None:
        old_me = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if old_me and old_me.users == 0:
            bpy.data.meshes.remove(old_me)
    bm = bmesh.new()
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
    bmesh.ops.create_cube(
        bm,
        size=1.0,
        matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0)),
    )
    if uv_scale_m is not None:
        uv_layer = bm.loops.layers.uv.verify()
        for f in bm.faces:
            n = f.normal
            for lp in f.loops:
                co = lp.vert.co
                if abs(n.z) >= 0.7:
                    lp[uv_layer].uv = (co.x / uv_scale_m, co.y / uv_scale_m)
                elif abs(n.x) >= 0.7:
                    lp[uv_layer].uv = (co.y / uv_scale_m, co.z / uv_scale_m)
                else:
                    lp[uv_layer].uv = (co.x / uv_scale_m, co.z / uv_scale_m)
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = root
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Identity(4)
    return ob


def _local_bbox(ob: bpy.types.Object, R_inv: Matrix) -> tuple[float, float, float, float, float, float]:
    pts = [R_inv @ (ob.matrix_world @ Vector(c)) for c in ob.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def _shift_mesh_local_z(ob: bpy.types.Object, R: Matrix, R_inv: Matrix, dz: float) -> None:
    if ob is None or ob.type != "MESH" or ob.data is None:
        return
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    mw = ob.matrix_world.copy()
    mw_inv = mw.inverted_safe()
    for v in ob.data.vertices:
        pl = R_inv @ (mw @ v.co)
        pl.z += dz
        v.co = mw_inv @ (R @ pl)
    ob.data.update()


def _set_mesh_local_z_extremes(
    ob: bpy.types.Object,
    R: Matrix,
    R_inv: Matrix,
    *,
    new_min_z: float | None = None,
    new_max_z: float | None = None,
    tol: float = 0.08,
) -> int:
    if ob is None or ob.type != "MESH" or ob.data is None:
        return 0
    if ob.data.users > 1:
        ob.data = ob.data.copy()
    mw = ob.matrix_world.copy()
    mw_inv = mw.inverted_safe()
    pls = [R_inv @ (mw @ v.co) for v in ob.data.vertices]
    if not pls:
        return 0
    cur_min = min(p.z for p in pls)
    cur_max = max(p.z for p in pls)
    changed = 0
    for idx, p in enumerate(pls):
        mod = False
        if new_min_z is not None and abs(p.z - cur_min) <= tol:
            p.z = new_min_z
            mod = True
        if new_max_z is not None and abs(p.z - cur_max) <= tol:
            p.z = new_max_z
            mod = True
        if mod:
            ob.data.vertices[idx].co = mw_inv @ (R @ p)
            changed += 1
    if changed:
        ob.data.update()
    return changed


def _load_image(path: Path, colorspace: str = "sRGB", pack: bool = False) -> bpy.types.Image:
    p = path.resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Textura no encontrada: {p}")
    img = bpy.data.images.load(str(p), check_existing=True)
    img.filepath = str(p)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    if pack and img.packed_file is None:
        img.pack()
    return img


def _set_bsdf_input(bsdf: bpy.types.Node, names: tuple[str, ...], val: Any) -> None:
    for nm in names:
        inp = bsdf.inputs.get(nm)
        if inp is not None and not inp.is_linked:
            inp.default_value = val
            return


def _add_tube_segment(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, radius: float, segs: int = 12) -> None:
    vec = p1 - p0
    length = vec.length
    if length < 1e-4:
        return
    z_dir = vec.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(z_dir.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_dir = up.cross(z_dir).normalized()
    y_dir = z_dir.cross(x_dir).normalized()
    ring0 = []
    ring1 = []
    for i in range(segs):
        ang = 2.0 * math.pi * i / segs
        off = (x_dir * math.cos(ang) + y_dir * math.sin(ang)) * radius
        ring0.append(bm.verts.new(p0 + off))
        ring1.append(bm.verts.new(p1 + off))
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
    bm.faces.new(list(reversed(ring0)))
    bm.faces.new(ring1)


def _add_sphere_joint(bm: bmesh.types.BMesh, center: Vector, radius: float) -> None:
    bmesh.ops.create_uvsphere(
        bm,
        u_segments=12,
        v_segments=8,
        radius=radius * 1.03,
        matrix=Matrix.Translation(center),
    )


def fix_v5_10_ceiling_gap(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Img 0 (v5_10): Sella el escalon / interseccion negra en techo sobre Int5A_P12_Dintel_Transicion."""
    col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto") or bpy.context.scene.collection
    dintel = bpy.data.objects.get("Int5A_P12_Dintel_Transicion")
    mat_wall = bpy.data.materials.get("Int_Pared_Blanca_Satin")
    mat_ceil = bpy.data.materials.get("Int_Techo_Blanco_Mate")
    # Recortar dintel para que no penetre Techo_S (evita z-fighting/sombra negra en Cycles)
    trimmed = 0
    if dintel is not None:
        trimmed = _set_mesh_local_z_extremes(dintel, R, R_inv, new_max_z=7.156, tol=0.05)
    # Tapa/faja blanca continua entre Techo_S (z=7.16) y Techo_N (z=6.99) y frente limpio en y=23.33
    _get_or_create_box(
        "Int5A_P12_Dintel_Sello_L10_6",
        -6.02, -3.93, 23.33, 23.56, 6.97, 7.21,
        mat_wall, col, root,
    )
    _get_or_create_box(
        "Int5A_P12_Techo_Puente_L10_6",
        -6.02, -3.93, 23.30, 23.62, 7.158, 7.222,
        mat_ceil, col, root,
    )
    # Diagnosticar si Torre_Antigua_Nucleo_Int invade y < 23.55 en x=-6..-3.95
    deps = bpy.context.evaluated_depsgraph_get()
    hits = []
    for px in (-5.5, -5.0, -4.5):
        o = R @ Vector((px, 22.8, 7.08))
        d = (R.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
        hit, loc, _n, _i, ob, _m = bpy.context.scene.ray_cast(deps, o, d, distance=1.5)
        hits.append({"x": px, "hit": ob.name if hit else None, "y_l": round((R_inv @ loc).y, 3) if hit else None})
    return {"trimmed_dintel_verts": trimmed, "ray_hits_post": hits}


def fix_v5_9_floor_and_wainscot(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Img 1 y 2 (v5_9): Elimina desnivel 16 cm en piso Int3A<->Int5A y alinea franja gris."""
    piso_3a = bpy.data.objects.get("Int3A_Vestibulo_Piso")
    piso_5s = bpy.data.objects.get("Int5A_Pasillo12_Piso_S")
    piso_5n = bpy.data.objects.get("Int5A_Pasillo12_Piso_N")
    dz = -0.160
    if piso_3a and piso_5s:
        z_3a = _local_bbox(piso_3a, R_inv)[5]
        z_5s = _local_bbox(piso_5s, R_inv)[5]
        dz = z_3a - z_5s
    if abs(dz) > 0.002:
        for nm in (
            "Int5A_Pasillo12_Piso_S",
            "Int5A_Pasillo12_Piso_N",
            "Int5A_Nicho_Dep1_Piso",
            "Int5A_Nicho_Dep2_Piso",
            "Int5A_Nicho_Dep1_Rod_N",
            "Int5A_Nicho_Dep1_Rod_S",
            "Int5A_Nicho_Dep2_Rod_N",
            "Int5A_Nicho_Dep2_Rod_S",
            "Int5B_Banca_Piso",
            "M1_Empalme_INT5A_Delta_Pasillo",
        ):
            ob = bpy.data.objects.get(nm)
            if ob is not None:
                _shift_mesh_local_z(ob, R, R_inv, dz)
        # Bajar losas superpuestas del corredor (PA_Descanso1_Piso gris y Borde rojo) bajo z=4.456
        for nm, extra_dz in (
            ("PA_Descanso1_Piso", -0.005),
            ("PA_Descanso1_Borde_Impermeable", -0.030),
        ):
            ob = bpy.data.objects.get(nm)
            if ob is not None:
                _shift_mesh_local_z(ob, R, R_inv, dz + extra_dz)
        # Bajar caras horizontales z~4.52 de Piso2_Base_Bloque y Torre_Antigua_Nucleo_Int (piso rojo que cubria y=19..26)
        lowered_block_verts = 0
        for nm in ("Piso2_Base_Bloque", "Torre_Antigua_Nucleo_Int"):
            ob = bpy.data.objects.get(nm)
            if ob is not None and ob.type == "MESH" and ob.data is not None:
                if ob.data.users > 1:
                    ob.data = ob.data.copy()
                mw = ob.matrix_world.copy()
                mw_inv = mw.inverted_safe()
                mod = False
                for v in ob.data.vertices:
                    pl = R_inv @ (mw @ v.co)
                    if 4.46 <= pl.z <= 4.58:
                        pl.z = 4.435
                        v.co = mw_inv @ (R @ pl)
                        lowered_block_verts += 1
                        mod = True
                if mod:
                    ob.data.update()
        # Bajar rodapies del pasillo Int5A para que apoyen a ras en el nuevo piso
        for ob in bpy.data.objects:
            if ob.type == "MESH" and ob.name.startswith("Int5A_") and "Rodapie" in ob.name:
                _shift_mesh_local_z(ob, R, R_inv, dz)
        # Extender hacia abajo muros grises/fondo de Int5A, nichos, Int6 y primer tramo escalera roja
        for ob in bpy.data.objects:
            if ob.type != "MESH":
                continue
            if (
                (ob.name.startswith("Int5A_P12_Muro") and ("_Gris" in ob.name or "Fondo" in ob.name))
                or (ob.name.startswith("Int5A_Nicho_Dep") and "_Gris" in ob.name)
                or ob.name in ("Int6_Esc_Muro_O_Sur", "Int6_Esc_Muro_S_O", "Int6_Esc_Muro_N_O")
            ):
                _set_mesh_local_z_extremes(ob, R, R_inv, new_min_z=4.445, tol=0.10)
            elif ob.name == "Int6_Esc_Tramo1":
                _set_mesh_local_z_extremes(ob, R, R_inv, new_min_z=4.450, tol=0.05)
    else:
        lowered_block_verts = 0

    # Alinear linea superior del zocalo gris en Int3A, Int3B, Int5A y PB_HallEsc_Zocalo_*_O a exacto local z = 6.050
    target_wainscot_z = 6.050
    aligned_gris = 0
    aligned_blanco = 0
    for ob in bpy.data.objects:
        if ob.type != "MESH":
            continue
        nm = ob.name
        is_pa_gris = (
            (nm.startswith("Int3A_") and ("_Gris" in nm or nm.endswith(("Jamba_N", "Pilar_M", "Pilar_S"))))
            or (nm.startswith("Int3B_") and nm.endswith("_Gris"))
            or (nm.startswith("Int5A_P12_Muro") and nm.endswith("_Gris"))
            or nm in ("PB_HallEsc_Zocalo_Ret_O", "PB_HallEsc_Zocalo_Inc_O")
        )
        is_pa_blanco = (
            (nm.startswith("Int3A_") and (nm.endswith("_Blanco") or nm.endswith("_Sup")))
            or (nm.startswith("Int3B_") and (nm.endswith("_Blanco") or nm.endswith("_Blanco_Inf")))
            or (nm.startswith("Int5A_P12_Muro") and nm.endswith("_Blanco"))
        )
        if is_pa_gris:
            if _set_mesh_local_z_extremes(ob, R, R_inv, new_max_z=target_wainscot_z, tol=0.12):
                aligned_gris += 1
        elif is_pa_blanco:
            if _set_mesh_local_z_extremes(ob, R, R_inv, new_min_z=target_wainscot_z, tol=0.12):
                aligned_blanco += 1

    # Unificar pared norte Int3A + Int3B en una sola malla continua (x=[-21.800, -0.280], y_south=4.530)
    # para eliminar la arista Bevel vertical en x=-6.000 (sin mover la cara norte y=4.600)
    north_wall_moved_verts = 0
    for nm in ("Int3A_MuroN_Blanco", "Int3A_MuroN_Gris"):
        ob = bpy.data.objects.get(nm)
        if ob is not None and ob.type == "MESH" and ob.data is not None:
            if ob.data.users > 1:
                ob.data = ob.data.copy()
            mw = ob.matrix_world.copy()
            mw_inv = mw.inverted_safe()
            mod = False
            for v in ob.data.vertices:
                pl = R_inv @ (mw @ v.co)
                changed = False
                if abs(pl.y - 4.520) < 0.015:
                    pl.y = 4.530
                    changed = True
                if abs(pl.x - (-6.000)) < 0.015:
                    pl.x = -21.800
                    changed = True
                if changed:
                    v.co = mw_inv @ (R @ pl)
                    north_wall_moved_verts += 1
                    mod = True
            if mod:
                ob.data.update()

    # Recortar barra negra Int3A_MuroN_Rodapie en la puerta doble blanca (-5.54..-3.96)
    # y en el vano del Aula Charlie (-1.95..-1.05), extendiendo el tramo oeste hasta x=-21.80
    col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto") or bpy.context.scene.collection
    rod_orig = bpy.data.objects.get("Int3A_MuroN_Rodapie")
    mat_rod = bpy.data.materials.get("Int_Rodapie_Negro")
    if rod_orig is not None:
        rod_orig.hide_viewport = True
        rod_orig.hide_render = True
        if rod_orig.data and rod_orig.data.materials:
            mat_rod = rod_orig.data.materials[0] or mat_rod
    _get_or_create_box("Int3A_MuroN_Rodapie_O_L10_6", -21.80, -5.54, 4.51, 4.53, 4.456, 4.536, mat_rod, col, root)
    _get_or_create_box("Int3A_MuroN_Rodapie_E_L10_6", -3.96, -1.95, 4.51, 4.53, 4.456, 4.536, mat_rod, col, root)
    _get_or_create_box("Int3A_MuroN_Rodapie_E2_L10_6", -1.05, -0.28, 4.51, 4.53, 4.456, 4.536, mat_rod, col, root)

    # Ocultar tramos redundantes de pared norte y rodapie Int3B (ahora absorbidos en Int3A_MuroN_*)
    int3b_muron_hidden = True
    for nm in ("Int3B_MuroN_Blanco", "Int3B_MuroN_Gris", "Int3B_Rodapie_N"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True
        else:
            int3b_muron_hidden = False

    # Ocultar umbral huerfano obsoleto M1_Empalme_INT3A_PA4_Umbral (borde oscuro 5 mm frente al rodapie central)
    umbral_old = bpy.data.objects.get("M1_Empalme_INT3A_PA4_Umbral")
    if umbral_old is not None:
        umbral_old.hide_viewport = True
        umbral_old.hide_render = True

    # Recortar rodapie norte Int5A_P12_Rodapie_N fuera del vano de Int5A_Puerta_Marmol_Norte (-5.78..-4.18)
    # y sellar la transicion vertical z=[4.456, 4.620] con un escalon limpio de terrazzo crema.
    rod_5n = bpy.data.objects.get("Int5A_P12_Rodapie_N")
    if rod_5n is not None:
        rod_5n.hide_viewport = True
        rod_5n.hide_render = True
        if rod_5n.data and rod_5n.data.materials and mat_rod is None:
            mat_rod = rod_5n.data.materials[0]
    _get_or_create_box("Int5A_P12_Rodapie_N_O_L10_6", -6.000, -5.780, 26.340, 26.360, 4.456, 4.536, mat_rod, col, root)
    _get_or_create_box("Int5A_P12_Rodapie_N_E_L10_6", -4.180, -3.950, 26.340, 26.360, 4.456, 4.536, mat_rod, col, root)

    empalme_5n = bpy.data.objects.get("M1_Empalme_INT5A_Delta_Pasillo")
    if empalme_5n is not None:
        empalme_5n.hide_viewport = True
        empalme_5n.hide_render = True

    mat_terrazzo = bpy.data.materials.get("Int_Terrazzo_PA_Crema")
    if mat_terrazzo is None and piso_5n is not None and piso_5n.data and piso_5n.data.materials:
        mat_terrazzo = piso_5n.data.materials[0]
    _get_or_create_box(
        "Int5A_Marmol_Umbral_Escalon_L10_6",
        -5.780, -4.180, 26.280, 26.390, 4.454, 4.618,
        mat_terrazzo, col, root, uv_scale_m=1.0,
    )

    # Enrasar piso Int3B (z=4.460 -> 4.456) y sus rodapies para igualar a Int3A/Int5A/Int4
    for nm in ("Int3B_Pasillo_Piso", "Int3B_MuroS_Rodapie", "M1_Int3B_MuroO_N_Rodapie"):
        ob = bpy.data.objects.get(nm)
        if ob is not None and ob.type == "MESH" and ob.data is not None:
            z_max_cur = _local_bbox(ob, R_inv)[5]
            if (nm == "Int3B_Pasillo_Piso" and z_max_cur > 4.458) or (nm != "Int3B_Pasillo_Piso" and z_max_cur > 4.538):
                _shift_mesh_local_z(ob, R, R_inv, -0.004)

    # Reconstruir esquina continua oeste del vestibulo (x=-5.800 / -5.792, y=2.690)
    vest_w = bpy.data.objects.get("Int2_Torre_Muro_Oeste_Sup_Vest")
    if vest_w is not None and vest_w.type == "MESH" and vest_w.data is not None:
        if vest_w.data.users > 1:
            vest_w.data = vest_w.data.copy()
        mw = vest_w.matrix_world.copy()
        mw_inv = mw.inverted_safe()
        mod = False
        for v in vest_w.data.vertices:
            pl = R_inv @ (mw @ v.co)
            if abs(pl.y - 2.250) < 0.02:
                pl.y = 2.688
                v.co = mw_inv @ (R @ pl)
                mod = True
        if mod:
            vest_w.data.update()

    mat_gris_medio = bpy.data.materials.get("Int_Zocalo_Gris_Medio")
    zoc_ret = bpy.data.objects.get("PB_HallEsc_Zocalo_Ret_O")
    if zoc_ret is not None and zoc_ret.type == "MESH" and zoc_ret.data is not None:
        if zoc_ret.data.users > 1:
            zoc_ret.data = zoc_ret.data.copy()
        mw = zoc_ret.matrix_world.copy()
        mw_inv = mw.inverted_safe()
        for v in zoc_ret.data.vertices:
            pl = R_inv @ (mw @ v.co)
            if abs(pl.y - 2.250) < 0.02:
                pl.y = 2.690
            if pl.z > 5.0:
                pl.z = 6.050
            if pl.x > -5.790:
                pl.x = -5.792
            v.co = mw_inv @ (R @ pl)
        zoc_ret.data.update()
        if mat_gris_medio is not None:
            zoc_ret.data.materials.clear()
            zoc_ret.data.materials.append(mat_gris_medio)

    zoc_inc = bpy.data.objects.get("PB_HallEsc_Zocalo_Inc_O")
    if zoc_inc is not None and zoc_inc.type == "MESH" and zoc_inc.data is not None:
        if zoc_inc.data.users > 1:
            zoc_inc.data = zoc_inc.data.copy()
        mw = zoc_inc.matrix_world.copy()
        mw_inv = mw.inverted_safe()
        for v in zoc_inc.data.vertices:
            pl = R_inv @ (mw @ v.co)
            if pl.x > -5.790:
                pl.x = -5.792
            if abs(pl.y - 0.550) < 0.02 and pl.z > 5.0:
                pl.z = 6.050
            v.co = mw_inv @ (R @ pl)
        zoc_inc.data.update()
        if mat_gris_medio is not None:
            zoc_inc.data.materials.clear()
            zoc_inc.data.materials.append(mat_gris_medio)

    # Extender extremo este de los muros sur de Int3B para formar esquina limpia a 90°
    for nm, new_x in (
        ("Int3B_MuroS_Gris", -5.792),
        ("Int3B_MuroS_Blanco_Inf", -5.800),
        ("Int3B_MuroS_Blanco_Sup", -5.800),
        ("Int3B_MuroS_Pilar_1", -5.800),
        ("Int3B_MuroS_Rodapie", -5.778),
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None and ob.type == "MESH" and ob.data is not None:
            if ob.data.users > 1:
                ob.data = ob.data.copy()
            mw = ob.matrix_world.copy()
            mw_inv = mw.inverted_safe()
            mod = False
            for v in ob.data.vertices:
                pl = R_inv @ (mw @ v.co)
                if abs(pl.x - (-6.000)) < 0.015:
                    pl.x = new_x
                    v.co = mw_inv @ (R @ pl)
                    mod = True
            if mod:
                ob.data.update()

    # Rodapie negro continuo en pared oeste del descanso retrasado 13 cm (y=0.68..2.71) y 1.4 cm grosor para ocultar pestana en v2_7
    _get_or_create_box("PB_HallEsc_Rodapie_Ret_O_L10_6", -5.792, -5.778, 0.68, 2.71, 4.456, 4.536, mat_rod, col, root)

    # Ocultar parche obsoleto empotrado en la esquina oeste
    for nm in ("M1_Int3A_Corner_Return_Blanco", "M1_Int3A_Corner_Return_Gris", "M1_Int3A_Corner_Return_Rodapie"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True

    # Enrasar suavemente los 6 mm de labio en PA4_Charlie_Piso_Garganta (4.4565 -> 4.4620 en y=4.540..4.980)
    charlie_garganta_verts_leveled = 0
    garganta = bpy.data.objects.get("PA4_Charlie_Piso_Garganta")
    if garganta is not None and garganta.type == "MESH" and garganta.data is not None:
        if garganta.data.users > 1:
            garganta.data = garganta.data.copy()
        mw = garganta.matrix_world.copy()
        mw_inv = mw.inverted_safe()
        mod = False
        for v in garganta.data.vertices:
            pl = R_inv @ (mw @ v.co)
            if pl.z > 4.450 and 4.52 <= pl.y <= 5.00:
                t = max(0.0, min(1.0, (pl.y - 4.540) / (4.980 - 4.540)))
                pl.z = 4.4565 + t * (4.4620 - 4.4565)
                v.co = mw_inv @ (R @ pl)
                charlie_garganta_verts_leveled += 1
                mod = True
        if mod:
            garganta.data.update()

    # Sellar cualquier linea negra de umbral bajo las hojas de la puerta doble blanca (z_top=4.452 < 4.456 sin z-fighting)
    mat_floor = bpy.data.materials.get("Int_Terrazzo_PA_Crema")
    _get_or_create_box(
        "Int3A_Umbral_Piso_Sello_L10_6",
        -5.60, -3.90, 4.46, 4.70, 4.38, 4.452,
        mat_floor, col, root, uv_scale_m=1.2,
    )

    # Verificar por raycast vertical (22 puntos x=-4.98, y=5..26) que 100% golpea Int5A_Pasillo12_Piso_*
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    floor_bad = []
    for py in range(5, 27):
        o = R @ Vector((-4.98, float(py), 5.20))
        d = (R.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
        hit, loc, _n, _i, ob, _m = bpy.context.scene.ray_cast(deps, o, d, distance=2.0)
        hname = ob.name if hit else None
        hz = round((R_inv @ loc).z, 4) if hit else None
        if hname not in ("Int5A_Pasillo12_Piso_S", "Int5A_Pasillo12_Piso_N"):
            floor_bad.append({"y": py, "hit": hname, "z": hz})

    # Verificar por raycast vertical (12 puntos) el vano del Aula Charlie sin rodapie ni escalon
    charlie_ok_hits = {
        "Int3A_Vestibulo_Piso",
        "PA4_Charlie_Piso_Garganta",
        "PA4_Charlie_Piso",
        "PA4_Charlie_Puerta_Entrada_Hoja",
    }
    charlie_bad = []
    for px in (-1.80, -1.50, -1.20):
        for py in (4.45, 4.51, 4.65, 4.95):
            o = R @ Vector((px, py, 5.20))
            d = (R.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
            hit, loc, _n, _i, ob, _m = bpy.context.scene.ray_cast(deps, o, d, distance=2.0)
            hname = ob.name if hit else None
            hz = round((R_inv @ loc).z, 4) if hit else None
            if (
                not hit
                or (hname and "Rodapie" in hname)
                or hname not in charlie_ok_hits
                or hz is None
                or not (4.454 <= hz <= 4.468)
            ):
                charlie_bad.append({"x": px, "y": py, "hit": hname, "z": hz})

    # Raycast horizontal +Y (12 rayos) sobre la pared norte unificada Int3A_MuroN_*
    north_wall_bad = []
    for px in (-20.0, -16.0, -12.0, -8.0, -6.0, -5.8):
        for pz in (5.40, 6.60):
            o = R @ Vector((px, 4.00, pz))
            d = (R.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
            hit, loc, _n, _i, ob, _m = bpy.context.scene.ray_cast(deps, o, d, distance=1.5)
            hname = ob.name if hit else None
            hy = round((R_inv @ loc).y, 4) if hit else None
            ok_target = bool(
                hname
                and (
                    hname.startswith("Int3A_MuroN_")
                    or hname.startswith("Int3B_Cartelera")
                    or hname.startswith("Int3B_Registro")
                    or hname.startswith("Int3B_Retrato")
                )
            )
            if not hit or not ok_target or hy is None or hy > 4.535:
                north_wall_bad.append({"x": px, "z": pz, "hit": hname, "y": hy})

    # Metricas de pared norte unificada, enrase piso Int3A<->Int3B y esquina oeste
    m_3a_g = bpy.data.objects.get("Int3A_MuroN_Gris")
    p_3a = bpy.data.objects.get("Int3A_Vestibulo_Piso")
    p_3b = bpy.data.objects.get("Int3B_Pasillo_Piso")
    north_wall_unified_x_range = None
    north_wall_y_south = None
    if m_3a_g is not None:
        m_bb = _local_bbox(m_3a_g, R_inv)
        north_wall_unified_x_range = [round(m_bb[0], 3), round(m_bb[1], 3)]
        north_wall_y_south = round(m_bb[2], 4)
    floor_3a_3b_delta_mm = (
        round(abs(_local_bbox(p_3a, R_inv)[5] - _local_bbox(p_3b, R_inv)[5]) * 1000.0, 3)
        if p_3a and p_3b else None
    )
    west_ret_bb = None
    west_ret_top_zs: list[float] = []
    if zoc_ret is not None and zoc_ret.type == "MESH" and zoc_ret.data is not None:
        west_ret_bb = [round(c, 4) for c in _local_bbox(zoc_ret, R_inv)]
        mw_r = zoc_ret.matrix_world
        west_ret_top_zs = sorted({round((R_inv @ (mw_r @ v.co)).z, 4) for v in zoc_ret.data.vertices if (R_inv @ (mw_r @ v.co)).z > 5.0})

    return {
        "floor_dz": round(dz, 4),
        "lowered_block_verts": lowered_block_verts,
        "target_wainscot_z_local": target_wainscot_z,
        "aligned_gris": aligned_gris,
        "aligned_blanco": aligned_blanco,
        "north_wall_moved_verts": north_wall_moved_verts,
        "north_wall_unified_x_range": north_wall_unified_x_range,
        "north_wall_y_south": north_wall_y_south,
        "int3b_muron_hidden": int3b_muron_hidden,
        "north_wall_ray_ok": f"{12 - len(north_wall_bad)}/12",
        "north_wall_ray_bad": north_wall_bad,
        "floor_3a_3b_delta_mm": floor_3a_3b_delta_mm,
        "west_corner_ret_bbox": west_ret_bb,
        "west_corner_ret_top_z": west_ret_top_zs,
        "corridor_ray_ok": f"{22 - len(floor_bad)}/22",
        "corridor_ray_bad": floor_bad,
        "charlie_garganta_verts_leveled": charlie_garganta_verts_leveled,
        "charlie_doorway_ray_ok": f"{12 - len(charlie_bad)}/12",
        "charlie_doorway_ray_bad": charlie_bad,
    }


def fix_v2_4_east_roof_hole(root: bpy.types.Object) -> dict[str, Any]:
    """Img 5 (v2_3/v2_4): Sella los huecos de cubierta del ala Este sin salirse de los muros 34v."""
    col = bpy.data.collections.get("05_Ext_Fachada_Airside") or bpy.context.scene.collection
    mat = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    slabs = [
        # Banda frontal-este entre PB_Losa_Cubierta_Desnivel_Frontal (24.4) y muro u0_u1 (30.05)
        ("PB_Azotea_Este_Sello_SE_L10_6", 24.30, 30.20, 1.65, 10.60, 3.72, 3.90),
        # Saliente u1_u2_u3_u4
        ("PB_Azotea_Este_Sello_SE_Sal_L10_6", 30.05, 33.95, 6.55, 10.55, 3.72, 3.90),
        # Banda media-este entre Baja (20.65)/Canal (24.4) y muro u4_u5 (30.80) hasta Modificada_34v (27.2)
        ("PB_Azotea_Este_Sello_Mid_L10_6", 20.55, 31.00, 11.46, 27.35, 3.72, 3.90),
        # Saliente u5_u6_u7
        ("PB_Azotea_Este_Sello_Mid_Sal_L10_6", 30.80, 33.50, 19.30, 27.35, 3.72, 3.90),
    ]
    created = []
    for nm, x0, x1, y0, y1, z0, z1 in slabs:
        ob = _get_or_create_box(nm, x0, x1, y0, y1, z0, z1, mat, col, root, uv_scale_m=4.0)
        enforce_up_z_normals(ob, z_mid=0.5 * (z0 + z1))
        created.append(nm)
    return {"created_slabs": created}


def fix_v2_4_patioac_murete_sur(R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Img v2_4: Recorta PatioAC_Murete_Sur y albardilla hasta Charlie (X=4.60) y cierra esquina SE sin solapes."""
    def _remap_box_local(
        ob: bpy.types.Object,
        x_split: float, x_lo: float, x_hi: float,
        y_split: float, y_lo: float, y_hi: float,
        z_split: float, z_lo: float, z_hi: float,
    ) -> list[list[float]]:
        mw = ob.matrix_world
        mw_inv = mw.inverted_safe()
        for v in ob.data.vertices:
            lp = R_inv @ (mw @ v.co)
            lp.x = x_lo if lp.x < x_split else x_hi
            lp.y = y_lo if lp.y < y_split else y_hi
            lp.z = z_lo if lp.z < z_split else z_hi
            v.co = mw_inv @ (R @ lp)
        ob.data.update()
        # Verificar normales exteriores validas (volumen positivo con signo)
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        if bm.calc_volume(signed=True) < 0.0:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(ob.data)
        bm.free()
        ob.data.update()
        lvs = [R_inv @ (mw @ v.co) for v in ob.data.vertices]
        return [
            [round(min(v.x for v in lvs), 4), round(max(v.x for v in lvs), 4)],
            [round(min(v.y for v in lvs), 4), round(max(v.y for v in lvs), 4)],
            [round(min(v.z for v in lvs), 4), round(max(v.z for v in lvs), 4)],
        ]

    res: dict[str, Any] = {}
    sur = bpy.data.objects.get("PatioAC_Murete_Sur")
    assert sur is not None and sur.type == "MESH", "Falta PatioAC_Murete_Sur"
    res["PatioAC_Murete_Sur"] = _remap_box_local(
        sur,
        2.9, 4.602, 5.648,
        9.21, 8.402, 8.600,
        4.4, 3.752, 5.078,
    )

    sur_alb = bpy.data.objects.get("PatioAC_Murete_Sur_Albardilla")
    assert sur_alb is not None and sur_alb.type == "MESH", "Falta PatioAC_Murete_Sur_Albardilla"
    res["PatioAC_Murete_Sur_Albardilla"] = _remap_box_local(
        sur_alb,
        2.9, 4.602, 5.618,
        9.21, 8.380, 8.620,
        5.13, 5.080, 5.180,
    )

    este = bpy.data.objects.get("PatioAC_Murete_Este")
    assert este is not None and este.type == "MESH", "Falta PatioAC_Murete_Este"
    mw_e = este.matrix_world
    mw_e_inv = mw_e.inverted_safe()
    shifted_e = 0
    for v in este.data.vertices:
        lp = R_inv @ (mw_e @ v.co)
        if lp.y < 9.0:
            lp.y = 8.402
            v.co = mw_e_inv @ (R @ lp)
            shifted_e += 1
    este.data.update()
    lvs_e = [R_inv @ (mw_e @ v.co) for v in este.data.vertices]
    res["PatioAC_Murete_Este"] = {
        "shifted_south_verts": shifted_e,
        "local_bbox": [
            [round(min(v.x for v in lvs_e), 4), round(max(v.x for v in lvs_e), 4)],
            [round(min(v.y for v in lvs_e), 4), round(max(v.y for v in lvs_e), 4)],
            [round(min(v.z for v in lvs_e), 4), round(max(v.z for v in lvs_e), 4)],
        ],
    }
    return res


def fix_v2_6_curved_stair_soffit(root: bpy.types.Object) -> dict[str, Any]:
    """Img 6 (v2_6): Reemplaza 6 bloques tipo LEGO bajo Tramo 2 por losa inclinada + 1 viga transversal real."""
    removed_hidden = []
    for nm in (
        "Int2_Sofito_Tramo2_1",
        "Int2_Sofito_Tramo2_2",
        "Int2_Sofito_Tramo2_3",
        "PB_HallEsc_Tramo2_VigaTransv_0",
        "PB_HallEsc_Tramo2_VigaTransv_1",
        "PB_HallEsc_Tramo2_VigaTransv_2",
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True
            removed_hidden.append(nm)

    col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto") or bpy.context.scene.collection
    mat = bpy.data.materials.get("PB_HallEsc_Concreto_Blanco") or bpy.data.materials.get("Int_Pared_Blanca_Satin")

    # Perfil real medido de PB_HallEsc_Tramo2 (y=-2.75..0.55, z=2.06..4.281, x=-5.795..-3.63)
    # Losa inclinada continua (0.20 m espesor vertical bajo los escalones) flush con parapeto curvo y pared Oeste
    name_soffit = "PB_HallEsc_Tramo2_Sofito_Inclinado_L10_6"
    old = bpy.data.objects.get(name_soffit)
    if old is not None:
        old_me = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if old_me and old_me.users == 0:
            bpy.data.meshes.remove(old_me)

    x0, x1 = -5.795, -3.595
    y0, y1 = -2.78, 0.62
    # Z de la cara inferior (soffit) y superior (insertada dentro de la masa de escalones)
    z0_bot, z0_top = 1.98, 2.22
    z1_bot, z1_top = 4.02, 4.30
    bm = bmesh.new()
    v000 = bm.verts.new((x0, y0, z0_bot))
    v100 = bm.verts.new((x1, y0, z0_bot))
    v110 = bm.verts.new((x1, y1, z1_bot))
    v010 = bm.verts.new((x0, y1, z1_bot))
    v001 = bm.verts.new((x0, y0, z0_top))
    v101 = bm.verts.new((x1, y0, z0_top))
    v111 = bm.verts.new((x1, y1, z1_top))
    v011 = bm.verts.new((x0, y1, z1_top))
    bm.faces.new((v000, v010, v110, v100))  # cara inferior inclinada
    bm.faces.new((v001, v101, v111, v011))  # cara superior
    bm.faces.new((v000, v100, v101, v001))  # frente inferior
    bm.faces.new((v010, v011, v111, v110))  # remate superior
    bm.faces.new((v000, v001, v011, v010))  # lateral Oeste
    bm.faces.new((v100, v110, v111, v101))  # lateral Este
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(f"{name_soffit}_Mesh")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    ob_sof = bpy.data.objects.new(name_soffit, me)
    col.objects.link(ob_sof)
    ob_sof.parent = root
    ob_sof.matrix_parent_inverse = Matrix.Identity(4)
    ob_sof.matrix_basis = Matrix.Identity(4)

    # UNA sola viga transversal arquitectonica limpia (como en FOTO_162823 y FOTO_162821)
    t_mid = 0.44
    ym0 = y0 + (y1 - y0) * t_mid - 0.12
    ym1 = y0 + (y1 - y0) * t_mid + 0.12
    z_at_mid = z0_bot + (z1_bot - z0_bot) * t_mid
    _get_or_create_box(
        "PB_HallEsc_Tramo2_Viga_Real_L10_6",
        x0, x1, ym0, ym1, z_at_mid - 0.19, z_at_mid + 0.10,
        mat, col, root,
    )
    return {"hidden_boxy": removed_hidden, "created": [name_soffit, "PB_HallEsc_Tramo2_Viga_Real_L10_6"]}


def fix_v2_7_iuac_plaque(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Img 7 (v2_7): Crea cartel institucional IUAC y sella brecha z=4.19..4.30 en muro Oeste."""
    col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto") or bpy.context.scene.collection
    sign_img_p = TEX_L10_6 / "iuac_cartel_entrada_pa_2k.png"
    img = _load_image(sign_img_p, "sRGB", pack=False)

    mat_frame = bpy.data.materials.get("Int_Marco_Aluminio_Cartel_L10_6") or bpy.data.materials.new("Int_Marco_Aluminio_Cartel_L10_6")
    mat_frame.use_nodes = True
    bsdf_f = next(n for n in mat_frame.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    _set_bsdf_input(bsdf_f, ("Base Color",), (0.72, 0.74, 0.77, 1.0))
    _set_bsdf_input(bsdf_f, ("Metallic",), 0.90)
    _set_bsdf_input(bsdf_f, ("Roughness",), 0.24)

    mat_face = bpy.data.materials.get("Int_Cartel_IUAC_PA_L10_6") or bpy.data.materials.new("Int_Cartel_IUAC_PA_L10_6")
    mat_face.use_nodes = True
    nt = mat_face.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    _set_bsdf_input(bsdf, ("Roughness",), 0.28)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.55)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Centrado sobre la puerta doble blanca: x=(-5.502..-3.998) -> centro -4.75, cara sur muro y=4.53
    cx = -4.75
    w_half = 0.76
    z0, z1 = 6.72, 7.48
    y_wall = 4.530
    # Ocultar cuadro antiguo para que su marco superior (z=7.55) no asome sobre el cartel nuevo
    for old_nm in ("Int2_Cuadro_IUAC_Marco", "Int2_Cuadro_IUAC_Grafica"):
        old_ob = bpy.data.objects.get(old_nm)
        if old_ob is not None:
            old_ob.hide_viewport = True
            old_ob.hide_render = True
    # Marco metalico
    _get_or_create_box("Int3A_Cartel_IUAC_Marco_L10_6", cx - w_half - 0.03, cx + w_half + 0.03, y_wall - 0.042, y_wall + 0.005, z0 - 0.03, z1 + 0.03, mat_frame, col, root)

    # Placa frontal orientada hacia -Y local (de frente a la camara v2_7)
    name_p = "Int3A_Cartel_IUAC_Placa_L10_6"
    old = bpy.data.objects.get(name_p)
    if old is not None:
        old_me = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if old_me and old_me.users == 0:
            bpy.data.meshes.remove(old_me)
    bm = bmesh.new()
    yf = y_wall - 0.045
    v0 = bm.verts.new((cx - w_half, yf, z0))
    v1 = bm.verts.new((cx + w_half, yf, z0))
    v2 = bm.verts.new((cx + w_half, yf, z1))
    v3 = bm.verts.new((cx - w_half, yf, z1))
    # Normal hacia -Y (visto desde y < yf, sentido CCW es v0->v1->v2->v3)
    f = bm.faces.new((v0, v1, v2, v3))
    uv_layer = bm.loops.layers.uv.verify()
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for lp, uv in zip(f.loops, uvs):
        lp[uv_layer].uv = uv
    me = bpy.data.meshes.new(f"{name_p}_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_face)
    ob_p = bpy.data.objects.new(name_p, me)
    col.objects.link(ob_p)
    ob_p.parent = root
    ob_p.matrix_parent_inverse = Matrix.Identity(4)
    ob_p.matrix_basis = Matrix.Identity(4)

    # Sellar brecha vertical de 11 cm (z=4.19..4.30) entre PB_HallEsc_MuroO_PB_Blanco e Int2_Torre_Muro_Oeste_Sup_*
    muro_o_pb = bpy.data.objects.get("PB_HallEsc_MuroO_PB_Blanco")
    wall_gap_closed_verts = 0
    if muro_o_pb is not None:
        wall_gap_closed_verts = _set_mesh_local_z_extremes(muro_o_pb, R, R_inv, new_max_z=4.300, tol=0.05)

    # Raycast de verificacion desde camara v2_7 ignorando cajas volumetricas LD2_Vol
    saved_vol = []
    for o in bpy.data.objects:
        if "LD2_Vol" in o.name:
            saved_vol.append((o, o.hide_viewport, o.hide_render))
            o.hide_viewport = True
            o.hide_render = True
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    cam_o = R @ Vector((-4.74, -2.05, 3.88))
    ray_d = (R @ Vector((-5.80, 0.30, 4.24)) - cam_o).normalized()
    hit_c, _loc_c, _nrm_c, _fi_c, ob_c, _m_c = bpy.context.scene.ray_cast(deps, cam_o, ray_d, distance=10.0)
    corner_hit = ob_c.name if hit_c and ob_c is not None else None
    for o, hv, hr in saved_vol:
        o.hide_viewport = hv
        o.hide_render = hr
    bpy.context.view_layer.update()

    return {
        "sign_img": str(sign_img_p),
        "frame_z": [z0, z1],
        "wall_gap_closed_verts": wall_gap_closed_verts,
        "v2_7_corner_ray_hit": corner_hit,
    }


def fix_classrooms_eco_lighting() -> dict[str, Any]:
    """Img 3, 8, 16, 17: Asegura paneles LED/splits visibles y suaviza hotspots en Aula Eco."""
    shown = 0
    for ob in bpy.data.objects:
        if any(k in ob.name for k in ("Panel_L_Alfa", "Panel_L_Bravo", "Panel_L_PA4_Chr", "Panel_L_PA6_Eco", "SplitAC")):
            if ob.hide_render or ob.hide_viewport:
                ob.hide_render = False
                ob.hide_viewport = False
                shown += 1

    # Mejorar emision del difusor LED en aulas (se ve el panel encendido claramente)
    tuned_dif_mats = []
    for mat in bpy.data.materials:
        ml = mat.name.lower()
        if any(k in ml for k in ("led_panel", "panel_led")) and "twr" not in ml and "aluminio" not in ml and "bolardo" not in ml:
            if not mat.use_nodes:
                continue
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf:
                _set_bsdf_input(bsdf, ("Emission Color", "Emission"), (1.0, 0.97, 0.92, 1.0))
                _set_bsdf_input(bsdf, ("Emission Strength",), 4.8)
                tuned_dif_mats.append(mat.name)

    # Rebalancear luces de techo en Aula Eco (sin halos duros en pared)
    tuned_lights = 0
    for ob in bpy.data.objects:
        if ob.type == "LIGHT" and ob.name.startswith("Panel_L_PA6_Eco_") and ob.name.endswith("_Luz"):
            ob.data.energy = 62.0
            ob.data.shape = "RECTANGLE"
            ob.data.size = 0.56
            ob.data.size_y = 0.56
            if hasattr(ob.data, "spread"):
                ob.data.spread = math.radians(82.0)
            tuned_lights += 1
    return {"shown_objects": shown, "tuned_dif_mats": tuned_dif_mats[:8], "eco_lights_tuned": tuned_lights}


def fix_v5_12_remove_wall_rust() -> dict[str, Any]:
    """Img 9 (v5_12): Elimina pintura oxidada/descascarada en pasillo P2 APP."""
    clean_wall = bpy.data.materials.get("Int_Pared_Blanca_Satin")
    clean_ceil = bpy.data.materials.get("Int_Techo_Blanco_Mate")
    clean_metal = bpy.data.materials.get("Int_Metal_Oscuro")
    changed = []
    for nm, target in (
        ("Int7_PasilloP2_MuroE", clean_wall),
        ("Int7_PasilloP2_MuroN", clean_wall),
        ("Int7_PasilloP2_MuroO", clean_wall),
        ("Int7_PasilloP2_Tubo_Oxido", clean_ceil),
        ("Int6_Lampara_Oxido_Base", clean_metal),
        ("Int6_Lampara_Oxido_Vastago", clean_metal),
    ):
        ob = bpy.data.objects.get(nm)
        if ob and ob.type == "MESH" and target is not None:
            ob.data.materials.clear()
            ob.data.materials.append(target)
            changed.append(f"{nm}->{target.name}")
    for ob in bpy.data.objects:
        if ob.type == "MESH" and ob.data and any(
            m and m.name in ("Int_Yeso_Descascarado_APP", "Int_Hierro_Oxidado_Techo") for m in ob.data.materials
        ):
            if ob.name.startswith(("Int6_", "Int7_")) and "Reja" not in ob.name:
                target = clean_wall if ob.name.startswith("Int7_PasilloP2_Muro") else clean_metal
                if target is not None:
                    ob.data.materials.clear()
                    ob.data.materials.append(target)
                    changed.append(f"{ob.name}->{target.name}")
    return {"reassigned": sorted(set(changed))}


def fix_v4_3_roof_membrane_4k() -> dict[str, Any]:
    """Img 15 (v4_3): Reconstruye Membrana_Azotea_Rojo_Terracota_PBR con manto asfaltico rojo oxido real."""
    mat = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    if mat is None:
        return {"skipped": "mat_not_found"}
    img_d = _load_image(TEX_L10_6 / "manto_asfaltico_rojo_2k_diff.jpg", "sRGB", pack=False)
    img_n = _load_image(TEX_L10_6 / "manto_asfaltico_rojo_2k_nor_gl.jpg", "Non-Color", pack=False)
    img_r = _load_image(TEX_L10_6 / "manto_asfaltico_rojo_2k_rough.jpg", "Non-Color", pack=False)
    img_a = _load_image(TEX_L10_6 / "manto_asfaltico_rojo_2k_ao.jpg", "Non-Color", pack=False)

    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (480, 0)

    # Coordenadas Object del edificio / mundo con escala 4.0 m x 4.0 m por baldosa (4 rollos = 1.0 m exacto)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-960, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-740, 0)
    mapping.inputs["Scale"].default_value = (0.25, 0.25, 0.25)
    # Alinear rollos paralelos al eje del edificio (-10.22 deg)
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(-10.22))
    nt.links.new(geom.outputs["Position"], mapping.inputs["Vector"])

    td = nt.nodes.new("ShaderNodeTexImage")
    td.name = "Manto_Diff"
    td.image = img_d
    td.projection = "BOX"
    td.projection_blend = 0.08
    td.location = (-440, 260)
    nt.links.new(mapping.outputs["Vector"], td.inputs["Vector"])

    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.name = "Manto_AO"
    ta.image = img_a
    ta.projection = "BOX"
    ta.projection_blend = 0.08
    ta.location = (-440, 20)
    nt.links.new(mapping.outputs["Vector"], ta.inputs["Vector"])

    tr = nt.nodes.new("ShaderNodeTexImage")
    tr.name = "Manto_Rough"
    tr.image = img_r
    tr.projection = "BOX"
    tr.projection_blend = 0.08
    tr.location = (-440, -220)
    nt.links.new(mapping.outputs["Vector"], tr.inputs["Vector"])

    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.name = "Manto_Nor"
    tn.image = img_n
    tn.projection = "BOX"
    tn.projection_blend = 0.08
    tn.location = (-440, -460)
    nt.links.new(mapping.outputs["Vector"], tn.inputs["Vector"])

    # Variacion macro sutil (±7%) sin deslavar el rojo oxido
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-440, 500)
    noise.inputs["Scale"].default_value = 0.09
    noise.inputs["Detail"].default_value = 4.0
    nt.links.new(geom.outputs["Position"], noise.inputs["Vector"])

    mr_m = nt.nodes.new("ShaderNodeMapRange")
    mr_m.location = (-180, 500)
    mr_m.inputs["From Min"].default_value = 0.25
    mr_m.inputs["From Max"].default_value = 0.75
    mr_m.inputs["To Min"].default_value = 0.90
    mr_m.inputs["To Max"].default_value = 1.07
    nt.links.new(noise.outputs["Fac"], mr_m.inputs["Value"])

    mix_ao = nt.nodes.new("ShaderNodeMix")
    mix_ao.data_type = "RGBA"
    mix_ao.blend_type = "MULTIPLY"
    mix_ao.location = (-60, 220)
    mix_ao.inputs[0].default_value = 0.65
    nt.links.new(td.outputs["Color"], mix_ao.inputs[6])
    nt.links.new(ta.outputs["Color"], mix_ao.inputs[7])

    mix_mac = nt.nodes.new("ShaderNodeMix")
    mix_mac.data_type = "RGBA"
    mix_mac.blend_type = "MULTIPLY"
    mix_mac.location = (180, 240)
    mix_mac.inputs[0].default_value = 0.75
    nt.links.new(mix_ao.outputs[2], mix_mac.inputs[6])
    nt.links.new(mr_m.outputs["Result"], mix_mac.inputs[7])

    # Oscurecer ligeramente a rojo oxido ladrillo real (FOTO_163210 / FOTO_163155)
    hsv_m = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_m.location = (330, 240)
    hsv_m.inputs["Saturation"].default_value = 0.90
    hsv_m.inputs["Value"].default_value = 0.72
    nt.links.new(mix_mac.outputs[2], hsv_m.inputs["Color"])

    nt.links.new(hsv_m.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tr.outputs["Color"], bsdf.inputs["Roughness"])

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (180, -340)
    nmap.inputs["Strength"].default_value = 1.15
    nt.links.new(tn.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.36)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return {"updated": mat.name, "mode": "box_world_4m_calibrated_oxide_red"}


def fix_v1_5_apron_and_terrain(R_inv: Matrix | None = None) -> dict[str, Any]:
    """Img 18 y 19 (v1_5): Zonas Rojas -> Zona Azul (z19 + tierra seca PBR) y Zona Morada -> asphalt_02 4K."""
    out: dict[str, Any] = {}
    if R_inv is None:
        root_ob = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
        assert root_ob is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
        R_inv = root_ob.matrix_world.inverted_safe()

    # 1. Zona Roja 1 — Ocultar Suelo_Sabana_Noroeste_TWY para que aflore M4_Terreno_Ortofoto_IUAC_z19
    #    y bajar su vegetacion -0.021 m en Z mundo (-0.065 -> -0.086) de forma idempotente.
    sabana = bpy.data.objects.get("Suelo_Sabana_Noroeste_TWY")
    sabana_hidden = False
    if sabana is not None:
        sabana.hide_viewport = True
        sabana.hide_render = True
        sabana_hidden = True
    veg_shifted: dict[str, float] = {}
    for vname in ("Vegetacion_Sabana_NO_TWY", "Vegetacion_Sabana_NO_TWY_Alta"):
        vo = bpy.data.objects.get(vname)
        if vo is None:
            continue
        if vo.parent is None:
            if abs(float(vo.location.z)) < 0.005:
                vo.location.z -= 0.021
            veg_shifted[vname] = round(float(vo.location.z), 4)
        else:
            if abs(float(vo.matrix_world.translation.z)) < 0.005:
                vo.matrix_world.translation.z -= 0.021
            veg_shifted[vname] = round(float(vo.matrix_world.translation.z), 4)
    out["sabana_nw_hidden"] = sabana_hidden
    out["vegetacion_sabana_z_shifted"] = veg_shifted

    # 2. Zona Roja 2 — Mantener visible Suelo_Terroso_Hangares_Oeste y reconstruir Mat_Suelo_Terroso_PolyHaven_SVBC
    #    igualando color, grano y acabado seco marron-ocre de Zona Azul (Mat_M4_Terreno_IUAC_z18/z19_PBR),
    #    conservando edge_alpha y usando nombres de imagen empacados compatibles con Swap 4K.
    lot_este = bpy.data.objects.get("Suelo_Terroso_Hangares_Oeste")
    if lot_este is not None:
        lot_este.hide_viewport = False
        lot_este.hide_render = False
    out["lot_este_kept_visible"] = lot_este is not None

    def _get_or_load_img(packed_name: str, fallback_disk: Path | None, colorspace: str) -> bpy.types.Image:
        im = bpy.data.images.get(packed_name)
        if im is not None:
            try:
                im.colorspace_settings.name = colorspace
            except Exception:
                pass
            return im
        if fallback_disk is not None and fallback_disk.is_file():
            return _load_image(fallback_disk, colorspace, pack=False)
        raise FileNotFoundError(f"Imagen no encontrada en blend ni disco: {packed_name}")

    gr_dir = HERO_DIR / "ext_terreno_grama"
    su_dir = HERO_DIR / "ext_terreno_suelos"
    mat_earth = bpy.data.materials.get("Mat_Suelo_Terroso_PolyHaven_SVBC")
    if mat_earth is not None:
        dirt_d = _get_or_load_img("dirt_aerial_02_diff_2k.jpg", None, "sRGB")
        dirt_n = _get_or_load_img("dirt_aerial_02_nor_gl_2k.jpg", None, "Non-Color")
        dirt_r = _get_or_load_img("dirt_aerial_02_rough_2k.jpg", None, "Non-Color")
        sand_d = _get_or_load_img("coast_sand_05_diff_2k.jpg", None, "sRGB")
        sand_n = _get_or_load_img("coast_sand_05_nor_gl_2k.jpg", None, "Non-Color")
        sand_r = _get_or_load_img("coast_sand_05_rough_2k.jpg", None, "Non-Color")
        forr_d = _get_or_load_img("forrest_ground_01_diff_2k.jpg", su_dir / "diff.jpg", "sRGB")
        forr_n = _get_or_load_img("forrest_ground_01_nor_gl_2k.jpg", su_dir / "nor_gl.jpg", "Non-Color")
        forr_r = _get_or_load_img("forrest_ground_01_rough_2k.jpg", su_dir / "rough.jpg", "Non-Color")
        scrub_d = _get_or_load_img("aerial_grass_rock_diff_2k.jpg", gr_dir / "diff.jpg", "sRGB")
        scrub_n = _get_or_load_img("aerial_grass_rock_nor_gl_2k.jpg", gr_dir / "nor_gl.jpg", "Non-Color")
        scrub_r = _get_or_load_img("aerial_grass_rock_rough_2k.jpg", gr_dir / "rough.jpg", "Non-Color")

        mat_earth.use_nodes = True
        if hasattr(mat_earth, "blend_method"):
            mat_earth.blend_method = "BLEND"
        nt = mat_earth.node_tree
        nt.nodes.clear()

        out_nd = nt.nodes.new("ShaderNodeOutputMaterial")
        out_nd.location = (1760, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (1420, 0)
        nt.links.new(bsdf.outputs["BSDF"], out_nd.inputs["Surface"])

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.location = (-1600, 0)

        def _mk_map(name: str, scale: float, rot_deg: float, loc: tuple[float, float, float], y_off: float) -> bpy.types.Node:
            mp = nt.nodes.new("ShaderNodeMapping")
            mp.name = name
            mp.location = (-1320, y_off)
            mp.inputs["Location"].default_value = loc
            mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_deg))
            mp.inputs["Scale"].default_value = (scale, scale, scale)
            nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
            return mp

        def _mk_box_tex(name: str, img: bpy.types.Image, map_nd: bpy.types.Node, loc: tuple[float, float]) -> bpy.types.Node:
            tx = nt.nodes.new("ShaderNodeTexImage")
            tx.name = name
            tx.image = img
            tx.projection = "BOX"
            tx.projection_blend = 0.25
            tx.location = loc
            nt.links.new(map_nd.outputs["Vector"], tx.inputs["Vector"])
            return tx

        def _mk_mix_rgba(name: str, loc: tuple[float, float], blend_type: str = "MIX", fac: float | None = None) -> bpy.types.Node:
            mx = nt.nodes.new("ShaderNodeMix")
            mx.name = name
            mx.data_type = "RGBA"
            mx.blend_type = blend_type
            mx.clamp_factor = True
            mx.location = loc
            if fac is not None:
                mx.inputs[0].default_value = fac
            return mx

        mp_da = _mk_map("Map_DirtA", 0.12, 0.0, (0.0, 0.0, 0.0), 560)
        mp_db = _mk_map("Map_DirtB", 0.048, 37.0, (0.37, 0.61, 0.0), 160)
        mp_sd = _mk_map("Map_Sand", 0.075, 33.0, (0.0, 0.0, 0.0), -260)
        mp_fg = _mk_map("Map_Forrest", 0.14, -24.0, (0.0, 0.0, 0.0), -680)
        mp_sc = _mk_map("Map_Scrub", 0.16, 61.0, (0.0, 0.0, 0.0), -1100)

        t_da_d = _mk_box_tex("DirtA_Diff", dirt_d, mp_da, (-1040, 740))
        t_da_r = _mk_box_tex("DirtA_Rough", dirt_r, mp_da, (-1040, 560))
        t_da_n = _mk_box_tex("DirtA_Nor", dirt_n, mp_da, (-1040, 380))

        t_db_d = _mk_box_tex("DirtB_Diff", dirt_d, mp_db, (-1040, 200))
        t_db_r = _mk_box_tex("DirtB_Rough", dirt_r, mp_db, (-1040, 20))
        t_db_n = _mk_box_tex("DirtB_Nor", dirt_n, mp_db, (-1040, -160))

        t_sd_d = _mk_box_tex("Sand_Diff", sand_d, mp_sd, (-1040, -340))
        t_sd_r = _mk_box_tex("Sand_Rough", sand_r, mp_sd, (-1040, -520))
        t_sd_n = _mk_box_tex("Sand_Nor", sand_n, mp_sd, (-1040, -700))

        t_fg_d = _mk_box_tex("Forrest_Diff", forr_d, mp_fg, (-1040, -880))
        t_fg_r = _mk_box_tex("Forrest_Rough", forr_r, mp_fg, (-1040, -1060))
        t_fg_n = _mk_box_tex("Forrest_Nor", forr_n, mp_fg, (-1040, -1240))

        t_sc_d = _mk_box_tex("Scrub_Diff", scrub_d, mp_sc, (-1040, -1420))
        _mk_box_tex("Scrub_Rough", scrub_r, mp_sc, (-1040, -1600))
        _mk_box_tex("Scrub_Nor", scrub_n, mp_sc, (-1040, -1780))

        # 1. Capa base dirt_aerial_02 doble escala rotada
        n_dirt = nt.nodes.new("ShaderNodeTexNoise")
        n_dirt.location = (-740, 920)
        n_dirt.inputs["Scale"].default_value = 0.042
        n_dirt.inputs["Detail"].default_value = 4.0
        n_dirt.inputs["Roughness"].default_value = 0.55
        nt.links.new(geom.outputs["Position"], n_dirt.inputs["Vector"])

        mr_dirt = nt.nodes.new("ShaderNodeMapRange")
        mr_dirt.clamp = True
        mr_dirt.location = (-520, 920)
        mr_dirt.inputs["From Min"].default_value = 0.28
        mr_dirt.inputs["From Max"].default_value = 0.72
        mr_dirt.inputs["To Min"].default_value = 0.0
        mr_dirt.inputs["To Max"].default_value = 1.0
        nt.links.new(n_dirt.outputs["Fac"], mr_dirt.inputs["Value"])

        mx_d_d = _mk_mix_rgba("Mix_Dirt_Diff", (-300, 620))
        mx_d_r = _mk_mix_rgba("Mix_Dirt_Rough", (-300, 380))
        mx_d_n = _mk_mix_rgba("Mix_Dirt_Nor", (-300, 140))
        for mx, a_nd, b_nd in (
            (mx_d_d, t_da_d, t_db_d),
            (mx_d_r, t_da_r, t_db_r),
            (mx_d_n, t_da_n, t_db_n),
        ):
            nt.links.new(mr_dirt.outputs["Result"], mx.inputs[0])
            nt.links.new(a_nd.outputs["Color"], mx.inputs[6])
            nt.links.new(b_nd.outputs["Color"], mx.inputs[7])

        # 2. Capa coast_sand_05 (~25%)
        hsv_sd = nt.nodes.new("ShaderNodeHueSaturation")
        hsv_sd.name = "Sand_HSV"
        hsv_sd.location = (-680, -340)
        hsv_sd.inputs["Hue"].default_value = 0.495
        hsv_sd.inputs["Saturation"].default_value = 0.90
        hsv_sd.inputs["Value"].default_value = 1.55
        nt.links.new(t_sd_d.outputs["Color"], hsv_sd.inputs["Color"])

        n_sand = nt.nodes.new("ShaderNodeTexNoise")
        n_sand.location = (-740, -140)
        n_sand.inputs["Scale"].default_value = 0.032
        n_sand.inputs["Detail"].default_value = 5.0
        n_sand.inputs["Roughness"].default_value = 0.60
        nt.links.new(geom.outputs["Position"], n_sand.inputs["Vector"])

        mr_sand = nt.nodes.new("ShaderNodeMapRange")
        mr_sand.clamp = True
        mr_sand.location = (-520, -140)
        mr_sand.inputs["From Min"].default_value = 0.25
        mr_sand.inputs["From Max"].default_value = 0.75
        mr_sand.inputs["To Min"].default_value = 0.10
        mr_sand.inputs["To Max"].default_value = 0.42
        nt.links.new(n_sand.outputs["Fac"], mr_sand.inputs["Value"])

        mx_ds_d = _mk_mix_rgba("Mix_DirtSand_Diff", (-40, 560))
        mx_ds_r = _mk_mix_rgba("Mix_DirtSand_Rough", (-40, 320))
        mx_ds_n = _mk_mix_rgba("Mix_DirtSand_Nor", (-40, 80))
        nt.links.new(mr_sand.outputs["Result"], mx_ds_d.inputs[0])
        nt.links.new(mx_d_d.outputs[2], mx_ds_d.inputs[6])
        nt.links.new(hsv_sd.outputs["Color"], mx_ds_d.inputs[7])
        nt.links.new(mr_sand.outputs["Result"], mx_ds_r.inputs[0])
        nt.links.new(mx_d_r.outputs[2], mx_ds_r.inputs[6])
        nt.links.new(t_sd_r.outputs["Color"], mx_ds_r.inputs[7])
        nt.links.new(mr_sand.outputs["Result"], mx_ds_n.inputs[0])
        nt.links.new(mx_d_n.outputs[2], mx_ds_n.inputs[6])
        nt.links.new(t_sd_n.outputs["Color"], mx_ds_n.inputs[7])

        # 3. Capa forrest_ground_01 (~22%, calibrada a marron-ocre seco)
        hsv_fg = nt.nodes.new("ShaderNodeHueSaturation")
        hsv_fg.name = "Forrest_HSV"
        hsv_fg.location = (-680, -880)
        hsv_fg.inputs["Hue"].default_value = 0.478
        hsv_fg.inputs["Saturation"].default_value = 0.78
        hsv_fg.inputs["Value"].default_value = 0.64
        nt.links.new(t_fg_d.outputs["Color"], hsv_fg.inputs["Color"])

        n_fg = nt.nodes.new("ShaderNodeTexNoise")
        n_fg.location = (-740, -680)
        n_fg.inputs["Scale"].default_value = 0.065
        n_fg.inputs["Detail"].default_value = 6.0
        n_fg.inputs["Roughness"].default_value = 0.62
        nt.links.new(geom.outputs["Position"], n_fg.inputs["Vector"])

        mr_fg = nt.nodes.new("ShaderNodeMapRange")
        mr_fg.clamp = True
        mr_fg.location = (-520, -680)
        mr_fg.inputs["From Min"].default_value = 0.28
        mr_fg.inputs["From Max"].default_value = 0.74
        mr_fg.inputs["To Min"].default_value = 0.10
        mr_fg.inputs["To Max"].default_value = 0.38
        nt.links.new(n_fg.outputs["Fac"], mr_fg.inputs["Value"])

        mx_f_d = _mk_mix_rgba("Mix_Forrest_Diff", (220, 520))
        mx_f_r = _mk_mix_rgba("Mix_Forrest_Rough", (220, 280))
        mx_f_n = _mk_mix_rgba("Mix_Forrest_Nor", (220, 40))
        nt.links.new(mr_fg.outputs["Result"], mx_f_d.inputs[0])
        nt.links.new(mx_ds_d.outputs[2], mx_f_d.inputs[6])
        nt.links.new(hsv_fg.outputs["Color"], mx_f_d.inputs[7])
        nt.links.new(mr_fg.outputs["Result"], mx_f_r.inputs[0])
        nt.links.new(mx_ds_r.outputs[2], mx_f_r.inputs[6])
        nt.links.new(t_fg_r.outputs["Color"], mx_f_r.inputs[7])
        nt.links.new(mr_fg.outputs["Result"], mx_f_n.inputs[0])
        nt.links.new(mx_ds_n.outputs[2], mx_f_n.inputs[6])
        nt.links.new(t_fg_n.outputs["Color"], mx_f_n.inputs[7])

        # 4. Aporte sutil y muy desaturado de aerial_grass_rock (~10-18%) solo en Diff
        hsv_sc = nt.nodes.new("ShaderNodeHueSaturation")
        hsv_sc.name = "Scrub_HSV"
        hsv_sc.location = (-680, -1420)
        hsv_sc.inputs["Hue"].default_value = 0.476
        hsv_sc.inputs["Saturation"].default_value = 0.42
        hsv_sc.inputs["Value"].default_value = 0.82
        nt.links.new(t_sc_d.outputs["Color"], hsv_sc.inputs["Color"])

        n_sc = nt.nodes.new("ShaderNodeTexNoise")
        n_sc.location = (-740, -1220)
        n_sc.inputs["Scale"].default_value = 0.11
        n_sc.inputs["Detail"].default_value = 7.0
        n_sc.inputs["Roughness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], n_sc.inputs["Vector"])

        mr_sc = nt.nodes.new("ShaderNodeMapRange")
        mr_sc.clamp = True
        mr_sc.location = (-520, -1220)
        mr_sc.inputs["From Min"].default_value = 0.32
        mr_sc.inputs["From Max"].default_value = 0.75
        mr_sc.inputs["To Min"].default_value = 0.04
        mr_sc.inputs["To Max"].default_value = 0.20
        nt.links.new(n_sc.outputs["Fac"], mr_sc.inputs["Value"])

        mx_sc_d = _mk_mix_rgba("Mix_Scrub_Diff", (480, 480))
        nt.links.new(mr_sc.outputs["Result"], mx_sc_d.inputs[0])
        nt.links.new(mx_f_d.outputs[2], mx_sc_d.inputs[6])
        nt.links.new(hsv_sc.outputs["Color"], mx_sc_d.inputs[7])

        # 5. Calibracion maestra + variacion organica macro/meso
        master_hsv = nt.nodes.new("ShaderNodeHueSaturation")
        master_hsv.name = "IUAC_L10_6_Earth_MasterHSV"
        master_hsv.location = (740, 480)
        master_hsv.inputs["Hue"].default_value = 0.493
        master_hsv.inputs["Saturation"].default_value = 1.22
        master_hsv.inputs["Value"].default_value = 0.86
        nt.links.new(mx_sc_d.outputs[2], master_hsv.inputs["Color"])

        n_mac = nt.nodes.new("ShaderNodeTexNoise")
        n_mac.location = (220, 840)
        n_mac.inputs["Scale"].default_value = 0.045
        n_mac.inputs["Detail"].default_value = 6.0
        n_mac.inputs["Roughness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

        n_mes = nt.nodes.new("ShaderNodeTexNoise")
        n_mes.location = (220, 660)
        n_mes.inputs["Scale"].default_value = 0.35
        n_mes.inputs["Detail"].default_value = 8.0
        n_mes.inputs["Roughness"].default_value = 0.70
        nt.links.new(geom.outputs["Position"], n_mes.inputs["Vector"])

        m_mac = nt.nodes.new("ShaderNodeMath")
        m_mac.operation = "MULTIPLY"
        m_mac.location = (440, 840)
        m_mac.inputs[1].default_value = 0.6
        nt.links.new(n_mac.outputs["Fac"], m_mac.inputs[0])

        m_mes = nt.nodes.new("ShaderNodeMath")
        m_mes.operation = "MULTIPLY"
        m_mes.location = (440, 680)
        m_mes.inputs[1].default_value = 0.4
        nt.links.new(n_mes.outputs["Fac"], m_mes.inputs[0])

        m_add = nt.nodes.new("ShaderNodeMath")
        m_add.operation = "ADD"
        m_add.location = (640, 760)
        nt.links.new(m_mac.outputs["Value"], m_add.inputs[0])
        nt.links.new(m_mes.outputs["Value"], m_add.inputs[1])

        mr_var = nt.nodes.new("ShaderNodeMapRange")
        mr_var.clamp = True
        mr_var.location = (840, 760)
        mr_var.inputs["From Min"].default_value = 0.25
        mr_var.inputs["From Max"].default_value = 0.75
        mr_var.inputs["To Min"].default_value = 0.80
        mr_var.inputs["To Max"].default_value = 1.16
        nt.links.new(m_add.outputs["Value"], mr_var.inputs["Value"])

        mx_col = _mk_mix_rgba("Earth_MacroMul", (1100, 480), blend_type="MULTIPLY", fac=0.70)
        nt.links.new(master_hsv.outputs["Color"], mx_col.inputs[6])
        nt.links.new(mr_var.outputs["Result"], mx_col.inputs[7])
        nt.links.new(mx_col.outputs[2], bsdf.inputs["Base Color"])

        # 6. Roughness, Specular y Relieve
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.clamp = True
        mr_r.location = (1080, 180)
        mr_r.inputs["From Min"].default_value = 0.0
        mr_r.inputs["From Max"].default_value = 1.0
        mr_r.inputs["To Min"].default_value = 0.76
        mr_r.inputs["To Max"].default_value = 0.96
        nt.links.new(mx_f_r.outputs[2], mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

        _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.12)

        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (560, -140)
        nmap.inputs["Strength"].default_value = 0.95
        nt.links.new(mx_f_n.outputs[2], nmap.inputs["Color"])

        n_bm1 = nt.nodes.new("ShaderNodeTexNoise")
        n_bm1.location = (560, -340)
        n_bm1.inputs["Scale"].default_value = 0.35
        n_bm1.inputs["Detail"].default_value = 8.0
        nt.links.new(geom.outputs["Position"], n_bm1.inputs["Vector"])

        bmp1 = nt.nodes.new("ShaderNodeBump")
        bmp1.location = (840, -220)
        bmp1.inputs["Strength"].default_value = 0.28
        bmp1.inputs["Distance"].default_value = 0.08
        nt.links.new(n_bm1.outputs["Fac"], bmp1.inputs["Height"])
        nt.links.new(nmap.outputs["Normal"], bmp1.inputs["Normal"])

        n_bm2 = nt.nodes.new("ShaderNodeTexNoise")
        n_bm2.location = (840, -440)
        n_bm2.inputs["Scale"].default_value = 2.4
        n_bm2.inputs["Detail"].default_value = 8.0
        nt.links.new(geom.outputs["Position"], n_bm2.inputs["Vector"])

        bmp2 = nt.nodes.new("ShaderNodeBump")
        bmp2.location = (1120, -220)
        bmp2.inputs["Strength"].default_value = 0.18
        bmp2.inputs["Distance"].default_value = 0.025
        nt.links.new(n_bm2.outputs["Fac"], bmp2.inputs["Height"])
        nt.links.new(bmp1.outputs["Normal"], bmp2.inputs["Normal"])
        nt.links.new(bmp2.outputs["Normal"], bsdf.inputs["Normal"])

        # 7. Bordes suaves edge_alpha -> Alpha
        attr_ea = nt.nodes.new("ShaderNodeAttribute")
        attr_ea.name = "Earth_EdgeAlpha"
        attr_ea.attribute_name = "edge_alpha"
        attr_ea.location = (1120, -440)
        nt.links.new(attr_ea.outputs["Fac"], bsdf.inputs["Alpha"])

        out["Mat_Suelo_Terroso_PolyHaven_SVBC"] = "world_space_dirt_sand_forrest_scrub_edge_alpha"

    # 3. Zona Morada — Clonar Ext_Asfalto_Aeropuerto_PBR -> Mat_Apron_IUAC_Asfalto_PH4K
    #    neutralizando unicamente la mascara local de estacionamiento de carros.
    src_asph = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR")
    assert src_asph is not None, "Falta Ext_Asfalto_Aeropuerto_PBR"
    old_apron = bpy.data.materials.get("Mat_Apron_IUAC_Asfalto_PH4K")
    if old_apron is not None:
        bpy.data.materials.remove(old_apron, do_unlink=True)
    mat_apron = src_asph.copy()
    mat_apron.name = "Mat_Apron_IUAC_Asfalto_PH4K"
    ap_nt = mat_apron.node_tree
    neutralized_nodes: list[str] = []
    for nname in (
        "IUAC_L6_BleachMix",
        "IUAC_L6_BleachRough",
        "IUAC_L6_DustMix",
        "IUAC_L6_DustRough",
        "IUAC_L6_OilMul",
        "IUAC_L6_OilRough",
    ):
        nd = ap_nt.nodes.get(nname)
        if nd is not None:
            for lk in list(nd.inputs[0].links):
                ap_nt.links.remove(lk)
            nd.inputs[0].default_value = 0.0
            neutralized_nodes.append(nname)
    removed_mask_nodes: list[str] = []
    for nname in (
        "IUAC_L6_ParkMask_Tex",
        "IUAC_L6_ParkMask_Sub",
        "IUAC_L6_ParkMask_Mul",
        "IUAC_L6_ParkMask_Sep",
    ):
        nd = ap_nt.nodes.get(nname)
        if nd is not None:
            ap_nt.nodes.remove(nd)
            removed_mask_nodes.append(nname)

    # Banda central: INT_FINAL_Apron_Central_IUAC (Z_world = -0.032)
    ob_center = bpy.data.objects.get("INT_FINAL_Apron_Central_IUAC")
    assert ob_center is not None and ob_center.type == "MESH", "Falta INT_FINAL_Apron_Central_IUAC"
    if len(ob_center.data.materials) == 0:
        ob_center.data.materials.append(mat_apron)
    else:
        ob_center.data.materials[0] = mat_apron
    for p in ob_center.data.polygons:
        p.material_index = 0
    ob_center.data.update()

    # Bandas laterales Oeste y Este: SVBC_Plataformas_Aprons slot 0 en coords locales IUAC
    aprons = bpy.data.objects.get("SVBC_Plataformas_Aprons")
    assert aprons is not None and aprons.type == "MESH", "Falta SVBC_Plataformas_Aprons"
    apron_slot_idx = -1
    for i, sl_mat in enumerate(aprons.data.materials):
        if sl_mat is mat_apron:
            apron_slot_idx = i
            break
    if apron_slot_idx < 0:
        aprons.data.materials.append(mat_apron)
        apron_slot_idx = len(aprons.data.materials) - 1

    ap_mw = aprons.matrix_world
    reassigned_poly_indices: list[int] = []
    remaining_slot0_count = 0
    for p in aprons.data.polygons:
        if p.material_index != 0:
            continue
        lvs = [R_inv @ (ap_mw @ aprons.data.vertices[vi].co) for vi in p.vertices]
        if all(-195.0 <= lv.x <= 155.0 and 42.0 <= lv.y <= 132.0 for lv in lvs):
            p.material_index = apron_slot_idx
            reassigned_poly_indices.append(p.index)
        else:
            remaining_slot0_count += 1
    aprons.data.update()
    assert reassigned_poly_indices == list(range(225, 238)), (
        f"Poligonos inesperados en SVBC_Plataformas_Aprons: {reassigned_poly_indices}"
    )

    # Auditoria de preservacion absoluta de demarcaciones
    dem = bpy.data.objects.get("M4_Plataforma_Demarcacion_IUAC")
    assert dem is not None and not dem.hide_render and not dem.hide_viewport, "M4_Plataforma_Demarcacion_IUAC ausente u oculto"
    dem_slot0 = sum(1 for p in dem.data.polygons if p.material_index == 0)
    dem_slot1 = sum(1 for p in dem.data.polygons if p.material_index == 1)
    assert dem_slot0 == 332 and dem_slot1 == 31, f"Demarcacion alterada: slot0={dem_slot0}, slot1={dem_slot1}"
    dem_min_wz = min((dem.matrix_world @ Vector(c)).z for c in dem.bound_box)
    cen_max_wz = max((ob_center.matrix_world @ Vector(c)).z for c in ob_center.bound_box)
    apr_max_wz = max((aprons.matrix_world @ Vector(c)).z for c in aprons.bound_box)
    dem_clear = (dem_min_wz > cen_max_wz + 0.015) and (dem_min_wz > apr_max_wz + 0.015)
    assert dem_clear, f"Demarcacion sin holgura sobre asfalto: dem={dem_min_wz:.4f}, cen={cen_max_wz:.4f}, apr={apr_max_wz:.4f}"

    lin_rod = bpy.data.objects.get("SVBC_Lineas_Rodaje")
    assert lin_rod is not None and not lin_rod.hide_render and not lin_rod.hide_viewport, "SVBC_Lineas_Rodaje ausente u oculto"
    rod_min_wz = min((lin_rod.matrix_world @ Vector(c)).z for c in lin_rod.bound_box)
    assert rod_min_wz > cen_max_wz + 0.010 and rod_min_wz > apr_max_wz + 0.010

    out["apron"] = {
        "material": mat_apron.name,
        "neutralized_nodes": neutralized_nodes,
        "removed_mask_nodes": removed_mask_nodes,
        "apron_slot_idx": apron_slot_idx,
        "reassigned_poly_indices": reassigned_poly_indices,
        "reassigned_count": len(reassigned_poly_indices),
        "remaining_slot0_count": remaining_slot0_count,
        "demarcacion_slot0": dem_slot0,
        "demarcacion_slot1": dem_slot1,
        "demarcacion_min_wz": round(dem_min_wz, 4),
        "lineas_rodaje_min_wz": round(rod_min_wz, 4),
        "apron_central_max_wz": round(cen_max_wz, 4),
        "svbc_aprons_max_wz": round(apr_max_wz, 4),
        "demarcacion_clear_above_apron": dem_clear,
    }

    # ------------------------------------------------------------------
    # 4. Anotacion 1 (v1_5 Curva NE Hangares):
    #    (a) Rellenar hueco exterior (lado concreto) en SVBC_Plataformas_Aprons slot 2 (-0.0547)
    #    (b) Reconstruir Parche_Tierra_Curva_NE_Hangares interior como franja curva suave (-0.0750)
    # ------------------------------------------------------------------
    centerline_chain = [
        (11.46, 295.88), (12.37, 301.52), (12.70, 306.82), (12.60, 312.00),
        (12.08, 317.19), (11.13, 322.27), (9.60, 327.00), (7.42, 331.41),
        (4.67, 335.46), (1.40, 338.80), (-2.35, 341.12), (-6.61, 342.72),
        (-11.50, 344.20), (-17.12, 345.70), (-23.36, 347.09), (-30.00, 348.50),
        (-37.88, 350.16),
    ]
    outer_chain = [
        (-39.52, 354.15), (-39.62, 358.47), (-3.36, 350.20), (24.96, 343.79),
        (23.29, 336.56), (20.60, 324.94), (16.65, 307.93), (15.96, 301.22),
        (15.37, 295.57),
    ]
    poly_world_2d = outer_chain + centerline_chain
    # Verificar que el poligono no sea auto-intersecante (solo aristas no adyacentes)
    def _seg_intersect(p1, p2, p3, p4) -> bool:
        def _ccw(a, b, c):
            return (c[1] - a[1]) * (b[0] - a[0]) > (b[1] - a[1]) * (c[0] - a[0])
        return (_ccw(p1, p3, p4) != _ccw(p2, p3, p4)) and (_ccw(p1, p2, p3) != _ccw(p1, p2, p4))

    n_poly = len(poly_world_2d)
    for i_e in range(n_poly):
        a1, a2 = poly_world_2d[i_e], poly_world_2d[(i_e + 1) % n_poly]
        for j_e in range(i_e + 2, n_poly):
            if i_e == 0 and j_e == n_poly - 1:
                continue
            b1, b2 = poly_world_2d[j_e], poly_world_2d[(j_e + 1) % n_poly]
            assert not _seg_intersect(a1, a2, b1, b2), (
                f"Auto-interseccion en relleno concreto curva NE: aristas {i_e} ({a1}->{a2}) y {j_e} ({b1}->{b2})"
            )

    poly_vecs = [Vector((px, py, 0.0)) for px, py in poly_world_2d]
    tris_idx = tessellate_polygon([poly_vecs])
    assert len(tris_idx) > 0, "Fallo triangulacion del relleno de concreto curva NE"

    apr_mw_inv = aprons.matrix_world.inverted_safe()
    apr_rot = aprons.matrix_world.to_3x3()
    z_conc_fill = -0.0547
    bm_apr = bmesh.new()
    bm_apr.from_mesh(aprons.data)
    uv_lay_apr = bm_apr.loops.layers.uv.active or bm_apr.loops.layers.uv.verify()
    bm_verts_fill = [
        bm_apr.verts.new(apr_mw_inv @ Vector((px, py, z_conc_fill)))
        for px, py in poly_world_2d
    ]
    conc_faces_added = 0
    for i0, i1, i2 in tris_idx:
        vs = [bm_verts_fill[i0], bm_verts_fill[i1], bm_verts_fill[i2]]
        # Asegurar normal +Z en espacio mundo
        wp0, wp1, wp2 = [aprons.matrix_world @ v.co for v in vs]
        if (wp1 - wp0).cross(wp2 - wp0).z < 0.0:
            vs = [vs[0], vs[2], vs[1]]
        try:
            f = bm_apr.faces.new(vs)
        except ValueError:
            continue
        f.material_index = 2
        f.normal_update()
        if (apr_rot @ f.normal).z < 0.0:
            f.normal_flip()
        for lp in f.loops:
            wp = aprons.matrix_world @ lp.vert.co
            lp[uv_lay_apr].uv = (wp.x / 4.0, wp.y / 4.0)
        conc_faces_added += 1
    bm_apr.to_mesh(aprons.data)
    bm_apr.free()
    aprons.data.update()
    apr_max_wz_post = max((aprons.matrix_world @ Vector(c)).z for c in aprons.bound_box)
    assert apr_max_wz_post <= -0.052, f"SVBC_Plataformas_Aprons Z_max alterado: {apr_max_wz_post:.4f}"
    assert dem_min_wz > apr_max_wz_post + 0.015, "Demarcacion perdio holgura tras relleno concreto"

    # (b) Reconstruir Parche_Tierra_Curva_NE_Hangares siguiendo el centerline real de Via_Asfalto_Noroeste_Hangares
    via_ne = bpy.data.objects.get("Via_Asfalto_Noroeste_Hangares")
    assert via_ne is not None and via_ne.type == "MESH", "Falta Via_Asfalto_Noroeste_Hangares"
    parche = bpy.data.objects.get("Parche_Tierra_Curva_NE_Hangares")
    assert parche is not None and parche.type == "MESH", "Falta Parche_Tierra_Curva_NE_Hangares"

    vmw = via_ne.matrix_world
    vrot = vmw.to_3x3()
    bm_v = bmesh.new()
    bm_v.from_mesh(via_ne.data)
    top_fs = [
        f for f in bm_v.faces
        if len(f.verts) == 4
        and (vrot @ f.normal).z > 0.5
        and (vmw @ f.calc_center_median()).z > -0.05
    ]
    top_fset = set(top_fs)
    # Extraer aristas transversales (compartidas entre 2 caras superiores de la cinta vial)
    # y aristas extremas de cada extremo del tramo wy >= 190
    cross_segs: list[tuple[Vector, Vector, Vector]] = []
    for e in bm_v.edges:
        adj_top = [lf for lf in e.link_faces if lf in top_fset]
        if len(adj_top) == 2:
            p0 = vmw @ e.verts[0].co
            p1 = vmw @ e.verts[1].co
            mid = 0.5 * (p0 + p1)
            if mid.y >= 190.0:
                cross_segs.append((mid, p0, p1))
    bm_v.free()
    assert len(cross_segs) >= 15, f"Pocos anillos viales detectados en Via_Asfalto_Noroeste_Hangares: {len(cross_segs)}"

    # Ordenar secuencialmente desde el extremo sur (menor Y) avanzando hacia el norte/NW
    remaining = list(range(len(cross_segs)))
    start_i = min(remaining, key=lambda idx: cross_segs[idx][0].y)
    ordered_pts: list[Vector] = []
    cur = start_i
    remaining.remove(cur)
    ordered_pts.append(Vector((cross_segs[cur][0].x, cross_segs[cur][0].y, 0.0)))
    while remaining:
        last_p = ordered_pts[-1]
        nxt = min(remaining, key=lambda idx: (Vector((cross_segs[idx][0].x, cross_segs[idx][0].y, 0.0)) - last_p).length)
        dist_n = (Vector((cross_segs[nxt][0].x, cross_segs[nxt][0].y, 0.0)) - last_p).length
        if dist_n > 25.0:
            break
        remaining.remove(nxt)
        ordered_pts.append(Vector((cross_segs[nxt][0].x, cross_segs[nxt][0].y, 0.0)))

    # Recortar extremo NW en x >= -46.88 (bajo el rodaje oscuro SVBC_Plataformas_Aprons slot 1)
    # e interpolar el primer punto exacto en x=-46.88 si cruza
    trimmed_pts: list[Vector] = []
    for p in ordered_pts:
        if p.x < -46.88 and trimmed_pts:
            p_prev = trimmed_pts[-1]
            if p_prev.x > -46.88 and abs(p.x - p_prev.x) > 1e-6:
                t = (-46.88 - p_prev.x) / (p.x - p_prev.x)
                trimmed_pts.append(p_prev.lerp(p, t))
            break
        trimmed_pts.append(p)
    assert len(trimmed_pts) >= 12, f"Centerline recortado demasiado corto: {len(trimmed_pts)}"

    # Longitud de arco acumulada s
    arc_s = [0.0]
    for i in range(1, len(trimmed_pts)):
        arc_s.append(arc_s[-1] + (trimmed_pts[i] - trimmed_pts[i - 1]).length)
    s_total = arc_s[-1]

    # Normales interiores apuntando hacia el interior de la sabana (-25, 280)
    interior_ref = Vector((-25.0, 280.0, 0.0))
    raw_normals: list[Vector] = []
    n_c = len(trimmed_pts)
    for i in range(n_c):
        p_prev = trimmed_pts[max(0, i - 1)]
        p_next = trimmed_pts[min(n_c - 1, i + 1)]
        tang = (p_next - p_prev)
        if tang.length < 1e-6:
            tang = Vector((0.0, 1.0, 0.0))
        else:
            tang.normalize()
        # Perpendicular izquierda en XY (al avanzar hacia N -> W, izquierda apunta hacia sabana)
        n_cand = Vector((-tang.y, tang.x, 0.0))
        if n_cand.dot(interior_ref - trimmed_pts[i]) < 0.0:
            n_cand = -n_cand
        raw_normals.append(n_cand)

    # Suavizado 3-puntos para evitar pliegues en la curva cerrada (R~28m)
    smooth_normals: list[Vector] = []
    for i in range(n_c):
        acc = raw_normals[i].copy()
        if i > 0:
            acc += raw_normals[i - 1]
        if i < n_c - 1:
            acc += raw_normals[i + 1]
        smooth_normals.append(acc.normalized())

    def _smoothstep(edge0: float, edge1: float, x: float) -> float:
        t = max(0.0, min(1.0, (x - edge0) / max(1e-6, edge1 - edge0)))
        return t * t * (3.0 - 2.0 * t)

    base_offsets = [0.0, 2.0, 4.0, 6.0, 8.0, 10.5, 13.0, 15.5, 18.0, 20.5]
    z_parche = -0.0750
    pmw_inv = parche.matrix_world.inverted_safe()
    bm_p = bmesh.new()
    ea_layer = bm_p.verts.layers.float.new("edge_alpha")
    grid_verts: list[list[bmesh.types.BMVert]] = []
    for i in range(n_c):
        si = arc_s[i]
        # Modulacion organica sutil (±1.8 m) solo en la franja de difuminado (d > 8.0 m)
        org = 1.15 * math.sin(0.08 * si) + 0.65 * math.cos(0.17 * si)
        d_max = 20.5 + org
        south_taper = _smoothstep(0.0, 10.0, si)
        row_v: list[bmesh.types.BMVert] = []
        for d_base in base_offsets:
            if d_base <= 8.0:
                d = d_base
                ea_lat = 1.0
            else:
                frac = (d_base - 8.0) / (20.5 - 8.0)
                d = 8.0 + frac * (d_max - 8.0)
                ea_lat = 1.0 - _smoothstep(8.0, d_max, d)
            wpt = trimmed_pts[i] + smooth_normals[i] * d
            wpt.z = z_parche
            v = bm_p.verts.new(pmw_inv @ wpt)
            v[ea_layer] = max(0.0, min(1.0, ea_lat * south_taper))
            row_v.append(v)
        grid_verts.append(row_v)

    parche_rot = parche.matrix_world.to_3x3()
    parche_faces = 0
    for i in range(n_c - 1):
        for k in range(len(base_offsets) - 1):
            vs = [grid_verts[i][k], grid_verts[i + 1][k], grid_verts[i + 1][k + 1], grid_verts[i][k + 1]]
            wp0, wp1, wp2 = [parche.matrix_world @ v.co for v in vs[:3]]
            if (wp1 - wp0).cross(wp2 - wp0).z < 0.0:
                vs = [vs[0], vs[3], vs[2], vs[1]]
            f = bm_p.faces.new(vs)
            f.material_index = 0
            f.normal_update()
            if (parche_rot @ f.normal).z < 0.0:
                f.normal_flip()
            parche_faces += 1

    old_mat_parche = parche.data.materials[0] if len(parche.data.materials) > 0 else bpy.data.materials.get("Mat_Suelo_Terroso_PolyHaven_SVBC")
    bm_p.to_mesh(parche.data)
    bm_p.free()
    parche.data.materials.clear()
    if old_mat_parche is not None:
        parche.data.materials.append(old_mat_parche)
    parche.data.update()
    parche.hide_viewport = False
    parche.hide_render = False
    parche.visible_shadow = False

    out["curve_ne_hangares"] = {
        "concrete_fill_faces_added": conc_faces_added,
        "concrete_fill_z_world": z_conc_fill,
        "svbc_aprons_max_wz_post": round(apr_max_wz_post, 4),
        "parche_centerline_pts": n_c,
        "parche_arc_len_m": round(s_total, 2),
        "parche_faces": parche_faces,
        "parche_z_world": z_parche,
        "parche_nw_end_xy": [round(trimmed_pts[-1].x, 2), round(trimmed_pts[-1].y, 2)],
        "parche_sw_start_xy": [round(trimmed_pts[0].x, 2), round(trimmed_pts[0].y, 2)],
    }

    # ------------------------------------------------------------------
    # 5. Anotacion 2 (v1_5 / v4_3 Cuna norte al este del Terminal):
    #    Desactivar sombra en Suelo_Terroso_Hangares_Oeste y crear Suelo_Terroso_Cuna_Norte_L10_6
    #    a Lz=-0.1720 (Wz=-0.0670, 2mm bajo Suelo_Terroso, 12-35mm bajo losas/asfalto, 19mm sobre z19).
    # ------------------------------------------------------------------
    R_mat = R_inv.inverted_safe()
    if lot_este is not None:
        lot_este.visible_shadow = False
        lot_col = lot_este.users_collection[0] if lot_este.users_collection else bpy.context.scene.collection
    else:
        lot_col = bpy.context.scene.collection

    cuna_name = "Suelo_Terroso_Cuna_Norte_L10_6"
    old_cuna = bpy.data.objects.get(cuna_name)
    if old_cuna is not None:
        old_me = old_cuna.data
        bpy.data.objects.remove(old_cuna, do_unlink=True)
        if old_me and old_me.users == 0:
            bpy.data.meshes.remove(old_me)

    def _cuna_bounds_at_x(lx: float) -> tuple[float, float]:
        ly_s = 35.5 if lx < 42.0 else 22.0
        ly_n = 52.5 if lx <= 70.0 else 58.0
        return ly_s, ly_n

    def _cuna_east_limit(ly: float) -> float:
        lim = 87.74 + (56.25 - ly) * (124.12 - 87.74) / (56.25 + 42.39) + 3.5
        return min(105.0, lim)

    step = 2.0
    xs_grid = [20.0 + i * step for i in range(int((105.0 - 20.0) / step) + 1)]
    if xs_grid[-1] < 105.0:
        xs_grid.append(105.0)
    ys_grid = [22.0 + j * step for j in range(int((58.0 - 22.0) / step) + 1)]
    if ys_grid[-1] < 58.0:
        ys_grid.append(58.0)

    def _in_cuna(lx: float, ly: float) -> bool:
        ly_s, ly_n = _cuna_bounds_at_x(lx)
        return (20.0 - 1e-6 <= lx <= _cuna_east_limit(ly) + 1e-6) and (ly_s - 1e-6 <= ly <= ly_n + 1e-6)

    lz_cuna = -0.1720
    bm_c = bmesh.new()
    ea_c = bm_c.verts.layers.float.new("edge_alpha")
    v_cache: dict[tuple[int, int], bmesh.types.BMVert] = {}

    def _get_cuna_v(ix: int, iy: int) -> bmesh.types.BMVert:
        key = (ix, iy)
        if key not in v_cache:
            lx, ly = xs_grid[ix], ys_grid[iy]
            v = bm_c.verts.new(R_mat @ Vector((lx, ly, lz_cuna)))
            v[ea_c] = 1.0
            v_cache[key] = v
        return v_cache[key]

    cuna_faces = 0
    for ix in range(len(xs_grid) - 1):
        for iy in range(len(ys_grid) - 1):
            cx = 0.5 * (xs_grid[ix] + xs_grid[ix + 1])
            cy = 0.5 * (ys_grid[iy] + ys_grid[iy + 1])
            if not _in_cuna(cx, cy):
                continue
            v00 = _get_cuna_v(ix, iy)
            v10 = _get_cuna_v(ix + 1, iy)
            v11 = _get_cuna_v(ix + 1, iy + 1)
            v01 = _get_cuna_v(ix, iy + 1)
            vs = [v00, v10, v11, v01]
            if (vs[1].co - vs[0].co).cross(vs[2].co - vs[0].co).z < 0.0:
                vs = [v00, v01, v11, v10]
            f = bm_c.faces.new(vs)
            f.material_index = 0
            f.normal_update()
            if f.normal.z < 0.0:
                f.normal_flip()
            cuna_faces += 1

    me_c = bpy.data.meshes.new(f"{cuna_name}_Mesh")
    bm_c.to_mesh(me_c)
    bm_c.free()
    if mat_earth is not None:
        me_c.materials.append(mat_earth)
    ob_cuna = bpy.data.objects.new(cuna_name, me_c)
    lot_col.objects.link(ob_cuna)
    ob_cuna.parent = None
    ob_cuna.visible_shadow = False
    ob_cuna.data.update()
    cuna_wz_vals = [v.co.z for v in ob_cuna.data.vertices]
    out["cuna_norte"] = {
        "object": cuna_name,
        "verts": len(ob_cuna.data.vertices),
        "faces": cuna_faces,
        "lz": lz_cuna,
        "wz_min": round(min(cuna_wz_vals), 4),
        "wz_max": round(max(cuna_wz_vals), 4),
        "collection": lot_col.name,
    }

    # Terrenos auxiliares (canal pantanoso y modulos tecnicos este)
    if (gr_dir / "diff.jpg").is_file() and (su_dir / "diff.jpg").is_file():
        gd = _load_image(gr_dir / "diff.jpg", "sRGB", pack=False)
        gr = _load_image(gr_dir / "rough.jpg", "Non-Color", pack=False)
        gn = _load_image(gr_dir / "nor_gl.jpg", "Non-Color", pack=False)
        sd = _load_image(su_dir / "diff.jpg", "sRGB", pack=False)
        sr = _load_image(su_dir / "rough.jpg", "Non-Color", pack=False)
        sn = _load_image(su_dir / "nor_gl.jpg", "Non-Color", pack=False)

        for mn, grass_bias in (
            ("Mat_Suelo_Canal_Pantanoso_SVBC", 0.56),
            ("Mat_Suelo_Modulos_Tecnicos_Este_PH", 0.42),
        ):
            mat = bpy.data.materials.get(mn)
            if mat is None:
                continue
            mat.use_nodes = True
            nt = mat.node_tree
            nt.nodes.clear()
            o = nt.nodes.new("ShaderNodeOutputMaterial")
            o.location = (1000, 0)
            bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
            bs.location = (660, 0)

            geom = nt.nodes.new("ShaderNodeNewGeometry")
            geom.location = (-1200, 0)
            mg1 = nt.nodes.new("ShaderNodeMapping"); mg1.location = (-960, 320); mg1.inputs["Scale"].default_value = (0.16, 0.16, 0.16)
            mg2 = nt.nodes.new("ShaderNodeMapping"); mg2.location = (-960, 40); mg2.inputs["Scale"].default_value = (0.048, 0.048, 0.048); mg2.inputs["Rotation"].default_value = (0.0, 0.0, 0.72)
            ms1 = nt.nodes.new("ShaderNodeMapping"); ms1.location = (-960, -280); ms1.inputs["Scale"].default_value = (0.15, 0.15, 0.15)
            nt.links.new(geom.outputs["Position"], mg1.inputs["Vector"])
            nt.links.new(geom.outputs["Position"], mg2.inputs["Vector"])
            nt.links.new(geom.outputs["Position"], ms1.inputs["Vector"])

            tg1 = nt.nodes.new("ShaderNodeTexImage"); tg1.image = gd; tg1.location = (-680, 420)
            tg2 = nt.nodes.new("ShaderNodeTexImage"); tg2.image = gd; tg2.location = (-680, 160)
            ts1 = nt.nodes.new("ShaderNodeTexImage"); ts1.image = sd; ts1.location = (-680, -140)
            trg = nt.nodes.new("ShaderNodeTexImage"); trg.image = gr; trg.location = (-680, -400)
            trs = nt.nodes.new("ShaderNodeTexImage"); trs.image = sr; trs.location = (-680, -640)
            tng = nt.nodes.new("ShaderNodeTexImage"); tng.image = gn; tng.location = (-680, -880)
            tns = nt.nodes.new("ShaderNodeTexImage"); tns.image = sn; tns.location = (-680, -1120)
            nt.links.new(mg1.outputs["Vector"], tg1.inputs["Vector"])
            nt.links.new(mg2.outputs["Vector"], tg2.inputs["Vector"])
            nt.links.new(ms1.outputs["Vector"], ts1.inputs["Vector"])
            nt.links.new(mg1.outputs["Vector"], trg.inputs["Vector"])
            nt.links.new(ms1.outputs["Vector"], trs.inputs["Vector"])
            nt.links.new(mg1.outputs["Vector"], tng.inputs["Vector"])
            nt.links.new(ms1.outputs["Vector"], tns.inputs["Vector"])

            # Mascaras suaves multi-escala (sin manchas grandes artificiales)
            nf = nt.nodes.new("ShaderNodeTexNoise"); nf.location = (-680, 700)
            nf.inputs["Scale"].default_value = 0.032
            nf.inputs["Detail"].default_value = 8.0
            nf.inputs["Roughness"].default_value = 0.65
            nt.links.new(geom.outputs["Position"], nf.inputs["Vector"])

            mr = nt.nodes.new("ShaderNodeMapRange"); mr.location = (-400, 700)
            mr.inputs["From Min"].default_value = max(0.05, grass_bias - 0.18)
            mr.inputs["From Max"].default_value = min(0.95, grass_bias + 0.18)
            mr.inputs["To Min"].default_value = 0.18
            mr.inputs["To Max"].default_value = 0.85
            nt.links.new(nf.outputs["Fac"], mr.inputs["Value"])

            mx_g = nt.nodes.new("ShaderNodeMix"); mx_g.data_type = "RGBA"; mx_g.location = (-360, 280)
            mx_g.inputs[0].default_value = 0.42
            nt.links.new(tg1.outputs["Color"], mx_g.inputs[6])
            nt.links.new(tg2.outputs["Color"], mx_g.inputs[7])

            # Desaturar y calentar tono hacia sabana seca natural de Barcelona SVBC
            hg = nt.nodes.new("ShaderNodeHueSaturation"); hg.location = (-120, 280)
            hg.inputs["Hue"].default_value = 0.472
            hg.inputs["Saturation"].default_value = 0.56
            hg.inputs["Value"].default_value = 0.92
            nt.links.new(mx_g.outputs[2], hg.inputs["Color"])

            hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.location = (-120, -40)
            hs.inputs["Hue"].default_value = 0.505
            hs.inputs["Saturation"].default_value = 0.72
            hs.inputs["Value"].default_value = 1.10
            nt.links.new(ts1.outputs["Color"], hs.inputs["Color"])

            mx_c = nt.nodes.new("ShaderNodeMix"); mx_c.data_type = "RGBA"; mx_c.location = (220, 180)
            nt.links.new(mr.outputs["Result"], mx_c.inputs[0])
            nt.links.new(hs.outputs["Color"], mx_c.inputs[6])
            nt.links.new(hg.outputs["Color"], mx_c.inputs[7])
            nt.links.new(mx_c.outputs[2], bs.inputs["Base Color"])

            mx_r = nt.nodes.new("ShaderNodeMix"); mx_r.data_type = "RGBA"; mx_r.location = (220, -280)
            nt.links.new(mr.outputs["Result"], mx_r.inputs[0])
            nt.links.new(trs.outputs["Color"], mx_r.inputs[6])
            nt.links.new(trg.outputs["Color"], mx_r.inputs[7])
            nt.links.new(mx_r.outputs[2], bs.inputs["Roughness"])

            mx_n = nt.nodes.new("ShaderNodeMix"); mx_n.data_type = "RGBA"; mx_n.location = (220, -680)
            nt.links.new(mr.outputs["Result"], mx_n.inputs[0])
            nt.links.new(tns.outputs["Color"], mx_n.inputs[6])
            nt.links.new(tng.outputs["Color"], mx_n.inputs[7])
            nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (440, -680); nm.inputs["Strength"].default_value = 0.85
            nt.links.new(mx_n.outputs[2], nm.inputs["Color"])
            nt.links.new(nm.outputs["Normal"], bs.inputs["Normal"])

            _set_bsdf_input(bs, ("Specular IOR Level", "Specular"), 0.25)
            nt.links.new(bs.outputs["BSDF"], o.inputs["Surface"])
            out[mn] = "polyhaven_4k_savanna_blend"
    return out


def fix_coplanar_road_self_overlaps() -> dict[str, Any]:
    """Elimina recuadros negros por auto-interseccion coplanar (|dZ|<0.18mm) en mallas viales/rodajes."""
    def _poly2d_overlap(
        p_a: list[tuple[float, float]],
        p_b: list[tuple[float, float]],
    ) -> float:
        def _inside(p: tuple[float, float], cp1: tuple[float, float], cp2: tuple[float, float]) -> bool:
            return (cp2[0] - cp1[0]) * (p[1] - cp1[1]) - (cp2[1] - cp1[1]) * (p[0] - cp1[0]) >= -1e-9

        def _intersect(
            s: tuple[float, float],
            e: tuple[float, float],
            cp1: tuple[float, float],
            cp2: tuple[float, float],
        ) -> tuple[float, float]:
            dc = (cp1[0] - cp2[0], cp1[1] - cp2[1])
            dp = (s[0] - e[0], s[1] - e[1])
            n1 = cp1[0] * cp2[1] - cp1[1] * cp2[0]
            n2 = s[0] * e[1] - s[1] * e[0]
            denom = dc[0] * dp[1] - dc[1] * dp[0]
            if abs(denom) < 1e-12:
                return s
            return ((n1 * dp[0] - n2 * dc[0]) / denom, (n1 * dp[1] - n2 * dc[1]) / denom)

        area_c = sum(
            p_b[i][0] * p_b[(i + 1) % len(p_b)][1] - p_b[(i + 1) % len(p_b)][0] * p_b[i][1]
            for i in range(len(p_b))
        )
        cp = list(p_b) if area_c >= 0.0 else list(reversed(p_b))
        out_p = list(p_a)
        cp1 = cp[-1]
        for cp2 in cp:
            inp = out_p
            out_p = []
            if not inp:
                return 0.0
            s = inp[-1]
            for e in inp:
                if _inside(e, cp1, cp2):
                    if not _inside(s, cp1, cp2):
                        out_p.append(_intersect(s, e, cp1, cp2))
                    out_p.append(e)
                elif _inside(s, cp1, cp2):
                    out_p.append(_intersect(s, e, cp1, cp2))
                s = e
            cp1 = cp2
        if len(out_p) < 3:
            return 0.0
        return 0.5 * abs(
            sum(
                out_p[i][0] * out_p[(i + 1) % len(out_p)][1]
                - out_p[(i + 1) % len(out_p)][0] * out_p[i][1]
                for i in range(len(out_p))
            )
        )

    def _scan_overlaps(
        ob: bpy.types.Object,
        dz_tol: float,
        min_area: float,
    ) -> tuple[dict[int, float], dict[int, set[int]], dict[int, set[int]], int]:
        mw = ob.matrix_world
        rot = mw.to_3x3()
        polys: list[tuple[int, tuple[float, float, float, float], list[tuple[float, float]], float]] = []
        orig_z: dict[int, float] = {}
        for p in ob.data.polygons:
            wn = rot @ p.normal
            if wn.length < 1e-9 or abs(wn.normalized().z) < 0.8:
                continue
            wvs = [mw @ ob.data.vertices[vi].co for vi in p.vertices]
            xs = [v.x for v in wvs]
            ys = [v.y for v in wvs]
            cz = sum(v.z for v in wvs) / len(wvs)
            orig_z[p.index] = cz
            polys.append((p.index, (min(xs), max(xs), min(ys), max(ys)), [(v.x, v.y) for v in wvs], cz))

        grid: dict[tuple[int, int], list[int]] = {}
        cell = 40.0
        for i, (_, bb, _, _) in enumerate(polys):
            for gx in range(int(math.floor(bb[0] / cell)), int(math.floor(bb[1] / cell)) + 1):
                for gy in range(int(math.floor(bb[2] / cell)), int(math.floor(bb[3] / cell)) + 1):
                    grid.setdefault((gx, gy), []).append(i)

        seen: set[tuple[int, int]] = set()
        coplanar_adj: dict[int, set[int]] = {}
        xy_adj: dict[int, set[int]] = {}
        coplanar_pairs = 0
        for bkt in grid.values():
            m = len(bkt)
            for a in range(m):
                ia = bkt[a]
                pi, bba, p2a, za = polys[ia]
                for b in range(a + 1, m):
                    ib = bkt[b]
                    key = (ia, ib) if ia < ib else (ib, ia)
                    if key in seen:
                        continue
                    seen.add(key)
                    pj, bbb, p2b, zb = polys[ib]
                    if bba[1] <= bbb[0] or bbb[1] <= bba[0] or bba[3] <= bbb[2] or bbb[3] <= bba[2]:
                        continue
                    if len(p2a) > 16 or len(p2b) > 16:
                        continue
                    ov = _poly2d_overlap(p2a, p2b)
                    if ov <= min_area:
                        continue
                    xy_adj.setdefault(pi, set()).add(pj)
                    xy_adj.setdefault(pj, set()).add(pi)
                    if abs(za - zb) < dz_tol:
                        coplanar_pairs += 1
                        coplanar_adj.setdefault(pi, set()).add(pj)
                        coplanar_adj.setdefault(pj, set()).add(pi)
        return orig_z, coplanar_adj, xy_adj, coplanar_pairs

    targets = [
        ("ESE_Via_RedLocal_A1_Asfalto", 0.00035, True),
        ("ESE_Via_Arterias_A2_Asfalto", 0.00035, True),
        ("ESE_Via_Troncal9_Asfalto", 0.00035, True),
        ("SVBC_Calles_de_Rodaje", 0.00025, False),
        ("SVBC_Plataformas_Aprons", 0.00025, False),
    ]
    dz_sep = 0.00018
    results: dict[str, Any] = {}
    for oname, dz_step, disable_shadow in targets:
        ob = bpy.data.objects.get(oname)
        if ob is None or ob.type != "MESH":
            results[oname] = {"skipped": "missing"}
            continue
        orig_z, coplanar_adj, xy_adj, init_pairs = _scan_overlaps(ob, dz_sep, 0.01)
        assigned_z = dict(orig_z)
        deltas: dict[int, float] = {}
        for u in sorted(coplanar_adj, key=lambda x: -len(coplanar_adj[x])):
            if not any(abs(assigned_z[u] - assigned_z[v]) < dz_sep for v in coplanar_adj[u]):
                continue
            k = 1
            while True:
                z_cand = orig_z[u] - k * dz_step
                if all(abs(z_cand - assigned_z[w]) >= dz_sep for w in xy_adj.get(u, ())):
                    assigned_z[u] = z_cand
                    deltas[u] = z_cand - orig_z[u]
                    break
                k += 1
                assert k <= 20, f"Excedido limite de capas al desfasar {oname} poly {u}"

        max_shift_mm = max((abs(d) * 1000.0 for d in deltas.values()), default=0.0)
        assert max_shift_mm <= 2.5, f"Desfase excesivo en {oname}: {max_shift_mm:.3f} mm"

        if deltas:
            mw = ob.matrix_world
            mw_inv = mw.inverted_safe()
            rot = mw.to_3x3()
            bm = bmesh.new()
            bm.from_mesh(ob.data)
            bm.faces.ensure_lookup_table()
            orig_faces = list(bm.faces)
            uv_layers = list(bm.loops.layers.uv.values())
            to_delete: list[bmesh.types.BMFace] = []
            for p_idx, dz in sorted(deltas.items()):
                f = orig_faces[p_idx]
                local_delta = (mw_inv @ Vector((0.0, 0.0, dz))) - (mw_inv @ Vector((0.0, 0.0, 0.0)))
                if all(len(v.link_faces) == 1 for v in f.verts):
                    for v in f.verts:
                        v.co += local_delta
                else:
                    orig_nz = (rot @ f.normal).z
                    uv_snap = [[lp[uvl].uv.copy() for uvl in uv_layers] for lp in f.loops]
                    mat_idx = f.material_index
                    smooth = f.smooth
                    new_vs = [bm.verts.new(v.co + local_delta) for v in f.verts]
                    nf = bm.faces.new(new_vs)
                    nf.material_index = mat_idx
                    nf.smooth = smooth
                    for li, lp in enumerate(nf.loops):
                        for uvi, uvl in enumerate(uv_layers):
                            lp[uvl].uv = uv_snap[li][uvi]
                    nf.normal_update()
                    if orig_nz > 0.0 and (rot @ nf.normal).z < 0.0:
                        nf.normal_flip()
                    to_delete.append(f)
            if to_delete:
                bmesh.ops.delete(bm, geom=to_delete, context="FACES_ONLY")
            bm.to_mesh(ob.data)
            bm.free()
            ob.data.update()

        if disable_shadow:
            ob.visible_shadow = False

        _, _, _, rem_pairs = _scan_overlaps(ob, 0.00015, 0.02)
        assert rem_pairs == 0, f"Quedaron {rem_pairs} pares coplanares exactos en {oname}"
        results[oname] = {
            "initial_pairs": init_pairs,
            "shifted_polys": len(deltas),
            "max_shift_mm": round(max_shift_mm, 3),
            "remaining_pairs": rem_pairs,
            "visible_shadow": bool(ob.visible_shadow),
        }
    return results


def fix_v5_11_porthole_and_handrail(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Img 20 (v5_11): Ilumina cubo ojo de buey con plafon LED real en Int6_Esc_Descanso_P2 y une pasamanos."""
    fixed_lights = []
    inward_local = Vector((-1.0, 0.0, -0.15)).normalized()
    for nm, new_loc_local, sz, en, sp_deg in (
        ("Int6_OjoBuey_Luz_Bounce", (-0.26, 24.82, 6.90), 0.65, 38.0, 110.0),
        ("Int6_OjoBuey_Sup_Bounce", (-0.18, 24.82, 9.85), 0.56, 24.0, 95.0),
    ):
        lo = bpy.data.objects.get(nm)
        if lo and lo.type == "LIGHT":
            lo.data.type = "AREA"
            lo.data.shape = "DISK"
            lo.data.size = sz
            lo.data.energy = en
            lo.data.color = (0.94, 0.97, 1.0)
            if hasattr(lo.data, "spread"):
                lo.data.spread = math.radians(sp_deg)
            if lo.parent is None:
                lo.location = R @ Vector(new_loc_local)
                aim_dir = (R.to_3x3() @ inward_local).normalized()
            elif lo.parent == root:
                lo.location = new_loc_local
                aim_dir = inward_local
            else:
                lo.location = new_loc_local
                aim_dir = inward_local
            lo.rotation_euler = aim_dir.to_track_quat("-Z", "Y").to_euler()
            if hasattr(lo, "visible_camera"):
                lo.visible_camera = False
            if hasattr(lo, "visible_glossy"):
                lo.visible_glossy = False
            fixed_lights.append(nm)

    # Crear luminaria LED circular empotrada real en la cara inferior de Int6_Esc_Descanso_P2 (z=7.880)
    col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto") or bpy.context.scene.collection
    for old_nm in (
        "Int6_LED_Descanso_E_Aro_L10_6",
        "Int6_LED_Descanso_E_Foco_L10_6",
        "Int6_LED_Descanso_E_Luz_L10_6",
    ):
        old_ob = bpy.data.objects.get(old_nm)
        if old_ob is not None:
            old_dt = old_ob.data
            bpy.data.objects.remove(old_ob, do_unlink=True)
            if old_dt and old_dt.users == 0:
                if isinstance(old_dt, bpy.types.Mesh):
                    bpy.data.meshes.remove(old_dt)
                elif isinstance(old_dt, bpy.types.Light):
                    bpy.data.lights.remove(old_dt)

    mat_aro = bpy.data.materials.get("Int_Marco_Aluminio_Cartel_L10_6") or bpy.data.materials.get("Int_Pared_Blanca_Satin")
    mat_led = bpy.data.materials.get("Int_LED_Techo_Emisivo_L10_6") or bpy.data.materials.new("Int_LED_Techo_Emisivo_L10_6")
    mat_led.use_nodes = True
    bs_led = next(n for n in mat_led.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    _set_bsdf_input(bs_led, ("Base Color",), (1.0, 0.98, 0.94, 1.0))
    _set_bsdf_input(bs_led, ("Emission Color", "Emission"), (1.0, 0.97, 0.92, 1.0))
    _set_bsdf_input(bs_led, ("Emission Strength",), 7.5)

    cx_led, cy_led = -0.68, 24.65
    # Aro exterior (radius=0.145, z=7.862..7.880)
    bm_a = bmesh.new()
    bmesh.ops.create_cone(
        bm_a, cap_ends=True, cap_tris=False, segments=32,
        radius1=0.145, radius2=0.145, depth=0.018,
        matrix=Matrix.Translation((cx_led, cy_led, 7.871)),
    )
    bmesh.ops.bevel(bm_a, geom=list(bm_a.edges), offset=0.002, segments=2, affect="EDGES", clamp_overlap=True)
    me_a = bpy.data.meshes.new("Int6_LED_Descanso_E_Aro_L10_6_Mesh")
    bm_a.to_mesh(me_a)
    bm_a.free()
    if mat_aro is not None:
        me_a.materials.append(mat_aro)
    ob_a = bpy.data.objects.new("Int6_LED_Descanso_E_Aro_L10_6", me_a)
    col.objects.link(ob_a)
    ob_a.parent = root
    ob_a.matrix_parent_inverse = Matrix.Identity(4)
    ob_a.matrix_basis = Matrix.Identity(4)

    # Difusor LED circular (radius=0.115, z=7.858..7.874)
    bm_f = bmesh.new()
    bmesh.ops.create_cone(
        bm_f, cap_ends=True, cap_tris=False, segments=32,
        radius1=0.115, radius2=0.115, depth=0.016,
        matrix=Matrix.Translation((cx_led, cy_led, 7.866)),
    )
    me_f = bpy.data.meshes.new("Int6_LED_Descanso_E_Foco_L10_6_Mesh")
    bm_f.to_mesh(me_f)
    bm_f.free()
    me_f.materials.append(mat_led)
    ob_f = bpy.data.objects.new("Int6_LED_Descanso_E_Foco_L10_6", me_f)
    col.objects.link(ob_f)
    ob_f.parent = root
    ob_f.matrix_parent_inverse = Matrix.Identity(4)
    ob_f.matrix_basis = Matrix.Identity(4)

    # Luz AREA descendente bajo el difusor
    ld_e = bpy.data.lights.new("Int6_LED_Descanso_E_Luz_L10_6", type="AREA")
    ld_e.shape = "DISK"
    ld_e.size = 0.34
    ld_e.energy = 95.0
    ld_e.color = (1.0, 0.97, 0.92)
    if hasattr(ld_e, "spread"):
        ld_e.spread = math.radians(125.0)
    lo_e = bpy.data.objects.new("Int6_LED_Descanso_E_Luz_L10_6", ld_e)
    col.objects.link(lo_e)
    lo_e.parent = root
    lo_e.matrix_parent_inverse = Matrix.Identity(4)
    lo_e.location = (cx_led, cy_led, 7.845)
    lo_e.rotation_euler = (0.0, 0.0, 0.0)
    if hasattr(lo_e, "visible_camera"):
        lo_e.visible_camera = False
    if hasattr(lo_e, "visible_glossy"):
        lo_e.visible_glossy = False

    # Crear codos/uniones continuas del pasamanos Int6_Esc_Pasamanos (endpoints medidos en local)
    mat_m = bpy.data.materials.get("Int_Metal_Oscuro")
    name_join = "Int6_Esc_Pasamanos_Uniones_L10_6"
    old = bpy.data.objects.get(name_join)
    if old is not None:
        old_me = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if old_me and old_me.users == 0:
            bpy.data.meshes.remove(old_me)

    # Endpoints del pasamanos superior (z rail) e inferior (z stringer)
    top_joints = [
        (Vector((-1.260, 24.772, 6.818)), Vector((-1.260, 24.588, 6.782))),
        (Vector((-3.040, 24.602, 7.848)), Vector((-3.038, 24.758, 7.813))),
        (Vector((-1.262, 24.772, 9.117)), Vector((-1.292, 24.765, 9.118))),
    ]
    bot_joints = [
        (Vector((-1.248, 24.845, 6.708)), Vector((-1.248, 24.515, 6.677))),
        (Vector((-3.052, 24.675, 7.738)), Vector((-3.051, 24.685, 7.707))),
        (Vector((-1.249, 24.845, 9.008)), Vector((-1.225, 24.775, 9.005))),
    ]
    bm = bmesh.new()
    for p0, p1 in top_joints:
        _add_tube_segment(bm, p0, p1, 0.022, segs=12)
        _add_sphere_joint(bm, p0, 0.022)
        _add_sphere_joint(bm, p1, 0.022)
    for p0, p1 in bot_joints:
        _add_tube_segment(bm, p0, p1, 0.020, segs=12)
        _add_sphere_joint(bm, p0, 0.020)
        _add_sphere_joint(bm, p1, 0.020)
    me = bpy.data.meshes.new(f"{name_join}_Mesh")
    bm.to_mesh(me)
    bm.free()
    if mat_m is not None:
        me.materials.append(mat_m)
    ob_j = bpy.data.objects.new(name_join, me)
    col.objects.link(ob_j)
    ob_j.parent = root
    ob_j.matrix_parent_inverse = Matrix.Identity(4)
    ob_j.matrix_basis = Matrix.Identity(4)
    return {
        "fixed_lights": fixed_lights,
        "added_ceiling_led": "Int6_LED_Descanso_E_Luz_L10_6",
        "handrail_joints": name_join,
    }


def fix_v6_1_instructor_monitor_support(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Img 21 (v6_1): Corrige placas VESA rotadas 90 deg, mantiene brazo conectado al poste y aparta lampara."""
    hidden_stubs = []
    for nm in ("M5_Int_Inst_Mon1_07", "M5_Int_Inst_Mon2_07"):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True
            hidden_stubs.append(nm)

    def _bbox_center_local(ob: bpy.types.Object) -> Vector:
        b = _local_bbox(ob, R_inv)
        return Vector((0.5 * (b[0] + b[1]), 0.5 * (b[2] + b[3]), 0.5 * (b[4] + b[5])))

    def _apply_local_xform(ob: bpy.types.Object, M_local: Matrix) -> None:
        mw = ob.matrix_world.copy()
        ob.matrix_world = R @ M_local @ R_inv @ mw

    # 1. Trasladar DualArmBK_04..17 juntos (dz=-0.083, dy=+0.028) para seguir sujetos al poste vertical 01
    #    y despejar la parte trasera de ambos monitores
    arm_shift_local = Vector((0.0, 0.028, -0.083))
    M_arm = Matrix.Translation(arm_shift_local)
    moved_arms = 0
    for idx in range(4, 18):
        ao = bpy.data.objects.get(f"M5_Int_Inst_DualArmBK_{idx:02d}")
        if ao is not None:
            _apply_local_xform(ao, M_arm)
            moved_arms += 1
    bpy.context.view_layer.update()

    z_axis = Vector((0.0, 0.0, 1.0))

    def _align_vesa_and_link(
        mon_name: str,
        plate_idx: int,
        knuckle_idx: int,
        arm_idxs: tuple[int, int],
        wrist_idx: int,
        elbow_idx: int,
        rot_deg_z: float,
    ) -> dict[str, Any]:
        mon = bpy.data.objects.get(mon_name)
        plate = bpy.data.objects.get(f"M5_Int_Inst_DualArmBK_{plate_idx:02d}")
        knuckle = bpy.data.objects.get(f"M5_Int_Inst_DualArmBK_{knuckle_idx:02d}")
        wrist = bpy.data.objects.get(f"M5_Int_Inst_DualArmBK_{wrist_idx:02d}")
        elbow = bpy.data.objects.get(f"M5_Int_Inst_DualArmBK_{elbow_idx:02d}")
        if not (mon and plate and knuckle):
            return {"skipped": mon_name}

        # Medir por raycast la cara trasera exacta en el centro del monitor
        bm = _local_bbox(mon, R_inv)
        cx_mon = 0.5 * (bm[0] + bm[1])
        cz_mon = 9.148
        deps = bpy.context.evaluated_depsgraph_get()
        hit_m, loc_m, _nm, _im, ob_m, _mm = bpy.context.scene.ray_cast(
            deps, R @ Vector((cx_mon, bm[3] + 0.30, cz_mon)), (R.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized(), distance=0.80
        )
        y_rear_surface = (R_inv @ loc_m).y if (hit_m and ob_m and ob_m.name.startswith(mon_name[:16])) else bm[3]

        # Rotar placa VESA + rotula 90 deg (+/- yaw monitor) sobre el centro de la placa
        piv = _bbox_center_local(plate)
        M_rot = Matrix.Translation(piv) @ Matrix.Rotation(math.radians(rot_deg_z), 4, z_axis) @ Matrix.Translation(-piv)
        _apply_local_xform(plate, M_rot)
        _apply_local_xform(knuckle, M_rot)
        bpy.context.view_layer.update()

        # Asentar placa plana detras de la cara trasera real (sin penetrar ni flotar)
        bp = _local_bbox(plate, R_inv)
        tx = cx_mon - 0.5 * (bp[0] + bp[1])
        ty = (y_rear_surface + 0.002) - bp[2]
        tz = cz_mon - 0.5 * (bp[4] + bp[5])
        M_snap = Matrix.Translation(Vector((tx, ty, tz)))
        _apply_local_xform(plate, M_snap)
        _apply_local_xform(knuckle, M_snap)
        bpy.context.view_layer.update()

        # Reconectar antebrazo (arm_idxs + wrist) desde codo (elbow) hasta parte trasera de knuckle
        link_info = {}
        if wrist and elbow:
            p_elbow = _bbox_center_local(elbow)
            p_wrist_old = _bbox_center_local(wrist)
            bk = _local_bbox(knuckle, R_inv)
            p_wrist_new = Vector((0.5 * (bk[0] + bk[1]), bk[3], 0.5 * (bk[4] + bk[5])))
            v_old = p_wrist_old - p_elbow
            v_new = p_wrist_new - p_elbow
            if v_old.length > 1e-4 and v_new.length > 1e-4:
                q_diff = v_old.normalized().rotation_difference(v_new.normalized())
                s_fac = v_new.length / v_old.length
                M_link = (
                    Matrix.Translation(p_elbow)
                    @ q_diff.to_matrix().to_4x4()
                    @ Matrix.Scale(s_fac, 4)
                    @ Matrix.Translation(-p_elbow)
                )
                for aidx in arm_idxs:
                    ao = bpy.data.objects.get(f"M5_Int_Inst_DualArmBK_{aidx:02d}")
                    if ao is not None:
                        _apply_local_xform(ao, M_link)
                _apply_local_xform(wrist, Matrix.Translation(p_wrist_new - p_wrist_old))
                bpy.context.view_layer.update()
                link_info = {"scale": round(s_fac, 3), "wrist_new": [round(v, 4) for v in p_wrist_new]}

        bp_fin = _local_bbox(plate, R_inv)
        return {
            "plate_bbox_after": [round(v, 4) for v in bp_fin],
            "y_rear_surface": round(y_rear_surface, 4),
            "clearance_y": round(bp_fin[2] - y_rear_surface, 4),
            "link": link_info,
        }

    # Right (Mon2, yaw=-6): flat face was +X -> rotate -96 deg so flat face points -Y toward Mon2 back
    res_r = _align_vesa_and_link("M5_Int_Inst_Mon2_02", 11, 12, (7, 8), 9, 6, -96.0)
    # Left (Mon1, yaw=+6): flat face was -X -> rotate +96 deg so flat face points -Y toward Mon1 back
    res_l = _align_vesa_and_link("M5_Int_Inst_Mon1_02", 16, 17, (13, 14), 15, 10, 96.0)

    # Desplazar la lampara articulada ~0.16 m en +X local para despejar completamente el borde de Mon2
    lamp_objs = [o for o in bpy.data.objects if o.name.startswith("M5_Int_Inst_LampBK_")]
    lamp_shift_local = Vector((0.16, 0.02, 0.0))
    clamp = bpy.data.objects.get("M5_Int_Inst_LampBK_04")
    lamp_moved = False
    if clamp and _local_bbox(clamp, R_inv)[0] < -2.78:
        lw = R.to_3x3() @ lamp_shift_local
        for lo in lamp_objs:
            if lo.parent is None:
                lo.location += lw
            else:
                lo.matrix_world.translation = lo.matrix_world.translation + lw
        lamp_moved = True

    return {
        "hidden_stubs": hidden_stubs,
        "moved_arms_04_17": moved_arms,
        "arm_shift_local": [round(v, 3) for v in arm_shift_local],
        "right_mon2_vesa": res_r,
        "left_mon1_vesa": res_l,
        "lamp_moved": lamp_moved,
        "lamp_count": len(lamp_objs),
    }


def fix_v5_6_ceiling_hole(root: bpy.types.Object) -> dict[str, Any]:
    """Img 22 (v5_6): Sella el hueco de cielo sobre las puertas de vidrio en PB_02B_Techos_LED."""
    col = bpy.data.collections.get("PB_02B_Techos_LED") or bpy.context.scene.collection
    mat_ceil = bpy.data.materials.get("Int_Techo_Blanco_Mate") or bpy.data.materials.get("PB_Techo_Modular_Blanco")
    mat_wall = bpy.data.materials.get("Int_Pared_Blanca_Satin") or bpy.data.materials.get("PB_Pared_Blanca_Renovada")
    # Sellar tapa superior sobre PB_PP_Techo_Z2 (z=2.802) hasta techo Mesh_1056 (z=3.16)
    _get_or_create_box("PB_02B_Techo_Sello_v5_6_L10_6", 5.50, 12.10, 9.20, 18.20, 3.06, 3.24, mat_ceil, col, root)
    # Faja/dintel vertical en x=11.86 que cierra el salto entre 2.75 y 3.24
    _get_or_create_box("PB_02B_Dintel_Salto_v5_6_L10_6", 11.78, 11.95, 9.20, 18.20, 2.76, 3.24, mat_wall, col, root)
    # Cierre sur y norte sobre el marco de la puerta
    _get_or_create_box("PB_02B_Faja_Norte_v5_6_L10_6", 5.50, 12.10, 17.85, 18.10, 2.76, 3.24, mat_wall, col, root)
    _get_or_create_box("PB_02B_Faja_Sur_v5_6_L10_6", 5.50, 12.10, 9.35, 9.55, 2.76, 3.24, mat_wall, col, root)
    return {"created": 4, "collection": col.name}


def fix_v5_1_corridor_end_led(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """v5_1: Oculta Mesh_1066 cortado por el muro del fondo (x=28.865) y cierra cenefa LED dentro del pasillo."""
    m1066 = bpy.data.objects.get("Mesh_1066")
    mesh_1066_hidden = False
    if m1066 is not None:
        m1066.hide_viewport = True
        m1066.hide_render = True
        mesh_1066_hidden = True

    for nm in ("Mesh_1057", "Mesh_1058"):
        ob = bpy.data.objects.get(nm)
        if ob is not None and ob.type == "MESH" and ob.data is not None:
            if ob.data.users > 1:
                ob.data = ob.data.copy()
            mw = ob.matrix_world.copy()
            mw_inv = mw.inverted_safe()
            mod = False
            for v in ob.data.vertices:
                pl = R_inv @ (mw @ v.co)
                if pl.x > 28.80:
                    pl.x = 28.790
                    v.co = mw_inv @ (R @ pl)
                    mod = True
            if mod:
                ob.data.update()

    m1060 = bpy.data.objects.get("Mesh_1060")
    if m1060 is not None and m1060.type == "MESH" and m1060.data is not None:
        if m1060.data.users > 1:
            m1060.data = m1060.data.copy()
        bb_0 = _local_bbox(m1060, R_inv)
        dx = 28.765 - 0.5 * (bb_0[0] + bb_0[1])
        mw = m1060.matrix_world.copy()
        mw_inv = mw.inverted_safe()
        for v in m1060.data.vertices:
            pl = R_inv @ (mw @ v.co)
            pl.x += dx
            if pl.y < 15.105:
                pl.y = 15.105
            elif pl.y > 17.775:
                pl.y = 17.775
            v.co = mw_inv @ (R @ pl)
        m1060.data.update()

    bpy.context.view_layer.update()
    bboxes: dict[str, list[float]] = {}
    all_inside = True
    for nm in ("Mesh_1057", "Mesh_1058", "Mesh_1060"):
        ob = bpy.data.objects.get(nm)
        if ob is None:
            all_inside = False
            continue
        bb = [round(c, 4) for c in _local_bbox(ob, R_inv)]
        bboxes[nm] = bb
        if bb[1] > 28.795:
            all_inside = False
    return {
        "mesh_1066_hidden": mesh_1066_hidden,
        "bboxes": bboxes,
        "all_inside_corridor": all_inside,
    }


def fix_v5_1_corridor_structure_photogrammetric(
    root: bpy.types.Object, R: Matrix, R_inv: Matrix
) -> dict[str, Any]:
    """v5_1: Reconstruye estructura real de Segundo Pasillo Principal (viga + S1/S2 + N2)."""
    mat_wall = bpy.data.materials.get("Pared_Pintura_Blanca_Cepillada.002")
    mat_base = bpy.data.materials.get("Material_40")
    mat_led = bpy.data.materials.get("Material_56")
    col_wall = bpy.data.collections.get("PB_Ala_Este_02B_Integrada") or bpy.context.scene.collection

    m1057 = bpy.data.objects.get("Mesh_1057")
    m1058 = bpy.data.objects.get("Mesh_1058")
    col_led = (
        m1057.users_collection[0]
        if (m1057 is not None and m1057.users_collection)
        else (bpy.data.collections.get("PB_02B_Techos_LED") or col_wall)
    )

    # Eliminar posibles piezas separadas previas antes de crear el portico monolitico en L
    for old_nm in (
        "PB_Pasillo2_Columna_S1_L10_6",
        "PB_Pasillo2_Viga_Transversal_L10_6",
        "PB_Pasillo2_Portico_Viga_S1_L10_6",
    ):
        old_ob = bpy.data.objects.get(old_nm)
        if old_ob is not None:
            old_me = old_ob.data if old_ob.type == "MESH" else None
            bpy.data.objects.remove(old_ob, do_unlink=True)
            if old_me is not None and old_me.users == 0:
                bpy.data.meshes.remove(old_me)

    # Portico monolitico en L (Columna S1 0.30x0.175 m + Viga Transversal 0.30 m) sin caras internas coplanares
    bm_l = bmesh.new()
    l_pts = [
        (16.700, 15.015, 0.000),
        (16.700, 15.190, 0.000),
        (16.700, 15.190, 2.620),
        (16.700, 17.865, 2.620),
        (16.700, 17.865, 3.060),
        (16.700, 15.015, 3.060),
    ]
    l_face = bm_l.faces.new([bm_l.verts.new(p) for p in l_pts])
    ext = bmesh.ops.extrude_face_region(bm_l, geom=[l_face])
    ext_verts = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm_l, verts=ext_verts, vec=(0.300, 0.0, 0.0))
    bmesh.ops.recalc_face_normals(bm_l, faces=bm_l.faces)
    _finalize_bm_obj("PB_Pasillo2_Portico_Viga_S1_L10_6", bm_l, mat_wall, col_wall, root, bevel_m=0.0, uv_scale_m=1.0)

    struct_specs = [
        ("PB_Pasillo2_Columna_S1_Rodapie_L10_6", 16.694, 17.006, 15.015, 15.196, 0.000, 0.090, mat_base),
        ("PB_Pasillo2_Columna_S2_L10_6", 18.715, 19.015, 15.015, 15.190, 0.000, 3.060, mat_wall),
        ("PB_Pasillo2_Columna_S2_Rodapie_L10_6", 18.709, 19.021, 15.015, 15.196, 0.000, 0.090, mat_base),
        ("PB_Pasillo2_Pilastra_N2_L10_6", 18.565, 18.865, 17.765, 17.865, 0.000, 3.060, mat_wall),
        ("PB_Pasillo2_Pilastra_N2_Rodapie_L10_6", 18.559, 18.871, 17.759, 17.865, 0.000, 0.090, mat_base),
    ]
    created_struct = ["PB_Pasillo2_Portico_Viga_S1_L10_6"]
    for nm, x0, x1, y0, y1, z0, z1, mat in struct_specs:
        _get_or_create_box(nm, x0, x1, y0, y1, z0, z1, mat, col_wall, root, uv_scale_m=1.0)
        created_struct.append(nm)

    # Ocultar tiras continuas originales y reemplazar por 6 tramos limpios separados 2 cm de viga/columnas
    hidden_orig_leds = []
    for nm, ob in (("Mesh_1057", m1057), ("Mesh_1058", m1058)):
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True
            hidden_orig_leds.append(nm)

    led_specs = [
        ("PB_Pasillo2_LED_S1_L10_6", 11.960, 16.680, 15.055, 15.105, 3.035, 3.055),
        ("PB_Pasillo2_LED_S2_L10_6", 17.020, 18.695, 15.055, 15.105, 3.035, 3.055),
        ("PB_Pasillo2_LED_S3_L10_6", 19.035, 28.790, 15.055, 15.105, 3.035, 3.055),
        ("PB_Pasillo2_LED_N1_L10_6", 11.960, 16.680, 17.775, 17.825, 3.035, 3.055),
        ("PB_Pasillo2_LED_N2_L10_6", 17.020, 18.545, 17.775, 17.825, 3.035, 3.055),
        ("PB_Pasillo2_LED_N3_L10_6", 18.885, 28.790, 17.775, 17.825, 3.035, 3.055),
    ]
    created_leds = []
    for nm, x0, x1, y0, y1, z0, z1 in led_specs:
        _get_or_create_box(nm, x0, x1, y0, y1, z0, z1, mat_led, col_led, root, uv_scale_m=1.0)
        created_leds.append(nm)

    bpy.context.view_layer.update()
    beam_x0, beam_x1 = 16.700, 17.000
    panel_checks: dict[str, dict[str, Any]] = {}
    all_panels_clear = True
    for pnm in ("Mesh_1062", "Mesh_1063"):
        pob = bpy.data.objects.get(pnm)
        if pob is None:
            panel_checks[pnm] = {"present": False}
            continue
        bb = _local_bbox(pob, R_inv)
        clear = (bb[1] <= beam_x0) or (bb[0] >= beam_x1)
        if not clear:
            all_panels_clear = False
        panel_checks[pnm] = {"present": True, "x_range": [round(bb[0], 3), round(bb[1], 3)], "clear_of_beam": clear}

    return {
        "structure_created": created_struct,
        "hidden_orig_leds": hidden_orig_leds,
        "led_segments_created": created_leds,
        "led_collection": col_led.name,
        "column_section_s1_s2_m": [0.300, 0.175],
        "column_section_n2_m": [0.300, 0.100],
        "clear_width_axis_A_m": 2.675,
        "clear_width_axis_B_m": 2.575,
        "clear_height_under_beam_m": 2.62,
        "panel_checks": panel_checks,
        "all_panels_clear": all_panels_clear,
    }


def fix_v5_1_north_hallway_ceiling(
    root: bpy.types.Object, R: Matrix, R_inv: Matrix
) -> dict[str, Any]:
    """v5_1/v5_5: Sella techo interior faltante sobre Pasillo Transversal Norte (Mesh_22 + Mesh_23)."""
    col_ceil = bpy.data.collections.get("PB_02B_Techos_LED") or bpy.context.scene.collection
    mat_ceil = bpy.data.materials.get("Material_52") or bpy.data.materials.get("Int_Techo_Blanco_Mate")
    mat_panel = bpy.data.materials.get("Material_57")

    slab_specs = [
        ("PB_02B_Techo_PasilloNorte_L10_6", 18.940, 20.940, 17.940, 26.940, 3.060, 3.160),
        ("PB_02B_Techo_PasilloNorte_FranjaE_L10_6", 20.940, 25.440, 25.940, 26.940, 3.060, 3.160),
        ("PB_02B_Techo_PasilloNorte_SelloSup_L10_6", 18.860, 21.020, 17.860, 27.020, 3.165, 3.240),
        ("PB_02B_Techo_PasilloNorte_FranjaE_SelloSup_L10_6", 20.900, 25.500, 25.860, 27.020, 3.165, 3.240),
    ]
    created_slabs: list[str] = []
    for nm, x0, x1, y0, y1, z0, z1 in slab_specs:
        _get_or_create_box(nm, x0, x1, y0, y1, z0, z1, mat_ceil, col_ceil, root, uv_scale_m=1.0)
        created_slabs.append(nm)

    panel_specs = [
        ("PB_02B_LED_PasilloNorte_01_L10_6", 19.650, 20.230, 19.600, 20.180, 3.035, 3.055),
        ("PB_02B_LED_PasilloNorte_02_L10_6", 19.650, 20.230, 23.600, 24.180, 3.035, 3.055),
    ]
    created_panels: list[str] = []
    for nm, x0, x1, y0, y1, z0, z1 in panel_specs:
        _get_or_create_box(nm, x0, x1, y0, y1, z0, z1, mat_panel, col_ceil, root, uv_scale_m=1.0)
        created_panels.append(nm)

    light_specs = [
        ("PB_02B_Luz_PasilloNorte_01_L10_6", (19.940, 19.890, 2.960)),
        ("PB_02B_Luz_PasilloNorte_02_L10_6", (19.940, 23.890, 2.960)),
    ]
    created_lights: list[str] = []
    for nm, loc_l in light_specs:
        old_ob = bpy.data.objects.get(nm)
        if old_ob is not None:
            old_ld = old_ob.data if old_ob.type == "LIGHT" else None
            bpy.data.objects.remove(old_ob, do_unlink=True)
            if old_ld is not None and old_ld.users == 0:
                bpy.data.lights.remove(old_ld)
        ld = bpy.data.lights.new(nm, type="AREA")
        ld.shape = "SQUARE"
        ld.size = 0.70
        ld.energy = 45.0
        ld.color = (1.0, 0.98, 0.94)
        lo = bpy.data.objects.new(nm, ld)
        col_ceil.objects.link(lo)
        lo.parent = root
        lo.matrix_parent_inverse = Matrix.Identity(4)
        lo.location = Vector(loc_l)
        created_lights.append(nm)

    # Verificar por raycast +Z desde z=1.50 (21 puntos Mesh_22 + 5 puntos Mesh_23)
    saved_vl = bpy.context.window.view_layer if bpy.context.window else None
    vl_changed = False
    ok_count = 0
    bad_hits: list[dict[str, Any]] = []
    try:
        target_vl = bpy.data.scenes[0].view_layers.get("VL_Interior_PB_Ala_Este")
        if target_vl is not None and bpy.context.window is not None and saved_vl != target_vl:
            bpy.context.window.view_layer = target_vl
            vl_changed = True
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        up_w = (R.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        pts_check: list[tuple[float, float]] = [
            (px, py)
            for px in (19.2, 19.9, 20.6)
            for py in (18.2, 19.5, 21.0, 22.5, 24.0, 25.5, 26.8)
        ] + [(px, 26.4) for px in (21.5, 22.5, 23.5, 24.5, 25.0)]
        for px, py in pts_check:
            o = R @ Vector((px, py, 1.50))
            hit, loc, _n, _fi, ob_h, _m = bpy.context.scene.ray_cast(deps, o, up_w, distance=10.0)
            lz = round((R_inv @ loc).z, 3) if hit else None
            if hit and lz is not None and lz <= 3.165:
                ok_count += 1
            else:
                bad_hits.append({"x": px, "y": py, "hit": ob_h.name if hit and ob_h else None, "z": lz})
    finally:
        if vl_changed and saved_vl is not None and bpy.context.window is not None:
            bpy.context.window.view_layer = saved_vl
        bpy.context.view_layer.update()

    return {
        "created_slabs": created_slabs,
        "created_panels": created_panels,
        "created_lights": created_lights,
        "upward_ray_ok": f"{ok_count}/26",
        "open_sky_after": len(bad_hits),
        "bad_hits": bad_hits,
    }


def _build_clear_arch_glass_mat(name: str) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (640, 0)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-360, 140)
    lw.inputs["Blend"].default_value = 0.25
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = (-160, 140)
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = 0.04
    mr.inputs["To Max"].default_value = 0.24
    nt.links.new(lw.outputs["Fresnel"], mr.inputs["Value"])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.location = (-120, -40)
    tr.inputs["Color"].default_value = (0.94, 0.97, 0.98, 1.0)
    gl = nt.nodes.new("ShaderNodeBsdfGlossy")
    gl.location = (-120, -220)
    gl.inputs["Color"].default_value = (0.92, 0.96, 1.0, 1.0)
    gl.inputs["Roughness"].default_value = 0.02
    mix_v = nt.nodes.new("ShaderNodeMixShader")
    mix_v.location = (180, -40)
    nt.links.new(mr.outputs["Result"], mix_v.inputs[0])
    nt.links.new(tr.outputs["BSDF"], mix_v.inputs[1])
    nt.links.new(gl.outputs["BSDF"], mix_v.inputs[2])
    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (160, 220)
    tr_s = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_s.location = (180, -240)
    tr_s.inputs["Color"].default_value = (0.98, 0.99, 1.0, 1.0)
    mix_o = nt.nodes.new("ShaderNodeMixShader")
    mix_o.location = (420, 0)
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_o.inputs[0])
    nt.links.new(mix_v.outputs["Shader"], mix_o.inputs[1])
    nt.links.new(tr_s.outputs["BSDF"], mix_o.inputs[2])
    nt.links.new(mix_o.outputs["Shader"], out.inputs["Surface"])
    return mat


def _append_box_bm(
    bm: bmesh.types.BMesh,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
) -> None:
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
    bmesh.ops.create_cube(
        bm,
        size=1.0,
        matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0)),
    )


def _finalize_bm_obj(
    name: str,
    bm: bmesh.types.BMesh,
    mat: bpy.types.Material | None,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
    *,
    bevel_m: float = 0.0,
    uv_scale_m: float = 1.0,
    smooth: bool = False,
) -> bpy.types.Object:
    old = bpy.data.objects.get(name)
    if old is not None:
        old_me = old.data if old.type == "MESH" else None
        bpy.data.objects.remove(old, do_unlink=True)
        if old_me is not None and old_me.users == 0:
            bpy.data.meshes.remove(old_me)
    if bevel_m > 0.0 and len(bm.edges) > 0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel_m,
            segments=1,
            affect="EDGES",
            clamp_overlap=True,
        )
    bm.normal_update()
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(n.z) >= 0.7:
                lp[uv_layer].uv = (co.x / uv_scale_m, co.y / uv_scale_m)
            elif abs(n.x) >= 0.7:
                lp[uv_layer].uv = (co.y / uv_scale_m, co.z / uv_scale_m)
            else:
                lp[uv_layer].uv = (co.x / uv_scale_m, co.z / uv_scale_m)
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    if smooth:
        for poly in me.polygons:
            poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = parent
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Identity(4)
    return ob


def fix_v5_1_kilo_door_realista(
    root: bpy.types.Object, R: Matrix, R_inv: Matrix
) -> dict[str, Any]:
    """v5_1/v5_4: Remodela puerta y portal de Taller Kilo segun Banco de Fotos/17. Aula Eco/62..66.png."""
    old_portal_names = (
        "Mesh_732", "Mesh_733", "Mesh_737", "Mesh_738", "Mesh_739",
        "Mesh_740", "Mesh_741", "Mesh_742", "Mesh_743", "Mesh_744", "Mesh_745",
    )
    hidden_portal = []
    for nm in old_portal_names:
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            ob.hide_viewport = True
            ob.hide_render = True
            hidden_portal.append(nm)

    # Materiales dedicados
    mat_alu = bpy.data.materials.get("PB_Kilo_Aluminio_Negro_L10_6") or bpy.data.materials.new("PB_Kilo_Aluminio_Negro_L10_6")
    mat_alu.use_nodes = True
    bs_alu = next(n for n in mat_alu.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    _set_bsdf_input(bs_alu, ("Base Color",), (0.018, 0.019, 0.022, 1.0))
    _set_bsdf_input(bs_alu, ("Metallic",), 0.86)
    _set_bsdf_input(bs_alu, ("Roughness",), 0.30)

    mat_handle = bpy.data.materials.get("PB_Kilo_Tirador_Negro_L10_6") or bpy.data.materials.new("PB_Kilo_Tirador_Negro_L10_6")
    mat_handle.use_nodes = True
    bs_hdl = next(n for n in mat_handle.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    _set_bsdf_input(bs_hdl, ("Base Color",), (0.028, 0.030, 0.034, 1.0))
    _set_bsdf_input(bs_hdl, ("Metallic",), 0.92)
    _set_bsdf_input(bs_hdl, ("Roughness",), 0.22)

    mat_steel = bpy.data.materials.get("PB_Acero_Inox_Cepillado")
    if mat_steel is None:
        mat_steel = bpy.data.materials.new("PB_Acero_Inox_Cepillado")
        mat_steel.use_nodes = True
        bs_st = next(n for n in mat_steel.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        _set_bsdf_input(bs_st, ("Base Color",), (0.76, 0.78, 0.80, 1.0))
        _set_bsdf_input(bs_st, ("Metallic",), 0.96)
        _set_bsdf_input(bs_st, ("Roughness",), 0.22)

    mat_glass = bpy.data.materials.get("Puerta_BK_Vidrio_Claro") or _build_clear_arch_glass_mat("Puerta_BK_Vidrio_Claro")

    col_portal = bpy.data.collections.get("PB_Ala_Este_02B_Integrada") or bpy.context.scene.collection

    # 1. Marco perimetral negro continuo (x=26.440..28.840, z=0.000..2.350) + paño fijo unico
    bm_frame = bmesh.new()
    # Cabezal superior
    _append_box_bm(bm_frame, 26.440, 28.840, 17.858, 18.022, 2.295, 2.350)
    # Jamba oeste
    _append_box_bm(bm_frame, 26.440, 26.495, 17.858, 18.022, 0.000, 2.295)
    # Parteluz central robusto (7.0 cm)
    _append_box_bm(bm_frame, 27.545, 27.615, 17.858, 18.022, 0.000, 2.295)
    # Jamba este
    _append_box_bm(bm_frame, 28.785, 28.840, 17.858, 18.022, 0.000, 2.295)
    # Perfil inferior SOLO bajo vidrio fijo
    _append_box_bm(bm_frame, 27.615, 28.785, 17.865, 18.015, 0.000, 0.055)
    # Galce / tope de batiente lado pasillo (1.6 x 1.8 cm, 0.5 mm libre frente a hoja cerrada)
    _append_box_bm(bm_frame, 26.495, 26.511, 17.899, 17.917, 0.000, 2.295)
    _append_box_bm(bm_frame, 27.529, 27.545, 17.899, 17.917, 0.000, 2.295)
    _append_box_bm(bm_frame, 26.511, 27.529, 17.899, 17.917, 2.279, 2.295)
    # Junquillos perimetrales del paño fijo (1.4 x 2.0 cm en ambas caras)
    for y0, y1 in ((17.914, 17.934), (17.946, 17.966)):
        _append_box_bm(bm_frame, 27.615, 28.785, y0, y1, 0.055, 0.069)
        _append_box_bm(bm_frame, 27.615, 28.785, y0, y1, 2.281, 2.295)
        _append_box_bm(bm_frame, 27.615, 27.629, y0, y1, 0.069, 2.281)
        _append_box_bm(bm_frame, 28.771, 28.785, y0, y1, 0.069, 2.281)
    _finalize_bm_obj("PB_Kilo_Portal_Marco_L10_6", bm_frame, mat_alu, col_portal, root, bevel_m=0.0015)

    bm_fix_g = bmesh.new()
    _append_box_bm(bm_fix_g, 27.615, 28.785, 17.934, 17.946, 0.055, 2.295)
    _finalize_bm_obj("PB_Kilo_Portal_VidrioFijo_L10_6", bm_fix_g, mat_glass, col_portal, root)

    # 2. Pivote Puerta_w_kilo_s_0 movido al vano real (x=26.498, y=17.940, z=0.000)
    piv = bpy.data.objects.get("Puerta_w_kilo_s_0")
    if piv is None:
        piv = bpy.data.objects.new("Puerta_w_kilo_s_0", None)
        piv.empty_display_type = "ARROWS"
        piv.empty_display_size = 0.25
        col_portal.objects.link(piv)
    col_piv = piv.users_collection[0] if piv.users_collection else col_portal

    # Eliminar todos los hijos antiguos (Puerta_w_kilo_s_0_*)
    removed_old_children = 0
    for ob in list(bpy.data.objects):
        if ob.parent == piv or ob.name.startswith("Puerta_w_kilo_s_0_"):
            me = ob.data if ob.type == "MESH" else None
            bpy.data.objects.remove(ob, do_unlink=True)
            if me is not None and me.users == 0:
                bpy.data.meshes.remove(me)
            removed_old_children += 1

    piv.parent = root
    piv.matrix_parent_inverse = Matrix.Identity(4)
    piv.location = Vector((26.498, 17.940, 0.000))
    piv.rotation_euler = (0.0, 0.0, 0.0)
    piv.scale = (1.0, 1.0, 1.0)
    piv["bk_orig_w"] = 1.040
    piv["bk_orig_h"] = 2.285
    piv["bk_orig_category"] = "black_alu_glass"
    bpy.context.view_layer.update()

    # 3. Hoja batiente realista en espacio local de piv (u=X+, v=Y+)
    # 3a. Bastidor + celosia inferior 18 lamas + junquillos + 3 bisagras
    bm_leaf = bmesh.new()
    # Largueros verticales
    _append_box_bm(bm_leaf, 0.000, 0.095, -0.0225, 0.0225, 0.005, 2.290)
    _append_box_bm(bm_leaf, 0.945, 1.040, -0.0225, 0.0225, 0.005, 2.290)
    # Cabezal, travesaño medio solido, zocalo inferior
    _append_box_bm(bm_leaf, 0.095, 0.945, -0.0225, 0.0225, 2.185, 2.290)
    _append_box_bm(bm_leaf, 0.095, 0.945, -0.0225, 0.0225, 0.490, 0.640)
    _append_box_bm(bm_leaf, 0.095, 0.945, -0.0225, 0.0225, 0.005, 0.115)
    # Marco perimetral de celosia (2.0 cm)
    _append_box_bm(bm_leaf, 0.095, 0.945, -0.021, 0.021, 0.115, 0.135)
    _append_box_bm(bm_leaf, 0.095, 0.945, -0.021, 0.021, 0.470, 0.490)
    _append_box_bm(bm_leaf, 0.095, 0.115, -0.021, 0.021, 0.135, 0.470)
    _append_box_bm(bm_leaf, 0.925, 0.945, -0.021, 0.021, 0.135, 0.470)
    # Respaldo solido interior de celosia
    _append_box_bm(bm_leaf, 0.095, 0.945, 0.006, 0.018, 0.115, 0.490)
    # 18 lamas verticales negras en cara pasillo
    louver_slats = 18
    u_start, u_end = 0.125, 0.915
    for i in range(louver_slats):
        uc = u_start + (u_end - u_start) * (i / (louver_slats - 1))
        _append_box_bm(bm_leaf, uc - 0.0025, uc + 0.0025, -0.017, 0.005, 0.135, 0.470)
    # Junquillos vidrio superior (1.4 x 1.6 cm en ambas caras)
    for v0, v1 in ((-0.022, -0.006), (0.006, 0.022)):
        _append_box_bm(bm_leaf, 0.095, 0.945, v0, v1, 0.640, 0.654)
        _append_box_bm(bm_leaf, 0.095, 0.945, v0, v1, 2.171, 2.185)
        _append_box_bm(bm_leaf, 0.095, 0.109, v0, v1, 0.654, 2.171)
        _append_box_bm(bm_leaf, 0.931, 0.945, v0, v1, 0.654, 2.171)
    # 3 bisagras cilindricas negras
    for hz in (0.250, 1.150, 2.050):
        bmesh.ops.create_cone(
            bm_leaf,
            cap_ends=True,
            cap_tris=False,
            segments=16,
            radius1=0.007,
            radius2=0.007,
            depth=0.100,
            matrix=Matrix.Translation((-0.004, 0.024, hz)),
        )
    _finalize_bm_obj("Puerta_w_kilo_s_0_Bastidor_L10_6", bm_leaf, mat_alu, col_piv, piv, bevel_m=0.001)

    # 3b. Vidrio superior claro
    bm_door_g = bmesh.new()
    _append_box_bm(bm_door_g, 0.095, 0.945, -0.006, 0.006, 0.640, 2.185)
    _finalize_bm_obj("Puerta_w_kilo_s_0_Vidrio_L10_6", bm_door_g, mat_glass, col_piv, piv)

    # 3c. Tiradores rectangulares tipo asa C back-to-back
    bm_hdl = bmesh.new()
    for sgn in (-1.0, 1.0):
        def _vr(a: float, b: float) -> tuple[float, float]:
            va, vb = sgn * a, sgn * b
            return (min(va, vb), max(va, vb))
        vy0, vy1 = _vr(0.0565, 0.0705)
        _append_box_bm(bm_hdl, 0.983, 1.001, vy0, vy1, 0.960, 1.220)
        ly0, ly1 = _vr(0.0255, 0.0565)
        _append_box_bm(bm_hdl, 0.983, 1.001, ly0, ly1, 1.202, 1.220)
        _append_box_bm(bm_hdl, 0.983, 1.001, ly0, ly1, 0.960, 0.978)
        py0, py1 = _vr(0.0225, 0.0255)
        _append_box_bm(bm_hdl, 0.980, 1.004, py0, py1, 1.198, 1.224)
        _append_box_bm(bm_hdl, 0.980, 1.004, py0, py1, 0.956, 0.982)
    _finalize_bm_obj("Puerta_w_kilo_s_0_Tiradores_L10_6", bm_hdl, mat_handle, col_piv, piv, bevel_m=0.001)

    # 3d. Cerradura de embutir con frente inox, pestillo y bocallaves euro-perfil
    bm_lck = bmesh.new()
    _append_box_bm(bm_lck, 1.039, 1.043, -0.011, 0.011, 0.800, 0.980)
    _append_box_bm(bm_lck, 1.043, 1.053, -0.006, 0.006, 0.895, 0.922)
    _append_box_bm(bm_lck, 0.983, 1.001, -0.026, -0.0225, 0.858, 0.892)
    _append_box_bm(bm_lck, 0.983, 1.001, 0.0225, 0.026, 0.858, 0.892)
    _finalize_bm_obj("Puerta_w_kilo_s_0_Cerradura_L10_6", bm_lck, mat_steel, col_piv, piv, bevel_m=0.0005)

    # 4. Desplazar mesa de trabajo central + 11 accesorios/taburetes +0.680 m en +X local
    #    para despejar totalmente la trayectoria de la puerta de Taller Kilo (x <= 27.545)
    #    manteniendo ~30 cm de holgura respecto a los estantes Este (x = 29.869).
    table_group_names = (
        "Taller_Mesa_Central",
        "Taller_Taburete_01",
        "Taller_Taburete_02",
        "Taller_Taburete_03",
        "Taller_Taburete_04",
        "Taller_Turbina_Cuna",
        "Taller_Turbina_Jet",
        "Taller_Piston_Hidraulico",
        "Taller_Taladro_Inalambrico",
        "Taller_Calibrador_Vernier",
        "Taller_Llave_Combinada",
        "Taller_Alicate",
    )
    dx_table = 0.680
    delta_w = R.to_3x3() @ Vector((dx_table, 0.0, 0.0))
    shifted_table_group: list[str] = []
    missing_table_group: list[str] = []
    for nm in table_group_names:
        ob = bpy.data.objects.get(nm)
        if ob is None:
            missing_table_group.append(nm)
            continue
        ob.matrix_world.translation = ob.matrix_world.translation + delta_w
        shifted_table_group.append(nm)

    bpy.context.view_layer.update()

    mesa_ob = bpy.data.objects.get("Taller_Mesa_Central")
    mesa_x_after: list[float] | None = None
    clear_of_doorway = False
    clear_of_east_shelves = False
    if mesa_ob is not None:
        pts_l: list[Vector] = []
        if mesa_ob.type == "MESH":
            pts_l.extend(R_inv @ (mesa_ob.matrix_world @ Vector(c)) for c in mesa_ob.bound_box)
        elif mesa_ob.instance_collection is not None:
            deps = bpy.context.evaluated_depsgraph_get()
            for inst in deps.object_instances:
                if inst.is_instance and inst.parent == mesa_ob and inst.object.type == "MESH":
                    pts_l.extend(R_inv @ (inst.matrix_world @ Vector(c)) for c in inst.object.bound_box)
            if not pts_l:
                off = Matrix.Translation(-Vector(mesa_ob.instance_collection.instance_offset))
                for ch in mesa_ob.instance_collection.all_objects:
                    if ch.type == "MESH":
                        pts_l.extend(R_inv @ (mesa_ob.matrix_world @ off @ ch.matrix_world @ Vector(c)) for c in ch.bound_box)
        if pts_l:
            min_x = min(p.x for p in pts_l)
            max_x = max(p.x for p in pts_l)
            mesa_x_after = [round(min_x, 3), round(max_x, 3)]
            clear_of_doorway = bool(min_x >= 27.545)
            clear_of_east_shelves = bool(max_x <= 29.869)

    return {
        "hidden_old_portal": hidden_portal,
        "removed_old_children": removed_old_children,
        "pivot_local": [26.498, 17.940, 0.000],
        "door_clear_w_m": 1.05,
        "sidelight_clear_w_m": 1.17,
        "leaf_size_m": [1.040, 0.045, 2.285],
        "louver_slats": louver_slats,
        "created_portal": ["PB_Kilo_Portal_Marco_L10_6", "PB_Kilo_Portal_VidrioFijo_L10_6"],
        "created_door_children": [
            "Puerta_w_kilo_s_0_Bastidor_L10_6",
            "Puerta_w_kilo_s_0_Vidrio_L10_6",
            "Puerta_w_kilo_s_0_Tiradores_L10_6",
            "Puerta_w_kilo_s_0_Cerradura_L10_6",
        ],
        "table_group_shifted_dx_m": dx_table,
        "table_group_shifted_count": len(shifted_table_group),
        "table_group_missing": missing_table_group,
        "mesa_x_after": mesa_x_after,
        "clear_of_doorway": clear_of_doorway,
        "clear_of_east_shelves": clear_of_east_shelves,
    }


def fix_v5_7_reception_glass() -> dict[str, Any]:
    """Img 23 (v5_7): Aclara tinte cian excesivo en vidrio de puertas de Recepcion PB."""
    tuned = []
    for mn in ("PB_Vidrio_Ahumado_Reflejante", "Vidrio_Loggia_Oscuro_Reflectivo"):
        mat = bpy.data.materials.get(mn)
        if mat and mat.use_nodes:
            for nd in mat.node_tree.nodes:
                if nd.type == "BSDF_TRANSPARENT":
                    c = nd.inputs["Color"].default_value
                    # Suavizar tinte azul fuerte en transparencia sin perder realismo arquitectonico
                    if mn == "Vidrio_Loggia_Oscuro_Reflectivo" and c[2] > c[0] * 1.8:
                        nd.inputs["Color"].default_value = (0.58, 0.72, 0.80, 1.0)
                    elif mn == "PB_Vidrio_Ahumado_Reflejante" and c[0] < 0.72:
                        nd.inputs["Color"].default_value = (0.76, 0.80, 0.82, 1.0)
            tuned.append(mn)
    return {"tuned_glass": tuned}


def fix_v5_8_portico_lighting(root: bpy.types.Object) -> dict[str, Any]:
    """Img 24 (v5_8): Ilumina el portico azul de entrada a la escalera principal."""
    col = bpy.data.collections.get("07b_Int_Recorrido_Aeropuerto") or bpy.context.scene.collection
    dif = bpy.data.objects.get("PB_HallEsc_Plafon_Difusor_3D")
    mat_led = bpy.data.materials.get("PB_HallEsc_LED_Emisivo_L10_6") or bpy.data.materials.new("PB_HallEsc_LED_Emisivo_L10_6")
    mat_led.use_nodes = True
    bs = next(n for n in mat_led.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    _set_bsdf_input(bs, ("Base Color",), (1.0, 0.98, 0.94, 1.0))
    _set_bsdf_input(bs, ("Emission Color", "Emission"), (1.0, 0.97, 0.92, 1.0))
    _set_bsdf_input(bs, ("Emission Strength",), 6.5)
    if dif and dif.type == "MESH":
        dif.data.materials.clear()
        dif.data.materials.append(mat_led)

    p_luz = bpy.data.objects.get("PB_HallEsc_Plafon_Luz")
    if p_luz and p_luz.type == "LIGHT":
        p_luz.data.energy = 155.0
        p_luz.data.color = (1.0, 0.96, 0.90)
        p_luz.data.size = 0.85

    fill = bpy.data.objects.get("PB_HallEsc_Luz_Pasaje_Fill")
    if fill and fill.type == "LIGHT":
        fill.data.energy = 120.0
        fill.data.color = (1.0, 0.97, 0.92)
        if hasattr(fill.data, "size"):
            fill.data.size = 1.25

    # Luminaria lineal adicional en pasaje exterior azul bajo PB_HallEsc_Pasaje_Plafon_ExtN
    _get_or_create_box("PB_HallEsc_Pasaje_LED_L10_6", 1.10, 2.35, 4.46, 4.66, 3.66, 3.68, mat_led, col, root)
    l_name = "PB_HallEsc_Pasaje_LED_Luz_L10_6"
    old_l = bpy.data.objects.get(l_name)
    if old_l:
        ld_old = old_l.data
        bpy.data.objects.remove(old_l, do_unlink=True)
        if ld_old and ld_old.users == 0:
            bpy.data.lights.remove(ld_old)
    ld = bpy.data.lights.new(l_name, type="AREA")
    ld.shape = "RECTANGLE"
    ld.size = 1.25
    ld.size_y = 0.30
    ld.energy = 95.0
    ld.color = (1.0, 0.96, 0.90)
    lo = bpy.data.objects.new(l_name, ld)
    col.objects.link(lo)
    lo.parent = root
    lo.matrix_parent_inverse = Matrix.Identity(4)
    lo.location = (1.72, 4.56, 3.62)
    return {"plafon_energy": 155.0, "pasaje_fill_energy": 120.0, "added_led": l_name}


def fix_staircase_oneway_blue_mirror_glass() -> dict[str, Any]:
    """Configura vidrio espejo azul unidireccional en los 19 ventanales de la escalera/torre."""
    target_names = [
        *(f"Torre_Vidrio_N{n}_P{p}" for n in (1, 2, 3) for p in (1, 2, 3, 4)),
        *(f"Torre_Ventana_LatDerA_N{n}_Vidrio" for n in (1, 2, 3)),
        *(f"Torre_Ventana_LatDerB_N{n}_Vidrio" for n in (1, 2, 3)),
        "PA_Terr_Ventanal_3Panos_Vidrio",
    ]

    # 1. Material cara exterior: espejo azul arquitectonico opaco desde afuera, transparente desde atras (Backfacing)
    mat_ext_name = "Vidrio_Espejo_Escalera_Ext_L10_6"
    mat_ext = bpy.data.materials.get(mat_ext_name) or bpy.data.materials.new(mat_ext_name)
    mat_ext.use_nodes = True
    nte = mat_ext.node_tree
    nte.nodes.clear()
    out_e = nte.nodes.new("ShaderNodeOutputMaterial")
    out_e.location = (920, 0)
    geom_e = nte.nodes.new("ShaderNodeNewGeometry")
    geom_e.location = (-860, -140)
    noise_e = nte.nodes.new("ShaderNodeTexNoise")
    noise_e.location = (-640, -280)
    noise_e.inputs["Scale"].default_value = 0.45
    noise_e.inputs["Detail"].default_value = 1.5
    bump_e = nte.nodes.new("ShaderNodeBump")
    bump_e.location = (-400, -280)
    bump_e.inputs["Strength"].default_value = 0.002
    bump_e.inputs["Distance"].default_value = 0.01
    nte.links.new(geom_e.outputs["Position"], noise_e.inputs["Vector"])
    nte.links.new(noise_e.outputs["Fac"], bump_e.inputs["Height"])

    lw_e = nte.nodes.new("ShaderNodeLayerWeight")
    lw_e.location = (-640, 180)
    lw_e.inputs["Blend"].default_value = 0.5
    pow_e = nte.nodes.new("ShaderNodeMath")
    pow_e.operation = "POWER"
    pow_e.location = (-420, 180)
    pow_e.inputs[1].default_value = 2.2
    mr_e = nte.nodes.new("ShaderNodeMapRange")
    mr_e.clamp = True
    mr_e.location = (-200, 180)
    mr_e.inputs["From Min"].default_value = 0.0
    mr_e.inputs["From Max"].default_value = 1.0
    mr_e.inputs["To Min"].default_value = 0.76
    mr_e.inputs["To Max"].default_value = 0.98
    nte.links.new(lw_e.outputs["Facing"], pow_e.inputs[0])
    nte.links.new(pow_e.outputs["Value"], mr_e.inputs["Value"])

    backing_e = nte.nodes.new("ShaderNodeBsdfPrincipled")
    backing_e.location = (-120, -40)
    _set_bsdf_input(backing_e, ("Base Color",), (0.010, 0.042, 0.078, 1.0))
    _set_bsdf_input(backing_e, ("Metallic",), 0.25)
    _set_bsdf_input(backing_e, ("Roughness",), 0.04)

    glossy_e = nte.nodes.new("ShaderNodeBsdfGlossy")
    glossy_e.location = (-120, -320)
    glossy_e.inputs["Color"].default_value = (0.42, 0.78, 0.96, 1.0)
    glossy_e.inputs["Roughness"].default_value = 0.012
    nte.links.new(bump_e.outputs["Normal"], glossy_e.inputs["Normal"])

    mix_mir = nte.nodes.new("ShaderNodeMixShader")
    mix_mir.location = (220, -60)
    nte.links.new(mr_e.outputs["Result"], mix_mir.inputs[0])
    nte.links.new(backing_e.outputs["BSDF"], mix_mir.inputs[1])
    nte.links.new(glossy_e.outputs["BSDF"], mix_mir.inputs[2])

    tr_back_e = nte.nodes.new("ShaderNodeBsdfTransparent")
    tr_back_e.location = (220, -280)
    tr_back_e.inputs["Color"].default_value = (0.96, 0.98, 1.0, 1.0)
    mix_back_e = nte.nodes.new("ShaderNodeMixShader")
    mix_back_e.location = (460, -40)
    nte.links.new(geom_e.outputs["Backfacing"], mix_back_e.inputs[0])
    nte.links.new(mix_mir.outputs["Shader"], mix_back_e.inputs[1])
    nte.links.new(tr_back_e.outputs["BSDF"], mix_back_e.inputs[2])

    lp_e = nte.nodes.new("ShaderNodeLightPath")
    lp_e.location = (220, 220)
    tr_sun_e = nte.nodes.new("ShaderNodeBsdfTransparent")
    tr_sun_e.location = (460, -260)
    tr_sun_e.inputs["Color"].default_value = (0.28, 0.76, 1.0, 1.0)
    mix_sun_e = nte.nodes.new("ShaderNodeMixShader")
    mix_sun_e.location = (700, 0)
    nte.links.new(lp_e.outputs["Is Shadow Ray"], mix_sun_e.inputs[0])
    nte.links.new(mix_back_e.outputs["Shader"], mix_sun_e.inputs[1])
    nte.links.new(tr_sun_e.outputs["BSDF"], mix_sun_e.inputs[2])
    nte.links.new(mix_sun_e.outputs["Shader"], out_e.inputs["Surface"])

    # 2. Material cara interior: vista clara azulada hacia afuera + paso limpio en sombra/backfacing
    mat_int_name = "Vidrio_Espejo_Escalera_Int_L10_6"
    mat_int = bpy.data.materials.get(mat_int_name) or bpy.data.materials.new(mat_int_name)
    mat_int.use_nodes = True
    nti = mat_int.node_tree
    nti.nodes.clear()
    out_i = nti.nodes.new("ShaderNodeOutputMaterial")
    out_i.location = (900, 0)
    geom_i = nti.nodes.new("ShaderNodeNewGeometry")
    geom_i.location = (-860, -140)
    noise_i = nti.nodes.new("ShaderNodeTexNoise")
    noise_i.location = (-640, -280)
    noise_i.inputs["Scale"].default_value = 0.45
    noise_i.inputs["Detail"].default_value = 1.5
    bump_i = nti.nodes.new("ShaderNodeBump")
    bump_i.location = (-400, -280)
    bump_i.inputs["Strength"].default_value = 0.002
    bump_i.inputs["Distance"].default_value = 0.01
    nti.links.new(geom_i.outputs["Position"], noise_i.inputs["Vector"])
    nti.links.new(noise_i.outputs["Fac"], bump_i.inputs["Height"])

    lw_i = nti.nodes.new("ShaderNodeLayerWeight")
    lw_i.location = (-640, 180)
    lw_i.inputs["Blend"].default_value = 0.5
    pow_i = nti.nodes.new("ShaderNodeMath")
    pow_i.operation = "POWER"
    pow_i.location = (-420, 180)
    pow_i.inputs[1].default_value = 3.0
    mr_i = nti.nodes.new("ShaderNodeMapRange")
    mr_i.clamp = True
    mr_i.location = (-200, 180)
    mr_i.inputs["From Min"].default_value = 0.0
    mr_i.inputs["From Max"].default_value = 1.0
    mr_i.inputs["To Min"].default_value = 0.05
    mr_i.inputs["To Max"].default_value = 0.30
    nti.links.new(lw_i.outputs["Facing"], pow_i.inputs[0])
    nti.links.new(pow_i.outputs["Value"], mr_i.inputs["Value"])

    tr_view_i = nti.nodes.new("ShaderNodeBsdfTransparent")
    tr_view_i.location = (-120, -40)
    tr_view_i.inputs["Color"].default_value = (0.22, 0.74, 0.98, 1.0)
    glossy_i = nti.nodes.new("ShaderNodeBsdfGlossy")
    glossy_i.location = (-120, -280)
    glossy_i.inputs["Color"].default_value = (0.50, 0.86, 1.0, 1.0)
    glossy_i.inputs["Roughness"].default_value = 0.025
    nti.links.new(bump_i.outputs["Normal"], glossy_i.inputs["Normal"])

    mix_view_i = nti.nodes.new("ShaderNodeMixShader")
    mix_view_i.location = (220, -60)
    nti.links.new(mr_i.outputs["Result"], mix_view_i.inputs[0])
    nti.links.new(tr_view_i.outputs["BSDF"], mix_view_i.inputs[1])
    nti.links.new(glossy_i.outputs["BSDF"], mix_view_i.inputs[2])

    lp_i = nti.nodes.new("ShaderNodeLightPath")
    lp_i.location = (0, 260)
    pass_or_i = nti.nodes.new("ShaderNodeMath")
    pass_or_i.operation = "MAXIMUM"
    pass_or_i.location = (260, 220)
    nti.links.new(lp_i.outputs["Is Shadow Ray"], pass_or_i.inputs[0])
    nti.links.new(geom_i.outputs["Backfacing"], pass_or_i.inputs[1])

    tr_pass_i = nti.nodes.new("ShaderNodeBsdfTransparent")
    tr_pass_i.location = (260, -280)
    tr_pass_i.inputs["Color"].default_value = (0.94, 0.98, 1.0, 1.0)
    mix_out_i = nti.nodes.new("ShaderNodeMixShader")
    mix_out_i.location = (600, 0)
    nti.links.new(pass_or_i.outputs["Value"], mix_out_i.inputs[0])
    nti.links.new(mix_view_i.outputs["Shader"], mix_out_i.inputs[1])
    nti.links.new(tr_pass_i.outputs["BSDF"], mix_out_i.inputs[2])
    nti.links.new(mix_out_i.outputs["Shader"], out_i.inputs["Surface"])

    # 3. Reemplazar slots unicamente en los 19 objetos objetivo
    updated_objs = []
    missing_objs = []
    ext_slots = 0
    int_slots = 0
    for nm in target_names:
        ob = bpy.data.objects.get(nm)
        if ob is None or ob.type != "MESH" or ob.data is None:
            missing_objs.append(nm)
            continue
        touched = False
        for slot in ob.material_slots:
            m = slot.material
            if m is None:
                continue
            if m.name in ("Vidrio_Reflectivo_Azul_Oscuro", mat_ext_name):
                slot.material = mat_ext
                ext_slots += 1
                touched = True
            elif m.name in ("Vidrio_Azul_Interior_Translucido", mat_int_name):
                slot.material = mat_int
                int_slots += 1
                touched = True
        if touched:
            updated_objs.append(nm)

    return {
        "updated_objects": len(updated_objs),
        "missing_objects": missing_objs,
        "ext_slots": ext_slots,
        "int_slots": int_slots,
        "mat_ext": mat_ext_name,
        "mat_int": mat_int_name,
    }


def fix_reception_portal_floor_line(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Elimina Z-fighting coplanar de 10 cm (y=4.84..4.94, z=0.0) entre Mesh_5 y PB_PP_Piso_1x1m."""
    ob = bpy.data.objects.get("Mesh_5")
    if ob is None or ob.type != "MESH" or ob.data is None:
        return {"status": "missing_Mesh_5"}
    if ob.data.users > 1:
        ob.data = ob.data.copy()

    me = ob.data
    mw = ob.matrix_world.copy()
    mw_inv = mw.inverted_safe()
    target_y = 4.840
    moved_dy: dict[int, float] = {}
    for v in me.vertices:
        pl = R_inv @ (mw @ v.co)
        if pl.y >= 4.90:
            moved_dy[v.index] = target_y - pl.y
            pl.y = target_y
            v.co = mw_inv @ (R @ pl)

    moved_uv_loops = 0
    if moved_dy and me.uv_layers.active is not None:
        uv_data = me.uv_layers.active.data
        for lp in me.loops:
            dy = moved_dy.get(lp.vertex_index)
            if dy is not None:
                uv_data[lp.index].uv.y += dy
                moved_uv_loops += 1

    if moved_dy:
        me.update()
    bpy.context.view_layer.update()
    new_max_y = _local_bbox(ob, R_inv)[3]

    # Verificacion por raycast oblicuo desde rec_01 sobre el umbral (x=9.0, y=4.78..5.02)
    saved_vol = []
    saved_vl = bpy.context.window.view_layer if bpy.context.window else None
    vl_changed = False
    hits: list[dict[str, Any]] = []
    misses = 0
    transitions = 0
    try:
        for o in bpy.data.objects:
            if "LD2_Vol" in o.name:
                saved_vol.append((o, o.hide_viewport))
                o.hide_viewport = True

        target_vl = bpy.data.scenes[0].view_layers.get("VL_Interior_PB_Ala_Este")
        cur_vl = bpy.context.view_layer
        if (
            target_vl is not None
            and bpy.context.window is not None
            and (ob.name not in cur_vl.objects or "PB_PP_Piso_1x1m" not in cur_vl.objects)
        ):
            bpy.context.window.view_layer = target_vl
            vl_changed = True

        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        cam_w = R @ Vector((11.65, 1.05, 1.62))
        prev_name: str | None = None
        for i in range(25):
            yt = 4.78 + i * 0.01
            tgt_w = R @ Vector((9.0, yt, -0.002))
            d = (tgt_w - cam_w).normalized()
            ok, loc, _nrm, _fi, hit_ob, _m = bpy.context.scene.ray_cast(deps, cam_w, d, distance=15.0)
            if not ok or hit_ob is None:
                misses += 1
                hits.append({"yt": round(yt, 2), "hit": None})
                prev_name = None
            else:
                lp = R_inv @ loc
                hn = hit_ob.name
                hits.append({"yt": round(yt, 2), "hit": hn, "ly": round(lp.y, 4), "lz": round(lp.z, 5)})
                if prev_name is not None and hn != prev_name:
                    transitions += 1
                prev_name = hn
    finally:
        if vl_changed and saved_vl is not None and bpy.context.window is not None:
            bpy.context.window.view_layer = saved_vl
        for o, hv in saved_vol:
            o.hide_viewport = hv
        bpy.context.view_layer.update()

    # Resumen compacto de segmentos contiguos
    summary: list[dict[str, Any]] = []
    for h in hits:
        if not summary or summary[-1]["hit"] != h["hit"]:
            summary.append({"hit": h["hit"], "yt_start": h["yt"], "yt_end": h["yt"], "count": 1})
        else:
            summary[-1]["yt_end"] = h["yt"]
            summary[-1]["count"] += 1

    return {
        "moved_verts": len(moved_dy),
        "moved_uv_loops": moved_uv_loops,
        "mesh5_max_y": round(new_max_y, 4),
        "ray_transitions": transitions,
        "ray_misses": misses,
        "ray_hits_summary": summary,
    }


def fix_reception_portal_white_jambs(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Oculta PB_RecP_Portal_Zocalo_Negro y baja el marco blanco hasta z=0.0 (fiel a IMG_5708.DNG)."""
    zoc = bpy.data.objects.get("PB_RecP_Portal_Zocalo_Negro")
    if zoc is not None:
        zoc.hide_viewport = True
        zoc.hide_render = True

    marco = bpy.data.objects.get("PB_RecP_Portal_Marco_Blanco")
    if marco is None or marco.type != "MESH" or marco.data is None:
        return {"zocalo_negro_hidden": zoc is not None, "marco_extended_verts": 0, "marco_z_range": None}

    extended = _set_mesh_local_z_extremes(marco, R, R_inv, new_min_z=0.000, tol=0.02)
    bpy.context.view_layer.update()
    bb = _local_bbox(marco, R_inv)
    return {
        "zocalo_negro_hidden": zoc is not None,
        "marco_extended_verts": extended,
        "marco_z_range": [round(bb[4], 4), round(bb[5], 4)],
    }


def fix_reception_fire_cabinet_extinguisher(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Ahueca PB_RecP_Gabinete_Incendio, aclara su vidrio y coloca un extintor real adentro."""
    tcol = bpy.data.collections.get("Taller_Tpl_fire_extinguisher")
    if tcol is None:
        return {"status": "missing_Taller_Tpl_fire_extinguisher"}

    src_meshes = [o for o in tcol.objects if o.type == "MESH" and o.data is not None]
    if not src_meshes:
        return {"status": "empty_Taller_Tpl_fire_extinguisher"}

    # 1. Material interior claro satinado (alto contraste contra extintor rojo)
    mat_int_name = "PB_RecP_Gabinete_Interior_L10_6"
    mat_int = bpy.data.materials.get(mat_int_name) or bpy.data.materials.new(mat_int_name)
    mat_int.use_nodes = True
    bs_int = next(n for n in mat_int.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    _set_bsdf_input(bs_int, ("Base Color",), (0.84, 0.82, 0.78, 1.0))
    _set_bsdf_input(bs_int, ("Metallic",), 0.12)
    _set_bsdf_input(bs_int, ("Roughness",), 0.45)

    # 2. Vidrio frontal claro de seguridad (deja ver el extintor nitido + sombra limpia)
    mat_gl_name = "Vidrio_Gabinete_Extintor_L10_6"
    mat_gl = bpy.data.materials.get(mat_gl_name) or bpy.data.materials.new(mat_gl_name)
    mat_gl.use_nodes = True
    nt = mat_gl.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-420, 180)
    lw.inputs["Blend"].default_value = 0.45
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = (-200, 180)
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = 0.02
    mr.inputs["To Max"].default_value = 0.14
    nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])

    tr_vis = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_vis.location = (-160, -40)
    tr_vis.inputs["Color"].default_value = (0.96, 0.99, 1.0, 1.0)
    gl_vis = nt.nodes.new("ShaderNodeBsdfGlossy")
    gl_vis.location = (-160, -240)
    gl_vis.inputs["Color"].default_value = (0.92, 0.97, 1.0, 1.0)
    gl_vis.inputs["Roughness"].default_value = 0.02
    mix_vis = nt.nodes.new("ShaderNodeMixShader")
    mix_vis.location = (180, -40)
    nt.links.new(mr.outputs["Result"], mix_vis.inputs[0])
    nt.links.new(tr_vis.outputs["BSDF"], mix_vis.inputs[1])
    nt.links.new(gl_vis.outputs["BSDF"], mix_vis.inputs[2])

    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.location = (180, 220)
    tr_sh = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_sh.location = (180, -240)
    tr_sh.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    mix_out = nt.nodes.new("ShaderNodeMixShader")
    mix_out.location = (480, 0)
    nt.links.new(lp.outputs["Is Shadow Ray"], mix_out.inputs[0])
    nt.links.new(mix_vis.outputs["Shader"], mix_out.inputs[1])
    nt.links.new(tr_sh.outputs["BSDF"], mix_out.inputs[2])
    nt.links.new(mix_out.outputs["Shader"], out.inputs["Surface"])

    mat_red = bpy.data.materials.get("PB_RecP_Gabinete_Rojo")
    mat_metal = bpy.data.materials.get("Aluminio_Asta_Plata")
    col = bpy.data.collections.get("PB_Ala_Este_02B_Integrada") or bpy.context.scene.collection

    # 3. Reconstruir PB_RecP_Gabinete_Incendio hueco (20 cm profundidad: x=[11.885, 12.085])
    cab_name = "PB_RecP_Gabinete_Incendio"
    old_cab = bpy.data.objects.get(cab_name)
    if old_cab is not None:
        old_me = old_cab.data
        bpy.data.objects.remove(old_cab, do_unlink=True)
        if old_me and old_me.users == 0:
            bpy.data.meshes.remove(old_me)

    def _add_box_mat(bm: bmesh.types.BMesh, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, midx: int) -> None:
        cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
        sx, sy, sz = x1 - x0, y1 - y0, z1 - z0
        ret = bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0)),
        )
        verts_set = set(ret["verts"])
        for f in bm.faces:
            if all(v in verts_set for v in f.verts):
                f.material_index = midx

    bm = bmesh.new()
    # Carcasa exterior roja (mat 0)
    _add_box_mat(bm, 12.078, 12.085, 4.050, 4.600, 1.000, 1.720, 0)  # espalda ext
    _add_box_mat(bm, 11.906, 12.078, 4.050, 4.600, 1.000, 1.015, 0)  # base
    _add_box_mat(bm, 11.906, 12.078, 4.050, 4.600, 1.705, 1.720, 0)  # techo
    _add_box_mat(bm, 11.906, 12.078, 4.050, 4.065, 1.015, 1.705, 0)  # lateral sur
    _add_box_mat(bm, 11.906, 12.078, 4.585, 4.600, 1.015, 1.705, 0)  # lateral norte
    # Marco frontal puerta roja (ventana y=[4.110, 4.540], z=[1.060, 1.660])
    _add_box_mat(bm, 11.885, 11.906, 4.050, 4.600, 1.000, 1.060, 0)
    _add_box_mat(bm, 11.885, 11.906, 4.050, 4.600, 1.660, 1.720, 0)
    _add_box_mat(bm, 11.885, 11.906, 4.050, 4.110, 1.060, 1.660, 0)
    _add_box_mat(bm, 11.885, 11.906, 4.540, 4.600, 1.060, 1.660, 0)
    # Revestimiento interior claro (mat 3) + repisa a ras del borde inf z=1.060
    _add_box_mat(bm, 12.071, 12.078, 4.066, 4.584, 1.016, 1.704, 3)  # fondo
    _add_box_mat(bm, 11.907, 12.071, 4.066, 4.584, 1.016, 1.060, 3)  # repisa z=1.060
    _add_box_mat(bm, 11.907, 12.071, 4.066, 4.584, 1.698, 1.704, 3)  # cielo int
    _add_box_mat(bm, 11.907, 12.071, 4.066, 4.072, 1.060, 1.698, 3)  # lateral sur int
    _add_box_mat(bm, 11.907, 12.071, 4.578, 4.584, 1.060, 1.698, 3)  # lateral norte int
    # Vidrio frontal claro (mat 1) y manilla plateada (mat 2)
    _add_box_mat(bm, 11.894, 11.898, 4.110, 4.540, 1.060, 1.660, 1)
    _add_box_mat(bm, 11.868, 11.886, 4.070, 4.090, 1.310, 1.410, 2)

    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(n.z) >= 0.7:
                lp[uv_layer].uv = (co.x / 0.5, co.y / 0.5)
            elif abs(n.x) >= 0.7:
                lp[uv_layer].uv = (co.y / 0.5, co.z / 0.5)
            else:
                lp[uv_layer].uv = (co.x / 0.5, co.z / 0.5)

    me_cab = bpy.data.meshes.new(f"{cab_name}_Mesh")
    bm.to_mesh(me_cab)
    bm.free()
    for m in (mat_red, mat_gl, mat_metal, mat_int):
        me_cab.materials.append(m)
    ob_cab = bpy.data.objects.new(cab_name, me_cab)
    col.objects.link(ob_cab)
    ob_cab.parent = root
    ob_cab.matrix_parent_inverse = Matrix.Identity(4)
    ob_cab.matrix_basis = Matrix.Identity(4)

    # 4. Clonar y unir el extintor realista de Taller_Tpl_fire_extinguisher dentro de la cavidad
    ext_name = "PB_RecP_Extintor_Gabinete_L10_6"
    old_ext = bpy.data.objects.get(ext_name)
    if old_ext is not None:
        old_eme = old_ext.data
        bpy.data.objects.remove(old_ext, do_unlink=True)
        if old_eme and old_eme.users == 0:
            bpy.data.meshes.remove(old_eme)

    clones = []
    for src in src_meshes:
        dup = src.copy()
        dup.data = src.data.copy()
        mw_src = src.matrix_world.copy()
        dup.parent = None
        dup.matrix_basis = Matrix.Identity(4)
        dup.data.transform(mw_src)
        dup.data.update()
        col.objects.link(dup)
        clones.append(dup)

    if len(clones) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for c in clones:
            c.select_set(True)
        bpy.context.view_layer.objects.active = clones[0]
        bpy.ops.object.join()
        ext_ob = bpy.context.view_layer.objects.active
    else:
        ext_ob = clones[0]

    # Rotar -90 deg en Z (manometro -Y -> -X hacia el vidrio frontal) y escalar 0.72x
    me_ext = ext_ob.data
    me_ext.transform(Matrix.Diagonal((0.72, 0.72, 0.72, 1.0)) @ Matrix.Rotation(-math.pi / 2.0, 4, "Z"))
    xs = [v.co.x for v in me_ext.vertices]
    ys = [v.co.y for v in me_ext.vertices]
    zs = [v.co.z for v in me_ext.vertices]
    dx = 11.989 - 0.5 * (min(xs) + max(xs))
    dy = 4.325 - 0.5 * (min(ys) + max(ys))
    dz = 1.060 - min(zs)
    me_ext.transform(Matrix.Translation((dx, dy, dz)))
    me_ext.update()

    ext_ob.name = ext_name
    ext_ob.data.name = f"{ext_name}_Mesh"
    ext_ob.parent = root
    ext_ob.matrix_parent_inverse = Matrix.Identity(4)
    ext_ob.matrix_basis = Matrix.Identity(4)
    ext_ob.hide_viewport = False
    ext_ob.hide_render = False
    for slot in ext_ob.material_slots:
        if slot.material is not None:
            slot.material.use_backface_culling = False

    # 5. Reemplazar shader del tanque SOLO en esta copia (elimina recuadro negro horneado) y envolver etiqueta espanola
    tank_slot_idx = None
    for idx, slot in enumerate(ext_ob.material_slots):
        if slot.material is not None and slot.material.name.startswith("Tank.001"):
            tank_slot_idx = idx
            break

    mat_tank_name = "PB_RecP_Extintor_Tanque_L10_6"
    mat_tank = bpy.data.materials.get(mat_tank_name) or bpy.data.materials.new(mat_tank_name)
    mat_tank.use_nodes = True
    bs_tk = next(n for n in mat_tank.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    _set_bsdf_input(bs_tk, ("Base Color",), (0.62, 0.024, 0.024, 1.0))
    _set_bsdf_input(bs_tk, ("Metallic",), 0.18)
    _set_bsdf_input(bs_tk, ("Roughness",), 0.20)
    _set_bsdf_input(bs_tk, ("Coat Weight", "Clearcoat"), 0.70)
    _set_bsdf_input(bs_tk, ("Coat Roughness", "Clearcoat Roughness"), 0.08)

    tank_cx, tank_cy, tank_r = 11.989, 4.325, 0.0688
    if tank_slot_idx is not None:
        ext_ob.material_slots[tank_slot_idx].material = mat_tank
        t_verts = {
            vi
            for p in me_ext.polygons
            if p.material_index == tank_slot_idx
            for vi in p.vertices
        }
        mid_pts = [me_ext.vertices[vi].co for vi in t_verts if 1.15 <= me_ext.vertices[vi].co.z <= 1.38]
        if mid_pts:
            txs = [p.x for p in mid_pts]
            tys = [p.y for p in mid_pts]
            tank_cx = 0.5 * (min(txs) + max(txs))
            tank_cy = 0.5 * (min(tys) + max(tys))
            tank_r = 0.25 * ((max(txs) - min(txs)) + (max(tys) - min(tys)))

    lbl_name = "PB_RecP_Extintor_Etiqueta_L10_6"
    old_lbl = bpy.data.objects.get(lbl_name)
    if old_lbl is not None:
        old_lme = old_lbl.data
        bpy.data.objects.remove(old_lbl, do_unlink=True)
        if old_lme and old_lme.users == 0:
            bpy.data.meshes.remove(old_lme)

    lbl_path = TEX_L10_6 / "etiqueta_extintor_pqs_es.png"
    lbl_created = False
    if lbl_path.is_file():
        lbl_img = _load_image(lbl_path, "sRGB", pack=True)
        mat_lbl_name = "PB_RecP_Extintor_Etiqueta_Mat_L10_6"
        mat_lbl = bpy.data.materials.get(mat_lbl_name) or bpy.data.materials.new(mat_lbl_name)
        mat_lbl.use_nodes = True
        mat_lbl.use_backface_culling = False
        ntl = mat_lbl.node_tree
        ntl.nodes.clear()
        out_l = ntl.nodes.new("ShaderNodeOutputMaterial")
        bs_l = ntl.nodes.new("ShaderNodeBsdfPrincipled")
        tx_l = ntl.nodes.new("ShaderNodeTexImage")
        tx_l.image = lbl_img
        tx_l.extension = "CLIP"
        ntl.links.new(tx_l.outputs["Color"], bs_l.inputs["Base Color"])
        _set_bsdf_input(bs_l, ("Roughness",), 0.30)
        _set_bsdf_input(bs_l, ("Specular IOR Level", "Specular"), 0.45)
        ntl.links.new(bs_l.outputs["BSDF"], out_l.inputs["Surface"])

        bm_l = bmesh.new()
        uv_l = bm_l.loops.layers.uv.verify()
        segs = 24
        half_ang = 0.68
        r_lbl = tank_r + 0.0012
        zl0, zl1 = 1.19, 1.40
        cols_v = []
        for s in range(segs + 1):
            t = s / segs
            ang = (math.pi - half_ang) + t * (2.0 * half_ang)
            px = tank_cx + r_lbl * math.cos(ang)
            py = tank_cy + r_lbl * math.sin(ang)
            cols_v.append((bm_l.verts.new((px, py, zl0)), bm_l.verts.new((px, py, zl1)), t))
        for s in range(segs):
            v00, v01, t0 = cols_v[s]
            v10, v11, t1 = cols_v[s + 1]
            f = bm_l.faces.new((v00, v10, v11, v01))
            for lp, uv in zip(f.loops, ((t0, 0.0), (t1, 0.0), (t1, 1.0), (t0, 1.0))):
                lp[uv_l].uv = uv
        me_l = bpy.data.meshes.new(f"{lbl_name}_Mesh")
        bm_l.to_mesh(me_l)
        bm_l.free()
        me_l.materials.append(mat_lbl)
        ob_l = bpy.data.objects.new(lbl_name, me_l)
        col.objects.link(ob_l)
        ob_l.parent = root
        ob_l.matrix_parent_inverse = Matrix.Identity(4)
        ob_l.matrix_basis = Matrix.Identity(4)
        lbl_created = True

    bxs = [v.co.x for v in me_ext.vertices]
    bys = [v.co.y for v in me_ext.vertices]
    bzs = [v.co.z for v in me_ext.vertices]
    fits = (
        min(bxs) > 11.907 and max(bxs) < 12.071
        and min(bys) > 4.072 and max(bys) < 4.578
        and min(bzs) >= 1.059 and max(bzs) < 1.660
    )
    return {
        "cabinet_name": ob_cab.name,
        "cabinet_x_range": [11.885, 12.085],
        "cabinet_glass_mat": mat_gl_name,
        "cabinet_interior_mat": mat_int_name,
        "extinguisher_name": ext_ob.name,
        "tank_material": mat_tank_name,
        "label_created": lbl_created,
        "tank_center_r": [round(tank_cx, 4), round(tank_cy, 4), round(tank_r, 4)],
        "source_parts": len(src_meshes),
        "verts": len(me_ext.vertices),
        "x_range": [round(min(bxs), 4), round(max(bxs), 4)],
        "y_range": [round(min(bys), 4), round(max(bys), 4)],
        "z_range": [round(min(bzs), 4), round(max(bzs), 4)],
        "fits_inside_cavity": fits,
    }


def fix_pb_zona1_bench_blenderkit(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Reemplaza PB_PP_Banca4_Negra_Z1 por Waiting Chair 4 Seater (BlenderKit) y limpia saliente Mesh_33."""
    if not BENCH_4SEAT_ASSET.is_file():
        raise FileNotFoundError(f"Asset BlenderKit no encontrado: {BENCH_4SEAT_ASSET}")

    # 1. Limpiar saliente gris de Mesh_33 y Muros_Zocalo_Nivel_Infill detras de la banca (Zona 1, y < 8.96)
    trimmed_info: dict[str, Any] = {}
    for nm in ("Mesh_33", "Muros_Zocalo_Nivel_Infill"):
        ob = bpy.data.objects.get(nm)
        if ob is None or ob.type != "MESH" or ob.data is None:
            trimmed_info[nm] = {"status": "missing"}
            continue
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        me = ob.data
        mw = ob.matrix_world.copy()
        M = R_inv @ mw
        M_inv = M.inverted_safe()
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.transform(bm, matrix=M, verts=bm.verts)
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=(0.0, 8.96, 0.0),
            plane_no=(0.0, 1.0, 0.0),
            use_snap_center=False,
            clear_inner=False,
            clear_outer=False,
        )
        moved = 0
        for v in bm.verts:
            if 5.30 <= v.co.y <= 8.97 and 11.65 <= v.co.x < 12.11:
                v.co.x = 12.12
                moved += 1
        bad = [
            (round(v.co.x, 3), round(v.co.y, 3))
            for v in bm.verts
            if 5.40 <= v.co.y <= 8.93 and 11.00 <= v.co.x < 12.105
        ]
        bmesh.ops.transform(bm, matrix=M_inv, verts=bm.verts)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        me.update()
        trimmed_info[nm] = {"moved_verts": moved, "protruding_left": len(bad)}

    # 2. Ocultar banca procedural previa (conservar referencia heredada)
    old_proc = bpy.data.objects.get("PB_PP_Banca4_Negra_Z1")
    if old_proc is not None:
        old_proc.hide_viewport = True
        old_proc.hide_render = True

    # 3. Eliminar instancia previa (idempotencia)
    bench_name = "PB_PP_Banca4_Silla_BlenderKit_L10_6"
    prev = bpy.data.objects.get(bench_name)
    if prev is not None:
        prev_me = prev.data
        bpy.data.objects.remove(prev, do_unlink=True)
        if prev_me and prev_me.users == 0:
            bpy.data.meshes.remove(prev_me)

    # 4. Importar glTF/GLB de BlenderKit (con texturas 2K PNG embebidas)
    before_objs = set(bpy.data.objects)
    before_mats = set(bpy.data.materials)
    bpy.ops.import_scene.gltf(filepath=str(BENCH_4SEAT_ASSET))
    added_objs = [o for o in bpy.data.objects if o not in before_objs]
    mesh_objs = [o for o in added_objs if o.type == "MESH" and o.data is not None]
    if not mesh_objs:
        raise RuntimeError(f"El asset {BENCH_4SEAT_ASSET.name} no produjo mallas al importar.")

    # Hornear transformaciones del import glTF y unir si hubiese varias mallas
    for mo in mesh_objs:
        if mo.data.users > 1:
            mo.data = mo.data.copy()
        mw_local = mo.matrix_world.copy()
        mo.parent = None
        mo.matrix_basis = Matrix.Identity(4)
        mo.data.transform(mw_local)
        mo.data.update()

    if len(mesh_objs) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for mo in mesh_objs:
            mo.select_set(True)
        bpy.context.view_layer.objects.active = mesh_objs[0]
        bpy.ops.object.join()
        bench = bpy.context.view_layer.objects.active
    else:
        bench = mesh_objs[0]

    # Eliminar Empties/ayudas temporales del import
    for o in added_objs:
        if o != bench and o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)

    # 5. Rotar -90 deg en Z (+Y respaldo -> +X muro Este; -Y frente -> -X pasillo) y apoyar en z=0.0
    me = bench.data
    me.transform(Matrix.Rotation(-math.pi / 2.0, 4, "Z"))
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    dx = 12.055 - max(xs)
    dy = 7.175 - 0.5 * (min(ys) + max(ys))
    dz = 0.000 - min(zs)
    me.transform(Matrix.Translation((dx, dy, dz)))
    me.update()

    # 6. Asignar nombre, coleccion y padre root (sin escalas residuales)
    bench.name = bench_name
    bench.data.name = f"{bench_name}_Mesh"
    col = bpy.data.collections.get("PB_Ala_Este_02B_Integrada") or bpy.context.scene.collection
    for c in list(bench.users_collection):
        c.objects.unlink(bench)
    col.objects.link(bench)
    bench.parent = root
    bench.matrix_parent_inverse = Matrix.Identity(4)
    bench.matrix_basis = Matrix.Identity(4)
    bench.hide_viewport = False
    bench.hide_render = False

    # Asegurar doble cara en Cycles para malla metalica perforada y empaquetar imagenes nuevas si no lo estan
    mats_info = []
    for m in (set(bpy.data.materials) - before_mats):
        m.use_backface_culling = False
        mats_info.append(m.name)
        if m.use_nodes:
            for nd in m.node_tree.nodes:
                if nd.type == "TEX_IMAGE" and nd.image is not None and nd.image.packed_file is None and nd.image.source == "FILE":
                    if Path(bpy.path.abspath(nd.image.filepath)).is_file():
                        nd.image.pack()

    bpy.context.view_layer.update()
    bxs = [v.co.x for v in me.vertices]
    bys = [v.co.y for v in me.vertices]
    bzs = [v.co.z for v in me.vertices]
    hi_xs = [v.co.x for v in me.vertices if v.co.z > 0.55]
    lo_xs = [v.co.x for v in me.vertices if 0.25 <= v.co.z <= 0.48]
    back_avg_x = sum(hi_xs) / len(hi_xs) if hi_xs else 0.0
    seat_avg_x = sum(lo_xs) / len(lo_xs) if lo_xs else 0.0
    facing_minus_x = back_avg_x > seat_avg_x

    return {
        "asset": BENCH_4SEAT_ASSET.name,
        "blenderkit_id": "60a2c01e-083c-4127-b911-fa5b6915ce24",
        "object_name": bench.name,
        "verts": len(me.vertices),
        "polys": len(me.polygons),
        "x_range": [round(min(bxs), 4), round(max(bxs), 4)],
        "y_range": [round(min(bys), 4), round(max(bys), 4)],
        "z_range": [round(min(bzs), 4), round(max(bzs), 4)],
        "back_avg_x": round(back_avg_x, 4),
        "seat_avg_x": round(seat_avg_x, 4),
        "facing_minus_x": facing_minus_x,
        "materials": sorted(mats_info),
        "old_hidden": old_proc is not None,
        "mesh33_trimmed": all(v.get("protruding_left", 1) == 0 for v in trimmed_info.values()),
        "trimmed_detail": trimmed_info,
    }


def fix_se_cobertizo_rejas_l10_6(root: bpy.types.Object, R: Matrix, R_inv: Matrix) -> dict[str, Any]:
    """Agrega minicobertizo azul SE con techo rojo, 2 puertas de reja con portacandado y empalme de cerca."""
    imgs_before = len(bpy.data.images)
    col = bpy.data.collections.get("Fachada_Este_34v_Modificada")
    assert col is not None, "Falta coleccion Fachada_Este_34v_Modificada"

    req_mats = {
        "losa": "Ext_Acera_Concreto_Losas",
        "muro": "Pared_Estuco_Azul_Aviacion",
        "ec": "Entrecalle_Gris_Claro_2026",
        "techo": "Membrana_Azotea_Rojo_Terracota_PBR",
        "coping": "Concreto_Alero_Gris_Claro",
        "galv": "Mat_Cerca_Airside_Acero_Galv",
        "malla": "Mat_Cerca_Airside_Malla_Ciclon",
        "puas": "Mat_Cerca_Airside_Alambre_Puas",
        "zocalo": "Mat_Cerca_Airside_Zocalo_Concreto",
        "acero": "Aluminio_Asta_Plata",
    }
    mats = {}
    for key, mname in req_mats.items():
        m = bpy.data.materials.get(mname)
        assert m is not None, f"Material requerido ausente: {mname}"
        mats[key] = m

    # Material procedural del candado (sin texturas nuevas)
    mat_laton_name = "Mat_Cobertizo_Candado_Laton_L10_6"
    mat_laton = bpy.data.materials.get(mat_laton_name) or bpy.data.materials.new(mat_laton_name)
    mat_laton.use_nodes = True
    bs_lat = next(n for n in mat_laton.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    _set_bsdf_input(bs_lat, ("Base Color",), (0.72, 0.54, 0.18, 1.0))
    _set_bsdf_input(bs_lat, ("Metallic",), 0.88)
    _set_bsdf_input(bs_lat, ("Roughness",), 0.28)
    _set_bsdf_input(bs_lat, ("Specular IOR Level", "Specular"), 0.55)

    def _remove_obj(name: str) -> None:
        old = bpy.data.objects.get(name)
        if old is not None:
            old_me = old.data
            bpy.data.objects.remove(old, do_unlink=True)
            if old_me and old_me.users == 0:
                bpy.data.meshes.remove(old_me)

    def _replace_mesh_obj(
        name: str,
        bm: bmesh.types.BMesh,
        mat_list: list[bpy.types.Material],
        recalc_normals: bool = False,
    ) -> bpy.types.Object:
        _remove_obj(name)
        if recalc_normals:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        me = bpy.data.meshes.new(f"{name}_Mesh")
        bm.to_mesh(me)
        bm.free()
        for m in mat_list:
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        ob.parent = root
        ob.matrix_parent_inverse = Matrix.Identity(4)
        ob.matrix_basis = Matrix.Identity(4)
        return ob

    def _add_box_mat(
        bm: bmesh.types.BMesh,
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        z0: float,
        z1: float,
        mat_idx: int = 0,
        uv_scale_m: float | None = None,
        bevel_offset: float = 0.0,
        bevel_segments: int = 2,
    ) -> None:
        prev_faces = set(bm.faces)
        prev_edges = set(bm.edges)
        xa, xb = min(x0, x1), max(x0, x1)
        ya, yb = min(y0, y1), max(y0, y1)
        za, zb = min(z0, z1), max(z0, z1)
        cx, cy, cz = 0.5 * (xa + xb), 0.5 * (ya + yb), 0.5 * (za + zb)
        sx, sy, sz = max(1e-4, xb - xa), max(1e-4, yb - ya), max(1e-4, zb - za)
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0)),
        )
        new_edges = [e for e in bm.edges if e not in prev_edges]
        if bevel_offset > 0.0:
            bmesh.ops.bevel(
                bm,
                geom=new_edges,
                offset=bevel_offset,
                segments=bevel_segments,
                affect="EDGES",
                clamp_overlap=True,
            )
        new_faces = [f for f in bm.faces if f not in prev_faces]
        uv_layer = bm.loops.layers.uv.verify() if uv_scale_m is not None else None
        for f in new_faces:
            f.material_index = mat_idx
            if uv_layer is not None and uv_scale_m is not None:
                f.normal_update()
                n = f.normal
                for lp in f.loops:
                    co = lp.vert.co
                    if abs(n.z) >= 0.7:
                        lp[uv_layer].uv = (co.x / uv_scale_m, co.y / uv_scale_m)
                    elif abs(n.x) >= 0.7:
                        lp[uv_layer].uv = (co.y / uv_scale_m, co.z / uv_scale_m)
                    else:
                        lp[uv_layer].uv = (co.x / uv_scale_m, co.z / uv_scale_m)

    def _add_tube_mat(
        bm: bmesh.types.BMesh,
        p0: tuple[float, float, float] | Vector,
        p1: tuple[float, float, float] | Vector,
        radius: float,
        segs: int = 10,
        mat_idx: int = 0,
    ) -> None:
        prev_faces = set(bm.faces)
        _add_tube_segment(bm, Vector(p0), Vector(p1), radius, segs=segs)
        for f in bm.faces:
            if f not in prev_faces:
                f.material_index = mat_idx

    def _add_oriented_box_mat(
        bm: bmesh.types.BMesh,
        ax: float,
        ay: float,
        bx: float,
        by: float,
        half_w: float,
        z0: float,
        z1: float,
        mat_idx: int = 0,
    ) -> None:
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        if length < 1e-4:
            return
        nx, ny = -dy / length * half_w, dx / length * half_w
        pts = [
            (ax - nx, ay - ny, z0),
            (ax + nx, ay + ny, z0),
            (bx + nx, by + ny, z0),
            (bx - nx, by - ny, z0),
            (ax - nx, ay - ny, z1),
            (ax + nx, ay + ny, z1),
            (bx + nx, by + ny, z1),
            (bx - nx, by - ny, z1),
        ]
        vs = [bm.verts.new(p) for p in pts]
        for idx_f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            f = bm.faces.new([vs[k] for k in idx_f])
            f.material_index = mat_idx

    def _add_quad_uv_mat(
        bm: bmesh.types.BMesh,
        v_coords: list[tuple[float, float, float]],
        uvs: list[tuple[float, float]],
        mat_idx: int = 0,
    ) -> None:
        uv_layer = bm.loops.layers.uv.verify()
        vs = [bm.verts.new(c) for c in v_coords]
        f = bm.faces.new(vs)
        f.material_index = mat_idx
        for lp, uv in zip(f.loops, uvs):
            lp[uv_layer].uv = uv

    # 1. Limpieza puntual de vegetacion dentro de la huella del cobertizo
    veg_cleared: dict[str, int] = {}
    for vname in (
        "Vegetacion_GramaVerde_3D_Oeste",
        "Vegetacion_PastoSeco_3D_Oeste",
        "Vegetacion_Transicion_Grama_Tierra",
    ):
        ob_v = bpy.data.objects.get(vname)
        cleared = 0
        if ob_v is not None and ob_v.type == "MESH" and ob_v.data is not None:
            if ob_v.data.users > 1:
                ob_v.data = ob_v.data.copy()
            mw = ob_v.matrix_world.copy()
            mw_inv = mw.inverted_safe()
            for v in ob_v.data.vertices:
                pl = R_inv @ (mw @ v.co)
                if 30.25 <= pl.x <= 34.20 and -0.10 <= pl.y <= 6.55 and pl.z > -1.0:
                    pl.z -= 2.0
                    v.co = mw_inv @ (R @ pl)
                    cleared += 1
            if cleared:
                ob_v.data.update()
        veg_cleared[vname] = cleared

    created_objs: list[bpy.types.Object] = []

    # 2. Losa de piso / radier de concreto
    ob_losa = _get_or_create_box(
        "IUAC_SE_Cobertizo_Losa_Piso_L10_6",
        30.352, 34.090, 0.000, 6.488, -0.220, 0.006,
        mats["losa"], col, root, uv_scale_m=2.0,
    )
    enforce_up_z_normals(ob_losa, z_mid=-0.107)
    created_objs.append(ob_losa)

    # 3. Muros azules del cobertizo (caras Sur y Este, sin solapes de esquinas)
    wall_specs = [
        ("IUAC_SE_Cobertizo_Muro_S_O_L10_6", 30.351, 30.750, 0.000, 0.250, 0.006, 3.450),
        ("IUAC_SE_Cobertizo_Muro_S_Dintel_L10_6", 30.750, 32.150, 0.000, 0.250, 2.450, 3.450),
        ("IUAC_SE_Cobertizo_Muro_S_E_L10_6", 32.150, 33.840, 0.000, 0.250, 0.006, 3.450),
        ("IUAC_SE_Cobertizo_Muro_E_S_L10_6", 33.840, 34.090, 0.000, 4.750, 0.006, 3.450),
        ("IUAC_SE_Cobertizo_Muro_E_Dintel_L10_6", 33.840, 34.090, 4.750, 5.950, 2.450, 3.450),
        ("IUAC_SE_Cobertizo_Muro_E_N_L10_6", 33.840, 34.090, 5.950, 6.489, 0.006, 3.450),
    ]
    for wname, x0, x1, y0, y1, z0, z1 in wall_specs:
        ob_w = _get_or_create_box(wname, x0, x1, y0, y1, z0, z1, mats["muro"], col, root, uv_scale_m=4.0)
        created_objs.append(ob_w)

    # 4. Entrecalles horizontales blancas integradas (0.5 mm de despeje de cara de muro)
    bm_ec = bmesh.new()
    for bx in (
        (30.366, 34.105, -0.015, -0.0005, 2.830, 2.870),
        (30.366, 30.750, -0.015, -0.0005, 1.380, 1.420),
        (32.150, 34.105, -0.015, -0.0005, 1.380, 1.420),
        (34.0905, 34.105, 0.000, 6.474, 2.830, 2.870),
        (34.0905, 34.105, 0.000, 4.750, 1.380, 1.420),
        (34.0905, 34.105, 5.950, 6.474, 1.380, 1.420),
    ):
        _add_box_mat(bm_ec, *bx, mat_idx=0, uv_scale_m=2.0)
    ob_ec = _replace_mesh_obj("IUAC_SE_Cobertizo_Entrecalles_L10_6", bm_ec, [mats["ec"]], recalc_normals=True)
    created_objs.append(ob_ec)

    # 5. Techo rojo empotrado detras de albardilla (cero coplanaridad con muros azules)
    ob_techo = _get_or_create_box(
        "IUAC_SE_Cobertizo_Techo_Rojo_L10_6",
        30.352, 34.032, 0.058, 6.488, 3.340, 3.520,
        mats["techo"], col, root, uv_scale_m=4.0,
    )
    enforce_up_z_normals(ob_techo, z_mid=3.430)
    created_objs.append(ob_techo)

    # 6. Remate / albardilla perimetral en L (caras Sur y Este)
    bm_cp = bmesh.new()
    _add_box_mat(bm_cp, 30.352, 34.110, -0.020, 0.060, 3.452, 3.540, mat_idx=0, uv_scale_m=2.0)
    _add_box_mat(bm_cp, 34.030, 34.110, 0.060, 6.488, 3.452, 3.540, mat_idx=0, uv_scale_m=2.0)
    ob_coping = _replace_mesh_obj("IUAC_SE_Cobertizo_Coping_L10_6", bm_cp, [mats["coping"]], recalc_normals=True)
    enforce_up_z_normals(ob_coping, z_mid=3.496)
    created_objs.append(ob_coping)

    # 7. Dos puertas de reja metalica tipo cerca con portacandado y candado 3D
    def _build_chainlink_gate(
        name: str,
        axis: str,
        plane_c: float,
        span0: float,
        span1: float,
        hinge_at_span0: bool,
        out_sign: float,
    ) -> bpy.types.Object:
        bm = bmesh.new()
        bm.loops.layers.uv.verify()

        def _pt(s: float, d: float, z: float) -> tuple[float, float, float]:
            if axis == "Y":
                return (s, plane_c + d, z)
            return (plane_c + d, s, z)

        def _sbox(
            s0: float,
            s1: float,
            d0: float,
            d1: float,
            z0: float,
            z1: float,
            mat_idx: int = 0,
            bevel_offset: float = 0.0,
        ) -> None:
            if axis == "Y":
                _add_box_mat(
                    bm, s0, s1, plane_c + d0, plane_c + d1, z0, z1,
                    mat_idx=mat_idx, bevel_offset=bevel_offset,
                )
            else:
                _add_box_mat(
                    bm, plane_c + d0, plane_c + d1, s0, s1, z0, z1,
                    mat_idx=mat_idx, bevel_offset=bevel_offset,
                )

        # Marco fijo perimetral (4.5 x 4.5 cm, slot 0 acero galvanizado)
        _sbox(span0 + 0.001, span0 + 0.046, -0.0225, 0.0225, 0.007, 2.449, mat_idx=0)
        _sbox(span1 - 0.046, span1 - 0.001, -0.0225, 0.0225, 0.007, 2.449, mat_idx=0)
        _sbox(span0 + 0.046, span1 - 0.046, -0.0225, 0.0225, 2.404, 2.449, mat_idx=0)

        # Bastidor de hoja batiente (3.8 x 3.8 cm, holgura 1.2 cm)
        sL, sR = span0 + 0.058, span1 - 0.058
        zB, zT = 0.018, 2.392
        _sbox(sL, sL + 0.038, -0.019, 0.019, zB, zT, mat_idx=0)
        _sbox(sR - 0.038, sR, -0.019, 0.019, zB, zT, mat_idx=0)
        _sbox(sL + 0.038, sR - 0.038, -0.019, 0.019, zB, zB + 0.038, mat_idx=0)
        _sbox(sL + 0.038, sR - 0.038, -0.019, 0.019, zT - 0.038, zT, mat_idx=0)
        _sbox(sL + 0.038, sR - 0.038, -0.019, 0.019, 1.201, 1.239, mat_idx=0)

        # Riostra diagonal tubular en panel inferior (esquina inf bisagra -> intermedia cierre)
        if hinge_at_span0:
            diag_p0 = _pt(sL + 0.038, 0.0, 0.056)
            diag_p1 = _pt(sR - 0.038, 0.0, 1.201)
        else:
            diag_p0 = _pt(sR - 0.038, 0.0, 0.056)
            diag_p1 = _pt(sL + 0.038, 0.0, 1.201)
        _add_tube_mat(bm, diag_p0, diag_p1, 0.016, segs=10, mat_idx=0)

        # Malla ciclonica (1 solo quad centrado, UVs metricos 1:1, normal hacia out_sign)
        ms0, ms1 = sL + 0.036, sR - 0.036
        mz0, mz1 = zB + 0.036, zT - 0.036
        mw_m, mh_m = ms1 - ms0, mz1 - mz0
        _add_quad_uv_mat(
            bm,
            [_pt(ms0, 0.0, mz0), _pt(ms1, 0.0, mz0), _pt(ms1, 0.0, mz1), _pt(ms0, 0.0, mz1)],
            [(0.0, 0.0), (mw_m, 0.0), (mw_m, mh_m), (0.0, mh_m)],
            mat_idx=1,
        )

        # 3 bisagras cilindricas (O 2.2 cm x 9 cm) + aletas de soldadura
        s_hinge = span0 + 0.052 if hinge_at_span0 else span1 - 0.052
        d_hinge = out_sign * 0.024
        for zh in (0.30, 1.22, 2.15):
            _add_tube_mat(
                bm, _pt(s_hinge, d_hinge, zh - 0.045), _pt(s_hinge, d_hinge, zh + 0.045),
                0.011, segs=12, mat_idx=0,
            )
            _sbox(s_hinge - 0.018, s_hinge, out_sign * 0.016, out_sign * 0.024, zh - 0.014, zh + 0.014, mat_idx=0)
            _sbox(s_hinge, s_hinge + 0.018, out_sign * 0.016, out_sign * 0.024, zh - 0.014, zh + 0.014, mat_idx=0)

        # Arreglo portacandado + candado 3D a Z = 1.150 m en lado de cierre
        s_gap = span1 - 0.052 if hinge_at_span0 else span0 + 0.052
        # Dos pletinas/orejas enfrentadas (4.4 x 5.0 x 0.6 cm)
        _sbox(s_gap - 0.012, s_gap - 0.006, out_sign * 0.020, out_sign * 0.064, 1.125, 1.175, mat_idx=0)
        _sbox(s_gap + 0.006, s_gap + 0.012, out_sign * 0.020, out_sign * 0.064, 1.125, 1.175, mat_idx=0)
        # Placas base soldadas al marco y bastidor
        _sbox(s_gap - 0.026, s_gap - 0.006, out_sign * 0.019, out_sign * 0.026, 1.115, 1.185, mat_idx=0)
        _sbox(s_gap + 0.006, s_gap + 0.026, out_sign * 0.019, out_sign * 0.026, 1.115, 1.185, mat_idx=0)
        # Pasador cilindrico horizontal atravesando ambas orejas
        _add_tube_mat(
            bm, _pt(s_gap - 0.020, out_sign * 0.048, 1.150), _pt(s_gap + 0.020, out_sign * 0.048, 1.150),
            0.005, segs=10, mat_idx=0,
        )

        # Candado 3D visible: cuerpo biselado de laton (slot 2) + arco U de acero (slot 3)
        d_lock = out_sign * 0.056
        _sbox(
            s_gap - 0.0275, s_gap + 0.0275, d_lock - 0.011, d_lock + 0.011, 1.060, 1.105,
            mat_idx=2, bevel_offset=0.003,
        )
        sh_pts = [
            _pt(s_gap - 0.015, d_lock, 1.103),
            _pt(s_gap - 0.015, d_lock, 1.142),
        ]
        n_arc = 8
        for k in range(1, n_arc):
            ang = math.pi - (math.pi * k / n_arc)
            sh_pts.append(_pt(s_gap + 0.015 * math.cos(ang), d_lock, 1.142 + 0.016 * math.sin(ang)))
        sh_pts.append(_pt(s_gap + 0.015, d_lock, 1.142))
        sh_pts.append(_pt(s_gap + 0.015, d_lock, 1.103))
        for i in range(len(sh_pts) - 1):
            _add_tube_mat(bm, sh_pts[i], sh_pts[i + 1], 0.0045, segs=8, mat_idx=3)

        return _replace_mesh_obj(
            name,
            bm,
            [mats["galv"], mats["malla"], mat_laton, mats["acero"]],
            recalc_normals=False,
        )

    ob_puerta_s = _build_chainlink_gate(
        "IUAC_SE_Cobertizo_Puerta_S_L10_6", "Y", 0.080, 30.750, 32.150, True, -1.0,
    )
    ob_puerta_e = _build_chainlink_gate(
        "IUAC_SE_Cobertizo_Puerta_E_L10_6", "X", 34.010, 4.750, 5.950, False, 1.0,
    )
    created_objs.extend([ob_puerta_s, ob_puerta_e])

    # 8. Empalme de cierre de la cerca perimetral (cotas locales reales de Cerca_Perimetral_Hangares_*)
    rail_zs_local = (0.260, 1.195, 2.170)
    bm_fc = bmesh.new()
    bm_fc.loops.layers.uv.verify()
    for rz in rail_zs_local:
        _add_tube_mat(bm_fc, (34.090, 3.468, rz), (34.755, 3.348, rz), 0.019, segs=10, mat_idx=0)
    # Poste de anclaje al muro Este + brazo inclinado de puas
    _add_tube_mat(bm_fc, (34.116, 3.463, -0.220), (34.116, 3.463, 2.245), 0.026, segs=10, mat_idx=0)
    _add_tube_mat(bm_fc, (34.116, 3.463, 2.215), (34.174, 3.783, 2.570), 0.020, segs=8, mat_idx=0)
    # Pano de malla ciclonica (1 solo quad, UV metrico 1:1)
    fc_len = math.hypot(34.753 - 34.092, 3.348 - 3.468)
    fc_h = 2.170 - (-0.025)
    _add_quad_uv_mat(
        bm_fc,
        [(34.092, 3.468, -0.025), (34.753, 3.348, -0.025), (34.753, 3.348, 2.170), (34.092, 3.468, 2.170)],
        [(0.0, 0.0), (fc_len, 0.0), (fc_len, fc_h), (0.0, fc_h)],
        mat_idx=1,
    )
    # 3 hilos de alambre de puas conectados al milimetro con los extremos existentes
    for p0, p1 in (
        ((34.090, 3.574, 2.352), (34.774, 3.454, 2.352)),
        ((34.090, 3.683, 2.463), (34.794, 3.563, 2.463)),
        ((34.090, 3.788, 2.570), (34.813, 3.668, 2.570)),
    ):
        _add_tube_mat(bm_fc, p0, p1, 0.008, segs=6, mat_idx=2)
    # Zocalo / cimiento de concreto (despejado -2 mm antes del brocal amarillo en X=34.730)
    _add_oriented_box_mat(bm_fc, 34.092, 3.468, 34.728, 3.353, 0.10, -0.220, 0.020, mat_idx=3)

    ob_cerca = _replace_mesh_obj(
        "IUAC_SE_Cobertizo_Empalme_Cerca_L10_6",
        bm_fc,
        [mats["galv"], mats["malla"], mats["puas"], mats["zocalo"]],
        recalc_normals=False,
    )
    created_objs.append(ob_cerca)

    # 9. Extender Acera_Frontal_IUAC y Acera_Frontal_IUAC_Brocal_Der al ras del final Este del minicobertizo (X=34.090)
    acera_ext_verts_moved = 0
    acera_x_max_after = None
    ob_acera = bpy.data.objects.get("Acera_Frontal_IUAC")
    if ob_acera is not None and ob_acera.type == "MESH" and ob_acera.data is not None:
        mw_a = ob_acera.matrix_world
        mw_a_inv = mw_a.inverted()
        max_x_a = -1e9
        for v in ob_acera.data.vertices:
            lp = R_inv @ (mw_a @ v.co)
            if lp.x > 32.0:
                lp.x = 34.088
                v.co = mw_a_inv @ (R @ lp)
                acera_ext_verts_moved += 1
            if lp.x > max_x_a:
                max_x_a = lp.x
        ob_acera.data.update()
        acera_x_max_after = round(float(max_x_a), 4)

    brocal_ext_verts_moved = 0
    brocal_x_max_after = None
    ob_brocal = bpy.data.objects.get("Acera_Frontal_IUAC_Brocal_Der")
    if ob_brocal is not None and ob_brocal.type == "MESH" and ob_brocal.data is not None:
        mw_b = ob_brocal.matrix_world
        mw_b_inv = mw_b.inverted()
        max_x_b = -1e9
        for v in ob_brocal.data.vertices:
            lp = R_inv @ (mw_b @ v.co)
            if lp.x > 32.0:
                lp.x = 34.090
                v.co = mw_b_inv @ (R @ lp)
                brocal_ext_verts_moved += 1
            if lp.x > max_x_b:
                max_x_b = lp.x
        ob_brocal.data.update()
        brocal_x_max_after = round(float(max_x_b), 4)

    bpy.context.view_layer.update()
    imgs_after = len(bpy.data.images)
    assert imgs_after == imgs_before, f"Se agregaron {imgs_after - imgs_before} imagenes no permitidas"

    # Metricas y despejes reales
    bbs = [_local_bbox(o, R_inv) for o in created_objs]
    union_bb = [
        round(min(b[0] for b in bbs), 4),
        round(max(b[1] for b in bbs), 4),
        round(min(b[2] for b in bbs), 4),
        round(max(b[3] for b in bbs), 4),
        round(min(b[4] for b in bbs), 4),
        round(max(b[5] for b in bbs), 4),
    ]
    ob_sal = bpy.data.objects.get("IUAC_Este_Saliente_Ventana")
    ob_alero = bpy.data.objects.get("IUAC_Alero_Gris_Volado")
    bb_techo = _local_bbox(ob_techo, R_inv)
    bb_coping = _local_bbox(ob_coping, R_inv)
    clr_sal = round(bb_techo[4] - _local_bbox(ob_sal, R_inv)[5], 4) if ob_sal else None
    clr_alero_techo = round(_local_bbox(ob_alero, R_inv)[4] - bb_techo[5], 4) if ob_alero else None
    clr_alero_coping = round(_local_bbox(ob_alero, R_inv)[4] - bb_coping[5], 4) if ob_alero else None

    return {
        "objects_created": [o.name for o in created_objs],
        "objects_count": len(created_objs),
        "collection": col.name,
        "bbox_local": union_bb,
        "clearance_saliente_ventana_m": clr_sal,
        "clearance_alero_gris_techo_m": clr_alero_techo,
        "clearance_alero_gris_coping_m": clr_alero_coping,
        "veg_verts_cleared": veg_cleared,
        "veg_verts_cleared_total": sum(veg_cleared.values()),
        "fence_tie_in_local_rail_z": list(rail_zs_local),
        "padlock_material": mat_laton_name,
        "acera_ext_verts_moved": acera_ext_verts_moved,
        "brocal_ext_verts_moved": brocal_ext_verts_moved,
        "acera_x_max_after": acera_x_max_after,
        "brocal_x_max_after": brocal_x_max_after,
        "new_images": imgs_after - imgs_before,
    }


def fix_pa1_alfa_bravo_windows_and_ceiling(
    root: bpy.types.Object, R: Matrix, R_inv: Matrix
) -> dict[str, Any]:
    """Baja el antepecho de PA1/PA_Central a Z=5.270 m y alinea el cielo raso a 1.20x0.60 m en Alfa y Pasillo A/B."""
    import statistics

    imgs_before = len(bpy.data.images)
    Z_NEW = 5.270
    Z_SILL_BOT = 5.245
    Z_VIDRIO_BOT = 5.310
    Z_CURTAIN_BOT = 5.280
    DESK_TOP_Z = 5.212

    def _get_mesh_obj(name: str) -> tuple[bpy.types.Object, Matrix, Matrix]:
        ob = bpy.data.objects.get(name)
        assert ob is not None and ob.type == "MESH" and ob.data is not None, f"Falta malla: {name}"
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        mw = ob.matrix_world.copy()
        return ob, mw, mw.inverted_safe()

    def _set_verts_z_where(name: str, pred: Any, target_z: float) -> int:
        ob, mw, mw_inv = _get_mesh_obj(name)
        changed = 0
        for v in ob.data.vertices:
            lp = R_inv @ (mw @ v.co)
            if pred(lp.z) and abs(lp.z - target_z) > 1e-6:
                lp.z = target_z
                v.co = mw_inv @ (R @ lp)
                changed += 1
        if changed:
            ob.data.update()
        return changed

    def _shift_all_verts_z_to_max(name: str, target_max_z: float) -> tuple[float, float]:
        ob, mw, mw_inv = _get_mesh_obj(name)
        lps = [R_inv @ (mw @ v.co) for v in ob.data.vertices]
        cur_max = max(p.z for p in lps)
        dz = target_max_z - cur_max
        if abs(dz) > 1e-6:
            for v, lp in zip(ob.data.vertices, lps):
                lp.z += dz
                v.co = mw_inv @ (R @ lp)
            ob.data.update()
        lps_after = [R_inv @ (mw @ v.co) for v in ob.data.vertices]
        return (round(min(p.z for p in lps_after), 4), round(max(p.z for p in lps_after), 4))

    def _apply_box_uv(bm: bmesh.types.BMesh, uv_scale_m: float) -> None:
        uv_layer = bm.loops.layers.uv.verify()
        for f in bm.faces:
            f.normal_update()
            n = f.normal
            for lp in f.loops:
                co = lp.vert.co
                if abs(n.z) >= 0.7:
                    lp[uv_layer].uv = (co.x / uv_scale_m, co.y / uv_scale_m)
                elif abs(n.x) >= 0.7:
                    lp[uv_layer].uv = (co.y / uv_scale_m, co.z / uv_scale_m)
                else:
                    lp[uv_layer].uv = (co.x / uv_scale_m, co.z / uv_scale_m)

    def _add_box_root(bm: bmesh.types.BMesh, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> None:
        cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
        sx, sy, sz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
        bmesh.ops.create_cube(
            bm,
            size=1.0,
            matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0)),
        )

    def _write_root_bm_to_obj(ob: bpy.types.Object, bm: bmesh.types.BMesh, uv_scale_m: float) -> None:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        _apply_box_uv(bm, uv_scale_m)
        to_obj = (R_inv @ ob.matrix_world).inverted_safe()
        bmesh.ops.transform(bm, matrix=to_obj, verts=bm.verts)
        bm.normal_update()
        bm.to_mesh(ob.data)
        bm.free()
        ob.data.update()

    # 1.1 Interior — Alfa, Bravo y Pasillo A/B
    win_bot_z: dict[str, float] = {}
    ante_names = (
        "Alfa_Muro_Sur_Ante_Win1",
        "Alfa_Muro_Sur_Ante_Win2",
        "PasAB_Muro_Sur_Ante_Win3",
        "Bravo_Muro_Sur_Ante_Win4",
        "Bravo_Muro_Sur_Ante_Win5",
    )
    for nm in ante_names:
        _set_verts_z_where(nm, lambda z: z > 5.20, Z_NEW)
        ob, mw, _ = _get_mesh_obj(nm)
        win_bot_z[nm] = round(max((R_inv @ (mw @ v.co)).z for v in ob.data.vertices), 4)

    sill_ranges: dict[str, list[float]] = {}
    for nm in (
        "Alfa_Win1_Derrame_Sill",
        "Alfa_Win2_Derrame_Sill",
        "PasAB_Win3_Derrame_Sill",
        "Bravo_Derrame_Win4_Sill",
        "Bravo_Derrame_Win5_Sill",
    ):
        z0, z1 = _shift_all_verts_z_to_max(nm, Z_NEW)
        sill_ranges[nm] = [z0, z1]

    for nm in (
        "Alfa_Win1_Derrame_JambO",
        "Alfa_Win1_Derrame_JambE",
        "Alfa_Win2_Derrame_JambO",
        "Alfa_Win2_Derrame_JambE",
        "PasAB_Win3_Derrame_JambO",
        "PasAB_Win3_Derrame_JambE",
        "Bravo_Derrame_Win4_JambO",
        "Bravo_Derrame_Win4_JambE",
        "Bravo_Derrame_Win5_JambO",
        "Bravo_Derrame_Win5_JambE",
    ):
        _set_verts_z_where(nm, lambda z: z < 5.50, Z_SILL_BOT)

    curtains_z_bot: dict[str, float] = {}
    for nm in (
        "PA1_Alfa_Cortina_Sur_1",
        "PA1_Alfa_Cortina_Sur_2",
        "PA1_PasAB_Cortina_Sur",
        "Bravo_Cortina_Sur_Win4",
        "Bravo_Cortina_Sur_Win5",
    ):
        ob, mw, mw_inv = _get_mesh_obj(nm)
        lps = [R_inv @ (mw @ v.co) for v in ob.data.vertices]
        z_min = min(p.z for p in lps)
        z_max = max(p.z for p in lps)
        if abs(z_min - Z_CURTAIN_BOT) > 1e-6:
            scale_z = (z_max - Z_CURTAIN_BOT) / max(z_max - z_min, 1e-4)
            for v, lp in zip(ob.data.vertices, lps):
                lp.z = z_max - (z_max - lp.z) * scale_z
                v.co = mw_inv @ (R @ lp)
            ob.data.update()
        curtains_z_bot[nm] = round(min((R_inv @ (mw @ v.co)).z for v in ob.data.vertices), 4)

    # 1.2 Exterior — Fachada Sur PA_Central
    _set_verts_z_where("PA_Central_Base", lambda z: z > 5.00, Z_NEW)
    ob_base, mw_base, _ = _get_mesh_obj("PA_Central_Base")
    win_bot_z["PA_Central_Base"] = round(max((R_inv @ (mw_base @ v.co)).z for v in ob_base.data.vertices), 4)

    for nm in (
        "PA_Central_Pilar_1",
        "PA_Central_Pilar_2",
        "PA_Central_Pilar_3",
        "PA_Central_Pilar_4",
        "PA_Central_Pilar_5",
        "PA_Central_Pilar_6",
        "PA_Central_Lat_Oeste",
        "PA_Central_Lat_Este",
    ):
        _set_verts_z_where(nm, lambda z: z < 5.60, Z_NEW)

    for idx in range(1, 6):
        mname = f"PA_Central_Ventana_{idx:02d}_Marco"
        ob_m, mw_m, mw_m_inv = _get_mesh_obj(mname)
        lps = [R_inv @ (mw_m @ v.co) for v in ob_m.data.vertices]
        cur_zmin = min(p.z for p in lps)
        dz = Z_NEW - cur_zmin
        if abs(dz) > 1e-6:
            for v, lp in zip(ob_m.data.vertices, lps):
                if lp.z <= cur_zmin + 0.045:
                    lp.z += dz
                    v.co = mw_m_inv @ (R @ lp)
            ob_m.data.update()
        win_bot_z[mname] = round(min((R_inv @ (mw_m @ v.co)).z for v in ob_m.data.vertices), 4)

        vname = f"PA_Central_Ventana_{idx:02d}_Vidrio"
        _set_verts_z_where(vname, lambda z: z < 5.60, Z_VIDRIO_BOT)

    marco_inf_z = list(_shift_all_verts_z_to_max("PA_Central_Marco_Relieve_Inf", Z_NEW))
    _set_verts_z_where("PA_Central_Marco_Relieve_Izq", lambda z: z < 5.60, Z_NEW)
    _set_verts_z_where("PA_Central_Marco_Relieve_Der", lambda z: z < 5.60, Z_NEW)

    # Reconstruir PA_Central_Entrecalle_535 en 2 tramos laterales sobre muro ciego
    ob_ec, mw_ec, _ = _get_mesh_obj("PA_Central_Entrecalle_535")
    bm_ec = bmesh.new()
    _add_box_root(bm_ec, -21.250, -20.250, -2.452, -2.438, 5.336, 5.364)
    _add_box_root(bm_ec, -7.450, -6.180, -2.452, -2.438, 5.336, 5.364)
    _write_root_bm_to_obj(ob_ec, bm_ec, uv_scale_m=2.0)
    ec_xs = [(R_inv @ (mw_ec @ v.co)).x for v in ob_ec.data.vertices]
    entrecalle_clear = not any(-20.249 < x < -7.451 for x in ec_xs)
    assert entrecalle_clear, "PA_Central_Entrecalle_535 aun invade los vidrios"

    # 2. Cielo raso modular (tile_x = 1.20 m, tile_y = 0.60 m)
    def _rebuild_ceiling_grid(
        name: str,
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        x_bars: list[float],
        y_bars: list[float],
    ) -> None:
        ob_g, _, _ = _get_mesh_obj(name)
        half_w = 0.012
        bm = bmesh.new()
        for bx in x_bars:
            _add_box_root(bm, bx - half_w, bx + half_w, y0, y1, 7.130, 7.146)
        for by in y_bars:
            _add_box_root(bm, x0, x1, by - half_w, by + half_w, 7.132, 7.146)
        _write_root_bm_to_obj(ob_g, bm, uv_scale_m=0.5)

    def _measure_grid_steps(name: str) -> list[float]:
        ob_g, mw_g, _ = _get_mesh_obj(name)
        bm = bmesh.new()
        bm.from_mesh(ob_g.data)
        visited: set[bmesh.types.BMFace] = set()
        xs_c: list[float] = []
        ys_c: list[float] = []
        for f in bm.faces:
            if f in visited:
                continue
            stack = [f]
            comp = []
            visited.add(f)
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for e in cur.edges:
                    for lf in e.link_faces:
                        if lf not in visited:
                            visited.add(lf)
                            stack.append(lf)
            lps = [R_inv @ (mw_g @ v.co) for cf in comp for v in cf.verts]
            dx = max(p.x for p in lps) - min(p.x for p in lps)
            dy = max(p.y for p in lps) - min(p.y for p in lps)
            if dx < 0.08 and dy > 0.5:
                xs_c.append(0.5 * (min(p.x for p in lps) + max(p.x for p in lps)))
            elif dy < 0.08 and dx > 0.5:
                ys_c.append(0.5 * (min(p.y for p in lps) + max(p.y for p in lps)))
        bm.free()
        xs_c.sort()
        ys_c.sort()
        sx = statistics.median([xs_c[i + 1] - xs_c[i] for i in range(len(xs_c) - 1)]) if len(xs_c) > 1 else 0.0
        sy = statistics.median([ys_c[i + 1] - ys_c[i] for i in range(len(ys_c) - 1)]) if len(ys_c) > 1 else 0.0
        return [round(sx, 4), round(sy, 4)]

    y_bars_pa1 = [-1.930, -1.330, -0.730, -0.130, 0.470, 1.070, 1.670, 2.270]
    _rebuild_ceiling_grid(
        "Techo_Alfa_Grid",
        -20.970, -15.130, -2.240, 2.580,
        [-19.770, -18.570, -17.370, -16.170],
        y_bars_pa1,
    )
    _rebuild_ceiling_grid(
        "Techo_PasAB_Grid",
        -15.070, -12.970, -2.240, 2.580,
        [-14.620, -13.420],
        y_bars_pa1,
    )
    ceiling_steps = {
        "alfa": _measure_grid_steps("Techo_Alfa_Grid"),
        "pasab": _measure_grid_steps("Techo_PasAB_Grid"),
        "bravo": _measure_grid_steps("Techo_Bravo_Grid"),
    }
    for k, (sx, sy) in ceiling_steps.items():
        assert abs(sx - 1.20) < 0.01 and abs(sy - 0.60) < 0.01, f"Paso de cielo raso invalido en {k}: {sx}x{sy}"

    # 3. Verificacion de raycast a Z=5.320 hacia -Y (debe golpear cortina/vidrio, no muro)
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ray_dir = (R.to_3x3() @ Vector((0.0, -1.0, 0.0))).normalized()
    ray_checks = []
    for wlbl, wx in (("Win1", -19.075), ("Win2", -16.525), ("Win4", -11.475), ("Win5", -8.725)):
        origin = R @ Vector((wx, -1.50, 5.320))
        hit, _loc, _nrm, _idx, h_ob, _hmw = bpy.context.scene.ray_cast(deps, origin, ray_dir, distance=2.0)
        hname = h_ob.name if (hit and h_ob is not None) else ""
        ok = bool(hit and ("Cortina" in hname or "Vidrio" in hname) and "PA_Central_Base" not in hname and "Ante" not in hname)
        ray_checks.append({"win": wlbl, "hit_obj": hname, "ok": ok})
        assert ok, f"Raycast Z=5.320 fallo en {wlbl}: hit={hname!r}"

    imgs_after = len(bpy.data.images)
    assert imgs_after == imgs_before, f"Se agregaron {imgs_after - imgs_before} imagenes no permitidas"

    return {
        "win_bot_z_alfa_bravo_pasab_ext": win_bot_z,
        "sill_ranges_z": sill_ranges,
        "clearance_above_desk_top_m": round(Z_NEW - DESK_TOP_Z, 4),
        "curtains_z_bot": curtains_z_bot,
        "marco_relieve_inf_z": marco_inf_z,
        "entrecalle_535_clear_of_glass": entrecalle_clear,
        "ceiling_steps_m": ceiling_steps,
        "raycast_z532_check": ray_checks,
        "new_images": imgs_after - imgs_before,
    }


def _hash_node_tree(nt: Any) -> str:
    import hashlib

    h = hashlib.sha256()
    if nt is None:
        return h.hexdigest()
    nodes_ser = []
    for n in sorted(nt.nodes, key=lambda x: x.name):
        inps = []
        for inp in n.inputs:
            if inp.is_linked or not hasattr(inp, "default_value"):
                continue
            dv = inp.default_value
            if isinstance(dv, (int, float, bool)):
                inps.append((inp.name, round(float(dv), 6)))
            elif isinstance(dv, str):
                inps.append((inp.name, dv))
            else:
                try:
                    inps.append((inp.name, tuple(round(float(v), 6) for v in dv)))
                except TypeError:
                    pass
        im_nm = ""
        im = getattr(n, "image", None)
        if im is not None:
            im_nm = im.name
        nodes_ser.append((n.name, n.type, inps, im_nm))
    links_ser = sorted(
        (lk.from_node.name, lk.from_socket.name, lk.to_node.name, lk.to_socket.name)
        for lk in nt.links
    )
    h.update(json.dumps({"n": nodes_ser, "l": links_ser}, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def _hash_sun(ob: Any) -> str:
    import hashlib

    h = hashlib.sha256()
    if ob is None or ob.type != "LIGHT":
        return h.hexdigest()
    payload = {
        "energy": round(float(ob.data.energy), 6),
        "color": [round(float(c), 6) for c in ob.data.color],
        "angle": round(float(getattr(ob.data, "angle", 0.0)), 6),
        "mw": [round(float(v), 6) for row in ob.matrix_world for v in row],
    }
    h.update(json.dumps(payload, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def _hash_all_geom_and_non_target_faces(target_faces_by_obj: dict[str, set[int]]) -> tuple[str, str]:
    import hashlib
    import numpy as np

    hg = hashlib.sha256()
    hf = hashlib.sha256()
    seen_meshes: set[str] = set()
    for ob in sorted(bpy.data.objects, key=lambda o: o.name):
        if ob.type != "MESH" or ob.data is None:
            continue
        me = ob.data
        if me.name not in seen_meshes:
            seen_meshes.add(me.name)
            hg.update(me.name.encode("utf-8"))
            nv = len(me.vertices)
            if nv:
                co = np.empty(nv * 3, dtype=np.float32)
                me.vertices.foreach_get("co", co)
                hg.update(co.tobytes())
            if me.uv_layers.active is not None:
                nuv = len(me.uv_layers.active.data)
                if nuv:
                    uv = np.empty(nuv * 2, dtype=np.float32)
                    me.uv_layers.active.data.foreach_get("uv", uv)
                    hg.update(uv.tobytes())
        # Indices de material en caras NO objetivo
        np_cnt = len(me.polygons)
        if np_cnt:
            mi = np.empty(np_cnt, dtype=np.int32)
            me.polygons.foreach_get("material_index", mi)
            tset = target_faces_by_obj.get(ob.name)
            if tset:
                mask = np.ones(np_cnt, dtype=bool)
                for fi in tset:
                    if 0 <= fi < np_cnt:
                        mask[fi] = False
                mi_non = mi[mask]
            else:
                mi_non = mi
            hf.update(ob.name.encode("utf-8"))
            hf.update(mi_non.tobytes())
    return hg.hexdigest(), hf.hexdigest()


def fix_airside_north_sidewalk_and_remove_dirt_car(
    root: bpy.types.Object, R: Matrix, R_inv: Matrix
) -> dict[str, Any]:
    """Oculta el vehiculo sobre tierra (GaritaNE_PatioOeste_Vehiculo_Gris) y crea acera norte con INT_FINAL_Zocalo_Concreto."""
    car = bpy.data.objects.get("GaritaNE_PatioOeste_Vehiculo_Gris")
    assert car is not None, "Falta GaritaNE_PatioOeste_Vehiculo_Gris"
    car.hide_viewport = True
    car.hide_render = True

    mat_conc = bpy.data.materials.get("INT_FINAL_Zocalo_Concreto")
    assert mat_conc is not None, "Falta material INT_FINAL_Zocalo_Concreto"

    col_air = bpy.data.collections.get("05_Ext_Fachada_Airside")
    assert col_air is not None, "Falta coleccion 05_Ext_Fachada_Airside"

    sw_name = "Airside_Acera_Norte_Concreto_L10_6"
    old_sw = bpy.data.objects.get(sw_name)
    if old_sw is not None:
        old_me = old_sw.data
        bpy.data.objects.remove(old_sw, do_unlink=True)
        if old_me and old_me.users == 0:
            bpy.data.meshes.remove(old_me)

    x_min, x_max = -28.05, 21.20
    y_south = 45.35
    y_n0 = 47.574 + 0.041304 * x_min + 0.13
    y_n1 = 47.574 + 0.041304 * x_max + 0.13
    z_bot, z_top = -0.250, -0.004

    bm = bmesh.new()
    v_b0 = bm.verts.new(Vector((x_min, y_south, z_bot)))
    v_b1 = bm.verts.new(Vector((x_max, y_south, z_bot)))
    v_b2 = bm.verts.new(Vector((x_max, y_n1, z_bot)))
    v_b3 = bm.verts.new(Vector((x_min, y_n0, z_bot)))
    v_t0 = bm.verts.new(Vector((x_min, y_south, z_top)))
    v_t1 = bm.verts.new(Vector((x_max, y_south, z_top)))
    v_t2 = bm.verts.new(Vector((x_max, y_n1, z_top)))
    v_t3 = bm.verts.new(Vector((x_min, y_n0, z_top)))

    bm.faces.new([v_t0, v_t1, v_t2, v_t3])
    bm.faces.new([v_b0, v_b3, v_b2, v_b1])
    bm.faces.new([v_b0, v_b1, v_t1, v_t0])
    bm.faces.new([v_b1, v_b2, v_t2, v_t1])
    bm.faces.new([v_b2, v_b3, v_t3, v_t2])
    bm.faces.new([v_b3, v_b0, v_t0, v_t3])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    uv_layer = bm.loops.layers.uv.verify()
    top_nz_ok = False
    for f in bm.faces:
        f.material_index = 0
        f.normal_update()
        n = f.normal
        if n.z > 0.99:
            top_nz_ok = True
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (co.x / 2.0, co.y / 2.0)
            elif ax >= ay:
                lp[uv_layer].uv = (co.y / 2.0, co.z / 2.0)
            else:
                lp[uv_layer].uv = (co.x / 2.0, co.z / 2.0)
    assert top_nz_ok, "La cara superior de Airside_Acera_Norte_Concreto_L10_6 no apunta a +Z"

    me = bpy.data.meshes.new(f"{sw_name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_conc)
    ob_sw = bpy.data.objects.new(sw_name, me)
    col_air.objects.link(ob_sw)
    ob_sw.parent = root
    ob_sw.matrix_parent_inverse = Matrix.Identity(4)
    ob_sw.matrix_basis = Matrix.Identity(4)
    me.update()

    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    sc = bpy.context.scene
    down_w = (R.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
    ortho_hits: list[dict[str, Any]] = []
    for x in range(-27, 25):
        for yi in range(0, 8):
            y = 45.6 + yi * 0.4
            ok, hloc, _hn, _hi, hob, _hm = sc.ray_cast(dg, R @ Vector((float(x), y, 1.5)), down_w, distance=5.0)
            if ok and hob is not None and "Ortofoto" in hob.name:
                hl = R_inv @ hloc
                ortho_hits.append({"x": x, "y": round(y, 2), "hit": hob.name, "z": round(hl.z, 3)})

    return {
        "car_hidden": bool(car.hide_viewport and car.hide_render),
        "car_object": car.name,
        "sidewalk_object": sw_name,
        "sidewalk_material": mat_conc.name,
        "collection": col_air.name,
        "x_range": [x_min, x_max],
        "y_south": y_south,
        "y_north_range": [round(y_n0, 3), round(y_n1, 3)],
        "z_range": [z_bot, z_top],
        "exposed_ortho_hits": len(ortho_hits),
        "exposed_ortho_samples": ortho_hits[:10],
        "new_images": 0,
    }


def _clone_material_node_tree(src_mat: bpy.types.Material, dst_mat: bpy.types.Material) -> None:
    """Clona de forma exacta el grafo de nodos de `src_mat` en `dst_mat` (Blender 3.6/4.5)."""
    assert src_mat.use_nodes and src_mat.node_tree is not None, f"Material origen sin nodos: {src_mat.name}"
    src_nt = src_mat.node_tree
    dst_mat.use_nodes = True
    dst_nt = dst_mat.node_tree
    dst_nt.nodes.clear()

    node_map: dict[str, bpy.types.Node] = {}
    # Pasada 1: crear nodos y copiar propiedades especificas ANTES de valores/enlaces
    for sn in src_nt.nodes:
        dn = dst_nt.nodes.new(sn.bl_idname)
        dn.name = sn.name
        dn.label = sn.label
        for prop in ("width", "height", "hide", "mute", "use_custom_color"):
            if hasattr(sn, prop) and hasattr(dn, prop):
                setattr(dn, prop, getattr(sn, prop))
        if getattr(sn, "use_custom_color", False) and hasattr(sn, "color") and hasattr(dn, "color"):
            dn.color = tuple(sn.color)

        nt_type = sn.type
        if nt_type == "GROUP":
            dn.node_tree = sn.node_tree
        elif nt_type == "TEX_IMAGE":
            dn.image = sn.image
            for prop in ("projection", "interpolation", "extension", "projection_blend"):
                if hasattr(sn, prop) and hasattr(dn, prop):
                    setattr(dn, prop, getattr(sn, prop))
        elif nt_type == "MIX":
            if hasattr(sn, "data_type") and hasattr(dn, "data_type"):
                dn.data_type = sn.data_type
            for prop in ("blend_type", "clamp_factor", "clamp_result", "factor_mode"):
                if hasattr(sn, prop) and hasattr(dn, prop):
                    setattr(dn, prop, getattr(sn, prop))
        elif nt_type == "MIX_RGB":
            for prop in ("blend_type", "use_clamp"):
                if hasattr(sn, prop) and hasattr(dn, prop):
                    setattr(dn, prop, getattr(sn, prop))
        elif nt_type in ("MATH", "VECT_MATH"):
            for prop in ("operation", "use_clamp"):
                if hasattr(sn, prop) and hasattr(dn, prop):
                    setattr(dn, prop, getattr(sn, prop))
        elif nt_type == "MAP_RANGE":
            for prop in ("data_type", "interpolation_type", "clamp"):
                if hasattr(sn, prop) and hasattr(dn, prop):
                    setattr(dn, prop, getattr(sn, prop))
        elif nt_type == "VALTORGB":
            scr = sn.color_ramp
            dcr = dn.color_ramp
            for prop in ("color_mode", "interpolation", "hue_interpolation"):
                if hasattr(scr, prop) and hasattr(dcr, prop):
                    setattr(dcr, prop, getattr(scr, prop))
            while len(dcr.elements) > len(scr.elements):
                dcr.elements.remove(dcr.elements[-1])
            while len(dcr.elements) < len(scr.elements):
                dcr.elements.new(0.5)
            for se, de in zip(scr.elements, dcr.elements):
                de.position = se.position
                de.color = tuple(se.color)
        elif nt_type == "MAPPING":
            if hasattr(sn, "vector_type") and hasattr(dn, "vector_type"):
                dn.vector_type = sn.vector_type
        elif nt_type == "TEX_NOISE":
            if hasattr(sn, "noise_dimensions") and hasattr(dn, "noise_dimensions"):
                dn.noise_dimensions = sn.noise_dimensions
        elif nt_type == "TEX_VORONOI":
            for prop in ("voronoi_dimensions", "feature", "distance"):
                if hasattr(sn, prop) and hasattr(dn, prop):
                    setattr(dn, prop, getattr(sn, prop))
        elif nt_type == "AMBIENT_OCCLUSION":
            for prop in ("samples", "inside", "only_local"):
                if hasattr(sn, prop) and hasattr(dn, prop):
                    setattr(dn, prop, getattr(sn, prop))
        elif nt_type == "BEVEL":
            if hasattr(sn, "samples") and hasattr(dn, "samples"):
                dn.samples = sn.samples
        elif nt_type == "BUMP":
            if hasattr(sn, "invert") and hasattr(dn, "invert"):
                dn.invert = sn.invert
        elif nt_type == "NORMAL_MAP":
            for prop in ("space", "uv_map"):
                if hasattr(sn, prop) and hasattr(dn, prop):
                    setattr(dn, prop, getattr(sn, prop))
        elif nt_type == "DISPLACEMENT":
            if hasattr(sn, "space") and hasattr(dn, "space"):
                dn.space = sn.space
        elif nt_type == "OUTPUT_MATERIAL":
            if hasattr(sn, "is_active_output") and hasattr(dn, "is_active_output"):
                dn.is_active_output = sn.is_active_output

        node_map[sn.name] = dn

    # Pasada 2: jerarquia de Frames y ubicaciones exactas
    for sn in src_nt.nodes:
        dn = node_map[sn.name]
        if sn.parent is not None and sn.parent.name in node_map:
            dn.parent = node_map[sn.parent.name]
    for sn in src_nt.nodes:
        node_map[sn.name].location = tuple(sn.location)

    # Pasada 3: copiar default_value por indice de socket (crucial para ShaderNodeMix)
    for sn in src_nt.nodes:
        dn = node_map[sn.name]
        for idx, si in enumerate(sn.inputs):
            if idx >= len(dn.inputs):
                break
            di = dn.inputs[idx]
            if si.is_linked or not hasattr(si, "default_value") or not hasattr(di, "default_value"):
                continue
            dv = si.default_value
            if isinstance(dv, (bool, int, float, str)):
                di.default_value = dv
            else:
                try:
                    di.default_value = tuple(dv)
                except TypeError:
                    pass

    # Pasada 4: recrear enlaces por (node_name, socket_idx)
    for lk in src_nt.links:
        fn = lk.from_node
        tn = lk.to_node
        fi = next(i for i, s in enumerate(fn.outputs) if s == lk.from_socket)
        ti = next(i for i, s in enumerate(tn.inputs) if s == lk.to_socket)
        dst_nt.links.new(node_map[fn.name].outputs[fi], node_map[tn.name].inputs[ti])


def fix_unify_blue_walls_to_tower_l10_6() -> dict[str, Any]:
    """Unifica Pared_Estuco_Azul_Aviacion y Mat_GaritaNE_Azul_BAER con Pared_Azul_Rustica_TWR."""
    src_name = "Pared_Azul_Rustica_TWR"
    src = bpy.data.materials.get(src_name)
    assert src is not None and src.use_nodes and src.node_tree is not None, f"Falta {src_name}"

    imgs_before = {im.name for im in bpy.data.images}
    src_hash = _hash_node_tree(src.node_tree)
    src_nodes = len(src.node_tree.nodes)
    src_links = len(src.node_tree.links)

    synced: list[dict[str, Any]] = []
    for dst_name in ("Pared_Estuco_Azul_Aviacion", "Mat_GaritaNE_Azul_BAER"):
        dst = bpy.data.materials.get(dst_name)
        assert dst is not None, f"Falta material objetivo: {dst_name}"
        _clone_material_node_tree(src, dst)
        dst_hash = _hash_node_tree(dst.node_tree)
        assert dst_hash == src_hash, f"Hash mismatch al clonar {src_name} -> {dst_name}: {src_hash} != {dst_hash}"
        assert len(dst.node_tree.nodes) == src_nodes, f"Node count mismatch en {dst_name}"
        assert len(dst.node_tree.links) == src_links, f"Link count mismatch en {dst_name}"
        synced.append({
            "material": dst_name,
            "users": dst.users,
            "nodes": len(dst.node_tree.nodes),
            "links": len(dst.node_tree.links),
            "hash_match": True,
        })

    # Box-projected UVs 1.20 m (0.8333 UV/m) en GaritaNE_Cuerpo_Azul para empatar densidad UV de la torre
    garita = bpy.data.objects.get("GaritaNE_Cuerpo_Azul")
    garita_uv_loops = 0
    if garita is not None and garita.type == "MESH" and garita.data is not None:
        me = garita.data
        uv_layer = me.uv_layers.get("UVMap") or me.uv_layers.new(name="UVMap")
        me.uv_layers.active = uv_layer
        uv_layer.active_render = True
        nmat = garita.matrix_world.to_3x3().inverted_safe().transposed()
        uv_scale_m = 1.20
        for poly in me.polygons:
            wn = (nmat @ poly.normal).normalized()
            ax, ay, az = abs(wn.x), abs(wn.y), abs(wn.z)
            for li in poly.loop_indices:
                vi = me.loops[li].vertex_index
                wp = garita.matrix_world @ me.vertices[vi].co
                if az > 0.7:
                    uv_layer.data[li].uv = (wp.x / uv_scale_m, wp.y / uv_scale_m)
                elif ax > ay:
                    uv_layer.data[li].uv = (wp.y / uv_scale_m, wp.z / uv_scale_m)
                else:
                    uv_layer.data[li].uv = (wp.x / uv_scale_m, wp.z / uv_scale_m)
                garita_uv_loops += 1
        me.update()

    new_images = sorted({im.name for im in bpy.data.images} - imgs_before)
    assert new_images == [], f"Imagenes inesperadas creadas en unify_blue_walls: {new_images}"

    return {
        "source_material": src_name,
        "source_hash": src_hash,
        "source_nodes": src_nodes,
        "source_links": src_links,
        "synced_materials": synced,
        "garita_ne_uv_loops": garita_uv_loops,
        "garita_ne_uv_scale_m": 1.20,
        "new_images_count": 0,
    }


def fix_airside_black_mirror_glass_l10_6() -> dict[str, Any]:
    """Asigna vidrio espejo negro polarizado 100% opaco exclusivamente a los 7 ventanales Norte/Airside."""
    target_names = [
        "Airside_Porton_Embarque_01_Vidrio",
        "Airside_Porton_Embarque_02_Vidrio",
        "Airside_Porton_Embarque_03_Vidrio",
        "Airside_Porton_Embarque_04_Vidrio",
        "Airside_Porton_Embarque_05_Vidrio",
        "Airside_SW_Ventana1_Vidrio",
        "Airside_SW_Ventana2_Vidrio",
    ]
    loggia_mat = bpy.data.materials.get("Vidrio_Loggia_Oscuro_Reflectivo")
    assert loggia_mat is not None and loggia_mat.use_nodes and loggia_mat.node_tree is not None, (
        "Falta Vidrio_Loggia_Oscuro_Reflectivo"
    )
    imgs_before = {im.name for im in bpy.data.images}
    loggia_hash_before = _hash_node_tree(loggia_mat.node_tree)

    mat_name = "Vidrio_Espejo_Negro_Airside_L10_6"
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (640, 0)

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-720, -220)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-500, -220)
    noise.inputs["Scale"].default_value = 0.45
    noise.inputs["Detail"].default_value = 1.5
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-260, -220)
    bump.inputs["Strength"].default_value = 0.0025
    bump.inputs["Distance"].default_value = 0.01
    nt.links.new(geom.outputs["Position"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (-40, 40)
    _set_bsdf_input(bsdf, ("Base Color",), (0.002, 0.003, 0.004, 1.0))
    _set_bsdf_input(bsdf, ("Metallic",), 0.15)
    _set_bsdf_input(bsdf, ("Roughness",), 0.025)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.50)
    _set_bsdf_input(bsdf, ("IOR",), 1.52)
    _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), 0.0)
    _set_bsdf_input(bsdf, ("Transmission Weight", "Transmission"), 0.0)
    _set_bsdf_input(bsdf, ("Alpha",), 1.0)
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    glossy = nt.nodes.new("ShaderNodeBsdfGlossy")
    glossy.location = (-40, -260)
    glossy.inputs["Color"].default_value = (0.28, 0.30, 0.33, 1.0)
    glossy.inputs["Roughness"].default_value = 0.012
    nt.links.new(bump.outputs["Normal"], glossy.inputs["Normal"])

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-500, 220)
    lw.inputs["Blend"].default_value = 0.50
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.location = (-280, 220)
    pw.inputs[1].default_value = 1.8
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = (-60, 220)
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = 0.32
    mr.inputs["To Max"].default_value = 0.86
    nt.links.new(lw.outputs["Facing"], pw.inputs[0])
    nt.links.new(pw.outputs["Value"], mr.inputs["Value"])

    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (340, 0)
    nt.links.new(mr.outputs["Result"], mix.inputs[0])
    nt.links.new(bsdf.outputs["BSDF"], mix.inputs[1])
    nt.links.new(glossy.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])

    updated_objs: list[str] = []
    missing_objs: list[str] = []
    slots_updated = 0
    for nm in target_names:
        ob = bpy.data.objects.get(nm)
        if ob is None or ob.type != "MESH" or ob.data is None:
            missing_objs.append(nm)
            continue
        if ob.data.users > 1:
            ob.data = ob.data.copy()
        touched = False
        for slot in ob.material_slots:
            if slot.material is not None and slot.material.name in ("Vidrio_Loggia_Oscuro_Reflectivo", mat_name):
                slot.material = mat
                slots_updated += 1
                touched = True
        if not touched and len(ob.material_slots) == 1:
            ob.material_slots[0].material = mat
            slots_updated += 1
            touched = True
        if touched:
            updated_objs.append(nm)

    assert len(missing_objs) == 0, f"Faltan objetos airside de vidrio: {missing_objs}"
    assert len(updated_objs) == 7, f"Esperados 7 objetos actualizados, obtenidos {len(updated_objs)}: {updated_objs}"
    loggia_hash_after = _hash_node_tree(loggia_mat.node_tree)
    assert loggia_hash_after == loggia_hash_before, "REGRESION en Vidrio_Loggia_Oscuro_Reflectivo"
    new_images = sorted({im.name for im in bpy.data.images} - imgs_before)
    assert new_images == [], f"Imagenes inesperadas creadas en airside_black_mirror_glass: {new_images}"

    return {
        "material": mat_name,
        "updated_objects": len(updated_objs),
        "objects": updated_objs,
        "missing_objects": missing_objs,
        "slots_updated": slots_updated,
        "loggia_untouched": True,
        "new_images_count": 0,
    }


def _rebuild_weathered_light_concrete_nt(
    mat: bpy.types.Material,
    rot_z_rad: float,
    mode: str,
    imgs: dict[str, bpy.types.Image],
) -> None:
    """Reconstruye shader de concreto claro envejecido con relieve desgastado y suciedad sutil (0 imagenes nuevas)."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    def _mix_rgba(blend_type: str, loc: tuple[float, float], fac: float | None = None, name: str = ""):
        nd = nt.nodes.new("ShaderNodeMix")
        nd.data_type = "RGBA"
        nd.blend_type = blend_type
        nd.clamp_factor = True
        if name:
            nd.name = name
        nd.location = loc
        if fac is not None:
            nd.inputs[0].default_value = fac
        return nd, nd.inputs[0], nd.inputs[6], nd.inputs[7], nd.outputs[2]

    def _mix_float(loc: tuple[float, float], fac: float | None = None, name: str = ""):
        nd = nt.nodes.new("ShaderNodeMix")
        nd.data_type = "FLOAT"
        nd.clamp_factor = True
        if name:
            nd.name = name
        nd.location = loc
        if fac is not None:
            nd.inputs[0].default_value = fac
        return nd, nd.inputs[0], nd.inputs[2], nd.inputs[3], nd.outputs[0]

    def _tex_box(img: bpy.types.Image, vec_sock: Any, loc: tuple[float, float], name: str):
        nd = nt.nodes.new("ShaderNodeTexImage")
        nd.name = name
        nd.location = loc
        nd.image = img
        nd.projection = "BOX"
        nd.projection_blend = 0.20
        nt.links.new(vec_sock, nd.inputs["Vector"])
        return nd

    def _seam_1d(coord_sock: Any, from_min: float, from_max: float, y_off: float, prefix: str):
        fr = nt.nodes.new("ShaderNodeMath")
        fr.name = f"{prefix}_Fract"
        fr.operation = "FRACT"
        fr.location = (-1320, y_off)
        nt.links.new(coord_sock, fr.inputs[0])

        inv = nt.nodes.new("ShaderNodeMath")
        inv.name = f"{prefix}_Inv"
        inv.operation = "SUBTRACT"
        inv.location = (-1160, y_off - 60)
        inv.inputs[0].default_value = 1.0
        nt.links.new(fr.outputs["Value"], inv.inputs[1])

        mn = nt.nodes.new("ShaderNodeMath")
        mn.name = f"{prefix}_Min"
        mn.operation = "MINIMUM"
        mn.location = (-1000, y_off)
        nt.links.new(fr.outputs["Value"], mn.inputs[0])
        nt.links.new(inv.outputs["Value"], mn.inputs[1])

        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = f"{prefix}_Range"
        mr.clamp = True
        mr.location = (-840, y_off)
        mr.inputs["From Min"].default_value = from_min
        mr.inputs["From Max"].default_value = from_max
        mr.inputs["To Min"].default_value = 1.0
        mr.inputs["To Max"].default_value = 0.0
        nt.links.new(mn.outputs["Value"], mr.inputs["Value"])
        return mr.outputs["Result"]

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1760, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (1460, 0)
    _set_bsdf_input(bsdf, ("Metallic",), 0.0)
    _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.28)
    _set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), 0.0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Coordenadas World-Space base
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "Conc_Geom"
    geom.location = (-2360, 0)

    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.name = "Conc_Map1"
    mp1.location = (-2060, -240)
    mp1.inputs["Scale"].default_value = (0.14, 0.14, 0.14)
    mp1.inputs["Rotation"].default_value = (0.0, 0.0, rot_z_rad)
    nt.links.new(geom.outputs["Position"], mp1.inputs["Vector"])

    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.name = "Conc_Map2"
    mp2.location = (-2060, -520)
    mp2.inputs["Scale"].default_value = (0.075, 0.075, 0.075)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, rot_z_rad + 0.6458)
    nt.links.new(geom.outputs["Position"], mp2.inputs["Vector"])

    n_blend = nt.nodes.new("ShaderNodeTexNoise")
    n_blend.name = "Conc_DualBlendNoise"
    n_blend.location = (-2060, -800)
    n_blend.inputs["Scale"].default_value = 0.045
    n_blend.inputs["Detail"].default_value = 4.0
    nt.links.new(geom.outputs["Position"], n_blend.inputs["Vector"])

    # 1. Base concreta clara anti-tiling (gravel_concrete_03 + gravel_concrete_02)
    t_gc3_d1 = _tex_box(imgs["gc3_d"], mp1.outputs["Vector"], (-1760, -140), "Conc_GC3_Diff1")
    t_gc3_d2 = _tex_box(imgs["gc3_d"], mp2.outputs["Vector"], (-1760, -340), "Conc_GC3_Diff2")
    _, bf, ba, bb, gc3_dual = _mix_rgba("MIX", (-1440, -220), name="Conc_GC3_Dual")
    nt.links.new(n_blend.outputs["Fac"], bf)
    nt.links.new(t_gc3_d1.outputs["Color"], ba)
    nt.links.new(t_gc3_d2.outputs["Color"], bb)

    t_gc2_d = _tex_box(imgs["gc2_d"], mp1.outputs["Vector"], (-1760, -580), "Conc_GC2_Diff")
    _, cf, ca, cb, conc_raw = _mix_rgba("MIX", (-1180, -260), fac=0.50, name="Conc_BaseBlend")
    nt.links.new(gc3_dual, ca)
    nt.links.new(t_gc2_d.outputs["Color"], cb)

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.name = "Conc_LightHSV"
    hsv.location = (-940, -260)
    hsv.inputs["Hue"].default_value = 0.50
    hsv.inputs["Saturation"].default_value = 0.78
    hsv.inputs["Value"].default_value = 2.45
    hsv.inputs["Fac"].default_value = 1.0
    nt.links.new(conc_raw, hsv.inputs["Color"])

    _, pf, pa, pb, conc_light = _mix_rgba("MIX", (-720, -260), fac=0.22, name="Conc_BleachLift")
    pb.default_value = (0.74, 0.71, 0.64, 1.0)
    nt.links.new(hsv.outputs["Color"], pa)

    # 2. Juntas de dilatacion suavizadas y erosionadas (NO grilla negra marcada)
    n_break = nt.nodes.new("ShaderNodeTexNoise")
    n_break.name = "Conc_SeamBreakNoise"
    n_break.location = (-1320, 420)
    n_break.inputs["Scale"].default_value = 0.18
    n_break.inputs["Detail"].default_value = 5.0
    n_break.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_break.inputs["Vector"])

    mr_break = nt.nodes.new("ShaderNodeMapRange")
    mr_break.name = "Conc_SeamBreakRng"
    mr_break.clamp = True
    mr_break.location = (-1080, 420)
    mr_break.inputs["From Min"].default_value = 0.28
    mr_break.inputs["From Max"].default_value = 0.74
    mr_break.inputs["To Min"].default_value = 0.25
    mr_break.inputs["To Max"].default_value = 0.85
    nt.links.new(n_break.outputs["Fac"], mr_break.inputs["Value"])

    if mode == "slabs_6x6":
        mp_g = nt.nodes.new("ShaderNodeMapping")
        mp_g.name = "Conc_Grid6x6Map"
        mp_g.location = (-2060, 740)
        mp_g.inputs["Rotation"].default_value = (0.0, 0.0, rot_z_rad)
        mp_g.inputs["Scale"].default_value = (1.0 / 6.0, 1.0 / 6.0, 1.0)
        nt.links.new(geom.outputs["Position"], mp_g.inputs["Vector"])

        sep_g = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep_g.name = "Conc_GridSep"
        sep_g.location = (-1860, 740)
        nt.links.new(mp_g.outputs["Vector"], sep_g.inputs["Vector"])

        # Micro-perturbacion de borde de junta para aspecto desgastado
        n_edge = nt.nodes.new("ShaderNodeTexNoise")
        n_edge.name = "Conc_SeamEdgeNoise"
        n_edge.location = (-1860, 520)
        n_edge.inputs["Scale"].default_value = 1.6
        n_edge.inputs["Detail"].default_value = 5.0
        n_edge.inputs["Roughness"].default_value = 0.60
        nt.links.new(geom.outputs["Position"], n_edge.inputs["Vector"])

        mr_edge = nt.nodes.new("ShaderNodeMapRange")
        mr_edge.name = "Conc_SeamEdgeRng"
        mr_edge.clamp = True
        mr_edge.location = (-1680, 520)
        mr_edge.inputs["From Min"].default_value = 0.0
        mr_edge.inputs["From Max"].default_value = 1.0
        mr_edge.inputs["To Min"].default_value = -0.0018
        mr_edge.inputs["To Max"].default_value = 0.0018
        nt.links.new(n_edge.outputs["Fac"], mr_edge.inputs["Value"])

        ax = nt.nodes.new("ShaderNodeMath")
        ax.operation = "ADD"
        ax.location = (-1500, 820)
        nt.links.new(sep_g.outputs["X"], ax.inputs[0])
        nt.links.new(mr_edge.outputs["Result"], ax.inputs[1])

        ay = nt.nodes.new("ShaderNodeMath")
        ay.operation = "ADD"
        ay.location = (-1500, 620)
        nt.links.new(sep_g.outputs["Y"], ay.inputs[0])
        nt.links.new(mr_edge.outputs["Result"], ay.inputs[1])

        sx = _seam_1d(ax.outputs["Value"], 0.004, 0.012, 820, "Conc_SX")
        sy = _seam_1d(ay.outputs["Value"], 0.004, 0.012, 620, "Conc_SY")
        s_raw = nt.nodes.new("ShaderNodeMath")
        s_raw.name = "Conc_SeamMax"
        s_raw.operation = "MAXIMUM"
        s_raw.location = (-660, 720)
        nt.links.new(sx, s_raw.inputs[0])
        nt.links.new(sy, s_raw.inputs[1])
        seam_raw_sock = s_raw.outputs["Value"]

        # Variacion sutil +-5% por losa (sin ajedrezado brusco)
        fl_x = nt.nodes.new("ShaderNodeMath")
        fl_x.operation = "FLOOR"
        fl_x.location = (-1500, 220)
        nt.links.new(sep_g.outputs["X"], fl_x.inputs[0])
        fl_y = nt.nodes.new("ShaderNodeMath")
        fl_y.operation = "FLOOR"
        fl_y.location = (-1500, 80)
        nt.links.new(sep_g.outputs["Y"], fl_y.inputs[0])
        cid = nt.nodes.new("ShaderNodeCombineXYZ")
        cid.location = (-1320, 160)
        nt.links.new(fl_x.outputs["Value"], cid.inputs["X"])
        nt.links.new(fl_y.outputs["Value"], cid.inputs["Y"])
        wn = nt.nodes.new("ShaderNodeTexWhiteNoise")
        wn.location = (-1140, 160)
        nt.links.new(cid.outputs["Vector"], wn.inputs["Vector"])
        mr_sl = nt.nodes.new("ShaderNodeMapRange")
        mr_sl.name = "Conc_SlabVarRng"
        mr_sl.clamp = True
        mr_sl.location = (-940, 160)
        mr_sl.inputs["To Min"].default_value = 0.94
        mr_sl.inputs["To Max"].default_value = 1.05
        nt.links.new(wn.outputs["Value"], mr_sl.inputs["Value"])

        _, svf, sva, svb, color_after_var = _mix_rgba("MULTIPLY", (-460, -180), fac=1.0, name="Conc_SlabVarMul")
        nt.links.new(conc_light, sva)
        nt.links.new(mr_sl.outputs["Result"], svb)
        seam_tint = (0.64, 0.62, 0.58, 1.0)
    else:
        uv_n = nt.nodes.new("ShaderNodeTexCoord")
        uv_n.name = "Conc_RoadUV"
        uv_n.location = (-2060, 740)
        sep_uv = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep_uv.location = (-1860, 740)
        nt.links.new(uv_n.outputs["UV"], sep_uv.inputs["Vector"])

        v_div = nt.nodes.new("ShaderNodeMath")
        v_div.operation = "MULTIPLY"
        v_div.location = (-1620, 820)
        v_div.inputs[1].default_value = 0.20  # juntas cada 5.0 m
        nt.links.new(sep_uv.outputs["Y"], v_div.inputs[0])
        jv = _seam_1d(v_div.outputs["Value"], 0.003, 0.010, 820, "Conc_RoadJV")

        abs_u = nt.nodes.new("ShaderNodeMath")
        abs_u.operation = "ABSOLUTE"
        abs_u.location = (-1620, 600)
        nt.links.new(sep_uv.outputs["X"], abs_u.inputs[0])
        mr_ju = nt.nodes.new("ShaderNodeMapRange")
        mr_ju.clamp = True
        mr_ju.location = (-1000, 600)
        mr_ju.inputs["From Min"].default_value = 0.012
        mr_ju.inputs["From Max"].default_value = 0.038
        mr_ju.inputs["To Min"].default_value = 0.55
        mr_ju.inputs["To Max"].default_value = 0.0
        nt.links.new(abs_u.outputs["Value"], mr_ju.inputs["Value"])

        s_raw = nt.nodes.new("ShaderNodeMath")
        s_raw.name = "Conc_SeamMax"
        s_raw.operation = "MAXIMUM"
        s_raw.location = (-660, 720)
        nt.links.new(jv, s_raw.inputs[0])
        nt.links.new(mr_ju.outputs["Result"], s_raw.inputs[1])
        seam_raw_sock = s_raw.outputs["Value"]

        # Huella de rodadura sutil en |U| ~ 1.65 m
        sub_tr = nt.nodes.new("ShaderNodeMath")
        sub_tr.operation = "SUBTRACT"
        sub_tr.location = (-1320, 180)
        sub_tr.inputs[1].default_value = 1.65
        nt.links.new(abs_u.outputs["Value"], sub_tr.inputs[0])
        abs_tr = nt.nodes.new("ShaderNodeMath")
        abs_tr.operation = "ABSOLUTE"
        abs_tr.location = (-1140, 180)
        nt.links.new(sub_tr.outputs["Value"], abs_tr.inputs[0])
        mr_tr = nt.nodes.new("ShaderNodeMapRange")
        mr_tr.clamp = True
        mr_tr.location = (-940, 180)
        mr_tr.inputs["From Min"].default_value = 0.0
        mr_tr.inputs["From Max"].default_value = 0.85
        mr_tr.inputs["To Min"].default_value = 0.93
        mr_tr.inputs["To Max"].default_value = 1.00
        nt.links.new(abs_tr.outputs["Value"], mr_tr.inputs["Value"])

        _, svf, sva, svb, color_after_var = _mix_rgba("MULTIPLY", (-460, -180), fac=1.0, name="Conc_TrackMul")
        nt.links.new(conc_light, sva)
        nt.links.new(mr_tr.outputs["Result"], svb)
        seam_tint = (0.64, 0.62, 0.58, 1.0)

    seam_w = nt.nodes.new("ShaderNodeMath")
    seam_w.name = "Conc_SeamWeathered"
    seam_w.operation = "MULTIPLY"
    seam_w.location = (-440, 560)
    nt.links.new(seam_raw_sock, seam_w.inputs[0])
    nt.links.new(mr_break.outputs["Result"], seam_w.inputs[1])

    _, jmf, jma, jmb, color_after_seam = _mix_rgba("MULTIPLY", (-180, -120), name="Conc_SeamTintMul")
    jmb.default_value = seam_tint
    nt.links.new(seam_w.outputs["Value"], jmf)
    nt.links.new(color_after_var, jma)

    # 3. Suciedad sutil ("un poquitito de sucio"): polvo calido + manchas suaves de caucho/aceite + AO
    n_dust_m = nt.nodes.new("ShaderNodeTexNoise")
    n_dust_m.name = "Conc_DustMacro"
    n_dust_m.location = (-460, 260)
    n_dust_m.inputs["Scale"].default_value = 0.024
    n_dust_m.inputs["Detail"].default_value = 6.0
    n_dust_m.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_dust_m.inputs["Vector"])

    n_dust_d = nt.nodes.new("ShaderNodeTexNoise")
    n_dust_d.name = "Conc_DustDetail"
    n_dust_d.location = (-460, 40)
    n_dust_d.inputs["Scale"].default_value = 0.085
    n_dust_d.inputs["Detail"].default_value = 7.0
    n_dust_d.inputs["Roughness"].default_value = 0.68
    nt.links.new(geom.outputs["Position"], n_dust_d.inputs["Vector"])

    d_m1 = nt.nodes.new("ShaderNodeMath")
    d_m1.operation = "MULTIPLY"
    d_m1.location = (-240, 260)
    d_m1.inputs[1].default_value = 0.60
    nt.links.new(n_dust_m.outputs["Fac"], d_m1.inputs[0])

    d_comb = nt.nodes.new("ShaderNodeMath")
    d_comb.operation = "MULTIPLY_ADD"
    d_comb.location = (-60, 220)
    d_comb.inputs[1].default_value = 0.40
    nt.links.new(n_dust_d.outputs["Fac"], d_comb.inputs[0])
    nt.links.new(d_m1.outputs["Value"], d_comb.inputs[2])

    mr_dust = nt.nodes.new("ShaderNodeMapRange")
    mr_dust.name = "Conc_DustMask"
    mr_dust.clamp = True
    mr_dust.location = (140, 220)
    mr_dust.inputs["From Min"].default_value = 0.40
    mr_dust.inputs["From Max"].default_value = 0.72
    mr_dust.inputs["To Min"].default_value = 0.0
    mr_dust.inputs["To Max"].default_value = 0.38
    nt.links.new(d_comb.outputs["Value"], mr_dust.inputs["Value"])

    _, dsf, dsa, dsb, color_after_dust = _mix_rgba("MIX", (380, 40), name="Conc_DustMix")
    dsb.default_value = (0.44, 0.36, 0.25, 1.0)
    nt.links.new(mr_dust.outputs["Result"], dsf)
    nt.links.new(color_after_seam, dsa)

    mp_grime = nt.nodes.new("ShaderNodeMapping")
    mp_grime.name = "Conc_GrimeMap"
    mp_grime.location = (-460, -480)
    mp_grime.inputs["Scale"].default_value = (0.15, 0.045, 0.10)
    mp_grime.inputs["Rotation"].default_value = (0.0, 0.0, rot_z_rad)
    nt.links.new(geom.outputs["Position"], mp_grime.inputs["Vector"])

    n_grime_s = nt.nodes.new("ShaderNodeTexNoise")
    n_grime_s.name = "Conc_GrimeStreak"
    n_grime_s.location = (-240, -480)
    n_grime_s.inputs["Scale"].default_value = 1.0
    n_grime_s.inputs["Detail"].default_value = 6.0
    n_grime_s.inputs["Roughness"].default_value = 0.65
    nt.links.new(mp_grime.outputs["Vector"], n_grime_s.inputs["Vector"])

    n_grime_m = nt.nodes.new("ShaderNodeTexNoise")
    n_grime_m.name = "Conc_GrimeMacro"
    n_grime_m.location = (-240, -680)
    n_grime_m.inputs["Scale"].default_value = 0.09
    n_grime_m.inputs["Detail"].default_value = 5.0
    nt.links.new(geom.outputs["Position"], n_grime_m.inputs["Vector"])

    g_mul = nt.nodes.new("ShaderNodeMath")
    g_mul.operation = "MULTIPLY"
    g_mul.location = (-20, -540)
    nt.links.new(n_grime_s.outputs["Fac"], g_mul.inputs[0])
    nt.links.new(n_grime_m.outputs["Fac"], g_mul.inputs[1])

    mr_grime = nt.nodes.new("ShaderNodeMapRange")
    mr_grime.name = "Conc_GrimeMask"
    mr_grime.clamp = True
    mr_grime.location = (180, -540)
    mr_grime.inputs["From Min"].default_value = 0.25
    mr_grime.inputs["From Max"].default_value = 0.55
    mr_grime.inputs["To Min"].default_value = 0.0
    mr_grime.inputs["To Max"].default_value = 0.38
    nt.links.new(g_mul.outputs["Value"], mr_grime.inputs["Value"])

    _, gmf, gma, gmb, color_after_grime = _mix_rgba("MULTIPLY", (640, 40), name="Conc_GrimeMul")
    gmb.default_value = (0.36, 0.33, 0.30, 1.0)
    nt.links.new(mr_grime.outputs["Result"], gmf)
    nt.links.new(color_after_dust, gma)

    ao_nd = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_nd.name = "Conc_AO"
    ao_nd.samples = 8
    ao_nd.inputs["Distance"].default_value = 1.8
    ao_nd.location = (640, 300)

    # 4. Rugosidad (polvo mas mate 0.95, zonas de caucho/grime 0.54)
    t_gc3_r = _tex_box(imgs["gc3_r"], mp1.outputs["Vector"], (-1760, -880), "Conc_GC3_Rough")
    t_gc2_r = _tex_box(imgs["gc2_r"], mp1.outputs["Vector"], (-1760, -1080), "Conc_GC2_Rough")
    _, rf_b, ra_b, rb_b, r_blend = _mix_float((-1380, -960), fac=0.50, name="Conc_RoughBlend")
    nt.links.new(t_gc3_r.outputs["Color"], ra_b)
    nt.links.new(t_gc2_r.outputs["Color"], rb_b)

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.name = "Conc_RoughRng"
    mr_r.clamp = True
    mr_r.location = (-1080, -960)
    mr_r.inputs["From Min"].default_value = 0.20
    mr_r.inputs["From Max"].default_value = 0.95
    mr_r.inputs["To Min"].default_value = 0.68
    mr_r.inputs["To Max"].default_value = 0.92
    nt.links.new(r_blend, mr_r.inputs["Value"])

    _, rdf, rda, rdb, r_dust = _mix_float((460, -320), name="Conc_RoughDust")
    rdb.default_value = 0.95
    nt.links.new(mr_dust.outputs["Result"], rdf)
    nt.links.new(mr_r.outputs["Result"], rda)

    _, rgf, rga, rgb_r, r_final = _mix_float((820, -320), name="Conc_RoughGrime")
    rgb_r.default_value = 0.54
    nt.links.new(mr_grime.outputs["Result"], rgf)
    nt.links.new(r_dust, rga)
    nt.links.new(r_final, bsdf.inputs["Roughness"])

    # 5. Relieve desgastado World-Space (erosion macro + pitting/dano + microfisuras localizadas + junta suavizada)
    t_gc3_ao = _tex_box(imgs["gc3_ao"], mp1.outputs["Vector"], (-1760, -1320), "Conc_GC3_AO_H")
    n_spall = nt.nodes.new("ShaderNodeTexNoise")
    n_spall.name = "Conc_SpallNoise"
    n_spall.location = (-1760, -1560)
    n_spall.inputs["Scale"].default_value = 0.45
    n_spall.inputs["Detail"].default_value = 8.0
    n_spall.inputs["Roughness"].default_value = 0.72
    nt.links.new(geom.outputs["Position"], n_spall.inputs["Vector"])

    _, hm_f, hm_a, hm_b, h_macro = _mix_float((-1380, -1420), fac=0.45, name="Conc_H_Macro")
    nt.links.new(t_gc3_ao.outputs["Color"], hm_a)
    nt.links.new(n_spall.outputs["Fac"], hm_b)

    bump1 = nt.nodes.new("ShaderNodeBump")
    bump1.name = "Conc_Bump1_MacroWear"
    bump1.location = (220, -980)
    bump1.inputs["Strength"].default_value = 0.65
    bump1.inputs["Distance"].default_value = 0.028
    nt.links.new(h_macro, bump1.inputs["Height"])

    mp_dmg = nt.nodes.new("ShaderNodeMapping")
    mp_dmg.name = "Conc_DmgMap"
    mp_dmg.location = (-1980, -1820)
    mp_dmg.inputs["Scale"].default_value = (0.28, 0.28, 0.28)
    mp_dmg.inputs["Rotation"].default_value = (0.0, 0.0, rot_z_rad)
    nt.links.new(geom.outputs["Position"], mp_dmg.inputs["Vector"])

    t_dmg = _tex_box(imgs["dmg_r"], mp_dmg.outputs["Vector"], (-1760, -1820), "Conc_DmgRough_H")
    n_grit = nt.nodes.new("ShaderNodeTexNoise")
    n_grit.name = "Conc_GritNoise"
    n_grit.location = (-1760, -2060)
    n_grit.inputs["Scale"].default_value = 3.2
    n_grit.inputs["Detail"].default_value = 10.0
    n_grit.inputs["Roughness"].default_value = 0.76
    nt.links.new(geom.outputs["Position"], n_grit.inputs["Vector"])

    _, hg_f, hg_a, hg_b, h_grit = _mix_float((-1380, -1900), fac=0.45, name="Conc_H_Grit")
    nt.links.new(t_dmg.outputs["Color"], hg_a)
    nt.links.new(n_grit.outputs["Fac"], hg_b)

    # Microfisuras localizadas solo en zonas desgastadas
    n_warp = nt.nodes.new("ShaderNodeTexNoise")
    n_warp.name = "Conc_CrackWarpNoise"
    n_warp.location = (-1760, -2300)
    n_warp.inputs["Scale"].default_value = 1.8
    n_warp.inputs["Detail"].default_value = 4.0
    nt.links.new(geom.outputs["Position"], n_warp.inputs["Vector"])

    v_warp_s = nt.nodes.new("ShaderNodeVectorMath")
    v_warp_s.operation = "SCALE"
    v_warp_s.location = (-1560, -2300)
    v_warp_s.inputs["Scale"].default_value = 0.12
    nt.links.new(n_warp.outputs["Color"], v_warp_s.inputs[0])

    v_warp_a = nt.nodes.new("ShaderNodeVectorMath")
    v_warp_a.operation = "ADD"
    v_warp_a.location = (-1380, -2260)
    nt.links.new(geom.outputs["Position"], v_warp_a.inputs[0])
    nt.links.new(v_warp_s.outputs["Vector"], v_warp_a.inputs[1])

    vor_c = nt.nodes.new("ShaderNodeTexVoronoi")
    vor_c.name = "Conc_CrackVoronoi"
    vor_c.feature = "DISTANCE_TO_EDGE"
    vor_c.location = (-1180, -2260)
    vor_c.inputs["Scale"].default_value = 0.55
    nt.links.new(v_warp_a.outputs["Vector"], vor_c.inputs["Vector"])

    mr_c = nt.nodes.new("ShaderNodeMapRange")
    mr_c.name = "Conc_CrackEdge"
    mr_c.clamp = True
    mr_c.location = (-980, -2260)
    mr_c.inputs["From Min"].default_value = 0.0
    mr_c.inputs["From Max"].default_value = 0.018
    mr_c.inputs["To Min"].default_value = 1.0  # 1.0 = sobre la fisura
    mr_c.inputs["To Max"].default_value = 0.0
    nt.links.new(vor_c.outputs["Distance"], mr_c.inputs["Value"])

    n_cp = nt.nodes.new("ShaderNodeTexNoise")
    n_cp.name = "Conc_CrackPatchNoise"
    n_cp.location = (-1180, -2520)
    n_cp.inputs["Scale"].default_value = 0.075
    n_cp.inputs["Detail"].default_value = 4.0
    nt.links.new(geom.outputs["Position"], n_cp.inputs["Vector"])

    mr_cp = nt.nodes.new("ShaderNodeMapRange")
    mr_cp.name = "Conc_CrackPatchMask"
    mr_cp.clamp = True
    mr_cp.location = (-980, -2520)
    mr_cp.inputs["From Min"].default_value = 0.46
    mr_cp.inputs["From Max"].default_value = 0.68
    mr_cp.inputs["To Min"].default_value = 0.0
    mr_cp.inputs["To Max"].default_value = 1.0
    nt.links.new(n_cp.outputs["Fac"], mr_cp.inputs["Value"])

    c_mask = nt.nodes.new("ShaderNodeMath")
    c_mask.name = "Conc_CrackMask"
    c_mask.operation = "MULTIPLY"
    c_mask.location = (-740, -2360)
    nt.links.new(mr_c.outputs["Result"], c_mask.inputs[0])
    nt.links.new(mr_cp.outputs["Result"], c_mask.inputs[1])

    # Contraste visual sutil de desgaste/erosion (h_macro) y microfisuras (c_mask * 0.45) en albedo
    _, wmf, wma, wmb, color_after_wear = _mix_rgba("MULTIPLY", (820, 80), fac=0.22, name="Conc_WearAlbedoMul")
    nt.links.new(color_after_grime, wma)
    nt.links.new(h_macro, wmb)

    c_alb_fac = nt.nodes.new("ShaderNodeMath")
    c_alb_fac.name = "Conc_CrackAlbedoFac"
    c_alb_fac.operation = "MULTIPLY"
    c_alb_fac.location = (640, -160)
    c_alb_fac.inputs[1].default_value = 0.45
    nt.links.new(c_mask.outputs["Value"], c_alb_fac.inputs[0])

    _, cmf, cma, cmb, color_after_cracks = _mix_rgba("MULTIPLY", (920, 40), name="Conc_CrackAlbedoMul")
    cmb.default_value = (0.45, 0.43, 0.40, 1.0)
    nt.links.new(c_alb_fac.outputs["Value"], cmf)
    nt.links.new(color_after_wear, cma)

    _, aof, aoa, aob, color_final = _mix_rgba("MULTIPLY", (1140, 120), fac=0.20, name="Conc_AOMul")
    nt.links.new(color_after_cracks, aoa)
    nt.links.new(ao_nd.outputs["Color"], aob)
    nt.links.new(color_final, bsdf.inputs["Base Color"])

    h_grit_cracks = nt.nodes.new("ShaderNodeMath")
    h_grit_cracks.name = "Conc_H_GritMinusCracks"
    h_grit_cracks.operation = "MULTIPLY_ADD"
    h_grit_cracks.location = (-460, -1960)
    h_grit_cracks.inputs[1].default_value = -0.80
    nt.links.new(c_mask.outputs["Value"], h_grit_cracks.inputs[0])
    nt.links.new(h_grit, h_grit_cracks.inputs[2])

    bump2 = nt.nodes.new("ShaderNodeBump")
    bump2.name = "Conc_Bump2_PittingCracks"
    bump2.location = (580, -980)
    bump2.inputs["Strength"].default_value = 0.85
    bump2.inputs["Distance"].default_value = 0.016
    nt.links.new(h_grit_cracks.outputs["Value"], bump2.inputs["Height"])
    nt.links.new(bump1.outputs["Normal"], bump2.inputs["Normal"])

    inv_s = nt.nodes.new("ShaderNodeMath")
    inv_s.name = "Conc_SeamInv"
    inv_s.operation = "SUBTRACT"
    inv_s.location = (600, -680)
    inv_s.inputs[0].default_value = 1.0
    nt.links.new(seam_w.outputs["Value"], inv_s.inputs[1])

    bump3 = nt.nodes.new("ShaderNodeBump")
    bump3.name = "Conc_Bump3_Seam"
    bump3.location = (960, -920)
    bump3.inputs["Strength"].default_value = 0.28
    bump3.inputs["Distance"].default_value = 0.014
    nt.links.new(inv_s.outputs["Value"], bump3.inputs["Height"])
    nt.links.new(bump2.outputs["Normal"], bump3.inputs["Normal"])
    nt.links.new(bump3.outputs["Normal"], bsdf.inputs["Normal"])


def fix_hangares_concrete_weathered_light_l10_6() -> dict[str, Any]:
    """Aclara losas de concreto de Hangares Norte, suaviza juntas 6x6 m y agrega desgaste en relieve + suciedad sutil."""
    imgs_before = {im.name for im in bpy.data.images}
    req_imgs = {
        "gc3_d": "gravel_concrete_03_diff_2k.jpg",
        "gc3_r": "gravel_concrete_03_rough_2k.jpg",
        "gc3_ao": "gravel_concrete_03_ao_2k.jpg",
        "gc2_d": "gravel_concrete_02_diff_2k.jpg",
        "gc2_r": "gravel_concrete_02_rough_2k.jpg",
        "dmg_r": "micro_road_damaged_clean_rough_2k.jpg",
    }
    imgs: dict[str, bpy.types.Image] = {}
    for k, inm in req_imgs.items():
        im = bpy.data.images.get(inm)
        assert im is not None, f"Falta imagen empaquetada requerida para concreto hangares: {inm}"
        imgs[k] = im

    targets = [
        ("Mat_Hangares_Norte_Losas_Concreto_6x6", math.radians(12.80), "slabs_6x6"),
        ("Mat_Via_Acceso_Concreto_Claro_SVBC", -math.atan2(69.5, 16.6), "access_road"),
    ]
    rebuilt = []
    for mname, rz, mode in targets:
        mat = bpy.data.materials.get(mname)
        assert mat is not None, f"Falta material objetivo: {mname}"
        _rebuild_weathered_light_concrete_nt(mat, rz, mode, imgs)
        rebuilt.append({
            "material": mname,
            "mode": mode,
            "users": mat.users,
            "nodes": len(mat.node_tree.nodes),
            "links": len(mat.node_tree.links),
        })

    new_images = sorted({im.name for im in bpy.data.images} - imgs_before)
    assert new_images == [], f"Imagenes inesperadas creadas en hangares_concrete: {new_images}"

    return {
        "materials": rebuilt,
        "textures_reused": sorted(req_imgs.values()),
        "new_images_count": 0,
        "hsv_s_v": [0.78, 2.45],
        "bleach_lift_mix": 0.22,
        "seam_range_6x6": [0.004, 0.012],
        "seam_tint_multiply": [0.64, 0.62, 0.58],
        "dust_max_mix": 0.38,
        "grime_max_mul": 0.38,
        "wear_albedo_mul": 0.22,
        "crack_albedo_mul": 0.45,
        "bump_strengths": [0.65, 0.85, 0.28],
    }


def fix_terminal_roof_real_l10_7(
    root: bpy.types.Object, R: Matrix, R_inv: Matrix
) -> dict[str, Any]:
    """Asigna `Membrana_Techo_Terminal_Real_L10_7` solo a las caras del alcance aprobado, sin tocar nada mas."""
    import hashlib

    scope_path = REPO_ROOT / "04_Trabajo en equipo" / "alcance_techo_terminal.json"
    assert scope_path.is_file(), f"Falta {scope_path}"
    scope_data = json.loads(scope_path.read_text(encoding="utf-8"))
    target_faces_by_obj = {
        onm: {int(fi) for fi in info["face_indices"]}
        for onm, info in scope_data["objects"].items()
    }

    # Hashes anti-regresion ANTES
    def _all_other_mats_hash() -> str:
        hm = hashlib.sha256()
        for m in sorted(bpy.data.materials, key=lambda x: x.name):
            if m.name == ROOF_REAL_MAT_NAME:
                continue
            hm.update(m.name.encode("utf-8"))
            hm.update(_hash_node_tree(m.node_tree if m.use_nodes else None).encode("utf-8"))
        return hm.hexdigest()

    world = bpy.context.scene.world
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    legacy_mat = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    assert legacy_mat is not None, "Falta Membrana_Azotea_Rojo_Terracota_PBR"

    before_hashes = {
        "world_hash": _hash_node_tree(world.node_tree if (world and world.use_nodes) else None),
        "sun_hash": _hash_sun(sun),
        "legacy_roof_mat_hash": _hash_node_tree(legacy_mat.node_tree if legacy_mat.use_nodes else None),
        "other_mats_hash": _all_other_mats_hash(),
    }
    g_bef, f_bef = _hash_all_geom_and_non_target_faces(target_faces_by_obj)
    before_hashes["geometry_verts_uvs_hash"] = g_bef
    before_hashes["non_target_faces_mat_idx_hash"] = f_bef
    imgs_before = {im.name for im in bpy.data.images}

    # Construir material y reasignar unicamente caras del alcance
    mat = build_terminal_roof_material(bpy, TEX_L10_6, root_matrix=R, mat_name=ROOF_REAL_MAT_NAME)
    assign_res = assign_terminal_roof_faces(bpy, scope_data, mat)

    # Hashes anti-regresion DESPUES
    after_hashes = {
        "world_hash": _hash_node_tree(world.node_tree if (world and world.use_nodes) else None),
        "sun_hash": _hash_sun(sun),
        "legacy_roof_mat_hash": _hash_node_tree(legacy_mat.node_tree if legacy_mat.use_nodes else None),
        "other_mats_hash": _all_other_mats_hash(),
    }
    g_aft, f_aft = _hash_all_geom_and_non_target_faces(target_faces_by_obj)
    after_hashes["geometry_verts_uvs_hash"] = g_aft
    after_hashes["non_target_faces_mat_idx_hash"] = f_aft

    for k, v_bef in before_hashes.items():
        assert after_hashes[k] == v_bef, f"REGRESION DETECTADA en {k}: {v_bef} != {after_hashes[k]}"

    new_images = sorted({im.name for im in bpy.data.images} - imgs_before)
    assert set(new_images).issubset(set(ROOF_REAL_2K_FILES)), f"Imagenes inesperadas agregadas: {new_images}"
    for req_fn in ROOF_REAL_2K_FILES:
        assert bpy.data.images.get(req_fn) is not None, f"Falta imagen en .blend: {req_fn}"

    cal_path = REPO_ROOT / "renders" / "trabajo" / "techo_terminal" / "03_calibracion" / "calibracion.json"
    cal_summary = None
    if cal_path.is_file():
        cal = json.loads(cal_path.read_text(encoding="utf-8"))
        cal_summary = {
            "all_pass": cal.get("all_pass"),
            "params": cal.get("params"),
            "CAM_AEREA_45_v2": cal.get("metrics", {}).get("CAM_AEREA_45_v2"),
            "CAM_CENITAL_v2": cal.get("metrics", {}).get("CAM_CENITAL_v2"),
            "delta_e_2000_best_ev": cal.get("metrics", {}).get("delta_e_2000_best_ev"),
        }

    disk_mb_4k = 0.0
    hero_roof_dir = HERO_DIR / "ext_techo_terminal_real"
    if hero_roof_dir.is_dir():
        disk_mb_4k = round(sum(p.stat().st_size for p in hero_roof_dir.iterdir() if p.is_file()) / 1048576.0, 2)

    return {
        "material": ROOF_REAL_MAT_NAME,
        "scope_json": "04_Trabajo en equipo/alcance_techo_terminal.json",
        **assign_res,
        "declared_2k_maps": list(ROOF_REAL_2K_FILES),
        "new_images": new_images,
        "hero_4k_disk_mb": disk_mb_4k,
        "anti_regression_hashes_match": True,
        "anti_regression_hashes": after_hashes,
        "calibration_summary": cal_summary,
    }


def fix_global_exterior_lighting() -> dict[str, Any]:
    """Global: Hora real 8:00 AM VET en SVBC (rustig_koppie_puresky, Este ~94.5 deg, elev 28.257 deg)."""
    elev_deg = 28.257
    u_sun_measured = 0.59717
    az_compass_deg = 94.5
    sun_energy = 5.90
    sun_color = (1.0, 0.925, 0.805)
    sun_angle_deg = 0.55
    bg_gi_val = 1.05
    bg_sky_val = 1.50
    sky_hsv_val = (0.500, 1.10, 0.96)

    el_r = math.radians(elev_deg)
    az_r = math.radians(az_compass_deg)
    to_sun_world = Vector(
        (math.cos(el_r) * math.sin(az_r), math.cos(el_r) * math.cos(az_r), math.sin(el_r))
    ).normalized()

    phi_tex_sun_deg = (0.5 - u_sun_measured) * 360.0
    az_math_deg = math.degrees(math.atan2(to_sun_world.y, to_sun_world.x))
    rot_z_deg = (phi_tex_sun_deg - az_math_deg) % 360.0

    morning_hdri_path = TEX_L10_6 / "rustig_koppie_puresky_2k.exr"
    img_morning = _load_image(morning_hdri_path, colorspace="Linear", pack=True)

    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun and sun.type == "LIGHT":
        sun.hide_render = False
        sun.hide_viewport = False
        sun.rotation_euler = (-to_sun_world).to_track_quat("-Z", "Y").to_euler()
        sun.data.energy = sun_energy
        sun.data.color = sun_color
        sun.data.angle = math.radians(sun_angle_deg)

    bg_gi = None
    bg_sky = None
    w = bpy.context.scene.world
    if w and w.use_nodes:
        for n in w.node_tree.nodes:
            if n.type == "TEX_ENVIRONMENT":
                n.image = img_morning
            elif n.type == "MAPPING":
                n.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_z_deg))
            elif n.type == "BACKGROUND":
                ci = n.inputs.get("Color")
                if ci and ci.is_linked and ci.links[0].from_node.type == "TEX_ENVIRONMENT":
                    n.inputs["Strength"].default_value = bg_gi_val
                    bg_gi = bg_gi_val
                else:
                    n.inputs["Strength"].default_value = bg_sky_val
                    bg_sky = bg_sky_val
            elif n.type == "HUE_SAT" and n.name == "IUAC_L5_SkyHSV":
                n.inputs["Hue"].default_value = sky_hsv_val[0]
                n.inputs["Saturation"].default_value = sky_hsv_val[1]
                n.inputs["Value"].default_value = sky_hsv_val[2]

    return {
        "time_of_day": "08:00_VET_SVBC",
        "hdri_image": img_morning.name,
        "sun_elev_deg": elev_deg,
        "sun_az_compass_deg": az_compass_deg,
        "u_sun_measured": u_sun_measured,
        "mapping_rot_z_deg": round(rot_z_deg, 3),
        "to_sun_world": [round(float(c), 4) for c in to_sun_world],
        "sun_energy": sun_energy,
        "sun_color": list(sun_color),
        "sun_angle_deg": sun_angle_deg,
        "bg_gi": bg_gi,
        "bg_sky": bg_sky,
        "sky_hsv": list(sky_hsv_val),
    }


def main() -> int:
    args = _parse_args()
    out_blend = Path(args.output).resolve()
    rep_path = Path(args.report_json).resolve()
    rep_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[L10_6] Abriendo fuente SOLO LECTURA: {SRC_DEFAULT}", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(SRC_DEFAULT))

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    assert root is not None, "Falta INT_FINAL_Edificio_IUAC_Root"
    bpy.context.view_layer.update()
    R = root.matrix_world.copy()
    R_inv = R.inverted_safe()

    report: dict[str, Any] = {
        "source": str(SRC_DEFAULT),
        "output": str(out_blend),
        "blender_version": bpy.app.version_string,
        "fixes": {},
    }
    report["fixes"]["img0_v5_10_ceiling"] = fix_v5_10_ceiling_gap(root, R, R_inv)
    report["fixes"]["img1_2_v5_9_floor_wainscot"] = fix_v5_9_floor_and_wainscot(root, R, R_inv)
    report["fixes"]["img5_v2_4_east_roof_hole"] = fix_v2_4_east_roof_hole(root)
    report["fixes"]["v2_4_patioac_murete_sur"] = fix_v2_4_patioac_murete_sur(R, R_inv)
    report["fixes"]["img6_v2_6_stair_soffit"] = fix_v2_6_curved_stair_soffit(root)
    report["fixes"]["img7_v2_7_iuac_plaque"] = fix_v2_7_iuac_plaque(root, R, R_inv)
    report["fixes"]["img3_8_16_17_classrooms"] = fix_classrooms_eco_lighting()
    report["fixes"]["img9_v5_12_no_rust"] = fix_v5_12_remove_wall_rust()
    report["fixes"]["img15_v4_3_roof_4k"] = fix_v4_3_roof_membrane_4k()
    report["fixes"]["img18_19_v1_5_apron_terrain"] = fix_v1_5_apron_and_terrain(R_inv)
    report["fixes"]["coplanar_road_self_overlaps"] = fix_coplanar_road_self_overlaps()
    report["fixes"]["img20_v5_11_porthole_handrail"] = fix_v5_11_porthole_and_handrail(root, R, R_inv)
    report["fixes"]["img21_v6_1_monitor_support"] = fix_v6_1_instructor_monitor_support(root, R, R_inv)
    report["fixes"]["img22_v5_6_ceiling_hole"] = fix_v5_6_ceiling_hole(root)
    report["fixes"]["v5_1_corridor_end_led"] = fix_v5_1_corridor_end_led(root, R, R_inv)
    report["fixes"]["v5_1_corridor_structure_photogrammetric"] = fix_v5_1_corridor_structure_photogrammetric(root, R, R_inv)
    report["fixes"]["v5_1_north_hallway_ceiling"] = fix_v5_1_north_hallway_ceiling(root, R, R_inv)
    report["fixes"]["v5_1_kilo_door_realista"] = fix_v5_1_kilo_door_realista(root, R, R_inv)
    report["fixes"]["img23_v5_7_reception_glass"] = fix_v5_7_reception_glass()
    report["fixes"]["img24_v5_8_portico_lighting"] = fix_v5_8_portico_lighting(root)
    report["fixes"]["staircase_oneway_blue_mirror_glass"] = fix_staircase_oneway_blue_mirror_glass()
    report["fixes"]["reception_portal_floor_line"] = fix_reception_portal_floor_line(root, R, R_inv)
    report["fixes"]["reception_portal_white_jambs"] = fix_reception_portal_white_jambs(root, R, R_inv)
    report["fixes"]["reception_fire_cabinet_extinguisher"] = fix_reception_fire_cabinet_extinguisher(root, R, R_inv)
    report["fixes"]["pb_zona1_bench_blenderkit"] = fix_pb_zona1_bench_blenderkit(root, R, R_inv)
    report["fixes"]["se_cobertizo_rejas_l10_6"] = fix_se_cobertizo_rejas_l10_6(root, R, R_inv)
    report["fixes"]["pa1_alfa_bravo_windows_and_ceiling"] = fix_pa1_alfa_bravo_windows_and_ceiling(root, R, R_inv)
    report["fixes"]["airside_north_sidewalk_and_dirt_car"] = fix_airside_north_sidewalk_and_remove_dirt_car(root, R, R_inv)
    report["fixes"]["unify_blue_walls_to_tower_l10_6"] = fix_unify_blue_walls_to_tower_l10_6()
    report["fixes"]["airside_black_mirror_glass_l10_6"] = fix_airside_black_mirror_glass_l10_6()
    report["fixes"]["hangares_concrete_weathered_light_l10_6"] = fix_hangares_concrete_weathered_light_l10_6()
    report["fixes"]["terminal_roof_real_l10_7"] = fix_terminal_roof_real_l10_7(root, R, R_inv)
    report["fixes"]["global_exterior_lighting"] = fix_global_exterior_lighting()
    report["fixes"]["storyboard_doors_rig_and_open"] = rig_and_open_all_storyboard_doors(bpy, root, R, R_inv)

    # Verificar imagenes sin empaquetar validas (sin rutas /tmp huerfanas)
    missing = []
    for im in bpy.data.images:
        if im.name in ("Render Result", "Viewer Node") or im.type == "RENDER_RESULT":
            continue
        if im.packed_file is None and im.source == "FILE":
            ap = Path(bpy.path.abspath(im.filepath))
            if not ap.is_file():
                missing.append({"name": im.name, "filepath": im.filepath})
    report["missing_unpacked_before_save"] = missing

    print(f"[L10_6] Guardando atomicamente -> {out_blend}...", flush=True)
    safe_save_blend(bpy, out_blend, protected_paths=[SRC_DEFAULT])
    report["output_size_mb"] = round(out_blend.stat().st_size / 1048576.0, 2)
    rep_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[L10_6] COMPLETADO: {out_blend.name} ({report['output_size_mb']} MB) | missing={len(missing)}", flush=True)
    print(json.dumps(report["fixes"], indent=2, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
