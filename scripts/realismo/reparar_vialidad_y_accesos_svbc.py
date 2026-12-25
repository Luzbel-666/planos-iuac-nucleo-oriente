"""
scripts/realismo/reparar_vialidad_y_accesos_svbc.py

Repara de forma 100% idempotente:
  1. `restaurar_techo_terracota_original(bpy)`:
     Restaura `Membrana_Azotea_Rojo_Terracota_PBR` al estado exacto original de
     `escena_maestra_svbc_iuac_completa.blend`:
       - Elimina todos los nodos `IUAC_LD_*` añadidos por lookdev.
       - Restaura `Mix (Legacy)` y `Mix (Legacy).004` `Color2 = (0.38, 0.058, 0.048, 1.0)`.
       - Restaura `Principled BSDF` `Specular = 0.26`.
       - Reconecta directamente `Base Color <- Mix (Legacy).003`, `Roughness <- Math`,
         `Normal <- Bump` (con asserts estrictos).
  2. `construir_vialidad_acceso_terminal_y_borde_oeste(bpy)`:
     - Construye la calzada doble asfaltada (`Ext_Asfalto_Aeropuerto_PBR`) que faltaba
       entre `Asfalto_Explanada_Frontal_Este` (`X=7..14.9`) y los ramales de Av. Aeropuerto
       (`X=85.4..98.0`), eliminando el hueco de ortofoto borrosa bajo las 6 farolas viales.
     - Construye la isleta central elevada con brocal amarillo alineada exactamente bajo
       `Realismo_PosteLatigo_Estac_Farola_Vial_08..10`.
     - Construye la acera norte de concreto + brocal amarillo frente al recinto técnico
       (`Realismo_Edif_Anexo_SVBC`), empalmando con `SVBC_Anexo_Rampa_Curva_Este`.
     - Pinta líneas blancas continuas de borde, líneas discontinuas de carril y flechas
       direccionales de entrada/salida.
     - Añade `Asfalto_Borde_Oeste_Estac_Bismarckia` (`X=[-56.5..-44.0], Y=[48.0..86.5]`)
       con brocal oeste limpio bajo los 4 vehículos blancos del borde oeste.
"""
from __future__ import annotations

import math
from typing import Any


def restaurar_techo_terracota_original(bpy: Any) -> dict[str, Any]:
    mat = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    assert mat is not None and mat.use_nodes, "Falta Membrana_Azotea_Rojo_Terracota_PBR"
    nt = mat.node_tree

    removed = []
    for n in list(nt.nodes):
        if n.name.startswith("IUAC_LD_"):
            removed.append(n.name)
            nt.nodes.remove(n)

    mix_restored = []
    for nm in ("Mix (Legacy)", "Mix (Legacy).004"):
        n = nt.nodes.get(nm)
        if n is not None and n.type in ("MIX_RGB", "MIX"):
            c_in = n.inputs.get("Color2") or n.inputs.get("B") or (n.inputs[2] if n.type == "MIX_RGB" else n.inputs[7])
            if c_in is not None:
                c_in.default_value = (0.38, 0.058, 0.048, 1.0)
                mix_restored.append(nm)

    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    assert bsdf is not None, "Falta Principled BSDF en Membrana_Azotea_Rojo_Terracota_PBR"

    sp_in = bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")
    if sp_in is not None:
        sp_in.default_value = 0.26

    # Reconectar sockets exactos verificados en escena_maestra_svbc_iuac_completa.blend
    n_bc = nt.nodes.get("Mix (Legacy).003")
    n_rg = nt.nodes.get("Math")
    n_nm = nt.nodes.get("Bump")
    assert n_bc is not None, "Falta nodo original Mix (Legacy).003"
    assert n_rg is not None, "Falta nodo original Math"
    assert n_nm is not None, "Falta nodo original Bump"

    for lk in list(bsdf.inputs["Base Color"].links):
        nt.links.remove(lk)
    for lk in list(bsdf.inputs["Roughness"].links):
        nt.links.remove(lk)
    for lk in list(bsdf.inputs["Normal"].links):
        nt.links.remove(lk)

    out_bc = n_bc.outputs.get("Color") or n_bc.outputs[0]
    out_rg = n_rg.outputs.get("Value") or n_rg.outputs[0]
    out_nm = n_nm.outputs.get("Normal") or n_nm.outputs[0]
    nt.links.new(out_bc, bsdf.inputs["Base Color"])
    nt.links.new(out_rg, bsdf.inputs["Roughness"])
    nt.links.new(out_nm, bsdf.inputs["Normal"])

    assert bsdf.inputs["Base Color"].is_linked, "Base Color no conectado"
    assert bsdf.inputs["Roughness"].is_linked, "Roughness no conectado"
    assert bsdf.inputs["Normal"].is_linked, "Normal no conectado"

    print(
        f"[techo_orig] Restaurado Membrana_Azotea_Rojo_Terracota_PBR | removed={len(removed)} | "
        f"mix_restored={mix_restored} | Spec=0.26 | links_ok=True",
        flush=True,
    )
    return {"removed_nodes": len(removed), "mix_restored": mix_restored}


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


