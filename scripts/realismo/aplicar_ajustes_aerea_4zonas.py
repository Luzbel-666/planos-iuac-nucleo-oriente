"""
scripts/realismo/aplicar_ajustes_aerea_4zonas.py

Aplica de forma 100% idempotente las 4 mejoras solicitadas sobre la vista aérea
(`06_qa_aerea_aeropuerto_golden.png`) y vistas de hangares (`08`, `09`):

  1. ZONA TERROSA OESTE DEL PANTANO (Poly Haven 2K con relieve 3D + mezcla orgánica):
     - Esculpe `Suelo_Terroso_Hangares_Oeste` (130x130 quads, `X=[-62..26], Y=[46..138]`)
       con raycast local estricto contra asfalto, vías, rodajes, hangares y edificios.
     - Shader World-Space `Mat_Suelo_Terroso_PolyHaven_SVBC` combinando texturas 2K
       Poly Haven (`brown_mud_dry`, `rocky_trail_02`, `gravelly_sand`, `dry_ground_rocks`)
       con transición suave (`marsh_blend`) hacia `forest_ground_04` en la frontera con
       `Suelo_Canal_Pantanoso_Hangares`, Normal 1.45 + Bump 0.42 y feathering Alpha.
     - Dispersa 1,500 matas de grama + 320 malezas/arbustos en transición orgánica
       hacia el canal pantanoso (`Vegetacion_Transicion_Tierra_Pantano`) y afina
       suavemente el reflejo rasante del agua BlenderKit `Pond Water`.

  2. RECONSTRUCCIÓN FIEL DEL EDIFICIO TÉCNICO / SUBESTACIÓN EN LA LOSA BLANCA:
     - Basado en satélite Google z=21 (`pad_google_z21.png`) + fotos reales tomadas en
       sitio (`003_Mirador_Semicircular_Vista_Estacionamiento__FOTO_162809.jpg`,
       `024/025_Panoramica_Estacionamiento_Principal__VID09`).
     - Reemplaza `M4_Edif_H1_Anexo_SO` y limpia los arbustos/postes erróneos sobre la losa.
     - Recrea el recinto completo de 50.0 m x 29.0 m (`rot=+10.4°`, `cx=34.4, cy=47.8`):
       muro perimetral crema de 3.55 m con pilastras/zócalo/remate, galerías cubiertas
       norte y sur de techo oscuro, losa modular de patio este con rampa curva hacia
       Av. Aeropuerto, y el bloque principal crema de 5.95 m de altura en la mitad oeste
       con techo metálico claro, alero oscuro norte y caseta blanca de azotea (9.2x8.8 m).

  3. EMPALME DE CERCA Y BORDILLO AMARILLO CON LA MINI-PLAZA (`Isla_Central_Brocal`):
     - Extiende `Estac_NO_Brocal_Perimetral` desde `(-15.156, -18.998)` y la cerca
       `Estac_Oeste_Cerca_Perimetral` desde `(-15.33, -18.01)` siguiendo exactamente su
       vector director `(-0.1767, +0.9843)` hasta empalmar a ras dentro de
       `Isla_Central_Brocal` (sin separación, con malla ciclón, 3 rieles y postes).

  4. MARQUESINA BAER: ASFALTO LEGIBLE EN SOMBRA + RAYAS PEATONALES ANCHAS:
     - Ensancha las 10 franjas blancas (`BAER_Paso_Cebra_-10_1..5` y `-19_1..5`) de
       2.30 m a 6.32 m y 6.92 m (~90% del carril entre islas amarillas, fiel a foto real).
     - Añade iluminación de rebote suave bajo el plafón blanco de `BAER_Marquesina_Cuerpo`
       (solo difuso, invisible a cámara/glossy) para que el asfalto Poly Haven bajo la
       marquesina conserve su grano y tono gris real sin empastarse a negro.

Compatible estrictamente con Blender 3.6.23 LTS y Blender 4.5.9 LTS (atomic save,
pack_all, 0 unpacked, 0 WebP).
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
PH_EARTH_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "earth_ground"
PH_MARSH_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "marsh_ground"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

# Footprint del recinto real (verificado en Google z=21 + fotos reales 003_Mirador & 024_VID09)
COMP_CX = 34.4
COMP_CY = 47.8
COMP_SX = 50.0
COMP_SY = 29.0
COMP_ROT_DEG = 10.4
Z_GROUND = -0.092

# Bounds expandidos de la zona de sabana seca / tierra / patio oeste (sin bordes cuadrados en 12!)
EARTH_X0, EARTH_X1 = -98.0, 26.0
EARTH_Y0, EARTH_Y1 = 46.0, 172.0


def _smoothstep(e0: float, e1: float, x: float) -> float:
    if abs(e1 - e0) < 1e-9:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def _hash2(ix: int, iy: int) -> float:
    n = (ix * 374761393 + iy * 668265263) ^ (ix * 1274126177)
    n = (n ^ (n >> 13)) * 1274126177
    return ((n ^ (n >> 16)) & 0xFFFFFF) / 16777215.0


def _vnoise(x: float, y: float) -> float:
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy)
    b = _hash2(ix + 1, iy)
    c = _hash2(ix, iy + 1)
    d = _hash2(ix + 1, iy + 1)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def _fbm(x: float, y: float, octaves: int = 4) -> float:
    val, amp, freq, norm = 0.0, 1.0, 1.0, 0.0
    for _ in range(octaves):
        val += amp * (_vnoise(x * freq, y * freq) * 2.0 - 1.0)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return val / norm


def _ensure_collection(bpy: Any, name: str, clear_existing: bool = False) -> Any:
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


def _load_and_pack(bpy: Any, fp: Path, colorspace: str) -> Any:
    img = bpy.data.images.get(fp.name) or bpy.data.images.load(str(fp), check_existing=True)
    img.colorspace_settings.name = colorspace
    if img.packed_file is None:
        img.pack()
    return img


def _find_tex(folder: Path, prefix: str, kind: str) -> Path | None:
    for ext in ("jpg", "png"):
        p = folder / f"{prefix}_{kind}_2k.{ext}"
        if p.is_file():
            return p
    for p in folder.glob(f"*{kind}*"):
        if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png"):
            return p
    return None


def _make_pbr_arch_mat(
    bpy: Any,
    name: str,
    base_rgba: tuple[float, float, float, float],
    roughness: float = 0.65,
    metallic: float = 0.0,
    noise_scale: float = 4.5,
    noise_var: float = 0.08,
    bump_strength: float = 0.14,
    bump_scale: float = 18.0,
    rib_dir: str | None = None,
    rib_scale: float = 28.0,
) -> Any:
    """Material arquitectónico realista World-Space con variación orgánica + micro-relieve."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (700, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (380, 0)
    bsdf.inputs["Metallic"].default_value = metallic
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.42 if metallic < 0.2 else 0.65
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-680, 0)

    # Macro weathering noise
    n_mac = nt.nodes.new("ShaderNodeTexNoise")
    n_mac.location = (-420, 220)
    n_mac.inputs["Scale"].default_value = noise_scale
    n_mac.inputs["Detail"].default_value = 7.0
    n_mac.inputs["Roughness"].default_value = 0.62
    nt.links.new(geom.outputs["Position"], n_mac.inputs["Vector"])

    # AO grime in crevices
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 8
    ao.location = (-420, 440)
    ao.inputs["Distance"].default_value = 1.6

    c_dark = (
        max(0.0, base_rgba[0] * (1.0 - noise_var * 1.4)),
        max(0.0, base_rgba[1] * (1.0 - noise_var * 1.4)),
        max(0.0, base_rgba[2] * (1.0 - noise_var * 1.4)),
        1.0,
    )
    c_light = (
        min(1.0, base_rgba[0] * (1.0 + noise_var * 0.8)),
        min(1.0, base_rgba[1] * (1.0 + noise_var * 0.8)),
        min(1.0, base_rgba[2] * (1.0 + noise_var * 0.8)),
        1.0,
    )
    _, m_f, m_c1, m_c2, m_out = _mix_node(nt, "RGBA", "MIX", (-140, 220))
    m_c1.default_value = c_dark
    m_c2.default_value = c_light
    nt.links.new(n_mac.outputs["Fac"], m_f)

    # Subtle AO darkening in corners
    _, ao_f, ao_c1, ao_c2, ao_out = _mix_node(nt, "RGBA", "MULTIPLY", (110, 260))
    ao_f.default_value = 0.32
    nt.links.new(m_out, ao_c1)
    nt.links.new(ao.outputs["Color"], ao_c2)
    nt.links.new(ao_out, bsdf.inputs["Base Color"])

    # Roughness map
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.location = (80, -20)
    mr.inputs["To Min"].default_value = max(0.12, roughness - 0.12)
    mr.inputs["To Max"].default_value = min(0.96, roughness + 0.12)
    nt.links.new(n_mac.outputs["Fac"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])

    # Micro bump (+ optional corrugated ribs for metal roofs)
    n_mic = nt.nodes.new("ShaderNodeTexNoise")
    n_mic.location = (-420, -240)
    n_mic.inputs["Scale"].default_value = bump_scale
    n_mic.inputs["Detail"].default_value = 8.0
    nt.links.new(geom.outputs["Position"], n_mic.inputs["Vector"])

    bump_src = n_mic.outputs["Fac"]
    if rib_dir in ("X", "Y"):
        w = nt.nodes.new("ShaderNodeTexWave")
        w.location = (-420, -460)
        w.wave_type = "BANDS"
        w.bands_direction = rib_dir
        w.wave_profile = "SIN"
        w.inputs["Scale"].default_value = rib_scale
        w.inputs["Distortion"].default_value = 0.0
        nt.links.new(geom.outputs["Position"], w.inputs["Vector"])
        add = nt.nodes.new("ShaderNodeMath")
        add.operation = "MULTIPLY_ADD"
        add.location = (-140, -340)
        add.inputs[1].default_value = 0.72
        nt.links.new(w.outputs["Fac"], add.inputs[0])
        nt.links.new(n_mic.outputs["Fac"], add.inputs[2])
        bump_src = add.outputs["Value"]

    bmp = nt.nodes.new("ShaderNodeBump")
    bmp.location = (110, -260)
    bmp.inputs["Strength"].default_value = bump_strength
    bmp.inputs["Distance"].default_value = 0.025
    nt.links.new(bump_src, bmp.inputs["Height"])
    nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


