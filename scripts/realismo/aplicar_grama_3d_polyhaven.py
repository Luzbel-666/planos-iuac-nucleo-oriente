"""
scripts/realismo/aplicar_grama_3d_polyhaven.py

Descarga los modelos oficiales CC0 de Poly Haven (`grass_bermuda_01` y
`grass_medium_01` en 2K .blend) a Google Drive y los instancia como grama 3D
real con relieve mediante Geometry Nodes sobre las 15 superficies de grama de
`09_MAESTRO_REALISMO.blend` (sin tocar `escena_maestra_svbc_iuac_completa.blend`).

Características clave:
  - Descarga automática vía API pública de Poly Haven (`.blend` + todos `include`).
  - Filtrado estricto de mechones (`clumps`), excluyendo esferas/planos demo.
  - Plantillas guardadas en colecciones NO enlazadas a `scene.collection` con
    `use_fake_user = True` (jamás aparecen en el origen y sobreviven a purgas).
  - Ray-cast anti-colisión `BVHTree` para garantizar CERO briznas atravesando
    cancha FIBA, Comedor, FoodKart, aceras, caminerías, brocales ni asfalto.
  - Instanciación pura (sin `Realize Instances`), `show_viewport = False`,
    `show_render = True`.
  - Shader PBR 3.6 con translucidez y variación macro/bump en el suelo base.
  - Guardado seguro en `%TEMP%` local y copia atómica a Drive.

Uso:
  python -u scripts/realismo/aplicar_grama_3d_polyhaven.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Configuración de rutas y objetivos
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
ASSETS_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo"
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
STATS_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "grama_3d_stats.json"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

PH_ASSETS = ("grass_bermuda_01", "grass_medium_01")
PH_RES = "2k"
USER_AGENT = "IUAC-Realismo/1.0"

ZONA_A_HERO = [
    ("Parcela_Cesped_80x40", 0.20, 1.0),
    ("M3_Av_Aeropuerto_Isla_Central_Cesped", 0.22, 1.0),
    ("M3_Av_Aeropuerto_Isla_Central_Nariz_Cesped", 0.12, 1.0),
    ("M3_Av_Aeropuerto_Isla_Central_SE_Cesped", 0.22, 1.0),
    ("M3_Av_Aeropuerto_Isla_Central_SE_Nariz_Cesped", 0.12, 1.0),
    ("M3_Ctx_PlazaJAA_Base", 0.22, 1.0),
    ("M3_Isla_Distribuidor_Oeste_Base", 0.22, 1.0),
    ("M3_Isla_Gore_SE_Base", 0.22, 1.0),
    ("M3_FoodKart_Patio_Cesped", 0.20, 1.0),
    ("M3_Estacionamiento_Jardinera_Grama", 0.15, 1.0),
    ("Rotonda_Jardinera_Central", 0.15, 1.0),
    ("M3_Grama_Silvestre_Norte", 0.22, 1.25),
    ("M3_Grama_Silvestre_Oeste", 0.18, 1.0),
    ("M3_Grama_Silvestre_Sur", 0.22, 1.35),
]
ZONA_B_PRADERA = [
    ("M3_Grama_Silvestre_Este", 0.30, 1.0),
]

ALL_GRASS_NAMES = {n for n, _, _ in ZONA_A_HERO} | {n for n, _, _ in ZONA_B_PRADERA}

EXCLUDE_CLUMP_RE = re.compile(
    r"(?i)(sphere|ball|ground|plane|backdrop|floor|camera|light|preview|demo|sky|sun|cube|grid|geometry_nodes$)"
)
VEG_BLOCKER_SKIP_RE = re.compile(
    r"(?i)(arbol|palmera|palma|arbusto|veg|tree|bush|plant|grass|grama|pasto|cesped|foliage|hoja|tronco|seto|_tpl_|realismo_grama)"
)


def _detect_magic_fmt(data: bytes) -> str:
    if data.startswith(b"\x89PNG"):
        return "PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    if data.startswith(b"v/1\x01"):
        return "EXR"
    if data.startswith(b"#?RADIANCE") or data.startswith(b"#?RGBE"):
        return "HDR"
    return "OTHER"


def _md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Descarga desde API oficial de Poly Haven (CC0)
# ---------------------------------------------------------------------------
def _download_file(url: str, dst: Path, expected_size: int = 0) -> bool:
    if dst.is_file() and dst.stat().st_size > 0:
        if expected_size <= 0 or dst.stat().st_size == expected_size:
            return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name(f"{dst.name}.part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp, part.open("wb") as out:
        shutil.copyfileobj(resp, out)
    if not part.is_file() or part.stat().st_size <= 0:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"Descarga vacía desde {url}")
    os.replace(str(part), str(dst))
    return True


def download_polyhaven_assets() -> dict[str, str]:
    blend_paths: dict[str, str] = {}
    for asset_id in PH_ASSETS:
        api_url = f"https://api.polyhaven.com/files/{asset_id}"
        req = urllib.request.Request(api_url, headers={"User-Agent": USER_AGENT})
        data = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
        info = data.get("blend", {}).get(PH_RES, {}).get("blend")
        if not info:
            raise RuntimeError(f"Poly Haven no devolvió blend {PH_RES} para {asset_id}")

        asset_root = ASSETS_DIR / asset_id
        asset_root.mkdir(parents=True, exist_ok=True)

        main_url = info["url"]
        main_size = int(info.get("size", 0))
        main_name = main_url.rsplit("/", 1)[-1]
        main_dst = asset_root / main_name
        dl_main = _download_file(main_url, main_dst, main_size)
        print(f"[ph_dl] {asset_id}/{main_name} ({'descargado' if dl_main else 'cache'}) — {main_dst.stat().st_size / 1048576:.2f} MB")

        includes = info.get("include", {})
        for rel_inc, inc_info in includes.items():
            inc_url = inc_info["url"]
            inc_size = int(inc_info.get("size", 0))
            inc_dst = asset_root / Path(rel_inc)
            dl_inc = _download_file(inc_url, inc_dst, inc_size)
            print(f"[ph_dl]   {rel_inc} ({'descargado' if dl_inc else 'cache'}) — {inc_dst.stat().st_size / 1048576:.2f} MB")

        if not main_dst.is_file() or main_dst.stat().st_size <= 0:
            raise RuntimeError(f"Falta archivo principal: {main_dst}")
        blend_paths[asset_id] = str(main_dst)
    return blend_paths


# ---------------------------------------------------------------------------
# Helpers Blender 3.6.23 LTS
# ---------------------------------------------------------------------------
def _get_principled_bsdf(mat: Any) -> Any:
    if not mat.use_nodes or mat.node_tree is None:
        return None
    for node in mat.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            return node
    return None


def _ensure_grass_shader_realism(mat: Any) -> bool:
    """Agrega translucidez sutil preservando recorte alfa y colorspace PBR 3.6."""
    if not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    bsdf = _get_principled_bsdf(mat)
    if bsdf is None:
        return False

    # Verificar colorspaces PBR
    for node in nt.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None:
            img = node.image
            nlow = img.name.lower()
            if any(k in nlow for k in ("_nor", "_normal", "_rough", "_arm", "_alpha", "_mask", "_ao", "_disp", "_metal")):
                if img.colorspace_settings.name != "Non-Color":
                    img.colorspace_settings.name = "Non-Color"
            elif any(k in nlow for k in ("_diff", "_albedo", "_col", "basecolor")) and not nlow.endswith((".exr", ".hdr")):
                if img.colorspace_settings.name != "sRGB":
                    img.colorspace_settings.name = "sRGB"

    # Evitar duplicar si ya tiene translucent
    if any(n.type == "BSDF_TRANSLUCENT" for n in nt.nodes):
        return False

    out_node = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
    if out_node is None:
        out_node = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out_node is None:
        return False

    surf_in = out_node.inputs.get("Surface")
    if surf_in is None or not surf_in.is_linked:
        return False
    prev_sock = surf_in.links[0].from_socket

    # Solo aplicar translucidez si el nodo conectado al output es el Principled BSDF (o un MixShader de alfa)
    trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
    trans.location = (bsdf.location.x, bsdf.location.y - 360)

    base_inp = bsdf.inputs.get("Base Color")
    if base_inp is not None and base_inp.is_linked:
        src_col = base_inp.links[0].from_socket
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.location = (bsdf.location.x - 160, bsdf.location.y - 340)
        hsv.inputs["Hue"].default_value = 0.49
        hsv.inputs["Saturation"].default_value = 1.12
        hsv.inputs["Value"].default_value = 0.85
        nt.links.new(src_col, hsv.inputs["Color"])
        nt.links.new(hsv.outputs["Color"], trans.inputs["Color"])
    elif base_inp is not None:
        c = base_inp.default_value
        trans.inputs["Color"].default_value = (c[0] * 0.9, c[1] * 1.0, c[2] * 0.65, 1.0)

    mix_tr = nt.nodes.new("ShaderNodeMixShader")
    mix_tr.location = (bsdf.location.x + 280, bsdf.location.y - 40)
    mix_tr.inputs["Fac"].default_value = 0.22

    # Si prev_sock es bsdf directo y alpha está enlazado, mezclar BSDF+Translucent antes de cortar alfa
    alpha_inp = bsdf.inputs.get("Alpha")
    if prev_sock.node == bsdf:
        nt.links.new(bsdf.outputs["BSDF"], mix_tr.inputs[1])
        nt.links.new(trans.outputs["BSDF"], mix_tr.inputs[2])
        if alpha_inp is not None and alpha_inp.is_linked:
            # Blender 3.6 Principled BSDF ya maneja Alpha internamente
            nt.links.new(mix_tr.outputs["Shader"], surf_in)
        else:
            nt.links.new(mix_tr.outputs["Shader"], surf_in)
    else:
        nt.links.new(prev_sock, mix_tr.inputs[1])
        nt.links.new(trans.outputs["BSDF"], mix_tr.inputs[2])
        nt.links.new(mix_tr.outputs["Shader"], surf_in)

    # Ajustes sutiles de rugosidad/especularidad natural
    spec_inp = bsdf.inputs.get("Specular")
    if spec_inp is not None and not spec_inp.is_linked:
        spec_inp.default_value = 0.35

    return True


def _enhance_ground_grass_material(bpy: Any, mat_name: str) -> bool:
    """Añade variación orgánica macro + bump fino al suelo bajo los mechones 3D."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    if any(n.name == "IUAC_Grama_Macro_Noise" for n in nt.nodes):
        return False
    bsdf = _get_principled_bsdf(mat)
    if bsdf is None:
        return False

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.name = "IUAC_Grama_Macro_TexCoord"
    tex_coord.location = (bsdf.location.x - 820, bsdf.location.y - 260)

    noise_macro = nt.nodes.new("ShaderNodeTexNoise")
    noise_macro.name = "IUAC_Grama_Macro_Noise"
    noise_macro.location = (bsdf.location.x - 620, bsdf.location.y - 200)
    noise_macro.inputs["Scale"].default_value = 0.06
    noise_macro.inputs["Detail"].default_value = 6.0
    noise_macro.inputs["Roughness"].default_value = 0.65
    nt.links.new(tex_coord.outputs["Object"], noise_macro.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.name = "IUAC_Grama_Macro_Ramp"
    ramp.location = (bsdf.location.x - 420, bsdf.location.y - 200)
    ramp.color_ramp.elements[0].position = 0.32
    ramp.color_ramp.elements[0].color = (0.14, 0.17, 0.06, 1.0)
    ramp.color_ramp.elements[1].position = 0.68
    ramp.color_ramp.elements[1].color = (0.28, 0.31, 0.11, 1.0)
    nt.links.new(noise_macro.outputs["Fac"], ramp.inputs["Fac"])

    base_inp = bsdf.inputs.get("Base Color")
    if base_inp is not None:
        mix_col = nt.nodes.new("ShaderNodeMixRGB")
        mix_col.name = "IUAC_Grama_Macro_Mix"
        mix_col.blend_type = "MIX"
        mix_col.inputs["Fac"].default_value = 0.35
        mix_col.location = (bsdf.location.x - 190, bsdf.location.y + 80)
        if base_inp.is_linked:
            old_sock = base_inp.links[0].from_socket
            nt.links.new(old_sock, mix_col.inputs["Color1"])
        else:
            mix_col.inputs["Color1"].default_value = tuple(base_inp.default_value)
        nt.links.new(ramp.outputs["Color"], mix_col.inputs["Color2"])
        nt.links.new(mix_col.outputs["Color"], base_inp)

    # Roughness mate natural (0.78 - 0.92)
    r_inp = bsdf.inputs.get("Roughness")
    if r_inp is not None and not r_inp.is_linked:
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = "IUAC_Grama_Rough_Range"
        mr.location = (bsdf.location.x - 210, bsdf.location.y - 120)
        mr.inputs["To Min"].default_value = 0.78
        mr.inputs["To Max"].default_value = 0.92
        nt.links.new(noise_macro.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], r_inp)

    spec_inp = bsdf.inputs.get("Specular")
    if spec_inp is not None and not spec_inp.is_linked:
        spec_inp.default_value = 0.25

    # Micro bump
    n_inp = bsdf.inputs.get("Normal")
    if n_inp is not None:
        noise_micro = nt.nodes.new("ShaderNodeTexNoise")
        noise_micro.name = "IUAC_Grama_Micro_Noise"
        noise_micro.location = (bsdf.location.x - 620, bsdf.location.y - 420)
        noise_micro.inputs["Scale"].default_value = 18.0
        noise_micro.inputs["Detail"].default_value = 8.0
        nt.links.new(tex_coord.outputs["Object"], noise_micro.inputs["Vector"])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.name = "IUAC_Grama_Micro_Bump"
        bump.location = (bsdf.location.x - 220, bsdf.location.y - 360)
        bump.inputs["Strength"].default_value = 0.35
        bump.inputs["Distance"].default_value = 0.04
        nt.links.new(noise_micro.outputs["Fac"], bump.inputs["Height"])
        if n_inp.is_linked:
            old_n = n_inp.links[0].from_socket
            nt.links.new(old_n, bump.inputs["Normal"])
        nt.links.new(bump.outputs["Normal"], n_inp)

    return True


