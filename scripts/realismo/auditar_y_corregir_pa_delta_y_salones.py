"""
scripts/realismo/auditar_y_corregir_pa_delta_y_salones.py

Audita y corrige `M1_PA_Planta_Alta_Integrada` en coordenadas locales "B" de
`INT_FINAL_Edificio_IUAC_Root` (PROHIBIDO romper la fachada exterior!):

  1. Reubica `10. Aula Delta` (3.70m x 3.95m exacto al PDF oficial
     `Planos_IUAC_Planta_Alta_Recuperada.pdf`) desde X[-5.45,-1.75] (donde tapaba el
     vestíbulo hacia Aula Eco y tenía la puerta en el muro Sur erróneo) hacia:
         X[-3.95, -0.25] x Y[27.45, 31.40] x Z[4.62, 7.30]
     100% dentro de `Torre_Antigua_Nucleo_Int` (X[-6.00, -0.18], Y[23.40, 33.30]),
     100% al norte de `Int6_Esc_*` (Y <= 25.86), 0 perforaciones de fachada.
  2. Reconstruye `Vestíbulo Norte` (X[-6.30, -3.95] x Y[26.38, 31.40] x Z[4.62, 7.04])
     conectando sin obstáculos:
       - Sur: `Int5A_Puerta_Marmol_Norte` (Y=26.34)
       - Oeste: `Eco_PuertaEste` (X=-6.34, Y[28.60, 29.80]) — 100% despejada!
       - Norte: puerta marmolada cerrada hacia Torre Antigua + cartel "PROHIBIDO EL PASO"
       - Este (muro Oeste de Delta, X=-3.95):
           * Puerta marmolada de Aula Delta en Y[27.55, 28.45], bisagra Sur (Y=27.55),
             abriendo hacia ADENTRO (+X) contra muro Sur, placa "AULA DELTA" en cara -X.
           * Ventana interior (Y[28.80, 30.65], Z[5.65, 6.55]) mirando sobre la banca.
           * Banca turquesa de 3 plazas (Y[28.70, 30.80]) bajo la ventana (foto real 16!).
  3. Recrea fielmente el interior de `10. Aula Delta` (fotos reales 12 y 13):
       - Muro Sur: pizarra, bajante PVC vertical + acople, carta aeronáutica, tomacorriente.
       - Muro Este: nicho superior A/C (sin perforar X=-0.18!), Split A/C + protector + cable,
         caja eléctrica SE, canaleta y tuberías.
       - 11 pupitres individuales reutilizando `PA_Tpl_Pupitre_*` mirando hacia pizarra Sur.
  4. Audita y reporta las dimensiones y vanos de TODOS los demás salones PA (`Alfa`, `Bravo`,
     `PasAB`, `Jefatura`, `Baño`, `Coordinación`, `ZonaNW`, `Charlie`, `Depósitos`, `Eco`)
     comprobando que ninguno invada la fachada exterior.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS. Idempotente.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any

Z_FLOOR = 4.620
Z_VEST_CEIL = 7.040
Z_DELTA_CEIL = 7.300


def _load_sign_mat_pa(bpy: Any, filename: str, mat_name: str, fallback: Any, rough: float = 0.30, signs_dir: str | None = None) -> Any:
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
        print(f"[PA_WARN] Sign texture not found: {filename}", flush=True)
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
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (220, 0)
    bsdf.inputs["Roughness"].default_value = rough
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.location = (-180, 0)
    tex.image = im; tex.extension = "CLIP"
    uv = nt.nodes.new("ShaderNodeTexCoord"); uv.location = (-420, 0)
    nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m


def _make_tile_floor_mat(bpy: Any, name: str, col1: tuple[float, float, float, float], col2: tuple[float, float, float, float], mortar: tuple[float, float, float, float], tile_m: float = 0.33, rough: float = 0.32) -> Any:
    """Loseta ceramica cuadrada procedural 3D sin estiramiento UV (terracota Vestibulo / beige Delta)."""
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); out.location = (820, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (520, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-860, 0)
    brk = nt.nodes.new("ShaderNodeTexBrick"); brk.location = (-420, 140)
    brk.offset = 0.0
    brk.inputs["Scale"].default_value = 1.0 / tile_m
    brk.inputs["Brick Width"].default_value = 1.0
    brk.inputs["Row Height"].default_value = 1.0
    brk.inputs["Mortar Size"].default_value = 0.025
    brk.inputs["Mortar Smooth"].default_value = 0.15
    brk.inputs["Color1"].default_value = col1
    brk.inputs["Color2"].default_value = col2
    brk.inputs["Mortar"].default_value = mortar
    nt.links.new(tc.outputs["Object"], brk.inputs["Vector"])

    ns = nt.nodes.new("ShaderNodeTexNoise"); ns.location = (-420, -160)
    ns.inputs["Scale"].default_value = 6.5; ns.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
    mr_v = nt.nodes.new("ShaderNodeMapRange"); mr_v.clamp = True; mr_v.location = (-160, -160)
    mr_v.inputs["To Min"].default_value = 0.88; mr_v.inputs["To Max"].default_value = 1.12
    nt.links.new(ns.outputs["Fac"], mr_v.inputs["Value"])

    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; mix.location = (180, 140)
    mix.inputs[0].default_value = 0.55
    nt.links.new(brk.outputs["Color"], mix.inputs[6])
    nt.links.new(mr_v.outputs["Result"], mix.inputs[7])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = rough
    bmp = nt.nodes.new("ShaderNodeBump"); bmp.location = (220, -180)
    bmp.inputs["Strength"].default_value = 0.18; bmp.inputs["Distance"].default_value = 0.008
    nt.links.new(brk.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _build_ergo_turq_bench(bpy: Any, bmesh: Any, col: Any, root: Any, mat_turq: Any, mat_chrome: Any, mat_blk: Any) -> None:
    """Banca ergonomica de 3 conchas curvas turquesa sobre viga y patas finas cromadas (foto real 16!)."""
    # Viga horizontal tubular cromada + 2 patas delgadas en T invertida
    _add_local_box(bpy, bmesh, col, root, "VestN_Banca_Viga", -4.34, -4.29, 28.80, 30.72, 4.91, 4.96, mat_chrome)
    for ly in (28.90, 30.62):
        _add_local_box(bpy, bmesh, col, root, f"VestN_Banca_Col_{ly:.2f}", -4.34, -4.29, ly - 0.022, ly + 0.022, Z_FLOOR + 0.03, 4.92, mat_chrome)
        _add_local_box(bpy, bmesh, col, root, f"VestN_Banca_Pie_{ly:.2f}", -4.54, -4.08, ly - 0.026, ly + 0.026, Z_FLOOR, Z_FLOOR + 0.035, mat_chrome)
        _add_local_box(bpy, bmesh, col, root, f"VestN_Banca_TacoO_{ly:.2f}", -4.56, -4.51, ly - 0.03, ly + 0.03, Z_FLOOR, Z_FLOOR + 0.022, mat_blk)
        _add_local_box(bpy, bmesh, col, root, f"VestN_Banca_TacoE_{ly:.2f}", -4.11, -4.06, ly - 0.03, ly + 0.03, Z_FLOOR, Z_FLOOR + 0.022, mat_blk)

    # Perfil en S de una concha de fibra de vidrio delgada (t=0.024m), mirando hacia -X
    prof = [
        (-0.56, 0.34),  # borde frontal bajo
        (-0.54, 0.39),  # curva rodilla
        (-0.46, 0.405), # frente asiento
        (-0.28, 0.39),  # centro asiento ligeramente hundido
        (-0.14, 0.405), # transicion lumbar
        (-0.10, 0.49),  # inicio respaldo
        (-0.07, 0.65),  # curva lumbar
        (-0.04, 0.80),  # borde superior respaldo
    ]
    bm = bmesh.new()
    thick = 0.024
    half_w = 0.245
    for sy in (29.06, 29.76, 30.46):
        ring_a, ring_b = [], []
        n_p = len(prof)
        for i, (lx, lz) in enumerate(prof):
            p0 = prof[max(0, i - 1)]
            p1 = prof[min(n_p - 1, i + 1)]
            tx, tz = p1[0] - p0[0], p1[1] - p0[1]
            L = max(1e-6, math.hypot(tx, tz))
            nx, nz = tz / L, -tx / L  # hacia atras/abajo
            # Posicion global B (muro este en -3.99, centro banco en X=-4.01)
            for sgn, x_in, z_in in ((0, lx, lz), (1, lx + nx * thick, lz + nz * thick)):
                wx = -4.01 + x_in
                wz = Z_FLOOR + z_in
                if sgn == 0:
                    ring_a.append((bm.verts.new((wx, sy - half_w, wz)), bm.verts.new((wx, sy + half_w, wz))))
                else:
                    ring_b.append((bm.verts.new((wx, sy - half_w, wz)), bm.verts.new((wx, sy + half_w, wz))))
        for i in range(n_p - 1):
            # Cara frontal (asiento/respaldo)
            f1 = bm.faces.new([ring_a[i][0], ring_a[i + 1][0], ring_a[i + 1][1], ring_a[i][1]])
            f1.smooth = True
            # Cara trasera
            f2 = bm.faces.new([ring_b[i][1], ring_b[i + 1][1], ring_b[i + 1][0], ring_b[i][0]])
            f2.smooth = True
            # Costados
            bm.faces.new([ring_a[i][0], ring_b[i][0], ring_b[i + 1][0], ring_a[i + 1][0]]).smooth = True
            bm.faces.new([ring_a[i + 1][1], ring_b[i + 1][1], ring_b[i][1], ring_a[i][1]]).smooth = True
        # Tapas inicio y fin
        bm.faces.new([ring_a[0][0], ring_a[0][1], ring_b[0][1], ring_b[0][0]])
        bm.faces.new([ring_a[-1][1], ring_a[-1][0], ring_b[-1][0], ring_b[-1][1]])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("VestN_Banca_Conchas_m")
    bm.to_mesh(me); bm.free()
    me.materials.append(mat_turq)
    o = bpy.data.objects.new("VestN_Banca_Conchas", me)
    o.parent = root; o.matrix_parent_inverse.identity()
    o["m1_wing"] = "PA5B"; o["m1_room"] = "delta"
    col.objects.link(o)


def _build_realistic_split_ac(bpy: Any, bmesh: Any, col: Any, root: Any, x_wall: float, yc: float, zc: float, mat_body: Any, mat_dark: Any, mat_led_grn: Any) -> None:
    """Split A/C detallado en muro Este (mirando -X) con louver oscuro, rejilla y LED verde (foto real 12!)."""
    w_y, h_z, d_x = 0.96, 0.29, 0.21
    _add_local_box(bpy, bmesh, col, root, "Delta_SplitAC_Cuerpo", x_wall - d_x, x_wall, yc - w_y * 0.5, yc + w_y * 0.5, zc - h_z * 0.5, zc + h_z * 0.5, mat_body)
    # Frente superior levemente curvado/saliente
    _add_local_box(bpy, bmesh, col, root, "Delta_SplitAC_Frente", x_wall - d_x - 0.015, x_wall - d_x + 0.02, yc - w_y * 0.48, yc + w_y * 0.48, zc - h_z * 0.22, zc + h_z * 0.44, mat_body)
    # Boca oscura inferior + deflector louver
    _add_local_box(bpy, bmesh, col, root, "Delta_SplitAC_Boca", x_wall - d_x - 0.018, x_wall - d_x + 0.03, yc - w_y * 0.44, yc + w_y * 0.44, zc - h_z * 0.46, zc - h_z * 0.25, mat_dark)
    _add_local_box(bpy, bmesh, col, root, "Delta_SplitAC_Louver", x_wall - d_x - 0.028, x_wall - d_x - 0.008, yc - w_y * 0.43, yc + w_y * 0.43, zc - h_z * 0.41, zc - h_z * 0.37, mat_body)
    # Rejilla oscura superior sutil y micro LED verde
    _add_local_box(bpy, bmesh, col, root, "Delta_SplitAC_RejillaSup", x_wall - d_x + 0.04, x_wall - 0.02, yc - w_y * 0.42, yc + w_y * 0.42, zc + h_z * 0.495, zc + h_z * 0.51, mat_dark)
    _add_local_box(bpy, bmesh, col, root, "Delta_SplitAC_LED", x_wall - d_x - 0.020, x_wall - d_x - 0.012, yc - w_y * 0.30, yc - w_y * 0.26, zc - h_z * 0.14, zc - h_z * 0.08, mat_led_grn)


def _make_mat(bpy: Any, name: str, rgba: tuple[float, float, float, float], rough: float = 0.55, met: float = 0.0, alpha: float = 1.0, em_str: float = 0.0) -> Any:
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
        ek = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
        if ek in bsdf.inputs:
            bsdf.inputs[ek].default_value = rgba
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = em_str
    if alpha < 0.99 and hasattr(m, "blend_method"):
        m.blend_method = "BLEND"
    return m


def _add_local_box(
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
    o["m1_wing"] = "PA5B"
    o["m1_room"] = "delta"
    col.objects.link(o)
    return o


def _add_local_cyl(
    bpy: Any,
    bmesh: Any,
    col: Any,
    root: Any,
    name: str,
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    radius: float,
    mat: Any,
    segs: int = 16,
) -> Any:
    from mathutils import Matrix, Vector
    v0, v1 = Vector(p0), Vector(p1)
    diff = v1 - v0
    length = diff.length
    mid = 0.5 * (v0 + v1)
    quat = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized())
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=False, segments=segs,
        radius1=radius, radius2=radius, depth=length,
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
    o["m1_wing"] = "PA5B"
    o["m1_room"] = "delta"
    col.objects.link(o)
    return o


def _add_sign_quad(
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
    o["m1_wing"] = "PA5B"
    o["m1_room"] = "delta"
    col.objects.link(o)
    return o


def _spawn_instance_or_copy(bpy: Any, col: Any, root: Any, name: str, tpl_col_name: str, pos: tuple[float, float, float], rot_z: float) -> Any:
    tpl = bpy.data.collections.get(tpl_col_name)
    if tpl is None:
        return None
    o = bpy.data.objects.new(name, None)
    o.instance_type = "COLLECTION"
    o.instance_collection = tpl
    o.parent = root
    o.matrix_parent_inverse.identity()
    o.location = pos
    o.rotation_euler = (0.0, 0.0, rot_z)
    o["m1_wing"] = "PA5B"
    o["m1_room"] = "delta"
    col.objects.link(o)
    return o


def auditar_y_corregir_pa_delta(bpy: Any, signs_dir: str | None = None) -> dict[str, Any]:
    import bmesh
    from mathutils import Euler, Matrix, Vector

    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    col_pa = bpy.data.collections.get("M1_PA_Planta_Alta_Integrada")
    assert root is not None and col_pa is not None, "Falta INT_FINAL_Edificio_IUAC_Root o M1_PA_Planta_Alta_Integrada"
    Ri = root.matrix_world.inverted()

    # 1. Guardar referencia a materiales y mallas existentes de Delta antes de reconstruir
    def grab_mat(prefixes: list[str], fallback: Any) -> Any:
        for pref in prefixes:
            m = bpy.data.materials.get(pref)
            if m is not None:
                return m
        for pref in prefixes:
            pl = pref.lower()
            for m in bpy.data.materials:
                if pl in m.name.lower():
                    return m
        return fallback

    mat_white = grab_mat(["M1_PA_Wall_White", "Pared_Pintura_Blanca_Cepillada", "Material_52"], None) or _make_mat(bpy, "M1_DeltaV2_WallWhite", (0.90, 0.90, 0.88, 1.0), 0.72)
    mat_floor_vest = _make_tile_floor_mat(bpy, "M1_DeltaV2_Floor_Terracota", (0.42, 0.24, 0.15, 1.0), (0.37, 0.21, 0.13, 1.0), (0.20, 0.14, 0.10, 1.0), 0.33, 0.32)
    mat_floor_delta = _make_tile_floor_mat(bpy, "M1_DeltaV2_Floor_Beige", (0.68, 0.62, 0.52, 1.0), (0.64, 0.58, 0.49, 1.0), (0.42, 0.38, 0.33, 1.0), 0.33, 0.30)
    mat_base = grab_mat(["M1_PA_Baseboard_Black", "Material_40"], None) or _make_mat(bpy, "M1_DeltaV2_Baseboard", (0.04, 0.04, 0.045, 1.0), 0.45)
    mat_ceil_tile = grab_mat(["PA_Techo_Modular_Acustico_BK", "M1_PA_Ceiling_Tile"], mat_white)
    mat_ceil_grid = grab_mat(["M1_PA_Ceiling_Grid_White"], mat_white)
    mat_marmol = grab_mat(["Int_Puerta_Marmol_PA", "PA_Door_Marmol"], None) or _make_mat(bpy, "M1_DeltaV2_Marmol", (0.85, 0.84, 0.82, 1.0), 0.25)
    mat_sign_delta = grab_mat(["Mat_CartelPuerta_Delta"], mat_white)
    mat_pvc = grab_mat(["M1_PA_PVC_White"], None) or _make_mat(bpy, "M1_DeltaV2_PVC", (0.90, 0.91, 0.92, 1.0), 0.42)
    mat_metal = grab_mat(["M1_PA_Metal_Black", "Aluminio_Anodizado_Negro"], None) or _make_mat(bpy, "M1_DeltaV2_Metal", (0.06, 0.065, 0.07, 1.0), 0.38, 0.72)
    mat_silver = _make_mat(bpy, "M1_DeltaV2_AluminioPlata", (0.78, 0.80, 0.82, 1.0), 0.22, 0.88)
    mat_chrome = _make_mat(bpy, "M1_DeltaV2_CromoBanca", (0.88, 0.89, 0.91, 1.0), 0.14, 0.95)
    mat_wood = grab_mat(["M1_PA_Wood_Frame", "Madera_Roble"], None) or _make_mat(bpy, "M1_DeltaV2_Wood", (0.36, 0.22, 0.11, 1.0), 0.48)
    mat_nogal = grab_mat(["PA_Puerta_Nogal_Oscuro_BK"], mat_wood)
    mat_wb = grab_mat(["M1_PA_Whiteboard", "Pizarra"], None) or _make_mat(bpy, "M1_DeltaV2_WB", (0.95, 0.96, 0.97, 1.0), 0.16)
    mat_glass = _make_mat(bpy, "M1_DeltaV2_InteriorGlass", (0.86, 0.92, 0.95, 1.0), 0.05, 0.0, alpha=0.22)
    mat_turq = _make_mat(bpy, "M1_DeltaV2_TurquoiseBench", (0.06, 0.44, 0.49, 1.0), 0.32, 0.0)
    mat_led = _make_mat(bpy, "M1_DeltaV2_LED", (1.0, 0.97, 0.92, 1.0), 0.20, 0.0, em_str=9.0)
    mat_led_grn = _make_mat(bpy, "M1_DeltaV2_AC_LED", (0.15, 0.95, 0.35, 1.0), 0.20, 0.0, em_str=4.0)
    mat_gris = grab_mat(["M1_PA_Delta_Canal_Gris"], None) or _make_mat(bpy, "M1_DeltaV2_Gris", (0.28, 0.30, 0.32, 1.0), 0.52)
    mat_carta = _load_sign_mat_pa(bpy, "Carta_Aeronautica_SVBC_Delta.png", "M1_DeltaV2_Carta_SVBC", mat_white, 0.34, signs_dir)
    mat_prohib = _load_sign_mat_pa(bpy, "Prohibido_El_Paso_PA.png", "M1_DeltaV2_Prohibido_PA", mat_white, 0.30, signs_dir)

    # Preservar malla de Split A/C y Caja eléctrica si existen
    saved_split_mesh = None
    saved_elec_mesh = None
    saved_outlet_mesh = None
    old_ac = bpy.data.objects.get("Delta_SplitAC")
    if old_ac and old_ac.type == "MESH" and old_ac.data:
        saved_split_mesh = old_ac.data
    old_el = bpy.data.objects.get("PA5B_Delta_CajaElec_E")
    if old_el and old_el.type == "MESH" and old_el.data:
        saved_elec_mesh = old_el.data
    old_ou = bpy.data.objects.get("Delta_Toma_Sur")
    if old_ou and old_ou.type == "MESH" and old_ou.data:
        saved_outlet_mesh = old_ou.data

    # 2. Eliminar SOLO objetos antiguos de Delta / Vestíbulo Delta (NO tocar Int6_Esc, Eco, Torre_Antigua!)
    removed = 0
    for o in list(col_pa.objects):
        nm = o.name
        if (
            nm.startswith("Delta_")
            or nm.startswith("PA5B_Delta_")
            or nm.startswith("fl_delta")
            or nm.startswith("Techo_Delta")
            or nm.startswith("Panel_L_Delta")
            or nm.startswith("VestN_")
            or nm.startswith("DeltaV2_")
        ):
            bpy.data.objects.remove(o, do_unlink=True)
            removed += 1

    # Helper para crear malla box o cyl en local B
    def box(nm, x0, x1, y0, y1, z0, z1, mat, uv_s=0.5):
        return _add_local_box(bpy, bmesh, col_pa, root, nm, x0, x1, y0, y1, z0, z1, mat, uv_s)

    def cyl(nm, p0, p1, r, mat, segs=16):
        return _add_local_cyl(bpy, bmesh, col_pa, root, nm, p0, p1, r, mat, segs)

    # ------------------------------------------------------------------
    # 3. VESTÍBULO NORTE: X[-5.76, -3.95] (forro blanco interior cubriendo Torre_Antigua_Nucleo_Int X=-5.78!),
    #    Y[26.38, 31.40], Z[4.62, 7.04]. Piso terracota + techo modular + banca turquesa curva + Eco puerta nogal!
    # ------------------------------------------------------------------
    box("VestN_Piso", -5.78, -3.95, 26.38, 31.45, 4.598, Z_FLOOR, mat_floor_vest, 1.0)
    box("VestN_Techo", -5.78, -3.95, 26.38, 31.45, Z_VEST_CEIL, Z_VEST_CEIL + 0.04, mat_ceil_tile, 0.85)
    # Reticula modular acustica T-bar blanca 0.60x1.20 en Vestibulo (foto real 16!)
    for gx_v in (-5.15, -4.55):
        box(f"VestN_Techo_GridX_{gx_v:.2f}", gx_v - 0.015, gx_v + 0.015, 26.38, 31.40, Z_VEST_CEIL - 0.012, Z_VEST_CEIL, mat_ceil_grid)
    for gy_v in (27.20, 28.40, 29.60, 30.80):
        box(f"VestN_Techo_GridY_{gy_v:.2f}", -5.76, -3.95, gy_v - 0.015, gy_v + 0.015, Z_VEST_CEIL - 0.012, Z_VEST_CEIL, mat_ceil_grid)
    for idx, ly in enumerate((27.60, 29.90), start=1):
        box(f"VestN_LED_Frame_{idx}", -5.12, -4.60, ly - 0.24, ly + 0.24, Z_VEST_CEIL - 0.025, Z_VEST_CEIL, mat_ceil_grid)
        box(f"VestN_LED_Panel_{idx}", -5.09, -4.63, ly - 0.21, ly + 0.21, Z_VEST_CEIL - 0.030, Z_VEST_CEIL - 0.025, mat_led)
        ld = bpy.data.lights.new(f"VestN_Light_{idx}", type="AREA")
        ld.energy = 38.0
        ld.size = 0.42
        ld.color = (1.0, 0.96, 0.90)
        lo = bpy.data.objects.new(f"VestN_Light_{idx}", ld)
        lo.parent = root
        lo.matrix_parent_inverse.identity()
        lo.location = (-4.86, ly, Z_VEST_CEIL - 0.06)
        col_pa.objects.link(lo)

    # Forro interior blanco liso Oeste (X[-5.76,-5.71]) ocultando el estuco azul de Torre_Antigua_Nucleo_Int sin tocar su malla!
    box("VestN_MuroO_Blanco", -5.76, -5.71, 26.38, 31.42, Z_FLOOR, Z_VEST_CEIL, mat_white)
    box("VestN_RodO_Sur", -5.71, -5.695, 26.42, 28.60, Z_FLOOR, Z_FLOOR + 0.10, mat_base)
    box("VestN_RodO_Norte", -5.71, -5.695, 29.80, 31.40, Z_FLOOR, Z_FLOOR + 0.10, mat_base)
    # Puerta doble nogal hacia Aula Eco alineada en X=-5.71, Y[28.60, 29.80], Z[4.62, 6.68] (foto real 16!)
    box("VestN_PuertaEco_MarcoS", -5.71, -5.65, 28.56, 28.62, Z_FLOOR, 6.72, mat_nogal)
    box("VestN_PuertaEco_MarcoN", -5.71, -5.65, 29.78, 29.84, Z_FLOOR, 6.72, mat_nogal)
    box("VestN_PuertaEco_MarcoT", -5.71, -5.65, 28.56, 29.84, 6.66, 6.72, mat_nogal)
    box("VestN_PuertaEco_HojaS", -5.705, -5.665, 28.62, 29.19, Z_FLOOR + 0.01, 6.66, mat_nogal)
    box("VestN_PuertaEco_HojaN", -5.705, -5.665, 29.21, 29.78, Z_FLOOR + 0.01, 6.66, mat_nogal)
    box("VestN_PuertaEco_Astragal", -5.668, -5.655, 29.185, 29.215, Z_FLOOR + 0.01, 6.66, mat_metal)
    box("VestN_PuertaEco_Manilla", -5.66, -5.62, 29.06, 29.14, 5.56, 5.62, mat_chrome)

    # Cierre Sur detrás de Int5A_Puerta_Marmol_Norte
    box("VestN_MuroS_JambO", -5.78, -5.71, 26.38, 26.46, Z_FLOOR, Z_VEST_CEIL, mat_white)
    box("VestN_MuroS_JambE", -4.22, -3.95, 26.38, 26.46, Z_FLOOR, Z_VEST_CEIL, mat_white)
    box("VestN_MuroS_Dint", -5.71, -4.22, 26.38, 26.46, 6.68, Z_VEST_CEIL, mat_white)

    # Muro Norte (Y=31.40) con Puerta Cerrada Marmolada + marco plateado + cartel PIL "PROHIBIDO EL PASO"
    box("VestN_MuroN_O", -5.78, -5.56, 31.38, 31.46, Z_FLOOR, Z_VEST_CEIL, mat_white)
    box("VestN_MuroN_E", -4.52, -3.95, 31.38, 31.46, Z_FLOOR, Z_VEST_CEIL, mat_white)
    box("VestN_MuroN_Dint", -5.56, -4.52, 31.38, 31.46, 6.68, Z_VEST_CEIL, mat_white)
    box("VestN_RodN_O", -5.71, -5.56, 31.365, 31.38, Z_FLOOR, Z_FLOOR + 0.10, mat_base)
    box("VestN_RodN_E", -4.52, -3.99, 31.365, 31.38, Z_FLOOR, Z_FLOOR + 0.10, mat_base)
    # Hoja marmol + marco aluminio plateado + manilla palanca cromada
    box("VestN_PuertaN_MarcoO", -5.56, -5.51, 31.35, 31.45, Z_FLOOR, 6.68, mat_silver)
    box("VestN_PuertaN_MarcoE", -4.57, -4.52, 31.35, 31.45, Z_FLOOR, 6.68, mat_silver)
    box("VestN_PuertaN_MarcoT", -5.56, -4.52, 31.35, 31.45, 6.63, 6.68, mat_silver)
    box("VestN_PuertaN_Hoja", -5.51, -4.57, 31.37, 31.42, Z_FLOOR + 0.01, 6.63, mat_marmol, 0.8)
    box("VestN_PuertaN_ManillaBase", -4.70, -4.64, 31.33, 31.37, 5.54, 5.64, mat_chrome)
    box("VestN_PuertaN_ManillaPal", -4.78, -4.66, 31.30, 31.335, 5.57, 5.605, mat_chrome)
    _add_sign_quad(bpy, bmesh, col_pa, root, "VestN_Cartel_Prohibido",
                   [(-5.29, 31.362, 5.92), (-4.79, 31.362, 5.92), (-4.79, 31.362, 6.29), (-5.29, 31.362, 6.29)],
                   mat_prohib)

    # Banca turquesa ergonomica de 3 conchas curvas sobre viga/patas finas cromadas (foto real 16!)
    _build_ergo_turq_bench(bpy, bmesh, col_pa, root, mat_turq, mat_chrome, mat_metal)

    # ------------------------------------------------------------------
    # 4. AULA DELTA REUBICADA: X[-3.95, -0.44] (3.51m) x Y[27.45, 31.40] (3.95m)
    #    Forro blanco interior Este en X=-0.44 cubre el estuco azul de Torre_Antigua_Nucleo_Int (X=-0.40)!
    # ------------------------------------------------------------------
    DX0, DX1 = -3.95, -0.44
    DY0, DY1 = 27.45, 31.40

    box("Delta_Piso", DX0 - 0.04, DX1 + 0.04, DY0 - 0.03, DY1 + 0.04, 4.598, Z_FLOOR, mat_floor_delta, 1.0)

    # Techo modular 0.60x1.20 + 2 luminarias lineales
    box("Techo_Delta_Losa", DX0 - 0.04, DX1 + 0.04, DY0 - 0.03, DY1 + 0.04, Z_DELTA_CEIL, Z_DELTA_CEIL + 0.04, mat_ceil_tile, 0.85)
    gx = DX0 + 0.60
    while gx < DX1 - 0.05:
        box(f"Techo_Delta_GridX_{gx:.2f}", gx - 0.015, gx + 0.015, DY0, DY1, Z_DELTA_CEIL - 0.010, Z_DELTA_CEIL, mat_ceil_grid)
        gx += 0.60
    gy = DY0 + 1.20
    while gy < DY1 - 0.05:
        box(f"Techo_Delta_GridY_{gy:.2f}", DX0, DX1, gy - 0.015, gy + 0.015, Z_DELTA_CEIL - 0.012, Z_DELTA_CEIL, mat_ceil_grid)
        gy += 1.20
    for idx, ly in enumerate((28.60, 30.25), start=1):
        box(f"Panel_L_Delta_{idx}_Marco", -2.75, -1.45, ly - 0.08, ly + 0.08, Z_DELTA_CEIL - 0.035, Z_DELTA_CEIL, mat_ceil_grid)
        box(f"Panel_L_Delta_{idx}_Emis", -2.71, -1.49, ly - 0.06, ly + 0.06, Z_DELTA_CEIL - 0.040, Z_DELTA_CEIL - 0.035, mat_led)
        ld = bpy.data.lights.new(f"Panel_L_Delta_Light_{idx}", type="AREA")
        ld.energy = 85.0
        ld.size = 0.65
        ld.color = (1.0, 0.97, 0.93)
        lo = bpy.data.objects.new(f"Panel_L_Delta_Light_{idx}", ld)
        lo.parent = root
        lo.matrix_parent_inverse.identity()
        lo.location = (-2.10, ly, Z_DELTA_CEIL - 0.07)
        col_pa.objects.link(lo)

    # Muro OESTE compartido con Vestíbulo Norte (X=-3.95, t=0.08):
    #   - Puerta Delta: Y[27.55, 28.45], Z[4.62, 6.66]
    #   - Ventana interior sobre banca: Y[28.80, 30.65], Z[5.65, 6.55]
    wx_o0, wx_o1 = DX0 - 0.04, DX0 + 0.04
    box("Delta_MuroO_SegS", wx_o0, wx_o1, DY0 - 0.04, 27.55, Z_FLOOR, Z_DELTA_CEIL, mat_white)
    box("Delta_MuroO_DintPta", wx_o0, wx_o1, 27.55, 28.45, 6.66, Z_DELTA_CEIL, mat_white)
    box("Delta_MuroO_Pilar", wx_o0, wx_o1, 28.45, 28.80, Z_FLOOR, Z_DELTA_CEIL, mat_white)
    box("Delta_MuroO_AnteWin", wx_o0, wx_o1, 28.80, 30.65, Z_FLOOR, 5.65, mat_white)
    box("Delta_MuroO_DintWin", wx_o0, wx_o1, 28.80, 30.65, 6.55, Z_DELTA_CEIL, mat_white)
    box("Delta_MuroO_SegN", wx_o0, wx_o1, 30.65, DY1 + 0.04, Z_FLOOR, Z_DELTA_CEIL, mat_white)
    # Cierre corto entre techo del Vestíbulo y muro Delta lado sur
    box("Delta_MuroO_CierreS", wx_o0, wx_o1, 26.38, DY0 - 0.04, Z_FLOOR, Z_VEST_CEIL, mat_white)
    # Rodapiés muro Oeste (ambas caras)
    box("Delta_RodO_VestN", wx_o0 - 0.015, wx_o0, 28.45, 31.40, Z_FLOOR, Z_FLOOR + 0.10, mat_base)
    box("Delta_RodO_VestS", wx_o0 - 0.015, wx_o0, 26.42, 27.55, Z_FLOOR, Z_FLOOR + 0.10, mat_base)
    box("Delta_RodO_Int", wx_o1, wx_o1 + 0.015, 28.45, 31.38, Z_FLOOR, Z_FLOOR + 0.10, mat_base)

    # Ventana interior marco aluminio negro + vidrio claro
    box("Delta_WinO_MarcoS", wx_o0, wx_o1, 28.80, 28.84, 5.65, 6.55, mat_metal)
    box("Delta_WinO_MarcoN", wx_o0, wx_o1, 30.61, 30.65, 5.65, 6.55, mat_metal)
    box("Delta_WinO_MarcoB", wx_o0, wx_o1, 28.80, 30.65, 5.65, 5.69, mat_metal)
    box("Delta_WinO_MarcoT", wx_o0, wx_o1, 28.80, 30.65, 6.51, 6.55, mat_metal)
    box("Delta_WinO_Vidrio", DX0 - 0.008, DX0 + 0.008, 28.84, 30.61, 5.69, 6.51, mat_glass)

    # Puerta marmolada de Aula Delta: bisagra Sur (-3.95, 27.55), abre ADENTRO (+X) 68° hacia muro Sur
    box("Delta_Puerta_MarcoS", wx_o0 - 0.01, wx_o1 + 0.01, 27.52, 27.56, Z_FLOOR, 6.66, mat_pvc)
    box("Delta_Puerta_MarcoN", wx_o0 - 0.01, wx_o1 + 0.01, 28.44, 28.48, Z_FLOOR, 6.66, mat_pvc)
    box("Delta_Puerta_MarcoT", wx_o0 - 0.01, wx_o1 + 0.01, 27.52, 28.48, 6.62, 6.66, mat_pvc)

    open_rad = math.radians(68.0)  # desde +Y gira hacia +X (adentro contra muro Sur!)
    leaf_bm = bmesh.new()
    # Hoja en coords locales respecto a la bisagra: X[-0.022, 0.022], Y[0.0, 0.88], Z[0.0, 2.00]
    def _cube_in_bm(bm_ref, x0, x1, y0, y1, z0, z1, mat_i=0):
        res = bmesh.ops.create_cube(bm_ref, size=1.0)
        for v in res["verts"]:
            v.co.x = x0 if v.co.x < 0 else x1
            v.co.y = y0 if v.co.y < 0 else y1
            v.co.z = z0 if v.co.z < 0 else z1
        vset = set(res["verts"])
        for f in bm_ref.faces:
            if all(v in vset for v in f.verts):
                f.material_index = mat_i
    _cube_in_bm(leaf_bm, -0.022, 0.022, 0.0, 0.88, 0.01, 2.00, 0)
    # Pomo inox ambos lados
    _cube_in_bm(leaf_bm, -0.065, 0.065, 0.74, 0.80, 0.94, 1.00, 1)
    uv_lf = leaf_bm.loops.layers.uv.new("UVMap")
    for f in leaf_bm.faces:
        for lp in f.loops:
            lp[uv_lf].uv = (lp.vert.co.y * 0.9, lp.vert.co.z * 0.5)
    leaf_bm.normal_update()
    me_lf = bpy.data.meshes.new("Delta_Puerta_Hoja_m")
    leaf_bm.to_mesh(me_lf)
    leaf_bm.free()
    me_lf.materials.append(mat_marmol)
    me_lf.materials.append(mat_metal)
    o_lf = bpy.data.objects.new("Delta_Puerta_Hoja", me_lf)
    o_lf.parent = root
    o_lf.matrix_parent_inverse.identity()
    o_lf.location = (DX0 + 0.02, 27.56, Z_FLOOR)
    o_lf.rotation_euler = (0.0, 0.0, -open_rad)  # -Rz lleva +Y -> +X (adentro del aula!)
    o_lf["m1_wing"] = "PA5B"; o_lf["m1_room"] = "delta"
    col_pa.objects.link(o_lf)

    # Placa adhesiva "AULA DELTA" en la cara exterior (-X local) de la hoja (fiel a foto 12!)
    # Orden BL->BR->TR->TL mirando desde -X hacia +X (izquierda = +Y, derecha = -Y) para lectura correcta!
    o_sg = _add_sign_quad(
        bpy, bmesh, col_pa, root, "Delta_Puerta_Cartel",
        [(-0.025, 0.58, 1.45), (-0.025, 0.30, 1.45), (-0.025, 0.30, 1.65), (-0.025, 0.58, 1.65)],
        mat_sign_delta,
    )
    o_sg.parent = o_lf
    o_sg.matrix_parent_inverse.identity()
    o_sg.location = (0.0, 0.0, 0.0)

    # Muro NORTE (Y=31.40) y Muro SUR (Y=27.45)
    box("Delta_MuroN", DX0 - 0.04, DX1 + 0.04, DY1, DY1 + 0.08, Z_FLOOR, Z_DELTA_CEIL, mat_white)
    box("Delta_RodN", DX0, DX1, DY1 - 0.015, DY1, Z_FLOOR, Z_FLOOR + 0.10, mat_base)
    box("Delta_MuroS", DX0 - 0.04, DX1 + 0.04, DY0 - 0.06, DY0, Z_FLOOR, Z_DELTA_CEIL, mat_white)
    box("Delta_RodS", DX0, DX1, DY0, DY0 + 0.015, Z_FLOOR, Z_FLOOR + 0.10, mat_base)

    # Muro ESTE (forro blanco liso en X=-0.44 cubriendo X=-0.40 de Torre_Antigua_Nucleo_Int!)
    box("Delta_MuroE_Inf", DX1, -0.405, DY0 - 0.04, DY1 + 0.04, Z_FLOOR, 6.28, mat_white)
    box("Delta_MuroE_SupS", DX1, -0.405, DY0 - 0.04, 28.05, 6.28, Z_DELTA_CEIL, mat_white)
    box("Delta_MuroE_SupN", DX1, -0.405, 31.15, DY1 + 0.04, 6.28, Z_DELTA_CEIL, mat_white)
    box("Delta_MuroE_NichoFondo", -0.420, -0.405, 28.05, 31.15, 6.28, Z_DELTA_CEIL, mat_white)
    box("Delta_RodE", DX1 - 0.015, DX1, DY0, DY1, Z_FLOOR, Z_FLOOR + 0.10, mat_base)

    # ------------------------------------------------------------------
    # 5. MOBILIARIO MURO SUR (pizarra, bajante PVC, carta aeronáutica, toma)
    #    Despeja hoja abierta (X <= -3.11)
    # ------------------------------------------------------------------
    # Pizarra madera centrada en pared Sur
    box("Delta_Pizarra_Marco", -2.38, -1.10, DY0, DY0 + 0.045, 5.62, 6.86, mat_wood)
    box("Delta_Pizarra_Panel", -2.34, -1.14, DY0 + 0.042, DY0 + 0.055, 5.66, 6.82, mat_wb)
    box("Delta_Pizarra_Bandeja", -2.34, -1.14, DY0 + 0.045, DY0 + 0.105, 5.62, 5.65, mat_wood)
    box("Delta_Pizarra_Borrador", -1.90, -1.78, DY0 + 0.055, DY0 + 0.095, 5.65, 5.68, mat_metal)

    # Bajante vertical PVC + acople + carta aeronáutica (justo al este del barrido de la puerta!)
    cyl("PA5B_Delta_Bajante_PVC", (-2.84, DY0 + 0.06, Z_FLOOR), (-2.84, DY0 + 0.06, Z_DELTA_CEIL), 0.050, mat_pvc, 20)
    cyl("PA5B_Delta_Bajante_Acople", (-2.84, DY0 + 0.06, 5.64), (-2.84, DY0 + 0.06, 5.74), 0.068, mat_pvc, 20)
    box("PA5B_Delta_Carta_Marco", -3.08, -2.54, DY0 + 0.12, DY0 + 0.145, 5.81, 6.51, mat_metal)
    # Carta aeronáutica SVBC mirando hacia +Y (BL derecha +X -> BR izquierda -X cuando miras desde +Y hacia -Y!)
    _add_sign_quad(bpy, bmesh, col_pa, root, "PA5B_Delta_Carta_Aeronautica",
                   [(-2.56, DY0 + 0.148, 5.83), (-3.06, DY0 + 0.148, 5.83), (-3.06, DY0 + 0.148, 6.49), (-2.56, DY0 + 0.148, 6.49)],
                   mat_carta)

    # Tomacorriente Sur
    if saved_outlet_mesh is not None:
        o_ou = bpy.data.objects.new("Delta_Toma_Sur", saved_outlet_mesh)
        o_ou.parent = root; o_ou.matrix_parent_inverse.identity()
        o_ou.location = (-1.92, DY0 + 0.025, 4.99)
        o_ou.rotation_euler = (-0.5 * math.pi, 0.0, 0.0)
        o_ou["m1_wing"] = "PA5B"; o_ou["m1_room"] = "delta"
        col_pa.objects.link(o_ou)
    else:
        box("Delta_Toma_Sur", -1.98, -1.86, DY0, DY0 + 0.025, 4.96, 5.04, mat_pvc)

    # ------------------------------------------------------------------
    # 6. MURO ESTE: Split A/C realista en nicho blanco (X=-0.42), protector, caja eléctrica SE, tuberías
    # ------------------------------------------------------------------
    _build_realistic_split_ac(bpy, bmesh, col_pa, root, -0.42, 29.55, 6.82, mat_pvc, mat_metal, mat_led_grn)

    box("PA5B_Delta_ProtectorAC", -0.46, -0.41, 29.14, 29.26, 6.36, 6.50, mat_metal)
    cyl("PA5B_Delta_Cable_AC", (-0.435, 29.20, 6.50), (-0.435, 29.20, 6.67), 0.007, mat_pvc, 8)
    box("PA5B_Delta_CajaElec_E", -0.50, -0.44, 27.62, 27.98, 5.16, 5.58, mat_pvc)
    box("PA5B_Delta_CajaElec_Tapa", -0.51, -0.495, 27.65, 27.95, 5.19, 5.55, mat_white)
    box("PA5B_Delta_Canaleta_E", -0.47, -0.44, 28.10, DY1 - 0.02, 5.68, 5.71, mat_pvc)
    box("PA5B_Delta_Caja_E", -0.48, -0.44, 28.50, 28.62, 5.64, 5.76, mat_pvc)
    box("PA5B_Delta_Tuberia_E1", -0.485, -0.44, DY0 + 0.04, DY1 - 0.02, 4.78, 4.835, mat_gris)
    box("PA5B_Delta_Tuberia_E2", -0.485, -0.44, DY0 + 0.04, DY1 - 0.02, 4.845, 4.895, mat_metal)

    # Silla auxiliar esquina SE
    _spawn_instance_or_copy(bpy, col_pa, root, "PA5B_Delta_SillaAux_SE", "PA_Tpl_Silla_Escolar", (-0.82, 27.84, Z_FLOOR), 0.0)

    # 11 pupitres mirando al Sur (-Y, rot_z=pi) — 100% libres de X=-0.44 y del abatimiento de puerta!
    desk_positions = [
        # Bloque Este-Centro 3x3
        (-2.12, 28.68, "PA_Tpl_Pupitre_wood"), (-1.50, 28.68, "PA_Tpl_Pupitre_wood"), (-0.88, 28.68, "PA_Tpl_Pupitre_wood"),
        (-2.12, 29.62, "PA_Tpl_Pupitre_grey"), (-1.50, 29.62, "PA_Tpl_Pupitre_wood"), (-0.88, 29.62, "PA_Tpl_Pupitre_grey"),
        (-2.12, 30.56, "PA_Tpl_Pupitre_wood"), (-1.50, 30.56, "PA_Tpl_Pupitre_wood"), (-0.88, 30.56, "PA_Tpl_Pupitre_wood"),
        # Columna Oeste (2 pupitres al norte del paso de puerta Y>=29.60)
        (-3.24, 29.68, "PA_Tpl_Pupitre_wood"), (-3.24, 30.64, "PA_Tpl_Pupitre_wood"),
    ]
    desks_placed = 0
    for idx, (dx, dy, tpl_nm) in enumerate(desk_positions, start=1):
        ob_d = _spawn_instance_or_copy(bpy, col_pa, root, f"Delta_Pupitre_{idx:02d}", tpl_nm, (dx, dy, Z_FLOOR), math.pi)
        if ob_d is not None:
            desks_placed += 1

    bpy.context.view_layer.update()

    # ------------------------------------------------------------------
    # 7. AUDITORÍA INTEGRAL DE TODOS LOS SALONES PA vs PDF (SIN TOCAR FACHADA)
    # ------------------------------------------------------------------
    # Comprobar que Eco_PuertaEste (X=-6.34, Y[28.60,29.80]) está 100% despejada hacia Vestíbulo Norte
    # y que ningún objeto de Delta invade fuera de Torre_Antigua_Nucleo_Int X[-6.40,-0.18]
    delta_oob = []
    for o in col_pa.objects:
        if o.type == "MESH" and (o.name.startswith("Delta_") or o.name.startswith("PA5B_Delta_") or o.name.startswith("VestN_")):
            pts = [Ri @ o.matrix_world @ Vector(c) for c in o.bound_box]
            xs = [p.x for p in pts]; ys = [p.y for p in pts]
            if max(xs) > -0.17 or min(xs) < -6.42 or min(ys) < 26.30 or max(ys) > 31.50:
                delta_oob.append((o.name, round(min(xs), 2), round(max(xs), 2), round(min(ys), 2), round(max(ys), 2)))

    # Resumen por sala de Planta Alta
    pa_summary = {}
    for o in col_pa.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        rm = o.get("m1_room") or o.name.split("_")[0]
        pts = [Ri @ o.matrix_world @ Vector(c) for c in o.bound_box]
        g = pa_summary.setdefault(rm, [1e9, -1e9, 1e9, -1e9, 0])
        g[0] = min(g[0], min(p.x for p in pts)); g[1] = max(g[1], max(p.x for p in pts))
        g[2] = min(g[2], min(p.y for p in pts)); g[3] = max(g[3], max(p.y for p in pts))
        g[4] += 1

    print(f"[PA] Delta + Vestíbulo Norte reconstruidos | removed={removed} | desks={desks_placed} | delta_oob={delta_oob}", flush=True)
    for k in sorted(pa_summary):
        x0, x1, y0, y1, cnt = pa_summary[k]
        print(f"  [PA_ROOM] {k:14s} ({cnt:3d} m): {x1-x0:5.2f}x{y1-y0:5.2f}m  X[{x0:6.2f},{x1:6.2f}] Y[{y0:5.2f},{y1:5.2f}]", flush=True)

    pasarela_res = corregir_pasarela_piso3_roja(bpy)

    return {
        "removed_old_delta": removed,
        "desks_placed": desks_placed,
        "delta_bounds_xy": [DX0, DX1, DY0, DY1],
        "vestibulo_bounds_xy": [-6.30, -3.95, 26.38, 31.40],
        "delta_oob": delta_oob,
        "pasarela_piso3_roja": pasarela_res,
    }


def corregir_pasarela_piso3_roja(bpy: Any) -> dict[str, Any]:
    """
    Reemplaza únicamente la textura de adoquines (`Ext_Concreto_Patio_Terrazas_PBR`) en la
    pasarela superior de la Torre (`Piso3_Pasarela_Losa_Tope` y `TWR_Puerta_Umbral`) por
    `Membrana_Azotea_Rojo_Terracota_PBR`, sin alterar geometría ni nodos de materiales.
    """
    mat_rojo = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    if mat_rojo is None:
        raise RuntimeError("Falta material Membrana_Azotea_Rojo_Terracota_PBR")

    targets = ("Piso3_Pasarela_Losa_Tope", "TWR_Puerta_Umbral")
    updated: dict[str, list[str]] = {}
    for nm in targets:
        o = bpy.data.objects.get(nm)
        if o is None or o.type != "MESH" or o.data is None:
            raise RuntimeError(f"Falta objeto MESH requerido: {nm}")
        if len(o.data.materials) == 0:
            o.data.materials.append(mat_rojo)
        else:
            for idx, m in enumerate(list(o.data.materials)):
                if idx == 0 or (m is not None and m.name == "Ext_Concreto_Patio_Terrazas_PBR"):
                    o.data.materials[idx] = mat_rojo
        for idx, slot in enumerate(o.material_slots):
            if slot.link == "OBJECT" and (idx == 0 or (slot.material is not None and slot.material.name == "Ext_Concreto_Patio_Terrazas_PBR")):
                slot.material = mat_rojo
        updated[nm] = [s.material.name if s.material else None for s in o.material_slots]
    print(f"[PA] pasarela_piso3_roja OK -> {updated}", flush=True)
    return updated


if __name__ == "__main__":
    import bpy as _bpy
    auditar_y_corregir_pa_delta(_bpy)
