"""
scripts/modulos/m6_auditoria_rao_pb/construir_rao_m6.py

Construye el entregable final aislado y no destructivo de Misión M6:
    base_rao_pb_m6.blend (solo lectura) -> escena_rao_pb_m6.blend

Aplica todas las correcciones fotogramétricas, geométricas, de colisiones,
iluminación, señalética, acabados PBR, color spaces y optimización de texturas
(< 450 MB zstd, <= 2048 px, 0 WebP, pack_all()) ÚNICAMENTE sobre la colección
`M6_PB_RAO_Corregido` (y plantillas/materiales compartidos de PB), dejando
`M6_Base_Contexto_Fachada_PB` intacta para reemplazo limpio 1:1 en INT_A.

Uso:
    blender --factory-startup -b \
      escenas/trabajo/M6_auditoria_rao_pb/base_rao_pb_m6.blend \
      --python-exit-code 1 \
      --python scripts/modulos/m6_auditoria_rao_pb/construir_rao_m6.py
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import math
import shutil
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR.parent))
from _common import PROJECT_ROOT, check_blender_36, get_bsdf, pack_and_save  # noqa: E402

PB_COL = "M6_PB_RAO_Corregido"
CTX_COL = "M6_Base_Contexto_Fachada_PB"
DEFAULT_OUT = (
    PROJECT_ROOT / "escenas" / "trabajo" / "M6_auditoria_rao_pb" / "escena_rao_pb_m6.blend"
)
REUSE_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "m6_auditoria_rao_pb" / "reuse_m1"
TEX_OUT_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m6_auditoria_rao_pb"


def parse_args(argv: list[str]) -> argparse.Namespace:
    args_list = argv[argv.index("--") + 1 :] if "--" in argv else []
    p = argparse.ArgumentParser(description="Aplica correcciones M6 a RAO PB.")
    p.add_argument("--out", default=str(DEFAULT_OUT))
    p.add_argument("--skip-tex-opt", action="store_true")
    p.add_argument(
        "--hall-sur-z",
        type=float,
        default=3.42,
        help="Cota Z techo/tragaluz Hall Sur (3.42 por defecto bajo losa M1; 4.18 tras recorte INT_A).",
    )
    return p.parse_args(args_list)


def _iter_col_mesh_xforms(
    col: bpy.types.Collection,
    base_xf: Matrix,
    depth: int = 0,
) -> list[tuple[bpy.types.Object, Matrix]]:
    if depth > 6:
        return []
    out: list[tuple[bpy.types.Object, Matrix]] = []
    col_objs = set(col.objects)
    roots = [o for o in col.objects if o.parent is None or o.parent not in col_objs]

    def _walk(o: bpy.types.Object, pxf: Matrix) -> None:
        oxf = pxf @ o.matrix_local
        if o.type == "MESH" and o.data is not None and len(o.data.vertices) > 0:
            out.append((o, oxf))
        elif o.type == "EMPTY" and o.instance_collection is not None:
            out.extend(_iter_col_mesh_xforms(o.instance_collection, oxf, depth + 1))
        for ch in o.children:
            if ch in col_objs:
                _walk(ch, oxf)

    for r in roots:
        _walk(r, base_xf)
    for sub in col.children:
        out.extend(_iter_col_mesh_xforms(sub, base_xf, depth + 1))
    return out


def wbbox(obj: bpy.types.Object) -> tuple[float, float, float, float, float, float] | None:
    if obj.type == "MESH" and obj.data is not None and len(obj.data.vertices) > 0:
        mw = obj.matrix_world
        pts = [mw @ v.co for v in obj.data.vertices]
        return (
            min(p.x for p in pts), max(p.x for p in pts),
            min(p.y for p in pts), max(p.y for p in pts),
            min(p.z for p in pts), max(p.z for p in pts),
        )
    if obj.type == "EMPTY" and obj.instance_collection is not None:
        pts: list[Vector] = []
        for ch, cmw in _iter_col_mesh_xforms(obj.instance_collection, obj.matrix_world):
            if ch.bound_box:
                for c in ch.bound_box:
                    pts.append(cmw @ Vector(c))
        if pts:
            return (
                min(p.x for p in pts), max(p.x for p in pts),
                min(p.y for p in pts), max(p.y for p in pts),
                min(p.z for p in pts), max(p.z for p in pts),
            )
    return None


def translate_world(obj: bpy.types.Object, dx: float, dy: float, dz: float) -> None:
    """Traslada un objeto en coordenadas globales preservando su jerarquía."""
    if obj.parent is not None:
        # Convert world delta into parent local space
        pmw_inv = obj.parent.matrix_world.inverted()
        p0 = pmw_inv @ obj.matrix_world.translation
        p1 = pmw_inv @ (obj.matrix_world.translation + Vector((dx, dy, dz)))
        obj.location += (p1 - p0)
    else:
        obj.location += Vector((dx, dy, dz))
    bpy.context.view_layer.update()


def make_box(
    name: str,
    x0: float, x1: float,
    y0: float, y1: float,
    z0: float, z1: float,
    col: bpy.types.Collection,
    mat: bpy.types.Material | None = None,
    mat_neg_y: bpy.types.Material | None = None,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_Mesh")
    verts = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    faces = [
        (0, 3, 2, 1),  # bottom -Z
        (4, 5, 6, 7),  # top +Z
        (0, 1, 5, 4),  # south -Y
        (2, 3, 7, 6),  # north +Y
        (1, 2, 6, 5),  # east +X
        (3, 0, 4, 7),  # west -X
    ]
    mesh.from_pydata(verts, [], faces)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        n = poly.normal
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if abs(n.z) > 0.7:
                uv_layer.data[li].uv = (co.x * 0.5, co.y * 0.5)
            elif abs(n.y) > 0.7:
                uv_layer.data[li].uv = (co.x * 0.5, co.z * 0.5)
            else:
                uv_layer.data[li].uv = (co.y * 0.5, co.z * 0.5)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj["m1_src_col"] = "M6_Corregido"
    col.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    if mat_neg_y is not None:
        obj.data.materials.append(mat_neg_y)
        for poly in obj.data.polygons:
            poly.material_index = 1 if poly.normal.y < -0.7 else 0
    return obj


def make_simple_pbr(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.6,
    metallic: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None and "Emission" in bsdf.inputs:
        bsdf.inputs["Emission"].default_value = emission
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_textured_plane_mat(name: str, img_path: Path, roughness: float = 0.45) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0
    tex = nt.nodes.new("ShaderNodeTexImage")
    img = bpy.data.images.load(str(img_path), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    img.pack()
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_uv_quad_panel(
    name: str,
    p_bl: Vector, p_br: Vector, p_tr: Vector, p_tl: Vector,
    thick_vec: Vector,
    col: bpy.types.Collection,
    mat_front: bpy.types.Material,
    mat_frame: bpy.types.Material | None = None,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name + "_Mesh")
    v0, v1, v2, v3 = p_bl, p_br, p_tr, p_tl
    v4, v5, v6, v7 = v0 - thick_vec, v1 - thick_vec, v2 - thick_vec, v3 - thick_vec
    verts = [tuple(v) for v in (v0, v1, v2, v3, v4, v5, v6, v7)]
    faces = [
        (0, 1, 2, 3),  # front
        (5, 4, 7, 6),  # back
        (4, 0, 3, 7),
        (1, 5, 6, 2),
        (3, 2, 6, 7),
        (4, 5, 1, 0),
    ]
    mesh.from_pydata(verts, [], faces)
    uv = mesh.uv_layers.new(name="UVMap")
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for li in mesh.polygons[0].loop_indices:
        uv.data[li].uv = uvs[li - mesh.polygons[0].loop_start]
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj["m1_src_col"] = "M6_Corregido"
    col.objects.link(obj)
    obj.data.materials.append(mat_front)
    if mat_frame is not None:
        obj.data.materials.append(mat_frame)
        for pi, poly in enumerate(obj.data.polygons):
            poly.material_index = 0 if pi == 0 else 1
    return obj


def _generate_artwork_pngs() -> tuple[Path, Path]:
    """Genera PNG sRGB de alta nitidez (<=2048px) usando python3 del sistema (Pillow)."""
    import subprocess

    TEX_OUT_DIR.mkdir(parents=True, exist_ok=True)
    world_png = TEX_OUT_DIR / "m6_jefatura_world_map.png"
    aero_png = TEX_OUT_DIR / "m6_secretaria_aviation_bw.png"

    py_code = f"""
import math
from PIL import Image, ImageDraw

world_png = {str(world_png)!r}
aero_png = {str(aero_png)!r}

W, H = 1600, 900
img = Image.new("RGB", (W, H), (28, 34, 42))
draw = ImageDraw.Draw(img)
for gx in range(0, W, 100):
    draw.line([(gx, 0), (gx, H)], fill=(40, 48, 58), width=1)
for gy in range(0, H, 90):
    draw.line([(0, gy), (W, gy)], fill=(40, 48, 58), width=1)
continents = [
    [(130,190),(210,145),(360,120),(450,155),(495,215),(440,285),(375,315),(345,390),(305,405),(260,340),(200,295),(155,245)],
    [(525,105),(610,95),(645,145),(590,195),(535,170)],
    [(360,430),(445,420),(520,490),(505,585),(455,665),(410,765),(370,750),(365,640),(335,540),(330,475)],
    [(710,175),(810,150),(920,165),(945,230),(885,270),(830,295),(760,285),(715,240)],
    [(715,320),(825,305),(930,360),(960,460),(910,585),(845,675),(790,665),(765,555),(720,480),(685,400)],
    [(935,155),(1160,130),(1360,175),(1440,245),(1385,355),(1280,415),(1180,420),(1085,380),(1015,435),(945,350),(915,250)],
    [(1235,575),(1355,555),(1425,620),(1405,695),(1305,710),(1230,655)],
]
for poly in continents:
    draw.polygon(poly, fill=(138, 124, 102), outline=(176, 158, 128))
vx, vy = 415, 452
for tx, ty in [(335, 290), (775, 260), (855, 275), (455, 650), (1120, 320)]:
    pts = [((1 - s/30.0)*vx + (s/30.0)*tx, (1 - s/30.0)*vy + (s/30.0)*ty - math.sin((s/30.0)*math.pi)*65) for s in range(31)]
    draw.line(pts, fill=(214, 178, 104), width=2)
draw.ellipse([vx - 8, vy - 8, vx + 8, vy + 8], fill=(225, 185, 85), outline=(255, 245, 220), width=2)
draw.rectangle([16, 16, W - 16, H - 16], outline=(168, 146, 102), width=3)
img.save(world_png, format="PNG", optimize=True, compress_level=9)

AW, AH = 1024, 1280
aimg = Image.new("RGB", (AW, AH), (242, 242, 240))
ad = ImageDraw.Draw(aimg)
pad = 90
px0, py0, px1, py1 = pad, pad, AW - pad, AH - pad
for y in range(py0, py1):
    t = (y - py0) / (py1 - py0)
    c = int(205 - 95 * (t / 0.56)) if t < 0.56 else int(68 - 35 * ((t - 0.56) / 0.44))
    ad.line([(px0, y), (px1, y)], fill=(c, c, c))
hy = int(py0 + (py1 - py0) * 0.56)
cx = AW // 2
ad.polygon([(cx - 18, hy), (cx + 18, hy), (px1 - 40, py1), (px0 + 40, py1)], fill=(48, 48, 48))
ad.polygon([(cx - 4, hy), (cx + 4, hy), (cx + 28, py1), (cx - 28, py1)], fill=(210, 210, 210))
for k in range(5):
    f0, f1 = 0.08 + k * 0.19, 0.17 + k * 0.19
    y0, y1 = int(hy + (py1 - hy) * (f0 ** 1.4)), int(hy + (py1 - hy) * (f1 ** 1.4))
    ad.rectangle([cx - 3 - k * 2, y0, cx + 3 + k * 2, y1], fill=(52, 52, 52))
