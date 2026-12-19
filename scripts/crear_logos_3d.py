"""
scripts/crear_logos_3d.py

Construye en Blender 3.6 LTS los dos archivos 3D solicitados con geometría CAD
hard-surface de caras frontales 100% planas y biseles a 45° sin arrugas:
  - escenas/assets/models/logos/logo_inac_3d.blend
  - escenas/assets/models/logos/logo_iuac_3d.blend

Utiliza la textura PBR de BlenderKit "Brushed Metal" (`brushed_metal_bk_2k.blend`,
asset `c3ab2079-1dc6-4b6b-94d9-c56eb2339e91`) tintada con precisión para cada
color metálico cepillado, con UVs tangentes al arco en los 3 arcos de IUAC,
iluminación fotográfica limpia de estudio (sin franjas Wave) y montaje a ras de
pared (`Y = 0`).

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b --python scripts/crear_logos_3d.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAT_DIR = PROJECT_ROOT / "escenas" / "assets" / "materials" / "logos"
BK_METAL_BLEND = MAT_DIR / "brushed_metal_bk_2k.blend"
BK_MAT_NAME = "Brushed Metal"

OUT_INAC_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "logos" / "logo_inac_3d.blend"
OUT_IUAC_BLEND = PROJECT_ROOT / "escenas" / "assets" / "models" / "logos" / "logo_iuac_3d.blend"

FONT_ARIAL_NB = Path(r"C:\Windows\Fonts\ARIALNB.TTF")
FONT_ARIAL_BD = Path(r"C:\Windows\Fonts\arialbd.ttf")


def limpiar_escena() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def crear_coleccion(nombre: str) -> bpy.types.Collection:
    col = bpy.data.collections.new(nombre)
    bpy.context.scene.collection.children.link(col)
    return col


def cargar_brushed_metal_base() -> bpy.types.Material:
    assert BK_METAL_BLEND.exists(), f"Falta {BK_METAL_BLEND}"
    with bpy.data.libraries.load(str(BK_METAL_BLEND), link=False) as (df, dt):
        assert BK_MAT_NAME in df.materials, f"Falta material '{BK_MAT_NAME}' en {BK_METAL_BLEND}"
        dt.materials = [BK_MAT_NAME]
    mat = dt.materials[0]
    assert mat is not None
    mat.use_nodes = True
    nt = mat.node_tree
    tex_nodes = [n for n in nt.nodes if n.type == "TEX_IMAGE"]
    assert len(tex_nodes) == 5, f"Se esperaban 5 TEX_IMAGE, hay {len(tex_nodes)}"
    for n in tex_nodes:
        assert n.image is not None and n.image.packed_file is not None, f"Imagen sin empaquetar: {n.name}"
    for l in nt.links:
        assert l.is_valid, f"Enlace inválido en Brushed Metal: {l.from_node.name} -> {l.to_node.name}"
    return mat


def crear_variante_metal_cepillado(
    base_mat: bpy.types.Material,
    nombre: str,
    color_lin: tuple[float, float, float, float],
    diffuse_preview: tuple[float, float, float, float],
    uv_scale: float = 0.85,
    rough_range: tuple[float, float] = (0.13, 0.26),
    anisotropic: float = 0.82,
    uv_rot_deg: float = 0.0,
) -> bpy.types.Material:
    """Clona el material BlenderKit Brushed Metal con anisotropía UV, micro-bisel ShaderNodeBevel y AO."""
    mat = base_mat.copy()
    mat.name = nombre
    mat.diffuse_color = diffuse_preview

    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Anisotropic"].default_value = anisotropic
    bsdf.inputs["Anisotropic Rotation"].default_value = 0.25
    bsdf.inputs["Specular"].default_value = 0.65
    bsdf.inputs["Clearcoat"].default_value = 0.16
    bsdf.inputs["Clearcoat Roughness"].default_value = 0.08

    # Tangente alineada al UVMap para reflexión anisotrópica perpendicular al cepillado en U
    tangent_node = nt.nodes.new("ShaderNodeTangent")
    tangent_node.direction_type = "UV_MAP"
    tangent_node.uv_map = "UVMap"
    nt.links.new(tangent_node.outputs["Tangent"], bsdf.inputs["Tangent"])

    # Desconectar Displacement plano para mayor limpieza y velocidad en Cycles
    out_node = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    disp_sock = out_node.inputs["Displacement"]
    for lk in list(disp_sock.links):
        nt.links.remove(lk)

    mapping = next((n for n in nt.nodes if n.type == "MAPPING"), None)
    if mapping is not None:
        mapping.inputs["Scale"].default_value = (uv_scale, uv_scale, uv_scale)
        mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(uv_rot_deg))

    # Capa procedural de micro-líneas cepilladas ultra finas a lo largo de U (sigue UVs polares y rectas)
    streak_fac = None
    if mapping is not None:
        mp_streak = nt.nodes.new("ShaderNodeMapping")
        mp_streak.inputs["Scale"].default_value = (1.0, 130.0, 1.0)
        nt.links.new(mapping.outputs["Vector"], mp_streak.inputs["Vector"])

        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 8.5
        noise.inputs["Detail"].default_value = 10.0
        noise.inputs["Roughness"].default_value = 0.70
        nt.links.new(mp_streak.outputs["Vector"], noise.inputs["Vector"])

        streak_mr = nt.nodes.new("ShaderNodeMapRange")
        streak_mr.inputs["From Min"].default_value = 0.35
        streak_mr.inputs["From Max"].default_value = 0.65
        streak_mr.inputs["To Min"].default_value = 0.72
        streak_mr.inputs["To Max"].default_value = 1.28
        nt.links.new(noise.outputs["Fac"], streak_mr.inputs["Value"])
        streak_fac = (noise.outputs["Fac"], streak_mr.outputs["Result"])

    # Oclusión ambiental sutil en hendiduras (estrellas, remaches, uniones de arcos y letras)
    ao_node = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao_node.samples = 4
    ao_node.inside = False
    ao_node.only_local = False
    ao_node.inputs["Distance"].default_value = 0.03

    ao_mr = nt.nodes.new("ShaderNodeMapRange")
    ao_mr.inputs["From Min"].default_value = 0.0
    ao_mr.inputs["From Max"].default_value = 1.0
    ao_mr.inputs["To Min"].default_value = 0.52
    ao_mr.inputs["To Max"].default_value = 1.0
    nt.links.new(ao_node.outputs["AO"], ao_mr.inputs["Value"])

    # BaseColor: expandir rango del mapa BlenderKit + veta estirada + tinte metálico + AO
    bc_sock = bsdf.inputs["Base Color"]
    bc_src = bc_sock.links[0].from_socket if bc_sock.is_linked else None
    combined_height = bc_src
    if bc_src is not None:
        nt.links.remove(bc_sock.links[0])
        bc_mr = nt.nodes.new("ShaderNodeMapRange")
        bc_mr.inputs["From Min"].default_value = 0.46
        bc_mr.inputs["From Max"].default_value = 0.68
        bc_mr.inputs["To Min"].default_value = 0.55
        bc_mr.inputs["To Max"].default_value = 1.05
        nt.links.new(bc_src, bc_mr.inputs["Value"])

        grain_src = bc_mr.outputs["Result"]
        if streak_fac is not None:
            mix_grain = nt.nodes.new("ShaderNodeMixRGB")
            mix_grain.blend_type = "MIX"
            mix_grain.inputs["Fac"].default_value = 0.42
            nt.links.new(bc_mr.outputs["Result"], mix_grain.inputs["Color1"])
            nt.links.new(streak_fac[1], mix_grain.inputs["Color2"])
            grain_src = mix_grain.outputs["Color"]

            mix_h = nt.nodes.new("ShaderNodeMixRGB")
            mix_h.blend_type = "MIX"
            mix_h.inputs["Fac"].default_value = 0.55
            nt.links.new(bc_src, mix_h.inputs["Color1"])
            nt.links.new(streak_fac[0], mix_h.inputs["Color2"])
            combined_height = mix_h.outputs["Color"]

        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs["Fac"].default_value = 1.0
        mix.inputs["Color2"].default_value = color_lin
        nt.links.new(grain_src, mix.inputs["Color1"])

        mix_ao = nt.nodes.new("ShaderNodeMixRGB")
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs["Fac"].default_value = 1.0
        nt.links.new(mix.outputs["Color"], mix_ao.inputs["Color1"])
        nt.links.new(ao_mr.outputs["Result"], mix_ao.inputs["Color2"])
        nt.links.new(mix_ao.outputs["Color"], bc_sock)
    else:
        mix_ao = nt.nodes.new("ShaderNodeMixRGB")
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs["Fac"].default_value = 1.0
        mix_ao.inputs["Color1"].default_value = color_lin
        nt.links.new(ao_mr.outputs["Result"], mix_ao.inputs["Color2"])
        nt.links.new(mix_ao.outputs["Color"], bc_sock)

    # Roughness calibrado sobre mapa de BlenderKit + variación direccional de cepillado
    r_sock = bsdf.inputs["Roughness"]
    if r_sock.is_linked:
        r_src = r_sock.links[0].from_socket
        nt.links.remove(r_sock.links[0])
        r_mr = nt.nodes.new("ShaderNodeMapRange")
        r_mr.inputs["From Min"].default_value = 0.16
        r_mr.inputs["From Max"].default_value = 0.30
        r_mr.inputs["To Min"].default_value = rough_range[0]
        r_mr.inputs["To Max"].default_value = rough_range[1]
        nt.links.new(r_src, r_mr.inputs["Value"])

        if streak_fac is not None:
            sr_mr = nt.nodes.new("ShaderNodeMapRange")
            sr_mr.inputs["From Min"].default_value = 0.35
            sr_mr.inputs["From Max"].default_value = 0.65
            sr_mr.inputs["To Min"].default_value = rough_range[0]
            sr_mr.inputs["To Max"].default_value = rough_range[1]
            nt.links.new(streak_fac[0], sr_mr.inputs["Value"])

            r_blend = nt.nodes.new("ShaderNodeMixRGB")
            r_blend.blend_type = "MIX"
            r_blend.inputs["Fac"].default_value = 0.35
            nt.links.new(r_mr.outputs["Result"], r_blend.inputs["Color1"])
            nt.links.new(sr_mr.outputs["Result"], r_blend.inputs["Color2"])
            nt.links.new(r_blend.outputs["Color"], r_sock)
        else:
            nt.links.new(r_mr.outputs["Result"], r_sock)

    # Normal Map + micro-bump direccional + ShaderNodeBevel CNC para brillo metálico en aristas
    normal_map = next((n for n in nt.nodes if n.type == "NORMAL_MAP"), None)
    bevel_node = nt.nodes.new("ShaderNodeBevel")
    bevel_node.samples = 4
    bevel_node.inputs["Radius"].default_value = 0.0014

    n_sock = bsdf.inputs["Normal"]
    for lk in list(n_sock.links):
        nt.links.remove(lk)

    if normal_map is not None:
        normal_map.inputs["Strength"].default_value = 1.40
        if combined_height is not None:
            bump = nt.nodes.new("ShaderNodeBump")
            bump.inputs["Strength"].default_value = 0.11
            bump.inputs["Distance"].default_value = 0.001
            nt.links.new(combined_height, bump.inputs["Height"])
            nt.links.new(normal_map.outputs["Normal"], bump.inputs["Normal"])
            nt.links.new(bump.outputs["Normal"], bevel_node.inputs["Normal"])
        else:
            nt.links.new(normal_map.outputs["Normal"], bevel_node.inputs["Normal"])
    nt.links.new(bevel_node.outputs["Normal"], n_sock)

    return mat


def px_to_world_fn(global_bbox: list[int], target_width_m: float):
    x0, y0, x1, y1 = global_bbox
    scale = target_width_m / float(x1 - x0)
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)

    def conv(px: float, py: float) -> tuple[float, float]:
        return ((px - cx) * scale, (cy - py) * scale)

    return conv, scale


def project_clean_uvs(
    mesh: bpy.types.Mesh,
    scale: float = 1.0,
    rot_deg: float = 0.0,
    polar_center_xz: tuple[float, float] | None = None,
) -> None:
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_layer = bm.loops.layers.uv.get("UVMap") or bm.loops.layers.uv.new("UVMap")
    ca = math.cos(math.radians(rot_deg))
    sa = math.sin(math.radians(rot_deg))

    for face in bm.faces:
        n = face.normal
        if polar_center_xz is not None and abs(n.y) >= 0.45:
            cx, cz = polar_center_xz
            for loop in face.loops:
                co = loop.vert.co
                dx = co.x - cx
                dz = co.z - cz
                r = math.hypot(dx, dz)
                th = math.atan2(dz, dx)
                # U sigue el arco circunferencial, V es el radio -> veta cepillada curva
                loop[uv_layer].uv = (th * r * scale, r * scale)
        elif abs(n.y) >= 0.45:
            for loop in face.loops:
                co = loop.vert.co
                u = (co.x * ca - co.z * sa) * scale
                v = (co.x * sa + co.z * ca) * scale
                loop[uv_layer].uv = (u + 0.5, v + 0.5)
        else:
            use_x = abs(n.z) >= abs(n.x)
            for loop in face.loops:
                co = loop.vert.co
                u = (co.x if use_x else co.z) * scale
                v = co.y * scale
                loop[uv_layer].uv = (u + 0.5, v + 0.5)

    bm.to_mesh(mesh)
    bm.free()


def apply_cad_extrude_and_chamfer(
    mesh: bpy.types.Mesh,
    depth: float,
    bevel_w: float,
    uv_scale: float = 1.0,
    uv_rot_deg: float = 0.0,
    polar_center_xz: tuple[float, float] | None = None,
) -> None:
    """Extruye una malla 2D plana en XZ hacia -Y y aplica bisel CAD exacto a 45° en el frente."""
    bm = bmesh.new()
    bm.from_mesh(mesh)

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0015)
    # Disolver triángulos coplanares internos y vértices casi colineales en tramos rectos
    bmesh.ops.dissolve_limit(
        bm, angle_limit=math.radians(1.5), verts=bm.verts, edges=bm.edges
    )

    # Colocar en plano XZ (Y=0) y asegurar normales hacia -Y
    for v in bm.verts:
        v.co = Vector((v.co.x, 0.0, v.co.y))
    bm.normal_update()
    for f in bm.faces:
        if f.normal.y > 0.0:
            bmesh.ops.reverse_faces(bm, faces=[f])

    # Extruir región frontal hacia -Y (trasera queda exactamente en Y=0.0)
    ret = bmesh.ops.extrude_face_region(bm, geom=list(bm.faces))
    ext_verts = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, verts=ext_verts, vec=(0.0, -depth, 0.0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # Seleccionar ÚNICAMENTE aristas del perímetro frontal (entre cara frontal y pared lateral)
    front_edges = [
        e for e in bm.edges
        if len(e.link_faces) == 2
        and any(f.normal.y < -0.90 for f in e.link_faces)
        and any(abs(f.normal.y) < 0.25 for f in e.link_faces)
    ]
    if front_edges and bevel_w > 1e-5:
        bmesh.ops.bevel(
            bm,
            geom=front_edges,
            offset=bevel_w,
            offset_type="OFFSET",
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
            loop_slide=False,
        )
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    bm.to_mesh(mesh)
    bm.free()

    # Validar que el bisel no haya colapsado por clamp_overlap
    if bevel_w > 1e-5:
        bevel_faces = [p for p in mesh.polygons if -0.90 < p.normal.y < -0.25]
        assert bevel_faces, f"{mesh.name}: sin caras de bisel tras bevel_w={bevel_w}"
        y_spans = sorted(
            max(mesh.vertices[vi].co.y for vi in p.vertices)
            - min(mesh.vertices[vi].co.y for vi in p.vertices)
            for p in bevel_faces
        )
        med_span = y_spans[len(y_spans) // 2]
        assert med_span >= 0.40 * bevel_w, (
            f"{mesh.name}: bisel colapsado (med_span={med_span:.5f} < 40% de {bevel_w:.5f})"
        )

    # Regla crítica hard-surface: caras frontales/traseras 100% planas (cero arrugas)
    for p in mesh.polygons:
        p.use_smooth = abs(p.normal.y) <= 0.92
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(26.0)

    project_clean_uvs(
        mesh, scale=uv_scale, rot_deg=uv_rot_deg, polar_center_xz=polar_center_xz
    )


def build_cad_shape(
    shape_dict: dict,
    conv,
    depth: float,
    bevel_w: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
    uv_rot_deg: float = 0.0,
) -> bpy.types.Object:
    name = shape_dict["name"]
    cd = bpy.data.curves.new(name, type="CURVE")
    cd.dimensions = "2D"
    cd.fill_mode = "BOTH"

    def add_poly_ring(pts_px):
        sp = cd.splines.new("POLY")
        sp.use_cyclic_u = True
        sp.points.add(len(pts_px) - 1)
        for i, (px, py) in enumerate(pts_px):
            wx, wz = conv(px, py)
            sp.points[i].co = (wx, wz, 0.0, 1.0)

    add_poly_ring(shape_dict["exterior"])
    for hole in shape_dict.get("holes", []):
        add_poly_ring(hole)

    tmp_obj = bpy.data.objects.new(name + "_tmp", cd)
    col.objects.link(tmp_obj)
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(tmp_obj.evaluated_get(deps))
    mesh.name = name

    bpy.data.objects.remove(tmp_obj, do_unlink=True)
    bpy.data.curves.remove(cd)

    polar_xz = None
    if "polar_center" in shape_dict:
        pcx, pcy = shape_dict["polar_center"]
        polar_xz = conv(pcx, pcy)

    apply_cad_extrude_and_chamfer(
        mesh,
        depth=depth,
        bevel_w=bevel_w,
        uv_scale=1.0,
        uv_rot_deg=uv_rot_deg,
        polar_center_xz=polar_xz,
    )

    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(mat)
    return obj


def build_beveled_arc_ribbon(
    shape_dict: dict,
    conv,
    scale: float,
    depth: float,
    bevel_w: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
) -> bpy.types.Object:
    """Construye un arco concéntrico 3D en quads puros con bisel a 45° y UVs polares tangentes."""
    name = shape_dict["name"]
    pd = shape_dict["polar_data"]
    wcx, wcz = conv(pd["cx"], pd["cy"])
    thetas = pd["thetas"]
    r_outer = [r * scale for r in pd["r_outer"]]
    r_inner = [r * scale for r in pd["r_inner"]]

    bm = bmesh.new()
    rings = []
    for th, ro, ri in zip(thetas, r_outer, r_inner):
        b = min(bevel_w, 0.34 * max(0.001, ro - ri))
        d_side = max(0.002, depth - b)
        c, s = math.cos(th), -math.sin(th)
        v_bo = bm.verts.new((wcx + ro * c, 0.0, wcz + ro * s))
        v_so = bm.verts.new((wcx + ro * c, -d_side, wcz + ro * s))
        v_fo = bm.verts.new((wcx + (ro - b) * c, -depth, wcz + (ro - b) * s))
        v_fi = bm.verts.new((wcx + (ri + b) * c, -depth, wcz + (ri + b) * s))
        v_si = bm.verts.new((wcx + ri * c, -d_side, wcz + ri * s))
        v_bi = bm.verts.new((wcx + ri * c, 0.0, wcz + ri * s))
        rings.append((v_bo, v_so, v_fo, v_fi, v_si, v_bi))

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        for k in range(6):
            nk = (k + 1) % 6
            bm.faces.new((r0[k], r0[nk], r1[nk], r1[k]))

    # Tapas limpias en los extremos (sin auto-intersección)
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(list(rings[-1]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    for p in mesh.polygons:
        p.use_smooth = abs(p.normal.y) <= 0.92
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(26.0)

    project_clean_uvs(mesh, scale=1.0, polar_center_xz=(wcx, wcz))

    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(mat)
    return obj


def build_dome_rivet(
    name: str,
    wx: float,
    wz: float,
    radius: float,
    y_surface: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
) -> bpy.types.Object:
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=14, radius=radius)
    to_del = [v for v in bm.verts if v.co.z < -radius * 0.10]
    bmesh.ops.delete(bm, geom=to_del, context="VERTS")
    y_scale = 0.0085 / max(radius, 1e-4)
    for v in bm.verts:
        y_off = -max(0.0, v.co.z) * y_scale
        v.co = Vector((wx + v.co.x, y_surface + y_off + 0.0006, wz + v.co.y))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(45.0)
    project_clean_uvs(mesh, scale=2.0)

    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(mat)
    return obj


def build_3d_star(
    name: str,
    wx: float,
    wz: float,
    outer_r: float,
    y_base: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
    rot_deg: float = 0.0,
) -> bpy.types.Object:
    """Estrella metálica de 5 puntas con frente 100% plano y bisel perimetral limpio a 45°."""
    inner_r = outer_r * 0.41
    depth_star = 0.0045
    y_front = y_base - depth_star
    bevel_star = min(0.0009, outer_r * 0.08)

    bm = bmesh.new()
    ring_back = []
    ring_mid = []
    ring_front = []
    out_f = max(0.0008, outer_r - bevel_star * 1.6)
    in_f = max(0.0004, inner_r - bevel_star * 1.1)

    for i in range(10):
        ang = math.radians(90.0 + rot_deg + i * 36.0)
        ca, sa = math.cos(ang), math.sin(ang)
        r_full = outer_r if i % 2 == 0 else inner_r
        r_top = out_f if i % 2 == 0 else in_f
        ring_back.append(bm.verts.new((wx + r_full * ca, y_base + 0.001, wz + r_full * sa)))
        ring_mid.append(bm.verts.new((wx + r_full * ca, y_front + bevel_star, wz + r_full * sa)))
        ring_front.append(bm.verts.new((wx + r_top * ca, y_front, wz + r_top * sa)))

    for i in range(10):
        ni = (i + 1) % 10
        bm.faces.new((ring_mid[i], ring_back[i], ring_back[ni], ring_mid[ni]))
        bm.faces.new((ring_front[i], ring_mid[i], ring_mid[ni], ring_front[ni]))
    bm.faces.new(ring_front)
    bm.faces.new(list(reversed(ring_back)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = False
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(25.0)
    project_clean_uvs(mesh, scale=2.0)

    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(mat)
    return obj


def build_origami_jet(
    shape_dict: dict,
    conv,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
) -> bpy.types.Object:
    pts = [conv(px, py) for px, py in shape_dict["exterior"]]
    nose = max(pts, key=lambda p: p[0])
    top_wing = max(pts, key=lambda p: p[1])
    bot_wing = min(pts, key=lambda p: p[1])

    mid_z = 0.5 * (top_wing[1] + bot_wing[1])
    notch_candidates = [p for p in pts if abs(p[1] - mid_z) < 0.08 and p[0] < nose[0] - 0.05]
    tail_c = max(notch_candidates, key=lambda p: p[0]) if notch_candidates else (
        0.5 * (top_wing[0] + bot_wing[0]) + 0.02,
        mid_z,
    )

    upper_in = (0.58 * tail_c[0] + 0.42 * top_wing[0], 0.58 * tail_c[1] + 0.42 * top_wing[1])
    lower_in = (0.58 * tail_c[0] + 0.42 * bot_wing[0], 0.58 * tail_c[1] + 0.42 * bot_wing[1])
    spine_mid = (0.55 * nose[0] + 0.45 * tail_c[0], 0.55 * nose[1] + 0.45 * tail_c[1])

    bm = bmesh.new()
    v_nose = bm.verts.new((nose[0], -0.028, nose[1]))
    v_spine = bm.verts.new((spine_mid[0], -0.048, spine_mid[1]))
    v_tail = bm.verts.new((tail_c[0], -0.032, tail_c[1]))
    v_top = bm.verts.new((top_wing[0], -0.020, top_wing[1]))
    v_bot = bm.verts.new((bot_wing[0], -0.020, bot_wing[1]))
    v_uin = bm.verts.new((upper_in[0], -0.036, upper_in[1]))
    v_lin = bm.verts.new((lower_in[0], -0.036, lower_in[1]))

    b_nose = bm.verts.new((nose[0], 0.0, nose[1]))
    b_top = bm.verts.new((top_wing[0], 0.0, top_wing[1]))
    b_uin = bm.verts.new((upper_in[0], 0.0, upper_in[1]))
    b_tail = bm.verts.new((tail_c[0], 0.0, tail_c[1]))
    b_lin = bm.verts.new((lower_in[0], 0.0, lower_in[1]))
    b_bot = bm.verts.new((bot_wing[0], 0.0, bot_wing[1]))

    bm.faces.new((v_nose, v_top, v_uin, v_spine))
    bm.faces.new((v_spine, v_uin, v_tail))
    bm.faces.new((v_nose, v_spine, v_lin, v_bot))
    bm.faces.new((v_spine, v_tail, v_lin))

    perim_f = [v_nose, v_top, v_uin, v_tail, v_lin, v_bot]
    perim_b = [b_nose, b_top, b_uin, b_tail, b_lin, b_bot]
    for i in range(len(perim_f)):
        ni = (i + 1) % len(perim_f)
        bm.faces.new((perim_f[i], perim_b[i], perim_b[ni], perim_f[ni]))
    bm.faces.new(list(reversed(perim_b)))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new("IUAC_Avion_Origami")
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = False
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(24.0)
    project_clean_uvs(mesh, scale=1.5, rot_deg=15.0)

    obj = bpy.data.objects.new("IUAC_Avion_Origami", mesh)
    col.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(mat)
    return obj


def build_subtitle_line(
    sub_dict: dict,
    conv,
    depth: float,
    bevel_w: float,
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
) -> bpy.types.Object:
    name = sub_dict["name"]
    text_str = sub_dict["text"]
    x0, y0, x1, y1 = sub_dict["bbox"]
    wx0, wz1 = conv(x0, y0)
    wx1, wz0 = conv(x1, y1)
    target_w = wx1 - wx0
    target_h = wz1 - wz0
    target_cx = 0.5 * (wx0 + wx1)
    target_cz = 0.5 * (wz0 + wz1)

    font_path = FONT_ARIAL_NB if FONT_ARIAL_NB.exists() else FONT_ARIAL_BD
    fnt = bpy.data.fonts.load(str(font_path))

    # Paso 1: medir tamaño natural sin extrusión para calcular escala uniforme limpia
    cd = bpy.data.curves.new(name, type="FONT")
    cd.body = text_str
    cd.font = fnt
    cd.size = target_h * 1.35
    cd.space_character = 1.05
    cd.extrude = 0.0
    cd.bevel_depth = 0.0

    tmp = bpy.data.objects.new(name + "_tmp", cd)
    col.objects.link(tmp)
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    m_measure = bpy.data.meshes.new_from_object(tmp.evaluated_get(deps))
    xs = [v.co.x for v in m_measure.vertices]
    ys = [v.co.y for v in m_measure.vertices]
    cur_w = max(xs) - min(xs)
    cur_h = max(ys) - min(ys)
    bpy.data.meshes.remove(m_measure)

    # Escala uniforme (sin aplastar letras) + bisel y extrusión reales en metros
    uni_s = min(target_w / max(cur_w, 1e-5), target_h / max(cur_h, 1e-5))
    cd.size = cd.size * uni_s
    cd.extrude = max(0.002, 0.5 * depth - bevel_w)
    cd.bevel_depth = bevel_w
    cd.bevel_resolution = 1

    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(tmp.evaluated_get(deps))
    mesh.name = name

    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.curves.remove(cd)

    # Rotar de XY (extrusión Z) a XZ (extrusión -Y) y alinear trasera a Y = 0.0
    xs2 = [v.co.x for v in mesh.vertices]
    ys2 = [v.co.y for v in mesh.vertices]
    zs2 = [v.co.z for v in mesh.vertices]
    cur_cx = 0.5 * (min(xs2) + max(xs2))
    cur_cy = 0.5 * (min(ys2) + max(ys2))
    z_min = min(zs2)
    for v in mesh.vertices:
        v.co = Vector((
            target_cx + (v.co.x - cur_cx),
            -(v.co.z - z_min),
            target_cz + (v.co.y - cur_cy),
        ))

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    for p in mesh.polygons:
        p.use_smooth = abs(p.normal.y) <= 0.92
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(28.0)
    project_clean_uvs(mesh, scale=1.5)

    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(mat)
    return obj


def setup_studio_and_wall(scene: bpy.types.Scene) -> None:
    """Pared arquitectónica blanca, iluminación softbox limpia y World suave sin bandas Wave."""
    col_env = crear_coleccion("Estudio_Pared")

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=3.4)
    mesh_w = bpy.data.meshes.new("Pared_Blanca_Arquitectonica")
    bm.to_mesh(mesh_w)
    bm.free()

    wall = bpy.data.objects.new("Pared_Blanca_Arquitectonica", mesh_w)
    wall.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    wall.location = (0.0, 0.001, 0.0)
    col_env.objects.link(wall)

    mat_w = bpy.data.materials.new("Pared_Blanca_Satinada")
    mat_w.use_nodes = True
    wnt = mat_w.node_tree
    wnt.nodes.clear()
    wout = wnt.nodes.new("ShaderNodeOutputMaterial")
    wbsdf = wnt.nodes.new("ShaderNodeBsdfPrincipled")
    wbsdf.inputs["Base Color"].default_value = (0.87, 0.86, 0.84, 1.0)
    wbsdf.inputs["Roughness"].default_value = 0.58
    wbsdf.inputs["Specular"].default_value = 0.30
    wnt.links.new(wbsdf.outputs["BSDF"], wout.inputs["Surface"])
    wall.data.materials.append(mat_w)

    # World de estudio fotográfico suave (gradiente vertical limpio sin Wave)
    world = bpy.data.worlds.new("Studio_Softbox_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp_w = nt.nodes.new("ShaderNodeMapping")
    mp_w.inputs["Rotation"].default_value = (math.radians(18.0), 0.0, 0.0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.12
    ramp.color_ramp.elements[0].color = (0.06, 0.07, 0.09, 1.0)
    e_mid = ramp.color_ramp.elements.new(0.45)
    e_mid.color = (0.52, 0.55, 0.60, 1.0)
    ramp.color_ramp.elements[2].position = 0.78
    ramp.color_ramp.elements[2].color = (1.35, 1.36, 1.40, 1.0)

    bg_refl = nt.nodes.new("ShaderNodeBackground")
    bg_refl.inputs["Strength"].default_value = 1.45

    bg_cam = nt.nodes.new("ShaderNodeBackground")
    bg_cam.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    bg_cam.inputs["Strength"].default_value = 3.5

    lp = nt.nodes.new("ShaderNodeLightPath")
    mix_s = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes.new("ShaderNodeOutputWorld")

    nt.links.new(tc.outputs["Generated"], mp_w.inputs["Vector"])
    nt.links.new(mp_w.outputs["Vector"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg_refl.inputs["Color"])
    nt.links.new(lp.outputs["Is Camera Ray"], mix_s.inputs["Fac"])
    nt.links.new(bg_refl.outputs["Background"], mix_s.inputs[1])
    nt.links.new(bg_cam.outputs["Background"], mix_s.inputs[2])
    nt.links.new(mix_s.outputs["Shader"], out.inputs["Surface"])

    def add_area(name: str, loc: tuple[float, float, float], tgt: tuple[float, float, float],
                 energy: float, size: float, color=(1.0, 0.99, 0.98)) -> None:
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = size
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        col_env.objects.link(lo)

    add_area("Luz_Softbox_TopLeft", (-2.2, -2.5, 2.0), (0.0, 0.0, 0.0), energy=260.0, size=2.6)
    add_area("Luz_Softbox_RightFill", (2.6, -2.4, -0.4), (0.0, 0.0, 0.0), energy=95.0, size=2.8, color=(0.96, 0.98, 1.0))
    add_area("Luz_Front_Fill", (0.0, -3.5, 0.4), (0.0, 0.0, 0.0), energy=180.0, size=4.5)
    add_area("Luz_Rim_Top", (0.0, -0.9, 2.5), (0.0, 0.0, 0.0), energy=140.0, size=1.8)

    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.refresh_devices()
    has_gpu = any(d.type in {"CUDA", "OPTIX", "HIP", "ONEAPI"} for d in prefs.devices)
    scene.cycles.device = "GPU" if has_gpu else "CPU"
    scene.cycles.samples = 64
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium High Contrast"
    scene.view_settings.exposure = 0.0


def sample_rear_pin_points(obj: bpy.types.Object, count: int = 2, min_dist: float = 0.08) -> list[tuple[float, float]]:
    """Obtiene puntos (x, z) garantizados dentro de la cara trasera (Y ≈ 0) para montar separadores."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    back_faces = [f for f in bm.faces if f.normal.y > 0.90]
    if back_faces:
        res = bmesh.ops.triangulate(bm, faces=back_faces)
        tris = [f for f in res["faces"] if f.is_valid]
    else:
        tris = []
    candidates = sorted(
        [(f.calc_area(), f.calc_center_median()) for f in tris if f.calc_area() > 1e-6],
        key=lambda item: item[0],
        reverse=True,
    )
    chosen: list[tuple[float, float]] = []
    for _, c in candidates:
        pt = (c.x, c.z)
        if all(math.hypot(pt[0] - q[0], pt[1] - q[1]) >= min_dist for q in chosen):
            chosen.append(pt)
            if len(chosen) >= count:
                break
    bm.free()
    return chosen


