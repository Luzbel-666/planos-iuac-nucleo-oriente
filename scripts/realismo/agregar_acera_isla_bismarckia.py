"""
scripts/realismo/agregar_acera_isla_bismarckia.py

Crea una acera/andén perimetral de hormigón de `1.00 m` de ancho alrededor de
`Isla_Divisoria_Der_Bismarckia_Brocal`, separando la isleta de las `Bismarckia`
de los puestos de estacionamiento (según observación del usuario en `04_qa`).
Idempotente: reemplaza `Acera_Perimetral_Isla_Bismarckia` si ya existía.
"""
from __future__ import annotations

import argparse
import math
import os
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


def _signed_area(pts: list[tuple[float, float]]) -> float:
    n = len(pts)
    return 0.5 * sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))


def _offset_polygon_outward(pts: list[tuple[float, float]], dist: float) -> list[tuple[float, float]]:
    """Offset de un polígono 2D simple en sentido antihorario hacia afuera."""
    if _signed_area(pts) < 0:
        pts = list(reversed(pts))
    n = len(pts)
    # Normal exterior de cada arista (CCW: (dy, -dx))
    normals = []
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        ln = max(1e-6, math.hypot(dx, dy))
        normals.append((dy / ln, -dx / ln))

    out = []
    for i in range(n):
        n_prev = normals[(i - 1) % n]
        n_curr = normals[i]
        bx = n_prev[0] + n_curr[0]
        by = n_prev[1] + n_curr[1]
        bl = math.hypot(bx, by)
        if bl < 1e-4:
            out.append((pts[i][0] + n_curr[0] * dist, pts[i][1] + n_curr[1] * dist))
        else:
            bx /= bl
            by /= bl
            denom = bx * n_curr[0] + by * n_curr[1]
            miter = dist / max(0.625, denom)  # clamp <= 1.6 * dist
            out.append((pts[i][0] + bx * miter, pts[i][1] + by * miter))
    return out


def _get_or_create_sidewalk_material(bpy: Any) -> Any:
    mat_nm = "Mat_Acera_Perimetral_Hormigon_SVBC"
    mat = bpy.data.materials.get(mat_nm)
    if mat is None:
        mat = bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (240, 0)
    sp = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sp is not None:
        sp.default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Reutilizar concrete_pavement_03 ya empaquetado si existe
    img_d = bpy.data.images.get("concrete_pavement_03_diff_2k.jpg")
    img_n = bpy.data.images.get("concrete_pavement_03_nor_gl_2k.jpg")
    img_r = bpy.data.images.get("concrete_pavement_03_rough_2k.jpg")
    if img_d and img_n and img_r:
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.location = (-860, 0)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-640, 0)
        mp.inputs["Scale"].default_value = (0.45, 0.45, 0.45)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

        td = nt.nodes.new("ShaderNodeTexImage")
        td.image = img_d
        td.location = (-360, 220)
        nt.links.new(mp.outputs["Vector"], td.inputs["Vector"])
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (-60, 220)
        hsv.inputs["Saturation"].default_value = 0.35
        hsv.inputs["Value"].default_value = 0.82
        nt.links.new(td.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.image = img_r
        tr.location = (-360, -20)
        nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-60, -20)
        mr.inputs["To Min"].default_value = 0.65
        mr.inputs["To Max"].default_value = 0.85
        nt.links.new(tr.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img_n
        tn.location = (-360, -260)
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-60, -260)
        nm.inputs["Strength"].default_value = 0.75
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.58, 0.58, 0.56, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.78
    return mat


