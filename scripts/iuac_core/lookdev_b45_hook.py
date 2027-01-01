#!/usr/bin/env python3
"""
scripts/iuac_core/lookdev_b45_hook.py

Hook NO destructivo exclusivo para memoria dentro de Blender 4.5+ (preferiblemente
4.5.9 LTS) al renderizar. Jamas se guarda al `.blend` 3.6 y respeta los 9
LOCKED_MATERIALS en disco.

Aplica:
  1. Mejoras Principled BSDF v2:
     - Coat en terrazzo/granito (0.28, roughness noise 0.06..0.22) y vehiculos/aeronaves (0.85, 0.04).
     - Thin Film (340 nm, IOR 1.38) en vidrios arquitectonicos; convierte en memoria
       IUAC_LD3_GlassGlossy (BSDF_GLOSSY) -> Principled BSDF equivalente en torre curva.
     - Sheen (0.35, 0.55) en sillas/telas y vegetacion cercana.
     - Random Walk SSS (0.10, scale 0.015) en persianas verticales PA y hojas cercanas.
  2. Intemperismo costero en memoria sobre Pared_Estuco_Azul_Aviacion (escurridos
     verticales + AO 0.45 m + gradiente de polvo Z=0..0.55 m + Bevel 0.008 + roughness 0.58..0.84).
  3. Soporte --sky-mode {auto,hdri4k,nishita}.
"""
from __future__ import annotations

import math
from typing import Any


def _set_sock(node: Any, names: tuple[str, ...], val: Any) -> bool:
    for nm in names:
        sock = node.inputs.get(nm)
        if sock is not None and not sock.is_linked:
            try:
                sock.default_value = val
                return True
            except Exception:
                return False
    return False


def _ensure_mix_rgba(nt: Any, blend_type: str, loc: tuple[float, float], name: str):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    n.blend_type = blend_type
    n.clamp_factor = True
    n.name = name
    n.location = loc
    return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]


def _upgrade_glass_thin_film(mat: Any) -> bool:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    if nt.nodes.get("IUAC_B45_ThinFilm_Marker") is not None:
        return False

    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        # Los vidrios de torre curva usan IUAC_LD3_GlassGlossy (BSDF_GLOSSY) -> sustituir en memoria
        glossy = nt.nodes.get("IUAC_LD3_GlassGlossy") or next((n for n in nt.nodes if n.type == "BSDF_GLOSSY"), None)
        if glossy is None:
            return False
        out_links = list(glossy.outputs["BSDF"].links)
        if not out_links:
            return False
        p = nt.nodes.new("ShaderNodeBsdfPrincipled")
        p.name = "IUAC_B45_GlassPrincipled"
        p.location = glossy.location
        col_in = glossy.inputs.get("Color")
        if col_in is not None:
            if col_in.is_linked:
                nt.links.new(col_in.links[0].from_socket, p.inputs["Base Color"])
            else:
                p.inputs["Base Color"].default_value = tuple(col_in.default_value)
        rg_in = glossy.inputs.get("Roughness")
        if rg_in is not None:
            if rg_in.is_linked:
                nt.links.new(rg_in.links[0].from_socket, p.inputs["Roughness"])
            else:
                p.inputs["Roughness"].default_value = float(rg_in.default_value)
        nm_in = glossy.inputs.get("Normal")
        if nm_in is not None and nm_in.is_linked:
            nt.links.new(nm_in.links[0].from_socket, p.inputs["Normal"])
        _set_sock(p, ("Metallic",), 0.72)
        _set_sock(p, ("IOR",), 1.52)
        _set_sock(p, ("Specular IOR Level", "Specular"), 0.88)
        _set_sock(p, ("Coat Weight", "Clearcoat"), 0.30)
        _set_sock(p, ("Coat Roughness", "Clearcoat Roughness"), 0.01)
        for lk in out_links:
            nt.links.new(p.outputs["BSDF"], lk.to_socket)
        bsdf = p

    _set_sock(bsdf, ("Thin Film Thickness",), 340.0)
    _set_sock(bsdf, ("Thin Film IOR",), 1.38)
    m = nt.nodes.new("ShaderNodeValue")
    m.name = "IUAC_B45_ThinFilm_Marker"
    m.location = (bsdf.location.x, bsdf.location.y - 520)
    return True


