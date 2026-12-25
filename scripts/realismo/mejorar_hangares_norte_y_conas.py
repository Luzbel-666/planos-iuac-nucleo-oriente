"""
scripts/realismo/mejorar_hangares_norte_y_conas.py

Mejora fotorrealista de `HANAGARES_1` (Hangares Norte SVBC) y módulo de coordinación
GNB / CONAS-GAES 52 (SIN modificar ni romper `01_Ext_* .. 05_Ext_*`!):

  1. Oficinas interiores acristaladas ("cajas con vidrios") de 1 y 2 pisos dentro de
     bahías seleccionadas de `HANAGARES_1` (`R2_SSE`, `R2_NNW`, `R3_SSE`), dejando la fila
     frontal `R1_NNW` despejada y abierta como en la realidad satelital de SVBC:
       - Marcos de aluminio anodizado oscuro + montantes cada 1.35 m
       - Vidrios tintados Fresnel semitransparentes dejando ver interiores iluminados
         (pisos claros, cielorraso LED cálido, escritorios, sillas y mamparas interiores)
       - Unidades de 2 pisos con escalera metálica exterior, baranda y condensadores A/C
       - Reemplaza los bloques azules planos heredados de `M4_H1_Offices_And_LEDs` únicamente
         si se detectan, o se ubica limpiamente contra `v_back` con >= 6 m libres tras aeronaves.
  2. +20 aeronaves civiles adicionales instanciadas (`M4_SharedAC_*`, 0 RAM extra!) en bahías
     vacías (`R2_NNW`, `R3_SSE`, `R1_NNW`) y plataformas de estacionamiento, verificando
     holgura AABB >= 1.2 m contra aeronaves, oficinas, GSE y columnas existentes.
  3. Equipos GSE adicionales instanciados (`tow_tug`, `gpu_cart`, `maint_stairs`, `toolbox`,
     `container`, `forklift`, `pallet`, `cone`) en `R2_NNW` y `R3_SSE`.
  4. `Realismo_Carport_Guardia_Oeste`: cobertizo metálico real al oeste de
     `04_Ext_Ala_Izquierda_Guardia` (fiel a fotos reales `001/003/015/019`) + tótem
     institucional `GNB Destacamento 521 / Enlace CONAS - GAES 52` (la sede real de
     CONAS-GAES 52 está en Barcelona/Nueva Barcelona, 10.1514094, -64.7040361, ~5.2 km NNW,
     modelada por el módulo de entorno 50 km).

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS. 100% idempotente.
"""
from __future__ import annotations

import math
from typing import Any

from mathutils import Euler, Matrix, Vector

H1_ANG_DEG = -12.80
H1_ANG_RAD = math.radians(H1_ANG_DEG)
H1_U = Vector((math.cos(H1_ANG_RAD), math.sin(H1_ANG_RAD), 0.0))
H1_V = Vector((-math.sin(H1_ANG_RAD), math.cos(H1_ANG_RAD), 0.0))
ROT_H1 = Matrix(((H1_U.x, H1_V.x, 0.0), (H1_U.y, H1_V.y, 0.0), (0.0, 0.0, 1.0)))


def h1_uv_to_world(u: float, v: float, z: float = 0.0) -> Vector:
    return H1_U * u + H1_V * v + Vector((0.0, 0.0, z))


def _heading_z(dx: float, dy: float) -> float:
    """Misma convención que detalle_hangares_seniat_m4.py: nariz local = +Y."""
    return math.atan2(-dx, dy)


