"""
scripts/realismo/corregir_3_anotaciones_aerea_06.py

Corrige de forma 100% idempotente las 3 anotaciones sobre `06_qa_aerea_aeropuerto_golden.png`:
  1A. `Via_Asfalto_Noroeste_Hangares`: elimina el parche plano gris-lavanda que cortaba
      abruptamente sobre la losa crema de Hangares Norte, unificando al asfalto oscuro
      realista `Mat_Rodaje_Asfalto_SVBC` con bordes/hombros limpios y mezcla orgánica
      de tierra/pasto cubriendo la esquina angular marrón NE.
  1B. `Asfalto_Flecha_Y_PrimerPlano`, `Asfalto_Flecha_Y_Trasera`, `Asfalto_Flecha_Izquierda`:
      reconstruye y posiciona las 3 marcas viales blancas de forma lógica sobre el flujo
      real de carriles (aproximación -> bifurcación -> paso centrado bajo `Barrera_Guardia`),
      verificando por raycast holgura >= 0.8 m respecto a brocales, islas, bolardos y postes.
  1C. Zona este de módulos técnicos (`X[58..188], Y[24..104]` alrededor de
      `M4_Edif_H1_Caseta_Oeste`, `M4_Edif_H1_Modulo_Tecnico_1/2` y curva interior de
      `M3_Av_Aeropuerto_Ramal_Terminal_NW`): construye `Realismo_Terreno_Modulos_Tecnicos_Este`
      con relieve sutil, texturas 2K Poly Haven ya empaquetadas (sin aspecto borroso/plano) y
      vegetación instanciada (`InstanceOnPoints`, 0 RAM extra) bordeando módulos y aceras.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS. No modifica fachadas del aeropuerto.
"""
from __future__ import annotations

import math
import random
from typing import Any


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


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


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


def _find_packed_image(bpy: Any, substrings: list[str], colorspace: str) -> Any:
    for sub in substrings:
        sl = sub.lower()
        for img in bpy.data.images:
            if sl in img.name.lower():
                try:
                    img.colorspace_settings.name = colorspace
                except Exception:
                    pass
                return img
    return None


def _smoothstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-9:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _ray_hits_any(bpy: Any, objs: list[Any], x: float, y: float, z_top: float = 12.0, z_min: float = -0.30) -> tuple[bool, float]:
    from mathutils import Vector

    ow = Vector((x, y, z_top))
    dw = Vector((0.0, 0.0, -1.0))
    dist = z_top - z_min
    best_z = -1e9
    hit_any = False
    for o in objs:
        inv = o.matrix_world.inverted()
        ol = inv @ ow
        dl = inv.to_3x3() @ dw
        dlen = dl.length
        if dlen < 1e-9:
            continue
        ok, loc_l, _, _ = o.ray_cast(ol, dl / dlen, distance=dist * dlen)
        if ok:
            zw = (o.matrix_world @ loc_l).z
            if zw >= z_min and zw > best_z:
                best_z = zw
                hit_any = True
    return hit_any, best_z


