#!/usr/bin/env python3
"""
scripts/realismo/aplicar_ajustes_c2_c4_l9.py

Aplica de forma 100% idempotente los 3 ajustes puntuales del usuario sobre
`10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend` (Blender 3.6.23 LTS, 0 CU):
  1. Chimenea industrial `SVBC_Anexo_Hero_Chimenea_Ind`: escala 0.5x desde su
     base en azotea (-18.15, 0.85, 6.00) + empalme del ducto final en
     `SVBC_Anexo_Hero_Techo_Bloque` sin huecos.
  2. Distribuidor Oeste: elimina las losas `M3_Isla_Distribuidor_Oeste_Base` y
     `M3_Isla_Distribuidor_Oeste_Brocal` para exponer `M4_Terreno_Ortofoto_IUAC_z19`
     (`Z = -0.086 m`) y baja al suelo real los 7 EMPTYs apoyados sobre ella.
  3. Recepcion PB (`C4`): retrae los vertices intrusivos de `PB_PP_Zona1_Muros_CEMA`
     (`y < 5.335` en Local-B) hacia `y = 5.340` para eliminar la linea vertical
     coplanar sobre `PB_RecP_Muro_Norte` (`y = 4.840`).

Uso:
  blender --background --factory-startup <in.blend> --python-exit-code 1 \
    --python scripts/realismo/aplicar_ajustes_c2_c4_l9.py -- \
    --blend escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L9_ENTORNO_ESE.blend \
    --report-json renders/trabajo/00_realismo_qa/entorno_ese_l9/ajustes_c2_c4_l9_report.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402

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

FACADE_COLS = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)

ISLA_SLABS_TO_REMOVE = (
    "M3_Isla_Distribuidor_Oeste_Base",
    "M3_Isla_Distribuidor_Oeste_Brocal",
)

ISLA_GROUND_EMPTIES = (
    "INTB_Isla_Palma_01",
    "INTB_Sign_sign_giveway_01",
    "INTB_Veg_grass_tuft_02",
    "INTB_Veg_grass_tuft_04",
    "INTB_Veg_grass_tuft_06",
    "INTB_Veg_shrub_b_03",
    "INTB_Veg_shrub_c_05",
)

TARGET_GROUND_Z = -0.086


def _mat_sig(mat: Any) -> str:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return "NONE"
    h = hashlib.md5()
    for n in sorted(mat.node_tree.nodes, key=lambda x: x.name):
        h.update(f"{n.name}:{n.type}".encode("utf-8"))
        for inp in n.inputs:
            if hasattr(inp, "default_value"):
                try:
                    val = inp.default_value
                    if hasattr(val, "__len__") and not isinstance(val, str):
                        h.update(str([round(float(x), 5) for x in val]).encode("utf-8"))
                    elif isinstance(val, (int, float, bool, str)):
                        h.update(str(val).encode("utf-8"))
                except Exception:
                    pass
    for lnk in sorted(
        mat.node_tree.links,
        key=lambda l: (l.from_node.name, l.from_socket.name, l.to_node.name, l.to_socket.name),
    ):
        h.update(f"{lnk.from_node.name}.{lnk.from_socket.name}->{lnk.to_node.name}.{lnk.to_socket.name}".encode("utf-8"))
    return h.hexdigest()


def _facade_sig(bpy: Any) -> str:
    h = hashlib.md5()
    seen: set[str] = set()
    for cn in FACADE_COLS:
        col = bpy.data.collections.get(cn)
        if col is None:
            continue
        for o in sorted(col.all_objects, key=lambda x: x.name):
            if o.name in seen:
                continue
            seen.add(o.name)
            row: dict[str, Any] = {
                "name": o.name,
                "hide_render": bool(o.hide_render),
                "mw": [round(float(v), 5) for r in o.matrix_world for v in r],
            }
            if o.type == "MESH" and o.data is not None:
                row["nv"] = len(o.data.vertices)
                row["np"] = len(o.data.polygons)
            h.update(json.dumps(row, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def _flat_mw(obj: Any) -> list[float]:
    return [float(v) for r in obj.matrix_world for v in r]


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", required=True)
    ap.add_argument("--report-json", required=True)
    return ap.parse_args(argv)


def main() -> int:
    import bmesh
    import bpy
    from mathutils import Vector

    t0 = time.time()
    args = _parse_args()
    blend_p = Path(args.blend).resolve()

    locked_before = {nm: _mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    facade_before = _facade_sig(bpy)
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    pistas = bpy.data.objects.get("SVBC_Pistas_15_33_y_02_20")
    assert root is not None and pistas is not None, "Faltan objetos ancla IUAC/Pistas"
    mw_root_before = _flat_mw(root)
    mw_pistas_before = _flat_mw(pistas)
    respaldo = bpy.data.collections.get("07_Respaldo_Interior_Temporal")
    respaldo_before = len(respaldo.objects) if respaldo else 0

    # ------------------------------------------------------------------
    # Ajuste 1: Chimenea SVBC_Anexo_Hero_Chimenea_Ind -> 0.5x + empalme ducto
    # ------------------------------------------------------------------
    ch = bpy.data.objects.get("SVBC_Anexo_Hero_Chimenea_Ind")
    assert ch is not None and ch.type == "MESH", "No se encontro SVBC_Anexo_Hero_Chimenea_Ind"
    bpy.context.view_layer.update()
    bb_ch_before = [ch.matrix_world @ Vector(c) for c in ch.bound_box]
    h_before = max(v.z for v in bb_ch_before) - min(v.z for v in bb_ch_before)
    zmin_before = min(v.z for v in bb_ch_before)
    scaled_now = False
    if h_before > 6.0 and not bool(ch.get("iuac_scaled_half", False)):
        pivot = Vector((-18.15, 0.85, 6.00))
        bm_ch = bmesh.new()
        bm_ch.from_mesh(ch.data)
        for v in bm_ch.verts:
            v.co = pivot + 0.5 * (v.co - pivot)
        bmesh.ops.recalc_face_normals(bm_ch, faces=bm_ch.faces)
        bm_ch.to_mesh(ch.data)
        bm_ch.free()
        ch.data.update()
        ch["iuac_scaled_half"] = True
        scaled_now = True

    bpy.context.view_layer.update()
    bb_ch_after = [ch.matrix_world @ Vector(c) for c in ch.bound_box]
    h_after = max(v.z for v in bb_ch_after) - min(v.z for v in bb_ch_after)
    zmin_after = min(v.z for v in bb_ch_after)

    # Ajustar extremo del ducto en SVBC_Anexo_Hero_Techo_Bloque hacia la tolva reducida (-18.15, 0.85, 6.62)
    rf = bpy.data.objects.get("SVBC_Anexo_Hero_Techo_Bloque")
    duct_verts_moved = 0
    if rf is not None and rf.type == "MESH" and not bool(rf.get("iuac_duct_adjusted_half", False)):
        bm_rf = bmesh.new()
        bm_rf.from_mesh(rf.data)
        for v in bm_rf.verts:
            if v.co.x <= -17.50 and 0.55 <= v.co.y <= 1.15 and 6.60 <= v.co.z <= 7.30:
                v.co.x = -18.15
                v.co.z = 6.62 + 0.65 * (v.co.z - 6.95)
                v.co.y = 0.85 + 0.65 * (v.co.y - 0.85)
                duct_verts_moved += 1
        if duct_verts_moved > 0:
            bmesh.ops.recalc_face_normals(bm_rf, faces=bm_rf.faces)
            bm_rf.to_mesh(rf.data)
            rf.data.update()
            rf["iuac_duct_adjusted_half"] = True
        bm_rf.free()

    # ------------------------------------------------------------------
    # Ajuste 2: Eliminar losas/alfombra Distribuidor Oeste + bajar 7 EMPTYs
    # ------------------------------------------------------------------
    removed_slabs: list[str] = []
    for nm in ISLA_SLABS_TO_REMOVE:
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            me = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if me is not None and me.users == 0 and isinstance(me, bpy.types.Mesh):
                bpy.data.meshes.remove(me)
            removed_slabs.append(nm)

    lowered_empties: dict[str, list[float]] = {}
    for nm in ISLA_GROUND_EMPTIES:
        ob = bpy.data.objects.get(nm)
        if ob is None:
            continue
        z_old = float(ob.matrix_world.translation.z)
        if abs(z_old - TARGET_GROUND_Z) > 0.005:
            if ob.parent is None:
                ob.location.z = TARGET_GROUND_Z
            else:
                mw = ob.matrix_world.copy()
                mw.translation.z = TARGET_GROUND_Z
                ob.matrix_world = mw
        lowered_empties[nm] = [round(z_old, 4), round(float(ob.location.z), 4)]

    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    isla_ray_checks: dict[str, Any] = {}
    for px, py in ((124.3, -3.0), (112.0, 10.0)):
        ok, loc, _, _, hit_ob, _ = bpy.context.scene.ray_cast(
            deps, Vector((px, py, 5.0)), Vector((0.0, 0.0, -1.0)), distance=10.0
        )
        isla_ray_checks[f"{px},{py}"] = {
            "hit": hit_ob.name if (ok and hit_ob) else None,
            "z": round(float(loc.z), 4) if ok else None,
        }
        assert ok and hit_ob is not None and hit_ob.name == "M4_Terreno_Ortofoto_IUAC_z19", (
            f"Primer impacto inesperado en ({px},{py}): {isla_ray_checks[f'{px},{py}']}"
        )

    # ------------------------------------------------------------------
    # Ajuste 3: Retraer PB_PP_Zona1_Muros_CEMA (y < 5.335 -> 5.340)
    # ------------------------------------------------------------------
    z1 = bpy.data.objects.get("PB_PP_Zona1_Muros_CEMA")
    assert z1 is not None and z1.type == "MESH", "No se encontro PB_PP_Zona1_Muros_CEMA"
    inv_root = root.matrix_world.inverted()
    to_root = inv_root @ z1.matrix_world
    from_root = to_root.inverted()

    bm_z1 = bmesh.new()
    bm_z1.from_mesh(z1.data)
    z1_verts_moved = 0
    for v in bm_z1.verts:
        lp = to_root @ v.co
        if 5.95 <= lp.x <= 6.20 and 4.80 <= lp.y < 5.335:
            lp.y = 5.340
            v.co = from_root @ lp
            z1_verts_moved += 1
    if z1_verts_moved > 0:
        bmesh.ops.recalc_face_normals(bm_z1, faces=bm_z1.faces)
        bm_z1.to_mesh(z1.data)
        z1.data.update()
    bm_z1.free()

    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    mw_r = root.matrix_world
    wall_hits: list[dict[str, Any]] = []
    for i in range(11):
        lx = 5.5 + i * 0.1
        orig = mw_r @ Vector((lx, 3.5, 2.0))
        dest = mw_r @ Vector((lx, 5.2, 2.0))
        dvec = (dest - orig).normalized()
        ok, loc, _, _, hit_ob, _ = bpy.context.scene.ray_cast(deps, orig, dvec, distance=2.0)
        lp = inv_root @ loc if ok else None
        rec = {
            "lx": round(lx, 2),
            "hit": hit_ob.name if (ok and hit_ob) else None,
            "ly": round(float(lp.y), 4) if lp else None,
        }
        wall_hits.append(rec)
        assert ok and hit_ob is not None and hit_ob.name == "PB_RecP_Muro_Norte", (
            f"Interferencia en pared Recepcion PB en lx={lx:.2f}: {rec}"
        )
        assert abs(float(lp.y) - 4.840) < 0.01, f"Coordenada Y inesperada en pared Recepcion: {rec}"

    # ------------------------------------------------------------------
    # Aserciones de integridad globales
    # ------------------------------------------------------------------
    locked_after = {nm: _mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = [nm for nm in LOCKED_MATERIALS if locked_before[nm] != locked_after[nm]]
    assert not locked_diffs, f"LOCKED_MATERIALS_MODIFIED: {locked_diffs}"
    assert facade_before == _facade_sig(bpy), "FACADES_MODIFIED"
    d_root = max(abs(a - b) for a, b in zip(mw_root_before, _flat_mw(root)))
    d_pistas = max(abs(a - b) for a, b in zip(mw_pistas_before, _flat_mw(pistas)))
    assert max(d_root, d_pistas) < 1e-6, f"ANCHOR_MOVED: root={d_root} pistas={d_pistas}"
    respaldo_after = len(respaldo.objects) if respaldo else 0
    assert respaldo_after == respaldo_before, f"RESPALDO_CHANGED: {respaldo_before}->{respaldo_after}"
    assert 3.8 <= h_after <= 4.7, f"Altura chimenea inesperada tras 0.5x: {h_after:.3f}"

    saved = safe_save_blend(
        bpy,
        blend_p,
        protected_paths=[
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend",
            REPO_ROOT / "escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend",
        ],
        compress=True,
    )

    rep = {
        "status": "PASS",
        "blend": str(saved),
        "blend_mb": round(saved.stat().st_size / 1048576.0, 2),
        "fix1_chimenea": {
            "scaled_now": scaled_now,
            "height_before_m": round(h_before, 3),
            "height_after_m": round(h_after, 3),
            "zmin_before_m": round(zmin_before, 3),
            "zmin_after_m": round(zmin_after, 3),
            "duct_verts_moved": duct_verts_moved,
        },
        "fix2_isla_distribuidor": {
            "removed_slabs": removed_slabs,
            "lowered_empties": lowered_empties,
            "ray_checks": isla_ray_checks,
        },
        "fix3_pared_recepcion_pb": {
            "z1_verts_moved": z1_verts_moved,
            "wall_ray_checks": wall_hits,
        },
        "invariants": {
            "locked_materials_intact": True,
            "facades_intact": True,
            "anchor_max_delta": max(d_root, d_pistas),
            "respaldo_objs": respaldo_after,
        },
        "elapsed_s": round(time.time() - t0, 2),
    }
    rp = Path(args.report_json).resolve()
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[AJUSTES_C2_C4_OK] chim={h_before:.2f}->{h_after:.2f}m duct_v={duct_verts_moved} "
        f"slabs_rm={removed_slabs} empties={len(lowered_empties)} z1_v={z1_verts_moved} "
        f"blend={rep['blend_mb']} MiB",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
