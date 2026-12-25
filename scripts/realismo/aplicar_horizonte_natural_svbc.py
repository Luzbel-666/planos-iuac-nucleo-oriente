"""
scripts/realismo/aplicar_horizonte_natural_svbc.py

Elimina la línea dura del horizonte en `09_MAESTRO_REALISMO.blend` (Blender 3.6.23,
idempotente, ~0 MB extra de RAM):
  1. Asegura `clip_end >= 5000.0 m` en todas las cámaras.
  2. Extiende el terreno con un disco costero suave (`Horizonte_Terreno_Extension`,
     r=3,400 m, z=-0.18 m) y difumina el borde exterior de `M4_Terreno_Ortofoto_IUAC_z18`.
  3. Añade un anillo 3D de cerros costeros reales (`Horizonte_Cerros_SVBC`,
     radio 1,950–2,950 m, crestas de 65–175 m al Este/NE/SE hacia Barcelona/Turimiquire,
     lomas bajas al N/S y llanura baja al Oeste hacia el mar).
  4. Añade franja lejana de silueta urbana (~110 bloques bajos en 1 malla) y
     ~160 árboles lejanos instanciando `_Tpl_shade_tree_a` en el lado Este (`X >= 480`).
  5. Configura curva de `Mist` de doble etapa en Compositor (`start=60`, `depth=2200`,
     `POWER 1.65`, tope `0.90`, máscara `Mist < 0.995` para no tocar cielo ni nubes).
"""
from __future__ import annotations

import argparse
import math
import os
import random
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