def _apply_coastal_weathering_stucco_memory(mat: Any) -> bool:
    """Inyecta weathering costero en memoria sobre Pared_Estuco_Azul_Aviacion (0 cambios en disco)."""
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    if nt.nodes.get("IUAC_B45_Stucco_AO") is not None:
        return False
    if nt.nodes.get("IUAC_L5_BlueHSV") is not None:
        return False
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return False
    bx, by = bsdf.location.x, bsdf.location.y

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_B45_Stucco_Geom"
    geom.location = (bx - 1100, by + 420)

    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = "IUAC_B45_Stucco_StreakMap"
    mp.inputs["Scale"].default_value = (1.8, 1.8, 0.18)
    mp.location = (bx - 900, by + 420)
    nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.name = "IUAC_B45_Stucco_StreakNoise"
    ns.inputs["Scale"].default_value = 1.6
    ns.inputs["Detail"].default_value = 6.0
    ns.inputs["Roughness"].default_value = 0.65
    ns.location = (bx - 700, by + 420)
    nt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.name = "IUAC_B45_Stucco_AO"
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.45
    ao.location = (bx - 520, by + 260)

    # Gradiente suave de polvo en base Z = 0.0..0.55 m
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.name = "IUAC_B45_Stucco_SepZ"
    sep.location = (bx - 900, by + 180)
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    mr_z = nt.nodes.new("ShaderNodeMapRange")
    mr_z.name = "IUAC_B45_Stucco_BaseZ"
    mr_z.clamp = True
    mr_z.inputs["From Min"].default_value = 0.0
    mr_z.inputs["From Max"].default_value = 0.55
    mr_z.inputs["To Min"].default_value = 0.82
    mr_z.inputs["To Max"].default_value = 1.0
    mr_z.location = (bx - 700, by + 180)
    nt.links.new(sep.outputs["Z"], mr_z.inputs["Value"])

    # Cadena de Base Color
    bc_in = bsdf.inputs["Base Color"]
    src_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
    orig_bc_val = tuple(bc_in.default_value)

    mr_s = nt.nodes.new("ShaderNodeMapRange")
    mr_s.name = "IUAC_B45_Stucco_StreakRng"
    mr_s.clamp = True
    mr_s.inputs["From Min"].default_value = 0.32
    mr_s.inputs["From Max"].default_value = 0.72
    mr_s.inputs["To Min"].default_value = 0.88
    mr_s.inputs["To Max"].default_value = 1.03
    mr_s.location = (bx - 520, by + 440)
    nt.links.new(ns.outputs["Fac"], mr_s.inputs["Value"])

    _, mf1, c1, c2, o1 = _ensure_mix_rgba(nt, "MULTIPLY", (bx - 340, by + 340), "IUAC_B45_Stucco_StreakMul")
    mf1.default_value = 0.30
    if src_bc is not None:
        nt.links.new(src_bc, c1)
    else:
        c1.default_value = orig_bc_val
    nt.links.new(mr_s.outputs["Result"], c2)

    _, mf2, a1, a2, o2 = _ensure_mix_rgba(nt, "MULTIPLY", (bx - 200, by + 340), "IUAC_B45_Stucco_AOMul")
    mf2.default_value = 0.16
    nt.links.new(o1, a1)
    nt.links.new(ao.outputs["Color"], a2)

    _, mf3, d1, d2, o3 = _ensure_mix_rgba(nt, "MULTIPLY", (bx - 60, by + 340), "IUAC_B45_Stucco_DustMul")
    mf3.default_value = 0.14
    nt.links.new(o2, d1)
    nt.links.new(mr_z.outputs["Result"], d2)
    nt.links.new(o3, bc_in)

    # Roughness roto 0.58..0.84
    rg_in = bsdf.inputs["Roughness"]
    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.name = "IUAC_B45_Stucco_RoughRng"
    mr_r.clamp = True
    mr_r.inputs["To Min"].default_value = 0.58
    mr_r.inputs["To Max"].default_value = 0.84
    mr_r.location = (bx - 340, by - 80)
    nt.links.new(ns.outputs["Fac"], mr_r.inputs["Value"])
    if rg_in.is_linked:
        orig_rg = rg_in.links[0].from_socket
        rm = nt.nodes.new("ShaderNodeMix")
        rm.data_type = "FLOAT"
        rm.clamp_factor = True
        rm.name = "IUAC_B45_Stucco_RoughMix"
        rm.inputs[0].default_value = 0.45
        rm.location = (bx - 160, by - 80)
        nt.links.new(orig_rg, rm.inputs[2])
        nt.links.new(mr_r.outputs["Result"], rm.inputs[3])
        nt.links.new(rm.outputs[0], rg_in)
    else:
        nt.links.new(mr_r.outputs["Result"], rg_in)

    # Bevel 0.008 m solo si no existe ya
    if not any(n.type == "BEVEL" for n in nt.nodes):
        bev = nt.nodes.new("ShaderNodeBevel")
        bev.name = "IUAC_B45_Stucco_Bevel"
        bev.samples = 4
        bev.inputs["Radius"].default_value = 0.008
        bev.location = (bx - 180, by - 320)
        if bsdf.inputs["Normal"].is_linked:
            nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, bev.inputs["Normal"])
        nt.links.new(bev.outputs["Normal"], bsdf.inputs["Normal"])
    return True