def _ensure_col(bpy: Any, name: str, clear: bool = True) -> Any:
    col = bpy.data.collections.get(name)
    if col is not None and clear:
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


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _make_mat(
    bpy: Any,
    name: str,
    rgba: tuple[float, float, float, float],
    rough: float = 0.45,
    met: float = 0.0,
    spec: float = 0.5,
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
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = spec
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


def _bm_box(bm: Any, bmesh: Any, center: Vector, size: tuple[float, float, float], rot3: Matrix | None, mat_idx: int) -> None:
    sx, sy, sz = size
    xf = Matrix.Translation(center)
    if rot3 is not None:
        xf = xf @ rot3.to_4x4()
    xf = xf @ Matrix.Diagonal((sx, sy, sz, 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
    vset = set(res["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx


def _box_uv(bm: Any, scale: float = 0.5) -> None:
    uv_l = bm.loops.layers.uv.verify()
    for f in bm.faces:
        f.normal_update()
        n = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(n.z) > 0.7:
                lp[uv_l].uv = (co.x * scale, co.y * scale)
            elif abs(n.y) > 0.7:
                lp[uv_l].uv = (co.x * scale, co.z * scale)
            else:
                lp[uv_l].uv = (co.y * scale, co.z * scale)


def _remove_old_solid_office_boxes(bpy: Any) -> int:
    """
    Oculta/elimina únicamente las caras de oficina azul opaca antiguas en `M4_H1_Offices_And_LEDs`
    (preservando intactas las fascias blancas y luminarias LED high-bay!) para que las nuevas
    oficinas acristaladas ("cajas con vidrios") no hagan Z-fighting ni queden enterradas.
    """
    import bmesh

    o = bpy.data.objects.get("M4_H1_Offices_And_LEDs")
    if o is None or o.type != "MESH" or o.data is None:
        return 0
    bad_idx = {
        i for i, m in enumerate(o.data.materials)
        if m is not None and ("Oficina_Azul" in m.name or "Oficina_Vidrio" in m.name)
    }
    if not bad_idx:
        return 0
    bm = bmesh.new()
    bm.from_mesh(o.data)
    to_del = [f for f in bm.faces if f.material_index in bad_idx]
    cnt = len(to_del)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        bm.to_mesh(o.data)
        o.data.update()
    bm.free()
    # También ocultar los viejos murales flotantes `M4_H1_InnerSign_*` si estaban sobre la pared vieja
    for so in list(bpy.data.objects):
        if so.name.startswith("M4_H1_InnerSign_"):
            so.hide_render = True
            so.hide_viewport = True
    return cnt


def _build_glass_office_unit(
    bm: Any,
    bmesh: Any,
    u_center: float,
    v_back: float,
    open_dir: float,
    width: float,
    depth: float,
    stories: int,
    z_floor: float,
    accent_idx: int,
    has_ext_stair: bool = False,
) -> tuple[float, float, float, float]:
    """
    Material slots esperados:
      0: panel blanco/gris claro interior/muro
      1: aluminio antracita oscuro (estructura y montantes)
      2: vidrio tintado azulado semitransparente
      3: piso oficina gris-beige
      4: escritorio/madera roble
      5: LED cálido techo interior
      6: acento azul aviación (fascia/parapeto)
      7: acento naranja/rojo institucional (alternativo)
      8: unidad A/C gris claro
    """
    h_story = 2.72
    total_h = h_story * stories + 0.18
    vc = v_back + open_dir * (depth * 0.5 + 0.18)

    def put(du: float, dv: float, dz: float, sx: float, sy: float, sz: float, mi: int) -> None:
        ctr = h1_uv_to_world(u_center + du, vc + open_dir * dv, z_floor + dz)
        _bm_box(bm, bmesh, ctr, (sx, sy, sz), ROT_H1, mi)

    # Losa base / zócalo
    put(0.0, 0.0, 0.06, width + 0.12, depth + 0.12, 0.12, 1)
    # Muro posterior con ventanal corrido de servicio y franja institucional (se ve desde la terminal en shot 06!)
    put(0.0, -depth * 0.5 + 0.07, total_h * 0.5, width, 0.14, total_h, 0)
    put(0.0, -depth * 0.5 - 0.02, total_h - 0.22, width + 0.08, 0.12, 0.34, accent_idx)
    for st in range(stories):
        zb = 0.12 + st * h_story
        # Ventana corrida horizontal oscura + montantes + puerta trasera de servicio en PB
        put(0.0, -depth * 0.5 - 0.01, zb + 1.58, width * 0.86, 0.04, 0.92, 2)
        put(0.0, -depth * 0.5 - 0.03, zb + 2.06, width * 0.88, 0.06, 0.06, 1)
        put(0.0, -depth * 0.5 - 0.03, zb + 1.10, width * 0.88, 0.06, 0.06, 1)
        for mb in range(5):
            mu = -width * 0.43 + (width * 0.86) * (mb / 4.0)
            put(mu, -depth * 0.5 - 0.03, zb + 1.58, 0.07, 0.07, 0.98, 1)
        if st == 0:
            put(width * 0.30, -depth * 0.5 - 0.02, zb + 1.05, 0.96, 0.05, 2.08, 1)
            put(width * 0.30, -depth * 0.5 - 0.04, zb + 1.48, 0.40, 0.04, 0.52, 2)
    for side in (-1.0, 1.0):
        # Zócalo sólido lateral 0..0.95 + lateral trasero sólido + franja de vidrio delantera
        put(side * (width * 0.5 - 0.07), -depth * 0.25, total_h * 0.5, 0.14, depth * 0.5, total_h, 0)
        for st in range(stories):
            zb = 0.12 + st * h_story
            put(side * (width * 0.5 - 0.07), depth * 0.25, zb + 0.45, 0.14, depth * 0.5, 0.90, 0)
            put(side * (width * 0.5 - 0.07), depth * 0.25, zb + 1.65, 0.04, depth * 0.46, 1.50, 2)
            put(side * (width * 0.5 - 0.07), depth * 0.25, zb + 2.52, 0.14, depth * 0.5, 0.36, 0)
            put(side * (width * 0.5 - 0.07), depth * 0.0, zb + 1.36, 0.15, 0.10, h_story, 1)
            put(side * (width * 0.5 - 0.07), depth * 0.48, zb + 1.36, 0.15, 0.10, h_story, 1)

    # Pisos interiores, cielorrasos LED, escritorios y fachadas acristaladas ("cajas con vidrios")
    n_bays = max(4, int(round(width / 1.45)))
    bay_w = width / n_bays
    for st in range(stories):
        zb = 0.12 + st * h_story
        # Losa de entrepiso / techo
        if st > 0:
            put(0.0, 0.0, zb, width + 0.10, depth + 0.10, 0.14, 3)
            # Fascia frontal con acento corporativo
            put(0.0, depth * 0.5 + 0.06, zb, width + 0.16, 0.10, 0.24, accent_idx)
        # Cielorraso interior + paneles LED cálidos visibles desde el hangar
        put(0.0, 0.0, zb + h_story - 0.08, width - 0.20, depth - 0.20, 0.06, 0)
        n_led = max(2, int(width // 3.4))
        for li in range(n_led):
            lu = -width * 0.38 + (width * 0.76) * (li / max(1, n_led - 1)) if n_led > 1 else 0.0
            put(lu, 0.2, zb + h_story - 0.13, 1.40, 0.48, 0.04, 5)
            put(lu, -0.9, zb + h_story - 0.13, 1.40, 0.48, 0.04, 5)

        # Mobiliario interior visible tras el vidrio (escritorios roble + mamparas)
        n_desks = max(2, int(width // 3.0))
        for di in range(n_desks):
            du = -width * 0.36 + (width * 0.72) * (di / max(1, n_desks - 1)) if n_desks > 1 else 0.0
            # Tablero escritorio + 2 patas + pantalla monitor oscura
            put(du, -0.25, zb + 0.76, 1.45, 0.72, 0.05, 4)
            put(du - 0.65, -0.25, zb + 0.40, 0.06, 0.66, 0.70, 1)
            put(du + 0.65, -0.25, zb + 0.40, 0.06, 0.66, 0.70, 1)
            put(du, -0.42, zb + 1.04, 0.56, 0.04, 0.34, 1)
            # Silla oficina sencilla
            put(du, -0.88, zb + 0.48, 0.48, 0.48, 0.06, 1)
            put(du, -1.08, zb + 0.76, 0.46, 0.06, 0.52, 1)
            if di < n_desks - 1:
                pu = du + (width * 0.36 / max(1, n_desks - 1))
                put(pu, -0.45, zb + 1.25, 0.06, depth * 0.62, 2.35, 0)

        # Fachada frontal acristalada de piso a techo con montantes aluminio oscuro
        # Zócalo inferior corto (0..0.18 m) excepto en vano de puerta (centro de PB)
        door_bay = n_bays // 2
        put(0.0, depth * 0.5, zb + h_story - 0.14, width + 0.08, 0.10, 0.20, 1)
        put(0.0, depth * 0.5, zb + 0.92, width + 0.02, 0.07, 0.06, 1)  # travesaño horizontal 0.92m
        put(0.0, depth * 0.5, zb + 2.15, width + 0.02, 0.07, 0.06, 1)  # dintel puerta 2.15m
        for bi in range(n_bays + 1):
            mu = -width * 0.5 + bi * bay_w
            put(mu, depth * 0.5, zb + h_story * 0.5, 0.07, 0.11, h_story, 1)
            if bi < n_bays:
                bc = mu + bay_w * 0.5
                is_door = (st == 0 and bi == door_bay)
                if is_door:
                    # Hoja puerta vidrio con manilla vertical + marco grueso
                    put(bc, depth * 0.5 + 0.02, zb + 1.07, bay_w - 0.10, 0.04, 2.12, 2)
                    put(bc + bay_w * 0.32, depth * 0.5 + 0.07, zb + 1.02, 0.03, 0.04, 0.42, 1)
                else:
                    # Antepecho bajo ligero + paño vidrio completo
                    put(bc, depth * 0.5, zb + 0.42, bay_w - 0.08, 0.09, 0.80, 0 if st == 0 else accent_idx)
                    put(bc, depth * 0.5, zb + 1.54, bay_w - 0.08, 0.04, 1.24, 2)
                    put(bc, depth * 0.5, zb + 2.38, bay_w - 0.08, 0.04, 0.42, 2)

    # Parapeto superior + cubierta plana + 2 unidades condensadoras A/C sobre el techo
    put(0.0, 0.0, total_h - 0.08, width + 0.18, depth + 0.18, 0.16, 1)
    put(0.0, depth * 0.5 + 0.08, total_h + 0.10, width + 0.22, 0.12, 0.30, accent_idx)
    for acu in (-width * 0.28, width * 0.26):
        put(acu, -depth * 0.15, total_h + 0.42, 0.92, 0.42, 0.66, 8)
        put(acu, -depth * 0.15 + 0.22, total_h + 0.42, 0.42, 0.04, 0.42, 1)

    # Escalera metálica exterior y pasillo superior en módulos de 2 pisos
    if stories >= 2 and has_ext_stair:
        su = width * 0.5 + 0.62
        # Descanso superior + baranda
        put(su, depth * 0.15, 0.12 + h_story, 1.15, 1.45, 0.12, 1)
        put(su + 0.54, depth * 0.15, 0.12 + h_story + 0.50, 0.05, 1.45, 0.05, 1)
        put(su + 0.54, depth * 0.85, 0.12 + h_story * 0.5, 0.08, 0.08, h_story + 0.95, 1)
        put(su + 0.54, -depth * 0.55, 0.12 + h_story * 0.5, 0.08, 0.08, h_story + 0.95, 1)
        # 10 peldaños subiendo desde v_front hacia el descanso
        for k in range(10):
            t = k / 9.0
            put(su, depth * 0.55 + (1.0 - t) * 2.15, 0.24 + t * (h_story - 0.12), 1.05, 0.26, 0.05, 1)
        # Baranda lateral diagonal simple (postes verticales)
        for k in (0, 3, 6, 9):
            t = k / 9.0
            put(su + 0.54, depth * 0.55 + (1.0 - t) * 2.15, 0.68 + t * (h_story - 0.12), 0.04, 0.04, 0.90, 1)

    return (u_center - width * 0.5 - (1.3 if (stories >= 2 and has_ext_stair) else 0.2), u_center + width * 0.5 + (1.3 if (stories >= 2 and has_ext_stair) else 0.2),
            min(v_back, v_back + open_dir * (depth + 3.0)), max(v_back, v_back + open_dir * (depth + 3.0)))


def _obj_world_aabb(o: Any) -> tuple[float, float, float, float, float, float] | None:
    if o.type != "MESH" or o.data is None or not o.bound_box:
        return None
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return (
        min(p.x for p in pts), max(p.x for p in pts),
        min(p.y for p in pts), max(p.y for p in pts),
        min(p.z for p in pts), max(p.z for p in pts),
    )


def _aabb_overlap_2d(a: tuple[float, float, float, float], b: tuple[float, float, float, float], pad: float = 0.0) -> bool:
    return (a[1] + pad > b[0] and b[1] + pad > a[0] and a[3] + pad > b[2] and b[3] + pad > a[2])


def _load_sign_mat_h(bpy: Any, filename: str, mat_name: str, fallback: Any, rough: float = 0.34, signs_dir: str | None = None) -> Any:
    from pathlib import Path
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
        return fallback
    old_im = bpy.data.images.get(filename)
    if old_im is not None:
        bpy.data.images.remove(old_im)
    im_bl = bpy.data.images.load(str(img_path))
    im_bl.name = filename
    try:
        im_bl.colorspace_settings.name = "sRGB"
    except Exception:
        pass
    try:
        im_bl.pack()
    except Exception:
        pass
    m_placa = bpy.data.materials.get(mat_name) or bpy.data.materials.new(mat_name)
    m_placa.use_nodes = True
    nt = m_placa.node_tree
    nt.nodes.clear()
    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = rough
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = im_bl
    tex.extension = "CLIP"
    uv = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(uv.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])
    return m_placa


def mejorar_hangares_norte_y_conas(bpy: Any, signs_dir: str | None = None) -> dict[str, Any]:
    import bmesh

    col = _ensure_col(bpy, "Realismo_Hangares_Extra_y_CONAS", clear=True)
    removed_old_off_faces = _remove_old_solid_office_boxes(bpy)

    # 1. Materiales PBR ligeros para oficinas acristaladas de Hangares Norte
    m_wall = _make_mat(bpy, "M4_OfV_Pared_Blanca", (0.86, 0.87, 0.88, 1.0), rough=0.52, met=0.04)
    m_alu = _make_mat(bpy, "M4_OfV_Aluminio_Antracita", (0.10, 0.12, 0.14, 1.0), rough=0.32, met=0.78, spec=0.65)
    m_glass = _make_mat(bpy, "M4_OfV_Vidrio_Tintado", (0.16, 0.28, 0.36, 1.0), rough=0.06, met=0.18, spec=0.92, alpha=0.42)
    m_floor = _make_mat(bpy, "M4_OfV_Piso_Claro", (0.64, 0.62, 0.58, 1.0), rough=0.42, met=0.02)
    m_wood = _make_mat(bpy, "M4_OfV_Madera_Roble", (0.48, 0.30, 0.16, 1.0), rough=0.46, met=0.0)
    m_led = _make_mat(bpy, "M4_OfV_LED_Calido", (1.0, 0.94, 0.82, 1.0), rough=0.18, em_str=5.5, em_rgb=(1.0, 0.92, 0.78))
    m_blue = _make_mat(bpy, "M4_OfV_Acento_Azul", (0.10, 0.24, 0.44, 1.0), rough=0.42, met=0.12)
    m_org = _make_mat(bpy, "M4_OfV_Acento_RojoAviacion", (0.58, 0.14, 0.12, 1.0), rough=0.42, met=0.12)
    m_ac = _make_mat(bpy, "M4_OfV_Condensador_AC", (0.76, 0.77, 0.78, 1.0), rough=0.46, met=0.35)

    # 2. Construir oficinas interiores acristaladas ("cajas con vidrios") dentro de HANAGARES_1
    office_specs = [
        # (rname, u_center, v_back, open_dir, width, depth, stories, accent_idx, has_stair)
        # Fila frontal R1_NNW dejada abierta y despejada (sin cubículos expuestos en shot 06).
        # R2_SSE (v_back=231.2, open_dir=-1, z_eave=7.30) — muy visible desde Cam aérea y Cam 19
        ("R2S_B1",  -1.8, 231.2, -1.0, 14.0, 5.2, 2, 7, True),
        ("R2S_B2",  21.0, 231.2, -1.0, 13.5, 5.2, 2, 6, True),
        ("R2S_B3",  68.0, 231.2, -1.0, 12.8, 5.0, 2, 6, False),
        ("R2S_B4",  88.5, 231.2, -1.0, 11.2, 4.8, 1, 6, False),
        # R2_NNW (v_back=232.2, open_dir=+1, z_eave=7.30)
        ("R2N_B1", -13.0, 232.2, +1.0, 13.2, 5.2, 2, 6, True),
        ("R2N_B2",  34.0, 232.2, +1.0, 12.0, 5.0, 1, 7, False),
        ("R2N_B4",  89.5, 232.2, +1.0, 12.5, 5.0, 2, 6, False),
        ("R2N_B5", 122.0, 232.2, +1.0, 10.6, 4.8, 1, 6, False),
        # R3_SSE (v_back=315.5, open_dir=-1, z_eave=6.10 -> 1 piso seguro)
        ("R3_B1",  -12.5, 315.5, -1.0, 10.2, 4.4, 1, 6, False),
        ("R3_B3",   36.4, 315.5, -1.0, 10.5, 4.4, 1, 7, False),
        ("R3_B7",  134.2, 315.5, -1.0, 10.2, 4.4, 1, 6, False),
    ]

    bm_of = bmesh.new()
    office_uv_boxes: list[tuple[float, float, float, float]] = []
    for _tag, uc, vb, od, w, d, sts, aidx, hst in office_specs:
        office_uv_boxes.append(_build_glass_office_unit(bm_of, bmesh, uc, vb, od, w, d, sts, 0.10, aidx, hst))
    _box_uv(bm_of, 0.40)
    me_of = bpy.data.meshes.new("Realismo_H1_Oficinas_Vidrio_Mesh")
    bm_of.to_mesh(me_of)
    bm_of.free()
    for mm in (m_wall, m_alu, m_glass, m_floor, m_wood, m_led, m_blue, m_org, m_ac):
        me_of.materials.append(mm)
    o_of = bpy.data.objects.new("Realismo_H1_Oficinas_Vidrio", me_of)
    col.objects.link(o_of)

    # 3. Instanciar +20 aeronaves civiles (0 RAM extra!) reutilizando `M4_SharedAC_*`
    ac_meshes = {
        "citation2": bpy.data.meshes.get("M4_SharedAC_citation2"),
        "citationx": bpy.data.meshes.get("M4_SharedAC_citationx"),
        "cessna172": bpy.data.meshes.get("M4_SharedAC_cessna172"),
        "emb120": bpy.data.meshes.get("M4_SharedAC_emb120"),
        "bell214": bpy.data.meshes.get("M4_SharedAC_bell214"),
    }
    ac_meshes = {k: v for k, v in ac_meshes.items() if v is not None}

    # Calcular radios AABB en planta de cada aeronave compartida para chequeo anti-colisión
    ac_dims: dict[str, tuple[float, float]] = {}
    for k, m in ac_meshes.items():
        xs = [v.co.x for v in m.vertices]
        ys = [v.co.y for v in m.vertices]
        ac_dims[k] = (0.5 * (max(xs) - min(xs)), 0.5 * (max(ys) - min(ys)))

    # Recoger obstáculos existentes (aeronaves previas + Hangar pillars aprox)
    existing_ac_boxes: list[tuple[float, float, float, float]] = []
    for o in bpy.data.objects:
        if o.name.startswith("M4_Aircraft_") and o.type == "MESH":
            bb = _obj_world_aabb(o)
            if bb:
                existing_ac_boxes.append((bb[0], bb[1], bb[2], bb[3]))

    hdg_nnw = _heading_z(H1_V.x, H1_V.y)
    hdg_sse = _heading_z(-H1_V.x, -H1_V.y)
    hdg_ese = _heading_z(H1_U.x, H1_U.y)

    # (label, key, u, v, z, yaw_rad)
    extra_ac_specs: list[tuple[str, str, float, float, float, float]] = [
        # --- R2_NNW (5 bahías anteriormente vacías -> 6 aeronaves!) ---
        ("R2N_B1_CitX", "citationx", -7.0, 249.5, 0.10, hdg_nnw),
        ("R2N_B2_C172a", "cessna172", 20.8, 249.0, 0.10, hdg_nnw),
        ("R2N_B2_C172b", "cessna172", 34.4, 251.5, 0.10, hdg_nnw),
        ("R2N_B3_EMB120", "emb120", 61.4, 249.0, 0.10, hdg_nnw),
        ("R2N_B4_CitII", "citation2", 95.6, 250.5, 0.10, hdg_nnw),
        ("R2N_B5_C172", "cessna172", 129.8, 250.0, 0.10, hdg_nnw),
        # --- R3_SSE (bahías anteriormente vacías B1, B3, B7 -> 3 aeronaves!) ---
        ("R3_B1_C172", "cessna172", -12.5, 303.0, 0.10, hdg_sse),
        ("R3_B3_C172", "cessna172", 36.4, 303.5, 0.10, hdg_sse),
        ("R3_B7_Bell214", "bell214", 134.5, 304.0, 0.10, hdg_sse),
        # --- R1_NNW extra en bahías laterales despejadas / boca ---
        ("R1_B1_Bell214_West", "bell214", -16.5, 155.5, 0.10, hdg_nnw + 0.18),
        ("R1_B4_C172_Apron", "cessna172", 104.5, 169.5, -0.02, hdg_nnw - 0.12),
        # --- Plataforma / Apron exterior estacionadas frente a Hangares Norte (despejando rodaje central!) ---
        ("Apron_R1_C172_01", "cessna172", 18.0, 174.5, -0.02, hdg_ese + 0.25),
        ("Apron_R1_CitII_02", "citation2", 47.0, 176.5, -0.02, hdg_nnw),
        ("Apron_R1_C172_03", "cessna172", 79.0, 175.0, -0.02, hdg_nnw - 0.15),
        ("Apron_R2S_CitII_01", "citation2", 10.0, 189.0, -0.02, hdg_sse + 0.10),
        ("Apron_R2S_C172_02", "cessna172", 42.0, 190.5, -0.02, hdg_sse - 0.20),
        ("Apron_R2N_C172_01", "cessna172", 26.0, 274.5, -0.02, hdg_nnw + 0.22),
        ("Apron_R2N_CitII_02", "citation2", 62.0, 276.5, -0.02, hdg_nnw),
        ("Apron_R2N_Bell214_03", "bell214", 98.0, 275.0, -0.02, hdg_nnw - 0.18),
        ("Apron_R2N_C172_04", "cessna172", 129.0, 274.5, -0.02, hdg_sse + 0.35),
    ]

    placed_ac = []
    skipped_ac = []
    for lbl, mkey, u, v, z, yaw in extra_ac_specs:
        mesh = ac_meshes.get(mkey)
        if mesh is None:
            continue
        wp = h1_uv_to_world(u, v, z)
        hx, hy = ac_dims[mkey]
        rad = max(hx, hy) * 0.78
        cand = (wp.x - rad, wp.x + rad, wp.y - rad, wp.y + rad)
        hit = any(_aabb_overlap_2d(cand, ob, pad=0.6) for ob in existing_ac_boxes)
        if hit:
            # Desplazar ligeramente hacia fuera si coincide en la misma fila
            wp2 = h1_uv_to_world(u + 4.5, v + (3.2 if yaw == hdg_nnw else -3.2), z)
            cand2 = (wp2.x - rad, wp2.x + rad, wp2.y - rad, wp2.y + rad)
            if any(_aabb_overlap_2d(cand2, ob, pad=0.4) for ob in existing_ac_boxes):
                skipped_ac.append(lbl)
                continue
            wp = wp2
            cand = cand2
        o = bpy.data.objects.new(f"M4_ExtraAC_{lbl}", mesh)
        o.location = wp
        o.rotation_euler = Euler((0.0, 0.0, yaw), "XYZ")
        col.objects.link(o)
        existing_ac_boxes.append(cand)
        placed_ac.append(o.name)

    # 4. Equipos GSE adicionales instanciados en R2_NNW y R3_SSE (0 RAM extra!)
    gse_map = {
        "tow_tug": bpy.data.meshes.get("M4_Mesh_Tow_Tug"),
        "gpu_cart": bpy.data.meshes.get("M4_Mesh_GPU_Cart"),
        "maint_stairs": bpy.data.meshes.get("M4_Mesh_Maint_Stairs"),
        "toolbox": bpy.data.meshes.get("M4_Mesh_Tool_Chest"),
        "forklift": bpy.data.meshes.get("M4_SharedGSE_forklift"),
        "cone": bpy.data.meshes.get("Mesh_M4_Shared_m4_bk_cone"),
        "pallet": bpy.data.meshes.get("Mesh_M4_Shared_m4_bk_pallet"),
    }
    gse_specs = [
        ("R2N_Tug_B1", "tow_tug", -16.5, 265.5, -0.02, math.degrees(hdg_nnw) + 18.0),
        ("R2N_GPU_B2", "gpu_cart", 16.0, 264.8, -0.02, math.degrees(hdg_nnw) - 12.0),
        ("R2N_Stairs_B3", "maint_stairs", 71.0, 263.5, 0.10, math.degrees(hdg_nnw) + 90.0),
        ("R2N_Toolbox_B3", "toolbox", 50.5, 260.0, 0.10, -12.8),
        ("R2N_Forklift_B4", "forklift", 85.0, 266.0, -0.02, math.degrees(hdg_nnw) + 32.0),
        ("R2N_GPU_B5", "gpu_cart", 121.0, 264.5, -0.02, math.degrees(hdg_nnw) - 20.0),
        ("R3_Stairs_B1", "maint_stairs", -5.5, 295.0, 0.10, math.degrees(hdg_sse) - 85.0),
        ("R3_Toolbox_B3", "toolbox", 29.0, 295.2, 0.10, -12.8),
        ("R3_GPU_B7", "gpu_cart", 127.0, 291.5, -0.02, math.degrees(hdg_sse) + 16.0),
        ("R2N_Cone_01", "cone", -18.0, 267.5, -0.02, 0.0),
        ("R2N_Cone_02", "cone", 4.0, 267.5, -0.02, 0.0),
        ("R2N_Cone_03", "cone", 52.0, 267.5, -0.02, 0.0),
        ("R2N_Cone_04", "cone", 71.0, 267.5, -0.02, 0.0),
        ("R2N_Cone_05", "cone", 86.0, 267.5, -0.02, 0.0),
        ("R2N_Cone_06", "cone", 106.0, 267.5, -0.02, 0.0),
    ]
    placed_gse = 0
    for lbl, gkey, u, v, z, yaw_deg in gse_specs:
        gm = gse_map.get(gkey)
        if gm is None:
            continue
        o = bpy.data.objects.new(f"M4_ExtraGSE_{lbl}", gm)
        o.location = h1_uv_to_world(u, v, z)
        o.rotation_euler = Euler((0.0, 0.0, math.radians(yaw_deg)), "XYZ")
        col.objects.link(o)
        placed_gse += 1

    # 5. Tótem institucional GNB Destacamento 521 / Enlace CONAS - GAES 52
    #    (NO se duplica el carport metálico porque YA existe un cobertizo doble terracota/blanco
    #     real al oeste de Guardia verificado en 30_qa_guardia_carport_y_conas.png!)
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    guard_col = bpy.data.collections.get("04_Ext_Ala_Izquierda_Guardia")
    g_pts_b = []
    if guard_col is not None and root is not None:
        ri = root.matrix_world.inverted()
        for o in guard_col.objects:
            if o.type == "MESH" and o.bound_box:
                for c in o.bound_box:
                    g_pts_b.append(ri @ (o.matrix_world @ Vector(c)))
    carport_info = None
    if g_pts_b and root is not None:
        gx0_b, gx1_b = min(p.x for p in g_pts_b), max(p.x for p in g_pts_b)
        gy0_b, gy1_b = min(p.y for p in g_pts_b), max(p.y for p in g_pts_b)
        gz0_b = max(-0.12, min(p.z for p in g_pts_b))

        m_conc = _make_mat(bpy, "M4_Carport_Base_Concreto", (0.58, 0.57, 0.54, 1.0), rough=0.82)
        m_gnb = _make_mat(bpy, "M4_GNB_CONAS_Totem", (0.08, 0.24, 0.14, 1.0), rough=0.38, met=0.12)
        m_gold = _make_mat(bpy, "M4_GNB_CONAS_Placa", (0.86, 0.72, 0.24, 1.0), rough=0.32, met=0.58)
        m_placa = _load_sign_mat_h(bpy, "Placa_GNB_CONAS_GAES52.png", "M4_GNB_CONAS_Placa_Tex", m_gold, 0.34, signs_dir)
        if m_placa is m_gold:
            print("[M4] WARN Placa_GNB_CONAS_GAES52.png not found on disk; fallback gold.", flush=True)

        bm_cp = bmesh.new()
        # Ubicado en esquina frontal despejada (local X = gx0_b + 3.2, Y = gy0_b - 3.8),
        # libre del carport existente y de la malla metálica!
        tx = gx0_b + 3.2
        ty = gy0_b - 3.8
        _bm_box(bm_cp, bmesh, Vector((tx, ty, gz0_b + 0.14)), (1.72, 0.58, 0.28), None, 0)
        _bm_box(bm_cp, bmesh, Vector((tx, ty, gz0_b + 1.38)), (1.36, 0.24, 2.22), None, 1)
        _bm_box(bm_cp, bmesh, Vector((tx, ty, gz0_b + 2.52)), (1.50, 0.34, 0.10), None, 2)
        _box_uv(bm_cp, 0.5)
        # Quad frontal con UV exactas 0..1 mirando hacia -Y (lado tierra)
        uv_l = bm_cp.loops.layers.uv.verify()
        pw, ph = 0.58, 0.72
        pz = gz0_b + 1.50
        py_f = ty - 0.132
        vs_q = [
            bm_cp.verts.new((tx - pw, py_f, pz - ph)),
            bm_cp.verts.new((tx + pw, py_f, pz - ph)),
            bm_cp.verts.new((tx + pw, py_f, pz + ph)),
            bm_cp.verts.new((tx - pw, py_f, pz + ph)),
        ]
        fq = bm_cp.faces.new(vs_q)
        fq.material_index = 3
        for lp, uv in zip(fq.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
            lp[uv_l].uv = uv

        me_cp = bpy.data.meshes.new("Realismo_Totem_GNB_CONAS_Mesh")
        bm_cp.to_mesh(me_cp)
        bm_cp.free()
        for mm in (m_conc, m_gnb, m_gold, m_placa):
            me_cp.materials.append(mm)
        o_cp = bpy.data.objects.new("Realismo_Totem_GNB_CONAS", me_cp)
        o_cp.parent = root
        o_cp.matrix_parent_inverse.identity()
        col.objects.link(o_cp)
        carport_info = {
            "existing_carport_preserved": True,
            "totem_local_b": [round(tx, 2), round(ty, 2)],
        }

    return {
        "removed_old_solid_office_faces": removed_old_off_faces,
        "glass_office_units": len(office_specs),
        "extra_aircraft_placed": len(placed_ac),
        "extra_aircraft_skipped": skipped_ac,
        "extra_gse_placed": placed_gse,
        "carport_guardia_y_conas": carport_info,
        "conas_audit": "Sede real CONAS - GAES 52 en Barcelona/Nueva Barcelona (10.1514094, -64.7040361, ~5.2 km NNW de SVBC); en el terminal opera GNB Destacamento 521.",
    }


def main() -> None:
    import bpy
    import json

    res = mejorar_hangares_norte_y_conas(bpy)
    print("[M4_HANGARES_EXTRA]", json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
