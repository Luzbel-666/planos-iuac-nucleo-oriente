"""
scripts/realismo/aplicar_suelos_polyhaven_y_banquetas.py

Aplica en `09_MAESTRO_REALISMO.blend` (Blender 3.6.23 LTS, no destructivo):
  1. Reemplaza las 4 sillas metálicas (`Banca_Tandem_Azul_01..04` vía
     `_Tpl_waiting_bench_azul`) por banquetas azules de cemento fieles a la
     entrada real BAER (`referencia_entrada_baer_jardin.jpg`).
  2. Zona de hangares y plataformas: `concrete_pavement_03` 2K (losas grandes de
     hormigón armado más claro, doble escala anti-tiling en World Position).
  3. Pistas `15/33` y `02/20`: `asphalt_pit_lane` 2K (asfalto aeronáutico con
     grano fino y desgaste macro de caucho).
  4. Carreteras, rodaje y asfalto hangares/terminal: extiende `asphalt_03` 2K
     (gris carbón con relieve `Strength=0.88`) a los materiales `ASPHALT1` planos.
  5. Terreno satelital (`Mat_M4_Terreno_IUAC_z19_PBR` y `z18`): conserva la
     ortofoto 4K y mezcla encima `dirt_aerial_02` + `coast_sand_05` 2K guiado
     por luminancia de la ortofoto (zonas oscuras/terrosas reciben más relieve).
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
DEFAULT_ASSETS_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

CONCRETE_HANGAR_MATS = [
    "Mat_Plataforma_Concreto_SVBC",
    "Mat_INT_FINAL_Apron_Central_Weathered",
    "HANAGARES_1_mat04_CONCRETE_CUAD",
    "HANAGARES_2_mat04_CONCRETE_CUAD",
    "B_Aerea1_mat10_B_AEREA1_CONCRETE_CUAD",
    "B_Aerea2_mat14_B_AEREA2_CONCRETE",
    "B_Aerea2_mat15_B_AEREA2_CONCRETE_CUAD",
]

RUNWAY_MATS = [
    "Mat_Pista_Asfalto_SVBC",
]

EXTENDED_ASPHALT_MATS = [
    "HANAGARES_1_mat02_ASPHALT1",
    "HANAGARES_2_mat02_ASPHALT1",
    "B_Aerea2_mat13_B_AEREA2_ASPHALT1",
    "Galpon1_mat00_GALPON1_ASPHALT1",
    "SVBC_Terminal_mat13_SVBC_TERMINAL_ASPHALT1",
    "SVBC_Terminal_mat14_SVBC_TERMINAL_ASPHALT2",
    "SVBC_Terminal_mat15_SVBC_TERMINAL_ASPHALT2_3",
]

ORTHO_MATS = [
    "Mat_M4_Terreno_IUAC_z19_PBR",
    "Mat_M4_Terreno_IUAC_z18_PBR",
]


def _get_bsdf(mat: Any) -> Any:
    if not mat.use_nodes or mat.node_tree is None:
        return None
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _load_pack_images(bpy: Any, pack_dir: Path) -> dict[str, Any]:
    imgs: dict[str, Any] = {}
    if not pack_dir.is_dir():
        return imgs
    for p in sorted(pack_dir.glob("*.jpg")):
        ln = p.name.lower()
        if "_diff_" in ln:
            key, cs = "diff", "sRGB"
        elif "_nor_gl_" in ln:
            key, cs = "nor", "Non-Color"
        elif "_rough_" in ln:
            key, cs = "rough", "Non-Color"
        elif "_ao_" in ln:
            key, cs = "ao", "Non-Color"
        else:
            continue
        im = bpy.data.images.get(p.name)
        if im is None:
            im = bpy.data.images.load(str(p), check_existing=True)
            im.name = p.name
        try:
            im.colorspace_settings.name = cs
        except Exception:
            pass
        imgs[key] = im
    return imgs


def _get_packed_asphalt03(bpy: Any, assets_dir: Path) -> dict[str, Any]:
    imgs = {}
    for key, fname, cs in (
        ("diff", "asphalt_03_diff_2k.jpg", "sRGB"),
        ("nor", "asphalt_03_nor_gl_2k.jpg", "Non-Color"),
        ("rough", "asphalt_03_rough_2k.jpg", "Non-Color"),
    ):
        im = bpy.data.images.get(fname)
        if im is None:
            p = assets_dir / "asphalt_03" / fname
            if p.is_file():
                im = bpy.data.images.load(str(p), check_existing=True)
                im.name = fname
        if im is not None:
            try:
                im.colorspace_settings.name = cs
            except Exception:
                pass
            imgs[key] = im
    return imgs


def _build_dual_scale_pbr_mat(
    bpy: Any,
    mat_name: str,
    imgs: dict[str, Any],
    prefix: str,
    scale_a: float,
    scale_b: float,
    rot_b_deg: float,
    sat: float,
    val_min: float,
    val_max: float,
    wear_scale: float,
    rough_min: float,
    rough_max: float,
    normal_strength: float,
    spec_val: float = 0.35,
) -> bool:
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    if not all(k in imgs for k in ("diff", "nor", "rough")):
        return False
    nt = mat.node_tree
    bsdf = _get_bsdf(mat)
    if bsdf is None:
        return False
    for n in list(nt.nodes):
        if n.name.startswith(prefix):
            nt.nodes.remove(n)
    for sn in ("Base Color", "Roughness", "Normal"):
        inp = bsdf.inputs.get(sn)
        if inp is not None:
            for lk in list(inp.links):
                nt.links.remove(lk)

    bx, by = bsdf.location.x, bsdf.location.y
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = f"{prefix}Geom"
    geom.location = (bx - 1550, by)

    map_a = nt.nodes.new("ShaderNodeMapping")
    map_a.name = f"{prefix}MapA"
    map_a.location = (bx - 1320, by + 220)
    map_a.inputs["Scale"].default_value = (scale_a, scale_a, scale_a)
    nt.links.new(geom.outputs["Position"], map_a.inputs["Vector"])

    map_b = nt.nodes.new("ShaderNodeMapping")
    map_b.name = f"{prefix}MapB"
    map_b.location = (bx - 1320, by - 80)
    map_b.inputs["Scale"].default_value = (scale_b, scale_b, scale_b)
    map_b.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_b_deg))
    nt.links.new(geom.outputs["Position"], map_b.inputs["Vector"])

    n_tile = nt.nodes.new("ShaderNodeTexNoise")
    n_tile.name = f"{prefix}TileN"
    n_tile.location = (bx - 1100, by - 360)
    n_tile.inputs["Scale"].default_value = max(0.02, scale_b * 0.55)
    n_tile.inputs["Detail"].default_value = 3.0
    nt.links.new(geom.outputs["Position"], n_tile.inputs["Vector"])

    def _pair(lbl: str, img: Any, yoff: float) -> Any:
        ta = nt.nodes.new("ShaderNodeTexImage")
        ta.name = f"{prefix}{lbl}_A"
        ta.location = (bx - 1100, by + yoff + 110)
        ta.image = img
        nt.links.new(map_a.outputs["Vector"], ta.inputs["Vector"])

        tb = nt.nodes.new("ShaderNodeTexImage")
        tb.name = f"{prefix}{lbl}_B"
        tb.location = (bx - 1100, by + yoff - 110)
        tb.image = img
        nt.links.new(map_b.outputs["Vector"], tb.inputs["Vector"])

        mx = nt.nodes.new("ShaderNodeMixRGB")
        mx.name = f"{prefix}{lbl}_Mix"
        mx.location = (bx - 800, by + yoff)
        nt.links.new(n_tile.outputs["Fac"], mx.inputs["Fac"])
        nt.links.new(ta.outputs["Color"], mx.inputs["Color1"])
        nt.links.new(tb.outputs["Color"], mx.inputs["Color2"])
        return mx.outputs["Color"]

    col_d = _pair("Diff", imgs["diff"], 300)
    col_r = _pair("Rough", imgs["rough"], 0)
    col_n = _pair("Nor", imgs["nor"], -300)

    if "ao" in imgs:
        col_ao = _pair("AO", imgs["ao"], 560)
        ao_mx = nt.nodes.new("ShaderNodeMixRGB")
        ao_mx.name = f"{prefix}AO_Mul"
        ao_mx.blend_type = "MULTIPLY"
        ao_mx.inputs["Fac"].default_value = 0.35
        ao_mx.location = (bx - 560, by + 340)
        nt.links.new(col_d, ao_mx.inputs["Color1"])
        nt.links.new(col_ao, ao_mx.inputs["Color2"])
        col_d_out = ao_mx.outputs["Color"]
    else:
        col_d_out = col_d

    n_wear = nt.nodes.new("ShaderNodeTexNoise")
    n_wear.name = f"{prefix}WearN"
    n_wear.location = (bx - 800, by + 540)
    n_wear.inputs["Scale"].default_value = wear_scale
    n_wear.inputs["Detail"].default_value = 5.0
    n_wear.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_wear.inputs["Vector"])

    mr_val = nt.nodes.new("ShaderNodeMapRange")
    mr_val.name = f"{prefix}ValR"
    mr_val.location = (bx - 560, by + 540)
    mr_val.inputs["From Min"].default_value = 0.25
    mr_val.inputs["From Max"].default_value = 0.75
    mr_val.inputs["To Min"].default_value = val_min
    mr_val.inputs["To Max"].default_value = val_max
    nt.links.new(n_wear.outputs["Fac"], mr_val.inputs["Value"])

    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.name = f"{prefix}HSV"
    hsv.location = (bx - 320, by + 280)
    hsv.inputs["Saturation"].default_value = sat
    nt.links.new(mr_val.outputs["Result"], hsv.inputs["Value"])
    nt.links.new(col_d_out, hsv.inputs["Color"])
    nt.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])

    mr_r = nt.nodes.new("ShaderNodeMapRange")
    mr_r.name = f"{prefix}RoughR"
    mr_r.location = (bx - 320, by - 20)
    mr_r.inputs["To Min"].default_value = rough_min
    mr_r.inputs["To Max"].default_value = rough_max
    nt.links.new(col_r, mr_r.inputs["Value"])
    nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.name = f"{prefix}NMap"
    nmap.location = (bx - 320, by - 260)
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(col_n, nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    sp = _spec_input(bsdf)
    if sp is not None and not sp.is_linked:
        sp.default_value = spec_val
    return True


def replace_metal_chairs_with_blue_concrete_benches(bpy: Any, bmesh: Any) -> bool:
    tpl_col = bpy.data.collections.get("_Tpl_waiting_bench_azul")
    if tpl_col is None:
        print("[bench] WARN: falta _Tpl_waiting_bench_azul", flush=True)
        return False

    # Ocultar sillas metálicas anteriores (no destructivo)
    for o in list(tpl_col.objects):
        if "Banqueta_Cemento_Azul_BAER" in o.name:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        o.hide_render = True
        o.hide_viewport = True

    # Material azul de cemento BAER con relieve de concreto pintado
    mat_nm = "Mat_Banqueta_Cemento_Azul_BAER"
    mat = bpy.data.materials.get(mat_nm)
    if mat is None:
        mat = bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = (0.04, 0.24, 0.68, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.70
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.30
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Reutilizar painted_concrete_* ya empaquetado si existe
    img_nor = bpy.data.images.get("painted_concrete_nor_gl_2k.jpg")
    img_rough = bpy.data.images.get("painted_concrete_rough_2k.jpg.001") or bpy.data.images.get("painted_concrete_rough_2k.jpg")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-680, -100)
    if img_nor is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = img_nor
        tn.location = (-440, -240)
        nt.links.new(tc.outputs["Object"], tn.inputs["Vector"])
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-160, -240)
        nmap.inputs["Strength"].default_value = 0.50
        nt.links.new(tn.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.location = (-420, -220)
        ns.inputs["Scale"].default_value = 28.0
        ns.inputs["Detail"].default_value = 6.0
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        bp = nt.nodes.new("ShaderNodeBump")
        bp.location = (-160, -220)
        bp.inputs["Strength"].default_value = 0.18
        bp.inputs["Distance"].default_value = 0.008
        nt.links.new(ns.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    if img_rough is not None:
        tr = nt.nodes.new("ShaderNodeTexImage")
        tr.image = img_rough
        tr.location = (-440, 20)
        nt.links.new(tc.outputs["Object"], tr.inputs["Vector"])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-160, 20)
        mr.inputs["To Min"].default_value = 0.62
        mr.inputs["To Max"].default_value = 0.78
        nt.links.new(tr.outputs["Color"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    # Geometría: banqueta azul de cemento (losa gruesa + 2 patas macizas + viga central)
    from mathutils import Matrix  # type: ignore
    bm = bmesh.new()
    # Losa superior (1.65 x 0.48 x 0.09 m, top en z=0.46 m)
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, 0.415)) @ Matrix.Diagonal((1.65, 0.48, 0.09, 1.0)),
    )
    # Bisel sutil en los bordes de la losa
    bmesh.ops.bevel(bm, geom=bm.edges[:], offset=0.012, segments=2, affect="EDGES", clamp_overlap=True)
    # 2 patas macizas de concreto (0.14 x 0.40 x 0.38 m en x = ±0.56 m)
    for sx in (-0.56, 0.56):
        bmesh.ops.create_cube(
            bm, size=1.0,
            matrix=Matrix.Translation((sx, 0.0, 0.19)) @ Matrix.Diagonal((0.14, 0.40, 0.38, 1.0)),
        )
    # Viga inferior de amarre
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, 0.16)) @ Matrix.Diagonal((1.02, 0.12, 0.10, 1.0)),
    )

    mesh = bpy.data.meshes.new("Banqueta_Cemento_Azul_BAER_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new("Banqueta_Cemento_Azul_BAER", mesh)
    tpl_col.objects.link(obj)
    print("[bench] _Tpl_waiting_bench_azul actualizado -> Banqueta azul de cemento BAER (4 instancias)", flush=True)
    return True


def upgrade_ortho_terrain_materials(bpy: Any, dirt_imgs: dict[str, Any], sand_imgs: dict[str, Any]) -> int:
    if not (all(k in dirt_imgs for k in ("diff", "nor", "rough")) and all(k in sand_imgs for k in ("diff", "nor", "rough"))):
        print("[ortho] WARN: faltan mapas de dirt_aerial_02 o coast_sand_05", flush=True)
        return 0

    updated = 0
    for mn in ORTHO_MATS:
        mat = bpy.data.materials.get(mn)
        if mat is None or not mat.use_nodes or mat.node_tree is None:
            continue
        nt = mat.node_tree
        bsdf = _get_bsdf(mat)
        if bsdf is None:
            continue
        # Localizar el nodo TEX_IMAGE que carga la ortofoto 4K
        ortho_node = None
        for n in nt.nodes:
            if n.type == "TEX_IMAGE" and n.image and "ortho" in n.image.name.lower():
                ortho_node = n
                break
        if ortho_node is None:
            print(f"[ortho] WARN: no se encontró imagen ortho en {mn}", flush=True)
            continue

        # Limpiar solo nuestros nodos previos IUAC_Ortho_*
        for n in list(nt.nodes):
            if n.name.startswith("IUAC_Ortho_"):
                nt.nodes.remove(n)

        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = "IUAC_Ortho_Geom"
        geom.location = (bx - 1650, by - 360)

        map_a = nt.nodes.new("ShaderNodeMapping")
        map_a.name = "IUAC_Ortho_MapA"
        map_a.location = (bx - 1420, by - 220)
        map_a.inputs["Scale"].default_value = (0.14, 0.14, 0.14)
        nt.links.new(geom.outputs["Position"], map_a.inputs["Vector"])

        map_b = nt.nodes.new("ShaderNodeMapping")
        map_b.name = "IUAC_Ortho_MapB"
        map_b.location = (bx - 1420, by - 500)
        map_b.inputs["Scale"].default_value = (0.06, 0.06, 0.06)
        map_b.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(33.0))
        nt.links.new(geom.outputs["Position"], map_b.inputs["Vector"])

        n_blend = nt.nodes.new("ShaderNodeTexNoise")
        n_blend.name = "IUAC_Ortho_BlendN"
        n_blend.location = (bx - 1420, by - 780)
        n_blend.inputs["Scale"].default_value = 0.035
        n_blend.inputs["Detail"].default_value = 4.0
        nt.links.new(geom.outputs["Position"], n_blend.inputs["Vector"])

        # Texturas dirt_aerial_02 (tierra oscura) y coast_sand_05 (arena oscura)
        def _tex(lbl: str, img: Any, map_node: Any, yoff: float) -> Any:
            t = nt.nodes.new("ShaderNodeTexImage")
            t.name = f"IUAC_Ortho_{lbl}"
            t.location = (bx - 1160, by + yoff)
            t.image = img
            nt.links.new(map_node.outputs["Vector"], t.inputs["Vector"])
            return t.outputs["Color"]

        d_diff = _tex("Dirt_D", dirt_imgs["diff"], map_a, -140)
        s_diff = _tex("Sand_D", sand_imgs["diff"], map_b, -380)
        d_nor = _tex("Dirt_N", dirt_imgs["nor"], map_a, -620)
        s_nor = _tex("Sand_N", sand_imgs["nor"], map_b, -860)
        d_rgh = _tex("Dirt_R", dirt_imgs["rough"], map_a, -1100)
        s_rgh = _tex("Sand_R", sand_imgs["rough"], map_b, -1340)

        mx_diff = nt.nodes.new("ShaderNodeMixRGB")
        mx_diff.name = "IUAC_Ortho_MixDS_D"
        mx_diff.location = (bx - 840, by - 260)
        nt.links.new(n_blend.outputs["Fac"], mx_diff.inputs["Fac"])
        nt.links.new(d_diff, mx_diff.inputs["Color1"])
        nt.links.new(s_diff, mx_diff.inputs["Color2"])

        mx_nor = nt.nodes.new("ShaderNodeMixRGB")
        mx_nor.name = "IUAC_Ortho_MixDS_N"
        mx_nor.location = (bx - 840, by - 740)
        nt.links.new(n_blend.outputs["Fac"], mx_nor.inputs["Fac"])
        nt.links.new(d_nor, mx_nor.inputs["Color1"])
        nt.links.new(s_nor, mx_nor.inputs["Color2"])

        mx_rgh = nt.nodes.new("ShaderNodeMixRGB")
        mx_rgh.name = "IUAC_Ortho_MixDS_R"
        mx_rgh.location = (bx - 840, by - 1180)
        nt.links.new(n_blend.outputs["Fac"], mx_rgh.inputs["Fac"])
        nt.links.new(d_rgh, mx_rgh.inputs["Color1"])
        nt.links.new(s_rgh, mx_rgh.inputs["Color2"])

        # Usar luminancia de la ortofoto: zonas oscuras/terrosas reciben más textura y relieve
        rgb2bw = nt.nodes.new("ShaderNodeRGBToBW")
        rgb2bw.name = "IUAC_Ortho_BW"
        rgb2bw.location = (bx - 840, by + 160)
        nt.links.new(ortho_node.outputs["Color"], rgb2bw.inputs["Color"])

        mr_dark = nt.nodes.new("ShaderNodeMapRange")
        mr_dark.name = "IUAC_Ortho_DarkMask"
        mr_dark.clamp = True
        mr_dark.location = (bx - 600, by + 160)
        mr_dark.inputs["From Min"].default_value = 0.08
        mr_dark.inputs["From Max"].default_value = 0.55
        mr_dark.inputs["To Min"].default_value = 0.52  # zonas oscuras: más tierra/arena real
        mr_dark.inputs["To Max"].default_value = 0.22  # zonas claras: conserva foto satelital
        nt.links.new(rgb2bw.outputs["Val"], mr_dark.inputs["Value"])

        mx_final = nt.nodes.new("ShaderNodeMixRGB")
        mx_final.name = "IUAC_Ortho_FinalCol"
        mx_final.blend_type = "MIX"
        mx_final.location = (bx - 300, by + 160)
        nt.links.new(mr_dark.outputs["Result"], mx_final.inputs["Fac"])
        nt.links.new(ortho_node.outputs["Color"], mx_final.inputs["Color1"])
        nt.links.new(mx_diff.outputs["Color"], mx_final.inputs["Color2"])
        nt.links.new(mx_final.outputs["Color"], bsdf.inputs["Base Color"])

        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = "IUAC_Ortho_RoughR"
        mr_r.location = (bx - 320, by - 120)
        mr_r.inputs["To Min"].default_value = 0.72
        mr_r.inputs["To Max"].default_value = 0.96
        nt.links.new(mx_rgh.outputs["Color"], mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.name = "IUAC_Ortho_NMap"
        nmap.location = (bx - 320, by - 360)
        nmap.inputs["Strength"].default_value = 0.95
        nt.links.new(mx_nor.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

        updated += 1
        print(f"[ortho] {mn}: ortofoto 4K + dirt_aerial_02 + coast_sand_05 (Normal=0.95) OK", flush=True)
    return updated


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    assets_dir = Path(args.assets_dir).resolve()

    print(f"[suelos] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = round(in_blend.stat().st_size / (1024 * 1024), 2)

    # 1. Banquetas azules de cemento
    replace_metal_chairs_with_blue_concrete_benches(bpy, bmesh)

    # 2. Hangares y plataformas -> hormigón en losas grandes más claro
    conc_imgs = _load_pack_images(bpy, assets_dir / "concrete_pavement_03")
    n_conc = sum(
        _build_dual_scale_pbr_mat(
            bpy, mn, conc_imgs, "IUAC_Conc_",
            scale_a=0.18, scale_b=0.07, rot_b_deg=29.0,
            sat=0.35, val_min=0.78, val_max=0.95, wear_scale=0.04,
            rough_min=0.48, rough_max=0.88, normal_strength=0.90, spec_val=0.32,
        )
        for mn in CONCRETE_HANGAR_MATS
    )
    print(f"[hangares] Hormigón claro concrete_pavement_03 aplicado: {n_conc}/{len(CONCRETE_HANGAR_MATS)}", flush=True)

    # 3. Pistas 15/33 y 02/20 -> asphalt_pit_lane
    pit_imgs = _load_pack_images(bpy, assets_dir / "asphalt_pit_lane")
    n_rwy = sum(
        _build_dual_scale_pbr_mat(
            bpy, mn, pit_imgs, "IUAC_Rwy_",
            scale_a=0.32, scale_b=0.12, rot_b_deg=17.0,
            sat=0.14, val_min=0.24, val_max=0.42, wear_scale=0.025,
            rough_min=0.38, rough_max=0.84, normal_strength=0.88, spec_val=0.38,
        )
        for mn in RUNWAY_MATS
    )
    print(f"[pistas] asphalt_pit_lane aplicado: {n_rwy}/{len(RUNWAY_MATS)}", flush=True)

    # 4. Extender asphalt_03 a los materiales ASPHALT1 planos de hangares/terminal
    asph_imgs = _get_packed_asphalt03(bpy, assets_dir)
    n_asph = sum(
        _build_dual_scale_pbr_mat(
            bpy, mn, asph_imgs, "IUAC_Asphalt_",
            scale_a=0.65, scale_b=0.16, rot_b_deg=41.0,
            sat=0.16, val_min=0.28, val_max=0.48, wear_scale=0.055,
            rough_min=0.40, rough_max=0.86, normal_strength=0.88, spec_val=0.35,
        )
        for mn in EXTENDED_ASPHALT_MATS
    )
    print(f"[asfalto] asphalt_03 extendido a hangares/terminal: {n_asph}/{len(EXTENDED_ASPHALT_MATS)}", flush=True)

    # 5. Terreno satelital z19 / z18 + dirt_aerial_02 + coast_sand_05
    dirt_imgs = _load_pack_images(bpy, assets_dir / "dirt_aerial_02")
    sand_imgs = _load_pack_images(bpy, assets_dir / "coast_sand_05")
    n_ortho = upgrade_ortho_terrain_materials(bpy, dirt_imgs, sand_imgs)
    print(f"[ortho] Terrenos satelitales actualizados: {n_ortho}/{len(ORTHO_MATS)}", flush=True)

    try:
        bpy.ops.file.pack_all()
    except Exception as exc:
        print(f"[pack] WARN: {exc}", flush=True)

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
        f"[suelos] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | "
        f"unpacked={len(unpacked)} ({unpacked[:4]}) | webp={len(webp_imgs)} | {time.time() - t0:.1f}s",
        flush=True,
    )
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    assets_dir = Path(args.assets_dir).resolve() if args.assets_dir else DEFAULT_ASSETS_DIR
    with tempfile.TemporaryDirectory(prefix="iuac_suelos_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker", "--input", str(in_blend), "--output", str(tmp_out),
            "--assets-dir", str(assets_dir),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            print(f"[ERROR] rc={proc.returncode}", file=sys.stderr)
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
    p.add_argument("--assets-dir", default=str(DEFAULT_ASSETS_DIR))
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
