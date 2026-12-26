"""
scripts/realismo/aplicar_suelo_pantanoso_hangares.py

Reconstruye por completo la zona pantanosa/canal junto a los hangares (`08` y `09`)
con materiales y modelos 3D reales de Poly Haven de alta densidad (cero bordes
cortados contra z18, cero franja verde lisa):
  1. Descarga texturas 2K Poly Haven (`forest_ground_04` tierra oscura con musgo,
     `grass_path_3` grama silvestre con tierra, `brown_mud_02`, `brown_mud_leaves_01`)
     y modelos 3D 2K (`grass_medium_02`, `nettle_plant`, `moss_01`).
  2. Usa raycast vertical real (`scene.ray_cast`) para detectar edificios, hangares,
     aceras, bancas y vías, evitando al 100% que el relieve o la maleza invadan
     estructuras o asfalto.
  3. Esculpe `Suelo_Canal_Pantanoso_Hangares` (120x64 quads, `X=[14..114], Y=[58..112]`)
     con borde exterior suavemente difuminado por Alpha a `z=-0.088 m` (sobre `z18=-0.10`),
     cauce central hundido hasta `-0.68 m` con agua turbia en pozas (`z=-0.58 m`) y
     shader PBR dual-escala de tierra con musgo + hojarasca + barro húmedo.
  4. Dispersa vía Geometry Nodes 4 capas densas de follaje 3D y maleza alta:
       - 4,500 alfombras 3D de grama (`_Tpl_PH_Carpet_IslasVerde` / `_Tpl_PH_Carpet_Pradera`)
       - 6,500 matas de grama alta silvestre (`grass_medium_02` + `_Tpl_PH_Grama_Hero`)
       - 1,600 plantas de maleza alta, ortigas, helechos y arbustos (`nettle_plant`,
         `M4_Veg_ph_fern_047`, `_Tpl_shrub_bush`, `_Tpl_shrub_bush.001`)
       - 450 grupos de musgo 3D (`moss_01`) en orillas húmedas.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
PH_MARSH_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "marsh_ground"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")
UA = {"User-Agent": "Mozilla/5.0"}

MARSH_TEX_IDS = {
    "moss_earth": "forest_ground_04",
    "grass_dirt": "grass_path_3",
    "mud": "brown_mud_02",
    "leaves": "brown_mud_leaves_01",
}
MARSH_MODEL_IDS = ("grass_medium_02", "nettle_plant", "moss_01")

X_MIN, X_MAX = 14.0, 114.0
Y_MIN, Y_MAX = 58.0, 112.0
HOLE_X0, HOLE_X1 = 23.0, 102.0
HOLE_Y0, HOLE_Y1 = 87.0, 100.5
WATER_Z = -0.48
BK_WATER_BLEND = PH_MARSH_DIR / "bk_water" / "pond_water.blend"


def _download_file(url: str, dst: Path, min_bytes: int = 2048, timeout: int = 90) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_size >= min_bytes:
        return
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        data = r.read()
    if len(data) < min_bytes:
        raise RuntimeError(f"Archivo demasiado pequeño ({len(data)} B): {url}")
    tmp = dst.with_suffix(dst.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(str(tmp), str(dst))
    print(f"[marsh_assets] DL {dst.name} ({len(data) / 1024.0:.1f} KB)", flush=True)


def prepare_assets() -> int:
    PH_MARSH_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {"textures": {}, "models": {}}

    for role, aid in MARSH_TEX_IDS.items():
        with urllib.request.urlopen(urllib.request.Request(f"https://api.polyhaven.com/files/{aid}", headers=UA), timeout=30) as r:
            meta = json.loads(r.read().decode("utf-8"))
        files = {"id": aid}
        for k, tag in (("Diffuse", "diff"), ("nor_gl", "nor"), ("Rough", "rough")):
            url = meta[k]["2k"]["jpg"]["url"]
            fname = f"{role}_{aid}_{tag}_2k.jpg"
            _download_file(url, PH_MARSH_DIR / fname, min_bytes=15_000)
            files[tag] = fname
        manifest["textures"][role] = files

    for mid in MARSH_MODEL_IDS:
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://api.polyhaven.com/files/{mid}", headers=UA), timeout=30) as r:
                meta = json.loads(r.read().decode("utf-8"))
            binfo = meta["blend"]["2k"]["blend"]
            mdir = PH_MARSH_DIR / mid
            bname = Path(binfo["url"]).name
            _download_file(binfo["url"], mdir / bname, min_bytes=10_000)
            for rel, inc in binfo.get("include", {}).items():
                _download_file(inc["url"], mdir / rel, min_bytes=1024)
            manifest["models"][mid] = f"{mid}/{bname}"
            print(f"[marsh_assets] Modelo 3D listo -> {mid}/{bname}", flush=True)
        except Exception as e:
            print(f"[marsh_assets] WARN modelo {mid} falló: {e}", flush=True)

    (PH_MARSH_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[marsh_assets] Todo listo -> {PH_MARSH_DIR}", flush=True)
    return 0


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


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


def _mix_node(nt: Any, data_type: str, blend_type: str = "MIX", loc: tuple[float, float] = (0, 0)) -> tuple[Any, Any, Any, Any, Any]:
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


def _load_and_pack(bpy: Any, fp: Path, colorspace: str) -> Any:
    img = bpy.data.images.get(fp.name) or bpy.data.images.load(str(fp), check_existing=True)
    img.colorspace_settings.name = colorspace
    if img.packed_file is None:
        img.pack()
    return img


def _cut_marsh_hole_in_ortho_mat(bpy: Any, mat_name: str) -> bool:
    """Recorta Alpha SOLO dentro del fondo del cauce [HOLE_X0..HOLE_X1] x [HOLE_Y0..HOLE_Y1]."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None or "Alpha" not in bsdf.inputs:
        return False
    for n in list(nt.nodes):
        if n.name.startswith("IUAC_MarshHole_"):
            nt.nodes.remove(n)

    bx, by = bsdf.location.x, bsdf.location.y
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = "IUAC_MarshHole_Geom"
    geom.location = (bx - 920, by - 520)

    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.name = "IUAC_MarshHole_Sep"
    sep.location = (bx - 740, by - 520)
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    subx = nt.nodes.new("ShaderNodeMath")
    subx.name = "IUAC_MarshHole_SubX"
    subx.operation = "SUBTRACT"
    subx.location = (bx - 560, by - 420)
    subx.inputs[1].default_value = 0.5 * (HOLE_X0 + HOLE_X1)
    nt.links.new(sep.outputs["X"], subx.inputs[0])

    absx = nt.nodes.new("ShaderNodeMath")
    absx.name = "IUAC_MarshHole_AbsX"
    absx.operation = "ABSOLUTE"
    absx.location = (bx - 400, by - 420)
    nt.links.new(subx.outputs["Value"], absx.inputs[0])

    mx = nt.nodes.new("ShaderNodeMapRange")
    mx.name = "IUAC_MarshHole_MapX"
    mx.clamp = True
    mx.location = (bx - 240, by - 420)
    hx = 0.5 * (HOLE_X1 - HOLE_X0)
    mx.inputs["From Min"].default_value = hx - 2.0
    mx.inputs["From Max"].default_value = hx
    mx.inputs["To Min"].default_value = 1.0
    mx.inputs["To Max"].default_value = 0.0
    nt.links.new(absx.outputs["Value"], mx.inputs["Value"])

    suby = nt.nodes.new("ShaderNodeMath")
    suby.name = "IUAC_MarshHole_SubY"
    suby.operation = "SUBTRACT"
    suby.location = (bx - 560, by - 620)
    suby.inputs[1].default_value = 0.5 * (HOLE_Y0 + HOLE_Y1)
    nt.links.new(sep.outputs["Y"], suby.inputs[0])

    absy = nt.nodes.new("ShaderNodeMath")
    absy.name = "IUAC_MarshHole_AbsY"
    absy.operation = "ABSOLUTE"
    absy.location = (bx - 400, by - 620)
    nt.links.new(suby.outputs["Value"], absy.inputs[0])

    my = nt.nodes.new("ShaderNodeMapRange")
    my.name = "IUAC_MarshHole_MapY"
    my.clamp = True
    my.location = (bx - 240, by - 620)
    hy = 0.5 * (HOLE_Y1 - HOLE_Y0)
    my.inputs["From Min"].default_value = hy - 1.8
    my.inputs["From Max"].default_value = hy
    my.inputs["To Min"].default_value = 1.0
    my.inputs["To Max"].default_value = 0.0
    nt.links.new(absy.outputs["Value"], my.inputs["Value"])

    mul = nt.nodes.new("ShaderNodeMath")
    mul.name = "IUAC_MarshHole_Mul"
    mul.operation = "MULTIPLY"
    mul.location = (bx - 80, by - 520)
    nt.links.new(mx.outputs["Result"], mul.inputs[0])
    nt.links.new(my.outputs["Result"], mul.inputs[1])

    inv = nt.nodes.new("ShaderNodeMath")
    inv.name = "IUAC_MarshHole_Inv"
    inv.operation = "SUBTRACT"
    inv.use_clamp = True
    inv.location = (bx + 60, by - 520)
    inv.inputs[0].default_value = 1.0
    nt.links.new(mul.outputs["Value"], inv.inputs[1])
    nt.links.new(inv.outputs["Value"], bsdf.inputs["Alpha"])

    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    print(f"[marsh] Recorte central Alpha aplicado -> {mat_name}", flush=True)
    return True