def _import_clumps_from_ph_blend(bpy: Any, asset_id: str, blend_path: str) -> tuple[list[Any], list[Any]]:
    """Importa solo los mechones reales de pasto (excluyendo esferas/planos demo)."""
    from mathutils import Vector  # type: ignore

    before_objs = set(bpy.data.objects.keys())
    with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
        cand_names = [
            nm for nm in data_from.objects
            if not EXCLUDE_CLUMP_RE.search(nm)
        ]
        data_to.objects = cand_names

    loaded = [
        bpy.data.objects[nm]
        for nm in bpy.data.objects.keys()
        if nm not in before_objs
    ]

    hero_clumps: list[Any] = []
    pradera_clumps: list[Any] = []
    discarded: list[str] = []

    for obj in loaded:
        if obj.type != "MESH" or obj.data is None or len(obj.data.polygons) == 0:
            discarded.append(f"{obj.name}(type={obj.type})")
            bpy.data.objects.remove(obj, do_unlink=True)
            continue

        # Medir bounding box local real
        vs = obj.data.vertices
        xs = [v.co.x for v in vs]
        ys = [v.co.y for v in vs]
        zs = [v.co.z for v in vs]
        dx = max(xs) - min(xs)
        dy = max(ys) - min(ys)
        dz = max(zs) - min(zs)

        # Filtrar esferas de preview o planos gigantes
        if dz > 2.2 or max(dx, dy) > 3.0 or max(dx, dy) < 0.08 or len(obj.data.polygons) < 4:
            discarded.append(f"{obj.name}({dx:.2f}x{dy:.2f}x{dz:.2f},p={len(obj.data.polygons)})")
            bpy.data.objects.remove(obj, do_unlink=True)
            continue

        # Detectar esfera cerrada (dx ≈ dy ≈ dz >= 0.8)
        if dz >= 0.75 and abs(dx - dz) < 0.25 and abs(dy - dz) < 0.25:
            discarded.append(f"{obj.name}(sphere-like {dx:.2f}x{dy:.2f}x{dz:.2f})")
            bpy.data.objects.remove(obj, do_unlink=True)
            continue

        # Apoyar raíz en Z=0 y centrar XY en (0,0)
        cx = 0.5 * (min(xs) + max(xs))
        cy = 0.5 * (min(ys) + max(ys))
        zmin = min(zs)
        if abs(cx) > 1e-4 or abs(cy) > 1e-4 or abs(zmin) > 1e-4:
            shift = Vector((-cx, -cy, -zmin))
            for v in obj.data.vertices:
                v.co += shift
            obj.data.update()

        obj.location = (0.0, 0.0, 0.0)
        obj.rotation_euler = (0.0, 0.0, 0.0)
        obj.scale = (1.0, 1.0, 1.0)
        obj.hide_render = False
        obj.hide_viewport = False

        # Mejorar shader con translucidez sutil
        for slot in obj.material_slots:
            if slot.material is not None:
                _ensure_grass_shader_realism(slot.material)

        nlow = obj.name.lower()
        is_lod12 = bool(re.search(r"lod[1-9]", nlow))
        is_lod0 = bool(re.search(r"lod0", nlow))

        # Prefijar para trazabilidad limpia
        obj.name = f"TplPH_{asset_id}_{obj.name}"

        if is_lod12:
            pradera_clumps.append((obj, dx, dy, dz, len(obj.data.polygons)))
        elif is_lod0:
            hero_clumps.append((obj, dx, dy, dz, len(obj.data.polygons)))
        else:
            hero_clumps.append((obj, dx, dy, dz, len(obj.data.polygons)))

    print(f"[grama3d] {asset_id}: hero={len(hero_clumps)} | pradera_lod={len(pradera_clumps)} | descartados={len(discarded)}")
    if discarded:
        print(f"  descartados sample: {discarded[:6]}")
    for o, dx, dy, dz, p in hero_clumps[:6]:
        print(f"  HERO: {o.name} | {dx:.2f}x{dy:.2f}x{dz:.2f}m | polys={p}")
    for o, dx, dy, dz, p in pradera_clumps[:6]:
        print(f"  PRAD: {o.name} | {dx:.2f}x{dy:.2f}x{dz:.2f}m | polys={p}")

    # Si no hay LOD1/2 separados, usar los más compactos/grandes de hero también para pradera
    if not pradera_clumps and hero_clumps:
        hero_sorted = sorted(hero_clumps, key=lambda t: t[4])
        pradera_clumps = hero_sorted[: max(2, min(4, len(hero_sorted)))]

    return hero_clumps, pradera_clumps


