"""
scripts/realismo/sustituir_palmeras_date_palm_svbc.py

Sustitución 100% idempotente e instanciada (cero bloat de RAM) de todas las
palmeras no-Bismarckia (desde el terminal hacia afuera: Zona Deportiva,
Carretera de Acceso Av. Aeropuerto, Anexo SVBC, Entorno y Horizonte) por una
única plantilla multi-material `_Tpl_Date_Palm_SVBC` construida desde
`Date Palm.fbx` (7,245 verts / 9,941 polys, ~7.34 m).

Invariantes:
  - Preserva 100% intactas las Bismarckias del terminal (`Realismo_Palmas_Bismarckia`
    y `06_Ext_Vialidad_y_Entorno` Bismarckias).
  - Preserva árboles frondosos no-palmera (`_Tpl_shade_tree_a`).
  - No modifica fachadas (`01_Ext_* .. 05_Ext_*`) ni techo terracota.
  - Mantiene `_Tpl_Date_Palm_SVBC` NO enlazada a `scene.collection` para evitar
    palmera fantasma en `(0, 0, 0)` y mantener instanciado limpio en Cycles.
  - Empaqueta todas las texturas PNG (`<= 1024 px`, `0` WebP, `sRGB`/`Non-Color`).
  - Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS.

Uso directo o como Módulo 9 en `patch_y_render_qa_overnight.py`.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from mathutils import Matrix, Vector

DEFAULT_ASSET_DIR = Path(r"G:\Mi unidad\Planos IUAC\escenas\assets\date_palm_svbc")
TPL_COL_NAME = "_Tpl_Date_Palm_SVBC"
TPL_MESH_OBJ_NAME = "_Tpl_Date_Palm_SVBC_Mesh"

OLD_PALM_TPLS = (
    "_Tpl_M4_palm_a",
    "_Tpl_M3_palm_medium_b",
    "_Tpl_M4_areca",
    "_Tpl_M4_livistona",
)

H_OLD_PALM_A = 13.40
H_OLD_PALM_MED_B = 15.29
Z_MIN_OLD_PALM_MED_B = -0.30

MAT_TRUNK_BASE = "Mat_DatePalm_SVBC_TrunkBase"
MAT_FRONDS = "Mat_DatePalm_SVBC_Fronds"
MAT_BARK = "Mat_DatePalm_SVBC_Bark"
MAT_STEMS = "Mat_DatePalm_SVBC_Stems"

REQUIRED_TEXTURES = (
    ("palm01.png", "sRGB"),
    ("Tree_1_Tree_1Mat_0_Alpha.png", "sRGB"),
    ("barkpalm.png", "sRGB"),
    ("frond_stem.png", "sRGB"),
    ("palm01_normal.png", "Non-Color"),
    ("date_palm_leaf_Normal.png", "Non-Color"),
    ("barkpalm_normal.png", "Non-Color"),
    ("frond_stem_Normal.png", "Non-Color"),
    ("Tree_0_Tree_0Mat_0_MR_roughness.png", "Non-Color"),
    ("Tree_1_Tree_1Mat_0_MR_roughness.png", "Non-Color"),
    ("Tree_2_Tree_2Mat_0_MR_roughness.png", "Non-Color"),
    ("Tree_3_Tree_3Mat_0_MR_roughness.png", "Non-Color"),
)


def _get_bsdf(nt: Any) -> Any:
    for n in nt.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    n = nt.nodes.new("ShaderNodeBsdfPrincipled")
    n.location = (320, 120)
    return n


def _set_spec(bsdf: Any, val: float) -> None:
    sock = bsdf.inputs.get("Specular IOR Level")
    if sock is None:
        sock = bsdf.inputs.get("Specular")
    if sock is not None:
        sock.default_value = float(val)


def _unlink_col_from_tree(root_col: Any, target_col: Any) -> bool:
    removed = False
    if target_col.name in root_col.children:
        root_col.children.unlink(target_col)
        removed = True
    for ch in list(root_col.children):
        if _unlink_col_from_tree(ch, target_col):
            removed = True
    return removed


def _load_packed_image(bpy: Any, tex_dir: Path, fname: str, colorspace: str) -> Any:
    img = bpy.data.images.get(fname)
    if img is None:
        fpath = tex_dir / fname
        if not fpath.is_file():
            raise FileNotFoundError(f"Falta textura requerida: {fpath}")
        img = bpy.data.images.load(str(fpath), check_existing=True)
        # Asegurar nombre exacto para idempotencia determinista
        if img.name != fname:
            existing = bpy.data.images.get(fname)
            if existing is not None:
                img = existing
            else:
                img.name = fname
    if img.colorspace_settings.name != colorspace:
        img.colorspace_settings.name = colorspace
    if img.packed_file is None:
        fpath = tex_dir / fname
        if fpath.is_file():
            img.filepath = str(fpath)
        img.pack()
    return img


def _make_opaque_part_mat(
    bpy: Any,
    mat_name: str,
    albedo_img: Any,
    rough_img: Any,
    normal_img: Any,
    rough_range: tuple[float, float],
    normal_strength: float,
    spec_val: float,
    val_range: tuple[float, float],
    sat_range: tuple[float, float] | None = None,
) -> Any:
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.use_fake_user = True
    if hasattr(mat, "blend_method"):
        mat.blend_method = "OPAQUE"
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "OPAQUE"

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (700, 120)

    bsdf = _get_bsdf(nt)
    bsdf.location = (360, 120)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Alpha"].default_value = 1.0
    _set_spec(bsdf, spec_val)

    obj_info = nt.nodes.new("ShaderNodeObjectInfo")
    obj_info.location = (-620, 420)

    mr_val = nt.nodes.new("ShaderNodeMapRange")
    mr_val.location = (-360, 420)
    mr_val.clamp = True
    mr_val.inputs["From Min"].default_value = 0.0
    mr_val.inputs["From Max"].default_value = 1.0
    mr_val.inputs["To Min"].default_value = val_range[0]
    mr_val.inputs["To Max"].default_value = val_range[1]
    nt.links.new(obj_info.outputs["Random"], mr_val.inputs["Value"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.name = "DP_Albedo"
    tex_alb.location = (-460, 180)
    tex_alb.image = albedo_img

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (-60, 220)
    hsv.inputs["Hue"].default_value = 0.5
    hsv.inputs["Saturation"].default_value = 1.0
    hsv.inputs["Value"].default_value = 1.0
    nt.links.new(tex_alb.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(mr_val.outputs["Result"], hsv.inputs["Value"])

    if sat_range is not None:
        mr_sat = nt.nodes.new("ShaderNodeMapRange")
        mr_sat.location = (-360, 620)
        mr_sat.clamp = True
        mr_sat.inputs["From Min"].default_value = 0.0
        mr_sat.inputs["From Max"].default_value = 1.0
        mr_sat.inputs["To Min"].default_value = sat_range[0]
        mr_sat.inputs["To Max"].default_value = sat_range[1]
        nt.links.new(obj_info.outputs["Random"], mr_sat.inputs["Value"])
        nt.links.new(mr_sat.outputs["Result"], hsv.inputs["Saturation"])

    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.name = "DP_Roughness"
    tex_r.location = (-460, -100)
    tex_r.image = rough_img

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.location = (-60, -80)
    mr_r.clamp = True
    mr_r.inputs["From Min"].default_value = 0.0
    mr_r.inputs["From Max"].default_value = 1.0
    mr_r.inputs["To Min"].default_value = rough_range[0]
    mr_r.inputs["To Max"].default_value = rough_range[1]
    nt.links.new(tex_r.outputs["Color"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.name = "DP_Normal"
    tex_n.location = (-460, -380)
    tex_n.image = normal_img

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (-60, -360)
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _make_fronds_mat(bpy: Any, mat_name: str, rgba_img: Any, rough_img: Any, normal_img: Any) -> Any:
    mat = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    mat.use_nodes = True
    mat.use_fake_user = True
    if hasattr(mat, "blend_method"):
        mat.blend_method = "CLIP"
    if hasattr(mat, "shadow_method"):
        mat.shadow_method = "CLIP"
    if hasattr(mat, "alpha_threshold"):
        mat.alpha_threshold = 0.35

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (980, 120)

    obj_info = nt.nodes.new("ShaderNodeObjectInfo")
    obj_info.location = (-780, 520)

    def _rand_map(y: float, vmin: float, vmax: float, label: str):
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = label
        mr.location = (-500, y)
        mr.clamp = True
        mr.inputs["From Min"].default_value = 0.0
        mr.inputs["From Max"].default_value = 1.0
        mr.inputs["To Min"].default_value = vmin
        mr.inputs["To Max"].default_value = vmax
        nt.links.new(obj_info.outputs["Random"], mr.inputs["Value"])
        return mr

    mr_h = _rand_map(720, 0.488, 0.512, "DP_RandHue")
    mr_s = _rand_map(520, 0.90, 1.08, "DP_RandSat")
    mr_v = _rand_map(320, 0.86, 1.14, "DP_RandVal")

    tex_rgba = nt.nodes.new("ShaderNodeTexImage")
    tex_rgba.name = "DP_Fronds_RGBA"
    tex_rgba.location = (-520, 80)
    tex_rgba.image = rgba_img

    hsv_main = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_main.location = (-160, 220)
    nt.links.new(tex_rgba.outputs["Color"], hsv_main.inputs["Color"])
    nt.links.new(mr_h.outputs["Result"], hsv_main.inputs["Hue"])
    nt.links.new(mr_s.outputs["Result"], hsv_main.inputs["Saturation"])
    nt.links.new(mr_v.outputs["Result"], hsv_main.inputs["Value"])

    hsv_trans = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_trans.location = (-160, 440)
    hsv_trans.inputs["Hue"].default_value = 0.492
    hsv_trans.inputs["Saturation"].default_value = 1.08
    hsv_trans.inputs["Value"].default_value = 1.18
    nt.links.new(tex_rgba.outputs["Color"], hsv_trans.inputs["Color"])

    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.name = "DP_Roughness"
    tex_r.location = (-520, -220)
    tex_r.image = rough_img

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.location = (-160, -200)
    mr_r.clamp = True
    mr_r.inputs["From Min"].default_value = 0.0
    mr_r.inputs["From Max"].default_value = 1.0
    mr_r.inputs["To Min"].default_value = 0.35
    mr_r.inputs["To Max"].default_value = 0.68
    nt.links.new(tex_r.outputs["Color"], mr_r.inputs["Value"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.name = "DP_Normal"
    tex_n.location = (-520, -500)
    tex_n.image = normal_img

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (-160, -480)
    nmap.inputs["Strength"].default_value = 0.85
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])

    bsdf = _get_bsdf(nt)
    bsdf.location = (180, 120)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Alpha"].default_value = 1.0
    _set_spec(bsdf, 0.35)
    nt.links.new(hsv_main.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    translucent = nt.nodes.new("ShaderNodeBsdfTranslucent")
    translucent.location = (180, 440)
    nt.links.new(hsv_trans.outputs["Color"], translucent.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], translucent.inputs["Normal"])

    mix_leaf = nt.nodes.new("ShaderNodeMixShader")
    mix_leaf.name = "DP_Leaf_Translucency"
    mix_leaf.location = (520, 180)
    mix_leaf.inputs["Fac"].default_value = 0.22
    nt.links.new(bsdf.outputs["BSDF"], mix_leaf.inputs[1])
    nt.links.new(translucent.outputs["BSDF"], mix_leaf.inputs[2])

    mr_alpha = nt.nodes.new("ShaderNodeMapRange")
    mr_alpha.name = "DP_AlphaClip"
    mr_alpha.location = (180, -180)
    mr_alpha.clamp = True
    mr_alpha.inputs["From Min"].default_value = 0.20
    mr_alpha.inputs["From Max"].default_value = 0.65
    mr_alpha.inputs["To Min"].default_value = 0.0
    mr_alpha.inputs["To Max"].default_value = 1.0
    nt.links.new(tex_rgba.outputs["Alpha"], mr_alpha.inputs["Value"])

    transparent = nt.nodes.new("ShaderNodeBsdfTransparent")
    transparent.location = (520, 340)

    mix_alpha = nt.nodes.new("ShaderNodeMixShader")
    mix_alpha.name = "DP_AlphaCutout"
    mix_alpha.location = (760, 160)
    nt.links.new(mr_alpha.outputs["Result"], mix_alpha.inputs["Fac"])
    nt.links.new(transparent.outputs["BSDF"], mix_alpha.inputs[1])
    nt.links.new(mix_leaf.outputs["Shader"], mix_alpha.inputs[2])

    nt.links.new(mix_alpha.outputs["Shader"], out.inputs["Surface"])
    return mat


def _build_materials(bpy: Any, tex_dir: Path) -> dict[str, Any]:
    imgs = {fn: _load_packed_image(bpy, tex_dir, fn, cs) for fn, cs in REQUIRED_TEXTURES}
    m_trunk = _make_opaque_part_mat(
        bpy,
        MAT_TRUNK_BASE,
        imgs["palm01.png"],
        imgs["Tree_0_Tree_0Mat_0_MR_roughness.png"],
        imgs["palm01_normal.png"],
        rough_range=(0.58, 0.92),
        normal_strength=1.0,
        spec_val=0.25,
        val_range=(0.90, 1.10),
        sat_range=(0.92, 1.08),
    )
    m_bark = _make_opaque_part_mat(
        bpy,
        MAT_BARK,
        imgs["barkpalm.png"],
        imgs["Tree_2_Tree_2Mat_0_MR_roughness.png"],
        imgs["barkpalm_normal.png"],
        rough_range=(0.62, 0.95),
        normal_strength=1.0,
        spec_val=0.22,
        val_range=(0.90, 1.10),
        sat_range=None,
    )
    m_stems = _make_opaque_part_mat(
        bpy,
        MAT_STEMS,
        imgs["frond_stem.png"],
        imgs["Tree_3_Tree_3Mat_0_MR_roughness.png"],
        imgs["frond_stem_Normal.png"],
        rough_range=(0.45, 0.82),
        normal_strength=0.9,
        spec_val=0.30,
        val_range=(0.92, 1.08),
        sat_range=None,
    )
    m_fronds = _make_fronds_mat(
        bpy,
        MAT_FRONDS,
        imgs["Tree_1_Tree_1Mat_0_Alpha.png"],
        imgs["Tree_1_Tree_1Mat_0_MR_roughness.png"],
        imgs["date_palm_leaf_Normal.png"],
    )
    return {
        "tree_0": m_trunk,
        "tree_1": m_fronds,
        "tree_2": m_bark,
        "tree_3": m_stems,
    }


def _classify_fbx_part(obj: Any) -> str | None:
    keys = [obj.name.lower()]
    if obj.data and getattr(obj.data, "materials", None):
        keys.extend(m.name.lower() for m in obj.data.materials if m)
    joined = " ".join(keys)
    for idx in ("0", "1", "2", "3"):
        if f"tree_{idx}" in joined:
            return f"tree_{idx}"
    return None


def _ensure_template(bpy: Any, asset_dir: Path) -> tuple[Any, Any, float, bool]:
    tex_dir = asset_dir / "textures"
    fbx_path = asset_dir / "Date Palm.fbx"
    if not fbx_path.is_file():
        raise FileNotFoundError(f"No se encontró Date Palm.fbx en {fbx_path}")

    mats = _build_materials(bpy, tex_dir)

    col_tpl = bpy.data.collections.get(TPL_COL_NAME)
    if col_tpl is None:
        col_tpl = bpy.data.collections.new(TPL_COL_NAME)
    col_tpl.use_fake_user = True
    col_tpl.hide_viewport = False
    col_tpl.hide_render = False
    # NUNCA dejar enlazada a scene.collection (evita palmera fantasma en origen 0,0,0)
    _unlink_col_from_tree(bpy.context.scene.collection, col_tpl)

    mesh_obj = bpy.data.objects.get(TPL_MESH_OBJ_NAME)
    created = False

    if mesh_obj is None:
        created = True
        objs_before = set(bpy.data.objects.keys())
        meshes_before = set(bpy.data.meshes.keys())
        mats_before = set(bpy.data.materials.keys())
        imgs_before = set(bpy.data.images.keys())

        bpy.ops.import_scene.fbx(filepath=str(fbx_path), use_image_search=False)
        bpy.context.view_layer.update()

        new_objs = [bpy.data.objects[n] for n in (set(bpy.data.objects.keys()) - objs_before)]
        part_objs: list[tuple[str, Any]] = []
        other_objs: list[Any] = []
        for o in new_objs:
            if o.type == "MESH":
                pkey = _classify_fbx_part(o)
                if pkey is not None:
                    part_objs.append((pkey, o))
                else:
                    other_objs.append(o)
            else:
                other_objs.append(o)

        found_keys = sorted(pk for pk, _ in part_objs)
        if found_keys != ["tree_0", "tree_1", "tree_2", "tree_3"]:
            raise RuntimeError(f"Partes FBX inesperadas al importar Date Palm.fbx: {found_keys}")

        # Orden determinista y horneado de transformaciones mundiales antes de unir
        part_objs.sort(key=lambda pair: pair[0])
        joined_candidates = []
        for pkey, o in part_objs:
            mw = o.matrix_world.copy()
            o.parent = None
            if o.data.users > 1:
                o.data = o.data.copy()
            o.data.transform(mw)
            o.data.update()
            o.matrix_world = Matrix.Identity(4)
            o.data.materials.clear()
            o.data.materials.append(mats[pkey])
            # Garantizar que cada mesh esté enlazado a scene.collection para join()
            if o.name not in bpy.context.scene.collection.objects:
                bpy.context.scene.collection.objects.link(o)
            o.hide_viewport = False
            o.hide_render = False
            joined_candidates.append(o)

        for o in other_objs:
            bpy.data.objects.remove(o, do_unlink=True)

        active_o = joined_candidates[0]
        bpy.ops.object.select_all(action="DESELECT")
        for o in joined_candidates:
            o.select_set(True)
        bpy.context.view_layer.objects.active = active_o
        if hasattr(bpy.context, "temp_override"):
            with bpy.context.temp_override(
                active_object=active_o,
                object=active_o,
                selected_objects=joined_candidates,
                selected_editable_objects=joined_candidates,
            ):
                bpy.ops.object.join()
        else:
            bpy.ops.object.join()

        mesh_obj = active_o
        mesh_obj.name = TPL_MESH_OBJ_NAME
        mesh_obj.data.name = f"{TPL_MESH_OBJ_NAME}_Data"
        mesh_obj.matrix_world = Matrix.Identity(4)

        # Verificar base en Z=0.00 y centrado en XY del tronco base
        verts = mesh_obj.data.vertices
        min_z = min(v.co.z for v in verts)
        max_z = max(v.co.z for v in verts)
        base_vs = [v.co for v in verts if v.co.z < min_z + 0.35]
        cx = sum(p.x for p in base_vs) / max(1, len(base_vs))
        cy = sum(p.y for p in base_vs) / max(1, len(base_vs))
        if abs(min_z) > 0.005 or math.hypot(cx, cy) > 0.10:
            shift = Matrix.Translation((-cx, -cy, -min_z))
            mesh_obj.data.transform(shift)
            mesh_obj.data.update()
            min_z = min(v.co.z for v in verts)
            max_z = max(v.co.z for v in verts)

        h_new = max_z - min_z
        mesh_obj["iuac_date_palm_h"] = float(h_new)
        mesh_obj["iuac_date_palm_ver"] = 1

        # Enlazar EXCLUSIVAMENTE a _Tpl_Date_Palm_SVBC
        for c in list(mesh_obj.users_collection):
            c.objects.unlink(mesh_obj)
        col_tpl.objects.link(mesh_obj)

        # Limpiar cualquier datablock temporal residual del importador FBX
        for mname in list(set(bpy.data.meshes.keys()) - meshes_before):
            m = bpy.data.meshes.get(mname)
            if m is not None and m.users == 0:
                bpy.data.meshes.remove(m)
        for mat_n in list(set(bpy.data.materials.keys()) - mats_before):
            mt = bpy.data.materials.get(mat_n)
            if mt is not None and mt.name not in (MAT_TRUNK_BASE, MAT_FRONDS, MAT_BARK, MAT_STEMS):
                if mt.users == 0:
                    bpy.data.materials.remove(mt)
        for img_n in list(set(bpy.data.images.keys()) - imgs_before):
            im = bpy.data.images.get(img_n)
            if im is not None and im.name not in {fn for fn, _ in REQUIRED_TEXTURES}:
                bpy.data.images.remove(im)
    else:
        # Asegurar enlaces, visibilidad y materiales limpios en pasadas siguientes
        mesh_obj.hide_viewport = False
        mesh_obj.hide_render = False
        for c in list(mesh_obj.users_collection):
            if c != col_tpl:
                c.objects.unlink(mesh_obj)
        if mesh_obj.name not in col_tpl.objects:
            col_tpl.objects.link(mesh_obj)
        verts = mesh_obj.data.vertices
        min_z = min(v.co.z for v in verts)
        max_z = max(v.co.z for v in verts)
        h_new = max_z - min_z
        mesh_obj["iuac_date_palm_h"] = float(h_new)

    return col_tpl, mesh_obj, float(h_new), created


def _is_bismarckia(obj: Any) -> bool:
    if "bismarck" in obj.name.lower():
        return True
    ic = obj.instance_collection
    if ic is not None and "bismarck" in ic.name.lower():
        return True
    for c in obj.users_collection:
        if "bismarck" in c.name.lower():
            return True
    return False


def _replace_empty_instances(bpy: Any, col_tpl: Any, h_new: float) -> dict[str, Any]:
    converted = 0
    bismarckias_preserved = 0
    by_col_tpl: dict[str, int] = {}
    scale_summary: dict[str, list[float]] = {}

    ratio_palm_a = H_OLD_PALM_A / h_new
    ratio_palm_med_b = H_OLD_PALM_MED_B / h_new

    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        if o.type != "EMPTY" or o.instance_type != "COLLECTION" or o.instance_collection is None:
            continue
        if _is_bismarckia(o):
            bismarckias_preserved += 1
            continue
        old_tpl = o.instance_collection.name
        if old_tpl not in OLD_PALM_TPLS:
            continue

        col_names = [c.name for c in o.users_collection]
        primary_col = col_names[0] if col_names else "Scene"
        old_s = max(abs(o.scale.x), abs(o.scale.y), abs(o.scale.z))
        old_z = float(o.location.z)

        o["iuac_dp_orig_tpl"] = old_tpl
        o["iuac_dp_orig_scale"] = [float(o.scale.x), float(o.scale.y), float(o.scale.z)]
        o["iuac_dp_orig_z"] = old_z

        new_z = old_z
        if old_tpl == "_Tpl_M4_palm_a":
            new_s = max(0.75, min(1.65, old_s * ratio_palm_a))
        elif old_tpl == "_Tpl_M3_palm_medium_b":
            new_s = max(0.80, min(1.55, old_s * ratio_palm_med_b))
            new_z = old_z + Z_MIN_OLD_PALM_MED_B * old_s
        elif old_tpl == "_Tpl_M4_areca":
            if "INT_B_Realismo_BK_PBR" in col_names:
                new_s = max(0.85, min(1.25, old_s * 1.35))
            else:
                new_s = max(0.68, min(1.08, old_s * 0.42))
                new_z = -0.09
        elif old_tpl == "_Tpl_M4_livistona":
            if "INT_B_Realismo_BK_PBR" in col_names:
                new_s = max(0.85, min(1.25, old_s * 1.35))
            else:
                new_s = max(0.65, min(1.08, old_s * 0.27))
                new_z = -0.09
        else:
            continue

        o.instance_collection = col_tpl
        o.scale = (new_s, new_s, new_s)
        o.location.z = new_z

        key = f"{primary_col}::{old_tpl}"
        by_col_tpl[key] = by_col_tpl.get(key, 0) + 1
        scale_summary.setdefault(key, []).append(round(new_s, 3))
        converted += 1

    scale_ranges = {k: [min(vs), max(vs)] for k, vs in sorted(scale_summary.items())}
    return {
        "converted_empties": converted,
        "bismarckias_preserved": bismarckias_preserved,
        "by_col_tpl": dict(sorted(by_col_tpl.items())),
        "scale_ranges": scale_ranges,
    }


def _update_gn_trees(bpy: Any, col_tpl: Any, h_new: float) -> dict[str, Any]:
    updated = 0
    details: dict[str, Any] = {}
    ratio_palm_a = H_OLD_PALM_A / h_new

    # 1. GN_Ent50k_Bosque_Palmas (900 pts)
    ng1 = bpy.data.node_groups.get("GN_Ent50k_Bosque_Palmas")
    if ng1 is not None:
        changed = False
        ci = next((n for n in ng1.nodes if n.type == "COLLECTION_INFO"), None)
        iop = next((n for n in ng1.nodes if n.type == "INSTANCE_ON_POINTS"), None)
        if ci is not None:
            if ci.inputs[0].default_value != col_tpl:
                ci.inputs[0].default_value = col_tpl
                changed = True
            if ci.inputs["Separate Children"].default_value is not False:
                ci.inputs["Separate Children"].default_value = False
                changed = True
            if ci.inputs["Reset Children"].default_value is not False:
                ci.inputs["Reset Children"].default_value = False
                changed = True
        if iop is not None:
            scale_fix = ng1.nodes.get("IUAC_DP_ScaleFix")
            if scale_fix is None:
                scale_fix = ng1.nodes.new("ShaderNodeVectorMath")
                scale_fix.name = "IUAC_DP_ScaleFix"
                scale_fix.operation = "SCALE"
                scale_fix.location = (iop.location.x - 190, iop.location.y - 160)
                changed = True
            if abs(scale_fix.inputs["Scale"].default_value - ratio_palm_a) > 1e-5:
                scale_fix.inputs["Scale"].default_value = ratio_palm_a
                changed = True

            scale_in = iop.inputs["Scale"]
            cur_links = list(scale_in.links)
            already_wired = (len(cur_links) == 1 and cur_links[0].from_node == scale_fix)
            if not already_wired:
                if cur_links:
                    orig_sock = cur_links[0].from_socket
                    for lk in cur_links:
                        ng1.links.remove(lk)
                    if not scale_fix.inputs[0].links or scale_fix.inputs[0].links[0].from_socket != orig_sock:
                        for lk in list(scale_fix.inputs[0].links):
                            ng1.links.remove(lk)
                        ng1.links.new(orig_sock, scale_fix.inputs[0])
                ng1.links.new(scale_fix.outputs["Vector"], scale_in)
                changed = True
        if changed:
            updated += 1
        details["GN_Ent50k_Bosque_Palmas"] = {"changed": changed, "scale_mult": round(ratio_palm_a, 4)}

    # 2. GN_Horizonte_Palmas_Perimetral (220 pts)
    ng2 = bpy.data.node_groups.get("GN_Horizonte_Palmas_Perimetral")
    if ng2 is not None:
        changed = False
        ci = next((n for n in ng2.nodes if n.type == "COLLECTION_INFO"), None)
        iop = next((n for n in ng2.nodes if n.type == "INSTANCE_ON_POINTS"), None)
        if ci is not None:
            if ci.inputs[0].default_value != col_tpl:
                ci.inputs[0].default_value = col_tpl
                changed = True
            if ci.inputs["Separate Children"].default_value is not False:
                ci.inputs["Separate Children"].default_value = False
                changed = True
            if ci.inputs["Reset Children"].default_value is not False:
                ci.inputs["Reset Children"].default_value = False
                changed = True
        if iop is not None and iop.inputs["Scale"].links:
            src = iop.inputs["Scale"].links[0].from_node
            if src.type == "RANDOM_VALUE":
                if abs(src.inputs[2].default_value - 1.35) > 1e-5:
                    src.inputs[2].default_value = 1.35
                    changed = True
                if abs(src.inputs[3].default_value - 2.10) > 1e-5:
                    src.inputs[3].default_value = 2.10
                    changed = True
        if changed:
            updated += 1
        details["GN_Horizonte_Palmas_Perimetral"] = {"changed": changed, "scale_range": [1.35, 2.10]}

    return {"updated_gn": updated, "details": details}


def _count_old_palm_refs(bpy: Any) -> dict[str, int]:
    refs: dict[str, int] = {}
    for o in bpy.data.objects:
        if o.type == "EMPTY" and o.instance_type == "COLLECTION" and o.instance_collection is not None:
            cn = o.instance_collection.name
            if cn in OLD_PALM_TPLS:
                refs[f"EMPTY::{cn}"] = refs.get(f"EMPTY::{cn}", 0) + 1
    for ng in bpy.data.node_groups:
        for n in ng.nodes:
            if n.type == "COLLECTION_INFO" and n.inputs[0].default_value is not None:
                cn = n.inputs[0].default_value.name
                if cn in OLD_PALM_TPLS:
                    refs[f"GN::{ng.name}::{cn}"] = refs.get(f"GN::{ng.name}::{cn}", 0) + 1
    return refs


def _isolate_old_templates(bpy: Any, remaining_refs: dict[str, int]) -> list[str]:
    isolated = []
    used_tpls = {k.split("::")[-1] for k in remaining_refs.keys()}
    for cn in OLD_PALM_TPLS:
        if cn in used_tpls:
            continue
        c = bpy.data.collections.get(cn)
        if c is None:
            continue
        c.use_fake_user = True
        _unlink_col_from_tree(bpy.context.scene.collection, c)
        c.hide_viewport = True
        c.hide_render = True
        isolated.append(cn)
    return isolated


def sustituir_palmeras_date_palm_svbc(bpy: Any, asset_dir: str | Path | None = None) -> dict[str, Any]:
    adir = Path(asset_dir) if asset_dir else DEFAULT_ASSET_DIR
    col_tpl, mesh_obj, h_new, tpl_created = _ensure_template(bpy, adir)
    emp_rep = _replace_empty_instances(bpy, col_tpl, h_new)
    gn_rep = _update_gn_trees(bpy, col_tpl, h_new)
    rem_refs = _count_old_palm_refs(bpy)
    isolated = _isolate_old_templates(bpy, rem_refs)

    # Confirmar conteo de vértices/polígonos de la nueva plantilla
    n_verts = len(mesh_obj.data.vertices)
    n_polys = len(mesh_obj.data.polygons)
    in_scene_tree = (TPL_COL_NAME in bpy.context.scene.collection.children)

    return {
        "template_col": TPL_COL_NAME,
        "template_mesh": TPL_MESH_OBJ_NAME,
        "template_created": tpl_created,
        "template_in_scene_root": in_scene_tree,
        "template_verts": n_verts,
        "template_polys": n_polys,
        "template_height_m": round(h_new, 4),
        **emp_rep,
        **gn_rep,
        "remaining_old_palm_refs": rem_refs,
        "isolated_old_templates": isolated,
    }


def _parse_cli_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--asset-dir", default=str(DEFAULT_ASSET_DIR))
    p.add_argument("--save", default="")
    return p.parse_args(argv)


if __name__ == "__main__":
    import bpy as _bpy

    args = _parse_cli_args()
    res = sustituir_palmeras_date_palm_svbc(_bpy, asset_dir=args.asset_dir)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if args.save:
        _bpy.ops.wm.save_as_mainfile(filepath=args.save, compress=True)