# ==============================================================================
# 1. RECONSTRUCCIÓN FIEL DEL EDIFICIO TÉCNICO / SUBESTACIÓN EN LA LOSA BLANCA
# ==============================================================================
def reconstruir_edif_anexo_tecnico_svbc(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Euler, Matrix, Vector

    col = _ensure_collection(bpy, "Realismo_Edif_Anexo_SVBC", clear_existing=True)

    # Ocultar el cubo genérico anterior y la vegetación errónea sobre la losa blanca
    hidden = []
    to_hide = (
        "M4_Edif_H1_Anexo_SO",
        "M4_Veg_shrub_037",
        "M4_Veg_shrub_041",
        "M4_Veg_shrub_042",
        "M4_Veg_grass_med_028",
        "M4_Veg_livistona_016",
        "M4_Veg_livistona_017",
    )
    for n in to_hide:
        o = bpy.data.objects.get(n)
        if o is not None:
            o.hide_viewport = True
            o.hide_render = True
            hidden.append(n)

    # Materiales fieles a 003_Mirador_Semicircular + 024_VID09 + pad_google_z21
    mat_crema = _make_pbr_arch_mat(
        bpy, "Mat_AnexoSVBC_Muro_Crema",
        base_rgba=(0.76, 0.72, 0.62, 1.0), roughness=0.76, noise_scale=0.35, noise_var=0.10, bump_strength=0.18, bump_scale=24.0
    )
    mat_zocalo = _make_pbr_arch_mat(
        bpy, "Mat_AnexoSVBC_Zocalo_Gris",
        base_rgba=(0.30, 0.29, 0.27, 1.0), roughness=0.84, noise_scale=0.8, noise_var=0.14, bump_strength=0.25, bump_scale=30.0
    )
    mat_losa_patio = _make_pbr_arch_mat(
        bpy, "Mat_AnexoSVBC_Losa_Patio",
        base_rgba=(0.56, 0.52, 0.44, 1.0), roughness=0.82, noise_scale=0.22, noise_var=0.16, bump_strength=0.20, bump_scale=14.0
    )
    mat_techo_oscuro = _make_pbr_arch_mat(
        bpy, "Mat_AnexoSVBC_Techo_Oscuro",
        base_rgba=(0.065, 0.068, 0.072, 1.0), roughness=0.58, metallic=0.18, noise_scale=0.35, noise_var=0.18, bump_strength=0.22, rib_dir="X", rib_scale=8.0
    )
    mat_techo_metal = _make_pbr_arch_mat(
        bpy, "Mat_AnexoSVBC_Techo_Metal_Claro",
        base_rgba=(0.56, 0.58, 0.60, 1.0), roughness=0.46, metallic=0.45, noise_scale=0.28, noise_var=0.12, bump_strength=0.20, rib_dir="X", rib_scale=12.0
    )
    mat_techo_blanco = _make_pbr_arch_mat(
        bpy, "Mat_AnexoSVBC_Techo_Blanco",
        base_rgba=(0.78, 0.78, 0.77, 1.0), roughness=0.68, noise_scale=0.40, noise_var=0.09, bump_strength=0.14, bump_scale=18.0
    )
    mat_metal_oscuro = _make_pbr_arch_mat(
        bpy, "Mat_AnexoSVBC_Metal_Oscuro",
        base_rgba=(0.11, 0.12, 0.14, 1.0), roughness=0.42, metallic=0.72, noise_scale=2.0, noise_var=0.08, bump_strength=0.10
    )
    mat_tanque = _make_pbr_arch_mat(
        bpy, "Mat_AnexoSVBC_Equipo_Gris",
        base_rgba=(0.42, 0.44, 0.46, 1.0), roughness=0.38, metallic=0.55, noise_scale=3.0, noise_var=0.08, bump_strength=0.08
    )

    rot_rad = math.radians(COMP_ROT_DEG)
    mat_comp = Matrix.Translation(Vector((COMP_CX, COMP_CY, Z_GROUND))) @ Euler((0.0, 0.0, rot_rad), "XYZ").to_matrix().to_4x4()

    def add_box(name: str, lx: float, ly: float, lz0: float, sx: float, sy: float, sz: float, mat: Any, pitch_y_deg: float = 0.0):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts:
            v.co.x *= sx
            v.co.y *= sy
            v.co.z = (v.co.z + 0.5) * sz
        if abs(pitch_y_deg) > 1e-3:
            bmesh.ops.rotate(bm, cent=(0, 0, sz * 0.5), matrix=Euler((math.radians(pitch_y_deg), 0.0, 0.0), "XYZ").to_matrix(), verts=bm.verts)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        obj.matrix_world = mat_comp @ Matrix.Translation(Vector((lx, ly, lz0)))
        obj.data.materials.append(mat)
        col.objects.link(obj)
        return obj

    def add_cyl(name: str, lx: float, ly: float, lz0: float, radius: float, height: float, mat: Any, segs: int = 16):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=height)
        for v in bm.verts:
            v.co.z += height * 0.5
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        obj = bpy.data.objects.new(name, me)
        obj.matrix_world = mat_comp @ Matrix.Translation(Vector((lx, ly, lz0)))
        obj.data.materials.append(mat)
        col.objects.link(obj)
        return obj

    # 1. Plataforma / losa modular del recinto (50.0 x 29.0 m) + zócalo perimetral exterior
    add_box("SVBC_Anexo_Plataforma_Base", 0.0, 0.0, -0.08, COMP_SX + 0.8, COMP_SY + 0.8, 0.24, mat_zocalo)
    add_box("SVBC_Anexo_Patio_Losa", 0.0, 0.0, 0.16, COMP_SX - 0.3, COMP_SY - 0.3, 0.12, mat_losa_patio)

    # Juntas sutiles de losa modular en el patio este (fiel a la retícula de pad_google_z21.png)
    for gx in range(2, 24, 4):
        add_box(f"SVBC_Anexo_JuntaX_{gx}", float(gx), 0.0, 0.28, 0.07, COMP_SY - 9.2, 0.012, mat_zocalo)
    for gy in (-8, -4, 0, 4, 8):
        add_box(f"SVBC_Anexo_JuntaY_{gy}", 12.5, float(gy), 0.28, 22.0, 0.07, 0.012, mat_zocalo)

    # 2. Muro perimetral crema (h=3.55 m, espesor=0.38 m) en los 4 lados + remate + pilastras
    wall_h = 3.55
    wall_t = 0.38
    hx, hy = COMP_SX * 0.5, COMP_SY * 0.5

    # Muro Oeste (frente a estacionamiento Bismarckia — visible directamente en 003_Mirador & 024_VID09)
    add_box("SVBC_Anexo_Muro_Oeste", -hx + wall_t * 0.5, 0.0, 0.16, wall_t, COMP_SY, wall_h, mat_crema)
    add_box("SVBC_Anexo_Zocalo_Oeste", -hx + wall_t * 0.5 - 0.02, 0.0, 0.08, wall_t + 0.05, COMP_SY + 0.05, 0.48, mat_zocalo)
    add_box("SVBC_Anexo_Remate_Oeste", -hx + wall_t * 0.5, 0.0, 0.16 + wall_h, wall_t + 0.14, COMP_SY + 0.14, 0.14, mat_zocalo)

    # Muro Sur (frente a Av. Aeropuerto)
    add_box("SVBC_Anexo_Muro_Sur", 0.0, -hy + wall_t * 0.5, 0.16, COMP_SX, wall_t, wall_h, mat_crema)
    add_box("SVBC_Anexo_Zocalo_Sur", 0.0, -hy + wall_t * 0.5 - 0.02, 0.08, COMP_SX + 0.05, wall_t + 0.05, 0.48, mat_zocalo)

    # Muro Norte (colindante con el canal pantanoso)
    add_box("SVBC_Anexo_Muro_Norte", 0.0, hy - wall_t * 0.5, 0.16, COMP_SX, wall_t, wall_h, mat_crema)
    add_box("SVBC_Anexo_Zocalo_Norte", 0.0, hy - wall_t * 0.5 + 0.02, 0.08, COMP_SX + 0.05, wall_t + 0.05, 0.48, mat_zocalo)

    # Muro Este (con vano de acceso / portón metálico oscuro hacia la rampa curva)
    add_box("SVBC_Anexo_Muro_Este_N", hx - wall_t * 0.5, 8.2, 0.16, wall_t, 12.6, wall_h, mat_crema)
    add_box("SVBC_Anexo_Muro_Este_S", hx - wall_t * 0.5, -8.2, 0.16, wall_t, 12.6, wall_h, mat_crema)
    add_box("SVBC_Anexo_Muro_Este_Dintel", hx - wall_t * 0.5, 0.0, 0.16 + 2.85, wall_t, 3.8, wall_h - 2.85, mat_crema)
    add_box("SVBC_Anexo_Porton_Este", hx - wall_t * 0.5 - 0.05, 0.0, 0.16, 0.12, 3.7, 2.85, mat_metal_oscuro)
    add_box("SVBC_Anexo_Remate_Este", hx - wall_t * 0.5, 0.0, 0.16 + wall_h, wall_t + 0.14, COMP_SY + 0.14, 0.14, mat_zocalo)

    # Pilastras estructurales a lo largo del muro oeste y sur (relieve arquitectónico realista)
    for idx, py in enumerate((-12.0, -7.2, -2.4, 2.4, 7.2, 12.0)):
        add_box(f"SVBC_Anexo_Pilastra_O_{idx}", -hx - 0.04, py, 0.16, 0.22, 0.36, wall_h, mat_crema)
    for idx, px in enumerate(range(-20, 22, 6)):
        add_box(f"SVBC_Anexo_Pilastra_S_{idx}", float(px), -hy - 0.04, 0.16, 0.36, 0.22, wall_h, mat_crema)
        add_box(f"SVBC_Anexo_Pilastra_N_{idx}", float(px), hy + 0.04, 0.16, 0.36, 0.22, wall_h, mat_crema)

    # Rejillas de ventilación técnica en fachada sur y oeste
    for idx, px in enumerate((-16.0, -9.0, 6.0, 14.0)):
        add_box(f"SVBC_Anexo_Rejilla_S_{idx}", px, -hy - 0.03, 1.55, 2.4, 0.08, 1.15, mat_metal_oscuro)
    for idx, py in enumerate((-6.0, 6.0)):
        add_box(f"SVBC_Anexo_Rejilla_O_{idx}", -hx - 0.03, py, 1.65, 0.08, 2.6, 1.10, mat_metal_oscuro)

    # 3. Galerías cubiertas Norte y Sur con techo oscuro inclinado (exactamente como en pad_google_z21.png)
    # Galería Norte (50.8 m x 4.7 m)
    add_box("SVBC_Anexo_Techo_Galeria_N", -0.2, hy - 1.95, 0.16 + wall_h + 0.10, COMP_SX + 0.9, 4.7, 0.24, mat_techo_oscuro, pitch_y_deg=-6.0)
    add_box("SVBC_Anexo_Fascia_Galeria_N", -0.2, hy + 0.42, 0.16 + wall_h - 0.06, COMP_SX + 0.95, 0.14, 0.44, mat_metal_oscuro)
    # Galería Sur (50.5 m x 4.4 m)
    add_box("SVBC_Anexo_Techo_Galeria_S", 0.0, -hy + 1.85, 0.16 + wall_h + 0.10, COMP_SX + 0.6, 4.4, 0.24, mat_techo_oscuro, pitch_y_deg=6.0)
    add_box("SVBC_Anexo_Fascia_Galeria_S", 0.0, -hy - 0.36, 0.16 + wall_h - 0.06, COMP_SX + 0.65, 0.14, 0.44, mat_metal_oscuro)

    # Columnas interiores soportando las galerías Norte y Sur
    for idx, px in enumerate(range(-20, 22, 8)):
        add_box(f"SVBC_Anexo_Col_N_{idx}", float(px), hy - 4.1, 0.28, 0.28, 0.28, wall_h, mat_crema)
        add_box(f"SVBC_Anexo_Col_S_{idx}", float(px), -hy + 3.85, 0.28, 0.28, 0.28, wall_h, mat_crema)

    # 4. BLOQUE PRINCIPAL TALLER/SUBESTACIÓN EN LA MITAD OESTE (sobresale sobre el muro crema en 003_Mirador & 024_VID09)
    # Posición local: cx=-9.5, cy=-0.4, tamaño 19.6 x 17.8 m, altura total 5.95 m
    bx, by, bsx, bsy, bh = -9.5, -0.4, 19.6, 17.8, 5.95
    add_box("SVBC_Anexo_Bloque_Principal", bx, by, 0.28, bsx, bsy, bh - 0.28, mat_crema)
    # Franja oscura de remate/parapeto superior (visible en 003_Mirador)
    add_box("SVBC_Anexo_Bloque_Remate_Top", bx, by, bh - 0.22, bsx + 0.16, bsy + 0.16, 0.26, mat_metal_oscuro)
    # Techo metálico claro ligeramente inclinado (fiel a pad_google_z21.png)
    add_box("SVBC_Anexo_Bloque_Techo_Metal", bx, by - 0.4, bh + 0.02, bsx - 0.35, bsy - 2.6, 0.18, mat_techo_metal, pitch_y_deg=-2.5)
    # Banda oscura de cubierta/alero en el borde norte del bloque (visible en pad_google_z21.png)
    add_box("SVBC_Anexo_Bloque_Alero_Norte", bx, by + bsy * 0.5 - 1.1, bh + 0.08, bsx + 0.5, 2.8, 0.26, mat_techo_oscuro, pitch_y_deg=-8.0)
    # Caseta/losa blanca elevada en el cuadrante SO del bloque (cuadro blanco nítido en pad_google_z21.png!)
    add_box("SVBC_Anexo_Bloque_Caseta_Blanca", bx - 4.7, by - 3.9, bh + 0.12, 9.2, 8.8, 0.52, mat_techo_blanco)
    add_box("SVBC_Anexo_Bloque_Caseta_Borde", bx - 4.7, by - 3.9, bh + 0.62, 9.35, 8.95, 0.08, mat_zocalo)

    # Ventanas altas / celosías en el clerestorio del bloque principal
    for idx, py in enumerate((-6.0, -2.0, 2.0, 6.0)):
        add_box(f"SVBC_Anexo_Bloque_Celosia_E_{idx}", bx + bsx * 0.5 + 0.02, by + py, 4.15, 0.08, 2.4, 0.95, mat_metal_oscuro)
    for idx, px in enumerate((-15.0, -9.5, -4.0)):
        add_box(f"SVBC_Anexo_Bloque_Celosia_S_{idx}", px, by - bsy * 0.5 - 0.02, 4.35, 2.8, 0.08, 0.85, mat_metal_oscuro)

    # 5. Equipos técnicos en patio interior y azotea (fiel a los volúmenes visibles en pad_google_z21.png)
    # Caseta/transformador blanco en el borde NE del patio
    add_box("SVBC_Anexo_Transformador_NE", 13.8, 8.4, 0.28, 5.2, 2.8, 2.35, mat_techo_blanco)
    add_box("SVBC_Anexo_Transformador_NE_Techo", 13.8, 8.4, 2.63, 5.4, 3.0, 0.12, mat_zocalo)
    # Dos tanques/condensadores cilíndricos al sur del bloque principal
    add_cyl("SVBC_Anexo_Tanque_01", -6.5, -10.2, 0.28, 0.95, 2.1, mat_tanque)
    add_cyl("SVBC_Anexo_Tanque_02", -3.8, -10.2, 0.28, 0.95, 2.1, mat_tanque)
    # Unidad HVAC/generador en el patio este
    add_box("SVBC_Anexo_Generador_Este", 18.0, -1.5, 0.28, 3.2, 5.6, 2.15, mat_tanque)

    # 6. Rampa / calzada curva de concreto al Este conectando con Av. Aeropuerto (visible en pad_google_z21.png)
    bm = bmesh.new()
    segs = 14
    r_inner, r_outer = 10.5, 16.5
    # Centro del arco en local: (hx + 1.0, -13.5) -> gira de 90° (Y=+3) a 0° (X=+16)
    cx_a, cy_a = hx + 0.5, -14.0
    rings = []
    for i in range(segs + 1):
        t = i / segs
        ang = math.radians(92.0 - 92.0 * t)
        ca, sa = math.cos(ang), math.sin(ang)
        p_in = (cx_a + r_inner * ca, cy_a + r_inner * sa)
        p_out = (cx_a + r_outer * ca, cy_a + r_outer * sa)
        v_in_b = bm.verts.new((p_in[0], p_in[1], -0.08))
        v_in_t = bm.verts.new((p_in[0], p_in[1], 0.14))
        v_out_t = bm.verts.new((p_out[0], p_out[1], 0.14))
        v_out_b = bm.verts.new((p_out[0], p_out[1], -0.08))
        rings.append((v_in_b, v_in_t, v_out_t, v_out_b))
    for i in range(segs):
        a0, a1, a2, a3 = rings[i]
        b0, b1, b2, b3 = rings[i + 1]
        bm.faces.new((a1, b1, b2, a2))  # top
        bm.faces.new((a0, b0, b1, a1))  # inner side
        bm.faces.new((a2, b2, b3, a3))  # outer side
    bm.normal_update()
    me_r = bpy.data.meshes.new("SVBC_Anexo_Rampa_Curva_Este")
    bm.to_mesh(me_r)
    bm.free()
    o_r = bpy.data.objects.new("SVBC_Anexo_Rampa_Curva_Este", me_r)
    o_r.matrix_world = mat_comp
    o_r.data.materials.append(mat_losa_patio)
    col.objects.link(o_r)

    # Acceso recto paralelo desde el portón este
    add_box("SVBC_Anexo_Acceso_Recto_Este", hx + 8.5, 0.0, -0.06, 17.5, 5.2, 0.21, mat_losa_patio)

    # Dos pequeñas palmas/arbustos verdes justo frente al muro oeste-sur (como en 003_Mirador!)
    tpl_palm = bpy.data.collections.get("_Tpl_M4_palm_a") or bpy.data.collections.get("_Tpl_M4_livistona")
    if tpl_palm is not None:
        for idx, (lx, ly, sc) in enumerate(((-hx - 2.6, -4.5, 0.58), (-hx - 2.6, -9.8, 0.52))):
            p_w = mat_comp @ Vector((lx, ly, 0.02))
            inst = bpy.data.objects.new(f"SVBC_Anexo_Palma_Frente_{idx+1}", None)
            inst.instance_type = "COLLECTION"
            inst.instance_collection = tpl_palm
            inst.location = p_w
            inst.rotation_euler = Euler((0.0, 0.0, math.radians(35.0 * idx + 15.0)), "XYZ")
            inst.scale = Vector((sc, sc, sc))
            col.objects.link(inst)

    print(f"[anexo] Recinto técnico SVBC 50x29m reconstruido ({len(col.objects)} objs) | ocultados={len(hidden)}", flush=True)
    return {"objects": len(col.objects), "hidden": hidden}


