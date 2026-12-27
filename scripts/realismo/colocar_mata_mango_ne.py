"""
scripts/realismo/colocar_mata_mango_ne.py

Coloca de forma 100% idempotente e instanciada la mata de mango real
(`Mango Tree.glb`) en el receso Noreste del edificio IUAC, calibrada contra
el círculo amarillo de referencia del usuario.

- Plantilla `_Tpl_Mango_Tree_NE` desenlazada de `scene.collection` (0 fantasma en origen).
- Instancia `Realismo_Mango_Tree_NE` en `06_Ext_Vialidad_y_Entorno`.
- NO invierte UVs (verificado: glTF 2.0 ya entrega native UV hit-rate 100.0% / 85.2%).
- Empaqueta las 4 texturas PNG con nombres limpios y shaders PBR con translucidez solar.
- Compatible con Blender 3.6.23 LTS.

Uso:
  blender --background 10_MAESTRO_REALISMO_L4.blend --python-exit-code 1 \
    --python scripts/realismo/colocar_mata_mango_ne.py -- \
    --output 10_MAESTRO_REALISMO_L4.blend \
    --report-json mango_ne_report.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
ASSET_DIR = REPO_ROOT / "assets" / "modelos" / "mango_tree"
GLB_PATH = ASSET_DIR / "Mango Tree.glb"
TEX_DIR = ASSET_DIR / "textures"

TPL_COL_NAME = "_Tpl_Mango_Tree_NE"
INST_NAME = "Realismo_Mango_Tree_NE"
TARGET_COL_NAME = "06_Ext_Vialidad_y_Entorno"
ROOT_NAME = "INT_FINAL_Edificio_IUAC_Root"

# Calibrated placement in INT_FINAL_Edificio_IUAC_Root local coordinates
LOCAL_POS = (28.25, 42.15, -0.215)
LOCAL_ROT_Z_DEG = 170.0
LOCAL_SCALE = 1.65

TEX_SPECS = {
    "leaves": ("leaves_Material.001_0_Alpha.png", "MangoTree_leaves_Alpha.png", "sRGB"),
    "trunk_albedo": ("Trunk_albedo.png", "MangoTree_Trunk_albedo.png", "sRGB"),
    "trunk_normal": ("Trunk_Normal.png", "MangoTree_Trunk_Normal.png", "Non-Color"),
    "mango": ("mango_diffuse.png", "MangoTree_mango_diffuse.png", "sRGB"),
}


def _parse_args() -> argparse.Namespace:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True)
    ap.add_argument("--report-json", required=True)
    return ap.parse_args(argv)


def _unlink_col_recursive(parent_col: bpy.types.Collection, target: bpy.types.Collection) -> bool:
    removed = False
    if target.name in parent_col.children:
        parent_col.children.unlink(target)
        removed = True
    for ch in list(parent_col.children):
        if _unlink_col_recursive(ch, target):
            removed = True
    return removed


def _is_col_linked_recursive(parent_col: bpy.types.Collection, target_name: str) -> bool:
    for ch in parent_col.children:
        if ch.name == target_name:
            return True
        if _is_col_linked_recursive(ch, target_name):
            return True
    return False


def _set_specular(bsdf: bpy.types.Node, val: float) -> None:
    for k in ("Specular IOR Level", "Specular"):
        if k in bsdf.inputs:
            bsdf.inputs[k].default_value = float(val)
            return


def _cleanup_previous() -> None:
    # Remove previous instances and template objects
    for ob in list(bpy.data.objects):
        if ob.name.startswith((INST_NAME, "_Tpl_Mango_")):
            bpy.data.objects.remove(ob, do_unlink=True)

    # Unlink and remove previous template collection
    old_col = bpy.data.collections.get(TPL_COL_NAME)
    if old_col is not None:
        for ob in list(old_col.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        _unlink_col_recursive(bpy.context.scene.collection, old_col)
        bpy.data.collections.remove(old_col)

    # Clean orphan materials, meshes, images from previous runs
    for m in list(bpy.data.materials):
        if m.name.startswith("Mat_Mango_Tree_") and m.users == 0:
            bpy.data.materials.remove(m)
    for me in list(bpy.data.meshes):
        if me.name.startswith(("_Tpl_Mango_", "MangoTree_")) and me.users == 0:
            bpy.data.meshes.remove(me)
    for im in list(bpy.data.images):
        if im.name.startswith(("MangoTree_", "_Tpl_Mango_")) and im.users == 0:
            bpy.data.images.remove(im)


def _load_packed_tex(src_name: str, clean_name: str, colorspace: str) -> bpy.types.Image:
    fp = TEX_DIR / src_name
    if not fp.is_file():
        raise FileNotFoundError(f"Missing texture file: {fp}")
    old = bpy.data.images.get(clean_name)
    if old is not None and old.users == 0:
        bpy.data.images.remove(old)
    img = bpy.data.images.load(str(fp), check_existing=False)
    img.name = clean_name
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def _build_leaves_mat(img_leaves: bpy.types.Image) -> bpy.types.Material:
    mat = bpy.data.materials.get("Mat_Mango_Tree_Hojas")
    if mat is not None:
        bpy.data.materials.remove(mat, do_unlink=True)
    mat = bpy.data.materials.new("Mat_Mango_Tree_Hojas")
    mat.use_nodes = True
    mat.blend_method = "CLIP"
    mat.shadow_method = "CLIP"
    mat.alpha_threshold = 0.45
    mat.use_backface_culling = False

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (820, 80)

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-520, 100)
    tex.image = img_leaves

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 220)
    bsdf.inputs["Roughness"].default_value = 0.48
    bsdf.inputs["Metallic"].default_value = 0.0
    _set_specular(bsdf, 0.25)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (-220, -40)
    hsv.inputs["Hue"].default_value = 0.5
    hsv.inputs["Saturation"].default_value = 1.06
    hsv.inputs["Value"].default_value = 1.15
    nt.links.new(tex.outputs["Color"], hsv.inputs["Color"])

    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    trans.location = (0, -60)
    nt.links.new(hsv.outputs["Color"], trans.inputs["Color"])

    mix_leaf = nt.nodes.new("ShaderNodeMixShader")
    mix_leaf.location = (320, 140)
    mix_leaf.inputs["Fac"].default_value = 0.20
    nt.links.new(bsdf.outputs["BSDF"], mix_leaf.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mix_leaf.inputs[2])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.location = (-160, -280)
    mr.clamp = True
    mr.inputs["From Min"].default_value = 0.25
    mr.inputs["From Max"].default_value = 0.60
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 1.0
    nt.links.new(tex.outputs["Alpha"], mr.inputs["Value"])

    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (320, -100)

    mix_alpha = nt.nodes.new("ShaderNodeMixShader")
    mix_alpha.location = (580, 80)
    nt.links.new(mr.outputs["Result"], mix_alpha.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix_alpha.inputs[1])
    nt.links.new(mix_leaf.outputs["Shader"], mix_alpha.inputs[2])

    nt.links.new(mix_alpha.outputs["Shader"], out.inputs["Surface"])
    return mat


def _build_trunk_mat(img_alb: bpy.types.Image, img_nrm: bpy.types.Image) -> bpy.types.Material:
    mat = bpy.data.materials.get("Mat_Mango_Tree_Tronco")
    if mat is not None:
        bpy.data.materials.remove(mat, do_unlink=True)
    mat = bpy.data.materials.new("Mat_Mango_Tree_Tronco")
    mat.use_nodes = True
    mat.blend_method = "OPAQUE"
    mat.shadow_method = "OPAQUE"

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 80)

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.location = (-360, 180)
    tex_alb.image = img_alb

    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.location = (-360, -120)
    tex_nrm.image = img_nrm

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (-60, -120)
    nmap.inputs["Strength"].default_value = 0.90
    nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 80)
    bsdf.inputs["Roughness"].default_value = 0.88
    bsdf.inputs["Metallic"].default_value = 0.0
    _set_specular(bsdf, 0.20)
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _build_fruit_mat(img_mango: bpy.types.Image) -> bpy.types.Material:
    mat = bpy.data.materials.get("Mat_Mango_Tree_Frutos")
    if mat is not None:
        bpy.data.materials.remove(mat, do_unlink=True)
    mat = bpy.data.materials.new("Mat_Mango_Tree_Frutos")
    mat.use_nodes = True
    mat.blend_method = "OPAQUE"
    mat.shadow_method = "OPAQUE"

    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 80)

    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-260, 80)
    tex.image = img_mango

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (100, 80)
    bsdf.inputs["Roughness"].default_value = 0.36
    bsdf.inputs["Metallic"].default_value = 0.0
    _set_specular(bsdf, 0.38)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def main() -> int:
    args = _parse_args()
    out_path = Path(args.output)
    report_path = Path(args.report_json)

    assert GLB_PATH.is_file(), f"Missing GLB: {GLB_PATH}"
    for src_name, _, _ in TEX_SPECS.values():
        assert (TEX_DIR / src_name).is_file(), f"Missing texture: {TEX_DIR / src_name}"

    scene = bpy.context.scene
    root = bpy.data.objects.get(ROOT_NAME)
    assert root is not None, f"Missing root object: {ROOT_NAME}"
    target_col = bpy.data.collections.get(TARGET_COL_NAME)
    assert target_col is not None, f"Missing target collection: {TARGET_COL_NAME}"

    # 1. Idempotent cleanup
    _cleanup_previous()

    # 2. Import Mango Tree.glb
    before_objs = set(bpy.data.objects)
    before_mats = set(bpy.data.materials)
    before_imgs = set(bpy.data.images)
    before_meshes = set(bpy.data.meshes)

    bpy.ops.import_scene.gltf(filepath=str(GLB_PATH))
    bpy.context.view_layer.update()

    new_objs = [o for o in bpy.data.objects if o not in before_objs]
    new_meshes = [o for o in new_objs if o.type == "MESH"]
    new_non_meshes = [o for o in new_objs if o.type != "MESH"]
    assert len(new_meshes) == 3, f"Expected 3 meshes from GLB, got {[o.name for o in new_meshes]}"

    role_map: dict[str, bpy.types.Object] = {}
    for ob in new_meshes:
        sig = (ob.name + " " + " ".join(m.name for m in ob.data.materials if m)).lower()
        if "leaves" in sig or "001" in sig:
            role_map["leaves"] = ob
        elif "002" in sig or "trunk" in sig:
            role_map["trunk"] = ob
        elif "004" in sig or "mango" in sig:
            role_map["fruit"] = ob
    assert set(role_map.keys()) == {"leaves", "trunk", "fruit"}, (
        f"Failed to classify 3 meshes: {[(o.name, [m.name for m in o.data.materials if m]) for o in new_meshes]}"
    )

    # 3. Bake world transform into mesh data and remove non-mesh scene_root
    for role, ob in role_map.items():
        mw = ob.matrix_world.copy()
        ob.parent = None
        ob.matrix_parent_inverse.identity()
        ob.matrix_world = Matrix.Identity(4)
        ob.data.transform(mw)
        ob.data.update()

    for nm in new_non_meshes:
        bpy.data.objects.remove(nm, do_unlink=True)

    # Normalize pivot: center of trunk base at (0, 0), min Z = 0.000
    all_zmin = min(v.co.z for ob in role_map.values() for v in ob.data.vertices)
    trunk_low = [v.co for v in role_map["trunk"].data.vertices if v.co.z < all_zmin + 0.30]
    assert trunk_low, "No trunk base vertices found"
    base_x = sum(p.x for p in trunk_low) / len(trunk_low)
    base_y = sum(p.y for p in trunk_low) / len(trunk_low)
    shift = Matrix.Translation((-base_x, -base_y, -all_zmin))

    rename_objs = {
        "trunk": "_Tpl_Mango_Tronco",
        "leaves": "_Tpl_Mango_Hojas",
        "fruit": "_Tpl_Mango_Frutos",
    }
    for role, ob in role_map.items():
        ob.data.transform(shift)
        ob.data.update()
        ob.name = rename_objs[role]
        ob.data.name = rename_objs[role] + "_Mesh"
        ob.location = (0.0, 0.0, 0.0)
        ob.rotation_euler = (0.0, 0.0, 0.0)
        ob.scale = (1.0, 1.0, 1.0)
        # Note: Do NOT invert UVs; glTF 2.0 importer already delivers native V orientation!

    # Link template meshes ONLY into _Tpl_Mango_Tree_NE (unlinked from Scene Collection)
    tpl_col = bpy.data.collections.new(TPL_COL_NAME)
    for ob in role_map.values():
        for uc in list(ob.users_collection):
            uc.objects.unlink(ob)
        tpl_col.objects.link(ob)

    # 4. Load & pack clean textures + build PBR shaders
    packed_imgs = {k: _load_packed_tex(*spec) for k, spec in TEX_SPECS.items()}
    mat_leaves = _build_leaves_mat(packed_imgs["leaves"])
    mat_trunk = _build_trunk_mat(packed_imgs["trunk_albedo"], packed_imgs["trunk_normal"])
    mat_fruit = _build_fruit_mat(packed_imgs["mango"])

    for role, mat in (("leaves", mat_leaves), ("trunk", mat_trunk), ("fruit", mat_fruit)):
        ob = role_map[role]
        ob.data.materials.clear()
        ob.data.materials.append(mat)

    # Clean up temporary GLB-imported mats/images/meshes now unreferenced
    for m in list(bpy.data.materials):
        if m not in before_mats and not m.name.startswith("Mat_Mango_Tree_") and m.users == 0:
            bpy.data.materials.remove(m)
    for im in list(bpy.data.images):
        if im not in before_imgs and not im.name.startswith("MangoTree_") and im.users == 0:
            bpy.data.images.remove(im)
    for me in list(bpy.data.meshes):
        if me not in before_meshes and not me.name.startswith("_Tpl_Mango_") and me.users == 0:
            bpy.data.meshes.remove(me)

    # Ensure sufficient transparent bounces for dense layered alpha foliage in Cycles
    scene.cycles.transparent_max_bounces = max(int(scene.cycles.transparent_max_bounces), 24)

    # 5. Create collection instance in 06_Ext_Vialidad_y_Entorno
    R = root.matrix_world.copy()
    Ri = R.inverted()
    M_local = (
        Matrix.Translation(LOCAL_POS)
        @ Matrix.Rotation(math.radians(LOCAL_ROT_Z_DEG), 4, "Z")
        @ Matrix.Diagonal((LOCAL_SCALE, LOCAL_SCALE, LOCAL_SCALE, 1.0))
    )
    inst = bpy.data.objects.new(INST_NAME, None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = tpl_col
    target_col.objects.link(inst)
    inst.matrix_world = R @ M_local
    inst.hide_viewport = False
    inst.hide_render = False
    bpy.context.view_layer.update()

    # 6. Mandatory mathematical assertions
    mw_inst = inst.matrix_world.copy()
    min_lx = min_ly = min_lz = 1e9
    max_lx = max_ly = max_lz = -1e9
    min_wx = min_wy = min_wz = 1e9
    max_wx = max_wy = max_wz = -1e9
    mesh_stats = {}

    for role, ob in role_map.items():
        mesh_stats[ob.name] = {
            "verts": len(ob.data.vertices),
            "polys": len(ob.data.polygons),
            "materials": [m.name for m in ob.data.materials if m],
        }
        for v in ob.data.vertices:
            pw = mw_inst @ v.co
            pl = Ri @ pw
            if pw.x < min_wx: min_wx = pw.x
            if pw.x > max_wx: max_wx = pw.x
            if pw.y < min_wy: min_wy = pw.y
            if pw.y > max_wy: max_wy = pw.y
            if pw.z < min_wz: min_wz = pw.z
            if pw.z > max_wz: max_wz = pw.z
            if pl.x < min_lx: min_lx = pl.x
            if pl.x > max_lx: max_lx = pl.x
            if pl.y < min_ly: min_ly = pl.y
            if pl.y > max_ly: max_ly = pl.y
            if pl.z < min_lz: min_lz = pl.z
            if pl.z > max_lz: max_lz = pl.z

    tpl_linked = _is_col_linked_recursive(scene.collection, TPL_COL_NAME)
    mango_unpacked = [im.name for im in packed_imgs.values() if im.packed_file is None]
    all_unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    neg_scales = [
        o.name
        for o in (inst, *role_map.values())
        if o.scale.x < 0 or o.scale.y < 0 or o.scale.z < 0
    ]

    assert not tpl_linked, f"{TPL_COL_NAME} must NOT be linked to scene.collection!"
    assert len(mango_unpacked) == 0, f"Unpacked mango textures: {mango_unpacked}"
    assert len(neg_scales) == 0, f"Negative scales found: {neg_scales}"
    assert min_lx > 20.90, f"Canopy clips West wall X=20.80: min_lx={min_lx:.3f}"
    assert min_ly > 36.15, f"Canopy clips South wall Y=36.05: min_ly={min_ly:.3f}"
    assert max_ly < 48.20, f"Canopy intrudes past North limit Y=48.20: max_ly={max_ly:.3f}"
    assert -0.16 <= min_wz <= -0.09, f"Trunk base Z out of range [-0.16, -0.09]: min_wz={min_wz:.3f}"
    assert 10.5 <= max_wz <= 12.2, f"Canopy height out of range [10.5, 12.2]: max_wz={max_wz:.3f}"

    report = {
        "instance_name": INST_NAME,
        "template_collection": TPL_COL_NAME,
        "target_collection": TARGET_COL_NAME,
        "tpl_linked_in_scene": tpl_linked,
        "local_pos": list(LOCAL_POS),
        "local_rot_z_deg": LOCAL_ROT_Z_DEG,
        "local_scale": LOCAL_SCALE,
        "native_shift_applied": [round(base_x, 4), round(base_y, 4), round(all_zmin, 4)],
        "local_bbox": {
            "x": [round(min_lx, 3), round(max_lx, 3)],
            "y": [round(min_ly, 3), round(max_ly, 3)],
            "z": [round(min_lz, 3), round(max_lz, 3)],
            "width_x_m": round(max_lx - min_lx, 3),
            "depth_y_m": round(max_ly - min_ly, 3),
            "height_z_m": round(max_lz - min_lz, 3),
        },
        "world_bbox": {
            "x": [round(min_wx, 3), round(max_wx, 3)],
            "y": [round(min_wy, 3), round(max_wy, 3)],
            "z": [round(min_wz, 3), round(max_wz, 3)],
        },
        "transparent_max_bounces": int(scene.cycles.transparent_max_bounces),
        "packed_mango_textures": [im.name for im in packed_imgs.values()],
        "unpacked_mango_count": len(mango_unpacked),
        "total_unpacked_images": len(all_unpacked),
        "negative_scale_count": len(neg_scales),
        "meshes": mesh_stats,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_path), compress=True)
    print(f"[MANGO_OK] {json.dumps(report, ensure_ascii=False)}", flush=True)
    print(f"[MANGO_SAVED] {out_path} ({out_path.stat().st_size} B)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
