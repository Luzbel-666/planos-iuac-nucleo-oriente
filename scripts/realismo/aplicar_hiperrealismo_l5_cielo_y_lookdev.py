"""Upgrade L5 photorealism: real Poly Haven 4K Pure Sky HDRI, matched Sun & exterior lookdev.

Idempotent, Blender 3.6 LTS + 4.5 LTS compatible, atomic save, NEVER touches the 9 locked
interior/stucco materials in mats_probe.json.

Usage:
  blender --background 10_MAESTRO_REALISMO_L4.blend --python aplicar_hiperrealismo_l5_cielo_y_lookdev.py -- \
    --hdri ".../kloofendal_48d_partly_cloudy_puresky_4k.exr" \
    --report ".../report_dry.json" [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

import bpy
import numpy as np
from mathutils import Matrix, Vector

DEFAULT_HDRI = (
    Path(__file__).resolve().parents[2]
    / "escenas"
    / "assets"
    / "polyhaven_realismo"
    / "hdris"
    / "kloofendal_48d_partly_cloudy_puresky_4k.exr"
)

LOCKED_MATERIALS = (
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
)

OLD_SKY_HDRI_NAMES = ("kloofendal_38d_partly_cloudy_puresky_4k.exr",)
TARGET_SUN_WORLD_AZ_DEG = -132.0  # SW/W (+228 deg)


def parse_args() -> argparse.Namespace:
    argv = sys.argv
    argv = argv[argv.index("--") + 1 :] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--hdri", type=str, default=str(DEFAULT_HDRI))
    ap.add_argument("--target-sun-az-deg", type=float, default=TARGET_SUN_WORLD_AZ_DEG)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", type=str, default="")
    return ap.parse_args(argv)


def set_linear_colorspace(img: bpy.types.Image) -> str:
    for cs in ("Linear Rec.709", "Linear", "Non-Color"):
        try:
            img.colorspace_settings.name = cs
            return cs
        except Exception:
            continue
    return img.colorspace_settings.name


def set_bsdf_input(bsdf: bpy.types.Node, names: tuple[str, ...], value: Any) -> str | None:
    for nm in names:
        sock = bsdf.inputs.get(nm)
        if sock is not None:
            sock.default_value = value
            return nm
    return None


def find_sock(node: bpy.types.Node, name: str, stype: str, is_out: bool = False):
    col = node.outputs if is_out else node.inputs
    for s in col:
        if s.name == name and s.type == stype:
            return s
    for s in col:
        if s.type == stype:
            return s
    raise KeyError(f"Socket {name} ({stype}) not found on {node.name} ({node.type})")


def snapshot_mat_sig(mat: bpy.types.Material | None) -> dict[str, Any] | str:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return "MISSING_OR_NO_NODES"
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    binfo: dict[str, Any] = {}
    if bsdf:
        for sn in ("Base Color", "Roughness", "Metallic", "Clearcoat", "Coat Weight", "Normal"):
            s = bsdf.inputs.get(sn)
            if s is None:
                continue
            if s.is_linked:
                lk = s.links[0]
                binfo[sn] = f"LINK:{lk.from_node.name}({lk.from_node.type}).{lk.from_socket.name}"
            elif sn == "Base Color":
                binfo[sn] = [round(float(x), 4) for x in s.default_value]
            elif sn != "Normal":
                binfo[sn] = round(float(s.default_value), 4)
    return {
        "bsdf": binfo,
        "node_count": len(nt.nodes),
        "link_count": len(nt.links),
    }


def detect_hdri_sun_peak(img: bpy.types.Image) -> dict[str, float]:
    """Compute weighted brightest solar disc direction (u, v, az_tex, el_tex) ignoring NaN/Inf."""
    w, h = img.size[0], img.size[1]
    if w <= 0 or h <= 0:
        raise RuntimeError(f"Invalid HDRI image dimensions: {w}x{h}")
    raw = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(raw)
    rgb = raw.reshape((h, w, 4))[:, :, :3]
    finite_mask = np.isfinite(rgb).all(axis=2)
    luma = np.zeros((h, w), dtype=np.float32)
    luma[finite_mask] = (
        0.2126 * rgb[finite_mask, 0]
        + 0.7152 * rgb[finite_mask, 1]
        + 0.0722 * rgb[finite_mask, 2]
    )

    # Restrict strictly to sky above 10 deg elevation (v > 0.5 + 10/180)
    min_row = int(h * (0.5 + 10.0 / 180.0))
    sky_luma = luma[min_row:, :]
    if sky_luma.size == 0 or float(sky_luma.max()) <= 0.0:
        raise RuntimeError("No positive luminance found above 10 deg elevation in HDRI")

    max_val = float(sky_luma.max())
    # Weighted centroid of pixels >= 50% of peak (robust solar disc center)
    thr = max(max_val * 0.50, float(np.percentile(sky_luma, 99.95)))
    ys_rel, xs = np.where(sky_luma >= thr)
    ys = ys_rel + min_row
    weights = luma[ys, xs].astype(np.float64)
    wsum = float(weights.sum())
    x_c = float((xs * weights).sum() / wsum)
    y_c = float((ys * weights).sum() / wsum)

    # Pixel center coordinates in Blender equirectangular space (v=0 nadir, v=1 zenith)
    u_sun = (x_c + 0.5) / float(w)
    v_sun = (y_c + 0.5) / float(h)
    az_tex = (0.5 - u_sun) * 2.0 * math.pi
    el_tex = (v_sun - 0.5) * math.pi
    el_deg = math.degrees(el_tex)
    if el_deg <= 10.0:
        raise RuntimeError(f"Detected sun elevation too low: {el_deg:.2f} deg")

    return {
        "width": w,
        "height": h,
        "u_sun": round(u_sun, 6),
        "v_sun": round(v_sun, 6),
        "az_tex_deg": round(math.degrees(az_tex), 3),
        "el_tex_deg": round(el_deg, 3),
        "peak_luma": round(max_val, 3),
        "disc_pixels": int(len(xs)),
    }


def rebuild_world_and_sun(hdri_path: Path, target_az_deg: float) -> dict[str, Any]:
    if not hdri_path.is_file():
        raise FileNotFoundError(f"HDRI not found: {hdri_path}")
    world = bpy.data.worlds.get("SVBC_Daylight_World")
    if world is None:
        raise RuntimeError("Missing world SVBC_Daylight_World")
    world.use_nodes = True
    nt = world.node_tree

    img = bpy.data.images.load(str(hdri_path), check_existing=True)
    cs_name = set_linear_colorspace(img)
    if img.packed_file is None:
        img.pack()

    sun_info = detect_hdri_sun_peak(img)
    az_tex = math.radians(sun_info["az_tex_deg"])
    el_tex = math.radians(sun_info["el_tex_deg"])
    target_az = math.radians(target_az_deg)

    # Mapping (POINT): vec_tex = R_z(rot_z) @ dir_world  =>  az_world + rot_z = az_tex
    rot_z = az_tex - target_az
    # Normalize to [-pi, pi]
    rot_z = math.atan2(math.sin(rot_z), math.cos(rot_z))

    # Rebuild world node tree cleanly WITHOUT synthetic Color Ramp sky hack
    # Preserve exact node names expected by render_storyboard_l4_t4.py
    nt.nodes.clear()

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.name = "Texture Coordinate"
    tc.location = (-1000, 120)

    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = "Mapping"
    mp.vector_type = "POINT"
    mp.inputs["Rotation"].default_value = (0.0, 0.0, rot_z)
    mp.location = (-800, 120)

    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.name = "Environment Texture"
    env.image = img
    env.location = (-560, 120)

    bg_diff = nt.nodes.new("ShaderNodeBackground")
    bg_diff.name = "Background"
    bg_diff.inputs["Strength"].default_value = 0.74
    bg_diff.location = (-120, 220)

    hsv_sky = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_sky.name = "IUAC_L5_SkyHSV"
    hsv_sky.inputs["Hue"].default_value = 0.503
    hsv_sky.inputs["Saturation"].default_value = 1.38
    hsv_sky.inputs["Value"].default_value = 1.00
    hsv_sky.location = (-300, -40)

    bg_sky = nt.nodes.new("ShaderNodeBackground")
    bg_sky.name = "Background.001"
    bg_sky.inputs["Strength"].default_value = 2.60
    bg_sky.location = (-120, -40)

    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.name = "Light Path"
    lp.location = (-380, 440)

    cam_or_glossy = nt.nodes.new("ShaderNodeMath")
    cam_or_glossy.name = "IUAC_LD_CamOrGlossy"
    cam_or_glossy.operation = "MAXIMUM"
    cam_or_glossy.location = (-120, 420)

    mix_sh = nt.nodes.new("ShaderNodeMixShader")
    mix_sh.name = "Mix Shader"
    mix_sh.location = (160, 120)

    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    out_w.name = "World Output"
    out_w.location = (380, 120)

    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg_diff.inputs["Color"])
    nt.links.new(env.outputs["Color"], hsv_sky.inputs["Color"])
    nt.links.new(hsv_sky.outputs["Color"], bg_sky.inputs["Color"])
    nt.links.new(lp.outputs["Is Camera Ray"], cam_or_glossy.inputs[0])
    nt.links.new(lp.outputs["Is Glossy Ray"], cam_or_glossy.inputs[1])
    nt.links.new(cam_or_glossy.outputs["Value"], mix_sh.inputs["Fac"])
    nt.links.new(bg_diff.outputs["Background"], mix_sh.inputs[1])
    nt.links.new(bg_sky.outputs["Background"], mix_sh.inputs[2])
    nt.links.new(mix_sh.outputs["Shader"], out_w.inputs["Surface"])

    # Remove old unused sky HDRI if unreferenced
    removed_imgs = []
    for old_nm in OLD_SKY_HDRI_NAMES:
        old_im = bpy.data.images.get(old_nm)
        if old_im is not None and old_im != img and old_im.users == 0:
            removed_imgs.append(old_nm)
            bpy.data.images.remove(old_im)

    # World-space vector pointing TO sun disc
    d_world = Vector((
        math.cos(el_tex) * math.cos(target_az),
        math.cos(el_tex) * math.sin(target_az),
        math.sin(el_tex),
    )).normalized()

    # Cross-check mathematically: R_z(rot_z) @ d_world should equal d_tex
    d_tex_check = Matrix.Rotation(rot_z, 3, "Z") @ d_world
    d_tex_ref = Vector((
        math.cos(el_tex) * math.cos(az_tex),
        math.cos(el_tex) * math.sin(az_tex),
        math.sin(el_tex),
    )).normalized()
    align_dot = float(d_tex_check.dot(d_tex_ref))
    assert align_dot > 0.9999, f"HDRI-Sun alignment math error: dot={align_dot}"

    sun_obj = bpy.data.objects.get("Sol_SVBC_Barcelona")
    if sun_obj is None or sun_obj.type != "LIGHT":
        raise RuntimeError("Missing light Sol_SVBC_Barcelona")
    sun_obj.hide_render = False
    sun_obj.hide_viewport = False
    sun_obj.rotation_euler = (-d_world).to_track_quat("-Z", "Y").to_euler()
    sun_obj.data.energy = 6.8
    sun_obj.data.color = (1.0, 0.955, 0.88)
    sun_obj.data.angle = math.radians(0.42)

    # Hide artificial cloud gobo casting flat shadow blotch
    gobo = bpy.data.objects.get("IUAC_LD2_CloudGobo")
    gobo_hidden = False
    if gobo is not None:
        gobo.hide_render = True
        gobo.hide_viewport = True
        gobo_hidden = True

    return {
        "hdri": img.name,
        "hdri_colorspace": cs_name,
        "hdri_packed": img.packed_file is not None,
        "hdri_bytes": hdri_path.stat().st_size,
        "removed_old_hdris": removed_imgs,
        **sun_info,
        "target_sun_az_deg": round(target_az_deg, 3),
        "rot_z_deg": round(math.degrees(rot_z), 3),
        "rot_z_rad": round(rot_z, 6),
        "sun_world_dir": [round(float(c), 5) for c in d_world],
        "align_dot": round(align_dot, 6),
        "sun_energy": sun_obj.data.energy,
        "sun_angle_deg": 0.42,
        "sun_color": [1.0, 0.955, 0.88],
        "bg_diff_strength": 0.74,
        "bg_sky_strength": 2.60,
        "sky_hsv": [0.503, 1.38, 1.00],
        "cloud_gobo_hidden": gobo_hidden,
    }


def cleanup_l5_material_nodes(nt: bpy.types.NodeTree) -> None:
    """Unsplice pass-through IUAC_L5_* nodes cleanly (BSDF outward) so reruns are 100% idempotent."""
    for node_name in (
        "IUAC_L5_Bevel",
        "IUAC_L5_StuccoBump",
        "IUAC_L5_AsphBump",
        "IUAC_L5_AO_Mul",
        "IUAC_L5_MacroMul",
        "IUAC_L5_RoofHSV",
        "IUAC_L5_BlueHSV",
        "IUAC_L5_AsphHSV",
        "IUAC_L5_RoughMix",
    ):
        nd = nt.nodes.get(node_name)
        if nd is None:
            continue
        if nd.type in ("BEVEL", "BUMP"):
            in_s, out_s = nd.inputs["Normal"], nd.outputs["Normal"]
        elif nd.type == "HUE_SAT":
            in_s, out_s = nd.inputs["Color"], nd.outputs["Color"]
        elif nd.type == "MIX" and nd.data_type == "RGBA":
            in_s = find_sock(nd, "A", "RGBA", is_out=False)
            out_s = find_sock(nd, "Result", "RGBA", is_out=True)
        elif nd.type == "MIX" and nd.data_type == "FLOAT":
            in_s = find_sock(nd, "A", "VALUE", is_out=False)
            out_s = find_sock(nd, "Result", "VALUE", is_out=True)
        else:
            continue
        if in_s.is_linked:
            src_sock = in_s.links[0].from_socket
            for lk in list(out_s.links):
                nt.links.new(src_sock, lk.to_socket)
    for nd in list(nt.nodes):
        if nd.name.startswith("IUAC_L5_"):
            nt.nodes.remove(nd)


def _splice_rgba_mul(
    nt: bpy.types.NodeTree,
    target_sock: bpy.types.NodeSocket,
    name: str,
    factor: float,
    b_sock: bpy.types.NodeSocket,
    loc: tuple[float, float],
) -> bpy.types.Node:
    mul = nt.nodes.new("ShaderNodeMix")
    mul.name = name
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.clamp_factor = True
    mul.location = loc
    mul.inputs[0].default_value = factor
    a_in = find_sock(mul, "A", "RGBA", is_out=False)
    b_in = find_sock(mul, "B", "RGBA", is_out=False)
    res_out = find_sock(mul, "Result", "RGBA", is_out=True)
    if target_sock.is_linked:
        nt.links.new(target_sock.links[0].from_socket, a_in)
    else:
        a_in.default_value = tuple(target_sock.default_value)
    nt.links.new(b_sock, b_in)
    nt.links.new(res_out, target_sock)
    return mul


def _splice_ao(
    nt: bpy.types.NodeTree,
    bsdf: bpy.types.Node,
    distance: float,
    factor: float,
) -> None:
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.name = "IUAC_L5_AO"
    ao.samples = 8
    ao.inputs["Distance"].default_value = distance
    ao.location = (bsdf.location.x - 420, bsdf.location.y + 340)
    _splice_rgba_mul(
        nt,
        bsdf.inputs["Base Color"],
        "IUAC_L5_AO_Mul",
        factor,
        ao.outputs["Color"],
        (bsdf.location.x - 210, bsdf.location.y + 260),
    )


def _splice_macro_noise_mul(
    nt: bpy.types.NodeTree,
    bsdf: bpy.types.Node,
    scale: float,
    to_min: float,
    to_max: float,
    factor: float,
    scale2: float | None = None,
) -> bpy.types.NodeSocket:
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_L5_Geom"
    geom.location = (bsdf.location.x - 1020, bsdf.location.y + 520)

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.name = "IUAC_L5_MacroNoise"
    n1.inputs["Scale"].default_value = scale
    n1.inputs["Detail"].default_value = 6.0
    n1.inputs["Roughness"].default_value = 0.62
    n1.location = (bsdf.location.x - 820, bsdf.location.y + 520)
    nt.links.new(geom.outputs["Position"], n1.inputs["Vector"])

    noise_out = n1.outputs["Fac"]
    if scale2 is not None:
        n2 = nt.nodes.new("ShaderNodeTexNoise")
        n2.name = "IUAC_L5_MacroNoise2"
        n2.inputs["Scale"].default_value = scale2
        n2.inputs["Detail"].default_value = 5.0
        n2.inputs["Roughness"].default_value = 0.58
        n2.location = (bsdf.location.x - 820, bsdf.location.y + 720)
        nt.links.new(geom.outputs["Position"], n2.inputs["Vector"])

        comb = nt.nodes.new("ShaderNodeMath")
        comb.name = "IUAC_L5_NoiseComb"
        comb.operation = "MULTIPLY_ADD"
        comb.inputs[1].default_value = 0.55
        comb.location = (bsdf.location.x - 620, bsdf.location.y + 620)
        # 0.55*n1 + 0.45*n2
        mul2 = nt.nodes.new("ShaderNodeMath")
        mul2.name = "IUAC_L5_NoiseMul2"
        mul2.operation = "MULTIPLY"
        mul2.inputs[1].default_value = 0.45
        mul2.location = (bsdf.location.x - 680, bsdf.location.y + 780)
        nt.links.new(n2.outputs["Fac"], mul2.inputs[0])
        nt.links.new(n1.outputs["Fac"], comb.inputs[0])
        nt.links.new(mul2.outputs["Value"], comb.inputs[2])
        noise_out = comb.outputs["Value"]

    rng = nt.nodes.new("ShaderNodeMapRange")
    rng.name = "IUAC_L5_MacroRng"
    rng.clamp = True
    rng.inputs["From Min"].default_value = 0.25
    rng.inputs["From Max"].default_value = 0.75
    rng.inputs["To Min"].default_value = to_min
    rng.inputs["To Max"].default_value = to_max
    rng.location = (bsdf.location.x - 460, bsdf.location.y + 520)
    nt.links.new(noise_out, rng.inputs["Value"])

    _splice_rgba_mul(
        nt,
        bsdf.inputs["Base Color"],
        "IUAC_L5_MacroMul",
        factor,
        rng.outputs["Result"],
        (bsdf.location.x - 320, bsdf.location.y + 260),
    )
    return noise_out


def upgrade_exterior_materials() -> dict[str, str]:
    log: dict[str, str] = {}

    def _get_mat_bsdf(name: str):
        assert name not in LOCKED_MATERIALS, f"Refusing to modify locked material: {name}"
        m = bpy.data.materials.get(name)
        if m is None or not m.use_nodes or m.node_tree is None:
            return None, None, None
        nt = m.node_tree
        cleanup_l5_material_nodes(nt)
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        return m, nt, bsdf

    # 1. Pared_Azul_Rustica_TWR
    m, nt, bsdf = _get_mat_bsdf("Pared_Azul_Rustica_TWR")
    if bsdf is not None:
        bhsv = nt.nodes.new("ShaderNodeHueSaturation")
        bhsv.name = "IUAC_L5_BlueHSV"
        bhsv.inputs["Hue"].default_value = 0.5
        bhsv.inputs["Saturation"].default_value = 1.18
        bhsv.inputs["Value"].default_value = 0.65
        bhsv.location = (bsdf.location.x - 520, bsdf.location.y + 180)
        if bsdf.inputs["Base Color"].is_linked:
            nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, bhsv.inputs["Color"])
        nt.links.new(bhsv.outputs["Color"], bsdf.inputs["Base Color"])
        _splice_macro_noise_mul(nt, bsdf, scale=0.28, to_min=0.82, to_max=1.14, factor=0.88)
        _splice_ao(nt, bsdf, distance=1.2, factor=0.42)
        # Grazing Fresnel roughness (0.72 straight-on -> 0.40 grazing)
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.name = "IUAC_L5_LW"
        lw.inputs["Blend"].default_value = 0.35
        lw.location = (bsdf.location.x - 480, bsdf.location.y - 60)
        rr = nt.nodes.new("ShaderNodeMapRange")
        rr.name = "IUAC_L5_RoughRng"
        rr.clamp = True
        rr.inputs["From Min"].default_value = 0.0
        rr.inputs["From Max"].default_value = 1.0
        rr.inputs["To Min"].default_value = 0.72
        rr.inputs["To Max"].default_value = 0.40
        rr.location = (bsdf.location.x - 280, bsdf.location.y - 60)
        nt.links.new(lw.outputs["Facing"], rr.inputs["Value"])
        nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])
        # Fine stucco micro-bump + Bevel node
        geom = nt.nodes["IUAC_L5_Geom"]
        sn = nt.nodes.new("ShaderNodeTexNoise")
        sn.name = "IUAC_L5_StuccoNoise"
        sn.inputs["Scale"].default_value = 22.0
        sn.inputs["Detail"].default_value = 8.0
        sn.inputs["Roughness"].default_value = 0.65
        sn.location = (bsdf.location.x - 620, bsdf.location.y - 280)
        nt.links.new(geom.outputs["Position"], sn.inputs["Vector"])
        sb = nt.nodes.new("ShaderNodeBump")
        sb.name = "IUAC_L5_StuccoBump"
        sb.inputs["Strength"].default_value = 0.12
        sb.inputs["Distance"].default_value = 0.004
        sb.location = (bsdf.location.x - 410, bsdf.location.y - 260)
        nt.links.new(sn.outputs["Fac"], sb.inputs["Height"])
        if bsdf.inputs["Normal"].is_linked:
            nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, sb.inputs["Normal"])
        bev = nt.nodes.new("ShaderNodeBevel")
        bev.name = "IUAC_L5_Bevel"
        bev.samples = 4
        bev.inputs["Radius"].default_value = 0.018
        bev.location = (bsdf.location.x - 200, bsdf.location.y - 260)
        nt.links.new(sb.outputs["Normal"], bev.inputs["Normal"])
        nt.links.new(bev.outputs["Normal"], bsdf.inputs["Normal"])
        log[m.name] = "BlueHSV(1.18,0.65)+macro(0.28,0.82..1.14)+AO(1.2,0.42)+fresnel_rough(0.40..0.72)+stucco_bump(0.12)+bevel(0.018,4)"

    # 2. Membrana_Azotea_Rojo_Terracota_PBR
    m, nt, bsdf = _get_mat_bsdf("Membrana_Azotea_Rojo_Terracota_PBR")
    if bsdf is not None:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "IUAC_L5_RoofHSV"
        hsv.inputs["Hue"].default_value = 0.5
        hsv.inputs["Saturation"].default_value = 1.30
        hsv.inputs["Value"].default_value = 0.72
        hsv.location = (bsdf.location.x - 360, bsdf.location.y + 160)
        if bsdf.inputs["Base Color"].is_linked:
            nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
        noise_out = _splice_macro_noise_mul(
            nt, bsdf, scale=0.10, scale2=0.55, to_min=0.68, to_max=1.22, factor=0.92
        )
        _splice_ao(nt, bsdf, distance=2.0, factor=0.48)
        rr = nt.nodes.new("ShaderNodeMapRange")
        rr.name = "IUAC_L5_RoughRng"
        rr.clamp = True
        rr.inputs["From Min"].default_value = 0.25
        rr.inputs["From Max"].default_value = 0.75
        rr.inputs["To Min"].default_value = 0.38
        rr.inputs["To Max"].default_value = 0.86
        rr.location = (bsdf.location.x - 420, bsdf.location.y - 80)
        nt.links.new(noise_out, rr.inputs["Value"])
        rmix = nt.nodes.new("ShaderNodeMix")
        rmix.name = "IUAC_L5_RoughMix"
        rmix.data_type = "FLOAT"
        rmix.inputs[0].default_value = 0.65
        rmix.location = (bsdf.location.x - 200, bsdf.location.y - 80)
        a_in = find_sock(rmix, "A", "VALUE", is_out=False)
        b_in = find_sock(rmix, "B", "VALUE", is_out=False)
        res_out = find_sock(rmix, "Result", "VALUE", is_out=True)
        if bsdf.inputs["Roughness"].is_linked:
            nt.links.new(bsdf.inputs["Roughness"].links[0].from_socket, a_in)
        else:
            a_in.default_value = bsdf.inputs["Roughness"].default_value
        nt.links.new(rr.outputs["Result"], b_in)
        nt.links.new(res_out, bsdf.inputs["Roughness"])
        spec_nm = set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.36)
        log[m.name] = f"RoofHSV(1.30,0.72)+macro(0.10/0.55,0.68..1.22)+AO(2.0,0.48)+rough(0.38..0.86,0.65)+{spec_nm}=0.36"

    # 3 & 4. Ext_Asfalto_Aeropuerto_PBR & M3_Asfalto_Vial_PBR
    for nm in ("Ext_Asfalto_Aeropuerto_PBR", "M3_Asfalto_Vial_PBR"):
        m, nt, bsdf = _get_mat_bsdf(nm)
        if bsdf is None:
            continue
        ahsv = nt.nodes.new("ShaderNodeHueSaturation")
        ahsv.name = "IUAC_L5_AsphHSV"
        ahsv.inputs["Hue"].default_value = 0.5
        ahsv.inputs["Saturation"].default_value = 1.05
        ahsv.inputs["Value"].default_value = 0.80
        ahsv.location = (bsdf.location.x - 520, bsdf.location.y + 180)
        if bsdf.inputs["Base Color"].is_linked:
            nt.links.new(bsdf.inputs["Base Color"].links[0].from_socket, ahsv.inputs["Color"])
        nt.links.new(ahsv.outputs["Color"], bsdf.inputs["Base Color"])
        _splice_macro_noise_mul(
            nt, bsdf, scale=0.12, scale2=0.65, to_min=0.72, to_max=1.18, factor=0.90
        )
        _splice_ao(nt, bsdf, distance=2.2, factor=0.45)
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.name = "IUAC_L5_LW"
        lw.inputs["Blend"].default_value = 0.32
        lw.location = (bsdf.location.x - 560, bsdf.location.y - 80)
        rr = nt.nodes.new("ShaderNodeMapRange")
        rr.name = "IUAC_L5_RoughRng"
        rr.clamp = True
        rr.inputs["From Min"].default_value = 0.0
        rr.inputs["From Max"].default_value = 1.0
        rr.inputs["To Min"].default_value = 0.84
        rr.inputs["To Max"].default_value = 0.38
        rr.location = (bsdf.location.x - 380, bsdf.location.y - 80)
        nt.links.new(lw.outputs["Facing"], rr.inputs["Value"])
        rmix = nt.nodes.new("ShaderNodeMix")
        rmix.name = "IUAC_L5_RoughMix"
        rmix.data_type = "FLOAT"
        rmix.inputs[0].default_value = 0.55
        rmix.location = (bsdf.location.x - 200, bsdf.location.y - 80)
        a_in = find_sock(rmix, "A", "VALUE", is_out=False)
        b_in = find_sock(rmix, "B", "VALUE", is_out=False)
        res_out = find_sock(rmix, "Result", "VALUE", is_out=True)
        if bsdf.inputs["Roughness"].is_linked:
            nt.links.new(bsdf.inputs["Roughness"].links[0].from_socket, a_in)
        else:
            a_in.default_value = bsdf.inputs["Roughness"].default_value
        nt.links.new(rr.outputs["Result"], b_in)
        nt.links.new(res_out, bsdf.inputs["Roughness"])
        # Asphalt micro-aggregate bump
        geom = nt.nodes["IUAC_L5_Geom"]
        an = nt.nodes.new("ShaderNodeTexNoise")
        an.name = "IUAC_L5_AsphNoise"
        an.inputs["Scale"].default_value = 12.0
        an.inputs["Detail"].default_value = 10.0
        an.inputs["Roughness"].default_value = 0.68
        an.location = (bsdf.location.x - 480, bsdf.location.y - 260)
        nt.links.new(geom.outputs["Position"], an.inputs["Vector"])
        ab = nt.nodes.new("ShaderNodeBump")
        ab.name = "IUAC_L5_AsphBump"
        ab.inputs["Strength"].default_value = 0.14
        ab.inputs["Distance"].default_value = 0.008
        ab.location = (bsdf.location.x - 240, bsdf.location.y - 260)
        nt.links.new(an.outputs["Fac"], ab.inputs["Height"])
        if bsdf.inputs["Normal"].is_linked:
            nt.links.new(bsdf.inputs["Normal"].links[0].from_socket, ab.inputs["Normal"])
        nt.links.new(ab.outputs["Normal"], bsdf.inputs["Normal"])
        spec_nm = set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.40)
        log[m.name] = f"AsphHSV(1.05,0.80)+macro(0.12/0.65,0.72..1.18)+AO(2.2,0.45)+fresnel_rough(0.38..0.84,0.55)+bump(0.14)+{spec_nm}=0.40"

    # 5 & 6. Architectural reflective glasses
    for nm in ("Vidrio_Reflectivo_Azul_Oscuro", "Vidrio_Loggia_Oscuro_Reflectivo"):
        m = bpy.data.materials.get(nm)
        if m is None or not m.use_nodes or m.node_tree is None:
            continue
        nt = m.node_tree
        gg = nt.nodes.get("IUAC_LD3_GlassGlossy")
        gb = nt.nodes.get("IUAC_LD3_GlassBump")
        gr = nt.nodes.get("IUAC_LD3_GlassRng")
        if gg is not None:
            gg.inputs["Roughness"].default_value = 0.008
        if gb is not None:
            gb.inputs["Strength"].default_value = 0.0025
        if gr is not None:
            gr.inputs["To Min"].default_value = 0.08
            gr.inputs["To Max"].default_value = 0.56
        log[m.name] = "glossy_rough=0.008+bump=0.0025+rng=(0.08..0.56)"

    # 7 & 8. Painted red structural metals
    for nm in ("Rojo_Oxido_Metal_2026", "BM_IUAC_Rojo"):
        m, nt, bsdf = _get_mat_bsdf(nm)
        if bsdf is None:
            continue
        c_nm = set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), 0.18)
        cr_nm = set_bsdf_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.22)
        _splice_ao(nt, bsdf, distance=0.5, factor=0.25)
        log[m.name] = f"{c_nm}=0.18+{cr_nm}=0.22+AO(0.5,0.25)"

    return log


def upgrade_cycles_and_compositor() -> dict[str, Any]:
    scene = bpy.context.scene
    scene.cycles.sample_clamp_direct = 0.0
    scene.cycles.sample_clamp_indirect = 8.0
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.05

    # Color management: AgX in 4.x, Filmic in 3.6 LTS
    vt_used = scene.view_settings.view_transform
    look_used = scene.view_settings.look
    try:
        scene.view_settings.view_transform = "AgX"
        vt_used = "AgX"
        for lk in ("AgX - Medium High Contrast", "Medium High Contrast", "None"):
            try:
                scene.view_settings.look = lk
                look_used = lk
                break
            except Exception:
                continue
    except Exception:
        scene.view_settings.view_transform = "Filmic"
        vt_used = "Filmic"
        scene.view_settings.look = "Medium High Contrast"
        look_used = "Medium High Contrast"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0

    # Clean distant Mist
    scene.world.mist_settings.start = 450.0
    scene.world.mist_settings.depth = 26000.0
    scene.world.mist_settings.falloff = "LINEAR"

    comp_log: dict[str, Any] = {}
    if scene.use_nodes and scene.node_tree is not None:
        nt = scene.node_tree
        mr = nt.nodes.get("Map Range")
        if mr is not None and mr.type == "MAP_RANGE":
            mr.inputs["To Max"].default_value = 0.16
            comp_log["mist_to_max"] = 0.16

        gl = nt.nodes.get("Glare")
        if gl is not None and gl.type == "GLARE":
            gl.glare_type = "FOG_GLOW"
            gl.threshold = 1.55
            gl.mix = -0.88
            gl.size = 7
            comp_log["glare"] = {"type": "FOG_GLOW", "threshold": 1.55, "mix": -0.88, "size": 7}

        cb = nt.nodes.get("Color Balance")
        if cb is not None and cb.type == "COLORBALANCE":
            cb.correction_method = "LIFT_GAMMA_GAIN"
            cb.lift = (0.985, 0.992, 1.006)
            cb.gamma = (1.000, 1.002, 1.005)
            cb.gain = (0.995, 1.005, 1.022)
            comp_log["color_balance"] = {
                "lift": [0.985, 0.992, 1.006],
                "gamma": [1.000, 1.002, 1.005],
                "gain": [0.995, 1.005, 1.022],
            }

        gm = nt.nodes.get("IUAC_LD2_GrainMix")
        if gm is not None:
            gm.mute = True
            gm.inputs[0].default_value = 0.0
            comp_log["grain_muted"] = True

    return {
        "view_transform": vt_used,
        "look": look_used,
        "exposure": 0.0,
        "gamma": 1.0,
        "sample_clamp_direct": 0.0,
        "sample_clamp_indirect": 8.0,
        "pixel_filter": "BLACKMAN_HARRIS",
        "filter_width": 1.05,
        "mist": {"start": 450.0, "depth": 26000.0, "falloff": "LINEAR"},
        "compositor": comp_log,
    }


def main() -> int:
    args = parse_args()
    blend_path = Path(bpy.data.filepath)
    if not blend_path.is_file():
        raise RuntimeError(f"Expected saved .blend open, got: {bpy.data.filepath!r}")

    locked_before = {nm: snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}

    world_rep = rebuild_world_and_sun(Path(args.hdri), args.target_sun_az_deg)
    mats_rep = upgrade_exterior_materials()
    comp_rep = upgrade_cycles_and_compositor()

    locked_after = {nm: snapshot_mat_sig(bpy.data.materials.get(nm)) for nm in LOCKED_MATERIALS}
    locked_diffs = {
        nm: {"before": locked_before[nm], "after": locked_after[nm]}
        for nm in LOCKED_MATERIALS
        if locked_before[nm] != locked_after[nm]
    }
    if locked_diffs:
        raise RuntimeError(f"Locked material mutated unexpectedly: {json.dumps(locked_diffs)}")

    unpacked = [im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None]
    dup_l5_nodes = {
        m.name: [n.name for n in m.node_tree.nodes if n.name.startswith("IUAC_L5_") and ".00" in n.name]
        for m in bpy.data.materials
        if m.use_nodes and m.node_tree is not None
        and any(n.name.startswith("IUAC_L5_") and ".00" in n.name for n in m.node_tree.nodes)
    }

    report: dict[str, Any] = {
        "blend": str(blend_path),
        "blender_version": bpy.app.version_string,
        "dry_run": args.dry_run,
        "world_and_sun": world_rep,
        "materials": mats_rep,
        "cycles_and_compositor": comp_rep,
        "locked_materials_diffs": locked_diffs,
        "dup_l5_nodes": dup_l5_nodes,
        "unpacked_file_images": unpacked,
    }

    if not args.dry_run:
        if unpacked:
            raise RuntimeError(f"Refusing to save with unpacked FILE images: {unpacked}")
        tmp_path = blend_path.with_name(blend_path.stem + ".tmp.blend")
        bpy.ops.wm.save_as_mainfile(filepath=str(tmp_path), compress=True)
        sz = tmp_path.stat().st_size
        if sz < 100_000_000:
            raise RuntimeError(f"Saved tmp blend unexpectedly small: {sz} bytes")
        os.replace(tmp_path, blend_path)
        report["saved_bytes"] = blend_path.stat().st_size

    if args.report:
        rp = Path(args.report)
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("L5_REPORT=" + json.dumps(report, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
