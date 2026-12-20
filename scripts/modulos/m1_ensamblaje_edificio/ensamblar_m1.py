"""
scripts/modulos/m1_ensamblaje_edificio/ensamblar_m1.py

Ensamblaje integral headless del Edificio IUAC (Módulo M1) dentro de una copia de
`escenas/escena_fachada_360.blend` usando estrictamente Blender 3.6.23 LTS.

Integra y reconcilia:
  1. Limpieza de `07_Respaldo_Interior_Temporal` (elimina 14 `Tmp_TWR_*` para M2,
     oculta `Tmp_Respaldo_*` y fondos ciegos en PA).
  2. Tallado geométrico exacto de cavidades PA-1..PA-6 + Piso 2 Baño en las masas
     exteriores de `escena_fachada_360.blend`.
  3. Planta Baja Ala Este (`escena_ala_este_planta_baja.blend`) con recorte Vano 0,
     desplazamiento de Recepción Principal (+3.55 m), ajuste frente Sur Loggia/Aula,
     retranqueo Este Juliett (-0.82 m) y limpieza de imágenes rotas.
  4. Planta Alta (`planta_alta_colab.blend`) mapeada ala por ala en las 7 cavidades
     PA-1, PA-2, PA-3, PA-4, PA-5A, PA-5B y PA-6 manteniendo escala 1:1 en mobiliario.
  5. Completado de Piso 2 (`INT-7`: Zona 6 Baño P2, Zona 8 Sala APP y Zona 9 Mirador)
     estrictamente por debajo de Z = 11.40 m.
  6. Umbrales, sellos de transición y 10 cámaras QA en `M1_Empalmes_y_Huecos`.
  7. Aserciones duras geométricas/TWR/empaquetado y guardado final con `pack_and_save()`.

Uso:
    blender --factory-startup -b --python-exit-code 1 \
      --python scripts/modulos/m1_ensamblaje_edificio/ensamblar_m1.py
"""
from __future__ import annotations

import array
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import (  # noqa: E402
    PROJECT_ROOT,
    check_blender_36,
    get_bsdf,
    make_col,
    module_paths,
    pack_and_save,
)

TWR_INTERIOR_BOX = (-5.03, -1.07, 28.37, 32.28, 13.18, 15.88)
STATS_OUT_DEFAULT = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "9d884f76-d1cc-42ea-a9fd-c208889b3b45/scratch/m1_assembly_stats.json"
)

# ---------------------------------------------------------------------------
# Utilidades BBox y Materiales PBR (Blender 3.6 LTS estricto)
# ---------------------------------------------------------------------------


def world_bbox(obj: bpy.types.Object) -> list[float] | None:
    if obj.type == "MESH":
        if not obj.data or len(obj.data.vertices) == 0:
            return None
        pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        return [
            min(p.x for p in pts),
            max(p.x for p in pts),
            min(p.y for p in pts),
            max(p.y for p in pts),
            min(p.z for p in pts),
            max(p.z for p in pts),
        ]
    if obj.type == "EMPTY" and obj.instance_collection:
        bb = None
        for co in obj.instance_collection.objects:
            if co.type == "MESH" and co.data and len(co.data.vertices) > 0:
                m = obj.matrix_world @ co.matrix_world
                pts = [m @ Vector(c) for c in co.bound_box]
                sub = [
                    min(p.x for p in pts),
                    max(p.x for p in pts),
                    min(p.y for p in pts),
                    max(p.y for p in pts),
                    min(p.z for p in pts),
                    max(p.z for p in pts),
                ]
                if bb is None:
                    bb = sub
                else:
                    bb = [
                        min(bb[0], sub[0]),
                        max(bb[1], sub[1]),
                        min(bb[2], sub[2]),
                        max(bb[3], sub[3]),
                        min(bb[4], sub[4]),
                        max(bb[5], sub[5]),
                    ]
        if bb is not None:
            return bb
    p = obj.matrix_world.translation
    return [p.x, p.x, p.y, p.y, p.z, p.z]


def mesh_world_vert_bbox(obj: bpy.types.Object) -> list[float] | None:
    if obj.type != "MESH" or not obj.data or len(obj.data.vertices) == 0:
        return None
    mw = obj.matrix_world
    xs, ys, zs = [], [], []
    for v in obj.data.vertices:
        p = mw @ v.co
        xs.append(p.x)
        ys.append(p.y)
        zs.append(p.z)
    return [min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)]


def bbox_intersects(a: list[float] | tuple[float, ...], b: list[float] | tuple[float, ...], eps: float = 1e-4) -> bool:
    return (
        a[1] > b[0] + eps
        and a[0] < b[1] - eps
        and a[3] > b[2] + eps
        and a[2] < b[3] - eps
        and a[5] > b[4] + eps
        and a[4] < b[5] - eps
    )


def ensure_unique_mesh(obj: bpy.types.Object) -> None:
    if obj.type == "MESH" and obj.data is not None and obj.data.users > 1:
        obj.data = obj.data.copy()


def set_bsdf_input(bsdf: bpy.types.Node, names: tuple[str, ...], value: Any) -> None:
    for n in names:
        sock = bsdf.inputs.get(n)
        if sock is not None:
            sock.default_value = value
            return


def make_pbr_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.5,
    metallic: float = 0.0,
    specular: float = 0.5,
    transmission: float = 0.0,
    ior: float = 1.45,
    alpha: float = 1.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = get_bsdf(mat)
    set_bsdf_input(bsdf, ("Base Color",), color)
    set_bsdf_input(bsdf, ("Roughness",), roughness)
    set_bsdf_input(bsdf, ("Metallic",), metallic)
    set_bsdf_input(bsdf, ("Specular", "Specular IOR Level"), specular)
    set_bsdf_input(bsdf, ("Transmission", "Transmission Weight"), transmission)
    set_bsdf_input(bsdf, ("IOR",), ior)
    set_bsdf_input(bsdf, ("Alpha",), alpha)
    if emission is not None and emission_strength > 0.0:
        set_bsdf_input(bsdf, ("Emission", "Emission Color"), emission)
        set_bsdf_input(bsdf, ("Emission Strength",), emission_strength)
    return mat


def get_or_reuse_mat(preferred: str, fallback_fn) -> bpy.types.Material:
    mat = bpy.data.materials.get(preferred)
    if mat is not None:
        return mat
    return fallback_fn()


def add_box_mesh(
    col: bpy.types.Collection,
    name: str,
    bounds: tuple[float, float, float, float, float, float],
    mat: bpy.types.Material,
    rot_z: float = 0.0,
    pivot_xy: tuple[float, float] | None = None,
) -> bpy.types.Object:
    x0, x1, y0, y1, z0, z1 = bounds
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    uv_layer = bm.loops.layers.uv.verify()
    dx, dy, dz = max(x1 - x0, 1e-4), max(y1 - y0, 1e-4), max(z1 - z0, 1e-4)
    for v in bm.verts:
        v.co.x *= dx
        v.co.y *= dy
        v.co.z *= dz
    if rot_z != 0.0 and pivot_xy is not None:
        # Build geometry relative to pivot, place object at pivot with rotation
        px, py = pivot_xy
        ox, oy, oz = cx - px, cy - py, cz
        for v in bm.verts:
            v.co.x += ox
            v.co.y += oy
            v.co.z += oz
        loc = (px, py, 0.0)
    else:
        loc = (cx, cy, cz)
    bm.normal_update()
    for f in bm.faces:
        f.material_index = 0
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x, co.y)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y, co.z)
            else:
                loop[uv_layer].uv = (co.x, co.z)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    if rot_z != 0.0:
        obj.rotation_euler = (0.0, 0.0, rot_z)
    col.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# Tallado exacto de cuboides y booleana para PA_Bloque_Curvo_Oeste
# ---------------------------------------------------------------------------


def _island_box_data(bm_island_verts: list[bmesh.types.BMVert], mw: Matrix) -> tuple[list[float], dict[str, int]]:
    pts = [mw @ v.co for v in bm_island_verts]
    bb = [
        min(p.x for p in pts),
        max(p.x for p in pts),
        min(p.y for p in pts),
        max(p.y for p in pts),
        min(p.z for p in pts),
        max(p.z for p in pts),
    ]
    faces = {f for v in bm_island_verts for f in v.link_faces}
    dir_mats: dict[str, int] = {}
    all_mats = []
    n_rot = mw.to_3x3().normalized()
    for f in faces:
        all_mats.append(f.material_index)
        wn = (n_rot @ f.normal).normalized()
        best = max(
            [("-X", -wn.x), ("+X", wn.x), ("-Y", -wn.y), ("+Y", wn.y), ("-Z", -wn.z), ("+Z", wn.z)],
            key=lambda kv: kv[1],
        )[0]
        dir_mats[best] = f.material_index
    side_mat = dir_mats.get("-Y", dir_mats.get("+X", dir_mats.get("-X", dir_mats.get("+Y", all_mats[0] if all_mats else 0))))
    dir_mats.setdefault("-X", side_mat)
    dir_mats.setdefault("+X", side_mat)
    dir_mats.setdefault("-Y", side_mat)
    dir_mats.setdefault("+Y", side_mat)
    dir_mats.setdefault("-Z", side_mat)
    dir_mats.setdefault("+Z", dir_mats.get("+Z", side_mat))
    dir_mats["_side"] = side_mat
    return bb, dir_mats


def _emit_box_to_bmesh(
    bm: bmesh.types.BMesh,
    inv_mw: Matrix,
    uv_layer: Any,
    bb: tuple[float, float, float, float, float, float],
    dir_mats: dict[str, int],
    orig_top_z: float,
) -> None:
    x0, x1, y0, y1, z0, z1 = bb
    if x1 - x0 < 1e-4 or y1 - y0 < 1e-4 or z1 - z0 < 1e-4:
        return
    corners = [
        (x0, y0, z0),
        (x1, y0, z0),
        (x1, y1, z0),
        (x0, y1, z0),
        (x0, y0, z1),
        (x1, y0, z1),
        (x1, y1, z1),
        (x0, y1, z1),
    ]
    vs = [bm.verts.new(inv_mw @ Vector(c)) for c in corners]
    top_mat = dir_mats["+Z"] if abs(z1 - orig_top_z) < 2e-3 else dir_mats["_side"]
    face_specs = [
        ((0, 3, 2, 1), dir_mats["-Z"], "Z"),
        ((4, 5, 6, 7), top_mat, "Z"),
        ((0, 1, 5, 4), dir_mats["-Y"], "Y"),
        ((2, 3, 7, 6), dir_mats["+Y"], "Y"),
        ((0, 4, 7, 3), dir_mats["-X"], "X"),
        ((1, 2, 6, 5), dir_mats["+X"], "X"),
    ]
    for idxs, mat_idx, axis in face_specs:
        f = bm.faces.new([vs[i] for i in idxs])
        f.material_index = mat_idx
        for loop in f.loops:
            p = Vector(corners[idxs[list(f.verts).index(loop.vert)]]) if False else (inv_mw.inverted() @ loop.vert.co)
            if axis == "Z":
                loop[uv_layer].uv = (p.x, p.y)
            elif axis == "X":
                loop[uv_layer].uv = (p.y, p.z)
            else:
                loop[uv_layer].uv = (p.x, p.z)


def carve_box_from_mesh(obj: bpy.types.Object, cut_box: tuple[float, float, float, float, float, float]) -> int:
    """Resta un paralelepípedo `cut_box` de las islas cuboides alineadas a ejes de `obj`."""
    ensure_unique_mesh(obj)
    mw = obj.matrix_world.copy()
    inv_mw = mw.inverted()

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    visited: set[int] = set()
    islands: list[list[bmesh.types.BMVert]] = []
    for v in bm.verts:
        if v.index in visited:
            continue
        q = [v]
        comp: list[bmesh.types.BMVert] = []
        visited.add(v.index)
        while q:
            cur = q.pop()
            comp.append(cur)
            for e in cur.link_edges:
                nb = e.other_vert(cur)
                if nb.index not in visited:
                    visited.add(nb.index)
                    q.append(nb)
        islands.append(comp)

    out_bm = bmesh.new()
    uv_layer = out_bm.loops.layers.uv.verify()
    cx0, cx1, cy0, cy1, cz0, cz1 = cut_box
    carved_count = 0

    for comp in islands:
        bb, dir_mats = _island_box_data(comp, mw)
        x0, x1, y0, y1, z0, z1 = bb
        faces = {f for v in comp for f in v.link_faces}
        is_cuboid = len(comp) == 8 and len(faces) == 6
        overlaps = (
            min(x1, cx1) - max(x0, cx0) > 1e-4
            and min(y1, cy1) - max(y0, cy0) > 1e-4
            and min(z1, cz1) - max(z0, cz0) > 1e-4
        )
        if not overlaps:
            # Copy exact island faces
            vmap: dict[int, bmesh.types.BMVert] = {}
            orig_uv = bm.loops.layers.uv.active
            for v in comp:
                vmap[v.index] = out_bm.verts.new(v.co)
            for f in faces:
                nf = out_bm.faces.new([vmap[v.index] for v in f.verts])
                nf.material_index = f.material_index
                if orig_uv is not None:
                    for l_old, l_new in zip(f.loops, nf.loops):
                        l_new[uv_layer].uv = l_old[orig_uv].uv
            continue

        if not is_cuboid:
            raise RuntimeError(
                f"La isla solapada en {obj.name} no es cuboide simple (verts={len(comp)}, faces={len(faces)}, bb={bb})"
            )

        carved_count += 1
        kx0, kx1 = max(x0, cx0), min(x1, cx1)
        ky0, ky1 = max(y0, cy0), min(y1, cy1)
        kz0, kz1 = max(z0, cz0), min(z1, cz1)
        sub_boxes = [
            (x0, kx0, y0, y1, z0, z1),
            (kx1, x1, y0, y1, z0, z1),
            (kx0, kx1, y0, ky0, z0, z1),
            (kx0, kx1, ky1, y1, z0, z1),
            (kx0, kx1, ky0, ky1, z0, kz0),
            (kx0, kx1, ky0, ky1, kz1, z1),
        ]
        for sb in sub_boxes:
            _emit_box_to_bmesh(out_bm, inv_mw, uv_layer, sb, dir_mats, z1)

    bm.free()
    out_bm.normal_update()
    bmesh.ops.recalc_face_normals(out_bm, faces=out_bm.faces)
    out_bm.to_mesh(obj.data)
    out_bm.free()
    obj.data.update()
    return carved_count


