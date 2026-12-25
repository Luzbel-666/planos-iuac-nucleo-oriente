"""
scripts/realismo/aplicar_realismo_hangares_pantano_y_garita.py

Aplica de forma 100% idempotente las 3 mejoras solicitadas sobre la vista satelital
de Hangares Norte (`hangares_deportiva_fence_z19.png`) y banco de fotos reales:

  A. TERRENO DE DRENAJE / MATORRAL ENTRE HANGAR 1 Y LA SUBESTACIÓN (fiel al satélite):
     - Reemplaza el canal abierto verdoso por la depresión real cubierta casi al 100%
       de matorral tropical denso verde-oscuro, arbustos espesos y copas orientales.
     - Suelo 3-zonas real con texturas 2K Poly Haven (`forest_ground_04` musgo oscuro,
       `brown_mud_dry` + `brown_mud_02` marrón-rojizo húmedo en esquina SO, y parche
       arenoso ocre claro `gravelly_sand` junto al borde NE de la subestación).
     - Agua de drenaje reducida a un hilo angosto oscuro semi-oculto bajo la maleza.
     - 4 capas Geometry Nodes de alta densidad (6,500 alfombras verde oscuro + 9,500
       gramas altas silvestres + 2,800 arbustos/maleza tropical + 14 copas/árboles
       en el macizo oriental) + 2 losetas/alcantarillas grises de concreto junto a H1.

  B. PLATAFORMA DE HANGARES NORTE EN LOSAS LIMPIAS DE HORMIGÓN 6.0x6.0m vs RODAJES DE ASFALTO:
     - Crea `Mat_Hangares_Norte_Losas_Concreto_6x6` con `concrete_pavement_03` 2K de
       Poly Haven en World-Space rotado al eje exacto de los hangares (`-12.8°`),
       cuadrícula de losas rígidas `6.0 x 6.0 m` LIMPIAS de tono beige-crema cálido
       mantenido (variación tonal sutil ±5% por losa, SIN manchas negras ni suciedad)
       y juntas de dilatación grises nítidas en relieve.
     - Asigna estas losas limpias a:
         * `HANAGARES_1_mat04_CONCRETE_CUAD` (pisos interiores de los 3 hangares),
         * polígonos de `SVBC_Plataformas_Aprons` en la plataforma de Hangares Norte,
         * polígonos de `SVBC_Calles_de_Rodaje` que invadían los pasillos entre H1-H2-H3.
     - Mantiene `INTB_Via_Oeste_H1` (vía/rodaje arriba a la izquierda) y el resto de
       `SVBC_Calles_de_Rodaje` en asfalto flexible continuo gris-carbón oscuro sin
       cuadrícula, realzando el contraste real entre concreto rígido y asfalto.

  C. GARITA DE PASO AIRSIDE, ANEXO, COBERTIZO Y PORTÓN NE (`Realismo_Garita_y_Paso_Airside_NE`):
     - Basado en `001/009/011/013/015/018/045/046/048` del Banco de Fotos y el recorte
       satelital (`X=[-60..-30], Y=[76..102]`):
       * Garita principal BAER azul aviación + ventanales perimetrales vidrio verdoso
         + techo blanco voladizo con remate rojo + bordillo amarillo + bolardos + conos.
       * Anexo técnico oeste de techo oscuro y cobertizo de inspección norte.
       * Rejilla metálica de drenaje vial cruzando el acceso + poste de barrera rayado
         blanco/negro + losa de acceso limpia y 2 vehículos utilitarios airside (instancias).

Compatible estrictamente con Blender 3.6.23 LTS y Blender 4.5.9 LTS (atomic save, pack_all).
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
PH_ROOT = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

# Límites del corredor pantanoso/matorral entre Hangar 1 y la subestación
MARSH_X0, MARSH_X1 = 6.0, 114.0
MARSH_Y0, MARSH_Y1 = 56.0, 116.0
DITCH_X0, DITCH_X1 = 22.0, 102.0
DITCH_Y0, DITCH_Y1 = 87.5, 99.5

# Eje exacto de los Hangares Norte (verificado en HANAGARES_1: slope dy/dx = -0.2272 -> -12.80°)
HANGAR_ANG = math.radians(-12.80)


def _smoothstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-9:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _ensure_collection(bpy: Any, name: str, clear_existing: bool = True) -> Any:
    col = bpy.data.collections.get(name)
    if col is not None and clear_existing:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    elif col.name not in [c.name for c in bpy.context.scene.collection.children]:
        bpy.context.scene.collection.children.link(col)
    col.hide_viewport = False
    col.hide_render = False
    return col


def _ensure_gn_io(ng: Any, name: str, socket_type: str, in_out: str) -> None:
    if hasattr(ng, "interface"):
        for item in ng.interface.items_tree:
            if item.item_type == "SOCKET" and item.in_out == in_out and item.name == name:
                return
        ng.interface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
    else:
        col = ng.inputs if in_out == "INPUT" else ng.outputs
        if name not in col:
            col.new(socket_type, name)


def _mix_node(nt: Any, data_type: str, blend_type: str = "MIX", loc: tuple[float, float] = (0, 0)):
    if data_type == "RGBA":
        try:
            n = nt.nodes.new("ShaderNodeMix")
            n.data_type = "RGBA"
            n.blend_type = blend_type
            n.location = loc
            return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
        except Exception:
            n = nt.nodes.new("ShaderNodeMixRGB")
            n.blend_type = blend_type
            n.location = loc
            return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "FLOAT"
    n.location = loc
    return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]


def _load_and_pack(bpy: Any, fp: Path, colorspace: str) -> Any:
    img = bpy.data.images.get(fp.name) or bpy.data.images.load(str(fp), check_existing=True)
    img.colorspace_settings.name = colorspace
    if img.packed_file is None:
        try:
            img.pack()
        except Exception:
            pass
    return img


def _find_img_or_packed(bpy: Any, fp: Path, fallback_substr: str, colorspace: str) -> Any:
    if fp.is_file():
        return _load_and_pack(bpy, fp, colorspace)
    for img in bpy.data.images:
        if fallback_substr.lower() in img.name.lower():
            img.colorspace_settings.name = colorspace
            return img
    return None


def _make_pbr_mat(
    bpy: Any,
    name: str,
    rgba: tuple[float, float, float, float],
    rough: float = 0.55,
    met: float = 0.0,
    noise_scale: float = 2.5,
    noise_var: float = 0.08,
    bump_str: float = 0.12,
) -> Any:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    bsdf.inputs["Metallic"].default_value = met
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.45 if met < 0.2 else 0.65
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-520, 0)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.location = (-280, 140)
    ns.inputs["Scale"].default_value = noise_scale
    ns.inputs["Detail"].default_value = 6.0
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

    c0 = tuple(max(0.0, rgba[k] * (1.0 - noise_var)) for k in range(3)) + (1.0,)
    c1 = tuple(min(1.0, rgba[k] * (1.0 + noise_var)) for k in range(3)) + (1.0,)
    _, mf, ma, mb, mo = _mix_node(nt, "RGBA", "MIX", (-40, 180))
    ma.default_value = c0
    mb.default_value = c1
    nt.links.new(ns.outputs["Fac"], mf)
    nt.links.new(mo, bsdf.inputs["Base Color"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = (-40, -40)
    mr.inputs["To Min"].default_value = max(0.08, rough - 0.10)
    mr.inputs["To Max"].default_value = min(0.96, rough + 0.10)
    nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    if bump_str > 1e-4:
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.location = (60, -240)
        bmp.inputs["Strength"].default_value = bump_str
        bmp.inputs["Distance"].default_value = 0.02
        nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _create_gn_scatter(
    bpy: Any,
    pts_obj: Any,
    target_col: Any,
    smin: float,
    smax: float,
    seed: int,
    ng_name: str,
) -> None:
    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "INPUT")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "OUTPUT")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-680, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (460, 0)

    n_rz = ng.nodes.new("FunctionNodeRandomValue")
    n_rz.data_type = "FLOAT"
    n_rz.location = (-440, -180)
    n_rz.inputs[2].default_value = 0.0
    n_rz.inputs[3].default_value = math.tau
    n_rz.inputs[8].default_value = seed

    n_comb = ng.nodes.new("ShaderNodeCombineXYZ")
    n_comb.location = (-220, -180)
    ng.links.new(n_rz.outputs[1], n_comb.inputs["Z"])

    n_sc = ng.nodes.new("FunctionNodeRandomValue")
    n_sc.data_type = "FLOAT"
    n_sc.location = (-440, -380)
    n_sc.inputs[2].default_value = smin
    n_sc.inputs[3].default_value = smax
    n_sc.inputs[8].default_value = seed + 37

    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (180, 0)
    n_iop.inputs["Pick Instance"].default_value = True
    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])

    n_src = ng.nodes.new("GeometryNodeCollectionInfo")
    n_src.location = (-220, 180)
    n_src.transform_space = "ORIGINAL"
    n_src.inputs["Collection"].default_value = target_col
    n_src.inputs["Separate Children"].default_value = True
    n_src.inputs["Reset Children"].default_value = True
    ng.links.new(n_src.outputs["Instances"], n_iop.inputs["Instance"])

    ng.links.new(n_comb.outputs["Vector"], n_iop.inputs["Rotation"])
    ng.links.new(n_sc.outputs[1], n_iop.inputs["Scale"])
    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])

    mod = pts_obj.modifiers.new(name=ng_name, type="NODES")
    mod.node_group = ng
    mod.show_viewport = False
    mod.show_render = True


# ==============================================================================
# A. TERRENO DE DRENAJE / MATORRAL TROPICAL DENSO ENTRE HANGAR 1 Y SUBESTACIÓN
# ==============================================================================
def _build_realistic_marsh_ground_mat(bpy: Any, ph_root: Path) -> Any:
    """
    Suelo 3-zonas exacto al satélite (`hangares_deportiva_fence_z19.png` recorte 1):
      - Centro/Norte (cauce y matorral): musgo/tierra verde-oscura húmeda (`forest_ground_04`)
      - Esquina SO (via atributo `sw_earth`): tierra marrón-rojiza húmeda (`brown_mud_dry` + `brown_mud_02`)
      - Parche SE junto a subestación (via atributo `se_ochre`): tierra arenosa ocre clara (`gravelly_sand`)
    """
    mat = bpy.data.materials.get("Mat_Suelo_Canal_Pantanoso_SVBC") or bpy.data.materials.new("Mat_Suelo_Canal_Pantanoso_SVBC")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    marsh_d = ph_root / "marsh_ground"
    earth_d = ph_root / "earth_ground"

    img_moss_d = _find_img_or_packed(bpy, marsh_d / "moss_earth_forest_ground_04_diff_2k.jpg", "forest_ground_04_diff", "sRGB")
    img_moss_n = _find_img_or_packed(bpy, marsh_d / "moss_earth_forest_ground_04_nor_2k.jpg", "forest_ground_04_nor", "Non-Color")
    img_moss_r = _find_img_or_packed(bpy, marsh_d / "moss_earth_forest_ground_04_rough_2k.jpg", "forest_ground_04_rough", "Non-Color")

    img_mud_d = _find_img_or_packed(bpy, earth_d / "brown_mud_dry" / "brown_mud_dry_diff_2k.jpg", "brown_mud_dry_diff", "sRGB")
    img_mud_n = _find_img_or_packed(bpy, earth_d / "brown_mud_dry" / "brown_mud_dry_nor_gl_2k.jpg", "brown_mud_dry_nor", "Non-Color")

    img_ochre_d = _find_img_or_packed(bpy, earth_d / "gravelly_sand" / "gravelly_sand_diff_2k.jpg", "gravelly_sand_diff", "sRGB")
    img_ochre_n = _find_img_or_packed(bpy, earth_d / "gravelly_sand" / "gravelly_sand_nor_gl_2k.jpg", "gravelly_sand_nor", "Non-Color")

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1280, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (940, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.24
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1580, 0)

    def make_box_tex(img: Any, scale: float, rot_deg: float, y: float):
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-1260, y)
        mp.inputs["Scale"].default_value = (scale, scale, scale)
        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_deg))
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
        t = nt.nodes.new("ShaderNodeTexImage")
        t.location = (-960, y)
        if img is not None:
            t.image = img
        t.projection = "BOX"
        t.projection_blend = 0.35
        nt.links.new(mp.outputs["Vector"], t.inputs["Vector"])
        return t.outputs["Color"]

    # 1. Base de matorral verde-oscuro sombreado (forest_ground_04 teñido verde-oliva profundo)
    c_moss_raw = make_box_tex(img_moss_d, 0.30, 12.0, 560)
    _, tm_f, tm_a, tm_b, c_moss = _mix_node(nt, "RGBA", "MULTIPLY", (-620, 560))
    tm_f.default_value = 0.85
    tm_b.default_value = (0.20, 0.30, 0.14, 1.0)  # verde-oscuro profundo fiel al satélite!
    nt.links.new(c_moss_raw, tm_a)

    # 2. Esquina SO: tierra húmeda marrón-rojiza oscura
    c_sw_raw = make_box_tex(img_mud_d, 0.22, -23.0, 220)
    _, tsw_f, tsw_a, tsw_b, c_sw = _mix_node(nt, "RGBA", "MULTIPLY", (-620, 220))
    tsw_f.default_value = 0.82
    tsw_b.default_value = (0.48, 0.32, 0.24, 1.0)  # marrón-rojizo húmedo del borde SO
    nt.links.new(c_sw_raw, tsw_a)

    # 3. Parche SE junto al borde NE de la subestación: arena/tierra ocre cálida clara
    c_se_raw = make_box_tex(img_ochre_d, 0.24, 37.0, -120)
    _, tse_f, tse_a, tse_b, c_se = _mix_node(nt, "RGBA", "MULTIPLY", (-620, -120))
    tse_f.default_value = 0.78
    tse_b.default_value = (0.88, 0.70, 0.44, 1.0)  # ocre arenoso cálido fiel al satélite!
    nt.links.new(c_se_raw, tse_a)

    # Atributos de mezcla orgánica por vértice
    attr_sw = nt.nodes.new("ShaderNodeAttribute")
    attr_sw.attribute_name = "sw_earth"
    attr_sw.location = (-360, 400)
    attr_se = nt.nodes.new("ShaderNodeAttribute")
    attr_se.attribute_name = "se_ochre"
    attr_se.location = (-360, 60)
    attr_ea = nt.nodes.new("ShaderNodeAttribute")
    attr_ea.attribute_name = "edge_alpha"
    attr_ea.location = (620, -340)

    # Mezclar: moss -> SW reddish-brown -> SE ochre
    _, m1_f, m1_a, m1_b, m1_o = _mix_node(nt, "RGBA", "MIX", (-120, 400))
    nt.links.new(attr_sw.outputs["Fac"], m1_f)
    nt.links.new(c_moss, m1_a)
    nt.links.new(c_sw, m1_b)

    _, m2_f, m2_a, m2_b, m2_o = _mix_node(nt, "RGBA", "MIX", (180, 300))
    nt.links.new(attr_se.outputs["Fac"], m2_f)
    nt.links.new(m1_o, m2_a)
    nt.links.new(c_se, m2_b)

    # Macro noise para manchas orgánicas de luz/sombra vegetal
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (180, 560)
    n_mac.inputs["Scale"].default_value = 0.085
    n_mac.inputs["Detail"].default_value = 7.0
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    mr_m = nt.nodes.new("ShaderNodeMapRange")
    mr_m.clamp = True
    mr_m.location = (400, 560)
    mr_m.inputs["From Min"].default_value = 0.25
    mr_m.inputs["From Max"].default_value = 0.75
    mr_m.inputs["To Min"].default_value = 0.62
    mr_m.inputs["To Max"].default_value = 1.18
    nt.links.new(n_mac.outputs["Fac"], mr_m.inputs["Value"])

    _, mf_f, mf_a, mf_b, mf_o = _mix_node(nt, "RGBA", "MULTIPLY", (640, 320))
    mf_f.default_value = 0.75
    nt.links.new(m2_o, mf_a)
    nt.links.new(mr_m.outputs["Result"], mf_b)
    nt.links.new(mf_o, bsdf.inputs["Base Color"])

    # Roughness mate natural (0.72..0.94)
    if img_moss_r is not None:
        r_raw = make_box_tex(img_moss_r, 0.28, 12.0, -440)
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.clamp = True
        mr_r.location = (420, -240)
        mr_r.inputs["To Min"].default_value = 0.72
        mr_r.inputs["To Max"].default_value = 0.94
        nt.links.new(r_raw, mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.86

    # Normal + Macro Bump
    n_moss = make_box_tex(img_moss_n, 0.30, 12.0, -760)
    n_mud = make_box_tex(img_mud_n, 0.22, -23.0, -1040)
    _, nm_f, nm_a, nm_b, nm_o = _mix_node(nt, "RGBA", "MIX", (120, -760))
    nt.links.new(attr_sw.outputs["Fac"], nm_f)
    nt.links.new(n_moss, nm_a)
    nt.links.new(n_mud, nm_b)

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (400, -760)
    nmap.inputs["Strength"].default_value = 1.45
    nt.links.new(nm_o, nmap.inputs["Color"])

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (660, -680)
    bmp.inputs["Strength"].default_value = 0.55
    bmp.inputs["Distance"].default_value = 0.16
    nt.links.new(n_mac.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(nmap.outputs["Normal"], bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(attr_ea.outputs["Fac"], bsdf.inputs["Alpha"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat


def reconstruir_terreno_pantanoso_fiel(bpy: Any, ph_root: Path) -> dict[str, Any]:
    import bmesh
    from mathutils import Euler, Vector, noise

    col = _ensure_collection(bpy, "Realismo_Canal_Pantanoso_SVBC", clear_existing=True)
    bpy.context.view_layer.update()

    # Proteger estructuras locales (hangar, subestación, casetas técnicas, cerca, vías)
    ignore_kw = (
        "terreno_ortofoto", "horizonte_", "suelo_canal", "suelo_terroso", "agua_canal",
        "veg_", "tree", "palm", "shrub", "grass", "grama", "fern", "calathea", "_tpl_",
        "cerca_perimetral", "cerro_", "serrania_", "cordon_", "estribacion_", "fondo_valle",
    )
    blockers = []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or len(o.data.polygons) == 0:
            continue
        nl = o.name.lower()
        if any(k in nl for k in ignore_kw):
            continue
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        xs = [p.x for p in bb]; ys = [p.y for p in bb]; zs = [p.z for p in bb]
        if max(xs) < MARSH_X0 - 2.0 or min(xs) > MARSH_X1 + 2.0 or max(ys) < MARSH_Y0 - 2.0 or min(ys) > MARSH_Y1 + 2.0:
            continue
        if max(zs) < -0.05 or (max(xs) - min(xs)) > 500.0:
            continue
        blockers.append((o, o.matrix_world.inverted(), min(xs) - 0.8, max(xs) + 0.8, min(ys) - 0.8, max(ys) + 0.8))

    def is_blocked(x: float, y: float) -> bool:
        # Borde sur real de Hangar 1: Y_h1(x) = 121.0 - 0.2272 * x -> nunca invadir la losa de Hangar 1
        if y > (119.2 - 0.2272 * x):
            return True
        ow = Vector((x, y, 28.0))
        ew = Vector((x, y, -0.5))
        for o, inv, bx0, bx1, by0, by1 in blockers:
            if not (bx0 <= x <= bx1 and by0 <= y <= by1):
                continue
            ol = inv @ ow
            dl = (inv @ ew) - ol
            ln = dl.length
            if ln < 1e-6:
                continue
            hit, loc_l, _, _ = o.ray_cast(ol, dl / ln, distance=ln)
            if hit and (o.matrix_world @ loc_l).z > -0.05:
                return True
        return False

    nx, ny = 124, 68
    open_grid = [[0.0 if is_blocked(MARSH_X0 + (MARSH_X1 - MARSH_X0) * (ix / nx), MARSH_Y0 + (MARSH_Y1 - MARSH_Y0) * (iy / ny)) else 1.0
                  for ix in range(nx + 1)] for iy in range(ny + 1)]
    smooth_grid = [r[:] for r in open_grid]
    for _ in range(3):
        nxt = [r[:] for r in smooth_grid]
        for iy in range(1, ny):
            for ix in range(1, nx):
                if open_grid[iy][ix] == 0.0:
                    nxt[iy][ix] = 0.0
                else:
                    nxt[iy][ix] = (
                        smooth_grid[iy][ix] * 2.0
                        + smooth_grid[iy - 1][ix] + smooth_grid[iy + 1][ix]
                        + smooth_grid[iy][ix - 1] + smooth_grid[iy][ix + 1]
                        + smooth_grid[iy - 1][ix - 1] + smooth_grid[iy + 1][ix + 1]
                        + smooth_grid[iy - 1][ix + 1] + smooth_grid[iy + 1][ix - 1]
                    ) / 10.0
        smooth_grid = nxt

    def lookup_open(x: float, y: float) -> float:
        ix = max(0, min(nx, int(round((x - MARSH_X0) / (MARSH_X1 - MARSH_X0) * nx))))
        iy = max(0, min(ny, int(round((y - MARSH_Y0) / (MARSH_Y1 - MARSH_Y0) * ny))))
        return smooth_grid[iy][ix]

    def sample_z(x: float, y: float, om: float) -> float:
        # Depresión natural suave siguiendo el drenaje real (más hundida en el centro, ~ -0.58 m)
        hx = min(_smoothstep(DITCH_X0 + 1.5, DITCH_X0 + 7.0, x), _smoothstep(DITCH_X1 - 1.5, DITCH_X1 - 7.0, x))
        hy = min(_smoothstep(DITCH_Y0 + 0.5, DITCH_Y0 + 3.0, y), _smoothstep(DITCH_Y1 - 0.5, DITCH_Y1 - 3.0, y))
        in_hole = hx * hy * om
        yc = 94.0 + 1.8 * math.sin(x * 0.08)
        trench = 1.0 - _smoothstep(1.0, 4.6, abs(y - yc))
        n1 = noise.fractal(Vector((x * 0.13, y * 0.13, 2.1)), 1.0, 2.0, 3)
        outer_m = 0.045 * max(0.0, 0.5 + 0.5 * n1) * om
        return -0.072 + outer_m + (-0.54 * trench + 0.09 * n1) * in_hole

    # 1. Malla del terreno 3-zonas (matorral verde-oscuro + tierra SO rojiza + arena ocre SE)
    bm = bmesh.new()
    vgrid = []
    ea_vals, sw_vals, se_vals = [], [], []
    for iy in range(ny + 1):
        y = MARSH_Y0 + (MARSH_Y1 - MARSH_Y0) * (iy / ny)
        row = []
        for ix in range(nx + 1):
            x = MARSH_X0 + (MARSH_X1 - MARSH_X0) * (ix / nx)
            om = smooth_grid[iy][ix]
            ex = min(_smoothstep(MARSH_X0, MARSH_X0 + 4.0, x), _smoothstep(MARSH_X1, MARSH_X1 - 4.0, x))
            ey = min(_smoothstep(MARSH_Y0, MARSH_Y0 + 3.0, y), _smoothstep(MARSH_Y1, MARSH_Y1 - 3.0, y))
            ea_vals.append(ex * ey * om)

            wn = noise.fractal(Vector((x * 0.09, y * 0.09, 5.4)), 1.0, 2.0, 3) * 5.0
            # Esquina SO marrón-rojiza húmeda (X < 28, Y < 92) fiel a la parte inferior-izquierda de la foto
            sw = (1.0 - _smoothstep(16.0 + wn, 32.0 + wn, x)) * (1.0 - _smoothstep(80.0 + wn * 0.6, 95.0 + wn * 0.6, y))
            sw_vals.append(max(0.0, min(1.0, sw)))

            # Parche arenoso ocre claro pegado al noreste de la subestación (X=[46..78], Y=[58..78])
            se_x = _smoothstep(44.0 + wn * 0.5, 54.0 + wn * 0.5, x) * (1.0 - _smoothstep(68.0 + wn * 0.5, 80.0 + wn * 0.5, x))
            se_y = _smoothstep(57.0, 62.0, y) * (1.0 - _smoothstep(71.0 + wn * 0.4, 81.0 + wn * 0.4, y))
            se_vals.append(max(0.0, min(1.0, se_x * se_y)))

            row.append(bm.verts.new((x, y, sample_z(x, y, om))))
        vgrid.append(row)

    for iy in range(ny):
        for ix in range(nx):
            f = bm.faces.new([vgrid[iy][ix], vgrid[iy][ix + 1], vgrid[iy + 1][ix + 1], vgrid[iy + 1][ix]])
            f.smooth = True

    me = bpy.data.meshes.new("Suelo_Canal_Pantanoso_Hangares_Mesh")
    bm.to_mesh(me)
    bm.free()
    for aname, vals in (("edge_alpha", ea_vals), ("sw_earth", sw_vals), ("se_ochre", se_vals)):
        a = me.attributes.new(name=aname, type="FLOAT", domain="POINT")
        a.data.foreach_set("value", vals)
    me.materials.append(_build_realistic_marsh_ground_mat(bpy, ph_root))
    me.update()
    col.objects.link(bpy.data.objects.new("Suelo_Canal_Pantanoso_Hangares", me))

    # 2. Hilo de agua oscuro angosto semi-oculto en el fondo profundo del drenaje (Z=-0.56m, CERO brillo turquesa!)
    bm_w = bmesh.new()
    wnx, wny = 36, 8
    wx0, wx1 = 26.0, 96.0
    wy0, wy1 = 91.5, 96.5
    wgrid = []
    for iy in range(wny + 1):
        vy = wy0 + (wy1 - wy0) * (iy / wny)
        wgrid.append([bm_w.verts.new((wx0 + (wx1 - wx0) * (ix / wnx), vy + 1.8 * math.sin((wx0 + (wx1 - wx0) * (ix / wnx)) * 0.08), -0.55)) for ix in range(wnx + 1)])
    for iy in range(wny):
        for ix in range(wnx):
            bm_w.faces.new([wgrid[iy][ix], wgrid[iy][ix + 1], wgrid[iy + 1][ix + 1], wgrid[iy + 1][ix]]).smooth = True
    me_w = bpy.data.meshes.new("Agua_Canal_Pantanoso_Hangares_Mesh")
    bm_w.to_mesh(me_w)
    bm_w.free()
    mat_w = _make_pbr_mat(bpy, "Mat_Agua_Drenaje_Oscuro_SVBC", (0.014, 0.022, 0.011, 1.0), rough=0.14, met=0.0, noise_scale=2.2, noise_var=0.15, bump_str=0.08)
    me_w.materials.append(mat_w)
    me_w.update()
    col.objects.link(bpy.data.objects.new("Agua_Canal_Pantanoso_Hangares", me_w))

    # 3. Dos pequeñas alcantarillas / losetas grises de concreto visibles en el borde norte del matorral (foto satélite!)
    mat_culv = _make_pbr_mat(bpy, "Mat_Alcantarilla_Concreto_H1", (0.58, 0.57, 0.53, 1.0), rough=0.84, noise_scale=1.5, noise_var=0.12, bump_str=0.22)
    for idx, (cx, cy, lx, ly, rot_d) in enumerate(((13.5, 110.2, 8.2, 1.35, 16.0), (39.5, 102.8, 7.6, 1.15, 11.0))):
        bm_c = bmesh.new()
        bmesh.ops.create_cube(bm_c, size=1.0)
        for v in bm_c.verts:
            v.co.x *= lx
            v.co.y *= ly
            v.co.z = (v.co.z + 0.5) * 0.34
        me_c = bpy.data.meshes.new(f"Alcantarilla_Drenaje_H1_{idx+1}_Mesh")
        bm_c.to_mesh(me_c)
        bm_c.free()
        o_c = bpy.data.objects.new(f"Alcantarilla_Drenaje_H1_{idx+1}", me_c)
        o_c.location = Vector((cx, cy, -0.18))
        o_c.rotation_euler = Euler((0.0, 0.0, math.radians(rot_d)), "XYZ")
        o_c.data.materials.append(mat_culv)
        col.objects.link(o_c)

    # 4. Vegetación tropical densa verde-oscuro cubriendo toda la depresión (fiel al recorte satelital!)
    # Reforzar colección de arbustos tupidos mezclando _Tpl_Marsh_MalezaAlta + _Tpl_INTB_PH_Shrub_A..D
    shrub_mix = bpy.data.collections.get("_Tpl_Marsh_Matorral_Denso")
    if shrub_mix is not None:
        for o in list(shrub_mix.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        shrub_mix = bpy.data.collections.new("_Tpl_Marsh_Matorral_Denso")
        tpl_root = bpy.data.collections.get("_Tpl_Marsh_Foliage") or bpy.context.scene.collection
        tpl_root.children.link(shrub_mix)
    for cname in ("_Tpl_Marsh_MalezaAlta", "_Tpl_INTB_PH_Shrub_A", "_Tpl_INTB_PH_Shrub_B", "_Tpl_INTB_PH_Shrub_C", "_Tpl_INTB_PH_Shrub_D", "_Tpl_shrub_bush", "_Tpl_shrub_bush.001"):
        c_src = bpy.data.collections.get(cname)
        if c_src is None:
            continue
        for o in list(c_src.objects)[:4]:
            if o.type == "MESH":
                cp = o.copy()
                cp.parent = None
                cp.location = (0.0, 0.0, 0.0)
                cp.hide_viewport = True
                cp.hide_render = True
                shrub_mix.objects.link(cp)

    rng = random.Random(20261225)

    def in_ochre_clear(x: float, y: float) -> bool:
        return 48.0 <= x <= 74.0 and 59.0 <= y <= 75.5

    def in_sw_earth(x: float, y: float) -> bool:
        return x < 24.0 and y < 86.0

    def sample_pts(n_tgt: int, z_lo: float, z_hi: float, min_open: float, east_bias: float = 0.0) -> list[tuple[float, float, float]]:
        pts = []
        tries = 0
        while len(pts) < n_tgt and tries < n_tgt * 14:
            tries += 1
            if east_bias > 0.0 and rng.random() < east_bias:
                x = rng.uniform(54.0, 108.0)
                y = rng.uniform(74.0, 104.0)
            else:
                x = rng.uniform(MARSH_X0 + 2.0, MARSH_X1 - 2.0)
                y = rng.uniform(MARSH_Y0 + 2.0, MARSH_Y1 - 2.0)
            # Respetar el parche arenoso ocre del SE y dejar más rala la esquina SO marrón-rojiza
            if in_ochre_clear(x, y) and rng.random() < 0.90:
                continue
            if in_sw_earth(x, y) and rng.random() < 0.72:
                continue
            om = lookup_open(x, y)
            if om < min_open:
                continue
            z = sample_z(x, y, om)
            if not (z_lo <= z <= z_hi):
                continue
            pts.append((x, y, z - 0.02))
        return pts

    counts = {}
    # Capa 1: 6,500 alfombras 3D verdes densas
    c_carp = bpy.data.collections.get("_Tpl_PH_Carpet_IslasVerde") or bpy.data.collections.get("_Tpl_PH_Carpet_Pradera")
    if c_carp is not None:
        pts1 = sample_pts(6500, -0.60, 0.10, 0.65)
        m1 = bpy.data.meshes.new("Veg_Alfombra_Matorral_Pts"); m1.from_pydata(pts1, [], []); m1.update()
        o1 = bpy.data.objects.new("Vegetacion_Alfombra_Pantanosa", m1); col.objects.link(o1)
        _create_gn_scatter(bpy, o1, c_carp, 1.05, 1.75, 701, "GN_Veg_Alfombra_Matorral")
        counts["carpet"] = len(pts1)

    # Capa 2: 9,500 matas de grama alta tropical cubriendo completamente el drenaje
    c_gr = bpy.data.collections.get("_Tpl_Marsh_grass_medium_02") or bpy.data.collections.get("_Tpl_PH_Grama_Hero")
    if c_gr is not None:
        pts2 = sample_pts(9500, -0.62, 0.10, 0.62)
        m2 = bpy.data.meshes.new("Veg_GramaAlta_Matorral_Pts"); m2.from_pydata(pts2, [], []); m2.update()
        o2 = bpy.data.objects.new("Vegetacion_GramaAlta_Pantanosa", m2); col.objects.link(o2)
        _create_gn_scatter(bpy, o2, c_gr, 1.05, 2.25, 709, "GN_Veg_GramaAlta_Matorral")
        counts["tall_grass"] = len(pts2)

    # Capa 3: 2,800 arbustos y matorral denso (con sesgo fuerte hacia el macizo oriental!)
    if len(shrub_mix.objects) > 0:
        pts3 = sample_pts(2800, -0.62, 0.08, 0.62, east_bias=0.38)
        m3 = bpy.data.meshes.new("Veg_Matorral_Arbustos_Pts"); m3.from_pydata(pts3, [], []); m3.update()
        o3 = bpy.data.objects.new("Vegetacion_MalezaAlta_Pantanosa", m3); col.objects.link(o3)
        _create_gn_scatter(bpy, o3, shrub_mix, 0.95, 2.35, 719, "GN_Veg_Matorral_Arbustos")
        counts["shrubs"] = len(pts3)

    # Capa 4: 14 árboles/copas frondosas en el macizo oscuro oriental (X=[64..104], Y=[76..96], exacto al satélite!)
    tpl_tree = bpy.data.collections.get("_Tpl_shade_tree_a") or bpy.data.collections.get("_Tpl_M4_areca")
    trees_placed = 0
    if tpl_tree is not None:
        east_spots = [
            (66.5, 86.0, 0.72), (71.5, 88.5, 0.85), (76.0, 84.5, 0.78), (81.0, 89.0, 0.92),
            (85.5, 85.0, 0.80), (90.5, 87.5, 0.96), (95.0, 84.0, 0.88), (99.5, 86.5, 0.90),
            (74.0, 94.0, 0.68), (83.5, 93.0, 0.74), (92.5, 91.5, 0.82), (102.5, 82.0, 0.75),
            (58.5, 91.5, 0.62), (48.0, 94.0, 0.58),
        ]
        for idx, (tx, ty, sc) in enumerate(east_spots):
            if lookup_open(tx, ty) < 0.55:
                continue
            tz = sample_z(tx, ty, 1.0)
            inst = bpy.data.objects.new(f"Matorral_Copa_Oriental_{idx+1:02d}", None)
            inst.instance_type = "COLLECTION"
            inst.instance_collection = tpl_tree
            inst.location = Vector((tx, ty, tz - 0.08))
            inst.rotation_euler = Euler((0.0, 0.0, rng.uniform(0.0, math.tau)), "XYZ")
            inst.scale = Vector((sc, sc, sc * rng.uniform(0.75, 0.95)))
            col.objects.link(inst)
            trees_placed += 1
    counts["east_trees"] = trees_placed

    print(f"[marsh_v2] Terreno matorral 3-zonas OK | polys={len(me.polygons):,} | {counts}", flush=True)
    return counts


# ==============================================================================
# B. PLATAFORMA HANGARES NORTE: LOSAS LIMPIAS 6.0x6.0m BEIGE vs ASFALTO RODAJE
# ==============================================================================
def _build_clean_hangar_pcc_slabs_mat(bpy: Any, ph_root: Path) -> Any:
    """
    Hormigón hidráulico armado en losas rígidas LIMPIAS 6.0 x 6.0 m orientadas al eje
    exacto de Hangares Norte (-12.80°), tono beige-crema cálido bien mantenido (sin
    manchas negras ni suciedad), con textura Poly Haven 2K `concrete_pavement_03`,
    juntas de dilatación grises nítidas en relieve y variación tonal muy sutil (±5%) por losa.
    """
    name = "Mat_Hangares_Norte_Losas_Concreto_6x6"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    cdir = ph_root / "concrete_pavement_03"
    img_d = _find_img_or_packed(bpy, cdir / "concrete_pavement_03_diff_2k.jpg", "concrete_pavement_03_diff", "sRGB")
    img_n = _find_img_or_packed(bpy, cdir / "concrete_pavement_03_nor_gl_2k.jpg", "concrete_pavement_03_nor", "Non-Color")
    img_r = _find_img_or_packed(bpy, cdir / "concrete_pavement_03_rough_2k.jpg", "concrete_pavement_03_rough", "Non-Color")

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1400, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (1040, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.36
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Coordenadas World-Space rotadas al eje exacto de Hangares Norte (-12.80°)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1780, 0)

    mp_grid = nt.nodes.new("ShaderNodeMapping")
    mp_grid.location = (-1520, 460)
    mp_grid.inputs["Rotation"].default_value = (0.0, 0.0, -HANGAR_ANG)
    mp_grid.inputs["Scale"].default_value = (1.0 / 6.0, 1.0 / 6.0, 1.0)  # 1 unidad = 1 losa 6.0 x 6.0 m!
    nt.links.new(geom.outputs["Position"], mp_grid.inputs["Vector"])

    # Separar U, V de la retícula 6x6 m para calcular juntas de dilatación limpias + variación sutil por losa
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-1260, 460)
    nt.links.new(mp_grid.outputs["Vector"], sep.inputs["Vector"])

    def seam_mask(sock: Any, y_off: float):
        # frac = fract(coord); dist_edge = min(frac, 1 - frac); seam = 1 si dist_edge < 0.008 (~4.8 cm)
        fr = nt.nodes.new("ShaderNodeMath")
        fr.operation = "FRACT"
        fr.location = (-1040, y_off)
        nt.links.new(sock, fr.inputs[0])

        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.location = (-860, y_off - 80)
        inv.inputs[0].default_value = 1.0
        nt.links.new(fr.outputs["Value"], inv.inputs[1])

        mn = nt.nodes.new("ShaderNodeMath")
        mn.operation = "MINIMUM"
        mn.location = (-680, y_off)
        nt.links.new(fr.outputs["Value"], mn.inputs[0])
        nt.links.new(inv.outputs["Value"], mn.inputs[1])

        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.clamp = True
        mr.location = (-480, y_off)
        mr.inputs["From Min"].default_value = 0.010   # junta legible desde vista aérea sin perderse en OIDN
        mr.inputs["From Max"].default_value = 0.026
        mr.inputs["To Min"].default_value = 1.0       # 1.0 = dentro de la junta
        mr.inputs["To Max"].default_value = 0.0       # 0.0 = superficie de la losa
        nt.links.new(mn.outputs["Value"], mr.inputs["Value"])
        return mr.outputs["Result"]

    sx = seam_mask(sep.outputs["X"], 680)
    sy = seam_mask(sep.outputs["Y"], 380)

    seam_fac = nt.nodes.new("ShaderNodeMath")
    seam_fac.operation = "MAXIMUM"
    seam_fac.location = (-220, 520)
    nt.links.new(sx, seam_fac.inputs[0])
    nt.links.new(sy, seam_fac.inputs[1])

    # Variación tonal LIMPIA y MUY SUTIL por losa (±5% warm limestone concrete — CERO manchas sucias!)
    fl_x = nt.nodes.new("ShaderNodeMath"); fl_x.operation = "FLOOR"; fl_x.location = (-1040, 120)
    nt.links.new(sep.outputs["X"], fl_x.inputs[0])
    fl_y = nt.nodes.new("ShaderNodeMath"); fl_y.operation = "FLOOR"; fl_y.location = (-1040, -40)
    nt.links.new(sep.outputs["Y"], fl_y.inputs[0])
    comb_id = nt.nodes.new("ShaderNodeCombineXYZ"); comb_id.location = (-840, 60)
    nt.links.new(fl_x.outputs["Value"], comb_id.inputs["X"])
    nt.links.new(fl_y.outputs["Value"], comb_id.inputs["Y"])

    wn_id = nt.nodes.new("ShaderNodeTexWhiteNoise")
    wn_id.location = (-640, 60)
    nt.links.new(comb_id.outputs["Vector"], wn_id.inputs["Vector"])

    mr_slab = nt.nodes.new("ShaderNodeMapRange")
    mr_slab.clamp = True
    mr_slab.location = (-400, 60)
    mr_slab.inputs["To Min"].default_value = 0.88   # variación limpia legible entre losas vecinas
    mr_slab.inputs["To Max"].default_value = 1.10
    nt.links.new(wn_id.outputs["Value"], mr_slab.inputs["Value"])

    # Textura Poly Haven 2K `concrete_pavement_03` en doble escala anti-tiling
    mp_t1 = nt.nodes.new("ShaderNodeMapping")
    mp_t1.location = (-1520, -260)
    mp_t1.inputs["Scale"].default_value = (0.19, 0.19, 0.19)
    mp_t1.inputs["Rotation"].default_value = (0.0, 0.0, -HANGAR_ANG)
    nt.links.new(geom.outputs["Position"], mp_t1.inputs["Vector"])

    mp_t2 = nt.nodes.new("ShaderNodeMapping")
    mp_t2.location = (-1520, -560)
    mp_t2.inputs["Scale"].default_value = (0.11, 0.11, 0.11)
    mp_t2.inputs["Rotation"].default_value = (0.0, 0.0, -HANGAR_ANG + math.radians(37.0))
    nt.links.new(geom.outputs["Position"], mp_t2.inputs["Vector"])

    n_mix = nt.nodes.new("ShaderNodeTexNoise")
    n_mix.location = (-1260, -820)
    n_mix.inputs["Scale"].default_value = 0.06
    n_mix.inputs["Detail"].default_value = 4.0
    nt.links.new(geom.outputs["Position"], n_mix.inputs["Vector"])

    def dual_ph(img: Any, y: float):
        t1 = nt.nodes.new("ShaderNodeTexImage"); t1.location = (-1160, y + 70)
        t2 = nt.nodes.new("ShaderNodeTexImage"); t2.location = (-1160, y - 90)
        if img is not None:
            t1.image = img; t2.image = img
        t1.projection = "BOX"; t2.projection = "BOX"
        nt.links.new(mp_t1.outputs["Vector"], t1.inputs["Vector"])
        nt.links.new(mp_t2.outputs["Vector"], t2.inputs["Vector"])
        _, f, a, b, o = _mix_node(nt, "RGBA", "MIX", (-820, y))
        nt.links.new(n_mix.outputs["Fac"], f)
        nt.links.new(t1.outputs["Color"], a)
        nt.links.new(t2.outputs["Color"], b)
        return o

    # Color concreto limpio beige-crema cálido (concreto calizo mantenido de aeropuerto)
    if img_d is not None:
        d_raw = dual_ph(img_d, -260)
        # Suavizar manchas oscuras propias de la foto original mezclando 45% con tono base limpio beige-crema
        _, cl_f, cl_a, cl_b, d_clean = _mix_node(nt, "RGBA", "MIX", (-480, -240))
        cl_f.default_value = 0.45
        cl_b.default_value = (0.64, 0.58, 0.47, 1.0)
        nt.links.new(d_raw, cl_a)

        # Teñir cálido hacia concreto calizo beige-crema limpio
        _, tn_f, tn_a, tn_b, d_warm = _mix_node(nt, "RGBA", "MULTIPLY", (-200, -240))
        tn_f.default_value = 0.52
        tn_b.default_value = (0.98, 0.90, 0.74, 1.0)
        nt.links.new(d_clean, tn_a)
    else:
        _, tn_f, tn_a, tn_b, d_warm = _mix_node(nt, "RGBA", "MIX", (-200, -240))
        tn_f.default_value = 0.0
        tn_a.default_value = (0.62, 0.56, 0.45, 1.0)

    # Multiplicar por la variación tonal sutil por losa (±5%)
    _, sv_f, sv_a, sv_b, d_slab = _mix_node(nt, "RGBA", "MULTIPLY", (120, -120))
    sv_f.default_value = 1.0
    nt.links.new(d_warm, sv_a)
    nt.links.new(mr_slab.outputs["Result"], sv_b)

    # Aplicar color gris oscuro de junta de dilatación en las líneas 6x6 m
    _, jm_f, jm_a, jm_b, d_final = _mix_node(nt, "RGBA", "MIX", (480, 180))
    jm_b.default_value = (0.10, 0.095, 0.09, 1.0)  # sellador asfáltico limpio legible desde 100 m
    nt.links.new(seam_fac.outputs["Value"], jm_f)
    nt.links.new(d_slab, jm_a)
    nt.links.new(d_final, bsdf.inputs["Base Color"])

    # Roughness: concreto cepillado fino (0.68..0.84) + juntas ligeramente más mates (0.88)
    if img_r is not None:
        r_raw = dual_ph(img_r, -600)
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.clamp = True
        mr_r.location = (120, -480)
        mr_r.inputs["To Min"].default_value = 0.68
        mr_r.inputs["To Max"].default_value = 0.84
        nt.links.new(r_raw, mr_r.inputs["Value"])
        _, rj_f, rj_a, rj_b, r_out = _mix_node(nt, "FLOAT", "MIX", (480, -320))
        rj_b.default_value = 0.88
        nt.links.new(seam_fac.outputs["Value"], rj_f)
        nt.links.new(mr_r.outputs["Result"], rj_a)
        nt.links.new(r_out, bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.76

    # Normal Map de concreto + ranura hundida de las juntas 6x6 m
    n_base = None
    if img_n is not None:
        n_raw = dual_ph(img_n, -960)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (180, -820)
        nmap.inputs["Strength"].default_value = 0.72
        nt.links.new(n_raw, nmap.inputs["Color"])
        n_base = nmap.outputs["Normal"]

    inv_seam = nt.nodes.new("ShaderNodeMath")
    inv_seam.operation = "SUBTRACT"
    inv_seam.location = (220, -640)
    inv_seam.inputs[0].default_value = 1.0
    nt.links.new(seam_fac.outputs["Value"], inv_seam.inputs[1])

    bmp_seam = nt.nodes.new("ShaderNodeBump")
    bmp_seam.location = (560, -660)
    bmp_seam.inputs["Strength"].default_value = 0.58
    bmp_seam.inputs["Distance"].default_value = 0.04
    nt.links.new(inv_seam.outputs["Value"], bmp_seam.inputs["Height"])
    if n_base is not None:
        nt.links.new(n_base, bmp_seam.inputs["Normal"])
    nt.links.new(bmp_seam.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _build_concrete_access_road_mat(bpy: Any, ph_root: Path) -> Any:
    """Concreto cálido envejecido 2K Poly Haven (`concrete_pavement_03`) rotado al rumbo de
    la vía del portón (76.57°), misma familia mineral que las losas 6x6 m, con juntas
    transversales cada 5.0 m, junta longitudinal central y leve huella de rodadura."""
    name = "Mat_Via_Acceso_Concreto_Claro_SVBC"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    cdir = ph_root / "concrete_pavement_03"
    img_d = _find_img_or_packed(bpy, cdir / "concrete_pavement_03_diff_2k.jpg", "concrete_pavement_03_diff", "sRGB")
    img_n = _find_img_or_packed(bpy, cdir / "concrete_pavement_03_nor_gl_2k.jpg", "concrete_pavement_03_nor", "Non-Color")
    img_r = _find_img_or_packed(bpy, cdir / "concrete_pavement_03_rough_2k.jpg", "concrete_pavement_03_rough", "Non-Color")

    road_ang = math.atan2(69.5, 16.6)  # ~76.57° rumbo de la vía desde portón hacia TWY_P86

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1360, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (1000, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.34
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Coordenadas UV en metros: U = transversal (-half_w..+half_w), V = longitudinal (m)
    uv_n = nt.nodes.new("ShaderNodeTexCoord")
    uv_n.location = (-1680, 360)
    sep_uv = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep_uv.location = (-1420, 360)
    nt.links.new(uv_n.outputs["UV"], sep_uv.inputs["Vector"])

    # Junta transversal cada 5.0 m (V / 5.0)
    v_div = nt.nodes.new("ShaderNodeMath")
    v_div.operation = "MULTIPLY"
    v_div.location = (-1180, 560)
    v_div.inputs[1].default_value = 0.20
    nt.links.new(sep_uv.outputs["Y"], v_div.inputs[0])

    fr_v = nt.nodes.new("ShaderNodeMath")
    fr_v.operation = "FRACT"
    fr_v.location = (-980, 560)
    nt.links.new(v_div.outputs["Value"], fr_v.inputs[0])

    inv_v = nt.nodes.new("ShaderNodeMath")
    inv_v.operation = "SUBTRACT"
    inv_v.location = (-780, 480)
    inv_v.inputs[0].default_value = 1.0
    nt.links.new(fr_v.outputs["Value"], inv_v.inputs[1])

    mn_v = nt.nodes.new("ShaderNodeMath")
    mn_v.operation = "MINIMUM"
    mn_v.location = (-580, 540)
    nt.links.new(fr_v.outputs["Value"], mn_v.inputs[0])
    nt.links.new(inv_v.outputs["Value"], mn_v.inputs[1])

    mr_jv = nt.nodes.new("ShaderNodeMapRange")
    mr_jv.clamp = True
    mr_jv.location = (-380, 540)
    mr_jv.inputs["From Min"].default_value = 0.005
    mr_jv.inputs["From Max"].default_value = 0.016
    mr_jv.inputs["To Min"].default_value = 1.0
    mr_jv.inputs["To Max"].default_value = 0.0
    nt.links.new(mn_v.outputs["Value"], mr_jv.inputs["Value"])

    # Junta longitudinal central sutil (|U| < 0.045 m)
    abs_u = nt.nodes.new("ShaderNodeMath")
    abs_u.operation = "ABSOLUTE"
    abs_u.location = (-1180, 320)
    nt.links.new(sep_uv.outputs["X"], abs_u.inputs[0])

    mr_ju = nt.nodes.new("ShaderNodeMapRange")
    mr_ju.clamp = True
    mr_ju.location = (-380, 320)
    mr_ju.inputs["From Min"].default_value = 0.018
    mr_ju.inputs["From Max"].default_value = 0.055
    mr_ju.inputs["To Min"].default_value = 0.72
    mr_ju.inputs["To Max"].default_value = 0.0
    nt.links.new(abs_u.outputs["Value"], mr_ju.inputs["Value"])

    seam_mx = nt.nodes.new("ShaderNodeMath")
    seam_mx.operation = "MAXIMUM"
    seam_mx.location = (-140, 440)
    nt.links.new(mr_jv.outputs["Result"], seam_mx.inputs[0])
    nt.links.new(mr_ju.outputs["Result"], seam_mx.inputs[1])

    # Huellas de rodadura muy sutiles centradas en |U| ~ 1.65 m
    sub_tr = nt.nodes.new("ShaderNodeMath")
    sub_tr.operation = "SUBTRACT"
    sub_tr.location = (-980, 220)
    sub_tr.inputs[1].default_value = 1.65
    nt.links.new(abs_u.outputs["Value"], sub_tr.inputs[0])
    abs_tr = nt.nodes.new("ShaderNodeMath")
    abs_tr.operation = "ABSOLUTE"
    abs_tr.location = (-780, 220)
    nt.links.new(sub_tr.outputs["Value"], abs_tr.inputs[0])
    mr_tr = nt.nodes.new("ShaderNodeMapRange")
    mr_tr.clamp = True
    mr_tr.location = (-560, 220)
    mr_tr.inputs["From Min"].default_value = 0.0
    mr_tr.inputs["From Max"].default_value = 0.85
    mr_tr.inputs["To Min"].default_value = 0.90
    mr_tr.inputs["To Max"].default_value = 1.00
    nt.links.new(abs_tr.outputs["Value"], mr_tr.inputs["Value"])

    # World-Space Poly Haven concrete_pavement_03
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1680, -280)
    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.location = (-1380, -220)
    mp1.inputs["Scale"].default_value = (0.20, 0.20, 0.20)
    mp1.inputs["Rotation"].default_value = (0.0, 0.0, -road_ang)
    nt.links.new(geom.outputs["Position"], mp1.inputs["Vector"])

    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.location = (-1380, -520)
    mp2.inputs["Scale"].default_value = (0.12, 0.12, 0.12)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, -road_ang + math.radians(31.0))
    nt.links.new(geom.outputs["Position"], mp2.inputs["Vector"])

    n_mix = nt.nodes.new("ShaderNodeTexNoise")
    n_mix.location = (-1160, -760)
    n_mix.inputs["Scale"].default_value = 0.07
    n_mix.inputs["Detail"].default_value = 4.0
    nt.links.new(geom.outputs["Position"], n_mix.inputs["Vector"])

    def dual_ph(img: Any, y: float):
        t1 = nt.nodes.new("ShaderNodeTexImage"); t1.location = (-1040, y + 60)
        t2 = nt.nodes.new("ShaderNodeTexImage"); t2.location = (-1040, y - 90)
        if img is not None:
            t1.image = img; t2.image = img
        t1.projection = "BOX"; t2.projection = "BOX"
        nt.links.new(mp1.outputs["Vector"], t1.inputs["Vector"])
        nt.links.new(mp2.outputs["Vector"], t2.inputs["Vector"])
        _, f, a, b, o = _mix_node(nt, "RGBA", "MIX", (-700, y))
        nt.links.new(n_mix.outputs["Fac"], f)
        nt.links.new(t1.outputs["Color"], a)
        nt.links.new(t2.outputs["Color"], b)
        return o

    if img_d is not None:
        d_raw = dual_ph(img_d, -220)
        _, cl_f, cl_a, cl_b, d_clean = _mix_node(nt, "RGBA", "MIX", (-400, -220))
        cl_f.default_value = 0.40
        cl_b.default_value = (0.50, 0.46, 0.40, 1.0)
        nt.links.new(d_raw, cl_a)

        _, tn_f, tn_a, tn_b, d_warm = _mix_node(nt, "RGBA", "MULTIPLY", (-120, -220))
        tn_f.default_value = 0.50
        tn_b.default_value = (0.92, 0.87, 0.78, 1.0)
        nt.links.new(d_clean, tn_a)
    else:
        _, tn_f, tn_a, tn_b, d_warm = _mix_node(nt, "RGBA", "MIX", (-120, -220))
        tn_f.default_value = 0.0
        tn_a.default_value = (0.48, 0.44, 0.38, 1.0)

    _, tr_f, tr_a, tr_b, d_track = _mix_node(nt, "RGBA", "MULTIPLY", (160, -100))
    tr_f.default_value = 1.0
    nt.links.new(d_warm, tr_a)
    nt.links.new(mr_tr.outputs["Result"], tr_b)

    _, jm_f, jm_a, jm_b, d_out = _mix_node(nt, "RGBA", "MIX", (480, 140))
    jm_b.default_value = (0.14, 0.135, 0.13, 1.0)
    nt.links.new(seam_mx.outputs["Value"], jm_f)
    nt.links.new(d_track, jm_a)
    nt.links.new(d_out, bsdf.inputs["Base Color"])

    if img_r is not None:
        r_raw = dual_ph(img_r, -560)
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.clamp = True
        mr_r.location = (180, -440)
        mr_r.inputs["To Min"].default_value = 0.70
        mr_r.inputs["To Max"].default_value = 0.86
        nt.links.new(r_raw, mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.78

    n_base = None
    if img_n is not None:
        n_raw = dual_ph(img_n, -900)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (220, -780)
        nmap.inputs["Strength"].default_value = 0.78
        nt.links.new(n_raw, nmap.inputs["Color"])
        n_base = nmap.outputs["Normal"]

    inv_s = nt.nodes.new("ShaderNodeMath")
    inv_s.operation = "SUBTRACT"
    inv_s.location = (220, -600)
    inv_s.inputs[0].default_value = 1.0
    nt.links.new(seam_mx.outputs["Value"], inv_s.inputs[1])

    bmp_s = nt.nodes.new("ShaderNodeBump")
    bmp_s.location = (560, -620)
    bmp_s.inputs["Strength"].default_value = 0.52
    bmp_s.inputs["Distance"].default_value = 0.035
    nt.links.new(inv_s.outputs["Value"], bmp_s.inputs["Height"])
    if n_base is not None:
        nt.links.new(n_base, bmp_s.inputs["Normal"])
    nt.links.new(bmp_s.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def aplicar_losas_hangares_y_contraste_rodaje(bpy: Any, ph_root: Path) -> dict[str, Any]:
    from mathutils import Vector

    mat_pcc = _build_clean_hangar_pcc_slabs_mat(bpy, ph_root)

    # 1. Reemplazar el piso interior de Hangares Norte (`HANAGARES_1_mat04_CONCRETE_CUAD`) por las losas limpias 6x6
    h1 = bpy.data.objects.get("HANAGARES_1")
    h1_slots = 0
    if h1 is not None and h1.type == "MESH":
        for idx, m in enumerate(h1.data.materials):
            if m is not None and ("CONCRETE_CUAD" in m.name or "mat04" in m.name):
                h1.data.materials[idx] = mat_pcc
                h1_slots += 1

    def _is_hangares_pcc(cx: float, cy: float) -> bool:
        if -126.0 <= cx <= 16.0 and 95.0 <= cy <= 195.0:
            return True
        if 195.0 < cy <= 450.0 and (-44.0 + 0.16 * (cy - 350.0)) <= cx <= 255.0:
            return True
        return False

    def _is_nw_dark_asphalt(cx: float, cy: float) -> bool:
        return -250.0 <= cx <= 20.0 and 335.0 <= cy <= 500.0 and cx < (-44.0 + 0.16 * (cy - 350.0))

    mat_asf_rodaje = bpy.data.materials.get("Mat_Rodaje_Asfalto_SVBC") or bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR")

    # 2. Asignar losas 6x6 m limpias a Hangares Norte y restaurar asfalto oscuro en plataforma/rodaje NW
    o_apron = bpy.data.objects.get("SVBC_Plataformas_Aprons")
    apron_polys = 0
    apron_asf = 0
    if o_apron is not None and o_apron.type == "MESH":
        if mat_pcc.name not in [m.name for m in o_apron.data.materials if m]:
            o_apron.data.materials.append(mat_pcc)
        pcc_idx = [m.name if m else "" for m in o_apron.data.materials].index(mat_pcc.name)
        asf_idx = None
        if mat_asf_rodaje is not None:
            if mat_asf_rodaje.name not in [m.name for m in o_apron.data.materials if m]:
                o_apron.data.materials.append(mat_asf_rodaje)
            asf_idx = [m.name if m else "" for m in o_apron.data.materials].index(mat_asf_rodaje.name)
        mw = o_apron.matrix_world
        for p in o_apron.data.polygons:
            c = mw @ p.center
            if _is_hangares_pcc(c.x, c.y):
                p.material_index = pcc_idx
                apron_polys += 1
            elif asf_idx is not None and _is_nw_dark_asphalt(c.x, c.y):
                p.material_index = asf_idx
                apron_asf += 1
        o_apron.data.update()

    # 3. En `SVBC_Calles_de_Rodaje`: losas 6x6 solo dentro del área PCC de hangares/TWY_P86; asfalto oscuro al NO
    o_twy = bpy.data.objects.get("SVBC_Calles_de_Rodaje")
    twy_to_pcc = 0
    twy_asf = 0
    if o_twy is not None and o_twy.type == "MESH":
        if mat_pcc.name not in [m.name for m in o_twy.data.materials if m]:
            o_twy.data.materials.append(mat_pcc)
        pcc_idx = [m.name if m else "" for m in o_twy.data.materials].index(mat_pcc.name)
        asf_idx = None
        if mat_asf_rodaje is not None:
            if mat_asf_rodaje.name not in [m.name for m in o_twy.data.materials if m]:
                o_twy.data.materials.append(mat_asf_rodaje)
            asf_idx = [m.name if m else "" for m in o_twy.data.materials].index(mat_asf_rodaje.name)
        mw = o_twy.matrix_world
        for p in o_twy.data.polygons:
            c = mw @ p.center
            if _is_hangares_pcc(c.x, c.y):
                p.material_index = pcc_idx
                twy_to_pcc += 1
            elif asf_idx is not None and _is_nw_dark_asphalt(c.x, c.y):
                p.material_index = asf_idx
                twy_asf += 1
        o_twy.data.update()

    # 4. Ocultar `INTB_Via_Oeste_H1` desplazada, palma aislada del parking y vegetación inventada en airside NW/Norte
    o_via = bpy.data.objects.get("INTB_Via_Oeste_H1")
    if o_via is not None:
        o_via.hide_viewport = True
        o_via.hide_render = True

    invented_veg = (
        "M4_Veg_palm_a_034",
        "M4_Veg_palm_a_036",
        "M4_Veg_shade_a_080",
        "M4_Veg_shade_a_086",
        "M4_Veg_shade_a_090",
        "M4_Veg_ph_calathea_010",
        "M4_Veg_grass_med_024",
        "M4_Veg_grass_med_026",
        "Entorno_Palma_Ext_01",
    )
    veg_hidden = 0
    for nm in invented_veg:
        ov = bpy.data.objects.get(nm)
        if ov is not None and not ov.hide_render:
            ov.hide_viewport = True
            ov.hide_render = True
            veg_hidden += 1

    veg_airside_hidden = 0
    for vo in bpy.data.objects:
        if vo.hide_render or not vo.name.startswith("M4_Veg_"):
            continue
        vp = vo.matrix_world.translation
        if (-340.0 <= vp.x <= 25.0 and 95.0 <= vp.y <= 480.0) or (-340.0 <= vp.x <= 235.0 and 430.0 <= vp.y <= 700.0):
            vo.hide_viewport = True
            vo.hide_render = True
            veg_airside_hidden += 1
    veg_hidden += veg_airside_hidden

    import bmesh
    col_v = _ensure_collection(bpy, "Realismo_Vias_Acceso_Hangares_Oeste", clear_existing=True)
    mat_asf = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR") or bpy.data.materials.get("M3_Asfalto_Vial_PBR")
    mat_via_conc = _build_concrete_access_road_mat(bpy, ph_root)

    def y_twy_s(x: float) -> float:
        return 103.47 + 0.5883717 * (x + 117.54)

    def y_twy_n(x: float) -> float:
        return 116.40 + 0.5883717 * (x + 125.15)

    # Vía A: concreto envejecido 2K PBR empezando ESTRICTAMENTE en la línea del portón (+0.12 m al norte)
    # Cero concreto sobresaliendo al sur hacia el asfalto del estacionamiento (fotos 047 y 166!).
    bm_a = bmesh.new()
    uv_a = bm_a.loops.layers.uv.new("UVMap")
    n_rows = 24
    n_cols = 8
    z_bot = -0.12
    hw_base = 3.15
    grid_top = []
    grid_uv = []
    for r in range(n_rows + 1):
        v_frac = r / n_rows
        row_v = []
        row_uv = []
        for c in range(n_cols + 1):
            s = -1.0 + 2.0 * (c / n_cols)
            y_approx = 90.8 + v_frac * (160.0 - 90.8)
            t_fl = _smoothstep(150.0, 158.0, y_approx)
            hw = hw_base + 0.55 * t_fl
            # Inicio colineal 12 cm al norte del riel amarillo GATE_M(-41.0,91.9) -> GATE_E(-33.8,89.7)
            x_start_s = -37.40 + 0.9563 * s * hw_base
            y_start_s = 90.80 - 0.3055 * (x_start_s + 37.40) + 0.12
            dx_perp = 0.9724 * s * hw
            rhs_const = 103.47 + 0.35 + 0.5883717 * (-37.4 - 0.240 * 90.8 + dx_perp + 117.54)
            y_end = rhs_const / (1.0 - 0.5883717 * 0.240)
            y = y_start_s + v_frac * (y_end - y_start_s)
            x = x_start_s + (dx_perp - 0.9563 * s * hw_base) * v_frac + 0.240 * (y - y_start_s)
            zt = -0.0303
            row_v.append(bm_a.verts.new((x, y, zt)))
            row_uv.append((s * hw, y - y_start_s))
        grid_top.append(row_v)
        grid_uv.append(row_uv)

    for r in range(n_rows):
        for c in range(n_cols):
            f = bm_a.faces.new((grid_top[r][c], grid_top[r][c + 1], grid_top[r + 1][c + 1], grid_top[r + 1][c]))
            uvs = (grid_uv[r][c], grid_uv[r][c + 1], grid_uv[r + 1][c + 1], grid_uv[r + 1][c])
            for lp, uv_val in zip(f.loops, uvs):
                lp[uv_a].uv = uv_val
    # Faldones laterales bajos
    for r in range(n_rows):
        vl0, vl1 = grid_top[r][0], grid_top[r + 1][0]
        bl0 = bm_a.verts.new((vl0.co.x, vl0.co.y, z_bot))
        bl1 = bm_a.verts.new((vl1.co.x, vl1.co.y, z_bot))
        bm_a.faces.new((bl0, bl1, vl1, vl0))
        vr0, vr1 = grid_top[r][-1], grid_top[r + 1][-1]
        br0 = bm_a.verts.new((vr0.co.x, vr0.co.y, z_bot))
        br1 = bm_a.verts.new((vr1.co.x, vr1.co.y, z_bot))
        bm_a.faces.new((vr0, vr1, br1, br0))
    bm_a.normal_update()
    me_a = bpy.data.meshes.new("Via_Acceso_Concreto_Porton_Hangares_Mesh")
    bm_a.to_mesh(me_a)
    bm_a.free()
    o_va = bpy.data.objects.new("Via_Acceso_Concreto_Porton_Hangares", me_a)
    o_va.data.materials.append(mat_via_conc)
    col_v.objects.link(o_va)

    # Vía B: rodaje / vía de asfalto oscuro continuo al NORTE de TWY_P86 siguiendo la curva real satelital
    nw_asphalt_pts = [
        (-16.0, 185.0), (-11.5, 200.0), ( -6.5, 220.0), ( -1.5, 240.0),
        (  3.5, 260.0), (  8.5, 280.0), ( 12.5, 300.0), ( 13.0, 315.0),
        (  9.5, 329.0), (  1.0, 339.5), (-12.0, 344.5), (-30.0, 349.0),
        (-52.0, 354.5), (-78.0, 360.0),
    ]
    bm_b = bmesh.new()
    hw_b = 7.6 * 0.5
    rings_b = []
    xl0 = -16.0 - hw_b
    xr0 = -16.0 + hw_b
    yl0 = y_twy_n(xl0) - 0.35
    yr0 = y_twy_n(xr0) - 0.35
    rings_b.append((
        bm_b.verts.new((xl0, yl0, z_bot)),
        bm_b.verts.new((xl0, yl0, -0.0305)),
        bm_b.verts.new((xr0, yr0, -0.0305)),
        bm_b.verts.new((xr0, yr0, z_bot)),
    ))
    n_b = len(nw_asphalt_pts)
    for i, (x, y) in enumerate(nw_asphalt_pts):
        if i == 0:
            tx, ty = nw_asphalt_pts[1][0] - x, nw_asphalt_pts[1][1] - y
        elif i == n_b - 1:
            tx, ty = x - nw_asphalt_pts[i - 1][0], y - nw_asphalt_pts[i - 1][1]
        else:
            tx, ty = nw_asphalt_pts[i + 1][0] - nw_asphalt_pts[i - 1][0], nw_asphalt_pts[i + 1][1] - nw_asphalt_pts[i - 1][1]
        L = max(1e-6, math.hypot(tx, ty))
        nx, ny = -ty / L * hw_b, tx / L * hw_b
        if i == 0:
            zt = -0.0302
        elif i >= n_b - 2:
            zt = -0.0295
        else:
            zt = -0.028
        rings_b.append((
            bm_b.verts.new((x - nx, y - ny, z_bot)),
            bm_b.verts.new((x - nx, y - ny, zt)),
            bm_b.verts.new((x + nx, y + ny, zt)),
            bm_b.verts.new((x + nx, y + ny, z_bot)),
        ))
    for i in range(len(rings_b) - 1):
        a0, a1, a2, a3 = rings_b[i]
        b0, b1, b2, b3 = rings_b[i + 1]
        bm_b.faces.new((a1, b1, b2, a2))
        bm_b.faces.new((a0, b0, b1, a1))
        bm_b.faces.new((a2, b2, b3, a3))
    bm_b.normal_update()
    me_b = bpy.data.meshes.new("Via_Asfalto_Noroeste_Hangares_Mesh")
    bm_b.to_mesh(me_b)
    bm_b.free()
    o_vb = bpy.data.objects.new("Via_Asfalto_Noroeste_Hangares", me_b)
    if mat_asf is not None:
        o_vb.data.materials.append(mat_asf)
    col_v.objects.link(o_vb)

    # Desplazar cualquier palmera/árbol suelto restante (`M4_Veg_*`) que caiga sobre las dos vías reales
    gate_road_segs = [((-37.4, 90.8), (-20.7, 160.5))]
    all_road_segs = gate_road_segs + list(zip(nw_asphalt_pts[:-1], nw_asphalt_pts[1:]))
    veg_moved = 0
    for vo in bpy.data.objects:
        if vo.hide_render or not vo.name.startswith("M4_Veg_"):
            continue
        vp = vo.matrix_world.translation
        if vp.x < -88.0 or vp.x > 25.0 or vp.y < 78.0 or vp.y > 372.0:
            continue
        for (ax, ay), (bx, by) in all_road_segs:
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            if l2 < 1e-6:
                continue
            t = max(0.0, min(1.0, ((vp.x - ax) * dx + (vp.y - ay) * dy) / l2))
            qx, qy = ax + t * dx, ay + t * dy
            d = math.hypot(vp.x - qx, vp.y - qy)
            if d < 5.6:
                sx = vp.x - qx
                sign = -1.0 if sx <= 0.0 else 1.0
                vo.location.x += sign * (6.8 - d)
                veg_moved += 1
                break

    print(
        f"[hangares_pcc] Losas 6x6m + via concreto PBR (inicio porton Y>=89.7) + NW asfalto extendido OK | "
        f"H1_slots={h1_slots} | apron_pcc={apron_polys} apron_asf={apron_asf} | "
        f"twy_pcc={twy_to_pcc} twy_asf={twy_asf} | veg_oculta={veg_hidden} (airside={veg_airside_hidden}) | veg_despejada={veg_moved}",
        flush=True,
    )
    return {
        "h1_slots": h1_slots, "apron_polys": apron_polys, "apron_asf": apron_asf,
        "twy_to_pcc": twy_to_pcc, "twy_asf": twy_asf, "veg_hidden": veg_hidden,
        "veg_airside_hidden": veg_airside_hidden, "veg_moved": veg_moved,
    }


# ==============================================================================
# C. CASILLA AZUL BAER DE TECHO BLANCO PLANO + PORCHE CURVO (FOTOS 163/164/166/051)
# ==============================================================================
def _make_casilla_sign_mat(bpy: Any) -> Any:
    """Letrero rectangular blanco enmarcado en la fachada sur de la casilla azul (foto 166)."""
    name = "Mat_GaritaNE_Letrero_Blanco"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (220, 0)
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Metallic"].default_value = 0.02
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_img = None
    ext_png = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "letreros" / "Letrero_Casilla_BAER_SVBC.png"
    if ext_png.is_file():
        old_im = bpy.data.images.get("Letrero_Casilla_BAER_SVBC.png")
        if old_im is not None:
            bpy.data.images.remove(old_im, do_unlink=True)
        tex_img = bpy.data.images.load(str(ext_png), check_existing=False)
        tex_img.name = "Letrero_Casilla_BAER_SVBC.png"
        tex_img.colorspace_settings.name = "sRGB"
        tex_img.pack()
    else:
        try:
            from PIL import Image, ImageDraw, ImageFont

            W, H = 640, 404
            im = Image.new("RGB", (W, H), (236, 238, 240))
            dr = ImageDraw.Draw(im)
            dr.rectangle([8, 8, W - 8, H - 8], outline=(62, 68, 76), width=8)
            dr.rectangle([28, 30, W - 28, 74], fill=(22, 62, 138))
            dr.rectangle([28, 84, W - 28, 102], fill=(168, 36, 36))
            font_paths = [
                r"C:\Windows\Fonts\arialbd.ttf",
                r"C:\Windows\Fonts\calibrib.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            ]
            fnt = None
            for fp in font_paths:
                if os.path.isfile(fp):
                    fnt = ImageFont.truetype(fp, 34)
                    fnt_s = ImageFont.truetype(fp, 24)
                    break
            if fnt is None:
                fnt = ImageFont.load_default()
                fnt_s = fnt
            for txt, fn, yy in (
                ("ACCESO RESTRINGIDO", fnt, 146),
                ("SEGURIDAD", fnt, 204),
                ("AEROPORTUARIA SVBC", fnt_s, 276),
            ):
                bb = dr.textbbox((0, 0), txt, font=fn)
                tw = bb[2] - bb[0]
                dr.text(((W - tw) * 0.5, yy), txt, fill=(28, 34, 44), font=fn)

            fd, tmp_png = tempfile.mkstemp(prefix="casilla_letrero_svbc_", suffix=".png")
            os.close(fd)
            try:
                im.save(tmp_png, format="PNG")
                old_im = bpy.data.images.get("Letrero_Casilla_BAER_SVBC.png")
                if old_im is not None:
                    bpy.data.images.remove(old_im, do_unlink=True)
                tex_img = bpy.data.images.load(tmp_png, check_existing=False)
                tex_img.name = "Letrero_Casilla_BAER_SVBC.png"
                tex_img.colorspace_settings.name = "sRGB"
                tex_img.pack()
            finally:
                if os.path.exists(tmp_png):
                    os.remove(tmp_png)
        except Exception as exc:
            print(f"[garita_ne] AVISO PIL letrero casilla ({exc}); usando blanco plano.", flush=True)

    if tex_img is not None:
        tn = nt.nodes.new("ShaderNodeTexImage"); tn.location = (-100, 0)
        tn.image = tex_img
        tn.extension = "CLIP"
        nt.links.new(tn.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.88, 0.89, 0.90, 1.0)
    return mat


def _make_arch_weathered_mat(
    bpy: Any,
    name: str,
    rgba: tuple[float, float, float, float],
    rough: float = 0.62,
    met: float = 0.0,
    noise_scale: float = 3.0,
    noise_var: float = 0.07,
    bump_scale: float = 38.0,
    bump_str: float = 0.28,
    ao_dist: float = 1.2,
    ao_fac: float = 0.36,
    bevel_r: float = 0.02,
    corrug_scale: float = 0.0,
) -> Any:
    """Material arquitectónico con Ambient Occlusion, micro-bisel y textura/acanalado real."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (480, 0)
    bsdf.inputs["Metallic"].default_value = met
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.44 if met < 0.2 else 0.62
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry"); geom.location = (-780, 0)
    n_mac = nt.nodes.new("ShaderNodeTexNoise"); n_mac.location = (-520, 180)
    n_mac.inputs["Scale"].default_value = noise_scale
    n_mac.inputs["Detail"].default_value = 6.0
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    c0 = tuple(max(0.0, rgba[k] * (1.0 - noise_var)) for k in range(3)) + (1.0,)
    c1 = tuple(min(1.0, rgba[k] * (1.0 + noise_var)) for k in range(3)) + (1.0,)
    _, mf, ma, mb, mo = _mix_node(nt, "RGBA", "MIX", (-240, 200))
    ma.default_value = c0
    mb.default_value = c1
    nt.links.new(n_mac.outputs["Fac"], mf)

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.location = (-240, 420)
    ao.samples = 8
    ao.inputs["Distance"].default_value = ao_dist
    _, af, aa, ab, ao_out = _mix_node(nt, "RGBA", "MULTIPLY", (120, 240))
    af.default_value = ao_fac
    nt.links.new(mo, aa)
    nt.links.new(ao.outputs["Color"], ab)
    nt.links.new(ao_out, bsdf.inputs["Base Color"])

    mr = nt.nodes.new("ShaderNodeMapRange"); mr.clamp = True; mr.location = (120, -20)
    mr.inputs["To Min"].default_value = max(0.10, rough - 0.10)
    mr.inputs["To Max"].default_value = min(0.95, rough + 0.10)
    nt.links.new(n_mac.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    n_mic = nt.nodes.new("ShaderNodeTexNoise"); n_mic.location = (-520, -240)
    n_mic.inputs["Scale"].default_value = bump_scale
    n_mic.inputs["Detail"].default_value = 8.0
    nt.links.new(geom.outputs["Position"], n_mic.inputs["Vector"])

    h_src = n_mic.outputs["Fac"]
    if corrug_scale > 0.0:
        wv = nt.nodes.new("ShaderNodeTexWave"); wv.location = (-520, -480)
        wv.wave_type = "BANDS"
        wv.bands_direction = "X"
        wv.wave_profile = "SIN"
        wv.inputs["Scale"].default_value = corrug_scale
        nt.links.new(geom.outputs["Position"], wv.inputs["Vector"])
        madd = nt.nodes.new("ShaderNodeMath"); madd.operation = "MULTIPLY_ADD"; madd.location = (-240, -340)
        madd.inputs[1].default_value = 0.78
        nt.links.new(wv.outputs["Fac"], madd.inputs[0])
        nt.links.new(n_mic.outputs["Fac"], madd.inputs[2])
        h_src = madd.outputs["Value"]

    bev_out = None
    if bevel_r > 0.0:
        bev = nt.nodes.new("ShaderNodeBevel"); bev.location = (-20, -480)
        bev.samples = 4
        bev.inputs["Radius"].default_value = bevel_r
        bev_out = bev.outputs["Normal"]

    bmp = nt.nodes.new("ShaderNodeBump"); bmp.location = (220, -280)
    bmp.inputs["Strength"].default_value = bump_str
    bmp.inputs["Distance"].default_value = 0.02
    nt.links.new(h_src, bmp.inputs["Height"])
    if bev_out is not None:
        nt.links.new(bev_out, bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def pulir_asfalto_realista(bpy: Any) -> dict[str, Any]:
    """Quita el tinte lavanda/azulado de Ext_Asfalto_Aeropuerto_PBR y refuerza grano/grietas."""
    mat = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR")
    if mat is None or not mat.use_nodes:
        return {"updated": False}
    nt = mat.node_tree
    hsv_n = nm_n = bmp_n = None
    for n in nt.nodes:
        if n.type == "HUE_SAT" and hsv_n is None:
            hsv_n = n
        elif n.type == "NORMAL_MAP" and nm_n is None:
            nm_n = n
        elif n.type == "BUMP" and bmp_n is None:
            bmp_n = n
    if hsv_n is not None:
        if "Saturation" in hsv_n.inputs:
            hsv_n.inputs["Saturation"].default_value = 0.65
        if "Value" in hsv_n.inputs:
            hsv_n.inputs["Value"].default_value = 0.88
    if nm_n is not None and "Strength" in nm_n.inputs:
        nm_n.inputs["Strength"].default_value = 1.45
    if bmp_n is not None and "Strength" in bmp_n.inputs:
        bmp_n.inputs["Strength"].default_value = 0.38
    print("[asfalto] Ext_Asfalto_Aeropuerto_PBR calibrado (Sat=0.65, Val=0.88, Normal=1.45, Bump=0.38)", flush=True)
    return {"updated": True}


def construir_garita_y_paso_airside_ne(bpy: Any) -> dict[str, Any]:
    """Reconstruye fielmente la Casilla Azul BAER de techo blanco plano (SIN cenefa roja!)
    + porche metálico curvo adosado al este según fotos reales 163/164/166 (VID01),
    051 (VID10) y satélite google_z20_grid.png."""
    import bmesh
    from mathutils import Euler, Matrix, Vector

    pulir_asfalto_realista(bpy)
    col = _ensure_collection(bpy, "Realismo_Garita_y_Paso_Airside_NE", clear_existing=True)

    # Ángulo exacto paralelo al portón real GATE_M(-41.0,91.9) -> GATE_E(-33.8,89.7): -16.99°
    gate_ang = math.atan2(89.7 - 91.9, -33.8 - (-41.0))
    origin = Vector((-47.6, 88.6, -0.035))
    mat_base = Matrix.Translation(origin) @ Euler((0.0, 0.0, gate_ang), "XYZ").to_matrix().to_4x4()

    mat_azul_baer = _make_arch_weathered_mat(
        bpy, "Mat_GaritaNE_Azul_BAER", (0.035, 0.125, 0.44, 1.0),
        rough=0.68, noise_scale=2.2, noise_var=0.07, bump_scale=42.0, bump_str=0.36, ao_dist=1.2, ao_fac=0.38, bevel_r=0.02,
    )
    mat_blanco = _make_arch_weathered_mat(
        bpy, "Mat_GaritaNE_Blanco", (0.76, 0.77, 0.76, 1.0),
        rough=0.58, noise_scale=1.8, noise_var=0.06, bump_scale=30.0, bump_str=0.14, ao_dist=1.0, ao_fac=0.32, bevel_r=0.015,
    )
    mat_porche = _make_arch_weathered_mat(
        bpy, "Mat_GaritaNE_Porche_Metal", (0.30, 0.32, 0.35, 1.0),
        rough=0.42, met=0.55, noise_scale=2.6, noise_var=0.08, bump_scale=36.0, bump_str=0.35, ao_dist=0.9, ao_fac=0.34, bevel_r=0.0, corrug_scale=24.0,
    )
    mat_amarillo = bpy.data.materials.get("Amarillo_Brocal_Vial") or _make_pbr_mat(bpy, "Mat_GaritaNE_Amarillo", (0.86, 0.62, 0.03, 1.0), rough=0.52)
    mat_acero = _make_pbr_mat(bpy, "Mat_GaritaNE_Acero_Oscuro", (0.14, 0.15, 0.16, 1.0), rough=0.38, met=0.78, noise_scale=3.0, noise_var=0.08, bump_str=0.08)
    mat_naranja = _make_pbr_mat(bpy, "Mat_GaritaNE_Caja_Control", (0.82, 0.34, 0.08, 1.0), rough=0.48, noise_scale=3.0, noise_var=0.06, bump_str=0.08)
    mat_vidrio_osc = _make_pbr_mat(bpy, "Mat_GaritaNE_Vidrio_Oscuro", (0.04, 0.06, 0.08, 1.0), rough=0.08, met=0.12, bump_str=0.0)
    mat_concreto = bpy.data.materials.get("Ext_Acera_Concreto_Losas") or bpy.data.materials.get("Ext_Concreto_Patio_Terrazas_PBR") or _make_pbr_mat(bpy, "Mat_GaritaNE_Concreto", (0.58, 0.55, 0.50, 1.0), rough=0.80)
    mat_asfalto = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR") or bpy.data.materials.get("M3_Asfalto_Vial_PBR") or mat_concreto
    mat_letrero = _make_casilla_sign_mat(bpy)

    def add_box(name: str, lx: float, ly: float, lz0: float, sx: float, sy: float, sz: float, mat: Any):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= sx; v.co.y *= sy; v.co.z = (v.co.z + 0.5) * sz
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me)
        o.matrix_world = mat_base @ Matrix.Translation(Vector((lx, ly, lz0)))
        o.data.materials.append(mat)
        col.objects.link(o)
        return o

    def add_cyl(name: str, lx: float, ly: float, lz0: float, r1: float, r2: float, h: float, mat: Any, segs: int = 10):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=h)
        for v in bm.verts:
            v.co.z += h * 0.5
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me)
        o.matrix_world = mat_base @ Matrix.Translation(Vector((lx, ly, lz0)))
        o.data.materials.append(mat)
        col.objects.link(o)
        return o

    # 1. CASILLA AZUL BAER DE TECHO BLANCO PLANO (5.8 x 4.0 m, h=2.94 m — SIN cenefa roja!)
    add_box("GaritaNE_Base_Concreto", 0.0, 0.0, -0.06, 6.4, 4.6, 0.20, mat_concreto)
    add_box("GaritaNE_Brocal_Amarillo_S", 0.0, -2.22, -0.06, 6.4, 0.16, 0.21, mat_amarillo)
    add_box("GaritaNE_Brocal_Amarillo_E", 3.12, 0.0, -0.06, 0.16, 4.6, 0.21, mat_amarillo)
    add_box("GaritaNE_Cuerpo_Azul", 0.0, 0.0, 0.14, 5.8, 4.0, 2.51, mat_azul_baer)
    # Zócalo blanco fino + 2 ranuras horizontales de estuco en fachada sur (foto 051!)
    add_box("GaritaNE_Zocalo_Blanco_S", 0.0, -2.01, 0.14, 5.82, 0.04, 0.14, mat_blanco)
    add_box("GaritaNE_Ranura_Estuco_S1", 0.0, -2.015, 0.96, 5.82, 0.025, 0.035, mat_blanco)
    add_box("GaritaNE_Ranura_Estuco_S2", 0.0, -2.015, 2.02, 5.82, 0.025, 0.035, mat_blanco)
    # Losa de techo voladizo blanco plano (0.22 m) + goterón sutil + unidad técnica/AC blanca arriba (foto 166)
    add_box("GaritaNE_Techo_Blanco_Plano", 0.0, 0.0, 2.65, 6.6, 4.8, 0.22, mat_blanco)
    add_box("GaritaNE_Techo_Gotero", 0.0, 0.0, 2.62, 6.64, 4.84, 0.05, mat_porche)
    add_box("GaritaNE_AC_Techo_Cuerpo", -0.70, 0.30, 2.87, 1.15, 0.72, 0.44, mat_blanco)
    add_box("GaritaNE_AC_Techo_Rejilla", -0.70, -0.065, 2.93, 0.85, 0.03, 0.32, mat_acero)

    # Fachada SUR: letrero rectangular blanco enmarcado (UV [0..1]) + ventanita empotrada izquierda
    bm_ls = bmesh.new()
    uv_ls = bm_ls.loops.layers.uv.new("UVMap")
    sw, sh = 1.35 * 0.5, 0.85 * 0.5
    v0 = bm_ls.verts.new((0.55 - sw, -2.025, 1.62 - sh))
    v1 = bm_ls.verts.new((0.55 + sw, -2.025, 1.62 - sh))
    v2 = bm_ls.verts.new((0.55 + sw, -2.025, 1.62 + sh))
    v3 = bm_ls.verts.new((0.55 - sw, -2.025, 1.62 + sh))
    f_ls = bm_ls.faces.new((v0, v1, v2, v3))
    for lp, uv_val in zip(f_ls.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        lp[uv_ls].uv = uv_val
    me_ls = bpy.data.meshes.new("GaritaNE_Letrero_Sur_Mesh")
    bm_ls.to_mesh(me_ls); bm_ls.free()
    o_ls = bpy.data.objects.new("GaritaNE_Letrero_Sur", me_ls)
    o_ls.matrix_world = mat_base
    o_ls.data.materials.append(mat_letrero)
    col.objects.link(o_ls)
    # Pequeña ventana/abertura lateral izquierda en fachada sur
    add_box("GaritaNE_Vent_Sur_Marco", -2.25, -2.01, 1.18, 0.72, 0.05, 0.74, mat_blanco)
    add_box("GaritaNE_Vent_Sur_Vidrio", -2.25, -2.025, 1.24, 0.58, 0.03, 0.62, mat_vidrio_osc)

    # Fachada ESTE (bajo el porche curvo): puerta metálica oscura + ventana de control con reja + caja naranja
    add_box("GaritaNE_Puerta_Este", 2.91, -1.05, 0.14, 0.06, 0.95, 2.05, mat_acero)
    add_box("GaritaNE_Vent_Este_Marco", 2.91, 0.75, 1.08, 0.06, 1.25, 1.05, mat_blanco)
    add_box("GaritaNE_Vent_Este_Vidrio", 2.925, 0.75, 1.14, 0.03, 1.11, 0.93, mat_vidrio_osc)
    for k in range(5):
        ry = 0.28 + k * 0.235
        add_box(f"GaritaNE_Reja_Este_{k}", 2.94, ry, 1.14, 0.025, 0.022, 0.93, mat_acero)
    add_box("GaritaNE_Caja_Control_Naranja", 3.55, 0.60, 0.11, 0.62, 0.82, 0.84, mat_naranja)

    # 2. PORCHE METÁLICO CURVO ADOSADO AL ESTE (local X=[2.90..6.25], Y=[-2.05..2.05], foto 166!)
    add_box("GaritaNE_Porche_Piso", 4.60, 0.0, -0.05, 3.5, 4.4, 0.16, mat_concreto)
    for px in (4.60, 6.15):
        for py in (-1.95, 0.0, 1.95):
            add_cyl(f"GaritaNE_Porche_Poste_{px:.1f}_{py:.1f}", px, py, 0.10, 0.042, 0.042, 2.12, mat_blanco, segs=8)
    for py in (-1.95, 1.95):
        add_box(f"GaritaNE_Porche_Viga_{py:.1f}", 4.55, py, 2.20, 3.35, 0.07, 0.08, mat_blanco)
    # Pequeño cerramiento/barandal bajo en costado SE (sin invadir la vía de concreto en X=-41.0)
    add_box("GaritaNE_Porche_Barandal_S", 5.38, -1.95, 0.88, 1.60, 0.04, 0.04, mat_porche)
    add_box("GaritaNE_Porche_Barandal_E", 6.15, -0.98, 0.88, 0.04, 1.95, 0.04, mat_porche)

    # Cubierta abovedada curva (12 segmentos de arco) + 3 cerchas/arcos metálicos
    bm_rf = bmesh.new()
    bm_tr = bmesh.new()
    n_arc = 12
    x0_p, x1_p = 2.90, 6.25
    y0_p, y1_p = -2.05, 2.05
    z_spr, z_crw = 2.22, 2.62
    for k in range(n_arc):
        f0, f1 = k / n_arc, (k + 1) / n_arc
        ax0 = x0_p + f0 * (x1_p - x0_p)
        ax1 = x0_p + f1 * (x1_p - x0_p)
        az0 = z_spr + (z_crw - z_spr) * (1.0 - ((f0 - 0.5) * 2.0) ** 2)
        az1 = z_spr + (z_crw - z_spr) * (1.0 - ((f1 - 0.5) * 2.0) ** 2)
        vb = [bm_rf.verts.new(p) for p in ((ax0, y0_p, az0), (ax1, y0_p, az1), (ax1, y1_p, az1), (ax0, y1_p, az0))]
        vt = [bm_rf.verts.new(p) for p in ((ax0, y0_p, az0 + 0.035), (ax1, y0_p, az1 + 0.035), (ax1, y1_p, az1 + 0.035), (ax0, y1_p, az0 + 0.035))]
        bm_rf.faces.new((vt[0], vt[1], vt[2], vt[3]))
        bm_rf.faces.new((vb[0], vb[3], vb[2], vb[1]))
        bm_rf.faces.new((vb[0], vb[1], vt[1], vt[0]))
        bm_rf.faces.new((vb[2], vb[3], vt[3], vt[2]))
        for py_a in (-1.95, 0.0, 1.95):
            # Arco de tubo fino bajo la lámina
            p0a = Vector((ax0, py_a, az0 - 0.02))
            p1a = Vector((ax1, py_a, az1 - 0.02))
            dv = p1a - p0a
            if dv.length > 1e-4:
                rot_a = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized()).to_matrix().to_4x4()
                ret = bmesh.ops.create_cone(bm_tr, cap_ends=True, cap_tris=False, segments=6, radius1=0.028, radius2=0.028, depth=dv.length)
                bmesh.ops.transform(bm_tr, matrix=Matrix.Translation((p0a + p1a) * 0.5) @ rot_a, verts=ret["verts"])
    bm_rf.normal_update()
    me_rf = bpy.data.meshes.new("GaritaNE_Porche_Cubierta_Mesh")
    bm_rf.to_mesh(me_rf); bm_rf.free()
    o_rf = bpy.data.objects.new("GaritaNE_Porche_Cubierta", me_rf)
    o_rf.matrix_world = mat_base; o_rf.data.materials.append(mat_porche); col.objects.link(o_rf)
    bm_tr.normal_update()
    me_tr = bpy.data.meshes.new("GaritaNE_Porche_Arcos_Mesh")
    bm_tr.to_mesh(me_tr); bm_tr.free()
    o_tr = bpy.data.objects.new("GaritaNE_Porche_Arcos", me_tr)
    o_tr.matrix_world = mat_base; o_tr.data.materials.append(mat_blanco); col.objects.link(o_tr)

    # 3. Empalme asfáltico trapezoidal exacto (Z=-0.0356, SIN escalón bajo la explanada)
    #    Cierra limpiamente el triángulo entre Asfalto_Explanada_Frontal_Este y la cerca/portón
    bm_ap = bmesh.new()
    ap_pts = [
        (-56.5, 78.0),
        (-12.5, 74.0),
        (-12.5, 83.2),
        (-33.8, 89.7),
        (-41.0, 91.9),
        (-50.1, 90.4),
        (-56.5, 92.1),
    ]
    v_bot = [bm_ap.verts.new((x, y, -0.11)) for x, y in ap_pts]
    v_top = [bm_ap.verts.new((x, y, -0.0356)) for x, y in ap_pts]
    bm_ap.faces.new(v_top)
    n_ap = len(ap_pts)
    for i in range(n_ap):
        j = (i + 1) % n_ap
        bm_ap.faces.new((v_bot[i], v_bot[j], v_top[j], v_top[i]))
    bm_ap.normal_update()
    me_ap = bpy.data.meshes.new("GaritaNE_Empalme_Asfalto_Norte_Mesh")
    bm_ap.to_mesh(me_ap); bm_ap.free()
    o_ap = bpy.data.objects.new("GaritaNE_Empalme_Asfalto_Norte", me_ap)
    o_ap.data.materials.append(mat_asfalto)
    col.objects.link(o_ap)

    # 4. Detalles reales del patio oeste (foto 166 y 051): 1 sedán plata real estacionado detrás de la cerca
    #    en (-59.5, 76.0) + pequeños arbustos verdes en el borde sur de la cerca oeste (X=-56..-50, Y=51..60)
    tpl_car = (
        bpy.data.collections.get("_Tpl_sedan_plata")
        or bpy.data.collections.get("_Tpl_M3_auto_plata")
        or bpy.data.collections.get("_Tpl_M3_suv_blanco")
    )
    props_added = 0
    if tpl_car is not None:
        inst = bpy.data.objects.new("GaritaNE_PatioOeste_Vehiculo_Gris", None)
        inst.instance_type = "COLLECTION"
        inst.instance_collection = tpl_car
        inst.location = Vector((-59.5, 76.0, -0.02))
        inst.rotation_euler = Euler((0.0, 0.0, math.radians(-12.0)), "XYZ")
        col.objects.link(inst)
        props_added += 1

    # Corregir separación real de Estac_Vehiculo_40..43 (borde oeste parking Bismarckia, coords locales de root!)
    o40 = bpy.data.objects.get("Estac_Vehiculo_40_Sedan_Plata")
    o41 = bpy.data.objects.get("Estac_Vehiculo_41_SUV_Blanco")
    o42 = bpy.data.objects.get("Estac_Vehiculo_42_SUV_Blanco")
    o43 = bpy.data.objects.get("Estac_Vehiculo_43_SUV_GrisOscuro")
    if o40 is not None:
        o40.location = Vector((43.8, -2.0, -0.15))
    if o41 is not None:
        o41.location = Vector((50.2, -3.7, -0.14))
    if o42 is not None:
        o42.hide_viewport = True
        o42.hide_render = True
    if o43 is not None:
        o43.location = Vector((56.6, -5.4, -0.14))
        tpl_alt = bpy.data.collections.get("_Tpl_M3_auto_plata")
        if tpl_alt is not None:
            o43.instance_collection = tpl_alt

    tpl_shrub = bpy.data.collections.get("_Tpl_shrub_bush") or bpy.data.collections.get("_Tpl_INTB_PH_Shrub_A")
    if tpl_shrub is not None:
        for idx, (sx, sy, sc) in enumerate((
            (-55.2, 52.0, 0.72), (-54.8, 54.4, 0.65), (-55.0, 56.8, 0.78),
            (-54.6, 59.1, 0.68), (-51.8, 51.4, 0.62),
        )):
            inst_s = bpy.data.objects.new(f"GaritaNE_Arbusto_CercaOeste_{idx+1:02d}", None)
            inst_s.instance_type = "COLLECTION"
            inst_s.instance_collection = tpl_shrub
            inst_s.location = Vector((sx, sy, -0.03))
            inst_s.rotation_euler = Euler((0.0, 0.0, math.radians(idx * 67.0)), "XYZ")
            inst_s.scale = Vector((sc, sc, sc * 0.85))
            col.objects.link(inst_s)
            props_added += 1

    print(f"[garita_ne] Casilla azul BAER techo blanco plano + porche curvo OK | objs={len(col.objects)} | props={props_added}", flush=True)
    return {"objects": len(col.objects), "props": props_added}