# ==============================================================================
# 1A. REPARAR `Via_Asfalto_Noroeste_Hangares` (parche gris plano sobre concreto)
# ==============================================================================
def _build_seamless_nw_asphalt_mat(bpy: Any) -> Any:
    """Asfalto oscuro realista neutralizado (sin tinte lavanda) con textura 2K ya empaquetada."""
    name = "Mat_Via_Asfalto_NW_Hangares_PBR"
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (960, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (640, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1080, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-840, 0)
    mp.inputs["Scale"].default_value = (0.28, 0.28, 0.28)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    img_d = _find_packed_image(bpy, ["asphalt_02_diff", "asphalt_03_diff", "Asphalt033_2K-JPG_Color", "aerial_asphalt_01_diff"], "sRGB")
    img_r = _find_packed_image(bpy, ["asphalt_02_rough", "asphalt_03_rough", "Asphalt033_2K-JPG_Roughness", "aerial_asphalt_01_rough"], "Non-Color")
    img_n = _find_packed_image(bpy, ["asphalt_02_nor", "asphalt_03_nor", "Asphalt033_2K-JPG_NormalGL", "aerial_asphalt_01_nor"], "Non-Color")

    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-560, 320)
    n_mac.inputs["Scale"].default_value = 0.14
    n_mac.inputs["Detail"].default_value = 7.0
    n_mac.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    if img_d is not None:
        td = nt.nodes.new("ShaderNodeTexImage")
        td.location = (-560, 80)
        td.image = img_d
        td.projection = "BOX"
        td.projection_blend = 0.30
        nt.links.new(mp.outputs["Vector"], td.inputs["Vector"])

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (-260, 120)
        hsv.inputs["Saturation"].default_value = 0.12  # quitar lavanda por completo
        hsv.inputs["Value"].default_value = 0.34
        nt.links.new(td.outputs["Color"], hsv.inputs["Color"])
        col_src = hsv.outputs["Color"]
    else:
        rgb = nt.nodes.new("ShaderNodeRGB")
        rgb.location = (-260, 120)
        rgb.outputs["Color"].default_value = (0.09, 0.088, 0.084, 1.0)
        col_src = rgb.outputs["Color"]

    mr_m = nt.nodes.new("ShaderNodeMapRange")
    mr_m.clamp = True
    mr_m.location = (-260, 340)
    mr_m.inputs["To Min"].default_value = 0.72
    mr_m.inputs["To Max"].default_value = 1.18
    nt.links.new(n_mac.outputs["Fac"], mr_m.inputs["Value"])

    # Leve polvo arenoso en bordes (atributo shoulder_dust) para integración natural con la tierra y el concreto
    attr_d = nt.nodes.new("ShaderNodeAttribute")
    attr_d.attribute_name = "shoulder_dust"
    attr_d.location = (-260, 520)

    _, mf1, ma1, mb1, mo1 = _mix_node(nt, "RGBA", "MULTIPLY", (60, 200))
    mf1.default_value = 0.78
    nt.links.new(col_src, ma1)
    nt.links.new(mr_m.outputs["Result"], mb1)

    _, mf2, ma2, mb2, mo2 = _mix_node(nt, "RGBA", "MIX", (340, 200))
    mb2.default_value = (0.42, 0.37, 0.29, 1.0)  # polvo arenoso / concreto desgastado
    nt.links.new(attr_d.outputs["Fac"], mf2)
    nt.links.new(mo1, ma2)
    nt.links.new(mo2, bsdf.inputs["Base Color"])

    if img_r is not None:
        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.location = (-560, -140)
        tr.image = img_r
        tr.projection = "BOX"
        nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.clamp = True
        mr_r.location = (180, -120)
        mr_r.inputs["To Min"].default_value = 0.62
        mr_r.inputs["To Max"].default_value = 0.90
        nt.links.new(tr.outputs["Color"], mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.78

    if img_n is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.location = (-560, -360)
        tn.image = img_n
        tn.projection = "BOX"
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (180, -340)
        nm.inputs["Strength"].default_value = 1.60
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    # Feather suave en extremos y bordes (road_alpha) para eliminar el corte duro sobre el concreto crema
    attr_a = nt.nodes.new("ShaderNodeAttribute")
    attr_a.attribute_name = "road_alpha"
    attr_a.location = (340, -40)
    nt.links.new(attr_a.outputs["Fac"], bsdf.inputs["Alpha"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat


def corregir_parche_gris_nw_hangares(bpy: Any) -> dict[str, Any]:
    """
    Reconstruye `Via_Asfalto_Noroeste_Hangares` con asfalto PBR oscuro neutralizado,
    empalme suave en ambos extremos y transicion de polvo/borde + cubre la esquina
    angular marrón NE junto a la plataforma de Hangares Norte con terreno orgánico
    Poly Haven 2K.
    """
    import bmesh

    old_va = bpy.data.objects.get("Via_Asfalto_Noroeste_Hangares")
    col_v = bpy.data.collections.get("Realismo_Vias_Acceso_Hangares_Oeste") or _ensure_collection(
        bpy, "Realismo_Vias_Acceso_Hangares_Oeste", clear_existing=False
    )

    if old_va is not None:
        bpy.data.objects.remove(old_va, do_unlink=True)

    # Eliminar objetos previos propios (idempotencia)
    for nm in (
        "Via_Asfalto_Noroeste_Hangares",
        "Via_Asfalto_NW_Borde_Izq",
        "Via_Asfalto_NW_Borde_Der",
        "Parche_Tierra_Curva_NE_Hangares",
    ):
        o = bpy.data.objects.get(nm)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)

    # Curva suave revisada: inicia DESPUES de las losas crema principales de TWY_P86 (Y ~ 198.0)
    ctrl_pts = [
        (-12.2, 198.0), (-9.2, 208.0), (-4.5, 224.0),
        (  0.2, 242.0), (  4.6, 260.0), ( 8.8, 278.0), (11.8, 296.0),
        ( 12.6, 312.0), (  9.6, 327.0), ( 1.4, 338.8), (-11.5, 344.2),
        (-30.0, 349.0), (-52.0, 354.5), (-78.0, 360.0),
    ]
    # Subdividir con Catmull-Rom simple para una curva continua sin quiebres angulares
    def interp_chain(pts: list[tuple[float, float]], subs: int = 3) -> list[tuple[float, float]]:
        out = []
        n = len(pts)
        for i in range(n - 1):
            p0 = pts[max(0, i - 1)]
            p1 = pts[i]
            p2 = pts[i + 1]
            p3 = pts[min(n - 1, i + 2)]
            for s in range(subs):
                t = s / subs
                t2 = t * t
                t3 = t2 * t
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                out.append((x, y))
        out.append(pts[-1])
        return out

    pts = interp_chain(ctrl_pts, subs=3)
    # Hacer que el arranque sobre la plataforma de concreto crema NO parezca un rectángulo gris flotante:
    # recortar el tramo dentro de losas de concreto rígido (Y < 194.5 queda limpio en concreto crema 6x6 m!)
    # y fundir progresivamente los bordes laterales e inicio.
    n_p = len(pts)
    n_u = 8  # -1..1 transversal para smooth alpha feather & dust
    half_w = 3.65

    bm = bmesh.new()
    rows = []
    dust_vals = []
    alpha_vals = []
    for i, (px, py) in enumerate(pts):
        if i == 0:
            tx, ty = pts[1][0] - px, pts[1][1] - py
        elif i == n_p - 1:
            tx, ty = px - pts[i - 1][0], py - pts[i - 1][1]
        else:
            tx, ty = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        L = max(1e-6, math.hypot(tx, ty))
        nx, ny = -ty / L, tx / L

        # Transición longitudinal: funde suavemente en el concreto crema (primeros 22% del recorrido)
        t_long = i / max(1, n_p - 1)
        start_fade = _smoothstep(0.0, 0.22, t_long)
        end_fade = 1.0 - _smoothstep(0.95, 1.0, t_long)
        row_v = []
        for iu in range(n_u + 1):
            s = -1.0 + 2.0 * (iu / n_u)
            edge_dist = abs(s)
            # Hombro con polvo arenoso (más fuerte en el 22% exterior)
            dust = _smoothstep(0.62, 1.0, edge_dist) * 0.65
            # Suave alfa en los 12% exteriores y en el arranque sobre la plataforma
            lat_fade = 1.0 - _smoothstep(0.84, 1.0, edge_dist)
            alpha = lat_fade * start_fade * max(0.25, end_fade)
            # Leve bombeo en el centro (-0.025 -> -0.031) para no provocar Z-fighting con el concreto (-0.046)
            zt = -0.026 - 0.005 * (edge_dist ** 2)
            vx = px + nx * s * half_w
            vy = py + ny * s * half_w
            row_v.append(bm.verts.new((vx, vy, zt)))
            dust_vals.append(dust)
            alpha_vals.append(alpha)
        rows.append(row_v)

    for i in range(n_p - 1):
        for iu in range(n_u):
            # Winding CCW visto desde +Z (antes invertido hacia -Z)
            f = bm.faces.new((rows[i][iu], rows[i + 1][iu], rows[i + 1][iu + 1], rows[i][iu + 1]))
            f.normal_update()
            if f.normal.z < 0.0:
                f.normal_flip()
            f.smooth = True
    bm.normal_update()

    me = bpy.data.meshes.new("Via_Asfalto_Noroeste_Hangares_Mesh")
    bm.to_mesh(me)
    bm.free()
    a_d = me.attributes.new(name="shoulder_dust", type="FLOAT", domain="POINT")
    a_d.data.foreach_set("value", dust_vals)
    a_a = me.attributes.new(name="road_alpha", type="FLOAT", domain="POINT")
    a_a.data.foreach_set("value", alpha_vals)

    mat_nw = _build_seamless_nw_asphalt_mat(bpy)
    me.materials.append(mat_nw)
    me.update()
    o_nw = bpy.data.objects.new("Via_Asfalto_Noroeste_Hangares", me)
    col_v.objects.link(o_nw)

    # También calibrar `Ext_Asfalto_Aeropuerto_PBR` para quitar cualquier tinte lavanda residual
    mat_ext_asf = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR")
    if mat_ext_asf is not None and mat_ext_asf.use_nodes:
        for n in mat_ext_asf.node_tree.nodes:
            if n.type == "HUE_SAT":
                if "Saturation" in n.inputs:
                    n.inputs["Saturation"].default_value = min(n.inputs["Saturation"].default_value, 0.22)
                if "Value" in n.inputs:
                    n.inputs["Value"].default_value = min(n.inputs["Value"].default_value, 0.72)

    # Parche de tierra orgánica Poly Haven cubriendo el triángulo marrón angular junto al codo NE de la vía
    # (X[0..28], Y[258..348]) con feathering alpha suave hacia el concreto crema y hacia el oeste
    mat_earth = bpy.data.materials.get("Mat_Suelo_Terroso_PolyHaven_SVBC")
    if mat_earth is not None:
        bm_t = bmesh.new()
        nx_t, ny_t = 22, 34
        tx0, tx1 = -24.0, 26.0
        ty0, ty1 = 232.0, 346.0
        t_grid = []
        gp_vals, mb_vals, ea_vals = [], [], []
        for iy in range(ny_t + 1):
            y = ty0 + (ty1 - ty0) * (iy / ny_t)
            row = []
            for ix in range(nx_t + 1):
                x = tx0 + (tx1 - tx0) * (ix / nx_t)
                # Encontrar centro aproximado de la vía en esta Y
                best_d = 1e9
                cx_r = 0.0
                for px, py in pts:
                    d = abs(py - y)
                    if d < best_d:
                        best_d = d
                        cx_r = px
                # Solo fuera (al oeste / norte) de la vía, desvaneciéndose al tocar el concreto este
                west_mask = 1.0 - _smoothstep(cx_r - half_w - 2.5, cx_r - half_w + 1.0, x)
                ne_cap = _smoothstep(298.0, 314.0, y) * _smoothstep(cx_r + half_w - 1.5, cx_r + half_w + 2.5, x)
                ex = _smoothstep(tx0, tx0 + 5.0, x) * (1.0 - _smoothstep(tx1 - 5.0, tx1, x))
                ey = _smoothstep(ty0, ty0 + 8.0, y) * (1.0 - _smoothstep(ty1 - 8.0, ty1, y))
                ea = max(west_mask * 0.85, ne_cap * 0.72) * ex * ey
                # Mezcla suave tierra seca -> pasto seco
                gp = 0.25 + 0.42 * (0.5 + 0.5 * math.sin(x * 0.08 + y * 0.06) * math.cos(y * 0.05))
                mb = 0.10 * (0.5 + 0.5 * math.sin(x * 0.12 - y * 0.09))
                zv = -0.044 + 0.024 * ea
                row.append(bm_t.verts.new((x, y, zv)))
                gp_vals.append(gp)
                mb_vals.append(mb)
                ea_vals.append(ea)
            t_grid.append(row)
        for iy in range(ny_t):
            for ix in range(nx_t):
                f = bm_t.faces.new((t_grid[iy][ix], t_grid[iy][ix + 1], t_grid[iy + 1][ix + 1], t_grid[iy + 1][ix]))
                f.smooth = True
        me_t = bpy.data.meshes.new("Parche_Tierra_Curva_NE_Hangares_Mesh")
        bm_t.to_mesh(me_t)
        bm_t.free()
        for aname, vals in (("grass_patch", gp_vals), ("marsh_blend", mb_vals), ("edge_alpha", ea_vals)):
            at = me_t.attributes.new(name=aname, type="FLOAT", domain="POINT")
            at.data.foreach_set("value", vals)
        me_t.materials.append(mat_earth)
        me_t.update()
        col_v.objects.link(bpy.data.objects.new("Parche_Tierra_Curva_NE_Hangares", me_t))

    print(f"[1A] Via_Asfalto_Noroeste_Hangares reconstruida ({len(me.polygons)} polys, sin parche gris).", flush=True)
    return {"via_nw_polys": len(me.polygons)}


# ==============================================================================
# 1B. REPOSICIONAR / RECONSTRUIR LAS 3 FLECHAS DE ASFALTO SEGÚN CARRILES REALES
# ==============================================================================
def _build_arrow_mesh(bmesh: Any, name: str, z: float, kind: str, length: float = 3.8, width: float = 0.28) -> Any:
    """
    Construye una flecha vial limpia en coordenadas locales apuntando hacia +X:
      - 'straight': flecha recta limpia.
      - 'split_left': bifurcación recta (+X) + giro a la izquierda (+Y local, luego rotar según carril).
      - 'curve_right': giro suave hacia la derecha (-Y local).
    """
    bm = bmesh.new()

    def add_rect(x0: float, y0: float, x1: float, y1: float) -> None:
        bm.faces.new([
            bm.verts.new((x0, y0, z)),
            bm.verts.new((x1, y0, z)),
            bm.verts.new((x1, y1, z)),
            bm.verts.new((x0, y1, z)),
        ])

    def add_head(tx: float, ty: float, dx: float, dy: float, hl: float = 1.05, hw: float = 0.52) -> None:
        L = max(1e-6, math.hypot(dx, dy))
        ux, uy = dx / L, dy / L
        nx, ny = -uy, ux
        bm.faces.new([
            bm.verts.new((tx, ty, z)),
            bm.verts.new((tx - ux * hl + nx * hw, ty - uy * hl + ny * hw, z)),
            bm.verts.new((tx - ux * hl - nx * hw, ty - uy * hl - ny * hw, z)),
        ])

    hw = width * 0.5
    if kind == "straight":
        add_rect(-length * 0.5, -hw, length * 0.5 - 0.85, hw)
        add_head(length * 0.5, 0.0, 1.0, 0.0, hl=1.05, hw=0.52)
    elif kind == "split_left":
        # Tallo principal en +X
        add_rect(-length * 0.5, -hw, length * 0.5 - 0.85, hw)
        add_head(length * 0.5, 0.0, 1.0, 0.0, hl=1.00, hw=0.50)
        # Rama curva girando a +Y (izquierda respecto a +X)
        segs = 8
        r = 1.65
        cx, cy = -0.35, r
        rings = []
        for i in range(segs + 1):
            ang = -math.pi * 0.5 + (math.pi * 0.48) * (i / segs)
            px, py = cx + r * math.cos(ang), cy + r * math.sin(ang)
            nx, ny = math.cos(ang), math.sin(ang)
            rings.append((bm.verts.new((px - nx * hw, py - ny * hw, z)), bm.verts.new((px + nx * hw, py + ny * hw, z))))
        for i in range(segs):
            bm.faces.new([rings[i][0], rings[i][1], rings[i + 1][1], rings[i + 1][0]])
        add_head(cx + r * math.cos(-0.02), cy + r * math.sin(-0.02) + 0.85, 0.0, 1.0, hl=0.92, hw=0.46)
    else:  # curve_left_gentle (entra girando a izquierda)
        segs = 10
        r = 2.6
        cx, cy = -length * 0.30, r
        rings = []
        for i in range(segs + 1):
            ang = -math.pi * 0.5 + (math.pi * 0.36) * (i / segs)
            px, py = cx + r * math.cos(ang), cy + r * math.sin(ang)
            nx, ny = math.cos(ang), math.sin(ang)
            rings.append((bm.verts.new((px - nx * hw, py - ny * hw, z)), bm.verts.new((px + nx * hw, py + ny * hw, z))))
        for i in range(segs):
            bm.faces.new([rings[i][0], rings[i][1], rings[i + 1][1], rings[i + 1][0]])
        ang_end = -math.pi * 0.5 + math.pi * 0.36
        tx, ty = -math.sin(ang_end), math.cos(ang_end)
        ex, ey = cx + r * math.cos(ang_end), cy + r * math.sin(ang_end)
        add_head(ex + tx * 0.90, ey + ty * 0.90, tx, ty, hl=1.00, hw=0.48)

    bm.normal_update()
    me = __import__("bpy").data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    # UV planar sencillo
    uv_l = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv_l.data[li].uv = (co.x * 0.4 + 0.5, co.y * 0.4 + 0.5)
    me.update()
    return me


def corregir_flechas_estacionamiento(bpy: Any) -> dict[str, Any]:
    """
    Reubica y reorienta lógicamente las 3 señales sobre el asfalto:
      - `Asfalto_Flecha_Y_PrimerPlano`: en el carril principal de ingreso (-X, rumbo 190.22°
        siguiendo la avenida hacia la terminal), ANTES de la bifurcación de `Isla_Central_Brocal`,
        con rama recta (hacia drop-off) y rama izquierda (hacia `Barrera_Guardia`).
      - `Asfalto_Flecha_Y_Trasera`: giro lógico entrando al carril de la casilla/barrera
        hacia -Y (lejos del brocal amarillo!).
      - `Asfalto_Flecha_Izquierda`: centrada exactamente en el eje del paso bajo
        `Barrera_Guardia` (`X=2.85`, entre el poste naranja `X=0.34` y el mecanismo `X=5.45`),
        apuntando recto hacia -Y (perpendicular a la barrera!).
    """
    import bmesh
    from mathutils import Euler, Vector

    col_v = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno") or bpy.context.scene.collection
    mat_paint = bpy.data.materials.get("Pintura_Blanca_Vial") or bpy.data.materials.get("M3_Pintura_Blanca")

    # Obstáculos reales para comprobar que ninguna flecha monte brocal/isla/caseta/barrera
    obs = []
    for nm in (
        "Isla_Central_Brocal", "Isla_Central_Relleno",
        "Isla_PrimerPlano_Der_Brocal", "Isla_Lector_Izq_Brocal",
        "Guardia_Caseta_Brocal", "Bolardo_Central_01_Base",
        "Barrera_Guardia_Poste_Base", "Barrera_Guardia_Mecanismo_Blanco",
        "Barrera_Mecanismo_Blanco", "Barrera_Poste_Base",
    ):
        o = bpy.data.objects.get(nm)
        if o is not None and o.type == "MESH" and not o.hide_render:
            obs.append(o)

    def is_clear(cx: float, cy: float, r: float = 0.85) -> bool:
        for dx, dy in ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r), (r * 0.7, r * 0.7), (-r * 0.7, r * 0.7), (r * 0.7, -r * 0.7), (-r * 0.7, -r * 0.7)):
            hit, _ = _ray_hits_any(bpy, obs, cx + dx, cy + dy, z_top=3.0, z_min=-0.02)
            if hit:
                return False
        return True

    def find_clear(cx: float, cy: float, search_dirs: list[tuple[float, float]]) -> tuple[float, float]:
        if is_clear(cx, cy, 0.85):
            return cx, cy
        for step in (0.4, 0.8, 1.2, 1.6, 2.2, 2.8, 3.6):
            for dx, dy in search_dirs:
                tx, ty = cx + dx * step, cy + dy * step
                if is_clear(tx, ty, 0.85):
                    return tx, ty
        return cx, cy

    # 1. Calcular centro exacto del carril de Barrera_Guardia
    o_p = bpy.data.objects.get("Barrera_Guardia_Poste_Base")
    o_m = bpy.data.objects.get("Barrera_Guardia_Mecanismo_Blanco")
    if o_p is not None and o_m is not None:
        px = sum((o_p.matrix_world @ Vector(c)).x for c in o_p.bound_box) / 8.0
        mx = sum((o_m.matrix_world @ Vector(c)).x for c in o_m.bound_box) / 8.0
        py = sum((o_p.matrix_world @ Vector(c)).y for c in o_p.bound_box) / 8.0
        my = sum((o_m.matrix_world @ Vector(c)).y for c in o_m.bound_box) / 8.0
        lane_x = 0.5 * (px + mx)
        gate_y = 0.5 * (py + my)
        # Normal de la barrera (apuntando hacia adentro del estacionamiento / -Y)
        bx, by = mx - px, my - py
        bl = max(1e-6, math.hypot(bx, by))
        nx_in, ny_in = by / bl, -bx / bl
        if ny_in > 0:
            nx_in, ny_in = -nx_in, -ny_in
        ang_gate_in = math.atan2(ny_in, nx_in)
    else:
        lane_x, gate_y, nx_in, ny_in = 2.85, 7.00, 0.0, -1.0
        ang_gate_in = -math.pi * 0.5

    # Eje de la avenida principal de ingreso (pendiente +0.1802 => rumbo Oeste = 180 + 10.22 = 190.22°)
    ang_ave_in = math.radians(180.0 + 10.22)

    specs = [
        # (name, kind, target_xy, rot_z_rad, length, width, fallback_dirs)
        (
            "Asfalto_Flecha_Y_PrimerPlano",
            "split_left",
            (13.80, 22.80),  # En el carril de aproximación NE, ANTES del bolardo/isla
            ang_ave_in,
            4.20,
            0.30,
            [(1, 0), (0, 1), (1, 0.3), (-0.5, 1)],
        ),
        (
            "Asfalto_Flecha_Y_Trasera",
            "curve_left_gentle",
            (6.00, 15.80),   # En la zona abierta de giro hacia la barrera (despejada del brocal amarillo)
            math.radians(-140.0),
            3.30,
            0.26,
            [(1, 0), (0, -1), (0.7, -0.7), (0.7, 0.7)],
        ),
        (
            "Asfalto_Flecha_Izquierda",
            "straight",
            (lane_x - nx_in * 3.80, gate_y - ny_in * 3.80),  # 3.8 m antes de cruzar bajo Barrera_Guardia, 100% alineada!
            ang_gate_in,
            2.90,
            0.28,
            [(0, 1), (0.4, 1), (-0.4, 1), (0, -1)],
        ),
    ]

    placed = {}
    for nm, kind, (tx, ty), rz, ln, wd, fdirs in specs:
        old = bpy.data.objects.get(nm)
        old_col = old.users_collection[0] if (old is not None and old.users_collection) else col_v
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        cx, cy = find_clear(tx, ty, fdirs)
        me = _build_arrow_mesh(bmesh, nm, z=0.0, kind=kind, length=ln, width=wd)
        if mat_paint is not None:
            me.materials.append(mat_paint)
        o = bpy.data.objects.new(nm, me)
        o.location = Vector((cx, cy, -0.025))
        o.rotation_euler = Euler((0.0, 0.0, rz), "XYZ")
        old_col.objects.link(o)
        clr = is_clear(cx, cy, 0.80)
        placed[nm] = {"xy": [round(cx, 2), round(cy, 2)], "rot_deg": round(math.degrees(rz), 1), "clear": clr}
        print(f"[1B] {nm}: xy=({cx:.2f},{cy:.2f}) rot={math.degrees(rz):.1f}° clear={clr}", flush=True)
    return placed