HORIZON_CENTER = (-200.0, 0.0)


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _get_or_replace_collection(bpy: Any, name: str) -> Any:
    col = bpy.data.collections.get(name)
    if col is not None:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _build_terrain_extension_material(bpy: Any) -> Any:
    mat_nm = "Mat_Horizonte_Terreno_Ext"
    mat = bpy.data.materials.get(mat_nm)
    if mat is None:
        mat = bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    bsdf.inputs["Roughness"].default_value = 0.94
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.12
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-920, 0)
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-680, 120)
    n_mac.inputs["Scale"].default_value = 0.008
    n_mac.inputs["Detail"].default_value = 6.0
    n_mac.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    img_dirt = bpy.data.images.get("dirt_aerial_02_diff_2k.jpg")
    img_gg = bpy.data.images.get("grass_ground_diff_2k.jpg")
    if img_dirt is not None and img_gg is not None:
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-680, -180)
        mp.inputs["Scale"].default_value = (0.04, 0.04, 0.04)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

        t1 = nt.nodes.new("ShaderNodeTexImage")
        t1.location = (-440, -100)
        t1.image = img_dirt
        nt.links.new(mp.outputs["Vector"], t1.inputs["Vector"])

        t2 = nt.nodes.new("ShaderNodeTexImage")
        t2.location = (-440, -340)
        t2.image = img_gg
        nt.links.new(mp.outputs["Vector"], t2.inputs["Vector"])

        mx = nt.nodes.new("ShaderNodeMixRGB")
        mx.location = (-160, -80)
        nt.links.new(n_mac.outputs["Fac"], mx.inputs["Fac"])
        nt.links.new(t1.outputs["Color"], mx.inputs["Color1"])
        nt.links.new(t2.outputs["Color"], mx.inputs["Color2"])

        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (20, 0)
        hsv.inputs["Saturation"].default_value = 0.65
        hsv.inputs["Value"].default_value = 0.72
        nt.links.new(mx.outputs["Color"], hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.location = (-280, 100)
        ramp.color_ramp.elements[0].color = (0.14, 0.13, 0.09, 1.0)
        ramp.color_ramp.elements[1].color = (0.24, 0.21, 0.15, 1.0)
        nt.links.new(n_mac.outputs["Fac"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def _fade_z18_ortho_edges(bpy: Any) -> bool:
    mat = bpy.data.materials.get("Mat_M4_Terreno_IUAC_z18_PBR")
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None or not bsdf.inputs["Base Color"].is_linked:
        return False
    for n in list(nt.nodes):
        if n.name.startswith("IUAC_EdgeFade_"):
            nt.nodes.remove(n)

    orig_sock = bsdf.inputs["Base Color"].links[0].from_socket
    bx, by = bsdf.location.x, bsdf.location.y

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_EdgeFade_Geom"
    geom.location = (bx - 920, by + 560)

    # Centro de z18: x in [-650, 650] (cx=0, half=650), y in [-750, 650] (cy=-50, half=700)
    vsub = nt.nodes.new("ShaderNodeVectorMath")
    vsub.name = "IUAC_EdgeFade_Sub"
    vsub.operation = "SUBTRACT"
    vsub.location = (bx - 740, by + 560)
    vsub.inputs[1].default_value = (0.0, -50.0, 0.0)
    nt.links.new(geom.outputs["Position"], vsub.inputs[0])

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.name = "IUAC_EdgeFade_Sep"
    sep.location = (bx - 560, by + 560)
    nt.links.new(vsub.outputs["Vector"], sep.inputs["Vector"])

    absx = nt.nodes.new("ShaderNodeMath")
    absx.name = "IUAC_EdgeFade_AbsX"
    absx.operation = "ABSOLUTE"
    absx.location = (bx - 380, by + 640)
    nt.links.new(sep.outputs["X"], absx.inputs[0])

    absy = nt.nodes.new("ShaderNodeMath")
    absy.name = "IUAC_EdgeFade_AbsY"
    absy.operation = "ABSOLUTE"
    absy.location = (bx - 380, by + 480)
    nt.links.new(sep.outputs["Y"], absy.inputs[0])

    nx = nt.nodes.new("ShaderNodeMapRange")
    nx.name = "IUAC_EdgeFade_MapX"
    nx.clamp = True
    nx.location = (bx - 200, by + 640)
    nx.inputs["From Min"].default_value = 530.0
    nx.inputs["From Max"].default_value = 648.0
    nx.inputs["To Min"].default_value = 0.0
    nx.inputs["To Max"].default_value = 1.0
    nt.links.new(absx.outputs["Value"], nx.inputs["Value"])

    ny = nt.nodes.new("ShaderNodeMapRange")
    ny.name = "IUAC_EdgeFade_MapY"
    ny.clamp = True
    ny.location = (bx - 200, by + 480)
    ny.inputs["From Min"].default_value = 580.0
    ny.inputs["From Max"].default_value = 698.0
    ny.inputs["To Min"].default_value = 0.0
    ny.inputs["To Max"].default_value = 1.0
    nt.links.new(absy.outputs["Value"], ny.inputs["Value"])

    mx_e = nt.nodes.new("ShaderNodeMath")
    mx_e.name = "IUAC_EdgeFade_Max"
    mx_e.operation = "MAXIMUM"
    mx_e.location = (bx - 20, by + 560)
    nt.links.new(nx.outputs["Result"], mx_e.inputs[0])
    nt.links.new(ny.outputs["Result"], mx_e.inputs[1])

    mix_col = nt.nodes.new("ShaderNodeMixRGB")
    mix_col.name = "IUAC_EdgeFade_Mix"
    mix_col.blend_type = "MIX"
    mix_col.location = (bx + 140, by + 320)
    mix_col.inputs[2].default_value = (0.16, 0.145, 0.105, 1.0)
    nt.links.new(mx_e.outputs["Value"], mix_col.inputs["Fac"])
    nt.links.new(orig_sock, mix_col.inputs[1])
    nt.links.new(mix_col.outputs["Color"], bsdf.inputs["Base Color"])
    print("[horizonte] Borde radial suavizado en Mat_M4_Terreno_IUAC_z18_PBR (120m)", flush=True)
    return True


def _build_hills_material(bpy: Any) -> Any:
    mat_nm = "Mat_Horizonte_Cerros_SVBC"
    mat = bpy.data.materials.get(mat_nm)
    if mat is None:
        mat = bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (480, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    bsdf.inputs["Roughness"].default_value = 0.96
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.10
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-740, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-520, 80)
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = (-320, 80)
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 155.0
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-100, 80)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.14, 0.16, 0.11, 1.0)  # falda oliva apagado
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.24, 0.30, 0.36, 1.0)  # cumbre azul-grisácea
    em = ramp.color_ramp.elements.new(0.45)
    em.color = (0.16, 0.21, 0.18, 1.0)
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def create_horizon_geometry(bpy: Any, bmesh: Any, col: Any) -> None:
    from mathutils import Matrix, Vector, noise  # type: ignore

    cx, cy = HORIZON_CENTER

    # 1. Extensión de terreno circular (r=3400 m, z=-0.18 m)
    mat_ext = _build_terrain_extension_material(bpy)
    bm_d = bmesh.new()
    bmesh.ops.create_circle(bm_d, cap_ends=True, radius=3400.0, segments=96, matrix=Matrix.Translation((cx, cy, -0.18)))
    m_d = bpy.data.meshes.new("Horizonte_Terreno_Extension_Mesh")
    bm_d.to_mesh(m_d)
    bm_d.free()
    m_d.materials.append(mat_ext)
    m_d.update()
    o_d = bpy.data.objects.new("Horizonte_Terreno_Extension", m_d)
    col.objects.link(o_d)

    # 2. Anillo 3D de cerros costeros (r=1950..2950 m, 180 x 12)
    mat_hills = _build_hills_material(bpy)
    n_ang = 180
    n_rad = 12
    r_in, r_out = 1950.0, 2950.0
    bm_h = bmesh.new()
    grid = []
    max_h = 0.0
    for ir in range(n_rad + 1):
        t = ir / n_rad
        r = r_in + (r_out - r_in) * t
        # Envolvente radial suave: 0 en r_in, pico en t=0.58, baja suave atrás
        rad_env = math.sin(math.pi * (t ** 0.85))
        ring = []
        for ia in range(n_ang):
            ang = 2.0 * math.pi * ia / n_ang
            x = cx + r * math.cos(ang)
            y = cy + r * math.sin(ang)
            ca = math.cos(ang)
            # Este/NE/SE (ca > -0.1) = cerros de Barcelona/PLC/Turimiquire (65-175m)
            # Oeste (lado mar) = bajo (0-10m)
            dir_w = max(0.0, min(1.0, (ca + 0.35) / 1.15))
            dir_env = 0.06 + 0.94 * (dir_w ** 1.35)
            nv1 = abs(noise.fractal(Vector((x * 0.0009, y * 0.0009, 1.7)), 1.0, 2.0, 4))
            nv2 = 0.5 + 0.5 * noise.noise(Vector((x * 0.0022, y * 0.0022, 4.3)))
            h = (65.0 + 115.0 * min(1.0, nv1 * 0.85) + 35.0 * nv2) * dir_env * rad_env
            z = -0.5 + h
            if h > max_h:
                max_h = h
            ring.append(bm_h.verts.new((x, y, z)))
        grid.append(ring)

    for ir in range(n_rad):
        for ia in range(n_ang):
            ian = (ia + 1) % n_ang
            f = bm_h.faces.new([grid[ir][ia], grid[ir][ian], grid[ir + 1][ian], grid[ir + 1][ia]])
            f.smooth = True

    m_h = bpy.data.meshes.new("Horizonte_Cerros_SVBC_Mesh")
    bm_h.to_mesh(m_h)
    bm_h.free()
    m_h.materials.append(mat_hills)
    m_h.update()
    o_h = bpy.data.objects.new("Horizonte_Cerros_SVBC", m_h)
    col.objects.link(o_h)
    print(f"[horizonte] Cerros 3D creados: {len(m_h.polygons):,} polys | r={r_in:.0f}..{r_out:.0f}m | max_h={max_h:.1f}m", flush=True)

    # 3. Silueta urbana de Barcelona (110 bloques bajos en 1 sola malla, X in [480..980])
    mat_urb = []
    for nm, rgba in (
        ("Mat_Horizonte_Urbano_Blanco", (0.76, 0.74, 0.70, 1.0)),
        ("Mat_Horizonte_Urbano_Gris", (0.50, 0.51, 0.52, 1.0)),
        ("Mat_Horizonte_Urbano_Terracota", (0.54, 0.30, 0.22, 1.0)),
    ):
        m = bpy.data.materials.get(nm) or bpy.data.materials.new(nm)
        m.use_nodes = True
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf:
            bsdf.inputs["Base Color"].default_value = rgba
            bsdf.inputs["Roughness"].default_value = 0.85
        mat_urb.append(m)

    rng = random.Random(909)
    bm_u = bmesh.new()
    for _ in range(110):
        ux = rng.uniform(480.0, 980.0)
        uy = rng.uniform(-520.0, 680.0)
        uw = rng.uniform(12.0, 28.0)
        ud = rng.uniform(10.0, 26.0)
        uh = rng.uniform(4.0, 14.0)
        rz = rng.uniform(0.0, math.pi)
        xf = Matrix.Translation((ux, uy, uh * 0.5 - 0.12)) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Diagonal((uw, ud, uh, 1.0))
        res = bmesh.ops.create_cube(bm_u, size=1.0, matrix=xf)
        midx = rng.choices([0, 1, 2], weights=[0.55, 0.30, 0.15])[0]
        for v in res["verts"]:
            for f in v.link_faces:
                f.material_index = midx
    m_u = bpy.data.meshes.new("Horizonte_Silueta_Urbana_Mesh")
    bm_u.to_mesh(m_u)
    bm_u.free()
    for m in mat_urb:
        m_u.materials.append(m)
    m_u.update()
    o_u = bpy.data.objects.new("Horizonte_Silueta_Urbana", m_u)
    col.objects.link(o_u)

    # 4. ~160 árboles lejanos instanciando _Tpl_shade_tree_a en el borde Este
    tpl_tree = bpy.data.collections.get("_Tpl_shade_tree_a")
    n_trees = 0
    if tpl_tree is not None:
        for i in range(160):
            tx = rng.uniform(430.0, 880.0)
            ty = rng.uniform(-560.0, 720.0)
            sc = rng.uniform(1.10, 1.60)
            inst = bpy.data.objects.new(f"Horizonte_Bosque_{i+1:03d}", None)
            inst.instance_type = "COLLECTION"
            inst.instance_collection = tpl_tree
            inst.location = (tx, ty, -0.15)
            inst.rotation_euler = (0.0, 0.0, rng.uniform(0.0, 2.0 * math.pi))
            inst.scale = (sc, sc, sc)
            col.objects.link(inst)
            n_trees += 1
    print(f"[horizonte] Silueta urbana: 110 bloques | Bosque lejano: {n_trees} árboles instanciados", flush=True)