def _apply_nishita_sky(bpy_module: Any, scene: Any, sun_obj_name: str) -> bool:
    world = getattr(scene, "world", None)
    if world is None:
        return False
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()

    sun = bpy_module.data.objects.get(sun_obj_name)
    sun_elev = math.radians(42.0)
    sun_rot = math.radians(132.0)
    if sun is not None and sun.type == "LIGHT":
        from mathutils import Vector  # type: ignore

        to_sun = (sun.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
        sun_elev = math.asin(max(-1.0, min(1.0, float(to_sun.z))))
        sun_rot = math.atan2(float(to_sun.x), float(to_sun.y))

    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.name = "IUAC_B45_NishitaSky"
    sky.sky_type = "NISHITA"
    sky.sun_disc = True
    sky.sun_elevation = sun_elev
    sky.sun_rotation = sun_rot
    sky.altitude = 5.0
    sky.air_density = 1.25
    sky.dust_density = 1.65
    sky.ozone_density = 1.5
    sky.location = (-280, 120)

    bg = nt.nodes.new("ShaderNodeBackground")
    bg.name = "IUAC_B45_NishitaBG"
    bg.inputs["Strength"].default_value = 0.72
    bg.location = (0, 120)

    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    out_w.name = "World Output"
    out_w.location = (220, 120)

    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])
    return True