def _build_marsh_material(bpy: Any, assets_dir: Path, tex_manifest: dict[str, dict[str, str]]) -> Any:
    """
    Shader PBR World Space dual-escala de tierra con musgo + grama silvestre + barro húmedo.
    Incluye feather suave de Alpha en el perímetro exterior (via Vertex Color / Attribute `edge_alpha`)
    para fundirse con z18 con CERO bordes duros ni recortes marrones.
    """
    mat_nm = "Mat_Suelo_Canal_Pantanoso_SVBC"
    mat = bpy.data.materials.get(mat_nm) or bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    imgs = {}
    for role in ("moss_earth", "grass_dirt", "mud", "leaves"):
        for tag in ("diff", "nor", "rough"):
            cs = "sRGB" if tag == "diff" else "Non-Color"
            imgs[f"{role}_{tag}"] = _load_and_pack(bpy, assets_dir / tex_manifest[role][tag], cs)

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1320, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (980, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.34
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Alpha suave desde atributo `edge_alpha` en vértices (0 en bordes/edificios, 1 en el claro)
    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "edge_alpha"
    attr.location = (640, -680)
    nt.links.new(attr.outputs["Fac"], bsdf.inputs["Alpha"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1680, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-1420, 720)
    nt.links.new(geom.outputs["Position"], sep.inputs["Vector"])

    mp1 = nt.nodes.new("ShaderNodeMapping")
    mp1.location = (-1420, 120)
    mp1.inputs["Scale"].default_value = (0.55, 0.55, 0.55)
    nt.links.new(geom.outputs["Position"], mp1.inputs["Vector"])

    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.location = (-1420, -200)
    mp2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(41.0))
    mp2.inputs["Scale"].default_value = (0.24, 0.24, 0.24)
    nt.links.new(geom.outputs["Position"], mp2.inputs["Vector"])

    nz_tile = nt.nodes.new("ShaderNodeTexNoise")
    nz_tile.location = (-1420, 420)
    nz_tile.inputs["Scale"].default_value = 0.14
    nz_tile.inputs["Detail"].default_value = 6.0
    nz_tile.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], nz_tile.inputs["Vector"])

    nz_moss = nt.nodes.new("ShaderNodeTexNoise")
    nz_moss.location = (-1420, 960)
    nz_moss.inputs["Scale"].default_value = 0.22
    nz_moss.inputs["Detail"].default_value = 7.0
    nz_moss.inputs["Roughness"].default_value = 0.68
    nt.links.new(geom.outputs["Position"], nz_moss.inputs["Vector"])

    def dual_tex(key: str, y: float) -> Any:
        t1 = nt.nodes.new("ShaderNodeTexImage")
        t1.location = (-1120, y + 100)
        t1.image = imgs[key]
        nt.links.new(mp1.outputs["Vector"], t1.inputs["Vector"])
        t2 = nt.nodes.new("ShaderNodeTexImage")
        t2.location = (-1120, y - 100)
        t2.image = imgs[key]
        nt.links.new(mp2.outputs["Vector"], t2.inputs["Vector"])
        _, mf, m1, m2, mo = _mix_node(nt, "RGBA", "MIX", (-820, y))
        nt.links.new(nz_tile.outputs["Fac"], mf)
        nt.links.new(t1.outputs["Color"], m1)
        nt.links.new(t2.outputs["Color"], m2)
        return mo

    moss_d = dual_tex("moss_earth_diff", 740)
    moss_n = dual_tex("moss_earth_nor", -120)
    moss_r = dual_tex("moss_earth_rough", -560)
    gd_d = dual_tex("grass_dirt_diff", 420)
    gd_n = dual_tex("grass_dirt_nor", -340)
    mud_d = dual_tex("mud_diff", 100)
    mud_n = dual_tex("mud_nor", -800)
    mud_r = dual_tex("mud_rough", -1040)
    lv_d = dual_tex("leaves_diff", 1040)

    # Mezcla orgánica tierra con musgo + grama-tierra + hojarasca en superficie alta
    _, up1_f, up1_a, up1_b, up1_o = _mix_node(nt, "RGBA", "MIX", (-480, 620))
    nt.links.new(nz_moss.outputs["Fac"], up1_f)
    nt.links.new(moss_d, up1_a)
    nt.links.new(gd_d, up1_b)

    _, up2_f, up2_a, up2_b, up2_o = _mix_node(nt, "RGBA", "MIX", (-200, 740))
    up2_f.default_value = 0.28
    nt.links.new(up1_o, up2_a)
    nt.links.new(lv_d, up2_b)

    # Fondo húmedo del cauce (Z < -0.28 m) -> barro oscuro húmedo
    mr_trough = nt.nodes.new("ShaderNodeMapRange")
    mr_trough.clamp = True
    mr_trough.location = (-480, 340)
    mr_trough.inputs["From Min"].default_value = -0.48
    mr_trough.inputs["From Max"].default_value = -0.18
    nt.links.new(sep.outputs["Z"], mr_trough.inputs["Value"])

    hsv_mud = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_mud.location = (-480, 100)
    hsv_mud.inputs["Saturation"].default_value = 1.05
    hsv_mud.inputs["Value"].default_value = 0.50
    nt.links.new(mud_d, hsv_mud.inputs["Color"])

    _, col_f, col_a, col_b, col_o = _mix_node(nt, "RGBA", "MIX", (180, 480))
    nt.links.new(mr_trough.outputs["Result"], col_f)
    nt.links.new(hsv_mud.outputs["Color"], col_a)
    nt.links.new(up2_o, col_b)

    hsv_final = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_final.location = (560, 480)
    hsv_final.inputs["Saturation"].default_value = 1.06
    hsv_final.inputs["Value"].default_value = 0.78
    nt.links.new(col_o, hsv_final.inputs["Color"])
    nt.links.new(hsv_final.outputs["Color"], bsdf.inputs["Base Color"])

    # Roughness: barro húmedo (0.22..0.44) en fondo -> tierra/musgo mate (0.76..0.94) arriba
    mr_rm = nt.nodes.new("ShaderNodeMapRange")
    mr_rm.clamp = True
    mr_rm.location = (-420, -1040)
    mr_rm.inputs["To Min"].default_value = 0.22
    mr_rm.inputs["To Max"].default_value = 0.44
    nt.links.new(mud_r, mr_rm.inputs["Value"])

    mr_ru = nt.nodes.new("ShaderNodeMapRange")
    mr_ru.clamp = True
    mr_ru.location = (-420, -560)
    mr_ru.inputs["To Min"].default_value = 0.76
    mr_ru.inputs["To Max"].default_value = 0.94
    nt.links.new(moss_r, mr_ru.inputs["Value"])

    _, rf, ra, rb, ro = _mix_node(nt, "FLOAT", "MIX", (320, -680))
    nt.links.new(mr_trough.outputs["Result"], rf)
    nt.links.new(mr_rm.outputs["Result"], ra)
    nt.links.new(mr_ru.outputs["Result"], rb)
    nt.links.new(ro, bsdf.inputs["Roughness"])

    # Normal Map fuerte (1.50) + Bump orgánico (0.45)
    _, nu_f, nu_a, nu_b, nu_o = _mix_node(nt, "RGBA", "MIX", (-420, -220))
    nt.links.new(nz_moss.outputs["Fac"], nu_f)
    nt.links.new(moss_n, nu_a)
    nt.links.new(gd_n, nu_b)

    _, nf, na, nb, no = _mix_node(nt, "RGBA", "MIX", (80, -320))
    nt.links.new(mr_trough.outputs["Result"], nf)
    nt.links.new(mud_n, na)
    nt.links.new(nu_o, nb)

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (420, -320)
    nmap.inputs["Strength"].default_value = 1.50
    nt.links.new(no, nmap.inputs["Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (680, -360)
    bump.inputs["Strength"].default_value = 0.45
    bump.inputs["Distance"].default_value = 0.08
    nt.links.new(nz_moss.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(nmap.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat


def _build_water_material(bpy: Any, assets_dir: Path) -> Any:
    """Importa el material real `Pond Water` de BlenderKit (con respaldo procedural)."""
    bk_wp = assets_dir / "bk_water" / "pond_water.blend"
    if not bk_wp.is_file():
        bk_wp = BK_WATER_BLEND
    mat = None
    if bk_wp.is_file():
        try:
            old = bpy.data.materials.get("Pond Water")
            if old is not None:
                bpy.data.materials.remove(old, do_unlink=True)
            with bpy.data.libraries.load(str(bk_wp), link=False) as (df, dt):
                dt.materials = [m for m in df.materials if "pond" in m.lower() or "water" in m.lower()] or list(df.materials[:1])
            if dt.materials and dt.materials[0] is not None:
                mat = dt.materials[0]
                mat.name = "Mat_Agua_Canal_BlenderKit"
                nt = mat.node_tree
                # Ajustar tiling y brillo realista de agua pantanosa reflectante
                for n in nt.nodes:
                    if n.type == "MAPPING":
                        n.inputs["Scale"].default_value = (12.0, 2.4, 1.0)
                    elif n.type == "BSDF_PRINCIPLED":
                        tr = n.inputs.get("Transmission Weight") or n.inputs.get("Transmission")
                        if tr is not None:
                            tr.default_value = 0.32
                        n.inputs["IOR"].default_value = 1.333
                        coat = n.inputs.get("Coat Weight") or n.inputs.get("Clearcoat")
                        if coat is not None:
                            coat.default_value = 0.65
                        cr = n.inputs.get("Coat Roughness") or n.inputs.get("Clearcoat Roughness")
                        if cr is not None:
                            cr.default_value = 0.04
                    elif n.type == "TEX_IMAGE" and n.image is not None:
                        if n.image.packed_file is None:
                            try:
                                n.image.pack()
                            except Exception:
                                pass
                print(f"[marsh] Material de agua real BlenderKit cargado -> {bk_wp.name}", flush=True)
                return mat
        except Exception as e:
            print(f"[marsh] WARN falló carga de agua BlenderKit {bk_wp}: {e}", flush=True)

    # Respaldo físico translúcido oscuro
    mat_nm = "Mat_Agua_Canal_Pantanoso"
    mat = bpy.data.materials.get(mat_nm) or bpy.data.materials.new(mat_nm)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    bsdf.inputs["Base Color"].default_value = (0.018, 0.026, 0.014, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.05
    bsdf.inputs["IOR"].default_value = 1.333
    tr = bsdf.inputs.get("Transmission Weight") or bsdf.inputs.get("Transmission")
    if tr is not None:
        tr.default_value = 0.45
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _import_ph_foliage_collection(bpy: Any, blend_path: Path, col_name: str, parent_tpl_col: Any) -> Any:
    """Importa las variantes de un modelo Poly Haven (.blend) en una colección plantilla oculta."""
    col = bpy.data.collections.get(col_name)
    if col is not None:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col = bpy.data.collections.new(col_name)
        parent_tpl_col.children.link(col)

    with bpy.data.libraries.load(str(blend_path), link=False) as (df, dt):
        dt.objects = list(df.objects)

    kept = []
    for o in dt.objects:
        if o is None:
            continue
        if o.type == "MESH" and len(o.data.polygons) > 10 and "LOD1" not in o.name and "LOD2" not in o.name and "LOD3" not in o.name:
            o.parent = None
            o.location = (0.0, 0.0, 0.0)
            o.rotation_euler = (0.0, 0.0, 0.0)
            o.scale = (1.0, 1.0, 1.0)
            o.hide_viewport = True
            o.hide_render = True
            col.objects.link(o)
            kept.append(o)
        else:
            bpy.data.objects.remove(o, do_unlink=True)

    # Si todos tenían sufijo LOD, re-importar tomando los de mayor detalle (LOD0)
    if not kept:
        with bpy.data.libraries.load(str(blend_path), link=False) as (df, dt):
            dt.objects = list(df.objects)
        for o in dt.objects:
            if o is None:
                continue
            if o.type == "MESH" and len(o.data.polygons) > 10:
                o.parent = None
                o.location = (0.0, 0.0, 0.0)
                o.hide_viewport = True
                o.hide_render = True
                col.objects.link(o)
                kept.append(o)
            else:
                bpy.data.objects.remove(o, do_unlink=True)

    # Limitar a 8 variantes para memoria ligera
    for extra in kept[8:]:
        bpy.data.objects.remove(extra, do_unlink=True)
    kept = kept[:8]
    print(f"[marsh] Importado {col_name}: {len(kept)} variantes de {blend_path.name}", flush=True)
    return col if kept else None


def _create_gn_scatter(
    bpy: Any,
    pts_obj: Any,
    target_col: Any,
    smin: float,
    smax: float,
    seed: int,
    ng_name: str,
    pick_instance: bool = True,
) -> None:
    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "INPUT")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "OUTPUT")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-680, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (460, 0)

    n_rz = ng.nodes.new("FunctionNodeRandomValue")
    n_rz.data_type = "FLOAT"
    n_rz.location = (-440, -180)
    n_rz.inputs[2].default_value = 0.0
    n_rz.inputs[3].default_value = 2.0 * math.pi
    n_rz.inputs[8].default_value = seed

    n_comb = ng.nodes.new("ShaderNodeCombineXYZ")
    n_comb.location = (-220, -180)
    ng.links.new(n_rz.outputs[1], n_comb.inputs["Z"])

    n_sc = ng.nodes.new("FunctionNodeRandomValue")
    n_sc.data_type = "FLOAT"
    n_sc.location = (-440, -380)
    n_sc.inputs[2].default_value = smin
    n_sc.inputs[3].default_value = smax
    n_sc.inputs[8].default_value = seed + 29

    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (180, 0)
    n_iop.inputs["Pick Instance"].default_value = pick_instance
    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])

    n_src = ng.nodes.new("GeometryNodeCollectionInfo")
    n_src.location = (-220, 180)
    n_src.transform_space = "ORIGINAL"
    n_src.inputs["Collection"].default_value = target_col
    n_src.inputs["Separate Children"].default_value = pick_instance
    n_src.inputs["Reset Children"].default_value = pick_instance
    ng.links.new(n_src.outputs["Instances"], n_iop.inputs["Instance"])

    ng.links.new(n_comb.outputs["Vector"], n_iop.inputs["Rotation"])
    ng.links.new(n_sc.outputs[1], n_iop.inputs["Scale"])
    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])

    mod = pts_obj.modifiers.new(name=ng_name, type="NODES")
    mod.node_group = ng
    mod.show_viewport = False
    mod.show_render = True