def carve_bool_exact(
    obj: bpy.types.Object,
    cut_boxes: list[tuple[float, float, float, float, float, float]],
    col_tmp: bpy.types.Collection,
    prefix: str,
) -> list[float]:
    ensure_unique_mesh(obj)
    mat_wall = obj.data.materials[1] if len(obj.data.materials) > 1 else (obj.data.materials[0] if obj.data.materials else None)
    for idx_c, cut_box in enumerate(cut_boxes, start=1):
        cutter = add_box_mesh(col_tmp, f"_M1_Temp_{prefix}_Cutter_{idx_c}", cut_box, mat_wall)
        bpy.context.view_layer.update()

        mod = obj.modifiers.new(name=f"M1_Bool_{prefix}_{idx_c}", type="BOOLEAN")
        mod.operation = "DIFFERENCE"
        mod.solver = "EXACT"
        mod.object = cutter

        depsgraph = bpy.context.evaluated_depsgraph_get()
        eval_obj = obj.evaluated_get(depsgraph)
        new_mesh = bpy.data.meshes.new_from_object(eval_obj, preserve_all_data_layers=True, depsgraph=depsgraph)
        old_mesh = obj.data
        obj.modifiers.remove(mod)
        obj.data = new_mesh
        bpy.data.meshes.remove(old_mesh, do_unlink=True)
        cutter_mesh = cutter.data
        bpy.data.objects.remove(cutter, do_unlink=True)
        if cutter_mesh is not None and cutter_mesh.users == 0:
            bpy.data.meshes.remove(cutter_mesh, do_unlink=True)

    bb = mesh_world_vert_bbox(obj)
    assert bb is not None, f"Malla vacía tras booleana exacta en {obj.name}"
    return bb


def carve_curved_pa2_block(col_tmp: bpy.types.Collection) -> list[float]:
    obj = bpy.data.objects["PA_Bloque_Curvo_Oeste"]
    cut_boxes = [
        # Jefatura cavity & East doorway
        (-26.28, -23.34, 4.01, 6.15, 4.46, 6.85),
        (-23.50, -23.22, 4.19, 5.06, 4.46, 6.54),
        # Baño cavity, West high window recess & East doorway + transom
        (-25.98, -23.34, 2.05, 4.09, 4.46, 7.47),
        (-26.14, -25.94, 2.56, 3.98, 6.18, 6.96),
        (-23.50, -23.22, 2.27, 3.09, 4.46, 7.14),
    ]
    bb = carve_bool_exact(obj, cut_boxes, col_tmp, "PA2")
    assert (
        bb[0] >= -27.205
        and bb[1] <= -23.345
        and bb[2] >= 1.845
        and bb[3] <= 6.205
        and bb[4] >= 4.445
        and bb[5] <= 7.655
    ), f"PA_Bloque_Curvo_Oeste deformado tras booleana: {bb}"
    return bb


# ---------------------------------------------------------------------------
# Importación limpia de colecciones activas desde .blend fuente
# ---------------------------------------------------------------------------


def _collect_active_layer_collections(lc: bpy.types.LayerCollection, out: list[bpy.types.Collection]) -> None:
    if not lc.exclude and not lc.hide_viewport:
        out.append(lc.collection)
        for ch in lc.children:
            _collect_active_layer_collections(ch, out)


def load_active_objects_from_scene(
    blend_path: Path,
    excluded_collection_names: set[str] | None = None,
) -> tuple[bpy.types.Scene, list[bpy.types.Object], dict[bpy.types.Object, str]]:
    excluded_collection_names = excluded_collection_names or set()
    with bpy.data.libraries.load(str(blend_path), link=False) as (data_from, data_to):
        assert len(data_from.scenes) >= 1, f"No hay escenas en {blend_path}"
        data_to.scenes = [data_from.scenes[0]]
    tmp_scene = data_to.scenes[0]

    active_cols: list[bpy.types.Collection] = []
    _collect_active_layer_collections(tmp_scene.view_layers[0].layer_collection, active_cols)

    ordered_objs: list[bpy.types.Object] = []
    obj_col_map: dict[bpy.types.Object, str] = {}
    for col in active_cols:
        if col.name in excluded_collection_names:
            continue
        if "_Tpl_" in col.name or col.name.endswith("_Templates"):
            continue
        for obj in col.objects:
            if obj not in obj_col_map:
                obj_col_map[obj] = col.name
                ordered_objs.append(obj)
            elif obj_col_map[obj] == "Scene Collection":
                obj_col_map[obj] = col.name
    return tmp_scene, ordered_objs, obj_col_map


def collect_hierarchy_ids(roots: list[bpy.types.Object]) -> set[bpy.types.Object]:
    result: set[bpy.types.Object] = set(roots)
    frontier = list(roots)
    while frontier:
        cur = frontier.pop()
        for ch in cur.children:
            if ch not in result:
                result.add(ch)
                frontier.append(ch)
    return result


# ---------------------------------------------------------------------------
# Transformaciones de vértices en espacio mundo
# ---------------------------------------------------------------------------


def transform_mesh_vertices_world(
    obj: bpy.types.Object,
    fn,
    delete_face_pred=None,
) -> bool:
    if obj.type != "MESH" or not obj.data or len(obj.data.vertices) == 0:
        return False
    ensure_unique_mesh(obj)
    mw = obj.matrix_world.copy()
    inv_mw = mw.inverted()
    changed = False

    if delete_face_pred is not None:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        to_del = []
        for f in bm.faces:
            fc = mw @ f.calc_center_median()
            if delete_face_pred(fc):
                to_del.append(f)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            loose_verts = [v for v in bm.verts if len(v.link_faces) == 0]
            if loose_verts:
                bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
            bm.normal_update()
            bm.to_mesh(obj.data)
            changed = True
        bm.free()

    verts = obj.data.vertices
    if len(verts) == 0:
        obj.data.update()
        return True

    for v in verts:
        wp = mw @ v.co
        nx, ny, nz = fn(wp.x, wp.y, wp.z)
        if abs(nx - wp.x) > 1e-6 or abs(ny - wp.y) > 1e-6 or abs(nz - wp.z) > 1e-6:
            v.co = inv_mw @ Vector((nx, ny, nz))
            changed = True

    if changed:
        obj.data.update()
    return changed


def clean_missing_images() -> list[str]:
    removed: list[str] = []
    missing_imgs = {
        img for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and not Path(bpy.path.abspath(img.filepath)).exists()
    }
    if not missing_imgs:
        return removed
    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        nt = mat.node_tree
        for node in list(nt.nodes):
            if node.type == "TEX_IMAGE" and node.image in missing_imgs:
                for link in list(nt.links):
                    if link.from_node == node:
                        nt.links.remove(link)
                node.image = None
    for img in list(missing_imgs):
        removed.append(img.name)
        bpy.data.images.remove(img, do_unlink=True)
    return removed


def deduplicate_identical_packed_images() -> dict[str, Any]:
    """
    Deduplica datablocks de imágenes empaquetadas idénticas byte-a-byte (mismo SHA-256
    y mismo colorspace) sin redimensionar, recomprimir ni degradar ningún píxel ni material.
    """
    groups: dict[tuple[str, str], list[bpy.types.Image]] = defaultdict(list)
    for img in bpy.data.images:
        if img.source != "FILE" or img.packed_file is None:
            continue
        data_bytes = bytes(img.packed_file.data)
        if not data_bytes:
            continue
        digest = hashlib.sha256(data_bytes).hexdigest()
        cs = img.colorspace_settings.name if img.colorspace_settings else ""
        groups[(digest, cs)].append(img)

    removed_names: list[str] = []
    saved_bytes = 0
    def _remap_image_trees(old_img: bpy.types.Image, new_img: bpy.types.Image) -> None:
        for mat in bpy.data.materials:
            if mat.use_nodes and mat.node_tree:
                for node in mat.node_tree.nodes:
                    if node.type == "TEX_IMAGE" and node.image == old_img:
                        node.image = new_img
        for ng in bpy.data.node_groups:
            for node in ng.nodes:
                if node.type == "TEX_IMAGE" and node.image == old_img:
                    node.image = new_img
        for tex in bpy.data.textures:
            if getattr(tex, "image", None) == old_img:
                tex.image = new_img

    for _key, imgs in groups.items():
        if len(imgs) <= 1:
            continue
        imgs_sorted = sorted(imgs, key=lambda im: (1 if len(im.name) > 4 and im.name[-4:].startswith(".") and im.name[-3:].isdigit() else 0, len(im.name), im.name))
        canon = imgs_sorted[0]
        for dup in imgs_sorted[1:]:
            dup_bytes = len(dup.packed_file.data) if dup.packed_file is not None else 0
            _remap_image_trees(dup, canon)
            dup.use_fake_user = False
            dup.user_remap(canon)
            if dup.users == 0:
                saved_bytes += dup_bytes
                removed_names.append(dup.name)
                bpy.data.images.remove(dup, do_unlink=True)

    return {
        "dedup_removed_images": len(removed_names),
        "dedup_saved_mb": round(saved_bytes / (1024 * 1024), 2),
        "sample_removed": removed_names[:15],
    }


def _wire_instancer_paint_attr(mat: bpy.types.Material | None, attr_name: str = "m1_paint_color") -> bool:
    """Conecta un ShaderNodeAttribute(INSTANCER) al Base Color del BSDF Principled."""
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    bsdf = get_bsdf(mat)
    if bsdf is None:
        return False
    nt = mat.node_tree
    base_sock = bsdf.inputs[0]
    for lk in list(nt.links):
        if lk.to_node == bsdf and lk.to_socket == base_sock:
            nt.links.remove(lk)
    attr_node = nt.nodes.get("M1_Instancer_Paint")
    if attr_node is None or attr_node.type != "ATTRIBUTE":
        attr_node = nt.nodes.new("ShaderNodeAttribute")
        attr_node.name = "M1_Instancer_Paint"
    attr_node.attribute_type = "INSTANCER"
    attr_node.attribute_name = attr_name
    nt.links.new(attr_node.outputs["Color"], base_sock)
    return True


def _clean_invalid_drivers_on_id(id_block: Any) -> int:
    """Elimina drivers rotos heredados (ej. Disney Material) sin tocar animación válida."""
    removed = 0
    ad = getattr(id_block, "animation_data", None)
    if ad is not None and ad.drivers:
        for fcu in list(ad.drivers):
            dp = fcu.data_path or ""
            drv_invalid = fcu.driver is not None and not getattr(fcu.driver, "is_valid", True)
            if "Disney Material" in dp or not getattr(fcu, "is_valid", True) or drv_invalid:
                ad.drivers.remove(fcu)
                removed += 1
    nt = getattr(id_block, "node_tree", None)
    if nt is not None:
        removed += _clean_invalid_drivers_on_id(nt)
    return removed