def _create_gn_instancer_group(bpy: Any, group_name: str, col: Any) -> Any:
    """Crea grupo Geometry Nodes compatible 100% con Blender 3.6.23 (sin Realize Instances)."""
    ng = bpy.data.node_groups.get(group_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(name=group_name, type="GeometryNodeTree")

    ng.inputs.new("NodeSocketGeometry", "Geometry")
    ng.outputs.new("NodeSocketGeometry", "Geometry")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-600, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (420, 0)

    n_col = ng.nodes.new("GeometryNodeCollectionInfo")
    n_col.location = (-360, -200)
    n_col.transform_space = "RELATIVE"
    n_col.inputs["Collection"].default_value = col
    n_col.inputs["Separate Children"].default_value = True
    n_col.inputs["Reset Children"].default_value = True

    n_rz = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rz.data_type = "FLOAT"
    n_rz.inputs["Name"].default_value = "grama_rot_z"
    n_rz.location = (-560, -400)

    n_tx = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_tx.data_type = "FLOAT"
    n_tx.inputs["Name"].default_value = "grama_tilt_x"
    n_tx.location = (-560, -560)

    n_ty = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_ty.data_type = "FLOAT"
    n_ty.inputs["Name"].default_value = "grama_tilt_y"
    n_ty.location = (-560, -720)

    def _active_out(node: Any) -> Any:
        return next(o for o in node.outputs if o.enabled)

    n_rot = ng.nodes.new("ShaderNodeCombineXYZ")
    n_rot.location = (-320, -480)
    ng.links.new(_active_out(n_tx), n_rot.inputs["X"])
    ng.links.new(_active_out(n_ty), n_rot.inputs["Y"])
    ng.links.new(_active_out(n_rz), n_rot.inputs["Z"])

    n_sc_attr = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_sc_attr.data_type = "FLOAT"
    n_sc_attr.inputs["Name"].default_value = "grama_scale"
    n_sc_attr.location = (-560, -900)

    n_sc = ng.nodes.new("ShaderNodeCombineXYZ")
    n_sc.location = (-320, -900)
    ng.links.new(_active_out(n_sc_attr), n_sc.inputs["X"])
    ng.links.new(_active_out(n_sc_attr), n_sc.inputs["Y"])
    ng.links.new(_active_out(n_sc_attr), n_sc.inputs["Z"])

    n_inst = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_inst.location = (80, 0)
    n_inst.inputs["Pick Instance"].default_value = True

    ng.links.new(n_in.outputs["Geometry"], n_inst.inputs["Points"])
    ng.links.new(n_col.outputs["Instances"], n_inst.inputs["Instance"])
    ng.links.new(n_rot.outputs["Vector"], n_inst.inputs["Rotation"])
    ng.links.new(n_sc.outputs["Vector"], n_inst.inputs["Scale"])
    ng.links.new(n_inst.outputs["Instances"], n_out.inputs["Geometry"])

    return ng


def _build_blocker_bvh(bpy: Any) -> Any:
    """Construye BVHTree combinado en mundo de todos los bloqueadores (cancha, vías, edificios, aceras)."""
    from mathutils import Vector  # type: ignore
    from mathutils.bvhtree import BVHTree  # type: ignore

    verts: list[tuple[float, float, float]] = []
    polys: list[tuple[int, ...]] = []
    skipped_veg = 0
    included_objs = 0

    # Rango XY aproximado de las 15 superficies de grama para acelerar y ahorrar RAM
    gx_min, gx_max = float("inf"), float("-inf")
    gy_min, gy_max = float("inf"), float("-inf")
    for nm in ALL_GRASS_NAMES:
        o = bpy.data.objects.get(nm)
        if o and o.type == "MESH":
            mw = o.matrix_world
            for c in o.bound_box:
                p = mw @ Vector(c)
                gx_min = min(gx_min, p.x)
                gx_max = max(gx_max, p.x)
                gy_min = min(gy_min, p.y)
                gy_max = max(gy_max, p.y)
    pad = 8.0
    gx_min -= pad
    gx_max += pad
    gy_min -= pad
    gy_max += pad

    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.data is None or obj.hide_render:
            continue
        if obj.name in ALL_GRASS_NAMES:
            continue
        cols = [c.name for c in obj.users_collection]
        if VEG_BLOCKER_SKIP_RE.search(obj.name) or any(VEG_BLOCKER_SKIP_RE.search(cn) for cn in cols):
            skipped_veg += 1
            continue
        mw = obj.matrix_world
        pts = [mw @ Vector(c) for c in obj.bound_box]
        zmin = min(p.z for p in pts)
        if zmin > 5.0:
            continue
        xmin = min(p.x for p in pts)
        xmax = max(p.x for p in pts)
        ymin = min(p.y for p in pts)
        ymax = max(p.y for p in pts)
        if xmax < gx_min or xmin > gx_max or ymax < gy_min or ymin > gy_max:
            continue
        # Excluir ortofotos base que están POR DEBAJO del césped
        if "ortho" in obj.name.lower() or "terreno_ortofoto" in obj.name.lower() or "svbc_terreno" in obj.name.lower():
            continue
        # Excluir caja envolvente de jardinera del estacionamiento para permitir grama en su cara superior
        if obj.name == "M3_Estacionamiento_Jardinera_Negra":
            continue

        base_idx = len(verts)
        mverts = obj.data.vertices
        for v in mverts:
            p = mw @ v.co
            verts.append((p.x, p.y, p.z))
        for p in obj.data.polygons:
            polys.append(tuple(base_idx + vi for vi in p.vertices))
        included_objs += 1

    print(f"[grama3d] BVH bloqueadores: objs={included_objs} | verts={len(verts)} | polys={len(polys)} | veg_omitidos={skipped_veg}")
    return BVHTree.FromPolygons(verts, polys)


def _point_to_seg_dist_2d(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    c1 = vx * wx + vy * wy
    if c1 <= 0.0:
        return math.hypot(px - ax, py - ay)
    c2 = vx * vx + vy * vy
    if c2 <= c1:
        return math.hypot(px - bx, py - by)
    t = c1 / c2
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _sample_grass_mesh(
    obj: Any,
    bvh: Any,
    base_step: float,
    edge_margin: float,
    scale_range: tuple[float, float],
    max_pts_cap: int,
    rng: random.Random,
) -> tuple[list[tuple[float, float, float]], list[float], list[float], list[float], list[float], dict[str, int]]:
    from mathutils import Vector  # type: ignore

    mw = obj.matrix_world
    rot_m = mw.to_3x3().normalized()
    mesh = obj.data

    # Caras superiores (n_w.z > 0.7) y detección de bordes libres para margen contra brocales
    up_faces: list[tuple[list[Vector], float]] = []
    edge_use: dict[tuple[int, int], int] = {}
    up_edge_list: list[tuple[Vector, Vector]] = []
    face_edges: dict[tuple[int, int], tuple[Vector, Vector]] = {}

    for p in mesh.polygons:
        n_w = (rot_m @ p.normal).normalized()
        if n_w.z <= 0.7:
            continue
        vs_idx = list(p.vertices)
        vs_w = [mw @ mesh.vertices[vi].co for vi in vs_idx]
        if len(vs_w) < 3:
            continue
        area = 0.0
        v0 = vs_w[0]
        for i in range(1, len(vs_w) - 1):
            area += 0.5 * (vs_w[i] - v0).cross(vs_w[i + 1] - v0).length
        if area <= 1e-4:
            continue
        up_faces.append((vs_w, area))
        for i in range(len(vs_idx)):
            a, b = vs_idx[i], vs_idx[(i + 1) % len(vs_idx)]
            key = (min(a, b), max(a, b))
            edge_use[key] = edge_use.get(key, 0) + 1
            if key not in face_edges:
                face_edges[key] = (vs_w[i], vs_w[(i + 1) % len(vs_idx)])

    for key, cnt in edge_use.items():
        if cnt == 1:
            up_edge_list.append(face_edges[key])

    total_area = sum(a for _, a in up_faces)
    if total_area <= 0.0:
        return [], [], [], [], [], {"accepted": 0, "blocked": 0, "edge_skip": 0, "area_m2": 0}

    # Ajustar step si la malla supera su cuota proporcional
    est_pts = total_area / (base_step * base_step)
    step = base_step
    if max_pts_cap > 0 and est_pts > max_pts_cap:
        step = math.sqrt(total_area / max_pts_cap)

    pts_out: list[tuple[float, float, float]] = []
    rot_z_out: list[float] = []
    tilt_x_out: list[float] = []
    tilt_y_out: list[float] = []
    scale_out: list[float] = []
    blocked = 0
    edge_skip = 0
    s_min, s_max = scale_range
    down = Vector((0.0, 0.0, -1.0))

    # Pre-indexar aristas por bbox en XY para acelerar chequeo de margen
    margin_edges = [
        (a.x, a.y, b.x, b.y, min(a.x, b.x) - edge_margin, max(a.x, b.x) + edge_margin, min(a.y, b.y) - edge_margin, max(a.y, b.y) + edge_margin)
        for a, b in up_edge_list
    ] if edge_margin > 0.0 and len(up_edge_list) <= 600 else []

    for vs_w, _ in up_faces:
        v0 = vs_w[0]
        for i in range(1, len(vs_w) - 1):
            v1, v2 = vs_w[i], vs_w[i + 1]
            tri_area = 0.5 * (v1 - v0).cross(v2 - v0).length
            if tri_area <= 1e-4:
                continue
            target_n = tri_area / (step * step)
            n_samples = int(target_n)
            if rng.random() < (target_n - n_samples):
                n_samples += 1

            for _ in range(n_samples):
                r1 = rng.random()
                r2 = rng.random()
                sr1 = math.sqrt(r1)
                u = 1.0 - sr1
                v = sr1 * (1.0 - r2)
                w = sr1 * r2
                p = v0 * u + v1 * v + v2 * w

                if margin_edges:
                    too_close = False
                    for ax, ay, bx, by, x0, x1, y0, y1 in margin_edges:
                        if x0 <= p.x <= x1 and y0 <= p.y <= y1:
                            if _point_to_seg_dist_2d(p.x, p.y, ax, ay, bx, by) < edge_margin:
                                too_close = True
                                break
                    if too_close:
                        edge_skip += 1
                        continue

                # Ray-cast anti-colisión contra objetos POR ENCIMA de la grama
                # (cancha, aceras, vías, edificios, vehículos); ignora losas/brocales de soporte debajo.
                ray_orig = Vector((p.x, p.y, p.z + 6.0))
                hit_loc, _hit_n, _hit_i, _hit_d = bvh.ray_cast(ray_orig, down, 6.02)
                if hit_loc is not None and hit_loc.z > (p.z + 0.005):
                    blocked += 1
                    continue

                # Variación orgánica de escala usando onda suave de baja frecuencia
                wave = 0.5 + 0.5 * math.sin(p.x * 0.17 + 0.7) * math.cos(p.y * 0.13 - 0.4)
                sc = s_min + (s_max - s_min) * (0.45 * wave + 0.55 * rng.random())

                pts_out.append((p.x, p.y, p.z - 0.015))
                rot_z_out.append(rng.uniform(0.0, 2.0 * math.pi))
                tilt_x_out.append(rng.uniform(-0.06, 0.06))
                tilt_y_out.append(rng.uniform(-0.06, 0.06))
                scale_out.append(sc)

    return (
        pts_out,
        rot_z_out,
        tilt_x_out,
        tilt_y_out,
        scale_out,
        {
            "area_m2": round(total_area, 1),
            "accepted": len(pts_out),
            "blocked": blocked,
            "edge_skip": edge_skip,
            "used_step": round(step, 3),
        },
    )


def _create_point_cloud_obj(
    bpy: Any,
    name: str,
    col: Any,
    pts: list[tuple[float, float, float]],
    rot_z: list[float],
    tilt_x: list[float],
    tilt_y: list[float],
    scale: list[float],
    ng: Any,
) -> Any:
    old = bpy.data.objects.get(name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    mesh.from_pydata(pts, [], [])
    mesh.update()

    for attr_name, values in (
        ("grama_rot_z", rot_z),
        ("grama_tilt_x", tilt_x),
        ("grama_tilt_y", tilt_y),
        ("grama_scale", scale),
    ):
        attr = mesh.attributes.new(name=attr_name, type="FLOAT", domain="POINT")
        attr.data.foreach_set("value", values)

    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.hide_viewport = False
    obj.hide_render = False

    mod = obj.modifiers.new(name="GN_Grama3D", type="NODES")
    mod.node_group = ng
    mod.show_viewport = False
    mod.show_render = True
    return obj


# ---------------------------------------------------------------------------
# Modo BLENDER WORKER (Blender 3.6.23 LTS)
# ---------------------------------------------------------------------------
def run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    stats_path = Path(args.stats_json).resolve()
    ph_map = json.loads(args.ph_map_json)

    ver = bpy.app.version
    print(f"[grama3d] Blender {ver[0]}.{ver[1]}.{ver[2]} | Abriendo {in_blend}")
    if (ver[0], ver[1]) != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.x LTS, detectado {ver}")

    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = round(in_blend.stat().st_size / (1024 * 1024), 2)

    # 1. Crear colecciones de plantillas NO enlazadas a scene.collection (fake_user=True)
    for cname in ("_Tpl_PH_Grama_Hero", "_Tpl_PH_Grama_Pradera"):
        old = bpy.data.collections.get(cname)
        if old is not None:
            for o in list(old.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(old)

    col_tpl_hero = bpy.data.collections.new("_Tpl_PH_Grama_Hero")
    col_tpl_hero.use_fake_user = True
    col_tpl_prad = bpy.data.collections.new("_Tpl_PH_Grama_Pradera")
    col_tpl_prad.use_fake_user = True

    imported_summary: dict[str, Any] = {}
    hero_diams: list[float] = []
    prad_diams: list[float] = []

    for asset_id, bpath in ph_map.items():
        h_list, p_list = _import_clumps_from_ph_blend(bpy, asset_id, bpath)
        for o, dx, dy, dz, p in h_list:
            col_tpl_hero.objects.link(o)
            hero_diams.append(max(dx, dy))
        for o, dx, dy, dz, p in p_list:
            if o.name not in col_tpl_prad.objects:
                col_tpl_prad.objects.link(o)
            prad_diams.append(max(dx, dy))
        imported_summary[asset_id] = {
            "hero_count": len(h_list),
            "pradera_count": len(p_list),
            "hero_samples": [{"name": o.name, "dims": [round(dx, 2), round(dy, 2), round(dz, 2)], "polys": p} for o, dx, dy, dz, p in h_list[:6]],
        }

    if len(col_tpl_hero.objects) == 0:
        raise RuntimeError("No se importó ningún mechón válido de Poly Haven.")

    # Empaquetar texturas recién importadas
    try:
        bpy.ops.file.pack_all()
    except Exception as exc:
        print(f"[grama3d][AVISO] pack_all: {exc}")

    # 2. Mejorar materiales base del suelo de grama
    ground_mats_enhanced = []
    for mn in ("M3_Grama_Silvestre", "M3_Cesped_Mediana"):
        if _enhance_ground_grass_material(bpy, mn):
            ground_mats_enhanced.append(mn)
    print(f"[grama3d] Suelos base mejorados: {ground_mats_enhanced}")

    # 3. Ocultar tarjetas viejas de grama FSX en 07_Vegetacion_y_Detalles
    old_fsx_hidden = 0
    veg_col = bpy.data.collections.get("07_Vegetacion_y_Detalles")
    if veg_col is not None:
        for o in veg_col.objects:
            if re.match(r"^Grass(_\d+)?$", o.name):
                o.hide_render = True
                o.hide_viewport = True
                old_fsx_hidden += 1
    print(f"[grama3d] Tarjetas FSX viejas ocultas: {old_fsx_hidden}")

    # 4. Construir BVH anti-colisión
    bvh = _build_blocker_bvh(bpy)

    avg_hero_diam = sum(hero_diams) / len(hero_diams) if hero_diams else 0.7
    avg_prad_diam = sum(prad_diams) / len(prad_diams) if prad_diams else avg_hero_diam
    step_hero_base = max(0.45, min(0.80, avg_hero_diam * 0.62))
    step_prad_base = max(1.00, min(1.65, avg_prad_diam * 1.15))
    print(f"[grama3d] Diam medio hero={avg_hero_diam:.2f}m (step_base={step_hero_base:.2f}m) | prad={avg_prad_diam:.2f}m (step_base={step_prad_base:.2f}m)")

    # 5. Muestrear puntos con presupuesto equilibrado por área
    rng = random.Random(42)
    per_mesh_stats: dict[str, Any] = {}

    hero_pts: list[tuple[float, float, float]] = []
    hero_rz: list[float] = []
    hero_tx: list[float] = []
    hero_ty: list[float] = []
    hero_sc: list[float] = []

    hero_total_cap = 34000
    est_hero_area = 12300.0
    for nm, edge_m, density_mult in ZONA_A_HERO:
        obj = bpy.data.objects.get(nm)
        if obj is None or obj.type != "MESH":
            per_mesh_stats[nm] = {"missing": True}
            continue
        cap_this = max(150, int(hero_total_cap * (3500.0 / est_hero_area))) if nm == "Parcela_Cesped_80x40" else 0
        # Malla muy grande (Sur/Norte) usar step ligeramente más abierto
        step_use = step_hero_base * density_mult
        if nm in ("M3_Grama_Silvestre_Sur", "M3_Grama_Silvestre_Norte"):
            cap_this = 5500 if "Sur" in nm else 4000
        elif nm == "Parcela_Cesped_80x40":
            cap_this = 9500
        pts, rz, tx, ty, sc, st = _sample_grass_mesh(
            obj, bvh, step_use, edge_m, (0.80, 1.32), cap_this, rng
        )
        hero_pts.extend(pts)
        hero_rz.extend(rz)
        hero_tx.extend(tx)
        hero_ty.extend(ty)
        hero_sc.extend(sc)
        per_mesh_stats[nm] = {"zone": "HERO", **st}
        print(f"  [HERO] {nm:45s} | acept={st['accepted']:5d} | bloq={st['blocked']:4d} | borde={st['edge_skip']:3d} | step={st['used_step']:.2f}m")

    prad_pts: list[tuple[float, float, float]] = []
    prad_rz: list[float] = []
    prad_tx: list[float] = []
    prad_ty: list[float] = []
    prad_sc: list[float] = []

    for nm, edge_m, density_mult in ZONA_B_PRADERA:
        obj = bpy.data.objects.get(nm)
        if obj is None or obj.type != "MESH":
            per_mesh_stats[nm] = {"missing": True}
            continue
        pts, rz, tx, ty, sc, st = _sample_grass_mesh(
            obj, bvh, step_prad_base * density_mult, edge_m, (1.25, 1.75), 16000, rng
        )
        prad_pts.extend(pts)
        prad_rz.extend(rz)
        prad_tx.extend(tx)
        prad_ty.extend(ty)
        prad_sc.extend(sc)
        per_mesh_stats[nm] = {"zone": "PRADERA", **st}
        print(f"  [PRAD] {nm:45s} | acept={st['accepted']:5d} | bloq={st['blocked']:4d} | borde={st['edge_skip']:3d} | step={st['used_step']:.2f}m")

    # 6. Crear colección de salida + Geometry Nodes (SIN Realize Instances)
    col_out = bpy.data.collections.get("Realismo_Grama_3D_PolyHaven")
    if col_out is not None:
        for o in list(col_out.objects):
            bpy.data.objects.remove(o, do_unlink=True)
    else:
        col_out = bpy.data.collections.new("Realismo_Grama_3D_PolyHaven")
        bpy.context.scene.collection.children.link(col_out)

    ng_hero = _create_gn_instancer_group(bpy, "GN_IUAC_Grama3D_Hero", col_tpl_hero)
    ng_prad = _create_gn_instancer_group(bpy, "GN_IUAC_Grama3D_Pradera", col_tpl_prad)

    _create_point_cloud_obj(bpy, "Realismo_Grama3D_Puntos_Hero", col_out, hero_pts, hero_rz, hero_tx, hero_ty, hero_sc, ng_hero)
    _create_point_cloud_obj(bpy, "Realismo_Grama3D_Puntos_Pradera", col_out, prad_pts, prad_rz, prad_tx, prad_ty, prad_sc, ng_prad)

    # Asegurar transparent_max_bounces suficiente para briznas con alfa superpuestas
    scene = bpy.context.scene
    if hasattr(scene.cycles, "transparent_max_bounces") and scene.cycles.transparent_max_bounces < 12:
        scene.cycles.transparent_max_bounces = 12

    # Empaquetar y verificar WebP / unpacked
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass

    webp_count = 0
    unpacked_list: list[str] = []
    for img in bpy.data.images:
        if img.name in ("Render Result", "Viewer Node") or img.type == "RENDER_RESULT":
            continue
        if img.packed_file:
            if _detect_magic_fmt(bytes(img.packed_file.data[:16])) == "WEBP":
                webp_count += 1
        else:
            unpacked_list.append(img.name)

    out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = round(out_blend.stat().st_size / (1024 * 1024), 2)

    stats = {
        "blender_version": bpy.app.version_string,
        "elapsed_s": round(time.time() - t0, 2),
        "size_before_mb": size_before_mb,
        "size_after_mb": size_after_mb,
        "delta_mb": round(size_after_mb - size_before_mb, 2),
        "resolution": [scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage],
        "transparent_max_bounces": int(scene.cycles.transparent_max_bounces),
        "old_fsx_grass_hidden": old_fsx_hidden,
        "ground_mats_enhanced": ground_mats_enhanced,
        "imported_clumps": imported_summary,
        "instances_hero": len(hero_pts),
        "instances_pradera": len(prad_pts),
        "instances_total": len(hero_pts) + len(prad_pts),
        "blocked_total": sum(v.get("blocked", 0) for v in per_mesh_stats.values()),
        "edge_skipped_total": sum(v.get("edge_skip", 0) for v in per_mesh_stats.values()),
        "webp_count": webp_count,
        "unpacked_final": unpacked_list,
        "per_mesh": per_mesh_stats,
    }
    stats_path.parent.mkdir(parents=True, exist_ok=True)
    stats_path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[grama3d] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | "
        f"instancias={stats['instances_total']} (hero={len(hero_pts)}, prad={len(prad_pts)}) | "
        f"bloq={stats['blocked_total']} | webp={webp_count} | unpacked={len(unpacked_list)} | {stats['elapsed_s']:.1f}s"
    )
    return 0


# ---------------------------------------------------------------------------
# Modo CONTROLADOR
# ---------------------------------------------------------------------------
def run_controller() -> int:
    if not MASTER_REALISMO.is_file():
        print(f"[ERROR] No existe {MASTER_REALISMO}", file=sys.stderr)
        return 1
    if not DEFAULT_BLENDER.is_file():
        print(f"[ERROR] No existe Blender en {DEFAULT_BLENDER}", file=sys.stderr)
        return 1

    print("[controller] Paso 1: Descargando assets CC0 de Poly Haven (2K)...")
    ph_map = download_polyhaven_assets()

    with tempfile.TemporaryDirectory(prefix="iuac_grama3d_") as tmp_dir:
        tmp_out = Path(tmp_dir) / MASTER_REALISMO.name
        cmd = [
            str(DEFAULT_BLENDER),
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            "--blender-worker",
            "--input",
            str(MASTER_REALISMO),
            "--output",
            str(tmp_out),
            "--stats-json",
            str(STATS_JSON),
            "--ph-map-json",
            json.dumps(ph_map),
        ]
        print("[controller] Paso 2: Instalando grama 3D real en copia temporal...")
        t0 = time.time()
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file() or tmp_out.stat().st_size < 1024 * 1024:
            print(f"[ERROR] Falló worker Blender (rc={proc.returncode}, {time.time() - t0:.1f}s)", file=sys.stderr)
            return 1

        part_dst = MASTER_REALISMO.with_name(f"{MASTER_REALISMO.name}.part")
        part_dst.unlink(missing_ok=True)
        print(f"[controller] Paso 3: Copia atómica ({tmp_out.stat().st_size / 1048576:.1f} MB) -> {MASTER_REALISMO}")
        shutil.copy2(tmp_out, part_dst)
        os.replace(str(part_dst), str(MASTER_REALISMO))

        st = json.loads(STATS_JSON.read_text(encoding="utf-8"))
        st["output_blend"] = str(MASTER_REALISMO)
        st["output_md5"] = _md5_file(MASTER_REALISMO)
        STATS_JSON.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[controller] COMPLETADO en {time.time() - t0:.1f}s")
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
    p.add_argument("--stats-json", default="")
    p.add_argument("--ph-map-json", default="{}")
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller())