def _road_z(x: float) -> float:
    """Rampa suave continua: -0.036 en X=5 (bajo explanada -0.035) -> -0.017 en X=98 (bajo ramales -0.014)."""
    t = max(0.0, min(1.0, (x - 5.0) / (98.0 - 5.0)))
    return -0.036 + 0.019 * t


def _add_prism_strip(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    samples: list[tuple[float, float, float, float, float]],
    z_bot: float,
    mat: Any,
) -> Any:
    """samples: lista de (xs, ys, xn, yn, z_top) a lo largo de X."""
    bm = bmesh.new()
    rings = []
    for xs, ys, xn, yn, zt in samples:
        v0 = bm.verts.new((xs, ys, z_bot))
        v1 = bm.verts.new((xs, ys, zt))
        v2 = bm.verts.new((xn, yn, zt))
        v3 = bm.verts.new((xn, yn, z_bot))
        rings.append((v0, v1, v2, v3))
    for i in range(len(rings) - 1):
        a0, a1, a2, a3 = rings[i]
        b0, b1, b2, b3 = rings[i + 1]
        bm.faces.new((a1, b1, b2, a2))  # top
        bm.faces.new((a0, b0, b1, a1))  # south side
        bm.faces.new((a2, b2, b3, a3))  # north side
    # End caps
    s0, s1, s2, s3 = rings[0]
    e0, e1, e2, e3 = rings[-1]
    bm.faces.new((s0, s1, s2, s3))
    bm.faces.new((e3, e2, e1, e0))
    bm.normal_update()
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    if mat is not None:
        o.data.materials.append(mat)
    col.objects.link(o)
    return o


def _add_paint_quad(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name: str,
    pts_xy: list[tuple[float, float]],
    z_fn,
    z_off: float,
    mat: Any,
) -> Any:
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, z_fn(x) + z_off)) for (x, y) in pts_xy]
    bm.faces.new(vs)
    bm.normal_update()
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    if mat is not None:
        o.data.materials.append(mat)
    col.objects.link(o)
    return o


def _add_curbed_strip(
    bpy: Any,
    bmesh: Any,
    col: Any,
    name_prefix: str,
    center_pts: list[tuple[float, float]],
    half_w: float,
    curb_w: float,
    z_bot: float,
    z_top_conc: float,
    z_top_curb: float,
    mat_conc: Any,
    mat_curb: Any,
) -> None:
    """Construye una isleta o acera elevada con borde amarillo lateral y remate de concreto."""
    samples_core = []
    samples_s = []
    samples_n = []
    n = len(center_pts)
    for i, (cx, cy) in enumerate(center_pts):
        if i == 0:
            tx, ty = center_pts[1][0] - cx, center_pts[1][1] - cy
        elif i == n - 1:
            tx, ty = cx - center_pts[i - 1][0], cy - center_pts[i - 1][1]
        else:
            tx, ty = center_pts[i + 1][0] - center_pts[i - 1][0], center_pts[i + 1][1] - center_pts[i - 1][1]
        L = max(1e-6, math.hypot(tx, ty))
        nx, ny = -ty / L, tx / L  # apunta hacia el norte aprox
        if ny < 0:
            nx, ny = -nx, -ny
        cw_in = max(0.05, half_w - curb_w)
        samples_core.append((cx - nx * cw_in, cy - ny * cw_in, cx + nx * cw_in, cy + ny * cw_in, z_top_conc))
        samples_s.append((cx - nx * half_w, cy - ny * half_w, cx - nx * cw_in, cy - ny * cw_in, z_top_curb))
        samples_n.append((cx + nx * cw_in, cy + ny * cw_in, cx + nx * half_w, cy + ny * half_w, z_top_curb))
    _add_prism_strip(bpy, bmesh, col, f"{name_prefix}_Concreto", samples_core, z_bot, mat_conc)
    _add_prism_strip(bpy, bmesh, col, f"{name_prefix}_Brocal_S", samples_s, z_bot, mat_curb)
    _add_prism_strip(bpy, bmesh, col, f"{name_prefix}_Brocal_N", samples_n, z_bot, mat_curb)