def optimize_scene_memory_lossless(stats: dict[str, Any]) -> None:
    """
    Optimiza RAM y tamaño de escena 100% sin pérdida:
      - Consolida variantes de color de sedanes/SUV mediante ShaderNodeAttribute(INSTANCER)
      - Unifica colecciones plantilla .001 duplicadas entre PB y PA
      - Comparte datablocks Mesh idénticos (misma topología, UVs y materiales, sin modificadores)
      - Ajusta solo SUBSURF.levels = 0 en viewport preservando SUBSURF.render_levels intactos
      - Limpia drivers inválidos (Disney Material) y habilita Auto Smooth requerido por modificadores
      - Empaqueta imágenes válidas y ejecuta purga recursiva de huérfanos en 3 pasadas
    """
    sedan_colors: dict[str, tuple[float, float, float, float]] = {
        "_Tpl_sedan_plata": (0.58, 0.60, 0.63, 1.0),
        "_Tpl_sedan_negro": (0.028, 0.030, 0.034, 1.0),
        "_Tpl_sedan_rojovino": (0.32, 0.025, 0.032, 1.0),
    }
    suv_colors: dict[str, tuple[float, float, float, float]] = {
        "_Tpl_suv_blanco": (0.86, 0.87, 0.88, 1.0),
        "_Tpl_suv_gris": (0.14, 0.15, 0.17, 1.0),
        "_Tpl_suv_azul": (0.03, 0.08, 0.22, 1.0),
    }

    sedan_canon = bpy.data.collections.get("_Tpl_sedan_plata")
    sedan_wired_mats = 0
    if sedan_canon is not None:
        paint_mats: set[bpy.types.Material] = set()
        for obj in sedan_canon.all_objects:
            for slot in obj.material_slots:
                if slot.material is not None and slot.material.name.endswith("_sedan_plata"):
                    paint_mats.add(slot.material)
        for mat in paint_mats:
            if _wire_instancer_paint_attr(mat, "m1_paint_color"):
                sedan_wired_mats += 1

    suv_canon = bpy.data.collections.get("_Tpl_suv_blanco")
    suv_wired_mats = 0
    if suv_canon is not None:
        suv_mats: set[bpy.types.Material] = set()
        m_direct = bpy.data.materials.get("carPaint_color_suv_blanco")
        if m_direct is not None:
            suv_mats.add(m_direct)
        for obj in suv_canon.all_objects:
            for slot in obj.material_slots:
                if slot.material is not None and slot.material.name.endswith("_suv_blanco"):
                    suv_mats.add(slot.material)
        for mat in suv_mats:
            if _wire_instancer_paint_attr(mat, "m1_paint_color"):
                suv_wired_mats += 1

    dup_tpl_map = {
        "Coord_Tpl_monitor_dell_24.001": "Coord_Tpl_monitor_dell_24",
        "Coord_Tpl_Cafetera_BK.001": "Coord_Tpl_Cafetera_BK",
        "Coord_Tpl_Microondas_BK.001": "Coord_Tpl_Microondas_BK",
        "Coord_Tpl_chair_visitor_alt.001": "Coord_Tpl_chair_visitor_alt",
        "Coord_Tpl_coffee_mug.001": "Coord_Tpl_coffee_mug",
        "Coord_Tpl_keyboard_mouse_black.001": "Coord_Tpl_keyboard_mouse_black",
        "Serv_Tpl_gallon_cleaner.001": "Serv_Tpl_gallon_cleaner",
        "Template_Printer_Brother.001": "Template_Printer_Brother",
    }

    sedan_reassigned = 0
    suv_reassigned = 0
    dup_tpl_reassigned = 0
    for obj in bpy.data.objects:
        if obj.instance_type != "COLLECTION" or obj.instance_collection is None:
            continue
        cname = obj.instance_collection.name
        if cname in sedan_colors and sedan_canon is not None:
            rgba = sedan_colors[cname]
            obj["m1_paint_color"] = list(rgba)
            obj.color = rgba
            if cname != sedan_canon.name:
                obj.instance_collection = sedan_canon
                sedan_reassigned += 1
        elif cname in suv_colors and suv_canon is not None:
            rgba = suv_colors[cname]
            obj["m1_paint_color"] = list(rgba)
            obj.color = rgba
            if cname != suv_canon.name:
                obj.instance_collection = suv_canon
                suv_reassigned += 1
        elif cname in dup_tpl_map:
            target_col = bpy.data.collections.get(dup_tpl_map[cname])
            if target_col is not None:
                obj.instance_collection = target_col
                dup_tpl_reassigned += 1

    replaced_cols = [
        "_Tpl_sedan_negro",
        "_Tpl_sedan_rojovino",
        "_Tpl_suv_azul",
        "_Tpl_suv_gris",
        *dup_tpl_map.keys(),
    ]
    removed_tpl_cols: list[str] = []
    for cname in replaced_cols:
        col = bpy.data.collections.get(cname)
        if col is not None and col.users == 0:
            removed_tpl_cols.append(cname)
            bpy.data.collections.remove(col)

    for _ in range(2):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    # Deduplicate identical modifier-free Mesh datablocks (geometry + UVs + materials)
    mesh_users: dict[bpy.types.Mesh, list[bpy.types.Object]] = defaultdict(list)
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data is not None:
            mesh_users[obj.data].append(obj)

    canon_meshes: dict[tuple[str, tuple[str, ...]], bpy.types.Mesh] = {}
    dedup_meshes_removed = 0
    dedup_mesh_polys_saved = 0
    for me in list(bpy.data.meshes):
        nv = len(me.vertices)
        if nv == 0 or me.shape_keys is not None:
            continue
        objs_using = mesh_users.get(me)
        if not objs_using:
            continue
        if any(len(ob.modifiers) > 0 or any(s.link != "DATA" for s in ob.material_slots) for ob in objs_using):
            continue

        ne = len(me.edges)
        np_ = len(me.polygons)
        nl = len(me.loops)
        h = hashlib.sha256()
        h.update(f"{nv}:{ne}:{np_}:{nl}:{int(me.use_auto_smooth)}:{round(me.auto_smooth_angle, 4)}".encode())

        coords = array.array("f", [0.0]) * (nv * 3)
        me.vertices.foreach_get("co", coords)
        h.update(array.array("q", (round(v * 100000.0) for v in coords)).tobytes())

        loop_v = array.array("i", [0]) * nl
        me.loops.foreach_get("vertex_index", loop_v)
        h.update(loop_v.tobytes())

        poly_m = array.array("i", [0]) * np_
        me.polygons.foreach_get("material_index", poly_m)
        h.update(poly_m.tobytes())

        poly_sm = array.array("b", [0]) * np_
        me.polygons.foreach_get("use_smooth", poly_sm)
        h.update(poly_sm.tobytes())

        for uv in me.uv_layers:
            h.update(uv.name.encode("utf-8", errors="ignore"))
            if len(uv.data) == nl and nl > 0:
                uv_coords = array.array("f", [0.0]) * (nl * 2)
                uv.data.foreach_get("uv", uv_coords)
                h.update(array.array("q", (round(u * 10000.0) for u in uv_coords)).tobytes())

        mat_sig = tuple(m.name if m is not None else "" for m in me.materials)
        key = (h.hexdigest(), mat_sig)
        if key in canon_meshes:
            canon_me = canon_meshes[key]
            if canon_me != me:
                me.user_remap(canon_me)
                dedup_meshes_removed += 1
                dedup_mesh_polys_saved += np_
                if me.users == 0:
                    bpy.data.meshes.remove(me, do_unlink=True)
        else:
            canon_meshes[key] = me

    # Set viewport SUBSURF levels=0 ONLY (render_levels remains 100% untouched)
    subsurf_vp_zeroed = 0
    auto_smooth_fixed = 0
    for obj in bpy.data.objects:
        needs_as = False
        for mod in obj.modifiers:
            if mod.type == "SUBSURF":
                if mod.levels != 0:
                    mod.levels = 0
                    subsurf_vp_zeroed += 1
            elif mod.type == "WEIGHTED_NORMAL" or (mod.type == "BEVEL" and getattr(mod, "harden_normals", False)):
                needs_as = True
        if needs_as and obj.type == "MESH" and obj.data is not None and not obj.data.use_auto_smooth:
            obj.data.use_auto_smooth = True
            auto_smooth_fixed += 1

    # Clean invalid drivers (Disney Material, etc.)
    drivers_removed = 0
    for coll in (bpy.data.node_groups, bpy.data.materials, bpy.data.objects, bpy.data.meshes):
        for item in coll:
            drivers_removed += _clean_invalid_drivers_on_id(item)

    # Pack valid images before image dedup + 3-pass orphan purge
    try:
        bpy.ops.file.pack_all()
    except RuntimeError as exc:
        print(f"[M1] AVISO pack_all en optimize_scene_memory_lossless: {exc}", file=sys.stderr)

    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    stats["memory_optimization"] = {
        "sedan_wired_mats": sedan_wired_mats,
        "sedan_insts_reassigned": sedan_reassigned,
        "suv_wired_mats": suv_wired_mats,
        "suv_insts_reassigned": suv_reassigned,
        "dup_tpl_insts_reassigned": dup_tpl_reassigned,
        "removed_tpl_collections": removed_tpl_cols,
        "dedup_meshes_removed": dedup_meshes_removed,
        "dedup_mesh_polys_saved": dedup_mesh_polys_saved,
        "subsurf_viewport_zeroed": subsurf_vp_zeroed,
        "auto_smooth_fixed": auto_smooth_fixed,
        "invalid_drivers_removed": drivers_removed,
        "remaining_objects": len(bpy.data.objects),
        "remaining_meshes": len(bpy.data.meshes),
        "remaining_images_before_sha_dedup": len(bpy.data.images),
    }


# ---------------------------------------------------------------------------
# Ensamblaje Planta Baja Ala Este
# ---------------------------------------------------------------------------