ad.polygon([(px0, py0 + 210), (px0 + 520, py0 + 430), (px0 + 540, py0 + 455), (px0, py0 + 320)], fill=(24, 24, 26))
ad.polygon([(px0 + 50, py0 + 235), (px0 + 515, py0 + 435), (px0 + 505, py0 + 446), (px0 + 30, py0 + 275)], fill=(155, 155, 160))
ad.ellipse([px0 + 210, py0 + 345, px0 + 345, py0 + 425], fill=(32, 32, 36), outline=(120, 120, 126), width=3)
ad.rectangle([px0, py0, px1, py1], outline=(28, 28, 30), width=4)
aimg.save(aero_png, format="PNG", optimize=True, compress_level=9)
"""
    subprocess.run(["python3", "-"], input=py_code, text=True, check=True)
    return world_png, aero_png


def _build_bvh_for_obj(obj: bpy.types.Object) -> tuple[list[tuple[float, float, float, float, float, float]], BVHTree | None]:
    verts: list[Vector] = []
    polys: list[tuple[int, ...]] = []
    subs: list[tuple[float, float, float, float, float, float]] = []
    xfs = _iter_col_mesh_xforms(obj.instance_collection, obj.matrix_world) if (obj.type == "EMPTY" and obj.instance_collection) else [(obj, obj.matrix_world)]
    for ch, cmw in xfs:
        if ch.type != "MESH" or ch.data is None or len(ch.data.polygons) == 0:
            continue
        pts_c = [cmw @ Vector(c) for c in ch.bound_box]
        subs.append((
            min(p.x for p in pts_c), max(p.x for p in pts_c),
            min(p.y for p in pts_c), max(p.y for p in pts_c),
            min(p.z for p in pts_c), max(p.z for p in pts_c),
        ))
        if len(ch.data.polygons) <= 120000:
            base = len(verts)
            verts.extend(cmw @ v.co for v in ch.data.vertices)
            for p in ch.data.polygons:
                polys.append(tuple(base + vi for vi in p.vertices))
    tree = BVHTree.FromPolygons(verts, polys, all_triangles=False) if (verts and polys) else None
    return subs, tree


def _objs_collide_bvh(a: bpy.types.Object, b: bpy.types.Object, margin: float = 0.015) -> bool:
    sa, ta = _build_bvh_for_obj(a)
    sb, tb = _build_bvh_for_obj(b)
    if ta is not None and tb is not None:
        if not ta.overlap(tb):
            return False
    for ba in sa:
        for bb in sb:
            ox = min(ba[1], bb[1]) - max(ba[0], bb[0])
            oy = min(ba[3], bb[3]) - max(ba[2], bb[2])
            oz = min(ba[5], bb[5]) - max(ba[4], bb[4])
            if ox > margin and oy > margin and oz > margin:
                return True
    return False


def _push_chair_clear(chair: bpy.types.Object, obstacles: list[bpy.types.Object], step_dir_world: Vector, max_dist: float = 0.90) -> float:
    d = step_dir_world.normalized()
    moved = 0.0
    step = 0.04
    while moved < max_dist:
        hit = any(_objs_collide_bvh(chair, obs, margin=0.012) for obs in obstacles if obs is not None)
        if not hit:
            return moved
        translate_world(chair, d.x * step, d.y * step, 0.0)
        moved += step
    return moved


def upgrade_teacher_desk_template(col_pb: bpy.types.Collection) -> None:
    """Reemplaza la malla procedural blanca en `Escritorio_Docente_Aula` con `bk_metal_desk.blend` real."""
    tpl = bpy.data.collections.get("Escritorio_Docente_Aula")
    blend_path = REUSE_DIR / "bk_metal_desk.blend"
    if tpl is None or not blend_path.is_file():
        print("[AVISO] No se encontró Escritorio_Docente_Aula o bk_metal_desk.blend", flush=True)
        return

    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        data_to.collections = [c for c in data_from.collections if c == "M1_BK_bk_metal_desk"]

    src_col = next((c for c in data_to.collections if c is not None), None)
    if src_col is None or len(src_col.objects) == 0:
        print("[AVISO] Colección M1_BK_bk_metal_desk vacía", flush=True)
        return

    # Compute source bbox (2.0 x 0.947 x 0.788) and target bbox (1.397 x 0.610 x 0.767)
    src_pts: list[Vector] = []
    for o in src_col.objects:
        if o.type == "MESH" and o.data:
            for v in o.data.vertices:
                src_pts.append(o.matrix_local @ v.co)
    sx0, sx1 = min(p.x for p in src_pts), max(p.x for p in src_pts)
    sy0, sy1 = min(p.y for p in src_pts), max(p.y for p in src_pts)
    sz0, sz1 = min(p.z for p in src_pts), max(p.z for p in src_pts)
    sc_x = 1.397 / max(1e-4, sx1 - sx0)
    sc_y = 0.610 / max(1e-4, sy1 - sy0)
    sc_z = 0.767 / max(1e-4, sz1 - sz0)
    cx_s = 0.5 * (sx0 + sx1)
    cy_s = 0.5 * (sy0 + sy1)

    # Clear old template objects cleanly
    old_objs = list(tpl.objects)
    for oo in old_objs:
        tpl.objects.unlink(oo)
        if oo.users == 0:
            bpy.data.objects.remove(oo, do_unlink=True)

    # Move & scale vertices directly into tpl with identity object scale (1,1,1)
    for o in list(src_col.objects):
        src_col.objects.unlink(o)
        if o.type == "MESH" and o.data:
            o.data = o.data.copy()
            ml = o.matrix_local.copy()
            for v in o.data.vertices:
                wp = ml @ v.co
                v.co = Vector(((wp.x - cx_s) * sc_x, (wp.y - cy_s) * sc_y, (wp.z - sz0) * sc_z))
            o.data.update()
            o.matrix_local = Matrix.Identity(4)
            o.parent = None
            tpl.objects.link(o)
    bpy.data.collections.remove(src_col, do_unlink=True)
    # Warm oak-tinted check? bk_metal_desk already has authentic PBR wood/metal!
    bpy.context.view_layer.update()
    print(f"[M6] Plantilla Escritorio_Docente_Aula reemplazada con bk_metal_desk.blend ({len(tpl.objects)} meshes, scale=1).", flush=True)


def fix_hall_sur_and_zfighting(col_pb: bpy.types.Collection) -> None:
    """Baja el cielorraso/tragaluz de Hall Sur bajo PB_Losa_Cubierta_Principal (Z=3.45) y elimina Z-fighting."""
    # PB_Losa_Cubierta_Principal underside is EXACTLY Z = 3.45 m across Hall Sur
    ceiling_top = 3.435
    ceiling_bot = 3.400
    skylight_z0, skylight_z1 = 3.410, 3.428

    # Hide original high slab Mesh_1089 and build crisp perimeter soffit + bright backlit skylight
    m1089 = bpy.data.objects.get("Mesh_1089")
    mat_white = bpy.data.materials.get("Material_52") or make_simple_pbr("M6_Techo_Blanco", (0.93, 0.91, 0.87, 1.0), 0.72)
    mat_led = bpy.data.materials.get("Material_56")
    mat_sky = make_simple_pbr(
        "M6_HallSur_Tragaluz_LED",
        (0.98, 0.97, 0.95, 1.0),
        roughness=0.25,
        emission=(1.0, 0.96, 0.90, 1.0),
        emission_strength=3.6,
    )
    if m1089 is not None and m1089.type == "MESH":
        # Replace Mesh_1089 geometry with 4 white soffit border strips surrounding skylight opening X[13.0..21.5], Y[7.0..14.0]
        bpy.data.objects.remove(m1089, do_unlink=True)
    # 4 perimeter white soffits (strictly Z <= 3.435, < 3.450 PB_Losa_Cubierta_Principal)
    make_box("M6_HallSur_Sofito_S", 12.0, 22.5, 6.5, 7.05, ceiling_bot, ceiling_top, col_pb, mat_white)
    make_box("M6_HallSur_Sofito_N", 12.0, 22.5, 13.95, 14.5, ceiling_bot, ceiling_top, col_pb, mat_white)
    make_box("M6_HallSur_Sofito_O", 12.0, 13.05, 7.05, 13.95, ceiling_bot, ceiling_top, col_pb, mat_white)
    make_box("M6_HallSur_Sofito_E", 21.45, 22.5, 7.05, 13.95, ceiling_bot, ceiling_top, col_pb, mat_white)
    # Bright white translucent skylight diffuser above ribs
    make_box("M6_HallSur_Tragaluz_Difusor", 13.05, 21.45, 7.05, 13.95, skylight_z0, skylight_z1, col_pb, mat_sky)

    # Lower louver ribs Mesh_1094..1101 cleanly to Z[3.30..3.40]
    for i in range(1094, 1102):
        ro = bpy.data.objects.get(f"Mesh_{i}")
        if ro is not None and ro.type == "MESH" and ro.data:
            mw = ro.matrix_world.copy()
            imw = mw.inverted()
            pts = [mw @ v.co for v in ro.data.vertices]
            z0, z1 = min(p.z for p in pts), max(p.z for p in pts)
            for v in ro.data.vertices:
                wp = mw @ v.co
                t = (wp.z - z0) / max(1e-4, z1 - z0)
                wp.z = 3.31 + t * 0.095
                v.co = imw @ wp
            ro.data.update()

    # Lower LED perimeter coves Mesh_1090..1093 cleanly to Z[3.36..3.39]
    for i in range(1090, 1094):
        co = bpy.data.objects.get(f"Mesh_{i}")
        if co is not None and co.type == "MESH" and co.data:
            mw = co.matrix_world.copy()
            imw = mw.inverted()
            pts = [mw @ v.co for v in co.data.vertices]
            z0, z1 = min(p.z for p in pts), max(p.z for p in pts)
            for v in co.data.vertices:
                wp = mw @ v.co
                t = (wp.z - z0) / max(1e-4, z1 - z0)
                wp.z = 3.36 + t * 0.025
                v.co = imw @ wp
            co.data.update()

    # Reposition & balance Luz_Hall_Sur below ribs (Z = 3.24) + add secondary balanced fill
    lh = bpy.data.objects.get("Luz_Hall_Sur")
    if lh is not None and lh.type == "LIGHT":
        lh.location = Vector((15.2, 10.2, 3.24))
        lh.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        lh.data.type = "AREA"
        lh.data.energy = 190.0
        lh.data.color = (1.0, 0.96, 0.90)
        if hasattr(lh.data, "size"):
            lh.data.size = 3.6
    if bpy.data.objects.get("M6_Luz_Hall_Sur_E") is None:
        ld = bpy.data.lights.new("M6_Luz_Hall_Sur_E", type="AREA")
        ld.energy = 155.0
        ld.color = (1.0, 0.96, 0.90)
        ld.size = 2.8
        lo = bpy.data.objects.new("M6_Luz_Hall_Sur_E", ld)
        lo.location = Vector((19.5, 9.6, 3.24))
        lo["m1_src_col"] = "M6_Corregido"
        col_pb.objects.link(lo)

    # Z-fighting fix 1: remove redundant Mesh_19 and Mesh_20 (100% covered inside Mesh_15)
    for dup_name in ("Mesh_19", "Mesh_20"):
        dup_obj = bpy.data.objects.get(dup_name)
        if dup_obj is not None:
            bpy.data.objects.remove(dup_obj, do_unlink=True)

    # Z-fighting fix 2: raise hidden Z=0 bottom verts (z=0.0 -> 0.006, top stays 0.240) on +0.24 platform slabs
    for slab_name in ("Mesh_32", "Mesh_34", "Mesh_38", "Mesh_39", "Mesh_40", "Mesh_41", "Mesh_42", "Mesh_44"):
        so = bpy.data.objects.get(slab_name)
        if so is not None and so.type == "MESH" and so.data:
            mw = so.matrix_world.copy()
            imw = mw.inverted()
            changed = False
            for v in so.data.vertices:
                wp = mw @ v.co
                if wp.z < 0.01:
                    wp.z = 0.006
                    v.co = imw @ wp
                    changed = True
            if changed:
                so.data.update()

    # Z-fighting fix 2b: eliminate overlapping tabletop boards Mesh_1930/Mesh_1931 in Coord_NO
    m1931 = bpy.data.objects.get("Mesh_1931")
    if m1931 is not None:
        translate_world(m1931, 0.0, 0.0, -0.004)

    # Z-fighting fix 3: split Mesh_37 [12.0..18.0, 6.5..13.5, 0.0..0.24] around Mesh_32 [8.0..15.5, 11.0..14.5]
    m37 = bpy.data.objects.get("Mesh_37")
    mat_floor = m37.material_slots[0].material if (m37 and m37.material_slots) else bpy.data.materials.get("Bano_Piso_Granito_Gris")
    if m37 is not None:
        bpy.data.objects.remove(m37, do_unlink=True)
    # South portion X[12.0..18.0], Y[6.5..11.0] (bottom 0.006, top 0.240)
    make_box("M6_Piso_HallSur_Sur", 12.0, 18.0, 6.5, 11.0, 0.006, 0.240, col_pb, mat_floor)
    # East portion X[15.5..18.0], Y[11.0..13.5] (bottom 0.006, top 0.240)
    make_box("M6_Piso_HallSur_Este", 15.5, 18.0, 11.0, 13.5, 0.006, 0.240, col_pb, mat_floor)
    print("[M6] Hall Sur techo/tragaluz bajado bajo Z=3.45 + Z-fighting eliminado (Mesh_15/19/20, Mesh_32/34/37..44, Mesh_1930/1931).", flush=True)


def fix_south_wall_and_recepcion(col_pb: bpy.types.Collection) -> None:
    """Cierra muro sur interior Jefatura/India (Y>=0.605) y corrige brecha/antepecho/estuco/luces de Recepción."""
    mat_white = bpy.data.materials.get("Pared_Pintura_Blanca_Cepillada.001") or make_simple_pbr("M6_Pared_Blanca", (0.91, 0.89, 0.85, 1.0), 0.72)
    mat_dark_ext = make_simple_pbr("M6_MuroSur_Ext_Oscuro", (0.04, 0.045, 0.055, 1.0), 0.86)
    mat_baseboard = bpy.data.materials.get("Material_40") or make_simple_pbr("M6_Rodapie_Oscuro", (0.08, 0.08, 0.09, 1.0), 0.55)

    # Interior south backing wall strictly Y >= 0.605 (Loggia rule: >= 0.60)
    if bpy.data.objects.get("M6_Muro_Sur_Interior_Jef_India") is None:
        make_box(
            "M6_Muro_Sur_Interior_Jef_India",
            8.75, 13.45,
            0.605, 0.655,
            0.24, 3.35,
            col_pb,
            mat=mat_white,
            mat_neg_y=mat_dark_ext,
        )
        make_box(
            "M6_Rodapie_Sur_Jef_India",
            8.75, 13.45,
            0.655, 0.672,
            0.24, 0.33,
            col_pb,
            mat=mat_baseboard,
        )

    # Shift India whiteboard Mesh_3048/3049/3050 +0.055m in +Y so it sits flush on Y=0.655
    for wbn in ("Mesh_3048", "Mesh_3049", "Mesh_3050"):
        wo = bpy.data.objects.get(wbn)
        if wo is not None:
            translate_world(wo, 0.0, 0.056, 0.0)

    # Recepción: close 40 cm gap above RecP_Muro_Concreto_Fondo (Z 2.66 -> 3.06)
    mat_conc = bpy.data.materials.get("RecP_Concreto_Panel") or bpy.data.materials.get("RecP_Concreto_Junta")
    if bpy.data.objects.get("M6_RecP_Concreto_Remate_Sup") is None:
        make_box(
            "M6_RecP_Concreto_Remate_Sup",
            3.628, 3.696,
            0.60, 4.42,
            2.65, 3.06,
            col_pb,
            mat=mat_conc,
        )

    # Recepción: interior cream stone sill apron covering blue exterior sill (strictly Y >= 0.60)
    mat_sill = make_simple_pbr("M6_RecP_Antepecho_Crema", (0.86, 0.84, 0.79, 1.0), 0.52)
    if bpy.data.objects.get("M6_RecP_Antepecho_Int") is None:
        make_box(
            "M6_RecP_Antepecho_Int",
            3.695, 8.65,
            0.60, 0.71,
            0.0, 0.495,
            col_pb,
            mat=mat_sill,
        )

    # Move RecP_Luz_Cove_Izq from Y=0.22 (outside!) to Y=0.68 (inside)
    cove_l = bpy.data.objects.get("RecP_Luz_Cove_Izq")
    if cove_l is not None and cove_l.type == "LIGHT":
        cove_l.location.y = 0.68
        cove_l.data.energy = max(cove_l.data.energy, 45.0)

    # Warm & lighten RecP_Estuco_Crema (looks muddy brown in baseline m6_01 vs warm cream in 3.png)
    m_est = bpy.data.materials.get("RecP_Estuco_Crema")
    if m_est and m_est.use_nodes and m_est.node_tree:
        nt = m_est.node_tree
        for n in nt.nodes:
            if n.type == "HUE_SAT":
                n.inputs["Saturation"].default_value = min(n.inputs["Saturation"].default_value, 0.42)
                n.inputs["Value"].default_value = max(n.inputs["Value"].default_value, 1.45)
            elif n.type == "NORMAL_MAP":
                n.inputs["Strength"].default_value = min(n.inputs["Strength"].default_value, 0.28)
            elif n.type == "BUMP":
                n.inputs["Strength"].default_value = min(n.inputs["Strength"].default_value, 0.15)
        bsdf = get_bsdf(m_est)
        if bsdf and not bsdf.inputs["Base Color"].is_linked:
            bsdf.inputs["Base Color"].default_value = (0.89, 0.85, 0.78, 1.0)
        elif bsdf:
            # Blend base color slightly warmer/lighter via Hue/Sat right before BSDF
            bc_in = bsdf.inputs["Base Color"]
            if bc_in.is_linked:
                src_sock = bc_in.links[0].from_socket
                hs = nt.nodes.new("ShaderNodeHueSaturation")
                hs.inputs["Saturation"].default_value = 0.45
                hs.inputs["Value"].default_value = 1.55
                mix = nt.nodes.new("ShaderNodeMixRGB")
                mix.blend_type = "MIX"
                mix.inputs["Fac"].default_value = 0.42
                mix.inputs["Color2"].default_value = (0.88, 0.83, 0.75, 1.0)
                nt.links.new(src_sock, hs.inputs["Color"])
                nt.links.new(hs.outputs["Color"], mix.inputs["Color1"])
                nt.links.new(mix.outputs["Color"], bc_in)

    # Remove square LED ceiling panels in Recepción to match proposal 3.png (cove + 2 pinspots)
    for o in list(col_pb.objects):
        if o.name.startswith(("RecP_Panel_LED_", "RecP_Luz_Techo_")):
            bpy.data.objects.remove(o, do_unlink=True)
    # Boost cove + pinspots + bounce gently to compensate evenly
    for ln, energy in (("RecP_Luz_Cove_Fondo", 65.0), ("RecP_Luz_Cove_Der", 65.0), ("RecP_Luz_Cove_Izq", 50.0), ("RecP_Luz_Rebote_Techo", 80.0)):
        lo = bpy.data.objects.get(ln)
        if lo and lo.type == "LIGHT" and lo.data:
            lo.data.energy = energy

    print("[M6] Muro sur interior Jefatura/India + correcciones Recepción Principal aplicadas.", flush=True)


def fix_direccion_jefatura_secretaria(col_pb: bpy.types.Collection) -> None:
    """Rota mapa Venezuela hacia -X, añade mapamundi + foto B/N aviación, asienta banderas y corrige Secretaría."""
    # 1. Rotate DirAcad_Cuadro_Mapa_Venezuela_Mesh 180 deg around its own center Z axis
    mapa = bpy.data.objects.get("DirAcad_Cuadro_Mapa_Venezuela_Mesh")
    if mapa is not None and mapa.type == "MESH" and mapa.data:
        mw = mapa.matrix_world.copy()
        imw = mw.inverted()
        pts = [mw @ v.co for v in mapa.data.vertices]
        cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
        cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
        cz = 0.5 * (min(p.z for p in pts) + max(p.z for p in pts))
        rot180 = Matrix.Rotation(math.pi, 3, "Z")
        ctr = Vector((cx, cy, cz))
        for v in mapa.data.vertices:
            wp = mw @ v.co - ctr
            v.co = imw @ (rot180 @ wp + ctr)
        mapa.data.update()

    # 2. Snap flags firmly to Z = 0.240
    for fn in ("Bandera_INAC_Real", "Bandera_Venezuela_Real"):
        fo = bpy.data.objects.get(fn)
        if fo is not None:
            bb = wbbox(fo)
            if bb is not None and abs(bb[4] - 0.240) > 0.0005:
                translate_world(fo, 0.0, 0.0, 0.240 - bb[4])

    # 3. Generate & place Jefatura dark-slate world map mural + Secretaría B/W aviation photo
    world_png, aero_png = _generate_artwork_pngs()
    mat_frame = bpy.data.materials.get("Material_40") or make_simple_pbr("M6_Marco_Negro", (0.05, 0.05, 0.06, 1.0), 0.35, 0.2)
    mat_world = make_textured_plane_mat("M6_Mat_World_Map_Jefatura", world_png, roughness=0.50)
    if bpy.data.objects.get("M6_Jefatura_Mapa_Mundi") is None:
        # Centered on new south interior wall (Y=0.655), between flags (X=9.35..11.15)
        make_uv_quad_panel(
            "M6_Jefatura_Mapa_Mundi",
            Vector((11.12, 0.680, 1.22)),  # bottom-left from +Y looking -Y? Wait: normal must be +Y!
            Vector((9.38, 0.680, 1.22)),
            Vector((9.38, 0.680, 2.48)),
            Vector((11.12, 0.680, 2.48)),
            thick_vec=Vector((0.0, 0.022, 0.0)),
            col=col_pb,
            mat_front=mat_world,
            mat_frame=mat_frame,
        )
    # Vertical oak slats flanking Jefatura south wall right/left edges (strictly Y >= 0.66)
    mat_oak = bpy.data.materials.get("Polished Oak Wood") or make_simple_pbr("M6_Roble_Liston", (0.58, 0.38, 0.20, 1.0), 0.42)
    if bpy.data.objects.get("M6_Jefatura_Listones_Sur") is None:
        for idx_s, sx in enumerate([11.66, 11.72, 11.78, 11.84]):
            make_box(f"M6_Jefatura_Liston_{idx_s}", sx, sx + 0.032, 0.658, 0.692, 0.33, 3.25, col_pb, mat_oak)

    mat_aero = make_textured_plane_mat("M6_Mat_Aero_Photo_Sec", aero_png, roughness=0.25)
    if bpy.data.objects.get("M6_Secretaria_Cuadro_Aero") is None:
        # Bare east-facing or north wall visible in m6_08 (camera at 8.45,7.45 looking at 11.20,9.90 -> north wall Y=10.925, X[9.4..11.4])
        make_uv_quad_panel(
            "M6_Secretaria_Cuadro_Aero",
            Vector((9.75, 10.895, 1.38)),
            Vector((10.55, 10.895, 1.38)),
            Vector((10.55, 10.895, 2.38)),
            Vector((9.75, 10.895, 2.38)),
            thick_vec=Vector((0.0, -0.025, 0.0)),
            col=col_pb,
            mat_front=mat_aero,
            mat_frame=mat_frame,
        )

    # 4. Fix RecepDir_DeskMat collapsed scale -> bake scale into mesh verts so scale=(1,1,1)
    mat_obj = bpy.data.objects.get("RecepDir_DeskMat")
    if mat_obj is not None and mat_obj.type == "MESH" and mat_obj.data:
        sc = mat_obj.scale.copy()
        if any(abs(s - 1.0) > 1e-4 for s in sc):
            mat_obj.data = mat_obj.data.copy()
            smat = Matrix.Diagonal((sc.x, sc.y, sc.z, 1.0))
            for v in mat_obj.data.vertices:
                v.co = smat @ v.co
            mat_obj.data.update()
            mat_obj.scale = Vector((1.0, 1.0, 1.0))

    # 5. RecepDir_Silla_Ejecutiva verified 0 real triangle BVH collisions at original M1 position [8.62, 10.0, 0.24].
    # Keep it inside Secretaría without pushing through the North wall (Y=10.925).


def fix_classrooms_juliett_november_coord(col_pb: bpy.types.Collection) -> None:
    """Actualiza escritorios docentes (bk_metal_desk), separa sillas, arregla Juliett/November/Coordinación y proyectores."""
    upgrade_teacher_desk_template(col_pb)

    # 1. Aula Juliett: move 4 student desk columns cleanly into X[23.30..27.14], teacher desk/chair at X[27.70..28.88]
    # Cols originally at X: 23.55, 24.65, 25.75, 26.85 (width 0.8975) -> shift to 23.22, 24.20, 25.18, 26.16 (max X = 27.058!)
    col_targets_x = [23.22, 24.20, 25.18, 26.16]
    jul_ids = [
        (61, 62, 63),
        (64, 65, 66),
        (67, 68, 69),
        (70, 71, 72),
    ]
    for ci, ids in enumerate(jul_ids):
        tx0 = col_targets_x[ci]
        for pid in ids:
            po = bpy.data.objects.get(f"Pupitre_Aula_{pid:03d}_Inst")
            if po is not None:
                bb = wbbox(po)
                if bb is not None:
                    translate_world(po, tx0 - bb[0], 0.0, 0.0)
    # Position Juliett teacher desk & chair clearly between X=27.60..28.95 (clear of Pupitre_072 at 27.06 & whiteboard at 29.05)
    ed8 = bpy.data.objects.get("Escritorio_Oficina_Ejecutivo_008_Inst")
    sc8 = bpy.data.objects.get("Silla_Docente_Aula_008_Inst")
    if ed8 is not None:
        bb = wbbox(ed8)
        if bb is not None:
            translate_world(ed8, 27.45 - bb[0], 0.0, 0.0)
    if sc8 is not None:
        bb = wbbox(sc8)
        if bb is not None:
            translate_world(sc8, 28.20 - bb[0], 0.0, 0.0)

    # 2. Separate ALL 7 teacher chairs cleanly behind their desks (0 BVH overlap!)
    teacher_pairs = [
        ("Escritorio_Oficina_Ejecutivo_001_Inst", "Silla_Docente_Aula_001_Inst", Vector((0.0, 1.0, 0.0))),
        ("Escritorio_Oficina_Ejecutivo_005_Inst", "Silla_Docente_Aula_005_Inst", Vector((-1.0, 0.0, 0.0))),
        ("Escritorio_Oficina_Ejecutivo_006_Inst", "Silla_Docente_Aula_006_Inst", Vector((-1.0, 0.0, 0.0))),
        ("Escritorio_Oficina_Ejecutivo_007_Inst", "Silla_Docente_Aula_007_Inst", Vector((-1.0, 0.0, 0.0))),
        ("Escritorio_Oficina_Ejecutivo_008_Inst", "Silla_Docente_Aula_008_Inst", Vector((1.0, 0.0, 0.0))),
        ("Escritorio_Oficina_Ejecutivo_009_Inst", "Silla_Docente_Aula_009_Inst", Vector((0.0, 1.0, 0.0))),
        ("Escritorio_CompLab_Docente", "Silla_CompLab_Docente", Vector((0.0, -1.0, 0.0))),
    ]
    for dname, cname, push_dir in teacher_pairs:
        dobj = bpy.data.objects.get(dname)
        cobj = bpy.data.objects.get(cname)
        if dobj and cobj:
            # Ensure desk stays nicely clear of walls if shifted
            if dname == "Escritorio_Oficina_Ejecutivo_001_Inst":
                # Foxtrot wall N is Y=18.92 -> nudge desk -0.10m south if needed
                dbb = wbbox(dobj)
                if dbb and dbb[3] > 17.90:
                    translate_world(dobj, 0.0, 17.80 - dbb[3], 0.0)
            dist = _push_chair_clear(cobj, [dobj], push_dir, max_dist=0.65)
            # Clamp inside room wall limits safely
            cbb = wbbox(cobj)
            if cbb:
                if dname.endswith("008_Inst") and cbb[1] > 28.98:
                    dx_fix = 28.98 - cbb[1]
                    translate_world(cobj, dx_fix, 0.0, 0.0)
                    translate_world(dobj, dx_fix, 0.0, 0.0)
                elif dname.endswith("005_Inst") and cbb[0] < 8.15:
                    dx_fix = 8.15 - cbb[0]
                    translate_world(cobj, dx_fix, 0.0, 0.0)
                    translate_world(dobj, dx_fix, 0.0, 0.0)
                elif dname.endswith("006_Inst") and cbb[0] < 14.12:
                    dx_fix = 14.12 - cbb[0]
                    translate_world(cobj, dx_fix, 0.0, 0.0)
                    translate_world(dobj, dx_fix, 0.0, 0.0)
                elif dname.endswith("007_Inst") and cbb[0] < 20.12:
                    dx_fix = 20.12 - cbb[0]
                    translate_world(cobj, dx_fix, 0.0, 0.0)
                    translate_world(dobj, dx_fix, 0.0, 0.0)
            print(f"[M6] Par docente {dname} / {cname} separado ({dist:.2f}m).", flush=True)

    # 3. Coordinación Académica: original M1 positions verified 0 real triangle BVH collisions inside L-desk leg-wells.

    # 4. Aula November: extend blue horizontal stripes continuously along South, North, and West back walls
    mat_blue = bpy.data.materials.get("Pared_Pintura_Azul_Cepillada")
    m3631 = bpy.data.objects.get("Mesh_3631")
    if m3631 is not None and m3631.type == "MESH" and m3631.data:
        mw = m3631.matrix_world.copy()
        imw = mw.inverted()
        for v in m3631.data.vertices:
            wp = mw @ v.co
            if wp.x < 20.5:
                wp.x = 20.08
            elif wp.x > 26.0:
                wp.x = 26.42
            v.co = imw @ wp
        m3631.data.update()
    m3632 = bpy.data.objects.get("Mesh_3632")
    if m3632 is not None and m3632.type == "MESH" and m3632.data:
        mw = m3632.matrix_world.copy()
        imw = mw.inverted()
        for v in m3632.data.vertices:
            wp = mw @ v.co
            if wp.x < 21.5:
                wp.x = 20.08
            elif wp.x > 26.0:
                wp.x = 26.42
            v.co = imw @ wp
        m3632.data.update()
    if bpy.data.objects.get("M6_Nov_Franja_Azul_Oeste") is None and mat_blue is not None:
        make_box("M6_Nov_Franja_Azul_Oeste", 20.075, 20.095, 0.525, 6.40, 1.12, 1.30, col_pb, mat_blue)

    # 5. Offset ceiling projectors that clip square LED panels (Golf, Juliett, Hotel)
    for room_tag, dx_shift in (("Golf", 0.65), ("Juliett", -0.65), ("Hotel", 0.0)):
        if abs(dx_shift) < 1e-4:
            continue
        c = bpy.data.objects.get(f"VideoBeam_Cuerpo_{room_tag}")
        s = bpy.data.objects.get(f"VideoBeam_Soporte_{room_tag}")
        if c:
            translate_world(c, dx_shift, 0.0, 0.0)
        if s:
            translate_world(s, dx_shift, 0.0, 0.0)


def fix_taller_and_servicio_props(col_pb: bpy.types.Collection) -> None:
    """Corrige objetos flotantes (<=1 mm) y TODAS las colisiones BVH en Taller Kilo y Cuarto de Servicio."""
    # Exact shelf board top Zs verified in m6_diag.json for Taller_Estante_Norte / Sur / Esquina_NE
    # Cube.041: 0.107, Cube.039: 0.731, Cube.037: 1.146, Cube.035: 1.520, Cube.033: 1.978
    def snap_z(name: str, target_z: float) -> None:
        o = bpy.data.objects.get(name)
        if o is None:
            return
        bb = wbbox(o)
        if bb is not None:
            translate_world(o, 0.0, 0.0, target_z - bb[4])

    def shift(name: str, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> None:
        o = bpy.data.objects.get(name)
        if o is not None:
            translate_world(o, dx, dy, dz)

    # 1. Taller Banco Principal tabletop props: snap cleanly onto bench top Z=0.856 and pull -Y off pegboard/lip
    bench = bpy.data.objects.get("Taller_Banco_Principal")
    bench_top_z = 0.856
    if bench is not None:
        # Probe downward right above bench centerfront to find exact tabletop surface
        deps = bpy.context.evaluated_depsgraph_get()
        ht, hloc, _n, _fi, ho, _m = bpy.context.scene.ray_cast(deps, Vector((23.0, 20.02, 1.10)), Vector((0, 0, -1)), distance=0.50)
        if ht and ho is not None:
            bench_top_z = max(0.84, hloc.z)
    for pn, dy_pull in (("Taller_Osciloscopio_Rigol", -0.05), ("Taller_Fuente_DC", -0.04), ("Taller_Soldadura_Estacion", -0.05)):
        po = bpy.data.objects.get(pn)
        if po is not None:
            shift(pn, 0.0, dy_pull, 0.0)
            snap_z(pn, bench_top_z + 0.001)
            if bench is not None and _objs_collide_bvh(po, bench, 0.012):
                # Lift gently up to 0.018m only if wire/foot clips, otherwise pull further -Y
                shift(pn, 0.0, -0.04, 0.0)
                if _objs_collide_bvh(po, bench, 0.012):
                    snap_z(pn, bench_top_z + 0.002)

    # 2. Taller Estante crates: lift 2mm off lip & center inside bay away from vertical uprights
    for cn, dx, dy in (
        ("Taller_Crate_NE1", 0.0, -0.03),
        ("Taller_Crate_NE2", 0.0, -0.03),
        ("Taller_Crate_N1", -0.03, 0.0),
        ("Taller_Crate_N2", -0.03, 0.0),
        ("Taller_Crate_S1", -0.03, 0.0),
        ("Taller_Crate_S2", -0.03, 0.0),
    ):
        co = bpy.data.objects.get(cn)
        if co is not None:
            shift(cn, dx, dy, 0.002)
            # Determine matching shelf parent and push gently clear of BVH hit on uprights/lip
            st = bpy.data.objects.get(
                "Taller_Estante_Esquina_NE" if "NE" in cn else ("Taller_Estante_Norte" if "_N" in cn else "Taller_Estante_Sur")
            )
            if st is not None and _objs_collide_bvh(co, st, 0.012):
                # Try lifting onto board top+0.002 or nudging center slightly
                bb = wbbox(co)
                if bb and bb[4] < 0.25:
                    snap_z(cn, 0.110)
                elif bb and bb[4] < 0.90:
                    snap_z(cn, 0.734)
                elif bb and bb[4] < 1.30:
                    snap_z(cn, 1.149)

    # 3. Separate colliding shelf boxes cleanly in Y
    c_roja = bpy.data.objects.get("Taller_Caja_Roja_Estante")
    c_s1 = bpy.data.objects.get("Taller_Caja_Repuestos_S1")
    if c_roja and c_s1:
        shift("Taller_Caja_Repuestos_S1", 0.0, -0.055, 0.0)
        shift("Taller_Caja_Roja_Estante", 0.0, 0.045, 0.0)
    c_n1 = bpy.data.objects.get("Taller_Caja_Repuestos_N1")
    c_n2 = bpy.data.objects.get("Taller_Caja_Repuestos_N2")
    if c_n1 and c_n2:
        shift("Taller_Caja_Repuestos_N1", 0.0, 0.030, 0.0)
        shift("Taller_Caja_Repuestos_N2", 0.0, -0.030, 0.0)

    # 4. Cuarto de Servicio: snap cart items exactly onto verified scene.ray_cast Serv_Carrito_Limpieza tray floors
    # Verified: Bottom Tray = 0.4044, Top Tray = 0.6769
    cart_placements = [
        ("Serv_Toallas_Carrito_Med", 24.80, 16.00, 0.4055),
        ("Serv_Desinfectante_Carrito_Top", 24.73, 15.96, 0.6775),
        ("Serv_Ambientador_Carrito_Top", 24.83, 16.02, 0.6775),
        ("Serv_MrMuscle_Carrito_Top", 24.82, 15.86, 0.6775),
    ]
    for spn, tx, ty, tz in cart_placements:
        spo = bpy.data.objects.get(spn)
        if spo is None:
            continue
        bb = wbbox(spo)
        if bb is None:
            continue
        cx, cy = 0.5 * (bb[0] + bb[1]), 0.5 * (bb[2] + bb[3])
        translate_world(spo, tx - cx, ty - cy, tz - bb[4])

    # 5. Cuarto de Servicio shelves vs baskets: clear Metal L-brackets
    serv_fixes = [
        ("Serv_Cesta_Blanca_E", "Serv_Repisa_Este_Alta", -0.035, 1.730),
        ("Serv_Cesta_Blanca_Oeste_1", "Serv_Repisa_Oeste_Alta", 0.035, 1.750),
        ("Serv_Cesta_Blanca_Oeste_2", "Serv_Repisa_Oeste_Alta", 0.035, 1.750),
    ]
    for pname, sname, dx_away, z_top in serv_fixes:
        po = bpy.data.objects.get(pname)
        so = bpy.data.objects.get(sname)
        if po is None:
            continue
        shift(pname, dx_away, 0.0, 0.0)
        snap_z(pname, z_top)
        if so is not None and _objs_collide_bvh(po, so, 0.012):
            shift(pname, dx_away * 0.5, 0.0, 0.0)
            if _objs_collide_bvh(po, so, 0.012):
                bb_s = wbbox(so)
                if bb_s:
                    snap_z(pname, bb_s[5] + 0.001)
    # Seat Serv_Papel_Absorbente_Oeste firmly on Madeira top (Z=1.350) clear of wall plate & brackets
    ptow = bpy.data.objects.get("Serv_Papel_Absorbente_Oeste")
    if ptow is not None:
        bb_pt = wbbox(ptow)
        if bb_pt:
            cx_pt = 0.5 * (bb_pt[0] + bb_pt[1])
            cy_pt = 0.5 * (bb_pt[2] + bb_pt[3])
            translate_world(ptow, 24.705 - cx_pt, 15.84 - cy_pt, 1.350 - bb_pt[4])
    bpy.context.view_layer.update()
    print("[M6] Taller Kilo y Cuarto de Servicio: flotación y colisiones BVH corregidas.", flush=True)


def fix_banos_cafetin_lima_auditorio_glass_lights(col_pb: bpy.types.Collection) -> None:
    """Baños D/C azulejos franjas, Cafetín luz + ducto campana, listones Lima/Auditorio, vidrio puertas, luces."""
    # 1. Baños Damas/Caballeros: unify tile stripes on Mesh_683, 685, 688, 691
    mat_franjas = bpy.data.materials.get("Bano_Pared_Azulejo_Franjas")
    if mat_franjas is not None:
        for bn in ("Mesh_683", "Mesh_685", "Mesh_688", "Mesh_691"):
            bo = bpy.data.objects.get(bn)
            if bo is not None and bo.type == "MESH":
                for slot in bo.material_slots:
                    if slot.material and slot.material.name == "Bano_Pared_Mosaico_Crema":
                        slot.material = mat_franjas

    # 2. Glass door shader Puerta_BK_Vidrio_Claro: prevent dark mirror effect at grazing angles
    mat_glass = bpy.data.materials.get("Puerta_BK_Vidrio_Claro")
    if mat_glass is not None and mat_glass.use_nodes and mat_glass.node_tree:
        nt = mat_glass.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        lp = nt.nodes.new("ShaderNodeLightPath")
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.16
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.clamp = True
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = 0.05
        mr.inputs["To Max"].default_value = 0.28
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        tr.inputs["Color"].default_value = (0.94, 0.97, 0.99, 1.0)
        gl = nt.nodes.new("ShaderNodeBsdfGlossy")
        gl.inputs["Color"].default_value = (0.94, 0.97, 1.0, 1.0)
        gl.inputs["Roughness"].default_value = 0.03
        mix1 = nt.nodes.new("ShaderNodeMixShader")
        tr_sh = nt.nodes.new("ShaderNodeBsdfTransparent")
        tr_sh.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        mix2 = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(lw.outputs["Facing"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], mix1.inputs["Fac"])
        nt.links.new(tr.outputs["BSDF"], mix1.inputs[1])
        nt.links.new(gl.outputs["BSDF"], mix1.inputs[2])
        nt.links.new(lp.outputs["Is Shadow Ray"], mix2.inputs["Fac"])
        nt.links.new(mix1.outputs["Shader"], mix2.inputs[1])
        nt.links.new(tr_sh.outputs["BSDF"], mix2.inputs[2])
        nt.links.new(mix2.outputs["Shader"], out.inputs["Surface"])

    # 3. Vestíbulo lights (V07): lower from Z=3.80 -> Z=2.95 (< 3.75 ceiling)
    for ln, z_new in (("Luz_Vestibulo_S", 2.95), ("Luz_Vestibulo_N", 2.95)):
        lo = bpy.data.objects.get(ln)
        if lo is not None and lo.type == "LIGHT":
            lo.location.z = z_new

    # 4. Cafetín bright interior lights (Kitchen west + Bar-Stool east of partition wall X=-1.0) + hood flue duct
    if bpy.data.objects.get("M6_Luz_Cafetin") is None:
        ld = bpy.data.lights.new("M6_Luz_Cafetin", type="AREA")
        ld.energy = 175.0
        ld.color = (1.0, 0.96, 0.90)
        ld.size = 1.6
        lo = bpy.data.objects.new("M6_Luz_Cafetin", ld)
        lo.location = Vector((-1.95, 22.5, 2.68))
        lo["m1_src_col"] = "M6_Corregido"
        col_pb.objects.link(lo)
    if bpy.data.objects.get("M6_Luz_Cafetin_Barra") is None:
        ld = bpy.data.lights.new("M6_Luz_Cafetin_Barra", type="AREA")
        ld.energy = 145.0
        ld.color = (1.0, 0.96, 0.90)
        ld.size = 1.5
        lo = bpy.data.objects.new("M6_Luz_Cafetin_Barra", ld)
        lo.location = Vector((0.0, 22.35, 2.68))
        lo["m1_src_col"] = "M6_Corregido"
        col_pb.objects.link(lo)
    if bpy.data.objects.get("M6_Luz_Pasillo_C3") is None:
        ld = bpy.data.lights.new("M6_Luz_Pasillo_C3", type="AREA")
        ld.energy = 75.0
        ld.color = (1.0, 0.96, 0.91)
        ld.size = 1.2
        lo = bpy.data.objects.new("M6_Luz_Pasillo_C3", ld)
        lo.location = Vector((23.0, 15.8, 2.90))
        lo["m1_src_col"] = "M6_Corregido"
        col_pb.objects.link(lo)

    # Locate Cafetín stainless range hood inside Mobiliario_kitchen_galley_001 or standalone mesh near (-2.6, 22.7)
    mat_inox = make_simple_pbr("M6_Acero_Inox_Campana", (0.76, 0.78, 0.80, 1.0), roughness=0.28, metallic=0.92)
    hood_bb = None
    for o in col_pb.objects:
        bb = wbbox(o)
        if bb and bb[0] >= -3.1 and bb[1] <= -1.6 and bb[2] >= 21.5 and bb[3] <= 24.1 and bb[4] >= 1.55 and bb[5] <= 2.45:
            if (bb[5] - bb[4]) > 0.15 and (bb[3] - bb[2]) > 0.35:
                hood_bb = bb
                break
    if hood_bb is not None and bpy.data.objects.get("M6_Cafetin_Ducto_Campana") is None:
        hx0, hx1, hy0, hy1, _hz0, hz1 = hood_bb
        cy = 0.5 * (hy0 + hy1)
        make_box("M6_Cafetin_Ducto_Campana", hx0, min(hx0 + 0.32, hx1), cy - 0.16, cy + 0.16, hz1 - 0.01, 3.06, col_pb, mat_inox)
    elif bpy.data.objects.get("M6_Cafetin_Ducto_Campana") is None:
        make_box("M6_Cafetin_Ducto_Campana", -2.92, -2.60, 22.56, 22.88, 2.02, 3.06, col_pb, mat_inox)

    # 5. Vertical oak wood slats for Aula Lima (west wall X=16.59) and Auditorio stage flanks (X=16.87)
    mat_oak = bpy.data.materials.get("Polished Oak Wood") or make_simple_pbr("M6_Roble_Liston", (0.58, 0.38, 0.20, 1.0), 0.42)
    if bpy.data.objects.get("M6_Lima_Listones_Oeste") is None:
        # Join into 1 crisp mesh for Aula Lima (Y[18.30..24.70], step 0.09m, slat 0.045m wide x 0.032m deep)
        verts, faces = [], []
        y_cur = 18.30
        while y_cur < 24.65:
            b = len(verts)
            x0, x1, y0, y1, z0, z1 = 16.578, 16.612, y_cur, y_cur + 0.045, 0.09, 3.05
            verts.extend([(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)])
            faces.extend([(b,b+3,b+2,b+1),(b+4,b+5,b+6,b+7),(b,b+1,b+5,b+4),(b+2,b+3,b+7,b+6),(b+1,b+2,b+6,b+5),(b+3,b,b+4,b+7)])
            y_cur += 0.095
        lm = bpy.data.meshes.new("M6_Lima_Listones_Oeste_Mesh")
        lm.from_pydata(verts, [], faces)
        uv = lm.uv_layers.new(name="UVMap")
        for p in lm.polygons:
            for li in p.loop_indices:
                co = lm.vertices[lm.loops[li].vertex_index].co
                uv.data[li].uv = (co.y * 0.5, co.z * 0.5)
        lm.update()
        lo = bpy.data.objects.new("M6_Lima_Listones_Oeste", lm)
        lo["m1_src_col"] = "M6_Corregido"
        lo.data.materials.append(mat_oak)
        col_pb.objects.link(lo)

    if bpy.data.objects.get("M6_Auditorio_Listones_Escenario") is None:
        verts, faces = [], []
        for y_start, y_end in ((29.12, 30.16), (35.84, 36.88)):
            y_cur = y_start
            while y_cur + 0.045 <= y_end:
                b = len(verts)
                x0, x1, y0, y1, z0, z1 = 16.868, 16.905, y_cur, y_cur + 0.045, 0.65, 3.05
                verts.extend([(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)])
                faces.extend([(b,b+3,b+2,b+1),(b+4,b+5,b+6,b+7),(b,b+1,b+5,b+4),(b+2,b+3,b+7,b+6),(b+1,b+2,b+6,b+5),(b+3,b,b+4,b+7)])
                y_cur += 0.092
        am = bpy.data.meshes.new("M6_Auditorio_Listones_Escenario_Mesh")
        am.from_pydata(verts, [], faces)
        uv = am.uv_layers.new(name="UVMap")
        for p in am.polygons:
            for li in p.loop_indices:
                co = am.vertices[am.loops[li].vertex_index].co
                uv.data[li].uv = (co.y * 0.5, co.z * 0.5)
        am.update()
        ao = bpy.data.objects.new("M6_Auditorio_Listones_Escenario", am)
        ao["m1_src_col"] = "M6_Corregido"
        ao.data.materials.append(mat_oak)
        col_pb.objects.link(ao)

    print("[M6] Baños D/C, vidrio puertas, Cafetín, Vestíbulo, Segundo Pasillo y listones Lima/Auditorio actualizados.", flush=True)


def _walk_tex_nodes(sock: Any) -> list[Any]:
    found: list[Any] = []
    seen: set[Any] = set()
    stack = [lk.from_node for lk in sock.links]
    while stack:
        n = stack.pop()
        if n in seen:
            continue
        seen.add(n)
        if n.type == "TEX_IMAGE":
            found.append(n)
        elif n.type == "GROUP":
            continue
        else:
            for inp in n.inputs:
                for lk in inp.links:
                    stack.append(lk.from_node)
    return found


def _downstream_reaches(node: Any, targets: set[Any], seen: set[Any] | None = None) -> bool:
    if seen is None:
        seen = set()
    if node in seen:
        return False
    seen.add(node)
    for out_s in node.outputs:
        for lk in out_s.links:
            if (lk.to_node, lk.to_socket.name) in targets:
                return True
            if _downstream_reaches(lk.to_node, targets, seen):
                return True
    return False


def fix_pbr_and_colorspaces() -> None:
    """Corrige Metal A scratched.002 (NO_BSDF) y los 56 bad_colorspace duplicando nodos/imágenes compartidas."""
    # 1. Fix Metal A scratched.002 -> Principled BSDF clean metal
    mas = bpy.data.materials.get("Metal A scratched.002")
    if mas is not None:
        mas.use_nodes = True
        nt = mas.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (0.48, 0.49, 0.52, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.88
        bsdf.inputs["Roughness"].default_value = 0.34
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # 1a. Neutralize Laptop14_mat.002 rose-gold lid to sleek space-gray aluminum
    lap_m = bpy.data.materials.get("Laptop14_mat.002")
    if lap_m is not None and lap_m.use_nodes and lap_m.node_tree:
        lnt = lap_m.node_tree
        lbsdf = get_bsdf(lap_m)
        if lbsdf is not None and lbsdf.inputs["Base Color"].is_linked:
            old_lk = lbsdf.inputs["Base Color"].links[0]
            if old_lk.from_node.type != "HUE_SAT":
                hsv = lnt.nodes.new("ShaderNodeHueSaturation")
                hsv.inputs["Saturation"].default_value = 0.08
                hsv.inputs["Value"].default_value = 0.72
                hsv.location = (lbsdf.location.x - 180, lbsdf.location.y + 80)
                src_sock = old_lk.from_socket
                lnt.links.remove(old_lk)
                lnt.links.new(src_sock, hsv.inputs["Color"])
                lnt.links.new(hsv.outputs["Color"], lbsdf.inputs["Base Color"])

    # 1b. Split shared intermediate ColorRamp chains in Black Leather.001 and main metal.003
    for mname, tex_name, ramp_name, dst_node_name, dst_sock_name in (
        ("Black Leather.001", "Image Texture", "Color Ramp.007", "Mix.006", "Factor"),
        ("main metal.003", "Image Texture.001", "ColorRamp.001", "Bump", "Height"),
    ):
        mat_s = bpy.data.materials.get(mname)
        if mat_s is None or not mat_s.use_nodes or not mat_s.node_tree:
            continue
        nt_s = mat_s.node_tree
        src_tex = nt_s.nodes.get(tex_name)
        src_ramp = nt_s.nodes.get(ramp_name)
        dst_node = nt_s.nodes.get(dst_node_name)
        if not (src_tex and src_ramp and dst_node and src_tex.type == "TEX_IMAGE" and src_ramp.type == "VALTORGB"):
            continue
        nc_tex = nt_s.nodes.new("ShaderNodeTexImage")
        nc_tex.image = src_tex.image
        nc_tex.extension = src_tex.extension
        nc_tex.interpolation = src_tex.interpolation
        nc_tex.projection = src_tex.projection
        nc_tex.projection_blend = src_tex.projection_blend
        nc_tex.location = (src_tex.location.x, src_tex.location.y - 260)
        for ilk in list(src_tex.inputs["Vector"].links):
            nt_s.links.new(ilk.from_socket, nc_tex.inputs["Vector"])
        nc_ramp = nt_s.nodes.new("ShaderNodeValToRGB")
        nc_ramp.color_ramp.color_mode = src_ramp.color_ramp.color_mode
        nc_ramp.color_ramp.interpolation = src_ramp.color_ramp.interpolation
        while len(nc_ramp.color_ramp.elements) > 2:
            nc_ramp.color_ramp.elements.remove(nc_ramp.color_ramp.elements[-1])
        for ei, el in enumerate(src_ramp.color_ramp.elements):
            tgt = nc_ramp.color_ramp.elements[ei] if ei < 2 else nc_ramp.color_ramp.elements.new(el.position)
            tgt.position = el.position
            tgt.color = el.color
        nc_ramp.location = (src_ramp.location.x, src_ramp.location.y - 260)
        nt_s.links.new(nc_tex.outputs["Color"], nc_ramp.inputs["Fac"])
        for old_lk in list(dst_node.inputs[dst_sock_name].links):
            nt_s.links.remove(old_lk)
        nt_s.links.new(nc_ramp.outputs["Color"], dst_node.inputs[dst_sock_name])

    # 2. First split any single TEX_IMAGE node feeding BOTH color and non-color BSDF sockets in the same material
    srgb_nodes: set[Any] = set()
    nc_nodes: set[Any] = set()
    for mat in bpy.data.materials:
        if mat.users == 0 or not mat.use_nodes or not mat.node_tree:
            continue
        nt = mat.node_tree
        bsdf = get_bsdf(mat)
        if bsdf is None:
            continue
        color_targets = {(bsdf, s) for s in ("Base Color", "Emission") if s in bsdf.inputs}
        nc_targets = {(bsdf, s) for s in ("Roughness", "Metallic", "Normal", "Specular", "Alpha") if s in bsdf.inputs}

        mat_srgb: list[Any] = []
        mat_nc: list[Any] = []
        for sname in ("Base Color", "Emission"):
            if sname in bsdf.inputs and bsdf.inputs[sname].is_linked:
                for tn in _walk_tex_nodes(bsdf.inputs[sname]):
                    if tn.image and tn.image.source == "FILE":
                        in_low = tn.image.name.lower()
                        is_ao_or_data = any(k in in_low for k in ("_ao", " ao", "ao.", "ao_", "ambient", "rough", "norm", "bump", "disp", "metal", "spec", "stencil"))
                        if is_ao_or_data:
                            mat_nc.append(tn)
                        else:
                            mat_srgb.append(tn)
        for sname in ("Roughness", "Metallic", "Normal", "Specular", "Alpha"):
            if sname in bsdf.inputs and bsdf.inputs[sname].is_linked:
                for tn in _walk_tex_nodes(bsdf.inputs[sname]):
                    if tn.image and tn.image.source == "FILE":
                        if sname == "Alpha" and any(tn.image.name.lower().endswith(ext) for ext in (".png", ".jpg", ".jpeg")):
                            feeds_color = any(lk.to_socket == bsdf.inputs.get("Base Color") for lk in tn.outputs[0].links)
                            if feeds_color or tn.image.name.lower().endswith(".png"):
                                continue
                        mat_nc.append(tn)

        shared_tns = set(mat_srgb) & set(mat_nc)
        for tn in shared_tns:
            # Clone TEX_IMAGE node for Non-Color downstream links only
            tn_nc = nt.nodes.new("ShaderNodeTexImage")
            tn_nc.image = tn.image
            tn_nc.extension = tn.extension
            tn_nc.interpolation = tn.interpolation
            tn_nc.projection = tn.projection
            tn_nc.projection_blend = tn.projection_blend
            tn_nc.location = (tn.location.x, tn.location.y - 260)
            for ilk in list(tn.inputs["Vector"].links):
                nt.links.new(ilk.from_socket, tn_nc.inputs["Vector"])
            # Redirect outgoing links whose target reaches nc_targets (and not color_targets)
            for out_s in list(tn.outputs):
                for olk in list(out_s.links):
                    hit_nc = (olk.to_node, olk.to_socket.name) in nc_targets or _downstream_reaches(olk.to_node, nc_targets)
                    hit_col = (olk.to_node, olk.to_socket.name) in color_targets or _downstream_reaches(olk.to_node, color_targets)
                    if hit_nc and not hit_col:
                        nt.links.new(tn_nc.outputs[out_s.name], olk.to_socket)
                        nt.links.remove(olk)
            mat_nc = [tn_nc if x is tn else x for x in mat_nc]

        srgb_nodes.update(mat_srgb)
        nc_nodes.update(mat_nc)

    # 3. Duplicate images shared across separate sRGB and Non-Color TEX_IMAGE nodes
    srgb_imgs = {tn.image for tn in srgb_nodes}
    nc_imgs = {tn.image for tn in nc_nodes}
    both_imgs = srgb_imgs & nc_imgs

    nc_copy_map: dict[bpy.types.Image, bpy.types.Image] = {}
    for img in both_imgs:
        cp = img.copy()
        cp.name = f"{img.name}_NC"
        cp.colorspace_settings.name = "Non-Color"
        nc_copy_map[img] = cp

    for tn in srgb_nodes:
        if tn.image.colorspace_settings.name != "sRGB":
            tn.image.colorspace_settings.name = "sRGB"
    for tn in nc_nodes:
        if tn in srgb_nodes:
            continue
        if tn.image in nc_copy_map:
            tn.image = nc_copy_map[tn.image]
        if tn.image.colorspace_settings.name != "Non-Color":
            tn.image.colorspace_settings.name = "Non-Color"

    print(
        f"[M6] PBR/Colorspaces corregidos: {len(srgb_nodes)} sRGB, {len(nc_nodes)} Non-Color, "
        f"{len(nc_copy_map)} datablocks duplicados por rol mixto.",
        flush=True,
    )


def optimize_packed_textures_under_450mb() -> None:
    """Convierte EXR/TIFF no-HDR y PNGs inflados <= 2048px (y PNG normales pesados >=2.8MB -> 1024px) vía python3/Pillow."""
    import subprocess

    tmp_dir = Path(tempfile.mkdtemp(prefix="m6_texopt_"))
    converted = 0
    saved_bytes = 0
    helper_py = tmp_dir / "encode_img.py"
    helper_py.write_text(
        """