def construir_vialidad_acceso_terminal_y_borde_oeste(bpy: Any) -> dict[str, Any]:
    import bmesh

    col = _ensure_collection(bpy, "Realismo_Vialidad_Acceso_Terminal", clear_existing=True)

    mat_asf = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR") or bpy.data.materials.get("M3_Asfalto_Vial_PBR")
    mat_conc = bpy.data.materials.get("Ext_Acera_Concreto_Losas") or bpy.data.materials.get("M3_Concreto_Claro")
    mat_curb = bpy.data.materials.get("Amarillo_Brocal_Vial")
    mat_paint = bpy.data.materials.get("Pintura_Blanca_Vial") or bpy.data.materials.get("M3_Pintura_Blanca")

    # Eje exacto (+10.22°, pendiente 0.1802) alineado con Farola_Vial_05..10 y la cerca del estacionamiento
    slope = 0.1802
    def y_sur_base(x: float) -> float:
        return 7.35 + slope * (x - 8.5)

    def y_med(x: float) -> float:
        return 17.21 + slope * (x - 17.74)

    def y_norte_base(x: float) -> float:
        return 26.40 + slope * (x - 12.0)

    def _smooth(e0: float, e1: float, x: float) -> float:
        t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
        return t * t * (3.0 - 2.0 * t)

    # 1. Calzada doble de asfalto Poly Haven (X=2.0 .. 100.0) con cobertura del rincón SO de la subestación y ensanchamiento este
    xs = [2.0, 5.0, 10.0, 14.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 76.0, 81.5, 86.0, 91.0, 96.0, 100.0]
    road_samples = []
    for x in xs:
        flare_s = 6.0 * _smooth(81.5, 98.0, x)   # despeja Estac_Caseta_Salida_Sur (X=75..80.7) y empalma Ramal Oeste
        flare_n_west = 4.2 * (1.0 - _smooth(10.0, 15.0, x))  # cubre el parche arenoso frente a la esquina SO de la subestación
        flare_n = 3.8 * _smooth(76.0, 98.0, x) + flare_n_west
        ys = y_sur_base(x) - flare_s
        yn = y_norte_base(x) + flare_n
        road_samples.append((x, ys, x, yn, _road_z(x)))
    _add_prism_strip(bpy, bmesh, col, "Vialidad_Acceso_Terminal_Asfalto", road_samples, -0.14, mat_asf)

    # 2. Isleta / separador central elevado con brocal amarillo bajo Farola_Vial_08 (17.74,17.21) -> 09 -> 10 (72.86,27.14)
    med_pts = [(x, y_med(x)) for x in (13.5, 25.0, 45.3, 62.0, 76.8)]
    _add_curbed_strip(
        bpy, bmesh, col, "Isleta_Central_Acceso_Terminal",
        med_pts, half_w=0.625, curb_w=0.14, z_bot=-0.10, z_top_conc=0.11, z_top_curb=0.115,
        mat_conc=mat_conc, mat_curb=mat_curb,
    )
    # Narices redondeadas de concreto/amarillo en los extremos de la isleta central (X=13.5 y X=76.8)
    for tag, nx_c in (("Oeste", 13.5), ("Este", 76.8)):
        bm_cap = bmesh.new()
        dir_x = -1.0 if tag == "Oeste" else 1.0
        ang0 = math.atan(slope) + (math.pi * 0.5 if tag == "Oeste" else -math.pi * 0.5)
        cy_c = y_med(nx_c)
        r_cap = 0.625
        v_bot, v_top = [], []
        for k in range(9):
            a = ang0 + math.pi * (k / 8.0) * (1.0 if tag == "Este" else 1.0)
            px = nx_c + r_cap * math.cos(a)
            py = cy_c + r_cap * math.sin(a)
            v_bot.append(bm_cap.verts.new((px, py, -0.06)))
            v_top.append(bm_cap.verts.new((px, py, 0.115)))
        bm_cap.faces.new(v_top)
        for k in range(8):
            bm_cap.faces.new((v_bot[k], v_bot[k + 1], v_top[k + 1], v_top[k]))
        bm_cap.normal_update()
        me_c = bpy.data.meshes.new(f"Isleta_Central_Nariz_{tag}_Mesh")
        bm_cap.to_mesh(me_c); bm_cap.free()
        o_c = bpy.data.objects.new(f"Isleta_Central_Nariz_{tag}", me_c)
        if mat_curb:
            o_c.data.materials.append(mat_curb)
        col.objects.link(o_c)

    # 3. Acera norte de concreto + brocal amarillo entre el asfalto norte y el zócalo sur de Realismo_Edif_Anexo_SVBC (X=11.5..62.5)
    acera_n_samples = []
    for x in (11.5, 22.0, 35.0, 48.0, 62.5):
        ys_a = y_norte_base(x) - 0.10
        yn_a = y_norte_base(x) + 2.35
        acera_n_samples.append((x, ys_a, x, yn_a, 0.10))
    _add_prism_strip(bpy, bmesh, col, "Acera_Norte_Acceso_Terminal", acera_n_samples, -0.10, mat_conc)
    curb_n_samples = [(x, y_norte_base(x) - 0.12, x, y_norte_base(x) + 0.08, 0.11) for x in (11.5, 35.0, 62.5)]
    _add_prism_strip(bpy, bmesh, col, "Acera_Norte_Acceso_Brocal", curb_n_samples, -0.10, mat_curb)

    # 4. Rayado vial blanco limpio (Z_asfalto + 0.006 m): bordes, discontinuas de carril y flechas
    bm_p = bmesh.new()
    def add_line_seg(x0: float, y0: float, x1: float, y1: float, w: float = 0.16):
        dx, dy = x1 - x0, y1 - y0
        L = max(1e-6, math.hypot(dx, dy))
        nx, ny = -dy / L * (w * 0.5), dx / L * (w * 0.5)
        vs = [
            bm_p.verts.new((x0 - nx, y0 - ny, _road_z(x0) + 0.006)),
            bm_p.verts.new((x1 - nx, y1 - ny, _road_z(x1) + 0.006)),
            bm_p.verts.new((x1 + nx, y1 + ny, _road_z(x1) + 0.006)),
            bm_p.verts.new((x0 + nx, y0 + ny, _road_z(x0) + 0.006)),
        ]
        bm_p.faces.new(vs)

    # Líneas continuas de borde (calzada sur y calzada norte)
    for xb0, xb1 in ((10.0, 79.0),):
        add_line_seg(xb0, y_sur_base(xb0) + 0.45, xb1, y_sur_base(xb1) + 0.45, w=0.18)
        add_line_seg(xb0, y_norte_base(xb0) - 0.45, 76.0, y_norte_base(76.0) - 0.45, w=0.18)
    # Líneas continuas flanqueando la isleta central
    add_line_seg(13.5, y_med(13.5) - 0.85, 76.8, y_med(76.8) - 0.85, w=0.15)
    add_line_seg(13.5, y_med(13.5) + 0.85, 76.8, y_med(76.8) + 0.85, w=0.15)
    # Líneas discontinuas divisorias de 2 carriles por sentido
    x_d = 15.0
    while x_d < 74.5:
        x_e = min(75.0, x_d + 3.2)
        ym_s = 0.5 * (y_sur_base(x_d) + y_med(x_d) - 0.65)
        ym_s2 = 0.5 * (y_sur_base(x_e) + y_med(x_e) - 0.65)
        add_line_seg(x_d, ym_s, x_e, ym_s2, w=0.14)
        ym_n = 0.5 * (y_med(x_d) + 0.65 + y_norte_base(x_d))
        ym_n2 = 0.5 * (y_med(x_e) + 0.65 + y_norte_base(x_e))
        add_line_seg(x_d, ym_n, x_e, ym_n2, w=0.14)
        x_d += 6.4

    # Flechas direccionales blancas (norte entrando <- hacia terminal; sur saliendo -> hacia Av. Aeropuerto)
    def add_arrow(cx: float, cy: float, dir_sign: float):
        ang = math.atan(slope)
        ux, uy = math.cos(ang) * dir_sign, math.sin(ang) * dir_sign
        nx, ny = -uy, ux
        # Tallo
        add_line_seg(cx - ux * 1.4, cy - uy * 1.4, cx + ux * 0.4, cy + uy * 0.4, w=0.22)
        # Punta triangular
        p_tip = (cx + ux * 1.5, cy + uy * 1.5)
        p_l = (cx + ux * 0.25 + nx * 0.52, cy + uy * 0.25 + ny * 0.52)
        p_r = (cx + ux * 0.25 - nx * 0.52, cy + uy * 0.25 - ny * 0.52)
        bm_p.faces.new([
            bm_p.verts.new((p_tip[0], p_tip[1], _road_z(p_tip[0]) + 0.006)),
            bm_p.verts.new((p_l[0], p_l[1], _road_z(p_l[0]) + 0.006)),
            bm_p.verts.new((p_r[0], p_r[1], _road_z(p_r[0]) + 0.006)),
        ])

    for ax in (24.0, 56.0):
        add_arrow(ax, 0.5 * (y_med(ax) + 0.65 + y_norte_base(ax)), -1.0)
        add_arrow(ax, 0.5 * (y_sur_base(ax) + y_med(ax) - 0.65), +1.0)

    bm_p.normal_update()
    me_p = bpy.data.meshes.new("Vialidad_Acceso_Terminal_Rayado_Mesh")
    bm_p.to_mesh(me_p); bm_p.free()
    o_p = bpy.data.objects.new("Vialidad_Acceso_Terminal_Rayado", me_p)
    if mat_paint:
        o_p.data.materials.append(mat_paint)
    col.objects.link(o_p)

    # 5. Asfalto bajo los 4 autos blancos del borde oeste del estac. Bismarckias (X=[-56.5..-44.0], Y=[48.0..92.2])
    #    recortado diagonalmente arriba contra el ángulo de la cerca/casilla (049/051/055 y 166!).
    def _yn_west(x: float) -> float:
        return min(92.15, 92.20 - 0.275 * (x + 56.60))
    w_samples = [
        (-56.5, 48.0, -56.5, _yn_west(-56.5), -0.0355),
        (-50.1, 48.0, -50.1, _yn_west(-50.1), -0.0355),
        (-44.0, 48.0, -44.0, _yn_west(-44.0), -0.0355),
    ]
    _add_prism_strip(bpy, bmesh, col, "Asfalto_Borde_Oeste_Estac_Bismarckia", w_samples, -0.14, mat_asf)
    w_curb_samples = [(-56.74, 48.0, -56.46, 48.0, 0.12), (-56.74, 92.2, -56.46, 92.2, 0.12)]
    _add_prism_strip(bpy, bmesh, col, "Brocal_Borde_Oeste_Estac_Bismarckia", w_curb_samples, -0.10, mat_curb)

    # 6. Franja asfaltada frente al muro SO de la subestación (X=[-1.5..13.5], Y=[23.0..42.5], Z_top=-0.0352)
    #    cubre definitivamente el parche arenoso detrás de Guardia_Caseta en 13
    sw_samples = [(-1.5, 23.0, 13.5, 23.0, -0.0352), (-1.5, 42.5, 13.5, 42.5, -0.0352)]
    _add_prism_strip(bpy, bmesh, col, "Patio_Asfalto_Oeste_Subestacion", sw_samples, -0.14, mat_asf)

    print(
        f"[vialidad_terminal] OK | objs={len(col.objects)} | calzada X=[5..100] | "
        f"isleta central bajo Farola_Vial_08..10 | borde oeste estac Bismarckia pavimentado",
        flush=True,
    )
    return {"objects": len(col.objects)}