# ==============================================================================
# 2. ZONA OESTE DEL PANTANO (PASTO VERDE SECO + GRAMA RELIEVE 3D POLY HAVEN)
# ==============================================================================
def _eval_grass_patch(x: float, y: float) -> float:
    return max(0.0, min(1.0, 0.50 + 0.62 * _fbm(x * 0.042 + 1.7, y * 0.042 - 3.3, octaves=3)))


def _find_img_or_disk(bpy: Any, fp: Path | None, fallback_substr: str, colorspace: str) -> Any:
    if fp is not None and fp.is_file():
        return _load_and_pack(bpy, fp, colorspace)
    fl = fallback_substr.lower()
    for img in bpy.data.images:
        if fl in img.name.lower():
            img.colorspace_settings.name = colorspace
            return img
    return None


def _ensure_dry_green_carpet_collection(bpy: Any) -> Any:
    """Clona _Tpl_PH_Carpet_IslasVerde -> _Tpl_PH_Carpet_PastoSeco (Dead Amount=0.54)."""
    src_col = bpy.data.collections.get("_Tpl_PH_Carpet_IslasVerde")
    if src_col is None or len(src_col.objects) == 0:
        raise RuntimeError("Falta _Tpl_PH_Carpet_IslasVerde con los parches 3D Poly Haven.")

    base_mat = bpy.data.materials.get("grass_medium_01_IslasVerde") or bpy.data.materials.get("grass_medium_01.002")
    if base_mat is None:
        for o in src_col.objects:
            if o.type == "MESH" and o.data and o.data.materials and o.data.materials[0]:
                base_mat = o.data.materials[0]
                break
    assert base_mat is not None, "No se encontró material base grass_medium_01 para clonar."

    dry_mat = bpy.data.materials.get("grass_medium_01_PastoVerdeSeco")
    if dry_mat is None:
        dry_mat = base_mat.copy()
        dry_mat.name = "grass_medium_01_PastoVerdeSeco"
    dry_mat.use_nodes = True
    nt = dry_mat.node_tree
    for n in nt.nodes:
        if n.type == "GROUP" and n.node_tree and "grass_medium_01" in n.node_tree.name.lower():
            for sn, val in (
                ("Dead Amount", 0.60),
                ("Value", 1.55),
                ("Saturation", 0.76),
                ("Translucency", 0.38),
            ):
                inp = n.inputs.get(sn)
                if inp is not None:
                    for lk in list(inp.links):
                        nt.links.remove(lk)
                    inp.default_value = val
    dry_mat.use_fake_user = True

    old_col = bpy.data.collections.get("_Tpl_PH_Carpet_PastoSeco")
    if old_col is not None:
        for o in list(old_col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(old_col)

    dst_col = bpy.data.collections.new("_Tpl_PH_Carpet_PastoSeco")
    dst_col.use_fake_user = True
    src_meshes = sorted([o for o in src_col.objects if o.type == "MESH" and o.data], key=lambda o: o.name)
    for idx, src_o in enumerate(src_meshes[:4], start=1):
        me_cp = src_o.data.copy()
        me_cp.name = f"TplPH_Carpet_PastoSeco_{idx:02d}_Mesh"
        if len(me_cp.materials) == 0:
            me_cp.materials.append(dry_mat)
        else:
            me_cp.materials[0] = dry_mat
        o_cp = bpy.data.objects.new(f"TplPH_Carpet_PastoSeco_{idx:02d}", me_cp)
        o_cp.hide_viewport = False
        o_cp.hide_render = False
        dst_col.objects.link(o_cp)
    print(
        f"[earth] Colección _Tpl_PH_Carpet_PastoSeco lista ({len(dst_col.objects)} parches, Dead=0.60, Val=1.55, Sat=0.76, Trans=0.38)",
        flush=True,
    )
    return dst_col


def _build_earth_material(bpy: Any, earth_dir: Path, marsh_dir: Path) -> Any:
    mat = bpy.data.materials.get("Mat_Suelo_Terroso_PolyHaven_SVBC") or bpy.data.materials.new("Mat_Suelo_Terroso_PolyHaven_SVBC")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    ph_root = earth_dir.parent
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1480, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (1120, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.20
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1680, 0)

    def add_layer(
        fp_d: Path | None,
        sub_d: str,
        fp_r: Path | None,
        sub_r: str,
        fp_n: Path | None,
        sub_n: str,
        scale: float,
        y_off: float,
        tint_rgb: tuple[float, float, float],
        tint_fac: float = 0.78,
        rot_deg: float = 0.0,
    ):
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-1240, y_off)
        mp.inputs["Scale"].default_value = (scale, scale, scale)
        if abs(rot_deg) > 1e-3:
            mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(rot_deg))
        nt.links.new(geom.outputs["Position"], mp.inputs["Vector"])

        img_d = _find_img_or_disk(bpy, fp_d, sub_d, "sRGB")
        if img_d is None:
            raise FileNotFoundError(f"Falta imagen Diffuse ({sub_d}) en disco y empacada.")

        td = nt.nodes.new("ShaderNodeTexImage")
        td.location = (-920, y_off + 80)
        td.image = img_d
        td.projection = "BOX"
        td.projection_blend = 0.35
        nt.links.new(mp.outputs["Vector"], td.inputs["Vector"])

        _, tf, tc1, tc2, t_out = _mix_node(nt, "RGBA", "MULTIPLY", (-580, y_off + 80))
        tf.default_value = tint_fac
        tc2.default_value = (*tint_rgb, 1.0)
        nt.links.new(td.outputs["Color"], tc1)

        img_r = _find_img_or_disk(bpy, fp_r, sub_r, "Non-Color")
        tr_out = None
        if img_r is not None:
            tr = nt.nodes.new("ShaderNodeTexImage")
            tr.location = (-920, y_off - 40)
            tr.image = img_r
            tr.projection = "BOX"
            tr.projection_blend = 0.35
            nt.links.new(mp.outputs["Vector"], tr.inputs["Vector"])
            tr_out = tr.outputs["Color"]

        img_n = _find_img_or_disk(bpy, fp_n, sub_n, "Non-Color")
        tn_out = None
        if img_n is not None:
            tn = nt.nodes.new("ShaderNodeTexImage")
            tn.location = (-920, y_off - 160)
            tn.image = img_n
            tn.projection = "BOX"
            tn.projection_blend = 0.35
            nt.links.new(mp.outputs["Vector"], tn.inputs["Vector"])
            tn_out = tn.outputs["Color"]

        return t_out, tr_out, tn_out

    # Capa 1 (base): sabana dorada-oliva luminosa (`grass_path_3` Poly Haven 2K, fiel a foto 166)
    d1, r1, n1 = add_layer(
        marsh_dir / "grass_dirt_grass_path_3_diff_2k.jpg", "grass_dirt_grass_path_3_diff",
        marsh_dir / "grass_dirt_grass_path_3_rough_2k.jpg", "grass_dirt_grass_path_3_rough",
        marsh_dir / "grass_dirt_grass_path_3_nor_2k.jpg", "grass_dirt_grass_path_3_nor",
        0.24, 240, (0.76, 0.74, 0.44), tint_fac=0.55, rot_deg=14.0,
    )
    # Capa 2 (parches de grama verde natural soleada para patio oeste y borde pantano)
    gg_dir = ph_root / "grass_ground"
    mt_dir = ph_root / "mountain_terrain"
    if (gg_dir / "grass_ground_diff_2k.jpg").is_file() or any("grass_ground_diff" in i.name.lower() for i in bpy.data.images):
        d2, r2, n2 = add_layer(
            gg_dir / "grass_ground_diff_2k.jpg", "grass_ground_diff",
            gg_dir / "grass_ground_rough_2k.jpg", "grass_ground_rough",
            gg_dir / "grass_ground_nor_gl_2k.jpg", "grass_ground_nor",
            0.22, -140, (0.58, 0.72, 0.34), tint_fac=0.55, rot_deg=-27.0,
        )
    else:
        d2, r2, n2 = add_layer(
            mt_dir / "aerial_grass_rock_diff_2k.jpg", "aerial_grass_rock_diff",
            mt_dir / "aerial_grass_rock_rough_2k.jpg", "aerial_grass_rock_rough",
            mt_dir / "aerial_grass_rock_nor_gl_2k.jpg", "aerial_grass_rock_nor",
            0.22, -140, (0.58, 0.72, 0.34), tint_fac=0.55, rot_deg=-27.0,
        )
    # Capa 3 (tierra cálida seca polvorienta del satélite ~30-35% visible donde grass_patch < 0.34)
    rt_dir = earth_dir / "rocky_trail_02"
    d3, r3, n3 = add_layer(
        rt_dir / "rocky_trail_02_diff_2k.jpg", "rocky_trail_02_diff",
        rt_dir / "rocky_trail_02_rough_2k.jpg", "rocky_trail_02_rough",
        rt_dir / "rocky_trail_02_nor_gl_2k.jpg", "rocky_trail_02_nor",
        0.18, -520, (0.78, 0.64, 0.46), tint_fac=0.52, rot_deg=43.0,
    )
    # Capa 4 (borde húmedo musgoso junto al canal pantanoso)
    d4, r4, n4 = add_layer(
        marsh_dir / "moss_earth_forest_ground_04_diff_2k.jpg", "forest_ground_04_diff",
        marsh_dir / "moss_earth_forest_ground_04_rough_2k.jpg", "forest_ground_04_rough",
        marsh_dir / "moss_earth_forest_ground_04_nor_2k.jpg", "forest_ground_04_nor",
        0.24, -900, (0.22, 0.32, 0.14), tint_fac=0.86, rot_deg=8.0,
    )

    # Atributos coherentes con el scatter 3D
    attr_gp = nt.nodes.new("ShaderNodeAttribute")
    attr_gp.attribute_name = "grass_patch"
    attr_gp.location = (-860, 600)

    attr_mb = nt.nodes.new("ShaderNodeAttribute")
    attr_mb.attribute_name = "marsh_blend"
    attr_mb.location = (-260, -20)

    # Máscara 1: tierra seca visible hasta ~0.34; pasto dorado domina sobre 0.44
    mr_soil = nt.nodes.new("ShaderNodeMapRange")
    mr_soil.clamp = True
    mr_soil.location = (-580, 620)
    mr_soil.inputs["From Min"].default_value = 0.24
    mr_soil.inputs["From Max"].default_value = 0.44
    mr_soil.inputs["To Min"].default_value = 0.0
    mr_soil.inputs["To Max"].default_value = 1.0
    nt.links.new(attr_gp.outputs["Fac"], mr_soil.inputs["Value"])

    # Máscara 2: grass_patch > 0.44 -> transición suave hacia grama verde profunda grass_ground
    mr_green = nt.nodes.new("ShaderNodeMapRange")
    mr_green.clamp = True
    mr_green.location = (-580, 420)
    mr_green.inputs["From Min"].default_value = 0.44
    mr_green.inputs["From Max"].default_value = 0.72
    mr_green.inputs["To Min"].default_value = 0.0
    mr_green.inputs["To Max"].default_value = 1.0
    nt.links.new(attr_gp.outputs["Fac"], mr_green.inputs["Value"])

    # Mezcla Color: tierra seca (d3) -> pasto seco (d1) -> grama verde profunda (d2) -> musgo pantano (d4)
    _, f_sd, a_sd, b_sd, c_sd = _mix_node(nt, "RGBA", "MIX", (-180, 320))
    nt.links.new(mr_soil.outputs["Result"], f_sd)
    nt.links.new(d3, a_sd)
    nt.links.new(d1, b_sd)

    _, f_sg, a_sg, b_sg, c_sg = _mix_node(nt, "RGBA", "MIX", (120, 300))
    nt.links.new(mr_green.outputs["Result"], f_sg)
    nt.links.new(c_sd, a_sg)
    nt.links.new(d2, b_sg)

    _, fmb, amb, bmb, c_final = _mix_node(nt, "RGBA", "MIX", (440, 260))
    nt.links.new(attr_mb.outputs["Fac"], fmb)
    nt.links.new(c_sg, amb)
    nt.links.new(d4, bmb)

    # Variación tonal macro orgánica (evita manchones planos a escala aérea)
    n_stain = nt.nodes.new("ShaderNodeTexNoise")
    n_stain.location = (180, 520)
    n_stain.inputs["Scale"].default_value = 0.055
    n_stain.inputs["Detail"].default_value = 7.0
    n_stain.inputs["Roughness"].default_value = 0.66
    nt.links.new(geom.outputs["Position"], n_stain.inputs["Vector"])

    mr_st = nt.nodes.new("ShaderNodeMapRange")
    mr_st.clamp = True
    mr_st.location = (440, 520)
    mr_st.inputs["From Min"].default_value = 0.28
    mr_st.inputs["From Max"].default_value = 0.72
    mr_st.inputs["To Min"].default_value = 0.82
    mr_st.inputs["To Max"].default_value = 1.14
    nt.links.new(n_stain.outputs["Fac"], mr_st.inputs["Value"])

    _, fst, ast, bst, cst = _mix_node(nt, "RGBA", "MULTIPLY", (740, 280))
    fst.default_value = 0.80
    nt.links.new(c_final, ast)
    nt.links.new(mr_st.outputs["Result"], bst)
    nt.links.new(cst, bsdf.inputs["Base Color"])

    # Roughness mate natural (0.72..0.95)
    if r1 is not None and r2 is not None and r3 is not None and r4 is not None:
        _, rf0, ra0, rb0, rc0 = _mix_node(nt, "RGBA", "MIX", (-180, -140))
        nt.links.new(mr_soil.outputs["Result"], rf0)
        nt.links.new(r3, ra0)
        nt.links.new(r1, rb0)

        _, rf1, ra1, rb1, rc1 = _mix_node(nt, "RGBA", "MIX", (120, -140))
        nt.links.new(mr_green.outputs["Result"], rf1)
        nt.links.new(rc0, ra1)
        nt.links.new(r2, rb1)

        _, rf2, ra2, rb2, rc2 = _mix_node(nt, "RGBA", "MIX", (440, -140))
        nt.links.new(attr_mb.outputs["Fac"], rf2)
        nt.links.new(rc1, ra2)
        nt.links.new(r4, rb2)

        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.clamp = True
        mr_r.location = (740, -140)
        mr_r.inputs["To Min"].default_value = 0.72
        mr_r.inputs["To Max"].default_value = 0.95
        nt.links.new(rc2, mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])
    else:
        bsdf.inputs["Roughness"].default_value = 0.86

    # Normal Map + Macro/Micro Bump
    if n1 is not None and n2 is not None and n4 is not None:
        _, nf1, na1, nb1, nc1 = _mix_node(nt, "RGBA", "MIX", (120, -440))
        nt.links.new(mr_green.outputs["Result"], nf1)
        nt.links.new(n1, na1)
        nt.links.new(n2, nb1)

        _, nf2, na2, nb2, nc2 = _mix_node(nt, "RGBA", "MIX", (400, -440))
        nt.links.new(attr_mb.outputs["Fac"], nf2)
        nt.links.new(nc1, na2)
        nt.links.new(n4, nb2)

        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (640, -440)
        nmap.inputs["Strength"].default_value = 1.35
        nt.links.new(nc2, nmap.inputs["Color"])

        n_b_mac = nt.nodes.new("ShaderNodeTexNoise")
        n_b_mac.location = (220, -680)
        n_b_mac.inputs["Scale"].default_value = 0.28
        n_b_mac.inputs["Detail"].default_value = 7.0
        n_b_mac.inputs["Roughness"].default_value = 0.65
        nt.links.new(geom.outputs["Position"], n_b_mac.inputs["Vector"])

        n_b = nt.nodes.new("ShaderNodeTexNoise")
        n_b.location = (220, -860)
        n_b.inputs["Scale"].default_value = 1.65
        n_b.inputs["Detail"].default_value = 8.0
        n_b.inputs["Roughness"].default_value = 0.68
        nt.links.new(geom.outputs["Position"], n_b.inputs["Vector"])

        bmp_mac = nt.nodes.new("ShaderNodeBump")
        bmp_mac.location = (680, -640)
        bmp_mac.inputs["Strength"].default_value = 0.42
        bmp_mac.inputs["Distance"].default_value = 0.28
        nt.links.new(n_b_mac.outputs["Fac"], bmp_mac.inputs["Height"])
        nt.links.new(nmap.outputs["Normal"], bmp_mac.inputs["Normal"])

        bmp = nt.nodes.new("ShaderNodeBump")
        bmp.location = (880, -480)
        bmp.inputs["Strength"].default_value = 0.36
        bmp.inputs["Distance"].default_value = 0.14
        nt.links.new(n_b.outputs["Fac"], bmp.inputs["Height"])
        nt.links.new(bmp_mac.outputs["Normal"], bmp.inputs["Normal"])
        nt.links.new(bmp.outputs["Normal"], bsdf.inputs["Normal"])

    attr_a = nt.nodes.new("ShaderNodeAttribute")
    attr_a.attribute_name = "edge_alpha"
    attr_a.location = (740, -300)
    nt.links.new(attr_a.outputs["Fac"], bsdf.inputs["Alpha"])

    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    return mat