# ==============================================================================
# 1C. TERRENO POLY HAVEN 2K EN MÓDULOS TÉCNICOS ESTE (REEMPLAZA ORTOFOTO BORROSA)
# ==============================================================================
def _build_east_tech_ground_mat(bpy: Any) -> Any:
    """Reutiliza el shader PBR 2K Poly Haven de tierra/grava/pasto ya empaquetado."""
    mat = bpy.data.materials.get("Mat_Suelo_Modulos_Tecnicos_Este_PH")
    if mat is None:
        mat = bpy.data.materials.new("Mat_Suelo_Modulos_Tecnicos_Este_PH")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1280, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (940, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.22
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1480, 0)

    def ph_layer(d_subs: list[str], r_subs: list[str], n_subs: list[str], scale: float, tint: tuple[float, float, float], y: float):
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-1160, y)
        mp.inputs["Scale"].default_value = (scale, scale, scale)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
        id_ = _find_packed_image(bpy, d_subs, "sRGB")
        ir_ = _find_packed_image(bpy, r_subs, "Non-Color")
        in_ = _find_packed_image(bpy, n_subs, "Non-Color")
        if id_ is not None:
            td = nt.nodes.new("ShaderNodeTexImage"); td.location = (-860, y + 60)
            td.image = id_; td.projection = "BOX"; td.projection_blend = 0.35
            nt.links.new(mp.outputs["Vector"], td.inputs["Vector"])
            _, tf, ta, tb, to_ = _mix_node(nt, "RGBA", "MULTIPLY", (-540, y + 60))
            tf.default_value = 0.60; tb.default_value = (*tint, 1.0)
            nt.links.new(td.outputs["Color"], ta)
        else:
            rgb = nt.nodes.new("ShaderNodeRGB"); rgb.location = (-540, y + 60)
            rgb.outputs["Color"].default_value = (*tint, 1.0)
            to_ = rgb.outputs["Color"]
        ro_ = None
        if ir_ is not None:
            tr = nt.nodes.new("ShaderNodeTexImage"); tr.location = (-860, y - 40)
            tr.image = ir_; tr.projection = "BOX"; tr.projection_blend = 0.35
            nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
            ro_ = tr.outputs["Color"]
        no_ = None
        if in_ is not None:
            tn = nt.nodes.new("ShaderNodeTexImage"); tn.location = (-860, y - 160)
            tn.image = in_; tn.projection = "BOX"; tn.projection_blend = 0.35
            nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
            no_ = tn.outputs["Color"]
        return to_, ro_, no_

    # Grava/tierra compacta clara junto a casetas + pasto seco/verde de sabana costera
    d1, r1, n1 = ph_layer(["gravelly_sand_diff", "rocky_trail_02_diff", "brown_mud_dry_diff"],
                          ["gravelly_sand_rough", "rocky_trail_02_rough"],
                          ["gravelly_sand_nor", "rocky_trail_02_nor", "brown_mud_dry_nor"],
                          0.32, (0.82, 0.72, 0.56), 260)
    d2, r2, n2 = ph_layer(["grass_dirt_grass_path_3_diff", "grass_ground_diff", "aerial_grass_rock_diff"],
                          ["grass_dirt_grass_path_3_rough", "grass_ground_rough"],
                          ["grass_dirt_grass_path_3_nor", "grass_ground_nor", "aerial_grass_rock_nor"],
                          0.28, (0.66, 0.68, 0.42), -120)
    d3, r3, n3 = ph_layer(["grass_ground_diff", "forest_ground_04_diff"],
                          ["grass_ground_rough", "forest_ground_04_rough"],
                          ["grass_ground_nor", "forest_ground_04_nor"],
                          0.30, (0.48, 0.60, 0.28), -480)

    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-560, 560)
    n_mac.inputs["Scale"].default_value = 0.085
    n_mac.inputs["Detail"].default_value = 8.0
    n_mac.inputs["Roughness"].default_value = 0.68
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    attr_gp = nt.nodes.new("ShaderNodeAttribute")
    attr_gp.attribute_name = "grass_mix"
    attr_gp.location = (-560, 720)
    attr_ea = nt.nodes.new("ShaderNodeAttribute")
    attr_ea.attribute_name = "edge_alpha"
    attr_ea.location = (600, -300)

    _, f1, a1, b1, c1 = _mix_node(nt, "RGBA", "MIX", (-140, 260))
    nt.links.new(attr_gp.outputs["Fac"], f1); nt.links.new(d1, a1); nt.links.new(d2, b1)

    mr_g = nt.nodes.new("ShaderNodeMapRange"); mr_g.clamp = True; mr_g.location = (-180, 560)
    mr_g.inputs["From Min"].default_value = 0.36; mr_g.inputs["From Max"].default_value = 0.68
    nt.links.new(n_mac.outputs["Fac"], mr_g.inputs["Value"])

    _, f2, a2, b2, c2 = _mix_node(nt, "RGBA", "MIX", (220, 260))
    nt.links.new(mr_g.outputs["Result"], f2); nt.links.new(c1, a2); nt.links.new(d3, b2)

    mr_v = nt.nodes.new("ShaderNodeMapRange"); mr_v.clamp = True; mr_v.location = (220, 520)
    mr_v.inputs["To Min"].default_value = 0.78; mr_v.inputs["To Max"].default_value = 1.15
    nt.links.new(n_mac.outputs["Fac"], mr_v.inputs["Value"])

    _, f3, a3, b3, c3 = _mix_node(nt, "RGBA", "MULTIPLY", (560, 260))
    f3.default_value = 0.75; nt.links.new(c2, a3); nt.links.new(mr_v.outputs["Result"], b3)
    nt.links.new(c3, bsdf.inputs["Base Color"])

    if r1 is not None:
        mr_r = nt.nodes.new("ShaderNodeMapRange"); mr_r.clamp = True; mr_r.location = (380, -80)
        mr_r.inputs["To Min"].default_value = 0.70; mr_r.inputs["To Max"].default_value = 0.94
        nt.links.new(r1, mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.86

    if n1 is not None:
        nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (380, -340)
        nm.inputs["Strength"].default_value = 1.45
        nt.links.new(n1, nm.inputs["Color"])
        bmp = nt.nodes.new("ShaderNodeBump"); bmp.location = (640, -340)
        bmp.inputs["Strength"].default_value = 0.45; bmp.inputs["Distance"].default_value = 0.08
        nt.links.new(n_mac.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(nm.outputs["Normal"], bmp.inputs["Normal"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        bmp = nt.nodes.new("ShaderNodeBump"); bmp.location = (640, -340)
        bmp.inputs["Strength"].default_value = 0.45; bmp.inputs["Distance"].default_value = 0.08
        nt.links.new(n_mac.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(attr_ea.outputs["Fac"], bsdf.inputs["Alpha"])
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat


def _create_gn_scatter(bpy: Any, pts_obj: Any, target_col: Any, smin: float, smax: float, seed: int, ng_name: str) -> None:
    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "INPUT")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "OUTPUT")

    n_in = ng.nodes.new("NodeGroupInput"); n_in.location = (-680, 0)
    n_out = ng.nodes.new("NodeGroupOutput"); n_out.location = (460, 0)
    n_rz = ng.nodes.new("FunctionNodeRandomValue"); n_rz.data_type = "FLOAT"; n_rz.location = (-440, -180)
    n_rz.inputs[2].default_value = 0.0; n_rz.inputs[3].default_value = math.tau; n_rz.inputs[8].default_value = seed
    n_comb = ng.nodes.new("ShaderNodeCombineXYZ"); n_comb.location = (-220, -180)
    ng.links.new(n_rz.outputs[1], n_comb.inputs["Z"])
    n_sc = ng.nodes.new("FunctionNodeRandomValue"); n_sc.data_type = "FLOAT"; n_sc.location = (-440, -380)
    n_sc.inputs[2].default_value = smin; n_sc.inputs[3].default_value = smax; n_sc.inputs[8].default_value = seed + 37
    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints"); n_iop.location = (180, 0)
    n_iop.inputs["Pick Instance"].default_value = True
    n_src = ng.nodes.new("GeometryNodeCollectionInfo"); n_src.location = (-220, 180)
    n_src.transform_space = "ORIGINAL"; n_src.inputs["Collection"].default_value = target_col
    n_src.inputs["Separate Children"].default_value = True; n_src.inputs["Reset Children"].default_value = True
    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])
    ng.links.new(n_src.outputs["Instances"], n_iop.inputs["Instance"])
    ng.links.new(n_comb.outputs["Vector"], n_iop.inputs["Rotation"])
    ng.links.new(n_sc.outputs[1], n_iop.inputs["Scale"])
    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])
    mod = pts_obj.modifiers.new(name=ng_name, type="NODES")
    mod.node_group = ng
    mod.show_viewport = False
    mod.show_render = True


