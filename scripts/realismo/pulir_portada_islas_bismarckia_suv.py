"""
scripts/realismo/pulir_portada_islas_bismarckia_suv.py

Pulido de portada en `09_MAESTRO_REALISMO.blend` (Blender 3.6.23 LTS, idempotente):
  1. Engrosa radialmente el tronco de `_Tpl_Bismarckia_Nobilis_Real` (`1.32x` en
     `z <= 1.75 m`, transición smoothstep hasta `1.00` en `z >= 2.60 m`) y agranda
     las 13 instancias `Realismo_Bismarckia_01..13` por `1.24x` (`~5.8-6.5 m`).
  2. Corrige las ruedas sobresalidas de la SUV blanca re-apuntando las 24
     instancias de `_Tpl_suv_blanco` -> `_Tpl_M3_suv_blanco` (geometría simétrica
     horneada sin el Mirror desplazado) con `inst.color = blanco`.
  3. Instala grama 3D verde densa con relieve (`grass_medium_01_IslasVerde`,
     `Dead Amount = 0.06`) en las 12 islas de portada (`Ext_Cesped_PBR`) con
     margen anti-desborde `0.22 m` para no tocar brocales amarillos ni aceras.
"""
from __future__ import annotations

import argparse
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

ISLAND_MESH_NAMES = [
    "Isla_Divisoria_Der_Bismarckia_Relleno",
    "Isla_Central_Cesped_NC",
    "Isla_Central_Cesped_NE",
    "Isla_Central_Cesped_NO",
    "Isla_Central_Cesped_SC",
    "Isla_Central_Cesped_SE",
    "Isla_Central_Cesped_SO",
    "Isla_Divisoria_Oeste_Seg1_Relleno",
    "Isla_Divisoria_Oeste_Seg2_Relleno",
    "Isla_Jardin_Guardia_Relleno",
    "Isla_Jardin_Volado_Relleno",
    "Isla_PrimerPlano_Der_Relleno",
]