def _collect_earth_blockers(bpy: Any) -> list[tuple[Any, Any, tuple[float, float, float, float]]]:
    """Estructuras locales estrictamente protegidas (pavimentos, vías, rodajes, hangares, recinto)."""
    from mathutils import Vector

    ignore_prefixes = (
        "M4_Terreno_", "SVBC_Terreno_", "SVBC_Plataformas_", "Horizonte_", "Suelo_Canal_",
        "Suelo_Terroso_", "Agua_Canal_", "Vegetacion_", "Realismo_Grama3D", "M4_Veg_",
        "Realismo_Bismarckia", "_Tpl_", "Cerro_", "Cordon_", "Estribacion_", "Serrania_", "Fondo_Valle_",
    )
    blockers = []
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_render or o.hide_viewport:
            continue
        if o.name.startswith(ignore_prefixes):
            continue
        pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
        x0 = min(p.x for p in pts)
        x1 = max(p.x for p in pts)
        y0 = min(p.y for p in pts)
        y1 = max(p.y for p in pts)
        if x1 < EARTH_X0 - 4.0 or x0 > EARTH_X1 + 4.0 or y1 < EARTH_Y0 - 4.0 or y0 > EARTH_Y1 + 4.0:
            continue
        if (x1 - x0) > 600.0 and not o.name.startswith(("SVBC_Calles_de_Rodaje", "SVBC_Pistas_")):
            continue
        blockers.append((o, o.matrix_world.inverted(), (x0, x1, y0, y1)))
    return blockers


def _is_inside_compound(x: float, y: float, pad: float = 0.9) -> bool:
    ang = -math.radians(COMP_ROT_DEG)
    dx, dy = x - COMP_CX, y - COMP_CY
    lx = dx * math.cos(ang) - dy * math.sin(ang)
    ly = dx * math.sin(ang) + dy * math.cos(ang)
    return abs(lx) <= COMP_SX * 0.5 + pad and abs(ly) <= COMP_SY * 0.5 + pad


def _hit_blocker_xy(blockers: list[Any], x: float, y: float) -> bool:
    from mathutils import Vector

    if _is_inside_compound(x, y, pad=1.0):
        return True
    # Proteger la losa de Hangar 1 (solo al ESTE de la arista oeste de P254!)
    x_h1_west = 2.0 + (8.4 / 36.9) * (y - 122.1)
    if y > (118.8 - 0.2272 * x) and x > (x_h1_west + 1.2):
        return True
    # Proteger solo el núcleo INTERIOR de asfalto/vía/TWY_P86 (permite solape recto de 0.8-1.2 m bajo los bordes!)
    if -55.6 <= x < -41.0 and y < (91.4 - 0.19 * (x + 56.4)):
        return True
    if -41.0 <= x <= -12.5 and y < (91.1 - 0.305 * (x + 41.0)):
        return True
    # Proteger la huella exacta de la nueva Casilla Azul BAER + Porche Curvo
    if -51.2 <= x <= -41.5 and 85.6 <= y <= 92.3:
        return True
    # Proteger el rodaje diagonal de concreto 6x6 m TWY_P86 solo desde y_twy + 1.2 (borde sur queda solapado debajo!)
    if y > (103.47 + 0.5883717 * (x + 117.54) + 1.2):
        return True
    # Proteger corredor de Via_Acceso_Concreto_Porton_Hangares + Via_Enlace_Hangares_INT06 (Y=90..202)
    if 90.0 <= y <= 165.0:
        cx_road = -37.4 + 0.240 * (y - 90.8)
        hw_core = 2.50 + (0.65 * _smoothstep(150.0, 158.0, y))
        if abs(x - cx_road) < hw_core:
            return True
    if 160.0 <= y <= 202.0:
        t_i6 = (y - 160.0) / 42.0
        cx_i6 = -20.6 + 8.4 * t_i6
        if abs(x - cx_i6) < 4.50:
            return True
    orig_w = Vector((x, y, 45.0))
    dir_w = Vector((0.0, 0.0, -1.0))
    for o, inv, (x0, x1, y0, y1) in blockers:
        if x < x0 or x > x1 or y < y0 or y > y1:
            continue
        o_l = inv @ orig_w
        d_l = (inv.to_3x3() @ dir_w).normalized()
        ok, loc_l, _, _ = o.ray_cast(o_l, d_l, distance=60.0)
        if ok:
            loc_w = o.matrix_world @ loc_l
            if loc_w.z >= -0.14:
                return True
    return False


