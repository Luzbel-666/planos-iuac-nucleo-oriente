import bpy
import bmesh
import math
import numpy as np
from mathutils import Vector
from pathlib import Path

# ==========================================================
# PARÁMETROS AJUSTABLES PARA EL LOOP DE QA (metros / grados)
# ==========================================================
CFG = {
    # Mesa
    "mesa_ancho": 0.70,
    "mesa_prof": 0.50,
    "mesa_alto": 0.74,
    "tablero_grosor": 0.024,
    "tablero_voladizo": 0.025,
    "pata_lado": 0.028,
    "faldon_alto": 0.044,
    "nivelador_pad_r": 0.015,
    "nivelador_pad_h": 0.007,
    "nivelador_stem_r": 0.0055,
    "nivelador_stem_h": 0.011,

    # Silla (mirando hacia +Y, parcialmente metida bajo la mesa: ~13 cm bajo el tablero)
    "silla_offset_y": -0.335,
    "asiento_ancho": 0.422,
    "asiento_prof": 0.430,
    "asiento_grosor": 0.046,
    "asiento_centro_z": 0.438,
    "respaldo_ancho": 0.440,
    "respaldo_alto": 0.324,
    "respaldo_grosor": 0.042,
    "respaldo_centro_y_rel": -0.258,
    "respaldo_centro_z": 0.677,
    "respaldo_inclinacion_deg": 11.0,
    "silla_tubo_r": 0.013,
    "silla_marco_x": 0.221,
    "pata_front_top_y": 0.125,
    "pata_front_bot_y": 0.200,
    "pata_back_top_y": -0.145,
    "pata_back_bot_y": -0.296,
    "soporte_resp_x": 0.192,
}

RUTA_BLEND = Path("escenas/assets/models/mobiliario/unidad_mesa_silla.blend")
RUTA_GLB = Path("escenas/assets/models/mobiliario/unidad_mesa_silla.glb")


def limpiar_escena():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def crear_coleccion(nombre):
    col = bpy.data.collections.new(nombre)
    bpy.context.scene.collection.children.link(col)
    return col


