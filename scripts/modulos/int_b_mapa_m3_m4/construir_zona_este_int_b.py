"""
scripts/modulos/int_b_mapa_m3_m4/construir_zona_este_int_b.py

Elevación 3D fiel a satélite y fotos reales de Google Maps de todo el corredor
industrial este de Av. Aeropuerto (`X[362, 624], Y[-20, 412]`):
- Zona 4 (`Y[262, 412]`): Patio masivo de contenedores BlenderKit (~98-112 uds
  40ft/20ft apilados, pila roja/Maersk al este, bloques blancos/crema al oeste)
  + patio `Inversiones 4am` (`X[496, 580]`) con camiones/remolques reales.
- Zona 3 (`Y[212, 262]`): Predio cercado `Drapcom Barcelona` con 3 galponcitos
  corrugados, 15 contenedores 20ft BlenderKit, camiones e IBC totes.
- Zona 2 (`Y[118, 212]`): Anexo sur de Drapcom + 2 garitas modernas BlenderKit.
- Zona 1 (`Y[-20, 118]`): Recreación fiel de **Aerocentro Condominio Empresarial**
  (bahías de **FAHD** y **Cendy Barcelona**): fachada de 2 niveles con panel
  metálico azul-plata acanalado, pilastras blancas, ventanales verticales,
  marquesinas/oficinas blancas voladas con vidrio, portones enrollables,
  techos multi-agua metálicos claros, patio trasero de servicio con pérgola
  metálica abierta, fila gemela sur con 6 camiones, garita de acceso con letrero
  `"AEROCENTRO CENTRO EMPRESARIAL"` y avenida arbolada central (`Y=50`).

Compatible estrictamente con Blender 3.6.23 LTS:
- `n.type == 'BSDF_PRINCIPLED'`, `sRGB` en color/letrero, `Non-Color` en R/M/N.
- Coordenadas de mundo `NewGeometry.Position` (sin estiramiento anisotrópico).
- Instancing por colección / mesh compartido (`slot.link = 'OBJECT'`) -> ~0 RAM extra.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

from _common import PROJECT_ROOT, get_bsdf

TEX_INTB = PROJECT_ROOT / "escenas" / "assets" / "textures" / "int_b_m3_m4"
Z_GROUND = -0.092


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


def _make_world_pbr(
    name: str,
    asset_id: str,
    scale: float,
    tint_rgb: tuple[float, float, float],
    tint_fac: float = 0.55,
    rough_bias: tuple[float, float] = (0.40, 0.72),
    metallic: float = 0.0,
    normal_strength: float = 0.90,
    rot_z_deg: float = 0.0,
) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    files = _acg_files(asset_id)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    out_n.location = (640, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (320, 0)
    bsdf.inputs["Metallic"].default_value = metallic
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-820, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-620, 0)
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    if abs(rot_z_deg) > 1e-3:
        mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_z_deg))
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    img_c = nt.nodes.new("ShaderNodeTexImage")
    img_c.location = (-360, 240)
    img_c.image = _load_img(files["color"], "sRGB")
    img_c.projection = "BOX"
    img_c.projection_blend = 0.25
    nt.links.new(mp.outputs["Vector"], img_c.inputs["Vector"])

    mix_t = nt.nodes.new("ShaderNodeMixRGB")
    mix_t.location = (-40, 240)
    mix_t.blend_type = "MIX"
    mix_t.inputs["Fac"].default_value = tint_fac
    mix_t.inputs["Color2"].default_value = (*tint_rgb, 1.0)
    nt.links.new(img_c.outputs["Color"], mix_t.inputs["Color1"])
    nt.links.new(mix_t.outputs["Color"], bsdf.inputs["Base Color"])

    if "rough" in files:
        img_r = nt.nodes.new("ShaderNodeTexImage")
        img_r.location = (-360, -40)
        img_r.image = _load_img(files["rough"], "Non-Color")
        img_r.projection = "BOX"
        img_r.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], img_r.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-40, -40)
        mr.clamp = True
        mr.inputs["To Min"].default_value = rough_bias[0]
        mr.inputs["To Max"].default_value = rough_bias[1]
        nt.links.new(img_r.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    if "normal" in files:
        img_n = nt.nodes.new("ShaderNodeTexImage")
        img_n.location = (-360, -320)
        img_n.image = _load_img(files["normal"], "Non-Color")
        img_n.projection = "BOX"
        img_n.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], img_n.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-40, -320)
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(img_n.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _make_simple_mat(
    name: str,
    rgba: tuple[float, float, float, float],
    roughness: float = 0.45,
    metallic: float = 0.0,
    specular: float = 0.5,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = get_bsdf(mat)
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if "Specular" in bsdf.inputs:
            bsdf.inputs["Specular"].default_value = specular
    return mat


def _make_sign_mat(name: str, img_path: Path) -> bpy.types.Material:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.34
    bsdf.inputs["Metallic"].default_value = 0.12
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = _load_img(img_path, "sRGB")
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])
    return mat


def _spawn(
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


def _new_box(
    name: str,
    col: bpy.types.Collection,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    mat: bpy.types.Material,
    rot_z_deg: float = 0.0,
) -> bpy.types.Object:
    """Crea una caja cuya base está en center[2] (z_min = center[2], z_max = center[2] + size[2])."""
    bm = bmesh.new()
    sx, sy, sz = size
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z = (v.co.z + 0.5) * sz
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.location = Vector(center)
    obj.rotation_euler = Euler((0.0, 0.0, math.radians(rot_z_deg)), "XYZ")
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _new_gable_roof(
    name: str,
    col: bpy.types.Collection,
    center: tuple[float, float, float],
    length_x: float,
    width_y: float,
    base_z: float,
    ridge_h: float,
    mat: bpy.types.Material,
    rot_z_deg: float = 0.0,
    ridge_along_x: bool = True,
) -> bpy.types.Object:
    """Techo metálico a dos aguas con base sólida de 0.14 m."""
    hx, hy = length_x * 0.5, width_y * 0.5
    thick = 0.14
    bm = bmesh.new()
    if ridge_along_x:
        pts_bot = [(-hx, -hy, 0.0), (hx, -hy, 0.0), (hx, 0.0, ridge_h), (-hx, 0.0, ridge_h), (hx, hy, 0.0), (-hx, hy, 0.0)]
    else:
        pts_bot = [(-hx, -hy, 0.0), (0.0, -hy, ridge_h), (hx, -hy, 0.0), (hx, hy, 0.0), (0.0, hy, ridge_h), (-hx, hy, 0.0)]
    vb = [bm.verts.new(p) for p in pts_bot]
    vt = [bm.verts.new((p[0], p[1], p[2] + thick)) for p in pts_bot]
    if ridge_along_x:
        quads = [
            (0, 1, 2, 3), (3, 2, 4, 5),
        ]
        # Top
        for a, b, c, d in quads:
            bm.faces.new([vt[a], vt[b], vt[c], vt[d]])
            bm.faces.new([vb[d], vb[c], vb[b], vb[a]])
        # Edges
        perim = [0, 1, 2, 4, 5, 3]
    else:
        quads = [
            (0, 1, 4, 5), (1, 2, 3, 4),
        ]
        for a, b, c, d in quads:
            bm.faces.new([vt[a], vt[b], vt[c], vt[d]])
            bm.faces.new([vb[d], vb[c], vb[b], vb[a]])
        perim = [0, 1, 2, 3, 4, 5]
    n = len(perim)
    for i in range(n):
        a, b = perim[i], perim[(i + 1) % n]
        bm.faces.new([vb[a], vb[b], vt[b], vt[a]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.location = Vector((center[0], center[1], base_z))
    obj.rotation_euler = Euler((0.0, 0.0, math.radians(rot_z_deg)), "XYZ")
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _new_wall_segment(
    name: str,
    col: bpy.types.Collection,
    ax: float,
    ay: float,
    bx: float,
    by: float,
    height: float,
    thick: float,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    dx, dy = bx - ax, by - ay
    ln = math.hypot(dx, dy)
    ang = math.degrees(math.atan2(dy, dx))
    return _new_box(name, col, (0.5 * (ax + bx), 0.5 * (ay + by), Z_GROUND), (ln, thick, height), mat, rot_z_deg=ang)


def _new_sign_plane(
    name: str,
    col: bpy.types.Collection,
    loc: tuple[float, float, float],
    width: float,
    height: float,
    rot_z_deg: float,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    hw, hh = width * 0.5, height * 0.5
    v0 = bm.verts.new((-hw, 0.0, -hh))
    v1 = bm.verts.new((hw, 0.0, -hh))
    v2 = bm.verts.new((hw, 0.0, hh))
    v3 = bm.verts.new((-hw, 0.0, hh))
    f = bm.faces.new([v0, v1, v2, v3])
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler((0.0, 0.0, math.radians(rot_z_deg)), "XYZ")
    obj.data.materials.append(mat)
    col.objects.link(obj)
    return obj


def _make_tinted_container_tpl(
    src_tpl: bpy.types.Collection,
    new_name: str,
    tinted_mat: bpy.types.Material,
) -> bpy.types.Collection:
    """Clona objetos compartiendo mesh datablock y aplica color vía slot.link = 'OBJECT' (0 RAM extra)."""
    old = bpy.data.collections.get(new_name)
    if old is not None:
        bpy.data.collections.remove(old, do_unlink=True)
    col = bpy.data.collections.new(new_name)
    obj_map: dict[bpy.types.Object, bpy.types.Object] = {}
    for so in src_tpl.objects:
        no = so.copy()
        no.data = so.data  # Mesh compartido (instancing real)
        col.objects.link(no)
        obj_map[so] = no
    for so, no in obj_map.items():
        if so.parent is not None and so.parent in obj_map:
            no.parent = obj_map[so.parent]
        if no.type == "MESH":
            for ms in no.material_slots:
                mn = (ms.material.name if ms.material else "").lower()
                if any(k in mn for k in ("black", "rubber", "gasket", "lock", "hinge", "dark", "steel_bar")):
                    continue
                ms.link = "OBJECT"
                ms.material = tinted_mat
    col.use_fake_user = False
    return col


def _cont_scale_and_offset(dim: tuple[float, float, float], target_w: float, target_l: float, target_h: float) -> tuple[tuple[float, float, float], float]:
    """Devuelve (scale_xyz, rot_offset_deg) asegurando que el eje largo quede alineado con Y."""
    dx, dy, dz = max(dim[0], 1e-3), max(dim[1], 1e-3), max(dim[2], 1e-3)
    if dx > dy:
        # El modelo vino largo en X -> rotar 90° para que largo quede en Y
        return ((target_l / dx, target_w / dy, target_h / dz), 90.0)
    return ((target_w / dx, target_l / dy, target_h / dz), 0.0)


def _find_tree_templates(fallback_col: bpy.types.Collection) -> list[bpy.types.Collection]:
    """Reutiliza plantillas de árboles existentes de M3/M4 sin duplicar RAM."""
    cands: list[bpy.types.Collection] = []
    for kw in ("_Tpl_shade_tree", "_Tpl_palm", "_Tpl_M4_tree", "_Tpl_M4_areca", "_Tpl_M4_livistona"):
        for c in bpy.data.collections:
            if kw.lower() in c.name.lower() and c not in cands and len(c.all_objects) > 0:
                cands.append(c)
    if not cands:
        cands.append(fallback_col)
    return cands


def _build_galponcito(
    prefix: str,
    col: bpy.types.Collection,
    cx: float,
    cy: float,
    lx: float,
    wy: float,
    wall_h: float,
    rot_deg: float,
    mats: dict[str, bpy.types.Material],
    tpl_vent: bpy.types.Collection,
) -> None:
    _new_box(f"{prefix}_Cuerpo", col, (cx, cy, Z_GROUND), (lx, wy, wall_h), mats["wall"], rot_deg)
    _new_box(f"{prefix}_Zocalo", col, (cx, cy, Z_GROUND), (lx + 0.14, wy + 0.14, 0.72), mats["plinth"], rot_deg)
    _new_gable_roof(f"{prefix}_Techo", col, (cx, cy, 0.0), lx + 0.7, wy + 0.7, Z_GROUND + wall_h, 0.85, mats["roof"], rot_deg, ridge_along_x=True)

    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def _wpt(u: float, v: float) -> tuple[float, float]:
        return (cx + u * ca - v * sa, cy + u * sa + v * ca)

    # Portones enrollables en cara norte (+v) y fachada este/oeste
    n_doors = 2 if lx >= 22.0 else 1
    for i in range(n_doors):
        u = -lx * 0.22 + (lx * 0.44 * i / max(1, n_doors - 1)) if n_doors > 1 else 0.0
        dx, dy = _wpt(u, wy * 0.5 + 0.08)
        _new_box(f"{prefix}_Porton_N{i+1}", col, (dx, dy, Z_GROUND + 0.04), (3.8, 0.18, min(3.4, wall_h - 0.8)), mats["door"], rot_deg)
    # 2 extractores en techo
    for k, u in enumerate((-lx * 0.25, lx * 0.25), start=1):
        vx, vy = _wpt(u, 0.0)
        _spawn(f"{prefix}_Vent_{k}", tpl_vent, col, (vx, vy, Z_GROUND + wall_h + 0.90), rot_deg, (1.15, 1.15, 1.15))


def _build_aerocentro_wing(
    prefix: str,
    col: bpy.types.Collection,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    height: float,
    front_side: str,  # "S" (frente al bulevar) o "N" (fila sur mirando al norte)
    n_bays: int,
    mats: dict[str, bpy.types.Material],
    tpl_ac: bpy.types.Collection,
    tpl_vent: bpy.types.Collection,
    build_shell: bool = True,
    roof_base_z: float | None = None,
    add_west_flank: bool = False,
) -> None:
    """
    Construye un bloque modular fiel a las fotos reales de **Aerocentro Condominio Empresarial**:
    - Nivel superior: lámina metálica acanalada gris-azulada con ventanas verticales en marco blanco.
    - Nivel inferior: pilastras de concreto blanco + marquesinas/oficinas cúbicas blancas voladas
      con ventanales de vidrio + portones enrollables metálicos por bahía.
    - Techo: naves multi-agua paralelas N-S en lámina clara corrugada + HVAC/extractores.
    """
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    lx, wy = x1 - x0, y1 - y0
    bay_w = lx / float(n_bays)
    rbase = Z_GROUND + height if roof_base_z is None else roof_base_z

    if build_shell:
        _new_box(f"{prefix}_Cuerpo", col, (cx, cy, Z_GROUND), (lx, wy, height), mats["aero_blue"], 0.0)
        _new_box(f"{prefix}_Zocalo", col, (cx, cy, Z_GROUND), (lx + 0.16, wy + 0.16, 0.75), mats["plinth"], 0.0)
        # Borde de pretil blanco continuo
        for sname, sx, sy, sw, sd in (
            ("N", cx, y1 - 0.25, lx + 0.3, 0.5),
            ("S", cx, y0 + 0.25, lx + 0.3, 0.5),
            ("O", x0 + 0.25, cy, 0.5, wy),
            ("E", x1 - 0.25, cy, 0.5, wy),
        ):
            _new_box(f"{prefix}_Pretil_{sname}", col, (sx, sy, Z_GROUND + height), (sw, sd, 0.65), mats["aero_white"], 0.0)

    # Naves multi-agua N-S visibles desde satélite (plan_east_south.png)
    for b in range(n_bays):
        bx0 = x0 + b * bay_w
        bcx = bx0 + bay_w * 0.5
        _new_gable_roof(
            f"{prefix}_Nave_{b+1:02d}", col, (bcx, cy, 0.0),
            bay_w - 0.15, wy - 0.9, rbase, 0.85,
            mats["aero_roof"], 0.0, ridge_along_x=False,
        )
        # 2 equipos azotea por bahía sobre la cumbrera
        _spawn(f"{prefix}_HVAC_{b+1:02d}", tpl_ac, col, (bcx, cy - wy * 0.18, rbase + 0.92), 0.0 if front_side == "S" else 180.0, (2.1, 2.1, 2.1))
        _spawn(f"{prefix}_Vent_{b+1:02d}", tpl_vent, col, (bcx, cy + wy * 0.22, rbase + 0.92), 18.0 * b, (1.4, 1.4, 1.4))

    # Fachada frontal modular Aerocentro (marquesina blanca volada + vidrio + portón + ventana alta)
    fy = y0 if front_side == "S" else y1
    by = y1 if front_side == "S" else y0
    out_sign = -1.0 if front_side == "S" else 1.0
    clad_bot = Z_GROUND + 4.8
    clad_h = max(3.6, (rbase + 0.05) - clad_bot)
    pil_h = max(height + 0.60, (rbase + 0.72) - Z_GROUND)

    for b in range(n_bays + 1):
        px = x0 + b * bay_w
        _new_box(f"{prefix}_Pilastra_{b+1:02d}", col, (px, fy + out_sign * 0.22, Z_GROUND), (0.85, 0.55, pil_h), mats["aero_white"], 0.0)

    # Banda superior gris-azulada hasta la base real del techo (cierra la sombra oscura)
    _new_box(f"{prefix}_Cladding_Sup", col, (cx, fy + out_sign * 0.18, clad_bot), (lx, 0.28, clad_h), mats["aero_blue"], 0.0)
    # Franja inferior de concreto blanco
    _new_box(f"{prefix}_Muro_Inf", col, (cx, fy + out_sign * 0.14, Z_GROUND + 0.7), (lx, 0.24, 4.1), mats["aero_white"], 0.0)

    # Pretiles blancos continuos en frente y respaldo incluso cuando build_shell=False (tapa triángulos de cumbrera)
    _new_box(f"{prefix}_PretilCont_Front", col, (cx, fy + out_sign * 0.20, rbase - 0.02), (lx + 0.5, 0.58, 0.82), mats["aero_white"], 0.0)
    _new_box(f"{prefix}_PretilCont_Back", col, (cx, by - out_sign * 0.20, rbase - 0.02), (lx + 0.5, 0.58, 0.82), mats["aero_white"], 0.0)

    for b in range(n_bays):
        bx0 = x0 + b * bay_w
        # Oficina/marquesina blanca volada (lado izquierdo de la bahía)
        can_x = bx0 + bay_w * 0.30
        can_w = min(8.2, bay_w * 0.42)
        _new_box(f"{prefix}_Marq_Techo_{b+1:02d}", col, (can_x, fy + out_sign * 0.95, Z_GROUND + 4.15), (can_w, 1.9, 0.55), mats["aero_white"], 0.0)
        _new_box(f"{prefix}_Marq_LatL_{b+1:02d}", col, (can_x - can_w * 0.5 + 0.2, fy + out_sign * 0.90, Z_GROUND), (0.4, 1.75, 4.2), mats["aero_white"], 0.0)
        _new_box(f"{prefix}_Marq_LatR_{b+1:02d}", col, (can_x + can_w * 0.5 - 0.2, fy + out_sign * 0.90, Z_GROUND), (0.4, 1.75, 4.2), mats["aero_white"], 0.0)
        _new_box(f"{prefix}_Marq_Vidrio_{b+1:02d}", col, (can_x, fy + out_sign * 0.45, Z_GROUND + 0.45), (can_w - 0.9, 0.16, 3.6), mats["glass"], 0.0)
        # Portón enrollable metálico (lado derecho de la bahía)
        door_x = bx0 + bay_w * 0.74
        _new_box(f"{prefix}_Porton_{b+1:02d}", col, (door_x, fy + out_sign * 0.28, Z_GROUND + 0.04), (min(5.2, bay_w * 0.32), 0.22, 4.1), mats["door"], 0.0)
        # 2 ventanas verticales estrechas en marco blanco en piso superior
        for wi, u_fac in enumerate((0.28, 0.66), start=1):
            wx = bx0 + bay_w * u_fac
            _new_box(f"{prefix}_VentMarco_{b+1:02d}_{wi}", col, (wx, fy + out_sign * 0.34, Z_GROUND + 5.75), (1.35, 0.20, 2.7), mats["aero_white"], 0.0)
            _new_box(f"{prefix}_VentVid_{b+1:02d}_{wi}", col, (wx, fy + out_sign * 0.38, Z_GROUND + 5.95), (1.02, 0.16, 2.3), mats["glass"], 0.0)

    if add_west_flank:
        # Acabado lateral oeste mirando hacia Av. Aeropuerto (X = x0)
        _new_box(f"{prefix}_FlancoO_Sup", col, (x0 - 0.16, cy, clad_bot), (0.28, wy, clad_h), mats["aero_blue"], 0.0)
        _new_box(f"{prefix}_FlancoO_Inf", col, (x0 - 0.12, cy, Z_GROUND + 0.7), (0.24, wy, 4.1), mats["aero_white"], 0.0)
        _new_box(f"{prefix}_PretilCont_Oeste", col, (x0 - 0.14, cy, rbase - 0.02), (0.58, wy + 0.5, 0.82), mats["aero_white"], 0.0)
        for wy_i in range(4):
            w_y = y0 + (wy * (wy_i + 0.5) / 4.0)
            _new_box(f"{prefix}_FlancoO_Marq_{wy_i+1}", col, (x0 - 0.34, w_y, Z_GROUND + 5.8), (0.20, 1.35, 2.6), mats["aero_white"], 0.0)
            _new_box(f"{prefix}_FlancoO_Vid_{wy_i+1}", col, (x0 - 0.38, w_y, Z_GROUND + 6.0), (0.16, 1.02, 2.2), mats["glass"], 0.0)


def build_east_industrial_zone(
    real_col: bpy.types.Collection,
    tpls: dict[str, bpy.types.Collection],
    dims: dict[str, tuple[float, float, float]],
) -> dict[str, Any]:
    mats = {
        "roof": bpy.data.materials.get("Mat_INTB_Galpon_Techo_Corrugado_2K")
            or _make_world_pbr("Mat_INTB_Galpon_Techo_Corrugado_2K", "CorrugatedSteel007A", 0.32, (0.86, 0.88, 0.90), 0.32, (0.35, 0.58), 0.45, 1.15),
        "wall": bpy.data.materials.get("Mat_INTB_Galpon_Muro_Concreto_2K")
            or _make_world_pbr("Mat_INTB_Galpon_Muro_Concreto_2K", "Concrete034", 0.20, (0.82, 0.80, 0.76), 0.45, (0.74, 0.92), 0.0, 0.80),
        "door": bpy.data.materials.get("Mat_INTB_Galpon_Porton_Metal_2K")
            or _make_world_pbr("Mat_INTB_Galpon_Porton_Metal_2K", "CorrugatedSteel005", 0.35, (0.32, 0.35, 0.39), 0.55, (0.32, 0.56), 0.72, 0.95),
        "aero_roof": _make_world_pbr("Mat_INTB_Aerocentro_Techo_2K", "CorrugatedSteel007A", 0.38, (0.90, 0.92, 0.94), 0.52, (0.34, 0.56), 0.38, 1.20),
        "aero_blue": _make_world_pbr("Mat_INTB_Aerocentro_Cladding_Azul", "CorrugatedSteel005", 0.45, (0.58, 0.65, 0.72), 0.55, (0.32, 0.52), 0.52, 1.05),
        "aero_white": _make_world_pbr("Mat_INTB_Aerocentro_Blanco", "Concrete034", 0.22, (0.93, 0.93, 0.91), 0.62, (0.68, 0.86), 0.0, 0.65),
        "stone_beige": _make_world_pbr("Mat_INTB_Aerocentro_Piedra_Beige", "Concrete034", 0.32, (0.82, 0.76, 0.66), 0.58, (0.74, 0.90), 0.0, 0.95),
        "glass": _make_simple_mat("Mat_INTB_Aerocentro_Vidrio", (0.06, 0.11, 0.16, 1.0), roughness=0.08, metallic=0.15, specular=0.75),
        "steel": _make_simple_mat("Mat_INTB_Acero_Estructura", (0.18, 0.20, 0.22, 1.0), roughness=0.42, metallic=0.80),
        "plinth": _make_simple_mat("Mat_INTB_Zocalo_Oscuro", (0.18, 0.19, 0.20, 1.0), roughness=0.85, metallic=0.0),
    }

    mat_gravel_yard = _make_world_pbr("Mat_INTB_Patio_Grava_2K", "Ground037", 0.30, (0.68, 0.58, 0.44), 0.40, (0.86, 0.98), 0.0, 1.45)
    # Variación macro en grava industrial para evitar aspecto uniforme desde altura
    _gnt = mat_gravel_yard.node_tree
    _gbsdf = get_bsdf(mat_gravel_yard)
    if _gbsdf is not None and _gnt.nodes.get("INTB_Gravel_MacroMix") is None and _gbsdf.inputs["Base Color"].links:
        _src = _gbsdf.inputs["Base Color"].links[0].from_socket
        _gnt.links.remove(_gbsdf.inputs["Base Color"].links[0])
        _gg = _gnt.nodes.new("ShaderNodeNewGeometry")
        _gn = _gnt.nodes.new("ShaderNodeTexNoise")
        _gn.inputs["Scale"].default_value = 0.05
        _gn.inputs["Detail"].default_value = 6.0
        _gn.inputs["Roughness"].default_value = 0.65
        _gnt.links.new(_gg.outputs["Position"], _gn.inputs["Vector"])
        _gcr = _gnt.nodes.new("ShaderNodeValToRGB")
        _gcr.color_ramp.elements[0].position = 0.28
        _gcr.color_ramp.elements[0].color = (0.70, 0.67, 0.62, 1.0)
        _gcr.color_ramp.elements[1].position = 0.72
        _gcr.color_ramp.elements[1].color = (1.05, 1.03, 0.98, 1.0)
        _gnt.links.new(_gn.outputs["Fac"], _gcr.inputs["Fac"])
        _gmx = _gnt.nodes.new("ShaderNodeMixRGB")
        _gmx.name = "INTB_Gravel_MacroMix"
        _gmx.blend_type = "MULTIPLY"
        _gmx.inputs["Fac"].default_value = 0.45
        _gnt.links.new(_src, _gmx.inputs["Color1"])
        _gnt.links.new(_gcr.outputs["Color"], _gmx.inputs["Color2"])
        _gnt.links.new(_gmx.outputs["Color"], _gbsdf.inputs["Base Color"])
    mat_aero_boul = _make_world_pbr("Mat_INTB_Aero_Bulevar_2K", "Concrete034", 0.28, (0.56, 0.54, 0.50), 0.25, (0.76, 0.92), 0.0, 0.90)
    mat_emissive_led = bpy.data.materials.get("Mat_INTB_LED_Patio") or bpy.data.materials.new("Mat_INTB_LED_Patio")
    mat_emissive_led.use_nodes = True
    _lbsdf = get_bsdf(mat_emissive_led)
    if _lbsdf is not None:
        _lbsdf.inputs["Base Color"].default_value = (1.0, 0.96, 0.86, 1.0)
        if "Emission" in _lbsdf.inputs:
            _lbsdf.inputs["Emission"].default_value = (1.0, 0.94, 0.80, 1.0)
        if "Emission Strength" in _lbsdf.inputs:
            _lbsdf.inputs["Emission Strength"].default_value = 3.5

    # Materiales tintados para plantillas extra de contenedores BlenderKit (0 RAM extra de malla)
    mat_c_red = _make_world_pbr("Mat_INTB_Cont_Red_2K", "CorrugatedSteel005", 0.55, (0.58, 0.20, 0.14), 0.72, (0.45, 0.72), 0.35, 1.0)
    mat_c_white = _make_world_pbr("Mat_INTB_Cont_White_2K", "CorrugatedSteel005", 0.55, (0.80, 0.79, 0.75), 0.65, (0.48, 0.74), 0.20, 0.95)
    mat_c_beige = _make_world_pbr("Mat_INTB_Cont_Beige_2K", "CorrugatedSteel005", 0.55, (0.76, 0.72, 0.62), 0.66, (0.54, 0.80), 0.18, 1.0)
    mat_c_blue = _make_world_pbr("Mat_INTB_Cont_Blue_2K", "CorrugatedSteel005", 0.55, (0.14, 0.25, 0.42), 0.72, (0.42, 0.68), 0.42, 1.0)
    mat_c_green = _make_world_pbr("Mat_INTB_Cont_Green_2K", "CorrugatedSteel005", 0.55, (0.14, 0.28, 0.20), 0.68, (0.52, 0.82), 0.28, 1.05)
    mat_c_slate = _make_world_pbr("Mat_INTB_Cont_Slate_2K", "CorrugatedSteel005", 0.55, (0.24, 0.27, 0.30), 0.70, (0.50, 0.80), 0.32, 1.05)
    mat_c_rust = _make_world_pbr("Mat_INTB_Cont_Rust_2K", "CorrugatedSteel005", 0.55, (0.46, 0.22, 0.13), 0.76, (0.64, 0.92), 0.22, 1.15)

    c40_src = tpls["cont_40ft"]
    tpls["c40_red"] = _make_tinted_container_tpl(c40_src, "_Tpl_INTB_BK_Cont40_Red", mat_c_red)
    tpls["c40_white"] = _make_tinted_container_tpl(c40_src, "_Tpl_INTB_BK_Cont40_White", mat_c_white)
    tpls["c40_beige"] = _make_tinted_container_tpl(c40_src, "_Tpl_INTB_BK_Cont40_Beige", mat_c_beige)
    tpls["c40_blue"] = _make_tinted_container_tpl(c40_src, "_Tpl_INTB_BK_Cont40_Blue", mat_c_blue)
    tpls["c40_green"] = _make_tinted_container_tpl(c40_src, "_Tpl_INTB_BK_Cont40_Green", mat_c_green)
    tpls["c40_slate"] = _make_tinted_container_tpl(c40_src, "_Tpl_INTB_BK_Cont40_Slate", mat_c_slate)
    tpls["c20_rust"] = _make_tinted_container_tpl(c40_src, "_Tpl_INTB_BK_Cont20_Rust", mat_c_rust)
    # Reutilizar malla limpia de 40ft (1 mesh, 3 imgs) escalada a 6.06m evita 318 texturas únicas de bk_container_20ft
    tpls["c20_white"] = tpls["c40_white"]
    tpls["c20_beige"] = tpls["c40_beige"]
    tpls["c20_red"] = tpls["c40_red"]

    for kk in ("c40_red", "c40_white", "c40_beige", "c40_blue", "c40_green", "c40_slate", "c20_rust", "c20_white", "c20_beige", "c20_red"):
        dims[kk] = dims["cont_40ft"]

    Z_YARD = -0.076

    def _new_poly_slab(name: str, pts_xy: list[tuple[float, float]], z_bot: float, z_top: float, mat: bpy.types.Material) -> bpy.types.Object:
        bm = bmesh.new()
        vb = [bm.verts.new((x, y, z_bot)) for x, y in pts_xy]
        vt = [bm.verts.new((x, y, z_top)) for x, y in pts_xy]
        bm.faces.new(vt)
        bm.faces.new(list(reversed(vb)))
        n = len(pts_xy)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new([vb[i], vb[j], vt[j], vt[i]])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        ob.data.materials.append(mat)
        real_col.objects.link(ob)
        return ob

    # Patios de grava/tierra compactada PBR 2K bajo Zonas 2, 3 y 4
    _new_poly_slab("INTB_Patio_Grava_Z4", [(359.5, 262.0), (495.5, 262.0), (495.5, 408.0), (426.0, 408.0), (377.0, 345.0)], -0.120, Z_YARD, mat_gravel_yard)
    _new_poly_slab("INTB_Patio_Grava_Z3", [(360.0, 212.5), (495.5, 212.5), (495.5, 262.0), (360.0, 262.0)], -0.120, Z_YARD, mat_gravel_yard)
    _new_poly_slab("INTB_Patio_Grava_Z2", [(378.0, 118.5), (495.5, 118.5), (495.5, 212.5), (378.0, 212.5)], -0.120, Z_YARD, mat_gravel_yard)

    counts: dict[str, int] = {}

    def _bump(k: str) -> None:
        counts[k] = counts.get(k, 0) + 1

    def _place_cont(idx_tag: str, x: float, y: float, tier: int, rot_deg: float, key: str, is_20ft: bool = False) -> None:
        tl = 6.06 if is_20ft else 12.19
        tw = 2.44
        th = 2.59
        sc, roff = _cont_scale_and_offset(dims[key], tw, tl, th)
        _spawn(f"INTB_Cont_{idx_tag}", tpls[key], real_col, (x, y, Z_YARD + tier * th), rot_deg + roff, sc)
        _bump("containers_real_bk")

    # =========================================================================
    # ZONA 4 — PATIO MASIVO DE CONTENEDORES (plan_east_north.png: Y[262,412])
    # =========================================================================
    cid = 1
    # 4A) Pila masiva del muro este (X[468,492], Y[320,398], N-S)
    east_stack_specs = [
        (398.0, [
            (483.0, 1, ["c40_white"]),
            (486.0, 2, ["c40_red", "c40_slate"]),
            (489.0, 2, ["c40_white", "c40_red"]),
            (492.0, 2, ["c40_green", "c40_white"]),
        ]),
        (385.0, [
            (480.0, 2, ["c40_red", "c40_red"]),
            (483.0, 2, ["c40_slate", "c40_red"]),
            (486.0, 2, ["c40_red", "c40_white"]),
            (489.0, 2, ["c40_green", "c40_red"]),
            (492.0, 1, ["c40_red"]),
        ]),
        (372.0, [
            (468.0, 2, ["maersk_cont", "c40_red"]),
            (471.0, 2, ["c40_red", "c40_slate"]),
            (474.0, 2, ["c40_red", "c40_red"]),
            (477.0, 3, ["c40_red", "c40_green", "c40_red"]),
            (480.0, 2, ["c40_red", "c40_red"]),
            (483.0, 2, ["c40_red", "c40_white"]),
            (486.0, 2, ["c40_slate", "c40_red"]),
            (489.0, 2, ["c40_red", "c40_red"]),
            (492.0, 1, ["c40_green"]),
        ]),
        (359.0, [
            (468.0, 2, ["c40_red", "maersk_cont"]),
            (471.0, 2, ["c40_green", "c40_red"]),
            (474.0, 3, ["c40_red", "c40_red", "c40_slate"]),
            (477.0, 2, ["c40_red", "c40_red"]),
            (480.0, 2, ["c40_slate", "c40_red"]),
            (483.0, 2, ["c40_red", "c40_red"]),
            (486.0, 2, ["c40_red", "c40_green"]),
            (489.0, 2, ["c40_red", "c40_white"]),
            (492.0, 2, ["c40_white", "c40_red"]),
        ]),
        (346.0, [
            (468.0, 2, ["c40_red", "c40_slate"]),
            (471.0, 2, ["c40_red", "c40_red"]),
            (474.0, 2, ["maersk_cont", "c40_red"]),
            (477.0, 2, ["c40_green", "c40_red"]),
            (480.0, 2, ["c40_red", "c40_red"]),
            (483.0, 2, ["c40_red", "c40_slate"]),
            (486.0, 2, ["c40_red", "c40_red"]),
            (489.0, 1, ["c40_red"]),
            (492.0, 1, ["c40_green"]),
        ]),
        (333.0, [
            (468.0, 1, ["c40_slate"]),
            (471.0, 2, ["c40_red", "c40_red"]),
            (474.0, 2, ["c40_red", "c40_green"]),
            (477.0, 2, ["c40_red", "c40_red"]),
            (480.0, 2, ["c40_red", "c40_white"]),
            (483.0, 2, ["c40_white", "c40_white"]),
            (486.0, 1, ["c40_white"]),
            (489.0, 1, ["c40_slate"]),
            (492.0, 1, ["c40_white"]),
        ]),
        (320.0, [
            (474.0, 1, ["c40_red"]),
            (477.0, 1, ["c40_green"]),
            (480.0, 1, ["c40_red"]),
            (483.0, 1, ["c40_white"]),
            (486.0, 1, ["c40_slate"]),
            (489.0, 1, ["c40_white"]),
            (492.0, 1, ["c40_white"]),
        ]),
    ]
    for y_row, cols in east_stack_specs:
        for x_col, tiers, keys in cols:
            for t in range(tiers):
                k = keys[min(t, len(keys) - 1)]
                r = 0.0 if (t % 2 == 0) else 180.0
                _place_cont(f"E_{cid:03d}", x_col, y_row, t, r, k, is_20ft=False)
                cid += 1

    # 4B) Pila diagonal NO (X[404,440], Y[372,406], rot_z=-48°)
    diag_specs = [
        (408.0, 378.0, 0, "c40_white"), (411.5, 381.0, 0, "ship_cont"),
        (417.0, 386.0, 0, "c40_red"),   (417.0, 386.0, 1, "c40_slate"),
        (423.0, 391.5, 0, "c40_green"), (423.0, 391.5, 1, "c40_red"),
        (429.0, 397.0, 0, "c40_red"),   (429.0, 397.0, 1, "c40_red"),
    ]
    for dx, dy, t, k in diag_specs:
        _place_cont(f"NW_{cid:03d}", dx, dy, t, -48.0, k, is_20ft=False)
        cid += 1

    # 4C) Filas blancas/beige/azules/verde/pizarra/óxido oeste + muro sur
    west_specs = [
        (374.0, 267.0, 0, 90.0, "c40_white", False),
        (390.0, 267.0, 0, 90.0, "c40_blue", False),
        (408.0, 267.0, 0, 90.0, "c40_slate", False),
        (432.0, 269.0, 0, 0.0, "c20_rust", True),
        (432.0, 269.0, 1, 0.0, "c20_red", True),
        (435.0, 269.0, 0, 0.0, "c20_red", True),
        (435.0, 269.0, 1, 0.0, "c20_rust", True),
        (464.0, 268.0, 0, 90.0, "c40_green", False),
        (464.0, 268.0, 1, 90.0, "c40_blue", False),
        (482.0, 268.0, 0, 90.0, "c40_blue", False),
        (482.0, 268.0, 1, 90.0, "c40_red", False),
        (372.0, 282.0, 0, 0.0, "c20_white", True),
        (375.5, 282.0, 0, 0.0, "c20_rust", True),
        (379.0, 282.0, 0, 0.0, "c40_green", True),
        (382.5, 282.0, 0, 0.0, "c20_beige", True),
        (386.0, 282.0, 0, 0.0, "cont_used", True),
        (389.5, 282.0, 0, 0.0, "c40_slate", True),
        (393.0, 282.0, 0, 0.0, "c20_beige", True),
        (372.0, 298.0, 0, 0.0, "c20_beige", True),
        (375.5, 298.0, 0, 0.0, "c40_green", True),
        (379.0, 298.0, 0, 0.0, "c20_rust", True),
        (382.5, 298.0, 0, 0.0, "c20_white", True),
        (386.0, 298.0, 0, 0.0, "c40_slate", True),
        (389.5, 298.0, 0, 0.0, "c20_red", True),
        (393.0, 298.0, 0, 0.0, "c20_white", True),
        (408.0, 302.0, 0, -30.0, "c20_rust", True),
        (382.0, 316.0, 0, 82.0, "c20_white", True),
        (398.0, 308.0, 0, 82.0, "c40_green", True),
        (398.0, 314.0, 0, 82.0, "c20_white", True),
        (414.0, 313.0, 0, 82.0, "c40_blue", False),
        (414.0, 318.0, 0, 82.0, "c40_slate", False),
        (425.0, 297.0, 0, 82.0, "c40_blue", False),
        (438.0, 304.0, 0, 0.0, "c20_rust", True),
        (438.0, 304.0, 1, 0.0, "c20_red", True),
        (441.0, 304.0, 0, 0.0, "c20_red", True),
        (441.0, 304.0, 1, 0.0, "c20_rust", True),
        (382.0, 332.0, 0, 0.0, "c40_slate", True),
        (386.0, 338.0, 0, 0.0, "c20_white", True),
    ]
    for wx, wy, t, rdeg, k, is20 in west_specs:
        _place_cont(f"W_{cid:03d}", wx, wy, t, rdeg, k, is_20ft=is20)
        cid += 1

    # 6 postes de iluminación industrial (h=11 m) en patios Zonas 3 y 4
    for pi, (lx, ly, rdeg) in enumerate([
        (458.0, 285.0, 0.0), (458.0, 340.0, 0.0), (458.0, 395.0, 0.0),
        (368.0, 265.0, 45.0), (430.0, 217.0, 0.0), (488.0, 246.0, 90.0),
    ], start=1):
        _new_box(f"INTB_Patio_Pole_{pi:02d}", real_col, (lx, ly, Z_YARD), (0.20, 0.20, 11.0), mats["steel"], rdeg)
        _new_box(f"INTB_Patio_Cross_{pi:02d}", real_col, (lx, ly, Z_YARD + 10.95), (2.2, 0.16, 0.14), mats["steel"], rdeg)
        _new_box(f"INTB_Patio_LampL_{pi:02d}", real_col, (lx - 0.75 * math.cos(math.radians(rdeg)), ly - 0.75 * math.sin(math.radians(rdeg)), Z_YARD + 10.82), (0.55, 0.32, 0.14), mat_emissive_led, rdeg)
        _new_box(f"INTB_Patio_LampR_{pi:02d}", real_col, (lx + 0.75 * math.cos(math.radians(rdeg)), ly + 0.75 * math.sin(math.radians(rdeg)), Z_YARD + 10.82), (0.55, 0.32, 0.14), mat_emissive_led, rdeg)
        _bump("yard_light_poles")

    # 4D) Patio Inversiones 4am este (6 camiones/remolques reales BlenderKit)
    for ti, (tx, ty, tr) in enumerate([
        (512.0, 317.0, 92.0), (512.0, 323.0, 92.0), (514.0, 350.0, 95.0),
        (566.0, 330.0, 93.0), (508.0, 384.0, 5.0),  (559.0, 376.0, 0.0),
    ], start=1):
        _spawn(f"INTB_Inv4am_Truck_{ti:02d}", tpls["box_truck"], real_col, (tx, ty, Z_GROUND), tr, (1.05, 1.05, 1.05))
        _bump("box_trucks_east")

    # Muros perimetrales de Zona 4 (NO1/NO2 desplazados al oeste para >= 2 m de holgura vs INTB_Cont_W_117)
    _new_wall_segment("INTB_Muro_Z4_Este", real_col, 495.5, 212.0, 495.5, 408.0, 2.6, 0.35, mats["wall"])
    _new_wall_segment("INTB_Muro_Z4_Sur", real_col, 359.5, 262.0, 495.5, 262.0, 2.6, 0.35, mats["wall"])
    _new_wall_segment("INTB_Muro_Z4_NO1", real_col, 359.5, 262.0, 377.0, 345.0, 2.6, 0.35, mats["wall"])
    _new_wall_segment("INTB_Muro_Z4_NO2", real_col, 377.0, 345.0, 426.0, 412.0, 2.6, 0.35, mats["wall"])

    # =========================================================================
    # ZONA 3 — DRAPCOM BARCELONA (galponcitos + containers 20ft + IBC totes)
    # =========================================================================
    _build_galponcito("INTB_Drapcom_Galponcito_SW", real_col, 386.5, 220.5, 19.0, 12.5, 4.6, -3.0, mats, tpls["rooftop_vent"])
    _build_galponcito("INTB_Drapcom_Galponcito_Central", real_col, 452.5, 222.0, 27.0, 17.5, 6.2, -4.0, mats, tpls["rooftop_vent"])
    _build_galponcito("INTB_Drapcom_Galponcito_SE", real_col, 480.0, 220.0, 23.0, 16.0, 4.8, -4.0, mats, tpls["rooftop_vent"])
    counts["galponcitos_drapcom"] = 3

    drap_north_keys = ["c20_white", "c20_rust", "ship_cont", "c40_green", "c20_red", "c20_beige", "cont_used", "c40_slate", "c20_rust", "c20_beige"]
    for i, k in enumerate(drap_north_keys):
        x = 408.0 + i * 8.8
        _place_cont(f"DRN_{cid:03d}", x, 254.0, 0, 0.0, k, is_20ft=True)
        cid += 1
    drs_keys = ["c20_white", "c20_rust", "c40_green", "c40_slate", "c20_beige"]
    for i, k in enumerate(drs_keys):
        x = 408.0 + i * 6.4
        _place_cont(f"DRS_{cid:03d}", x, 223.0, 0, 0.0, k, is_20ft=True)
        cid += 1
    for i, (tx, ty, tr) in enumerate([(374.0, 248.0, 90.0), (390.0, 248.0, 90.0)], start=1):
        _spawn(f"INTB_Drapcom_Truck_{i:02d}", tpls["box_truck"], real_col, (tx, ty, Z_YARD), tr, (0.95, 0.95, 0.95))
        _bump("box_trucks_east")
    for i in range(8):
        ix = 374.0 + (i % 4) * 1.4
        iy = 254.5 + (i // 4) * 1.5
        _spawn(f"INTB_Drapcom_IBC_{i+1:02d}", tpls["ibc_tote"], real_col, (ix, iy, Z_YARD), (i * 17.0) % 90.0, (1.0, 1.0, 1.0))
        _bump("ibc_totes")
    _new_wall_segment("INTB_Muro_Z3_Sur", real_col, 362.0, 212.5, 495.5, 212.5, 2.6, 0.35, mats["wall"])

    # =========================================================================
    # ZONA 2 — ANEXO SUR DRAPCOM + 2 GARITAS MODERNAS BLENDERKIT
    # =========================================================================
    _build_galponcito("INTB_Drapcom_Anexo_Sur", real_col, 414.5, 146.5, 27.0, 17.0, 6.2, 0.0, mats, tpls["rooftop_vent"])
    counts["galponcitos_drapcom"] += 1
    _spawn("INTB_Guardhouse_Z2_NE", tpls["guardhouse"], real_col, (490.0, 192.0, Z_YARD), 180.0, (1.55, 1.55, 1.55))
    _spawn("INTB_Guardhouse_Z2_SW", tpls["guardhouse"], real_col, (382.0, 126.0, Z_YARD), 90.0, (1.10, 1.10, 1.10))
    _bump("guardhouses")
    _bump("guardhouses")
    _new_wall_segment("INTB_Muro_Z2_Sur", real_col, 382.0, 118.5, 495.5, 118.5, 2.6, 0.35, mats["wall"])
    _new_wall_segment("INTB_Muro_Z2_Este", real_col, 495.5, 118.5, 495.5, 212.5, 2.6, 0.35, mats["wall"])

    # =========================================================================
    # ZONA 1 — AEROCENTRO CONDOMINIO EMPRESARIAL (FAHD + Cendy Barcelona)
    # =========================================================================
    # Ala oeste (mejora M3_Ctx_Galpon_Hotel_Ctx_SO existente en X[392.7,525.8], Y[56.4,113.1])
    _build_aerocentro_wing(
        "INTB_Aero_Oeste", real_col,
        392.7, 525.8, 56.4, 113.1, height=9.8, front_side="S", n_bays=6,
        mats=mats, tpl_ac=tpls["rooftop_ac"], tpl_vent=tpls["rooftop_vent"],
        build_shell=False, roof_base_z=10.22, add_west_flank=True,
    )
    # Ala este nivelada exactamente a 10.22 m (FAHD + Cendy Barcelona en X[525.8,624.0], Y[56.4,113.1])
    _build_aerocentro_wing(
        "INTB_Aero_FAHD_Cendy", real_col,
        525.8, 624.0, 56.4, 113.1, height=10.31, front_side="S", n_bays=5,
        mats=mats, tpl_ac=tpls["rooftop_ac"], tpl_vent=tpls["rooftop_vent"],
        build_shell=True, roof_base_z=10.22, add_west_flank=False,
    )
    # Fila gemela sur de Aerocentro (X[432,624], Y[-20,34], mirando al norte al bulevar)
    _build_aerocentro_wing(
        "INTB_Aero_Sur", real_col,
        432.0, 624.0, -20.0, 34.0, height=10.0, front_side="N", n_bays=9,
        mats=mats, tpl_ac=tpls["rooftop_ac"], tpl_vent=tpls["rooftop_vent"],
        build_shell=True, roof_base_z=9.91, add_west_flank=True,
    )

    # Pavimento de bulevar Concrete034_2K + aceras + líneas divisorias + patio norte de servicio
    Z_BOUL = -0.028
    _new_poly_slab("INTB_Aero_Bulevar_Piso", [(344.3, 35.8), (624.0, 35.8), (624.0, 54.6), (344.3, 54.6)], -0.120, Z_BOUL, mat_aero_boul)
    _new_poly_slab("INTB_Aero_Acera_N", [(392.7, 54.6), (624.0, 54.6), (624.0, 56.6), (392.7, 56.6)], -0.100, 0.120, mats["aero_white"])
    _new_poly_slab("INTB_Aero_Acera_S", [(432.0, 33.8), (624.0, 33.8), (624.0, 35.8), (432.0, 35.8)], -0.100, 0.120, mats["aero_white"])
    mat_wht_paint = bpy.data.materials.get("M3_Pintura_Blanca") or mats["aero_white"]
    for di in range(18):
        dx = 382.0 + di * 13.5
        _new_poly_slab(f"INTB_Aero_BoulDash_{di+1:02d}", [(dx, 40.90), (dx + 6.5, 40.90), (dx + 6.5, 41.14), (dx, 41.14)], Z_BOUL, Z_BOUL + 0.015, mat_wht_paint)
    _new_poly_slab("INTB_Aero_PatioNorte_Piso", [(496.0, 113.0), (624.0, 113.0), (624.0, 144.5), (496.0, 144.5)], -0.120, -0.072, mat_aero_boul)

    # 6 camiones estacionados en acera norte de la fila sur (plan_east_south.png)
    for ti, tx in enumerate((445.0, 453.5, 462.0, 470.5, 479.0, 487.5), start=1):
        _spawn(f"INTB_Aero_Sur_Truck_{ti:02d}", tpls["box_truck"], real_col, (tx, 37.5, Z_BOUL), 0.0, (1.0, 1.0, 1.0))
        _bump("box_trucks_east")

    # Patio trasero norte de servicio (anexos de concreto + pérgola metálica abierta)
    _new_box("INTB_Aero_Anexo_N1", real_col, (501.0, 128.0, -0.072), (10.0, 18.0, 5.0), mats["aero_white"], 0.0)
    _new_box("INTB_Aero_Anexo_N2", real_col, (528.0, 118.0, -0.072), (22.0, 9.0, 5.0), mats["aero_white"], 0.0)
    _new_box("INTB_Aero_Anexo_N3", real_col, (543.0, 125.0, -0.072), (13.0, 16.0, 5.5), mats["aero_white"], 0.0)
    _new_wall_segment("INTB_Muro_Aero_Norte", real_col, 496.0, 144.5, 624.0, 144.5, 2.6, 0.35, mats["wall"])

    # Pérgola / techo de celosía metálica abierta X[556,608], Y[121,141], Z=4.2 m
    px0, px1, py0, py1, pz = 556.0, 608.0, 121.0, 141.0, -0.072 + 4.2
    for xi in range(7):
        col_x = px0 + xi * (px1 - px0) / 6.0
        for col_y in (py0, 0.5 * (py0 + py1), py1):
            _new_box(f"INTB_Aero_PergCol_{xi}_{int(col_y)}", real_col, (col_x, col_y, -0.072), (0.28, 0.28, 4.2), mats["steel"], 0.0)
        _new_box(f"INTB_Aero_PergVigaY_{xi}", real_col, (col_x, 0.5 * (py0 + py1), pz), (0.20, py1 - py0, 0.28), mats["steel"], 0.0)
    for yi in range(11):
        vy = py0 + yi * (py1 - py0) / 10.0
        _new_box(f"INTB_Aero_PergVigaX_{yi}", real_col, (0.5 * (px0 + px1), vy, pz + 0.22), (px1 - px0, 0.14, 0.14), mats["steel"], 0.0)

    # Garita emblemática de entrada Aerocentro (piedra beige + garita BlenderKit + letrero)
    _new_box("INTB_Aero_Portico_Techo", real_col, (376.0, 45.0, Z_BOUL + 4.6), (7.5, 16.5, 0.85), mats["stone_beige"], 0.0)
    _new_box("INTB_Aero_Portico_Pilar_N", real_col, (376.0, 52.0, Z_BOUL), (1.4, 2.0, 4.6), mats["stone_beige"], 0.0)
    _new_box("INTB_Aero_Portico_Pilar_S", real_col, (376.0, 38.0, Z_BOUL), (1.4, 2.0, 4.6), mats["stone_beige"], 0.0)
    _spawn("INTB_Guardhouse_Aero", tpls["guardhouse"], real_col, (376.0, 45.0, Z_BOUL), 90.0, (1.15, 1.15, 1.15))
    _bump("guardhouses")
    sign_img = TEX_INTB / "sign_aerocentro.png"
    if sign_img.is_file():
        mat_sign = _make_sign_mat("Mat_INTB_Sign_Aerocentro", sign_img)
        _new_sign_plane("INTB_Aero_Letrero_Oeste", real_col, (372.18, 45.0, Z_BOUL + 5.02), 8.2, 1.45, -90.0, mat_sign)

    # Bulevar arbolado de Aerocentro con mediana real en Y=46.50..47.50 m, 23 alcorques y exactamente 23 árboles (sin árbol #24)
    tree_tpls = _find_tree_templates(tpls.get("shrub_a", real_col))
    boul_xs = [
        403, 410, 417, 424,
        446, 453, 460, 466,
        485, 492, 499, 506,
        525, 532, 539, 545,
        566, 573, 580, 586,
        608, 614, 620,
    ]
    assert len(boul_xs) == 23, "Debe mantener exactamente 23 árboles en la mediana de Aerocentro"

    def _y_med_aero(x: float) -> float:
        return 46.50 + (x - 403.0) / (620.0 - 403.0)

    for gi, (gx0, gx1) in enumerate(((400.0, 427.0), (443.0, 469.0), (482.0, 509.0), (522.0, 548.0), (563.0, 589.0), (605.0, 623.0)), start=1):
        ym0, ym1 = _y_med_aero(gx0), _y_med_aero(gx1)
        _new_poly_slab(f"INTB_Aero_Mediana_{gi:02d}", [(gx0, ym0 - 0.90), (gx1, ym1 - 0.90), (gx1, ym1 + 0.90), (gx0, ym0 + 0.90)], -0.060, 0.120, mats["aero_white"])

    for idx, bx in enumerate(boul_xs, start=1):
        ty = _y_med_aero(float(bx))
        _new_poly_slab(f"INTB_Aero_Alcorque_Brocal_{idx:02d}", [(bx - 0.82, ty - 0.82), (bx + 0.82, ty - 0.82), (bx + 0.82, ty + 0.82), (bx - 0.82, ty + 0.82)], -0.040, 0.135, mats["aero_white"])
        _new_poly_slab(f"INTB_Aero_Alcorque_Tierra_{idx:02d}", [(bx - 0.68, ty - 0.68), (bx + 0.68, ty - 0.68), (bx + 0.68, ty + 0.68), (bx - 0.68, ty + 0.68)], -0.040, 0.100, mats.get("ground_earth") or mats["aero_white"])
        tt = tree_tpls[idx % len(tree_tpls)]
        sc = 0.72 + (idx % 3) * 0.08 if "shrub" not in tt.name.lower() else 1.25
        _spawn(f"INTB_Aero_Tree_{idx:02d}", tt, real_col, (float(bx), ty, 0.100), (idx * 53.0) % 360.0, (sc, sc, sc))
        _bump("boulevard_trees")
    for idx, (tx, ty) in enumerate(((468.0, 236.0), (398.0, 236.0)), start=1):
        tt = tree_tpls[(idx + 1) % len(tree_tpls)]
        sc = 0.78 if "shrub" not in tt.name.lower() else 1.20
        _spawn(f"INTB_Drapcom_Tree_{idx:02d}", tt, real_col, (tx, ty, Z_YARD), idx * 71.0, (sc, sc, sc))
        _bump("boulevard_trees")

    # =========================================================================
    # COMPLEJO SENIAT-ESTE EN 3D (X[168,288], Y[-160,-56])
    # =========================================================================
    def _build_seniat_east_wing(prefix: str, cx: float, cy: float, lx: float, wy: float, h: float, rot_deg: float, n_ribs: int) -> None:
        rad = math.radians(rot_deg)
        ca, sa = math.cos(rad), math.sin(rad)

        def _w(u: float, v: float) -> tuple[float, float]:
            return (cx + u * ca - v * sa, cy + u * sa + v * ca)

        _new_box(f"{prefix}_Cuerpo", real_col, (cx, cy, Z_GROUND), (lx, wy, h), mats["aero_white"], rot_deg)
        _new_box(f"{prefix}_Zocalo", real_col, (cx, cy, Z_GROUND), (lx + 0.16, wy + 0.16, 0.72), mats["plinth"], rot_deg)
        # Pretil perimetral
        for sname, u, v, sw, sd in (
            ("N", 0.0, wy * 0.5 - 0.25, lx + 0.2, 0.50),
            ("S", 0.0, -wy * 0.5 + 0.25, lx + 0.2, 0.50),
            ("O", -lx * 0.5 + 0.25, 0.0, 0.50, wy),
            ("E", lx * 0.5 - 0.25, 0.0, 0.50, wy),
        ):
            px, py = _w(u, v)
            _new_box(f"{prefix}_Pretil_{sname}", real_col, (px, py, Z_GROUND + h), (sw, sd, 0.58), mats["wall"], rot_deg)
        # Nervaduras de techo y tragaluces oscuros
        for ri in range(n_ribs):
            u = -lx * 0.42 + (lx * 0.84 * ri / max(1, n_ribs - 1))
            rx, ry = _w(u, 0.0)
            _new_box(f"{prefix}_Rib_{ri+1:02d}", real_col, (rx, ry, Z_GROUND + h + 0.02), (0.65, wy - 1.1, 0.34), mats["aero_roof"], rot_deg)
            if ri % 2 == 0 and ri < n_ribs - 1:
                sx, sy = _w(u + lx * 0.42 / max(1, n_ribs - 1), wy * 0.16)
                _new_box(f"{prefix}_Skylight_{ri+1:02d}", real_col, (sx, sy, Z_GROUND + h + 0.04), (lx * 0.42 / max(1, n_ribs - 1), 3.6, 0.24), mats["glass"], rot_deg)
        # Franjas corridas de ventanas y pilastras en ambas caras largas
        for side_s, sv in (("N", wy * 0.5 + 0.09), ("S", -wy * 0.5 - 0.09)):
            wx, wy_p = _w(0.0, sv)
            _new_box(f"{prefix}_WinLow_{side_s}", real_col, (wx, wy_p, Z_GROUND + 1.8), (lx - 1.8, 0.14, 1.6), mats["glass"], rot_deg)
            if h >= 6.8:
                _new_box(f"{prefix}_WinHigh_{side_s}", real_col, (wx, wy_p, Z_GROUND + 4.8), (lx - 1.8, 0.14, 1.6), mats["glass"], rot_deg)
            for pi in range(min(7, n_ribs + 1)):
                u = -lx * 0.48 + (lx * 0.96 * pi / max(1, min(7, n_ribs + 1) - 1))
                px, py = _w(u, sv)
                _new_box(f"{prefix}_Pil_{side_s}_{pi+1}", real_col, (px, py, Z_GROUND), (0.55, 0.30, h + 0.50), mats["aero_white"], rot_deg)

    _build_seniat_east_wing("INTB_SENIATE_AnexoN", 182.5, -71.5, 26.0, 14.0, 5.2, -48.0, 4)
    _build_seniat_east_wing("INTB_SENIATE_AlaNO", 203.0, -112.0, 48.0, 21.0, 7.8, -48.0, 8)
    _build_seniat_east_wing("INTB_SENIATE_Nucleo", 225.0, -130.5, 18.0, 18.0, 8.4, -20.0, 3)
    _build_seniat_east_wing("INTB_SENIATE_AlaE", 258.0, -131.0, 50.0, 20.0, 7.6, 10.0, 8)
    _new_box("INTB_SENIATE_Canopy", real_col, (225.0, -124.5, Z_GROUND + 8.95), (14.5, 10.0, 0.35), mats["steel"], -20.0)
    counts["seniat_east_wings"] = 4

    # =========================================================================
    # ESTACIONAMIENTO AUXILIAR SENIAT-ARFF (126,-158, 48x36m, rot=+28°)
    # =========================================================================
    px_c, py_c, plx, pwy, prot = 126.0, -158.0, 48.0, 36.0, 28.0
    Z_PARK = -0.055
    prad = math.radians(prot)
    pca, psa = math.cos(prad), math.sin(prad)

    def _p_xy(u: float, v: float) -> tuple[float, float]:
        return (px_c + u * pca - v * psa, py_c + u * psa + v * pca)

    mat_park_asp = bpy.data.materials.get("M3_Asfalto_Vial_PBR") or mat_aero_boul
    park_corners = [_p_xy(-plx * 0.5, -pwy * 0.5), _p_xy(plx * 0.5, -pwy * 0.5), _p_xy(plx * 0.5, pwy * 0.5), _p_xy(-plx * 0.5, pwy * 0.5)]
    _new_poly_slab("INTB_SENIAT_ARFF_Losa", park_corners, -0.115, Z_PARK, mat_park_asp)
    # Bordillo perimetral (abierto ligeramente al SW para acceso)
    for cname, ua, va, ub, vb in (
        ("N", -24.0, 18.0, 24.0, 18.0),
        ("E", 24.0, -18.0, 24.0, 18.0),
        ("S", -24.0, -18.0, 24.0, -18.0),
    ):
        ax, ay = _p_xy(ua, va)
        bx, by = _p_xy(ub, vb)
        _new_box(f"INTB_SENIAT_ARFF_Curb_{cname}", real_col, (0.5 * (ax + bx), 0.5 * (ay + by), Z_PARK - 0.01), (math.hypot(bx - ax, by - ay), 0.32, 0.14), mats["wall"], math.degrees(math.atan2(by - ay, bx - ax)))
    # Líneas de estacionamiento (2 filas de 6 cajones)
    for r_i, rv in enumerate((-11.5, 11.5)):
        for k in range(7):
            u = -16.5 + k * 3.6
            ax, ay = _p_xy(u, rv - 2.6)
            bx, by = _p_xy(u, rv + 2.6)
            _new_box(f"INTB_ARFF_Line_{r_i}_{k}", real_col, (0.5 * (ax + bx), 0.5 * (ay + by), Z_PARK + 0.002), (0.14, 5.2, 0.008), mat_wht_paint, prot)
    # 10 vehículos instanciados reutilizando plantillas M3 (0 RAM extra)
    m3_car_tpls = [
        bpy.data.collections.get(nm)
        for nm in (
            "_Tpl_M3_suv_blanco", "_Tpl_M3_auto_gris", "_Tpl_M3_suv_azul", "_Tpl_M3_auto_blanco",
            "_Tpl_M3_suv_plata", "_Tpl_M3_auto_negro", "_Tpl_M3_suv_gris", "_Tpl_M3_auto_plata", "_Tpl_M3_auto_rojovino",
        )
    ]
    m3_car_tpls = [c for c in m3_car_tpls if c is not None and len(c.all_objects) > 0]
    if m3_car_tpls:
        car_slots = [
            (-14.7, -11.5, prot + 90.0), (-11.1, -11.5, prot + 90.0), (-3.9, -11.5, prot + 90.0),
            (-0.3, -11.5, prot + 90.0),  (3.3, -11.5, prot + 90.0),
            (-14.7, 11.5, prot - 90.0),  (-7.5, 11.5, prot - 90.0),  (-3.9, 11.5, prot - 90.0),
            (3.3, 11.5, prot - 90.0),    (6.9, 11.5, prot - 90.0),
        ]
        for ci, (cu, cv, crot) in enumerate(car_slots, start=1):
            cx_v, cy_v = _p_xy(cu, cv)
            _spawn(f"INTB_ARFF_Veh_{ci:02d}", m3_car_tpls[(ci - 1) % len(m3_car_tpls)], real_col, (cx_v, cy_v, Z_PARK), crot, (1.0, 1.0, 1.0))
            _bump("seniat_arff_vehicles")

    # =========================================================================
    # MUELLES DE CARGA Y LUMINARIAS EN Cendy_SE, FAHD_SE y Orfa_SO
    # =========================================================================
    docks_added = 0
    for gk in ("Cendy_SE", "FAHD_SE", "Orfa_SO"):
        body_o = bpy.data.objects.get(f"M3_Ctx_Galpon_{gk}")
        port_o = bpy.data.objects.get(f"M3_Ctx_Galpon_{gk}_Porton_2")
        if body_o is None or port_o is None:
            continue
        bpts = [body_o.matrix_world @ Vector(c) for c in body_o.bound_box]
        bc = Vector((sum(p.x for p in bpts) / 8.0, sum(p.y for p in bpts) / 8.0))
        rot_g = math.degrees(body_o.rotation_euler.z)
        rg = math.radians(rot_g)
        u_vec = Vector((math.cos(rg), math.sin(rg)))
        v_vec = Vector((-math.sin(rg), math.cos(rg)))
        pc = Vector((port_o.matrix_world.translation.x, port_o.matrix_world.translation.y))
        out_dir = v_vec if (pc - bc).dot(v_vec) >= 0 else -v_vec
        for di, off_u in enumerate((-12.0, 0.0, 12.0), start=1):
            dpos = pc + u_vec * off_u + out_dir * 1.4
            _new_box(f"INTB_Dock_{gk}_{di}", real_col, (dpos.x, dpos.y, Z_GROUND), (4.2, 2.8, 1.15), mats["wall"], rot_g)
            _new_box(f"INTB_DockCanopy_{gk}_{di}", real_col, (dpos.x, dpos.y, Z_GROUND + 4.35), (4.8, 2.9, 0.22), mats["door"], rot_g)
            docks_added += 1
        for li, off_u in enumerate((-18.0, -6.0, 6.0, 18.0), start=1):
            lpos = pc + u_vec * off_u + out_dir * 0.45
            _new_box(f"INTB_DockLight_{gk}_{li}", real_col, (lpos.x, lpos.y, Z_GROUND + 4.75), (0.65, 0.25, 0.22), mat_emissive_led, rot_g)
    counts["galpon_loading_docks"] = docks_added

    # Vía de servicio oeste de HANAGARES_1 (bajo plataformas/rodajes SVBC -0.048/-0.030, sobre z19 -0.086)
    west_pts = [(-54.0, 58.0), (-42.0, 120.0), (-30.0, 185.0), (-22.0, 255.0)]
    hw = 4.25
    bm = bmesh.new()
    rings = []
    for i, (wx, wy) in enumerate(west_pts):
        dx = west_pts[min(len(west_pts) - 1, i + 1)][0] - west_pts[max(0, i - 1)][0]
        dy = west_pts[min(len(west_pts) - 1, i + 1)][1] - west_pts[max(0, i - 1)][1]
        ln = max(math.hypot(dx, dy), 1e-6)
        nx, ny = -dy / ln, dx / ln
        rings.append((
            bm.verts.new((wx + nx * hw, wy + ny * hw, -0.115)),
            bm.verts.new((wx - nx * hw, wy - ny * hw, -0.115)),
            bm.verts.new((wx + nx * hw, wy + ny * hw, -0.058)),
            bm.verts.new((wx - nx * hw, wy - ny * hw, -0.058)),
        ))
    for i in range(len(rings) - 1):
        a, b = rings[i], rings[i + 1]
        bm.faces.new([a[2], a[3], b[3], b[2]])
        bm.faces.new([a[0], b[0], b[2], a[2]])
        bm.faces.new([a[3], a[1], b[1], b[3]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me_w = bpy.data.meshes.new("INTB_Via_Oeste_H1")
    bm.to_mesh(me_w)
    bm.free()
    obj_w = bpy.data.objects.new("INTB_Via_Oeste_H1", me_w)
    obj_w.data.materials.append(mat_park_asp)
    real_col.objects.link(obj_w)

    counts["aerocentro_bays_built"] = 6 + 5 + 9
    return counts