def _collect_local_blockers(bpy: Any, Vector: Any) -> list[tuple[Any, Any, float, float, float, float]]:
    """Pre-filtra únicamente las mallas estructurales que intersectan [X_MIN..X_MAX]x[Y_MIN..Y_MAX] (~0.02s)."""
    blockers = []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or len(o.data.polygons) == 0:
            continue
        nm = o.name.lower()
        if any(k in nm for k in ("terreno_ortofoto", "horizonte_", "suelo_canal", "agua_canal", "veg_", "tree", "palm", "shrub", "grass", "grama", "fern", "calathea", "_tpl_")):
            continue
        bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
        xs = [p.x for p in bb]; ys = [p.y for p in bb]; zs = [p.z for p in bb]
        if max(xs) < X_MIN - 2.0 or min(xs) > X_MAX + 2.0 or max(ys) < Y_MIN - 2.0 or min(ys) > Y_MAX + 2.0:
            continue
        if max(zs) < -0.06:
            continue
        inv = o.matrix_world.inverted()
        blockers.append((o, inv, min(xs) - 0.8, max(xs) + 0.8, min(ys) - 0.8, max(ys) + 0.8))
    return blockers


def _is_blocked_by_structure(blockers: list[tuple[Any, Any, float, float, float, float]], x: float, y: float, Vector: Any) -> bool:
    """Raycast rápido SOLO contra mallas estructurales locales (~0.05s para toda la rejilla)."""
    orig_w = Vector((x, y, 30.0))
    end_w = Vector((x, y, -0.5))
    for o, inv, bx0, bx1, by0, by1 in blockers:
        if not (bx0 <= x <= bx1 and by0 <= y <= by1):
            continue
        o_l = inv @ orig_w
        d_l = (inv @ end_w) - o_l
        ln = d_l.length
        if ln < 1e-6:
            continue
        hit, loc_l, _nor, _idx = o.ray_cast(o_l, d_l / ln, distance=ln)
        if hit:
            loc_w = o.matrix_world @ loc_l
            if loc_w.z > -0.06:
                return True
    return False