def _ensure_earth_gn(bpy: Any, col_name: str, ng_name: str) -> Any:
    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng)
    ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "INPUT")
    _ensure_gn_io(ng, "Geometry", "NodeSocketGeometry", "OUTPUT")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-520, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (440, 0)

    n_ci = ng.nodes.new("GeometryNodeCollectionInfo")
    n_ci.location = (-320, -240)
    n_ci.inputs["Collection"].default_value = bpy.data.collections[col_name]
    n_ci.inputs["Separate Children"].default_value = True
    n_ci.inputs["Reset Children"].default_value = True

    n_rot = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rot.data_type = "FLOAT_VECTOR"
    n_rot.inputs["Name"].default_value = "inst_rot"
    n_rot.location = (-320, 120)

    n_scl = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_scl.data_type = "FLOAT_VECTOR"
    n_scl.inputs["Name"].default_value = "inst_scale"
    n_scl.location = (-320, 260)

    n_idx = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_idx.data_type = "INT"
    n_idx.inputs["Name"].default_value = "inst_idx"
    n_idx.location = (-320, -20)

    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (80, 0)
    n_iop.inputs["Pick Instance"].default_value = True
    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])
    ng.links.new(n_ci.outputs["Instances"], n_iop.inputs["Instance"])
    ng.links.new(n_idx.outputs["Attribute"], n_iop.inputs["Instance Index"])
    ng.links.new(n_rot.outputs["Attribute"], n_iop.inputs["Rotation"])
    ng.links.new(n_scl.outputs["Attribute"], n_iop.inputs["Scale"])
    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])
    return ng


def _build_point_cloud(bpy: Any, col: Any, name: str, pts: list[tuple[float, float, float, float, float, float, int]], ng: Any) -> Any:
    me = bpy.data.meshes.new(name + "_Mesh")
    me.from_pydata([(p[0], p[1], p[2]) for p in pts], [], [])
    # Usar foreach_set inmediatamente tras cada attributes.new() (evita invalidación de puntero CustomData en Blender 4.5!)
    a_rot = me.attributes.new("inst_rot", "FLOAT_VECTOR", "POINT")
    a_rot.data.foreach_set("vector", [v for p in pts for v in (0.0, 0.0, p[3])])
    a_scl = me.attributes.new("inst_scale", "FLOAT_VECTOR", "POINT")
    a_scl.data.foreach_set("vector", [v for p in pts for v in (p[4], p[4], p[5])])
    a_idx = me.attributes.new("inst_idx", "INT", "POINT")
    a_idx.data.foreach_set("value", [int(p[6]) for p in pts])
    if len(pts) > 0:
        s0 = me.attributes["inst_scale"].data[0].vector[0]
        assert s0 > 0.1, f"{name}: inst_scale quedó en cero ({s0})!"
    me.update()
    o = bpy.data.objects.new(name, me)
    col.objects.link(o)
    md = o.modifiers.new("GN_Scatter", "NODES")
    md.node_group = ng
    md.show_viewport = False
    md.show_render = True
    return o