# ==============================================================================
# DRIVER BLENDER
# ==============================================================================
def aplicar_todo(bpy: Any, ph_root: Path) -> dict[str, Any]:
    st_m = reconstruir_terreno_pantanoso_fiel(bpy, ph_root)
    st_p = aplicar_losas_hangares_y_contraste_rodaje(bpy, ph_root)
    st_g = construir_garita_y_paso_airside_ne(bpy)
    return {"marsh_v2": st_m, "hangares_pcc": st_p, "garita_ne": st_g}


def run_in_blender(blend_path: Path, ph_root: Path) -> int:
    import bpy

    t0 = time.time()
    print(f"[v7] Abriendo {blend_path} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    mb_before = blend_path.stat().st_size / (1024 * 1024)

    stats = aplicar_todo(bpy, ph_root)

    bpy.ops.file.pack_all()
    unpacked = [i.name for i in bpy.data.images if i.source == "FILE" and i.packed_file is None]
    webp = [i.name for i in bpy.data.images if ".webp" in (i.filepath or "").lower() or ".webp" in i.name.lower()]

    tmp_fd, tmp_name = tempfile.mkstemp(prefix="realismo_v7_", suffix=".blend")
    os.close(tmp_fd)
    try:
        bpy.ops.wm.save_as_mainfile(filepath=tmp_name, compress=True)
        shutil.copy2(tmp_name, str(blend_path))
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

    mb_after = blend_path.stat().st_size / (1024 * 1024)
    print(
        f"[v7] LISTO | {mb_before:.1f} -> {mb_after:.1f} MB | "
        f"unpacked={len(unpacked)} | webp={len(webp)} | {time.time() - t0:.1f}s | {stats}",
        flush=True,
    )
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=str(MASTER_REALISMO))
    ap.add_argument("--ph-root", default=str(PH_ROOT))
    ap.add_argument("--blender", default=str(DEFAULT_BLENDER))
    ap.add_argument("--in-blender", action="store_true")
    args = ap.parse_args(argv)

    if args.in_blender:
        return run_in_blender(Path(args.blend), Path(args.ph_root))

    cmd = [
        args.blender, "--background", "--factory-startup",
        "--python", str(Path(__file__).resolve()), "--",
        "--in-blender", "--blend", args.blend, "--ph-root", args.ph_root,
    ]
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