def setup_two_stage_mist_compositor(bpy: Any) -> None:
    scene = bpy.context.scene
    world = scene.world
    if world is None:
        return
    scene.view_layers[0].use_pass_mist = True
    world.mist_settings.use_mist = True
    world.mist_settings.start = 60.0
    world.mist_settings.depth = 2200.0
    world.mist_settings.falloff = "QUADRATIC"

    scene.use_nodes = True
    cnt = scene.node_tree
    cnt.nodes.clear()

    c_rl = cnt.nodes.new("CompositorNodeRLayers")
    c_rl.location = (-1040, 0)

    # Máscara cielo: 1 en geometría, 0 en cielo (no lavar azul ni cúmulos)
    c_mask = cnt.nodes.new("CompositorNodeMath")
    c_mask.operation = "LESS_THAN"
    c_mask.location = (-780, -360)
    c_mask.inputs[1].default_value = 0.995
    cnt.links.new(c_rl.outputs["Mist"], c_mask.inputs[0])

    # Curva de doble etapa: casi invisible en 0..450m, funde a 90% en 1500..2200m
    c_pow = cnt.nodes.new("CompositorNodeMath")
    c_pow.operation = "POWER"
    c_pow.use_clamp = True
    c_pow.location = (-780, -140)
    c_pow.inputs[1].default_value = 1.65
    cnt.links.new(c_rl.outputs["Mist"], c_pow.inputs[0])

    c_mr = cnt.nodes.new("CompositorNodeMapRange")
    c_mr.location = (-560, -140)
    c_mr.use_clamp = True
    c_mr.inputs["From Min"].default_value = 0.0
    c_mr.inputs["From Max"].default_value = 1.0
    c_mr.inputs["To Min"].default_value = 0.0
    c_mr.inputs["To Max"].default_value = 0.90
    cnt.links.new(c_pow.outputs["Value"], c_mr.inputs["Value"])

    c_mul = cnt.nodes.new("CompositorNodeMath")
    c_mul.operation = "MULTIPLY"
    c_mul.location = (-340, -240)
    cnt.links.new(c_mr.outputs["Value"], c_mul.inputs[0])
    cnt.links.new(c_mask.outputs["Value"], c_mul.inputs[1])

    c_mist = cnt.nodes.new("CompositorNodeMixRGB")
    c_mist.location = (-120, 0)
    c_mist.blend_type = "MIX"
    c_mist.inputs[2].default_value = (0.56, 0.74, 0.92, 1.0)  # celeste exacto del horizonte
    cnt.links.new(c_mul.outputs["Value"], c_mist.inputs["Fac"])
    cnt.links.new(c_rl.outputs["Image"], c_mist.inputs[1])

    c_glare = cnt.nodes.new("CompositorNodeGlare")
    c_glare.location = (120, 0)
    c_glare.glare_type = "FOG_GLOW"
    c_glare.quality = "HIGH"
    c_glare.threshold = 1.55
    c_glare.mix = -0.86
    c_glare.size = 7
    cnt.links.new(c_mist.outputs["Image"], c_glare.inputs["Image"])

    c_cb = cnt.nodes.new("CompositorNodeColorBalance")
    c_cb.location = (360, 0)
    c_cb.correction_method = "LIFT_GAMMA_GAIN"
    c_cb.lift = (0.992, 0.996, 1.006)
    c_cb.gamma = (1.0, 1.0, 1.0)
    c_cb.gain = (1.015, 1.005, 0.990)
    cnt.links.new(c_glare.outputs["Image"], c_cb.inputs["Image"])

    c_ld = cnt.nodes.new("CompositorNodeLensdist")
    c_ld.location = (600, 0)
    c_ld.use_fit = True
    c_ld.inputs["Distort"].default_value = 0.0
    c_ld.inputs["Dispersion"].default_value = 0.0018
    cnt.links.new(c_cb.outputs["Image"], c_ld.inputs["Image"])

    c_out = cnt.nodes.new("CompositorNodeComposite")
    c_out.location = (840, 0)
    cnt.links.new(c_ld.outputs["Image"], c_out.inputs["Image"])
    print("[mist] Curva doble etapa (start=60, depth=2200, power=1.65, max=0.90) OK", flush=True)


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()

    print(f"[horizonte] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = round(in_blend.stat().st_size / (1024 * 1024), 2)

    # 1. Asegurar clip_end >= 5000 m
    raised = 0
    for cam in bpy.data.cameras:
        if cam.clip_end < 5000.0:
            cam.clip_end = 5000.0
            raised += 1
    print(f"[horizonte] Cámaras con clip_end ampliado a 5000m: {raised}", flush=True)

    # 2-4. Extensión, cerros 3D, silueta urbana y arboleda lejana
    col = _get_or_replace_collection(bpy, "Realismo_Horizonte_SVBC")
    _fade_z18_ortho_edges(bpy)
    create_horizon_geometry(bpy, bmesh, col)

    # 5. Mist de doble etapa
    setup_two_stage_mist_compositor(bpy)

    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and img.users > 0
    ]
    webp_imgs = [
        img.name for img in bpy.data.images
        if img.name.lower().endswith(".webp") or (img.filepath and img.filepath.lower().endswith(".webp"))
    ]
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = round(out_blend.stat().st_size / (1024 * 1024), 2)
    print(
        f"[horizonte] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | "
        f"unpacked={len(unpacked)} | webp={len(webp_imgs)} | {time.time() - t0:.1f}s",
        flush=True,
    )
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    with tempfile.TemporaryDirectory(prefix="iuac_horiz_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker", "--input", str(in_blend), "--output", str(tmp_out),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            return 1
        part = in_blend.with_name(f"{in_blend.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(in_blend))
        print(f"[controller] Guardado -> {in_blend} ({in_blend.stat().st_size / 1048576:.1f} MB)")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
