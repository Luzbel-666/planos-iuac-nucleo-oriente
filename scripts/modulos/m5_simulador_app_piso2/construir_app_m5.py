"""
scripts/modulos/m5_simulador_app_piso2/construir_app_m5.py

Construye la reforma arquitectónica integral y el equipamiento completo del
Simulador de Control de Aproximación (APP / TRACON, Piso 2 — Zona 8) usando
mobiliario real de BlenderKit (`is_free:true`), Poly Haven CC0 y ambientCG CC0,
100% compatible con Blender 3.6.23 LTS, cero WebP y origen (0,0,0) exacto para
encaje 1:1 en INT_A dentro de X[-5.80,-0.18] Y[27.25,33.10] Z[8.06,11.40].

Colecciones:
  - M5_Base_Clonada_Piso2_APP     (envolvente extraída, sin ventana ni restos antiguos)
  - M5_APP_Reforma_Arquitectonica (importable 1:1 en INT_A)
  - M5_APP_Simulador_Interior     (importable 1:1 en INT_A)
  - M5_APP_Iluminacion_y_Camaras  (penumbra sala radar + 9 cámaras QA)

Uso:
  /home/antigravity/tools/blender-3.6.23-linux-x64/blender --factory-startup -b \
      --python-exit-code 1 --python scripts/modulos/m5_simulador_app_piso2/construir_app_m5.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, make_col, pack_and_save

WORK_DIR = PROJECT_ROOT / "escenas" / "trabajo" / "M5_simulador_app_piso2"
BASE_BLEND = WORK_DIR / "base_clonada_app_piso2.blend"
OUT_BLEND = WORK_DIR / "escena_app_simulador_m5.blend"
TEX_DIR = PROJECT_ROOT / "escenas" / "assets" / "textures" / "m5_app"
PBR_DIR = TEX_DIR / "pbr_cc0"
MODELS_DIR = PROJECT_ROOT / "escenas" / "assets" / "models" / "m5_app"
MANIFEST_PATH = MODELS_DIR / "manifest_assets_m5.json"

COL_BASE = "M5_Base_Clonada_Piso2_APP"
COL_ARQ = "M5_APP_Reforma_Arquitectonica"
COL_INT = "M5_APP_Simulador_Interior"
COL_CAM = "M5_APP_Iluminacion_y_Camaras"

# Cotas exactas de la Sala APP (100% dentro de X[-5.80,-0.18], Y[27.25,33.10], Z[8.06,11.40])
X0, X1 = -5.80, -0.18
Y0, Y1 = 27.25, 33.10
Z_BOT = 8.066
Z_FLOOR = 8.076  # +12 mm sobre Int7_APP_Piso (8.064) -> 0 z-fighting en INT_A
Z_WAINSCOT = 10.35
Z_CEIL = 10.96
Z_COVE_TOP = 11.18
Z_TOP = 11.35
WALL_T = 0.07

XI0, XI1 = X0 + WALL_T, X1 - WALL_T  # -5.73, -0.25
YI0, YI1 = Y0 + WALL_T, Y1 - WALL_T  # 27.32, 33.03

Z_DESK = Z_FLOOR + 0.74   # 8.816 m (consola ATC)
Z_SHELF = Z_FLOOR + 1.38  # 9.456 m (repisa elevada doble nivel consola ATC)


# ---------------------------------------------------------------------------
# Utilidades PBR Blender 3.6.23 LTS (Principled BSDF por n.type)
# ---------------------------------------------------------------------------
def _set_sock(bsdf: bpy.types.Node, names: tuple[str, ...], val: Any) -> None:
    for nm in names:
        s = bsdf.inputs.get(nm)
        if s is not None:
            s.default_value = val
            return


def _load_img(path: Path, colorspace: str) -> bpy.types.Image:
    ex = bpy.data.images.get(path.name)
    im = ex if ex is not None else bpy.data.images.load(str(path), check_existing=True)
    im.colorspace_settings.name = colorspace
    return im


def _new_bsdf_mat(name: str) -> tuple[bpy.types.Material, bpy.types.NodeTree, bpy.types.Node]:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nt, bsdf


def make_solid_mat(
    name: str,
    color: tuple[float, float, float],
    roughness: float = 0.5,
    metallic: float = 0.0,
    specular: float = 0.5,
    clearcoat: float = 0.0,
    alpha: float = 1.0,
    emission: tuple[float, float, float] | None = None,
    emission_strength: float = 0.0,
    bump_scale: float | None = None,
    bump_strength: float = 0.04,
) -> bpy.types.Material:
    mat, nt, bsdf = _new_bsdf_mat(name)
    _set_sock(bsdf, ("Base Color",), (*color, 1.0))
    _set_sock(bsdf, ("Roughness",), roughness)
    _set_sock(bsdf, ("Metallic",), metallic)
    _set_sock(bsdf, ("Specular", "Specular IOR Level"), specular)
    _set_sock(bsdf, ("Clearcoat", "Coat Weight"), clearcoat)
    _set_sock(bsdf, ("Alpha",), alpha)
    if emission is not None and emission_strength > 0.0:
        _set_sock(bsdf, ("Emission", "Emission Color"), (*emission, 1.0))
        _set_sock(bsdf, ("Emission Strength",), emission_strength)
    if alpha < 0.999:
        mat.blend_method = "BLEND"
        mat.shadow_method = "HASHED"
    if bump_scale is not None:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-560, -220)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.location = (-360, -220)
        ns.inputs["Scale"].default_value = bump_scale
        ns.inputs["Detail"].default_value = 5.0
        bp = nt.nodes.new("ShaderNodeBump")
        bp.location = (-120, -220)
        bp.inputs["Strength"].default_value = bump_strength
        bp.inputs["Distance"].default_value = 0.004
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        nt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_pbr_tex_mat(
    name: str,
    diff_path: Path | None = None,
    rough_path: Path | None = None,
    metal_path: Path | None = None,
    normal_path: Path | None = None,
    bump_path: Path | None = None,
    ao_path: Path | None = None,
    tint_rgb: tuple[float, float, float] | None = None,
    tint_mix: float = 0.0,
    rough_val: float = 0.5,
    metal_val: float = 0.0,
    specular: float = 0.45,
    bump_strength: float = 0.14,
    normal_strength: float = 0.6,
    scale_uv: float = 1.0,
    base_rgb: tuple[float, float, float] = (0.5, 0.5, 0.5),
) -> bpy.types.Material:
    mat, nt, bsdf = _new_bsdf_mat(name)
    _set_sock(bsdf, ("Metallic",), metal_val)
    _set_sock(bsdf, ("Specular", "Specular IOR Level"), specular)
    _set_sock(bsdf, ("Roughness",), rough_val)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-960, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-760, 0)
    mp.inputs["Scale"].default_value = (scale_uv, scale_uv, scale_uv)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    color_out = None
    if diff_path and diff_path.is_file():
        tex_d = nt.nodes.new("ShaderNodeTexImage")
        tex_d.location = (-460, 260)
        tex_d.image = _load_img(diff_path, "sRGB")
        nt.links.new(mp.outputs["Vector"], tex_d.inputs["Vector"])
        color_out = tex_d.outputs["Color"]

    if color_out is not None and tint_rgb is not None and tint_mix > 0.0:
        mx = nt.nodes.new("ShaderNodeMixRGB")
        mx.location = (-160, 260)
        mx.blend_type = "MIX"
        mx.inputs["Fac"].default_value = tint_mix
        mx.inputs["Color2"].default_value = (*tint_rgb, 1.0)
        nt.links.new(color_out, mx.inputs["Color1"])
        color_out = mx.outputs["Color"]

    if color_out is not None and ao_path and ao_path.is_file():
        tex_ao = nt.nodes.new("ShaderNodeTexImage")
        tex_ao.location = (-460, 480)
        tex_ao.image = _load_img(ao_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_ao.inputs["Vector"])
        mx_ao = nt.nodes.new("ShaderNodeMixRGB")
        mx_ao.location = (-20, 320)
        mx_ao.blend_type = "MULTIPLY"
        mx_ao.inputs["Fac"].default_value = 0.45
        nt.links.new(color_out, mx_ao.inputs["Color1"])
        nt.links.new(tex_ao.outputs["Color"], mx_ao.inputs["Color2"])
        color_out = mx_ao.outputs["Color"]

    if color_out is not None:
        nt.links.new(color_out, bsdf.inputs["Base Color"])
    else:
        _set_sock(bsdf, ("Base Color",), (*(tint_rgb or base_rgb), 1.0))

    if rough_path and rough_path.is_file():
        tex_r = nt.nodes.new("ShaderNodeTexImage")
        tex_r.location = (-460, 0)
        tex_r.image = _load_img(rough_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_r.inputs["Vector"])
        nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

    if metal_path and metal_path.is_file():
        tex_m = nt.nodes.new("ShaderNodeTexImage")
        tex_m.location = (-460, -240)
        tex_m.image = _load_img(metal_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_m.inputs["Vector"])
        nt.links.new(tex_m.outputs["Color"], bsdf.inputs["Metallic"])

    if normal_path and normal_path.is_file():
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.location = (-460, -480)
        tex_n.image = _load_img(normal_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_n.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-140, -480)
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    elif bump_path and bump_path.is_file():
        tex_b = nt.nodes.new("ShaderNodeTexImage")
        tex_b.location = (-460, -480)
        tex_b.image = _load_img(bump_path, "Non-Color")
        nt.links.new(mp.outputs["Vector"], tex_b.inputs["Vector"])
        bp = nt.nodes.new("ShaderNodeBump")
        bp.location = (-140, -480)
        bp.inputs["Strength"].default_value = bump_strength
        bp.inputs["Distance"].default_value = 0.005
        nt.links.new(tex_b.outputs["Color"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_emissive_screen_mat(
    name: str,
    img_path: Path,
    emission_strength: float = 1.85,
    roughness: float = 0.22,
    specular: float = 0.14,
) -> bpy.types.Material:
    mat, nt, bsdf = _new_bsdf_mat(name)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-380, 120)
    tex.image = _load_img(img_path, "sRGB")
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    em_sock = bsdf.inputs.get("Emission") or bsdf.inputs.get("Emission Color")
    nt.links.new(tex.outputs["Color"], em_sock)
    _set_sock(bsdf, ("Emission Strength",), emission_strength)
    _set_sock(bsdf, ("Roughness",), roughness)
    _set_sock(bsdf, ("Specular", "Specular IOR Level"), specular)
    _set_sock(bsdf, ("Metallic",), 0.0)
    return mat


def make_graphic_panel_mat(
    name: str,
    img_path: Path,
    roughness: float = 0.34,
    metallic: float = 0.15,
    emission_path: Path | None = None,
    emission_strength: float = 0.0,
) -> bpy.types.Material:
    mat, nt, bsdf = _new_bsdf_mat(name)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-380, 120)
    tex.image = _load_img(img_path, "sRGB")
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    _set_sock(bsdf, ("Roughness",), roughness)
    _set_sock(bsdf, ("Metallic",), metallic)
    _set_sock(bsdf, ("Specular", "Specular IOR Level"), 0.42)
    if emission_path and emission_path.is_file() and emission_strength > 0.0:
        tex_e = nt.nodes.new("ShaderNodeTexImage")
        tex_e.location = (-380, -180)
        tex_e.image = _load_img(emission_path, "sRGB")
        em_sock = bsdf.inputs.get("Emission") or bsdf.inputs.get("Emission Color")
        nt.links.new(tex_e.outputs["Color"], em_sock)
        _set_sock(bsdf, ("Emission Strength",), emission_strength)
    elif emission_strength > 0.0:
        em_sock = bsdf.inputs.get("Emission") or bsdf.inputs.get("Emission Color")
        nt.links.new(tex.outputs["Color"], em_sock)
        _set_sock(bsdf, ("Emission Strength",), emission_strength)
    return mat


# ---------------------------------------------------------------------------
# Utilidades de Geometría y UV
# ---------------------------------------------------------------------------
def apply_box_uv(me: bpy.types.Mesh, tile_m: float = 1.0) -> None:
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uv_layer = me.uv_layers.active.data
    for poly in me.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv_layer[li].uv = (v.x / tile_m, v.y / tile_m)
            elif ax >= ay:
                uv_layer[li].uv = (v.y / tile_m, v.z / tile_m)
            else:
                uv_layer[li].uv = (v.x / tile_m, v.z / tile_m)


def tag_obj(
    obj: bpy.types.Object,
    group: str | None = None,
    support: str | None = None,
    expected_min_z: float | None = None,
) -> bpy.types.Object:
    if group is not None:
        obj["m5_group"] = group
    if support is not None:
        obj["m5_support"] = support
    if expected_min_z is not None:
        obj["m5_expected_min_z"] = float(expected_min_z)
    return obj


def add_box(
    col: bpy.types.Collection,
    name: str,
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
    mat: bpy.types.Material,
    bevel: float = 0.0,
    tile_m: float = 1.2,
    group: str | None = None,
    support: str | None = None,
    expected_min_z: float | None = None,
) -> bpy.types.Object:
    bm = bmesh.new()
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    dx, dy, dz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
    bmesh.ops.create_cube(
        bm, size=1.0, matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((dx, dy, dz, 1.0))
    )
    if bevel > 0.0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    apply_box_uv(me, tile_m=tile_m)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return tag_obj(ob, group=group, support=support, expected_min_z=expected_min_z)


def add_cyl(
    col: bpy.types.Collection,
    name: str,
    p0: Vector,
    p1: Vector,
    radius: float,
    mat: bpy.types.Material,
    segs: int = 16,
    group: str | None = None,
    support: str | None = None,
) -> bpy.types.Object:
    vec = p1 - p0
    length = vec.length
    mid = 0.5 * (p0 + p1)
    rot = vec.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=length,
        matrix=Matrix.Translation(mid) @ rot,
    )
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    apply_box_uv(me, tile_m=0.5)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return tag_obj(ob, group=group, support=support)


def add_uv_quad(
    col: bpy.types.Collection,
    name: str,
    bl: Vector, br: Vector, tr: Vector, tl: Vector,
    mat: bpy.types.Material,
    group: str | None = None,
    support: str | None = None,
) -> bpy.types.Object:
    me = bpy.data.meshes.new(name)
    me.from_pydata([bl, br, tr, tl], [], [(0, 1, 2, 3)])
    me.update()
    uv = me.uv_layers.new(name="UVMap").data
    uv[0].uv = (0.0, 0.0)
    uv[1].uv = (1.0, 0.0)
    uv[2].uv = (1.0, 1.0)
    uv[3].uv = (0.0, 1.0)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return tag_obj(ob, group=group, support=support)


# ---------------------------------------------------------------------------
# Biblioteca de Activos Reales BlenderKit / Poly Haven / Drive (con Filtrado & Instancing)
# ---------------------------------------------------------------------------
class AssetLibrary:
    def __init__(self, manifest_path: Path) -> None:
        self.manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.templates: dict[str, tuple[list[tuple[bpy.types.Mesh, Matrix]], tuple[float, float, float], Vector]] = {}

    def _load_template(
        self,
        key: str,
        *,
        include_names: tuple[str, ...] | None = None,
        exclude_prefixes: tuple[str, ...] = (),
        pre_rot_euler_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
        max_verts: int = 35000,
    ) -> tuple[list[tuple[bpy.types.Mesh, Matrix]], tuple[float, float, float], Vector]:
        cache_key = f"{key}|{include_names}|{exclude_prefixes}|{pre_rot_euler_deg}"
        if cache_key in self.templates:
            return self.templates[cache_key]

        info = self.manifest["models"][key]
        path = PROJECT_ROOT / info.get("entry", info.get("path"))
        before_objs = set(bpy.data.objects)
        if path.suffix.lower() in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=str(path))
        elif path.suffix.lower() == ".blend":
            with bpy.data.libraries.load(str(path), link=False) as (df, dt):
                dt.objects = [n for n in df.objects]
            for o in dt.objects:
                if o is not None:
                    bpy.context.scene.collection.objects.link(o)
        else:
            raise RuntimeError(f"Formato no soportado: {path}")

        bpy.context.view_layer.update()
        new_objs = [o for o in bpy.data.objects if o not in before_objs]
        meshes = []
        for o in new_objs:
            if o.type != "MESH" or not o.data or len(o.data.vertices) == 0:
                continue
            if include_names is not None and o.name not in include_names:
                continue
            if exclude_prefixes and any(o.name.startswith(px) for px in exclude_prefixes):
                continue
            meshes.append(o)

        if not meshes:
            raise RuntimeError(f"Asset '{key}' quedó sin mallas tras filtros include={include_names} exclude={exclude_prefixes}")

        total_v = sum(len(o.data.vertices) for o in meshes)
        if total_v > max_verts:
            ratio = max(0.08, min(0.85, max_verts / float(total_v)))
            print(f"  [decimate] {key}: {total_v} verts -> ratio {ratio:.3f}")
            for o in meshes:
                if len(o.data.vertices) < 1200:
                    continue
                mod = o.modifiers.new(name="M5Dec", type="DECIMATE")
                mod.ratio = ratio
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.select_all(action="DESELECT")
                o.select_set(True)
                try:
                    bpy.ops.object.modifier_apply(modifier=mod.name)
                except Exception:
                    o.modifiers.remove(mod)

        pre_rot = Euler(tuple(math.radians(a) for a in pre_rot_euler_deg), "XYZ").to_matrix().to_4x4()
        xs, ys, zs = [], [], []
        for o in meshes:
            m_eff = pre_rot @ o.matrix_world
            for c in o.bound_box:
                p = m_eff @ Vector(c)
                xs.append(p.x); ys.append(p.y); zs.append(p.z)
        center_xy = Vector((0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), min(zs)))
        dims = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))

        entries: list[tuple[bpy.types.Mesh, Matrix]] = []
        for o in meshes:
            me = o.data
            for mat in me.materials:
                if mat and mat.use_nodes and mat.node_tree:
                    for nd in mat.node_tree.nodes:
                        if nd.type == "TEX_IMAGE" and nd.image and nd.image.filepath.lower().endswith(".webp"):
                            raise RuntimeError(f"WebP detectado en {key}: {nd.image.name}")
            norm_mat = Matrix.Translation(-center_xy) @ pre_rot @ o.matrix_world
            me.use_fake_user = True
            entries.append((me, norm_mat))

        for o in new_objs:
            bpy.data.objects.remove(o, do_unlink=True)

        self.templates[cache_key] = (entries, dims, center_xy)
        return self.templates[cache_key]

    def place_instance(
        self,
        col: bpy.types.Collection,
        key: str,
        name_prefix: str,
        pos_xyz: tuple[float, float, float],
        rot_z_deg: float = 0.0,
        target_height: float | None = None,
        target_width_x: float | None = None,
        scale_xyz: tuple[float, float, float] | None = None,
        group: str | None = None,
        support: str | None = None,
        expected_min_z: float | None = None,
        include_names: tuple[str, ...] | None = None,
        exclude_prefixes: tuple[str, ...] = (),
        pre_rot_euler_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
        max_verts: int = 35000,
        mat_override_fn: Any = None,
    ) -> list[bpy.types.Object]:
        entries, dims, _ = self._load_template(
            key,
            include_names=include_names,
            exclude_prefixes=exclude_prefixes,
            pre_rot_euler_deg=pre_rot_euler_deg,
            max_verts=max_verts,
        )
        if scale_xyz is not None:
            sx, sy, sz = scale_xyz
        elif target_height is not None and dims[2] > 1e-5:
            s = target_height / dims[2]
            sx = sy = sz = s
        elif target_width_x is not None and dims[0] > 1e-5:
            s = target_width_x / dims[0]
            sx = sy = sz = s
        else:
            sx = sy = sz = 1.0

        world_m = (
            Matrix.Translation(Vector(pos_xyz))
            @ Euler((0.0, 0.0, math.radians(rot_z_deg)), "XYZ").to_matrix().to_4x4()
            @ Matrix.Diagonal((sx, sy, sz, 1.0))
        )
        placed: list[bpy.types.Object] = []
        for idx, (me, local_m) in enumerate(entries):
            me_use = me
            if mat_override_fn is not None:
                me_use = me.copy()
                mat_override_fn(me_use)
            ob = bpy.data.objects.new(f"{name_prefix}_{idx:02d}", me_use)
            ob.matrix_world = world_m @ local_m
            col.objects.link(ob)
            tag_obj(ob, group=group or name_prefix, support=support, expected_min_z=expected_min_z)
            placed.append(ob)
        return placed

    def cleanup_fake_users(self) -> None:
        for entries, _, _ in self.templates.values():
            for me, _ in entries:
                me.use_fake_user = False


def get_group_bounds(objs: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    bpy.context.view_layer.update()
    xs, ys, zs = [], [], []
    for o in objs:
        if o.type != "MESH" or not o.data:
            continue
        mw = o.matrix_world
        for v in o.data.vertices:
            p = mw @ v.co
            xs.append(p.x); ys.append(p.y); zs.append(p.z)
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def _recolor_atc_chair_by_keywords(me: bpy.types.Mesh, mat_fabric_red: bpy.types.Material) -> None:
    """Tinta partes tapizadas de bk_atc_chair a rojo institucional preservando estructura negra/metal."""
    for i, m in enumerate(me.materials):
        if m is None:
            continue
        low = m.name.lower()
        if any(k in low for k in ("metal", "chrome", "steel", "palstic", "plastic", "wheel", "tyre", "caster", "aluminum", "grey_iron", "bolt", "screw")):
            continue
        me.materials[i] = mat_fabric_red


def _recolor_inst_desk(me: bpy.types.Mesh, mat_dark_lam: bpy.types.Material, mat_metal_dark: bpy.types.Material) -> None:
    """Armoniza bk_inst_desk con el tema grafito/carbón anti-reflejo TRACON."""
    for i, m in enumerate(me.materials):
        if m is None:
            continue
        low = m.name.lower()
        if "handle" in low or "metal" in low or "slideway" in low or "hinge" in low:
            me.materials[i] = mat_metal_dark
        else:
            me.materials[i] = mat_dark_lam


def _recolor_eval_chair_dark(me: bpy.types.Mesh, mat_leather_dark: bpy.types.Material, mat_metal: bpy.types.Material) -> None:
    """Preserva el acabado real de la silla de cuero negro/cromo de BlenderKit."""
    for i, m in enumerate(me.materials):
        if m is None:
            continue
        low = m.name.lower()
        if "chrome" in low or "metal" in low or "steel" in low:
            me.materials[i] = mat_metal
        elif "leather" in low:
            me.materials[i] = mat_leather_dark


# ---------------------------------------------------------------------------
# Materiales PBR
# ---------------------------------------------------------------------------
def build_materials() -> dict[str, bpy.types.Material]:
    pbr_pl = PBR_DIR / "Plaster001"
    pbr_m49 = PBR_DIR / "Metal049A"
    pbr_m46 = PBR_DIR / "Metal046B"
    pbr_p12 = PBR_DIR / "Plastic012A"
    pbr_f82 = PBR_DIR / "Fabric082A"

    mats: dict[str, bpy.types.Material] = {}
    mats["piso_porcelanato"] = make_pbr_tex_mat(
        "M5_Piso_Porcelanato_Gris",
        diff_path=TEX_DIR / "m5_porcelanato_gris_diff.png",
        rough_path=TEX_DIR / "m5_porcelanato_gris_rough.png",
        bump_path=TEX_DIR / "m5_porcelanato_gris_bump.png",
        specular=0.28,
        bump_strength=0.14,
        scale_uv=1.0,
    )
    mats["zocalo_gris"] = make_solid_mat("M5_Zocalo_Gris_Mate", (0.19, 0.21, 0.24), roughness=0.45, specular=0.32)
    mats["muro_azul_pizarra"] = make_pbr_tex_mat(
        "M5_Muro_Azul_Pizarra_Mate",
        diff_path=pbr_pl / "Plaster001_2K-JPG_Color.jpg",
        rough_path=pbr_pl / "Plaster001_2K-JPG_Roughness.jpg",
        normal_path=pbr_pl / "Plaster001_2K-JPG_NormalGL.jpg",
        tint_rgb=(0.21, 0.30, 0.40),
        tint_mix=0.88,
        specular=0.20,
        normal_strength=0.24,
        scale_uv=1.4,
    )
    mats["muro_gris_sup"] = make_pbr_tex_mat(
        "M5_Muro_Gris_Superior_Mate",
        diff_path=pbr_pl / "Plaster001_2K-JPG_Color.jpg",
        rough_path=pbr_pl / "Plaster001_2K-JPG_Roughness.jpg",
        normal_path=pbr_pl / "Plaster001_2K-JPG_NormalGL.jpg",
        tint_rgb=(0.56, 0.59, 0.63),
        tint_mix=0.84,
        specular=0.18,
        normal_strength=0.20,
        scale_uv=1.4,
    )
    mats["cajetin_acero"] = make_solid_mat("M5_Cajetin_Acero_Gris", (0.54, 0.57, 0.61), roughness=0.40, metallic=0.35, specular=0.45)
    mats["plafon_acustico"] = make_pbr_tex_mat(
        "M5_Plafon_Acustico_60x60",
        diff_path=TEX_DIR / "m5_plafon_acustico_60_diff.png",
        bump_path=TEX_DIR / "m5_plafon_acustico_60_bump.png",
        rough_val=0.86,
        specular=0.12,
        bump_strength=0.18,
        scale_uv=1.0,
    )
    mats["techo_grid"] = make_solid_mat("M5_Techo_Reticula_Blanca", (0.72, 0.74, 0.77), roughness=0.45, metallic=0.15)
    mats["metal_cepillado"] = make_pbr_tex_mat(
        "M5_Acero_Cepillado_Inox",
        diff_path=pbr_m49 / "Metal049A_1K-JPG_Color.jpg",
        rough_path=pbr_m49 / "Metal049A_1K-JPG_Roughness.jpg",
        metal_path=pbr_m49 / "Metal049A_1K-JPG_Metalness.jpg",
        normal_path=pbr_m49 / "Metal049A_1K-JPG_NormalGL.jpg",
        normal_strength=0.35,
        scale_uv=1.0,
    )
    mats["metal_grafito"] = make_pbr_tex_mat(
        "M5_Acero_Grafito_Consola",
        diff_path=pbr_m46 / "Metal046B_1K-JPG_Color.jpg",
        rough_path=pbr_m46 / "Metal046B_1K-JPG_Roughness.jpg",
        metal_path=pbr_m46 / "Metal046B_1K-JPG_Metalness.jpg",
        normal_path=pbr_m46 / "Metal046B_1K-JPG_NormalGL.jpg",
        tint_rgb=(0.075, 0.082, 0.092),
        tint_mix=0.72,
        normal_strength=0.25,
        scale_uv=1.2,
    )
    mats["laminado_oscuro"] = make_pbr_tex_mat(
        "M5_Laminado_Oscuro_Antireflejo",
        diff_path=pbr_p12 / "Plastic012A_1K-JPG_Color.jpg",
        rough_path=pbr_p12 / "Plastic012A_1K-JPG_Roughness.jpg",
        normal_path=pbr_p12 / "Plastic012A_1K-JPG_NormalGL.jpg",
        tint_rgb=(0.068, 0.073, 0.082),
        tint_mix=0.80,
        specular=0.22,
        normal_strength=0.18,
        scale_uv=1.6,
    )
    mats["bolster_negro"] = make_solid_mat("M5_Borde_Acolchado_Poliuretano", (0.04, 0.042, 0.048), roughness=0.68, specular=0.25, bump_scale=120.0, bump_strength=0.05)
    mats["madera_puerta"] = make_solid_mat("M5_Puerta_Madera_Tecnica", (0.14, 0.09, 0.06), roughness=0.44, specular=0.35, bump_scale=45.0, bump_strength=0.04)
    mats["puerta_metal_d6"] = make_solid_mat("M5_Puerta_Metal_D6", (0.13, 0.145, 0.165), roughness=0.38, metallic=0.62)
    mats["vidrio_ahumado"] = make_solid_mat("M5_Vidrio_Ahumado_Rack", (0.06, 0.09, 0.12), roughness=0.08, metallic=0.05, alpha=0.34, specular=0.65)
    mats["vidrio_mirilla"] = make_solid_mat("M5_Vidrio_Esmerilado_D6", (0.58, 0.66, 0.72), roughness=0.48, alpha=0.52)
    mats["tela_roja_atc"] = make_pbr_tex_mat(
        "M5_Tela_Roja_Institucional_ATC",
        diff_path=pbr_f82 / "Fabric082A_1K-JPG_Color.jpg",
        rough_path=pbr_f82 / "Fabric082A_1K-JPG_Roughness.jpg",
        normal_path=pbr_f82 / "Fabric082A_1K-JPG_NormalGL.jpg",
        ao_path=pbr_f82 / "Fabric082A_1K-JPG_AmbientOcclusion.jpg",
        tint_rgb=(0.56, 0.045, 0.055),
        tint_mix=0.88,
        specular=0.18,
        normal_strength=0.45,
        scale_uv=3.0,
    )
    mats["cuero_negro"] = make_solid_mat("M5_Cuero_Negro_Ejecutivo", (0.045, 0.048, 0.054), roughness=0.42, specular=0.35, bump_scale=160.0, bump_strength=0.06)
    mats["led_foseado"] = make_solid_mat("M5_LED_Foseado_Indirecto", (0.85, 0.92, 1.0), roughness=0.2, emission=(0.82, 0.91, 1.0), emission_strength=2.4)
    mats["led_tarea"] = make_solid_mat("M5_LED_Tarea_Consola", (1.0, 0.95, 0.86), roughness=0.2, emission=(1.0, 0.94, 0.84), emission_strength=2.2)
    mats["trackball_esfera"] = make_solid_mat("M5_Trackball_Esfera_Cian", (0.12, 0.30, 0.46), roughness=0.10, clearcoat=0.85, specular=0.65)
    mats["rfid_led"] = make_solid_mat("M5_RFID_LED_Verde", (0.1, 0.9, 0.4), roughness=0.2, emission=(0.15, 1.0, 0.45), emission_strength=2.5)
    mats["goma_negra"] = make_solid_mat("M5_Goma_Negra", (0.03, 0.03, 0.035), roughness=0.72)

    # Cartelería aeronáutica gigante y señalética (2K PNG, sRGB, acabado papel/vinilo mate anti-reflejo)
    mats["mapa_aip_ven"] = make_graphic_panel_mat("M5_Mapa_AIP_Venezuela", TEX_DIR / "m5_mapa_aip_venezuela.png", roughness=0.52, metallic=0.0, emission_strength=0.01)
    mats["cartelera_tma_bcn"] = make_graphic_panel_mat("M5_Cartelera_TMA_Barcelona", TEX_DIR / "m5_cartelera_tma_barcelona.png", roughness=0.52, metallic=0.0, emission_strength=0.01)
    mats["senal_restringida"] = make_graphic_panel_mat("M5_Senal_Area_Restringida", TEX_DIR / "m5_senal_area_restringida.png", roughness=0.35, metallic=0.05)
    mats["senal_exit"] = make_graphic_panel_mat("M5_Senal_Salida_Exit", TEX_DIR / "m5_senal_salida_exit.png", roughness=0.22, metallic=0.0, emission_strength=2.6)
    mats["senal_extintor"] = make_graphic_panel_mat("M5_Senal_Extintor_CO2", TEX_DIR / "m5_senal_extintor_co2.png", roughness=0.36, metallic=0.05)
    mats["panel_dimmer"] = make_graphic_panel_mat("M5_Panel_Dimmer", TEX_DIR / "m5_panel_dimmer_iluminacion.png", roughness=0.30, metallic=0.15, emission_strength=0.35)
    mats["rack_frontal"] = make_graphic_panel_mat(
        "M5_Rack_42U_Frontal",
        TEX_DIR / "m5_etiqueta_rack_42u_frontal.png",
        roughness=0.42,
        metallic=0.35,
        emission_path=TEX_DIR / "m5_rack_42u_leds_emit.png",
        emission_strength=2.8,
    )
    mats["pizarra_vor"] = make_graphic_panel_mat("M5_Pizarra_VOR_BCN", TEX_DIR / "m5_pizarra_procedimientos_vor.png", roughness=0.22, metallic=0.02)
    mats["cable_azul"] = make_solid_mat("M5_Patch_Cable_Azul", (0.08, 0.28, 0.68), roughness=0.42)
    mats["cable_amarillo"] = make_solid_mat("M5_Patch_Cable_Amarillo", (0.86, 0.68, 0.12), roughness=0.42)

    # Pantallas emisivas radar/VCCS/TMA/Instructor (calibradas para penumbra TRACON)
    mats["scr_app1"] = make_emissive_screen_mat("M5_Scr_PPI_APP1", TEX_DIR / "m5_radar_ppi_app1.png", emission_strength=2.15)
    mats["scr_app2"] = make_emissive_screen_mat("M5_Scr_PPI_APP2", TEX_DIR / "m5_radar_ppi_app2.png", emission_strength=2.05)
    mats["scr_app3"] = make_emissive_screen_mat("M5_Scr_PPI_APP3", TEX_DIR / "m5_radar_ppi_app3.png", emission_strength=2.05)
    mats["scr_efs"] = make_emissive_screen_mat("M5_Scr_EFS", TEX_DIR / "m5_upper_efs_fichas.png", emission_strength=1.85)
    mats["scr_metar"] = make_emissive_screen_mat("M5_Scr_METAR_TAF", TEX_DIR / "m5_upper_metar_taf_svbc.png", emission_strength=1.85)
    mats["scr_iac"] = make_emissive_screen_mat("M5_Scr_STAR_IAC", TEX_DIR / "m5_upper_star_iac_chart.png", emission_strength=1.85)
    mats["scr_vccs"] = make_emissive_screen_mat("M5_Scr_VCCS", TEX_DIR / "m5_vccs_touch_panel.png", emission_strength=2.00)
    mats["scr_tma70"] = make_emissive_screen_mat("M5_Scr_Wall_TMA_70", TEX_DIR / "m5_wall_tma_barcelona_70in.png", emission_strength=2.05)
    mats["scr_inst_l"] = make_emissive_screen_mat("M5_Scr_Inst_Left", TEX_DIR / "m5_instructor_sim_left.png", emission_strength=1.95)
    mats["scr_inst_r"] = make_emissive_screen_mat("M5_Scr_Inst_Right", TEX_DIR / "m5_instructor_sim_right.png", emission_strength=1.95)
    return mats


# ---------------------------------------------------------------------------
# Arquitectura (M5_APP_Reforma_Arquitectonica)
# ---------------------------------------------------------------------------
def build_architecture(col_arq: bpy.types.Collection, mats: dict[str, bpy.types.Material], lib: AssetLibrary) -> None:
    print("[construir_app_m5] Construyendo M5_APP_Reforma_Arquitectonica ...")
    # 1. Piso porcelanato técnico gris mate 60x60 cm
    add_box(col_arq, "M5_Arq_Piso_Porcelanato", X0 + 0.02, X1 - 0.02, Y0 + 0.01, Y1 - 0.02, Z_BOT, Z_FLOOR, mats["piso_porcelanato"], tile_m=2.40)

    # 2. Muro Oeste CONTINUO (sella 100% la ventana inexistente Y[28.90,32.60])
    add_box(col_arq, "M5_Arq_MuroO_Sello_Inf", X0, XI0, Y0, Y1, Z_BOT, Z_WAINSCOT, mats["muro_azul_pizarra"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroO_Sello_Sup", X0, XI0, Y0, Y1, Z_WAINSCOT, Z_TOP, mats["muro_gris_sup"], tile_m=1.8)

    # Pilastra Oeste original (fiel a 0db7236f_real_abandonado.jpg) con CAJETÍN técnico doble puerta + rejilla inferior renovados
    pil_x1, pil_y0, pil_y1 = -5.44, 29.10, 30.52
    add_box(col_arq, "M5_Arq_PilastraO_Inf", XI0, pil_x1, pil_y0, pil_y1, Z_FLOOR, Z_WAINSCOT, mats["muro_azul_pizarra"], bevel=0.006, tile_m=1.4)
    add_box(col_arq, "M5_Arq_PilastraO_Sup", XI0, pil_x1, pil_y0, pil_y1, Z_WAINSCOT, Z_CEIL + 0.02, mats["muro_gris_sup"], tile_m=1.4)

    # Rejilla / canaleta inferior renovada bajo la pilastra (reemplaza las 3 lamas oxidadas originales)
    gr_y0, gr_y1, gr_x1, gr_z1 = 28.98, 30.58, pil_x1 + 0.10, 8.46
    add_box(col_arq, "M5_Arq_Pilastra_Rejilla_Cuerpo", pil_x1, gr_x1 - 0.015, gr_y0, gr_y1, Z_FLOOR, gr_z1 - 0.02, mats["metal_grafito"], bevel=0.004)
    add_box(col_arq, "M5_Arq_Pilastra_Rejilla_Tapa", pil_x1, gr_x1 + 0.006, gr_y0 - 0.01, gr_y1 + 0.01, gr_z1 - 0.02, gr_z1, mats["metal_cepillado"], bevel=0.003)
    for k, lz in enumerate((8.13, 8.21, 8.29, 8.37), start=1):
        add_box(col_arq, f"M5_Arq_Pilastra_Rejilla_Lama_{k}", gr_x1 - 0.022, gr_x1 + 0.004, gr_y0 + 0.04, gr_y1 - 0.04, lz, lz + 0.024, mats["metal_cepillado"], bevel=0.002)

    # Cajetín / Gabinete eléctrico metálico doble puerta renovado sobre la rejilla
    cj_y0, cj_y1, cj_z0, cj_z1, cj_x1 = 29.22, 30.40, 8.48, 9.36, pil_x1 + 0.15
    add_box(col_arq, "M5_Arq_Pilastra_Cajetin_Cuerpo", pil_x1, cj_x1 - 0.02, cj_y0, cj_y1, cj_z0, cj_z1, mats["cajetin_acero"], bevel=0.005)
    add_box(col_arq, "M5_Arq_Pilastra_Cajetin_Marco", cj_x1 - 0.024, cj_x1, cj_y0 - 0.006, cj_y1 + 0.006, cj_z0 - 0.004, cj_z1 + 0.004, mats["metal_grafito"], bevel=0.003)
    cj_mid = 0.5 * (cj_y0 + cj_y1)
    add_box(col_arq, "M5_Arq_Pilastra_Cajetin_HojaL", cj_x1 - 0.004, cj_x1 + 0.014, cj_y0 + 0.025, cj_mid - 0.004, cj_z0 + 0.025, cj_z1 - 0.025, mats["cajetin_acero"], bevel=0.004)
    add_box(col_arq, "M5_Arq_Pilastra_Cajetin_HojaR", cj_x1 - 0.004, cj_x1 + 0.014, cj_mid + 0.004, cj_y1 - 0.025, cj_z0 + 0.025, cj_z1 - 0.025, mats["cajetin_acero"], bevel=0.004)
    # Manillas / cerradura de acero inoxidable cepillado y bisagras discretas
    add_cyl(col_arq, "M5_Arq_Cajetin_Manilla_L", Vector((cj_x1 + 0.026, cj_mid - 0.055, 8.86)), Vector((cj_x1 + 0.026, cj_mid - 0.055, 8.99)), 0.008, mats["metal_cepillado"], segs=10)
    add_cyl(col_arq, "M5_Arq_Cajetin_Manilla_R", Vector((cj_x1 + 0.026, cj_mid + 0.055, 8.86)), Vector((cj_x1 + 0.026, cj_mid + 0.055, 8.99)), 0.008, mats["metal_cepillado"], segs=10)
    add_cyl(col_arq, "M5_Arq_Cajetin_Cerradura", Vector((cj_x1 + 0.012, cj_mid + 0.11, 8.925)), Vector((cj_x1 + 0.024, cj_mid + 0.11, 8.925)), 0.012, mats["metal_grafito"], segs=12)
    for hz in (8.62, 9.20):
        add_cyl(col_arq, f"M5_Arq_Cajetin_BisL_{hz:.2f}", Vector((cj_x1 + 0.014, cj_y0 + 0.022, hz - 0.03)), Vector((cj_x1 + 0.014, cj_y0 + 0.022, hz + 0.03)), 0.006, mats["metal_cepillado"], segs=8)
        add_cyl(col_arq, f"M5_Arq_Cajetin_BisR_{hz:.2f}", Vector((cj_x1 + 0.014, cj_y1 - 0.022, hz - 0.03)), Vector((cj_x1 + 0.014, cj_y1 - 0.022, hz + 0.03)), 0.006, mats["metal_cepillado"], segs=8)

    # 3. Muro Este continuo
    add_box(col_arq, "M5_Arq_MuroE_Inf", XI1, X1, Y0, Y1, Z_BOT, Z_WAINSCOT, mats["muro_azul_pizarra"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroE_Sup", XI1, X1, Y0, Y1, Z_WAINSCOT, Z_TOP, mats["muro_gris_sup"], tile_m=1.8)

    # 4. Muro Norte con vano Puerta Noroeste D6: X[-5.40, -4.40], Z[8.076, 10.10]
    add_box(col_arq, "M5_Arq_MuroN_Izq_Inf", X0, -5.40, YI1, Y1, Z_BOT, Z_WAINSCOT, mats["muro_azul_pizarra"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroN_Izq_Sup", X0, -5.40, YI1, Y1, Z_WAINSCOT, Z_TOP, mats["muro_gris_sup"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroN_Dintel_Inf", -5.40, -4.40, YI1, Y1, 10.10, Z_WAINSCOT, mats["muro_azul_pizarra"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroN_Dintel_Sup", -5.40, -4.40, YI1, Y1, Z_WAINSCOT, Z_TOP, mats["muro_gris_sup"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroN_Der_Inf", -4.40, X1, YI1, Y1, Z_BOT, Z_WAINSCOT, mats["muro_azul_pizarra"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroN_Der_Sup", -4.40, X1, YI1, Y1, Z_WAINSCOT, Z_TOP, mats["muro_gris_sup"], tile_m=1.8)

    # 5. Muro Sur con vano Puerta Acceso Sureste: X[-2.05, -1.15], Z[8.076, 10.10]
    add_box(col_arq, "M5_Arq_MuroS_Izq_Inf", X0, -2.05, Y0, YI0, Z_BOT, Z_WAINSCOT, mats["muro_azul_pizarra"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroS_Izq_Sup", X0, -2.05, Y0, YI0, Z_WAINSCOT, Z_TOP, mats["muro_gris_sup"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroS_Dintel_Inf", -2.05, -1.15, Y0, YI0, 10.10, Z_WAINSCOT, mats["muro_azul_pizarra"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroS_Dintel_Sup", -2.05, -1.15, Y0, YI0, Z_WAINSCOT, Z_TOP, mats["muro_gris_sup"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroS_Der_Inf", -1.15, X1, Y0, YI0, Z_BOT, Z_WAINSCOT, mats["muro_azul_pizarra"], tile_m=1.8)
    add_box(col_arq, "M5_Arq_MuroS_Der_Sup", -1.15, X1, Y0, YI0, Z_WAINSCOT, Z_TOP, mats["muro_gris_sup"], tile_m=1.8)

    # 6. Zócalos grises (interrumpidos en puertas y en la rejilla de la pilastra)
    zh = Z_FLOOR + 0.10
    add_box(col_arq, "M5_Arq_Zocalo_O_S", XI0, XI0 + 0.018, YI0, gr_y0, Z_FLOOR, zh, mats["zocalo_gris"])
    add_box(col_arq, "M5_Arq_Zocalo_O_N", XI0, XI0 + 0.018, gr_y1, YI1, Z_FLOOR, zh, mats["zocalo_gris"])
    add_box(col_arq, "M5_Arq_Zocalo_E", XI1 - 0.018, XI1, YI0, YI1, Z_FLOOR, zh, mats["zocalo_gris"])
    add_box(col_arq, "M5_Arq_Zocalo_N_O", XI0, -5.40, YI1 - 0.018, YI1, Z_FLOOR, zh, mats["zocalo_gris"])
    add_box(col_arq, "M5_Arq_Zocalo_N_E", -4.40, XI1, YI1 - 0.018, YI1, Z_FLOOR, zh, mats["zocalo_gris"])
    add_box(col_arq, "M5_Arq_Zocalo_S_O", XI0, -2.05, YI0, YI0 + 0.018, Z_FLOOR, zh, mats["zocalo_gris"])
    add_box(col_arq, "M5_Arq_Zocalo_S_E", -1.15, XI1, YI0, YI0 + 0.018, Z_FLOOR, zh, mats["zocalo_gris"])

    # 7. Moldura / buña horizontal metálica cepillada en Z_WAINSCOT (remate limpio entre las 2 bandas en las 4 paredes)
    mz0, mz1 = Z_WAINSCOT - 0.011, Z_WAINSCOT + 0.011
    add_box(col_arq, "M5_Arq_Moldura_O_S", XI0, XI0 + 0.012, YI0, pil_y0, mz0, mz1, mats["metal_cepillado"])
    add_box(col_arq, "M5_Arq_Moldura_Pil_S", XI0, pil_x1 + 0.012, pil_y0 - 0.012, pil_y0, mz0, mz1, mats["metal_cepillado"])
    add_box(col_arq, "M5_Arq_Moldura_Pil_E", pil_x1, pil_x1 + 0.012, pil_y0 - 0.012, pil_y1 + 0.012, mz0, mz1, mats["metal_cepillado"])
    add_box(col_arq, "M5_Arq_Moldura_Pil_N", XI0, pil_x1 + 0.012, pil_y1, pil_y1 + 0.012, mz0, mz1, mats["metal_cepillado"])
    add_box(col_arq, "M5_Arq_Moldura_O_N", XI0, XI0 + 0.012, pil_y1, YI1, mz0, mz1, mats["metal_cepillado"])
    add_box(col_arq, "M5_Arq_Moldura_E", XI1 - 0.012, XI1, YI0, YI1, mz0, mz1, mats["metal_cepillado"])
    add_box(col_arq, "M5_Arq_Moldura_N", XI0, XI1, YI1 - 0.012, YI1, mz0, mz1, mats["metal_cepillado"])
    add_box(col_arq, "M5_Arq_Moldura_S", XI0, XI1, YI0, YI0 + 0.012, mz0, mz1, mats["metal_cepillado"])

    # 9. Puerta Acceso Sureste + manilla BlenderKit + RFID + señal ÁREA RESTRINGIDA
    dx0, dx1, dz1 = -2.05, -1.15, 10.10
    add_box(col_arq, "M5_Arq_PuertaSE_MarcoL", dx0, dx0 + 0.05, Y0, YI0 + 0.015, Z_FLOOR, dz1, mats["metal_grafito"])
    add_box(col_arq, "M5_Arq_PuertaSE_MarcoR", dx1 - 0.05, dx1, Y0, YI0 + 0.015, Z_FLOOR, dz1, mats["metal_grafito"])
    add_box(col_arq, "M5_Arq_PuertaSE_MarcoT", dx0, dx1, Y0, YI0 + 0.015, dz1 - 0.05, dz1, mats["metal_grafito"])
    add_box(col_arq, "M5_Arq_PuertaSE_Hoja", dx0 + 0.054, dx1 - 0.054, Y0 + 0.018, Y0 + 0.064, Z_FLOOR + 0.006, dz1 - 0.054, mats["madera_puerta"], bevel=0.003)
    add_box(col_arq, "M5_Arq_PuertaSE_ZocaloInox", dx0 + 0.06, dx1 - 0.06, Y0 + 0.064, Y0 + 0.070, Z_FLOOR + 0.008, Z_FLOOR + 0.16, mats["metal_cepillado"])
    add_box(col_arq, "M5_Arq_PuertaSE_Cierrapuertas", dx0 + 0.14, dx0 + 0.36, Y0 + 0.065, Y0 + 0.115, dz1 - 0.14, dz1 - 0.08, mats["metal_cepillado"])
    add_cyl(col_arq, "M5_Arq_PuertaSE_Brazo", Vector((dx0 + 0.34, Y0 + 0.10, dz1 - 0.09)), Vector((dx0 + 0.50, YI0 + 0.01, dz1 - 0.05)), 0.008, mats["metal_cepillado"], segs=10)
    lib.place_instance(col_arq, "bk_door_lever", "M5_Arq_PuertaSE_Manilla", (dx1 - 0.16, Y0 + 0.093, Z_FLOOR + 1.00), rot_z_deg=180.0, target_width_x=0.145)
    add_box(col_arq, "M5_Arq_PuertaSE_RFID", -2.21, -2.11, YI0, YI0 + 0.025, Z_FLOOR + 1.18, Z_FLOOR + 1.32, mats["bolster_negro"], bevel=0.003)
    add_box(col_arq, "M5_Arq_PuertaSE_RFID_LED", -2.175, -2.145, YI0 + 0.025, YI0 + 0.029, Z_FLOOR + 1.29, Z_FLOOR + 1.302, mats["rfid_led"])
    sx0, sx1, sz0, sz1 = dx0 + 0.24, dx1 - 0.24, Z_FLOOR + 1.48, Z_FLOOR + 1.74
    add_box(col_arq, "M5_Arq_SenalRestringida_Placa", sx0, sx1, Y0 + 0.064, Y0 + 0.072, sz0, sz1, mats["metal_grafito"])
    # Mirando al Norte (+Y): bl=sx1 -> br=sx0
    add_uv_quad(
        col_arq, "M5_Arq_SenalRestringida_Cara",
        Vector((sx1, Y0 + 0.073, sz0)), Vector((sx0, Y0 + 0.073, sz0)),
        Vector((sx0, Y0 + 0.073, sz1)), Vector((sx1, Y0 + 0.073, sz1)),
        mats["senal_restringida"],
    )

    # 10. Puerta Salida Noroeste D6 + barra antipánico + único letrero luminoso SALIDA / EXIT + placa bilingüe
    d6x0, d6x1, d6z1 = -5.40, -4.40, 10.10
    add_box(col_arq, "M5_Arq_PuertaD6_MarcoL", d6x0, d6x0 + 0.05, YI1 - 0.015, Y1, Z_FLOOR, d6z1, mats["metal_grafito"])
    add_box(col_arq, "M5_Arq_PuertaD6_MarcoR", d6x1 - 0.05, d6x1, YI1 - 0.015, Y1, Z_FLOOR, d6z1, mats["metal_grafito"])
    add_box(col_arq, "M5_Arq_PuertaD6_MarcoT", d6x0, d6x1, YI1 - 0.015, Y1, d6z1 - 0.05, d6z1, mats["metal_grafito"])
    add_box(col_arq, "M5_Arq_PuertaD6_Hoja", d6x0 + 0.054, d6x1 - 0.054, Y1 - 0.062, Y1 - 0.018, Z_FLOOR + 0.006, d6z1 - 0.054, mats["puerta_metal_d6"], bevel=0.003)
    add_box(col_arq, "M5_Arq_PuertaD6_ZocaloInox", d6x0 + 0.06, d6x1 - 0.06, Y1 - 0.068, Y1 - 0.062, Z_FLOOR + 0.008, Z_FLOOR + 0.16, mats["metal_cepillado"])
    add_box(col_arq, "M5_Arq_PuertaD6_MirillaMarco", -4.74, -4.56, Y1 - 0.066, Y1 - 0.014, Z_FLOOR + 1.24, Z_FLOOR + 1.78, mats["metal_grafito"])
    add_box(col_arq, "M5_Arq_PuertaD6_MirillaVidrio", -4.72, -4.58, Y1 - 0.060, Y1 - 0.020, Z_FLOOR + 1.26, Z_FLOOR + 1.76, mats["vidrio_mirilla"])
    # Barra antipánico acero inoxidable
    add_box(col_arq, "M5_Arq_PuertaD6_Antipanico_CajaL", d6x0 + 0.11, d6x0 + 0.17, Y1 - 0.105, Y1 - 0.062, Z_FLOOR + 0.94, Z_FLOOR + 1.04, mats["metal_grafito"])
    add_box(col_arq, "M5_Arq_PuertaD6_Antipanico_CajaR", d6x1 - 0.17, d6x1 - 0.11, Y1 - 0.105, Y1 - 0.062, Z_FLOOR + 0.94, Z_FLOOR + 1.04, mats["metal_grafito"])
    add_cyl(col_arq, "M5_Arq_PuertaD6_Antipanico_Barra", Vector((d6x0 + 0.14, Y1 - 0.125, Z_FLOOR + 0.99)), Vector((d6x1 - 0.14, Y1 - 0.125, Z_FLOOR + 0.99)), 0.018, mats["metal_cepillado"], segs=14)
    add_cyl(col_arq, "M5_Arq_PuertaD6_Antipanico_SopL", Vector((d6x0 + 0.14, Y1 - 0.09, Z_FLOOR + 0.99)), Vector((d6x0 + 0.14, Y1 - 0.125, Z_FLOOR + 0.99)), 0.012, mats["metal_cepillado"], segs=10)
    add_cyl(col_arq, "M5_Arq_PuertaD6_Antipanico_SopR", Vector((d6x1 - 0.14, Y1 - 0.09, Z_FLOOR + 0.99)), Vector((d6x1 - 0.14, Y1 - 0.125, Z_FLOOR + 0.99)), 0.012, mats["metal_cepillado"], segs=10)
    add_box(col_arq, "M5_Arq_PuertaD6_Cierrapuertas", d6x1 - 0.36, d6x1 - 0.14, Y1 - 0.11, Y1 - 0.063, d6z1 - 0.14, d6z1 - 0.08, mats["metal_cepillado"])
    # Letrero luminoso único SALIDA / EXIT sobre dintel (mirando al Sur -Y: bl=ex0 -> br=ex1)
    ex0, ex1, ez0, ez1 = -5.14, -4.66, 10.16, 10.34
    add_box(col_arq, "M5_Arq_Exit_Carcasa", ex0, ex1, YI1 - 0.055, YI1, ez0, ez1, mats["metal_grafito"], bevel=0.004)
    add_uv_quad(
        col_arq, "M5_Arq_Exit_Cara",
        Vector((ex0, YI1 - 0.056, ez0)), Vector((ex1, YI1 - 0.056, ez0)),
        Vector((ex1, YI1 - 0.056, ez1)), Vector((ex0, YI1 - 0.056, ez1)),
        mats["senal_exit"],
    )

    # Placa operacional junto a D6 (mirando al Sur -Y: bl=-4.28 -> br=-3.96)
    add_box(col_arq, "M5_Arq_PlacaD6_Base", -4.28, -3.96, YI1 - 0.022, YI1, 9.52, 9.72, mats["metal_grafito"])
    add_uv_quad(
        col_arq, "M5_Arq_PlacaD6_Cara",
        Vector((-4.28, YI1 - 0.023, 9.52)), Vector((-3.96, YI1 - 0.023, 9.52)),
        Vector((-3.96, YI1 - 0.023, 9.72)), Vector((-4.28, YI1 - 0.023, 9.72)),
        mats["senal_restringida"],
    )

    # 11. Cielo Raso Acústico Modular 60x60 cm con Foseado Perimetral LED
    gx0, gx1, gy0, gy1 = -5.42, -0.56, 27.62, 32.72
    add_box(col_arq, "M5_Arq_Foseado_TechoSup", XI0, XI1, YI0, YI1, Z_COVE_TOP, Z_TOP, mats["muro_gris_sup"])
    add_box(col_arq, "M5_Arq_Foseado_Labio_O", gx0 - 0.04, gx0, gy0 - 0.04, gy1 + 0.04, Z_CEIL, Z_COVE_TOP, mats["techo_grid"])
    add_box(col_arq, "M5_Arq_Foseado_Labio_E", gx1, gx1 + 0.04, gy0 - 0.04, gy1 + 0.04, Z_CEIL, Z_COVE_TOP, mats["techo_grid"])
    add_box(col_arq, "M5_Arq_Foseado_Labio_S", gx0, gx1, gy0 - 0.04, gy0, Z_CEIL, Z_COVE_TOP, mats["techo_grid"])
    add_box(col_arq, "M5_Arq_Foseado_Labio_N", gx0, gx1, gy1, gy1 + 0.04, Z_CEIL, Z_COVE_TOP, mats["techo_grid"])
    add_box(col_arq, "M5_Arq_Foseado_LED_O", gx0 - 0.06, gx0 - 0.04, gy0, gy1, Z_CEIL + 0.04, Z_CEIL + 0.065, mats["led_foseado"])
    add_box(col_arq, "M5_Arq_Foseado_LED_E", gx1 + 0.04, gx1 + 0.06, gy0, gy1, Z_CEIL + 0.04, Z_CEIL + 0.065, mats["led_foseado"])
    add_box(col_arq, "M5_Arq_Foseado_LED_S", gx0, gx1, gy0 - 0.06, gy0 - 0.04, Z_CEIL + 0.04, Z_CEIL + 0.065, mats["led_foseado"])
    add_box(col_arq, "M5_Arq_Foseado_LED_N", gx0, gx1, gy1 + 0.04, gy1 + 0.06, Z_CEIL + 0.04, Z_CEIL + 0.065, mats["led_foseado"])

    nx, ny = 8, 8
    xs_g = [gx0 + i * ((gx1 - gx0) / nx) for i in range(nx + 1)]
    ys_g = [gy0 + j * ((gy1 - gy0) / ny) for j in range(ny + 1)]
    bm_g = bmesh.new()
    for xv in xs_g:
        bmesh.ops.create_cube(bm_g, size=1.0, matrix=Matrix.Translation((xv, 0.5 * (gy0 + gy1), Z_CEIL)) @ Matrix.Diagonal((0.026, gy1 - gy0, 0.028, 1.0)))
    for yv in ys_g:
        bmesh.ops.create_cube(bm_g, size=1.0, matrix=Matrix.Translation((0.5 * (gx0 + gx1), yv, Z_CEIL)) @ Matrix.Diagonal((gx1 - gx0, 0.026, 0.028, 1.0)))
    me_g = bpy.data.meshes.new("M5_Arq_Cielo_Reticula")
    bm_g.to_mesh(me_g); bm_g.free()
    apply_box_uv(me_g, tile_m=1.2)
    me_g.materials.append(mats["techo_grid"])
    col_arq.objects.link(bpy.data.objects.new("M5_Arq_Cielo_Reticula", me_g))

    bm_p = bmesh.new()
    for ix in range(nx):
        for iy in range(ny):
            px0, px1 = xs_g[ix] + 0.015, xs_g[ix + 1] - 0.015
            py0, py1 = ys_g[iy] + 0.015, ys_g[iy + 1] - 0.015
            bmesh.ops.create_cube(
                bm_p, size=1.0,
                matrix=Matrix.Translation((0.5 * (px0 + px1), 0.5 * (py0 + py1), Z_CEIL + 0.014))
                @ Matrix.Diagonal((px1 - px0, py1 - py0, 0.016, 1.0)),
            )
    me_p = bpy.data.meshes.new("M5_Arq_Cielo_Plafones")
    bm_p.to_mesh(me_p); bm_p.free()
    apply_box_uv(me_p, tile_m=0.62)
    me_p.materials.append(mats["plafon_acustico"])
    col_arq.objects.link(bpy.data.objects.new("M5_Arq_Cielo_Plafones", me_p))

    for k, (dx_a, dx_b, dy_c) in enumerate(((-4.78, -3.65, 28.95), (-2.30, -1.18, 28.95), (-4.78, -3.65, 31.42), (-2.30, -1.18, 31.42)), start=1):
        add_box(col_arq, f"M5_Arq_Difusor_{k}_Marco", dx_a, dx_b, dy_c - 0.075, dy_c + 0.075, Z_CEIL - 0.018, Z_CEIL + 0.004, mats["metal_cepillado"])
        for slat in (-0.04, 0.0, 0.04):
            add_box(col_arq, f"M5_Arq_Difusor_{k}_Slat_{slat:+.2f}", dx_a + 0.02, dx_b - 0.02, dy_c + slat - 0.009, dy_c + slat + 0.009, Z_CEIL - 0.020, Z_CEIL - 0.006, mats["metal_grafito"])


# ---------------------------------------------------------------------------
# Equipamiento del Simulador APP con Mobiliario Real BlenderKit
# ---------------------------------------------------------------------------
def build_trackball_pod(
    col: bpy.types.Collection,
    name: str,
    cx: float, cy: float, z_top: float,
    mats: dict[str, bpy.types.Material],
    group: str,
    support: str,
) -> None:
    add_box(col, f"{name}_Base", cx - 0.072, cx + 0.072, cy - 0.088, cy + 0.088, z_top, z_top + 0.026, mats["metal_grafito"], bevel=0.008, group=group, support=support, expected_min_z=z_top)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=0.027, location=(cx, cy + 0.018, z_top + 0.036))
    sph = bpy.context.active_object
    sph.name = f"{name}_Esfera"
    for c in list(sph.users_collection):
        c.objects.unlink(sph)
    col.objects.link(sph)
    for p in sph.data.polygons:
        p.use_smooth = True
    sph.data.materials.append(mats["trackball_esfera"])
    tag_obj(sph, group=group, support=support)
    for bi, bx in enumerate((-0.040, 0.0, 0.040)):
        add_box(col, f"{name}_Btn_{bi}", cx + bx - 0.015, cx + bx + 0.015, cy - 0.068, cy - 0.030, z_top + 0.026, z_top + 0.033, mats["bolster_negro"], bevel=0.002, group=group, support=support)


def build_console_side_cheek(
    col: bpy.types.Collection,
    name: str,
    x0: float, x1: float,
    mats: dict[str, bpy.types.Material],
    group: str,
) -> None:
    """Costado ergonómico tipo Evans/Gesab con perfil biselado inclinado."""
    pts = [
        (32.28, Z_FLOOR),
        (32.99, Z_FLOOR),
        (32.99, Z_SHELF + 0.57),
        (32.68, Z_SHELF + 0.57),
        (32.68, Z_SHELF + 0.02),
        (32.80, Z_DESK + 0.05),
        (32.20, Z_DESK - 0.01),
        (32.20, Z_DESK - 0.09),
        (32.34, Z_DESK - 0.14),
    ]
    bm = bmesh.new()
    v_l = [bm.verts.new((x0, y, z)) for y, z in pts]
    v_r = [bm.verts.new((x1, y, z)) for y, z in pts]
    bm.faces.new(v_l[::-1])
    bm.faces.new(v_r)
    n = len(pts)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((v_l[i], v_l[j], v_r[j], v_r[i]))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.006, segments=2, affect="EDGES", clamp_overlap=True)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    apply_box_uv(me, tile_m=1.2)
    me.materials.append(mats["metal_grafito"])
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    tag_obj(ob, group=group, expected_min_z=Z_FLOOR)


def build_interior(col_int: bpy.types.Collection, mats: dict[str, bpy.types.Material], lib: AssetLibrary) -> None:
    print("[construir_app_m5] Construyendo M5_APP_Simulador_Interior (mobiliario real BlenderKit) ...")

    # ------------------------------------------------------------------
    # 1. Consola Radar ATC Modular de Doble Nivel (tipo Evans/Gesab)
    # ------------------------------------------------------------------
    cx0, cx1 = -3.70, -0.46  # 3.24 m (1.08 m por puesto)
    cy0, cy1 = 32.16, 33.00  # 0.84 m fondo
    g_con = "consola_radar_atc"
    pos_xs = [-3.16, -2.08, -1.00]

    add_box(col_int, "M5_Int_Consola_Zocalo", cx0 + 0.04, cx1 - 0.04, cy0 + 0.18, cy1 - 0.02, Z_FLOOR, Z_FLOOR + 0.10, mats["bolster_negro"], group=g_con, expected_min_z=Z_FLOOR)
    add_box(col_int, "M5_Int_Consola_Cuerpo", cx0 + 0.04, cx1 - 0.04, cy0 + 0.34, cy1 - 0.01, Z_FLOOR + 0.10, Z_DESK - 0.04, mats["metal_grafito"], bevel=0.005, group=g_con)
    for k, dx in enumerate((cx0, cx0 + 1.07, cx0 + 2.15, cx1 - 0.04), start=1):
        build_console_side_cheek(col_int, f"M5_Int_Consola_Perfil_{k}", dx, dx + 0.04, mats, g_con)

    # Puertas de servicio técnicas biseladas, tiradores inox y rejillas inferiores
    for i, px in enumerate(pos_xs, start=1):
        add_box(col_int, f"M5_Int_Consola_PuertaSrv_{i}", px - 0.44, px + 0.44, cy0 + 0.320, cy0 + 0.340, Z_FLOOR + 0.12, Z_DESK - 0.08, mats["laminado_oscuro"], bevel=0.005, group=g_con)
        add_box(col_int, f"M5_Int_Consola_Vent_{i}", px - 0.34, px + 0.34, cy0 + 0.312, cy0 + 0.322, Z_FLOOR + 0.17, Z_FLOOR + 0.29, mats["bolster_negro"], group=g_con)
        add_cyl(col_int, f"M5_Int_Consola_Tirador_{i}", Vector((px + 0.34, cy0 + 0.304, Z_FLOOR + 0.42)), Vector((px + 0.34, cy0 + 0.304, Z_FLOOR + 0.56)), 0.007, mats["metal_cepillado"], segs=10, group=g_con)
        # Pasacables metálico redondo en superficie de escritorio
        add_cyl(col_int, f"M5_Int_Consola_Pasacables_{i}", Vector((px + 0.38, cy0 + 0.54, Z_DESK - 0.005)), Vector((px + 0.38, cy0 + 0.54, Z_DESK + 0.004)), 0.032, mats["metal_cepillado"], segs=14, group=g_con)
        # Tira LED de tarea apantallada bajo repisa superior
        add_box(col_int, f"M5_Int_Consola_LED_Tarea_{i}", px - 0.34, px + 0.34, cy1 - 0.29, cy1 - 0.25, Z_SHELF - 0.042, Z_SHELF - 0.034, mats["led_tarea"], group=g_con)
        if i < 3:
            xd = px + 0.54
            add_box(col_int, f"M5_Int_Consola_DivSup_{i}", xd - 0.012, xd + 0.012, cy1 - 0.29, cy1 - 0.01, Z_DESK, Z_SHELF + 0.54, mats["metal_grafito"], group=g_con)

    # Tablero anti-reflejo + borde ergonómico acolchado bullnose cilíndrico
    add_box(col_int, "M5_Int_Consola_Top", cx0, cx1, cy0 + 0.035, cy1, Z_DESK - 0.04, Z_DESK, mats["laminado_oscuro"], bevel=0.005, group=g_con)
    add_cyl(col_int, "M5_Int_Consola_Bullnose", Vector((cx0, cy0 + 0.025, Z_DESK - 0.016)), Vector((cx1, cy0 + 0.025, Z_DESK - 0.016)), 0.025, mats["bolster_negro"], segs=18, group=g_con)
    add_box(col_int, "M5_Int_Consola_Respaldo", cx0, cx1, cy1 - 0.14, cy1, Z_DESK, Z_SHELF + 0.56, mats["metal_grafito"], bevel=0.006, group=g_con)
    add_box(col_int, "M5_Int_Consola_RepisaSup", cx0, cx1, cy1 - 0.30, cy1, Z_SHELF - 0.035, Z_SHELF, mats["metal_grafito"], bevel=0.005, group=g_con)
    add_box(col_int, "M5_Int_Consola_Visera", cx0, cx1, cy1 - 0.33, cy1, Z_SHELF + 0.54, Z_SHELF + 0.58, mats["metal_grafito"], bevel=0.005, group=g_con)

    # 3 Pantallas primarias PPI Radar REALES BlenderKit (`bk_monitor_27`) + 3 secundarias REALES (`bk_dell_monitor`)
    ppi_mats = [mats["scr_app1"], mats["scr_app2"], mats["scr_app3"]]
    up_mats = [mats["scr_efs"], mats["scr_metar"], mats["scr_iac"]]
    for i, px in enumerate(pos_xs):
        idx = i + 1
        # Monitor primario 27" real sobre escritorio (mirando -Y hacia controlador, despejado del respaldo Y=32.86)
        g_ppi = f"ppi_mon_{idx}"
        mobjs = lib.place_instance(
            col_int, "bk_monitor_27", f"M5_Int_PPI_{idx}_MonBK",
            (px, cy1 - 0.21, Z_DESK),
            rot_z_deg=0.0,
            target_width_x=0.72,
            group=g_ppi,
            support=g_con,
            expected_min_z=Z_DESK,
        )
        # Reemplazar el material de pantalla interno o superponer quad UV exacto dentro del bisel real (-Y: bl=mn.x -> br=mx.x)
        m_scr = next((o for o in mobjs if "Cube.002" in o.data.name or any(m and "SCREEN" in m.name for m in o.data.materials)), None)
        if m_scr is not None:
            sb_mn, sb_mx = get_group_bounds([m_scr])
            add_uv_quad(
                col_int, f"M5_Int_PPI_{idx}_Pantalla",
                Vector((sb_mn.x, sb_mn.y - 0.002, sb_mn.z)),
                Vector((sb_mx.x, sb_mn.y - 0.002, sb_mn.z)),
                Vector((sb_mx.x, sb_mn.y - 0.002, sb_mx.z)),
                Vector((sb_mn.x, sb_mn.y - 0.002, sb_mx.z)),
                ppi_mats[i],
                group=g_ppi,
                support=g_con,
            )
        else:
            mb_mn, mb_mx = get_group_bounds(mobjs)
            add_uv_quad(
                col_int, f"M5_Int_PPI_{idx}_Pantalla",
                Vector((mb_mn.x + 0.02, mb_mn.y + 0.02, mb_mn.z + 0.12)),
                Vector((mb_mx.x - 0.02, mb_mn.y + 0.02, mb_mn.z + 0.12)),
                Vector((mb_mx.x - 0.02, mb_mn.y + 0.02, mb_mx.z - 0.02)),
                Vector((mb_mn.x + 0.02, mb_mn.y + 0.02, mb_mx.z - 0.02)),
                ppi_mats[i],
                group=g_ppi,
                support=g_con,
            )

        # Monitor secundario superior REAL BlenderKit (`bk_dell_monitor`) sobre repisa Z_SHELF
        g_upm = f"up_mon_{idx}"
        uobjs = lib.place_instance(
            col_int, "bk_dell_monitor", f"M5_Int_UpMon_{idx}_DellBK",
            (px, cy1 - 0.21, Z_SHELF),
            rot_z_deg=0.0,
            target_height=0.45,
            group=g_upm,
            support=g_con,
            expected_min_z=Z_SHELF,
            max_verts=26000,
        )
        u_scr = next((o for o in uobjs if o.data.name.lower().startswith("screen") or any(m and "screen" in m.name.lower() for m in o.data.materials)), None)
        if u_scr is not None:
            ub_mn, ub_mx = get_group_bounds([u_scr])
            add_uv_quad(
                col_int, f"M5_Int_UpMon_{idx}_Pantalla",
                Vector((ub_mn.x, ub_mn.y - 0.002, ub_mn.z)),
                Vector((ub_mx.x, ub_mn.y - 0.002, ub_mn.z)),
                Vector((ub_mx.x, ub_mn.y - 0.002, ub_mx.z)),
                Vector((ub_mn.x, ub_mn.y - 0.002, ub_mx.z)),
                up_mats[i],
                group=g_upm,
                support=g_con,
            )
        else:
            ub_mn, ub_mx = get_group_bounds(uobjs)
            add_uv_quad(
                col_int, f"M5_Int_UpMon_{idx}_Pantalla",
                Vector((ub_mn.x + 0.015, ub_mn.y + 0.025, ub_mn.z + 0.11)),
                Vector((ub_mx.x - 0.015, ub_mn.y + 0.025, ub_mn.z + 0.11)),
                Vector((ub_mx.x - 0.015, ub_mn.y + 0.025, ub_mx.z - 0.015)),
                Vector((ub_mn.x + 0.015, ub_mn.y + 0.025, ub_mx.z - 0.015)),
                up_mats[i],
                group=g_upm,
                support=g_con,
            )

        # Teclado ATC (separado limpiamente del clipboard y trackball)
        g_kb = f"kb_app_{idx}"
        lib.place_instance(col_int, "bk_kb_mouse", f"M5_Int_KB_APP{idx}", (px - 0.06, cy0 + 0.17, Z_DESK), rot_z_deg=180.0, target_width_x=0.40, group=g_kb, support=g_con, expected_min_z=Z_DESK)
        build_trackball_pod(col_int, f"M5_Int_Trackball_APP{idx}", px + 0.25, cy0 + 0.17, Z_DESK, mats, group=f"trackball_app_{idx}", support=g_con)

        # Panel táctil VCCS inclinado real (`bk_ipad_stand`) mirando hacia el controlador (-Y, +Z)
        g_vccs = f"vccs_app_{idx}"
        vx, vy = px - 0.36, cy0 + 0.36
        vobjs = lib.place_instance(col_int, "bk_ipad_stand", f"M5_Int_VCCS_APP{idx}", (vx, vy, Z_DESK), rot_z_deg=0.0, target_height=0.165, group=g_vccs, support=g_con, expected_min_z=Z_DESK)
        tablet_obj = next((o for o in vobjs if len(o.data.polygons) < 5000 and any(m and "Cube" in m.name for m in o.data.materials)), vobjs[0])
        # Proyectar los vértices de la cara frontal inclinada (normal con -Y y +Z) para acoplar el quad sin recorte
        front_pts: list[Vector] = []
        front_nrms: list[Vector] = []
        nmat3 = tablet_obj.matrix_world.to_3x3()
        for p in tablet_obj.data.polygons:
            if p.area < 0.005:
                continue
            wn = (nmat3 @ p.normal).normalized()
            if wn.y < -0.35 and wn.z > 0.35:
                front_nrms.append(wn)
                for vi in p.vertices:
                    front_pts.append(tablet_obj.matrix_world @ tablet_obj.data.vertices[vi].co)
        if front_pts and front_nrms:
            fnrm = sum(front_nrms, Vector((0.0, 0.0, 0.0))).normalized()
            fcen = sum(front_pts, Vector((0.0, 0.0, 0.0))) / len(front_pts)
            right_ax = Vector((1.0, 0.0, 0.0))
            right_ax = (right_ax - right_ax.dot(fnrm) * fnrm).normalized()
            up_ax = fnrm.cross(right_ax).normalized()
            if up_ax.z < 0.0:
                up_ax = -up_ax
            us = [(p - fcen).dot(right_ax) for p in front_pts]
            vs = [(p - fcen).dot(up_ax) for p in front_pts]
            u_lo, u_hi = min(us) * 0.90, max(us) * 0.90
            v_lo, v_hi = min(vs) * 0.88, max(vs) * 0.88
            off = fnrm * 0.0025
            add_uv_quad(
                col_int, f"M5_Int_VCCS_APP{idx}_Screen",
                fcen + right_ax * u_lo + up_ax * v_lo + off,
                fcen + right_ax * u_hi + up_ax * v_lo + off,
                fcen + right_ax * u_hi + up_ax * v_hi + off,
                fcen + right_ax * u_lo + up_ax * v_hi + off,
                mats["scr_vccs"],
                group=g_vccs,
                support=g_con,
            )
        else:
            vb_mn, vb_mx = get_group_bounds(vobjs)
            add_uv_quad(
                col_int, f"M5_Int_VCCS_APP{idx}_Screen",
                Vector((vx - 0.095, vb_mn.y + 0.022, Z_DESK + 0.04)),
                Vector((vx + 0.095, vb_mn.y + 0.022, Z_DESK + 0.04)),
                Vector((vx + 0.095, vb_mn.y + 0.072, Z_DESK + 0.145)),
                Vector((vx - 0.095, vb_mn.y + 0.072, Z_DESK + 0.145)),
                mats["scr_vccs"],
                group=g_vccs,
                support=g_con,
            )

    # Accesorios operacionales bien espaciados (0 colisiones AABB con teclados, monitores ni VCCS)
    lib.place_instance(col_int, "bk_headset_stand", "M5_Int_Headset_APP1", (-2.76, cy0 + 0.37, Z_DESK), rot_z_deg=195.0, target_height=0.24, group="headset_app1", support=g_con, expected_min_z=Z_DESK)
    lib.place_instance(col_int, "bk_yealink_phone", "M5_Int_Phone_APP2", (-1.68, cy0 + 0.36, Z_DESK), rot_z_deg=170.0, target_height=0.165, group="phone_app2", support=g_con, expected_min_z=Z_DESK)
    lib.place_instance(col_int, "bk_headset_stand", "M5_Int_Headset_APP3", (-0.64, cy0 + 0.37, Z_DESK), rot_z_deg=165.0, target_height=0.24, group="headset_app3", support=g_con, expected_min_z=Z_DESK)
    lib.place_instance(col_int, "ph_clipboard", "M5_Int_Clipboard_APP2", (-2.08, cy0 + 0.38, Z_DESK), rot_z_deg=6.0, target_width_x=0.18, group="clipboard_app2", support=g_con, expected_min_z=Z_DESK)
    lib.place_instance(col_int, "ph_binder_notebook", "M5_Int_AIP_APP3", (-1.04, cy0 + 0.38, Z_DESK), rot_z_deg=-6.0, target_width_x=0.22, group="aip_app3", support=g_con, expected_min_z=Z_DESK)

    # 3 Sillas Ergonómicas ATC Reales BlenderKit (respaldo rojo institucional)
    for idx, px in enumerate(pos_xs, start=1):
        lib.place_instance(
            col_int, "bk_atc_chair", f"M5_Int_Silla_ATC_{idx}",
            (px, 31.70, Z_FLOOR),
            rot_z_deg=180.0 + (-6.0 if idx == 1 else 6.0 if idx == 3 else 0.0),
            target_height=1.16,
            group=f"silla_atc_{idx}",
            expected_min_z=Z_FLOOR,
            mat_override_fn=lambda me: _recolor_atc_chair_by_keywords(me, mats["tela_roja_atc"]),
        )

    # ------------------------------------------------------------------
    # 2. Puesto de Profesor / Instructor en Zona Sur (mirando al Norte hacia las 3 consolas!)
    # ------------------------------------------------------------------
    def _desk_surface_z(d_objs: list[bpy.types.Object], wx: float, wy: float, fallback: float) -> float:
        best: float | None = None
        for ob in d_objs:
            if ob.type != "MESH":
                continue
            mw_inv = ob.matrix_world.inverted()
            p0 = mw_inv @ Vector((wx, wy, fallback + 0.55))
            p1 = mw_inv @ Vector((wx, wy, Z_FLOOR + 0.30))
            hit, loc, nrm, _ = ob.ray_cast(p0, (p1 - p0).normalized(), distance=(p1 - p0).length)
            if hit:
                wn = (ob.matrix_world.to_3x3() @ nrm).normalized()
                wz = (ob.matrix_world @ loc).z
                if wn.z > 0.5 and (best is None or wz > best):
                    best = wz
        return best if best is not None else fallback

    g_inst = "escritorio_instructor"
    inst_cx, inst_cy = -3.52, 28.58
    desk_objs = lib.place_instance(
        col_int, "bk_inst_desk", "M5_Int_Inst_DeskBK",
        (inst_cx, inst_cy, Z_FLOOR),
        rot_z_deg=0.0,
        target_width_x=1.54,
        group=g_inst,
        expected_min_z=Z_FLOOR,
        exclude_prefixes=("Bolt.",),
        max_verts=40000,
        mat_override_fn=lambda me: _recolor_inst_desk(me, mats["laminado_oscuro"], mats["metal_cepillado"]),
    )
    dk_mn, dk_mx = get_group_bounds(desk_objs)
    z_main = _desk_surface_z(desk_objs, inst_cx, dk_mx.y - 0.18, 8.843)
    z_tray = _desk_surface_z(desk_objs, inst_cx, dk_mn.y + 0.24, 8.766)
    print(f"  [inst_desk] X[{dk_mn.x:.3f},{dk_mx.x:.3f}] Y[{dk_mn.y:.3f},{dk_mx.y:.3f}] Z[{dk_mn.z:.3f},{dk_mx.z:.3f}] | z_main={z_main:.3f} z_tray={z_tray:.3f}")

    # Brazo articulado central de doble monitor + 2 Dell reales sin base (sobre tablero principal z_main)
    g_darm = "inst_dual_mon_assembly"
    lib.place_instance(
        col_int, "bk_dual_monitor_arm", "M5_Int_Inst_DualArmBK",
        (inst_cx, dk_mx.y - 0.06, z_main - 0.08),
        rot_z_deg=0.0,
        target_height=0.52,
        group=g_darm,
        support=g_inst,
        exclude_prefixes=("Plane.", "Circle.019", "Circle.020", "sockets."),
        max_verts=35000,
    )
    for m_idx, (mx, smat, r_deg) in enumerate(((inst_cx - 0.295, mats["scr_inst_l"], 6.0), (inst_cx + 0.295, mats["scr_inst_r"], -6.0)), start=1):
        mobjs = lib.place_instance(
            col_int, "bk_dell_monitor", f"M5_Int_Inst_Mon{m_idx}",
            (mx, dk_mx.y - 0.11, z_main + 0.14),
            rot_z_deg=r_deg,
            target_height=0.33,
            group=g_darm,
            support=g_inst,
            exclude_prefixes=("base", "Stand", "Cylinder.001"),
            max_verts=26000,
        )
        u_scr = next((o for o in mobjs if o.data.name.lower().startswith("screen") or any(m and "screen" in m.name.lower() for m in o.data.materials)), None)
        if u_scr is not None:
            v_world = [u_scr.matrix_world @ v.co for v in u_scr.data.vertices]
            z_lo, z_hi = min(v.z for v in v_world), max(v.z for v in v_world)
            left_v = min(v_world, key=lambda v: v.x)
            right_v = max(v_world, key=lambda v: v.x)
            dy_off = -0.003
            # Mirando al Sur (-Y): bl=left_v -> br=right_v (normal -Y, texto sin espejo)
            add_uv_quad(
                col_int, f"M5_Int_Inst_Mon{m_idx}_Scr",
                Vector((left_v.x, left_v.y + dy_off, z_lo)),
                Vector((right_v.x, right_v.y + dy_off, z_lo)),
                Vector((right_v.x, right_v.y + dy_off, z_hi)),
                Vector((left_v.x, left_v.y + dy_off, z_hi)),
                smat,
                group=g_darm,
                support=g_inst,
            )

    # Cada prop apoyado EXACTAMENTE en su cota raycast real (0.0 mm flotando, 0 colisiones AABB)
    mic_x, mic_y = inst_cx - 0.44, dk_mx.y - 0.34
    z_mic = _desk_surface_z(desk_objs, mic_x, mic_y, z_main)
    lib.place_instance(
        col_int, "bk_lectern_mic", "M5_Int_Inst_Mic",
        (mic_x, mic_y, z_mic),
        rot_z_deg=180.0,
        target_height=0.22,
        group="inst_mic",
        support=g_inst,
        expected_min_z=z_mic,
        include_names=("televic.004",),
    )
    # Lámpara articulada negra fijada al borde derecho-trasero, rotada hacia afuera (despejada de Mon2 y Phone)
    lamp_x, lamp_y = dk_mx.x - 0.04, dk_mx.y - 0.08
    z_lamp = _desk_surface_z(desk_objs, lamp_x, lamp_y, z_main)
    lib.place_instance(
        col_int, "bk_desk_lamp", "M5_Int_Inst_LampBK",
        (lamp_x, lamp_y, z_lamp - 0.06),
        rot_z_deg=140.0,
        target_height=0.54,
        group="inst_lamp",
        support=g_inst,
        max_verts=26000,
    )
    # Teclado en bandeja inferior real (z_tray), teléfono, taza y carpeta en tablero principal (z_main)
    kb_y = dk_mn.y + 0.24
    z_kb = _desk_surface_z(desk_objs, inst_cx, kb_y, z_tray)
    lib.place_instance(col_int, "bk_kb_mouse", "M5_Int_Inst_KB", (inst_cx, kb_y, z_kb), rot_z_deg=180.0, target_width_x=0.42, group="inst_kb", support=g_inst, expected_min_z=z_kb)

    ph_x, ph_y = inst_cx + 0.44, dk_mx.y - 0.30
    z_ph = _desk_surface_z(desk_objs, ph_x, ph_y, z_main)
    lib.place_instance(col_int, "bk_yealink_phone", "M5_Int_Inst_Phone", (ph_x, ph_y, z_ph), rot_z_deg=165.0, target_height=0.145, group="inst_phone", support=g_inst, expected_min_z=z_ph)

    mg_x, mg_y = inst_cx + 0.14, dk_mx.y - 0.30
    z_mg = _desk_surface_z(desk_objs, mg_x, mg_y, z_main)
    lib.place_instance(col_int, "bk_coffee_mug", "M5_Int_Inst_Mug", (mg_x, mg_y, z_mg), rot_z_deg=35.0, target_height=0.095, group="inst_mug", support=g_inst, expected_min_z=z_mg)

    fl_x, fl_y = dk_mn.x + 0.06, dk_mx.y - 0.14
    z_fl = _desk_surface_z(desk_objs, fl_x, fl_y, z_main)
    lib.place_instance(col_int, "folder_documents", "M5_Int_Inst_Folder", (fl_x, fl_y, z_fl), rot_z_deg=0.0, target_height=0.31, group="inst_folder", support=g_inst, expected_min_z=z_fl)

    # Papelera de oficina real a la izquierda del escritorio (despejada del rack 42U y corredor SE<->D6)
    lib.place_instance(col_int, "trash_bin_office", "M5_Int_Inst_Papelera", (dk_mn.x - 0.24, inst_cy, Z_FLOOR), rot_z_deg=0.0, target_height=0.36, group="inst_papelera", expected_min_z=Z_FLOOR)

    # Silla Ergonómica Negra de Malla del Profesor (mirando +Y hacia escritorio y 3 consolas radar!)
    lib.place_instance(
        col_int, "bk_chair_instructor", "M5_Int_Silla_Instructor",
        (inst_cx, 27.78, Z_FLOOR),
        rot_z_deg=180.0,
        target_height=1.14,
        group="silla_instructor",
        expected_min_z=Z_FLOOR,
        max_verts=40000,
    )

    # ------------------------------------------------------------------
    # 3. 3 Sillas de Evaluadores junto al Muro Este (al sur del mapa gigante AIP, mirando WNW)
    # ------------------------------------------------------------------
    for idx, ey in enumerate((28.06, 28.68, 29.30), start=1):
        lib.place_instance(
            col_int, "bk_eval_chair", f"M5_Int_Silla_Eval_{idx}",
            (-0.68, ey, Z_FLOOR),
            rot_z_deg=235.0,
            target_height=0.90,
            group=f"silla_eval_{idx}",
            expected_min_z=Z_FLOOR,
            mat_override_fn=lambda me: _recolor_eval_chair_dark(me, mats["cuero_negro"], mats["metal_cepillado"]),
        )

    # ------------------------------------------------------------------
    # 4. Cartelería Aeronáutica Gigante + TV 70" + Pizarra VOR (4 paredes aprovechadas!)
    # ------------------------------------------------------------------
    def _add_wall_chart(
        name: str,
        axis: str,
        wall_pos: float,
        facing: int,
        a0: float, a1: float,
        z0: float, z1: float,
        mat: bpy.types.Material,
        group: str,
    ) -> None:
        depth, fw = 0.035, 0.028
        if axis == "X":
            p0, p1 = (wall_pos, wall_pos + depth) if facing > 0 else (wall_pos - depth, wall_pos)
            fx = p1 + 0.002 if facing > 0 else p0 - 0.002
            add_box(col_int, f"{name}_Back", p0, p1, a0 + fw, a1 - fw, z0 + fw, z1 - fw, mats["metal_grafito"], group=group)
            add_box(col_int, f"{name}_FrmB", p0, p1 + facing * 0.004, a0, a1, z0, z0 + fw, mats["metal_cepillado"], bevel=0.003, group=group)
            add_box(col_int, f"{name}_FrmT", p0, p1 + facing * 0.004, a0, a1, z1 - fw, z1, mats["metal_cepillado"], bevel=0.003, group=group)
            add_box(col_int, f"{name}_FrmL", p0, p1 + facing * 0.004, a0, a0 + fw, z0, z1, mats["metal_cepillado"], bevel=0.003, group=group)
            add_box(col_int, f"{name}_FrmR", p0, p1 + facing * 0.004, a1 - fw, a1, z0, z1, mats["metal_cepillado"], bevel=0.003, group=group)
            if facing > 0:
                # Mirando +X: bl=y_min -> br=y_max
                add_uv_quad(
                    col_int, f"{name}_Cara",
                    Vector((fx, a0 + fw, z0 + fw)), Vector((fx, a1 - fw, z0 + fw)),
                    Vector((fx, a1 - fw, z1 - fw)), Vector((fx, a0 + fw, z1 - fw)),
                    mat, group=group,
                )
            else:
                # Mirando -X: bl=y_max -> br=y_min
                add_uv_quad(
                    col_int, f"{name}_Cara",
                    Vector((fx, a1 - fw, z0 + fw)), Vector((fx, a0 + fw, z0 + fw)),
                    Vector((fx, a0 + fw, z1 - fw)), Vector((fx, a1 - fw, z1 - fw)),
                    mat, group=group,
                )
        else:
            p0, p1 = (wall_pos, wall_pos + depth) if facing > 0 else (wall_pos - depth, wall_pos)
            fy = p1 + 0.002 if facing > 0 else p0 - 0.002
            add_box(col_int, f"{name}_Back", a0 + fw, a1 - fw, p0, p1, z0 + fw, z1 - fw, mats["metal_grafito"], group=group)
            add_box(col_int, f"{name}_FrmB", a0, a1, p0, p1 + facing * 0.004, z0, z0 + fw, mats["metal_cepillado"], bevel=0.003, group=group)
            add_box(col_int, f"{name}_FrmT", a0, a1, p0, p1 + facing * 0.004, z1 - fw, z1, mats["metal_cepillado"], bevel=0.003, group=group)
            add_box(col_int, f"{name}_FrmL", a0, a0 + fw, p0, p1 + facing * 0.004, z0, z1, mats["metal_cepillado"], bevel=0.003, group=group)
            add_box(col_int, f"{name}_FrmR", a1 - fw, a1, p0, p1 + facing * 0.004, z0, z1, mats["metal_cepillado"], bevel=0.003, group=group)
            if facing > 0:
                # Mirando +Y (Muro Sur hacia el Norte): bl=x_max -> br=x_min (normal +Y, sin espejo)
                add_uv_quad(
                    col_int, f"{name}_Cara",
                    Vector((a1 - fw, fy, z0 + fw)), Vector((a0 + fw, fy, z0 + fw)),
                    Vector((a0 + fw, fy, z1 - fw)), Vector((a1 - fw, fy, z1 - fw)),
                    mat, group=group,
                )
            else:
                # Mirando -Y: bl=x_min -> br=x_max
                add_uv_quad(
                    col_int, f"{name}_Cara",
                    Vector((a0 + fw, fy, z0 + fw)), Vector((a1 - fw, fy, z0 + fw)),
                    Vector((a1 - fw, fy, z1 - fw)), Vector((a0 + fw, fy, z1 - fw)),
                    mat, group=group,
                )

    # 4a. Pared Sur (entre Rack 42U y Dimmer, bajo A/C Split): Carta OFICIAL Gigante TMA Barcelona 2023 (1:1 sin deformar!)
    tma_tex = next((n for n in mats["cartelera_tma_bcn"].node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
    tma_aspect = (tma_tex.image.size[0] / max(1, tma_tex.image.size[1])) if (tma_tex and tma_tex.image.size[1] > 0) else 1.419
    tma_max_w, tma_max_h = 2.32, 1.56
    tma_w = min(tma_max_w, tma_max_h * tma_aspect)
    tma_h = tma_w / tma_aspect
    tma_xc, tma_zc = -3.74, 9.52
    print(f"  [cartelera_tma_sur] aspect={tma_aspect:.4f} -> {tma_w:.3f} m x {tma_h:.3f} m en X[{tma_xc - tma_w/2:.2f},{tma_xc + tma_w/2:.2f}] Z[{tma_zc - tma_h/2:.2f},{tma_zc + tma_h/2:.2f}]")
    _add_wall_chart(
        "M5_Int_Cartelera_TMA", "Y", YI0, +1,
        tma_xc - 0.5 * tma_w, tma_xc + 0.5 * tma_w,
        tma_zc - 0.5 * tma_h, tma_zc + 0.5 * tma_h,
        mats["cartelera_tma_bcn"], group="cartelera_tma_barcelona",
    )

    # 4b. Pilastra Oeste (sobre Cajetín renovado): Pizarra real `bk_whiteboard` VOR BCN mirando +X
    pil_x1 = -5.44
    g_piz = "pizarra_vor"
    wb_objs = lib.place_instance(
        col_int, "bk_whiteboard", "M5_Int_Pizarra_BK",
        (pil_x1 + 0.06, 29.81, 9.44),
        rot_z_deg=0.0,
        target_height=0.82,
        pre_rot_euler_deg=(90.0, 0.0, 90.0),
        exclude_prefixes=("Chalk",),
        group=g_piz,
    )
    wb_mn, wb_mx = get_group_bounds(wb_objs)
    shift_x = (pil_x1 + 0.002) - wb_mn.x
    for wo in wb_objs:
        wo.location.x += shift_x
    bpy.context.view_layer.update()
    wb_mn, wb_mx = get_group_bounds(wb_objs)
    wb_board = next(
        (
            o for o in wb_objs
            if "board" in o.data.name.lower()
            or any(m and "blackboard" in m.name.lower() for m in o.data.materials)
            or o.name.endswith("_00")
        ),
        None,
    )
    if wb_board is not None:
        bm_mn, bm_mx = get_group_bounds([wb_board])
        # Mirando +X: bl=y_min -> br=y_max (+0.003 m frente a la cara del tablero)
        add_uv_quad(
            col_int, "M5_Int_Pizarra_Cara",
            Vector((bm_mx.x + 0.003, bm_mn.y + 0.006, bm_mn.z + 0.006)),
            Vector((bm_mx.x + 0.003, bm_mx.y - 0.006, bm_mn.z + 0.006)),
            Vector((bm_mx.x + 0.003, bm_mx.y - 0.006, bm_mx.z - 0.006)),
            Vector((bm_mx.x + 0.003, bm_mn.y + 0.006, bm_mx.z - 0.006)),
            mats["pizarra_vor"],
            group=g_piz,
        )
    lib.place_instance(
        col_int, "bk_marker", "M5_Int_Pizarra_MarkerBK",
        (wb_mx.x - 0.022, 29.70, wb_mn.z + 0.030),
        rot_z_deg=90.0,
        target_width_x=0.14,
        group=g_piz,
    )

    # 4c. Muro Este (pared derecha al entrar): Carta OFICIAL Gigante AIP Venezuela (proporción 1:1 sin deformar!)
    aip_tex = next((n for n in mats["mapa_aip_ven"].node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)
    aip_aspect = (aip_tex.image.size[0] / max(1, aip_tex.image.size[1])) if (aip_tex and aip_tex.image.size[1] > 0) else 1.055
    aip_max_w, aip_max_h = 2.32, 1.88
    aip_h = min(aip_max_h, aip_max_w / aip_aspect)
    aip_w = aip_h * aip_aspect
    aip_yc, aip_zc = 30.82, 9.36
    print(f"  [mapa_aip] aspect={aip_aspect:.4f} -> {aip_w:.3f} m x {aip_h:.3f} m en Y[{aip_yc - aip_w/2:.2f},{aip_yc + aip_w/2:.2f}] Z[{aip_zc - aip_h/2:.2f},{aip_zc + aip_h/2:.2f}]")
    _add_wall_chart(
        "M5_Int_Mapa_AIP", "X", XI1, -1,
        aip_yc - 0.5 * aip_w, aip_yc + 0.5 * aip_w,
        aip_zc - 0.5 * aip_h, aip_zc + 0.5 * aip_h,
        mats["mapa_aip_ven"], group="mapa_aip_venezuela",
    )

    # 4d. Muro Este (paño Sureste): Pantalla Mural 70" REAL (`bk_tv_wall` sin patas)
    g_tv = "monitor_tma_70in"
    tv_yc = 28.48
    add_box(col_int, "M5_Int_TMA70_VESA", XI1 - 0.042, XI1, tv_yc - 0.25, tv_yc + 0.25, 9.52, 9.88, mats["metal_grafito"], group=g_tv)
    tv_objs = lib.place_instance(
        col_int, "bk_tv_wall", "M5_Int_TMA70_BK",
        (XI1 - 0.088, tv_yc, 9.26),
        rot_z_deg=90.0,
        target_width_x=0.10,
        exclude_prefixes=("Cube.003",),
        scale_xyz=(1.43, 1.0, 1.38),
        group=g_tv,
    )
    tv_mn, tv_mx = get_group_bounds(tv_objs)
    add_uv_quad(
        col_int, "M5_Int_TMA70_Pantalla",
        Vector((tv_mn.x - 0.002, tv_mx.y - 0.032, tv_mn.z + 0.035)),
        Vector((tv_mn.x - 0.002, tv_mn.y + 0.032, tv_mn.z + 0.035)),
        Vector((tv_mn.x - 0.002, tv_mn.y + 0.032, tv_mx.z - 0.035)),
        Vector((tv_mn.x - 0.002, tv_mx.y - 0.032, tv_mx.z - 0.035)),
        mats["scr_tma70"],
        group=g_tv,
    )

    # ------------------------------------------------------------------
    # 5. Rack de Servidores 42U Acristalado (con servidores/latiguillos 3D en relieve)
    # ------------------------------------------------------------------
    g_rk = "rack_42u"
    rx0, rx1, ry0, ry1, rz1 = -5.66, -4.96, 27.38, 28.14, Z_FLOOR + 2.02
    for lx in (rx0 + 0.05, rx1 - 0.05):
        for ly in (ry0 + 0.05, ry1 - 0.05):
            add_cyl(col_int, f"M5_Int_Rack_Pata_{lx:.2f}_{ly:.2f}", Vector((lx, ly, Z_FLOOR)), Vector((lx, ly, Z_FLOOR + 0.04)), 0.024, mats["metal_cepillado"], segs=10, group=g_rk)
    add_box(col_int, "M5_Int_Rack_Base", rx0, rx1, ry0, ry1, Z_FLOOR + 0.04, Z_FLOOR + 0.10, mats["metal_grafito"], group=g_rk, expected_min_z=Z_FLOOR)
    add_box(col_int, "M5_Int_Rack_Techo", rx0, rx1, ry0, ry1, rz1 - 0.06, rz1, mats["metal_grafito"], bevel=0.004, group=g_rk)
    add_box(col_int, "M5_Int_Rack_Fondo", rx0, rx1, ry0, ry0 + 0.04, Z_FLOOR + 0.10, rz1 - 0.06, mats["metal_grafito"], group=g_rk)
    add_box(col_int, "M5_Int_Rack_LatO", rx0, rx0 + 0.03, ry0, ry1 - 0.03, Z_FLOOR + 0.10, rz1 - 0.06, mats["metal_grafito"], group=g_rk)
    add_box(col_int, "M5_Int_Rack_LatE", rx1 - 0.03, rx1, ry0, ry1 - 0.03, Z_FLOOR + 0.10, rz1 - 0.06, mats["metal_grafito"], group=g_rk)
    # Mirando +Y: bl=rx1 -> br=rx0
    add_uv_quad(
        col_int, "M5_Int_Rack_Servidores",
        Vector((rx1 - 0.05, ry1 - 0.08, Z_FLOOR + 0.11)),
        Vector((rx0 + 0.05, ry1 - 0.08, Z_FLOOR + 0.11)),
        Vector((rx0 + 0.05, ry1 - 0.08, rz1 - 0.07)),
        Vector((rx1 - 0.05, ry1 - 0.08, rz1 - 0.07)),
        mats["rack_frontal"],
        group=g_rk,
    )
    for bi in range(6):
        bz = Z_FLOOR + 0.42 + bi * 0.22
        add_box(col_int, f"M5_Int_Rack_HandleL_{bi}", rx0 + 0.065, rx0 + 0.082, ry1 - 0.08, ry1 - 0.052, bz, bz + 0.07, mats["metal_cepillado"], group=g_rk)
        add_box(col_int, f"M5_Int_Rack_HandleR_{bi}", rx1 - 0.082, rx1 - 0.065, ry1 - 0.08, ry1 - 0.052, bz, bz + 0.07, mats["metal_cepillado"], group=g_rk)
    for ci, cx_p in enumerate((-5.48, -5.36, -5.22, -5.12)):
        cmat = mats["cable_azul"] if ci % 2 == 0 else mats["cable_amarillo"]
        add_cyl(col_int, f"M5_Int_Rack_Patch_{ci}", Vector((cx_p, ry1 - 0.072, Z_FLOOR + 1.56)), Vector((cx_p + 0.03, ry1 - 0.056, Z_FLOOR + 1.72)), 0.006, cmat, segs=8, group=g_rk)

    add_box(col_int, "M5_Int_Rack_PuertaFrmO", rx0, rx0 + 0.045, ry1 - 0.028, ry1, Z_FLOOR + 0.10, rz1 - 0.06, mats["metal_grafito"], group=g_rk)
    add_box(col_int, "M5_Int_Rack_PuertaFrmE", rx1 - 0.045, rx1, ry1 - 0.028, ry1, Z_FLOOR + 0.10, rz1 - 0.06, mats["metal_grafito"], group=g_rk)
    add_box(col_int, "M5_Int_Rack_PuertaFrmB", rx0 + 0.045, rx1 - 0.045, ry1 - 0.028, ry1, Z_FLOOR + 0.10, Z_FLOOR + 0.145, mats["metal_grafito"], group=g_rk)
    add_box(col_int, "M5_Int_Rack_PuertaFrmT", rx0 + 0.045, rx1 - 0.045, ry1 - 0.028, ry1, rz1 - 0.105, rz1 - 0.06, mats["metal_grafito"], group=g_rk)
    add_box(col_int, "M5_Int_Rack_Vidrio", rx0 + 0.045, rx1 - 0.045, ry1 - 0.018, ry1 - 0.008, Z_FLOOR + 0.145, rz1 - 0.105, mats["vidrio_ahumado"], group=g_rk)
    add_box(col_int, "M5_Int_Rack_Cerradura", rx1 - 0.032, rx1 - 0.014, ry1, ry1 + 0.016, Z_FLOOR + 1.00, Z_FLOOR + 1.16, mats["metal_cepillado"], group=g_rk)

    # ------------------------------------------------------------------
    # 6. A/C Split Inverter, Detector de Humo, Extintor CO2 y Dimmer
    # ------------------------------------------------------------------
    lib.place_instance(col_int, "bk_ac_split", "M5_Int_AC_Split", (-3.72, YI0 + 0.15, 10.46), rot_z_deg=0.0, target_width_x=1.04, group="ac_split")
    sm_objs = lib.place_instance(col_int, "bk_smoke_detector", "M5_Int_Detector_Humo", (-2.99, 30.20, 0.0), rot_z_deg=0.0, target_width_x=0.12, group="detector_humo")
    _, sm_mx = get_group_bounds(sm_objs)
    for o in sm_objs:
        o.location.z += (Z_CEIL - 0.002) - sm_mx.z

    lib.place_instance(col_int, "ph_korean_fire_extinguisher_01", "M5_Int_Extintor_CO2", (-0.72, 27.52, Z_FLOOR), rot_z_deg=30.0, target_height=0.58, group="extintor_co2", expected_min_z=Z_FLOOR)
    add_cyl(col_int, "M5_Int_Extintor_Tobera", Vector((-0.64, 27.50, Z_FLOOR + 0.44)), Vector((-0.60, 27.54, Z_FLOOR + 0.30)), 0.022, mats["goma_negra"], segs=12, group="extintor_co2")
    add_box(col_int, "M5_Int_SenalExtintor_Base", -0.84, -0.58, YI0, YI0 + 0.012, 9.20, 9.54, mats["metal_grafito"], group="senal_extintor")
    # Mirando +Y: bl=x_max -> br=x_min
    add_uv_quad(
        col_int, "M5_Int_SenalExtintor_Cara",
        Vector((-0.58, YI0 + 0.013, 9.20)), Vector((-0.84, YI0 + 0.013, 9.20)),
        Vector((-0.84, YI0 + 0.013, 9.54)), Vector((-0.58, YI0 + 0.013, 9.54)),
        mats["senal_extintor"],
        group="senal_extintor",
    )
    add_box(col_int, "M5_Int_Dimmer_Base", -2.54, -2.30, YI0, YI0 + 0.022, 9.32, 9.68, mats["metal_grafito"], bevel=0.003, group="panel_dimmer")
    add_uv_quad(
        col_int, "M5_Int_Dimmer_Cara",
        Vector((-2.30, YI0 + 0.023, 9.32)), Vector((-2.54, YI0 + 0.023, 9.32)),
        Vector((-2.54, YI0 + 0.023, 9.68)), Vector((-2.30, YI0 + 0.023, 9.68)),
        mats["panel_dimmer"],
        group="panel_dimmer",
    )


# ---------------------------------------------------------------------------
# Iluminación de Sala Radar APP y 9 Cámaras QA
# ---------------------------------------------------------------------------
def _add_area_light(
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float] | None,
    energy: float,
    size_x: float,
    size_y: float,
    color: tuple[float, float, float],
    spread_deg: float = 110.0,
) -> bpy.types.Object:
    ld = bpy.data.lights.new(name, type="AREA")
    ld.shape = "RECTANGLE"
    ld.size = size_x
    ld.size_y = size_y
    ld.energy = energy
    ld.color = color
    ld.spread = math.radians(spread_deg)
    ob = bpy.data.objects.new(name, ld)
    ob.location = Vector(loc)
    if target is not None:
        ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    col.objects.link(ob)
    return ob


def _add_camera(
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float = 20.0,
    ortho_scale: float | None = None,
) -> bpy.types.Object:
    cd = bpy.data.cameras.new(name)
    cd.clip_start = 0.05
    cd.clip_end = 120.0
    if ortho_scale is not None:
        cd.type = "ORTHO"
        cd.sensor_fit = "VERTICAL"
        cd.ortho_scale = ortho_scale
    else:
        cd.type = "PERSP"
        cd.lens = lens
    ob = bpy.data.objects.new(name, cd)
    ob.location = Vector(loc)
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = (0.0, 0.0, 0.0) if (abs(d.x) < 1e-4 and abs(d.y) < 1e-4) else d.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(ob)
    return ob


def build_lighting_and_cameras(col_cam: bpy.types.Collection) -> None:
    print("[construir_app_m5] Configurando iluminación TRACON y 9 cámaras QA (4 paredes) ...")
    # Penumbra controlada de sala radar TRACON
    _add_area_light(col_cam, "M5_Luz_Foseado_O", (-5.20, 30.18, 10.90), (-3.80, 30.18, 8.20), 13.5, 4.6, 0.35, (0.78, 0.88, 1.0), 120.0)
    _add_area_light(col_cam, "M5_Luz_Foseado_E", (-0.80, 30.18, 10.90), (-2.20, 30.18, 8.20), 12.5, 4.6, 0.35, (0.78, 0.88, 1.0), 120.0)
    _add_area_light(col_cam, "M5_Luz_Foseado_S", (-2.99, 27.85, 10.90), (-2.99, 29.40, 8.20), 13.5, 4.4, 0.35, (0.80, 0.90, 1.0), 120.0)
    _add_area_light(col_cam, "M5_Luz_Foseado_N", (-2.99, 32.50, 10.90), (-2.99, 31.10, 8.20), 11.5, 4.4, 0.35, (0.78, 0.88, 1.0), 120.0)

    # Luces de tarea apantalladas sobre consolas APP y puesto del profesor en zona Sur
    for i, px in enumerate((-3.16, -2.08, -1.00), start=1):
        _add_area_light(col_cam, f"M5_Luz_Tarea_APP{i}", (px, 32.68, 9.40), (px, 32.38, 8.816), 9.5, 0.65, 0.08, (1.0, 0.94, 0.84), 58.0)
    _add_area_light(col_cam, "M5_Luz_Tarea_Instructor", (-3.52, 28.58, 10.72), (-3.52, 28.58, 8.84), 12.0, 1.30, 0.40, (0.98, 0.95, 0.90), 68.0)

    # Luces suaves de galería calibradas para papel cartográfico blanco (cero sobreexposición)
    _add_area_light(col_cam, "M5_Luz_Acento_TMA_Sur", (-3.74, 28.65, 10.68), (-3.74, 27.34, 9.52), 7.5, 2.20, 0.30, (1.0, 0.98, 0.95), 80.0)
    _add_area_light(col_cam, "M5_Luz_Acento_Pizarra_Pilastra", (-4.18, 29.81, 10.68), (-5.44, 29.81, 9.85), 8.5, 1.25, 0.25, (1.0, 0.98, 0.95), 76.0)
    _add_area_light(col_cam, "M5_Luz_Acento_Mapa_AIP", (-1.65, 30.82, 10.68), (-0.25, 30.82, 9.36), 8.0, 2.20, 0.32, (1.0, 0.98, 0.95), 82.0)
    _add_area_light(col_cam, "M5_Luz_Exit_Verde", (-4.90, 32.88, 10.12), (-4.90, 32.75, 9.10), 1.8, 0.42, 0.12, (0.15, 1.0, 0.45), 95.0)

    c1 = _add_camera(col_cam, "CAM_M5_QA_01_General_Puerta_SE", (-1.42, 27.62, 9.72), (-3.35, 31.45, 9.38), lens=18.0)
    _add_camera(col_cam, "CAM_M5_QA_02_Consolas_y_Muro_INAC", (-0.82, 28.25, 9.68), (-3.65, 31.85, 9.48), lens=18.0)
    _add_camera(col_cam, "CAM_M5_QA_03_PrimerPlano_Radar_VCCS", (-2.75, 31.18, 9.46), (-2.75, 32.60, 9.14), lens=30.0)
    _add_camera(col_cam, "CAM_M5_QA_04_Instructor_Hacia_Consolas", (-3.52, 27.55, 9.88), (-2.45, 32.10, 9.30), lens=19.0)
    _add_camera(col_cam, "CAM_M5_QA_05_Muro_Oeste_Ventana_Sellada", (-1.35, 30.80, 9.62), (-5.65, 30.85, 9.54), lens=18.5)
    _add_camera(col_cam, "CAM_M5_QA_06_Rack42U_AC_PuertaSE", (-1.45, 31.60, 9.72), (-3.55, 27.35, 9.40), lens=18.0)
    _add_camera(col_cam, "CAM_M5_QA_07_Muro_Este_TMA_Pizarra", (-4.55, 29.85, 9.64), (-0.25, 29.95, 9.60), lens=18.5)
    _add_camera(col_cam, "CAM_M5_QA_08_Techo_LED_y_Salida_D6", (-1.20, 28.60, 9.08), (-4.40, 32.35, 10.32), lens=18.5)
    _add_camera(col_cam, "CAM_M5_QA_09_Cenital_Planta", (-2.99, 30.18, 16.50), (-2.99, 30.18, 8.08), ortho_scale=6.45)
    bpy.context.scene.camera = c1


def main() -> None:
    ver = check_blender_36()
    print(f"[construir_app_m5] Blender {ver[0]}.{ver[1]}.{ver[2]}")
    if not BASE_BLEND.is_file():
        raise FileNotFoundError(f"Falta base clonada: {BASE_BLEND}")

    bpy.ops.wm.open_mainfile(filepath=str(BASE_BLEND), use_scripts=False)
    scene = bpy.context.scene
    col_arq = make_col(COL_ARQ)
    col_int = make_col(COL_INT)
    col_cam = make_col(COL_CAM)

    for c in (col_arq, col_int, col_cam):
        for o in list(c.objects):
            bpy.data.objects.remove(o, do_unlink=True)

    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = -0.10
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = False
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"

    if scene.world and scene.world.use_nodes:
        bg = next((n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND"), None)
        if bg is not None:
            bg.inputs["Strength"].default_value = 0.15

    mats = build_materials()
    lib = AssetLibrary(MANIFEST_PATH)

    build_architecture(col_arq, mats, lib)
    build_interior(col_int, mats, lib)
    build_lighting_and_cameras(col_cam)

    lib.cleanup_fake_users()
    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    out_path = pack_and_save(OUT_BLEND, purge_orphans=True, compress=True)
    mb = out_path.stat().st_size / (1024 * 1024)
    print(f"[construir_app_m5] OK {out_path.name}: {mb:.2f} MB (límite < 220 MB)")
    print(f"  {COL_ARQ}: {len(col_arq.objects)} objs | {COL_INT}: {len(col_int.objects)} objs | {COL_CAM}: {len(col_cam.objects)} objs")


if __name__ == "__main__":
    main()