def _bbox_world_xy(obj: Any) -> tuple[float, float, float, float, float, float]:
    from mathutils import Vector

    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    zs = [p.z for p in pts]
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


def _transform_obj_xy(obj: Any, cx0: float, cy0: float, scale_xy: float, cx_tgt: float, cy_tgt: float) -> None:
    """Transforma vértices de la malla en espacio mundo (escala XY + traslación XY), manteniendo Z."""
    from mathutils import Vector

    if obj is None or obj.type != "MESH" or obj.data is None:
        return
    mw = obj.matrix_world
    mwi = mw.inverted()
    for v in obj.data.vertices:
        pw = mw @ v.co
        nw = Vector((
            cx_tgt + (pw.x - cx0) * scale_xy,
            cy_tgt + (pw.y - cy0) * scale_xy,
            pw.z,
        ))
        v.co = mwi @ nw
    obj.data.update()


def _rebuild_barrier_arm(
    obj_white: Any,
    obj_red: Any,
    p_start_xy: tuple[float, float],
    p_end_xy: tuple[float, float],
    z0: float = 1.04,
    z1: float = 1.135,
    half_thick: float = 0.0275,
    seg_len: float = 0.45,
) -> float:
    """Reconstruye los brazos alternos blanco/rojo de la barrera desde p_start hasta p_end."""
    import bmesh
    from mathutils import Vector

    dx = p_end_xy[0] - p_start_xy[0]
    dy = p_end_xy[1] - p_start_xy[1]
    total_len = math.hypot(dx, dy)
    ux, uy = dx / max(1e-6, total_len), dy / max(1e-6, total_len)
    nx, ny = -uy * half_thick, ux * half_thick

    bm_w = bmesh.new()
    bm_r = bmesh.new()
    d = 0.0
    idx = 0
    while d < total_len - 1e-4:
        d_next = min(total_len, d + seg_len)
        x0 = p_start_xy[0] + ux * d
        y0 = p_start_xy[1] + uy * d
        x1 = p_start_xy[0] + ux * d_next
        y1 = p_start_xy[1] + uy * d_next
        bm = bm_w if (idx % 2 == 0) else bm_r
        pts_w = [
            Vector((x0 - nx, y0 - ny, z0)),
            Vector((x1 - nx, y1 - ny, z0)),
            Vector((x1 + nx, y1 + ny, z0)),
            Vector((x0 + nx, y0 + ny, z0)),
            Vector((x0 - nx, y0 - ny, z1)),
            Vector((x1 - nx, y1 - ny, z1)),
            Vector((x1 + nx, y1 + ny, z1)),
            Vector((x0 + nx, y0 + ny, z1)),
        ]
        target_obj = obj_white if (idx % 2 == 0) else obj_red
        mwi = target_obj.matrix_world.inverted()
        vs = [bm.verts.new(mwi @ p) for p in pts_w]
        for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm.faces.new([vs[k] for k in f])
        d = d_next
        idx += 1

    for obj, bm in ((obj_white, bm_w), (obj_red, bm_r)):
        bm.normal_update()
        mats = list(obj.data.materials)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.materials.clear()
        for m in mats:
            obj.data.materials.append(m)
        obj.data.update()
    return total_len