def reconstruir_terreno_modulos_tecnicos_este(bpy: Any) -> dict[str, Any]:
    """
    Reemplaza la ortofoto borrosa en X[58..188], Y[24..102] rodeando
    `M4_Edif_H1_Caseta_Oeste`, `M4_Edif_H1_Modulo_Tecnico_1/2` y la curva de
    `M3_Av_Aeropuerto_Ramal_Terminal_NW` con terreno Poly Haven 2K y vegetación instanciada.
    """
    import bmesh
    from mathutils import Vector, noise

    col = _ensure_collection(bpy, "Realismo_Terreno_Modulos_Tecnicos_Este", clear_existing=True)
    bpy.context.view_layer.update()

    X0, X1 = 56.0, 186.0
    Y0, Y1 = 28.0, 102.0
    nx, ny = 86, 52

    # Obstáculos estrictos: ramal vial, asfalto, losas de subestación y hangares
    road_blockers = []
    bldg_blockers = []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render:
            continue
        nl = o.name.lower()
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        xs = [p.x for p in bb]; ys = [p.y for p in bb]
        if max(xs) < X0 - 4 or min(xs) > X1 + 4 or max(ys) < Y0 - 4 or min(ys) > Y1 + 4:
            continue
        if any(k in nl for k in ("ramal_terminal_nw", "ramal_oeste_retorno", "interseccion_termnw", "vialidad_acceso_terminal_asfalto", "svbc_anexo_acceso", "svbc_anexo_rampa", "svbc_anexo_plataforma")):
            road_blockers.append(o)
        elif any(k in nl for k in ("m4_edif_h1_caseta", "m4_edif_h1_modulo_tecnico", "hanagares_1", "galpon_orfa")):
            bldg_blockers.append(o)

    def blocked(x: float, y: float) -> bool:
        if _ray_hits_any(bpy, road_blockers, x, y, z_top=6.0, z_min=-0.20)[0]:
            return True
        if _ray_hits_any(bpy, bldg_blockers, x, y, z_top=12.0, z_min=-0.10)[0]:
            return True
        # No pisar demasiado el canal pantanoso ya esculpido (X<96, Y>88)
        if x < 92.0 and y > 88.0:
            return True
        return False

    open_g = [[0.0 if blocked(X0 + (X1 - X0) * (ix / nx), Y0 + (Y1 - Y0) * (iy / ny)) else 1.0
               for ix in range(nx + 1)] for iy in range(ny + 1)]
    # Erosionar 1 iteración suave para dejar borde limpio junto al asfalto
    sm = [r[:] for r in open_g]
    for _ in range(2):
        nxt = [r[:] for r in sm]
        for iy in range(1, ny):
            for ix in range(1, nx):
                if open_g[iy][ix] == 0.0:
                    nxt[iy][ix] = 0.0
                else:
                    nxt[iy][ix] = (
                        sm[iy][ix] * 2.0 + sm[iy - 1][ix] + sm[iy + 1][ix] + sm[iy][ix - 1] + sm[iy][ix + 1]
                    ) / 6.0
        sm = nxt

    bm = bmesh.new()
    grid = []
    ea_vals, gp_vals = [], []
    for iy in range(ny + 1):
        y = Y0 + (Y1 - Y0) * (iy / ny)
        row = []
        for ix in range(nx + 1):
            x = X0 + (X1 - X0) * (ix / nx)
            om = sm[iy][ix]
            ex = min(_smoothstep(X0, X0 + 5.0, x), _smoothstep(X1, X1 - 6.0, x))
            ey = min(_smoothstep(Y0, Y0 + 5.0, y), _smoothstep(Y1, Y1 - 5.0, y))
            n = noise.fractal(Vector((x * 0.11, y * 0.11, 3.7)), 1.0, 2.0, 3)
            # Micro-relieve natural por debajo del zocalo de los modulos y bajo el borde de asfalto (-0.014)
            zv = -0.095 + 0.045 * om + 0.022 * n * om
            if om < 0.15:
                zv = -0.14  # oculto limpiamente bajo la vía asfaltada
            row.append(bm.verts.new((x, y, zv)))
            ea_vals.append(ex * ey * _smoothstep(0.10, 0.80, om))
            # Parches mixtos de grava/tierra junto a casetas y pasto seco/verde hacia el este
            gp = max(0.0, min(1.0, 0.42 + 0.48 * n + 0.25 * _smoothstep(95.0, 145.0, x)))
            gp_vals.append(gp)
        grid.append(row)

    for iy in range(ny):
        for ix in range(nx):
            f = bm.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))
            f.smooth = True

    me = bpy.data.meshes.new("Terreno_Modulos_Tecnicos_Este_PH_Mesh")
    bm.to_mesh(me)
    bm.free()
    a_ea = me.attributes.new(name="edge_alpha", type="FLOAT", domain="POINT")
    a_ea.data.foreach_set("value", ea_vals)
    a_gp = me.attributes.new(name="grass_mix", type="FLOAT", domain="POINT")
    a_gp.data.foreach_set("value", gp_vals)
    me.materials.append(_build_east_tech_ground_mat(bpy))
    me.update()
    col.objects.link(bpy.data.objects.new("Terreno_Modulos_Tecnicos_Este_PH", me))

    # Dispersar grama 3D y arbustos instanciados (0 RAM extra!)
    rng = random.Random(20261226)
    def sample_pts(count: int, min_om: float = 0.72) -> list[tuple[float, float, float]]:
        pts = []
        tries = 0
        while len(pts) < count and tries < count * 12:
            tries += 1
            x = rng.uniform(X0 + 4.0, X1 - 6.0)
            y = rng.uniform(Y0 + 5.0, Y1 - 5.0)
            ix = max(0, min(nx, int(round((x - X0) / (X1 - X0) * nx))))
            iy = max(0, min(ny, int(round((y - Y0) / (Y1 - Y0) * ny))))
            om = sm[iy][ix]
            if om < min_om:
                continue
            n = noise.fractal(Vector((x * 0.11, y * 0.11, 3.7)), 1.0, 2.0, 3)
            z = -0.095 + 0.045 * om + 0.022 * n * om - 0.01
            pts.append((x, y, z))
        return pts

    veg_counts = {}
    c_carp = bpy.data.collections.get("_Tpl_PH_Carpet_PastoSeco") or bpy.data.collections.get("_Tpl_PH_Carpet_Pradera")
    if c_carp is not None:
        pts_c = sample_pts(2200, 0.72)
        mc = bpy.data.meshes.new("Veg_EsteTec_Carpet_Pts"); mc.from_pydata(pts_c, [], []); mc.update()
        oc = bpy.data.objects.new("Veg_EsteTec_Carpet", mc); col.objects.link(oc)
        _create_gn_scatter(bpy, oc, c_carp, 0.90, 1.55, 811, "GN_Veg_EsteTec_Carpet")
        veg_counts["carpet"] = len(pts_c)

    c_gr = bpy.data.collections.get("_Tpl_PH_Grama_Pradera") or bpy.data.collections.get("_Tpl_PH_Grama_Hero") or bpy.data.collections.get("_Tpl_M3_grass_bermuda")
    if c_gr is not None:
        pts_g = sample_pts(3200, 0.70)
        mg = bpy.data.meshes.new("Veg_EsteTec_Grama_Pts"); mg.from_pydata(pts_g, [], []); mg.update()
        og = bpy.data.objects.new("Veg_EsteTec_Grama", mg); col.objects.link(og)
        _create_gn_scatter(bpy, og, c_gr, 0.85, 1.80, 823, "GN_Veg_EsteTec_Grama")
        veg_counts["grama"] = len(pts_g)

    c_sh = bpy.data.collections.get("_Tpl_Marsh_Matorral_Denso") or bpy.data.collections.get("_Tpl_INTB_PH_Shrub_A")
    if c_sh is not None:
        pts_s = sample_pts(420, 0.82)
        ms = bpy.data.meshes.new("Veg_EsteTec_Shrubs_Pts"); ms.from_pydata(pts_s, [], []); ms.update()
        os_ = bpy.data.objects.new("Veg_EsteTec_Shrubs", ms); col.objects.link(os_)
        _create_gn_scatter(bpy, os_, c_sh, 0.65, 1.45, 829, "GN_Veg_EsteTec_Shrubs")
        veg_counts["shrubs"] = len(pts_s)

    print(f"[1C] Terreno_Modulos_Tecnicos_Este_PH OK | polys={len(me.polygons):,} | veg={veg_counts}", flush=True)
    return {"east_tech_polys": len(me.polygons), "veg": veg_counts}