def assemble_pb_ala_este(col_pb: bpy.types.Collection, stats: dict[str, Any]) -> None:
    pb_blend = PROJECT_ROOT / "escenas/escena_ala_este_planta_baja.blend"
    tmp_scene, pb_objs, obj_col_map = load_active_objects_from_scene(pb_blend)

    excluded_objs: set[bpy.types.Object] = set()
    # Base explicit exclusions + parent hierarchies
    ex_parents = [
        o for o in pb_objs
        if o.name in {"03_Fachada_Ext", "Puerta_w_rec_s_0", "Puerta_w_rec_s_1"}
        or o.name.startswith("RecP_Ext_")
    ]
    excluded_objs |= collect_hierarchy_ids(ex_parents)

    vano0_exact = {f"Mesh_{i}" for i in range(56, 59)} | {f"Mesh_{i}" for i in range(65, 108)}
    misc_exact = {
        "Mesh_0", "Mesh_1", "Mesh_2", "Mesh_3", "Mesh_4",
        "Mesh_1009", "Mesh_1011", "Mesh_1013",
        "Mesh_458", "Mesh_655",
        "Sun", "Sun.001", "RecP_Luz_Exterior_Jardin", "Camara_Objetivo",
    }

    for o in pb_objs:
        if o.type == "CAMERA":
            excluded_objs.add(o)
        elif o.name in vano0_exact or o.name in misc_exact:
            excluded_objs.add(o)
        elif o.name.startswith("RecP_Estuco_Izq_") or o.name.startswith("RecP_Ventana_Parteluz_"):
            excluded_objs.add(o)

    kept_objs = [o for o in pb_objs if o not in excluded_objs]

    for o in kept_objs:
        o["m1_src_col"] = obj_col_map[o]
        col_pb.objects.link(o)

    for o in excluded_objs:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.scenes.remove(tmp_scene, do_unlink=True)
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    bpy.context.view_layer.update()

    # Shifts for Recepción Principal (+3.55 m X, Ficus/Maceta +0.40 m Y)
    col_pb_set = set(col_pb.objects)
    recp_shifted_objs: set[bpy.types.Object] = set()
    recp_roots: list[bpy.types.Object] = []
    for o in list(col_pb.objects):
        src_col = o.get("m1_src_col", "")
        is_recp = src_col in ("Recepcion_Principal_Nueva", "Logos_Recepcion_3D") or o.name.startswith("RecP_")
        if is_recp:
            recp_shifted_objs.add(o)
            if o.parent is None or o.parent not in col_pb_set:
                recp_roots.append(o)

    for r in recp_roots:
        if r.name in ("RecP_Maceta_Concreto", "RecP_Planta_Ficus"):
            r.location.x += 3.55
            r.location.y += 0.40
        else:
            r.location.x += 3.55

    def _translate_hierarchy_world(obj: bpy.types.Object, dx: float, dy: float, dz: float) -> None:
        if obj.type == "MESH":
            transform_mesh_vertices_world(obj, lambda x, y, z: (x + dx, y + dy, z + dz))
        elif obj.type == "EMPTY" and obj.instance_collection is not None:
            was_hidden = obj.hide_viewport
            if was_hidden:
                obj.hide_viewport = False
                bpy.context.view_layer.update()
            mw = obj.matrix_world.copy()
            mw.translation += Vector((dx, dy, dz))
            obj.matrix_world = mw
            bpy.context.view_layer.update()
            if was_hidden:
                obj.hide_viewport = True
        else:
            for ch in list(obj.children):
                _translate_hierarchy_world(ch, dx, dy, dz)

    # Decor & furniture shifts along Loggia / South / East in WORLD SPACE (immune to parent rotation or hide_viewport)
    for n in (
        "Bandera_INAC_Real",
        "Bandera_Venezuela_Real",
        "Mobiliario_flag_indoor_001",
        "Mobiliario_flag_indoor_002",
        "Mobiliario_whiteboard_004",
    ):
        o = bpy.data.objects.get(n)
        if o is not None and o in col_pb_set:
            _translate_hierarchy_world(o, 0.0, 0.52, 0.0)

    escr6 = bpy.data.objects.get("Escritorio_Oficina_Ejecutivo_006_Inst")
    if escr6 is not None and escr6 in col_pb_set:
        _translate_hierarchy_world(escr6, 0.0, 0.15, 0.0)

    # East Juliett shifts (-0.82 m world X; Mobiliario_whiteboard_007 shifts children Mesh_4017..4019)
    for n in (
        "Mesh_653",
        "Mesh_654",
        "Mesh_1126",
        "Mobiliario_whiteboard_007",
        "Silla_Docente_Aula_008_Inst",
        "Escritorio_Oficina_Ejecutivo_008_Inst",
    ):
        o = bpy.data.objects.get(n)
        if o is not None and o in col_pb_set:
            _translate_hierarchy_world(o, -0.82, 0.0, 0.0)

    # Preserve non-zero thickness on PB ceiling cove trims and Reception South/North panels before _clamp_pb
    for trim_name, dxyz in (
        ("Mesh_1081", (0.0, 0.50, 0.0)),
        ("Mesh_1114", (0.0, 0.30, 0.0)),
        ("Mesh_1091", (0.0, 0.0, -0.48)),
        ("RecP_Cove_LED_Izq", (0.0, 0.32, 0.0)),
        ("RecP_Estuco_Der_Fondo", (0.0, -0.015, 0.0)),
    ):
        to = bpy.data.objects.get(trim_name)
        if to is not None and to in col_pb_set:
            _translate_hierarchy_world(to, *dxyz)

    bpy.context.view_layer.update()

    # Re-center & rotate DirAcad_Cuadro_Mapa_Venezuela onto East interior wall (X=11.88, Y=2.60, Z=2.00)
    mapa_mesh = bpy.data.objects.get("DirAcad_Cuadro_Mapa_Venezuela_Mesh")
    if mapa_mesh is not None and mapa_mesh in col_pb.objects[:]:
        ensure_unique_mesh(mapa_mesh)
        bb_m = mesh_world_vert_bbox(mapa_mesh)
        if bb_m is not None:
            cx_m = 0.5 * (bb_m[0] + bb_m[1])
            cy_m = 0.5 * (bb_m[2] + bb_m[3])
            cz_m = 0.5 * (bb_m[4] + bb_m[5])
            mw = mapa_mesh.matrix_world.copy()
            inv_mw = mw.inverted()
            rot_m = Euler((0.0, 0.0, -math.pi * 0.5), "XYZ").to_matrix()
            target_c = Vector((11.88, 2.60, 2.00))
            for v in mapa_mesh.data.vertices:
                wp = mw @ v.co - Vector((cx_m, cy_m, cz_m))
                v.co = inv_mw @ (rot_m @ wp + target_c)
            mapa_mesh.data.update()

    # Shift blue stripe Mesh_3631 cleanly onto shifted Mesh_456 interior face
    o_3631 = bpy.data.objects.get("Mesh_3631")
    if o_3631 is not None and o_3631 in col_pb.objects[:]:
        transform_mesh_vertices_world(o_3631, lambda x, y, z: (x, y + 0.43, z))

    # Trim Mesh_5 (floor slab) and Mesh_1008 (ceiling) out of Vano 0 & Loggia
    for slab_name in ("Mesh_5", "Mesh_1008"):
        so = bpy.data.objects.get(slab_name)
        if so is not None and so in col_pb.objects[:]:
            transform_mesh_vertices_world(
                so,
                lambda x, y, z: (max(x, 3.60), max(y, 0.58), z),
            )

    # Delete Vano 0 baseboard faces of Rodapies_Faltantes_Globales
    rod_g = bpy.data.objects.get("Rodapies_Faltantes_Globales")
    if rod_g is not None and rod_g in col_pb.objects[:]:
        transform_mesh_vertices_world(
            rod_g,
            lambda x, y, z: (x, max(y, 0.60) if (3.60 <= x < 13.40 and y < 0.60) else y, z),
            delete_face_pred=lambda fc: (fc.x < 3.60 and fc.y < 4.35),
        )

    # Split/trim Mesh_456 & Mesh_457: remove Loggia west of 13.40, move remaining inside masonry Y[0.37..0.52]
    for wname in ("Mesh_456", "Mesh_457"):
        wo = bpy.data.objects.get(wname)
        if wo is not None and wo in col_pb.objects[:]:
            transform_mesh_vertices_world(
                wo,
                lambda x, y, z: (max(x, 13.40), min(max(y + 0.445, 0.37), 0.52), z),
                delete_face_pred=lambda fc: fc.x < 13.40,
            )

    bpy.context.view_layer.update()

    # Clamp all PB meshes cleanly inside Reception / Loggia / South / East / High-Z boundaries
    clamped_meshes = 0
    for o in list(col_pb.objects):
        if o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
            continue
        is_recp = o in recp_shifted_objs

        def _clamp_pb(x: float, y: float, z: float, _recp: bool = is_recp) -> tuple[float, float, float]:
            nx, ny, nz = x, y, z
            if _recp:
                nx = min(max(nx, 3.62), 8.66)
                ny = min(max(ny, 0.60), 4.42)
            else:
                if 3.55 <= nx < 13.40 and ny < 0.60:
                    ny = 0.60
                elif nx >= 13.40 and ny < 0.37:
                    ny = 0.37
                if ny < 15.80 and nx > 29.20:
                    nx = 29.20
            z_cap = 4.30 if (11.48 <= nx <= 24.38 and 0.36 <= ny <= 11.45) else 3.70
            if nz > z_cap:
                nz = z_cap
            return nx, ny, nz

        if transform_mesh_vertices_world(o, _clamp_pb):
            clamped_meshes += 1

    removed_imgs = clean_missing_images()
    bpy.context.view_layer.update()

    stats["pb"] = {
        "imported_objects": len(col_pb.objects),
        "excluded_count": len(excluded_objs),
        "clamped_meshes": clamped_meshes,
        "removed_broken_images": removed_imgs,
        "deltas": {
            "PB_general": [0.0, 0.0, 0.0],
            "Recepcion_Principal_y_Logos": [3.55, 0.0, 0.0],
            "RecP_Ficus_y_Maceta": [3.55, 0.40, 0.0],
            "Banderas_y_Whiteboard_Sur": [0.0, 0.52, 0.0],
            "Aula_Juliett_Muro_Este": [-0.82, 0.0, 0.0],
        },
    }


# ---------------------------------------------------------------------------
# Ensamblaje Planta Alta (PA-1 .. PA-6)
# ---------------------------------------------------------------------------


PA_CAVITIES: dict[str, dict[str, Any]] = {
    "PA1": {
        "label": "Alfa + Pasillo AB + Bravo",
        "src": (-13.95, -0.15, -8.00, -3.15, 0.00, 3.20),
        "dst": (-19.78, -6.55, -1.26, 2.10, 4.462, 6.962),
        "clamp": (-19.88, -6.45, -1.38, 2.18, 4.420, 7.020),
    },
    "PA2": {
        "label": "Jefatura + Baño Uso Múltiple",
        "src": (-20.00, -14.45, -5.80, -3.15, 0.00, 3.20),
        "dst": (-26.20, -23.36, 2.12, 6.08, 4.462, 7.412),
        "clamp": (-26.30, -22.35, 2.04, 6.16, 4.430, 7.470),
    },
    "PA3": {
        "label": "Coordinación + Zona Noroeste",
        "src": (-20.00, -15.50, 0.00, 13.00, 0.00, 3.20),
        "dst": (-27.46, -22.92, 14.38, 23.34, 4.462, 7.462),
        "clamp": (-27.66, -22.84, 14.30, 23.42, 4.430, 7.520),
    },
    "PA4": {
        "label": "Aula Charlie",
        "src": (3.00, 9.40, 0.00, 3.60, 0.00, 3.20),
        "dst": (-3.78, 4.38, 4.98, 8.22, 4.462, 7.062),
        "clamp": (-3.86, 4.45, 4.52, 8.29, 4.430, 7.120),
    },
    "PA5A": {
        "label": "Depósitos 1 y 2",
        "src": (3.00, 7.30, 10.15, 15.55, 0.00, 3.20),
        "dst": (-3.62, 0.04, 19.34, 23.26, 4.620, 7.670),
        "clamp": (-3.70, 0.18, 19.26, 23.34, 4.590, 7.730),
    },
    "PA5B": {
        "label": "Aula Delta + Vestíbulo Norte",
        "src": (3.00, 6.70, 19.05, 23.00, 0.00, 3.20),
        "dst": (-5.76, -1.75, 26.46, 31.40, 4.620, 7.300),
        "clamp": (-5.81, -1.46, 26.36, 31.50, 4.590, 7.360),
    },
    "PA6": {
        "label": "Aula Eco (Principal + Anexo)",
        "src": (-14.00, 0.00, 17.90, 23.00, 0.00, 3.20),
        "dst": (-19.98, -6.38, 25.78, 30.42, 4.620, 7.080),
        "clamp": (-20.08, -6.28, 25.68, 30.52, 4.590, 7.140),
    },
}

PA_EXCLUDED_PREFIXES = (
    "PA_Entorno_",
    "PB_Masa_",
    "PB_WinSur_",
    "EscPrinc_",
    "EscMir_",
    "EscTorre_",
    "Baranda_Desc",
    "Baranda_Post_",
    "Desc2_",
    "Planta_Desc2_",
    "PasP_",
    "PA_Cuadro_IUAC_Escalera",
    "PA_Logo_Focal_PasilloPrincipal",
    "CartelPuerta_CerradaTorreN",
    "L_P2_",
    "L_P12_",
    "L_Esc1",
    "L_Esc_Mir",
    "L_Vest",
    "Panel_L_P2_",
    "Panel_L_P12_",
    "Panel_L_Esc",
    "Panel_L_Vest",
    "Panel_L_PO_",
    "Techo_cl_pasillo_princ",
    "Techo_cl_pasillo_12",
    "Techo_cl_vestibulo",
    "Techo_cl_escalera_princ",
    "Techo_cl_escalera_",
    "fl_patio_central",
    "fl_pasillo_principal",
    "fl_pasillo_12",
    "fl_descanso_",
    "fl_escalera_torre",
    "fl_vestibulo_norte",
    "fl_clausurada_se",
    "fl_tecnica_este",
    "fl_pasillo_oeste",
    "w_pasillo2_",
    "w_p12_",
    "w_vest_",
    "w_clausurada_",
    "w_desc2_",
    "w_esctorre_",
    "w_patio_",
    "w_nw_norte_",
    "Marco_w_nw_norte_",
    "Puerta_w_nw_norte_",
    "Rod_w_patio_",
    "col_p12_",
    "Win_w_esc_",
    # Redundant exterior perimeter walls + baseboards + windows (replaced by Fachada 360 shells)
    "w_alfa_sur",
    "w_alfa_norte",
    "w_alfa_oeste",
    "w_bravo_sur",
    "w_bravo_norte",
    "w_bravo_este",
    "w_pasillo_ab_sur",
    "w_pasillo_ab_norte",
    "w_jef_sur",
    "w_jef_norte",
    "w_jef_oeste",
    "w_bano_sur",
    "w_bano_norte",
    "w_bano_alfa_norte",
    "w_coord_oeste",
    "w_coord_sur",
    "w_coord_norte",
    "w_charlie_este",
    "w_charlie_norte",
    "w_charlie_oeste",
    "w_charlie_sur",
    "w_dep_oeste",
    "w_dep_este",
    "w_dep_norte",
    "w_dep_sur",
    "w_delta_oeste",
    "w_delta_este",
    "w_delta_norte",
    "w_delta_sur",
    "w_eco_norte",
    "w_eco_sur",
    "w_eco_oeste",
    "w_eco_este",
    "Rod_w_alfa_sur",
    "Rod_w_alfa_norte",
    "Rod_w_alfa_oeste",
    "Rod_w_bravo_sur",
    "Rod_w_bravo_norte",
    "Rod_w_bravo_este",
    "Rod_w_pasillo_ab_sur",
    "Rod_w_pasillo_ab_norte",
    "Rod_w_jef_sur",
    "Rod_w_jef_norte",
    "Rod_w_jef_oeste",
    "Rod_w_bano_sur",
    "Rod_w_bano_norte",
    "Rod_w_coord_oeste",
    "Rod_w_coord_sur",
    "Rod_w_coord_norte",
    "Rod_w_charlie_este",
    "Rod_w_charlie_norte",
    "Rod_w_charlie_oeste",
    "Rod_w_charlie_sur",
    "Rod_w_dep_oeste",
    "Rod_w_dep_este",
    "Rod_w_dep_norte",
    "Rod_w_dep_sur",
    "Rod_w_delta_oeste",
    "Rod_w_delta_este",
    "Rod_w_delta_norte",
    "Rod_w_delta_sur",
    "Rod_w_eco_norte",
    "Rod_w_eco_sur",
    "Rod_w_eco_oeste",
    "Rod_w_eco_este",
    "Win_w_alfa_",
    "Win_w_bravo_",
    "Win_w_jef_",
    "Win_w_bano_",
    "Win_w_coord_",
    "Win_w_dep_",
    "Win_w_delta_",
    "Win_w_eco_",
    "Win_w_charlie_",
)

PA_EXCLUDED_SUBSTRINGS = (
    "pasillo2",
    "pasillo_2",
    "pasillo_princ",
    "pasillo_principal",
    "pasillo_12",
    "_p12_",
    "esctorre",
    "esc_princ",
    "escmir",
    "descanso",
    "desc1",
    "desc2",
    "_tec_",
    "clausurada",
    "tecnica_este",
    "pasillo_oeste",
    "patio_central",
    "vestibulo",
    "_vest_",
)