def construir_suelo_terroso_y_transicion(bpy: Any, earth_dir: Path, marsh_dir: Path) -> dict[str, Any]:
    import bmesh

    col = _ensure_collection(bpy, "Realismo_Suelo_Terroso_Oeste", clear_existing=True)
    col_dry = _ensure_dry_green_carpet_collection(bpy)
    col_green = bpy.data.collections.get("_Tpl_PH_Carpet_IslasVerde")
    bpy.context.view_layer.update()

    blockers = _collect_earth_blockers(bpy)
    print(f"[earth] Estructuras locales protegidas ({len(blockers)}): {[b[0].name for b in blockers[:12]]}", flush=True)

    # Grilla fina 220x200 (~0.56 m) para bordes suaves bajo el asfalto (CERO dientes escalonados)
    NX, NY = 220, 200
    xs = [EARTH_X0 + (EARTH_X1 - EARTH_X0) * (i / (NX - 1)) for i in range(NX)]
    ys = [EARTH_Y0 + (EARTH_Y1 - EARTH_Y0) * (j / (NY - 1)) for j in range(NY)]

    def _tuck_flags(x: float, y: float) -> tuple[bool, bool, bool, bool, float, float]:
        y_twy = 103.47 + 0.5883717 * (x + 117.54)
        cx_rd = -37.4 + 0.240 * (y - 90.8)
        fl_rd = 0.55 * _smoothstep(150.0, 158.0, y)
        d_rd = abs(x - cx_rd)
        in_rd = (90.0 <= y <= 165.0) and (2.00 <= d_rd <= 3.15 + fl_rd + 0.45)
        in_twy = (y_twy - 0.8 <= y <= y_twy + 1.2)
        in_pk = (
            (-56.8 <= x < -41.0 and (90.6 - 0.19 * (x + 56.4)) <= y <= (92.8 - 0.19 * (x + 56.4)))
            or (-41.0 <= x <= -12.5 and (90.3 - 0.305 * (x + 41.0)) <= y <= (92.5 - 0.305 * (x + 41.0)))
        )
        x_p254 = 2.0 + (8.4 / 36.9) * (y - 122.1)
        in_h1_apron = (118.0 <= y <= 162.0) and (x_p254 - 1.2 <= x <= x_p254 + 1.2)
        return in_rd, in_twy, in_pk, in_h1_apron, d_rd, fl_rd

    blocked = [[False] * NX for _ in range(NY)]
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            in_rd, in_twy, in_pk, in_h1_apron, _, _ = _tuck_flags(x, y)
            # Evita que raycasts de Via_Acceso_Concreto / TWY_P86 / Parking / P254 sobrescriban la franja lisa de solape
            if in_rd or in_twy or in_pk or in_h1_apron:
                blocked[j][i] = False
            else:
                blocked[j][i] = _hit_blocker_xy(blockers, x, y)

    dist_b = [[99.0] * NX for _ in range(NY)]
    R_CHK = 5
    step_x = (EARTH_X1 - EARTH_X0) / (NX - 1)
    step_y = (EARTH_Y1 - EARTH_Y0) / (NY - 1)
    for j in range(NY):
        for i in range(NX):
            if blocked[j][i]:
                dist_b[j][i] = 0.0
                continue
            dmin = 99.0
            for dj in range(-R_CHK, R_CHK + 1):
                jj = j + dj
                if jj < 0 or jj >= NY:
                    continue
                for di in range(-R_CHK, R_CHK + 1):
                    ii = i + di
                    if ii < 0 or ii >= NX:
                        continue
                    if blocked[jj][ii]:
                        d = math.hypot(di * step_x, dj * step_y)
                        if d < dmin:
                            dmin = d
            dist_b[j][i] = dmin

    bm = bmesh.new()
    grid_v = [[None] * NX for _ in range(NY)]
    edge_alphas = []
    marsh_blends = []
    grass_patches = []
    z_grid = [[0.0] * NX for _ in range(NY)]

    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            w_noise = _fbm(x * 0.085 + 7.3, y * 0.085 - 4.1, octaves=3) * 4.8

            a_w = _smoothstep(EARTH_X0, EARTH_X0 + 6.5 + max(0.0, w_noise * 0.5), x)
            a_s = _smoothstep(EARTH_Y0, EARTH_Y0 + 3.0, y)
            a_n = 1.0 - _smoothstep(EARTH_Y1 - 4.5, EARTH_Y1, y)
            east_cut = 21.5 + w_noise
            a_e = 1.0 - _smoothstep(east_cut - 5.5, east_cut + 2.5, x)

            # Solape recto perfecto bajo bordes de la vía de concreto, TWY_P86, asfalto del parking y borde oeste H1 (P254)
            in_rd_tuck, in_twy_tuck, in_pk_tuck, in_h1_apron, d_rd, fl_rd = _tuck_flags(x, y)

            # En franjas de solape bajo los bordes: alpha = 1.0 y z = -0.056/-0.052 (cero dientes visibles!)
            if in_rd_tuck or in_twy_tuck or in_pk_tuck or in_h1_apron:
                alpha = max(0.0, min(1.0, a_w * a_s * a_n * a_e))
            else:
                a_blk = _smoothstep(0.0, 0.75, dist_b[j][i])
                alpha = max(0.0, min(1.0, a_w * a_s * a_n * a_e * a_blk))

            in_marsh_y = _smoothstep(52.0, 62.0, y) * (1.0 - _smoothstep(106.0, 118.0, y))
            mb_x = _smoothstep(4.5 + w_noise * 0.75, 19.5 + w_noise * 0.75, x)
            mblend = max(0.0, min(1.0, mb_x * in_marsh_y))

            gp = _eval_grass_patch(x, y)

            if blocked[j][i]:
                z = -0.22
            elif in_h1_apron:
                z = -0.056
            elif in_rd_tuck or in_twy_tuck or in_pk_tuck:
                z = -0.052
            else:
                micro = _fbm(x * 0.14, y * 0.14, octaves=3) * 0.016 + _fbm(x * 0.45, y * 0.45, octaves=2) * 0.006
                micro = max(-0.008, min(0.016, micro))
                z_base = -0.026 * (1.0 - mblend) - 0.054 * mblend
                z_int = z_base + micro * (1.0 - 0.3 * mblend)
                if 90.0 <= y <= 165.0 and d_rd < 3.15 + fl_rd + 1.45:
                    t_rd = _smoothstep(3.15 + fl_rd + 0.45, 3.15 + fl_rd + 1.45, d_rd)
                    z = -0.052 + (z_int - (-0.052)) * t_rd
                elif dist_b[j][i] < 1.0:
                    t_edge = _smoothstep(0.0, 1.0, dist_b[j][i])
                    z = -0.052 + (z_int - (-0.052)) * t_edge
                else:
                    z = z_int

            z_grid[j][i] = z
            v = bm.verts.new((x, y, z))
            grid_v[j][i] = v
            edge_alphas.append(alpha)
            marsh_blends.append(mblend)
            grass_patches.append(gp)

    bm.verts.ensure_lookup_table()
    for j in range(NY - 1):
        for i in range(NX - 1):
            if (dist_b[j][i] == 0.0 and dist_b[j][i + 1] == 0.0 and
                    dist_b[j + 1][i + 1] == 0.0 and dist_b[j + 1][i] == 0.0):
                continue
            bm.faces.new((grid_v[j][i], grid_v[j][i + 1], grid_v[j + 1][i + 1], grid_v[j + 1][i]))
    bm.normal_update()

    me = bpy.data.meshes.new("Suelo_Terroso_Hangares_Oeste_Mesh")
    bm.to_mesh(me)
    bm.free()

    a_edge = me.attributes.new("edge_alpha", "FLOAT", "POINT")
    a_edge.data.foreach_set("value", edge_alphas)
    a_mb = me.attributes.new("marsh_blend", "FLOAT", "POINT")
    a_mb.data.foreach_set("value", marsh_blends)
    a_gp = me.attributes.new("grass_patch", "FLOAT", "POINT")
    a_gp.data.foreach_set("value", grass_patches)
    for p in me.polygons:
        p.use_smooth = True
    me.update()

    mat_earth = _build_earth_material(bpy, earth_dir, marsh_dir)
    o_earth = bpy.data.objects.new("Suelo_Terroso_Hangares_Oeste", me)
    o_earth.data.materials.append(mat_earth)
    col.objects.link(o_earth)

    def sample_grid(px: float, py: float) -> tuple[float, float, float, float, float]:
        fi = (px - EARTH_X0) / step_x
        fj = (py - EARTH_Y0) / step_y
        ii = max(0, min(NX - 1, int(round(fi))))
        jj = max(0, min(NY - 1, int(round(fj))))
        idx = jj * NX + ii
        return z_grid[jj][ii], edge_alphas[idx], marsh_blends[idx], grass_patches[idx], dist_b[jj][ii]

    def near_fence_boost(px: float, py: float) -> float:
        # Cerca perimetral sur satelital P0(-60,96)->P1(-41.5,92.2)->P3(-12.5,83.2)
        if -60.5 <= px < -41.5:
            df = abs(py - (96.0 - 0.2054 * (px + 60.0)))
            if df < 2.2:
                return 1.0 - df / 2.2
        elif -41.5 <= px <= -11.5:
            df = abs(py - (92.2 - 0.3103 * (px + 41.5)))
            if df < 2.2:
                return 1.0 - df / 2.2
        return 0.0

    # 4 capas 3D densas de Poly Haven sin efecto lunares + margen limpio fuera de bordes de concreto!
    def _clear_of_concrete_road(px: float, py: float, extra: float = 0.75) -> bool:
        if 90.0 <= py <= 165.0:
            cx_r = -37.4 + 0.240 * (py - 90.8)
            hw_r = 3.15 + 0.55 * _smoothstep(150.0, 158.0, py) + extra
            if abs(px - cx_r) < hw_r:
                return False
        return True

    def _clear_of_twy_south(px: float, py: float, margin: float = 0.85) -> bool:
        return py < (103.47 + 0.5883717 * (px + 117.54) - margin)

    rng = random.Random(20261224)
    n_dry = len(col_dry.objects) if col_dry else 0
    n_grn = len(col_green.objects) if col_green else 0
    col_tall = bpy.data.collections.get("_Tpl_Marsh_grass_medium_02")
    col_weeds = (
        bpy.data.collections.get("_Tpl_Marsh_Matorral_Denso")
        or bpy.data.collections.get("_Tpl_Marsh_MalezaAlta")
        or bpy.data.collections.get("_Tpl_Marsh_Wild_Mix")
        or bpy.data.collections.get("_Tpl_Marsh_nettle_plant")
    )
    n_t = len(col_tall.objects) if col_tall else 0
    n_w = len(col_weeds.objects) if col_weeds else 0

    pts_dry = []
    pts_green = []
    pts_tall = []
    pts_weeds = []

    # 1. Pasto dorado-oliva seco 3D (~9,500 parches ligeros -> deja respirar la base soleada igual que Sabana NO!)
    if n_dry > 0:
        attempts = 0
        while len(pts_dry) < 9500 and attempts < 220000:
            attempts += 1
            px = rng.uniform(-94.0, 24.0)
            py = rng.uniform(47.5, 168.0)
            if not _clear_of_concrete_road(px, py, 0.75) or not _clear_of_twy_south(px, py, 0.85):
                continue
            z, alpha, mblend, gp, db = sample_grid(px, py)
            if db < 0.70 or alpha < 0.42 or z < -0.048:
                continue
            if gp < 0.35:
                continue
            west_fade = _smoothstep(-94.0, -84.0, px)
            prob = min(0.90, (0.38 + 0.50 * (gp - 0.35) / 0.65) * west_fade)
            if mblend > 0.65:
                prob *= 0.70
            if rng.random() > prob:
                continue
            if px > -56.6:
                sc_xy = rng.uniform(1.55, 2.95)
                sc_z = rng.uniform(0.42, 0.78)
            else:
                sc_xy = rng.uniform(1.30, 2.25)
                sc_z = rng.uniform(0.62, 0.98)
            pts_dry.append((px, py, z - 0.02, rng.uniform(0.0, math.tau), sc_xy, sc_z, rng.randrange(n_dry)))
        ng_dry = _ensure_earth_gn(bpy, col_dry.name, "GN_Earth_PastoSeco_3D")
        _build_point_cloud(bpy, col, "Vegetacion_PastoSeco_3D_Oeste", pts_dry, ng_dry)

    # 2. Grama verde 3D (~6,200 parches) — patio cercado oeste luminoso (166!) y borde pantano
    if n_grn > 0:
        attempts = 0
        while len(pts_green) < 6200 and attempts < 170000:
            attempts += 1
            r_pick = rng.random()
            if r_pick < 0.28:
                px = rng.uniform(-2.0, 23.5)
                py = rng.uniform(52.0, 114.0)
            elif r_pick < 0.56:
                px = rng.uniform(-82.0, -56.8)
                py = rng.uniform(48.5, 95.0)
            else:
                px = rng.uniform(-94.0, 24.0)
                py = rng.uniform(47.5, 168.0)
            if not _clear_of_concrete_road(px, py, 0.75) or not _clear_of_twy_south(px, py, 0.85):
                continue
            z, alpha, mblend, gp, db = sample_grid(px, py)
            if db < 0.70 or alpha < 0.45 or z < -0.048:
                continue
            fb = near_fence_boost(px, py)
            west_fade = _smoothstep(-94.0, -84.0, px)
            in_west_yard = (px < -56.8 and 48.0 <= py <= 95.0)
            if not in_west_yard and gp < 0.40 and mblend < 0.22 and fb < 0.20:
                continue
            if in_west_yard:
                prob = 0.78 * west_fade
                sc_xy = rng.uniform(1.35, 2.20)
                sc_z = rng.uniform(0.68, 1.05)
            else:
                prob = max(0.0, min(0.92, (0.24 + 0.58 * max(0.0, gp - 0.40) / 0.60 + 0.52 * mblend + 0.34 * fb) * west_fade))
                sc_xy = rng.uniform(1.45, 2.75)
                sc_z = rng.uniform(0.42, 0.78)
            if rng.random() > prob:
                continue
            pts_green.append((px, py, z - 0.02, rng.uniform(0.0, math.tau), sc_xy, sc_z, rng.randrange(n_grn)))
        ng_grn = _ensure_earth_gn(bpy, col_green.name, "GN_Earth_GramaVerde_3D")
        _build_point_cloud(bpy, col, "Vegetacion_GramaVerde_3D_Oeste", pts_green, ng_grn)

    # 3. Matas altas silvestres (~4,600) — patio oeste alto (166!), cercas y transición al pantano
    if n_t > 0:
        attempts = 0
        while len(pts_tall) < 4600 and attempts < 110000:
            attempts += 1
            r_pick = rng.random()
            if r_pick < 0.38:
                px = rng.uniform(-2.0, 23.5)
                py = rng.uniform(52.0, 114.0)
            elif r_pick < 0.64:
                px = rng.uniform(-82.0, -56.8)
                py = rng.uniform(48.5, 95.0)
            else:
                px = rng.uniform(-94.0, 22.0)
                py = rng.uniform(47.5, 168.0)
            if not _clear_of_concrete_road(px, py, 0.75) or not _clear_of_twy_south(px, py, 0.85):
                continue
            z, alpha, mblend, gp, db = sample_grid(px, py)
            if db < 0.70 or alpha < 0.52 or z < -0.048:
                continue
            in_west_yard = (px < -56.8 and 48.0 <= py <= 95.0)
            edge_boost = (0.16 * max(0.0, 0.5 + _fbm(px * 0.22, py * 0.22, octaves=2))) if (0.70 <= db <= 2.4 and py < 120.0) else 0.0
            fb = near_fence_boost(px, py)
            if in_west_yard:
                prob = 0.72
                sc_xy = rng.uniform(0.95, 1.55)
                sc_z = rng.uniform(0.95, 1.50)
            else:
                prob = min(0.95, 0.14 + 0.65 * mblend + 0.25 * max(0.0, gp - 0.30) + 0.35 * fb + edge_boost)
                sc_xy = rng.uniform(0.85, 1.65)
                sc_z = rng.uniform(0.55, 0.98)
            if rng.random() > prob:
                continue
            pts_tall.append((px, py, z - 0.02, rng.uniform(0.0, math.tau), sc_xy, sc_z, rng.randrange(n_t)))
        ng_t = _ensure_earth_gn(bpy, col_tall.name, "GN_Earth_Trans_Grass")
        _build_point_cloud(bpy, col, "Vegetacion_Transicion_Grama_Tierra", pts_tall, ng_t)

    # 4. Arbustos/maleza baja (~550) — difumina el escalón al pantano y cerca oeste (excluidos a < 6 m de casilla/portón!)
    if n_w > 0:
        attempts = 0
        while len(pts_weeds) < 550 and attempts < 28000:
            attempts += 1
            if rng.random() < 0.70:
                px = rng.uniform(3.0, 23.5)
                py = rng.uniform(54.0, 113.0)
            else:
                px = rng.uniform(-90.0, 10.0)
                py = rng.uniform(50.0, 162.0)
            if math.hypot(px - (-44.0), py - 90.0) < 6.0 or not _clear_of_concrete_road(px, py, 1.25) or not _clear_of_twy_south(px, py, 1.2):
                continue
            z, alpha, mblend, gp, db = sample_grid(px, py)
            if db < 0.95 or alpha < 0.62 or z < -0.048:
                continue
            fb = near_fence_boost(px, py)
            if gp < 0.38 and mblend < 0.35 and fb < 0.25:
                continue
            prob = min(0.95, 0.06 + 0.80 * mblend + 0.25 * gp + 0.28 * fb)
            if rng.random() > prob:
                continue
            sc_xy = rng.uniform(0.58, 1.25)
            sc_z = sc_xy * rng.uniform(0.70, 1.15)
            pts_weeds.append((px, py, z - 0.03, rng.uniform(0.0, math.tau), sc_xy, sc_z, rng.randrange(n_w)))
        ng_w = _ensure_earth_gn(bpy, col_weeds.name, "GN_Earth_Trans_Weeds")
        _build_point_cloud(bpy, col, "Vegetacion_Transicion_Maleza_Tierra", pts_weeds, ng_w)

    # 5. MALLA EXPANDIDA: Suelo_Sabana_Noroeste_TWY cubriendo todo el campo abierto NO (X=[-235..14], Y=[112..378])
    #    Respeta el pad rectangular NW de TWY_P86 (P243/P244), la curva completa de Via_Asfalto_Noroeste_Hangares,
    #    el rodaje N-S oeste y añade la franja verde del drenaje natural N-S (nw_hangares_wide_z18.png).
    NW_X0, NW_X1 = -235.0, 14.0
    NW_Y0, NW_Y1 = 112.0, 378.0
    NW_NX, NW_NY = 140, 140
    nw_xs = [NW_X0 + (NW_X1 - NW_X0) * (i / (NW_NX - 1)) for i in range(NW_NX)]
    nw_ys = [NW_Y0 + (NW_Y1 - NW_Y0) * (j / (NW_NY - 1)) for j in range(NW_NY)]

    # Ejes locales exactos del pad rectangular NW (P243/P244: (-94.8,142.3) -> (-42.2,173.6) -> (-50.2,186.1) -> (-102.0,155.6))
    _pad_ox, _pad_oy = -94.8, 142.3
    _pad_ux, _pad_uy = 0.85938, 0.51138
    _pad_vx, _pad_vy = -0.51138, 0.85938

    def _pad_uv(px: float, py: float) -> tuple[float, float]:
        dx, dy = px - _pad_ox, py - _pad_oy
        return dx * _pad_ux + dy * _pad_uy, dx * _pad_vx + dy * _pad_vy

    def _in_twy_nw_pad(px: float, py: float, pad: float = 0.0) -> bool:
        pu, pv = _pad_uv(px, py)
        return (-pad <= pu <= 61.2 + pad) and (-pad <= pv <= 15.0 + pad)

    _east_curve = (
        (185.0, -16.0), (200.0, -11.5), (220.0, -6.5), (240.0, -1.5),
        (260.0, 3.5), (280.0, 8.5), (300.0, 12.5), (315.0, 13.0),
    )

    def _x_east_road(py: float) -> float:
        if py <= _east_curve[0][0]:
            return _east_curve[0][1] - 3.8
        for k in range(len(_east_curve) - 1):
            y0c, x0c = _east_curve[k]
            y1c, x1c = _east_curve[k + 1]
            if py <= y1c:
                t = (py - y0c) / max(1e-6, y1c - y0c)
                return (x0c + t * (x1c - x0c)) - 3.8
        return _east_curve[-1][1] - 3.8

    _north_curve = (
        (-235.0, 383.0), (-214.3, 378.2), (-160.1, 365.3), (-118.2, 355.5),
        (-78.0, 356.2), (-52.0, 350.7), (-30.0, 345.2), (-12.0, 340.7),
        (1.0, 335.7), (9.5, 325.2), (13.0, 311.2),
    )

    def _y_north_road(px: float) -> float:
        if px <= _north_curve[0][0]:
            return _north_curve[0][1]
        for k in range(len(_north_curve) - 1):
            x0c, y0c = _north_curve[k]
            x1c, y1c = _north_curve[k + 1]
            if px <= x1c:
                t = (px - x0c) / max(1e-6, x1c - x0c)
                return y0c + t * (y1c - y0c)
        return _north_curve[-1][1]

    def _x_west_twy(py: float) -> float:
        return -196.0 - 0.22 * (py - 135.0)

    def _ditch_fac(px: float, py: float) -> float:
        if not (138.0 <= py <= 362.0):
            return 0.0
        meander = _fbm(py * 0.028, 3.7, octaves=3) * 8.5 + 3.2 * math.sin(py * 0.045)
        xd = -158.0 - 0.09 * (py - 160.0) + meander
        w_var = 1.0 + 0.42 * _fbm(py * 0.041 + 9.2, px * 0.02, octaves=2)
        d = abs(px - xd) / max(0.55, w_var)
        y_fade = _smoothstep(138.0, 155.0, py) * (1.0 - _smoothstep(340.0, 362.0, py))
        return max(0.0, (1.0 - _smoothstep(2.2, 9.8, d)) * y_fade)

    bm_nw = bmesh.new()
    nw_v = [[None] * NW_NX for _ in range(NW_NY)]
    nw_ea, nw_mb, nw_gp = [], [], []
    nw_z = [[-0.22] * NW_NX for _ in range(NW_NY)]
    for j, y in enumerate(nw_ys):
        x_e = _x_east_road(y)
        x_w = _x_west_twy(y)
        for i, x in enumerate(nw_xs):
            y_twy_n = 116.40 + 0.5883717 * (x + 125.15)
            y_n = _y_north_road(x)
            in_pad = _in_twy_nw_pad(x, y, 0.0)
            in_pad_tuck = (not in_pad) and _in_twy_nw_pad(x, y, 1.2)
            out_twy = y < (y_twy_n - 1.0)
            out_asf = x > (x_e + 1.0)
            out_north = y > (y_n + 1.0)
            out_west = x < (x_w - 1.0)
            in_tuck = (
                in_pad_tuck
                or (y_twy_n - 1.0 <= y <= y_twy_n + 1.0)
                or (x_e - 1.0 <= x <= x_e + 1.0)
                or (y_n - 1.0 <= y <= y_n + 1.0)
                or (x_w - 1.0 <= x <= x_w + 1.0)
            )
            df = _ditch_fac(x, y)
            if in_pad or out_twy or out_asf or out_north or out_west:
                z = -0.22
                al = 0.0
            elif in_tuck:
                z = -0.0650
                al = 1.0
            else:
                micro = max(-0.008, min(0.015, _fbm(x * 0.11, y * 0.11, octaves=3) * 0.014))
                z = max(-0.0650, -0.028 + micro - 0.018 * df)
                al = 1.0
            nw_z[j][i] = z
            nw_v[j][i] = bm_nw.verts.new((x, y, z))
            nw_ea.append(al)
            nw_mb.append(min(0.78, df * 0.78))
            gp_val = _eval_grass_patch(x, y)
            if df > 0.05:
                gp_val = max(gp_val, min(0.95, 0.85 * df + gp_val * (1.0 - df)))
            nw_gp.append(gp_val)
    for j in range(NW_NY - 1):
        for i in range(NW_NX - 1):
            if (nw_ea[j * NW_NX + i] == 0.0 or nw_ea[j * NW_NX + i + 1] == 0.0 or
                    nw_ea[(j + 1) * NW_NX + i + 1] == 0.0 or nw_ea[(j + 1) * NW_NX + i] == 0.0):
                continue
            bm_nw.faces.new((nw_v[j][i], nw_v[j][i + 1], nw_v[j + 1][i + 1], nw_v[j + 1][i]))
    bm_nw.normal_update()
    for f in bm_nw.faces:
        if f.normal.z < 0.0:
            f.normal_flip()
    me_nw = bpy.data.meshes.new("Suelo_Sabana_Noroeste_TWY_Mesh")
    bm_nw.to_mesh(me_nw)
    bm_nw.free()
    a1 = me_nw.attributes.new("edge_alpha", "FLOAT", "POINT"); a1.data.foreach_set("value", nw_ea)
    a2 = me_nw.attributes.new("marsh_blend", "FLOAT", "POINT"); a2.data.foreach_set("value", nw_mb)
    a3 = me_nw.attributes.new("grass_patch", "FLOAT", "POINT"); a3.data.foreach_set("value", nw_gp)
    for p in me_nw.polygons:
        p.use_smooth = True
    me_nw.update()
    o_nw = bpy.data.objects.new("Suelo_Sabana_Noroeste_TWY", me_nw)
    o_nw.data.materials.append(mat_earth)
    col.objects.link(o_nw)

    # 11,000 instancias GN puras en Suelo_Sabana_Noroeste_TWY (8,500 pasto seco + 2,500 grama alta, CERO árboles!)
    nw_sx = (NW_X1 - NW_X0) / (NW_NX - 1)
    nw_sy = (NW_Y1 - NW_Y0) / (NW_NY - 1)
    pts_nw_dry = []
    pts_nw_tall = []
    if n_dry > 0:
        att = 0
        while len(pts_nw_dry) < 8500 and att < 160000:
            att += 1
            px = rng.uniform(NW_X0 + 2.0, NW_X1 - 2.0)
            py = rng.uniform(NW_Y0 + 2.0, NW_Y1 - 2.0)
            y_tn = 116.40 + 0.5883717 * (px + 125.15)
            if (
                _in_twy_nw_pad(px, py, 1.1)
                or py < y_tn + 1.1
                or px > _x_east_road(py) - 1.1
                or py > _y_north_road(px) - 1.1
                or px < _x_west_twy(py) + 1.1
            ):
                continue
            ii = max(0, min(NW_NX - 1, int(round((px - NW_X0) / nw_sx))))
            jj = max(0, min(NW_NY - 1, int(round((py - NW_Y0) / nw_sy))))
            idx_nw = jj * NW_NX + ii
            if nw_ea[idx_nw] < 0.45 or nw_gp[idx_nw] < 0.34 or nw_z[jj][ii] < -0.052:
                continue
            pts_nw_dry.append((px, py, nw_z[jj][ii] - 0.02, rng.uniform(0.0, math.tau), rng.uniform(1.6, 3.0), rng.uniform(0.55, 0.95), rng.randrange(n_dry)))
        ng_nwd = _ensure_earth_gn(bpy, col_dry.name, "GN_Earth_SabanaNW_Dry")
        _build_point_cloud(bpy, col, "Vegetacion_Sabana_NO_TWY", pts_nw_dry, ng_nwd)
    if n_t > 0:
        att = 0
        while len(pts_nw_tall) < 2500 and att < 65000:
            att += 1
            px = rng.uniform(NW_X0 + 2.0, NW_X1 - 2.0)
            py = rng.uniform(NW_Y0 + 2.0, NW_Y1 - 2.0)
            y_tn = 116.40 + 0.5883717 * (px + 125.15)
            if (
                _in_twy_nw_pad(px, py, 1.1)
                or py < y_tn + 1.1
                or px > _x_east_road(py) - 1.1
                or py > _y_north_road(px) - 1.1
                or px < _x_west_twy(py) + 1.1
            ):
                continue
            df = _ditch_fac(px, py)
            ii = max(0, min(NW_NX - 1, int(round((px - NW_X0) / nw_sx))))
            jj = max(0, min(NW_NY - 1, int(round((py - NW_Y0) / nw_sy))))
            idx_nw = jj * NW_NX + ii
            if nw_ea[idx_nw] < 0.45 or (nw_gp[idx_nw] < 0.34 and df < 0.15) or nw_z[jj][ii] < -0.052:
                continue
            if rng.random() > min(0.95, 0.25 + 0.70 * df + 0.20 * max(0.0, nw_gp[idx_nw] - 0.34)):
                continue
            pts_nw_tall.append((px, py, nw_z[jj][ii] - 0.02, rng.uniform(0.0, math.tau), rng.uniform(0.95, 1.85), rng.uniform(0.65, 1.15) * (1.0 + 0.35 * df), rng.randrange(n_t)))
        ng_nwt = _ensure_earth_gn(bpy, col_tall.name, "GN_Earth_SabanaNW_Tall")
        _build_point_cloud(bpy, col, "Vegetacion_Sabana_NO_TWY_Alta", pts_nw_tall, ng_nwt)
    print(f"[earth] Suelo_Sabana_Noroeste_TWY: {len(me_nw.polygons):,} polys | dry={len(pts_nw_dry)} | tall={len(pts_nw_tall)}", flush=True)

    # Afina levemente el agua BlenderKit Pond Water del canal para eliminar el brillo blanco-lechoso en ángulo rasante (08)
    o_water = bpy.data.objects.get("Agua_Canal_Pantanoso_Hangares")
    if o_water and o_water.data and o_water.data.materials:
        mw = o_water.data.materials[0]
        if mw and mw.use_nodes:
            bsdf_w = next((n for n in mw.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf_w is not None:
                if "Base Color" in bsdf_w.inputs and not bsdf_w.inputs["Base Color"].is_linked:
                    bsdf_w.inputs["Base Color"].default_value = (0.028, 0.048, 0.026, 1.0)
                if "Roughness" in bsdf_w.inputs and not bsdf_w.inputs["Roughness"].is_linked:
                    bsdf_w.inputs["Roughness"].default_value = 0.14
                for cw_k in ("Coat Weight", "Clearcoat"):
                    if cw_k in bsdf_w.inputs:
                        bsdf_w.inputs[cw_k].default_value = 0.25
                for cr_k in ("Coat Roughness", "Clearcoat Roughness"):
                    if cr_k in bsdf_w.inputs:
                        bsdf_w.inputs[cr_k].default_value = 0.12
                for tr_k in ("Transmission Weight", "Transmission"):
                    if tr_k in bsdf_w.inputs:
                        bsdf_w.inputs[tr_k].default_value = 0.18
                sp_w = _spec_input(bsdf_w)
                if sp_w is not None:
                    sp_w.default_value = 0.35

    print(
        f"[earth] Suelo pasto verde seco 3D: {len(me.polygons):,} polys | "
        f"pasto_seco={len(pts_dry)} | grama_verde={len(pts_green)} | tall={len(pts_tall)} | maleza={len(pts_weeds)}",
        flush=True,
    )
    return {
        "polys": len(me.polygons),
        "pasto_seco": len(pts_dry),
        "grama_verde": len(pts_green),
        "grass": len(pts_tall),
        "weeds": len(pts_weeds),
    }


# ==============================================================================
# 3. EMPALME DE CERCA PERIMETRAL Y BORDILLO AMARILLO CON LA MINI-PLAZA
# ==============================================================================
def _ray_intersect_seg_2d(ox: float, oy: float, dx: float, dy: float, ax: float, ay: float, bx: float, by: float) -> float | None:
    vx, vy = bx - ax, by - ay
    denom = dx * vy - dy * vx
    if abs(denom) < 1e-9:
        return None
    wx, wy = ax - ox, ay - oy
    t = (wx * vy - wy * vx) / denom
    u = (wx * dy - wy * dx) / denom
    if t > 0.0 and -1e-4 <= u <= 1.0 + 1e-4:
        return t
    return None


def unir_cerca_y_brocal_miniplaza(bpy: Any) -> dict[str, Any]:
    import bmesh
    from mathutils import Matrix, Vector

    col = _ensure_collection(bpy, "Realismo_Empalme_Cerca_MiniPlaza", clear_existing=True)

    # Extremo real medido de la cerca Estac_Oeste_Cerca_Perimetral: (-15.333, -18.014)
    # Extremo real medido del bordillo Estac_NO_Brocal_Perimetral: (-15.156, -18.998)
    # Esquina SO de Isla_Central_Brocal: (-14.773, -14.356) -> (-15.915, -12.530)
    # Empalme directo (casi colineal, solo ~8.5°) hacia el punto (-15.26, -13.28)
    # penetrando 0.22 m dentro del brocal amarillo de la mini-plaza (CERO grieta!).
    p0_x, p0_y = -15.333, -18.014
    hit_x, hit_y = -15.260, -13.280
    dx, dy = hit_x - p0_x, hit_y - p0_y
    span_len = math.hypot(dx, dy)
    ux, uy = dx / span_len, dy / span_len
    nx, ny = -uy, ux

    # Tramo 1 del bordillo amarillo: desde el final actual (-15.156, -18.998) hasta el último poste (-15.333, -18.014)
    # Tramo 2 del bordillo amarillo: desde (-15.333, -18.014) hasta dentro de Isla_Central_Brocal (-15.260, -13.280)
    b0_x, b0_y = -15.156, -18.998
    mat_brocal = bpy.data.materials.get("Amarillo_Brocal_Vial")
    mat_malla = bpy.data.materials.get("Cerca_Malla_Ciclon_Gris")
    mat_acero = bpy.data.materials.get("Acero_Barandal_Oscuro")

    def _add_curb_seg(bm_obj: Any, ax: float, ay: float, bx: float, by: float, hw: float = 0.130):
        sdx, sdy = bx - ax, by - ay
        sl = math.hypot(sdx, sdy)
        sux, suy = sdx / sl, sdy / sl
        snx, sny = -suy, sux
        # Pequeño solape de 0.14 m en ambos extremos para soldar visualmente las juntas
        ax -= sux * 0.14
        ay -= suy * 0.14
        bx += sux * 0.14
        by += suy * 0.14
        z0_b, z1_b = -0.035, 0.120
        pts = [
            (ax - snx * hw, ay - sny * hw, z0_b),
            (ax + snx * hw, ay + sny * hw, z0_b),
            (bx + snx * hw, by + sny * hw, z0_b),
            (bx - snx * hw, by - sny * hw, z0_b),
            (ax - snx * hw, ay - sny * hw, z1_b),
            (ax + snx * hw, ay + sny * hw, z1_b),
            (bx + snx * hw, by + sny * hw, z1_b),
            (bx - snx * hw, by - sny * hw, z1_b),
        ]
        vs = [bm_obj.verts.new(p) for p in pts]
        for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm_obj.faces.new([vs[k] for k in f])

    bm = bmesh.new()
    _add_curb_seg(bm, b0_x, b0_y, p0_x, p0_y)
    _add_curb_seg(bm, p0_x, p0_y, hit_x, hit_y)
    bm.normal_update()
    me_b = bpy.data.meshes.new("Estac_NO_Brocal_Empalme_MiniPlaza_Mesh")
    bm.to_mesh(me_b)
    bm.free()
    o_b = bpy.data.objects.new("Estac_NO_Brocal_Empalme_MiniPlaza", me_b)
    if mat_brocal:
        o_b.data.materials.append(mat_brocal)
    col.objects.link(o_b)

    # 2. Extensión de la malla ciclón (Z=[0.16, 2.16], desde (-15.333, -18.014) hasta el borde de Isla_Central_Brocal)
    bm = bmesh.new()
    m0_x, m0_y = p0_x - ux * 0.04, p0_y - uy * 0.04
    m1_x, m1_y = hit_x, hit_y
    tm = 0.008
    z0_m, z1_m = 0.16, 2.16
    pts_m = [
        (m0_x - nx * tm, m0_y - ny * tm, z0_m),
        (m0_x + nx * tm, m0_y + ny * tm, z0_m),
        (m1_x + nx * tm, m1_y + ny * tm, z0_m),
        (m1_x - nx * tm, m1_y - ny * tm, z0_m),
        (m0_x - nx * tm, m0_y - ny * tm, z1_m),
        (m0_x + nx * tm, m0_y + ny * tm, z1_m),
        (m1_x + nx * tm, m1_y + ny * tm, z1_m),
        (m1_x - nx * tm, m1_y - ny * tm, z1_m),
    ]
    vs = [bm.verts.new(p) for p in pts_m]
    for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([vs[k] for k in f])
    bm.normal_update()
    me_m = bpy.data.meshes.new("Estac_Oeste_Cerca_Empalme_MiniPlaza_Malla_Mesh")
    bm.to_mesh(me_m)
    bm.free()
    o_m = bpy.data.objects.new("Estac_Oeste_Cerca_Empalme_MiniPlaza_Malla", me_m)
    if mat_malla:
        o_m.data.materials.append(mat_malla)
    col.objects.link(o_m)

    # 3. Postes y 3 rieles horizontales (exactamente a Z=0.245, 1.155, 2.165 como la cerca existente!)
    bm = bmesh.new()
    # Poste intermedio + poste terminal clavado justo sobre el brocal de la mini-plaza
    for frac in (0.50, 0.96):
        px = p0_x + ux * (span_len * frac)
        py = p0_y + uy * (span_len * frac)
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.032, radius2=0.032, depth=2.10)
        for v in ret["verts"]:
            v.co.x += px
            v.co.y += py
            v.co.z += 0.105 + 1.05

    rot_rail = Vector((0.0, 0.0, 1.0)).rotation_difference(Vector((ux, uy, 0.0))).to_matrix().to_4x4()
    mid_x = 0.5 * (m0_x + m1_x)
    mid_y = 0.5 * (m0_y + m1_y)
    rail_len = math.hypot(m1_x - m0_x, m1_y - m0_y)
    for rz in (0.245, 1.155, 2.165):
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=0.017, radius2=0.017, depth=rail_len)
        xf = Matrix.Translation(Vector((mid_x, mid_y, rz))) @ rot_rail
        bmesh.ops.transform(bm, matrix=xf, verts=ret["verts"])

    bm.normal_update()
    me_p = bpy.data.meshes.new("Estac_Oeste_Cerca_Empalme_MiniPlaza_Postes_Mesh")
    bm.to_mesh(me_p)
    bm.free()
    o_p = bpy.data.objects.new("Estac_Oeste_Cerca_Empalme_MiniPlaza_Postes", me_p)
    if mat_acero:
        o_p.data.materials.append(mat_acero)
    col.objects.link(o_p)

    curb_total = math.hypot(p0_x - b0_x, p0_y - b0_y) + span_len
    print(f"[cerca] Empalme unido a Isla_Central_Brocal: span={span_len:.2f}m -> ({hit_x:.2f},{hit_y:.2f}) | brocal_total={curb_total:.2f}m", flush=True)
    return {"span": round(span_len, 3), "hit_xy": [round(hit_x, 2), round(hit_y, 2)], "brocal_total": round(curb_total, 2)}