def _sample_creek_z(x: float, y: float, noise_fn: Any, Vector: Any, open_mask: float) -> float:
    """Elevación natural: borde exterior a -0.088m (sobre z18=-0.10), cauce central hundido a -0.68m."""
    # Máscara interior de la depresión (estrictamente dentro de HOLE_X/Y donde z18 está recortado)
    hx = min(_smoothstep(HOLE_X0 + 1.5, HOLE_X0 + 6.5, x), _smoothstep(HOLE_X1 - 1.5, HOLE_X1 - 6.5, x))
    hy = min(_smoothstep(HOLE_Y0 + 0.5, HOLE_Y0 + 3.5, y), _smoothstep(HOLE_Y1 - 0.5, HOLE_Y1 - 3.5, y))
    in_hole = hx * hy * open_mask

    yc = 93.8 + 2.4 * math.sin(x * 0.085)
    trench = 1.0 - _smoothstep(1.4, 5.8, abs(y - yc))
    n1 = noise_fn.fractal(Vector((x * 0.14, y * 0.14, 1.9)), 1.0, 2.0, 3)
    n2 = noise_fn.noise(Vector((x * 0.42, y * 0.42, 4.1)))

    # Fuera del hueco central: solo micro-relieve suave por encima de z18 (-0.088 .. -0.02 m)
    outer_micro = 0.032 * max(0.0, 0.5 + 0.5 * n1) * open_mask
    # Dentro del hueco central: cauce hundido natural hasta -0.68 m
    trench_depth = (-0.64 * trench + 0.10 * n1 + 0.04 * n2) * in_hole
    return -0.088 + outer_micro + trench_depth


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore
    from mathutils import Vector, noise  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    assets_dir = Path(args.assets_dir).resolve()
    manifest = json.loads((assets_dir / "manifest.json").read_text(encoding="utf-8"))

    print(f"[marsh] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = in_blend.stat().st_size / 1048576.0

    # Limpiar colección previa ANTES del raycast para no chocar consigo misma
    col_name = "Realismo_Canal_Pantanoso_SVBC"
    col = bpy.data.collections.get(col_name)
    if col is not None:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col = bpy.data.collections.new(col_name)
        bpy.context.scene.collection.children.link(col)

    tpl_root = bpy.data.collections.get("_Tpl_Marsh_Foliage")
    if tpl_root is not None:
        for ch in list(tpl_root.children):
            for o in list(ch.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(ch)
        for o in list(tpl_root.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        tpl_root = bpy.data.collections.new("_Tpl_Marsh_Foliage")
        bpy.context.scene.collection.children.link(tpl_root)
    tpl_root.hide_render = False
    tpl_root.hide_viewport = False

    bpy.context.view_layer.update()
    blockers = _collect_local_blockers(bpy, Vector)
    print(f"[marsh] Estructuras locales protegidas ({len(blockers)}): {[b[0].name for b in blockers[:10]]}", flush=True)

    # 1. Pre-calcular mapa de claros libres (raycast solo contra estructuras locales, < 0.2s)
    nx, ny = 120, 64
    open_grid = [[1.0] * (nx + 1) for _ in range(ny + 1)]
    for iy in range(ny + 1):
        y = Y_MIN + (Y_MAX - Y_MIN) * (iy / ny)
        for ix in range(nx + 1):
            x = X_MIN + (X_MAX - X_MIN) * (ix / nx)
            if _is_blocked_by_structure(blockers, x, y, Vector):
                open_grid[iy][ix] = 0.0

    # Suavizado 2 pasadas para feather limpio alrededor de edificios/aceras/hangar
    smooth_grid = [row[:] for row in open_grid]
    for _ in range(3):
        nxt = [row[:] for row in smooth_grid]
        for iy in range(1, ny):
            for ix in range(1, nx):
                if open_grid[iy][ix] == 0.0:
                    nxt[iy][ix] = 0.0
                else:
                    s = (
                        smooth_grid[iy][ix] * 2.0
                        + smooth_grid[iy - 1][ix] + smooth_grid[iy + 1][ix]
                        + smooth_grid[iy][ix - 1] + smooth_grid[iy][ix + 1]
                        + smooth_grid[iy - 1][ix - 1] + smooth_grid[iy + 1][ix + 1]
                        + smooth_grid[iy - 1][ix + 1] + smooth_grid[iy + 1][ix - 1]
                    ) / 10.0
                    nxt[iy][ix] = s
        smooth_grid = nxt

    def lookup_open(x: float, y: float) -> float:
        fx = (x - X_MIN) / (X_MAX - X_MIN) * nx
        fy = (y - Y_MIN) / (Y_MAX - Y_MIN) * ny
        ix = max(0, min(nx, int(round(fx))))
        iy = max(0, min(ny, int(round(fy))))
        return smooth_grid[iy][ix]

    # 2. Recortar Alpha SOLO dentro del fondo central del cauce en z18/z19
    for m_nm in ("Mat_M4_Terreno_IUAC_z18_PBR", "Mat_M4_Terreno_IUAC_z19_PBR"):
        _cut_marsh_hole_in_ortho_mat(bpy, m_nm)

    # 3. Construir malla 120x64 del suelo pantanoso con atributo `edge_alpha` suave
    bm = bmesh.new()
    vgrid = []
    alpha_vals = []
    min_z, max_z = 99.0, -99.0
    for iy in range(ny + 1):
        y = Y_MIN + (Y_MAX - Y_MIN) * (iy / ny)
        row = []
        for ix in range(nx + 1):
            x = X_MIN + (X_MAX - X_MIN) * (ix / nx)
            om = smooth_grid[iy][ix]
            # Feather perimetral de 3.5 m en los 4 bordes exteriores
            ex = min(_smoothstep(X_MIN, X_MIN + 3.5, x), _smoothstep(X_MAX, X_MAX - 3.5, x))
            ey = min(_smoothstep(Y_MIN, Y_MIN + 3.5, y), _smoothstep(Y_MAX, Y_MAX - 3.5, y))
            edge_a = ex * ey * om
            z = _sample_creek_z(x, y, noise, Vector, om)
            in_tr = (HOLE_X0 <= x <= HOLE_X1) and (HOLE_Y0 <= y <= HOLE_Y1)
            if not in_tr:
                if edge_a <= 0.10 or z < -0.105:
                    z = -0.140
                    edge_a = 0.0
                else:
                    z = -0.0740  # +12 mm sobre z19 (-0.086) y -13 mm bajo Suelo_Terroso (-0.061)
            min_z = min(min_z, z)
            max_z = max(max_z, z)
            row.append(bm.verts.new((x, y, z)))
            alpha_vals.append(edge_a)
        vgrid.append(row)

    for iy in range(ny):
        for ix in range(nx):
            verts_q = [vgrid[iy][ix], vgrid[iy][ix + 1], vgrid[iy + 1][ix + 1], vgrid[iy + 1][ix]]
            wzs = [v.co.z for v in verts_q]
            cx = 0.25 * sum(v.co.x for v in verts_q)
            cy = 0.25 * sum(v.co.y for v in verts_q)
            in_tr_f = (HOLE_X0 <= cx <= HOLE_X1) and (HOLE_Y0 <= cy <= HOLE_Y1)
            if (not in_tr_f) and any(zv <= -0.105 for zv in wzs):
                continue
            f = bm.faces.new(verts_q)
            f.smooth = True

    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    mesh = bpy.data.meshes.new("Suelo_Canal_Pantanoso_Hangares_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    # Escribir atributo FLOAT `edge_alpha` en vértices (compatible 3.6 y 4.5)
    attr = mesh.attributes.new(name="edge_alpha", type="FLOAT", domain="POINT")
    attr.data.foreach_set("value", alpha_vals)

    mat_marsh = _build_marsh_material(bpy, assets_dir, manifest["textures"])
    mesh.materials.append(mat_marsh)
    mesh.update()
    col.objects.link(bpy.data.objects.new("Suelo_Canal_Pantanoso_Hangares", mesh))
    print(f"[marsh] Suelo pantanoso 3D: {len(mesh.polygons):,} polys | z=[{min_z:.2f}, {max_z:.2f}] m", flush=True)

    # 4. Lámina de agua real BlenderKit subdividida (48x14 con UVMap exacto en pozas hondas)
    bm_w = bmesh.new()
    wnx, wny = 48, 14
    wx0, wx1 = HOLE_X0 + 1.5, HOLE_X1 - 1.5
    wy0, wy1 = HOLE_Y0 + 0.5, HOLE_Y1 - 0.5
    wgrid = []
    for iy in range(wny + 1):
        vy = wy0 + (wy1 - wy0) * (iy / wny)
        wrow = []
        for ix in range(wnx + 1):
            vx = wx0 + (wx1 - wx0) * (ix / wnx)
            wrow.append(bm_w.verts.new((vx, vy, WATER_Z)))
        wgrid.append(wrow)
    uv_w = bm_w.loops.layers.uv.new("UVMap")
    for iy in range(wny):
        for ix in range(wnx):
            f = bm_w.faces.new([wgrid[iy][ix], wgrid[iy][ix + 1], wgrid[iy + 1][ix + 1], wgrid[iy + 1][ix]])
            f.smooth = True
            uvs = [
                (ix / wnx, iy / wny),
                ((ix + 1) / wnx, iy / wny),
                ((ix + 1) / wnx, (iy + 1) / wny),
                (ix / wnx, (iy + 1) / wny),
            ]
            for lp, uv in zip(f.loops, uvs):
                lp[uv_w].uv = uv
    bm_w.normal_update()
    for f in bm_w.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    mw = bpy.data.meshes.new("Agua_Canal_Pantanoso_Hangares_Mesh")
    bm_w.to_mesh(mw)
    bm_w.free()
    mw.materials.append(_build_water_material(bpy, assets_dir))
    mw.update()
    col.objects.link(bpy.data.objects.new("Agua_Canal_Pantanoso_Hangares", mw))

    # 5. Importar modelos 3D Poly Haven recién descargados (grass_medium_02, nettle_plant, moss_01)
    ph_cols: dict[str, Any] = {}
    for mid, rel in manifest.get("models", {}).items():
        bp = assets_dir / rel
        if bp.is_file():
            c_imp = _import_ph_foliage_collection(bpy, bp, f"_Tpl_Marsh_{mid}", tpl_root)
            if c_imp is not None:
                ph_cols[mid] = c_imp

    # Crear colección combinada de maleza alta (nettle_plant + helechos + arbustos shrub_02/04)
    weeds_col = bpy.data.collections.new("_Tpl_Marsh_MalezaAlta")
    tpl_root.children.link(weeds_col)
    if "nettle_plant" in ph_cols:
        for o in list(ph_cols["nettle_plant"].objects)[:5]:
            cp = o.copy()
            cp.hide_viewport = True
            cp.hide_render = True
            weeds_col.objects.link(cp)
    for cname in ("_Tpl_shrub_bush", "_Tpl_shrub_bush.001", "_Tpl_M3_shrub_02_b"):
        c_ex = bpy.data.collections.get(cname)
        if c_ex is not None:
            for o in c_ex.objects:
                if o.type == "MESH" and "shrub" in o.name.lower():
                    cp = o.copy()
                    cp.parent = None
                    cp.location = (0.0, 0.0, 0.0)
                    cp.hide_viewport = True
                    cp.hide_render = True
                    weeds_col.objects.link(cp)
    fern_ex = bpy.data.objects.get("M4_Veg_ph_fern_047")
    if fern_ex is not None and fern_ex.type == "MESH":
        cp = fern_ex.copy()
        cp.parent = None
        cp.location = (0.0, 0.0, 0.0)
        cp.hide_viewport = True
        cp.hide_render = True
        weeds_col.objects.link(cp)

    # 6. Generar puntos para las 4 capas de alta densidad (100% libres de edificios/aceras/hangar)
    rng = random.Random(2028)

    def sample_points(n_target: int, z_min: float, z_max: float, min_open: float, clump_bias: bool = False) -> list[tuple[float, float, float]]:
        pts = []
        tries = 0
        max_tries = n_target * 14
        while len(pts) < n_target and tries < max_tries:
            tries += 1
            x = rng.uniform(X_MIN + 1.8, X_MAX - 1.8)
            y = rng.uniform(Y_MIN + 1.8, Y_MAX - 1.8)
            om = lookup_open(x, y)
            if om < min_open:
                continue
            z = _sample_creek_z(x, y, noise, Vector, om)
            if not (z_min <= z <= z_max):
                continue
            if clump_bias:
                nv = 0.5 + 0.5 * noise.noise(Vector((x * 0.22, y * 0.22, 7.3)))
                if rng.random() > (nv ** 1.4):
                    continue
            pts.append((x, y, z - 0.02))
        return pts

    # Capa 1: 4,500 alfombras 3D de grama verde frondosa (_Tpl_PH_Carpet_IslasVerde / Pradera)
    carpet_col = bpy.data.collections.get("_Tpl_PH_Carpet_IslasVerde") or bpy.data.collections.get("_Tpl_PH_Carpet_Pradera")
    if carpet_col is not None:
        pts_c = sample_points(4500, -0.44, 0.10, min_open=0.72, clump_bias=False)
        mc = bpy.data.meshes.new("Veg_Alfombra_Pantanosa_Pts")
        mc.from_pydata(pts_c, [], [])
        mc.update()
        oc = bpy.data.objects.new("Vegetacion_Alfombra_Pantanosa", mc)
        col.objects.link(oc)
        _create_gn_scatter(bpy, oc, carpet_col, 0.90, 1.50, 301, "GN_Veg_Alfombra_Pantanosa", pick_instance=True)
        print(f"[marsh] Capa 1 Alfombra grama 3D: {len(pts_c):,} ({carpet_col.name})", flush=True)

    # Capa 2: 7,500 matas de grama alta silvestre (incluyendo 1,000 extra abrazando la orilla del agua)
    tall_grass_col = ph_cols.get("grass_medium_02") or bpy.data.collections.get("_Tpl_PH_Grama_Hero")
    if tall_grass_col is not None:
        pts_g = sample_points(6500, -0.50, 0.10, min_open=0.68, clump_bias=True)
        pts_shore = sample_points(1000, -0.54, -0.34, min_open=0.64, clump_bias=False)
        pts_g.extend(pts_shore)
        mg = bpy.data.meshes.new("Veg_GramaAlta_Pantanosa_Pts")
        mg.from_pydata(pts_g, [], [])
        mg.update()
        og = bpy.data.objects.new("Vegetacion_GramaAlta_Pantanosa", mg)
        col.objects.link(og)
        _create_gn_scatter(bpy, og, tall_grass_col, 0.95, 2.05, 409, "GN_Veg_GramaAlta_Pantanosa", pick_instance=True)
        print(f"[marsh] Capa 2 Grama alta silvestre + orillas: {len(pts_g):,} ({tall_grass_col.name})", flush=True)

    # Capa 3: 1,600 plantas de maleza alta, ortigas, helechos y arbustos tupidos
    if len(weeds_col.objects) > 0:
        pts_w = sample_points(1600, -0.56, 0.08, min_open=0.66, clump_bias=True)
        mw_p = bpy.data.meshes.new("Veg_MalezaAlta_Pantanosa_Pts")
        mw_p.from_pydata(pts_w, [], [])
        mw_p.update()
        ow = bpy.data.objects.new("Vegetacion_MalezaAlta_Pantanosa", mw_p)
        col.objects.link(ow)
        _create_gn_scatter(bpy, ow, weeds_col, 0.80, 1.85, 521, "GN_Veg_MalezaAlta_Pantanosa", pick_instance=True)
        print(f"[marsh] Capa 3 Maleza alta y arbustos: {len(pts_w):,} ({len(weeds_col.objects)} especies)", flush=True)

    # Capa 4: 450 grupos de musgo 3D en las orillas bajas húmedas
    if "moss_01" in ph_cols:
        pts_m = sample_points(450, -0.58, -0.08, min_open=0.62, clump_bias=True)
        mm_p = bpy.data.meshes.new("Veg_Musgo3D_Pantanosa_Pts")
        mm_p.from_pydata(pts_m, [], [])
        mm_p.update()
        om_ = bpy.data.objects.new("Vegetacion_Musgo3D_Pantanosa", mm_p)
        col.objects.link(om_)
        _create_gn_scatter(bpy, om_, ph_cols["moss_01"], 0.95, 1.85, 613, "GN_Veg_Musgo3D_Pantanosa", pick_instance=True)
        print(f"[marsh] Capa 4 Musgo 3D: {len(pts_m):,} grupos", flush=True)

    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print(f"[marsh] WARN pack_all: {e}", flush=True)

    unpacked = [img.name for img in bpy.data.images if img.source == "FILE" and img.packed_file is None and img.users > 0]
    webp_imgs = [img.name for img in bpy.data.images if img.name.lower().endswith(".webp") or (img.filepath and img.filepath.lower().endswith(".webp"))]
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = out_blend.stat().st_size / 1048576.0
    print(f"[marsh] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | unpacked={len(unpacked)} | webp={len(webp_imgs)} | {time.time() - t0:.1f}s", flush=True)
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    assets_dir = Path(args.assets_dir).resolve() if args.assets_dir else PH_MARSH_DIR
    m_p = assets_dir / "manifest.json"
    need_prep = True
    if m_p.is_file():
        try:
            d = json.loads(m_p.read_text(encoding="utf-8"))
            if "textures" in d and "moss_earth" in d["textures"] and "models" in d:
                need_prep = False
        except Exception:
            pass
    if need_prep:
        prepare_assets()

    with tempfile.TemporaryDirectory(prefix="iuac_marsh_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker",
            "--input", str(in_blend),
            "--output", str(tmp_out),
            "--assets-dir", str(assets_dir),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            return 1
        part = in_blend.with_name(f"{in_blend.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(in_blend))
        print(f"[controller] Guardado atómico -> {in_blend} ({in_blend.stat().st_size / 1048576.0:.1f} MB)", flush=True)
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--prepare-assets", action="store_true")
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    p.add_argument("--assets-dir", default=str(PH_MARSH_DIR))
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.prepare_assets:
        raise SystemExit(prepare_assets())
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