def build_standoff_pins(
    name: str,
    pin_xz: list[tuple[float, float]],
    mat: bpy.types.Material,
    col: bpy.types.Collection,
    parent: bpy.types.Object,
    pin_len: float = 0.015,
    radius: float = 0.009,
) -> bpy.types.Object:
    """Crea separadores cilíndricos de acero inoxidable ocultos detrás de las letras (Y = 0 .. +pin_len)."""
    bm = bmesh.new()
    segs = 14
    for px, pz in pin_xz:
        ring0 = []
        ring1 = []
        for i in range(segs):
            ang = 2.0 * math.pi * i / segs
            x = px + radius * math.cos(ang)
            z = pz + radius * math.sin(ang)
            ring0.append(bm.verts.new((x, -0.002, z)))
            ring1.append(bm.verts.new((x, pin_len, z)))
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((ring0[i], ring1[i], ring1[ni], ring0[ni]))
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = abs(p.normal.y) <= 0.90
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(35.0)
    project_clean_uvs(mesh, scale=2.0)

    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.parent = parent
    obj.data.materials.append(mat)
    return obj


def build_inac() -> None:
    limpiar_escena()
    data = json.loads((MAT_DIR / "inac_cad.json").read_text(encoding="utf-8"))
    conv, scale = px_to_world_fn(data["global_bbox"], data["target_width_m"])

    base_mat = cargar_brushed_metal_base()
    m_azul = crear_variante_metal_cepillado(
        base_mat, "BM_INAC_Azul",
        color_lin=(0.022, 0.105, 0.285, 1.0),
        diffuse_preview=(0.04, 0.14, 0.30, 1.0),
        uv_scale=0.85, rough_range=(0.13, 0.26), anisotropic=0.82, uv_rot_deg=15.0,
    )
    m_rojo = crear_variante_metal_cepillado(
        base_mat, "BM_INAC_Rojo",
        color_lin=(0.45, 0.020, 0.024, 1.0),
        diffuse_preview=(0.48, 0.04, 0.05, 1.0),
        uv_scale=0.85, rough_range=(0.13, 0.26), anisotropic=0.82, uv_rot_deg=25.0,
    )
    m_dorado = crear_variante_metal_cepillado(
        base_mat, "BM_INAC_Dorado",
        color_lin=(0.78, 0.56, 0.11, 1.0),
        diffuse_preview=(0.68, 0.48, 0.10, 1.0),
        uv_scale=0.85, rough_range=(0.13, 0.25), anisotropic=0.82, uv_rot_deg=20.0,
    )
    m_plata = crear_variante_metal_cepillado(
        base_mat, "BM_INAC_Plata",
        color_lin=(0.88, 0.90, 0.93, 1.0),
        diffuse_preview=(0.85, 0.86, 0.88, 1.0),
        uv_scale=1.2, rough_range=(0.18, 0.28), anisotropic=0.45,
    )
    bpy.data.materials.remove(base_mat)

    col = crear_coleccion("Logo_INAC_3D")
    root = bpy.data.objects.new("Logo_INAC_Root", None)
    col.objects.link(root)

    pin_pts: list[tuple[float, float]] = []
    for s in data["shapes"]:
        n = s["name"]
        if n == "INAC_Ala_Azul":
            o = build_cad_shape(s, conv, depth=0.046, bevel_w=0.010, mat=m_azul, col=col, parent=root, uv_rot_deg=28.0)
            pin_pts.extend(sample_rear_pin_points(o, count=3, min_dist=0.14))
        elif n.startswith("INAC_Letra_"):
            o = build_cad_shape(s, conv, depth=0.040, bevel_w=0.011, mat=m_azul, col=col, parent=root, uv_rot_deg=8.0)
            pin_pts.extend(sample_rear_pin_points(o, count=2, min_dist=0.09))
        elif n.startswith("INAC_Barra_Dorada"):
            o = build_cad_shape(s, conv, depth=0.030, bevel_w=0.008, mat=m_dorado, col=col, parent=root, uv_rot_deg=32.0)
            pin_pts.extend(sample_rear_pin_points(o, count=1, min_dist=0.08))
        elif n.startswith("INAC_Barra_Roja"):
            o = build_cad_shape(s, conv, depth=0.030, bevel_w=0.008, mat=m_rojo, col=col, parent=root, uv_rot_deg=32.0)
            pin_pts.extend(sample_rear_pin_points(o, count=1, min_dist=0.08))

    if pin_pts:
        build_standoff_pins("INAC_Separadores_Traseros", pin_pts, mat=m_plata, col=col, parent=root)

    for idx, rv in enumerate(data["rivets"], start=1):
        wx, wz = conv(rv["cx"], rv["cy"])
        r_m = rv["r"] * scale * 1.18
        build_dome_rivet(
            f"INAC_Remache_{idx:02d}", wx, wz, r_m, y_surface=-0.046,
            mat=m_plata, col=col, parent=root,
        )

    setup_studio_and_wall(bpy.context.scene)
    bpy.ops.file.pack_all()
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    OUT_INAC_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_INAC_BLEND.resolve()))
    print(f"[OK] Guardado {OUT_INAC_BLEND} (con {len(pin_pts)} separadores CNC)")