# ==============================================================================
# 4. MARQUESINA BAER: RAYAS PEATONALES ANCHAS + ASFALTO LEGIBLE BAJO SOMBRA
# ==============================================================================
def mejorar_asfalto_y_cebras_marquesina_baer(bpy: Any) -> dict[str, Any]:
    from mathutils import Euler, Vector

    # Eje u (transversal a los carriles, perpendicular a las islas amarillas BAER_Isla_Peatonal_Brocal_01..03)
    # Medido exactamente de BAER_Paso_Cebra_-10_1: ang = atan2(0.408, 2.264) = +10.21°
    ang = math.atan2(0.408, 2.264)
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -math.sin(ang), math.cos(ang)

    # Carril 1 (-10_1..5): entre Isla 03 (u_max=-36.61) e Isla 02 (u_min=-29.57) -> gap = 7.04 m
    #   -> ensanchar rayas a u in [-36.25, -29.93] (6.32 m, ~90% del ancho útil, margen 0.36 m por lado)
    # Carril 2 (-19_1..5): entre Isla 02 (u_max=-28.21) e Isla 01 (u_min=-20.57) -> gap = 7.64 m
    #   -> ensanchar rayas a u in [-27.85, -20.93] (6.92 m, ~90.6% del ancho útil, margen 0.36 m por lado)
    lanes = [
        ("BAER_Paso_Cebra_-10_", -36.25, -29.93),
        ("BAER_Paso_Cebra_-19_", -27.85, -20.93),
    ]
    widened = 0
    for pref, u_min_tgt, u_max_tgt in lanes:
        for idx in range(1, 6):
            o = bpy.data.objects.get(f"{pref}{idx}")
            if o is None or o.type != "MESH":
                continue
            mw = o.matrix_world
            mwi = mw.inverted()
            # Leer rango actual u y v para estirar idempotente al rango objetivo exacto
            wpts = [mw @ v.co for v in o.data.vertices]
            us = [p.x * ux + p.y * uy for p in wpts]
            u0, u1 = min(us), max(us)
            uc = 0.5 * (u0 + u1)
            for v in o.data.vertices:
                p = mw @ v.co
                pu = p.x * ux + p.y * uy
                pv = p.x * vx + p.y * vy
                new_u = u_min_tgt if pu < uc else u_max_tgt
                nx_w = new_u * ux + pv * vx
                ny_w = new_u * uy + pv * vy
                # Elevar levemente la cara superior a -0.024 m (sobre asfalto -0.035) para nitidez total
                nz_w = -0.024 if p.z > -0.031 else -0.035
                v.co = mwi @ Vector((nx_w, ny_w, nz_w))
            o.data.update()
            widened += 1

    # Asegurar que el asfalto de la explanada bajo la marquesina usa el mismo Ext_Asfalto_Aeropuerto_PBR en todos los slots
    mat_asf = bpy.data.materials.get("Ext_Asfalto_Aeropuerto_PBR")
    o_exp = bpy.data.objects.get("Asfalto_Explanada_Frontal_Este")
    if o_exp is not None and mat_asf is not None:
        for i in range(len(o_exp.data.materials)):
            o_exp.data.materials[i] = mat_asf

    # Iluminación de rebote sutil bajo el plafón blanco de BAER_Marquesina_Cuerpo (Z=3.66 m)
    # para que el asfalto en sombra bajo la marquesina muestre su textura Poly Haven real
    # (como en la foto real 035_Acceso_Principal) en lugar de empastarse a negro bajo AgX.
    col_l = _ensure_collection(bpy, "Realismo_Luz_Marquesina_BAER", clear_existing=True)
    # Dos paneles suaves centrados sobre los dos carriles bajo la marquesina
    centers_uv = [(-33.09, 13.33), (-24.39, 13.33)]
    for i, (cu, cv) in enumerate(centers_uv):
        cx = cu * ux + cv * vx
        cy = cu * uy + cv * vy
        ld = bpy.data.lights.new(f"Luz_Rebote_Marquesina_BAER_{i+1}", type="AREA")
        ld.shape = "RECTANGLE"
        ld.size = 6.2
        ld.size_y = 9.2
        ld.energy = 260.0
        ld.color = (0.95, 0.97, 1.0)
        if hasattr(ld, "spread"):
            ld.spread = math.radians(125.0)
        lo = bpy.data.objects.new(f"Luz_Rebote_Marquesina_BAER_{i+1}", ld)
        lo.location = Vector((cx, cy, 3.62))
        lo.rotation_euler = Euler((0.0, 0.0, ang), "XYZ")
        # Solo iluminación difusa (invisible a cámara/reflejos para cero rectángulos falsos)
        if hasattr(lo, "visible_camera"):
            lo.visible_camera = False
            lo.visible_glossy = False
            lo.visible_transmission = False
            lo.visible_volume_scatter = False
        col_l.objects.link(lo)

    print(f"[baer] Cebras ensanchadas={widened}/10 (6.32m y 6.92m) | luces rebote plafón=2", flush=True)
    return {"cebras_ensanchadas": widened, "luces_marquesina": 2}