# ==========================================================
# TEXTURA PROCEDURAL EMPAQUETADA DE TELA TEJIDA (TWILL / MALLA)
# ==========================================================
def crear_imagen_tejido_antracita(nombre="Tex_Tela_Antracita", res=256):
    """Genera una textura tileable de tejido diagonal/sarga gris antracita."""
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    # Dos familias de hilos cruzados en diagonal (efecto malla/sarga visible en referencia)
    freq = 2.0 * math.pi * 16.0 / res
    u1 = (xx + yy) * freq
    u2 = (xx - yy) * freq
    hilo1 = 0.5 + 0.5 * np.sin(u1)
    hilo2 = 0.5 + 0.5 * np.sin(u2)
    # Entrelazado alternado
    patron = 0.55 * np.maximum(hilo1, hilo2) + 0.45 * (hilo1 * hilo2)

    # Variación sutil de fibra
    rng = np.random.default_rng(42)
    grano = rng.normal(0.0, 0.035, (res, res)).astype(np.float32)
    patron = np.clip(patron + grano, 0.0, 1.0)

    # Colores sRGB en el rango carbón/antracita (ni negro plano ni gris claro)
    base_dark = np.array([0.075, 0.077, 0.082], dtype=np.float32)
    base_light = np.array([0.165, 0.168, 0.176], dtype=np.float32)
    rgb = base_dark[None, None, :] + patron[:, :, None] * (base_light - base_dark)[None, None, :]

    rgba = np.ones((res, res, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0.0, 1.0)

    img = bpy.data.images.new(nombre, width=res, height=res, alpha=False)
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img


def crear_imagen_tejido_bump(nombre="Tex_Tela_Bump", res=256):
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    freq = 2.0 * math.pi * 16.0 / res
    hilo1 = 0.5 + 0.5 * np.sin((xx + yy) * freq)
    hilo2 = 0.5 + 0.5 * np.sin((xx - yy) * freq)
    altura = np.clip(0.55 * np.maximum(hilo1, hilo2) + 0.45 * (hilo1 * hilo2), 0.0, 1.0)

    rgba = np.ones((res, res, 4), dtype=np.float32)
    rgba[:, :, 0] = altura
    rgba[:, :, 1] = altura
    rgba[:, :, 2] = altura

    img = bpy.data.images.new(nombre, width=res, height=res, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img


# ==========================================================
# MATERIALES BLENDER 3.6 LTS (con diffuse_color para Workbench)
# ==========================================================
def mat_madera_roble():
    mat = bpy.data.materials.new("Madera_Roble_Claro")
    mat.diffuse_color = (0.62, 0.43, 0.24, 1.0)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.44
    bsdf.inputs["Specular"].default_value = 0.32  # Blender 3.6

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    # Escala menor en X = veta alargada horizontalmente a lo ancho (eje X)
    mp.inputs["Scale"].default_value = (0.65, 18.0, 18.0)

    noise_main = nt.nodes.new("ShaderNodeTexNoise")
    noise_main.inputs["Scale"].default_value = 5.2
    noise_main.inputs["Detail"].default_value = 10.0
    noise_main.inputs["Roughness"].default_value = 0.65
    noise_main.inputs["Distortion"].default_value = 0.90

    noise_fine = nt.nodes.new("ShaderNodeTexNoise")
    noise_fine.inputs["Scale"].default_value = 16.0
    noise_fine.inputs["Detail"].default_value = 6.0
    noise_fine.inputs["Roughness"].default_value = 0.58
    noise_fine.inputs["Distortion"].default_value = 0.30

    mix_tex = nt.nodes.new("ShaderNodeMixRGB")
    mix_tex.blend_type = "MIX"
    mix_tex.inputs["Fac"].default_value = 0.32

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.36
    ramp.color_ramp.elements[0].color = (0.24, 0.115, 0.040, 1.0)
    ramp.color_ramp.elements[1].position = 0.66
    ramp.color_ramp.elements[1].color = (0.45, 0.26, 0.108, 1.0)
    el_mid = ramp.color_ramp.elements.new(0.50)
    el_mid.color = (0.36, 0.195, 0.075, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.032
    bump.inputs["Distance"].default_value = 0.0012

    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise_main.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise_fine.inputs["Vector"])
    nt.links.new(noise_main.outputs["Fac"], mix_tex.inputs["Color1"])
    nt.links.new(noise_fine.outputs["Fac"], mix_tex.inputs["Color2"])
    nt.links.new(mix_tex.outputs["Color"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(mix_tex.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def mat_metal_negro():
    mat = bpy.data.materials.new("Metal_Negro_Mate")
    mat.diffuse_color = (0.015, 0.015, 0.017, 1.0)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.0025, 0.0025, 0.0028, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.06
    bsdf.inputs["Roughness"].default_value = 0.48
    bsdf.inputs["Specular"].default_value = 0.22

    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def mat_tela_antracita():
    mat = bpy.data.materials.new("Tela_Gris_Antracita")
    mat.diffuse_color = (0.055, 0.057, 0.060, 1.0)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.90
    bsdf.inputs["Specular"].default_value = 0.10
    bsdf.inputs["Sheen"].default_value = 0.16  # Blender 3.6
    bsdf.inputs["Sheen Tint"].default_value = 0.05

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (4.8, 4.8, 4.8)

    img_col = crear_imagen_tejido_antracita()
    tex_col = nt.nodes.new("ShaderNodeTexImage")
    tex_col.image = img_col

    img_bmp = crear_imagen_tejido_bump()
    tex_bmp = nt.nodes.new("ShaderNodeTexImage")
    tex_bmp.image = img_bmp

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.30
    bump.inputs["Distance"].default_value = 0.0018

    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex_col.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], tex_bmp.inputs["Vector"])
    nt.links.new(tex_col.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_bmp.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def mat_plastico_negro():
    mat = bpy.data.materials.new("Plastico_Negro")
    mat.diffuse_color = (0.015, 0.015, 0.015, 1.0)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.005, 0.005, 0.0055, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.48
    bsdf.inputs["Specular"].default_value = 0.25
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


# ==========================================================
# UTILIDADES GEOMÉTRICAS
# ==========================================================
def asignar_mat(obj, mat):
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def suavizar(mesh, deg=35.0):
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(deg)


def proyectar_uv_cubo(mesh, scale=1.0):
    """Genera UVs cúbicos limpios por normal de cara (para texturas de tejido y GLB)."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ay >= ax:
                u, v = co.x * scale, co.z * scale
            else:
                u, v = co.y * scale, co.z * scale
            loop[uv_layer].uv = (u + 0.5, v + 0.5)
    bm.to_mesh(mesh)
    bm.free()


def proyectar_rectangulo_redondeado(u, v, hx, hv, r_corner):
    """Mapea (u, v) en [-1, 1]^2 sobre un rectángulo con arcos circulares suaves."""
    s = max(abs(u), abs(v))
    if s < 1e-6:
        return 0.0, 0.0
    bu = u / s
    bv = v / s
    bx = bu * hx
    bz = bv * hv
    cx = max(-(hx - r_corner), min(hx - r_corner, bx))
    cz = max(-(hv - r_corner), min(hv - r_corner, bz))
    dx = bx - cx
    dz = bz - cz
    dist = math.hypot(dx, dz)
    if dist > 1e-6:
        bx = cx + (dx / dist) * r_corner
        bz = cz + (dz / dist) * r_corner
    return s * bx, s * bz


def crear_caja(nombre, dims, centro, mat, col, radio_z=0.0, bisel=0.0018):
    sx, sy, sz = dims
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)

    if radio_z > 0.0:
        aristas = [
            e for e in bm.edges
            if abs(e.verts[0].co.x - e.verts[1].co.x) < 1e-4
            and abs(e.verts[0].co.y - e.verts[1].co.y) < 1e-4
        ]
        bmesh.ops.bevel(
            bm, geom=aristas, offset=radio_z, offset_type="OFFSET",
            segments=5, profile=0.5, affect="EDGES", clamp_overlap=True
        )

    mesh = bpy.data.meshes.new(nombre)
    bm.to_mesh(mesh)
    bm.free()
    suavizar(mesh)

    obj = bpy.data.objects.new(nombre, mesh)
    obj.location = centro
    col.objects.link(obj)
    asignar_mat(obj, mat)

    if bisel > 0.0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bisel
        mod.segments = 2
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(30.0)
    return obj


def crear_cilindro(nombre, radio, alto, centro, mat, col, segs=20, rot_euler=(0.0, 0.0, 0.0)):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radio, radius2=radio, depth=alto
    )
    mesh = bpy.data.meshes.new(nombre)
    bm.to_mesh(mesh)
    bm.free()
    suavizar(mesh)
    obj = bpy.data.objects.new(nombre, mesh)
    obj.location = centro
    obj.rotation_euler = rot_euler
    col.objects.link(obj)
    asignar_mat(obj, mat)
    return obj


def crear_asiento_subsurf(nombre, dims, centro, mat, col, cascada_front=0.034):
    """Asiento ergonómico ISO con depresión central y salida delantera inclinada en cascada."""
    sx, sy, sz = dims
    us = [-1.0, -0.75, -0.50, -0.25, 0.0, 0.25, 0.50, 0.75, 1.0]
    vs = [-1.0, -0.75, -0.50, -0.25, 0.0, 0.22, 0.48, 0.74, 1.0]
    ws = [-1.0, -0.55, 0.0, 0.55, 1.0]
    nx, ny, nz = len(us) - 1, len(vs) - 1, len(ws) - 1
    hx, hy = sx * 0.5, sy * 0.5

    bm = bmesh.new()
    vmap = {}
    for ix, u in enumerate(us):
        for iy, v in enumerate(vs):
            for iz, w in enumerate(ws):
                if ix in (0, nx) or iy in (0, ny) or iz in (0, nz):
                    r_c = 0.056 if v >= 0.0 else 0.038
                    x, y = proyectar_rectangulo_redondeado(u, v, hx, hy, r_c)
                    s_rad = max(abs(u), abs(v))
                    # Adelgazamiento sutil en la punta delantera para un labio ergonómico limpio
                    taper_f = 1.0 - 0.18 * max(0.0, (v - 0.35) / 0.65) ** 2
                    z = w * (sz * 0.5) * (1.0 - 0.16 * (s_rad ** 4)) * taper_f

                    # Curva ergonómica característica en X (cuna)
                    u_n = x / hx
                    cuna_z = 0.0115 * (u_n ** 2) * (1.0 - 0.45 * (u_n ** 4)) * (1.0 - 0.35 * (v ** 2))
                    if w > 0.0:
                        z += cuna_z - 0.004 * (1.0 - u_n ** 2) * (1.0 - v ** 2)
                    elif w == 0.0:
                        z += 0.45 * cuna_z

                    # Salida delantera pronunciada e inclinada hacia abajo (cascada ergonómica)
                    if v > 0.18:
                        t_f = (v - 0.18) / 0.82
                        drop = cascada_front * (t_f ** 1.75) * (0.72 + 0.28 * max(0.0, w))
                        z -= drop
                        # Ligero avance natural del labio curvo hacia abajo
                        y -= 0.008 * (t_f ** 2) * max(0.0, -w)
                    vmap[(ix, iy, iz)] = bm.verts.new((x, y, z))

    def quad(a, b, c, d):
        bm.faces.new((vmap[a], vmap[b], vmap[c], vmap[d]))

    for iy in range(ny):
        for iz in range(nz):
            quad((0, iy, iz), (0, iy + 1, iz), (0, iy + 1, iz + 1), (0, iy, iz + 1))
            quad((nx, iy, iz), (nx, iy, iz + 1), (nx, iy + 1, iz + 1), (nx, iy + 1, iz))
    for ix in range(nx):
        for iz in range(nz):
            quad((ix, 0, iz), (ix, 0, iz + 1), (ix + 1, 0, iz + 1), (ix + 1, 0, iz))
            quad((ix, ny, iz), (ix + 1, ny, iz), (ix + 1, ny, iz + 1), (ix, ny, iz + 1))
    for ix in range(nx):
        for iy in range(ny):
            quad((ix, iy, 0), (ix + 1, iy, 0), (ix + 1, iy + 1, 0), (ix, iy + 1, 0))
            quad((ix, iy, nz), (ix, iy + 1, nz), (ix + 1, iy + 1, nz), (ix + 1, iy, nz))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(nombre)
    bm.to_mesh(mesh)
    bm.free()
    proyectar_uv_cubo(mesh, scale=2.2)
    for p in mesh.polygons:
        p.use_smooth = True

    obj = bpy.data.objects.new(nombre, mesh)
    obj.location = centro
    col.objects.link(obj)
    asignar_mat(obj, mat)

    sub = obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    return obj


def crear_respaldo_subsurf(nombre, dims, centro, mat, col, curv_y=0.032, abomb_y=0.008, rot_x_deg=11.0):
    """Respaldo ergonómico ISO con envolvimiento lateral y curva lumbar suave."""
    sx, sy, sz = dims
    us = [-1.0, -0.75, -0.50, -0.25, 0.0, 0.25, 0.50, 0.75, 1.0]
    vs = [-1.0, -0.55, 0.0, 0.55, 1.0]
    ws = [-1.0, -0.75, -0.50, -0.25, 0.0, 0.25, 0.50, 0.75, 1.0]
    nx, ny, nz = len(us) - 1, len(vs) - 1, len(ws) - 1
    hx, hz = sx * 0.5, sz * 0.5

    bm = bmesh.new()
    vmap = {}
    for ix, u in enumerate(us):
        for iy, v in enumerate(vs):
            for iz, w in enumerate(ws):
                if ix in (0, nx) or iy in (0, ny) or iz in (0, nz):
                    t_top = 0.5 * (w + 1.0)
                    r_c = 0.036 + (0.084 - 0.036) * (t_top ** 1.35)
                    x, z = proyectar_rectangulo_redondeado(u, w, hx, hz, r_c)
                    u_norm = x / hx
                    s_rad = max(abs(u), abs(w))

                    if w > 0.0:
                        z += 0.009 * w * (1.0 - u_norm ** 2)
                    elif w < 0.0:
                        # Suave curvatura inferior acompañando la depresión del asiento
                        z += 0.005 * (-w) * (u_norm ** 2)

                    # Envolvimiento lateral + ligera prominencia lumbar ergonómica
                    lumbar = 0.0085 * math.exp(-((w + 0.35) / 0.55) ** 2) * (1.0 - 0.5 * u_norm ** 2)
                    y = v * (sy * 0.5) * (1.0 - 0.14 * (s_rad ** 4)) + curv_y * (u_norm ** 2) + lumbar
                    if iy == ny and abomb_y != 0.0:
                        y += abomb_y * (1.0 - 0.85 * u_norm ** 2) * (1.0 - 0.85 * w ** 2)
                    if iy == 0:
                        y -= 0.003 * (1.0 - u_norm ** 2) * (1.0 - w ** 2)
                    vmap[(ix, iy, iz)] = bm.verts.new((x, y, z))

    def quad(a, b, c, d):
        bm.faces.new((vmap[a], vmap[b], vmap[c], vmap[d]))

    for iy in range(ny):
        for iz in range(nz):
            quad((0, iy, iz), (0, iy + 1, iz), (0, iy + 1, iz + 1), (0, iy, iz + 1))
            quad((nx, iy, iz), (nx, iy, iz + 1), (nx, iy + 1, iz + 1), (nx, iy + 1, iz))
    for ix in range(nx):
        for iz in range(nz):
            quad((ix, 0, iz), (ix, 0, iz + 1), (ix + 1, 0, iz + 1), (ix + 1, 0, iz))
            quad((ix, ny, iz), (ix + 1, ny, iz), (ix + 1, ny, iz + 1), (ix, ny, iz + 1))
    for ix in range(nx):
        for iy in range(ny):
            quad((ix, iy, 0), (ix + 1, iy, 0), (ix + 1, iy + 1, 0), (ix, iy + 1, 0))
            quad((ix, iy, nz), (ix, iy + 1, nz), (ix + 1, iy + 1, nz), (ix + 1, iy, nz))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(nombre)
    bm.to_mesh(mesh)
    bm.free()
    proyectar_uv_cubo(mesh, scale=2.2)
    for p in mesh.polygons:
        p.use_smooth = True

    obj = bpy.data.objects.new(nombre, mesh)
    obj.location = centro
    obj.rotation_euler = (math.radians(rot_x_deg), 0.0, 0.0)
    col.objects.link(obj)
    asignar_mat(obj, mat)

    sub = obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    return obj


def crear_tubo(nombre, puntos, radio, mat, col, radio_codo=0.036, pasos=10):
    pts = [Vector(p) for p in puntos]
    res = [pts[0]]
    for i in range(1, len(pts) - 1):
        p0, p1, p2 = pts[i - 1], pts[i], pts[i + 1]
        vin, vout = p1 - p0, p2 - p1
        d = min(radio_codo, vin.length * 0.45, vout.length * 0.45)
        q0 = p1 - vin.normalized() * d
        q2 = p1 + vout.normalized() * d
        for k in range(pasos + 1):
            t = k / pasos
            res.append(((1 - t) ** 2) * q0 + 2 * (1 - t) * t * p1 + (t ** 2) * q2)
    res.append(pts[-1])

    cd = bpy.data.curves.new(nombre, type="CURVE")
    cd.dimensions = "3D"
    cd.bevel_depth = radio
    cd.bevel_resolution = 6
    cd.use_fill_caps = True
    sp = cd.splines.new("POLY")
    sp.points.add(len(res) - 1)
    for i, p in enumerate(res):
        sp.points[i].co = (p.x, p.y, p.z, 1.0)

    obj = bpy.data.objects.new(nombre, cd)
    col.objects.link(obj)
    asignar_mat(obj, mat)
    return obj


# ==========================================================
# CONSTRUCCIÓN DE LA UNIDAD
# ==========================================================
def construir_mesa(col, m_madera, m_metal, m_plast):
    W, D, H = CFG["mesa_ancho"], CFG["mesa_prof"], CFG["mesa_alto"]
    t_top = CFG["tablero_grosor"]
    ov = CFG["tablero_voladizo"]
    pata = CFG["pata_lado"]
    f_h = CFG["faldon_alto"]

    # 1. Tablero
    crear_caja("Mesa_Tablero", (W, D, t_top), (0.0, 0.0, H - t_top * 0.5),
               m_madera, col, radio_z=0.004, bisel=0.0018)

    # 2. Faldones (entre patas, sin solapamiento)
    px = W * 0.5 - ov - pata * 0.5
    py = D * 0.5 - ov - pata * 0.5
    z_base_top = H - t_top
    z_f = z_base_top - f_h * 0.5
    f_t = pata - 0.004

    crear_caja("Mesa_Faldon_Frente", (px * 2 - pata, f_t, f_h), (0.0, py, z_f), m_metal, col, bisel=0.001)
    crear_caja("Mesa_Faldon_Atras", (px * 2 - pata, f_t, f_h), (0.0, -py, z_f), m_metal, col, bisel=0.001)
    crear_caja("Mesa_Faldon_Izq", (f_t, py * 2 - pata, f_h), (-px, 0.0, z_f), m_metal, col, bisel=0.001)
    crear_caja("Mesa_Faldon_Der", (f_t, py * 2 - pata, f_h), (px, 0.0, z_f), m_metal, col, bisel=0.001)

    # 3. Patas + niveladores cilíndricos con base circular
    pad_h = CFG["nivelador_pad_h"]
    stem_h = CFG["nivelador_stem_h"]
    z_pata_ini = pad_h + stem_h - 0.002
    alto_pata = z_base_top - z_pata_ini

    for nom, sx, sy in (("FL", -px, py), ("FR", px, py), ("BL", -px, -py), ("BR", px, -py)):
        crear_caja(f"Mesa_Pata_{nom}", (pata, pata, alto_pata),
                   (sx, sy, z_pata_ini + alto_pata * 0.5), m_metal, col, bisel=0.0012)
        crear_cilindro(f"Mesa_Nivelador_V_{nom}", CFG["nivelador_stem_r"], stem_h,
                       (sx, sy, pad_h + stem_h * 0.5), m_metal, col)
        crear_cilindro(f"Mesa_Nivelador_P_{nom}", CFG["nivelador_pad_r"], pad_h,
                       (sx, sy, pad_h * 0.5), m_plast, col)


def construir_silla(col, m_tela, m_metal, m_plast):
    oy = CFG["silla_offset_y"]
    r_tubo = CFG["silla_tubo_r"]
    mx = CFG["silla_marco_x"]
    z_riel = CFG["asiento_centro_z"] - CFG["asiento_grosor"] * 0.5 - r_tubo + 0.007

    # 1. Asiento tapizado con depresión ergonómica central y salida en cascada delantera
    crear_asiento_subsurf(
        "Silla_Asiento",
        dims=(CFG["asiento_ancho"], CFG["asiento_prof"], CFG["asiento_grosor"]),
        centro=(0.0, oy, CFG["asiento_centro_z"]),
        mat=m_tela, col=col,
        cascada_front=0.034
    )
    crear_caja(
        "Silla_Asiento_Base",
        (CFG["asiento_ancho"] - 0.065, CFG["asiento_prof"] - 0.095, 0.008),
        (0.0, oy - 0.015, z_riel + r_tubo + 0.004),
        m_plast, col, radio_z=0.025, bisel=0.001
    )

    # 2. Respaldo tapizado curvo (inclinación positiva = top hacia -Y)
    resp_y = oy + CFG["respaldo_centro_y_rel"]
    resp_z = CFG["respaldo_centro_z"]
    curv_y = 0.032
    crear_respaldo_subsurf(
        "Silla_Respaldo",
        dims=(CFG["respaldo_ancho"], CFG["respaldo_grosor"], CFG["respaldo_alto"]),
        centro=(0.0, resp_y, resp_z),
        mat=m_tela, col=col,
        curv_y=curv_y, abomb_y=0.008,
        rot_x_deg=CFG["respaldo_inclinacion_deg"]
    )

    # 3. Bastidores laterales tubulares (patas delanteras + traseras inclinadas)
    for lado, sx in (("Izq", -mx), ("Der", mx)):
        p_f_bot = Vector((sx, oy + CFG["pata_front_bot_y"], 0.004))
        p_f_top = Vector((sx, oy + CFG["pata_front_top_y"], z_riel))
        p_b_top = Vector((sx, oy + CFG["pata_back_top_y"], z_riel))
        p_b_bot = Vector((sx, oy + CFG["pata_back_bot_y"], 0.004))
        pts = [p_f_bot, p_f_top, p_b_top, p_b_bot]
        crear_tubo(f"Silla_Marco_{lado}", pts, r_tubo, m_metal, col, radio_codo=0.042)

        dir_f = (p_f_top - p_f_bot).normalized()
        rot_f = dir_f.to_track_quat("Z", "Y").to_euler()
        crear_cilindro(f"Silla_Tapon_F_{lado}", r_tubo + 0.0018, 0.022,
                       p_f_bot + dir_f * 0.011, m_plast, col, rot_euler=rot_f)
        crear_cilindro(f"Silla_Tapon_Pad_F_{lado}", r_tubo + 0.0020, 0.005,
                       (p_f_bot.x, p_f_bot.y, 0.0025), m_plast, col)

        dir_b = (p_b_top - p_b_bot).normalized()
        rot_b = dir_b.to_track_quat("Z", "Y").to_euler()
        crear_cilindro(f"Silla_Tapon_B_{lado}", r_tubo + 0.0018, 0.022,
                       p_b_bot + dir_b * 0.011, m_plast, col, rot_euler=rot_b)
        crear_cilindro(f"Silla_Tapon_Pad_B_{lado}", r_tubo + 0.0020, 0.005,
                       (p_b_bot.x, p_b_bot.y, 0.0025), m_plast, col)

        # Topes apilables bajos bajo el riel lateral
        for tname, ty in (("F", oy + 0.095), ("B", oy - 0.135)):
            crear_cilindro(f"Silla_Tope_{tname}_{lado}", 0.007, 0.012,
                           (sx, ty, z_riel - r_tubo - 0.002), m_plast, col, segs=14)

    # 4. Travesaños superiores bajo el asiento (frente y atrás)
    crear_tubo("Silla_Travesano_F", [(-mx, oy + 0.125, z_riel), (mx, oy + 0.125, z_riel)],
               r_tubo * 0.90, m_metal, col)
    crear_tubo("Silla_Travesano_B", [(-mx, oy + CFG["pata_back_top_y"], z_riel),
                                     (mx, oy + CFG["pata_back_top_y"], z_riel)],
               r_tubo * 0.90, m_metal, col)

    # 5. Dos tubos inferiores transversales + arco continuo en U del respaldo
    sx_r = CFG["soporte_resp_x"]
    z_under = z_riel - r_tubo * 1.30
    crear_tubo("Silla_Travesano_Inf_F", [(-mx, oy + 0.125, z_under), (mx, oy + 0.125, z_under)],
               r_tubo * 0.78, m_metal, col)
    crear_tubo("Silla_Travesano_Inf_B", [(-mx, oy + CFG["pata_back_top_y"], z_under),
                                         (mx, oy + CFG["pata_back_top_y"], z_under)],
               r_tubo * 0.78, m_metal, col)

    ang = math.radians(CFG["respaldo_inclinacion_deg"])
    hx_r = CFG["respaldo_ancho"] * 0.5
    hz_r = CFG["respaldo_alto"] * 0.5
    r_sop = r_tubo * 0.85

    def resp_local_a_mundo(x, yl, zl):
        yw = resp_y + yl * math.cos(ang) - zl * math.sin(ang)
        zw = resp_z + yl * math.sin(ang) + zl * math.cos(ang)
        return (x, yw, zw)

    def punto_trasero_resp(x, zl_base):
        u_n = x / hx_r
        s_rad = max(abs(u_n), abs(zl_base / hz_r))
        yl = -CFG["respaldo_grosor"] * 0.5 * (1.0 - 0.14 * (s_rad ** 4)) + curv_y * (u_n ** 2) - r_sop * 0.55
        zl = zl_base + (0.008 * (1.0 - u_n ** 2) if zl_base > 0.0 else 0.0)
        return resp_local_a_mundo(x, yl, zl)

    p_top_L = punto_trasero_resp(-sx_r, hz_r * 0.55)
    p_top_R = punto_trasero_resp(sx_r, hz_r * 0.55)
    s_apex = (p_top_L[2] - z_under) / math.cos(ang)
    y_apex = p_top_L[1] + s_apex * math.sin(ang)

    for lado, sx, p_top in (("Izq", -sx_r, p_top_L), ("Der", sx_r, p_top_R)):
        pts_sop = [
            (sx, oy + 0.125, z_under),
            (sx, y_apex, z_under),
            p_top,
        ]
        crear_tubo(f"Silla_Soporte_Resp_{lado}", pts_sop, r_sop, m_metal, col, radio_codo=0.055, pasos=12)


def main():
    limpiar_escena()
    col = crear_coleccion("Unidad_Mesa_Silla")

    m_madera = mat_madera_roble()
    m_metal = mat_metal_negro()
    m_tela = mat_tela_antracita()
    m_plast = mat_plastico_negro()

    construir_mesa(col, m_madera, m_metal, m_plast)
    construir_silla(col, m_tela, m_metal, m_plast)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.render.use_simplify = True
    scene.render.simplify_subdivision = 1

    RUTA_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(RUTA_BLEND.resolve()))

    RUTA_GLB.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(RUTA_GLB.resolve()), export_format="GLB", export_apply=True)
    print(f"[OK] Unidad generada: {RUTA_BLEND} y {RUTA_GLB}")


if __name__ == "__main__":
    main()
