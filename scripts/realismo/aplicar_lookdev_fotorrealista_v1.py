"""
scripts/realismo/aplicar_lookdev_fotorrealista_v1.py

Pase global no destructivo e idempotente de Lookdev Fotorrealista (Niveles 1–4):

  NIVEL 1 — Compositor limpio y óptica fina:
    - Sustituye el corte duro `Mist < 0.995` (que producía halos dentados en antenas
      y palmas) por una rampa suave `SMOOTHSTEP` (`0.92 -> 0.999` invertido).
    - Baja `Lens Distortion -> Dispersion` de `0.0018` a `0.0005` para nitidez en
      letreros y aristas arquitectónicas.
    - Añade viñeteado óptico sutil (`3.5%`) para eliminar el acabado sintético.

  NIVEL 2 — Cielo coherente e iluminación interior:
    - Corrige la bifurcación `Is Camera Ray` del World para que `Is Glossy Ray`
      también refleje el mismo cielo azul caribeño + nubes que ve la cámara
      (`MAXIMUM(Is Camera Ray, Is Glossy Ray)`), manteniendo GI física del HDRI.
    - Desactiva `visible_glossy` en las luminarias de techo/consola de TWR
      (`M2_Luz_Techo_*`, `M2_Luz_Consola_*`) eliminando los rectángulos blancos
      duros reflejados en el cristal inclinado de la torre.
    - Añade `Light Portals` (`is_portal=True`) en ventanales clave de PB, PA y
      Comedor para reducir ruido interior sin aumentar muestras.

  NIVEL 3 — Materiales PBR, desgaste y micro-biseles ("matar el efecto maqueta"):
    - Inyecta `ShaderNodeBevel` (Radius 0.014–0.022 m, Samples=4) + `AmbientOcclusion`
      (Distance 0.9–1.6 m, Samples=8) + escurrimientos/suciedad vertical en Z +
      variación orgánica de `Roughness` en toda la arquitectura exterior (fachada
      azul, azoteas rojas/bitumen, brocales amarillos, banquetas azules, columnas,
      aceras, hangares y edificios).
    - Desatura sutilmente los tonos tropicales quemados por el sol (rojo azotea,
      azul aviación, amarillo brocal, banqueta azul) y añade desgaste polvoriento
      (`~18%`) en la pintura vial blanca/amarilla.
    - Palmas Bismarckia: translucidez solar (`Translucent BSDF` + `Subsurface`),
      brillo ceroso variado (`Roughness 0.34–0.64`) y variación orgánica por palma
      (`Object Info -> Random`).
    - Vidrios exteriores y TWR: Fresnel físico (`IOR=1.52`), `Roughness=0.032` y
      leve ondulación de cristal float (`Noise Scale=0.65 -> Bump=0.005`).
    - Edificios blancos de contexto (`Horizonte_Silueta_Urbana`, `Mat_M4_Edif_*`):
      shader procedural de fachadas con franjas de pisos, ventanas oscuras
      reflectantes, juntas de paneles y suciedad bajo aleros.

Compatible estrictamente con Blender 3.6.23 LTS y Blender 4.5.9 LTS (todos los
nodos inyectados llevan prefijo `IUAC_LD_` para re-ejecución 100% limpia).
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")


def _mix_node(nt: Any, data_type: str, blend_type: str = "MIX", loc: tuple[float, float] = (0, 0), name: str = "IUAC_LD_Mix"):
    if data_type == "RGBA":
        try:
            n = nt.nodes.new("ShaderNodeMix")
            n.data_type = "RGBA"
            n.blend_type = blend_type
            n.name = name
            n.location = loc
            return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
        except Exception:
            n = nt.nodes.new("ShaderNodeMixRGB")
            n.blend_type = blend_type
            n.name = name
            n.location = loc
            return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "FLOAT"
    n.name = name
    n.location = loc
    return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]


def _cleanup_ld_nodes(nt: Any) -> None:
    """Elimina cualquier nodo previo IUAC_LD_ restaurando conexiones si existían en un paso previo."""
    # Para máxima limpieza e idempotencia: reconectar puente antes de borrar si aplica
    for n in list(nt.nodes):
        if n.name.startswith("IUAC_LD_"):
            nt.nodes.remove(n)


# ==============================================================================
# NIVEL 1 + 4: COMPOSITOR (Mist Smoothstep, Baja Dispersión, Viñeteado Sutil)
# ==============================================================================
def upgrade_compositor(bpy: Any) -> dict[str, Any]:
    scene = bpy.context.scene
    scene.use_nodes = True
    nt = scene.node_tree
    if nt is None:
        return {"ok": False}

    # Limpiar nodos propios previos restaurando cualquier puente hacia Composite
    comp = next((n for n in nt.nodes if n.type == "COMPOSITE"), None)
    saved_src_img = None
    vig_prev = nt.nodes.get("IUAC_LD_VigMix")
    if vig_prev is not None and vig_prev.inputs[1].is_linked:
        saved_src_img = vig_prev.inputs[1].links[0].from_socket
    for n in list(nt.nodes):
        if n.name.startswith("IUAC_LD_"):
            nt.nodes.remove(n)

    # 1. Reemplazar el corte duro `Mist < 0.995` (o reconectar Math.002 -> Mix.Fac) con Smoothstep suave (0.92 -> 0.999)
    mist_fixed = False
    rl = next((n for n in nt.nodes if n.type == "R_LAYERS"), None)
    mist_sock = rl.outputs.get("Mist") if rl is not None else None
    mix_haze = next((n for n in nt.nodes if n.type == "MIX_RGB" and n.inputs["Fac"].is_linked), None)
    mul_haze = mix_haze.inputs["Fac"].links[0].from_node if (mix_haze is not None and mix_haze.inputs["Fac"].links[0].from_node.type == "MATH") else None

    for n in list(nt.nodes):
        if n.type == "MATH" and getattr(n, "operation", "") == "LESS_THAN":
            in0 = n.inputs[0]
            if in0.is_linked and in0.links[0].from_socket.name == "Mist":
                nt.nodes.remove(n)
                break

    if mist_sock is not None and mul_haze is not None:
        mx_x, mx_y = mul_haze.location.x, mul_haze.location.y
        mr = nt.nodes.new("CompositorNodeMapRange")
        mr.name = "IUAC_LD_MistSmooth"
        mr.location = (mx_x - 360, mx_y - 140)
        mr.use_clamp = True
        mr.inputs["From Min"].default_value = 0.92
        mr.inputs["From Max"].default_value = 0.999
        mr.inputs["To Min"].default_value = 1.0
        mr.inputs["To Max"].default_value = 0.0
        nt.links.new(mist_sock, mr.inputs["Value"])

        pw = nt.nodes.new("CompositorNodeMath")
        pw.name = "IUAC_LD_MistCurve"
        pw.operation = "POWER"
        pw.use_clamp = True
        pw.location = (mx_x - 180, mx_y - 140)
        pw.inputs[1].default_value = 1.65
        nt.links.new(mr.outputs["Value"], pw.inputs[0])
        nt.links.new(pw.outputs["Value"], mul_haze.inputs[1])
        mist_fixed = True

    # 2. Bajar aberración cromática Lens Distortion -> Dispersion a 0.0005
    disp_val = None
    ld_node = next((n for n in nt.nodes if n.type == "LENSDIST"), None)
    if ld_node is not None:
        d_in = ld_node.inputs.get("Dispersion")
        if d_in is not None:
            d_in.default_value = 0.0005
            disp_val = 0.0005
        dt_in = ld_node.inputs.get("Distort") or ld_node.inputs.get("Distortion")
        if dt_in is not None:
            dt_in.default_value = 0.0

    # 3. Viñeteado óptico sutil (3.5%) justo antes del nodo Composite (auto-recupera conexión si estaba suelta!)
    vig_added = False
    if comp is not None:
        src_img = None
        if comp.inputs["Image"].is_linked:
            src_img = comp.inputs["Image"].links[0].from_socket
        elif saved_src_img is not None:
            src_img = saved_src_img
        elif ld_node is not None:
            src_img = ld_node.outputs["Image"]
        else:
            cb = next((n for n in nt.nodes if n.type == "COLORBALANCE"), None)
            gl = next((n for n in nt.nodes if n.type == "GLARE"), None)
            if cb is not None:
                src_img = cb.outputs["Image"]
            elif gl is not None:
                src_img = gl.outputs["Image"]
            elif rl is not None:
                src_img = rl.outputs["Image"]

        if src_img is not None:
            cx, cy = comp.location.x, comp.location.y

            em = nt.nodes.new("CompositorNodeEllipseMask")
            em.name = "IUAC_LD_VigMask"
            em.location = (cx - 420, cy - 260)
            em.width = 0.94
            em.height = 0.94

            bl = nt.nodes.new("CompositorNodeBlur")
            bl.name = "IUAC_LD_VigBlur"
            bl.location = (cx - 240, cy - 260)
            bl.filter_type = "FAST_GAUSS"
            bl.use_relative = True
            bl.factor_x = 32.0
            bl.factor_y = 32.0
            nt.links.new(em.outputs["Mask"], bl.inputs["Image"])

            mx = nt.nodes.new("CompositorNodeMixRGB")
            mx.name = "IUAC_LD_VigMix"
            mx.blend_type = "MULTIPLY"
            mx.location = (cx - 60, cy)
            mx.inputs["Fac"].default_value = 0.04
            nt.links.new(src_img, mx.inputs[1])
            nt.links.new(bl.outputs["Image"], mx.inputs[2])

            comp.location = (cx + 160, cy)
            nt.links.new(mx.outputs["Image"], comp.inputs["Image"])
            vig_added = True
        assert comp.inputs["Image"].is_linked, "ERROR: Composite.Image quedo desconectado!"

    print(f"[lookdev] Compositor OK | mist_smooth={mist_fixed} | dispersion={disp_val} | vignette={vig_added}", flush=True)
    return {"mist_smooth": mist_fixed, "dispersion": disp_val, "vignette": vig_added}


# ==============================================================================
# NIVEL 2: CIELO COHERENTE (Camera + Glossy) E ILUMINACIÓN INTERIOR (TWR/Portals)
# ==============================================================================
def upgrade_world_and_lighting(bpy: Any) -> dict[str, Any]:
    from mathutils import Euler, Vector

    sc = bpy.context.scene
    world_fixed = False
    if sc.world and sc.world.use_nodes:
        nt = sc.world.node_tree
        lp = next((n for n in nt.nodes if n.type == "LIGHT_PATH"), None)
        ms = next((n for n in nt.nodes if n.type == "MIX_SHADER"), None)
        if lp is not None and ms is not None:
            for n in list(nt.nodes):
                if n.name.startswith("IUAC_LD_"):
                    nt.nodes.remove(n)
            # Hacer que Glossy Rays reflejen el MISMO cielo caribeño que ve la cámara (no el HDRI sin gradiente)
            mmax = nt.nodes.new("ShaderNodeMath")
            mmax.name = "IUAC_LD_CamOrGlossy"
            mmax.operation = "MAXIMUM"
            mmax.use_clamp = True
            mmax.location = (lp.location.x + 180, lp.location.y)
            nt.links.new(lp.outputs["Is Camera Ray"], mmax.inputs[0])
            nt.links.new(lp.outputs["Is Glossy Ray"], mmax.inputs[1])
            nt.links.new(mmax.outputs["Value"], ms.inputs["Fac"])
            world_fixed = True
        # Alinear rotación del HDRI con el nuevo sol a 3/4 lateral de la fachada BAER
        mp_w = next((n for n in nt.nodes if n.type == "MAPPING"), None)
        if mp_w is not None:
            mp_w.inputs["Rotation"].default_value = (0.0, 0.0, 3.927)

    # Orientar Sol_SVBC_Barcelona en 3/4 lateral-frontal respecto a la fachada principal BAER
    # (elevación 28° -> rot_x=62°, sol en SE -> luz hacia NO rot_z=+38°, nunca a contraluz de la portada)
    sun = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun is not None and sun.type == "LIGHT":
        sun.rotation_euler = Euler((math.radians(62.0), 0.0, math.radians(38.0)), "XYZ")
        sun.data.energy = 5.4
        sun.data.angle = math.radians(0.65)
        sun.data.color = (1.0, 0.965, 0.905)

    # Desactivar reflejos especulares duros en luminarias de techo/consola TWR para no ensuciar el vidrio inclinado
    twr_fixed = 0
    for o in bpy.data.objects:
        if o.type == "LIGHT" and any(k in o.name for k in ("M2_Luz_Techo", "M2_Luz_Consola")):
            if hasattr(o, "visible_glossy"):
                o.visible_glossy = False
            if hasattr(o, "visible_transmission"):
                o.visible_transmission = False
            twr_fixed += 1

    # Bajar levemente la luz general de techo APP si estuviera encendida, dejando que dominen consolas/tareas
    app_tuned = 0
    for o in bpy.data.objects:
        if o.type == "LIGHT" and "APP" in o.name and "Tarea" not in o.name:
            if o.data.energy > 12.0:
                o.data.energy *= 0.40
                app_tuned += 1

    # Añadir Light Portals físicos (is_portal=True) en ventanas principales de PB/PA/Comedor
    col_p = bpy.data.collections.get("Realismo_Light_Portals")
    if col_p is not None:
        for o in list(col_p.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col_p = bpy.data.collections.new("Realismo_Light_Portals")
        sc.collection.children.link(col_p)

    # Portales en ventanal semicircular fachada (PB/PA) y ventanal frontal este
    portal_specs = [
        ("Portal_PB_Acceso_Este", (-43.8, 12.5, 2.2), (90.0, 0.0, -79.8), 6.0, 2.8),
        ("Portal_PA_Mirador_Este", (-44.2, 13.5, 6.2), (90.0, 0.0, -79.8), 5.5, 2.6),
        ("Portal_PB_Ventanal_Norte", (-52.0, 32.0, 2.2), (90.0, 0.0, -79.8), 10.0, 2.6),
    ]
    portals_ok = 0
    for pname, loc, rot_deg, sx, sy in portal_specs:
        ld = bpy.data.lights.new(pname, type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        if hasattr(ld, "is_portal"):
            ld.is_portal = True
        lo = bpy.data.objects.new(pname, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
        col_p.objects.link(lo)
        portals_ok += 1

    print(f"[lookdev] World/Lighting OK | sky_glossy_coherent={world_fixed} | twr_lights={twr_fixed} | portals={portals_ok}", flush=True)
    return {"sky_coherent": world_fixed, "twr_lights": twr_fixed, "portals": portals_ok}


# ==============================================================================
# NIVEL 3A: DESGASTE + MICRO-BISEL + AO + RUGOSIDAD ORGÁNICA EN ARQUITECTURA
# ==============================================================================
def _inject_arch_lookdev(
    mat: Any,
    bevel_radius: float = 0.016,
    ao_dist: float = 1.25,
    ao_strength: float = 0.24,
    sat_mult: float = 1.0,
    val_mult: float = 1.0,
    rough_min: float = 0.45,
    rough_max: float = 0.80,
    streak_strength: float = 0.12,
    dust_wear: float = 0.0,
) -> bool:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return False
    # Evitar doble inyección si ya tiene nodos IUAC_LD_
    if any(n.name.startswith("IUAC_LD_") for n in nt.nodes):
        return False

    bx, by = bsdf.location.x, bsdf.location.y

    # Geometría World-Space compartida
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_LD_Geom"
    geom.location = (bx - 1080, by - 220)

    # 1. BASE COLOR: capturar entrada existente (link o valor) -> HSV desaturación -> AO -> escurrimiento vertical Z
    bc_in = bsdf.inputs["Base Color"]
    bc_src = bc_in.links[0].from_socket if bc_in.is_linked else None
    bc_val = tuple(bc_in.default_value)

    cur_color_sock = bc_src
    if abs(sat_mult - 1.0) > 1e-3 or abs(val_mult - 1.0) > 1e-3:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "IUAC_LD_HSV"
        hsv.location = (bx - 620, by + 320)
        hsv.inputs["Saturation"].default_value = sat_mult
        hsv.inputs["Value"].default_value = val_mult
        if cur_color_sock is not None:
            nt.links.new(cur_color_sock, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = bc_val
        cur_color_sock = hsv.outputs["Color"]

    # Ambient Occlusion en esquinas y encuentros con el suelo
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.name = "IUAC_LD_AO"
    ao.samples = 8
    ao.location = (bx - 620, by + 120)
    ao.inputs["Distance"].default_value = ao_dist

    # Escurrimientos verticales / polvo macro (Noise estirado en Z)
    mp_st = nt.nodes.new("ShaderNodeMapping")
    mp_st.name = "IUAC_LD_StreakMap"
    mp_st.location = (bx - 880, by - 40)
    mp_st.inputs["Scale"].default_value = (0.55, 0.55, 0.14)
    nt.links.new(geom.outputs["Position"], mp_st.inputs["Vector"])

    n_st = nt.nodes.new("ShaderNodeTexNoise")
    n_st.name = "IUAC_LD_StreakNoise"
    n_st.location = (bx - 660, by - 40)
    n_st.inputs["Scale"].default_value = 1.8
    n_st.inputs["Detail"].default_value = 7.0
    n_st.inputs["Roughness"].default_value = 0.65
    nt.links.new(mp_st.outputs["Vector"], n_st.inputs["Vector"])

    mr_st = nt.nodes.new("ShaderNodeMapRange")
    mr_st.name = "IUAC_LD_StreakRange"
    mr_st.clamp = True
    mr_st.location = (bx - 460, by - 40)
    mr_st.inputs["To Min"].default_value = max(0.65, 1.0 - streak_strength * 1.6)
    mr_st.inputs["To Max"].default_value = min(1.08, 1.0 + streak_strength * 0.4)
    nt.links.new(n_st.outputs["Fac"], mr_st.inputs["Value"])

    # Multiplicar AO sobre Base Color
    _, ao_f, ao_c1, ao_c2, ao_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 340, by + 260), "IUAC_LD_AOMul")
    ao_f.default_value = ao_strength
    if cur_color_sock is not None:
        nt.links.new(cur_color_sock, ao_c1)
    else:
        ao_c1.default_value = bc_val
    nt.links.new(ao.outputs["Color"], ao_c2)
    cur_color_sock = ao_out

    # Multiplicar variación/escurrimiento vertical
    if streak_strength > 1e-3:
        _, st_f, st_c1, st_c2, st_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 160, by + 240), "IUAC_LD_StreakMul")
        st_f.default_value = 0.72
        nt.links.new(cur_color_sock, st_c1)
        nt.links.new(mr_st.outputs["Result"], st_c2)
        cur_color_sock = st_out

    # Desgaste polvoriento en pintura vial y brocales (mezcla con tono asfalto/polvo 15-22%)
    if dust_wear > 1e-3:
        n_dw = nt.nodes.new("ShaderNodeTexNoise")
        n_dw.name = "IUAC_LD_DustNoise"
        n_dw.location = (bx - 660, by + 480)
        n_dw.inputs["Scale"].default_value = 2.6
        n_dw.inputs["Detail"].default_value = 9.0
        n_dw.inputs["Roughness"].default_value = 0.72
        nt.links.new(geom.outputs["Position"], n_dw.inputs["Vector"])

        mr_dw = nt.nodes.new("ShaderNodeMapRange")
        mr_dw.name = "IUAC_LD_DustRange"
        mr_dw.clamp = True
        mr_dw.location = (bx - 440, by + 480)
        mr_dw.inputs["From Min"].default_value = 0.42
        mr_dw.inputs["From Max"].default_value = 0.76
        mr_dw.inputs["To Min"].default_value = 0.0
        mr_dw.inputs["To Max"].default_value = dust_wear
        nt.links.new(n_dw.outputs["Fac"], mr_dw.inputs["Value"])

        _, dw_f, dw_c1, dw_c2, dw_out = _mix_node(nt, "RGBA", "MIX", (bx - 40, by + 340), "IUAC_LD_DustMix")
        dw_c2.default_value = (0.14, 0.14, 0.135, 1.0)
        nt.links.new(mr_dw.outputs["Result"], dw_f)
        nt.links.new(cur_color_sock, dw_c1)
        cur_color_sock = dw_out

    nt.links.new(cur_color_sock, bc_in)

    # 2. ROUGHNESS ORGÁNICA (nunca fija plana + más mate en rincones AO)
    rg_in = bsdf.inputs["Roughness"]
    mr_rg = nt.nodes.new("ShaderNodeMapRange")
    mr_rg.name = "IUAC_LD_RoughVar"
    mr_rg.clamp = True
    mr_rg.location = (bx - 340, by - 120)
    mr_rg.inputs["To Min"].default_value = rough_min
    mr_rg.inputs["To Max"].default_value = rough_max
    nt.links.new(n_st.outputs["Fac"], mr_rg.inputs["Value"])

    if rg_in.is_linked:
        orig_rg = rg_in.links[0].from_socket
        _, rf, r1, r2, r_out = _mix_node(nt, "FLOAT", "MIX", (bx - 140, by - 120), "IUAC_LD_RoughBlend")
        rf.default_value = 0.35
        nt.links.new(orig_rg, r1)
        nt.links.new(mr_rg.outputs["Result"], r2)
        nt.links.new(r_out, rg_in)
    else:
        nt.links.new(mr_rg.outputs["Result"], rg_in)

    # 3. MICRO-BISEL (`ShaderNodeBevel`) en Normal (compatible con Normal existente vía Vector Mix/Bump!)
    if bevel_radius > 1e-4:
        nm_in = bsdf.inputs["Normal"]
        bev = nt.nodes.new("ShaderNodeBevel")
        bev.name = "IUAC_LD_Bevel"
        bev.samples = 4
        bev.location = (bx - 220, by - 360)
        bev.inputs["Radius"].default_value = bevel_radius
        if nm_in.is_linked:
            orig_nm = nm_in.links[0].from_socket
            nt.links.new(orig_nm, bev.inputs["Normal"])
        nt.links.new(bev.outputs["Normal"], nm_in)

    return True


def upgrade_architecture_materials(bpy: Any) -> int:
    # Perfiles específicos de lookdev tropical realista por material clave
    specs = {
        "Pared_Estuco_Azul_Aviacion":        dict(bevel_radius=0.018, ao_dist=1.4, ao_strength=0.26, sat_mult=0.84, val_mult=0.88, rough_min=0.52, rough_max=0.78, streak_strength=0.14),
        "Membrana_Azotea_Bitumen_PBR":       dict(bevel_radius=0.014, ao_dist=1.4, ao_strength=0.25, sat_mult=0.92, val_mult=0.94, rough_min=0.56, rough_max=0.88, streak_strength=0.15),
        "Amarillo_Brocal_Vial":              dict(bevel_radius=0.020, ao_dist=0.9, ao_strength=0.30, sat_mult=0.80, val_mult=0.86, rough_min=0.62, rough_max=0.88, streak_strength=0.14, dust_wear=0.22),
        "Comedor_Pintura_Amarillo_Vial":     dict(bevel_radius=0.018, ao_dist=0.9, ao_strength=0.28, sat_mult=0.80, val_mult=0.86, rough_min=0.62, rough_max=0.88, streak_strength=0.12, dust_wear=0.20),
        "Mat_Banqueta_Cemento_Azul_BAER":    dict(bevel_radius=0.016, ao_dist=0.8, ao_strength=0.26, sat_mult=0.80, val_mult=0.84, rough_min=0.58, rough_max=0.84, streak_strength=0.14, dust_wear=0.14),
        "Rojo_Institucional_BAER_TWR":       dict(bevel_radius=0.014, ao_dist=1.0, ao_strength=0.22, sat_mult=0.88, val_mult=0.92, rough_min=0.36, rough_max=0.58, streak_strength=0.08),
        "Columna_Gris_Grafito_2026":         dict(bevel_radius=0.016, ao_dist=1.1, ao_strength=0.26, sat_mult=0.95, val_mult=0.95, rough_min=0.42, rough_max=0.68, streak_strength=0.12),
        "Blanco_Mate_Columnas":              dict(bevel_radius=0.016, ao_dist=1.1, ao_strength=0.26, sat_mult=0.96, val_mult=0.92, rough_min=0.55, rough_max=0.80, streak_strength=0.14),
        "Ext_Acera_Concreto_Losas":          dict(bevel_radius=0.015, ao_dist=1.0, ao_strength=0.24, sat_mult=0.95, val_mult=0.92, rough_min=0.64, rough_max=0.88, streak_strength=0.14, dust_wear=0.10),
        "Ext_Concreto_Patio_Terrazas_PBR":   dict(bevel_radius=0.015, ao_dist=1.0, ao_strength=0.24, sat_mult=0.95, val_mult=0.92, rough_min=0.64, rough_max=0.88, streak_strength=0.14),
        "Concreto_Lavado_Terrazas_PBR":      dict(bevel_radius=0.014, ao_dist=0.9, ao_strength=0.24, sat_mult=0.95, val_mult=0.94, rough_min=0.68, rough_max=0.90, streak_strength=0.12),
        "Mat_Acera_Perimetral_Hormigon_SVBC":dict(bevel_radius=0.018, ao_dist=0.8, ao_strength=0.28, sat_mult=0.94, val_mult=0.92, rough_min=0.66, rough_max=0.90, streak_strength=0.14, dust_wear=0.14),
        "Comedor_Acera_Concreto":            dict(bevel_radius=0.015, ao_dist=1.0, ao_strength=0.24, sat_mult=0.95, val_mult=0.94, rough_min=0.66, rough_max=0.88, streak_strength=0.12),
        "Comedor_Estuco_Blanco_Fachada":     dict(bevel_radius=0.016, ao_dist=1.3, ao_strength=0.24, sat_mult=0.96, val_mult=0.92, rough_min=0.56, rough_max=0.82, streak_strength=0.14),
        "Pintura_Blanca_Vial":               dict(bevel_radius=0.0,   ao_dist=0.5, ao_strength=0.12, sat_mult=0.95, val_mult=0.86, rough_min=0.64, rough_max=0.90, streak_strength=0.06, dust_wear=0.20),
        "M3_Pintura_Blanca":                 dict(bevel_radius=0.0,   ao_dist=0.5, ao_strength=0.12, sat_mult=0.95, val_mult=0.86, rough_min=0.64, rough_max=0.90, streak_strength=0.06, dust_wear=0.20),
        "M3_Pintura_Amarilla":               dict(bevel_radius=0.0,   ao_dist=0.5, ao_strength=0.12, sat_mult=0.84, val_mult=0.88, rough_min=0.64, rough_max=0.90, streak_strength=0.06, dust_wear=0.20),
        "M4_H1_Fascia_Blanca":               dict(bevel_radius=0.018, ao_dist=1.6, ao_strength=0.28, sat_mult=0.96, val_mult=0.90, rough_min=0.42, rough_max=0.68, streak_strength=0.16),
        "M4_H1_Oficina_Azul":                dict(bevel_radius=0.016, ao_dist=1.4, ao_strength=0.26, sat_mult=0.86, val_mult=0.90, rough_min=0.48, rough_max=0.72, streak_strength=0.14),
        "M4_H2_Hoja_Puerta":                 dict(bevel_radius=0.014, ao_dist=1.4, ao_strength=0.24, sat_mult=0.95, val_mult=0.92, rough_min=0.36, rough_max=0.60, streak_strength=0.12),
        "M4_H2_Cumbrera_Roja":               dict(bevel_radius=0.016, ao_dist=1.2, ao_strength=0.22, sat_mult=0.84, val_mult=0.90, rough_min=0.35, rough_max=0.55, streak_strength=0.10),
        "Mat_AnexoSVBC_Muro_Crema":          dict(bevel_radius=0.018, ao_dist=1.4, ao_strength=0.22, sat_mult=0.96, val_mult=0.96, rough_min=0.62, rough_max=0.84, streak_strength=0.12),
        "Mat_AnexoSVBC_Losa_Patio":          dict(bevel_radius=0.014, ao_dist=1.0, ao_strength=0.22, sat_mult=0.96, val_mult=0.95, rough_min=0.68, rough_max=0.88, streak_strength=0.12),
        "Concreto_Alero_Gris_Claro":         dict(bevel_radius=0.018, ao_dist=1.3, ao_strength=0.25, sat_mult=0.96, val_mult=0.94, rough_min=0.60, rough_max=0.84, streak_strength=0.14),
        "Concreto_Volado_Gris_Medio_2P":     dict(bevel_radius=0.018, ao_dist=1.3, ao_strength=0.25, sat_mult=0.96, val_mult=0.94, rough_min=0.60, rough_max=0.84, streak_strength=0.14),
    }
    count = 0
    for mname, kw in specs.items():
        mat = bpy.data.materials.get(mname)
        if _inject_arch_lookdev(mat, **kw):
            count += 1
    print(f"[lookdev] Arquitectura Bevel+AO+Desgaste aplicada a {count} materiales", flush=True)
    return count


# ==============================================================================
# NIVEL 3B: PALMAS BISMARCKIA (Translucidez + Brillo Ceroso + Variación Random)
# ==============================================================================
def upgrade_bismarckia_materials(bpy: Any) -> int:
    targets = {
        "Bismarckia_Hoja_Plateada_PBR": (0.16, 0.34, 0.62, (0.48, 0.56, 0.44, 1.0)),
        "Bismarckia_Hoja_Verde_PBR":    (0.18, 0.32, 0.58, (0.28, 0.46, 0.18, 1.0)),
        "Bismarckia_Hoja_Seca_PBR":     (0.06, 0.68, 0.90, (0.34, 0.25, 0.14, 1.0)),
    }
    count = 0
    for mname, (trans_fac, rmin, rmax, trans_col) in targets.items():
        mat = bpy.data.materials.get(mname)
        if mat is None or not mat.use_nodes:
            continue
        nt = mat.node_tree
        if any(n.name.startswith("IUAC_LD_") for n in nt.nodes):
            continue
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if bsdf is None or out is None:
            continue

        bx, by = bsdf.location.x, bsdf.location.y

        # 1. Variación orgánica por instancia de palma (Object Info -> Random -> leve HSV)
        bc_in = bsdf.inputs["Base Color"]
        bc_src = bc_in.links[0].from_socket if bc_in.is_linked else None
        bc_val = tuple(bc_in.default_value)

        oi = nt.nodes.new("ShaderNodeObjectInfo")
        oi.name = "IUAC_LD_PalmOI"
        oi.location = (bx - 660, by + 260)

        mr_v = nt.nodes.new("ShaderNodeMapRange")
        mr_v.name = "IUAC_LD_PalmVal"
        mr_v.clamp = True
        mr_v.location = (bx - 460, by + 260)
        mr_v.inputs["To Min"].default_value = 0.88
        mr_v.inputs["To Max"].default_value = 1.12
        nt.links.new(oi.outputs["Random"], mr_v.inputs["Value"])

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "IUAC_LD_PalmHSV"
        hsv.location = (bx - 240, by + 240)
        hsv.inputs["Saturation"].default_value = 0.96
        nt.links.new(mr_v.outputs["Result"], hsv.inputs["Value"])
        if bc_src is not None:
            nt.links.new(bc_src, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = bc_val
        nt.links.new(hsv.outputs["Color"], bc_in)

        # 2. Roughness cerosa variada + micro-nervadura Bump
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = "IUAC_LD_PalmGeom"
        geom.location = (bx - 760, by - 160)

        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = "IUAC_LD_PalmNoise"
        ns.location = (bx - 520, by - 160)
        ns.inputs["Scale"].default_value = 4.2
        ns.inputs["Detail"].default_value = 6.0
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = "IUAC_LD_PalmRough"
        mr_r.clamp = True
        mr_r.location = (bx - 280, by - 120)
        mr_r.inputs["To Min"].default_value = rmin
        mr_r.inputs["To Max"].default_value = rmax
        nt.links.new(ns.outputs["Fac"], mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.name = "IUAC_LD_PalmBump"
        bmp.location = (bx - 260, by - 320)
        bmp.inputs["Strength"].default_value = 0.14
        bmp.inputs["Distance"].default_value = 0.015
        nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

        # Subsurface ligero (compatible 3.6 y 4.5)
        for ss_k in ("Subsurface Weight", "Subsurface"):
            if ss_k in bsdf.inputs:
                bsdf.inputs[ss_k].default_value = 0.12
                break

        # 3. Translucidez solar real (Translucent BSDF mezclado ~16% con Principled)
        tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
        tr.name = "IUAC_LD_PalmTranslucent"
        tr.location = (bx + 40, by - 300)
        tr.inputs["Color"].default_value = trans_col
        nt.links.new(bmp.outputs["Normal"], tr.inputs["Normal"])

        ms = nt.nodes.new("ShaderNodeMixShader")
        ms.name = "IUAC_LD_PalmMixShader"
        ms.location = (bx + 320, by)
        ms.inputs["Fac"].default_value = trans_fac
        nt.links.new(bsdf.outputs["BSDF"], ms.inputs[1])
        nt.links.new(tr.outputs["BSDF"], ms.inputs[2])
        nt.links.new(ms.outputs["Shader"], out.inputs["Surface"])
        count += 1

    print(f"[lookdev] Palmas Bismarckia mejoradas (translucidez + cera + random): {count}", flush=True)
    return count


# ==============================================================================
# NIVEL 3C: VIDRIOS EXTERIORES Y TWR (Fresnel IOR=1.52 + Micro-Ondulación Float)
# ==============================================================================
def upgrade_glass_materials(bpy: Any) -> int:
    target_names = (
        "Comedor_Vidrio_Polarizado_Fachada",
        "M3_Vidrio_Vitrina",
        "M4_H1_Oficina_Vidrio",
        "Mat_M4_Edif_Vidrio_Oscuro",
        "09. Window Glass",
        "Clear Green glass",
        "Dark glass",
        "Dark glass.001",
        "Dark glass.002",
        "Glass",
    )
    count = 0
    for mname in target_names:
        mat = bpy.data.materials.get(mname)
        if mat is None or not mat.use_nodes:
            continue
        nt = mat.node_tree
        if any(n.name.startswith("IUAC_LD_") for n in nt.nodes):
            continue
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue

        bx, by = bsdf.location.x, bsdf.location.y
        if "IOR" in bsdf.inputs:
            bsdf.inputs["IOR"].default_value = 1.52
        if not bsdf.inputs["Roughness"].is_linked:
            bsdf.inputs["Roughness"].default_value = 0.032

        # Ligera distorsión ondulada de paño de vidrio arquitectónico real (Noise escala grande -> Bump=0.005)
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = "IUAC_LD_GlassGeom"
        geom.location = (bx - 640, by - 320)

        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = "IUAC_LD_GlassWave"
        ns.location = (bx - 420, by - 320)
        ns.inputs["Scale"].default_value = 0.55
        ns.inputs["Detail"].default_value = 2.0
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.name = "IUAC_LD_GlassBump"
        bmp.location = (bx - 200, by - 320)
        bmp.inputs["Strength"].default_value = 0.005
        bmp.inputs["Distance"].default_value = 0.012
        nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
        if bsdf.inputs["Normal"].is_linked:
            nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bmp.inputs["Normal"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
        count += 1

    print(f"[lookdev] Vidrios exteriores/TWR (IOR=1.52 + ondulación float): {count}", flush=True)
    return count


# ==============================================================================
# NIVEL 3D: FACHADAS PROCEDURALES EN EDIFICIOS DE CONTEXTO Y HORIZONTE URBANO
# ==============================================================================
def upgrade_context_buildings(bpy: Any) -> int:
    """Convierte cubos blancos/crema de contexto en fachadas con bandas de ventanas, juntas y AO."""
    targets = {
        "Mat_Horiz_Pared_Crema": (0.68, 0.65, 0.58),
        "Mat_Horiz_Pared_Gris":  (0.56, 0.58, 0.60),
        "Mat_Horiz_Pared_Ocre":  (0.66, 0.56, 0.44),
        "Mat_M4_Edif_Muro_Concreto": (0.64, 0.62, 0.58),
        "Mat_M4_Edif_Techo_Losa_Blanca": (0.60, 0.59, 0.56),
    }
    count = 0
    for mname, base_rgb in targets.items():
        mat = bpy.data.materials.get(mname)
        if mat is None or not mat.use_nodes:
            continue
        nt = mat.node_tree
        if any(n.name.startswith("IUAC_LD_") for n in nt.nodes):
            continue
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue

        # Para techo losa blanca solo aplicamos bevel/AO/suciedad (no ventanas en techos!)
        if "Techo" in mname:
            if _inject_arch_lookdev(mat, bevel_radius=0.02, ao_dist=1.8, ao_strength=0.28, sat_mult=0.95, val_mult=0.88, rough_min=0.68, rough_max=0.92, streak_strength=0.18):
                count += 1
            continue

        # Para paredes de edificios de contexto: shader procedural de bandas de pisos + ventanas + paneles
        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = "IUAC_LD_CtxGeom"
        geom.location = (bx - 1280, by)

        sep_n = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep_n.name = "IUAC_LD_CtxNorm"
        sep_n.location = (bx - 1060, by + 340)
        nt.links.new(geom.outputs["Normal"], sep_n.inputs["Vector"])

        abs_nz = nt.nodes.new("ShaderNodeMath")
        abs_nz.name = "IUAC_LD_CtxAbsNz"
        abs_nz.operation = "ABSOLUTE"
        abs_nz.location = (bx - 880, by + 340)
        nt.links.new(sep_n.outputs["Z"], abs_nz.inputs[0])

        # Máscara de caras verticales (1 = pared, 0 = techo plano)
        mr_wall = nt.nodes.new("ShaderNodeMapRange")
        mr_wall.name = "IUAC_LD_CtxWallMask"
        mr_wall.clamp = True
        mr_wall.location = (bx - 700, by + 340)
        mr_wall.inputs["From Min"].default_value = 0.25
        mr_wall.inputs["From Max"].default_value = 0.65
        mr_wall.inputs["To Min"].default_value = 1.0
        mr_wall.inputs["To Max"].default_value = 0.0
        nt.links.new(abs_nz.outputs["Value"], mr_wall.inputs["Value"])

        # Retícula de ventanas tipo brick en coordenadas de mundo (pisos cada 3.2 m, vanos cada 3.0 m)
        sep_p = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep_p.name = "IUAC_LD_CtxPos"
        sep_p.location = (bx - 1060, by + 60)
        nt.links.new(geom.outputs["Position"], sep_p.inputs["Vector"])

        # Bandas horizontales de ventanas por piso (Z mod 3.2 -> ventana entre 1.1..2.4 m)
        mz = nt.nodes.new("ShaderNodeMath")
        mz.name = "IUAC_LD_CtxModZ"
        mz.operation = "MODULO"
        mz.location = (bx - 860, by + 100)
        mz.inputs[1].default_value = 3.2
        nt.links.new(sep_p.outputs["Z"], mz.inputs[0])

        # Solo ventanas por encima de z=1.1 m
        gt_z0 = nt.nodes.new("ShaderNodeMath")
        gt_z0.name = "IUAC_LD_CtxZ0"
        gt_z0.operation = "GREATER_THAN"
        gt_z0.location = (bx - 680, by + 160)
        gt_z0.inputs[1].default_value = 1.15
        nt.links.new(mz.outputs["Value"], gt_z0.inputs[0])

        lt_z1 = nt.nodes.new("ShaderNodeMath")
        lt_z1.name = "IUAC_LD_CtxZ1"
        lt_z1.operation = "LESS_THAN"
        lt_z1.location = (bx - 680, by + 20)
        lt_z1.inputs[1].default_value = 2.35
        nt.links.new(mz.outputs["Value"], lt_z1.inputs[0])

        # Columnas verticales de ventanas ((X+Y) mod 3.2 -> ventana entre 0.5..2.3 m)
        add_xy = nt.nodes.new("ShaderNodeMath")
        add_xy.name = "IUAC_LD_CtxXY"
        add_xy.operation = "ADD"
        add_xy.location = (bx - 860, by - 120)
        nt.links.new(sep_p.outputs["X"], add_xy.inputs[0])
        nt.links.new(sep_p.outputs["Y"], add_xy.inputs[1])

        mxy = nt.nodes.new("ShaderNodeMath")
        mxy.name = "IUAC_LD_CtxModXY"
        mxy.operation = "MODULO"
        mxy.location = (bx - 680, by - 120)
        mxy.inputs[1].default_value = 3.4
        nt.links.new(add_xy.outputs["Value"], mxy.inputs[0])

        lt_xy = nt.nodes.new("ShaderNodeMath")
        lt_xy.name = "IUAC_LD_CtxXYWin"
        lt_xy.operation = "LESS_THAN"
        lt_xy.location = (bx - 500, by - 120)
        lt_xy.inputs[1].default_value = 2.15
        nt.links.new(mxy.outputs["Value"], lt_xy.inputs[0])

        # Combinar máscara de ventana = wall * (z > 1.15) * (z < 2.35) * (xy < 2.15)
        m1 = nt.nodes.new("ShaderNodeMath")
        m1.name = "IUAC_LD_CtxM1"
        m1.operation = "MULTIPLY"
        m1.location = (bx - 480, by + 120)
        nt.links.new(gt_z0.outputs["Value"], m1.inputs[0])
        nt.links.new(lt_z1.outputs["Value"], m1.inputs[1])

        m2 = nt.nodes.new("ShaderNodeMath")
        m2.name = "IUAC_LD_CtxM2"
        m2.operation = "MULTIPLY"
        m2.location = (bx - 320, by + 100)
        nt.links.new(m1.outputs["Value"], m2.inputs[0])
        nt.links.new(lt_xy.outputs["Value"], m2.inputs[1])

        m_win = nt.nodes.new("ShaderNodeMath")
        m_win.name = "IUAC_LD_CtxWinMask"
        m_win.operation = "MULTIPLY"
        m_win.location = (bx - 160, by + 200)
        nt.links.new(m2.outputs["Value"], m_win.inputs[0])
        nt.links.new(mr_wall.outputs["Result"], m_win.inputs[1])

        # Color de pared con variación macro y AO + color de vidrio oscuro reflectante en ventanas
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = "IUAC_LD_CtxNoise"
        ns.location = (bx - 700, by - 320)
        ns.inputs["Scale"].default_value = 0.18
        ns.inputs["Detail"].default_value = 6.0
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.name = "IUAC_LD_CtxAO"
        ao.samples = 8
        ao.location = (bx - 480, by - 320)
        ao.inputs["Distance"].default_value = 2.0

        bc_in = bsdf.inputs["Base Color"]
        orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None

        _, wf, wc1, wc2, w_col = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 280, by - 220), "IUAC_LD_CtxAOMul")
        wf.default_value = 0.28
        if orig_bc is not None:
            nt.links.new(orig_bc, wc1)
        else:
            wc1.default_value = (*base_rgb, 1.0)
        nt.links.new(ao.outputs["Color"], wc2)

        _, cf, cc1, cc2, c_out = _mix_node(nt, "RGBA", "MIX", (bx - 40, by + 180), "IUAC_LD_CtxWinCol")
        cc2.default_value = (0.045, 0.075, 0.115, 1.0)  # Vidrio arquitectónico polarizado
        nt.links.new(m_win.outputs["Value"], cf)
        nt.links.new(w_col, cc1)
        nt.links.new(c_out, bc_in)

        # Roughness: pared mate (0.78) vs ventanas vidriadas reflectantes (0.08)
        _, rf, r1, r2, r_out = _mix_node(nt, "FLOAT", "MIX", (bx - 40, by - 40), "IUAC_LD_CtxWinRough")
        r1.default_value = 0.78
        r2.default_value = 0.08
        nt.links.new(m_win.outputs["Value"], rf)
        nt.links.new(r_out, bsdf.inputs["Roughness"])

        # Bump ligero de vano hundido + Bevel en esquinas
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.name = "IUAC_LD_CtxBump"
        bmp.location = (bx - 160, by - 380)
        bmp.inputs["Strength"].default_value = 0.28
        bmp.inputs["Distance"].default_value = 0.08
        nt.links.new(m_win.outputs["Value"], bmp.inputs["Height"])
        if bsdf.inputs["Normal"].is_linked:
            nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bmp.inputs["Normal"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])
        count += 1

    print(f"[lookdev] Edificios de contexto procedurales mejorados: {count}", flush=True)
    return count


# ==============================================================================
# DRIVER BLENDER
# ==============================================================================
def run_in_blender(blend_path: Path) -> int:
    import bpy

    t0 = time.time()
    print(f"[lookdev] Abriendo {blend_path} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    mb_before = blend_path.stat().st_size / (1024 * 1024)

    st_comp = upgrade_compositor(bpy)
    st_wld = upgrade_world_and_lighting(bpy)
    n_arch = upgrade_architecture_materials(bpy)
    n_palm = upgrade_bismarckia_materials(bpy)
    n_glass = upgrade_glass_materials(bpy)
    n_ctx = upgrade_context_buildings(bpy)

    # Ajustes base Cycles Nivel 1 en el archivo (conservando 3.6/4.5 safe)
    sc = bpy.context.scene
    sc.cycles.max_bounces = 8
    sc.cycles.diffuse_bounces = 4
    sc.cycles.glossy_bounces = 4
    sc.cycles.transmission_bounces = 6
    sc.cycles.transparent_max_bounces = 12
    if hasattr(sc.cycles, "volume_bounces"):
        sc.cycles.volume_bounces = 0
    sc.cycles.use_light_tree = True
    sc.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(sc.cycles, "denoising_prefilter"):
        sc.cycles.denoising_prefilter = "ACCURATE"

    bpy.ops.file.pack_all()
    unpacked = [i.name for i in bpy.data.images if i.source == "FILE" and i.packed_file is None]
    webp = [i.name for i in bpy.data.images if ".webp" in (i.filepath or "").lower() or ".webp" in i.name.lower()]

    tmp_fd, tmp_name = tempfile.mkstemp(prefix="lookdev_v1_", suffix=".blend")
    os.close(tmp_fd)
    try:
        bpy.ops.wm.save_as_mainfile(filepath=tmp_name, compress=True)
        shutil.copy2(tmp_name, str(blend_path))
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

    mb_after = blend_path.stat().st_size / (1024 * 1024)
    print(
        f"[lookdev] LISTO | {mb_before:.1f} -> {mb_after:.1f} MB | unpacked={len(unpacked)} | webp={len(webp)} | {time.time() - t0:.1f}s\n"
        f"  comp={st_comp} | world={st_wld} | arch={n_arch} | palms={n_palm} | glass={n_glass} | ctx={n_ctx}",
        flush=True,
    )
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=str(MASTER_REALISMO))
    ap.add_argument("--blender", default=str(DEFAULT_BLENDER))
    ap.add_argument("--in-blender", action="store_true")
    args = ap.parse_args(argv)

    if args.in_blender:
        return run_in_blender(Path(args.blend))

    cmd = [
        args.blender, "--background", "--factory-startup",
        "--python", str(Path(__file__).resolve()), "--",
        "--in-blender", "--blend", args.blend,
    ]
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