def add_bismarckia_island_sidewalk(bpy: Any, bmesh: Any, width_m: float = 1.00) -> bool:
    brocal = bpy.data.objects.get("Isla_Divisoria_Der_Bismarckia_Brocal")
    if brocal is None or brocal.type != "MESH":
        print("[acera] WARN: no existe Isla_Divisoria_Der_Bismarckia_Brocal", flush=True)
        return False

    # Extraer anillo exterior ordenado de la cara superior (z > 0.08)
    mw = brocal.matrix_world
    bm_b = bmesh.new()
    bm_b.from_mesh(brocal.data)
    bm_b.transform(mw)
    bm_b.faces.ensure_lookup_table()
    top_faces = [f for f in bm_b.faces if f.normal.z > 0.75 and f.calc_center_median().z > 0.08]
    if top_faces:
        top_f = max(top_faces, key=lambda f: f.calc_area())
        inner_pts = [(v.co.x, v.co.y) for v in top_f.verts]
    else:
        # Fallback: vértices superiores ordenados angularmente respecto al centroide
        tverts = [v.co for v in bm_b.verts if v.co.z > 0.08]
        cx = sum(p.x for p in tverts) / len(tverts)
        cy = sum(p.y for p in tverts) / len(tverts)
        uniq = list({(round(p.x, 3), round(p.y, 3)) for p in tverts})
        uniq.sort(key=lambda pt: math.atan2(pt[1] - cy, pt[0] - cx))
        inner_pts = uniq
    bm_b.free()

    if len(inner_pts) < 3:
        print("[acera] WARN: contorno insuficiente", flush=True)
        return False

    if _signed_area(inner_pts) < 0:
        inner_pts = list(reversed(inner_pts))
    outer_pts = _offset_polygon_outward(inner_pts, width_m)

    # Eliminar versión previa si existía
    old = bpy.data.objects.get("Acera_Perimetral_Isla_Bismarckia")
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)

    z_bot = -0.045
    z_top = 0.025
    n = len(inner_pts)
    bm = bmesh.new()
    in_b = [bm.verts.new((x, y, z_bot)) for x, y in inner_pts]
    in_t = [bm.verts.new((x, y, z_top)) for x, y in inner_pts]
    out_b = [bm.verts.new((x, y, z_bot)) for x, y in outer_pts]
    out_t = [bm.verts.new((x, y, z_top)) for x, y in outer_pts]

    for i in range(n):
        j = (i + 1) % n
        bm.faces.new([in_t[i], out_t[i], out_t[j], in_t[j]])  # cara superior
        bm.faces.new([out_b[i], out_b[j], out_t[j], out_t[i]])  # pared exterior
        bm.faces.new([in_b[j], in_b[i], in_t[i], in_t[j]])  # pared interior pegada al brocal

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # Bisel sutil en las aristas superiores exteriores
    top_out_edges = [
        e for e in bm.edges
        if all(abs(v.co.z - z_top) < 1e-4 for v in e.verts)
        and any(abs(v.co.z - z_bot) > 1e-4 for f in e.link_faces for v in f.verts)
        and all(v in out_t for v in e.verts)
    ]
    if top_out_edges:
        bmesh.ops.bevel(bm, geom=top_out_edges, offset=0.008, segments=2, affect="EDGES", clamp_overlap=True)

    mesh = bpy.data.meshes.new("Acera_Perimetral_Isla_Bismarckia_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mat = _get_or_create_sidewalk_material(bpy)
    mesh.materials.append(mat)
    mesh.update()

    obj = bpy.data.objects.new("Acera_Perimetral_Isla_Bismarckia", mesh)
    obj.hide_render = False
    obj.hide_viewport = False
    col = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno") or bpy.context.scene.collection
    col.objects.link(obj)
    print(f"[acera] Acera_Perimetral_Isla_Bismarckia creada: {n} segs | ancho={width_m:.2f}m | z=[{z_bot},{z_top}] | polys={len(mesh.polygons)}", flush=True)
    return True


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    ok = add_bismarckia_island_sidewalk(bpy, bmesh, width_m=1.00)
    if not ok:
        return 1
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    print(f"[acera] LISTO | {out_blend.stat().st_size / 1048576:.1f} MB | {time.time() - t0:.1f}s", flush=True)
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    with tempfile.TemporaryDirectory(prefix="iuac_acera_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker", "--input", str(in_blend), "--output", str(tmp_out),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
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