def pulir_estacionamiento_derecho(bpy: Any) -> dict[str, Any]:
    """
    Reconstruye limpiamente `Estac_Rayado_Satelital_SVBC` (sin `X` cruzadas ni desborde de sedans 5.68m!)
    y `Estac_Topes_Satelital_SVBC` (concreto oscuro realista, no blanco brillante!), alinea 14/14
    vehículos `Estac_Vehiculo_16..29` con 0 jitter dentro de sus puestos reales, y añade difusor
    cálido luminoso a `Isla_Luminaria_Azul_1/2` (`07`).
    """
    import bmesh
    from mathutils import Euler, Matrix, Vector

    col = bpy.data.collections.get("Realismo_Estacionamiento_Satelital") or _ensure_collection(bpy, "Realismo_Estacionamiento_Satelital", clear_existing=False)
    for nm in ("Estac_Rayado_Satelital_SVBC", "Estac_Topes_Satelital_SVBC", "Isla_Luminaria_Azul_1_Cap", "Isla_Luminaria_Azul_2_Cap"):
        o = bpy.data.objects.get(nm)
        if o is not None:
            bpy.data.objects.remove(o, do_unlink=True)

    # Material concreto oscuro envejecido para topes de rueda (no parecen pintura blanca cruzada!)
    m_stop = bpy.data.materials.get("Mat_Tope_Rueda_Concreto_Oscuro") or bpy.data.materials.new("Mat_Tope_Rueda_Concreto_Oscuro")
    m_stop.use_nodes = True
    nt = m_stop.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.20, 0.19, 0.18, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.88
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Difusor calido superior en bolardos azules de isla en portada 07
    root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    m_cap = bpy.data.materials.get("Mat_Bolardo_Difusor_Calido") or bpy.data.materials.new("Mat_Bolardo_Difusor_Calido")
    m_cap.use_nodes = True
    ntc = m_cap.node_tree; bsdf_c = next((n for n in ntc.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf_c:
        bsdf_c.inputs["Base Color"].default_value = (1.0, 0.96, 0.86, 1.0)
        bsdf_c.inputs["Roughness"].default_value = 0.18
        ek = "Emission Color" if "Emission Color" in bsdf_c.inputs else "Emission"
        if ek in bsdf_c.inputs: bsdf_c.inputs[ek].default_value = (1.0, 0.92, 0.72, 1.0)
        if "Emission Strength" in bsdf_c.inputs: bsdf_c.inputs["Emission Strength"].default_value = 3.5
    if root is not None:
        for bnm in ("Isla_Luminaria_Azul_1", "Isla_Luminaria_Azul_2"):
            bo = bpy.data.objects.get(bnm)
            if bo is not None and bo.bound_box:
                ri = root.matrix_world.inverted()
                pts = [ri @ (bo.matrix_world @ Vector(c)) for c in bo.bound_box]
                cx = 0.5 * (min(p.x for p in pts) + max(p.x for p in pts))
                cy = 0.5 * (min(p.y for p in pts) + max(p.y for p in pts))
                zt = max(p.z for p in pts)
                bm_c = bmesh.new()
                bmesh.ops.create_cube(bm_c, size=1.0, matrix=Matrix.Translation((cx, cy, zt + 0.04)) @ Matrix.Diagonal((0.22, 0.22, 0.08, 1.0)))
                me_c = bpy.data.meshes.new(bnm + "_Cap_m"); bm_c.to_mesh(me_c); bm_c.free()
                me_c.materials.append(m_cap)
                oc = bpy.data.objects.new(bnm + "_Cap", me_c)
                oc.parent = root; oc.matrix_parent_inverse.identity()
                col.objects.link(oc)

    # Ejes exactos del lote publico (10.21°)
    LOT_ANG = math.radians(10.21)
    VX = (math.cos(LOT_ANG), math.sin(LOT_ANG))
    VY = (-math.sin(LOT_ANG), math.cos(LOT_ANG))
    inv_s2 = 1.0 / math.sqrt(2.0)
    VD = ((VX[0] + VY[0]) * inv_s2, (VX[1] + VY[1]) * inv_s2)
    Z0, Z1 = -0.035, -0.025
    LINE_W = 0.14

    def add_strip(bm, ax, ay, bx, by, w=LINE_W):
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        if L < 1e-4: return
        nx, ny = -dy / L * (w * 0.5), dx / L * (w * 0.5)
        pts = [(ax - nx, ay - ny, Z0), (ax + nx, ay + ny, Z0), (bx + nx, by + ny, Z0), (bx - nx, by - ny, Z0),
               (ax - nx, ay - ny, Z1), (ax + nx, ay + ny, Z1), (bx + nx, by + ny, Z1), (bx - nx, by - ny, Z1)]
        vs = [bm.verts.new(p) for p in pts]
        for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm.faces.new([vs[k] for k in f])

    def add_stop(bm, cx, cy, dx, dy, length=1.20, width=0.14, h=0.095):
        L = max(1e-6, math.hypot(dx, dy))
        tx, ty = dx / L, dy / L
        nx, ny = -ty, tx
        hl, hw_b, hw_t = length * 0.5, width * 0.5, width * 0.34
        z0, z1 = Z0, Z0 + h
        pts = [(cx - tx*hl - nx*hw_b, cy - ty*hl - ny*hw_b, z0), (cx + tx*hl - nx*hw_b, cy + ty*hl - ny*hw_b, z0),
               (cx + tx*hl + nx*hw_b, cy + ty*hl + ny*hw_b, z0), (cx - tx*hl + nx*hw_b, cy - ty*hl + ny*hw_b, z0),
               (cx - tx*hl*0.94 - nx*hw_t, cy - ty*hl*0.94 - ny*hw_t, z1), (cx + tx*hl*0.94 - nx*hw_t, cy + ty*hl*0.94 - ny*hw_t, z1),
               (cx + tx*hl*0.94 + nx*hw_t, cy + ty*hl*0.94 + ny*hw_t, z1), (cx - tx*hl*0.94 + nx*hw_t, cy - ty*hl*0.94 + ny*hw_t, z1)]
        vs = [bm.verts.new(p) for p in pts]
        for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm.faces.new([vs[k] for k in f])

    bm_p = bmesh.new(); bm_s = bmesh.new()
    bays: dict[str, list[tuple[float, float, float]]] = {}

    def build_single_90(key, start_xy, n_bays, pitch, depth, side_sign):
        sx, sy = start_xy
        ex, ey = sx - VY[0] * (n_bays * pitch), sy - VY[1] * (n_bays * pitch)
        add_strip(bm_p, sx, sy, ex, ey)
        bays[key] = []
        head = math.atan2(-VX[1] * side_sign, -VX[0] * side_sign) - math.pi * 0.5
        for k in range(n_bays + 1):
            px, py = sx - VY[0] * (k * pitch), sy - VY[1] * (k * pitch)
            add_strip(bm_p, px, py, px + VX[0] * depth * side_sign, py + VX[1] * depth * side_sign)
            if k < n_bays:
                mx = sx - VY[0] * ((k + 0.5) * pitch) + VX[0] * (depth * 0.60 * side_sign)
                my = sy - VY[1] * ((k + 0.5) * pitch) + VX[1] * (depth * 0.60 * side_sign)
                bays[key].append((mx, my, head))
                tx = sx - VY[0] * ((k + 0.5) * pitch) + VX[0] * (0.85 * side_sign)
                ty = sy - VY[1] * ((k + 0.5) * pitch) + VX[1] * (0.85 * side_sign)
                add_stop(bm_s, tx, ty, VY[0], VY[1], length=1.45)

    def build_double_45(key_w, key_e, top_xy, n_bays, pitch=3.95, perp_depth=5.40):
        sx, sy = top_xy
        ex, ey = sx - VY[0] * (n_bays * pitch), sy - VY[1] * (n_bays * pitch)
        add_strip(bm_p, sx, sy, ex, ey, w=0.16)
        diag_len = perp_depth * math.sqrt(2.0)  # 7.64m holgados para sedans de 5.68m sin tocar espina!
        bays[key_w] = []; bays[key_e] = []
        head_w = math.atan2(VD[1], VD[0]) - math.pi * 0.5
        head_e = math.atan2(-VD[1], -VD[0]) - math.pi * 0.5
        perp_vd = (-VD[1], VD[0])
        car_off = 4.35  # 4.35 * sin(45°) = 3.08m perp a la espina (> 2.82m max de sedán 5.68m!)
        for k in range(n_bays + 1):
            px, py = sx - VY[0] * (k * pitch), sy - VY[1] * (k * pitch)
            add_strip(bm_p, px, py, px - VD[0] * diag_len, py - VD[1] * diag_len)
            add_strip(bm_p, px, py, px + VD[0] * diag_len, py + VD[1] * diag_len)
            if k < n_bays:
                cpx, cpy = sx - VY[0] * ((k + 0.5) * pitch), sy - VY[1] * ((k + 0.5) * pitch)
                bays[key_w].append((cpx - VD[0] * car_off, cpy - VD[1] * car_off, head_w))
                bays[key_e].append((cpx + VD[0] * car_off, cpy + VD[1] * car_off, head_e))
                add_stop(bm_s, cpx - VD[0] * 1.40, cpy - VD[1] * 1.40, perp_vd[0], perp_vd[1], length=1.20)
                add_stop(bm_s, cpx + VD[0] * 1.40, cpy + VD[1] * 1.40, perp_vd[0], perp_vd[1], length=1.20)

    # Ancho perpendicular de puesto diagonal = 3.95 * sin(45°) = 2.79m, largo diagonal 7.64m (0 invasión de espina!)
    build_single_90("NO1", (-14.62, -19.80), n_bays=18, pitch=2.68, depth=5.20, side_sign=+1.0)
    build_double_45("NO2W", "NO2E", (-2.25, -20.20), n_bays=10, pitch=3.95, perp_depth=5.40)
    build_single_90("SO1_N", (14.55, 2.20), n_bays=11, pitch=2.72, depth=5.20, side_sign=+1.0)
    build_single_90("SO1_S", (20.95, -34.00), n_bays=10, pitch=2.72, depth=5.20, side_sign=+1.0)
    build_double_45("SO2W", "SO2E", (30.85, 3.60), n_bays=16, pitch=3.95, perp_depth=5.40)
    build_double_45("SO3W", "SO3E", (46.10, 6.35), n_bays=16, pitch=3.95, perp_depth=5.40)
    build_single_90("SO4", (60.05, 10.60), n_bays=23, pitch=2.75, depth=5.20, side_sign=+1.0)
    build_single_90("SO5", (89.10, 15.20), n_bays=13, pitch=2.70, depth=5.25, side_sign=-1.0)

    bm_p.normal_update(); me_p = bpy.data.meshes.new("Estac_Rayado_Satelital_SVBC_Mesh"); bm_p.to_mesh(me_p); bm_p.free()
    o_p = bpy.data.objects.new("Estac_Rayado_Satelital_SVBC", me_p)
    mat_paint = bpy.data.materials.get("Pintura_Blanca_Vial")
    if mat_paint: o_p.data.materials.append(mat_paint)
    col.objects.link(o_p)

    bm_s.normal_update(); me_s = bpy.data.meshes.new("Estac_Topes_Satelital_SVBC_Mesh"); bm_s.to_mesh(me_s); bm_s.free()
    o_s = bpy.data.objects.new("Estac_Topes_Satelital_SVBC", me_s)
    o_s.data.materials.append(m_stop)
    col.objects.link(o_s)

    # Detectar eje longitudinal real de cada plantilla vehicular (yaw_offset=0 si dy>=dx)
    tpl_yaw_off: dict[str, float] = {}
    for cn in ("_Tpl_M3_suv_blanco", "_Tpl_sedan_plata"):
        tc = bpy.data.collections.get(cn)
        if tc is None: continue
        pts = [o.matrix_world @ Vector(k) for o in tc.objects if o.type == "MESH" and o.bound_box for k in o.bound_box]
        if pts:
            dx = max(p.x for p in pts) - min(p.x for p in pts)
            dy = max(p.y for p in pts) - min(p.y for p in pts)
            tpl_yaw_off[cn] = 0.0 if dy >= dx else math.pi * 0.5

    def place_car(obj, x, y, z, hd):
        sc = obj.matrix_world.to_scale()
        mw = Matrix.Translation(Vector((x, y, z))) @ Euler((0.0, 0.0, hd), "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((sc.x, sc.y, sc.z, 1.0))
        if obj.parent is not None:
            loc, rot, scl = (obj.parent.matrix_world.inverted() @ mw).decompose()
            obj.location, obj.rotation_euler, obj.scale = loc, rot.to_euler("XYZ"), scl
        else:
            obj.location, obj.rotation_euler = Vector((x, y, z)), Euler((0.0, 0.0, hd), "XYZ")

    car_assignments = [
        ("Estac_Vehiculo_16_SUV_GrisOscuro",   "NO1",   14, 0.0),
        ("Estac_Vehiculo_17_SUV_Blanco",       "NO1",   10, 0.0),
        ("Estac_Vehiculo_18_SUV_AzulMarino",   "NO1",    5, math.pi),
        ("Estac_Vehiculo_19_Sedan_Plata",      "NO2W",   4, 0.0),
        ("Estac_Vehiculo_20_Sedan_Negro",      "NO2E",   3, 0.0),
        ("Estac_Vehiculo_21_Sedan_RojoVino",   "SO1_S",  5, 0.0),
        ("Estac_Vehiculo_22_SUV_Blanco",       "SO1_N",  8, 0.0),
        ("Estac_Vehiculo_23_SUV_GrisOscuro",   "SO1_N",  4, math.pi),
        ("Estac_Vehiculo_24_SUV_AzulMarino",   "SO2W",   8, 0.0),
        ("Estac_Vehiculo_25_Sedan_Plata",      "SO2E",   5, 0.0),
        ("Estac_Vehiculo_26_Sedan_Negro",      "SO3W",   9, 0.0),
        ("Estac_Vehiculo_27_Sedan_RojoVino",   "SO5",    4, 0.0),
        ("Estac_Vehiculo_28_SUV_Blanco",       "SO5",    3, 0.0),
        ("Estac_Vehiculo_29_SUV_AzulMarino",   "SO5",    2, 0.0),
    ]
    cars_fixed = 0
    for cname, grp, bidx, flip in car_assignments:
        o = bpy.data.objects.get(cname)
        if o is None or grp not in bays or bidx >= len(bays[grp]):
            continue
        bx, by, bhd = bays[grp][bidx]
        yoff = tpl_yaw_off.get(o.instance_collection.name if o.instance_collection else "", 0.0)
        place_car(o, bx, by, o.matrix_world.translation.z, bhd + flip + yoff)
        cars_fixed += 1

    print(f"[estac_polish] OK | cars_fixed={cars_fixed}/14 | tpl_yaw_off={tpl_yaw_off} | bays={sum(len(v) for v in bays.values())}", flush=True)
    return {"cars_fixed": cars_fixed, "total_bays": sum(len(v) for v in bays.values()), "tpl_yaw_off": tpl_yaw_off}


def aplicar_correcciones_aerea_06(bpy: Any) -> dict[str, Any]:
    res = {}
    res["1A"] = corregir_parche_gris_nw_hangares(bpy)
    res["1B"] = corregir_flechas_estacionamiento(bpy)
    res["1C"] = reconstruir_terreno_modulos_tecnicos_este(bpy)
    res["1D_estac"] = pulir_estacionamiento_derecho(bpy)
    bpy.context.view_layer.update()
    return res


if __name__ == "__main__":
    import bpy as _bpy
    aplicar_correcciones_aerea_06(_bpy)