def is_pa_excluded(obj: bpy.types.Object, bb: list[float]) -> bool:
    if obj.type == "CAMERA":
        return True
    n = obj.name
    if n.startswith(PA_EXCLUDED_PREFIXES):
        return True
    nl = n.lower()
    if any(tok in nl for tok in PA_EXCLUDED_SUBSTRINGS):
        return True
    # Doors / frames attached directly to excluded perimeter walls
    for base in (
        "w_pasillo2", "w_p12", "w_vest", "w_clausurada", "w_desc2", "w_esctorre",
        "w_coord_sur", "w_coord_oeste", "w_charlie_sur", "w_delta_sur", "w_delta_oeste",
        "w_dep_oeste", "w_eco_este", "w_eco_sur", "w_bano_sur", "w_jef_norte",
    ):
        if base in nl and (nl.startswith(("marco_", "mld_", "puerta_", "hoja_", "cartelpuerta_"))):
            return True
    if bb[5] < -0.25:
        return True
    # Extra courtyard / corridor / Descanso 1 objects outside wings
    cx, cy = 0.5 * (bb[0] + bb[1]), 0.5 * (bb[2] + bb[3])
    if -20.2 <= cx <= 3.0 and -3.02 <= cy <= 0.10:
        return True
    if -0.20 <= cx <= 2.98 and 0.0 <= cy <= 23.25:
        return True
    if 2.90 <= cx <= 9.70 and 3.70 <= cy <= 10.12:
        return True
    return False


def classify_pa_wing(obj: bpy.types.Object, bb: list[float]) -> str | None:
    nl = obj.name.lower()
    cx, cy = 0.5 * (bb[0] + bb[1]), 0.5 * (bb[2] + bb[3])

    if any(k in nl for k in ("_alfa", "alfa_", "pasillo_ab", "_bravo", "bravo_", "_pasab", "_pab")):
        return "PA1"
    if any(k in nl for k in ("_jef", "jef_", "_bano", "bano_", "ducha", "chase")):
        return "PA2"
    if any(k in nl for k in ("_coord", "coord_", "zona_noroeste", "nw_")):
        return "PA3"
    if "charlie" in nl:
        return "PA4"
    if "dep1" in nl or "dep2" in nl or "_dep_" in nl or "deposito" in nl or nl.endswith("_dep"):
        return "PA5A"
    if "delta" in nl:
        return "PA5B"
    if "eco" in nl:
        return "PA6"

    # Spatial fallback by centroid
    if -14.3 <= cx <= 0.2 and -8.3 <= cy < -2.95:
        return "PA1"
    if -20.3 <= cx < -14.3 and -6.2 <= cy < -2.95:
        return "PA2"
    if -20.3 <= cx <= -13.8 and -0.2 <= cy <= 13.3:
        return "PA3"
    if 2.7 <= cx <= 9.7 and -3.2 <= cy <= 3.75:
        return "PA4"
    if 2.7 <= cx <= 7.6 and 10.0 <= cy < 18.0:
        return "PA5A"
    if 2.7 <= cx <= 7.6 and 18.0 <= cy <= 23.3:
        return "PA5B"
    if -14.3 <= cx <= 0.2 and 17.5 <= cy <= 23.3:
        return "PA6"
    return None


def _map_point_wing(x: float, y: float, z: float, src: tuple[float, ...], dst: tuple[float, ...], keep_z_scale: bool = True) -> tuple[float, float, float]:
    sx0, sx1, sy0, sy1, sz0, sz1 = src
    dx0, dx1, dy0, dy1, dz0, dz1 = dst
    tx = (x - sx0) / max(sx1 - sx0, 1e-6)
    ty = (y - sy0) / max(sy1 - sy0, 1e-6)
    nx = dx0 + tx * (dx1 - dx0)
    ny = dy0 + ty * (dy1 - dy0)
    if keep_z_scale:
        nz = dz0 + (z - sz0)
    else:
        tz = (z - sz0) / max(sz1 - sz0, 1e-6)
        nz = dz0 + tz * (dz1 - dz0)
    return nx, ny, nz


def _is_structural_pa(obj: bpy.types.Object) -> bool:
    src_col = obj.get("m1_src_col", "")
    if obj.type != "MESH":
        return False
    if src_col in ("PA_Pisos_Losas", "PA_Muros_Columnas", "PA_Techos_Luminarias", "PA_Rodapies", "PA_Puertas_BK"):
        return True
    if obj.name.startswith(("Bano_Zocalo_", "Bano_Cenefa_", "Bano_Ducha_Brocal", "Bano_Ducha_Murete")):
        return True
    return False


def assemble_planta_alta(col_pa: bpy.types.Collection, stats: dict[str, Any]) -> None:
    m1_dir = str(Path(__file__).resolve().parent)
    if m1_dir not in sys.path:
        sys.path.insert(0, m1_dir)
    from pa_rooms import build_all_pa_rooms  # noqa: E402

    pa_blend = PROJECT_ROOT / "escenas/planta_alta_colab.blend"
    pa_res = build_all_pa_rooms(col_pa, pa_blend, stats)
    assert not pa_res["collisions_by_room"], (
        f"Colisiones AABB detectadas en reconstrucción fotogramétrica PA: {pa_res['collisions_by_room']}"
    )

    bpy.context.view_layer.update()
    wing_stats: dict[str, Any] = {}
    for wing, spec in PA_CAVITIES.items():
        wing_objs = [o for o in col_pa.objects if o.get("m1_wing") == wing]
        wing_stats[wing] = {
            "label": spec["label"],
            "objects": len(wing_objs),
            "dst_box": list(spec["dst"]),
            "clamp_box": list(spec["clamp"]),
        }

    stats["pa"] = {
        "mode": "photogrammetry_pa_rooms_1to1",
        "imported_objects": len(col_pa.objects),
        "room_count": pa_res["room_count"],
        "rooms": pa_res["rooms"],
        "collisions_by_room": pa_res["collisions_by_room"],
        "wings": wing_stats,
    }


# ---------------------------------------------------------------------------
# Piso 2 Completado (Zona 6 Baño P2 + Zona 8 Sala APP + Zona 9 Mirador)
# ---------------------------------------------------------------------------


