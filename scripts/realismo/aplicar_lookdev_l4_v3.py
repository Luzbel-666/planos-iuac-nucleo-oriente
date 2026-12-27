"""
scripts/realismo/aplicar_lookdev_l4_v3.py

Capa idempotente de fotorrealismo Lookdev v3 (disenada para GPU L4 24 GB VRAM
y Blender 4.5.9 LTS AgX, 100% compatible con edicion/guardado en Blender 3.6.23 LTS).

Extiende Lookdev v2 (`IUAC_LD2_`) sin modificar ni borrar nodos previos
(`IUAC_LD_`, `IUAC_LD2_`). Todos los nodos y objetos nuevos usan prefijo
`IUAC_LD3_` y los microdetalles geometricos viven en `IUAC_LD3_MicroDetalles`.

Capas aplicadas (Matriz de Brechas G1-G8 + fixes localizados):
  1. Correccion de espacios de color en albedos/colores marcados como Non-Color
     (copia datablock `*_sRGB_LD3` solo para entradas Base Color).
  2. G2 — Palmas Bismarckia y vegetacion tropical (sRGB real, HSV, translucidez
     foliar preservando alpha cutout, variacion por instancia).
  3. G1 — Asfalto, pistas, plataforma, estacionamiento, demarcacion vial y
     terreno anti-tiling multi-escala en espacio mundo.
  4. G4 — Vidrio arquitectonico delgado (Layer Weight -> Facing, sin artefactos
     de Fresnel en caras traseras, shadow rays limpios).
  5. G5/G6 — Pisos interiores semi-pulidos con juntas 60x60 cm, paredes blancas
     con micro-bump de rodillo, techos acusticos, estuco azul fino con
     escurridos verticales y manto asfaltico terracota intemperizado.
  6. G7 — Persianas verticales translucidas, TV/pizarras reflectivas, sillas
     de auditorio recuperadas y ajuste de luces foseado/acento en APP (M5).
  7. G8 — Fixes localizados: gabinete superior roto en Taller Kilo (`Cube.030`),
     acero cepillado anisotropico, pantallas radar ATC en laptops de aulas IT
     (generadas y empaquetadas en memoria), detalles HVAC en azotea y fachada
     corrugada limpia en hangares.
  8. Empaquetado final (`pack_all`), reporte JSON opcional y guardado atomico
     con `compress=True` (salvo `--no-save`).

Uso:
  python scripts/realismo/aplicar_lookdev_l4_v3.py --no-save --stats-json stats.json
  python scripts/realismo/aplicar_lookdev_l4_v3.py \
      --blend escenas/trabajo/00_realismo/09_MAESTRO_REALISMO.blend \
      --out escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L4.blend
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

_SCRIPT_PARENTS = Path(__file__).resolve().parents
PROJECT_ROOT = _SCRIPT_PARENTS[2] if len(_SCRIPT_PARENTS) > 2 else _SCRIPT_PARENTS[-1]
DEFAULT_LOCAL_BLEND = PROJECT_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

PREFIX = "IUAC_LD3_"
MICRO_COL_NAME = "IUAC_LD3_MicroDetalles"

EXPLICIT_DIFFUSE_NC_NAMES = frozenset({
    "am85_050_color.jpg_nc",
    "office ceiling tiles.jpg_nc",
    "fabric_diffuse.jpg",
    "plastic black.001 base color.001",
    "material.001 base color.001",
    "wrench numbers base color.001",
    "iscar_amerijet_banner_2k.png_nc",
    "iscar_cargo_wall_2k.png_nc",
    "logo_avior_2k.png_nc",
    "ccstudio.jpg_nc",
    "painel.jpg_nc",
    "label and stuff 01.png_nc",
})
_DIFFUSE_RE = re.compile(r"(_color|base[ _]?color|_diff|diffuse|_albedo)", re.I)
_NONCOLOR_EXCLUDE_RE = re.compile(r"(rough|norm|nor_|bump|height|disp|metal|_ao|ao_|ambient|mask|spec|gloss|alpha|orm)", re.I)


# ---------------------------------------------------------------------------
# Helpers multi-version (Blender 3.6.23 LTS / Blender 4.5.9 LTS)
# ---------------------------------------------------------------------------
def _get_bsdf(mat: Any) -> Any:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None
    out = next((n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and getattr(n, "is_active_output", True)), None)
    if out is None:
        out = next((n for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out is not None and out.inputs["Surface"].is_linked:
        src = out.inputs["Surface"].links[0].from_node
        if src.type == "BSDF_PRINCIPLED":
            return src
    return next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _get_all_bsdfs(mat: Any) -> list[Any]:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return []
    return [n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"]


def _get_socket(node: Any, names: tuple[str, ...]) -> Any:
    for nm in names:
        s = node.inputs.get(nm)
        if s is not None:
            return s
    return None


def _set_bsdf_input(bsdf: Any, names: tuple[str, ...], val: Any, unlink: bool = False) -> bool:
    sock = _get_socket(bsdf, names)
    if sock is None:
        return False
    if unlink and sock.is_linked:
        nt = bsdf.id_data
        for lk in list(sock.links):
            nt.links.remove(lk)
    if sock.is_linked:
        return False
    try:
        sock.default_value = val
        return True
    except Exception:
        return False


def _mix_node(
    nt: Any,
    data_type: str,
    blend_type: str = "MIX",
    loc: tuple[float, float] = (0.0, 0.0),
    name: str = "IUAC_LD3_Mix",
    clamp: bool = False,
):
    if data_type == "RGBA":
        try:
            n = nt.nodes.new("ShaderNodeMix")
            n.data_type = "RGBA"
            n.blend_type = blend_type
            n.clamp_factor = True
            if hasattr(n, "clamp_result"):
                n.clamp_result = clamp
            n.name = name
            n.location = loc
            return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
        except Exception:
            n = nt.nodes.new("ShaderNodeMixRGB")
            n.blend_type = blend_type
            n.use_clamp = clamp
            n.name = name
            n.location = loc
            return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]
    try:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "FLOAT"
        n.clamp_factor = True
        n.name = name
        n.location = loc
        return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]
    except Exception:
        n = nt.nodes.new("ShaderNodeMapRange")
        n.clamp = True
        n.name = name
        n.location = loc
        return n, n.inputs["Value"], n.inputs["To Min"], n.inputs["To Max"], n.outputs["Result"]


def _has_marker(mat: Any, marker_name: str) -> bool:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    return mat.node_tree.nodes.get(marker_name) is not None


def _get_or_create_collection(bpy: Any, name: str) -> Any:
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        sec1 = bpy.data.collections.get("SEC_01_Edificio_IUAC_Fachada_y_Estructura")
        parent = sec1 if sec1 is not None else bpy.context.scene.collection
        parent.children.link(col)
    return col


def _remove_object_safe(bpy: Any, obj: Any) -> None:
    if obj is None:
        return
    data = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if data is not None and data.users == 0 and isinstance(data, bpy.types.Mesh):
        bpy.data.meshes.remove(data)


def _splice_hsv(nt: Any, bsdf: Any, node_name: str, hue: float = 0.5, sat: float = 1.0, val: float = 1.0) -> bool:
    if nt.nodes.get(node_name) is not None:
        return False
    bc_in = bsdf.inputs["Base Color"]
    src = bc_in.links[0].from_socket if bc_in.is_linked else None
    orig = tuple(bc_in.default_value)
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.name = node_name
    hsv.location = (bsdf.location.x - 240, bsdf.location.y + 320)
    hsv.inputs["Hue"].default_value = hue
    hsv.inputs["Saturation"].default_value = sat
    hsv.inputs["Value"].default_value = val
    if src is not None:
        nt.links.new(src, hsv.inputs["Color"])
    else:
        hsv.inputs["Color"].default_value = orig
    nt.links.new(hsv.outputs["Color"], bc_in)
    return True


def _splice_obj_random(nt: Any, bsdf: Any, prefix: str, rmin: float = 0.88, rmax: float = 1.12) -> bool:
    if any(n.type == "OBJECT_INFO" for n in nt.nodes):
        return False
    bc_in = bsdf.inputs["Base Color"]
    src = bc_in.links[0].from_socket if bc_in.is_linked else None
    orig = tuple(bc_in.default_value)
    bx, by = bsdf.location.x, bsdf.location.y
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    oi.name = f"{prefix}_ObjInfo"
    oi.location = (bx - 640, by + 500)
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.name = f"{prefix}_RndVal"
    mr.clamp = True
    mr.location = (bx - 440, by + 500)
    mr.inputs["To Min"].default_value = rmin
    mr.inputs["To Max"].default_value = rmax
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.name = f"{prefix}_RndHSV"
    hsv.location = (bx - 220, by + 460)
    nt.links.new(oi.outputs["Random"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], hsv.inputs["Value"])
    if src is not None:
        nt.links.new(src, hsv.inputs["Color"])
    else:
        hsv.inputs["Color"].default_value = orig
    nt.links.new(hsv.outputs["Color"], bc_in)
    return True


def _chain_bump(nt: Any, bsdf: Any, height_socket: Any, name: str, strength: float, distance: float, loc: tuple[float, float]) -> Any:
    nm_in = bsdf.inputs["Normal"]
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.name = name
    bmp.location = loc
    bmp.inputs["Strength"].default_value = strength
    bmp.inputs["Distance"].default_value = distance
    nt.links.new(height_socket, bmp.inputs["Height"])
    if nm_in.is_linked:
        nt.links.new(nm_in.links[0].from_socket, bmp.inputs["Normal"])
    nt.links.new(bmp.outputs["Normal"], nm_in)
    return bmp


def _blend_roughness(nt: Any, bsdf: Any, target_socket: Any, name: str, fac: float, loc: tuple[float, float]) -> None:
    rg_in = bsdf.inputs["Roughness"]
    if rg_in.is_linked:
        orig = rg_in.links[0].from_socket
        _, mf, r1, r2, out = _mix_node(nt, "FLOAT", "MIX", loc, name)
        mf.default_value = fac
        nt.links.new(orig, r1)
        nt.links.new(target_socket, r2)
        nt.links.new(out, rg_in)
    else:
        nt.links.new(target_socket, rg_in)


# ---------------------------------------------------------------------------
# Capa 1: Fix de colores difusos marcados como Non-Color
# ---------------------------------------------------------------------------
def _is_suspect_diffuse_name(name: str) -> bool:
    nl = name.lower()
    if nl in EXPLICIT_DIFFUSE_NC_NAMES:
        return True
    if _NONCOLOR_EXCLUDE_RE.search(nl):
        return False
    return bool(_DIFFUSE_RE.search(nl))


def _feeds_only_color(tex_node: Any, bsdf: Any) -> bool:
    """True si todas las rutas salientes del TEX_IMAGE van a Base Color / Emission / Subsurface."""
    visited: set[Any] = set()
    stack = [lk.to_socket for out_s in tex_node.outputs for lk in out_s.links if out_s.name == "Color"]
    if not stack:
        return True
    allowed_names = {"Base Color", "Emission Color", "Emission", "Subsurface Color"}
    while stack:
        sock = stack.pop()
        nd = sock.node
        if nd == bsdf:
            if sock.name not in allowed_names:
                return False
            continue
        if nd in visited:
            continue
        visited.add(nd)
        if nd.type in ("BUMP", "NORMAL_MAP", "DISPLACEMENT"):
            return False
        for o in nd.outputs:
            for lk in o.links:
                stack.append(lk.to_socket)
    return True


def _collect_upstream_tex_nodes(start_socket: Any) -> list[Any]:
    found: list[Any] = []
    visited: set[Any] = set()
    stack = [start_socket]
    while stack:
        sock = stack.pop()
        for lk in sock.links:
            nd = lk.from_node
            if nd in visited:
                continue
            visited.add(nd)
            if nd.type == "TEX_IMAGE":
                found.append(nd)
            else:
                for inp in nd.inputs:
                    if inp.is_linked:
                        stack.append(inp)
    return found


def fix_diffuse_colorspaces(bpy: Any) -> dict[str, Any]:
    copied: dict[str, Any] = {}
    reassigned: list[str] = []

    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.node_tree is None:
            continue
        nt = mat.node_tree
        for bsdf in _get_all_bsdfs(mat):
            bc_in = bsdf.inputs.get("Base Color")
            if bc_in is None or not bc_in.is_linked:
                continue
            for tn in _collect_upstream_tex_nodes(bc_in):
                img = tn.image
                if img is None:
                    continue
                if img.name.endswith("_sRGB_LD3"):
                    continue
                if img.colorspace_settings.name != "Non-Color":
                    continue
                if not _is_suspect_diffuse_name(img.name):
                    continue

                if img.name not in copied:
                    new_name = f"{img.name}_sRGB_LD3"
                    existing = bpy.data.images.get(new_name)
                    if existing is not None:
                        nimg = existing
                    else:
                        nimg = img.copy()
                        nimg.name = new_name
                        nimg.colorspace_settings.name = "sRGB"
                        if img.packed_file is not None and nimg.packed_file is None:
                            try:
                                nimg.pack()
                            except Exception:
                                pass
                    copied[img.name] = nimg
                else:
                    nimg = copied[img.name]

                if _feeds_only_color(tn, bsdf):
                    tn.image = nimg
                    reassigned.append(f"{mat.name}:{img.name}->{nimg.name}")
                else:
                    # Duplicar el nodo TEX_IMAGE solo para las conexiones hacia Base Color
                    dup = nt.nodes.new("ShaderNodeTexImage")
                    dup.name = f"{PREFIX}TexSRGB_{tn.name}"
                    dup.image = nimg
                    dup.location = (tn.location.x, tn.location.y + 240)
                    dup.extension = tn.extension
                    dup.interpolation = tn.interpolation
                    if tn.inputs["Vector"].is_linked:
                        nt.links.new(tn.inputs["Vector"].links[0].from_socket, dup.inputs["Vector"])
                    # Re-enlazar solo las ramas que NO alimenten bump/normal/rough/metal
                    for lk in list(tn.outputs["Color"].links):
                        to_n = lk.to_node
                        if to_n.type not in ("BUMP", "NORMAL_MAP", "DISPLACEMENT") and not (
                            to_n == bsdf and lk.to_socket.name not in ("Base Color", "Emission Color", "Emission")
                        ):
                            nt.links.new(dup.outputs["Color"], lk.to_socket)
                    reassigned.append(f"{mat.name}:CLONE_NODE:{img.name}->{nimg.name}")

    print(f"[lookdev_l4_v3] Capa 1 Colorspaces sRGB: {len(copied)} imgs copiadas, {len(reassigned)} asignaciones", flush=True)
    for item in reassigned[:20]:
        print(f"    - {item}", flush=True)
    return {"copied_images": sorted(copied.keys()), "reassigned_count": len(reassigned), "sample": reassigned[:25]}


# ---------------------------------------------------------------------------
# Capa 2 (G2): Palmas Bismarckia y vegetacion tropical
# ---------------------------------------------------------------------------
def _add_foliage_translucency(nt: Any, bsdf: Any, fac: float, tint_rgb: tuple[float, float, float]) -> bool:
    if nt.nodes.get(f"{PREFIX}LeafMix") is not None:
        return False
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL" and getattr(n, "is_active_output", True)), None)
    if out is None:
        out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out is None or not out.inputs["Surface"].is_linked:
        return False

    cur_sock = out.inputs["Surface"].links[0].from_socket
    ox, oy = out.location.x, out.location.y

    tr_bsdf = nt.nodes.new("ShaderNodeBsdfTranslucent")
    tr_bsdf.name = f"{PREFIX}LeafTranslucent"
    tr_bsdf.location = (ox - 280, oy - 180)
    bc_in = bsdf.inputs["Base Color"]
    if bc_in.is_linked:
        hsv_t = nt.nodes.new("ShaderNodeHueSaturation")
        hsv_t.name = f"{PREFIX}LeafTransHSV"
        hsv_t.location = (ox - 460, oy - 180)
        hsv_t.inputs["Saturation"].default_value = 1.15
        hsv_t.inputs["Value"].default_value = 1.15
        nt.links.new(bc_in.links[0].from_socket, hsv_t.inputs["Color"])
        nt.links.new(hsv_t.outputs["Color"], tr_bsdf.inputs["Color"])
    else:
        tr_bsdf.inputs["Color"].default_value = (*tint_rgb, 1.0)

    mix_t = nt.nodes.new("ShaderNodeMixShader")
    mix_t.name = f"{PREFIX}LeafMix"
    mix_t.location = (ox - 80, oy - 40)
    mix_t.inputs["Fac"].default_value = fac

    alpha_in = bsdf.inputs.get("Alpha")
    if cur_sock.node == bsdf and alpha_in is not None and alpha_in.is_linked:
        alpha_src = alpha_in.links[0].from_socket
        for lk in list(alpha_in.links):
            nt.links.remove(lk)
        alpha_in.default_value = 1.0

        transp = nt.nodes.new("ShaderNodeBsdfTransparent")
        transp.name = f"{PREFIX}LeafCutoutTransp"
        transp.location = (ox - 260, oy + 140)
        mix_a = nt.nodes.new("ShaderNodeMixShader")
        mix_a.name = f"{PREFIX}LeafCutoutMix"
        mix_a.location = (ox + 60, oy + 40)
        nt.links.new(cur_sock, mix_t.inputs[1])
        nt.links.new(tr_bsdf.outputs["BSDF"], mix_t.inputs[2])
        nt.links.new(alpha_src, mix_a.inputs["Fac"])
        nt.links.new(transp.outputs["BSDF"], mix_a.inputs[1])
        nt.links.new(mix_t.outputs["Shader"], mix_a.inputs[2])
        nt.links.new(mix_a.outputs["Shader"], out.inputs["Surface"])
    else:
        nt.links.new(cur_sock, mix_t.inputs[1])
        nt.links.new(tr_bsdf.outputs["BSDF"], mix_t.inputs[2])
        nt.links.new(mix_t.outputs["Shader"], out.inputs["Surface"])
    return True


def upgrade_vegetation_v3(bpy: Any) -> dict[str, Any]:
    updated: list[str] = []

    # 1. Bismarckia hero (antes blanco plastico por _NC y alto brillo)
    b_hero = bpy.data.materials.get("archmodels85_050_02_archmodels85_050_01_0")
    if b_hero is not None:
        bsdf = _get_bsdf(b_hero)
        if bsdf is not None:
            nt = b_hero.node_tree
            _splice_hsv(nt, bsdf, f"{PREFIX}BismarckHSV", hue=0.495, sat=1.18, val=0.62)
            _splice_obj_random(nt, bsdf, f"{PREFIX}BismarckRnd", 0.88, 1.12)
            _set_bsdf_input(bsdf, ("Roughness",), 0.56)
            _set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.22)
            _add_foliage_translucency(nt, bsdf, 0.18, (0.20, 0.34, 0.28))
            updated.append(b_hero.name)

    foliage_specs = {
        "Bismarckia_Hoja_Plateada_PBR": (0.18, (0.24, 0.36, 0.34), None),
        "Bismarckia_Hoja_Verde_PBR": (0.18, (0.16, 0.34, 0.12), None),
        "Bismarckia_Hoja_Seca_PBR": (0.12, (0.42, 0.32, 0.14), None),
        "Mat_DatePalm_SVBC_Fronds": (0.18, (0.18, 0.34, 0.12), None),
        "M Broadleaf Dense Tree Leaf": (0.18, (0.16, 0.32, 0.11), None),
        "M Broadleaf Dense Tree Leaf.001": (0.18, (0.16, 0.32, 0.11), None),
        "shrub_02.002": (0.14, (0.18, 0.30, 0.12), None),
        "Material.001_shrub_bush_red": (0.14, (0.26, 0.28, 0.14), (0.5, 0.82, 1.55)),
    }
    for mname, (tfac, tint, hsv_cfg) in foliage_specs.items():
        mat = bpy.data.materials.get(mname)
        bsdf = _get_bsdf(mat)
        if bsdf is None:
            continue
        nt = mat.node_tree
        changed = False
        if hsv_cfg is not None:
            changed |= _splice_hsv(nt, bsdf, f"{PREFIX}VegHSV", hue=hsv_cfg[0], sat=hsv_cfg[1], val=hsv_cfg[2])
        changed |= _splice_obj_random(nt, bsdf, f"{PREFIX}VegRnd", 0.88, 1.12)
        changed |= _add_foliage_translucency(nt, bsdf, tfac, tint)
        if changed:
            updated.append(mname)

    print(f"[lookdev_l4_v3] Capa 2 Vegetacion (G2): {len(updated)} mats -> {updated}", flush=True)
    return {"updated": updated}


# ---------------------------------------------------------------------------
# Capa 3 (G1): Asfalto, pistas, demarcacion y terreno anti-tiling
# ---------------------------------------------------------------------------
def upgrade_asphalt_and_terrain_v3(bpy: Any) -> dict[str, Any]:
    res = {"asphalt": [], "concrete": [], "markings": [], "terrain": []}

    asphalt_mats = (
        "M3_Asfalto_Vial_PBR",
        "Ext_Asfalto_Aeropuerto_PBR",
        "Ext_Asfalto_Bahias_PBR",
        "Mat_Rodaje_Asfalto_SVBC",
    )
    concrete_mats = (
        "Mat_Hangares_Norte_Losas_Concreto_6x6",
        "Ext_Concreto_Patio_Terrazas_PBR",
        "Ext_Acera_Concreto_Losas",
        "Concrete Pavement",
    )
    marking_mats = (
        "Pintura_Blanca_Vial",
        "Amarillo_Brocal_Vial",
        "Mat_Demarcacion_Blanca_Pista",
        "Mat_Linea_Amarilla_Rodaje",
    )
    terrain_mats = (
        "B3_Terreno_Extension_PBR",
        "Mat_Suelo_Terroso_PolyHaven_SVBC",
        "M3_Grama_Silvestre",
        "grass_bermuda_01",
        "grass_bermuda_01.001",
        "grass_bermuda_01.002",
    )

    for mname in asphalt_mats + concrete_mats:
        mat = bpy.data.materials.get(mname)
        bsdf = _get_bsdf(mat)
        if bsdf is None:
            continue
        nt = mat.node_tree
        if _has_marker(mat, f"{PREFIX}AsphMacroNoise"):
            continue
        is_asph = mname in asphalt_mats
        bx, by = bsdf.location.x, bsdf.location.y

        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}AsphGeom"
        geom.location = (bx - 1220, by - 120)

        ns_macro = nt.nodes.new("ShaderNodeTexNoise")
        ns_macro.name = f"{PREFIX}AsphMacroNoise"
        ns_macro.location = (bx - 980, by + 60)
        ns_macro.inputs["Scale"].default_value = 0.045
        ns_macro.inputs["Detail"].default_value = 5.0
        ns_macro.inputs["Roughness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], ns_macro.inputs["Vector"])

        ns_micro = nt.nodes.new("ShaderNodeTexNoise")
        ns_micro.name = f"{PREFIX}AsphMicroNoise"
        ns_micro.location = (bx - 980, by - 180)
        ns_micro.inputs["Scale"].default_value = 1.8
        ns_micro.inputs["Detail"].default_value = 6.0
        ns_micro.inputs["Roughness"].default_value = 0.68
        nt.links.new(geom.outputs["Position"], ns_micro.inputs["Vector"])

        # Base Color: desgaste solar (asfalto envejecido) + manchas de caucho/aceite
        bc_in = bsdf.inputs["Base Color"]
        orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
        orig_val = tuple(bc_in.default_value)

        mr_bleach = nt.nodes.new("ShaderNodeMapRange")
        mr_bleach.name = f"{PREFIX}AsphBleachRng"
        mr_bleach.clamp = True
        mr_bleach.location = (bx - 720, by + 280)
        mr_bleach.inputs["From Min"].default_value = 0.36
        mr_bleach.inputs["From Max"].default_value = 0.72
        mr_bleach.inputs["To Min"].default_value = 0.08 if is_asph else 0.06
        mr_bleach.inputs["To Max"].default_value = 0.22 if is_asph else 0.20
        nt.links.new(ns_macro.outputs["Fac"], mr_bleach.inputs["Value"])

        _, mf, c1, c2, c_bleach = _mix_node(nt, "RGBA", "MIX", (bx - 480, by + 280), f"{PREFIX}AsphBleachMix")
        c2.default_value = (0.18, 0.175, 0.165, 1.0) if is_asph else (0.58, 0.56, 0.52, 1.0)
        nt.links.new(mr_bleach.outputs["Result"], mf)
        if orig_bc is not None:
            nt.links.new(orig_bc, c1)
        else:
            c1.default_value = orig_val

        mr_oil = nt.nodes.new("ShaderNodeMapRange")
        mr_oil.name = f"{PREFIX}AsphOilRng"
        mr_oil.clamp = True
        mr_oil.location = (bx - 720, by + 100)
        mr_oil.inputs["From Min"].default_value = 0.25
        mr_oil.inputs["From Max"].default_value = 0.78
        mr_oil.inputs["To Min"].default_value = 0.72 if is_asph else 0.86
        mr_oil.inputs["To Max"].default_value = 1.02 if is_asph else 1.08
        nt.links.new(ns_micro.outputs["Fac"], mr_oil.inputs["Value"])

        _, omf, oc1, oc2, c_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 240, by + 260), f"{PREFIX}AsphOilMul")
        omf.default_value = 0.55 if is_asph else 0.42
        nt.links.new(c_bleach, oc1)
        nt.links.new(mr_oil.outputs["Result"], oc2)
        nt.links.new(c_out, bc_in)

        # Roughness multi-escala
        add_r = nt.nodes.new("ShaderNodeMath")
        add_r.name = f"{PREFIX}AsphRComb"
        add_r.operation = "ADD"
        add_r.location = (bx - 700, by - 120)
        m1 = nt.nodes.new("ShaderNodeMath")
        m1.name = f"{PREFIX}AsphRM1"
        m1.operation = "MULTIPLY"
        m1.inputs[1].default_value = 0.6
        m1.location = (bx - 840, by - 40)
        m2 = nt.nodes.new("ShaderNodeMath")
        m2.name = f"{PREFIX}AsphRM2"
        m2.operation = "MULTIPLY"
        m2.inputs[1].default_value = 0.4
        m2.location = (bx - 840, by - 180)
        nt.links.new(ns_macro.outputs["Fac"], m1.inputs[0])
        nt.links.new(ns_micro.outputs["Fac"], m2.inputs[0])
        nt.links.new(m1.outputs["Value"], add_r.inputs[0])
        nt.links.new(m2.outputs["Value"], add_r.inputs[1])

        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = f"{PREFIX}AsphRoughRng"
        mr_r.clamp = True
        mr_r.location = (bx - 480, by - 120)
        mr_r.inputs["To Min"].default_value = 0.45 if is_asph else 0.55
        mr_r.inputs["To Max"].default_value = 0.84 if is_asph else 0.88
        nt.links.new(add_r.outputs["Value"], mr_r.inputs["Value"])
        _blend_roughness(nt, bsdf, mr_r.outputs["Result"], f"{PREFIX}AsphRoughBlend", 0.55, (bx - 220, by - 120))

        # Micro-bump mineral
        _chain_bump(
            nt,
            bsdf,
            ns_micro.outputs["Fac"],
            f"{PREFIX}AsphBump",
            0.09 if is_asph else 0.07,
            0.008 if is_asph else 0.006,
            (bx - 220, by - 360),
        )
        res["asphalt" if is_asph else "concrete"].append(mname)

    # Demarcacion vial con micro-desgaste
    for mname in marking_mats:
        mat = bpy.data.materials.get(mname)
        bsdf = _get_bsdf(mat)
        if bsdf is None or _has_marker(mat, f"{PREFIX}MarkNoise"):
            continue
        nt = mat.node_tree
        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}MarkGeom"
        geom.location = (bx - 900, by - 40)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = f"{PREFIX}MarkNoise"
        ns.location = (bx - 680, by - 40)
        ns.inputs["Scale"].default_value = 1.4
        ns.inputs["Detail"].default_value = 5.0
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])

        mr_w = nt.nodes.new("ShaderNodeMapRange")
        mr_w.name = f"{PREFIX}MarkWearRng"
        mr_w.clamp = True
        mr_w.location = (bx - 460, by + 180)
        mr_w.inputs["To Min"].default_value = 0.86
        mr_w.inputs["To Max"].default_value = 1.00
        nt.links.new(ns.outputs["Fac"], mr_w.inputs["Value"])

        bc_in = bsdf.inputs["Base Color"]
        orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
        orig_val = tuple(bc_in.default_value)
        _, mf, c1, c2, c_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 220, by + 220), f"{PREFIX}MarkWearMul")
        mf.default_value = 0.70
        if orig_bc is not None:
            nt.links.new(orig_bc, c1)
        else:
            c1.default_value = orig_val
        nt.links.new(mr_w.outputs["Result"], c2)
        nt.links.new(c_out, bc_in)

        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.name = f"{PREFIX}MarkRoughRng"
        mr_r.clamp = True
        mr_r.location = (bx - 460, by - 120)
        mr_r.inputs["To Min"].default_value = 0.42
        mr_r.inputs["To Max"].default_value = 0.72
        nt.links.new(ns.outputs["Fac"], mr_r.inputs["Value"])
        _blend_roughness(nt, bsdf, mr_r.outputs["Result"], f"{PREFIX}MarkRoughBlend", 0.55, (bx - 220, by - 120))
        res["markings"].append(mname)

    # Anti-tiling en terreno y grama
    for mname in terrain_mats:
        mat = bpy.data.materials.get(mname)
        bsdf = _get_bsdf(mat)
        if bsdf is None or _has_marker(mat, f"{PREFIX}TerrMacroNoise"):
            continue
        nt = mat.node_tree
        bx, by = bsdf.location.x, bsdf.location.y
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}TerrGeom"
        geom.location = (bx - 1050, by + 260)

        ns1 = nt.nodes.new("ShaderNodeTexNoise")
        ns1.name = f"{PREFIX}TerrMacroNoise"
        ns1.location = (bx - 840, by + 340)
        ns1.inputs["Scale"].default_value = 0.018
        ns1.inputs["Detail"].default_value = 4.0
        ns1.inputs["Roughness"].default_value = 0.62
        nt.links.new(geom.outputs["Position"], ns1.inputs["Vector"])

        ns2 = nt.nodes.new("ShaderNodeTexNoise")
        ns2.name = f"{PREFIX}TerrMedNoise"
        ns2.location = (bx - 840, by + 160)
        ns2.inputs["Scale"].default_value = 0.11
        ns2.inputs["Detail"].default_value = 5.0
        ns2.inputs["Roughness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], ns2.inputs["Vector"])

        m1 = nt.nodes.new("ShaderNodeMath")
        m1.name = f"{PREFIX}TerrM1"
        m1.operation = "MULTIPLY"
        m1.inputs[1].default_value = 0.65
        m1.location = (bx - 660, by + 320)
        m2 = nt.nodes.new("ShaderNodeMath")
        m2.name = f"{PREFIX}TerrM2"
        m2.operation = "MULTIPLY"
        m2.inputs[1].default_value = 0.35
        m2.location = (bx - 660, by + 160)
        add = nt.nodes.new("ShaderNodeMath")
        add.name = f"{PREFIX}TerrAdd"
        add.operation = "ADD"
        add.location = (bx - 520, by + 260)
        nt.links.new(ns1.outputs["Fac"], m1.inputs[0])
        nt.links.new(ns2.outputs["Fac"], m2.inputs[0])
        nt.links.new(m1.outputs["Value"], add.inputs[0])
        nt.links.new(m2.outputs["Value"], add.inputs[1])

        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = f"{PREFIX}TerrVarRng"
        mr.clamp = True
        mr.location = (bx - 360, by + 260)
        mr.inputs["From Min"].default_value = 0.25
        mr.inputs["From Max"].default_value = 0.75
        mr.inputs["To Min"].default_value = 0.78
        mr.inputs["To Max"].default_value = 1.16
        nt.links.new(add.outputs["Value"], mr.inputs["Value"])

        bc_in = bsdf.inputs["Base Color"]
        orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
        orig_val = tuple(bc_in.default_value)
        _, mf, c1, c2, c_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 160, by + 260), f"{PREFIX}TerrVarMul")
        mf.default_value = 0.85
        if orig_bc is not None:
            nt.links.new(orig_bc, c1)
        else:
            c1.default_value = orig_val
        nt.links.new(mr.outputs["Result"], c2)
        nt.links.new(c_out, bc_in)
        res["terrain"].append(mname)

    # Relieve multi-escala y contraste ocre de tierra arida (preserva Alpha/EdgeFade)
    earth_relief_mats = (
        "Mat_M4_Terreno_IUAC_z18_PBR",
        "Mat_M4_Terreno_IUAC_z19_PBR",
        "Mat_SVBC_Ortofoto_Satelital",
        "Mat_Suelo_Terroso_PolyHaven_SVBC",
        "Mat_Suelo_Modulos_Tecnicos_Este_PH",
        "B3_Terreno_Extension_PBR",
        "M3_Grama_Silvestre",
    )
    earth_relief_done: list[str] = []
    for mname in earth_relief_mats:
        mat = bpy.data.materials.get(mname)
        bsdf = _get_bsdf(mat)
        if bsdf is None or _has_marker(mat, f"{PREFIX}EarthRelMacro"):
            continue
        nt = mat.node_tree
        bx, by = bsdf.location.x, bsdf.location.y

        geom_e = nt.nodes.new("ShaderNodeNewGeometry")
        geom_e.name = f"{PREFIX}EarthRelGeom"
        geom_e.location = (bx - 1350, by - 560)

        mp_m = nt.nodes.new("ShaderNodeMapping")
        mp_m.name = f"{PREFIX}EarthRelMacroMap"
        mp_m.inputs["Scale"].default_value = (1.0, 1.8, 1.0)
        mp_m.location = (bx - 1140, by - 460)
        nt.links.new(geom_e.outputs["Position"], mp_m.inputs["Vector"])

        ns_em = nt.nodes.new("ShaderNodeTexNoise")
        ns_em.name = f"{PREFIX}EarthRelMacro"
        ns_em.inputs["Scale"].default_value = 0.055
        ns_em.inputs["Detail"].default_value = 8.0
        ns_em.inputs["Roughness"].default_value = 0.68
        ns_em.inputs["Distortion"].default_value = 0.35
        ns_em.location = (bx - 920, by - 460)
        nt.links.new(mp_m.outputs["Vector"], ns_em.inputs["Vector"])

        ns_es = nt.nodes.new("ShaderNodeTexNoise")
        ns_es.name = f"{PREFIX}EarthRelMeso"
        ns_es.inputs["Scale"].default_value = 0.45
        ns_es.inputs["Detail"].default_value = 10.0
        ns_es.inputs["Roughness"].default_value = 0.75
        ns_es.location = (bx - 920, by - 680)
        nt.links.new(geom_e.outputs["Position"], ns_es.inputs["Vector"])

        vor_es = nt.nodes.new("ShaderNodeTexVoronoi")
        vor_es.name = f"{PREFIX}EarthRelVor"
        vor_es.inputs["Scale"].default_value = 0.35
        vor_es.location = (bx - 920, by - 900)
        nt.links.new(geom_e.outputs["Position"], vor_es.inputs["Vector"])

        _, meso_f, meso_a, meso_b, meso_out = _mix_node(nt, "FLOAT", "MIX", (bx - 700, by - 760), f"{PREFIX}EarthMesoMix")
        meso_f.default_value = 0.35
        nt.links.new(ns_es.outputs["Fac"], meso_a)
        nt.links.new(vor_es.outputs["Distance"], meso_b)

        ns_ef = nt.nodes.new("ShaderNodeTexNoise")
        ns_ef.name = f"{PREFIX}EarthRelFine"
        ns_ef.inputs["Scale"].default_value = 2.8
        ns_ef.inputs["Detail"].default_value = 8.0
        ns_ef.inputs["Roughness"].default_value = 0.72
        ns_ef.location = (bx - 920, by - 1100)
        nt.links.new(geom_e.outputs["Position"], ns_ef.inputs["Vector"])

        _chain_bump(nt, bsdf, ns_em.outputs["Fac"], f"{PREFIX}EarthBumpMacro", 0.52, 0.35, (bx - 480, by - 500))
        _chain_bump(nt, bsdf, meso_out, f"{PREFIX}EarthBumpMeso", 0.42, 0.10, (bx - 300, by - 660))
        _chain_bump(nt, bsdf, ns_ef.outputs["Fac"], f"{PREFIX}EarthBumpFine", 0.22, 0.025, (bx - 120, by - 820))

        is_grama = (mname == "M3_Grama_Silvestre")
        _splice_hsv(
            nt,
            bsdf,
            f"{PREFIX}EarthHSV",
            hue=0.492 if is_grama else 0.495,
            sat=1.12 if is_grama else 1.24,
            val=0.86 if is_grama else 0.88,
        )

        em_m1 = nt.nodes.new("ShaderNodeMath")
        em_m1.name = f"{PREFIX}EarthColM1"
        em_m1.operation = "MULTIPLY"
        em_m1.inputs[1].default_value = 0.60
        em_m1.location = (bx - 680, by + 340)
        em_m2 = nt.nodes.new("ShaderNodeMath")
        em_m2.name = f"{PREFIX}EarthColM2"
        em_m2.operation = "MULTIPLY"
        em_m2.inputs[1].default_value = 0.40
        em_m2.location = (bx - 680, by + 180)
        em_add = nt.nodes.new("ShaderNodeMath")
        em_add.name = f"{PREFIX}EarthColAdd"
        em_add.operation = "ADD"
        em_add.location = (bx - 520, by + 260)
        nt.links.new(ns_em.outputs["Fac"], em_m1.inputs[0])
        nt.links.new(ns_es.outputs["Fac"], em_m2.inputs[0])
        nt.links.new(em_m1.outputs["Value"], em_add.inputs[0])
        nt.links.new(em_m2.outputs["Value"], em_add.inputs[1])

        mr_ec = nt.nodes.new("ShaderNodeMapRange")
        mr_ec.name = f"{PREFIX}EarthColRng"
        mr_ec.clamp = True
        mr_ec.inputs["From Min"].default_value = 0.25
        mr_ec.inputs["From Max"].default_value = 0.75
        mr_ec.inputs["To Min"].default_value = 0.68
        mr_ec.inputs["To Max"].default_value = 1.18
        mr_ec.location = (bx - 360, by + 260)
        nt.links.new(em_add.outputs["Value"], mr_ec.inputs["Value"])

        bc_in = bsdf.inputs["Base Color"]
        orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
        orig_val = tuple(bc_in.default_value)
        _, ecf, ec1, ec2, ec_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 160, by + 260), f"{PREFIX}EarthColMul")
        ecf.default_value = 0.88
        if orig_bc is not None:
            nt.links.new(orig_bc, ec1)
        else:
            ec1.default_value = orig_val
        nt.links.new(mr_ec.outputs["Result"], ec2)

        final_bc_sock = ec_out
        if is_grama:
            mr_dr = nt.nodes.new("ShaderNodeMapRange")
            mr_dr.name = f"{PREFIX}EarthDryPatchRng"
            mr_dr.clamp = True
            mr_dr.inputs["From Min"].default_value = 0.48
            mr_dr.inputs["From Max"].default_value = 0.72
            mr_dr.inputs["To Min"].default_value = 0.0
            mr_dr.inputs["To Max"].default_value = 0.45
            mr_dr.location = (bx - 240, by + 480)
            nt.links.new(ns_em.outputs["Fac"], mr_dr.inputs["Value"])
            _, df, dc1, dc2, d_out = _mix_node(nt, "RGBA", "MIX", (bx - 40, by + 380), f"{PREFIX}EarthDryPatchMix")
            dc2.default_value = (0.34, 0.23, 0.11, 1.0)
            nt.links.new(mr_dr.outputs["Result"], df)
            nt.links.new(ec_out, dc1)
            final_bc_sock = d_out

        nt.links.new(final_bc_sock, bc_in)
        earth_relief_done.append(mname)
    res["earth_relief"] = earth_relief_done

    print(
        f"[lookdev_l4_v3] Capa 3 Vialidad/Terreno (G1): asph={len(res['asphalt'])} "
        f"conc={len(res['concrete'])} marks={len(res['markings'])} terr={len(res['terrain'])} "
        f"earth_relief={len(earth_relief_done)}",
        flush=True,
    )
    return res


# ---------------------------------------------------------------------------
# Capa 4 (G4): Vidrio arquitectonico delgado (sin artefactos Fresnel/TIR)
# ---------------------------------------------------------------------------
def _build_thin_glass(
    mat: Any,
    transp_rgb: tuple[float, float, float],
    gloss_rgb: tuple[float, float, float],
    shadow_rgb: tuple[float, float, float],
    gloss_rough: float,
    power_val: float,
    refl_min: float,
    refl_max: float,
    backface_shadow_pass: bool = False,
) -> None:
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (640, 0)

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.name = f"{PREFIX}GlassLW"
    lw.inputs["Blend"].default_value = 0.5
    lw.location = (-560, 220)

    pw = nt.nodes.new("ShaderNodeMath")
    pw.name = f"{PREFIX}GlassPow"
    pw.operation = "POWER"
    pw.inputs[1].default_value = power_val
    pw.location = (-360, 220)

    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.name = f"{PREFIX}GlassRng"
    mr.clamp = True
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = refl_min
    mr.inputs["To Max"].default_value = refl_max
    mr.location = (-160, 220)

    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.name = f"{PREFIX}GlassTransp"
    tr.inputs["Color"].default_value = (*transp_rgb, 1.0)
    tr.location = (-160, 20)

    gl = nt.nodes.new("ShaderNodeBsdfGlossy")
    gl.name = f"{PREFIX}GlassGlossy"
    gl.inputs["Color"].default_value = (*gloss_rgb, 1.0)
    gl.inputs["Roughness"].default_value = gloss_rough
    gl.location = (-160, -140)

    # Sutil ondulacion de vidrio float
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.name = f"{PREFIX}GlassGeom"
    geom.location = (-720, -240)
    ns = nt.nodes.new("ShaderNodeTexNoise")
    ns.name = f"{PREFIX}GlassNoise"
    ns.inputs["Scale"].default_value = 0.65
    ns.inputs["Detail"].default_value = 2.0
    ns.location = (-520, -240)
    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.name = f"{PREFIX}GlassBump"
    bmp.inputs["Strength"].default_value = 0.004
    bmp.inputs["Distance"].default_value = 0.010
    bmp.location = (-340, -240)
    nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
    nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], gl.inputs["Normal"])

    mx = nt.nodes.new("ShaderNodeMixShader")
    mx.name = f"{PREFIX}GlassMix"
    mx.location = (120, 80)

    lp = nt.nodes.new("ShaderNodeLightPath")
    lp.name = f"{PREFIX}GlassLP"
    lp.location = (120, 300)

    tr_sh = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr_sh.name = f"{PREFIX}GlassShadowTransp"
    tr_sh.inputs["Color"].default_value = (*shadow_rgb, 1.0)
    tr_sh.location = (120, -120)

    mx_sh = nt.nodes.new("ShaderNodeMixShader")
    mx_sh.name = f"{PREFIX}GlassShadowMix"
    mx_sh.location = (400, 40)

    nt.links.new(lw.outputs["Facing"], pw.inputs[0])
    nt.links.new(pw.outputs["Value"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], mx.inputs["Fac"])
    nt.links.new(tr.outputs["BSDF"], mx.inputs[1])
    nt.links.new(gl.outputs["BSDF"], mx.inputs[2])

    if backface_shadow_pass:
        mx_or = nt.nodes.new("ShaderNodeMath")
        mx_or.name = f"{PREFIX}GlassPassOr"
        mx_or.operation = "MAXIMUM"
        mx_or.location = (280, 260)
        nt.links.new(lp.outputs["Is Shadow Ray"], mx_or.inputs[0])
        nt.links.new(geom.outputs["Backfacing"], mx_or.inputs[1])
        nt.links.new(mx_or.outputs["Value"], mx_sh.inputs["Fac"])
    else:
        nt.links.new(lp.outputs["Is Shadow Ray"], mx_sh.inputs["Fac"])

    nt.links.new(mx.outputs["Shader"], mx_sh.inputs[1])
    nt.links.new(tr_sh.outputs["BSDF"], mx_sh.inputs[2])
    nt.links.new(mx_sh.outputs["Shader"], out.inputs["Surface"])


def upgrade_architectural_glass_v3(bpy: Any) -> dict[str, Any]:
    updated: list[str] = []

    for mname in ("Puerta_BK_Vidrio_Claro", "Puerta_BK_Vidrio_Claro.002"):
        mat = bpy.data.materials.get(mname)
        if mat is not None:
            _build_thin_glass(
                mat,
                transp_rgb=(0.935, 0.985, 0.960),
                gloss_rgb=(0.97, 0.995, 1.0),
                shadow_rgb=(0.985, 0.995, 0.985),
                gloss_rough=0.015,
                power_val=3.5,
                refl_min=0.04,
                refl_max=0.28,
                backface_shadow_pass=False,
            )
            updated.append(mname)

    for mname, cfg in {
        "Vidrio_Reflectivo_Azul_Oscuro": ((0.08, 0.30, 0.54), (0.34, 0.80, 1.0), (0.86, 0.93, 0.98), 0.022, 2.2, 0.36, 0.86, True),
        "Vidrio_Loggia_Oscuro_Reflectivo": ((0.08, 0.28, 0.50), (0.34, 0.78, 0.98), (0.86, 0.93, 0.98), 0.030, 2.3, 0.34, 0.82, True),
        "Vidrio_Azul_Interior_Translucido": ((0.30, 0.80, 0.98), (0.50, 0.90, 1.0), (0.86, 0.93, 0.98), 0.035, 2.6, 0.06, 0.38, False),
        "Vidrio_ATC_Cabina_TWR": ((0.80, 0.88, 0.91), (0.88, 0.94, 0.98), (0.92, 0.96, 0.98), 0.020, 2.8, 0.04, 0.30, False),
    }.items():
        mat = bpy.data.materials.get(mname)
        if mat is not None:
            _build_thin_glass(mat, *cfg)
            updated.append(mname)

    print(f"[lookdev_l4_v3] Capa 4 Vidrios (G4): {len(updated)} mats -> {updated}", flush=True)
    return {"updated": updated}


# ---------------------------------------------------------------------------
# Capa 5 (G5/G6): Pisos pulidos, paredes/techos, estuco azul y azotea
# ---------------------------------------------------------------------------
def upgrade_arch_surfaces_v3(bpy: Any) -> dict[str, Any]:
    res = {"floors": [], "walls_ceilings": [], "stucco": [], "roof": []}

    # Pisos interiores semi-pulidos + juntas 60x60 cm
    floor_mats = (
        "Bano_Piso_Granito_Gris",
        "Bano_Piso_Granito_Gris.001",
        "Bano_Piso_Granito_Gris.002",
        "Int_Terrazzo_PB_Gris",
        "Int_Terrazzo_PA_Crema",
        "Int_Terrazzo_Escalera_Claro",
        "PA_Piso_Ceramica_Aula_BK",
        "Comedor_Piso_Porcelanato_Marfil",
        "M2_Piso_Ceramico_PBR",
        "M5_Piso_Porcelanato_Gris",
    )
    for mname in floor_mats:
        mat = bpy.data.materials.get(mname)
        bsdf = _get_bsdf(mat)
        if bsdf is None or _has_marker(mat, f"{PREFIX}FloorBrick"):
            continue
        nt = mat.node_tree
        bx, by = bsdf.location.x, bsdf.location.y

        # Recalibrar rango v2 si existe; si no, crear uno nuevo
        is_aula_pa = (mname == "PA_Piso_Ceramica_Aula_BK")
        r_min = 0.05 if is_aula_pa else 0.07
        r_max = 0.13 if is_aula_pa else 0.17
        r2 = nt.nodes.get("IUAC_LD2_RoughRng")
        b2 = nt.nodes.get("IUAC_LD2_RoughBlend")
        if r2 is not None:
            r2.inputs["To Min"].default_value = r_min
            r2.inputs["To Max"].default_value = r_max
            if b2 is not None:
                b2.inputs[0].default_value = 0.65
        else:
            geom_r = nt.nodes.new("ShaderNodeNewGeometry")
            geom_r.name = f"{PREFIX}FloorRGeom"
            geom_r.location = (bx - 820, by - 140)
            ns_r = nt.nodes.new("ShaderNodeTexNoise")
            ns_r.name = f"{PREFIX}FloorRNoise"
            ns_r.inputs["Scale"].default_value = 2.2
            ns_r.inputs["Detail"].default_value = 5.0
            ns_r.location = (bx - 620, by - 140)
            mr_r = nt.nodes.new("ShaderNodeMapRange")
            mr_r.name = f"{PREFIX}FloorRough"
            mr_r.clamp = True
            mr_r.inputs["To Min"].default_value = r_min
            mr_r.inputs["To Max"].default_value = r_max
            mr_r.location = (bx - 420, by - 140)
            nt.links.new(geom_r.outputs["Position"], ns_r.inputs["Vector"])
            nt.links.new(ns_r.outputs["Fac"], mr_r.inputs["Value"])
            _blend_roughness(nt, bsdf, mr_r.outputs["Result"], f"{PREFIX}FloorRBlend", 0.65, (bx - 210, by - 140))

        _set_bsdf_input(bsdf, ("Coat Weight", "Coat", "Clearcoat"), 0.38 if is_aula_pa else 0.25)
        _set_bsdf_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), 0.04 if is_aula_pa else 0.06)

        root_obj = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
        if root_obj is not None:
            geom = nt.nodes.new("ShaderNodeTexCoord")
            geom.name = f"{PREFIX}FloorGeom"
            geom.object = root_obj
            vec_out = geom.outputs["Object"]
        else:
            geom = nt.nodes.new("ShaderNodeNewGeometry")
            geom.name = f"{PREFIX}FloorGeom"
            vec_out = geom.outputs["Position"]
        geom.location = (bx - 860, by - 420)
        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.name = f"{PREFIX}FloorBrick"
        brick.location = (bx - 600, by - 420)
        brick.offset = 0.0
        if is_aula_pa:
            brick.inputs["Scale"].default_value = 1.0
            brick.inputs["Brick Width"].default_value = 0.45
            brick.inputs["Row Height"].default_value = 0.45
            brick.inputs["Mortar Size"].default_value = 0.0045
        else:
            brick.inputs["Scale"].default_value = 1.6667  # 1/1.6667 = 0.60 m x 0.60 m
            brick.inputs["Brick Width"].default_value = 1.0
            brick.inputs["Row Height"].default_value = 1.0
            brick.inputs["Mortar Size"].default_value = 0.008
        brick.inputs["Mortar Smooth"].default_value = 0.25
        brick.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
        brick.inputs["Color2"].default_value = (0.98, 0.98, 0.98, 1.0)
        brick.inputs["Mortar"].default_value = (0.55, 0.55, 0.55, 1.0)
        nt.links.new(vec_out, brick.inputs["Vector"])

        _chain_bump(nt, bsdf, brick.outputs["Fac"], f"{PREFIX}FloorGroutBump", 0.14, 0.003, (bx - 220, by - 420))

        bc_in = bsdf.inputs["Base Color"]
        orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
        orig_val = tuple(bc_in.default_value)
        _, gm, gc1, gc2, g_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 160, by + 240), f"{PREFIX}FloorGroutMul")
        gm.default_value = 0.28
        if orig_bc is not None:
            nt.links.new(orig_bc, gc1)
        else:
            gc1.default_value = orig_val
        nt.links.new(brick.outputs["Color"], gc2)
        nt.links.new(g_out, bc_in)
        res["floors"].append(mname)

    # Paredes blancas y techos acusticos
    for mname in (
        "Pared_Pintura_Blanca_Cepillada",
        "Pared_Pintura_Blanca_Cepillada.001",
        "Pared_Pintura_Blanca_Cepillada.002",
        "Int_Pared_Blanca_Satin",
    ):
        mat = bpy.data.materials.get(mname)
        bsdf = _get_bsdf(mat)
        if bsdf is None or _has_marker(mat, f"{PREFIX}RollerBump"):
            continue
        nt = mat.node_tree
        bx, by = bsdf.location.x, bsdf.location.y
        _splice_hsv(nt, bsdf, f"{PREFIX}WallWhiteHSV", sat=1.0, val=0.97)
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}RollerGeom"
        geom.location = (bx - 760, by - 360)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = f"{PREFIX}RollerNoise"
        ns.inputs["Scale"].default_value = 380.0
        ns.inputs["Detail"].default_value = 5.0
        ns.location = (bx - 540, by - 360)
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
        _chain_bump(nt, bsdf, ns.outputs["Fac"], f"{PREFIX}RollerBump", 0.025, 0.002, (bx - 240, by - 360))
        res["walls_ceilings"].append(mname)

    ceil_ac = bpy.data.materials.get("PA_Techo_Modular_Acustico_BK")
    bsdf_ca = _get_bsdf(ceil_ac)
    if bsdf_ca is not None and not _has_marker(ceil_ac, f"{PREFIX}CeilStippleBump"):
        nt = ceil_ac.node_tree
        bx, by = bsdf_ca.location.x, bsdf_ca.location.y
        _splice_hsv(nt, bsdf_ca, f"{PREFIX}CeilHSV", sat=0.72, val=0.98)
        for n in nt.nodes:
            if n.type == "VALTORGB":
                els = n.color_ramp.elements
                if len(els) >= 2:
                    els[0].color = (0.16, 0.16, 0.17, 1.0)
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}CeilGeom"
        geom.location = (bx - 760, by - 380)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = f"{PREFIX}CeilNoise"
        ns.inputs["Scale"].default_value = 260.0
        ns.inputs["Detail"].default_value = 6.0
        ns.location = (bx - 540, by - 380)
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
        _chain_bump(nt, bsdf_ca, ns.outputs["Fac"], f"{PREFIX}CeilStippleBump", 0.06, 0.003, (bx - 240, by - 380))
        res["walls_ceilings"].append(ceil_ac.name)

    for mname, val in (("M5_Techo_Reticula_Blanca", 0.72), ("Plafon_Blanco_Mate", 0.88)):
        mat = bpy.data.materials.get(mname)
        bsdf = _get_bsdf(mat)
        if bsdf is not None and _splice_hsv(mat.node_tree, bsdf, f"{PREFIX}CeilDarkHSV", sat=1.0, val=val):
            res["walls_ceilings"].append(mname)

    # Estuco azul IUAC (finer bump + desaturacion + escurridos verticales de lluvia)
    for mname in ("Pared_Estuco_Azul_Aviacion", "Pared_Azul_Rustica_TWR"):
        mat = bpy.data.materials.get(mname)
        bsdf = _get_bsdf(mat)
        if bsdf is None:
            continue
        nt = mat.node_tree
        changed = False
        for n in nt.nodes:
            if n.type == "BUMP":
                if n.inputs["Strength"].default_value > 0.18:
                    n.inputs["Strength"].default_value = 0.18
                    changed = True
                if n.inputs["Distance"].default_value > 0.004:
                    n.inputs["Distance"].default_value = 0.003
                    changed = True
            elif n.type == "NORMAL_MAP":
                if n.inputs["Strength"].default_value > 0.30:
                    n.inputs["Strength"].default_value = 0.30
                    changed = True

        if not mat.get("iuac_ld3_stucco_scaled"):
            for n in nt.nodes:
                if n.type == "MAPPING":
                    sc = n.inputs["Scale"].default_value
                    n.inputs["Scale"].default_value = (sc[0] * 2.2, sc[1] * 2.2, sc[2] * 2.2)
            mat["iuac_ld3_stucco_scaled"] = True
            changed = True

        if not _has_marker(mat, f"{PREFIX}StuccoHSV"):
            bx, by = bsdf.location.x, bsdf.location.y
            _splice_hsv(nt, bsdf, f"{PREFIX}StuccoHSV", sat=0.92, val=0.96)
            geom = nt.nodes.new("ShaderNodeNewGeometry")
            geom.name = f"{PREFIX}StreakGeom"
            geom.location = (bx - 960, by + 560)
            mp = nt.nodes.new("ShaderNodeMapping")
            mp.name = f"{PREFIX}StreakMap"
            mp.inputs["Scale"].default_value = (1.6, 1.6, 0.22)
            mp.location = (bx - 760, by + 560)
            ns = nt.nodes.new("ShaderNodeTexNoise")
            ns.name = f"{PREFIX}StreakNoise"
            ns.inputs["Scale"].default_value = 1.0
            ns.inputs["Detail"].default_value = 6.0
            ns.inputs["Roughness"].default_value = 0.65
            ns.location = (bx - 560, by + 560)
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.name = f"{PREFIX}StreakRng"
            mr.clamp = True
            mr.inputs["From Min"].default_value = 0.30
            mr.inputs["From Max"].default_value = 0.72
            mr.inputs["To Min"].default_value = 0.86
            mr.inputs["To Max"].default_value = 1.02
            mr.location = (bx - 360, by + 560)
            nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
            nt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])
            nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])

            bc_in = bsdf.inputs["Base Color"]
            orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
            orig_val = tuple(bc_in.default_value)
            _, sf, sc1, sc2, s_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 120, by + 480), f"{PREFIX}StreakMul")
            sf.default_value = 0.72
            if orig_bc is not None:
                nt.links.new(orig_bc, sc1)
            else:
                sc1.default_value = orig_val
            nt.links.new(mr.outputs["Result"], sc2)
            nt.links.new(s_out, bc_in)
            changed = True

        if changed:
            res["stucco"].append(mname)

    # Azotea terracota intemperizada (tono rojo ladrillo-terracota vibrante + relieve de laminas)
    roof_mat = bpy.data.materials.get("Membrana_Azotea_Rojo_Terracota_PBR")
    bsdf_r = _get_bsdf(roof_mat)
    if bsdf_r is not None:
        nt = roof_mat.node_tree
        _splice_hsv(nt, bsdf_r, f"{PREFIX}RoofHSV", hue=0.492, sat=1.42, val=0.95)
        pr = nt.nodes.get("IUAC_LD2_PatchRng")
        if pr is not None:
            pr.inputs["To Max"].default_value = 0.22
        elif not _has_marker(roof_mat, f"{PREFIX}RoofWeatherNoise"):
            bx, by = bsdf_r.location.x, bsdf_r.location.y
            geom = nt.nodes.new("ShaderNodeNewGeometry")
            geom.name = f"{PREFIX}RoofWGeom"
            geom.location = (bx - 880, by + 420)
            ns = nt.nodes.new("ShaderNodeTexNoise")
            ns.name = f"{PREFIX}RoofWeatherNoise"
            ns.inputs["Scale"].default_value = 0.28
            ns.inputs["Detail"].default_value = 6.0
            ns.inputs["Roughness"].default_value = 0.68
            ns.location = (bx - 660, by + 420)
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.name = f"{PREFIX}RoofWRng"
            mr.clamp = True
            mr.inputs["From Min"].default_value = 0.42
            mr.inputs["From Max"].default_value = 0.72
            mr.inputs["To Min"].default_value = 0.0
            mr.inputs["To Max"].default_value = 0.22
            mr.location = (bx - 440, by + 420)
            nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
            nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
            bc_in = bsdf_r.inputs["Base Color"]
            orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
            orig_val = tuple(bc_in.default_value)
            _, wf, wc1, wc2, w_out = _mix_node(nt, "RGBA", "MIX", (bx - 180, by + 380), f"{PREFIX}RoofWeatherMix")
            wc2.default_value = (0.14, 0.045, 0.028, 1.0)
            nt.links.new(mr.outputs["Result"], wf)
            if orig_bc is not None:
                nt.links.new(orig_bc, wc1)
            else:
                wc1.default_value = orig_val
            nt.links.new(w_out, bc_in)

        pm2 = nt.nodes.get("IUAC_LD2_PatchMix")
        if pm2 is not None:
            if pm2.bl_idname == "ShaderNodeMix":
                pm2.inputs[7].default_value = (0.14, 0.045, 0.028, 1.0)
            else:
                pm2.inputs[2].default_value = (0.14, 0.045, 0.028, 1.0)
        rr2 = nt.nodes.get("IUAC_LD2_RoughRng")
        if rr2 is not None:
            rr2.inputs["To Min"].default_value = 0.40
            rr2.inputs["To Max"].default_value = 0.64
        _set_bsdf_input(bsdf_r, ("Coat Weight", "Coat", "Clearcoat"), 0.12)
        _set_bsdf_input(bsdf_r, ("Coat Roughness", "Clearcoat Roughness"), 0.35)

        ao2 = nt.nodes.get("IUAC_LD2_AO")
        ao2_m = nt.nodes.get("IUAC_LD2_AOMul")
        if ao2 is not None:
            ao2.inputs["Distance"].default_value = 2.2
        if ao2_m is not None:
            ao2_m.inputs[0].default_value = 0.35
        rw2 = nt.nodes.get("IUAC_LD2_RoofWave")
        if rw2 is not None:
            rw2.inputs["Scale"].default_value = 1.6
        wb = nt.nodes.get("IUAC_LD2_WaveBump")
        if wb is not None:
            wb.inputs["Strength"].default_value = 0.22
        elif not _has_marker(roof_mat, f"{PREFIX}RoofWaveBump"):
            bx, by = bsdf_r.location.x, bsdf_r.location.y
            geom_w = nt.nodes.new("ShaderNodeNewGeometry")
            geom_w.name = f"{PREFIX}RoofWaveGeom"
            geom_w.location = (bx - 760, by - 440)
            wv = nt.nodes.new("ShaderNodeTexWave")
            wv.name = f"{PREFIX}RoofWave"
            wv.wave_type = "BANDS"
            wv.bands_direction = "X"
            wv.wave_profile = "SAW"
            wv.inputs["Scale"].default_value = 1.6
            wv.inputs["Distortion"].default_value = 0.35
            wv.location = (bx - 540, by - 440)
            nt.links.new(geom_w.outputs["Position"], wv.inputs["Vector"])
            _chain_bump(nt, bsdf_r, wv.outputs["Fac"], f"{PREFIX}RoofWaveBump", 0.22, 0.02, (bx - 240, by - 440))
        res["roof"].append(roof_mat.name)

    print(
        f"[lookdev_l4_v3] Capa 5 Superficies (G5/G6): floors={len(res['floors'])} "
        f"walls_ceil={len(res['walls_ceilings'])} stucco={len(res['stucco'])} roof={len(res['roof'])}",
        flush=True,
    )
    return res


# ---------------------------------------------------------------------------
# Capa 6 (G7): Persianas translucidas, TV/pizarras, auditorio y luces APP
# ---------------------------------------------------------------------------
def upgrade_interiors_and_lighting_v3(bpy: Any) -> dict[str, Any]:
    res = {"blinds": False, "tv_boards": [], "auditorium_chair": False, "app_lights": 0}

    # Cortinas textiles azul rey plisadas con translucidez suave (sin rendijas de persiana vertical)
    curt = bpy.data.materials.get("PA_Cortina_Azul_Rey")
    if curt is not None:
        curt.use_nodes = True
        nt = curt.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (920, 0)

        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.name = f"{PREFIX}CurtTC"
        tc.location = (-860, 120)

        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = f"{PREFIX}CurtWeave"
        ns.inputs["Scale"].default_value = 180.0
        ns.inputs["Detail"].default_value = 5.0
        ns.inputs["Roughness"].default_value = 0.65
        ns.location = (-620, 120)
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])

        mr_c = nt.nodes.new("ShaderNodeMapRange")
        mr_c.name = f"{PREFIX}CurtShadeRng"
        mr_c.clamp = True
        mr_c.inputs["To Min"].default_value = 0.86
        mr_c.inputs["To Max"].default_value = 1.14
        mr_c.location = (-380, 180)
        nt.links.new(ns.outputs["Fac"], mr_c.inputs["Value"])

        _, cf, c1, c2, c_out = _mix_node(nt, "RGBA", "MULTIPLY", (-180, 220), f"{PREFIX}CurtColMul")
        cf.default_value = 0.45
        c1.default_value = (0.018, 0.135, 0.62, 1.0)
        nt.links.new(mr_c.outputs["Result"], c2)

        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.name = f"{PREFIX}CurtBSDF"
        bsdf.location = (40, 220)
        nt.links.new(c_out, bsdf.inputs["Base Color"])
        _set_bsdf_input(bsdf, ("Roughness",), 0.72)
        _set_bsdf_input(bsdf, ("Sheen Weight", "Sheen"), 0.45)

        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.name = f"{PREFIX}CurtBump"
        bmp.inputs["Strength"].default_value = 0.045
        bmp.inputs["Distance"].default_value = 0.004
        bmp.location = (-200, -40)
        nt.links.new(ns.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

        trl = nt.nodes.new("ShaderNodeBsdfTranslucent")
        trl.name = f"{PREFIX}CurtTransluc"
        trl.inputs["Color"].default_value = (0.08, 0.34, 0.94, 1.0)
        trl.location = (40, -80)

        mx1 = nt.nodes.new("ShaderNodeMixShader")
        mx1.name = f"{PREFIX}CurtMix"
        mx1.inputs["Fac"].default_value = 0.28
        mx1.location = (320, 80)
        nt.links.new(bsdf.outputs["BSDF"], mx1.inputs[1])
        nt.links.new(trl.outputs["BSDF"], mx1.inputs[2])

        lp = nt.nodes.new("ShaderNodeLightPath")
        lp.name = f"{PREFIX}CurtLP"
        lp.location = (320, 280)

        tr_s = nt.nodes.new("ShaderNodeBsdfTransparent")
        tr_s.name = f"{PREFIX}CurtShadowTint"
        tr_s.inputs["Color"].default_value = (0.58, 0.72, 0.92, 1.0)
        tr_s.location = (320, -180)

        mx_sh = nt.nodes.new("ShaderNodeMixShader")
        mx_sh.name = f"{PREFIX}CurtShadowBlend"
        mx_sh.inputs["Fac"].default_value = 0.55
        mx_sh.location = (540, -120)
        nt.links.new(mx1.outputs["Shader"], mx_sh.inputs[1])
        nt.links.new(tr_s.outputs["BSDF"], mx_sh.inputs[2])

        mx2 = nt.nodes.new("ShaderNodeMixShader")
        mx2.name = f"{PREFIX}CurtShadowMix"
        mx2.location = (740, 40)
        nt.links.new(lp.outputs["Is Shadow Ray"], mx2.inputs["Fac"])
        nt.links.new(mx1.outputs["Shader"], mx2.inputs[1])
        nt.links.new(mx_sh.outputs["Shader"], mx2.inputs[2])
        nt.links.new(mx2.outputs["Shader"], out.inputs["Surface"])
        res["blinds"] = True

    # TV y pizarras reflectivas
    tv_mat = bpy.data.materials.get("screen matte.001")
    bsdf_tv = _get_bsdf(tv_mat)
    if bsdf_tv is not None:
        _set_bsdf_input(bsdf_tv, ("Base Color",), (0.008, 0.009, 0.012, 1.0), unlink=True)
        _set_bsdf_input(bsdf_tv, ("Roughness",), 0.045, unlink=True)
        _set_bsdf_input(bsdf_tv, ("Coat Weight", "Coat", "Clearcoat"), 0.65)
        _set_bsdf_input(bsdf_tv, ("Emission Strength",), 0.0, unlink=True)
        res["tv_boards"].append(tv_mat.name)

    for bn in ("PA_Pizarra_Acrilica_Blanca", "Coord_Pizarra_Blanca.001"):
        bm = bpy.data.materials.get(bn)
        bb = _get_bsdf(bm)
        if bb is not None:
            _set_bsdf_input(bb, ("Roughness",), 0.09, unlink=True)
            _set_bsdf_input(bb, ("Coat Weight", "Coat", "Clearcoat"), 0.45)
            res["tv_boards"].append(bn)

    # Sillas del Auditorio
    chair_mat = bpy.data.materials.get("Tela_Gris_Antracita")
    bsdf_ch = _get_bsdf(chair_mat)
    if bsdf_ch is not None:
        _set_bsdf_input(bsdf_ch, ("Emission Strength",), 0.0, unlink=True)
        _set_bsdf_input(bsdf_ch, ("Roughness",), 0.82, unlink=True)
        _set_bsdf_input(bsdf_ch, ("Sheen Weight", "Sheen"), 0.35)
        _splice_hsv(chair_mat.node_tree, bsdf_ch, f"{PREFIX}ChairHSV", sat=1.0, val=1.45)
        res["auditorium_chair"] = True

    # Luces APP (M5): mas contraste para dominancia de pantallas radar
    for lo in bpy.data.objects:
        if lo.type != "LIGHT" or lo.get("iuac_ld3_tuned"):
            continue
        if lo.name.startswith("M5_Luz_Foseado_"):
            lo.data.energy = float(lo.data.energy) * 0.35
            lo["iuac_ld3_tuned"] = True
            res["app_lights"] += 1
        elif lo.name.startswith("M5_Luz_Acento_"):
            lo.data.energy = float(lo.data.energy) * 0.65
            lo["iuac_ld3_tuned"] = True
            res["app_lights"] += 1

    print(f"[lookdev_l4_v3] Capa 6 Interiores/Luces (G7): {res}", flush=True)
    return res


# ---------------------------------------------------------------------------
# Capa 7 (G8): Taller Kilo, Laptops ATC UI, HVAC Azoteas y Hangares
# ---------------------------------------------------------------------------
def _generate_laptop_atc_image(bpy: Any) -> Any:
    """Genera textura 1024x640 de radar/navegacion SVBC en memoria y la empaqueta."""
    name = f"{PREFIX}Laptop_ATC_UI.png"
    existing = bpy.data.images.get(name)
    if existing is not None:
        return existing

    w, h = 1024, 640
    try:
        from PIL import Image, ImageDraw

        im = Image.new("RGBA", (w, h), (6, 16, 30, 255))
        dr = ImageDraw.Draw(im)

        # Barra superior y paneles laterals abstractos (sin texto ilegible)
        dr.rectangle([0, 0, w, 40], fill=(10, 28, 52, 255))
        dr.line([0, 40, w, 40], fill=(35, 175, 225, 255), width=2)
        for i, col in enumerate(((28, 170, 225), (42, 200, 145), (245, 175, 55), (220, 75, 75))):
            dr.rectangle([20 + i * 74, 12, 78 + i * 74, 28], fill=(*col, 255))

        # Area radar central-izquierda
        cx, cy = 370, 340
        for r in (60, 120, 180, 240):
            dr.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(42, 175, 235, 255), width=3)
        dr.line([cx - 255, cy, cx + 255, cy], fill=(28, 125, 175, 255), width=2)
        dr.line([cx, cy - 255, cx, cy + 255], fill=(28, 125, 175, 255), width=2)
        # Pistas en centro (SVBC 15/33 y 02/20 cruzadas)
        dr.line([cx - 12, cy - 32, cx + 12, cy + 32], fill=(220, 240, 255, 255), width=4)
        dr.line([cx - 26, cy + 16, cx + 26, cy - 16], fill=(140, 210, 240, 255), width=3)
        # Barrido cian simulado
        dr.pieslice([cx - 240, cy - 240, cx + 240, cy + 240], start=300, end=338, fill=(22, 165, 205, 70))
        dr.line([cx, cy, cx + int(240 * math.cos(math.radians(338))), cy + int(240 * math.sin(math.radians(338)))], fill=(95, 235, 255, 255), width=3)

        # Trazas radar sinteticas
        tracks = [
            (cx - 140, cy - 90, 26, -12, (80, 240, 195)),
            (cx + 110, cy - 135, -18, 18, (80, 240, 195)),
            (cx + 150, cy + 80, -24, -10, (250, 200, 75)),
            (cx - 95, cy + 130, 22, -16, (80, 225, 255)),
            (cx + 42, cy - 58, -14, 14, (245, 95, 95)),
        ]
        for tx, ty, dx, dy, tcol in tracks:
            dr.rectangle([tx - 6, ty - 6, tx + 6, ty + 6], outline=(*tcol, 255), width=3)
            dr.line([tx, ty, tx + dx, ty + dy], fill=(*tcol, 255), width=2)
            dr.line([tx + 8, ty - 8, tx + 48, ty - 8], fill=(*tcol, 255), width=2)
            dr.line([tx + 8, ty - 2, tx + 34, ty - 2], fill=(160, 210, 235, 255), width=1)

        # Panel lateral derecho (telemetria limpia en bloques/graficas)
        px0, px1 = 710, 996
        for idx, (y0, y1, ac) in enumerate(((64, 190, (35, 190, 235)), (210, 390, (48, 210, 150)), (410, 610, (245, 175, 55)))):
            dr.rectangle([px0, y0, px1, y1], fill=(10, 24, 44, 255), outline=(28, 110, 155, 255), width=2)
            dr.rectangle([px0 + 10, y0 + 10, px0 + 110, y0 + 22], fill=(*ac, 255))
            if idx == 0:
                for b in range(6):
                    bh = 24 + ((b * 29) % 58)
                    dr.rectangle([px0 + 22 + b * 40, y1 - 18 - bh, px0 + 46 + b * 40, y1 - 18], fill=(*ac, 255))
            elif idx == 1:
                for r in range(6):
                    lw_r = 90 + ((r * 47) % 140)
                    dr.rectangle([px0 + 18, y0 + 42 + r * 22, px0 + 18 + lw_r, y0 + 50 + r * 22], fill=(60, 175, 215, 255))
            else:
                pts = [(px0 + 20 + k * 24, y1 - 35 - int(55 * (0.5 + 0.45 * math.sin(k * 0.7)))) for k in range(11)]
                dr.line(pts, fill=(*ac, 255), width=3)

        fd, tmp_png = tempfile.mkstemp(prefix="iuac_ld3_atc_", suffix=".png")
        os.close(fd)
        try:
            im.save(tmp_png, format="PNG")
            img = bpy.data.images.load(tmp_png, check_existing=False)
            img.name = name
            img.colorspace_settings.name = "sRGB"
            img.pack()
            return img
        finally:
            if os.path.exists(tmp_png):
                os.remove(tmp_png)
    except Exception:
        # Fallback puro en memoria sin PIL
        img = bpy.data.images.new(name, width=w, height=h, alpha=True)
        img.colorspace_settings.name = "sRGB"
        px = [0.0] * (w * h * 4)
        cx, cy = 370.0, 320.0
        for y in range(h):
            for x in range(w):
                idx = (y * w + x) * 4
                r, g, b = 0.025, 0.065, 0.125
                d = math.hypot(x - cx, y - cy)
                if any(abs(d - rr) < 1.8 for rr in (60, 120, 180, 240)):
                    r, g, b = 0.10, 0.56, 0.78
                if x > 720 and 60 < y < 580 and ((y % 40) < 4):
                    r, g, b = 0.18, 0.72, 0.85
                px[idx] = r
                px[idx + 1] = g
                px[idx + 2] = b
                px[idx + 3] = 1.0
        img.pixels[:] = px
        img.pack()
        return img


def _make_box_mesh(bpy: Any, name: str, dims: tuple[float, float, float]) -> Any:
    sx, sy, sz = dims[0] * 0.5, dims[1] * 0.5, dims[2] * 0.5
    verts = [
        (-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
        (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz),
    ]
    faces = [
        (0, 1, 2, 3), (4, 5, 6, 7),
        (0, 1, 5, 4), (2, 3, 7, 6),
        (0, 3, 7, 4), (1, 2, 6, 5),
    ]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def _make_cylinder_mesh(bpy: Any, name: str, radius: float, height: float, segs: int = 20) -> Any:
    verts = []
    hz = height * 0.5
    for z in (-hz, hz):
        for i in range(segs):
            ang = 2.0 * math.pi * i / segs
            verts.append((radius * math.cos(ang), radius * math.sin(ang), z))
    faces = [
        tuple(range(segs - 1, -1, -1)),
        tuple(range(segs, 2 * segs)),
    ]
    for i in range(segs):
        ni = (i + 1) % segs
        faces.append((i, ni, segs + ni, segs + i))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def _inspect_and_fix_taller_cabinet(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Vector

    info: dict[str, Any] = {
        "cube030_found": False,
        "cube030_hi_polys": 0,
        "cube030_hi_fwd_polys": 0,
        "faces_removed": 0,
        "cabinets_created": [],
        "template_hi_objects": [],
    }
    col_wb = bpy.data.collections.get("Taller_Tpl_workbench_station")
    if col_wb is None:
        return info

    # Inspeccionar TODOS los objetos del template en coordenadas del template (world)
    for o in col_wb.all_objects:
        if o.type != "MESH" or not o.data:
            continue
        mw = o.matrix_world
        hi_pts = []
        for p in o.data.polygons:
            wc = mw @ p.center
            if wc.z > 1.62 and wc.y < 0.27:
                hi_pts.append(wc)
        if hi_pts:
            xs = [v.x for v in hi_pts]
            ys = [v.y for v in hi_pts]
            zs = [v.z for v in hi_pts]
            info["template_hi_objects"].append({
                "name": o.name,
                "count": len(hi_pts),
                "bbox": [round(min(xs), 3), round(max(xs), 3), round(min(ys), 3), round(max(ys), 3), round(min(zs), 3), round(max(zs), 3)],
            })

    o30 = bpy.data.objects.get("Cube.030")
    if o30 is None or o30.type != "MESH":
        return info
    info["cube030_found"] = True
    mw = o30.matrix_world
    hi_p = [mw @ p.center for p in o30.data.polygons if (mw @ p.center).z > 1.62]
    hi_fwd = [mw @ p.center for p in o30.data.polygons if (mw @ p.center).z > 1.63 and (mw @ p.center).y < 0.27]
    info["cube030_hi_polys"] = len(hi_p)
    info["cube030_hi_fwd_polys"] = len(hi_fwd)

    if hi_fwd and not o30.get("iuac_ld3_cabinet_cleaned"):
        bm = bmesh.new()
        bm.from_mesh(o30.data)
        to_del = [f for f in bm.faces if (mw @ f.calc_center_median()).z > 1.63 and (mw @ f.calc_center_median()).y < 0.27]
        info["faces_removed"] = len(to_del)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")
            bm.to_mesh(o30.data)
            o30.data.update()
        bm.free()
        o30["iuac_ld3_cabinet_cleaned"] = True

    if hi_fwd or o30.get("iuac_ld3_cabinet_cleaned"):
        # Crear 2 gabinetes metalicos limpios + tira LED inferior dentro de Taller_Tpl_workbench_station
        mat_cab = bpy.data.materials.get(f"{PREFIX}Taller_Gabinete_Negro")
        if mat_cab is None:
            mat_cab = bpy.data.materials.new(f"{PREFIX}Taller_Gabinete_Negro")
            mat_cab.use_nodes = True
            bs = _get_bsdf(mat_cab)
            _set_bsdf_input(bs, ("Base Color",), (0.045, 0.048, 0.052, 1.0))
            _set_bsdf_input(bs, ("Metallic",), 0.72)
            _set_bsdf_input(bs, ("Roughness",), 0.36)

        mat_led = bpy.data.materials.get(f"{PREFIX}Taller_LED_Strip")
        if mat_led is None:
            mat_led = bpy.data.materials.new(f"{PREFIX}Taller_LED_Strip")
            mat_led.use_nodes = True
            bs = _get_bsdf(mat_led)
            _set_bsdf_input(bs, ("Base Color",), (1.0, 0.98, 0.94, 1.0))
            _set_bsdf_input(bs, ("Emission Color", "Emission"), (1.0, 0.97, 0.90, 1.0))
            _set_bsdf_input(bs, ("Emission Strength",), 12.0)

        specs = [
            (f"{PREFIX}Taller_Gabinete_Izq", (-0.68, 0.14, 1.77), (0.80, 0.32, 0.24), mat_cab, True),
            (f"{PREFIX}Taller_Gabinete_Der", (0.15, 0.14, 1.77), (0.80, 0.32, 0.24), mat_cab, True),
            (f"{PREFIX}Taller_LED_Strip_Izq", (-0.68, 0.08, 1.646), (0.70, 0.03, 0.014), mat_led, False),
            (f"{PREFIX}Taller_LED_Strip_Der", (0.15, 0.08, 1.646), (0.70, 0.03, 0.014), mat_led, False),
        ]
        for oname, loc, dims, mat, add_bev in specs:
            if bpy.data.objects.get(oname) is not None:
                continue
            me = _make_box_mesh(bpy, f"{oname}_Mesh", dims)
            me.materials.append(mat)
            obj = bpy.data.objects.new(oname, me)
            obj.location = Vector(loc)
            if add_bev:
                bv = obj.modifiers.new("Bevel", "BEVEL")
                bv.width = 0.008
                bv.segments = 2
            col_wb.objects.link(obj)
            info["cabinets_created"].append(oname)

    return info


def _add_rooftop_hvac_details(bpy: Any) -> dict[str, Any]:
    from mathutils import Vector

    col = _get_or_create_collection(bpy, MICRO_COL_NAME)
    mat_dark = bpy.data.materials.get(f"{PREFIX}HVAC_Grille_Dark")
    if mat_dark is None:
        mat_dark = bpy.data.materials.new(f"{PREFIX}HVAC_Grille_Dark")
        mat_dark.use_nodes = True
        bs = _get_bsdf(mat_dark)
        _set_bsdf_input(bs, ("Base Color",), (0.06, 0.065, 0.072, 1.0))
        _set_bsdf_input(bs, ("Metallic",), 0.78)
        _set_bsdf_input(bs, ("Roughness",), 0.42)

    targets = (
        "Airside_HVAC_Paquete_01",
        "Airside_HVAC_Paquete_02",
        "Azotea_Equipo_HVAC_01",
        "Azotea_Equipo_HVAC_02",
        "Azotea_Equipo_HVAC_03",
        "Azotea_HVAC_Frontal_Caja",
    )
    added: list[str] = []
    for tname in targets:
        o = bpy.data.objects.get(tname)
        if o is None or o.type != "MESH" or not o.data or o.hide_render:
            continue
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
        y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
        z0, z1 = min(p.z for p in pts), max(p.z for p in pts)
        if z1 <= 3.9:
            continue
        dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        rad = max(0.18, min(dx, dy) * 0.28)
        n_fans = 2 if max(dx, dy) > 1.8 else 1
        fan_name = f"{PREFIX}HVAC_Fan_{tname}"
        if bpy.data.objects.get(fan_name) is not None:
            continue
        for fi in range(n_fans):
            fn = f"{fan_name}_{fi}"
            if n_fans == 1:
                fx, fy = cx, cy
            elif dx >= dy:
                fx, fy = cx + (-0.24 + 0.48 * fi) * dx, cy
            else:
                fx, fy = cx, cy + (-0.24 + 0.48 * fi) * dy
            me = _make_cylinder_mesh(bpy, f"{fn}_Mesh", rad, 0.04, segs=20)
            me.materials.append(mat_dark)
            fo = bpy.data.objects.new(fn, me)
            fo.location = Vector((fx, fy, z1 + 0.02))
            col.objects.link(fo)
            added.append(fn)

        # Lamas laterales sutiles en caras ±X/±Y de la caja
        louver_name = f"{PREFIX}HVAC_Louver_{tname}"
        if bpy.data.objects.get(louver_name) is None and dz > 0.35:
            me_l = _make_box_mesh(bpy, f"{louver_name}_Mesh", (dx * 0.72, dy + 0.025, dz * 0.48))
            me_l.materials.append(mat_dark)
            lo = bpy.data.objects.new(louver_name, me_l)
            lo.location = Vector((cx, cy, z0 + dz * 0.52))
            col.objects.link(lo)
            added.append(louver_name)

    return {"added_objects": len(added), "sample": added[:10]}


def upgrade_localized_assets_v3(bpy: Any) -> dict[str, Any]:
    res: dict[str, Any] = {
        "taller_cabinet": {},
        "taller_mats": [],
        "laptop_mats": [],
        "hvac_mat": False,
        "hvac_details": {},
        "hangar_mats": [],
    }

    # 1. Taller Kilo gabinete + materiales
    res["taller_cabinet"] = _inspect_and_fix_taller_cabinet(bpy)

    mt_table = bpy.data.materials.get("Metal Table 1.001")
    bsdf_mt = _get_bsdf(mt_table)
    if bsdf_mt is not None and not _has_marker(mt_table, f"{PREFIX}SteelAnisoNoise"):
        nt = mt_table.node_tree
        bx, by = bsdf_mt.location.x, bsdf_mt.location.y
        _set_bsdf_input(bsdf_mt, ("Metallic",), 0.94, unlink=True)
        _set_bsdf_input(bsdf_mt, ("Anisotropic",), 0.72)
        _set_bsdf_input(bsdf_mt, ("Emission Strength",), 0.0, unlink=True)
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}SteelGeom"
        geom.location = (bx - 880, by - 220)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.name = f"{PREFIX}SteelMap"
        mp.inputs["Scale"].default_value = (2.0, 28.0, 2.0)
        mp.location = (bx - 680, by - 220)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = f"{PREFIX}SteelAnisoNoise"
        ns.inputs["Scale"].default_value = 3.5
        ns.inputs["Detail"].default_value = 8.0
        ns.inputs["Roughness"].default_value = 0.65
        ns.location = (bx - 480, by - 220)
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = f"{PREFIX}SteelRoughRng"
        mr.clamp = True
        mr.inputs["To Min"].default_value = 0.18
        mr.inputs["To Max"].default_value = 0.36
        mr.location = (bx - 280, by - 140)
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], ns.inputs["Vector"])
        nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
        _blend_roughness(nt, bsdf_mt, mr.outputs["Result"], f"{PREFIX}SteelRBlend", 0.75, (bx - 120, by - 140))
        _chain_bump(nt, bsdf_mt, ns.outputs["Fac"], f"{PREFIX}SteelScratchBump", 0.04, 0.002, (bx - 200, by - 380))
        res["taller_mats"].append(mt_table.name)

    for mname in ("C_gripFront_geo_Baked.001", "bpl.001", "trbo.001", "Metal_Colored.001", "storage box.001"):
        mat = bpy.data.materials.get(mname)
        if mat is None or not mat.use_nodes:
            continue
        for bs in _get_all_bsdfs(mat):
            _set_bsdf_input(bs, ("Emission Strength",), 0.0, unlink=True)
            if mname == "Metal_Colored.001":
                _set_bsdf_input(bs, ("Roughness",), 0.28, unlink=True)
                _set_bsdf_input(bs, ("Metallic",), 0.92, unlink=True)
            elif mname == "C_gripFront_geo_Baked.001":
                _set_bsdf_input(bs, ("Alpha",), 1.0, unlink=True)
                _set_bsdf_input(bs, ("Transmission Weight", "Transmission"), 0.0, unlink=True)
                rg_in = bs.inputs.get("Roughness")
                if rg_in is not None and rg_in.is_linked and not _has_marker(mat, f"{PREFIX}DrillRClamp"):
                    mr_d = mat.node_tree.nodes.new("ShaderNodeMapRange")
                    mr_d.name = f"{PREFIX}DrillRClamp"
                    mr_d.clamp = True
                    mr_d.inputs["From Min"].default_value = 0.0
                    mr_d.inputs["From Max"].default_value = 1.0
                    mr_d.inputs["To Min"].default_value = 0.28
                    mr_d.inputs["To Max"].default_value = 0.68
                    mr_d.location = (bs.location.x - 200, bs.location.y - 120)
                    mat.node_tree.links.new(rg_in.links[0].from_socket, mr_d.inputs["Value"])
                    mat.node_tree.links.new(mr_d.outputs["Result"], rg_in)
            elif mname == "storage box.001" and not _has_marker(mat, f"{PREFIX}BoxRRng"):
                rg_in = bs.inputs.get("Roughness")
                if rg_in is not None and rg_in.is_linked:
                    mr_b = mat.node_tree.nodes.new("ShaderNodeMapRange")
                    mr_b.name = f"{PREFIX}BoxRRng"
                    mr_b.clamp = True
                    mr_b.inputs["To Min"].default_value = 0.38
                    mr_b.inputs["To Max"].default_value = 0.54
                    mr_b.location = (bs.location.x - 200, bs.location.y - 120)
                    mat.node_tree.links.new(rg_in.links[0].from_socket, mr_b.inputs["Value"])
                    mat.node_tree.links.new(mr_b.outputs["Result"], rg_in)
                else:
                    _set_bsdf_input(bs, ("Roughness",), 0.44)
        res["taller_mats"].append(mname)

    # 2. Aulas IT Laptops (textura radar ATC SVBC + chasis aluminio gris espacial)
    atc_img = _generate_laptop_atc_image(bpy)
    for mname in ("Laptop14_screen_mat.001", "Laptop14_screen_mat.002"):
        mat = bpy.data.materials.get(mname)
        if mat is None:
            continue
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (420, 0)
        bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bs.name = f"{PREFIX}LaptopScreenBSDF"
        bs.location = (80, 0)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.name = f"{PREFIX}LaptopScreenTC"
        tc.location = (-740, 40)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.name = f"{PREFIX}LaptopScreenMap"
        mp.vector_type = "POINT"
        mp.inputs["Location"].default_value = (1.001353, 2.527778, 0.0)
        mp.inputs["Scale"].default_value = (-1.932367, -2.863688, 1.0)
        mp.location = (-520, 40)
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.name = f"{PREFIX}LaptopScreenTex"
        tn.image = atc_img
        tn.extension = "CLIP"
        tn.location = (-260, 40)
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
        nt.links.new(tn.outputs["Color"], bs.inputs["Base Color"])
        em_col = _get_socket(bs, ("Emission Color", "Emission"))
        if em_col is not None:
            nt.links.new(tn.outputs["Color"], em_col)
        _set_bsdf_input(bs, ("Emission Strength",), 1.85)
        _set_bsdf_input(bs, ("Metallic",), 0.0)
        _set_bsdf_input(bs, ("Roughness",), 0.06)
        _set_bsdf_input(bs, ("Coat Weight", "Coat", "Clearcoat"), 0.50)
        nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
        res["laptop_mats"].append(mname)

    lap_body = bpy.data.materials.get("Laptop14_mat.002")
    bsdf_lb = _get_bsdf(lap_body)
    if bsdf_lb is not None:
        _splice_hsv(lap_body.node_tree, bsdf_lb, f"{PREFIX}LaptopBodyHSV", sat=0.18, val=0.72)
        _set_bsdf_input(bsdf_lb, ("Metallic",), 0.78, unlink=True)
        _set_bsdf_input(bsdf_lb, ("Roughness",), 0.28, unlink=True)
        res["laptop_mats"].append(lap_body.name)

    # 3. HVAC Azotea (material + microdetalles)
    hvac_mat = bpy.data.materials.get("Gris_Industrial_Azotea")
    bsdf_hv = _get_bsdf(hvac_mat)
    if bsdf_hv is not None and not _has_marker(hvac_mat, f"{PREFIX}HVACNoise"):
        nt = hvac_mat.node_tree
        bx, by = bsdf_hv.location.x, bsdf_hv.location.y
        _set_bsdf_input(bsdf_hv, ("Metallic",), 0.45, unlink=True)
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}HVACGeom"
        geom.location = (bx - 820, by - 120)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.name = f"{PREFIX}HVACNoise"
        ns.inputs["Scale"].default_value = 3.2
        ns.inputs["Detail"].default_value = 5.0
        ns.location = (bx - 600, by - 120)
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = f"{PREFIX}HVACRough"
        mr.clamp = True
        mr.inputs["To Min"].default_value = 0.35
        mr.inputs["To Max"].default_value = 0.62
        mr.location = (bx - 380, by - 120)
        nt.links.new(geom.outputs["Position"], ns.inputs["Vector"])
        nt.links.new(ns.outputs["Fac"], mr.inputs["Value"])
        _blend_roughness(nt, bsdf_hv, mr.outputs["Result"], f"{PREFIX}HVACRBlend", 0.75, (bx - 180, by - 120))
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.name = f"{PREFIX}HVACAO"
        ao.inputs["Distance"].default_value = 0.8
        ao.location = (bx - 420, by + 220)
        bc_in = bsdf_hv.inputs["Base Color"]
        orig_bc = bc_in.links[0].from_socket if bc_in.is_linked else None
        orig_val = tuple(bc_in.default_value)
        _, af, ac1, ac2, a_out = _mix_node(nt, "RGBA", "MULTIPLY", (bx - 180, by + 240), f"{PREFIX}HVACAOMul")
        af.default_value = 0.25
        if orig_bc is not None:
            nt.links.new(orig_bc, ac1)
        else:
            ac1.default_value = orig_val
        nt.links.new(ao.outputs["Color"], ac2)
        nt.links.new(a_out, bc_in)
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.name = f"{PREFIX}HVACWave"
        wv.wave_type = "BANDS"
        wv.bands_direction = "Z"
        wv.inputs["Scale"].default_value = 14.0
        wv.location = (bx - 520, by - 360)
        nt.links.new(geom.outputs["Position"], wv.inputs["Vector"])
        _chain_bump(nt, bsdf_hv, wv.outputs["Fac"], f"{PREFIX}HVACBump", 0.08, 0.008, (bx - 220, by - 360))
        res["hvac_mat"] = True

    res["hvac_details"] = _add_rooftop_hvac_details(bpy)

    # 4. Hangares traseros limpios (lamina corrugada gris claro)
    for hname in ("HANAGARES_1_mat00", "HANAGARES_1_mat01", "HANAGARES_2_mat00", "HANAGARES_2_mat01"):
        hm = bpy.data.materials.get(hname)
        if hm is None:
            continue
        hm.use_nodes = True
        nt = hm.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (440, 0)
        bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bs.name = f"{PREFIX}HangarBSDF"
        bs.location = (120, 0)
        _set_bsdf_input(bs, ("Base Color",), (0.46, 0.48, 0.50, 1.0))
        _set_bsdf_input(bs, ("Metallic",), 0.35)
        _set_bsdf_input(bs, ("Roughness",), 0.52)
        geom = nt.nodes.new("ShaderNodeNewGeometry")
        geom.name = f"{PREFIX}HangarGeom"
        geom.location = (-560, -160)
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.name = f"{PREFIX}HangarWave"
        wv.wave_type = "BANDS"
        wv.bands_direction = "X"
        wv.inputs["Scale"].default_value = 3.2
        wv.location = (-340, -160)
        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.name = f"{PREFIX}HangarBump"
        bmp.inputs["Strength"].default_value = 0.16
        bmp.inputs["Distance"].default_value = 0.015
        bmp.location = (-120, -160)
        nt.links.new(geom.outputs["Position"], wv.inputs["Vector"])
        nt.links.new(wv.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp.outputs["Normal"], bs.inputs["Normal"])
        nt.links.new(bs.outputs["BSDF"], out.inputs["Surface"])
        res["hangar_mats"].append(hname)

    print(
        f"[lookdev_l4_v3] Capa 7 Assets (G8): taller_hi={res['taller_cabinet'].get('cube030_hi_fwd_polys')} "
        f"removed={res['taller_cabinet'].get('faces_removed')} "
        f"laptops={len(res['laptop_mats'])} hvac_objs={res['hvac_details'].get('added_objects')} "
        f"hangars={len(res['hangar_mats'])}",
        flush=True,
    )
    return res


# ---------------------------------------------------------------------------
# Capa 8: Compositor (silenciar grano artificial de forma no destructiva)
# ---------------------------------------------------------------------------
def tune_compositor_v3(bpy: Any) -> dict[str, Any]:
    muted: list[str] = []
    sc = bpy.context.scene
    if getattr(sc, "use_nodes", False) and getattr(sc, "node_tree", None) is not None:
        for node in sc.node_tree.nodes:
            if node.name in ("IUAC_LD2_GrainMix", "IUAC_LD2_GrainTexNode"):
                node.mute = True
                if node.name == "IUAC_LD2_GrainMix" and len(node.inputs) > 0:
                    node.inputs[0].default_value = 0.0
                muted.append(node.name)
    print(f"[lookdev_l4_v3] Capa 8 Compositor: muted={muted}", flush=True)
    return {"muted": muted}


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
def run_in_blender(blend_path: Path, out_path: Path | None, no_save: bool, stats_json: Path | None) -> int:
    import bpy

    t0 = time.time()
    print(f"[lookdev_l4_v3] Blender {bpy.app.version_string} | Abriendo {blend_path} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    mb_before = blend_path.stat().st_size / 1048576.0

    stats = {
        "blend_in": str(blend_path),
        "blender_version": bpy.app.version_string,
        "layer_1_colorspaces": fix_diffuse_colorspaces(bpy),
        "layer_2_vegetation": upgrade_vegetation_v3(bpy),
        "layer_3_asphalt_terrain": upgrade_asphalt_and_terrain_v3(bpy),
        "layer_4_glass": upgrade_architectural_glass_v3(bpy),
        "layer_5_arch_surfaces": upgrade_arch_surfaces_v3(bpy),
        "layer_6_interiors_lighting": upgrade_interiors_and_lighting_v3(bpy),
        "layer_7_localized_assets": upgrade_localized_assets_v3(bpy),
        "layer_8_compositor": tune_compositor_v3(bpy),
    }

    import importlib.util

    _sanear_path = Path(__file__).resolve().parent / "sanear_entorno_p2_y_zona_tecnica.py"
    if _sanear_path.is_file():
        _sp = importlib.util.spec_from_file_location("sanear_entorno_p2_y_zona_tecnica", str(_sanear_path))
        if _sp is not None and _sp.loader is not None:
            _mod = importlib.util.module_from_spec(_sp)
            _sp.loader.exec_module(_mod)
            stats["layer_9_p2_env_and_tech_zone"] = _mod.sanear_entorno_p2_y_zona_tecnica(bpy)

    bpy.ops.file.pack_all()
    unpacked = [i.name for i in bpy.data.images if i.source == "FILE" and i.packed_file is None]
    stats["unpacked_count"] = len(unpacked)
    stats["unpacked_sample"] = unpacked[:10]
    stats["elapsed_s"] = round(time.time() - t0, 2)
    stats["mb_before"] = round(mb_before, 2)

    if stats_json is not None:
        stats_json.parent.mkdir(parents=True, exist_ok=True)
        stats_json.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")

    if no_save:
        print(f"[lookdev_l4_v3] NO-SAVE OK | unpacked={len(unpacked)} | {stats['elapsed_s']:.1f}s", flush=True)
        return 0

    assert out_path is not None
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="lookdev_l4_v3_", suffix=".blend")
    os.close(fd)
    try:
        bpy.ops.wm.save_as_mainfile(filepath=tmp_name, compress=True)
        part = out_path.with_name(f"{out_path.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_name, str(part))
        os.replace(str(part), str(out_path))
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

    stats["mb_after"] = round(out_path.stat().st_size / 1048576.0, 2)
    if stats_json is not None:
        stats_json.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[lookdev_l4_v3] LISTO -> {out_path} ({mb_before:.1f} -> {stats['mb_after']:.1f} MB) | unpacked={len(unpacked)} | {stats['elapsed_s']:.1f}s", flush=True)
    return 0


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(description="Lookdev L4 v3 idempotente (G1-G8 + fixes localizados).")
    ap.add_argument("--blend", default=str(DEFAULT_LOCAL_BLEND))
    ap.add_argument("--out", default="")
    ap.add_argument("--blender", default=str(DEFAULT_BLENDER))
    ap.add_argument("--in-blender", action="store_true")
    ap.add_argument("--no-save", action="store_true")
    ap.add_argument("--allow-overwrite", action="store_true")
    ap.add_argument("--stats-json", default="")
    args = ap.parse_args(argv)

    blend_p = Path(args.blend).resolve()
    out_p = Path(args.out).resolve() if args.out else None
    stats_p = Path(args.stats_json).resolve() if args.stats_json else None

    if not args.no_save:
        if out_p is None:
            print("[lookdev_l4_v3] ERROR: --out es obligatorio salvo con --no-save.", file=sys.stderr)
            return 2
        if out_p == blend_p and not args.allow_overwrite:
            print("[lookdev_l4_v3] ERROR: --out coincide con --blend. Usa una copia versionada (p. ej. 10_MAESTRO_REALISMO_L4.blend) o --allow-overwrite.", file=sys.stderr)
            return 2

    if args.in_blender:
        return run_in_blender(blend_p, out_p, args.no_save, stats_p)

    cmd = [
        args.blender, "-b", "--factory-startup",
        "--python-exit-code", "1",
        "--python", str(Path(__file__).resolve()),
        "--", "--in-blender", "--blend", str(blend_p),
    ]
    if out_p is not None:
        cmd += ["--out", str(out_p)]
    if args.no_save:
        cmd += ["--no-save"]
    if args.allow_overwrite:
        cmd += ["--allow-overwrite"]
    if stats_p is not None:
        cmd += ["--stats-json", str(stats_p)]

    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