def apply_b45_lookdev_hook(
    bpy_module: Any,
    scene: Any,
    *,
    sky_mode: str = "auto",
    sun_obj_name: str = "Sol_SVBC_Barcelona",
) -> dict[str, Any]:
    """Aplica mejoras exclusivas Principled BSDF v2 / Thin Film / weathering en memoria en Blender 4.5+."""
    ver = getattr(bpy_module.app, "version", (0, 0, 0))
    if ver < (4, 5, 0):
        raise RuntimeError(f"lookdev_b45_hook requiere Blender >= 4.5.0, detectado {ver}")

    stats = {
        "coat_floors": 0,
        "coat_vehicles": 0,
        "thin_film_glass": 0,
        "sheen": 0,
        "sss_random_walk": 0,
        "stucco_weathering_memory": False,
        "sky_mode_applied": "hdri4k",
    }

    # 1. Coat en terrazzo/granito con Coat Roughness rota por ruido
    for mn in ("Int_Terrazzo_PB_Gris", "Int_Terrazzo_Escalera_Claro", "Bano_Piso_Granito_Gris.002"):
        mat = bpy_module.data.materials.get(mn)
        if not mat or not mat.use_nodes or not mat.node_tree:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None or nt.nodes.get("IUAC_B45_CoatNoise") is not None:
            continue
        _set_sock(bsdf, ("Coat Weight",), 0.28)
        cr_in = bsdf.inputs.get("Coat Roughness")
        if cr_in is not None:
            geom = nt.nodes.new("ShaderNodeNewGeometry")
            geom.name = "IUAC_B45_CoatGeom"
            geom.location = (bsdf.location.x - 620, bsdf.location.y - 260)
            ns = nt.nodes.new("ShaderNodeTexNoise")
            ns.name = "IUAC_B45_CoatNoise"
            ns.inputs["Scale"].default_value = 0.85
            ns.inputs["Detail"].default_value = 4.0
            ns.location = (bsdf.location.x - 420, bsdf.location.y - 260)
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.name = "IUAC_B45_CoatRng"
            mr.clamp = True
            mr.inputs["To Min"].default_value = 0.06
            mr.inputs["To Max"].default_value = 0.22
            mr.location = (bsdf.location.x - 220, bsdf.location.y - 260)
            nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
            nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
            nt.links.new(mr.outputs["Result"], cr_in)
        stats["coat_floors"] += 1

    # 2. Coat en vehiculos y aeronaves
    for mat in bpy_module.data.materials:
        nl = mat.name.lower()
        if any(k in nl for k in ("m3_vehiculo_", "m4_sharedac_", "car paint")):
            if mat.use_nodes and mat.node_tree:
                bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
                if bsdf is not None:
                    _set_sock(bsdf, ("Coat Weight",), 0.85)
                    _set_sock(bsdf, ("Coat Roughness",), 0.04)
                    stats["coat_vehicles"] += 1

    # 3. Thin Film en vidrios arquitectonicos (340 nm, IOR 1.38)
    for gm in (
        "Vidrio_Reflectivo_Azul_Oscuro",
        "Vidrio_Loggia_Oscuro_Reflectivo",
        "Mat_INTB_Aerocentro_Vidrio",
        "Mat_ARFF_Vidrio_Oscuro",
    ):
        if _upgrade_glass_thin_film(bpy_module.data.materials.get(gm)):
            stats["thin_film_glass"] += 1

    # 4. Sheen en sillas/telas y vegetacion cercana; Random Walk SSS en persianas y hojas
    for mat in bpy_module.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        nl = mat.name.lower()
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        is_fabric = any(k in nl for k in ("auditorio_silla", "office chair", "tapiz", "tela", "fabric"))
        is_foliage = any(
            k in nl
            for k in ("bismarckia", "archmodels85_050", "mat_datepalm_svbc_fronds", "mat_baer_medium_01", "mat_baer_bermuda_01", "mat_mango_tree_hojas")
        )
        if is_fabric or is_foliage:
            _set_sock(bsdf, ("Sheen Weight",), 0.35)
            _set_sock(bsdf, ("Sheen Roughness",), 0.55)
            stats["sheen"] += 1
        is_blind = "persiana" in nl and not any(m in nl for m in ("metal", "alumin", "acero"))
        if is_blind or ("bismarckia" in nl) or ("mat_mango_tree_hojas" in nl):
            if hasattr(bsdf, "subsurface_method"):
                bsdf.subsurface_method = "RANDOM_WALK"
            _set_sock(bsdf, ("Subsurface Weight",), 0.10)
            _set_sock(bsdf, ("Subsurface Scale",), 0.015)
            stats["sss_random_walk"] += 1

    # 5. Weathering costero en memoria sobre Pared_Estuco_Azul_Aviacion
    stats["stucco_weathering_memory"] = _apply_coastal_weathering_stucco_memory(
        bpy_module.data.materials.get("Pared_Estuco_Azul_Aviacion")
    )

    # 6. Sky mode
    sm = (sky_mode or "auto").strip().lower()
    if sm == "nishita":
        _apply_nishita_sky(bpy_module, scene, sun_obj_name)
        stats["sky_mode_applied"] = "nishita"
    else:
        world = getattr(scene, "world", None)
        if world is not None and hasattr(world, "cycles"):
            if hasattr(world.cycles, "sampling_method"):
                world.cycles.sampling_method = "MANUAL"
            if hasattr(world.cycles, "sample_map_resolution"):
                world.cycles.sample_map_resolution = 2048
        stats["sky_mode_applied"] = "hdri4k"

    return stats


__all__ = ["apply_b45_lookdev_hook"]