# ==============================================================================
# DRIVER BLENDER
# ==============================================================================
def run_in_blender(blend_path: Path, earth_dir: Path, marsh_dir: Path) -> int:
    import bpy

    t0 = time.time()
    print(f"[ajustes4] Abriendo {blend_path} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    mb_before = blend_path.stat().st_size / (1024 * 1024)

    st_anexo = reconstruir_edif_anexo_tecnico_svbc(bpy)
    st_earth = construir_suelo_terroso_y_transicion(bpy, earth_dir, marsh_dir)
    st_cerca = unir_cerca_y_brocal_miniplaza(bpy)
    st_baer = mejorar_asfalto_y_cebras_marquesina_baer(bpy)

    bpy.ops.file.pack_all()
    unpacked = [i.name for i in bpy.data.images if i.source == "FILE" and i.packed_file is None]
    webp = [i.name for i in bpy.data.images if ".webp" in (i.filepath or "").lower() or ".webp" in i.name.lower()]

    tmp_fd, tmp_name = tempfile.mkstemp(prefix="ajustes4_", suffix=".blend")
    os.close(tmp_fd)
    try:
        bpy.ops.wm.save_as_mainfile(filepath=tmp_name, compress=True)
        shutil.copy2(tmp_name, str(blend_path))
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)

    mb_after = blend_path.stat().st_size / (1024 * 1024)
    print(
        f"[ajustes4] LISTO | {mb_before:.1f} -> {mb_after:.1f} MB | "
        f"unpacked={len(unpacked)} | webp={len(webp)} | {time.time() - t0:.1f}s\n"
        f"  anexo={st_anexo}\n  earth={st_earth}\n  cerca={st_cerca}\n  baer={st_baer}",
        flush=True,
    )
    return 0


def main() -> int:
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=str(MASTER_REALISMO))
    ap.add_argument("--earth-dir", default=str(PH_EARTH_DIR))
    ap.add_argument("--marsh-dir", default=str(PH_MARSH_DIR))
    ap.add_argument("--blender", default=str(DEFAULT_BLENDER))
    ap.add_argument("--in-blender", action="store_true")
    args = ap.parse_args(argv)

    if args.in_blender:
        return run_in_blender(Path(args.blend), Path(args.earth_dir), Path(args.marsh_dir))

    cmd = [
        args.blender, "--background", "--factory-startup",
        "--python", str(Path(__file__).resolve()), "--",
        "--in-blender", "--blend", args.blend,
        "--earth-dir", args.earth_dir, "--marsh-dir", args.marsh_dir,
    ]
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