def _smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - edge0) / max(1e-6, edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def thicken_and_scale_bismarckia(bpy: Any) -> None:
    tpl_col = bpy.data.collections.get("_Tpl_Bismarckia_Nobilis_Real")
    if tpl_col:
        for obj in tpl_col.objects:
            if obj.type == "MESH" and obj.data and not obj.get("iuac_trunk_thickened"):
                for v in obj.data.vertices:
                    z = v.co.z
                    if z < 2.60:
                        if z <= 1.75:
                            f = 1.32
                        else:
                            f = 1.32 + (1.00 - 1.32) * _smoothstep(1.75, 2.60, z)
                        v.co.x *= f
                        v.co.y *= f
                obj.data.update()
                obj["iuac_trunk_thickened"] = True
                print(f"[bismarckia] Tronco engrosado (1.32x) en {obj.name}", flush=True)

    bcol = bpy.data.collections.get("Realismo_Palmas_Bismarckia")
    scaled_n = 0
    if bcol:
        for inst in bcol.objects:
            if not inst.get("iuac_scaled_124"):
                inst.scale = (inst.scale.x * 1.24, inst.scale.y * 1.24, inst.scale.z * 1.24)
                inst["iuac_scaled_124"] = True
                scaled_n += 1
    print(f"[bismarckia] Instancias agrandadas 1.24x: {scaled_n}", flush=True)


def fix_white_suv_wheels(bpy: Any) -> int:
    src_col = bpy.data.collections.get("_Tpl_suv_blanco")
    dst_col = bpy.data.collections.get("_Tpl_M3_suv_blanco")
    if src_col is None or dst_col is None:
        print(f"[suv] WARN: src={src_col is not None} dst={dst_col is not None}", flush=True)
        return 0
    moved = 0
    for o in bpy.data.objects:
        if o.type == "EMPTY" and o.instance_collection == src_col:
            o.instance_collection = dst_col
            o.color = (0.86, 0.87, 0.88, 1.0)
            moved += 1
    still_used = any(o.type == "EMPTY" and o.instance_collection == src_col for o in bpy.data.objects)
    if not still_used:
        for obj in list(src_col.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(src_col)
        print(f"[suv] _Tpl_suv_blanco eliminado tras re-apuntar {moved} instancias -> _Tpl_M3_suv_blanco", flush=True)
    else:
        print(f"[suv] {moved} instancias re-apuntadas (aún quedan referencias a _Tpl_suv_blanco)", flush=True)
    return moved


def _create_green_island_grass_material(bpy: Any) -> Any:
    base_mat = bpy.data.materials.get("grass_medium_01.002")
    if base_mat is None:
        return None
    old = bpy.data.materials.get("grass_medium_01_IslasVerde")
    if old is not None:
        mat = old
    else:
        mat = base_mat.copy()
        mat.name = "grass_medium_01_IslasVerde"
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.name.startswith("IUAC_GramaDry_"):
            nt.nodes.remove(n)
    for n in nt.nodes:
        if n.type == "GROUP" and n.node_tree and "grass_medium_01" in n.node_tree.name.lower():
            dead_inp = n.inputs.get("Dead Amount")
            if dead_inp is not None:
                for lk in list(dead_inp.links):
                    nt.links.remove(lk)
                dead_inp.default_value = 0.06
            for sn, val in (("Value", 1.15), ("Saturation", 1.05), ("Translucency", 0.32)):
                inp = n.inputs.get(sn)
                if inp is not None:
                    for lk in list(inp.links):
                        nt.links.remove(lk)
                    inp.default_value = val
    print("[islas] Material grass_medium_01_IslasVerde listo (Dead=0.06, Value=1.15, Sat=1.05)", flush=True)
    return mat


def _build_island_carpet_patches(bpy: Any, bmesh: Any, green_mat: Any) -> Any:
    from mathutils import Matrix  # type: ignore

    col_hero_src = bpy.data.collections.get("_Tpl_PH_Grama_Hero")
    if col_hero_src is None:
        raise RuntimeError("Falta _Tpl_PH_Grama_Hero.")
    hero_src = [
        o for o in col_hero_src.objects
        if o.type == "MESH" and o.data and len(o.data.polygons) >= 450
        and "dead" not in o.name.lower() and "geometry_nodes" not in o.name.lower()
    ]
    if not hero_src:
        raise RuntimeError("Sin mechones frondosos en _Tpl_PH_Grama_Hero.")

    old = bpy.data.collections.get("_Tpl_PH_Carpet_IslasVerde")
    if old is not None:
        for o in list(old.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old)
    col_out = bpy.data.collections.new("_Tpl_PH_Carpet_IslasVerde")
    col_out.use_fake_user = True

    rng = random.Random(777)
    for pi in range(4):
        bm_out = bmesh.new()
        out_uv = bm_out.loops.layers.uv.new("UVMap")
        for i in range(12):
            src = rng.choice(hero_src)
            r = 0.0 if i == 0 else 0.34 * math.sqrt(rng.random())
            ang = rng.uniform(0.0, 2.0 * math.pi)
            tx = r * math.cos(ang)
            ty = r * math.sin(ang)
            rz = rng.uniform(0.0, 2.0 * math.pi)
            sc_xy = rng.uniform(1.15, 1.45)
            sc_z = rng.uniform(0.85, 1.15)
            xf = Matrix.Translation((tx, ty, 0.0)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Diagonal((sc_xy, sc_xy, sc_z, 1.0))

            bm_src = bmesh.new()
            bm_src.from_mesh(src.data)
            bm_src.transform(xf)
            src_uv = bm_src.loops.layers.uv.active
            vmap = {v.index: bm_out.verts.new(v.co) for v in bm_src.verts}
            for f in bm_src.faces:
                try:
                    nf = bm_out.faces.new([vmap[v.index] for v in f.verts])
                    nf.smooth = f.smooth
                    nf.material_index = 0
                    if src_uv is not None:
                        for ol, nl in zip(f.loops, nf.loops):
                            nl[out_uv].uv = ol[src_uv].uv
                except ValueError:
                    pass
            bm_src.free()

        m_out = bpy.data.meshes.new(f"TplPH_Carpet_IslasVerde_{pi+1:02d}_Mesh")
        bm_out.to_mesh(m_out)
        bm_out.free()
        if green_mat is not None:
            m_out.materials.append(green_mat)
        m_out.update()
        o_out = bpy.data.objects.new(f"TplPH_Carpet_IslasVerde_{pi+1:02d}", m_out)
        col_out.objects.link(o_out)
    print("[islas] 4 parches compactos _Tpl_PH_Carpet_IslasVerde listos (radio 0.34m)", flush=True)
    return col_out


def _build_gn_islas(bpy: Any, col: Any) -> Any:
    ng_name = "GN_IUAC_Grama3D_IslasVerde"
    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(name=ng_name, type="GeometryNodeTree")
    ng.inputs.new("NodeSocketGeometry", "Geometry")
    ng.outputs.new("NodeSocketGeometry", "Geometry")

    def _active_out(node: Any) -> Any:
        return next(o for o in node.outputs if o.enabled)

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-600, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (420, 0)

    n_col = ng.nodes.new("GeometryNodeCollectionInfo")
    n_col.location = (-360, -200)
    n_col.transform_space = "RELATIVE"
    n_col.inputs["Collection"].default_value = col
    n_col.inputs["Separate Children"].default_value = True
    n_col.inputs["Reset Children"].default_value = True

    n_rz = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rz.data_type = "FLOAT"
    n_rz.inputs["Name"].default_value = "grama_rot_z"
    n_rz.location = (-560, -400)
    n_tx = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_tx.data_type = "FLOAT"
    n_tx.inputs["Name"].default_value = "grama_tilt_x"
    n_tx.location = (-560, -560)
    n_ty = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_ty.data_type = "FLOAT"
    n_ty.inputs["Name"].default_value = "grama_tilt_y"
    n_ty.location = (-560, -720)

    n_rot = ng.nodes.new("ShaderNodeCombineXYZ")
    n_rot.location = (-320, -480)
    ng.links.new(_active_out(n_tx), n_rot.inputs["X"])
    ng.links.new(_active_out(n_ty), n_rot.inputs["Y"])
    ng.links.new(_active_out(n_rz), n_rot.inputs["Z"])

    n_sc_attr = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_sc_attr.data_type = "FLOAT"
    n_sc_attr.inputs["Name"].default_value = "grama_scale"
    n_sc_attr.location = (-560, -900)
    n_sc = ng.nodes.new("ShaderNodeCombineXYZ")
    n_sc.location = (-320, -900)
    ng.links.new(_active_out(n_sc_attr), n_sc.inputs["X"])
    ng.links.new(_active_out(n_sc_attr), n_sc.inputs["Y"])
    ng.links.new(_active_out(n_sc_attr), n_sc.inputs["Z"])

    n_inst = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_inst.location = (80, 0)
    n_inst.inputs["Pick Instance"].default_value = True

    ng.links.new(n_in.outputs["Geometry"], n_inst.inputs["Points"])
    ng.links.new(n_col.outputs["Instances"], n_inst.inputs["Instance"])
    ng.links.new(n_rot.outputs["Vector"], n_inst.inputs["Rotation"])
    ng.links.new(n_sc.outputs["Vector"], n_inst.inputs["Scale"])
    ng.links.new(n_inst.outputs["Instances"], n_out.inputs["Geometry"])
    return ng


def _enrich_ext_cesped_base(bpy: Any) -> None:
    mat = bpy.data.materials.get("Ext_Cesped_PBR")
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return
    if nt.nodes.get("IUAC_Islas_DarkHSV"):
        return
    bc = bsdf.inputs.get("Base Color")
    if bc and bc.is_linked:
        src = bc.links[0].from_socket
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "IUAC_Islas_DarkHSV"
        hsv.location = (bsdf.location.x - 240, bsdf.location.y + 120)
        hsv.inputs["Hue"].default_value = 0.505
        hsv.inputs["Saturation"].default_value = 1.08
        hsv.inputs["Value"].default_value = 0.42
        nt.links.new(src, hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bc)
    elif bc:
        bc.default_value = (0.042, 0.080, 0.018, 1.0)
    r_inp = bsdf.inputs.get("Roughness")
    if r_inp is not None and not r_inp.is_linked:
        r_inp.default_value = 0.88
    sp = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sp is not None and not sp.is_linked:
        sp.default_value = 0.20
    print("[islas] Ext_Cesped_PBR oscurecido como base de contacto mate.", flush=True)


def install_island_3d_grass(bpy: Any, bmesh: Any) -> int:
    from mathutils import Vector  # type: ignore
    from mathutils.bvhtree import BVHTree  # type: ignore

    green_mat = _create_green_island_grass_material(bpy)
    col_patches = _build_island_carpet_patches(bpy, bmesh, green_mat)
    ng = _build_gn_islas(bpy, col_patches)
    _enrich_ext_cesped_base(bpy)

    gcol = bpy.data.collections.get("Realismo_Grama_3D_PolyHaven")
    if gcol is None:
        gcol = bpy.data.collections.new("Realismo_Grama_3D_PolyHaven")
        bpy.context.scene.collection.children.link(gcol)

    old_pts = bpy.data.objects.get("Realismo_Grama3D_Islas_Fachada")
    if old_pts is not None:
        bpy.data.objects.remove(old_pts, do_unlink=True)

    # Preparar BVHTree global de escena excluyendo islas/grama/palmeras/vehículos
    deps = bpy.context.evaluated_depsgraph_get()
    scene = bpy.context.scene
    # Ocultar temporalmente objetos que no deben bloquear puntos
    bcol = bpy.data.collections.get("Realismo_Palmas_Bismarckia")
    prev_bcol = bcol.hide_viewport if bcol else False
    if bcol:
        bcol.hide_viewport = True

    rng = random.Random(31415)
    pts: list[tuple[float, float, float]] = []
    rot_z: list[float] = []
    tilt_x: list[float] = []
    tilt_y: list[float] = []
    scales: list[float] = []

    density = 5.5  # pts / m² con parches de radio 0.34 m -> cobertura continua y densa
    margin = 0.22
    offsets = ((margin, 0.0), (-margin, 0.0), (0.0, margin), (0.0, -margin))

    deps = bpy.context.evaluated_depsgraph_get()
    for inm in ISLAND_MESH_NAMES:
        obj = bpy.data.objects.get(inm)
        if obj is None or obj.type != "MESH" or not obj.data:
            print(f"[islas] WARN: no existe {inm}", flush=True)
            continue
        mw = obj.matrix_world
        # BVHTree propio de la isla para verificar margen 0.22 m en milisegundos
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.transform(mw)
        bm.faces.ensure_lookup_table()
        bvh = BVHTree.FromBMesh(bm)

        # Triángulos superiores (normal.z > 0.75)
        top_tris: list[tuple[Vector, Vector, Vector, float]] = []
        tot_area = 0.0
        for f in bm.faces:
            if f.normal.z <= 0.75:
                continue
            vs = [v.co.copy() for v in f.verts]
            for i in range(1, len(vs) - 1):
                a, b, c = vs[0], vs[i], vs[i + 1]
                ar = 0.5 * (b - a).cross(c - a).length
                if ar > 1e-5:
                    top_tris.append((a, b, c, ar))
                    tot_area += ar
        bm.free()

        if not top_tris or tot_area < 0.5:
            continue

        n_samples = max(8, int(round(tot_area * density)))
        cum = []
        acc = 0.0
        for _, _, _, ar in top_tris:
            acc += ar
            cum.append(acc)

        kept = 0
        for _ in range(n_samples):
            pick = rng.random() * acc
            # Búsqueda lineal rápida (pocas caras por isla)
            ti = 0
            while ti < len(cum) - 1 and cum[ti] < pick:
                ti += 1
            a, b, c, _ = top_tris[ti]
            r1 = math.sqrt(rng.random())
            r2 = rng.random()
            p = a * (1.0 - r1) + b * (r1 * (1.0 - r2)) + c * (r1 * r2)

            # Verificar margen anti-desborde de 0.22 m contra la propia isla
            inside = True
            for dx, dy in offsets:
                hit_l, _n, _fi, _d = bvh.ray_cast(Vector((p.x + dx, p.y + dy, p.z + 0.5)), Vector((0.0, 0.0, -1.0)), 1.0)
                if hit_l is None:
                    inside = False
                    break
            if not inside:
                continue

            # Anti-colisión vertical contra bancas/casetas/brocales encima
            ok, loc, _nrm, _fi, hit_obj, _m = scene.ray_cast(
                deps, Vector((p.x, p.y, p.z + 1.2)), Vector((0.0, 0.0, -1.0)), distance=1.35
            )
            if ok and hit_obj is not None and hit_obj != obj and loc.z > p.z + 0.025:
                continue

            pts.append((p.x, p.y, p.z - 0.005))
            rot_z.append(rng.uniform(0.0, 2.0 * math.pi))
            tilt_x.append(rng.uniform(-0.07, 0.07))
            tilt_y.append(rng.uniform(-0.07, 0.07))
            scales.append(rng.uniform(0.92, 1.18))
            kept += 1

        print(f"[islas]   {inm}: area={tot_area:.1f}m² -> {kept}/{n_samples} puntos limpios", flush=True)

    if bcol:
        bcol.hide_viewport = prev_bcol

    mesh = bpy.data.meshes.new("Realismo_Grama3D_Islas_Fachada_Mesh")
    mesh.from_pydata(pts, [], [])
    mesh.update()
    for attr_nm, vals in (
        ("grama_rot_z", rot_z),
        ("grama_tilt_x", tilt_x),
        ("grama_tilt_y", tilt_y),
        ("grama_scale", scales),
    ):
        attr = mesh.attributes.new(name=attr_nm, type="FLOAT", domain="POINT")
        attr.data.foreach_set("value", vals)

    pts_obj = bpy.data.objects.new("Realismo_Grama3D_Islas_Fachada", mesh)
    pts_obj.hide_render = False
    pts_obj.hide_viewport = False
    gcol.objects.link(pts_obj)

    mod = pts_obj.modifiers.new(name="GN_Grama3D_Islas", type="NODES")
    mod.node_group = ng
    mod.show_viewport = False
    mod.show_render = True

    print(f"[islas] TOTAL Realismo_Grama3D_Islas_Fachada: {len(pts):,} parches verdes 3D", flush=True)
    return len(pts)


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()

    print(f"[portada] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = round(in_blend.stat().st_size / (1024 * 1024), 2)

    thicken_and_scale_bismarckia(bpy)
    fix_white_suv_wheels(bpy)
    install_island_3d_grass(bpy, bmesh)

    bpy.ops.outliner.orphans_purge(do_recursive=True)
    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and img.users > 0
    ]
    webp_imgs = [
        img.name for img in bpy.data.images
        if img.name.lower().endswith(".webp") or (img.filepath and img.filepath.lower().endswith(".webp"))
    ]

    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = round(out_blend.stat().st_size / (1024 * 1024), 2)
    print(f"[portada] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | unpacked={len(unpacked)} | webp={len(webp_imgs)} | {time.time() - t0:.1f}s", flush=True)
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    with tempfile.TemporaryDirectory(prefix="iuac_portada_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker", "--input", str(in_blend), "--output", str(tmp_out),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            print(f"[ERROR] rc={proc.returncode}", file=sys.stderr)
            return 1
        part = in_blend.with_name(f"{in_blend.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(in_blend))
        print(f"[controller] Guardado -> {in_blend} ({in_blend.stat().st_size / 1048576:.1f} MB)")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
