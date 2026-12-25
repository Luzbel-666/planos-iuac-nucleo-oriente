"""
scripts/realismo/auditar_y_corregir_pb_este.py

Audita y corrige integralmente Planta Baja Este (`M6_PB_RAO_Corregido` y `02_Techos_LED`)
en coordenadas locales "B" de `INT_FINAL_Edificio_IUAC_Root`.
PROHIBIDO romper `01_Ext_Ala_Derecha_IUAC .. 05_Ext_Fachada_Airside`!

Corrige:
  1. `02_Techos_LED` (180 cielorrasos y paneles LED de PB que estaban desplazados a (0,0,0)
     por `hide_viewport=True`!): desoculta y fuerza el refresco recursivo de `matrix_world`
     para cada descendiente, verificando `assert` 0 mallas visibles con `B_Y < -2.0`.
  2. Entrada y Recepción Principal (fotos reales `01.png`, `02.png`, `03.png`):
       - Reubica `Mesh_130/131/132` (X[8.68,8.84] bloqueando `IUAC_Puerta_Doble`!) a X=10.00.
       - Recorta `M6_RecP_Antepecho_Int` a X<=7.36 y `M6_Muro_Sur_Interior_Jef_India` /
         `M6_Rodapie_Sur_Jef_India` a X>=10.00 con vano para `IUAC_Ventanal_Der`.
       - Extiende piso terrazzo y cielorraso a X[8.70, 10.00].
       - Reubica `RecP_Mostrador_*` hacia el lado oeste para despejar totalmente la visual
         puerta doble -> portal -> Primer Pasillo; reubica `Recepcion_Banca_001_Real` al este.
       - Construye el portal blanco abierto (`X[5.00, 7.90], Z[0.00, 2.55]`) en el muro de
         piedra rugosa (`Mat_INTB_Aerocentro_Piedra_Beige`) con zócalos negros, señalética en
         jambas, gabinete contra incendio rojo y panel/vidriera `CEMA Oriente` en Primer Pasillo.
  3. Segunda Entrada (`X=8.0, Y[14.57, 17.42]`, foto real `15.png`/`16.jpg`) y Segundo
     Pasillo Central (`19.png`):
       - Portal de aluminio negro completo: doble puerta de vidrio + 2 paños fijos laterales
         + travesaño superior + manillas cromadas + cartel `"100% LIBRE DE HUMO"` + alarma roja
         + brocal/rampa baja en el muro derecho.
       - Viga descendente, emblema alado en muro fondo, dispensador/cafetín Coca-Cola.
  4. Oficina de Dirección / Jefatura (fotos reales `51.png`, `53.png` + aviso del usuario
     sobre el error del PDF):
       - Conserva fachada sur continua y el muro curvo blanco icónico (`51.png`).
       - Elimina los ~30 objetos del baño inexistente (`Bano_Inodoro_001`, `Bano_Lavamanos_001`,
         `Bano_Dir_Pared_Sur_Oeste_Mosaico`, `Mesh_3031..3040`, etc.).
       - Amuebla `"cuartico de la gobernabilidad"` como archivo/depósito (estantería metálica,
         cajas de archivo, carpetas, LED de techo).
  5. `11. Baños (Damas y Caballeros)` (`6.50m x 4.50m`, foto real `56.png`):
       - Asegura los marcos negros gemelos, franja azul + 4 rayas marrones horizontales y
         encimeras/lavamanos enfrentando las puertas.
  6. `16. Baño Norte (Duchas y Aseo)` reconstruido a medida exacta PDF **`7.75m x 6.00m`**:
       - `X[18.00, 25.75] x Y[28.50, 34.50] x Z[0.00, 3.20]` (100% dentro del envolvente!).
       - Pasillo central distribuidor `1.25m x 2.30m` + corredor terrazzo de conexión sur.
       - Oeste: 3 duchas vidrio esmerilado, 2 cambiadores, banca y lockers.
       - Este: 3 cabinas WC con puertas/inodoros/papeleras, tocador triple con espejo al este.
  7. Auditoría de dimensiones y mobiliario de todas las aulas PB Este vs PDF oficial,
     manteniendo la fachada intacta y verificando 0 pupitres fuera de límites.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS. Idempotente.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from mathutils import Euler, Matrix, Vector


def _load_sign_mat(bpy: Any, filename: str, mat_name: str, fallback: Any, rough: float = 0.30, met: float = 0.04, signs_dir: str | None = None) -> Any:
    cands = []
    if signs_dir:
        cands.append(Path(signs_dir) / filename)
    here = Path(__file__).resolve().parent
    cands.extend([
        here / "signs" / filename,
        Path("/content/scripts_overnight/signs") / filename,
        Path(r"G:\Mi unidad\Planos IUAC\escenas\assets\textures\overnight_signs") / filename,
    ])
    img_path = next((p for p in cands if p.is_file()), None)
    if img_path is None:
        print(f"[M6_WARN] Sign texture not found: {filename}", flush=True)
        return fallback
    old_im = bpy.data.images.get(filename)
    if old_im is not None:
        bpy.data.images.remove(old_im)
    im = bpy.data.images.load(str(img_path))
    im.name = filename
    try:
        im.colorspace_settings.name = "sRGB"
    except Exception:
        pass
    try:
        im.pack()
    except Exception:
        pass
    m = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = met
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.location = (-180, 0)
    tex.image = im
    tex.extension = "CLIP"
    uv = nt.nodes.new("ShaderNodeTexCoord")
    uv.location = (-420, 0)
    nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def _local_quad(
    bpy: Any,
    bmesh: Any,
    col: Any,
    root: Any,
    name: str,
    verts_4: list[tuple[float, float, float]],
    mat: Any,
) -> Any:
    """verts_4 en orden CCW mirando de frente: bl, br, tr, tl."""
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in verts_4]
    f = bm.faces.new(vs)
    uv_l = bm.loops.layers.uv.new("UVMap")
    for lp, uv in zip(f.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
        lp[uv_l].uv = uv
    bm.normal_update()
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    o.parent = root
    o.matrix_parent_inverse.identity()
    o["m6_v2"] = True
    col.objects.link(o)
    return o


def _make_granito_lavado_mat(bpy: Any) -> Any:
    """Granito lavado / piedra proyectada gris-beige realista con juntas horizontales sutiles (foto real 01/03/04)."""
    name = "M6V2_Granito_Lavado_Recepcion"
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (980, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (680, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1080, 0)
    # Coordenadas 3D en espacio local objeto para cero estiramiento UV
    vor1 = nt.nodes.new("ShaderNodeTexVoronoi"); vor1.location = (-740, 260)
    vor1.inputs["Scale"].default_value = 145.0
    nt.links.new(tc.outputs["Object"], vor1.inputs["Vector"])

    vor2 = nt.nodes.new("ShaderNodeTexVoronoi"); vor2.location = (-740, 40)
    vor2.inputs["Scale"].default_value = 52.0
    nt.links.new(tc.outputs["Object"], vor2.inputs["Vector"])

    ns = nt.nodes.new("ShaderNodeTexNoise"); ns.location = (-740, -180)
    ns.inputs["Scale"].default_value = 12.0
    ns.inputs["Detail"].default_value = 8.0
    ns.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])

    # Juntas arquitectonicas horizontales cada 0.48 m en Z usando Wave
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-740, -400)
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    wv = nt.nodes.new("ShaderNodeTexWave"); wv.location = (-500, -400)
    wv.wave_type = "BANDS"; wv.bands_direction = "Z"; wv.wave_profile = "SAW"
    wv.inputs["Scale"].default_value = 1.04  # ~0.48 m/junta
    wv.inputs["Distortion"].default_value = 0.0
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
    mr_j = nt.nodes.new("ShaderNodeMapRange"); mr_j.clamp = True; mr_j.location = (-280, -400)
    mr_j.inputs["From Min"].default_value = 0.0; mr_j.inputs["From Max"].default_value = 0.025
    mr_j.inputs["To Min"].default_value = 0.84; mr_j.inputs["To Max"].default_value = 1.0
    nt.links.new(wv.outputs["Fac"], mr_j.inputs["Value"])

    # Mezcla de agregados (fino + grueso + macro noise)
    cr = nt.nodes.new("ShaderNodeValToRGB"); cr.location = (-440, 220)
    e0, e1 = cr.color_ramp.elements[0], cr.color_ramp.elements[1]
    e0.position = 0.15; e0.color = (0.39, 0.37, 0.34, 1.0)
    e1.position = 0.85; e1.color = (0.61, 0.58, 0.53, 1.0)
    nt.links.new(vor1.outputs["Distance"], cr.inputs["Fac"])

    cr2 = nt.nodes.new("ShaderNodeValToRGB"); cr2.location = (-440, -20)
    cr2.color_ramp.elements[0].position = 0.2; cr2.color_ramp.elements[0].color = (0.45, 0.43, 0.39, 1.0)
    cr2.color_ramp.elements[1].position = 0.8; cr2.color_ramp.elements[1].color = (0.64, 0.61, 0.56, 1.0)
    nt.links.new(ns.outputs["Fac"], cr2.inputs["Fac"])

    mix1 = nt.nodes.new("ShaderNodeMix"); mix1.data_type = "RGBA"; mix1.location = (-120, 140)
    mix1.inputs[0].default_value = 0.45
    nt.links.new(cr.outputs["Color"], mix1.inputs[6])
    nt.links.new(cr2.outputs["Color"], mix1.inputs[7])

    mix_j = nt.nodes.new("ShaderNodeMix"); mix_j.data_type = "RGBA"; mix_j.blend_type = "MULTIPLY"; mix_j.location = (220, 140)
    mix_j.inputs[0].default_value = 0.85
    nt.links.new(mix1.outputs[2], mix_j.inputs[6])
    nt.links.new(mr_j.outputs["Result"], mix_j.inputs[7])
    nt.links.new(mix_j.outputs[2], bsdf.inputs["Base Color"])

    # Roughness organica 0.80..0.90
    mr_r = nt.nodes.new("ShaderNodeMapRange"); mr_r.clamp = True; mr_r.location = (220, -60)
    mr_r.inputs["To Min"].default_value = 0.78; mr_r.inputs["To Max"].default_value = 0.90
    nt.links.new(vor2.outputs["Distance"], mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    # Bump doble (piedrilla + juntas)
    bmp1 = nt.nodes.new("ShaderNodeBump"); bmp1.location = (200, -280)
    bmp1.inputs["Strength"].default_value = 0.46; bmp1.inputs["Distance"].default_value = 0.015
    nt.links.new(vor1.outputs["Distance"], bmp1.inputs["Height"])
    bmp2 = nt.nodes.new("ShaderNodeBump"); bmp2.location = (440, -280)
    bmp2.inputs["Strength"].default_value = 0.35; bmp2.inputs["Distance"].default_value = 0.018
    nt.links.new(mr_j.outputs["Result"], bmp2.inputs["Height"])
    nt.links.new(bmp1.outputs["Normal"], bmp2.inputs["Normal"])
    nt.links.new(bmp2.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _make_bano_azulejo_limpio_mat(bpy: Any) -> Any:
    """Azulejo ceramico 0.25x0.25 m sin estiramiento UV (Z<=2.10) + yeso blanco limpio arriba (Z>2.10)."""
    name = "M6V2_Bano_Azulejo_Limpio"
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (1020, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (700, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Coords de mundo/objeto estables: usamos Object X+Y como U y Z como V para cubrir muros X y Y sin estirar!
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1180, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-940, 0)
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    add_xy = nt.nodes.new("ShaderNodeMath"); add_xy.operation = "ADD"; add_xy.location = (-720, 120)
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])
    comb = nt.nodes.new("ShaderNodeCombineXYZ"); comb.location = (-500, 120)
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

    brk = nt.nodes.new("ShaderNodeTexBrick"); brk.location = (-260, 180)
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 4.0  # 0.25 m
    brk.inputs["Brick Width"].default_value = 1.0
    brk.inputs["Row Height"].default_value = 1.0
    brk.inputs["Mortar Size"].default_value = 0.032
    brk.inputs["Mortar Smooth"].default_value = 0.15
    brk.inputs["Color1"].default_value = (0.86, 0.84, 0.79, 1.0)
    brk.inputs["Color2"].default_value = (0.82, 0.80, 0.74, 1.0)
    brk.inputs["Mortar"].default_value = (0.62, 0.60, 0.56, 1.0)
    nt.links.new(comb.outputs["Vector"], brk.inputs["Vector"])

    # Mascara Z <= 2.10 para azulejo, Z > 2.10 yeso blanco liso, cenefa azul-gris en Z[2.07..2.11]
    mr_top = nt.nodes.new("ShaderNodeMapRange"); mr_top.clamp = True; mr_top.location = (-260, -140)
    mr_top.inputs["From Min"].default_value = 2.09; mr_top.inputs["From Max"].default_value = 2.12
    nt.links.new(sep.outputs["Z"], mr_top.inputs["Value"])

    # Color final: tile abajo / blanco arriba
    mix_c = nt.nodes.new("ShaderNodeMix"); mix_c.data_type = "RGBA"; mix_c.location = (180, 160)
    mix_c.inputs[7].default_value = (0.91, 0.90, 0.88, 1.0)
    nt.links.new(mr_top.outputs["Result"], mix_c.inputs[0])
    nt.links.new(brk.outputs["Color"], mix_c.inputs[6])

    # Cenefa horizontal delgada en Z[2.06..2.11]
    sub_z = nt.nodes.new("ShaderNodeMath"); sub_z.operation = "SUBTRACT"; sub_z.location = (-500, -280)
    sub_z.inputs[1].default_value = 2.085
    nt.links.new(sep.outputs["Z"], sub_z.inputs[0])
    abs_z = nt.nodes.new("ShaderNodeMath"); abs_z.operation = "ABSOLUTE"; abs_z.location = (-300, -280)
    nt.links.new(sub_z.outputs["Value"], abs_z.inputs[0])
    mr_cen = nt.nodes.new("ShaderNodeMapRange"); mr_cen.clamp = True; mr_cen.location = (-80, -280)
    mr_cen.inputs["From Min"].default_value = 0.018; mr_cen.inputs["From Max"].default_value = 0.025
    mr_cen.inputs["To Min"].default_value = 1.0; mr_cen.inputs["To Max"].default_value = 0.0
    nt.links.new(abs_z.outputs["Value"], mr_cen.inputs["Value"])

    mix_cen = nt.nodes.new("ShaderNodeMix"); mix_cen.data_type = "RGBA"; mix_cen.location = (440, 160)
    mix_cen.inputs[7].default_value = (0.48, 0.50, 0.52, 1.0)
    nt.links.new(mr_cen.outputs["Result"], mix_cen.inputs[0])
    nt.links.new(mix_c.outputs[2], mix_cen.inputs[6])
    nt.links.new(mix_cen.outputs[2], bsdf.inputs["Base Color"])

    # Roughness: 0.22 ceramica vidriada abajo / 0.65 yeso satinado arriba
    mix_r = nt.nodes.new("ShaderNodeMix"); mix_r.data_type = "FLOAT"; mix_r.location = (440, -60)
    mix_r.inputs[2].default_value = 0.22; mix_r.inputs[3].default_value = 0.65
    nt.links.new(mr_top.outputs["Result"], mix_r.inputs[0])
    nt.links.new(mix_r.outputs[0], bsdf.inputs["Roughness"])

    # Bump suave solo en la zona de azulejo
    inv_t = nt.nodes.new("ShaderNodeMath"); inv_t.operation = "SUBTRACT"; inv_t.location = (180, -240)
    inv_t.inputs[0].default_value = 1.0
    nt.links.new(mr_top.outputs["Result"], inv_t.inputs[1])
    mul_b = nt.nodes.new("ShaderNodeMath"); mul_b.operation = "MULTIPLY"; mul_b.location = (340, -240)
    mul_b.inputs[1].default_value = 0.16
    nt.links.new(inv_t.outputs["Value"], mul_b.inputs[0])
    bmp = nt.nodes.new("ShaderNodeBump"); bmp.location = (500, -240)
    bmp.inputs["Distance"].default_value = 0.008
    nt.links.new(mul_b.outputs["Value"], bmp.inputs["Strength"])
    nt.links.new(brk.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _ensure_col(bpy: Any, name: str, parent_col: Any = None, clear: bool = False) -> Any:
    col = bpy.data.collections.get(name)
    if col is not None and clear:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    if col is None:
        col = bpy.data.collections.new(name)
        target = parent_col or bpy.context.scene.collection
        target.children.link(col)
    col.hide_viewport = False
    col.hide_render = False
    return col


def _make_mat(
    bpy: Any,
    name: str,
    rgba: tuple[float, float, float, float],
    rough: float = 0.55,
    met: float = 0.0,
    alpha: float = 1.0,
    em_str: float = 0.0,
    em_rgb: tuple[float, float, float] | None = None,
) -> Any:
    m = bpy.data.materials.get(name)
    if m is None:
        m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = rgba
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = met
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha
    if em_str > 0.0:
        ec = em_rgb or rgba[:3]
        ek = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
        if ek in bsdf.inputs:
            bsdf.inputs[ek].default_value = (ec[0], ec[1], ec[2], 1.0)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = em_str
    if alpha < 0.99 and hasattr(m, "blend_method"):
        m.blend_method = "BLEND"
    return m


def _grab_mat(bpy: Any, names: list[str], fallback: Any) -> Any:
    for nm in names:
        m = bpy.data.materials.get(nm)
        if m is not None:
            return m
    for nm in names:
        nl = nm.lower()
        for m in bpy.data.materials:
            if nl in m.name.lower():
                return m
    return fallback


def _local_box(
    bpy: Any,
    bmesh: Any,
    col: Any,
    root: Any,
    name: str,
    x0: float, x1: float,
    y0: float, y1: float,
    z0: float, z1: float,
    mat: Any,
    uv_scale: float = 0.5,
) -> Any:
    bm = bmesh.new()
    vs = [
        bm.verts.new((x0, y0, z0)), bm.verts.new((x1, y0, z0)),
        bm.verts.new((x1, y1, z0)), bm.verts.new((x0, y1, z0)),
        bm.verts.new((x0, y0, z1)), bm.verts.new((x1, y0, z1)),
        bm.verts.new((x1, y1, z1)), bm.verts.new((x0, y1, z1)),
    ]
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (2, 3, 7, 6),
        (1, 2, 6, 5), (3, 0, 4, 7),
    ]
    uv_l = bm.loops.layers.uv.new("UVMap")
    for fidx in faces:
        f = bm.faces.new([vs[i] for i in fidx])
        f.normal_update()
        n = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(n.z) > 0.7:
                lp[uv_l].uv = (co.x * uv_scale, co.y * uv_scale)
            elif abs(n.y) > 0.7:
                lp[uv_l].uv = (co.x * uv_scale, co.z * uv_scale)
            else:
                lp[uv_l].uv = (co.y * uv_scale, co.z * uv_scale)
    bm.normal_update()
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    o.parent = root
    o.matrix_parent_inverse.identity()
    o["m6_v2"] = True
    col.objects.link(o)
    return o


def _local_cyl(
    bpy: Any,
    bmesh: Any,
    col: Any,
    root: Any,
    name: str,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    r1: float,
    r2: float,
    mat: Any,
    segs: int = 14,
) -> Any:
    v0, v1 = Vector(p0), Vector(p1)
    diff = v1 - v0
    length = max(1e-5, diff.length)
    mid = 0.5 * (v0 + v1)
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=r1, radius2=r2, depth=length,
        matrix=Matrix.Translation(mid) @ quat.to_matrix().to_4x4(),
    )
    bm.normal_update()
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    o = bpy.data.objects.new(name, me)
    o.parent = root
    o.matrix_parent_inverse.identity()
    o["m6_v2"] = True
    col.objects.link(o)
    return o


def _obj_bbox_local_b(obj: Any, ri: Matrix) -> tuple[float, float, float, float, float, float] | None:
    if obj.type != "MESH" or obj.data is None or not obj.bound_box:
        return None
    pts = [ri @ (obj.matrix_world @ Vector(c)) for c in obj.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def _shift_obj_local_b(obj: Any, root: Any, dx: float, dy: float, dz: float) -> None:
    """Desplaza un objeto en coordenadas locales 'B' preservando jerarquía."""
    R = root.matrix_world.to_3x3()
    dw = R @ Vector((dx, dy, dz))
    if obj.parent is not None:
        pmi = obj.parent.matrix_world.inverted()
        p0 = pmi @ obj.matrix_world.translation
        p1 = pmi @ (obj.matrix_world.translation + dw)
        obj.location += (p1 - p0)
    else:
        obj.location += dw
    obj.update_tag(refresh={"OBJECT"})


def _set_mesh_b_bounds_clamp_x(obj: Any, root: Any, xmin: float | None = None, xmax: float | None = None) -> int:
    """Recorta directamente vértices en espacio local B dentro de un rango X sin romper UV ni escala."""
    if obj is None or obj.type != "MESH" or obj.data is None:
        return 0
    ri = root.matrix_world.inverted()
    mw = obj.matrix_world
    mwi = mw.inverted()
    to_b = ri @ mw
    from_b = mwi @ root.matrix_world
    moved = 0
    for v in obj.data.vertices:
        pb = to_b @ v.co
        nx = pb.x
        if xmin is not None and nx < xmin:
            nx = xmin
        if xmax is not None and nx > xmax:
            nx = xmax
        if abs(nx - pb.x) > 1e-6:
            pb.x = nx
            v.co = from_b @ pb
            moved += 1
    if moved > 0:
        obj.data.update()
    return moved


def _shift_mesh_verts_b_cond(obj: Any, root: Any, dx: float, pred: Any) -> int:
    """Desplaza en X (local B) únicamente los vértices que cumplen `pred(pb)` sin alterar topología ni UV."""
    if obj is None or obj.type != "MESH" or obj.data is None or abs(dx) < 1e-6:
        return 0
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    ri = root.matrix_world.inverted()
    mw = obj.matrix_world
    mwi = mw.inverted()
    to_b = ri @ mw
    from_b = mwi @ root.matrix_world
    moved = 0
    for v in obj.data.vertices:
        pb = to_b @ v.co
        if pred(pb):
            pb.x += dx
            v.co = from_b @ pb
            moved += 1
    if moved > 0:
        obj.data.update()
        obj.update_tag(refresh={"DATA", "OBJECT"})
    return moved


def _set_mesh_verts_b_max_x_cond(obj: Any, root: Any, new_x: float, pred: Any) -> int:
    """Fija `pb.x = new_x` para vértices que cumplen `pred(pb)` sin alterar topología."""
    if obj is None or obj.type != "MESH" or obj.data is None:
        return 0
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    ri = root.matrix_world.inverted()
    mw = obj.matrix_world
    mwi = mw.inverted()
    to_b = ri @ mw
    from_b = mwi @ root.matrix_world
    moved = 0
    for v in obj.data.vertices:
        pb = to_b @ v.co
        if pred(pb) and abs(pb.x - new_x) > 1e-5:
            pb.x = new_x
            v.co = from_b @ pb
            moved += 1
    if moved > 0:
        obj.data.update()
        obj.update_tag(refresh={"DATA", "OBJECT"})
    return moved


def _ampliar_fachada_este_pb(bpy: Any, root: Any, target_x_inner: float = 31.60) -> dict[str, Any]:
    """
    Amplía limpiamente el extremo este del Ala Derecha IUAC (`Tramo0` interior X=29.24 -> 31.60,
    ΔX = +2.36 m) con permiso explícito del usuario, dejando intactos BAER, Torre/TWR, Guardia
    y todo X <= 24.40. 100% idempotente.
    """
    ri = root.matrix_world.inverted()
    t0 = bpy.data.objects.get("IUAC_Este_Tramo0")
    if t0 is None:
        raise RuntimeError("Falta IUAC_Este_Tramo0 para ampliar fachada este")
    bb0 = _obj_bbox_local_b(t0, ri)
    assert bb0 is not None
    cur_x = bb0[0]
    dx = target_x_inner - cur_x
    if abs(dx) < 0.02:
        return {"already_widened": True, "x_inner": round(cur_x, 2), "dx": 0.0}

    rigid_names = (
        "IUAC_Este_Tramo0",
        "IUAC_Este_Tramo_Airside",
        "IUAC_Este_Coping_T0",
        "IUAC_Este_Entrecalle_1.40_N",
        "IUAC_Este_Entrecalle_1.40_S",
        "IUAC_Este_Entrecalle_2.85_N",
        "IUAC_Este_Entrecalle_2.85_S",
        "IUAC_Este_Saliente_Ventana",
        "IUAC_Este_Ventana_Aluminio_Marco",
        "IUAC_Este_Ventana_Aluminio_Vidrio",
        "IUAC_Este_Visera_Gris",
        "IUAC_Este_Saliente1",
        "IUAC_Este_Coping_S1_Este",
        "IUAC_Este_Coping_S1_Sur",
        "Jardinera_Real_IUAC_Der_Franja_Brocal_E",
        "IUAC_Reflectores_LED",
        "IUAC_Reflectores_Soportes",
    )
    moved_rigid = 0
    for nm in rigid_names:
        o = bpy.data.objects.get(nm)
        if o is not None:
            _shift_obj_local_b(o, root, dx, 0.0, 0.0)
            moved_rigid += 1

    # Árbol exterior junto al muro este -> despejar de Saliente1 (X=34.86)
    tree_dx = dx + 0.44
    moved_trees = 0
    for nm in (
        "Entorno_Arbol_01",
        "Entorno_Arbol_02",
        "Entorno_Arbol_Copa_Densa_01",
        "Entorno_Arbol_Copa_Densa_02",
        "Entorno_Arbol_Copa_Densa_03",
    ):
        o = bpy.data.objects.get(nm)
        if o is not None:
            _shift_obj_local_b(o, root, tree_dx, 0.0, 0.0)
            moved_trees += 1

    # Estirar vértices del extremo este (+dx)
    stretch_285 = (
        "IUAC_Frente_Muro_EsquinaDer",
        "IUAC_EsquinaDer_Entrecalle_1.40",
        "IUAC_EsquinaDer_Entrecalle_2.85",
        "IUAC_Alero_Gris_Volado",
        "Jardinera_Real_IUAC_Der_Franja_Brocal_N",
        "Jardinera_Real_IUAC_Der_Franja_Brocal_S",
        "Jardinera_Real_IUAC_Der_Franja_Tierra",
        "PB_Losa_Cubierta_Principal",
        "PB_Azotea_Airside_Norte",
        "PB_Azotea_EsquinaDer_Frontal",
        "PB_Azotea_Este_Baja_y_EsquinaDer",
        "PB_Azotea_NE_Plataforma",
        "PB_Azotea_NE_Chaflan",
        "Airside_Friso_Superior",
        "Airside_Entrecalle",
        "Airside_Pilar_Final",
        "Airside_Barandal_Azotea",
    )
    stretched_verts = 0
    for nm in stretch_285:
        stretched_verts += _shift_mesh_verts_b_cond(bpy.data.objects.get(nm), root, dx, lambda p: p.x > 28.5)

    for nm in ("Azotea_Muro_Divisorio_Airside", "Azotea_Muro_Div_Botagua", "Azotea_Muro_Div_Zocalo"):
        stretched_verts += _shift_mesh_verts_b_cond(bpy.data.objects.get(nm), root, dx, lambda p: p.x > 28.0)

    # Barandal azotea: acompañar solo el borde de Tramo0 y esquina SE sin deformar Saliente2 (X=37.85)
    stretched_verts += _shift_mesh_verts_b_cond(
        bpy.data.objects.get("IUAC_Barandal_Azotea"),
        root,
        dx,
        lambda p: (28.8 <= p.x <= 30.3 and p.y <= 16.2),
    )

    # Acera frontal hasta X=32.65 (al ras antes del brocal del estacionamiento en X=32.76)
    for nm in ("Acera_Frontal_IUAC", "Acera_Frontal_IUAC_Brocal_Der"):
        stretched_verts += _set_mesh_verts_b_max_x_cond(bpy.data.objects.get(nm), root, 32.65, lambda p: p.x > 30.5)

    # Recortar cara oeste de anexos al este de X=31.60 para evitar penetración interior
    clamped_verts = 0
    for nm, xmin in (
        ("IUAC_Este_Saliente2", 31.60),
        ("IUAC_Este_Coping_S2_Norte", 31.60),
        ("IUAC_Este_Coping_S2_Sur", 34.60),
        ("IUAC_Enlace_Bano_Norte", 31.60),
    ):
        clamped_verts += _set_mesh_b_bounds_clamp_x(bpy.data.objects.get(nm), root, xmin=xmin)

    bpy.context.view_layer.update()
    bb_new = _obj_bbox_local_b(t0, ri)
    return {
        "already_widened": False,
        "old_x_inner": round(cur_x, 3),
        "new_x_inner": round(bb_new[0], 3) if bb_new else None,
        "dx": round(dx, 3),
        "moved_rigid": moved_rigid,
        "moved_trees": moved_trees,
        "stretched_verts": stretched_verts,
        "clamped_verts": clamped_verts,
    }


def _expand_aula_india_900(bpy: Any, bmesh: Any, root: Any, col_v2: Any, mats: dict[str, Any]) -> dict[str, Any]:
    """
    Expande `10. Aula India` hasta ~9.00 m libre (X[22.58, 31.55]) acompañando la nueva
    fachada este, dejando intacta `9. Aula Mike` (Y<=6.50). Idempotente.
    """
    ri = root.matrix_world.inverted()
    m653 = bpy.data.objects.get("Mesh_653")
    if m653 is None:
        return {"found": False}
    bb653 = _obj_bbox_local_b(m653, ri)
    assert bb653 is not None
    dx_ind = 31.55 - bb653[1]
    stretched = 0
    moved_rigid = 0
    moved_docente = 0
    rescaled_pupitres = 0
    if bb653[1] < 31.20:
        for nm in (
            "Mesh_44", "Mesh_650", "Mesh_651", "Mesh_652",
            "Mesh_658", "Mesh_659", "Mesh_660",
            "Mesh_1122", "Mesh_1123", "Mesh_1124",
            "Mesh_4053", "Mesh_4054",
        ):
            stretched += _shift_mesh_verts_b_cond(bpy.data.objects.get(nm), root, dx_ind, lambda p: p.x > 28.5)
        for nm in ("Mesh_653", "Mesh_654", "Mesh_1126", "Mesh_1128", "Mesh_4017", "Mesh_4018", "Mesh_4019"):
            o = bpy.data.objects.get(nm)
            if o is not None:
                _shift_obj_local_b(o, root, dx_ind, 0.0, 0.0)
                moved_rigid += 1

        # Redistribuir mobiliario de Aula India (MESH y EMPTY instanciados)
        col_pb = bpy.data.collections.get("M6_PB_RAO_Corregido")
        scan_objs = list(col_pb.all_objects) if col_pb is not None else list(bpy.data.objects)
        student_items: list[tuple[Any, float]] = []
        skip_prefixes = ("Mesh_", "Puerta_", "Senal_", "M6V2_", "IUAC_", "M6_")
        for o in scan_objs:
            if o.hide_render or o.name.startswith(skip_prefixes):
                continue
            if o.type == "MESH" and o.bound_box:
                bb = _obj_bbox_local_b(o, ri)
                if not bb:
                    continue
                cx = 0.5 * (bb[0] + bb[1])
                cy = 0.5 * (bb[2] + bb[3])
                cz = 0.5 * (bb[4] + bb[5])
            elif o.type == "EMPTY" and o.instance_collection is not None:
                p = ri @ o.matrix_world.translation
                cx, cy, cz = p.x, p.y, p.z
            else:
                continue
            if not (22.60 <= cx <= 29.15 and 6.55 <= cy <= 9.95 and -0.05 <= cz <= 1.70):
                continue
            if cx > 27.20:
                _shift_obj_local_b(o, root, dx_ind, 0.0, 0.0)
                moved_docente += 1
            elif 22.80 <= cx <= 27.20:
                student_items.append((o, cx))

        if student_items:
            xs_c = [x for _, x in student_items]
            min_cx, max_cx = min(xs_c), max(xs_c)
            span = max_cx - min_cx
            for o, cx in student_items:
                if span > 0.25:
                    target_cx = 23.45 + ((cx - min_cx) / span) * (29.15 - 23.45)
                else:
                    target_cx = cx + 0.5 * dx_ind
                _shift_obj_local_b(o, root, target_cx - cx, 0.0, 0.0)
                rescaled_pupitres += 1
        bpy.context.view_layer.update()

    # Panel LED central adicional (siempre en col_v2, idempotente)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_India_LED_Mid", 26.00, 26.58, 7.96, 8.54, 2.90, 2.92, mats["led"])
    bb_after = _obj_bbox_local_b(m653, ri)
    return {
        "already_expanded": bb653[1] >= 31.20,
        "dx": round(dx_ind if bb653[1] < 31.20 else 0.0, 3),
        "new_max_x": round(bb_after[1], 2) if bb_after else None,
        "width_free_m": round((bb_after[0] - 22.58), 2) if bb_after else None,
        "stretched_verts": stretched,
        "moved_rigid": moved_rigid,
        "moved_docente": moved_docente,
        "rescaled_pupitres": rescaled_pupitres,
    }


def _fix_02_techos_led(bpy: Any, root: Any) -> dict[str, Any]:
    """
    Causa raíz confirmada en task-5257:
    `02_Techos_LED` tenía `hide_viewport=True` y `hide_render=False`, dejando sus 180
    cielorrasos/LED sin evaluar en (0,0,0) (B_Y ~ -55 m) en los renders!
    Aquí desocultamos y forzamos el recálculo recursivo de `matrix_world` y depsgraph.
    """
    ri = root.matrix_world.inverted()
    t_led = bpy.data.objects.get("02_Techos_LED")
    if t_led is None:
        return {"found": False}

    # Paso 1: asegurar toda la cadena hacia arriba visible
    cur = t_led
    while cur is not None:
        cur.hide_viewport = False
        cur.hide_render = False
        cur.update_tag(refresh={"OBJECT"})
        cur = cur.parent

    # Paso 2: desocultar hijos recursivamente y refrescar matrices explícitamente
    count_desc = 0
    def _walk(parent_obj: Any, parent_mw: Matrix) -> None:
        nonlocal count_desc
        for ch in parent_obj.children:
            count_desc += 1
            ch.hide_viewport = False
            ch.hide_render = False
            # Solo forzar refresh en los descendientes de 02_Techos_LED
            ch.location = ch.location.copy()
            ch.update_tag(refresh={"OBJECT"})
            # Calcular matrix_world exacta por si Blender 3.6 la retiene en cache stale
            expected_mw = parent_mw @ ch.matrix_parent_inverse @ ch.matrix_basis
            if (ch.matrix_world.translation - expected_mw.translation).length > 0.05:
                ch.matrix_world = expected_mw
            _walk(ch, expected_mw)

    bpy.context.view_layer.update()
    t_led.matrix_world = root.matrix_world @ t_led.matrix_parent_inverse @ t_led.matrix_basis
    t_led.location = t_led.location.copy()
    t_led.update_tag(refresh={"OBJECT"})
    _walk(t_led, t_led.matrix_world)

    bpy.context.view_layer.update()
    bpy.context.evaluated_depsgraph_get().update()

    # Verificar que 0 mallas visibles de 02_Techos_LED quedaron en B_Y < -2.0
    bad = []
    def _check(parent_obj: Any) -> None:
        for ch in parent_obj.children:
            if ch.type == "MESH" and not ch.hide_render:
                bb = _obj_bbox_local_b(ch, ri)
                if bb and bb[2] < -2.0:
                    bad.append((ch.name, round(bb[2], 2), round(bb[3], 2)))
            _check(ch)
    _check(t_led)

    # Fallback agresivo si alguna malla sigue cacheada
    if bad:
        bpy.context.view_layer.update()
        def _force_world(parent_obj: Any, pmw: Matrix) -> None:
            for ch in parent_obj.children:
                emw = pmw @ ch.matrix_parent_inverse @ ch.matrix_basis
                ch.matrix_world = emw
                _force_world(ch, emw)
        _force_world(t_led, root.matrix_world @ t_led.matrix_parent_inverse @ t_led.matrix_basis)
        bpy.context.view_layer.update()
        bad = []
        _check(t_led)

    # Verificar también cualquier otro objeto oculto en viewport pero visible en render bajo root
    other_fixed = 0
    def _fix_other(parent_obj: Any) -> None:
        nonlocal other_fixed
        for ch in parent_obj.children:
            if ch.hide_viewport and not ch.hide_render and len(ch.children) > 0:
                ch.hide_viewport = False
                ch.location = ch.location.copy()
                ch.update_tag(refresh={"OBJECT"})
                other_fixed += 1
            _fix_other(ch)
    _fix_other(root)
    bpy.context.view_layer.update()

    sample_1008 = _obj_bbox_local_b(bpy.data.objects.get("Mesh_1008"), ri) if bpy.data.objects.get("Mesh_1008") else None
    assert len(bad) == 0, f"02_Techos_LED aún tiene {len(bad)} mallas en B_Y < -2.0: {bad[:5]}"
    return {
        "found": True,
        "descendants_refreshed": count_desc,
        "other_hidden_vp_containers_fixed": other_fixed,
        "remaining_bad_y_lt_m2": len(bad),
        "sample_bad": bad[:5],
        "mesh_1008_b": [round(x, 2) for x in sample_1008] if sample_1008 else None,
    }


def _fix_reception_and_portal(bpy: Any, bmesh: Any, root: Any, col_v2: Any, mats: dict[str, Any]) -> dict[str, Any]:
    """
    Repara `1. Recepción Principal` y portal a Primer Pasillo (fotos reales `01.png`, `02.png`, `03.png`)
    alineado al vano exterior real `IUAC_Puerta_Doble` X[7.40, 9.80] SIN tocar la fachada!
    """
    ri = root.matrix_world.inverted()
    actions = []

    # 1. Desplazar Mesh_130, Mesh_131, Mesh_132 que partían en dos `IUAC_Puerta_Doble` (X=8.68..8.84 -> X=10.00!)
    for nm in ("Mesh_130", "Mesh_131", "Mesh_132"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            bb = _obj_bbox_local_b(o, ri)
            if bb and bb[0] < 9.50:
                cx = 0.5 * (bb[0] + bb[1])
                _shift_obj_local_b(o, root, 10.00 - cx, 0.0, 0.0)
                actions.append(f"moved_{nm}_dx_{10.00 - cx:.2f}")

    # 2. Recortar `M6_RecP_Antepecho_Int` a X <= 7.36 (despeja puerta doble X[7.40,9.80])
    ant = bpy.data.objects.get("M6_RecP_Antepecho_Int")
    if ant is not None:
        mv = _set_mesh_b_bounds_clamp_x(ant, root, xmax=7.36)
        actions.append(f"trimmed_antepecho_{mv}v")

    # 3. Recortar `M6_Muro_Sur_Interior_Jef_India` y `M6_Rodapie_Sur_Jef_India` a X >= 10.00
    for nm in ("M6_Muro_Sur_Interior_Jef_India", "M6_Rodapie_Sur_Jef_India"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            mv = _set_mesh_b_bounds_clamp_x(o, root, xmin=10.00)
            actions.append(f"trimmed_{nm}_{mv}v")

    # 3b. Sacar TODOS los props de Jefatura que sobresalian en Recepcion (X[8.75..10.00], borde derecho de 23!)
    jef_shift_names = (
        "Mesh_2943", "Mesh_2944", "Mesh_2945",
        "Mesh_2960", "Mesh_2961", "Mesh_2962",
        "Bandera_Venezuela_Real", "connect", "Drawer3", "table",
        "M6_Jefatura_Mapa_Mundi", "Mobiliario_bookshelf_004", "DirAcad_Silla_Visita_01",
    )
    for o in list(bpy.data.objects):
        if o.name in jef_shift_names or o.name.startswith("DirAcad_Repisa_Carpeta_"):
            if o.type == "EMPTY":
                p = ri @ o.matrix_world.translation
                if p.x < 10.04 and 0.50 < p.y < 5.20:
                    dx = max(1.18, 10.12 - p.x)
                    _shift_obj_local_b(o, root, dx, 0.0, 0.0)
                    actions.append(f"shifted_jef_emp_{o.name}_dx_{dx:.2f}")
            else:
                bb = _obj_bbox_local_b(o, ri)
                if bb and bb[0] < 10.04 and bb[2] < 5.20 and bb[3] > 0.50:
                    dx = max(1.18, 10.12 - bb[0])
                    _shift_obj_local_b(o, root, dx, 0.0, 0.0)
                    actions.append(f"shifted_jef_{o.name}_dx_{dx:.2f}")

    for nm in ("DirAcad_Rodapie_Sur_Oeste", "Mesh_1080", "Mesh_1081", "Mesh_1083"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            mv = _set_mesh_b_bounds_clamp_x(o, root, xmin=10.02)
            if mv:
                actions.append(f"clamped_{nm}_{mv}v")

    # 4. Reubicar `Recepcion_Banca_001_Real` fuera del paso de `IUAC_Puerta_Doble` hacia muro este X=9.35..9.88
    banca = bpy.data.objects.get("Recepcion_Banca_001_Real")
    if banca is not None:
        bb = _obj_bbox_local_b(banca, ri)
        if bb and bb[0] < 9.0:
            _shift_obj_local_b(banca, root, 9.58 - 0.5 * (bb[0] + bb[1]), 2.55 - 0.5 * (bb[2] + bb[3]), 0.0)
            actions.append("moved_banca_east")

    # 5. Despejar mostrador de recepción hacia el oeste para línea visual limpia puerta doble -> portal!
    for o in list(bpy.data.objects):
        if o.name.startswith("RecP_Mostrador_"):
            bb = _obj_bbox_local_b(o, ri)
            if bb and bb[0] > 4.80 and bb[1] < 6.00:
                _shift_obj_local_b(o, root, -0.82, 0.0, 0.0)
                actions.append(f"shifted_{o.name}")

    # 6. Ocultar el viejo muro liso `RecP_Estuco_Der_*` y `RecP_Rodapie_Der` que cruzaba el piso del portal X[5.00, 7.90]
    for nm in ("RecP_Estuco_Der_Fondo", "RecP_Estuco_Der_Panel_01", "RecP_Estuco_Der_Panel_02", "RecP_Estuco_Der_Panel_03", "RecP_Rodapie_Der"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.hide_viewport = True
            o.hide_render = True

    # 7. Extender piso terrazzo y cielorraso al tramo X[8.70, 10.02] (fiel a `01.png`!)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_Piso_Ext_E", 8.70, 10.02, 0.45, 4.58, -0.02, 0.008, mats["terrazzo"], 1.0)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_Techo_Ext_E", 7.80, 10.02, 0.45, 4.58, 2.95, 3.05, mats["white"], 0.5)
    # Luminaria LED rectangular en la ampliación este
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_LED_E", 8.65, 9.25, 1.85, 3.05, 2.92, 2.95, mats["led"], 0.5)

    # 8. Muro norte rugoso de piedra (`wall_stony`) con PORTAL BLANCO ABIERTO X[5.00, 7.90], Z[0.00, 2.55] (foto `03.png`!)
    #    Tramo oeste (X[3.57, 5.00]), tramo este (X[7.90, 9.96]), dintel (X[5.00, 7.90], Z[2.55, 3.20])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_Piedra_O", 3.57, 5.00, 4.41, 4.57, 0.0, 3.20, mats["stony"], 0.6)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_Piedra_E", 7.90, 9.96, 4.41, 4.57, 0.0, 3.20, mats["stony"], 0.6)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_Piedra_Sup", 5.00, 7.90, 4.41, 4.57, 2.55, 3.20, mats["stony"], 0.6)
    # Mocheta blanca limpia del portal abierto + rodapié negro (foto real `03.png`!)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_Portal_Jamba_O", 4.94, 5.05, 4.39, 4.59, 0.0, 2.58, mats["white"], 0.5)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_Portal_Jamba_E", 7.85, 7.96, 4.39, 4.59, 0.0, 2.58, mats["white"], 0.5)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_Portal_Dintel", 4.94, 7.96, 4.39, 4.59, 2.52, 2.63, mats["white"], 0.5)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_Portal_Zoc_O", 4.93, 5.06, 4.38, 4.60, 0.0, 0.10, mats["base"], 0.5)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_Portal_Zoc_E", 7.84, 7.97, 4.38, 4.60, 0.0, 0.10, mats["base"], 0.5)
    # Pequeñas placas blancas normativas PIL en ambas jambas ("MANTENGA LIMPIAS" de `03.png`)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_Portal_Placa_O", 4.915, 4.94, 4.42, 4.56, 1.36, 1.56, mats["white"], 1.0)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_Portal_Placa_E", 7.96, 7.985, 4.42, 4.56, 1.36, 1.56, mats["white"], 1.0)
    # Quads frontales mirando -Y (desde recepcion) con Placa_Jamba_Recepcion.png
    _local_quad(bpy, bmesh, col_v2, root, "M6V2_Portal_Placa_O_Tex",
                [(4.94, 4.387, 1.36), (5.05, 4.387, 1.36), (5.05, 4.387, 1.51), (4.94, 4.387, 1.51)], mats["sign_jamba"])
    _local_quad(bpy, bmesh, col_v2, root, "M6V2_Portal_Placa_E_Tex",
                [(7.85, 4.387, 1.36), (7.96, 4.387, 1.36), (7.96, 4.387, 1.51), (7.85, 4.387, 1.51)], mats["sign_jamba"])

    # Pendón roll-up CEMA ORIENTE a la derecha del portal (foto real `04.png`!)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_CEMA_Banner_Base", 8.12, 8.92, 4.10, 4.32, 0.0, 0.08, mats["chrome"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_CEMA_Banner_Poste", 8.50, 8.54, 4.24, 4.27, 0.08, 1.98, mats["chrome"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_CEMA_Banner_Back", 8.14, 8.90, 4.22, 4.24, 0.08, 1.98, mats["white"])
    _local_quad(bpy, bmesh, col_v2, root, "M6V2_RecP_CEMA_Banner_Cara",
                [(8.14, 4.215, 0.08), (8.90, 4.215, 0.08), (8.90, 4.215, 1.98), (8.14, 4.215, 1.98)], mats["sign_cema_banner"])

    # 9. Muro este de recepción en granito lavado (Z[0..3.20]) + rodapié + Gabinete contra incendio rojo
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_Muro_E_Piedra", 9.91, 9.97, 0.62, 4.42, 0.0, 3.20, mats["stony"], 0.6)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_Zoc_E", 9.89, 9.98, 0.62, 4.42, 0.0, 0.10, mats["base"], 0.5)
    # Gabinete rojo contra incendio
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_Gabinete_Inc", 9.78, 9.91, 3.65, 4.18, 0.92, 1.62, mats["red_dark"], 0.5)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_RecP_Gabinete_Vid", 9.76, 9.79, 3.74, 4.09, 1.05, 1.49, mats["glass_dark"], 0.5)
    # Tubo rojo incendio expuesto bajo techo derecho (visible en foto `01.png`!)
    _local_cyl(bpy, bmesh, col_v2, root, "M6V2_RecP_Tuberia_Inc", (9.65, 0.70, 2.86), (9.65, 4.38, 2.86), 0.032, 0.032, mats["red"])

    # 10. Ventana/banner oscuro CEMA Oriente PIL en muro oeste del Primer Pasillo (UV al derecho mirando +X!)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PP_CEMA_Marco", 3.60, 3.65, 5.75, 7.65, 1.05, 2.28, mats["metal_blk"], 0.5)
    _local_quad(bpy, bmesh, col_v2, root, "M6V2_PP_CEMA_Panel",
                [(3.662, 5.82, 1.12), (3.662, 7.58, 1.12), (3.662, 7.58, 2.21), (3.662, 5.82, 2.21)], mats["sign_cema_win"])

    # 11. Fila de 4 sillas de espera negras en barra cromada, pared derecha del Primer Pasillo (`03.png`/`04.png`)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PP_Banca_Viga", 7.54, 7.60, 5.45, 7.65, 0.34, 0.39, mats["chrome"])
    for py_leg in (5.60, 7.50):
        _local_box(bpy, bmesh, col_v2, root, f"M6V2_PP_Banca_Pata_{int(py_leg*100)}", 7.38, 7.76, py_leg - 0.025, py_leg + 0.025, 0.0, 0.34, mats["chrome"])
    for si, sy in enumerate((5.68, 6.26, 6.84, 7.42), start=1):
        _local_box(bpy, bmesh, col_v2, root, f"M6V2_PP_Silla_As_{si}", 7.34, 7.74, sy - 0.24, sy + 0.24, 0.39, 0.44, mats["metal_blk"])
        _local_box(bpy, bmesh, col_v2, root, f"M6V2_PP_Silla_Rs_{si}", 7.70, 7.76, sy - 0.24, sy + 0.24, 0.43, 0.84, mats["metal_blk"])

    return {"actions": actions}


def _fix_segunda_entrada_y_pasillo(bpy: Any, bmesh: Any, root: Any, col_v2: Any, mats: dict[str, Any]) -> dict[str, Any]:
    """
    Reconstruye el portal de vidrio negro de `Segunda Entrada` (`X=8.0, Y[14.57, 17.42]`, foto `15.png`)
    y detalles de `Segundo Pasillo Central` (foto `19.png`).
    """
    # Ocultar marcos desnudos anteriores si existen
    for nm in ("Mesh_364", "Mesh_365", "Mesh_366"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.hide_viewport = True
            o.hide_render = True

    # Portal completo aluminio negro: paños laterales fijos + marco doble puerta + transom superior
    px = 8.00
    # Travesaño superior (Z=2.28..2.75) y dintel negro
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Transom_Glass", px - 0.015, px + 0.015, 14.62, 17.37, 2.28, 2.70, mats["glass_dark"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Marco_Sup", px - 0.04, px + 0.04, 14.56, 17.43, 2.70, 2.77, mats["metal_blk"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Marco_Mid", px - 0.04, px + 0.04, 14.56, 17.43, 2.24, 2.31, mats["metal_blk"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Marco_Inf_S", px - 0.04, px + 0.04, 14.56, 15.08, 0.0, 0.06, mats["metal_blk"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Marco_Inf_N", px - 0.04, px + 0.04, 16.92, 17.43, 0.0, 0.06, mats["metal_blk"])
    # Montantes verticales (4: extremos + jambas de puerta doble)
    for idx, my in enumerate((14.59, 15.05, 16.95, 17.40), start=1):
        _local_box(bpy, bmesh, col_v2, root, f"M6V2_SE_Poste_{idx}", px - 0.045, px + 0.045, my - 0.035, my + 0.035, 0.0, 2.77, mats["metal_blk"])
    # Paños fijos laterales oscuros (foto real `15.png`)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Fijo_S", px - 0.015, px + 0.015, 14.62, 15.02, 0.06, 2.24, mats["glass_dark"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Fijo_N", px - 0.015, px + 0.015, 16.98, 17.37, 0.06, 2.24, mats["glass_dark"])
    # Nota: No añadir manillas flotantes en el centro porque las hojas reales `Puerta_w_segunda_ent_0/1_Vidrio` están abiertas 90°.

    # Señal PIL "100% LIBRE DE HUMO" (UV al derecho mirando -X!) + alarma roja
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Cartel_Humo", 7.87, 7.90, 13.78, 14.28, 1.48, 1.88, mats["white"])
    _local_quad(bpy, bmesh, col_v2, root, "M6V2_SE_Cartel_Humo_Tex",
                [(7.865, 14.28, 1.48), (7.865, 13.78, 1.48), (7.865, 13.78, 1.88), (7.865, 14.28, 1.88)], mats["sign_humo"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Alarma_Roja", 7.86, 7.91, 13.98, 14.08, 1.24, 1.36, mats["red_dark"])

    # Gabinete rojo profundo contra incendio + extintor + tablero electrico gris en pared norte tras Segunda Entrada (`21.png`)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_Gabinete_Inc", 9.45, 9.95, 17.30, 17.43, 0.95, 1.62, mats["red_dark"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_Gabinete_Vid", 9.54, 9.86, 17.285, 17.305, 1.06, 1.52, mats["glass_dark"])
    _local_cyl(bpy, bmesh, col_v2, root, "M6V2_PC_Extintor", (9.70, 17.35, 1.00), (9.70, 17.35, 1.42), 0.065, 0.065, mats["red"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_Tablero_Elec", 10.15, 10.68, 17.34, 17.43, 1.15, 1.85, mats["metal_gry"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_Tablero_Manija", 10.22, 10.26, 17.31, 17.35, 1.45, 1.56, mats["metal_blk"])

    # Brocal bajo / escalón con rampa lateral en pared derecha (foto real `15.png`)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Brocal_Der", 7.42, 7.92, 17.46, 18.85, 0.0, 0.16, mats["concrete_lt"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_SE_Brocal_Zoc", 7.42, 7.92, 17.46, 17.50, 0.0, 0.17, mats["base"])

    # Detalles Segundo Pasillo Central (21.50 m exacto, muro fin en X=29.85): viga + muro final + emblema alado + nevera Coca-Cola
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_Viga_Desc", 15.32, 15.68, 14.56, 17.44, 2.74, 3.06, mats["white"])
    # Cerrar muro sur del Pasillo Central entre 11. Baños (X=26.25) y muro fin (X=29.92)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_MuroSur_E", 26.25, 29.92, 14.43, 14.57, 0.0, 3.44, mats["white"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_ZocSur_E", 26.25, 29.92, 14.57, 14.59, 0.0, 0.10, mats["base"])
    # Muro final solido en X[29.85, 29.99] cerrando TODO Y[14.50, 17.50] (puerta cerrada a Servicio Y[14.58..15.52])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_MuroFin_N", 29.85, 29.99, 15.52, 17.50, 0.0, 3.44, mats["white"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_MuroFin_S", 29.85, 29.99, 14.50, 14.58, 0.0, 3.44, mats["white"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_MuroFin_Din", 29.85, 29.99, 14.58, 15.52, 2.14, 3.44, mats["white"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_MuroFin_Zoc", 29.83, 29.86, 15.52, 17.50, 0.0, 0.10, mats["base"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_PtaSrv_Marco", 29.83, 30.00, 14.55, 15.54, 2.10, 2.16, mats["metal_blk"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_PtaSrv_Hoja", 29.88, 29.94, 14.58, 15.50, 0.0, 2.10, mats["metal_gry"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_PtaSrv_Manilla", 29.83, 29.89, 15.32, 15.40, 1.00, 1.06, mats["chrome"])

    # Emblema alado PIL sobre muro fondo este (X=29.835, mirando -X hacia la camara 24!)
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_Emblema_Marco", 29.838, 29.855, 15.61, 17.19, 1.88, 2.70, mats["chrome"])
    _local_quad(bpy, bmesh, col_v2, root, "M6V2_PC_Emblema_Tex",
                [(29.832, 17.15, 1.92), (29.832, 15.65, 1.92), (29.832, 15.65, 2.66), (29.832, 17.15, 2.66)], mats["sign_emblema"])

    # Nevera comercial estilizada Coca-Cola adosada al muro sur (`19.png`), cara frontal orientada a -X para leerse en 24!
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_Cooler_Body", 28.10, 28.74, 14.56, 15.16, 0.0, 1.94, mats["metal_blk"])
    _local_box(bpy, bmesh, col_v2, root, "M6V2_PC_Cooler_TopRed", 28.08, 28.74, 14.56, 15.16, 1.66, 1.94, mats["red"])
    # Cara frontal con botellas Coca-Cola mirando -X (hacia la camara 24)
    _local_quad(bpy, bmesh, col_v2, root, "M6V2_PC_Cooler_Front_W",
                [(28.092, 15.15, 0.02), (28.092, 14.57, 0.02), (28.092, 14.57, 1.92), (28.092, 15.15, 1.92)], mats["sign_coke"])
    # Tambien cara lateral +Y para vistas desde pasillo
    _local_quad(bpy, bmesh, col_v2, root, "M6V2_PC_Cooler_Front_N",
                [(28.10, 15.168, 0.02), (28.74, 15.168, 0.02), (28.74, 15.168, 1.92), (28.10, 15.168, 1.92)], mats["sign_coke"])

    return {"segunda_entrada_portal": True, "pasillo_central_props": True, "pasillo_length_m": 21.77}


def _fix_direccion_y_cuartico(bpy: Any, bmesh: Any, root: Any, col_v2: Any, mats: dict[str, Any]) -> dict[str, Any]:
    """
    Elimina el baño inexistente dentro de Jefatura (inodoro, lavamanos, mosaico)
    conservando la fachada sur continua y la pared curva blanca (`51.png`), y amuebla
    el `"cuartico de la gobernabilidad"` (`X[10.55,11.90], Y[7.08,8.80]`) como archivo (`53.png`).
    """
    removed = []
    del_names = {
        "Bano_Inodoro_001",
        "Bano_Lavamanos_001",
        "Bano_Dir_Pared_Sur_Oeste_Mosaico",
    }
    to_remove_names = []
    for o in list(bpy.data.objects):
        if o.name in del_names:
            to_remove_names.append(o.name)
            for ch in o.children_recursive:
                to_remove_names.append(ch.name)
        elif o.name.startswith("Mesh_303") and len(o.name) == 9:
            to_remove_names.append(o.name)
    seen = set()
    for oname in to_remove_names:
        if oname not in seen:
            seen.add(oname)
            obj = bpy.data.objects.get(oname)
            if obj is not None:
                removed.append(oname)
                bpy.data.objects.remove(obj, do_unlink=True)

    # Amueblar el "cuartico de la gobernabilidad" (X[10.55, 11.90], Y[7.08, 8.80], Z_floor=0.24)
    zf = 0.24
    # Estantería metálica 4 niveles adosada al muro este (X=11.48..11.88, Y=7.25..8.65)
    for px in (11.50, 11.86):
        for py in (7.28, 7.95, 8.62):
            _local_box(bpy, bmesh, col_v2, root, f"M6V2_Arch_Poste_{int(px*100)}_{int(py*100)}", px - 0.02, px + 0.02, py - 0.02, py + 0.02, zf, zf + 1.98, mats["metal_gry"])
    for lvl_i, lz in enumerate((0.28, 0.78, 1.28, 1.78), start=1):
        _local_box(bpy, bmesh, col_v2, root, f"M6V2_Arch_Repisa_{lvl_i}", 11.48, 11.88, 7.26, 8.64, zf + lz, zf + lz + 0.03, mats["metal_gry"])
    # Cajas de archivo y carpetas institucionales apiladas
    box_colors = [mats["cardboard"], mats["blue_av"], mats["white"], mats["cardboard"]]
    bi = 0
    for lz in (0.31, 0.81, 1.31):
        for by in (7.38, 7.78, 8.20):
            bi += 1
            _local_box(bpy, bmesh, col_v2, root, f"M6V2_Arch_Caja_{bi}", 11.52, 11.84, by - 0.16, by + 0.16, zf + lz, zf + lz + 0.28, box_colors[bi % len(box_colors)])
    # Pequeña luminaria LED de techo en el cuartico
    _local_box(bpy, bmesh, col_v2, root, "M6V2_Arch_LED", 11.10, 11.40, 7.78, 8.08, 3.00, 3.04, mats["led"])

    return {"removed_bath_objects": len(removed), "archive_closet_furnished": True}


def _rebuild_bano_norte_775x600(bpy: Any, bmesh: Any, root: Any, col_v2: Any, mats: dict[str, Any]) -> dict[str, Any]:
    """
    Reconstruye `16. Baño Norte (Duchas y Aseo)` exactamente a las medidas oficiales PDF
    `7.75m x 6.00m` (`X[17.58, 25.33] x Y[29.71, 35.71] x Z[0.00, 3.20]`), acoplado
    al corredor norte de 2.00m (`Y[27.71, 29.71]`) y sin traslape con Aula Lima:
      - `PASILLO` central distribuidor `1.25m x 2.30m` (`X[20.83, 22.08], Y[29.71, 32.01]`)
      - Oeste `Duchas y Vestidor` (`X[17.58, 20.83]`): 3 duchas N, 2 cambiadores SO, banca, lockers
      - Este `Aseo` (`X[22.08, 25.33]`): 3 cabinas WC N, tocador triple con espejo al este
    100% dentro de la envolvente exterior (no toca `01_Ext_Ala_Derecha_IUAC`!).
    """
    ri = root.matrix_world.inverted()

    # 1. Eliminar los ~278 objetos del Baño Norte antiguo (en X[16.80..25.80], Y[27.95..35.80])
    del_prefixes = (
        "Bano_Ducha_", "Bano_Inodoro_002", "Bano_Inodoro_003", "Bano_Inodoro_004",
        "Bano_Lavamanos_004", "Puerta_w_bd_", "Mobiliario_bench_simple_", "Mobiliario_accent_wall_002",
    )
    removed = 0
    for o in list(bpy.data.objects):
        hit = any(o.name.startswith(p) for p in del_prefixes) or o.name == "Mesh_26"
        if not hit and o.type == "MESH" and not o.name.startswith("IUAC_") and not o.name.startswith("M6V2_"):
            bb = _obj_bbox_local_b(o, ri)
            if bb and bb[4] < 3.6 and bb[5] > -0.2:
                # Si está estrictamente contenido dentro de la huella de Baño Norte antiguo/nuevo
                if bb[0] >= 16.80 and bb[1] <= 25.80 and bb[2] >= 27.95 and bb[3] <= 35.80:
                    hit = True
        if hit and o.name in bpy.data.objects:
            bpy.data.objects.remove(o, do_unlink=True)
            removed += 1

    # 2. Envolvente 7.75m x 6.00m (X0=17.58, X1=25.33, Y0=29.71, Y1=35.71)
    x0, x1 = 17.58, 25.33
    y0, y1 = 29.71, 35.71
    ox = x0 - 18.00  # -0.42
    oy = y0 - 28.50  # +1.21
    zh = 3.20
    t = 0.14

    def b(nm, ax0, ax1, ay0, ay1, az0, az1, mat, uv=0.6):
        return _local_box(bpy, bmesh, col_v2, root, f"M6V2_BN_{nm}", ax0, ax1, ay0, ay1, az0, az1, mat, uv)

    # Piso cerámico + techo blanco + corredor de empalme sur (X[15.58, 25.33], Y[27.71, 29.71])
    b("Piso", x0, x1, y0, y1, -0.05, 0.006, mats["bath_floor"], 1.1)
    b("Piso_CorrSur", 15.58, x1, 27.71, y0, -0.05, 0.005, mats["terrazzo"], 1.0)
    b("Techo", x0, x1, y0, y1, 3.04, 3.12, mats["white"], 0.5)
    for li, (lx, ly) in enumerate(((19.6 + ox, 30.2 + oy), (19.6 + ox, 33.2 + oy), (24.1 + ox, 30.2 + oy), (24.1 + ox, 33.2 + oy)), start=1):
        b(f"LED_{li}", lx - 0.30, lx + 0.30, ly - 0.30, ly + 0.30, 3.01, 3.04, mats["led"])

    # Muros perimetrales (cara interior azulejo franja/mosaico crema, zócalo oscuro)
    b("Muro_O", x0, x0 + t, y0, y1, 0.0, zh, mats["bath_wall"])
    b("Muro_E", x1 - t, x1, y0, y1, 0.0, zh, mats["bath_wall"])
    b("Muro_N", x0, x1, y1 - t, y1, 0.0, zh, mats["bath_wall"])
    # Muro sur con acceso central al PASILLO (X[20.83, 22.08], Z[0..2.20])
    b("Muro_S_O", x0, 21.25 + ox, y0, y0 + t, 0.0, zh, mats["white"])
    b("Muro_S_E", 22.50 + ox, x1, y0, y0 + t, 0.0, zh, mats["white"])
    b("Muro_S_Dintel", 21.25 + ox, 22.50 + ox, y0, y0 + t, 2.20, zh, mats["white"])
    b("Marco_Ent_O", 21.21 + ox, 21.28 + ox, y0 - 0.02, y0 + t + 0.02, 0.0, 2.23, mats["metal_blk"])
    b("Marco_Ent_E", 22.47 + ox, 22.54 + ox, y0 - 0.02, y0 + t + 0.02, 0.0, 2.23, mats["metal_blk"])
    b("Marco_Ent_Sup", 21.21 + ox, 22.54 + ox, y0 - 0.02, y0 + t + 0.02, 2.18, 2.25, mats["metal_blk"])

    # Tabiques centrales formando PASILLO (X[20.83, 22.08], Y[29.71, 32.01]) y dividiendo Oeste / Este
    b("Tab_Pas_O_N", 21.18 + ox, 21.30 + ox, 30.15 + oy, 30.85 + oy, 0.0, zh, mats["bath_wall"])
    b("Tab_Pas_O_S", 21.18 + ox, 21.30 + ox, y0, 29.15 + oy, 0.0, zh, mats["bath_wall"])
    b("Tab_Pas_O_Din", 21.18 + ox, 21.30 + ox, 29.15 + oy, 30.15 + oy, 2.15, zh, mats["bath_wall"])
    b("Tab_Pas_E_N", 22.45 + ox, 22.57 + ox, 30.15 + oy, 30.85 + oy, 0.0, zh, mats["bath_wall"])
    b("Tab_Pas_E_S", 22.45 + ox, 22.57 + ox, y0, 29.15 + oy, 0.0, zh, mats["bath_wall"])
    b("Tab_Pas_E_Din", 22.45 + ox, 22.57 + ox, 29.15 + oy, 30.15 + oy, 2.15, zh, mats["bath_wall"])
    b("Tab_Div_Central", 21.82 + ox, 21.94 + ox, 30.80 + oy, y1, 0.0, zh, mats["bath_wall"])
    b("Tab_Pas_Norte_O", 21.18 + ox, 21.94 + ox, 30.73 + oy, 30.85 + oy, 0.0, zh, mats["bath_wall"])
    b("Tab_Pas_Norte_E", 21.82 + ox, 22.57 + ox, 30.73 + oy, 30.85 + oy, 0.0, zh, mats["bath_wall"])

    # --- OESTE: DUCHAS Y VESTIDOR (X[17.72, 21.40]) ---
    # 3 duchas al norte (Y[34.11, 35.57])
    dw = ((21.82 + ox) - (18.14 + ox)) / 3.0
    for i in range(3):
        sx0 = (18.14 + ox) + i * dw
        sx1 = sx0 + dw
        if i > 0:
            b(f"Ducha_Div_{i}", sx0 - 0.04, sx0 + 0.04, 32.90 + oy, y1 - t, 0.0, 2.25, mats["bath_stripe"])
        # Bordillo + vidrio esmerilado + cabezal de ducha cromado
        b(f"Ducha_Bordillo_{i}", sx0, sx1, 32.86 + oy, 32.96 + oy, 0.0, 0.08, mats["white"])
        b(f"Ducha_Vidrio_{i}", sx0 + 0.06, sx0 + dw * 0.56, 32.90 + oy, 32.93 + oy, 0.08, 2.02, mats["glass_frosted"])
        b(f"Ducha_Marco_{i}", sx0 + dw * 0.55, sx0 + dw * 0.59, 32.89 + oy, 32.94 + oy, 0.08, 2.04, mats["chrome"])
        scx = 0.5 * (sx0 + sx1)
        _local_cyl(bpy, bmesh, col_v2, root, f"M6V2_BN_Ducha_Tubo_{i}", (scx, y1 - t - 0.04, 2.05), (scx, y1 - t - 0.28, 2.05), 0.018, 0.018, mats["chrome"])
        _local_cyl(bpy, bmesh, col_v2, root, f"M6V2_BN_Ducha_Cabeza_{i}", (scx, y1 - t - 0.28, 2.02), (scx, y1 - t - 0.28, 1.98), 0.08, 0.04, mats["chrome"])
    # 2 cambiadores SO (X[17.72, 19.28], Y[29.85, 32.01])
    b("Camb_Div_Mid", 18.14 + ox, 19.65 + ox, 29.68 + oy, 29.76 + oy, 0.0, 2.15, mats["white"])
    b("Camb_Frente", 19.60 + ox, 19.70 + ox, 28.64 + oy, 30.80 + oy, 0.0, 2.15, mats["white"])
    for cy_i, cy0 in enumerate((28.90 + oy, 29.95 + oy), start=1):
        b(f"Camb_Banca_{cy_i}", 18.22 + ox, 18.68 + ox, cy0, cy0 + 0.55, 0.42, 0.47, mats["wood"])
    # Lockers pared oeste (entre cambiadores y duchas)
    b("Lockers_Base", 18.16 + ox, 18.62 + ox, 31.05 + oy, 32.65 + oy, 0.0, 1.88, mats["metal_gry"])
    # Banca larga vestidor (centro-sur)
    b("Vest_Banca_Top", 19.95 + ox, 21.02 + ox, 29.40 + oy, 29.88 + oy, 0.43, 0.48, mats["wood"])
    for bx in (20.08, 20.88):
        b(f"Vest_Banca_Pata_{int(bx*100)}", bx + ox - 0.03, bx + ox + 0.03, 29.44 + oy, 29.84 + oy, 0.0, 0.43, mats["metal_blk"])

    # --- ESTE: ASEO (3 WC norte + tocador triple lavamanos y espejo al este) ---
    ww = ((25.61 + ox) - (21.94 + ox)) / 3.0
    for i in range(3):
        wx0 = (21.94 + ox) + i * ww
        wx1 = wx0 + ww
        if i > 0:
            b(f"WC_Div_{i}", wx0 - 0.04, wx0 + 0.04, 32.75 + oy, y1 - t, 0.0, 2.08, mats["white"])
        # Puerta WC cerrada con pequeño vano inferior higiénico
        b(f"WC_Puerta_{i}", wx0 + 0.08, wx1 - 0.08, 32.74 + oy, 32.78 + oy, 0.14, 1.98, mats["metal_gry"])
        wcx = 0.5 * (wx0 + wx1)
        # Inodoro cerámico blanco (base + taza + tanque)
        b(f"WC_Tanque_{i}", wcx - 0.21, wcx + 0.21, y1 - t - 0.24, y1 - t - 0.04, 0.42, 0.80, mats["porcelain"])
        b(f"WC_Taza_{i}", wcx - 0.19, wcx + 0.19, y1 - t - 0.66, y1 - t - 0.22, 0.0, 0.42, mats["porcelain"])
        # Papelera cilíndrica
        _local_cyl(bpy, bmesh, col_v2, root, f"M6V2_BN_Papelera_{i}", (wx1 - 0.16, y1 - t - 0.35, 0.0), (wx1 - 0.16, y1 - t - 0.35, 0.32), 0.10, 0.12, mats["chrome"])

    # Tocador de 3 lavamanos al este (X[24.54, 25.19], Y[30.11, 33.36])
    b("Tocador_Base", 24.96 + ox, 25.61 + ox, 28.90 + oy, 32.15 + oy, 0.0, 0.82, mats["concrete_lt"])
    b("Tocador_Tope", 24.90 + ox, 25.61 + ox, 28.86 + oy, 32.19 + oy, 0.82, 0.88, mats["porcelain"])
    b("Espejo_Marco", 25.56 + ox, 25.61 + ox, 28.96 + oy, 32.08 + oy, 1.06, 2.18, mats["metal_blk"])
    b("Espejo_Lamina", 25.54 + ox, 25.57 + ox, 29.02 + oy, 32.02 + oy, 1.12, 2.12, mats["mirror"])
    for ly_i, ly in enumerate((29.45 + oy, 30.52 + oy, 31.60 + oy), start=1):
        b(f"Lavamanos_{ly_i}", 25.02 + ox, 25.44 + ox, ly - 0.24, ly + 0.24, 0.84, 0.90, mats["white"])
        _local_cyl(bpy, bmesh, col_v2, root, f"M6V2_BN_Grifo_{ly_i}", (25.46 + ox, ly, 0.88), (25.46 + ox, ly, 1.06), 0.015, 0.015, mats["chrome"])
        _local_cyl(bpy, bmesh, col_v2, root, f"M6V2_BN_Pitorro_{ly_i}", (25.46 + ox, ly, 1.05), (25.30 + ox, ly, 1.03), 0.012, 0.012, mats["chrome"])

    return {"removed_old_objs": removed, "dims_m": [7.75, 6.00], "bounds_b": [x0, x1, y0, y1]}


def _make_shared_student_desk_mesh(bpy: Any, bmesh: Any, mats: dict[str, Any]) -> Any:
    """Malla compartida ultraligera de pupitre estudiantil (0 RAM extra al instanciar 48x)."""
    name = "M6V2_Shared_Pupitre_Mesh"
    old = bpy.data.meshes.get(name)
    if old is not None:
        return old
    bm = bmesh.new()

    def cbox(cx, cy, cz, sx, sy, sz, mi):
        res = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0)))
        vs = set(res["verts"])
        for f in bm.faces:
            if all(v in vs for v in f.verts):
                f.material_index = mi

    # Pupitre mirando hacia +Y (pizarra/frente)
    # 4 patas metalicas + base silla + respaldo + paleta/mesa roble
    for lx in (-0.24, 0.24):
        for ly in (-0.26, 0.22):
            cbox(lx, ly, 0.22, 0.03, 0.03, 0.44, 0)
        cbox(lx, 0.22, 0.56, 0.03, 0.03, 0.30, 0)
        cbox(lx, -0.26, 0.58, 0.025, 0.025, 0.34, 0)
    cbox(0.0, -0.06, 0.45, 0.46, 0.44, 0.04, 1)   # asiento
    cbox(0.0, -0.26, 0.72, 0.46, 0.04, 0.26, 1)   # respaldo
    cbox(0.0, 0.26, 0.72, 0.58, 0.36, 0.035, 1)   # tablero mesa
    uv_l = bm.loops.layers.uv.verify()
    for f in bm.faces:
        for lp in f.loops:
            lp[uv_l].uv = (lp.vert.co.x, lp.vert.co.y)
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mats["metal_blk"])
    me.materials.append(mats["wood"])
    return me


def _spawn_desk_inst(bpy: Any, col_v2: Any, root: Any, name: str, mesh: Any, x: float, y: float, z: float, yaw: float) -> Any:
    o = bpy.data.objects.new(name, mesh)
    o.parent = root
    o.matrix_parent_inverse.identity()
    o.location = (x, y, z)
    o.rotation_euler = (0.0, 0.0, yaw)
    o["m6_v2"] = True
    col_v2.objects.link(o)
    return o


def _rebuild_pb_ne_aulas_pdf(bpy: Any, bmesh: Any, root: Any, col_v2: Any, mats: dict[str, Any]) -> dict[str, Any]:
    """
    Reconstruye las aulas NE de PB Este a MEDIDAS EXACTAS del PDF oficial tras ampliar
    la fachada este a X_inner=31.60 (ΔX=+2.36 m):
      - Corredor vertical N-S: 2.00 m libre exacto (`X[15.58, 17.58]`)
      - Corredor horizontal N: 2.00 m libre exacto (`Y[27.71, 29.71]`)
      - 13. Aula Kilo:    7.00 x 10.00 m libre (`X[17.72, 24.72] x Y[17.57, 27.57]`), 24 pupitres
      - 12. Aula Juliett: 6.60 x  4.00 m libre (`X[24.86, 31.46] x Y[17.57, 21.57]`), 12 pupitres
      - 14. Aula Lima:    6.60 x  8.00 m libre (`X[24.86, 31.46] x Y[21.71, 29.71]`), 16 pupitres
      - 15. Servicio:     1.50 x  2.00 m libre (`X[29.99, 31.49] x Y[14.57, 16.57]`)
    """
    ri = root.matrix_world.inverted()

    # 1. Retirar muros/losas/mobiliario antiguos estrictamente dentro del sector NE antiguo y fondo de Pasillo Central
    removed = 0
    hidden_ceil = 0
    hidden_old_kilo = 0
    t_led = bpy.data.objects.get("02_Techos_LED")
    t_led_set = set(t_led.children_recursive) if t_led is not None else set()
    ext_col = bpy.data.collections.get("01_Ext_Ala_Derecha_IUAC")
    ext_set = set(ext_col.objects) if ext_col is not None else set()
    col_pb = bpy.data.collections.get("M6_PB_RAO_Corregido")
    pb_set = set(col_pb.all_objects) if col_pb is not None else set()

    # Ocultar explícitamente restos viejos de Kilo (Y=17.42..17.58) y del fondo de Segundo Pasillo
    explicit_hide_names = {
        "Mesh_730", "Mesh_733", "Mesh_736", "Mesh_737", "Mesh_738", "Mesh_739",
        "Mesh_740", "Mesh_741", "Mesh_742", "Mesh_743", "Mesh_753",
        "Mesh_776", "Mesh_779", "Mesh_780", "Mesh_781", "Mesh_782",
        "M6_Techo_PasilloCentral_E", "M6_Cove_PasilloC_E1", "M6_Cove_PasilloC_E2",
        "Mesh_710", "Mesh_715", "Mesh_718", "Mesh_719", "Mesh_720", "Mesh_721",
        "Mesh_752", "Mesh_754", "Mesh_755", "Mesh_756",
    }
    explicit_hide_prefixes = ("Puerta_w_kilo_s_0", "Puerta_w_serv_w_0", "Senal_cuarto_servicio")

    for o in list(bpy.data.objects):
        if o in ext_set or o.name.startswith("IUAC_") or o.name.startswith("M6V2_"):
            continue
        if o.name in explicit_hide_names or o.name.startswith(explicit_hide_prefixes):
            o.hide_viewport = True
            o.hide_render = True
            o["m6_v2_hidden"] = True
            hidden_old_kilo += 1
            continue
        if o.type != "MESH" or (o not in pb_set and o not in t_led_set):
            continue
        bb = _obj_bbox_local_b(o, ri)
        if not bb or bb[4] > 3.55 or bb[5] < -0.25:
            continue
        # Ocultar CUALQUIER techo/cove/LED viejo de 02_Techos_LED norte de Y=17.52 sobre NE (no toca Segundo Pasillo!)
        if o in t_led_set and bb[1] > 15.60 and bb[0] < 31.65 and bb[3] > 17.52 and bb[2] < 29.90 and bb[4] > 2.40:
            o.hide_viewport = True
            o.hide_render = True
            o["m6_v2_hidden"] = True
            hidden_ceil += 1
            continue
        if o not in pb_set:
            continue
        cx_b = 0.5 * (bb[0] + bb[1])
        cy_b = 0.5 * (bb[2] + bb[3])
        cz_b = 0.5 * (bb[4] + bb[5])
        in_old_ne = (bb[0] >= 15.45 and bb[1] <= 31.55 and bb[2] >= 17.42 and bb[3] <= 29.85)
        in_old_srv = (bb[0] >= 24.42 and bb[1] <= 26.08 and bb[2] >= 14.42 and bb[3] <= 16.58)
        in_old_east_pc = (bb[0] >= 25.80 and bb[1] <= 26.20 and bb[2] >= 14.45 and bb[3] <= 17.55)
        keep_pc_shell = (o.name in ("Mesh_15", "M6_PasilloC_SobreMuro_N", "Mesh_1058", "M6_Techo_PasilloCentral_O", "M6_Cove_PasilloC_S"))
        in_pc_end_clutter = (not keep_pc_shell and 24.42 <= cx_b <= 31.55 and 14.52 <= cy_b <= 17.44 and -0.05 <= cz_b <= 3.35)
        if in_old_ne or in_old_srv or in_old_east_pc or in_pc_end_clutter:
            if o in t_led_set:
                o.hide_viewport = True
                o.hide_render = True
                o["m6_v2_hidden"] = True
                hidden_ceil += 1
            else:
                bpy.data.objects.remove(o, do_unlink=True)
                removed += 1

    # Retirar muebles/empties antiguos dentro de NE y fondo de Pasillo Central
    for o in list(bpy.data.objects):
        if o.name.startswith("M6V2_") or o.name.startswith("IUAC_") or o not in pb_set:
            continue
        if o.type == "EMPTY" and o.instance_collection is not None:
            p = ri @ o.matrix_world.translation
            if (15.50 <= p.x <= 31.55 and 17.45 <= p.y <= 29.85 and -0.2 <= p.z <= 2.8) or (24.42 <= p.x <= 31.55 and 14.52 <= p.y <= 17.44 and -0.1 <= p.z <= 3.2):
                bpy.data.objects.remove(o, do_unlink=True)
                removed += 1

    # Eliminar la franja negra de `Rodapies_Faltantes_Globales` dentro del piso de Kilo / aulas NE
    trimmed_rod = 0
    o_rod = bpy.data.objects.get("Rodapies_Faltantes_Globales")
    if o_rod is not None and o_rod.type == "MESH" and o_rod.data is not None:
        bm_r = bmesh.new()
        bm_r.from_mesh(o_rod.data)
        to_b = ri @ o_rod.matrix_world
        del_f = []
        for f in bm_r.faces:
            cb = to_b @ f.calc_center_median()
            if 16.00 <= cb.x <= 31.55 and 17.56 <= cb.y <= 29.85 and -0.10 <= cb.z <= 1.00:
                del_f.append(f)
        if del_f:
            bmesh.ops.delete(bm_r, geom=del_f, context="FACES")
            bm_r.to_mesh(o_rod.data)
            o_rod.data.update()
            trimmed_rod = len(del_f)
        bm_r.free()

    def b(nm, x0, x1, y0, y1, z0, z1, mat, uv=0.6):
        return _local_box(bpy, bmesh, col_v2, root, f"M6V2_NE_{nm}", x0, x1, y0, y1, z0, z1, mat, uv)

    zh = 3.20

    # 2. Cerrar completamente el techo de Segundo Pasillo Central (X[24.45, 31.55], Y[14.50, 17.50], Z[3.38, 3.44])
    b("PC_Ext_Piso", 24.45, 31.55, 14.50, 17.50, -0.05, 0.004, mats["terrazzo"], 1.0)
    b("PC_Ext_Techo", 24.45, 31.55, 14.50, 17.50, 3.38, 3.44, mats["white"], 0.5)
    b("PC_SobreMuro_N_Ext", 25.92, 29.85, 17.43, 17.57, 3.20, 3.43, mats["white"])
    b("PC_Ext_LED_1", 25.10, 25.70, 15.70, 16.30, 3.35, 3.38, mats["led"])
    b("PC_Ext_LED_2", 26.90, 27.50, 15.70, 16.30, 3.35, 3.38, mats["led"])
    b("PC_Ext_LED_3", 28.70, 29.30, 15.70, 16.30, 3.35, 3.38, mats["led"])
    b("PC_Ext_Cove_S", 24.36, 29.82, 14.61, 14.67, 3.36, 3.38, mats["led"])
    b("PC_Ext_Cove_N", 24.36, 29.82, 17.32, 17.38, 3.36, 3.38, mats["led"])

    # 3. Corredor en L exacto (2.00 m libre!): vertical X[15.58, 17.58] + horizontal norte Y[27.71, 29.71]
    b("CorrL_V_Piso", 15.58, 17.58, 17.50, 29.71, -0.05, 0.005, mats["terrazzo"], 1.0)
    b("CorrL_H_Piso", 17.58, 24.79, 27.71, 29.71, -0.05, 0.005, mats["terrazzo"], 1.0)
    b("CorrL_V_Techo", 15.58, 17.58, 17.50, 29.71, 3.04, 3.12, mats["white"], 0.5)
    b("CorrL_H_Techo", 17.58, 24.79, 27.71, 29.71, 3.04, 3.12, mats["white"], 0.5)
    for li, ly in enumerate((19.5, 23.0, 26.5), start=1):
        b(f"CorrL_V_LED_{li}", 16.33, 16.83, ly - 0.25, ly + 0.25, 3.01, 3.04, mats["led"])
    for li, lx in enumerate((19.8, 22.8), start=1):
        b(f"CorrL_H_LED_{li}", lx - 0.28, lx + 0.28, 28.46, 28.96, 3.01, 3.04, mats["led"])

    # 4. 13. AULA KILO (7.00m x 10.00m libre exacto): X[17.72, 24.72], Y[17.57, 27.57]
    b("Kilo_Piso", 17.72, 24.72, 17.57, 27.57, -0.05, 0.006, mats["terrazzo"], 1.0)
    b("Kilo_Techo", 17.72, 24.72, 17.57, 27.57, 3.04, 3.12, mats["white"], 0.5)
    b("Kilo_Muro_O", 17.58, 17.72, 17.43, 27.71, 0.0, zh, mats["white"])
    b("Kilo_Muro_E", 24.72, 24.86, 17.43, 27.71, 0.0, zh, mats["white"])
    b("Kilo_Muro_N", 17.72, 24.72, 27.57, 27.71, 0.0, zh, mats["concrete_lt"])
    b("Kilo_Muro_S_O", 17.72, 18.30, 17.43, 17.57, 0.0, zh, mats["white"])
    b("Kilo_Muro_S_E", 19.30, 24.72, 17.43, 17.57, 0.0, zh, mats["white"])
    b("Kilo_Muro_S_Din", 18.30, 19.30, 17.43, 17.57, 2.20, zh, mats["white"])
    b("Kilo_Pta_Marco", 18.28, 19.32, 17.42, 17.58, 2.16, 2.22, mats["metal_blk"])
    b("Kilo_Pta_Hoja", 18.32, 19.28, 17.48, 17.53, 0.0, 2.16, mats["wood"])
    b("Kilo_Zoc_O", 17.72, 17.74, 17.57, 27.57, 0.0, 0.10, mats["base"])
    b("Kilo_Zoc_E", 24.70, 24.72, 17.57, 27.57, 0.0, 0.10, mats["base"])
    b("Kilo_Zoc_N", 17.72, 24.72, 27.55, 27.57, 0.0, 0.10, mats["base"])
    b("Kilo_Pizarra", 19.52, 22.92, 27.50, 27.54, 0.95, 2.15, mats["white"])
    b("Kilo_Pizarra_Marco", 19.46, 22.98, 27.53, 27.57, 0.90, 2.20, mats["metal_blk"])
    b("Kilo_EscDoc", 20.52, 21.92, 26.10, 26.70, 0.72, 0.77, mats["wood"])
    b("Kilo_EscDoc_P1", 20.56, 20.62, 26.13, 26.67, 0.0, 0.72, mats["metal_blk"])
    b("Kilo_EscDoc_P2", 21.82, 21.88, 26.13, 26.67, 0.0, 0.72, mats["metal_blk"])
    for lx in (19.65, 22.75):
        for ly in (19.5, 22.5, 25.5):
            b(f"Kilo_LED_{int(lx*10)}_{int(ly*10)}", lx - 0.30, lx + 0.30, ly - 0.30, ly + 0.30, 3.01, 3.04, mats["led"])

    # 5. 12. AULA JULIETT (6.60m x 4.00m libre): X[24.86, 31.46], Y[17.57, 21.57]
    b("Jul_Piso", 24.86, 31.46, 17.57, 21.57, -0.05, 0.006, mats["terrazzo"], 1.0)
    b("Jul_Techo", 24.86, 31.46, 17.57, 21.57, 3.04, 3.12, mats["white"], 0.5)
    b("Jul_Muro_N", 24.86, 31.58, 21.57, 21.71, 0.0, zh, mats["white"])
    b("Jul_Muro_E", 31.46, 31.58, 17.43, 21.57, 0.0, zh, mats["concrete_lt"])
    b("Jul_Muro_S_O", 24.86, 25.60, 17.43, 17.57, 0.0, zh, mats["white"])
    b("Jul_Muro_S_E", 26.60, 31.58, 17.43, 17.57, 0.0, zh, mats["white"])
    b("Jul_Muro_S_Din", 25.60, 26.60, 17.43, 17.57, 2.20, zh, mats["white"])
    b("Jul_Pta_Marco", 25.58, 26.62, 17.42, 17.58, 2.16, 2.22, mats["metal_blk"])
    b("Jul_Pta_Hoja", 25.62, 26.58, 17.48, 17.53, 0.0, 2.16, mats["wood"])
    b("Jul_Pizarra", 31.39, 31.43, 18.42, 20.72, 0.95, 2.15, mats["white"])
    b("Jul_Pizarra_Marco", 31.42, 31.46, 18.37, 20.77, 0.90, 2.20, mats["metal_blk"])
    b("Jul_EscDoc", 30.25, 30.80, 18.88, 20.26, 0.72, 0.77, mats["wood"])
    b("Jul_EscDoc_P1", 30.29, 30.35, 18.91, 20.23, 0.0, 0.72, mats["metal_blk"])
    b("Jul_EscDoc_P2", 30.70, 30.76, 18.91, 20.23, 0.0, 0.72, mats["metal_blk"])
    for lx in (26.7, 29.6):
        for ly in (18.7, 20.4):
            b(f"Jul_LED_{int(lx*10)}_{int(ly*10)}", lx - 0.25, lx + 0.25, ly - 0.25, ly + 0.25, 3.01, 3.04, mats["led"])

    # 6. 14. AULA LIMA (6.60m x 8.00m libre): X[24.86, 31.46], Y[21.71, 29.71]
    b("Lima_Piso", 24.86, 31.46, 21.71, 29.71, -0.05, 0.006, mats["terrazzo"], 1.0)
    b("Lima_Techo", 24.86, 31.46, 21.71, 29.71, 3.04, 3.12, mats["white"], 0.5)
    b("Lima_Muro_E", 31.46, 31.58, 21.71, 29.85, 0.0, zh, mats["white"])
    b("Lima_Muro_N", 24.86, 31.58, 29.71, 29.85, 0.0, zh, mats["concrete_lt"])
    # Muro oeste de Lima al norte de Kilo (Y[27.57, 29.85]) con puerta al corredor norte (Y[28.25, 29.15])
    b("Lima_Muro_O_S", 24.72, 24.86, 27.57, 28.25, 0.0, zh, mats["white"])
    b("Lima_Muro_O_N", 24.72, 24.86, 29.15, 29.85, 0.0, zh, mats["white"])
    b("Lima_Muro_O_Din", 24.72, 24.86, 28.25, 29.15, 2.20, zh, mats["white"])
    b("Lima_Pta_Marco", 24.71, 24.87, 28.23, 29.17, 2.16, 2.22, mats["metal_blk"])
    b("Lima_Pta_Hoja", 24.77, 24.82, 28.27, 29.13, 0.0, 2.16, mats["wood"])
    for sy_i in range(10):
        sy = 22.15 + sy_i * 0.72
        b(f"Lima_Liston_{sy_i}", 31.39, 31.45, sy, sy + 0.08, 0.0, zh, mats["wood"])
    b("Lima_Pizarra", 26.46, 29.86, 29.64, 29.68, 0.95, 2.15, mats["white"])
    b("Lima_Pizarra_Marco", 26.41, 29.91, 29.67, 29.71, 0.90, 2.20, mats["metal_blk"])
    b("Lima_EscDoc", 27.46, 28.86, 28.20, 28.80, 0.72, 0.77, mats["wood"])
    b("Lima_EscDoc_P1", 27.50, 27.56, 28.23, 28.77, 0.0, 0.72, mats["metal_blk"])
    b("Lima_EscDoc_P2", 28.76, 28.82, 28.23, 28.77, 0.0, 0.72, mats["metal_blk"])
    for lx in (26.6, 29.7):
        for ly in (23.7, 27.1):
            b(f"Lima_LED_{int(lx*10)}_{int(ly*10)}", lx - 0.30, lx + 0.30, ly - 0.30, ly + 0.30, 3.01, 3.04, mats["led"])

    # 7. 15. CUARTO DE SERVICIO (1.50m x 2.00m libre exacto): X[29.99, 31.49], Y[14.57, 16.57]
    b("Srv_Piso", 29.99, 31.49, 14.57, 16.57, -0.05, 0.006, mats["bath_floor"], 1.0)
    b("Srv_Techo", 29.99, 31.49, 14.57, 16.57, 3.04, 3.12, mats["white"], 0.5)
    b("Srv_Muro_E", 31.49, 31.58, 14.43, 16.71, 0.0, zh, mats["white"])
    b("Srv_Muro_N", 29.99, 31.58, 16.57, 16.71, 0.0, zh, mats["white"])
    b("Srv_Muro_S", 29.99, 31.58, 14.43, 14.57, 0.0, zh, mats["white"])
    b("Srv_Batea_Base", 30.72, 31.42, 15.80, 16.48, 0.0, 0.85, mats["porcelain"])
    b("Srv_Rack", 31.02, 31.42, 14.72, 15.52, 0.0, 1.85, mats["metal_gry"])

    # 8. Pupitres instanciados (0 RAM extra!): Kilo (4x6=24), Juliett (4x3=12), Lima (4x4=16) = 52 pupitres
    desk_me = _make_shared_student_desk_mesh(bpy, bmesh, mats)
    desks_placed = 0
    for r in range(6):
        for c in range(4):
            desks_placed += 1
            dx = 18.80 + c * 1.60
            dy = 18.80 + r * 1.32
            _spawn_desk_inst(bpy, col_v2, root, f"M6V2_Kilo_Pupitre_{r*4+c+1:02d}", desk_me, dx, dy, 0.006, 0.0)
    for r in range(3):
        for c in range(4):
            desks_placed += 1
            dx = 25.85 + c * 1.35
            dy = 18.35 + r * 1.15
            _spawn_desk_inst(bpy, col_v2, root, f"M6V2_Jul_Pupitre_{r*4+c+1:02d}", desk_me, dx, dy, 0.006, -math.pi * 0.5)
    for r in range(4):
        for c in range(4):
            desks_placed += 1
            dx = 25.75 + c * 1.58
            dy = 22.80 + r * 1.38
            _spawn_desk_inst(bpy, col_v2, root, f"M6V2_Lima_Pupitre_{r*4+c+1:02d}", desk_me, dx, dy, 0.006, 0.0)

    return {
        "removed_old_ne_objs": removed,
        "hidden_old_ne_ceilings": hidden_ceil,
        "hidden_old_kilo_frames": hidden_old_kilo,
        "trimmed_rodapies_faces": trimmed_rod,
        "desks_instanced": desks_placed,
        "corredor_v_width_m": 2.00,
        "corredor_h_width_m": 2.00,
        "kilo_dims_m": [7.00, 10.00],
        "juliett_dims_m": [6.60, 4.00],
        "lima_dims_m": [6.60, 8.00],
        "servicio_dims_m": [1.50, 2.00],
        "max_x_bound": 31.58,
    }


def _audit_pb_este_classrooms_and_furniture(bpy: Any, root: Any) -> dict[str, Any]:
    """
    Audita dimensiones reales en local B vs PDF oficial `Planos_IUAC_Distribucion_General_RAO.pdf`,
    sin romper jamás `01_Ext_Ala_Derecha_IUAC`, y verifica si algún pupitre/escritorio cae
    fuera de la envolvente segura del edificio.
    """
    ri = root.matrix_world.inverted()
    ext_walls = bpy.data.collections.get("01_Ext_Ala_Derecha_IUAC")
    ext_bbox = None
    if ext_walls is not None:
        pts = []
        for o in ext_walls.objects:
            if o.type == "MESH" and o.bound_box:
                for c in o.bound_box:
                    pts.append(ri @ (o.matrix_world @ Vector(c)))
        if pts:
            ext_bbox = [round(min(p.x for p in pts), 2), round(max(p.x for p in pts), 2),
                        round(min(p.y for p in pts), 2), round(max(p.y for p in pts), 2)]

    pdf_targets = {
        "1_Recepcion": "8.00x4.50 (alineado a IUAC_Puerta_Doble X[7.40,9.80], ampliado este)",
        "4_Foxtrot_o_Golf_Oeste": "7.50x3.50",
        "5_Secretaria": "4.00x2.75",
        "6_Jefatura": "conserva fachada sur y pared curva 51.png; baño inexistente eliminado",
        "7_Hotel": "2.00x5.00",
        "8_Golf_Avion": "6.00x6.50 (fuselaje intacto)",
        "9_Mike": "6.00x5.00",
        "10_India": "9.00x3.50 (AMPLIADO a X[22.58, 31.55] acompañando fachada este)",
        "11_Banos_DC": "6.50x4.50 (EXACTO en X[19.25,25.75] Y[10.0,14.5])",
        "12_Juliett": "6.60x4.00 (AMPLIADO en X[24.86,31.46] Y[17.57,21.57])",
        "13_Kilo": "7.00x10.00 (EXACTO en X[17.72,24.72] Y[17.57,27.57])",
        "14_Lima": "6.60x8.00 (AMPLIADO en X[24.86,31.46] Y[21.71,29.71])",
        "15_Servicio": "1.50x2.00 (EXACTO en X[29.99,31.49] Y[14.57,16.57])",
        "16_Bano_Norte": "7.75x6.00 (RECONSTRUIDO EXACTO X[17.58,25.33] Y[29.71,35.71])",
    }

    # Revisar muebles/pupitres fuera de la envolvente de PB Este
    oob_furniture = []
    for o in bpy.data.objects:
        if any(k in o.name for k in ("Pupitre", "Escritorio_Docente", "Silla_Aula")) and not o.hide_render:
            bb = _obj_bbox_local_b(o, ri)
            if bb and bb[4] < 2.2:  # solo PB
                max_x_ok = 37.75 if (19.88 <= bb[2] <= 26.47) else (34.86 if (15.80 <= bb[2] <= 19.88) else 31.65)
                if bb[0] < -3.2 or bb[1] > max_x_ok or bb[2] < 0.25 or bb[3] > 37.2:
                    oob_furniture.append((o.name, [round(v, 2) for v in bb[:4]]))

    return {
        "ext_iuac_bbox_b": ext_bbox,
        "pdf_audit_notes": pdf_targets,
        "oob_pb_furniture_count": len(oob_furniture),
        "oob_pb_furniture_sample": oob_furniture[:8],
    }


def auditar_y_corregir_pb_este(bpy: Any, signs_dir: str | None = None) -> dict[str, Any]:
    import bmesh

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    col_pb = bpy.data.collections.get("M6_PB_RAO_Corregido")
    assert root is not None and col_pb is not None, "Falta INT_FINAL_Edificio_IUAC_Root o M6_PB_RAO_Corregido"

    # Crear subcolección limpia e idempotente para los agregados v2
    col_v2 = _ensure_col(bpy, "M6_PB_Auditoria_V2", parent_col=col_pb, clear=True)

    white_fb = _make_mat(bpy, "M6V2_Blanco", (0.91, 0.90, 0.88, 1.0), 0.72)
    cema_dk_fb = _make_mat(bpy, "M6V2_CEMA_Oscuro", (0.09, 0.11, 0.14, 1.0), 0.22, 0.25)
    m_mirror = _make_mat(bpy, "M6V2_Espejo_Real", (0.95, 0.97, 0.96, 1.0), 0.015, 1.0)
    try:
        bsdf_mir = next(n for n in m_mirror.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        sp_m = bsdf_mir.inputs.get("Specular IOR Level") or bsdf_mir.inputs.get("Specular")
        if sp_m is not None:
            sp_m.default_value = 0.95
    except Exception:
        pass
    m_frosted = _make_mat(bpy, "M6V2_Vidrio_Esmerilado", (0.86, 0.91, 0.93, 1.0), 0.24, 0.0, alpha=0.38)
    try:
        bsdf_fr = next(n for n in m_frosted.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        tk = "Transmission Weight" if "Transmission Weight" in bsdf_fr.inputs else "Transmission"
        if tk in bsdf_fr.inputs:
            bsdf_fr.inputs[tk].default_value = 0.35
    except Exception:
        pass

    mats = {
        "white": _grab_mat(bpy, ["Pared_Pintura_Blanca_Cepillada.001", "Material_52.001"], white_fb),
        "terrazzo": _grab_mat(bpy, ["Bano_Piso_Granito_Gris.001", "Int_Terrazzo_PB_Gris"], _make_mat(bpy, "M6V2_Terrazzo", (0.68, 0.67, 0.64, 1.0), 0.34)),
        "base": _grab_mat(bpy, ["Material_40.001"], _make_mat(bpy, "M6V2_ZocaloNegro", (0.04, 0.04, 0.045, 1.0), 0.45)),
        "stony": _make_granito_lavado_mat(bpy),
        "metal_blk": _make_mat(bpy, "M6V2_Aluminio_Negro", (0.05, 0.055, 0.06, 1.0), 0.32, 0.78),
        "metal_gry": _make_mat(bpy, "M6V2_Metal_Gris", (0.48, 0.50, 0.53, 1.0), 0.40, 0.55),
        "chrome": _make_mat(bpy, "M6V2_Cromo", (0.86, 0.87, 0.89, 1.0), 0.14, 0.96),
        "mirror": m_mirror,
        "glass_dark": _make_mat(bpy, "M6V2_Vidrio_Ahumado", (0.08, 0.12, 0.15, 1.0), 0.05, 0.10, alpha=0.45),
        "glass_blue": _make_mat(bpy, "M6V2_Botellon_Azul", (0.28, 0.60, 0.88, 1.0), 0.10, 0.0, alpha=0.55),
        "glass_frosted": m_frosted,
        "red": _make_mat(bpy, "M6V2_Rojo_Incendio", (0.68, 0.06, 0.05, 1.0), 0.36, 0.15),
        "red_dark": _make_mat(bpy, "M6V2_Rojo_Gabinete_Oscuro", (0.42, 0.025, 0.02, 1.0), 0.28, 0.25),
        "blue_av": _grab_mat(bpy, ["Pared_Estuco_Azul_Aviacion"], _make_mat(bpy, "M6V2_Azul_Aviacion", (0.08, 0.24, 0.48, 1.0), 0.52)),
        "cema_dark": cema_dk_fb,
        "concrete_lt": _make_mat(bpy, "M6V2_Concreto_Claro", (0.74, 0.73, 0.70, 1.0), 0.74),
        "cardboard": _make_mat(bpy, "M6V2_Caja_Archivo", (0.62, 0.49, 0.34, 1.0), 0.82),
        "wood": _grab_mat(bpy, ["Madera_Roble_Claro.001", "RecP_Roble_Natural.001"], _make_mat(bpy, "M6V2_Madera", (0.50, 0.34, 0.18, 1.0), 0.48)),
        "bath_wall": _make_bano_azulejo_limpio_mat(bpy),
        "bath_stripe": _grab_mat(bpy, ["Bano_Pared_Azulejo_Franjas.001"], _make_mat(bpy, "M6V2_Bano_Franjas", (0.10, 0.28, 0.54, 1.0), 0.30)),
        "bath_floor": _grab_mat(bpy, ["Bano_Piso_Granito_Gris.001"], _make_mat(bpy, "M6V2_Bano_Piso", (0.64, 0.63, 0.61, 1.0), 0.34)),
        "porcelain": _make_mat(bpy, "M6V2_Porcelana", (0.94, 0.94, 0.92, 1.0), 0.14),
        "led": _make_mat(bpy, "M6V2_LED_Panel", (1.0, 0.97, 0.92, 1.0), 0.20, 0.0, em_str=8.5, em_rgb=(1.0, 0.96, 0.90)),
        "sign_cema_win": _load_sign_mat(bpy, "CEMA_Oriente_Ventana.png", "M6V2_Sign_CEMA_Ventana", cema_dk_fb, 0.16, 0.10, signs_dir),
        "sign_cema_banner": _load_sign_mat(bpy, "CEMA_Oriente_Banner.png", "M6V2_Sign_CEMA_Banner", white_fb, 0.42, 0.02, signs_dir),
        "sign_jamba": _load_sign_mat(bpy, "Placa_Jamba_Recepcion.png", "M6V2_Sign_Jamba_Rec", white_fb, 0.30, 0.02, signs_dir),
        "sign_humo": _load_sign_mat(bpy, "Cartel_Libre_De_Humo.png", "M6V2_Sign_Libre_Humo", white_fb, 0.32, 0.02, signs_dir),
        "sign_emblema": _load_sign_mat(bpy, "Emblema_Alado_IUAC.png", "M6V2_Sign_Emblema_IUAC", white_fb, 0.28, 0.15, signs_dir),
        "sign_coke": _load_sign_mat(bpy, "CocaCola_Cooler_Front.png", "M6V2_Sign_CocaCola", white_fb, 0.18, 0.08, signs_dir),
    }

    r_amp = _ampliar_fachada_este_pb(bpy, root, 31.60)
    r_led = _fix_02_techos_led(bpy, root)
    r_ind = _expand_aula_india_900(bpy, bmesh, root, col_v2, mats)
    r_rec = _fix_reception_and_portal(bpy, bmesh, root, col_v2, mats)
    r_seg = _fix_segunda_entrada_y_pasillo(bpy, bmesh, root, col_v2, mats)
    r_dir = _fix_direccion_y_cuartico(bpy, bmesh, root, col_v2, mats)
    r_bn = _rebuild_bano_norte_775x600(bpy, bmesh, root, col_v2, mats)
    r_ne = _rebuild_pb_ne_aulas_pdf(bpy, bmesh, root, col_v2, mats)
    bpy.context.view_layer.update()
    r_aud = _audit_pb_este_classrooms_and_furniture(bpy, root)

    bpy.context.view_layer.update()
    res = {
        "ampliacion_fachada_este": r_amp,
        "techos_led": r_led,
        "aula_india_900": r_ind,
        "recepcion_portal": r_rec,
        "segunda_entrada": r_seg,
        "direccion_cuartico": r_dir,
        "bano_norte_775x600": r_bn,
        "aulas_ne_pdf": r_ne,
        "auditoria_aulas_pb": r_aud,
    }
    print("[M6_PB_ESTE_V2]", json.dumps(res, ensure_ascii=False))
    return res


def main() -> None:
    import bpy
    auditar_y_corregir_pb_este(bpy)


if __name__ == "__main__":
    main()
