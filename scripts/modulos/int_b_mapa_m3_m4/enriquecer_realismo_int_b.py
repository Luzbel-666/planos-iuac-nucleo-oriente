"""
scripts/modulos/int_b_mapa_m3_m4/enriquecer_realismo_int_b.py

Upgrade de fotorrealismo para `INT_B` usando:
- Modelos 3D reales gratuitos de BlenderKit (`is_free:true`) + biblioteca local
  Poly Haven / BlenderKit de `Planos IUAC` (instancing por colección, 0 duplicación RAM).
- Texturas PBR reales `2K-JPG` CC0 de ambientCG (`CorrugatedSteel007A`,
  `CorrugatedSteel005`, `Concrete034`, `Asphalt031`, `Grass004`, `Ground037`).
- Reparación en memoria de los 3 techos negros de `M4_Edif_H1_*`
  (`UV/FLAT` -> `Object/BOX` en `Mat_M4_Edif_*`).

Compatible estrictamente con Blender 3.6.23 LTS:
- Principled BSDF localizado por `n.type == 'BSDF_PRINCIPLED'`.
- `sRGB` en Color/Albedo y `Non-Color` en Roughness/Metallic/Normal.
- Todos los props nuevos viven en `00_Slot_Macro_Zona_Deportiva_M3/INT_B_Realismo_BK_PBR`.
- Ninguna colección plantilla `_Tpl_INTB_*` queda ligada a `scene.collection`.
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
from _common import PROJECT_ROOT, get_bsdf, make_col

TEX_INTB = PROJECT_ROOT / "escenas" / "assets" / "textures" / "int_b_m3_m4"
MOD_INTB = PROJECT_ROOT / "escenas" / "assets" / "models" / "int_b_m3_m4"
MOD_M4 = PROJECT_ROOT / "escenas" / "assets" / "models" / "m4_svbc"
MOD_F360 = PROJECT_ROOT / "escenas" / "assets" / "models" / "fachada_360"
CAL_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "calibracion_satelital_int_b.json"

Z_GROUND_Z18 = -0.092
Z_ISLAND_TOP = 0.160
Z_MEADOW_TOP = 0.058


def _load_img(path: Path, colorspace: str) -> bpy.types.Image:
    key = path.name
    for im in bpy.data.images:
        if im.name == key or (im.filepath and Path(bpy.path.abspath(im.filepath)).resolve() == path.resolve()):
            im.colorspace_settings.name = colorspace
            return im
    im = bpy.data.images.load(str(path.resolve()), check_existing=True)
    im.colorspace_settings.name = colorspace
    return im


def _acg_files(asset_id: str) -> dict[str, Path]:
    d = TEX_INTB / asset_id
    out: dict[str, Path] = {}
    for suf, k in (
        ("_Color.jpg", "color"),
        ("_Roughness.jpg", "rough"),
        ("_NormalGL.jpg", "normal"),
        ("_Metalness.jpg", "metal"),
    ):
        p = d / f"{asset_id}_2K-JPG{suf}"
        if p.is_file():
            out[k] = p
    return out


def _make_box_pbr_material(
    name: str,
    asset_id: str,
    scale: float,
    tint_rgb: tuple[float, float, float] | None = None,
    tint_fac: float = 0.0,
    rough_bias: tuple[float, float] | None = None,
    metallic_override: float | None = None,
    normal_strength: float = 0.85,
    weathering_noise: float = 0.0,
    weathering_scale: float = 0.05,
) -> bpy.types.Material:
    files = _acg_files(asset_id)
    if "color" not in files:
        raise FileNotFoundError(f"Faltan texturas ambientCG para {asset_id} en {TEX_INTB / asset_id}")

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (700, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (380, 0)
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-860, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-660, 0)
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    img_col = nt.nodes.new("ShaderNodeTexImage")
    img_col.location = (-400, 260)
    img_col.image = _load_img(files["color"], "sRGB")
    img_col.projection = "BOX"
    img_col.projection_blend = 0.25
    nt.links.new(mp.outputs["Vector"], img_col.inputs["Vector"])

    col_out = img_col.outputs["Color"]
    if tint_rgb is not None and tint_fac > 0.0:
        mix_t = nt.nodes.new("ShaderNodeMixRGB")
        mix_t.location = (-80, 260)
        mix_t.blend_type = "MIX"
        mix_t.inputs["Fac"].default_value = tint_fac
        mix_t.inputs["Color2"].default_value = (tint_rgb[0], tint_rgb[1], tint_rgb[2], 1.0)
        nt.links.new(col_out, mix_t.inputs["Color1"])
        col_out = mix_t.outputs["Color"]

    if weathering_noise > 0.0:
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.location = (-400, 520)
        ns.inputs["Scale"].default_value = weathering_scale
        ns.inputs["Detail"].default_value = 5.0
        ns.inputs["Roughness"].default_value = 0.62
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
        cr = nt.nodes.new("ShaderNodeValToRGB")
        cr.location = (-160, 520)
        cr.color_ramp.elements[0].position = 0.28
        cr.color_ramp.elements[0].color = (0.76, 0.74, 0.70, 1.0)
        cr.color_ramp.elements[1].position = 0.74
        cr.color_ramp.elements[1].color = (1.0, 1.0, 0.99, 1.0)
        nt.links.new(ns.outputs["Fac"], cr.inputs["Fac"])
        mix_w = nt.nodes.new("ShaderNodeMixRGB")
        mix_w.location = (120, 280)
        mix_w.blend_type = "MULTIPLY"
        mix_w.inputs["Fac"].default_value = weathering_noise
        nt.links.new(col_out, mix_w.inputs["Color1"])
        nt.links.new(cr.outputs["Color"], mix_w.inputs["Color2"])
        col_out = mix_w.outputs["Color"]

    nt.links.new(col_out, bsdf.inputs["Base Color"])

    if "metal" in files and metallic_override is None:
        img_met = nt.nodes.new("ShaderNodeTexImage")
        img_met.location = (-400, -10)
        img_met.image = _load_img(files["metal"], "Non-Color")
        img_met.projection = "BOX"
        img_met.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], img_met.inputs["Vector"])
        nt.links.new(img_met.outputs["Color"], bsdf.inputs["Metallic"])
    elif metallic_override is not None:
        bsdf.inputs["Metallic"].default_value = metallic_override

    if "rough" in files:
        img_rgh = nt.nodes.new("ShaderNodeTexImage")
        img_rgh.location = (-400, -260)
        img_rgh.image = _load_img(files["rough"], "Non-Color")
        img_rgh.projection = "BOX"
        img_rgh.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], img_rgh.inputs["Vector"])
        if rough_bias is not None:
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.location = (-60, -260)
            mr.clamp = True
            mr.inputs["To Min"].default_value = rough_bias[0]
            mr.inputs["To Max"].default_value = rough_bias[1]
            nt.links.new(img_rgh.outputs["Color"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
        else:
            nt.links.new(img_rgh.outputs["Color"], bsdf.inputs["Roughness"])

    if "normal" in files:
        img_nor = nt.nodes.new("ShaderNodeTexImage")
        img_nor.location = (-400, -520)
        img_nor.image = _load_img(files["normal"], "Non-Color")
        img_nor.projection = "BOX"
        img_nor.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], img_nor.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-60, -520)
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(img_nor.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _build_tropical_meadow_material(name: str, green_bias: float = 0.52) -> bpy.types.Material:
    """Mezcla PBR real 2K de Grass004 + Ground037 (tierra arenosa tropical) por ruido multi-escala."""
    grass = _acg_files("Grass004")
    ground = _acg_files("Ground037")
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (520, 0)
    bsdf.inputs["Specular"].default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-980, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-780, 0)
    mp.inputs["Scale"].default_value = (0.18, 0.18, 0.18)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    # Máscara multi-escala (manchas secas orgánicas tropicales)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-760, 420)
    n_mac.inputs["Scale"].default_value = 0.032
    n_mac.inputs["Detail"].default_value = 6.0
    n_mac.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], n_mac.inputs["Vector"])

    cr = nt.nodes.new("ShaderNodeValToRGB")
    cr.location = (-500, 420)
    lo = max(0.15, 0.62 - green_bias * 0.45)
    hi = min(0.85, lo + 0.30)
    cr.color_ramp.elements[0].position = lo
    cr.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cr.color_ramp.elements[1].position = hi
    cr.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(n_mac.outputs["Fac"], cr.inputs["Fac"])

    def _tex(path: Path, cs: str, y: float) -> bpy.types.Node:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.location = (-480, y)
        tn.image = _load_img(path, cs)
        tn.projection = "BOX"
        tn.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        return tn

    g_col = _tex(grass["color"], "sRGB", 180)
    s_col = _tex(ground["color"], "sRGB", -60)
    g_rgh = _tex(grass["rough"], "Non-Color", -300)
    s_rgh = _tex(ground["rough"], "Non-Color", -520)
    g_nor = _tex(grass["normal"], "Non-Color", -760)
    s_nor = _tex(ground["normal"], "Non-Color", -980)

    # Mezcla Color (Grass -> Ground en zonas secas)
    mix_c = nt.nodes.new("ShaderNodeMixRGB")
    mix_c.location = (-80, 160)
    nt.links.new(cr.outputs["Color"], mix_c.inputs["Fac"])
    nt.links.new(g_col.outputs["Color"], mix_c.inputs["Color1"])
    nt.links.new(s_col.outputs["Color"], mix_c.inputs["Color2"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.location = (180, 160)
    hsv.inputs["Hue"].default_value = 0.495
    hsv.inputs["Saturation"].default_value = 0.88
    hsv.inputs["Value"].default_value = 0.90
    nt.links.new(mix_c.outputs["Color"], hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    # Mezcla Roughness (0.76..0.95 mate natural)
    mix_r = nt.nodes.new("ShaderNodeMixRGB")
    mix_r.location = (-80, -340)
    nt.links.new(cr.outputs["Color"], mix_r.inputs["Fac"])
    nt.links.new(g_rgh.outputs["Color"], mix_r.inputs["Color1"])
    nt.links.new(s_rgh.outputs["Color"], mix_r.inputs["Color2"])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.location = (180, -340)
    mr.clamp = True
    mr.inputs["To Min"].default_value = 0.78
    mr.inputs["To Max"].default_value = 0.95
    nt.links.new(mix_r.outputs["Color"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    # Mezcla Normal
    mix_n = nt.nodes.new("ShaderNodeMixRGB")
    mix_n.location = (-80, -820)
    nt.links.new(cr.outputs["Color"], mix_n.inputs["Fac"])
    nt.links.new(g_nor.outputs["Color"], mix_n.inputs["Color1"])
    nt.links.new(s_nor.outputs["Color"], mix_n.inputs["Color2"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (180, -820)
    nm.inputs["Strength"].default_value = 0.90
    nt.links.new(mix_n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _fix_m4_edif_black_roofs() -> tuple[int, int]:
    """
    Corrige en memoria los techos negros de M4_Edif_*:
    1) Materiales UV/FLAT -> Object/BOX + Mix blanco luminoso.
    2) Geometría coplanar Z-fighting: eleva +0.04 m las caras superiores de
       techo (`Mat_M4_Edif_Techo_*`) que coinciden al mismo Z con muros
       (`Mat_M4_Edif_Muro_Concreto`) en los 9 edificios afectados.
    """
    fixed = 0
    for mn in ("Mat_M4_Edif_Techo_Losa_Blanca", "Mat_M4_Edif_Muro_Concreto", "Mat_M4_Edif_Zocalo_Oscuro"):
        m = bpy.data.materials.get(mn)
        if m is None or not m.use_nodes:
            continue
        nt = m.node_tree
        tc = next((n for n in nt.nodes if n.type == "TEX_COORD"), None)
        mp = next((n for n in nt.nodes if n.type == "MAPPING"), None)
        if tc is not None and mp is not None:
            for lk in list(nt.links):
                if lk.from_node == tc and lk.to_node == mp and lk.from_socket.name == "UV":
                    nt.links.remove(lk)
                    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
                    fixed += 1
        for n in nt.nodes:
            if n.type == "TEX_IMAGE":
                n.projection = "BOX"
                n.projection_blend = 0.25
                if n.image and n.image.name.lower().endswith(("_color.jpg", "_diff.jpg", "_diff.png")):
                    n.image.colorspace_settings.name = "sRGB"
        # Asegurar techo blanco luminoso real (sin Mix multiplicativo oscuro)
        if mn == "Mat_M4_Edif_Techo_Losa_Blanca":
            for n in nt.nodes:
                if n.type == "MIX" and n.data_type == "RGBA":
                    n.inputs[0].default_value = 0.45
                    n.inputs[7].default_value = (0.86, 0.85, 0.82, 1.0)
                    fixed += 1
                elif n.type == "MIX_RGB":
                    n.inputs["Fac"].default_value = 0.45
                    n.inputs["Color2"].default_value = (0.86, 0.85, 0.82, 1.0)
                    fixed += 1

    # Geometría Z-fighting: levantar f17 (+0.04 m) cuando coincide con tope de muro
    lifted_buildings = 0
    for o in bpy.data.objects:
        if o.type != "MESH" or not o.name.startswith("M4_Edif_") or not o.data:
            continue
        mw = o.matrix_world
        rot3 = mw.to_3x3()
        slots = [ms.material.name if ms.material else "" for ms in o.material_slots]
        wall_top_zs: list[float] = []
        wall_verts: set[int] = set()
        for p in o.data.polygons:
            mn = slots[p.material_index] if p.material_index < len(slots) else ""
            if mn == "Mat_M4_Edif_Muro_Concreto":
                wall_verts.update(p.vertices)
                wn = (rot3 @ p.normal).normalized()
                if wn.z > 0.9 and p.area > 5.0:
                    wall_top_zs.append((mw @ p.center).z)
        if not wall_top_zs:
            continue
        lift_verts: set[int] = set()
        for p in o.data.polygons:
            mn = slots[p.material_index] if p.material_index < len(slots) else ""
            if not mn.startswith("Mat_M4_Edif_Techo_"):
                continue
            wn = (rot3 @ p.normal).normalized()
            if wn.z > 0.9 and p.area > 5.0:
                wc_z = (mw @ p.center).z
                if any(abs(wc_z - wz) < 0.008 for wz in wall_top_zs):
                    if not (set(p.vertices) & wall_verts):
                        lift_verts.update(p.vertices)
        if lift_verts:
            dz_local = 0.04 / max(abs(o.scale.z), 1e-3)
            for vi in lift_verts:
                o.data.vertices[vi].co.z += dz_local
            o.data.update()
            lifted_buildings += 1
            print(f"[FIX Z-FIGHT] {o.name}: +{dz_local:.3f}m en {len(lift_verts)} verts de losa de techo")

    return fixed, lifted_buildings


def _upgrade_foodkart_corrugated() -> int:
    """Mejora Roughness/Normal de contenedores FoodKart con CorrugatedSteel005 2K manteniendo color de marca."""
    files = _acg_files("CorrugatedSteel005")
    if "normal" not in files or "rough" not in files:
        return 0
    upgraded = 0
    for m in bpy.data.materials:
        if not m.name.startswith("M3_FK_Cont_") or not m.use_nodes:
            continue
        nt = m.node_tree
        bsdf = get_bsdf(m)
        if bsdf is None:
            continue
        # Localizar Mapping existente o crear uno nuevo
        tc = next((n for n in nt.nodes if n.type == "TEX_COORD"), None)
        if tc is None:
            tc = nt.nodes.new("ShaderNodeTexCoord")
        mp = next((n for n in nt.nodes if n.type == "MAPPING"), None)
        if mp is None:
            mp = nt.nodes.new("ShaderNodeMapping")
            nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = (0.55, 0.55, 0.55)
        for n in nt.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                inl = n.image.name.lower()
                if "rough" in inl:
                    n.image = _load_img(files["rough"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.20
                elif "nor" in inl:
                    n.image = _load_img(files["normal"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.20
        bsdf.inputs["Metallic"].default_value = 0.35
        upgraded += 1
    return upgraded


def _upgrade_asphalt_2k() -> bool:
    """Unifica M3_Asfalto_Vial_PBR y M3_Asfalto_Interseccion_PBR con Asphalt031_2K CC0."""
    files = _acg_files("Asphalt031")
    if "color" not in files:
        return False
    upgraded = 0
    for mname in ("M3_Asfalto_Vial_PBR", "M3_Asfalto_Interseccion_PBR"):
        m = bpy.data.materials.get(mname)
        if m is None or not m.use_nodes:
            continue
        nt = m.node_tree
        for n in nt.nodes:
            if n.type == "MAPPING":
                n.inputs["Scale"].default_value = (0.22, 0.22, 0.22)
            elif n.type == "TEX_IMAGE" and n.image:
                inl = n.image.name.lower()
                if "diff" in inl or "color" in inl:
                    n.image = _load_img(files["color"], "sRGB")
                    n.projection = "BOX"
                    n.projection_blend = 0.25
                elif "rough" in inl:
                    n.image = _load_img(files["rough"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.25
                elif "nor" in inl:
                    n.image = _load_img(files["normal"], "Non-Color")
                    n.projection = "BOX"
                    n.projection_blend = 0.25
        upgraded += 1
    return upgraded == 2


def _import_template_collection(tpl_name: str, file_path: Path) -> tuple[bpy.types.Collection, tuple[float, float, float]]:
    """
    Importa un .glb/.gltf UNA sola vez dentro de una colección plantilla NO ligada
    a scene.collection, normaliza su pivote en (center_x, center_y, min_z) = (0,0,0),
    limita SUBSURF <= 1 y devuelve (col, (dim_x, dim_y, dim_z)).
    """
    if not file_path.is_file():
        raise FileNotFoundError(f"Modelo 3D faltante: {file_path}")

    existing = bpy.data.collections.get(tpl_name)
    if existing is not None:
        bpy.data.collections.remove(existing, do_unlink=True)

    scene = bpy.context.scene
    objs_before = set(bpy.data.objects)
    cols_before = set(bpy.data.collections)

    bpy.ops.import_scene.gltf(filepath=str(file_path.resolve()))
    new_objs = [o for o in bpy.data.objects if o not in objs_before]

    # Normalizar pivote (center_x, center_y, min_z) MIENTRAS siguen en el view_layer
    meshes = [o for o in new_objs if o.type == "MESH" and o.data and len(o.data.vertices) > 0]
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    min_x, max_x = min(p.x for p in pts), max(p.x for p in pts)
    min_y, max_y = min(p.y for p in pts), max(p.y for p in pts)
    min_z, max_z = min(p.z for p in pts), max(p.z for p in pts)
    cx, cy = 0.5 * (min_x + max_x), 0.5 * (min_y + max_y)
    dim = (max_x - min_x, max_y - min_y, max_z - min_z)

    roots = [o for o in new_objs if o.parent is None]
    for r in roots:
        r.matrix_world = Matrix.Translation((-cx, -cy, -min_z)) @ r.matrix_world
    bpy.context.view_layer.update()

    tpl_col = bpy.data.collections.new(tpl_name)
    # NO vincular tpl_col a scene.collection (cero leaks)

    for o in new_objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        tpl_col.objects.link(o)
        # Higiene RAM: SUBSURF <= 1
        for mod in o.modifiers:
            if mod.type == "SUBSURF":
                mod.levels = min(mod.levels, 1)
                mod.render_levels = min(mod.render_levels, 1)
        # Asegurar colorspace correcto en Principled BSDF
        if o.type == "MESH":
            for ms in o.material_slots:
                m = ms.material
                if m and m.use_nodes:
                    for n in m.node_tree.nodes:
                        if n.type == "TEX_IMAGE" and n.image:
                            nm = n.image.name.lower()
                            if any(k in nm for k in ("_rough", "_nor", "_arm", "_orm", "_metal", "metallic", "normal", "occlusion")):
                                n.image.colorspace_settings.name = "Non-Color"

    # Eliminar cualquier subcolección vacía generada por el importador
    for c in list(bpy.data.collections):
        if c not in cols_before and c != tpl_col and len(c.objects) == 0 and len(c.children) == 0:
            bpy.data.collections.remove(c)

    # Doble seguridad: asegurar que tpl_col no esté en scene.collection
    if tpl_col.name in scene.collection.children:
        scene.collection.children.unlink(tpl_col)
    tpl_col.use_fake_user = False
    return tpl_col, dim


def _spawn_instance(
    name: str,
    tpl_col: bpy.types.Collection,
    target_col: bpy.types.Collection,
    loc: tuple[float, float, float],
    rot_z_deg: float = 0.0,
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> bpy.types.Object:
    inst = bpy.data.objects.new(name, None)
    inst.instance_type = "COLLECTION"
    inst.instance_collection = tpl_col
    inst.location = Vector(loc)
    inst.rotation_euler = Euler((0.0, 0.0, math.radians(rot_z_deg)), "XYZ")
    inst.scale = Vector(scale)
    target_col.objects.link(inst)
    return inst


def _split_shrub_templates(src_tpl: bpy.types.Collection, prefix: str = "_Tpl_INTB_PH_Shrub_") -> list[bpy.types.Collection]:
    """Divide la fila de 4 arbustos de shrub_02_2k.gltf en 4 plantillas individuales centradas en (0,0,min_z)."""
    out: list[bpy.types.Collection] = []
    meshes = sorted([o for o in src_tpl.objects if o.type == "MESH" and o.data and len(o.data.vertices) > 0], key=lambda x: x.name)
    for idx, src_o in enumerate(meshes):
        tname = f"{prefix}{chr(65 + idx)}"
        old = bpy.data.collections.get(tname)
        if old is not None:
            bpy.data.collections.remove(old, do_unlink=True)
        col = bpy.data.collections.new(tname)
        o = src_o.copy()
        o.data = src_o.data
        o.parent = None
        col.objects.link(o)
        # Centrar usando matrix_basis (sin depender de view_layer)
        mb = o.matrix_basis
        pts = [mb @ Vector(c) for c in o.bound_box]
        cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
        cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
        mz = min(p.z for p in pts)
        o.matrix_basis = Matrix.Translation((-cx, -cy, -mz)) @ mb
        col.use_fake_user = False
        out.append(col)
    # Borrar la fila completa original para que no se instancie como muro de 6.57 m
    for o in list(src_tpl.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(src_tpl)
    return out


def _make_grass_clump_template(src_tpl: bpy.types.Collection, tname: str = "_Tpl_INTB_PH_Grass_Clump") -> bpy.types.Collection:
    """Arma una macolla orgánica circular usando variantes medium/seedling/small de grass_bermuda_01_2k.gltf."""
    old = bpy.data.collections.get(tname)
    if old is not None:
        bpy.data.collections.remove(old, do_unlink=True)
    col = bpy.data.collections.new(tname)
    cands = sorted(
        [
            o for o in src_tpl.objects
            if o.type == "MESH" and any(k in o.name for k in ("medium_", "seedling_", "small_"))
        ],
        key=lambda x: x.name,
    )
    if not cands:
        cands = [o for o in src_tpl.objects if o.type == "MESH"]
    # 9 briznas distribuidas en disco orgánico (r <= 0.45 m, escala 2.4x -> ~0.35 m alto)
    offsets = [
        (0.00, 0.00, 0.0, 2.8),
        (0.24, 0.12, 42.0, 2.5),
        (-0.22, 0.18, 118.0, 2.6),
        (-0.18, -0.22, 205.0, 2.4),
        (0.26, -0.16, 290.0, 2.5),
        (0.06, 0.36, 75.0, 2.2),
        (-0.38, -0.02, 160.0, 2.3),
        (0.38, 0.04, 245.0, 2.2),
        (-0.04, -0.37, 325.0, 2.4),
    ]
    for i, (ox, oy, rdeg, sc) in enumerate(offsets):
        src_o = cands[i % len(cands)]
        o = src_o.copy()
        o.data = src_o.data
        o.parent = None
        mb = src_o.matrix_basis
        pts = [mb @ Vector(c) for c in src_o.bound_box]
        cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
        cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
        mz = min(p.z for p in pts)
        xf = Matrix.Translation((ox, oy, 0.0)) @ Matrix.Rotation(math.radians(rdeg), 4, "Z") @ Matrix.Scale(sc, 4) @ Matrix.Translation((-cx, -cy, -mz))
        o.matrix_basis = xf @ mb
        col.objects.link(o)
    for o in list(src_tpl.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(src_tpl)
    col.use_fake_user = False
    return col


def _verify_new_images_2k(imgs_before: set[str]) -> int:
    """Capa únicamente imágenes nuevas recién importadas > 2048px (NO degrada texturas M3/M4 existentes)."""
    capped = 0
    for im in bpy.data.images:
        if im.name in imgs_before:
            continue
        w, h = im.size
        if max(w, h) > 2048 and im.source == "FILE":
            ratio = 2048.0 / float(max(w, h))
            im.scale(max(1, int(w * ratio)), max(1, int(h * ratio)))
            capped += 1
    return capped


def _hollow_galpon_pretil(obj: bpy.types.Object, wall_thickness_m: float = 0.45) -> bool:
    """Reemplaza un bloque sólido de pretil por 4 muros perimetrales huecos dejando expuesto el techo corrugado."""
    if obj.type != "MESH" or not obj.data or len(obj.data.vertices) < 8:
        return False
    xs = [c[0] for c in obj.bound_box]
    ys = [c[1] for c in obj.bound_box]
    zs = [c[2] for c in obj.bound_box]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    z0, z1 = min(zs), max(zs)
    sx = max(abs(obj.scale.x), 1e-3)
    sy = max(abs(obj.scale.y), 1e-3)
    tx = min(wall_thickness_m / sx, (x1 - x0) * 0.20)
    ty = min(wall_thickness_m / sy, (y1 - y0) * 0.20)
    if tx <= 0.0 or ty <= 0.0 or (x1 - x0) <= 2.0 * tx or (y1 - y0) <= 2.0 * ty:
        return False

    bm = bmesh.new()

    def _add_box(xa: float, xb: float, ya: float, yb: float, za: float, zb: float) -> None:
        vs = [
            bm.verts.new((xa, ya, za)), bm.verts.new((xb, ya, za)),
            bm.verts.new((xb, yb, za)), bm.verts.new((xa, yb, za)),
            bm.verts.new((xa, ya, zb)), bm.verts.new((xb, ya, zb)),
            bm.verts.new((xb, yb, zb)), bm.verts.new((xa, yb, zb)),
        ]
        for f in (
            (0, 3, 2, 1), (4, 5, 6, 7),
            (0, 1, 5, 4), (2, 3, 7, 6),
            (0, 4, 7, 3), (1, 2, 6, 5),
        ):
            bm.faces.new([vs[i] for i in f])

    # Norte, Sur, Oeste, Este
    _add_box(x0, x1, y1 - ty, y1, z0, z1)
    _add_box(x0, x1, y0, y0 + ty, z0, z1)
    _add_box(x0, x0 + tx, y0 + ty, y1 - ty, z0, z1)
    _add_box(x1 - tx, x1, y0 + ty, y1 - ty, z0, z1)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return True


def _keep_single_hydrant(tpl_col: bpy.types.Collection) -> None:
    """Elimina la variante gemela `_aged` de Poly Haven fire_hydrant_1k y centra el hidrante único en (0,0,min_z)."""
    for o in list(tpl_col.objects):
        if "_aged" in o.name:
            bpy.data.objects.remove(o, do_unlink=True)
    meshes = [o for o in tpl_col.objects if o.type == "MESH" and o.data and len(o.data.vertices) > 0]
    if not meshes:
        return
    pts = [o.matrix_basis @ Vector(c) for o in meshes for c in o.bound_box]
    cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
    cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
    mz = min(p.z for p in pts)
    for o in tpl_col.objects:
        if o.parent is None:
            o.matrix_basis = Matrix.Translation((-cx, -cy, -mz)) @ o.matrix_basis


def enrich_int_b_realism(slot_m3: bpy.types.Collection, m3_objs: list[bpy.types.Object]) -> dict[str, Any]:
    real_col = make_col("INT_B_Realismo_BK_PBR", parent=slot_m3, link_to_scene=True)

    # 1) Arreglar techos negros de M4_Edif_* (materiales + Z-fighting coplanar en memoria)
    h1_roofs_fixed, coplanar_lifted = _fix_m4_edif_black_roofs()

    # 2) Materiales PBR 2K CC0 reales de ambientCG (coordenadas de mundo Position)
    mat_galp_roof = _make_box_pbr_material(
        "Mat_INTB_Galpon_Techo_Corrugado_2K",
        "CorrugatedSteel007A",
        scale=0.32,
        tint_rgb=(0.86, 0.88, 0.90),
        tint_fac=0.32,
        rough_bias=(0.35, 0.58),
        metallic_override=0.45,
        normal_strength=1.15,
        weathering_noise=0.25,
        weathering_scale=0.045,
    )
    mat_galp_wall = _make_box_pbr_material(
        "Mat_INTB_Galpon_Muro_Concreto_2K",
        "Concrete034",
        scale=0.20,
        tint_rgb=(0.82, 0.80, 0.76),
        tint_fac=0.45,
        rough_bias=(0.74, 0.92),
        metallic_override=0.0,
        normal_strength=0.80,
        weathering_noise=0.22,
        weathering_scale=0.06,
    )
    mat_galp_door = _make_box_pbr_material(
        "Mat_INTB_Galpon_Porton_Metal_2K",
        "CorrugatedSteel005",
        scale=0.35,
        tint_rgb=(0.32, 0.35, 0.39),
        tint_fac=0.55,
        rough_bias=(0.32, 0.56),
        metallic_override=0.72,
        normal_strength=0.95,
    )
    mat_meadow = _build_tropical_meadow_material("M3_Grama_Silvestre", green_bias=0.50)
    _build_tropical_meadow_material("M3_Cesped_Mediana", green_bias=0.72)
    asphalt_2k_ok = _upgrade_asphalt_2k()
    fk_upgraded = _upgrade_foodkart_corrugated()

    # Asignar materiales PBR 2K y ahuecar pretiles sólidos de los 8 galpones contexto este
    galp_roofs_upd = 0
    galp_walls_upd = 0
    galp_doors_upd = 0
    galp_pretiles_hollowed = 0
    for o in m3_objs:
        if o.type != "MESH" or not o.name.startswith("M3_Ctx_Galpon_"):
            continue
        if o.name.endswith("_Techo"):
            o.data.materials.clear()
            o.data.materials.append(mat_galp_roof)
            galp_roofs_upd += 1
        elif "_Porton_" in o.name:
            o.data.materials.clear()
            o.data.materials.append(mat_galp_door)
            galp_doors_upd += 1
        elif o.name.endswith("_Pretil"):
            if _hollow_galpon_pretil(o, 0.45):
                galp_pretiles_hollowed += 1
            o.data.materials.clear()
            o.data.materials.append(mat_galp_wall)
            galp_walls_upd += 1
        elif o.name.endswith("_Zocalo") or "_Banda_" in o.name:
            continue
        else:
            o.data.materials.clear()
            o.data.materials.append(mat_galp_wall)
            galp_walls_upd += 1
    _ = mat_meadow

    # Podar cualquier árbol/arbusto/piedra que atraviese los techos de los 8 galpones
    galp_veg_removed: list[str] = []
    galp_boxes: list[tuple[str, float, float, float, float]] = []
    for o in m3_objs:
        if o.type == "MESH" and o.name.startswith("M3_Ctx_Galpon_") and o.name.endswith("_Techo"):
            pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
            galp_boxes.append((
                o.name,
                min(p.x for p in pts) - 1.5, max(p.x for p in pts) + 1.5,
                min(p.y for p in pts) - 1.5, max(p.y for p in pts) + 1.5,
            ))
    removed_veg_objs: set[bpy.types.Object] = set()
    for o in list(bpy.data.objects):
        if not any(k in o.name for k in ("M3_Arbol_", "M4_Veg_")):
            continue
        p = o.matrix_world.translation
        if any(x0 <= p.x <= x1 and y0 <= p.y <= y1 for _gn, x0, x1, y0, y1 in galp_boxes):
            galp_veg_removed.append(o.name)
            removed_veg_objs.add(o)
            for c in list(o.users_collection):
                c.objects.unlink(o)
            bpy.data.objects.remove(o, do_unlink=True)
    m3_objs = [o for o in m3_objs if o not in removed_veg_objs]
    if galp_veg_removed:
        print(f"[FIX GALPON VEG] Podados {len(galp_veg_removed)} árboles/arbustos en galpones: {galp_veg_removed}")

    # 3) Importar plantillas reales (BlenderKit free + biblioteca local Poly Haven/BK)
    imgs_before = {im.name for im in bpy.data.images}
    tpl_specs = {
        "maersk_cont": ("_Tpl_INTB_BK_Maersk_Cont", MOD_M4 / "bk_cargo_container" / "bk_cargo_container.glb"),
        "ship_cont": ("_Tpl_INTB_BK_Ship_Cont", MOD_INTB / "bk_shipping_container" / "bk_shipping_container.glb"),
        "rooftop_ac": ("_Tpl_INTB_BK_Rooftop_AC", MOD_INTB / "bk_rooftop_ac" / "bk_rooftop_ac.glb"),
        "rooftop_vent": ("_Tpl_INTB_BK_Rooftop_Vent", MOD_INTB / "bk_rooftop_vent" / "bk_rooftop_vent.glb"),
        "box_truck": ("_Tpl_INTB_BK_Box_Truck", MOD_INTB / "bk_box_truck" / "bk_box_truck.glb"),
        "sign_giveway": ("_Tpl_INTB_BK_Sign_GiveWay", MOD_INTB / "bk_traffic_sign_giveway" / "bk_traffic_sign_giveway.glb"),
        "sign_speed": ("_Tpl_INTB_BK_Sign_Speed", MOD_INTB / "bk_road_sign_speed" / "bk_road_sign_speed.glb"),
        "forklift": ("_Tpl_INTB_BK_Forklift", MOD_M4 / "bk_forklift" / "bk_forklift.glb"),
        "pallet": ("_Tpl_INTB_BK_Pallet", MOD_M4 / "bk_eur_pallet" / "bk_eur_pallet.glb"),
        "aircon": ("_Tpl_INTB_PH_Aircon", MOD_M4 / "exterior_aircon_unit" / "exterior_aircon_unit_1k.gltf"),
        "power_box": ("_Tpl_INTB_PH_PowerBox", MOD_M4 / "power_box_01" / "power_box_01_1k.gltf"),
        "barrier": ("_Tpl_INTB_PH_Barrier", MOD_M4 / "concrete_road_barrier" / "concrete_road_barrier_1k.gltf"),
        "hydrant": ("_Tpl_INTB_PH_Hydrant", MOD_M4 / "fire_hydrant" / "fire_hydrant_1k.gltf"),
        "shrub": ("_Tpl_INTB_PH_Shrub", MOD_F360 / "ph_shrub_02" / "shrub_02_2k.gltf"),
        "grass_tuft": ("_Tpl_INTB_PH_Grass", MOD_F360 / "ph_grass_bermuda_01" / "grass_bermuda_01_2k.gltf"),
    }
    tpls: dict[str, bpy.types.Collection] = {}
    dims: dict[str, tuple[float, float, float]] = {}
    for key, (tname, fpath) in tpl_specs.items():
        c, d = _import_template_collection(tname, fpath)
        tpls[key] = c
        dims[key] = d
        print(f"[REALISMO TPL] {key:14s} -> {tname} dim=({d[0]:.2f}x{d[1]:.2f}x{d[2]:.2f})")

    # Limpiar hidrante gemelo (_aged) y separar atlas lineales de Poly Haven
    _keep_single_hydrant(tpls["hydrant"])
    shrub_variants = _split_shrub_templates(tpls.pop("shrub"))
    grass_clump = _make_grass_clump_template(tpls.pop("grass_tuft"))
    tpls["grass_tuft"] = grass_clump
    for si, sc in enumerate(shrub_variants):
        tpls[f"shrub_{chr(97 + si)}"] = sc
    print(f"[REALISMO TPL] hydrant single ({len(tpls['hydrant'].objects)} objs) | shrub split -> {[c.name for c in shrub_variants]} | grass -> {grass_clump.name} ({len(grass_clump.objects)} briznas)")

    counts: dict[str, int] = {}

    def _bump(k: str) -> None:
        counts[k] = counts.get(k, 0) + 1

    # 4) Reemplazar los 6 cubos primitivos M3_Ctx_Maersk_Cont_01..06 por contenedores 3D REALES
    old_conts = sorted([o for o in m3_objs if o.name.startswith("M3_Ctx_Maersk_Cont_")], key=lambda x: x.name)
    for o in old_conts:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        bpy.data.objects.remove(o, do_unlink=True)
    # Pila densa alineada con los contenedores rojos reales de z18 X[462,491], Y[326,378]
    # Escalado realista: 2.55 x 12.19 x 2.59 m (eje largo en Y -> rot_z=0 o 180)
    def _cont_scale(tpl_key: str) -> tuple[float, float, float]:
        dx, dy, dz = dims[tpl_key]
        return (2.55 / max(dx, 1e-3), 12.19 / max(dy, 1e-3), 2.59 / max(dz, 1e-3))

    maersk_layout = [
        # (x, y, z, rot_deg, tpl_key)
        (466.5, 333.5, Z_GROUND_Z18, 0.0, "maersk_cont"),
        (466.5, 347.0, Z_GROUND_Z18, 180.0, "ship_cont"),
        (466.5, 360.5, Z_GROUND_Z18, 0.0, "maersk_cont"),
        (466.5, 333.5, Z_GROUND_Z18 + 2.59, 180.0, "ship_cont"),
        (466.5, 360.5, Z_GROUND_Z18 + 2.59, 0.0, "maersk_cont"),
        (476.0, 333.5, Z_GROUND_Z18, 0.0, "ship_cont"),
        (476.0, 347.0, Z_GROUND_Z18, 0.0, "maersk_cont"),
        (476.0, 360.5, Z_GROUND_Z18, 180.0, "ship_cont"),
        (476.0, 347.0, Z_GROUND_Z18 + 2.59, 0.0, "maersk_cont"),
        (485.0, 347.0, Z_GROUND_Z18, 180.0, "ship_cont"),
    ]
    for idx, (cx, cy, cz, rdeg, tkey) in enumerate(maersk_layout, start=1):
        _spawn_instance(f"INTB_Maersk_Cont_Real_{idx:02d}", tpls[tkey], real_col, (cx, cy, cz), rdeg, _cont_scale(tkey))
        _bump("maersk_containers_real")

    # 5) Camiones de reparto/carga reales + montacargas + pallets en patios industriales
    for idx, (cx, cy, rdeg) in enumerate([
        (434.0, 336.0, 82.0),   # Patio Maersk
        (398.0, 179.0, 90.0),   # Frente Drapcom
        (428.0, 127.0, -5.0),   # Patio Hotel_Ctx_SO
    ], start=1):
        _spawn_instance(f"INTB_Truck_Real_{idx:02d}", tpls["box_truck"], real_col, (cx, cy, Z_GROUND_Z18), rdeg, (1.0, 1.0, 1.0))
        _bump("box_trucks")

    for idx, (cx, cy, rdeg) in enumerate([
        (456.5, 344.0, 88.0),
        (457.5, 362.0, 95.0),
    ], start=1):
        _spawn_instance(f"INTB_Forklift_Real_{idx:02d}", tpls["forklift"], real_col, (cx, cy, Z_GROUND_Z18), rdeg, (1.0, 1.0, 1.0))
        _bump("forklifts")

    for idx, (cx, cy, tier, rdeg) in enumerate([
        (452.0, 329.0, 0, 10.0), (452.0, 329.0, 1, 12.0),
        (452.0, 331.0, 0, 4.0),  (412.0, 193.0, 0, 0.0),
        (412.0, 193.0, 1, 2.0),  (414.2, 193.0, 0, 0.0),
    ], start=1):
        _spawn_instance(f"INTB_Pallet_Real_{idx:02d}", tpls["pallet"], real_col, (cx, cy, Z_GROUND_Z18 + tier * 0.145), rdeg, (1.0, 1.0, 1.0))
        _bump("pallets")

    # 6) Equipos reales BlenderKit de azotea (HVAC / extractores) sobre los 8 galpones alineados
    if CAL_JSON.is_file():
        cal = json.loads(CAL_JSON.read_text(encoding="utf-8"))
        for gk, info in sorted(cal.get("galpon_transforms", {}).items()):
            ro = bpy.data.objects.get(f"M3_Ctx_Galpon_{gk}_Techo")
            if ro is None:
                continue
            mw = ro.matrix_world
            roof_z = max((mw @ Vector(c)).z for c in ro.bound_box)
            dcx, dcy = info["dst_center"]
            dL, dW = info["dst_lw"]
            rot_deg = float(info["dst_rot_deg"])
            rad = math.radians(rot_deg)
            ca, sa = math.cos(rad), math.sin(rad)

            def _roof_hit_z(wx: float, wy: float) -> float:
                inv = mw.inverted()
                orig_l = inv @ Vector((wx, wy, roof_z + 10.0))
                dir_l = (inv.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()
                ok, loc_l, _n, _fi = ro.ray_cast(orig_l, dir_l, distance=30.0)
                if ok:
                    return (mw @ loc_l).z - 0.02
                return roof_z

            n_pairs = 4 if dL >= 90.0 else (3 if dL >= 68.0 else 2)
            usable_u = max(8.0, dL - 12.0)
            v_off = max(3.5, min(9.0, dW * 0.24))
            for k in range(n_pairs):
                u = -usable_u * 0.5 + (usable_u * k / max(1, n_pairs - 1))
                # Alternar AC (lado +v) y Extractor Vent (lado -v)
                ax = dcx + u * ca - v_off * sa
                ay = dcy + u * sa + v_off * ca
                _spawn_instance(f"INTB_RoofAC_{gk}_{k+1:02d}", tpls["rooftop_ac"], real_col, (ax, ay, _roof_hit_z(ax, ay)), rot_deg, (2.2, 2.2, 2.2))
                _bump("rooftop_ac")

                vx = dcx + u * ca - (-v_off) * sa
                vy = dcy + u * sa + (-v_off) * ca
                _spawn_instance(f"INTB_RoofVent_{gk}_{k+1:02d}", tpls["rooftop_vent"], real_col, (vx, vy, _roof_hit_z(vx, vy)), rot_deg + 15.0 * k, (1.45, 1.45, 1.45))
                _bump("rooftop_vent")

    # Condensadoras Poly Haven sobre techos de FoodKart (M3_FK_Cont_*)
    for idx, cname in enumerate(("M3_FK_Cont_Este_01", "M3_FK_Cont_Este_02", "M3_FK_Cont_Norte_01", "M3_FK_Cont_Oeste_01"), start=1):
        fo = bpy.data.objects.get(cname)
        if fo is None:
            continue
        mw = fo.matrix_world
        pts = [mw @ Vector(c) for c in fo.bound_box]
        fx = sum(p.x for p in pts) / 8.0
        fy = sum(p.y for p in pts) / 8.0
        fz = max(p.z for p in pts)
        _spawn_instance(f"INTB_FK_Aircon_{idx:02d}", tpls["aircon"], real_col, (fx, fy, fz), 77.53, (0.85, 0.85, 0.85))
        _bump("aircon_units")

    # 7) Señales viales 3D BlenderKit (despejadas de calzada >= 1.5 m)
    for idx, (sx, sy, sz, rdeg, tkey) in enumerate([
        (117.5, 22.0, Z_ISLAND_TOP, 110.0, "sign_giveway"),    # Isla Distribuidor Oeste
        (294.2, 146.5, Z_ISLAND_TOP, 195.0, "sign_giveway"),   # Isla Y_SO
        (372.0, 434.0, Z_ISLAND_TOP, 220.0, "sign_giveway"),   # Isla Gore SE
        (124.5, -52.0, Z_GROUND_Z18, 95.0, "sign_giveway"),    # Acceso Distribuidor Oeste
        (325.5, 228.0, Z_GROUND_Z18, -10.0, "sign_speed"),     # Av. Aeropuerto frente FoodKart
        (344.5, 315.0, Z_GROUND_Z18, -12.0, "sign_speed"),     # Av. Aeropuerto junto Pradera
        (268.0, 145.0, Z_GROUND_Z18, -42.0, "sign_speed"),     # Curva antes de Y_SO
        (165.0, 46.0, Z_GROUND_Z18, -50.0, "sign_speed"),      # Curva este Distribuidor Oeste
    ], start=1):
        _spawn_instance(f"INTB_Sign_{tkey}_{idx:02d}", tpls[tkey], real_col, (sx, sy, sz), rdeg, (0.95, 0.95, 0.95))
        _bump("traffic_signs")

    # 8) Barreras viales, cajas eléctricas e hidrantes reales Poly Haven
    for idx, (bx, by, rdeg) in enumerate([
        (189.0, 62.5, 30.0), (190.6, 63.4, 30.0), (192.2, 64.3, 30.0),
        (268.5, 139.0, 48.0), (270.0, 140.4, 48.0), (271.5, 141.8, 48.0),
    ], start=1):
        _spawn_instance(f"INTB_Barrier_{idx:02d}", tpls["barrier"], real_col, (bx, by, Z_GROUND_Z18), rdeg, (1.0, 1.0, 1.0))
        _bump("barriers")

    for idx, (px, py, rdeg) in enumerate([
        (292.0, 198.0, 77.5), (301.5, 224.0, 77.5), (392.0, 189.0, 0.0), (206.0, 49.0, 30.0),
    ], start=1):
        _spawn_instance(f"INTB_PowerBox_{idx:02d}", tpls["power_box"], real_col, (px, py, Z_GROUND_Z18), rdeg, (1.1, 1.1, 1.1))
        _bump("power_boxes")

    for idx, (hx, hy, rdeg) in enumerate([
        (282.5, 188.0, 77.5), (286.0, 200.5, 77.5), (171.0, 42.0, 40.0),
    ], start=1):
        _spawn_instance(f"INTB_Hydrant_{idx:02d}", tpls["hydrant"], real_col, (hx, hy, Z_GROUND_Z18), rdeg, (1.0, 1.0, 1.0))
        _bump("hydrants")

    # 9) Arbustos individuales A-D y macollas circulares reales Poly Haven en islas y pradera
    shrub_spots = [
        # Isla Distribuidor Oeste (escala contenida para no invadir calzada)
        (114.5, -18.0, Z_ISLAND_TOP, 0.72, "shrub"),
        (117.5, -10.5, Z_ISLAND_TOP, 1.00, "grass_tuft"),
        (120.5, -2.5, Z_ISLAND_TOP, 0.75, "shrub"),
        (118.0, 6.0, Z_ISLAND_TOP, 1.05, "grass_tuft"),
        (115.5, 13.5, Z_ISLAND_TOP, 0.68, "shrub"),
        (122.0, 12.0, Z_ISLAND_TOP, 0.95, "grass_tuft"),
        # Isla Y_SO
        (294.8, 152.5, Z_ISLAND_TOP, 0.65, "shrub"),
        (296.5, 156.5, Z_ISLAND_TOP, 0.95, "grass_tuft"),
        (296.0, 143.5, Z_ISLAND_TOP, 0.90, "grass_tuft"),
        # Isla Gore SE
        (373.5, 434.5, Z_ISLAND_TOP, 0.65, "shrub"),
        (375.5, 438.5, Z_ISLAND_TOP, 0.95, "grass_tuft"),
        # Borde este y sur de pradera M3_Grama_Silvestre
        (295.0, 275.0, Z_MEADOW_TOP, 0.92, "shrub"),
        (304.0, 282.0, Z_MEADOW_TOP, 1.15, "grass_tuft"),
        (312.0, 294.0, Z_MEADOW_TOP, 1.05, "shrub"),
        (316.0, 310.0, Z_MEADOW_TOP, 1.15, "grass_tuft"),
        (319.0, 328.0, Z_MEADOW_TOP, 0.95, "shrub"),
        (320.0, 348.0, Z_MEADOW_TOP, 1.20, "grass_tuft"),
        (317.0, 372.0, Z_MEADOW_TOP, 1.08, "shrub"),
        (312.0, 396.0, Z_MEADOW_TOP, 1.15, "grass_tuft"),
        (304.0, 422.0, Z_MEADOW_TOP, 1.00, "shrub"),
        (294.0, 448.0, Z_MEADOW_TOP, 1.20, "grass_tuft"),
        (285.0, 345.0, Z_MEADOW_TOP, 1.10, "grass_tuft"),
        (274.0, 360.0, Z_MEADOW_TOP, 0.98, "shrub"),
        (264.0, 374.0, Z_MEADOW_TOP, 1.10, "grass_tuft"),
        (256.0, 392.0, Z_MEADOW_TOP, 1.02, "shrub"),
        (252.0, 412.0, Z_MEADOW_TOP, 1.15, "grass_tuft"),
        (270.0, 278.0, Z_MEADOW_TOP, 0.92, "shrub"),
        (282.0, 276.0, Z_MEADOW_TOP, 1.10, "grass_tuft"),
    ]
    shrub_keys = [f"shrub_{chr(97 + i)}" for i in range(len(shrub_variants))]
    sh_i = 0
    for idx, (vx, vy, vz, sc, tkey) in enumerate(shrub_spots, start=1):
        actual_key = shrub_keys[sh_i % len(shrub_keys)] if tkey == "shrub" else tkey
        if tkey == "shrub":
            sh_i += 1
        _spawn_instance(f"INTB_Veg_{actual_key}_{idx:02d}", tpls[actual_key], real_col, (vx, vy, vz), (idx * 47.0) % 360.0, (sc, sc, sc))
        _bump("ph_veg_instanced")

    imgs_capped = _verify_new_images_2k(imgs_before)

    summary = {
        "realism_upgrade_applied": True,
        "h1_black_roofs_fixed": h1_roofs_fixed,
        "m4_edif_coplanar_roofs_lifted": coplanar_lifted,
        "asphalt_2k_upgraded": asphalt_2k_ok,
        "foodkart_mats_upgraded": fk_upgraded,
        "galpon_roofs_pbr_2k": galp_roofs_upd,
        "galpon_walls_pbr_2k": galp_walls_upd,
        "galpon_doors_pbr_2k": galp_doors_upd,
        "galpon_pretiles_hollowed": galp_pretiles_hollowed,
        "images_capped_to_2k": imgs_capped,
        "template_collections_created": sorted(c.name for c in tpls.values()),
        "instances_counts": counts,
        "total_real_instances": sum(counts.values()),
    }
    print(f"[REALISMO OK] {summary}")
    return summary