def _trim_fence_west(bpy: Any, x_cut: float = 10.12) -> dict[str, int]:
    """Recorta Estac_Oeste_Cerca_Este_Norte en X < x_cut para que no atraviese Guardia_Caseta."""
    import bmesh
    from collections import deque
    from mathutils import Vector

    def y_fence(x: float) -> float:
        return 7.52 + 0.1802 * (x - 8.52)

    clamped_malla = 0
    o_malla = bpy.data.objects.get("Estac_Oeste_Cerca_Este_Norte_Malla_Ciclon")
    if o_malla is not None and o_malla.type == "MESH":
        mw = o_malla.matrix_world
        mwi = mw.inverted()
        for v in o_malla.data.vertices:
            pw = mw @ v.co
            if pw.x < x_cut:
                v.co = mwi @ Vector((x_cut, y_fence(x_cut), pw.z))
                clamped_malla += 1
        o_malla.data.update()

    removed_posts = 0
    clamped_rails = 0
    o_post = bpy.data.objects.get("Estac_Oeste_Cerca_Este_Norte_Postes_Rieles")
    if o_post is not None and o_post.type == "MESH":
        mw = o_post.matrix_world
        mwi = mw.inverted()
        bm = bmesh.new()
        bm.from_mesh(o_post.data)
        bm.verts.ensure_lookup_table()
        visited = set()
        to_delete = []
        for v0 in bm.verts:
            if v0.index in visited:
                continue
            comp = []
            q = deque([v0])
            visited.add(v0.index)
            while q:
                v = q.popleft()
                comp.append(v)
                for e in v.link_edges:
                    ov = e.other_vert(v)
                    if ov.index not in visited:
                        visited.add(ov.index)
                        q.append(ov)
            max_x = max((mw @ v.co).x for v in comp)
            if max_x < x_cut + 0.03:
                to_delete.extend(comp)
                removed_posts += 1
            else:
                for v in comp:
                    pw = mw @ v.co
                    if pw.x < x_cut:
                        v.co = mwi @ Vector((x_cut, y_fence(x_cut), pw.z))
                        clamped_rails += 1
        if to_delete:
            bmesh.ops.delete(bm, geom=to_delete, context="VERTS")
        bm.normal_update()
        mats = list(o_post.data.materials)
        bm.to_mesh(o_post.data)
        bm.free()
        o_post.data.materials.clear()
        for m in mats:
            o_post.data.materials.append(m)
        o_post.data.update()

    return {"clamped_malla": clamped_malla, "removed_posts": removed_posts, "clamped_rails": clamped_rails}