def _build_bano_p2_tile_mat(name: str) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    set_bsdf_input(bsdf, ("Roughness",), 0.24)
    set_bsdf_input(bsdf, ("Specular", "Specular IOR Level"), 0.58)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Scale"].default_value = 3.2
    brick.inputs["Mortar Size"].default_value = 0.025
    brick.inputs["Mortar Smooth"].default_value = 0.15
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Brick Width"].default_value = 0.30
    brick.inputs["Row Height"].default_value = 0.22
    brick.inputs["Color1"].default_value = (0.76, 0.72, 0.66, 1.0)
    brick.inputs["Color2"].default_value = (0.72, 0.68, 0.62, 1.0)
    brick.inputs["Mortar"].default_value = (0.46, 0.43, 0.39, 1.0)
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.16
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(tex_coord.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    if "Normal" in bsdf.inputs:
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _add_rounded_cylinder_mesh(
    col: bpy.types.Collection,
    name: str,
    center_xy: tuple[float, float],
    z0: float,
    z1: float,
    rx0: float,
    ry0: float,
    rx1: float,
    ry1: float,
    mat: bpy.types.Material,
    segs: int = 20,
) -> bpy.types.Object:
    bm = bmesh.new()
    cx, cy = center_xy
    ring_bot = []
    ring_top = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        ring_bot.append(bm.verts.new((cx + rx0 * ca, cy + ry0 * sa, z0)))
        ring_top.append(bm.verts.new((cx + rx1 * ca, cy + ry1 * sa, z1)))
    bm.faces.new(list(reversed(ring_bot)))
    bm.faces.new(ring_top)
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((ring_bot[i], ring_bot[j], ring_top[j], ring_top[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x, lp.vert.co.y)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def _add_beveled_box_mesh(
    col: bpy.types.Collection,
    name: str,
    bounds: tuple[float, float, float, float, float, float],
    mat: bpy.types.Material,
    bevel: float = 0.015,
) -> bpy.types.Object:
    ob = add_box_mesh(col, name, bounds, mat)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    edges = [e for e in bm.edges]
    bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    return ob


def complete_piso2(col_p2: bpy.types.Collection, stats: dict[str, Any]) -> None:
    mat_ceramica = _build_bano_p2_tile_mat("M1_P2_Ceramica_Bano_Tiles")
    mat_muro_bano = get_or_reuse_mat(
        "Int_Pared_Blanca_Mate",
        lambda: make_pbr_mat("M1_P2_Pared_Blanca", (0.88, 0.88, 0.86, 1.0), roughness=0.75),
    )
    mat_porcelana = make_pbr_mat("M1_P2_Porcelana_Sanitaria", (0.94, 0.94, 0.93, 1.0), roughness=0.10, specular=0.70)
    mat_cromo = make_pbr_mat("M1_P2_Cromo_Inox", (0.84, 0.86, 0.88, 1.0), roughness=0.16, metallic=0.95)
    mat_espejo = make_pbr_mat("M1_P2_Espejo_Cristal", (0.94, 0.95, 0.96, 1.0), roughness=0.015, metallic=1.0)
    mat_led_p2 = make_pbr_mat(
        "M1_P2_LED_Panel", (0.98, 0.99, 1.0, 1.0), roughness=0.25, emission=(0.98, 0.99, 1.0, 1.0), emission_strength=6.5
    )
    mat_madera_app = get_or_reuse_mat(
        "Int_Puerta_Madera_Oscura",
        lambda: make_pbr_mat("M1_P2_Madera_Oscura", (0.20, 0.12, 0.07, 1.0), roughness=0.45),
    )
    mat_metal_osc = get_or_reuse_mat(
        "Int_Metal_Oscuro",
        lambda: make_pbr_mat("M1_P2_Metal_Oscuro", (0.12, 0.13, 0.15, 1.0), roughness=0.38, metallic=0.85),
    )
    mat_caja_carton = get_or_reuse_mat(
        "Int_Gabinete_Beige_APP",
        lambda: make_pbr_mat("M1_P2_Caja_Archivo_Beige", (0.62, 0.56, 0.46, 1.0), roughness=0.72),
    )
    mat_caja_gris = get_or_reuse_mat(
        "Int_Gaveta_Gris_Osc",
        lambda: make_pbr_mat("M1_P2_Caja_Archivo_Gris", (0.24, 0.25, 0.27, 1.0), roughness=0.60),
    )

    # --- Zona 6: Baño P2 [-5.78, -3.66, 25.86, 27.12, 8.00, 10.76] ---
    add_box_mesh(col_p2, "M1_P2_Bano_Piso", (-5.78, -3.58, 25.84, 27.16, 7.98, 8.064), mat_ceramica)
    add_box_mesh(col_p2, "M1_P2_Bano_Techo", (-5.78, -3.66, 25.86, 27.12, 10.68, 10.76), mat_muro_bano)
    # Ceramic dado & upper walls inside Baño shell
    mat_ceramica_muro = _build_bano_p2_wall_tile_mat("M1_P2_Ceramica_Bano_Wall_Tiles")
    add_box_mesh(col_p2, "M1_P2_Bano_Zocalo_S", (-5.76, -3.66, 25.86, 25.90, 8.064, 9.65), mat_ceramica_muro)
    add_box_mesh(col_p2, "M1_P2_Bano_Zocalo_N", (-5.76, -3.66, 27.08, 27.12, 8.064, 9.65), mat_ceramica_muro)
    add_box_mesh(col_p2, "M1_P2_Bano_Zocalo_O", (-5.78, -5.74, 25.86, 27.12, 8.064, 9.65), mat_ceramica_muro)
    add_box_mesh(col_p2, "M1_P2_Bano_MuroSup_S", (-5.76, -3.66, 25.86, 25.90, 9.65, 10.68), mat_muro_bano)
    add_box_mesh(col_p2, "M1_P2_Bano_MuroSup_N", (-5.76, -3.66, 27.08, 27.12, 9.65, 10.68), mat_muro_bano)
    add_box_mesh(col_p2, "M1_P2_Bano_MuroSup_O", (-5.78, -5.74, 25.86, 27.12, 9.65, 10.68), mat_muro_bano)
    from pa_rooms.photogrammetry_base import place_real_asset_mesh, spawn_real_asset_tpl  # noqa: E402

    # Sanitarios reales BlenderKit adosados al muro Oeste (X = -5.74, mirando +X) según Planos_IUAC_Piso2.pdf
    # WC en esquina Suroeste (Y[26.06, 26.46], rot_z = +pi/2 -> trasera +Y pasa a muro -X = -5.74)
    wc_bounds = (-5.74, -5.05, 26.06, 26.46, 8.064, 8.75)
    ob_wc_taza = place_real_asset_mesh(
        col_p2,
        "M1_P2_Bano_WC_Taza",
        "bk_toilet_p2",
        wc_bounds,
        rot_euler=(0.0, 0.0, 0.5 * math.pi),
        fit_mode="uniform",
        align_x="min",
        align_y="center",
        align_z="min",
        mesh_filter=lambda o: not o.name.endswith(("_03", "_04")),
    )
    if ob_wc_taza is not None:
        tbb = world_bbox(ob_wc_taza)
        # Escalar tapa del tanque (_03) y palanca (_04) manteniendo exacto calce con M1_P2_Bano_WC_Taza
        # En bk_toilet_p2 (s ~ 0.9478), la tapa/palanca ocupan el borde superior-oeste (-X <= -5.58, Z ~ 8.66..8.72)
        s_wc = (tbb[1] - tbb[0]) / 0.7271
        place_real_asset_mesh(
            col_p2,
            "M1_P2_Bano_WC_Tanque",
            "bk_toilet_p2",
            (
                tbb[0] + 0.001 * s_wc,
                tbb[0] + 0.167 * s_wc,
                0.5 * (tbb[2] + tbb[3]) - 0.189 * s_wc,
                0.5 * (tbb[2] + tbb[3]) + 0.189 * s_wc,
                tbb[4] + 0.627 * s_wc,
                tbb[4] + 0.687 * s_wc,
            ),
            rot_euler=(0.0, 0.0, 0.5 * math.pi),
            fit_mode="uniform",
            align_x="min",
            align_y="center",
            align_z="min",
            mesh_filter=lambda o: o.name.endswith(("_03", "_04")),
        )
    else:
        _add_beveled_box_mesh(col_p2, "M1_P2_Bano_WC_Tanque", (-5.74, -5.52, 26.08, 26.44, 8.46, 8.92), mat_porcelana, bevel=0.022)
        _add_rounded_cylinder_mesh(col_p2, "M1_P2_Bano_WC_Taza", (-5.30, 26.26), 8.34, 8.48, 0.21, 0.17, 0.23, 0.19, mat_porcelana)

    ob_tp = spawn_real_asset_tpl(
        col_p2,
        "M1_P2_Bano_Portapapel",
        "bk_toilet_paper",
        (-5.46, -5.22, 25.90, 26.00, 8.58, 8.70),
        rot_euler=(-0.5 * math.pi, 0.5 * math.pi, 0.0),
        fit_mode="uniform",
        align_y="min",
    )
    if ob_tp is None:
        _add_rounded_cylinder_mesh(col_p2, "M1_P2_Bano_Portapapel", (-5.62, 25.95), 8.63, 8.73, 0.055, 0.055, 0.055, 0.055, mat_cromo, segs=14)

    # Lavamanos de pedestal + grifería realista + espejo biselado en esquina Noroeste (Y[26.60, 27.10])
    ob_sink = place_real_asset_mesh(
        col_p2,
        "M1_P2_Bano_Lavamanos_Poza",
        "bk_pedestal_sink",
        (-5.74, -5.28, 26.62, 27.10, 8.064, 8.90),
        rot_euler=(0.0, 0.0, 0.5 * math.pi),
        fit_mode="exact",
        align_x="min",
        align_y="center",
        align_z="min",
        tint_kwargs={
            "mat_prefix": "M1_P2_Sink",
            "saturation": 0.05,
            "value_mult": 1.18,
            "tint_rgba": (0.94, 0.94, 0.95, 1.0),
            "tint_mix": 0.65,
            "tint_roughness": 0.12,
            "skip_keywords": ("Iron", "Blue", "Rosso", "Flessibile"),
        },
    )
    if ob_sink is None:
        _add_beveled_box_mesh(col_p2, "M1_P2_Bano_Lavamanos_Poza", (-5.74, -5.32, 26.66, 27.08, 8.77, 8.93), mat_porcelana, bevel=0.028)

    _add_beveled_box_mesh(col_p2, "M1_P2_Bano_Espejo_Marco", (-5.74, -5.708, 26.62, 27.08, 9.18, 9.98), mat_cromo, bevel=0.008)
    add_box_mesh(col_p2, "M1_P2_Bano_Espejo_Vidrio", (-5.708, -5.692, 26.65, 27.05, 9.21, 9.95), mat_espejo)
    add_box_mesh(col_p2, "M1_P2_Bano_LED_Marco", (-5.02, -4.42, 26.18, 26.78, 10.65, 10.68), mat_metal_osc)
    add_box_mesh(col_p2, "M1_P2_Bano_LED_Difusor", (-4.99, -4.45, 26.21, 26.75, 10.635, 10.655), mat_led_p2)

    bano_light_d = bpy.data.lights.new("M1_P2_Bano_Luz", type="AREA")
    bano_light_d.energy = 65.0
    bano_light_d.size = 0.65
    bano_light = bpy.data.objects.new("M1_P2_Bano_Luz", bano_light_d)
    bano_light.location = (-4.72, 26.48, 10.55)
    col_p2.objects.link(bano_light)

    # Swing existing Int7_Puerta_Bano_P2_Hoja + handle +32 deg INWARD (-X) into Baño around hinge (-3.56, 26.095)
    hinge_bano = Vector((-3.56, 26.095, 0.0))
    rot_bano = Euler((0.0, 0.0, math.radians(32.0)), "XYZ").to_matrix().to_4x4()
    for p_name in ("Int7_Puerta_Bano_P2_Hoja", "Int7_Puerta_Bano_P2_Manilla", "Int7_Puerta_Bano_P2_Manilla_Placa"):
        po = bpy.data.objects.get(p_name)
        if po is not None:
            ensure_unique_mesh(po)
            mw = po.matrix_world.copy()
            inv_mw = mw.inverted()
            for v in po.data.vertices:
                wp = mw @ v.co
                wp_rel = wp - hinge_bano
                wp_new = (rot_bano @ wp_rel) + hinge_bano
                v.co = inv_mw @ wp_new
            po.data.update()

    # --- Zona 8: Sala APP P2 (X[-5.80, -0.18], Y[27.25, 33.10], Z[8.06, 11.40]) ---
    # Puertas acceso APP y salida Mirador D6 permanecen ABIERTAS sin hoja (fieles a Area APP y VID02_00m46s..01m03s).
    # Mobiliario histórico real de Area APP/0db7236f:
    # 1) Bastidor inclinado vintage al Este del casillero 4x8 (X[-2.00, -1.15], Y[32.55, 33.02], Z[8.064, 9.64])
    for post_name, (px0, px1, py0, py1, pz1) in (
        ("M1_P2_APP_Bastidor_Este_Poste_SO", (-2.00, -1.94, 32.55, 32.61, 9.36)),
        ("M1_P2_APP_Bastidor_Este_Poste_SE", (-1.21, -1.15, 32.55, 32.61, 9.36)),
        ("M1_P2_APP_Bastidor_Este_Poste_NO", (-2.00, -1.94, 32.96, 33.02, 9.64)),
        ("M1_P2_APP_Bastidor_Este_Poste_NE", (-1.21, -1.15, 32.96, 33.02, 9.64)),
    ):
        add_box_mesh(col_p2, post_name, (px0, px1, py0, py1, 8.064, pz1), mat_madera_app)
    for idx_e, ez0 in enumerate((8.16, 8.54, 8.94), start=1):
        add_box_mesh(col_p2, f"M1_P2_APP_Bastidor_Este_Estante_{idx_e}", (-1.96, -1.19, 32.57, 33.00, ez0, ez0 + 0.03), mat_madera_app)
    # Cabecera inclinada superior hueca con marco perimetral abierto (fiel a Area APP/0db7236f.jpg)
    add_box_mesh(col_p2, "M1_P2_APP_Bastidor_Este_Tope_Tras", (-2.00, -1.15, 32.96, 33.02, 9.58, 9.64), mat_madera_app)
    add_box_mesh(col_p2, "M1_P2_APP_Bastidor_Este_Tope_Frente", (-2.00, -1.15, 32.55, 32.61, 9.30, 9.36), mat_madera_app)
    add_box_mesh(col_p2, "M1_P2_APP_Bastidor_Este_Tope_O", (-2.00, -1.94, 32.57, 32.99, 9.42, 9.56), mat_madera_app)
    add_box_mesh(col_p2, "M1_P2_APP_Bastidor_Este_Tope_E", (-1.21, -1.15, 32.57, 32.99, 9.42, 9.56), mat_madera_app)

    # 2) Silla giratoria real BlenderKit con 2 cajas de cartón reales (PolyHaven + BlenderKit) apiladas encima
    ob_chair_app = place_real_asset_mesh(
        col_p2,
        "M1_P2_APP_Silla_Cajas_Base",
        "bk_office_swivel_chair",
        (-5.02, -4.42, 27.68, 28.22, 8.064, 9.08),
        rot_euler=(0.0, 0.0, 0.5 * math.pi),
        fit_mode="uniform",
        align_x="min",
        align_y="center",
        align_z="min",
    )
    if ob_chair_app is not None:
        ch_bb = world_bbox(ob_chair_app)
        seat_z = 8.064 + 0.459 * ((ch_bb[5] - ch_bb[4]) / 1.1295)
        ob_c1 = place_real_asset_mesh(
            col_p2,
            "M1_P2_APP_Silla_Cajas_Caja_1",
            "ph_cardboard_box_01",
            (-4.88, -4.52, 27.78, 28.12, seat_z, seat_z + 0.25),
            rot_euler=(0.0, 0.0, math.radians(8.0)),
            fit_mode="uniform",
            align_z="min",
        )
        z_top_c1 = world_bbox(ob_c1)[5] if ob_c1 is not None else (seat_z + 0.24)
        place_real_asset_mesh(
            col_p2,
            "M1_P2_APP_Silla_Cajas_Caja_2",
            "bk_cardboard_box_02",
            (-4.85, -4.55, 27.80, 28.10, z_top_c1, z_top_c1 + 0.23),
            rot_euler=(0.0, 0.0, math.radians(-10.0)),
            fit_mode="uniform",
            align_z="min",
        )
    else:
        add_box_mesh(col_p2, "M1_P2_APP_Silla_Cajas_Base", (-4.82, -4.66, 27.86, 28.02, 8.064, 8.46), mat_metal_osc)
        _add_beveled_box_mesh(col_p2, "M1_P2_APP_Silla_Cajas_Caja_1", (-4.91, -4.53, 27.78, 28.10, 8.53, 8.77), mat_caja_carton, bevel=0.008)
        _add_beveled_box_mesh(col_p2, "M1_P2_APP_Silla_Cajas_Caja_2", (-4.89, -4.55, 27.80, 28.08, 8.77, 9.02), mat_caja_gris, bevel=0.008)

    app_fill_d = bpy.data.lights.new("M1_P2_APP_Luz_Fill", type="AREA")
    app_fill_d.energy = 90.0
    app_fill_d.size = 2.4
    app_fill = bpy.data.objects.new("M1_P2_APP_Luz_Fill", app_fill_d)
    app_fill.location = (-3.00, 30.10, 10.75)
    col_p2.objects.link(app_fill)

    # --- Zona 9: Mirador Panorámico P2 (usa exclusivamente la losa curva terracota Piso2_Mirador_Losa y barandal rojo Piso2_Mirador_Barandal) ---
    add_box_mesh(col_p2, "M1_P2_Mirador_Umbral_D6", (-5.34, -4.46, 33.04, 33.35, 8.040, 8.064), mat_cromo)

    bpy.context.view_layer.update()
    stats["piso2"] = {
        "objects": len(col_p2.objects),
        "zone6_bano_bbox": [-5.78, -3.58, 25.84, 27.16, 7.98, 10.76],
        "zone8_app_added": "Bastidor historico Este, Silla vintage con cajas apiladas, Fill light (puertas abiertas y corcho fieles a fotos reales)",
        "zone9_mirador_bbox": [-5.34, -4.46, 33.04, 33.35, 8.040, 8.064],
    }


# ---------------------------------------------------------------------------
# Empalmes, Umbrales y 10 Cámaras QA
# ---------------------------------------------------------------------------


def _build_bano_p2_wall_tile_mat(name: str) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.18
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = 0.55

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    add_xy = nt.nodes.new("ShaderNodeMath")
    add_xy.operation = "ADD"
    comb = nt.nodes.new("ShaderNodeCombineXYZ")

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Color1"].default_value = (0.86, 0.85, 0.82, 1.0)
    brick.inputs["Color2"].default_value = (0.83, 0.82, 0.79, 1.0)
    brick.inputs["Mortar"].default_value = (0.58, 0.56, 0.53, 1.0)
    brick.inputs["Scale"].default_value = 4.0
    brick.inputs["Mortar Size"].default_value = 0.018
    brick.inputs["Mortar Smooth"].default_value = 0.12
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Brick Width"].default_value = 1.0
    brick.inputs["Row Height"].default_value = 1.0

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.005

    nt.links.new(tex_coord.outputs["Object"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
    nt.links.new(comb.outputs["Vector"], brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def create_camera(
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float = 24.0,
    ortho_scale: float | None = None,
) -> bpy.types.Object:
    cam_d = bpy.data.cameras.new(name=name)
    cam_d.lens = lens
    cam_d.clip_start = 0.05
    cam_d.clip_end = 500.0
    if ortho_scale is not None:
        cam_d.type = "ORTHO"
        cam_d.ortho_scale = ortho_scale
    cam = bpy.data.objects.new(name, cam_d)
    cam.location = loc
    direction = Vector(target) - Vector(loc)
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(cam)
    return cam


def build_thresholds_and_cameras(col_em: bpy.types.Collection, stats: dict[str, Any]) -> None:
    mat_junta = get_or_reuse_mat(
        "Int_Metal_Oscuro",
        lambda: make_pbr_mat("M1_Junta_Aluminio", (0.18, 0.19, 0.21, 1.0), roughness=0.36, metallic=0.85),
    )
    mat_concreto = get_or_reuse_mat(
        "Concreto_Alero_Gris_Claro",
        lambda: make_pbr_mat("M1_Umbral_Concreto", (0.58, 0.58, 0.56, 1.0), roughness=0.65),
    )

    # 9 architectural transition thresholds / reveals (strictly inside envelope & Z < 11.40)
    thresholds = [
        ("M1_Empalme_Loggia_Zocalo_S", (3.62, 8.66, 0.50, 0.60, 0.00, 0.04), mat_junta),
        ("M1_Empalme_Vano0_Este", (3.58, 3.63, 0.45, 4.30, 0.00, 2.85), mat_concreto),
        ("M1_Empalme_INT2_PA_Umbral", (-5.80, -3.55, 0.53, 0.58, 4.38, 4.455), mat_concreto),
        ("M1_Empalme_INT3B_PA1_Puerta", (-13.45, -12.45, 2.13, 2.25, 4.38, 4.461), mat_junta),
        ("M1_Empalme_INT3A_PA4_Umbral", (-3.40, -2.50, 4.48, 4.54, 4.38, 4.461), mat_junta),
        ("M1_Empalme_INT5A_Dep1_Umbral", (-3.76, -3.66, 19.65, 20.55, 4.52, 4.620), mat_junta),
        ("M1_Empalme_INT5A_Dep2_Umbral", (-3.76, -3.66, 22.15, 23.05, 4.52, 4.620), mat_junta),
        ("M1_Empalme_INT5A_Delta_Pasillo", (-5.78, -4.18, 26.34, 26.38, 4.52, 4.618), mat_concreto),
        ("M1_Empalme_INT6_P2_Umbral", (-2.08, -1.12, 27.16, 27.30, 7.98, 8.065), mat_junta),
    ]
    for name, bnd, mat in thresholds:
        add_box_mesh(col_em, name, bnd, mat)

    # 10 QA Cameras
    qa_cams = [
        ("Cam_M1_QA_01_Corte_Isometrico", (26.0, -34.0, 28.0), (1.0, 14.0, 4.5), 24.0, None),
        ("Cam_M1_QA_02_Seccion_PB_AlaEste", (-8.0, -22.0, 16.5), (14.5, 16.5, 1.5), 26.0, None),
        ("Cam_M1_QA_03_Seccion_PA_Cavidades", (-28.0, -22.0, 19.0), (-8.5, 11.5, 5.8), 24.0, None),
        ("Cam_M1_QA_04_Escalera_Curva_INT2_PA", (-3.2, -3.9, 3.6), (-3.2, 2.2, 5.0), 18.0, None),
        ("Cam_M1_QA_05_Escalera_OjoBuey_P2_APP", (-0.72, 24.45, 9.50), (-2.35, 29.80, 9.20), 18.0, None),
        ("Cam_M1_QA_06_Piso2_APP_Bano_Mirador", (8.5, 30.5, 17.8), (-3.5, 30.8, 8.8), 22.0, None),
        ("Cam_M1_QA_07_Fachada_Sur_Landside", (6.0, -22.5, 4.6), (5.5, 2.0, 4.0), 24.0, None),
        ("Cam_M1_QA_08_Fachada_Airside_Oeste", (-12.0, 68.0, 12.0), (-3.0, 28.0, 6.5), 28.0, None),
        ("Cam_M1_QA_09_Cabina_TWR_Limpia_M2", (-1.35, 28.65, 15.10), (-3.75, 31.10, 13.75), 18.0, None),
        ("Cam_M1_QA_10_Detalle_Loggia_Vano0_Este", (5.5, -9.0, 2.1), (5.8, 3.2, 1.5), 24.0, None),
    ]
    for name, loc, tgt, lens, ortho in qa_cams:
        create_camera(col_em, name, loc, tgt, lens=lens, ortho_scale=ortho)

    bpy.context.view_layer.update()
    stats["empalmes"] = {
        "thresholds_count": len(thresholds),
        "qa_cameras_count": len(qa_cams),
        "qa_cameras": [c[0] for c in qa_cams],
    }


# ---------------------------------------------------------------------------
# Aserciones duras finales
# ---------------------------------------------------------------------------


def run_hard_assertions(stats: dict[str, Any]) -> None:
    scene = bpy.context.scene
    # 1. Exact allowed M1 collections, no *_Tpl_* linked to scene
    linked_cols = [c.name for c in scene.collection.children_recursive]
    for cname in (
        "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada",
        "M1_Piso2_APP_Integrado",
        "M1_Empalmes_y_Huecos",
    ):
        assert cname in linked_cols, f"Falta colección requerida {cname}"
    tpl_linked = [c for c in linked_cols if "_Tpl_" in c or c.endswith("_Templates")]
    assert not tpl_linked, f"Colecciones plantilla enlazadas a escena: {tpl_linked}"

    # 2. Zero Tmp_TWR_* anywhere
    rem_twr = [o.name for o in bpy.data.objects if o.name.startswith("Tmp_TWR_")]
    assert not rem_twr, f"Quedan objetos Tmp_TWR_*: {rem_twr}"

    # 3. TWR cleanliness across all M1_* collections & Piso 3 Z >= 13.10
    twr_hits = []
    high_m1 = []
    for cname in (
        "M1_PB_Ala_Este_Integrada",
        "M1_PA_Planta_Alta_Integrada",
        "M1_Piso2_APP_Integrado",
        "M1_Empalmes_y_Huecos",
    ):
        for o in bpy.data.collections[cname].objects:
            if o.type == "CAMERA":
                continue
            if o.type == "LIGHT":
                if o.location.z >= 13.10:
                    high_m1.append((cname, o.name, round(o.location.z, 3)))
                lp = (o.location.x, o.location.y, o.location.z)
                if (
                    TWR_INTERIOR_BOX[0] < lp[0] < TWR_INTERIOR_BOX[1]
                    and TWR_INTERIOR_BOX[2] < lp[1] < TWR_INTERIOR_BOX[3]
                    and TWR_INTERIOR_BOX[4] < lp[2] < TWR_INTERIOR_BOX[5]
                ):
                    twr_hits.append((cname, o.name, [round(v, 3) for v in lp]))
                continue
            bb = mesh_world_vert_bbox(o) if o.type == "MESH" else world_bbox(o)
            if bb is None:
                continue
            if bbox_intersects(bb, TWR_INTERIOR_BOX, eps=1e-3):
                twr_hits.append((cname, o.name, [round(v, 3) for v in bb]))
            if bb[5] >= 13.10:
                high_m1.append((cname, o.name, round(bb[5], 3)))
    assert not twr_hits, f"Objetos M1 invadiendo Cabina TWR: {twr_hits}"
    assert not high_m1, f"Objetos M1 con Z >= 13.10: {high_m1}"

    # 4. PB boundaries: Vano 0, Loggia South, East Juliett, High-Z (per world vertex on MESH)
    vano0_box = (0.02, 3.55, 0.02, 4.25, 0.05, 2.85)
    pb_violations = []
    for o in bpy.data.collections["M1_PB_Ala_Este_Integrada"].objects:
        if o.type in ("CAMERA", "LIGHT") or (o.type == "EMPTY" and o.instance_collection is None):
            continue
        if o.type == "MESH" and o.data and len(o.data.vertices) > 0:
            mw = o.matrix_world
            v_flags: dict[str, tuple[float, float, float]] = {}
            for v in o.data.vertices:
                wp = mw @ v.co
                vx, vy, vz = wp.x, wp.y, wp.z
                if 0.02 < vx < 3.55 and 0.02 < vy < 4.25 and 0.05 < vz < 2.85:
                    v_flags.setdefault("vano0", (round(vx, 3), round(vy, 3), round(vz, 3)))
                if vx > 3.55 and vy < 0.34:
                    v_flags.setdefault("loggia_south", (round(vx, 3), round(vy, 3), round(vz, 3)))
                if vy < 15.80 and vx > 29.24:
                    v_flags.setdefault("east_juliett", (round(vx, 3), round(vy, 3), round(vz, 3)))
                z_cap = 4.31 if (11.45 <= vx <= 24.41 and 0.34 <= vy <= 11.48) else 3.71
                if vz > z_cap:
                    v_flags.setdefault("high_z", (round(vx, 3), round(vy, 3), round(vz, 3)))
                if len(v_flags) == 4:
                    break
            for kind, pt in v_flags.items():
                pb_violations.append((kind, o.name, list(pt)))
        else:
            bb = world_bbox(o)
            if bb is None:
                continue
            if bbox_intersects(bb, vano0_box, eps=1e-3):
                pb_violations.append(("vano0", o.name, [round(v, 3) for v in bb]))
            if bb[1] > 3.55 and bb[2] < 0.34:
                pb_violations.append(("loggia_south", o.name, [round(v, 3) for v in bb]))
            if bb[2] < 15.80 and bb[1] > 29.24:
                pb_violations.append(("east_juliett", o.name, [round(v, 3) for v in bb]))
            z_cap = 4.31 if (11.45 <= bb[0] and bb[1] <= 24.41 and 0.34 <= bb[2] and bb[3] <= 11.48) else 3.71
            if bb[5] > z_cap:
                pb_violations.append(("high_z", o.name, [round(v, 3) for v in bb]))
    assert not pb_violations, f"Violaciones de frontera en PB Ala Este: {pb_violations[:10]}"

    # 4b. Non-crushed PB furniture check (flagpoles & Aula Juliett whiteboard)
    for pb_name in ("Mesh_2977", "Mesh_2981", "Mesh_4017", "Mesh_4018"):
        po = bpy.data.objects.get(pb_name)
        assert po is not None, f"Falta objeto PB requerido: {pb_name}"
        pbb = mesh_world_vert_bbox(po)
        assert pbb is not None and (pbb[1] - pbb[0]) >= 0.015 and (pbb[3] - pbb[2]) >= 0.015, (
            f"Objeto PB aplastado contra frontera: {pb_name} bb={pbb}"
        )

    # 5. PA boundaries: every object strictly inside its assigned cavity (+ 0.02 m tolerance)
    pa_violations = []
    for o in bpy.data.collections["M1_PA_Planta_Alta_Integrada"].objects:
        if o.type == "EMPTY" and o.instance_collection is None:
            continue
        wing = o.get("m1_wing")
        assert wing in PA_CAVITIES, f"Objeto PA sin m1_wing: {o.name}"
        cl = PA_CAVITIES[wing]["clamp"]
        bb = mesh_world_vert_bbox(o) if o.type == "MESH" else world_bbox(o)
        if bb is None:
            continue
        if (
            bb[0] < cl[0] - 0.02
            or bb[1] > cl[1] + 0.02
            or bb[2] < cl[2] - 0.02
            or bb[3] > cl[3] + 0.02
            or bb[4] < cl[4] - 0.02
            or bb[5] > cl[5] + 0.02
        ):
            pa_violations.append((wing, o.name, [round(v, 3) for v in bb], cl))
    assert not pa_violations, f"Violaciones de cavidad en Planta Alta: {pa_violations[:10]}"

    # 5b. Piso 2 Mirador semicircular contour & Baño inward door swing
    mirador_oob = []
    for cname in ("M1_Piso2_APP_Integrado", "M1_Empalmes_y_Huecos"):
        for o in bpy.data.collections[cname].objects:
            if o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
                continue
            mw = o.matrix_world
            for v in o.data.vertices:
                wp = mw @ v.co
                if wp.y > 33.30:
                    ell = ((wp.x + 2.90) / 2.95) ** 2 + (max(0.0, wp.y - 34.45) / 3.55) ** 2
                    if not (-5.855 <= wp.x <= 0.055 and ell <= 1.005):
                        mirador_oob.append((o.name, round(wp.x, 3), round(wp.y, 3), round(ell, 4)))
                        break
    assert not mirador_oob, f"Geometría fuera del contorno semicircular del Mirador: {mirador_oob}"

    bano_hoja = bpy.data.objects.get("Int7_Puerta_Bano_P2_Hoja")
    assert bano_hoja is not None
    bano_hoja_bb = mesh_world_vert_bbox(bano_hoja)
    assert bano_hoja_bb is not None and bano_hoja_bb[1] <= -3.52, (
        f"Int7_Puerta_Bano_P2_Hoja debe abatir hacia adentro (-X <= -3.52): {bano_hoja_bb}"
    )

    # 6. Zero missing external images
    unpacked = [
        (img.name, img.filepath)
        for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None
    ]
    # Pack now? Let pack_and_save pack all valid files, ensure any missing path was removed cleanly
    missing_paths = [
        (img.name, img.filepath)
        for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and not Path(bpy.path.abspath(img.filepath)).exists()
    ]
    assert not missing_paths, f"Imágenes externas faltantes tras limpieza: {missing_paths}"

    # 7. Camera count
    qa_cams = [o.name for o in bpy.data.collections["M1_Empalmes_y_Huecos"].objects if o.type == "CAMERA"]
    assert len(qa_cams) == 10, f"Se esperaban 10 cámaras QA M1, encontradas: {len(qa_cams)}"

    stats["assertions"] = {
        "m1_collections": [
            "M1_PB_Ala_Este_Integrada",
            "M1_PA_Planta_Alta_Integrada",
            "M1_Piso2_APP_Integrado",
            "M1_Empalmes_y_Huecos",
        ],
        "tmp_twr_remaining": 0,
        "twr_intrusions": 0,
        "pb_violations": 0,
        "pa_violations": 0,
        "mirador_oob": 0,
        "bano_door_inward_max_x": round(bano_hoja_bb[1], 4),
        "missing_images": 0,
        "unpacked_before_pack": len(unpacked),
    }


def main() -> int:
    ver = check_blender_36()
    print(f"[M1] Blender verificado: {ver}")
    paths = module_paths("M1", ensure_dirs=True)
    fachada_blend = PROJECT_ROOT / "escenas/escena_fachada_360.blend"

    bpy.ops.wm.open_mainfile(filepath=str(fachada_blend))
    scene = bpy.context.scene

    # Disable any initial auto-pack hiccups during mid-flight edits
    stats: dict[str, Any] = {"blender_version": ".".join(map(str, ver)), "carved": {}}

    col_pb = make_col("M1_PB_Ala_Este_Integrada")
    col_pa = make_col("M1_PA_Planta_Alta_Integrada")
    col_p2 = make_col("M1_Piso2_APP_Integrado")
    col_em = make_col("M1_Empalmes_y_Huecos")

    # Step 2: Clean 07_Respaldo_Interior_Temporal & PA blinds
    removed_twr = []
    for o in list(bpy.data.objects):
        if o.name.startswith("Tmp_TWR_"):
            removed_twr.append(o.name)
            bpy.data.objects.remove(o, do_unlink=True)
    hidden_respaldos = []
    for name in (
        "Tmp_Respaldo_Loggia_IUAC",
        "Tmp_Respaldo_PA_Central",
        "Tmp_Respaldo_PA_Airside",
        "Tmp_Respaldo_Airside",
        "PA_Central_Trasero",
        *(f"PA_Central_Vent_Fondo_{i}" for i in range(1, 6)),
        *(f"Int3B_MuroS_VanoFondo_{i}" for i in range(1, 5)),
        "Int3B_Puerta_Acceso_AB_Hoja",
        "Int3B_Puerta_Acceso_AB_Manilla",
        "Int3B_Puerta_Acceso_AB_Manilla_Placa",
        "Int3A_Puerta_Sec_Derecha_Hoja",
        "Int3A_Puerta_Sec_Derecha_Manilla",
        "Int3A_Puerta_Sec_Derecha_Manilla_Placa",
        "Int4_GNB_Puerta_Fondo_Hoja_L",
        "Int4_GNB_Puerta_Fondo_Hoja_R",
        "Int4_GNB_Puerta_Fondo_Marco_L",
        "Int4_GNB_Puerta_Fondo_Marco_R",
        "Int4_GNB_Puerta_Fondo_Marco_T",
        "Int4_GNB_Puerta_Fondo_PanelSup_L",
        "Int4_GNB_Puerta_Fondo_PanelSup_R",
        "Int4_GNB_Puerta_Fondo_Tirador_1",
        "Int4_GNB_Puerta_Fondo_Tirador_2",
    ):
        o = bpy.data.objects.get(name)
        if o is not None:
            o.hide_viewport = True
            o.hide_render = True
            hidden_respaldos.append(name)

    # Clamp Int3B_MuroS_Vano* trims to Y >= 2.13 (Y >= 2.165 so zero protrusion inside Alfa/PasAB/Bravo)
    clamped_vanos = []
    for vprefix in ("Int3B_MuroS_VanoJ_L_", "Int3B_MuroS_VanoJ_R_", "Int3B_MuroS_VanoSill_", "Int3B_MuroS_VanoHead_"):
        for idx_v in range(1, 5):
            vo = bpy.data.objects.get(f"{vprefix}{idx_v}")
            if vo is not None and vo.type == "MESH":
                if transform_mesh_vertices_world(vo, lambda x, y, z: (x, max(y, 2.165), z)):
                    clamped_vanos.append(vo.name)

    stats["respaldo_cleanup"] = {
        "removed_tmp_twr": sorted(removed_twr),
        "hidden_backdrops": hidden_respaldos,
        "clamped_int3b_vanos": clamped_vanos,
    }

    # Step 3: Carve cavities into Fachada 360 exterior/corridor shells
    carve_plan = [
        (
            "PA_Espina_Central",
            [
                (-3.88, -0.28, 4.55, 8.28, 4.45, 7.15),
                (-5.84, -0.28, 0.55, 4.12, 4.18, 4.27),
            ],
        ),
        ("PA_Espina_Este_Norte_Charlie", [(-0.28, -0.002, 4.96, 8.28, 4.45, 7.15)]),
        ("PA_Este_Aula_Charlie_Cuerpo", [(0.00, 4.45, 4.96, 8.28, 4.45, 7.15)]),
        ("Int3A_MuroN_Gris", [(-3.40, -2.50, 4.49, 4.61, 4.45, 6.55)]),
        ("Int3A_MuroN_Blanco", [(-3.40, -2.50, 4.49, 4.61, 4.45, 6.55)]),
        ("Int3A_MuroN_Rodapie", [(-3.40, -2.50, 4.49, 4.61, 4.45, 4.55)]),
        (
            "Piso2_Base_Bloque",
            [
                (-3.68, 0.06, 19.30, 21.24, 4.60, 7.72),
                (-3.68, 0.06, 21.24, 23.32, 4.60, 7.16),
                (0.05, 0.21, 19.85, 20.75, 6.35, 6.78),
            ],
        ),
        (
            "PA_Bloque_GNB_Norte",
            [
                (-27.54, -23.72, 14.32, 19.42, 4.44, 7.38),
                (-27.50, -22.84, 19.46, 23.41, 4.44, 7.52),
                (-27.648, -27.49, 20.42, 23.18, 5.68, 6.64),
            ],
        ),
        (
            "Int4_GNB_Muro_O_Gris",
            [
                (-23.73, -23.63, 15.145, 16.005, 4.46, 6.455),
                (-23.73, -23.63, 17.145, 18.005, 4.46, 6.455),
            ],
        ),
        (
            "Int4_GNB_Muro_O_Blanco",
            [
                (-23.73, -23.63, 15.145, 16.005, 4.46, 6.455),
                (-23.73, -23.63, 17.145, 18.005, 4.46, 6.455),
            ],
        ),
        ("Int4_GNB_Muro_N_Gris", [(-23.78, -22.96, 19.37, 19.47, 4.45, 6.56)]),
        ("Int4_GNB_Muro_N_Blanco", [(-23.78, -22.96, 19.37, 19.47, 4.45, 6.56)]),
        (
            "PA_Airside_Aula_Eco",
            [
                (-20.08, -6.28, 25.68, 30.52, 4.59, 7.16),
                (-19.16, -13.64, 30.38, 30.60, 5.69, 6.71),
                (-12.36, -6.84, 30.38, 30.60, 5.69, 6.71),
                (-9.40, -7.80, 30.42, 30.60, 6.38, 6.68),
                (-17.76, -15.64, 25.60, 25.82, 5.84, 6.71),
                (-13.16, -11.04, 25.60, 25.82, 5.84, 6.71),
            ],
        ),
        (
            "Torre_Antigua_Nucleo_Int",
            [
                (-5.78, -0.40, 27.42, 33.08, 4.60, 7.80),
                (-5.80, -4.00, 26.38, 27.42, 4.60, 7.10),
                (-5.78, -3.66, 25.86, 27.12, 8.06, 10.76),
            ],
        ),
        ("Int7_PasilloP2_MuroO", [(-3.66, -3.58, 26.08, 26.89, 8.06, 10.05)]),
        (
            "Int3B_Remate_Muro_O_Gris",
            [
                (-23.31, -23.21, 2.28, 3.08, 4.45, 6.52),
                (-23.31, -23.21, 4.20, 5.05, 4.45, 6.52),
            ],
        ),
        (
            "Int3B_Remate_Muro_O_Blanco",
            [
                (-23.31, -23.21, 2.28, 3.08, 4.45, 6.52),
                (-23.31, -23.21, 2.28, 3.08, 6.68, 7.12),
                (-23.31, -23.21, 4.20, 5.05, 4.45, 6.52),
            ],
        ),
        (
            "Int3B_Remate_Rodapie_O",
            [
                (-23.23, -23.19, 2.28, 3.08, 4.45, 4.55),
                (-23.23, -23.19, 4.20, 5.05, 4.45, 4.55),
            ],
        ),
        ("Int3B_MuroS_Gris", [(-13.43, -12.47, 2.15, 2.29, 4.46, 6.53)]),
        ("Int3B_MuroS_Blanco_Inf", [(-13.43, -12.47, 2.15, 2.29, 4.46, 6.53)]),
        ("Int3B_MuroS_Pilar_3", [(-13.43, -12.47, 2.15, 2.29, 6.20, 6.53)]),
        ("Int3B_MuroS_VanoJ_L_2", [(-13.43, -12.47, 2.15, 2.29, 6.20, 6.53)]),
        ("Int3B_MuroS_VanoSill_2", [(-13.43, -12.47, 2.15, 2.29, 6.18, 6.53)]),
        ("Int3B_MuroS_Rodapie", [(-13.43, -12.47, 2.15, 2.29, 4.45, 4.56)]),
        ("Int5A_P12_MuroN_Fondo", [(-5.73, -4.23, 26.36, 26.46, 4.61, 6.68)]),
    ]
    for obj_name, cuts in carve_plan:
        ob = bpy.data.objects[obj_name]
        cnt = 0
        for cbox in cuts:
            cnt += carve_box_from_mesh(ob, cbox)
        stats["carved"][obj_name] = {"cuts": len(cuts), "islands_carved": cnt, "final_bbox": [round(v, 3) for v in (mesh_world_vert_bbox(ob) or [])]}

    curvo_bb = carve_curved_pa2_block(col_em)
    stats["carved"]["PA_Bloque_Curvo_Oeste"] = {"method": "BOOLEAN_EXACT", "final_bbox": [round(v, 3) for v in curvo_bb]}

    pb_losa_bb = carve_bool_exact(
        bpy.data.objects["PB_Losa_Cubierta_Principal"],
        [(-5.84, 0.00, 0.20, 4.12, 3.35, 3.85)],
        col_em,
        "HallPB",
    )
    stats["carved"]["PB_Losa_Cubierta_Principal"] = {"method": "BOOLEAN_EXACT", "final_bbox": [round(v, 3) for v in pb_losa_bb]}

    talud_bb = carve_bool_exact(
        bpy.data.objects["PA_Charlie_Transicion_Talud"],
        [(-5.98, -3.82, 8.35, 9.45, 4.40, 7.22)],
        col_em,
        "Pasillo12",
    )
    stats["carved"]["PA_Charlie_Transicion_Talud"] = {"method": "BOOLEAN_EXACT", "final_bbox": [round(v, 3) for v in talud_bb]}

    fascia = bpy.data.objects.get("Int2_Fascia_Llegada_Bot")
    if fascia is not None and fascia.type == "MESH":
        ensure_unique_mesh(fascia)
        mw_f = fascia.matrix_world.copy()
        inv_mw_f = mw_f.inverted()
        for v in fascia.data.vertices:
            wp = mw_f @ v.co
            if wp.y < 0.55:
                wp.y = 0.55
            wp.z += 0.09
            v.co = inv_mw_f @ wp
        fascia.data.update()
        stats["carved"]["Int2_Fascia_Llegada_Bot"] = {"adjusted_bbox": [round(v, 3) for v in (mesh_world_vert_bbox(fascia) or [])]}

    # Steps 4, 5, 6, 7
    assemble_pb_ala_este(col_pb, stats)
    assemble_planta_alta(col_pa, stats)
    complete_piso2(col_p2, stats)
    build_thresholds_and_cameras(col_em, stats)

    # Set default active camera to Hero/QA_01 and native 1080p Filmic for Colab A100
    scene.camera = bpy.data.objects["Cam_M1_QA_01_Corte_Isometrico"]
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "Filmic"

    optimize_scene_memory_lossless(stats)
    stats["deduplication"] = deduplicate_identical_packed_images()
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    # Step 8: Hard assertions & save
    run_hard_assertions(stats)

    out_blend = paths["blend_out"]
    pack_and_save(out_blend, purge_orphans=True, compress=True)
    # Post-save pack check
    still_unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None
    ]
    assert not still_unpacked, f"Imágenes sin empaquetar tras pack_and_save: {still_unpacked}"
    stats["output_blend"] = str(out_blend)
    stats["output_blend_bytes"] = out_blend.stat().st_size

    STATS_OUT_DEFAULT.parent.mkdir(parents=True, exist_ok=True)
    STATS_OUT_DEFAULT.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[M1] Ensamblaje completado OK -> {out_blend} ({out_blend.stat().st_size / (1024*1024):.1f} MiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