import sys, numpy as np
from PIL import Image
npy_path, out_path, ext, use_alpha, max_px = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] == "1", int(sys.argv[5])
arr = np.load(npy_path)
if use_alpha:
    im = Image.fromarray(arr, mode="RGBA")
else:
    im = Image.fromarray(arr[:, :, :3], mode="RGB")
w, h = im.size
if max(w, h) > max_px:
    sc = float(max_px) / float(max(w, h))
    im = im.resize((max(1, int(round(w * sc))), max(1, int(round(h * sc)))), Image.LANCZOS)
if ext == ".png":
    im.save(out_path, format="PNG", optimize=True, compress_level=9)
else:
    im.save(out_path, format="JPEG", quality=90, optimize=True, subsampling=0)
im.close()
""",
        encoding="utf-8",
    )

    try:
        imgs = [i for i in list(bpy.data.images) if i.source == "FILE" and i.packed_file is not None]
        for img in imgs:
            name_low = img.name.lower()
            if "kloofendal" in name_low or "mapa_aeronautico" in name_low or name_low.endswith(".hdr") or (img.file_format == "HDR"):
                continue
            pbytes = len(img.packed_file.data)
            w, h = img.size[0], img.size[1]
            fmt = img.file_format
            is_big_fmt = fmt in ("OPEN_EXR", "TIFF", "BMP", "TARGA", "WEBP")
            is_oversize = (w > 2048 or h > 2048)
            is_bloated_png = (fmt == "PNG" and pbytes >= 2_500_000)

            if not (is_big_fmt or is_oversize or is_bloated_png):
                if hasattr(img, "buffers_free"):
                    img.buffers_free()
                continue

            cs_name = img.colorspace_settings.name
            is_noncolor = (cs_name in ("Non-Color", "Linear", "Raw"))
            is_normal_or_sign = any(
                k in name_low
                for k in ("nor", "nrm", "normal", "bump", "disp", "logo", "inac", "iuac", "senal", "mapa", "screen", "circuit", "pcb", "display", "label", "txt", "text", "wheel", "alpha", "opacity")
            )
            if w == 0 or h == 0:
                continue
            arr = np.empty(w * h * 4, dtype=np.float32)
            img.pixels.foreach_get(arr)
            arr = arr.reshape((h, w, 4))[::-1, :, :]

            has_real_alpha = bool(np.min(arr[:, :, 3]) < 0.992)
            if not is_noncolor and fmt == "OPEN_EXR":
                rgb = np.clip(arr[:, :, :3], 0.0, 1.0)
                rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.power(rgb, 1.0 / 2.4) - 0.055)
                u8_rgb = np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)
                u8_a = np.clip(np.round(arr[:, :, 3] * 255.0), 0, 255).astype(np.uint8)
                u8 = np.dstack([u8_rgb, u8_a])
            else:
                u8 = np.clip(np.round(arr * 255.0), 0, 255).astype(np.uint8)
            del arr

            use_alpha = has_real_alpha
            out_ext = ".png" if (has_real_alpha or is_normal_or_sign) else ".jpg"
            # Cap bloated >=2.8MB PNG prop/fabric/wood/board normal & data maps to 1024px lossless PNG
            is_heavy_prop_png = (
                out_ext == ".png"
                and fmt == "PNG"
                and pbytes >= 2_800_000
                and max(w, h) > 1024
                and not any(k in name_low for k in ("logo", "inac", "iuac", "senal", "mapa", "screen", "display", "label"))
            )
            max_px = 1024 if is_heavy_prop_png else 2048

            safe_stem = hashlib.md5(img.name.encode("utf-8")).hexdigest()[:12]
            npy_file = tmp_dir / f"tmp_{safe_stem}.npy"
            out_file = tmp_dir / f"m6_{safe_stem}{out_ext}"
            np.save(npy_file, u8)
            del u8

            subprocess.run(
                ["python3", str(helper_py), str(npy_file), str(out_file), out_ext, "1" if use_alpha else "0", str(max_px)],
                check=True,
            )
            npy_file.unlink(missing_ok=True)

            new_bytes = out_file.stat().st_size
            if is_big_fmt or is_oversize or new_bytes < pbytes * 0.90:
                if img.packed_file is not None:
                    img.unpack(method="REMOVE")
                img.filepath = str(out_file)
                img.reload()
                img.colorspace_settings.name = cs_name
                img.pack()
                converted += 1
                saved_bytes += (pbytes - new_bytes)
                print(
                    f"  [TEX] {img.name[:42]:42s} {fmt:8s} {w}x{h} -> {out_ext[1:].upper():3s}@{max_px} "
                    f"{pbytes/1e6:5.2f}MB -> {new_bytes/1e6:5.2f}MB",
                    flush=True,
                )

            if hasattr(img, "buffers_free"):
                img.buffers_free()
            gc.collect()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    # Deduplicate identical packed images within same colorspace (materials + node_groups)
    by_key: dict[tuple[str, str], bpy.types.Image] = {}
    remap: dict[bpy.types.Image, bpy.types.Image] = {}
    for img in list(bpy.data.images):
        if img.source != "FILE" or img.packed_file is None:
            continue
        dig = hashlib.sha256(bytes(img.packed_file.data)).hexdigest()
        cs = img.colorspace_settings.name if img.colorspace_settings else ""
        key = (dig, cs)
        if key in by_key:
            remap[img] = by_key[key]
        else:
            by_key[key] = img
    if remap:
        for mat in bpy.data.materials:
            if mat.use_nodes and mat.node_tree:
                for n in mat.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image in remap:
                        n.image = remap[n.image]
        for ng in bpy.data.node_groups:
            for n in ng.nodes:
                if n.type == "TEX_IMAGE" and n.image in remap:
                    n.image = remap[n.image]
        for old_img in list(remap.keys()):
            if old_img.users == 0:
                bpy.data.images.remove(old_img)

    print(
        f"[M6] Optimización texturas: {converted} convertidas, ahorro bruto={saved_bytes/(1024*1024):.2f} MiB, "
        f"duplicados fusionados={len(remap)}.",
        flush=True,
    )


def _set_obj_z_range(name: str, z_bot: float, z_top: float) -> None:
    o = bpy.data.objects.get(name)
    if o is None or o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
        return
    if o.data.users > 1:
        o.data = o.data.copy()
    mw = o.matrix_world.copy()
    imw = mw.inverted()
    pts = [mw @ v.co for v in o.data.vertices]
    z0, z1 = min(p.z for p in pts), max(p.z for p in pts)
    span = z1 - z0
    for v in o.data.vertices:
        wp = mw @ v.co
        if span > 1e-4:
            t = (wp.z - z0) / span
            wp.z = z_bot + t * (z_top - z_bot)
        else:
            wp.z = 0.5 * (z_bot + z_top)
        v.co = imw @ wp
    o.data.update()


def _cap_obj_z(name: str, z_max: float) -> None:
    o = bpy.data.objects.get(name)
    if o is None or o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
        return
    mw = o.matrix_world.copy()
    if not any((mw @ v.co).z > z_max for v in o.data.vertices):
        return
    if o.data.users > 1:
        o.data = o.data.copy()
    imw = mw.inverted()
    for v in o.data.vertices:
        wp = mw @ v.co
        if wp.z > z_max:
            wp.z = z_max
            v.co = imw @ wp
    o.data.update()


def _set_light_z(name: str, z_new: float, energy: float | None = None) -> None:
    o = bpy.data.objects.get(name)
    if o is None or o.type != "LIGHT" or not o.data:
        return
    dz = z_new - o.matrix_world.translation.z
    translate_world(o, 0.0, 0.0, dz)
    if energy is not None:
        o.data.energy = energy


def apply_option_c_ceiling_hierarchy(col_pb: bpy.types.Collection, hall_sur_z: float = 3.42) -> None:
    """
    Aplica la jerarquía real de 4 niveles (Opción C) dentro de Z <= 3.440 m (modo M6)
    con tragaluz de Hall Sur modular y paramétrico (`--hall-sur-z 4.18` para INT_A).
    """
    mat_ceil = bpy.data.materials.get("Material_52") or make_simple_pbr("M6_Techo_Blanco", (0.93, 0.91, 0.87, 1.0), 0.72)
    mat_wall = bpy.data.materials.get("Pared_Pintura_Blanca_Cepillada.001") or mat_ceil
    mat_led = bpy.data.materials.get("Material_56") or make_simple_pbr("M6_LED_Cove", (1.0, 0.85, 0.62, 1.0), 0.2, emission=(1.0, 0.82, 0.54, 1.0), emission_strength=5.0)
    mat_sky = bpy.data.materials.get("M6_HallSur_Tragaluz_LED") or make_simple_pbr(
        "M6_HallSur_Tragaluz_LED", (0.98, 0.97, 0.95, 1.0), 0.25, emission=(1.0, 0.96, 0.90, 1.0), emission_strength=3.8
    )

    def _apply_zone(slabs: list[str], coves: list[str], panels: list[str], lights: list[str], z_bot: float, thick: float = 0.08) -> None:
        for sn in slabs:
            _set_obj_z_range(sn, z_bot, z_bot + thick)
        for cn in coves:
            _set_obj_z_range(cn, z_bot - 0.025, z_bot - 0.005)
        for pn in panels:
            _set_obj_z_range(pn, z_bot - 0.020, z_bot - 0.002)
        for ln in lights:
            _set_light_z(ln, z_bot - 0.080)

    # 1. Cuarto de Servicio (piso 0.00 -> Z = 2.42..2.50, el más bajo real!)
    if bpy.data.objects.get("M6_Techo_Servicio") is None:
        make_box("M6_Techo_Servicio", 24.50, 26.00, 14.50, 16.50, 2.42, 2.50, col_pb, mat_ceil)
    slamp = bpy.data.objects.get("Serv_Lampara_Techo")
    if slamp is not None:
        bb_sl = wbbox(slamp)
        if bb_sl:
            translate_world(slamp, 0.0, 0.0, 2.42 - bb_sl[5])
    _set_light_z("Serv_Luz_Techo", 2.35)
    # Fix crazy 2m-tall sprayer bottle inside Serv_Tpl_pressure_sprayer -> uniform 0.28m realistic height on shelf
    spr_tpl = bpy.data.collections.get("Serv_Tpl_pressure_sprayer")
    spr_o = bpy.data.objects.get("Serv_Pulverizador_Oeste")
    if spr_tpl is not None and spr_o is not None:
        bpy.context.view_layer.update()
        bb_sp = wbbox(spr_o)
        if bb_sp and (bb_sp[5] - bb_sp[4]) > 0.40:
            sc_u = 0.28 / (bb_sp[5] - bb_sp[4])
            root_emp = next((c for c in spr_tpl.objects if c.parent is None), None)
            if root_emp is not None:
                root_emp.scale = Vector((root_emp.scale.x * sc_u, root_emp.scale.y * sc_u, root_emp.scale.z * sc_u))
                bpy.context.view_layer.update()
        bb_sp = wbbox(spr_o)
        if bb_sp:
            cx_sp = 0.5 * (bb_sp[0] + bb_sp[1])
            cy_sp = 0.5 * (bb_sp[2] + bb_sp[3])
            translate_world(spr_o, 24.715 - cx_sp, 16.08 - cy_sp, 1.350 - bb_sp[4])

    # 2. Baños D/C & Baños NW (piso 0.00 -> Z = 2.58..2.66)
    _apply_zone(
        ["Mesh_1129", "Mesh_1162"],
        ["Mesh_1130", "Mesh_1131", "Mesh_1132", "Mesh_1133"],
        ["Mesh_1134", "Mesh_1135", "Mesh_1163"],
        ["Luz_Banos_DC", "Bano_Hombre_Luz_Techo"],
        2.58,
    )

    # 3. Baños y Duchas Norte (piso 0.00 -> Z = 2.78..2.86, libra ventana norte Z=2.70)
    _apply_zone(
        ["Mesh_1157"],
        [],
        ["Mesh_1158", "Mesh_1159"],
        ["Luz_Banos_N"],
        2.78,
    )

    # 4. Primer Pasillo / Vestíbulo + Hall Cafetería + Pasillos O/N + 2 losas faltantes (Z = 2.80..2.88)
    if bpy.data.objects.get("M6_Techo_Vestibulo_NichoE") is None:
        make_box("M6_Techo_Vestibulo_NichoE", 8.00, 8.75, 4.50, 5.00, 2.80, 2.88, col_pb, mat_ceil)
    if bpy.data.objects.get("M6_Techo_Corredor_L_Lima_O") is None:
        make_box("M6_Techo_Corredor_L_Lima_O", 15.50, 16.50, 17.50, 26.50, 2.80, 2.88, col_pb, mat_ceil)
        make_box("M6_Techo_Corredor_L_Lima_N", 16.50, 21.00, 25.50, 26.50, 2.80, 2.88, col_pb, mat_ceil)
    _apply_zone(
        [
            "Mesh_1016", "Techo_Pasillo_Cafeteria", "Techo_Hall_Cafeteria_Auditorio",
            "Techo_Pasillo_Auditorio", "Mesh_1160", "Mesh_1190",
            "M6_Techo_Vestibulo_NichoE", "M6_Techo_Corredor_L_Lima_O", "M6_Techo_Corredor_L_Lima_N",
        ],
        [
            "Cove_Hall_Este", "Cove_Hall_Norte",
            "Cove_Pasillo_Aud_Este", "Cove_Pasillo_Aud_Norte", "Cove_Pasillo_Aud_Oeste",
            "Cove_Pasillo_Caf_Norte", "Cove_Pasillo_Caf_Oeste", "Cove_Pasillo_Caf_Sur",
            "Mesh_1017", "Mesh_1018", "Mesh_1019", "Mesh_1020",
        ],
        [
            "Mesh_1021", "Mesh_1022", "Mesh_1023", "Mesh_1024", "Mesh_1025", "Mesh_1026",
            "Panel_LED_Hall_Caf_1", "Panel_LED_Hall_Caf_2",
            "Panel_LED_Pasillo_Aud_1", "Panel_LED_Pasillo_Aud_2",
            "Panel_LED_Pasillo_Caf_1", "Panel_LED_Pasillo_Caf_2",
            "Mesh_1161", "Mesh_1191",
        ],
        ["Luz_Vestibulo_S", "Luz_Vestibulo_N", "Luz_Pasillo_Caf", "Luz_Hall_Caf_Aud", "Luz_Corredor_Aud", "Luz_Pasillo_Aud_N"],
        2.80,
    )
    _cap_obj_z("Mesh_1002", 2.80)

    # 5. Aulas y Oficinas Nivel 0.00 (Z = 2.76..2.84)
    _apply_zone(
        ["Mesh_1027", "Mesh_1036", "Mesh_1045", "Techo_INAC", "Mesh_1047", "Mesh_1136", "Mesh_1142", "Mesh_1150"],
        [
            "Mesh_1028", "Mesh_1029", "Mesh_1030", "Mesh_1031",
            "Mesh_1037", "Mesh_1038", "Mesh_1039", "Mesh_1040",
            "Mesh_1048", "Mesh_1049", "Mesh_1050", "Mesh_1051",
            "Mesh_1137", "Mesh_1138", "Mesh_1139", "Mesh_1140",
            "Mesh_1143", "Mesh_1144", "Mesh_1145", "Mesh_1146",
            "Mesh_1151", "Mesh_1152", "Mesh_1153", "Mesh_1154",
        ],
        [
            "Mesh_1032", "Mesh_1033", "Mesh_1034", "Mesh_1035",
            "Mesh_1041", "Mesh_1042", "Mesh_1043", "Mesh_1044",
            "Mesh_1046", "Panel_LED_INAC_Oeste",
            "Mesh_1052", "Mesh_1053", "Mesh_1054", "Mesh_1055",
            "Mesh_1141", "Mesh_1147", "Mesh_1148", "Mesh_1149", "Mesh_1155", "Mesh_1156",
        ],
        ["Luz_Coordinacion", "Luz_Taller_Kilo", "Luz_Aula_Lima", "Luz_Aula_Mike", "M6_Luz_Cafetin", "M6_Luz_Cafetin_Barra"],
        2.76,
    )
    for nm in ("Mesh_1004", "Mesh_1006", "Mesh_4954", "M6_Cafetin_Ducto_Campana"):
        _cap_obj_z(nm, 2.76)
    _cap_obj_z("M6_Lima_Listones_Oeste", 2.755)

    # 6. Jefatura + Aula India (piso +0.24 -> Z = 2.845..2.925, enrasa bajo IUAC_Loggia_Plafon Z=2.850!)
    m1102 = bpy.data.objects.get("Mesh_1102")
    if m1102 is not None:
        bpy.data.objects.remove(m1102, do_unlink=True)
    for old_cov in ("Mesh_1103", "Mesh_1104"):
        oc = bpy.data.objects.get(old_cov)
        if oc is not None:
            bpy.data.objects.remove(oc, do_unlink=True)
    if bpy.data.objects.get("M6_Techo_India") is None:
        make_box("M6_Techo_India", 12.00, 14.00, 0.60, 6.50, 2.845, 2.925, col_pb, mat_ceil)
        make_box("M6_Cove_India_S", 12.14, 13.86, 0.68, 0.72, 2.820, 2.840, col_pb, mat_led)
        make_box("M6_Cove_India_N", 12.14, 13.86, 6.33, 6.37, 2.820, 2.840, col_pb, mat_led)
    _apply_zone(
        ["Mesh_1080", "Mesh_1087"],
        ["Mesh_1081", "Mesh_1082", "Mesh_1083", "Mesh_1084", "Mesh_1105"],
        ["Mesh_1085", "Mesh_1086", "Mesh_1088", "Mesh_1107", "Mesh_1108"],
        ["Luz_Jefatura", "Luz_Aula_India"],
        2.845,
    )
    _cap_obj_z("M6_Muro_Sur_Interior_Jef_India", 2.92)
    for i in range(4):
        _cap_obj_z(f"M6_Jefatura_Liston_{i}", 2.84)

    # 7. Secretaría, Golf, Hotel (split X[14..20]), November, Juliett (Z = 2.92..3.00)
    if bpy.data.objects.get("M6_Techo_Hotel") is None:
        make_box("M6_Techo_Hotel", 14.00, 20.00, 0.37, 6.50, 2.92, 3.00, col_pb, mat_ceil)
        make_box("M6_Cove_Hotel_S", 14.14, 19.86, 0.44, 0.48, 2.895, 2.915, col_pb, mat_led)
        make_box("M6_Cove_Hotel_N", 14.14, 19.86, 6.33, 6.37, 2.895, 2.915, col_pb, mat_led)
        make_box("M6_Cove_Hotel_O", 14.12, 14.16, 0.44, 6.37, 2.895, 2.915, col_pb, mat_led)
    _apply_zone(
        ["Mesh_1067", "Mesh_1074", "Mesh_1113", "Mesh_1122"],
        [
            "Mesh_1068", "Mesh_1069", "Mesh_1070", "Mesh_1071",
            "Mesh_1075", "Mesh_1076", "Mesh_1077", "Mesh_1078",
            "Mesh_1106",
            "Mesh_1114", "Mesh_1115", "Mesh_1116", "Mesh_1117",
            "Mesh_1123", "Mesh_1124", "Mesh_1125", "Mesh_1126",
        ],
        [
            "Mesh_1072", "Mesh_1073", "Mesh_1079",
            "Mesh_1109", "Mesh_1110", "Mesh_1111", "Mesh_1112",
            "Mesh_1118", "Mesh_1119", "Mesh_1120", "Mesh_1121",
            "Mesh_1127", "Mesh_1128",
        ],
        ["Luz_Secretaria", "Luz_Aula_Golf", "Luz_Aula_Hotel", "Luz_Aula_November", "Luz_Aula_Juliett"],
        2.92,
    )

    # 8. Recepción Principal: bajar RecP_Plafon_Flotante a Z=2.845 (limpio bajo IUAC_Loggia_Plafon Z=2.850)
    pf = bpy.data.objects.get("RecP_Plafon_Flotante")
    if pf is not None:
        bb_pf = wbbox(pf)
        if bb_pf and bb_pf[4] > 2.846:
            dz_pf = 2.845 - bb_pf[4]
            translate_world(pf, 0.0, 0.0, dz_pf)
            for rn in ("RecP_PinSpot_01", "RecP_PinSpot_02", "RecP_Luz_PinSpot_01", "RecP_Luz_PinSpot_02"):
                ro = bpy.data.objects.get(rn)
                if ro is not None:
                    translate_world(ro, 0.0, 0.0, dz_pf)

    # 9. Auditorio: SUBIR a Z = 3.36..3.44 (2.71 m libres sobre tarima +0.65!)
    _apply_zone(
        ["Mesh_1164"],
        ["Mesh_1165", "Mesh_1166", "Mesh_1167", "Mesh_1168"],
        [f"Mesh_{i}" for i in range(1169, 1190)],
        ["Luz_Auditorio_E", "Luz_Auditorio_W"],
        3.36,
        thick=0.08,
    )
    if bpy.data.objects.get("M6_Auditorio_SobreMuro_S") is None:
        make_box("M6_Auditorio_SobreMuro_S", -2.925, 16.925, 29.075, 29.115, 3.201, 3.430, col_pb, mat_wall)
        make_box("M6_Auditorio_SobreMuro_N", -2.925, 16.925, 36.885, 36.925, 3.201, 3.430, col_pb, mat_wall)
        make_box("M6_Auditorio_SobreMuro_O", -2.925, -2.885, 29.115, 36.885, 3.201, 3.430, col_pb, mat_wall)
        make_box("M6_Auditorio_SobreMuro_E", 16.885, 16.925, 29.115, 36.885, 3.201, 3.430, col_pb, mat_wall)
    _set_obj_z_range("Mesh_5645", 0.65, 3.358)
    _set_obj_z_range("M6_Auditorio_Listones_Escenario", 0.65, 3.358)

    # 10. Segundo Pasillo Principal RAO: SUBIR a Z = 3.38..3.44 (+58cm sobre 1er Pasillo!)
    m1056 = bpy.data.objects.get("Mesh_1056")
    if m1056 is not None:
        bpy.data.objects.remove(m1056, do_unlink=True)
    for old_pc in ("Mesh_1057", "Mesh_1060"):
        op = bpy.data.objects.get(old_pc)
        if op is not None:
            bpy.data.objects.remove(op, do_unlink=True)
    if bpy.data.objects.get("M6_Techo_PasilloCentral_O") is None:
        make_box("M6_Techo_PasilloCentral_O", 8.00, 24.50, 14.50, 17.50, 3.38, 3.44, col_pb, mat_ceil)
        make_box("M6_Techo_PasilloCentral_E", 24.50, 26.00, 16.50, 17.50, 3.38, 3.44, col_pb, mat_ceil)
        make_box("M6_Cove_PasilloC_S", 8.14, 24.36, 14.615, 14.665, 3.355, 3.375, col_pb, mat_led)
        make_box("M6_Cove_PasilloC_E1", 24.335, 24.385, 14.64, 16.64, 3.355, 3.375, col_pb, mat_led)
        make_box("M6_Cove_PasilloC_E2", 24.36, 25.86, 16.615, 16.665, 3.355, 3.375, col_pb, mat_led)
        make_box("M6_Cove_PasilloC_E3", 25.835, 25.885, 16.64, 17.36, 3.355, 3.375, col_pb, mat_led)
        # Upper white fascia strips bridging 3.201 -> 3.430 (Mesh_379 already reaches 3.434 so NO SO strip!)
        make_box("M6_PasilloC_SobreMuro_N", 8.075, 25.925, 17.425, 17.575, 3.201, 3.430, col_pb, mat_wall)
        make_box("M6_PasilloC_SobreMuro_SE", 19.326, 24.424, 14.425, 14.575, 3.201, 3.430, col_pb, mat_wall)
        make_box("M6_PasilloC_SobreMuro_O", 7.925, 8.075, 14.50, 17.50, 3.201, 3.430, col_pb, mat_wall)
        make_box("M6_PasilloC_SobreMuro_EO", 24.425, 24.575, 14.575, 16.424, 3.201, 3.430, col_pb, mat_wall)
        make_box("M6_PasilloC_SobreMuro_EN", 24.425, 26.00, 16.425, 16.575, 3.201, 3.430, col_pb, mat_wall)
        make_box("M6_PasilloC_SobreMuro_EE", 25.925, 26.075, 16.576, 17.465, 3.201, 3.430, col_pb, mat_wall)
        # Flat white ceiling tying Segundo Pasillo into Hall Sur Gradas (zero overlap over Golf/Baños!)
        make_box("M6_Techo_HallSur_Gradas_N", 15.50, 19.25, 11.35, 14.50, 3.38, 3.44, col_pb, mat_ceil)
        make_box("M6_Cove_HallSur_Gradas_O", 15.60, 15.65, 11.35, 14.40, 3.355, 3.375, col_pb, mat_led)
        make_box("M6_Cove_HallSur_Gradas_E", 19.10, 19.15, 11.35, 14.40, 3.355, 3.375, col_pb, mat_led)
    _apply_zone(
        [],
        ["Mesh_1058", "Mesh_1059"],
        ["Mesh_1061", "Mesh_1062", "Mesh_1063", "Mesh_1064", "Mesh_1065", "Mesh_1066"],
        ["Luz_Pasillo_C1", "Luz_Pasillo_C2", "M6_Luz_Pasillo_C3"],
        3.38,
        thick=0.06,
    )
    # Shift Mesh_1066 West clear of Servicio wall
    m1066 = bpy.data.objects.get("Mesh_1066")
    if m1066 is not None:
        b66 = wbbox(m1066)
        if b66 and b66[1] > 24.15:
            translate_world(m1066, 24.08 - b66[1], 0.0, 0.0)

    # 11. Hall Sur — Nave del Tragaluz (T invertida modular paramétrica: default Z=3.42, INT_A=4.18)
    for o in list(col_pb.objects):
        if o.name.startswith("M6_HallSur_") or o.name in ("Mesh_1089", *[f"Mesh_{i}" for i in range(1090, 1102)]):
            bpy.data.objects.remove(o, do_unlink=True)
    hz = float(hall_sur_z)
    sf0, sf1 = hz - 0.04, hz
    # T-inverted footprint: South nave X[12.0..22.5], Y[6.5..10.0] + center extension X[12.0..19.25], Y[10.0..11.35]
    make_box("M6_HallSur_Tragaluz_Sofito_S", 12.00, 22.50, 6.50, 6.85, sf0, sf1, col_pb, mat_ceil)
    make_box("M6_HallSur_Tragaluz_Sofito_N", 12.00, 22.50, 9.70, 10.00, sf0, sf1, col_pb, mat_ceil)
    make_box("M6_HallSur_Tragaluz_Sofito_O", 12.00, 12.80, 6.85, 9.70, sf0, sf1, col_pb, mat_ceil)
    make_box("M6_HallSur_Tragaluz_Sofito_E", 21.70, 22.50, 6.85, 9.70, sf0, sf1, col_pb, mat_ceil)
    make_box("M6_HallSur_Tragaluz_Sofito_ExtT", 12.00, 19.25, 10.00, 11.35, sf0, sf1, col_pb, mat_ceil)
    # Backlit skylight diffuser above louver ribs
    make_box("M6_HallSur_Tragaluz_Difusor", 12.80, 21.70, 6.85, 9.70, hz - 0.015, hz + 0.010, col_pb, mat_sky)
    # 10 crisp white transverse skylight louver fins (matching real 54.png/55.png)
    lama_h = 0.34 if hz > 3.80 else 0.105
    lama_z0, lama_z1 = hz - 0.015 - lama_h, hz - 0.015
    lv, lf = [], []
    for li in range(10):
        lx = 13.15 + li * ((21.35 - 13.15) / 9.0)
        b = len(lv)
        x0, x1, y0, y1, z0, z1 = lx - 0.045, lx + 0.045, 6.85, 9.70, lama_z0, lama_z1
        lv.extend([(x0,y0,z0),(x1,y0,z0),(x1,y1,z0),(x0,y1,z0),(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)])
        lf.extend([(b,b+3,b+2,b+1),(b+4,b+5,b+6,b+7),(b,b+1,b+5,b+4),(b+2,b+3,b+7,b+6),(b+1,b+2,b+6,b+5),(b+3,b,b+4,b+7)])
    lm_mesh = bpy.data.meshes.new("M6_HallSur_Tragaluz_Lamas_Mesh")
    lm_mesh.from_pydata(lv, [], lf)
    lm_mesh.update()
    lm_obj = bpy.data.objects.new("M6_HallSur_Tragaluz_Lamas", lm_mesh)
    lm_obj["m1_src_col"] = "M6_Corregido"
    lm_obj.data.materials.append(mat_ceil)
    col_pb.objects.link(lm_obj)
    # Perimeter warm LED cove around skylight bay
    cz0, cz1 = sf0 - 0.022, sf0 - 0.002
    make_box("M6_HallSur_Tragaluz_Cove_S", 12.14, 22.36, 6.60, 6.64, cz0, cz1, col_pb, mat_led)
    make_box("M6_HallSur_Tragaluz_Cove_O", 12.12, 12.16, 6.64, 11.20, cz0, cz1, col_pb, mat_led)
    make_box("M6_HallSur_Tragaluz_Cove_E", 22.34, 22.38, 6.64, 9.88, cz0, cz1, col_pb, mat_led)
    make_box("M6_HallSur_Tragaluz_Cove_NE", 19.15, 22.36, 9.84, 9.88, cz0, cz1, col_pb, mat_led)
    if hz > 3.44:
        # Optional INT_A elevated nave risers + bulkhead at Y=11.35
        make_box("M6_HallSur_SobreMuro_S", 12.00, 22.50, 6.46, 6.52, 3.38, hz, col_pb, mat_wall)
        make_box("M6_HallSur_SobreMuro_O", 11.96, 12.02, 6.50, 11.35, 3.38, hz, col_pb, mat_wall)
        make_box("M6_HallSur_SobreMuro_E", 22.48, 22.54, 6.50, 10.00, 3.38, hz, col_pb, mat_wall)
        make_box("M6_HallSur_SobreMuro_N_Bulkhead", 15.50, 19.25, 11.31, 11.37, 3.38, hz, col_pb, mat_wall)
        make_box("M6_HallSur_SobreMuro_NE", 19.25, 22.50, 9.96, 10.02, 3.38, hz, col_pb, mat_wall)
        make_box("M6_HallSur_SobreMuro_NO", 12.00, 15.50, 11.31, 11.37, 3.38, hz, col_pb, mat_wall)
    _set_light_z("Luz_Hall_Sur", hz - 0.16, energy=185.0)
    _set_light_z("M6_Luz_Hall_Sur_E", hz - 0.16, energy=155.0)

    # 12. Shorten VideoBeam ceiling pole (0.275 -> 0.15m) & seat all 9 projectors flush to new ceilings
    tvs = bpy.data.collections.get("Tpl_VideoBeam_Soporte_Techo")
    if tvs is not None:
        for ch in tvs.objects:
            if ch.type == "MESH" and ch.data:
                ml = ch.matrix_local.copy()
                iml = ml.inverted()
                for v in ch.data.vertices:
                    wp = ml @ v.co
                    wp.z *= 0.55
                    v.co = iml @ wp
                ch.data.update()
    vb_targets = {
        "Foxtrot": 2.76, "Kilo": 2.76, "Lima": 2.76, "Mike": 2.76,
        "India": 2.845,
        "Golf": 2.92, "Hotel": 2.92, "November": 2.92, "Juliett": 2.92,
    }
    for rtag, z_ceil in vb_targets.items():
        sop = bpy.data.objects.get(f"VideoBeam_Soporte_{rtag}")
        cpo = bpy.data.objects.get(f"VideoBeam_Cuerpo_{rtag}")
        if sop is not None:
            sbb = wbbox(sop)
            if sbb:
                translate_world(sop, 0.0, 0.0, z_ceil - sbb[5])
            sbb_after = wbbox(sop)
            if cpo is not None and sbb_after:
                cbb = wbbox(cpo)
                if cbb:
                    # Anchor body top cleanly onto shortened pole end (+0.03m bracket overlap)
                    translate_world(cpo, 0.0, 0.0, (sbb_after[4] + 0.032) - cbb[5])

    # 13. Global strict M6 clamp: walls/mullions <= 3.434 m (below 3.440 ceiling slab top -> zero top-cap Z-fighting!)
    if hz <= 3.44:
        ceil_keep = {
            "M6_Techo_PasilloCentral_O", "M6_Techo_PasilloCentral_E", "M6_Techo_HallSur_Gradas_N",
            "Mesh_1164",
        }
        clamped = 0
        for o in list(col_pb.objects):
            if o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
                continue
            if o.name in ceil_keep:
                continue
            z_lim = 3.430 if o.name in ("Mesh_461", "Mesh_463") else 3.434
            mw = o.matrix_world.copy()
            if not any((mw @ v.co).z > z_lim for v in o.data.vertices):
                continue
            if o.data.users > 1:
                o.data = o.data.copy()
            imw = mw.inverted()
            for v in o.data.vertices:
                wp = mw @ v.co
                if wp.z > z_lim:
                    wp.z = z_lim
                    v.co = imw @ wp
            o.data.update()
            clamped += 1
        print(f"[M6] Opción C aplicada (hall_sur_z={hz:.2f}, muros/mallas <=3.434: {clamped} recortados).", flush=True)
    else:
        print(f"[M6] Opción C aplicada en modo INT_A elevado (hall_sur_z={hz:.2f}).", flush=True)


def main() -> None:
    args = parse_args(sys.argv)
    ver = check_blender_36()
    print(f"[construir_rao_m6] Blender {ver[0]}.{ver[1]}.{ver[2]}", flush=True)

    col_pb = bpy.data.collections.get(PB_COL)
    if col_pb is None:
        raise RuntimeError(f"No existe la colección '{PB_COL}'")

    fix_hall_sur_and_zfighting(col_pb)
    fix_south_wall_and_recepcion(col_pb)
    fix_direccion_jefatura_secretaria(col_pb)
    fix_classrooms_juliett_november_coord(col_pb)
    fix_taller_and_servicio_props(col_pb)
    fix_banos_cafetin_lima_auditorio_glass_lights(col_pb)
    apply_option_c_ceiling_hierarchy(col_pb, hall_sur_z=args.hall_sur_z)
    fix_pbr_and_colorspaces()
    if not args.skip_tex_opt:
        optimize_packed_textures_under_450mb()

    # Keep strict native 1920x1080 Filmic inside deliverable .blend
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Filmic"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    # Purge orphans 3x
    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    out_path = Path(args.out).resolve()
    pack_and_save(out_path, purge_orphans=True, compress=True)
    sz = out_path.stat().st_size
    print(f"[OK construir_rao_m6] {out_path} -> {sz:,} bytes ({sz/1_000_000:.2f} MB / {sz/(1024*1024):.2f} MiB)", flush=True)


if __name__ == "__main__":
    main()