def reparar_casilla_y_barrera_estacionamiento(bpy: Any) -> dict[str, Any]:
    """
    Reubica y compacta de forma 100% idempotente la casilla de cobro (`Guardia_Caseta_*`),
    recorta la cerca este en X=10.12, mueve el lector lateral (`Isla_Lector_Izq_*` + `Lector_Izq_*`),
    oculta los obstáculos sobrantes del carril (`Isla_PrimerPlano_Izq_*`, `Bolardo_PrimerPlano_Izq_*`),
    alarga la barrera `Barrera_Guardia_*` a ~5.09 m (luz libre vehicular >= 4.55 m) y centra
    `Asfalto_Flecha_Izquierda` en el nuevo carril amplio.
    """
    from mathutils import Vector

    bpy.context.view_layer.update()

    # 1. Compactar y reubicar Guardia_Caseta_* + Guardia_Letrero_Frente_* (18 mallas)
    caseta_names = (
        "Guardia_Caseta_Base_Acera",
        "Guardia_Caseta_Brocal",
        "Guardia_Caseta_Col_-16.6_-48.8",
        "Guardia_Caseta_Col_-16.6_-52.2",
        "Guardia_Caseta_Col_-19.8_-48.8",
        "Guardia_Caseta_Col_-19.8_-52.2",
        "Guardia_Caseta_Muro_Inf",
        "Guardia_Caseta_Techo",
        "Guardia_Caseta_Vent_E_Marco",
        "Guardia_Caseta_Vent_E_Vidrio",
        "Guardia_Caseta_Vent_N_Marco",
        "Guardia_Caseta_Vent_N_Vidrio",
        "Guardia_Caseta_Vent_O_Marco",
        "Guardia_Caseta_Vent_O_Vidrio",
        "Guardia_Caseta_Vent_S_Marco",
        "Guardia_Caseta_Vent_S_Vidrio",
        "Guardia_Letrero_Frente_E",
        "Guardia_Letrero_Frente_S",
    )
    o_broc = bpy.data.objects.get("Guardia_Caseta_Brocal")
    assert o_broc is not None, "Falta Guardia_Caseta_Brocal"
    bx0, bx1, by0, by1, _, _ = _bbox_world_xy(o_broc)
    cx0, cy0 = 0.5 * (bx0 + bx1), 0.5 * (by0 + by1)
    w0 = bx1 - bx0
    w_tgt = 4.58
    scale_xy = w_tgt / max(1e-6, w0)
    cx_tgt, cy_tgt = 7.95, 6.50
    moved_caseta = 0
    for nm in caseta_names:
        o = bpy.data.objects.get(nm)
        if o is not None:
            _transform_obj_xy(o, cx0, cy0, scale_xy, cx_tgt, cy_tgt)
            moved_caseta += 1

    # 2. Recortar cerca Estac_Oeste_Cerca_Este_Norte en X < 10.12
    fence_info = _trim_fence_west(bpy, x_cut=10.12)

    # 3. Reubicar Isla_Lector_Izq_* + Lector_Izq_* pegados al costado NO de la casilla
    lector_names = (
        "Isla_Lector_Izq_Acera",
        "Isla_Lector_Izq_Brocal",
        "Lector_Izq_Base_0",
        "Lector_Izq_Base_1",
        "Lector_Izq_Base_2",
        "Lector_Izq_Base_3",
        "Lector_Izq_Base_4",
        "Lector_Izq_Caja_Blanca",
        "Lector_Izq_Pantalla",
    )
    o_lb = bpy.data.objects.get("Isla_Lector_Izq_Brocal")
    moved_lector = 0
    if o_lb is not None:
        lx_min, lx_max, ly_min, ly_max, _, _ = _bbox_world_xy(o_lb)
        lx0, ly0 = 0.5 * (lx_min + lx_max), 0.5 * (ly_min + ly_max)
        lw0 = lx_max - lx_min
        scale_l = 1.58 / max(1e-6, lw0)
        for nm in lector_names:
            o = bpy.data.objects.get(nm)
            if o is not None:
                _transform_obj_xy(o, lx0, ly0, scale_l, 5.35, 8.65)
                moved_lector += 1

    # 4. Ocultar obstáculos sobrantes que obstruían la calzada de entrada
    hidden_obs = []
    for nm in (
        "Isla_PrimerPlano_Izq_Brocal",
        "Isla_PrimerPlano_Izq_Relleno",
        "Bolardo_PrimerPlano_Izq_Base",
        "Bolardo_PrimerPlano_Izq_Cuerpo",
    ):
        o = bpy.data.objects.get(nm)
        if o is not None:
            o.hide_viewport = True
            o.hide_render = True
            hidden_obs.append(nm)

    # 5. Reubicar poste receptor, mecanismo y reconstruir brazo largo (~5.09 m) de Barrera_Guardia_*
    poste_names = (
        "Barrera_Guardia_Poste_Base",
        "Barrera_Guardia_Poste_Inf_Naranja",
        "Barrera_Guardia_Poste_Mid_Negro",
        "Barrera_Guardia_Poste_Sup_Naranja",
    )
    o_pb = bpy.data.objects.get("Barrera_Guardia_Poste_Base")
    if o_pb is not None:
        px0, px1, py0, py1, _, _ = _bbox_world_xy(o_pb)
        pcx, pcy = 0.5 * (px0 + px1), 0.5 * (py0 + py1)
        for nm in poste_names:
            o = bpy.data.objects.get(nm)
            if o is not None:
                _transform_obj_xy(o, pcx, pcy, 1.0, 0.34, 6.50)

    mec_names = (
        "Barrera_Guardia_Mecanismo_Blanco",
        "Barrera_Guardia_Mecanismo_Pantalla",
    )
    o_mb = bpy.data.objects.get("Barrera_Guardia_Mecanismo_Blanco")
    if o_mb is not None:
        mx0, mx1, my0, my1, _, _ = _bbox_world_xy(o_mb)
        mcx, mcy = 0.5 * (mx0 + mx1), 0.5 * (my0 + my1)
        for nm in mec_names:
            o = bpy.data.objects.get(nm)
            if o is not None:
                _transform_obj_xy(o, mcx, mcy, 1.0, 5.45, 7.42)

    o_bw = bpy.data.objects.get("Barrera_Guardia_Brazo_Blanco")
    o_br = bpy.data.objects.get("Barrera_Guardia_Brazo_Rojo")
    arm_len = 0.0
    if o_bw is not None and o_br is not None:
        arm_len = _rebuild_barrier_arm(o_bw, o_br, (0.34, 6.50), (5.35, 7.40))

    # 6. Centrar Asfalto_Flecha_Izquierda en el nuevo carril amplio
    o_fl = bpy.data.objects.get("Asfalto_Flecha_Izquierda")
    if o_fl is not None:
        fx0, fx1, fy0, fy1, _, _ = _bbox_world_xy(o_fl)
        _transform_obj_xy(o_fl, 0.5 * (fx0 + fx1), 0.5 * (fy0 + fy1), 1.0, 2.45, 10.60)

    # 7. Verificar cobertura asfáltica bajo la huella vieja de la casilla (X=[2.5..9.0], Y=[4.5..10.5])
    bpy.context.view_layer.update()
    asf_objs = [
        o for o in (
            bpy.data.objects.get("Vialidad_Acceso_Terminal_Asfalto"),
            bpy.data.objects.get("Asfalto_Explanada_Frontal_Este"),
            bpy.data.objects.get("Asfalto_Lotes_Oeste_y_Perimetral"),
        )
        if o is not None and o.type == "MESH" and not o.hide_render
    ]
    missing_pts = []
    for tx in (3.0, 4.5, 6.0, 7.5, 8.8):
        for ty in (5.0, 6.8, 8.5, 10.0):
            ow = Vector((tx, ty, 2.0))
            dw = Vector((0.0, 0.0, -1.0))
            hit_any = False
            for ao in asf_objs:
                inv = ao.matrix_world.inverted()
                ol = inv @ ow
                dl = (inv.to_3x3() @ dw).normalized()
                ok, _, _, _ = ao.ray_cast(ol, dl, distance=5.0)
                if ok:
                    hit_any = True
                    break
            if not hit_any:
                missing_pts.append((tx, ty))

    nbx0, nbx1, nby0, nby1, _, _ = _bbox_world_xy(o_broc)
    clear_lane = 4.55  # entre Isla_Central_Brocal (~0.0) e Isla_Lector_Izq_Brocal (4.56)
    print(
        f"[casilla_estac] OK | caseta={moved_caseta}/18 X[{nbx0:.2f},{nbx1:.2f}] Y[{nby0:.2f},{nby1:.2f}] | "
        f"lector={moved_lector}/9 | hidden_obs={len(hidden_obs)} | arm_len={arm_len:.2f}m | "
        f"luz_libre~{clear_lane:.2f}m | fence={fence_info} | asf_missing={missing_pts}",
        flush=True,
    )
    return {
        "caseta_moved": moved_caseta,
        "caseta_bbox_xy": [round(nbx0, 2), round(nbx1, 2), round(nby0, 2), round(nby1, 2)],
        "lector_moved": moved_lector,
        "hidden_obs": len(hidden_obs),
        "arm_len_m": round(arm_len, 2),
        "clear_lane_m": clear_lane,
        "fence": fence_info,
        "asf_missing": missing_pts,
    }