def build_iuac() -> None:
    limpiar_escena()
    data = json.loads((MAT_DIR / "iuac_cad.json").read_text(encoding="utf-8"))
    conv, scale = px_to_world_fn(data["global_bbox"], data["target_width_m"])

    base_mat = cargar_brushed_metal_base()
    m_rojo = crear_variante_metal_cepillado(
        base_mat, "BM_IUAC_Rojo",
        color_lin=(0.48, 0.028, 0.022, 1.0),
        diffuse_preview=(0.50, 0.06, 0.05, 1.0),
        uv_scale=0.85, rough_range=(0.13, 0.26), anisotropic=0.82, uv_rot_deg=10.0,
    )
    m_dorado = crear_variante_metal_cepillado(
        base_mat, "BM_IUAC_Dorado",
        color_lin=(0.76, 0.52, 0.095, 1.0),
        diffuse_preview=(0.68, 0.48, 0.10, 1.0),
        uv_scale=0.85, rough_range=(0.13, 0.25), anisotropic=0.82, uv_rot_deg=0.0,
    )
    m_azul_arco = crear_variante_metal_cepillado(
        base_mat, "BM_IUAC_Azul_Arco",
        color_lin=(0.022, 0.088, 0.245, 1.0),
        diffuse_preview=(0.03, 0.10, 0.25, 1.0),
        uv_scale=0.85, rough_range=(0.13, 0.26), anisotropic=0.82, uv_rot_deg=0.0,
    )
    m_azul_oscuro = crear_variante_metal_cepillado(
        base_mat, "BM_IUAC_Azul_Oscuro",
        color_lin=(0.025, 0.062, 0.145, 1.0),
        diffuse_preview=(0.03, 0.07, 0.16, 1.0),
        uv_scale=1.1, rough_range=(0.13, 0.25), anisotropic=0.78, uv_rot_deg=0.0,
    )
    m_plata = crear_variante_metal_cepillado(
        base_mat, "BM_IUAC_Plata",
        color_lin=(0.82, 0.84, 0.87, 1.0),
        diffuse_preview=(0.85, 0.86, 0.88, 1.0),
        uv_scale=1.2, rough_range=(0.18, 0.28), anisotropic=0.45,
    )
    bpy.data.materials.remove(base_mat)

    col = crear_coleccion("Logo_IUAC_3D")
    root = bpy.data.objects.new("Logo_IUAC_Root", None)
    col.objects.link(root)

    pin_pts: list[tuple[float, float]] = []
    for s in data["shapes"]:
        n = s["name"]
        if n.startswith("IUAC_Letra_"):
            o = build_cad_shape(s, conv, depth=0.048, bevel_w=0.013, mat=m_rojo, col=col, parent=root, uv_rot_deg=5.0)
            pin_pts.extend(sample_rear_pin_points(o, count=2, min_dist=0.12))
        elif n == "IUAC_Arco_Dorado":
            build_beveled_arc_ribbon(s, conv, scale, depth=0.038, bevel_w=0.0065, mat=m_dorado, col=col, parent=root)
        elif n == "IUAC_Arco_Azul":
            o = build_beveled_arc_ribbon(s, conv, scale, depth=0.038, bevel_w=0.0065, mat=m_azul_arco, col=col, parent=root)
            pin_pts.extend(sample_rear_pin_points(o, count=3, min_dist=0.22))
        elif n == "IUAC_Arco_Rojo":
            build_beveled_arc_ribbon(s, conv, scale, depth=0.038, bevel_w=0.0065, mat=m_rojo, col=col, parent=root)
        elif n == "IUAC_Avion_Origami":
            o = build_origami_jet(s, conv, mat=m_azul_oscuro, col=col, parent=root)
            pin_pts.extend(sample_rear_pin_points(o, count=1, min_dist=0.05))

    if pin_pts:
        build_standoff_pins("IUAC_Separadores_Traseros", pin_pts, mat=m_plata, col=col, parent=root)

    arc_blue = next(s for s in data["shapes"] if s["name"] == "IUAC_Arco_Azul")
    pd_blue = arc_blue["polar_data"]
    pcx, pcy = pd_blue["cx"], pd_blue["cy"]
    thetas_b = pd_blue["thetas"]

    for idx, st in enumerate(data["stars"], start=1):
        th = math.atan2(st["cy"] - pcy, st["cx"] - pcx)
        if th < 0.0:
            th += 2.0 * math.pi
        k = min(range(len(thetas_b)), key=lambda i: abs(thetas_b[i] - th))
        ro_px = pd_blue["r_outer"][k]
        ri_px = pd_blue["r_inner"][k]
        r_mid_px = 0.5 * (ro_px + ri_px)
        w_m = (ro_px - ri_px) * scale
        wx, wz = conv(pcx + r_mid_px * math.cos(th), pcy + r_mid_px * math.sin(th))
        r_m = min(st["r"] * scale * 1.04, 0.36 * w_m)
        build_3d_star(
            f"IUAC_Estrella_{idx:02d}", wx, wz, r_m, y_base=-0.038,
            mat=m_plata, col=col, parent=root,
        )

    for sub in data["subtitle_lines"]:
        build_subtitle_line(
            sub, conv, depth=0.016, bevel_w=0.0022,
            mat=m_azul_oscuro, col=col, parent=root,
        )

    setup_studio_and_wall(bpy.context.scene)
    bpy.ops.file.pack_all()
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    OUT_IUAC_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_IUAC_BLEND.resolve()))
    print(f"[OK] Guardado {OUT_IUAC_BLEND} (con {len(pin_pts)} separadores CNC)")


def main() -> None:
    import sys
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    if "--only-inac" in args:
        build_inac()
    elif "--only-iuac" in args:
        build_iuac()
    else:
        build_inac()
        build_iuac()


if __name__ == "__main__":
    main()
