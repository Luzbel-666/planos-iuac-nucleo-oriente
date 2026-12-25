"""
scripts/realismo/construir_entorno_urbano_y_bosques_50km.py

Instancia el contexto urbano y forestal real (~48-50 km alrededor de SVBC,
Aeropuerto Internacional G/D José Antonio Anzoátegui, Barcelona, Venezuela)
a partir de `escenas/assets/entorno_50km/entorno_50km_data.npz`:

  - 100% idempotente: elimina y reconstruye ÚNICAMENTE sus propias colecciones
    (`Realismo_Entorno_50km`, `Realismo_CONAS_GAES52_Sede` y `_Tpl_Entorno_50km`).
    NUNCA toca `01_Ext_*`..`05_Ext_*`, `M6_*`, `M1_*`, `HANAGARES_*`,
    `Membrana_Azotea_Rojo_Terracota_PBR` ni `Realismo_Horizonte_SVBC`.
  - Compatible con Blender 3.6.23 LTS Y Blender 4.5.9 LTS:
      * API de sockets de Geometry Nodes (`inputs/outputs` vs `interface.new_socket`).
      * Nombres de sockets de Principled BSDF (`Specular` vs `Specular IOR Level`, etc.).
      * Sin `use_auto_smooth` ni APIs eliminadas en 4.x.
  - Ultra-eficiente en RAM (< 200 MB extra en Colab T4 12 GiB):
      * CERO texturas de imagen extra (materiales PBR procedurales con `Object Info -> Random`).
      * 6 arquetipos arquitectónicos venezolanos (`20-80` tris cada uno, con faldón de
        cimentación `-2.5 m` para evitar flotación en laderas).
      * 2 arquetipos ligeros de copa tropical (`20-32` tris) para bosques lejanos (> 3 km).
      * Reutilización de `_Tpl_shade_tree_a` y `_Tpl_M4_palm_a` (con fallback ligero si
        no existen) en el anillo cercano/medio (0.4-3.0 km).
      * Todo instanciado con Geometry Nodes `Instance on Points` (SIN `Realize Instances`).
  - Proyección `Z` real mediante raycast BVH descendente sobre las mallas de terreno
    y cordones montañosos existentes (`Horizonte_Satelite_SVBC_48km`, `Cerro_*`, `Cordon_*`,
    `Estribacion_*`, `Serrania_*`, `Fondo_Valle_*`, `SVBC_Terreno_Satelital`, etc.).
  - Incluye la sede verificada OSM de **CONAS - GAES 52** en `(10.1514094, -64.7040361)`
    (Av. Fabricio Ojeda, Parcelamiento Los Manglares, Nueva Barcelona) en su subcolección
    `Realismo_CONAS_GAES52_Sede`.

Uso:
  - Dry-run de solo lectura (NO guarda cambios):
      blender -b 09_MAESTRO_REALISMO.blend --python scripts/realismo/construir_entorno_urbano_y_bosques_50km.py -- --dry-run
  - Aplicación atómica sobre copia/escena objetivo:
      blender -b INPUT.blend --python scripts/realismo/construir_entorno_urbano_y_bosques_50km.py -- --output OUTPUT.blend
"""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import sys
import time
from pathlib import Path
from typing import Any

# Rutas por defecto (local workspace y Google Drive si existe)
_SCRIPT_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _SCRIPT_DIR.parent.parent
DEFAULT_NPZ_CANDIDATES = [
    _REPO_ROOT / "escenas" / "assets" / "entorno_50km" / "entorno_50km_data.npz",
    Path(r"G:\Mi unidad\Planos IUAC\escenas\assets\entorno_50km\entorno_50km_data.npz"),
]

COL_MAIN = "Realismo_Entorno_50km"
COL_CONAS = "Realismo_CONAS_GAES52_Sede"
COL_TPL = "_Tpl_Entorno_50km"
COL_TPL_BLD = "_Tpl_Entorno_50km_Bld"
COL_TPL_TREES_FAR = "_Tpl_Entorno_50km_TreesFar"

# Prefijos/nombres de terreno y montañas reales para raycast Z
TERRAIN_EXACT_NAMES = (
    "Horizonte_Satelite_SVBC_48km",
    "SVBC_Terreno_Satelital",
    "M4_Terreno_Ortofoto_IUAC_z18",
    "M4_Terreno_Ortofoto_IUAC_z19",
)
TERRAIN_PREFIXES = (
    "Cerro_",
    "Cordon_",
    "Estribacion_",
    "Serrania_",
    "Fondo_Valle_",
)


# ---------------------------------------------------------------------------
# Utilidades de sistema / memoria y compatibilidad Blender 3.6 / 4.5
# ---------------------------------------------------------------------------

def _get_rss_mb() -> float:
    """Devuelve RSS actual del proceso en MiB (Windows 64-bit y Linux/Colab)."""
    if sys.platform == "win32":
        try:
            import ctypes.wintypes as wt

            class _PMC(ctypes.Structure):
                _fields_ = [
                    ("cb", wt.DWORD),
                    ("PageFaultCount", wt.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            pmc = _PMC()
            pmc.cb = ctypes.sizeof(_PMC)
            k32 = ctypes.windll.kernel32
            k32.GetCurrentProcess.restype = wt.HANDLE
            h = k32.GetCurrentProcess()
            fn = getattr(k32, "K32GetProcessMemoryInfo", None) or ctypes.windll.psapi.GetProcessMemoryInfo
            fn.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
            fn.restype = wt.BOOL
            if fn(h, ctypes.byref(pmc), pmc.cb):
                return pmc.WorkingSetSize / 1048576.0
        except Exception:
            pass
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return float(line.split()[1]) / 1024.0
    except Exception:
        pass
    return -1.0


def _bsdf_input(bsdf: Any, *names: str) -> Any:
    for nm in names:
        s = bsdf.inputs.get(nm)
        if s is not None:
            return s
    return None


def _get_principled(nt: Any) -> Any:
    return next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)


def _mix_rgba_node(nt: Any, blend_type: str = "MIX", loc: tuple[float, float] = (0, 0)):
    """Crea nodo Mix RGBA compatible Blender 3.6 y 4.5."""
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


def _ensure_gn_socket(ng: Any, name: str, socket_type: str, in_out: str) -> None:
    if hasattr(ng, "interface"):
        for item in ng.interface.items_tree:
            if item.item_type == "SOCKET" and item.in_out == in_out and item.name == name:
                return
        ng.interface.new_socket(name=name, in_out=in_out, socket_type=socket_type)
    else:
        col = ng.inputs if in_out == "INPUT" else ng.outputs
        if name not in col:
            col.new(socket_type, name)


def _named_attr_output(node: Any, want_type: str) -> Any:
    """Devuelve el socket de salida activo correcto en GeometryNodeInputNamedAttribute (3.6/4.5)."""
    for out in node.outputs:
        if out.name == "Attribute" and out.type == want_type and getattr(out, "enabled", True):
            return out
    for out in node.outputs:
        if out.name == "Attribute" and out.type == want_type:
            return out
    return node.outputs[0]


def _remove_collection_recursive(bpy: Any, name: str) -> None:
    col = bpy.data.collections.get(name)
    if col is None:
        return
    for child in list(col.children):
        _remove_collection_recursive(bpy, child.name)
    for obj in list(col.objects):
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and data.users == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Curve):
                bpy.data.curves.remove(data)
    bpy.data.collections.remove(col)


def _cleanup_own_datablocks(bpy: Any) -> None:
    for cname in (COL_CONAS, COL_MAIN, COL_TPL_BLD, COL_TPL_TREES_FAR, COL_TPL):
        _remove_collection_recursive(bpy, cname)
    for ng in list(bpy.data.node_groups):
        if ng.name.startswith("GN_Ent50k_") and ng.users == 0:
            bpy.data.node_groups.remove(ng)
    for mat in list(bpy.data.materials):
        if mat.name.startswith("Mat_Ent50k_") and mat.users == 0:
            bpy.data.materials.remove(mat)
    for m in list(bpy.data.meshes):
        if m.name.startswith("Ent50k_") and m.users == 0:
            bpy.data.meshes.remove(m)


def _create_collection(bpy: Any, name: str, parent: Any, hide_vp: bool = False, hide_r: bool = False) -> Any:
    col = bpy.data.collections.new(name)
    parent.children.link(col)
    col.hide_viewport = hide_vp
    col.hide_render = hide_r
    return col


# ---------------------------------------------------------------------------
# Materiales PBR procedurales ligeros (0 texturas de imagen)
# ---------------------------------------------------------------------------

def _make_random_palette_mat(
    bpy: Any,
    name: str,
    stops: list[tuple[float, tuple[float, float, float, float]]],
    roughness: float = 0.85,
    metallic: float = 0.0,
    spec: float = 0.25,
    window_bands: bool = False,
    window_scale_z: float = 0.34,
    corrugated_bump: bool = False,
    noise_rough: float = 0.0,
) -> Any:
    """Material PBR procedural con variación por instancia via Object Info -> Random."""
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (440, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    sp = _bsdf_input(bsdf, "Specular IOR Level", "Specular")
    if sp is not None:
        sp.default_value = spec

    oi = nt.nodes.new("ShaderNodeObjectInfo")
    oi.location = (-680, 180)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-400, 180)
    cr = ramp.color_ramp
    cr.interpolation = "LINEAR"
    while len(cr.elements) > 2:
        cr.elements.remove(cr.elements[-1])
    cr.elements[0].position = stops[0][0]
    cr.elements[0].color = stops[0][1]
    cr.elements[1].position = stops[-1][0]
    cr.elements[1].color = stops[-1][1]
    for pos, rgba in stops[1:-1]:
        el = cr.elements.new(pos)
        el.color = rgba
    nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])

    base_out = ramp.outputs["Color"]

    if window_bands:
        # Franjas procedurales de pisos/ventanas en coordenadas locales (sin UV ni texturas)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-920, -160)
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        sep.location = (-720, -160)
        nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])

        wave_z = nt.nodes.new("ShaderNodeTexWave")
        wave_z.location = (-500, -120)
        wave_z.wave_type = "BANDS"
        wave_z.bands_direction = "Z"
        wave_z.inputs["Scale"].default_value = window_scale_z
        wave_z.inputs["Distortion"].default_value = 0.0
        nt.links.new(tc.outputs["Object"], wave_z.inputs["Vector"])

        # Modular horizontalmente con Brick/Wave X+Y para crear ventanas discretas
        add_xy = nt.nodes.new("ShaderNodeMath")
        add_xy.operation = "ADD"
        add_xy.location = (-500, -340)
        nt.links.new(sep.outputs["X"], add_xy.inputs[0])
        nt.links.new(sep.outputs["Y"], add_xy.inputs[1])

        comb = nt.nodes.new("ShaderNodeCombineXYZ")
        comb.location = (-320, -340)
        nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
        nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

        brick = nt.nodes.new("ShaderNodeTexBrick")
        brick.location = (-120, -280)
        brick.offset = 0.0
        brick.inputs["Scale"].default_value = 0.30
        brick.inputs["Mortar Size"].default_value = 0.24
        brick.inputs["Mortar Smooth"].default_value = 0.04
        brick.inputs["Brick Width"].default_value = 0.85
        brick.inputs["Row Height"].default_value = 0.92
        brick.inputs["Color1"].default_value = (1.0, 1.0, 1.0, 1.0)
        brick.inputs["Color2"].default_value = (0.72, 0.72, 0.72, 1.0)
        brick.inputs["Mortar"].default_value = (0.0, 0.0, 0.0, 1.0)
        nt.links.new(comb.outputs["Vector"], brick.inputs["Vector"])

        # Solo donde wave_z > 0.65 (banda de ventana)
        thr = nt.nodes.new("ShaderNodeMath")
        thr.operation = "GREATER_THAN"
        thr.location = (-280, -80)
        thr.inputs[1].default_value = 0.56
        nt.links.new(wave_z.outputs["Fac"], thr.inputs[0])

        mul_w = nt.nodes.new("ShaderNodeMath")
        mul_w.operation = "MULTIPLY"
        mul_w.location = (80, -180)
        nt.links.new(thr.outputs["Value"], mul_w.inputs[0])
        nt.links.new(brick.outputs["Fac"], mul_w.inputs[1])

        _, mfac, m1, m2, mout = _mix_rgba_node(nt, "MIX", (220, 120))
        m2.default_value = (0.06, 0.09, 0.12, 1.0)  # cristal oscuro reflejante
        nt.links.new(mul_w.outputs["Value"], mfac)
        nt.links.new(base_out, m1)
        base_out = mout

        # Roughness más baja en ventanas
        mr_r = nt.nodes.new("ShaderNodeMapRange")
        mr_r.location = (220, -120)
        mr_r.inputs["To Min"].default_value = roughness
        mr_r.inputs["To Max"].default_value = 0.14
        nt.links.new(mul_w.outputs["Value"], mr_r.inputs["Value"])
        nt.links.new(mr_r.outputs["Result"], bsdf.inputs["Roughness"])

    if corrugated_bump:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-520, -280)
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.location = (-300, -280)
        wv.wave_type = "BANDS"
        wv.bands_direction = "X"
        wv.inputs["Scale"].default_value = 12.0
        nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (180, -280)
        bump.inputs["Strength"].default_value = 0.28
        bump.inputs["Distance"].default_value = 0.04
        nt.links.new(wv.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    elif noise_rough > 0.0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-520, -280)
        ns = nt.nodes.new("ShaderNodeTexNoise")
        ns.location = (-300, -280)
        ns.inputs["Scale"].default_value = 0.9
        ns.inputs["Detail"].default_value = 4.0
        nt.links.new(tc.outputs["Object"], ns.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (180, -280)
        bump.inputs["Strength"].default_value = noise_rough
        bump.inputs["Distance"].default_value = 0.25
        nt.links.new(ns.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(base_out, bsdf.inputs["Base Color"])
    return mat


def _build_materials(bpy: Any) -> dict[str, Any]:
    return {
        # Paredes venezolanas: crema, arena, ocre, durazno suave, blanco cálido, gris claro
        "wall_house": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Pared_Casa",
            [
                (0.00, (0.64, 0.59, 0.50, 1.0)),
                (0.28, (0.72, 0.66, 0.54, 1.0)),
                (0.50, (0.68, 0.53, 0.42, 1.0)),
                (0.72, (0.56, 0.58, 0.56, 1.0)),
                (1.00, (0.78, 0.74, 0.66, 1.0)),
            ],
            roughness=0.88, spec=0.16,
        ),
        "wall_urban2": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Pared_Urbana2P",
            [
                (0.00, (0.72, 0.68, 0.59, 1.0)),
                (0.32, (0.67, 0.60, 0.49, 1.0)),
                (0.58, (0.58, 0.64, 0.67, 1.0)),
                (0.80, (0.73, 0.63, 0.55, 1.0)),
                (1.00, (0.80, 0.78, 0.73, 1.0)),
            ],
            roughness=0.82, spec=0.22, window_bands=True, window_scale_z=0.38,
        ),
        "wall_apto": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Pared_Apto",
            [
                (0.00, (0.68, 0.64, 0.56, 1.0)),
                (0.35, (0.76, 0.73, 0.66, 1.0)),
                (0.65, (0.58, 0.56, 0.52, 1.0)),
                (1.00, (0.70, 0.56, 0.46, 1.0)),
            ],
            roughness=0.80, spec=0.24, window_bands=True, window_scale_z=0.34,
        ),
        "wall_tower": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Pared_TorreCosta",
            [
                (0.00, (0.82, 0.80, 0.75, 1.0)),
                (0.40, (0.75, 0.77, 0.79, 1.0)),
                (0.70, (0.79, 0.73, 0.64, 1.0)),
                (1.00, (0.64, 0.71, 0.76, 1.0)),
            ],
            roughness=0.70, spec=0.38, window_bands=True, window_scale_z=0.31,
        ),
        "wall_galpon": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Pared_Galpon",
            [
                (0.00, (0.46, 0.47, 0.48, 1.0)),
                (0.45, (0.60, 0.59, 0.56, 1.0)),
                (0.78, (0.34, 0.41, 0.48, 1.0)),
                (1.00, (0.52, 0.46, 0.40, 1.0)),
            ],
            roughness=0.78, spec=0.28,
        ),
        # Techos
        "roof_terra": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Techo_Terracota",
            [
                (0.00, (0.32, 0.13, 0.08, 1.0)),
                (0.50, (0.44, 0.19, 0.11, 1.0)),
                (1.00, (0.28, 0.15, 0.10, 1.0)),
            ],
            roughness=0.86, spec=0.16, corrugated_bump=True,
        ),
        "roof_zinc": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Techo_Zinc",
            [
                (0.00, (0.30, 0.31, 0.33, 1.0)),
                (0.45, (0.48, 0.49, 0.50, 1.0)),
                (0.78, (0.40, 0.30, 0.24, 1.0)),  # lámina envejecida/oxidada
                (1.00, (0.62, 0.63, 0.64, 1.0)),
            ],
            roughness=0.58, metallic=0.65, spec=0.45, corrugated_bump=True,
        ),
        "roof_flat": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Techo_Concreto",
            [
                (0.00, (0.24, 0.24, 0.23, 1.0)),
                (0.55, (0.34, 0.33, 0.31, 1.0)),
                (1.00, (0.42, 0.40, 0.37, 1.0)),
            ],
            roughness=0.92, spec=0.14,
        ),
        # Copas tropicales (verde profundo fiel a Turimiquire / satélite ESRI)
        "tree_dark": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Copa_Oscura",
            [
                (0.00, (0.025, 0.062, 0.020, 1.0)),
                (0.50, (0.042, 0.095, 0.028, 1.0)),
                (1.00, (0.065, 0.115, 0.036, 1.0)),
            ],
            roughness=0.90, spec=0.12, noise_rough=0.45,
        ),
        "tree_olive": _make_random_palette_mat(
            bpy, "Mat_Ent50k_Copa_Oliva",
            [
                (0.00, (0.048, 0.080, 0.026, 1.0)),
                (0.50, (0.072, 0.110, 0.038, 1.0)),
                (1.00, (0.098, 0.125, 0.045, 1.0)),
            ],
            roughness=0.90, spec=0.12, noise_rough=0.45,
        ),
    }


# ---------------------------------------------------------------------------
# Arquetipos ligeros (20-80 tris edificios; 20-32 tris copas)
# ---------------------------------------------------------------------------

def _add_box_faces(bm: Any, x0: float, y0: float, z0: float, x1: float, y1: float, z1: float, mat_wall: int, mat_roof: int) -> None:
    v000 = bm.verts.new((x0, y0, z0))
    v100 = bm.verts.new((x1, y0, z0))
    v110 = bm.verts.new((x1, y1, z0))
    v010 = bm.verts.new((x0, y1, z0))
    v001 = bm.verts.new((x0, y0, z1))
    v101 = bm.verts.new((x1, y0, z1))
    v111 = bm.verts.new((x1, y1, z1))
    v011 = bm.verts.new((x0, y1, z1))
    for verts in (
        (v000, v100, v101, v001),
        (v100, v110, v111, v101),
        (v110, v010, v011, v111),
        (v010, v000, v001, v011),
    ):
        f = bm.faces.new(verts)
        f.material_index = mat_wall
    ft = bm.faces.new((v001, v101, v111, v011))
    ft.material_index = mat_roof


def _add_gable_house(bm: Any, w: float, d: float, h_wall: float, h_ridge: float, eave: float, mat_wall: int, mat_roof: int, z_base: float = -2.5) -> None:
    hx, hy = w * 0.5, d * 0.5
    # Base enterrada a z_base para evitar flotación en laderas
    _add_box_faces(bm, -hx, -hy, z_base, hx, hy, h_wall, mat_wall, mat_roof)
    # Hastiales triangulares
    fl = bm.faces.new([bm.verts.new((-hx, -hy, h_wall)), bm.verts.new((-hx, hy, h_wall)), bm.verts.new((-hx, 0.0, h_wall + h_ridge))])
    fl.material_index = mat_wall
    fr = bm.faces.new([bm.verts.new((hx, hy, h_wall)), bm.verts.new((hx, -hy, h_wall)), bm.verts.new((hx, 0.0, h_wall + h_ridge))])
    fr.material_index = mat_wall
    # Faldones de techo con alero
    rx = hx + eave
    ry = hy + eave
    r_z = h_wall - 0.12
    a0 = bm.verts.new((-rx, -ry, r_z))
    a1 = bm.verts.new((rx, -ry, r_z))
    a2 = bm.verts.new((rx, 0.0, h_wall + h_ridge + 0.08))
    a3 = bm.verts.new((-rx, 0.0, h_wall + h_ridge + 0.08))
    f1 = bm.faces.new((a0, a1, a2, a3))
    f1.material_index = mat_roof
    b0 = bm.verts.new((rx, ry, r_z))
    b1 = bm.verts.new((-rx, ry, r_z))
    f2 = bm.faces.new((b0, b1, a3, a2))
    f2.material_index = mat_roof


def _finalize_mesh_obj(bpy: Any, bm: Any, name: str, mats: list[Any], col: Any, smooth: bool = False) -> Any:
    import bmesh  # type: ignore
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def _build_archetypes(bpy: Any, mats: dict[str, Any], col_bld: Any, col_trees: Any) -> tuple[dict[str, int], dict[str, int]]:
    """Crea exactamente 6 arquetipos arquitectónicos (orden alfabético 0..5) y 2 copas (0..1)."""
    import bmesh  # type: ignore
    from mathutils import Matrix  # type: ignore

    bld_tris: dict[str, int] = {}

    # 0: 1-story house terracotta pitched roof (10 x 8 x 4.0 m)
    bm = bmesh.new()
    _add_gable_house(bm, 10.0, 8.0, 2.9, 1.35, 0.45, 0, 1)
    o = _finalize_mesh_obj(bpy, bm, "Ent50k_Bld_0_Terracota", [mats["wall_house"], mats["roof_terra"]], col_bld)
    bld_tris[o.name] = sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    # 1: 1-story house zinc roof (10 x 8 x 3.5 m)
    bm = bmesh.new()
    _add_gable_house(bm, 10.0, 8.0, 2.75, 0.85, 0.35, 0, 1)
    o = _finalize_mesh_obj(bpy, bm, "Ent50k_Bld_1_Zinc", [mats["wall_house"], mats["roof_zinc"]], col_bld)
    bld_tris[o.name] = sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    # 2: 2-story pastel/cream urban house (11 x 9 x 6.8 m)
    bm = bmesh.new()
    _add_box_faces(bm, -5.5, -4.5, -2.5, 5.5, 4.5, 6.2, 0, 1)
    # Parapeto / remate superior + pequeño volumen de escalera
    _add_box_faces(bm, -5.7, -4.7, 6.2, 5.7, 4.7, 6.75, 0, 1)
    _add_box_faces(bm, -2.2, 1.0, 6.75, 1.8, 3.8, 7.8, 0, 1)
    o = _finalize_mesh_obj(bpy, bm, "Ent50k_Bld_2_Urbana2P", [mats["wall_urban2"], mats["roof_flat"]], col_bld)
    bld_tris[o.name] = sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    # 3: 3-4-story residential apartment block (22 x 12 x 12.5 m)
    bm = bmesh.new()
    _add_box_faces(bm, -11.0, -6.0, -2.5, 11.0, 6.0, 12.0, 0, 1)
    _add_box_faces(bm, -11.3, -6.2, 12.0, 11.3, 6.2, 12.6, 0, 1)
    _add_box_faces(bm, -3.2, -1.8, 12.6, 3.2, 2.8, 14.8, 0, 1)
    o = _finalize_mesh_obj(bpy, bm, "Ent50k_Bld_3_Apto4P", [mats["wall_apto"], mats["roof_flat"]], col_bld)
    bld_tris[o.name] = sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    # 4: Industrial warehouse / galpón (30 x 18 x 8.0 m)
    bm = bmesh.new()
    _add_gable_house(bm, 30.0, 18.0, 6.2, 2.2, 0.6, 0, 1)
    o = _finalize_mesh_obj(bpy, bm, "Ent50k_Bld_4_Galpon", [mats["wall_galpon"], mats["roof_zinc"]], col_bld)
    bld_tris[o.name] = sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    # 5: Coastal high-rise tower (Lechería / El Morro style, 20 x 16 x 30.0 m)
    bm = bmesh.new()
    _add_box_faces(bm, -10.5, -8.5, -2.5, 10.5, 8.5, 4.5, 0, 1)      # podio
    _add_box_faces(bm, -9.2, -7.2, 4.5, 9.2, 7.2, 28.5, 0, 1)       # torre
    _add_box_faces(bm, -9.6, -7.6, 28.5, 9.6, 7.6, 29.6, 0, 1)      # corona
    _add_box_faces(bm, -3.8, -3.0, 29.6, 3.8, 3.0, 32.8, 0, 1)      # sala máquinas
    o = _finalize_mesh_obj(bpy, bm, "Ent50k_Bld_5_TorreCosta", [mats["wall_tower"], mats["roof_flat"]], col_bld)
    bld_tris[o.name] = sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    # 2 arquetipos ligeros de copa tropical (20-32 tris, faldón inferior z=-2.2 m)
    tree_tris: dict[str, int] = {}

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=Matrix.Identity(4))
    # Solo 20 caras -> decimar/fusionar parte inferior plana no es necesario, 20 tris son ideales!
    # Aplanar base e inclinar ligeramente para copa natural orgánico-irregular (diámetro ~16 m, alto ~12 m)
    for i, v in enumerate(bm.verts):
        wob = 0.88 + 0.24 * math.sin(i * 2.17)
        v.co.x *= 8.0 * wob
        v.co.y *= 7.8 * (0.90 + 0.20 * math.cos(i * 1.93))
        if v.co.z < -0.25:
            v.co.z = -2.2  # base enterrada en ladera
        else:
            v.co.z = 1.2 + v.co.z * 9.5
    o = _finalize_mesh_obj(bpy, bm, "Ent50k_Tree_0_CopaOscura", [mats["tree_dark"]], col_trees, smooth=True)
    tree_tris[o.name] = sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm, cap_ends=True, cap_tris=True, segments=8,
        radius1=9.0, radius2=4.2, depth=7.5,
        matrix=Matrix.Translation((0.0, 0.0, 2.0)),
    )
    # 8 caras laterales (16 tris) + 8 tapa sup + 8 tapa inf = 32 tris exactos!
    for i, v in enumerate(bm.verts):
        if v.co.z < 0.0:
            v.co.z = -2.2
            v.co.x *= 0.82
            v.co.y *= 0.82
        else:
            wob = 0.90 + 0.18 * math.sin(i * 3.1)
            v.co.x *= wob
            v.co.y *= 0.92 + 0.16 * math.cos(i * 2.7)
            v.co.z += 1.5 * math.sin(i * 1.7)
    o = _finalize_mesh_obj(bpy, bm, "Ent50k_Tree_1_CopaOliva", [mats["tree_olive"]], col_trees, smooth=True)
    tree_tris[o.name] = sum(max(1, len(p.vertices) - 2) for p in o.data.polygons)

    return bld_tris, tree_tris


# ---------------------------------------------------------------------------
# BVH Raycast descendente sobre terreno y cordones reales
# ---------------------------------------------------------------------------

def _stream_raycast_max_z(
    bpy: Any,
    points_xy: Any,
) -> tuple[Any, Any, Any, int]:
    """
    Proyecta (N, 2) puntos XY al terreno/cordones reales construyendo UN solo
    BVHTree a la vez (mínimo pico de RAM en Colab T4 12 GiB).
    Devuelve (hit_mask, z_max, normal_z, n_meshes_used).
    """
    import gc
    import numpy as np  # type: ignore
    from mathutils import Vector  # type: ignore
    from mathutils.bvhtree import BVHTree  # type: ignore

    n = len(points_xy)
    hit_mask = np.zeros(n, dtype=bool)
    z_max = np.full(n, -1e9, dtype=np.float32)
    nz_out = np.ones(n, dtype=np.float32)
    if n == 0:
        return hit_mask, z_max, nz_out, 0

    xs = points_xy[:, 0]
    ys = points_xy[:, 1]
    deps = bpy.context.evaluated_depsgraph_get()
    origin_z = 2500.0
    dir_w = Vector((0.0, 0.0, -1.0))

    # Seleccionar mallas de terreno y cordones reales
    terrain_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH" and o.data is not None and len(o.data.polygons) > 0
        and (o.name in TERRAIN_EXACT_NAMES or o.name.startswith(TERRAIN_PREFIXES))
    ]

    for obj in terrain_objs:
        mw = obj.matrix_world.copy()
        pts = [mw @ Vector(b) for b in obj.bound_box]
        x0 = min(p.x for p in pts)
        x1 = max(p.x for p in pts)
        y0 = min(p.y for p in pts)
        y1 = max(p.y for p in pts)
        cand = np.flatnonzero((xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1))
        if len(cand) == 0:
            continue

        # Fast-path para planos horizontales exactos (ej. Horizonte_Satelite_SVBC_48km, z=-0.22)
        zs_bb = [p.z for p in pts]
        if (max(zs_bb) - min(zs_bb)) < 0.05 and len(obj.data.polygons) <= 16:
            zf = float(max(zs_bb))
            better = (~hit_mask[cand]) | (zf > z_max[cand])
            sel = cand[better]
            if len(sel) > 0:
                hit_mask[sel] = True
                z_max[sel] = zf
                nz_out[sel] = 1.0
            continue

        # Cordillera 3D: 1 solo BVHTree vivo a la vez en memoria
        mw_inv = mw.inverted_safe()
        mw3 = mw.to_3x3()
        d_loc = (mw_inv.to_3x3() @ dir_w).normalized()
        bvh = BVHTree.FromObject(obj, deps)
        for idx in cand.tolist():
            o_loc = mw_inv @ Vector((float(xs[idx]), float(ys[idx]), origin_z))
            loc, nor, _pi, _dist = bvh.ray_cast(o_loc, d_loc, 5000.0)
            if loc is not None:
                pw = mw @ loc
                if (not hit_mask[idx]) or (pw.z > z_max[idx]):
                    hit_mask[idx] = True
                    z_max[idx] = float(pw.z)
                    nw = (mw3 @ nor).normalized()
                    nz_out[idx] = abs(float(nw.z))
        del bvh
        gc.collect()

    return hit_mask, z_max, nz_out, len(terrain_objs)


# ---------------------------------------------------------------------------
# Geometry Nodes Instance on Points (SIN Realize Instances!)
# ---------------------------------------------------------------------------

def _create_point_cloud_obj(
    bpy: Any,
    name: str,
    pts_xyz: Any,
    rot_z: Any,
    scale_xyz: Any,
    inst_idx: Any | None,
    col: Any,
) -> Any:
    import numpy as np  # type: ignore

    n = len(pts_xyz)
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    mesh.from_pydata(pts_xyz.tolist(), [], [])

    a_rot = mesh.attributes.new(name="rot_z", type="FLOAT", domain="POINT")
    a_rot.data.foreach_set("value", np.asarray(rot_z, dtype=np.float32))

    a_sc = mesh.attributes.new(name="scale_xyz", type="FLOAT_VECTOR", domain="POINT")
    a_sc.data.foreach_set("vector", np.asarray(scale_xyz, dtype=np.float32).ravel())

    if inst_idx is not None:
        a_idx = mesh.attributes.new(name="inst_idx", type="INT", domain="POINT")
        a_idx.data.foreach_set("value", np.asarray(inst_idx, dtype=np.int32))

    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    return obj


def _attach_gn_instancer(
    bpy: Any,
    pts_obj: Any,
    target_col: Any,
    ng_name: str,
    pick_instance: bool,
    show_viewport: bool = False,
) -> Any:
    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(ng_name, "GeometryNodeTree")
    _ensure_gn_socket(ng, "Geometry", "NodeSocketGeometry", "INPUT")
    _ensure_gn_socket(ng, "Geometry", "NodeSocketGeometry", "OUTPUT")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-720, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (460, 0)

    n_col = ng.nodes.new("GeometryNodeCollectionInfo")
    n_col.location = (-460, 220)
    n_col.transform_space = "ORIGINAL"
    n_col.inputs["Collection"].default_value = target_col
    n_col.inputs["Separate Children"].default_value = bool(pick_instance)
    n_col.inputs["Reset Children"].default_value = bool(pick_instance)

    n_rot = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rot.location = (-460, -60)
    n_rot.data_type = "FLOAT"
    n_rot.inputs["Name"].default_value = "rot_z"

    n_comb = ng.nodes.new("ShaderNodeCombineXYZ")
    n_comb.location = (-220, -60)
    ng.links.new(_named_attr_output(n_rot, "VALUE"), n_comb.inputs["Z"])

    n_sc = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_sc.location = (-460, -240)
    n_sc.data_type = "FLOAT_VECTOR"
    n_sc.inputs["Name"].default_value = "scale_xyz"

    n_iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_iop.location = (180, 0)
    n_iop.inputs["Pick Instance"].default_value = bool(pick_instance)

    ng.links.new(n_in.outputs["Geometry"], n_iop.inputs["Points"])
    ng.links.new(n_col.outputs["Instances"], n_iop.inputs["Instance"])
    ng.links.new(n_comb.outputs["Vector"], n_iop.inputs["Rotation"])
    ng.links.new(_named_attr_output(n_sc, "VECTOR"), n_iop.inputs["Scale"])

    if pick_instance:
        n_idx = ng.nodes.new("GeometryNodeInputNamedAttribute")
        n_idx.location = (-460, 60)
        n_idx.data_type = "INT"
        n_idx.inputs["Name"].default_value = "inst_idx"
        ng.links.new(_named_attr_output(n_idx, "INT"), n_iop.inputs["Instance Index"])

    ng.links.new(n_iop.outputs["Instances"], n_out.inputs["Geometry"])

    mod = pts_obj.modifiers.new(name=ng_name, type="NODES")
    mod.node_group = ng
    mod.show_viewport = show_viewport
    mod.show_render = True
    return mod


# ---------------------------------------------------------------------------
# Sede verificada OSM: CONAS - GAES 52 (Nueva Barcelona, Av. Fabricio Ojeda)
# ---------------------------------------------------------------------------

def _make_simple_mat(bpy: Any, name: str, rgba: tuple[float, float, float, float], rough: float = 0.78, metal: float = 0.0) -> Any:
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = _get_principled(m.node_tree)
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
    return m


def _build_conas_gaes52(bpy: Any, cx: float, cy: float, cz: float, col_conas: Any) -> dict[str, Any]:
    """Construye la sede de comando CONAS - GAES 52 en Parcelamiento Los Manglares."""
    import bmesh  # type: ignore

    m_pad = _make_simple_mat(bpy, "Mat_Ent50k_CONAS_Patio", (0.30, 0.30, 0.29, 1.0), 0.90)
    m_wall = _make_simple_mat(bpy, "Mat_Ent50k_CONAS_Muro", (0.70, 0.69, 0.63, 1.0), 0.85)
    m_trim = _make_simple_mat(bpy, "Mat_Ent50k_CONAS_Oliva", (0.14, 0.22, 0.14, 1.0), 0.76)
    m_glass = _make_simple_mat(bpy, "Mat_Ent50k_CONAS_Vidrio", (0.06, 0.10, 0.13, 1.0), 0.12, 0.15)
    m_roof = _make_simple_mat(bpy, "Mat_Ent50k_CONAS_Techo", (0.25, 0.26, 0.26, 1.0), 0.82)
    m_sign_bg = _make_simple_mat(bpy, "Mat_Ent50k_CONAS_AvisoBG", (0.08, 0.16, 0.09, 1.0), 0.45)
    m_sign_tx = _make_simple_mat(bpy, "Mat_Ent50k_CONAS_AvisoTXT", (0.94, 0.88, 0.66, 1.0), 0.35)

    bm = bmesh.new()
    # 0: patio, 1: muro/fachada crema, 2: verde oliva GNB, 3: vidrio, 4: techo, 5: aviso bg
    # Losa / patio pavimentado (52 x 44 m) con faldón inferior a -2.0 m
    _add_box_faces(bm, -26.0, -22.0, -2.0, 26.0, 22.0, 0.18, 0, 0)
    # Muro perimetral (2.6 m) dejando portón vehicular al Oeste hacia Av. Fabricio Ojeda
    _add_box_faces(bm, -26.0, 21.55, 0.0, 26.0, 22.0, 2.75, 1, 2)    # Norte
    _add_box_faces(bm, -26.0, -22.0, 0.0, 26.0, -21.55, 2.75, 1, 2)  # Sur
    _add_box_faces(bm, 25.55, -22.0, 0.0, 26.0, 22.0, 2.75, 1, 2)    # Este
    _add_box_faces(bm, -26.0, 5.0, 0.0, -25.55, 22.0, 2.75, 1, 2)    # Oeste N
    _add_box_faces(bm, -26.0, -22.0, 0.0, -25.55, -5.0, 2.75, 1, 2)  # Oeste S
    # Caseta de guardia
    _add_box_faces(bm, -25.2, 5.2, 0.18, -21.8, 8.6, 3.05, 1, 2)
    # Edificio principal de comando (2 niveles: 28 x 16 x 7.8 m)
    _add_box_faces(bm, -4.0, -9.0, 0.18, 22.0, 7.0, 7.45, 1, 4)
    # Franja zócalo y parapeto institucional verde oliva
    _add_box_faces(bm, -4.15, -9.15, 0.18, 22.15, 7.15, 1.05, 2, 2)
    _add_box_faces(bm, -4.3, -9.3, 7.45, 22.3, 7.3, 8.15, 2, 4)
    # Pórtico de entrada (lado Oeste)
    _add_box_faces(bm, -8.5, -4.2, 3.45, -4.0, 2.2, 4.15, 2, 4)
    _add_box_faces(bm, -8.2, -3.9, 0.18, -7.7, -3.4, 3.45, 1, 2)
    _add_box_faces(bm, -8.2, 1.4, 0.18, -7.7, 1.9, 3.45, 1, 2)
    # Bandas de ventanas (fachadas Oeste y Sur/Norte)
    for z_w in (2.0, 5.0):
        _add_box_faces(bm, -4.08, -7.6, z_w, -3.98, 5.6, z_w + 1.25, 3, 3)
        _add_box_faces(bm, -1.5, -9.08, z_w, 19.5, -8.98, z_w + 1.25, 3, 3)
        _add_box_faces(bm, -1.5, 6.98, z_w, 19.5, 7.08, z_w + 1.25, 3, 3)
    # Equipos azotea / tanque de agua
    _add_box_faces(bm, 6.0, -3.0, 8.15, 13.5, 3.0, 10.1, 1, 4)
    # Anexo / marquesina vehicular en patio norte
    _add_box_faces(bm, -16.0, 11.5, 3.3, 4.0, 19.2, 3.7, 2, 4)
    for px in (-15.5, -6.0, 3.5):
        for py in (12.0, 18.7):
            _add_box_faces(bm, px - 0.18, py - 0.18, 0.18, px + 0.18, py + 0.18, 3.3, 2, 2)
    # Tablero de aviso de fachada (Oeste) y letrero de azotea
    _add_box_faces(bm, -4.45, -6.5, 5.8, -4.25, 4.5, 7.25, 5, 5)
    _add_box_faces(bm, -2.5, -7.5, 8.15, 16.5, -6.9, 8.45, 5, 5)

    comp_obj = _finalize_mesh_obj(
        bpy, bm, "Ent50k_CONAS_GAES52_Complejo",
        [m_pad, m_wall, m_trim, m_glass, m_roof, m_sign_bg],
        col_conas,
    )
    comp_obj.location = (cx, cy, cz)
    comp_obj.rotation_euler = (0.0, 0.0, math.radians(-10.0))

    # Texto 3D nítido en fachada (sin textura externa)
    def _make_sign_text(nm: str, body: str, loc: tuple[float, float, float], rot: tuple[float, float, float], size: float) -> Any:
        cd = bpy.data.curves.new(f"{nm}_Curve", type="FONT")
        cd.body = body
        cd.size = size
        cd.align_x = "CENTER"
        cd.align_y = "CENTER"
        cd.extrude = 0.06
        cd.materials.append(m_sign_tx)
        to = bpy.data.objects.new(nm, cd)
        to.parent = comp_obj
        to.location = loc
        to.rotation_euler = rot
        col_conas.objects.link(to)
        return to

    _make_sign_text("Ent50k_CONAS_Rotulo_Fachada", "CONAS - GAES 52", (-4.50, -1.0, 6.52), (math.pi * 0.5, 0.0, -math.pi * 0.5), 1.05)
    _make_sign_text("Ent50k_CONAS_Rotulo_Azotea", "CONAS - GAES 52", (7.0, -3.5, 8.22), (0.0, 0.0, 0.0), 2.1)

    return {
        "name": "CONAS - GAES 52",
        "world_xyz": [round(cx, 2), round(cy, 2), round(cz, 2)],
        "objects": len(col_conas.objects),
    }


# ---------------------------------------------------------------------------
# Función principal de construcción (callable o CLI)
# ---------------------------------------------------------------------------

def build_entorno_50km(npz_path: str | Path | None = None) -> dict[str, Any]:
    import bpy  # type: ignore
    import numpy as np  # type: ignore

    t0 = time.time()
    rss_before = _get_rss_mb()

    if npz_path is None:
        npz_file = next((p for p in DEFAULT_NPZ_CANDIDATES if p.is_file()), None)
    else:
        npz_file = Path(npz_path)
    if npz_file is None or not npz_file.is_file():
        raise FileNotFoundError(f"No se encontró entorno_50km_data.npz (probado: {DEFAULT_NPZ_CANDIDATES})")

    data = np.load(str(npz_file), allow_pickle=False)
    b_xy = data["building_xy"].astype(np.float64)
    b_rot = data["building_rot"].astype(np.float32)
    b_scale = data["building_scale"].astype(np.float32)
    b_type = data["building_type"].astype(np.int32)
    t_xy = data["tree_xy"].astype(np.float64)
    t_scale = data["tree_scale"].astype(np.float32)
    t_type = data["tree_type"].astype(np.int32)
    conas_xy = data["conas_xy"].astype(np.float64)
    meta = json.loads(str(data["metadata_json"][0]))

    # Limpieza idempotente de colecciones propias
    _cleanup_own_datablocks(bpy)

    # Colecciones
    scene_col = bpy.context.scene.collection
    col_main = _create_collection(bpy, COL_MAIN, scene_col, hide_vp=False, hide_r=False)
    col_conas = _create_collection(bpy, COL_CONAS, col_main, hide_vp=False, hide_r=False)
    col_tpl = _create_collection(bpy, COL_TPL, scene_col, hide_vp=True, hide_r=True)
    col_tpl_bld = _create_collection(bpy, COL_TPL_BLD, col_tpl, hide_vp=True, hide_r=True)
    col_tpl_tfar = _create_collection(bpy, COL_TPL_TREES_FAR, col_tpl, hide_vp=True, hide_r=True)

    mats = _build_materials(bpy)
    bld_tris, tree_tris = _build_archetypes(bpy, mats, col_tpl_bld, col_tpl_tfar)

    # Raycast BVH streaming descendente (1 sola malla montañosa viva a la vez -> mínimo RAM)
    bpy.context.view_layer.update()
    n_b = len(b_xy)
    n_t = len(t_xy)
    all_xy = np.vstack([b_xy, t_xy, conas_xy.reshape(1, 2)]).astype(np.float64)
    hit_all, z_all, nz_all, n_terrain_meshes = _stream_raycast_max_z(bpy, all_xy)
    print(f"[ent50k] Raycast BVH streaming completado sobre {n_terrain_meshes} mallas", flush=True)

    b_hit = hit_all[:n_b]
    b_z = z_all[:n_b]
    b_nz = nz_all[:n_b]
    b_keep = b_hit & (b_nz >= 0.84)
    b_miss = int((~b_hit).sum())
    b_steep = int((b_hit & (b_nz < 0.84)).sum())
    b_pts_arr = np.column_stack([b_xy[b_keep], b_z[b_keep]]).astype(np.float32) if b_keep.any() else np.zeros((0, 3), dtype=np.float32)
    b_rot_ok = b_rot[b_keep]
    b_sc_ok = b_scale[b_keep]
    b_ty_ok = b_type[b_keep]

    t_hit = hit_all[n_b:n_b + n_t]
    t_z = z_all[n_b:n_b + n_t]
    t_miss = int((~t_hit).sum())

    # Proyectar árboles (separando anillo cercano/medio shade/palm vs lejano ligero)
    t_near_b_pts, t_near_b_rot, t_near_b_sc = [], [], []
    t_near_p_pts, t_near_p_rot, t_near_p_sc = [], [], []
    t_far_pts, t_far_rot, t_far_sc, t_far_idx = [], [], [], []
    import random
    rng = random.Random(50052)

    has_shade = bpy.data.collections.get("_Tpl_shade_tree_a") is not None
    has_palm = bpy.data.collections.get("_Tpl_M4_palm_a") is not None

    t_ok_idxs = np.flatnonzero(t_hit)
    for i in t_ok_idxs.tolist():
        x, y, z = float(t_xy[i, 0]), float(t_xy[i, 1]), float(t_z[i])
        tt = int(t_type[i])
        sc = float(t_scale[i])
        rz = rng.uniform(0.0, 2.0 * math.pi)
        if tt == 0 and has_shade:
            t_near_b_pts.append((x, y, z))
            t_near_b_rot.append(rz)
            t_near_b_sc.append((sc, sc, sc * rng.uniform(0.92, 1.12)))
        elif tt == 1 and has_palm:
            t_near_p_pts.append((x, y, z))
            t_near_p_rot.append(rz)
            t_near_p_sc.append((sc, sc, sc * rng.uniform(0.90, 1.15)))
        else:
            idx_far = 0 if tt in (0, 2) else 1
            sc_adj = sc if tt >= 2 else sc * 0.45
            t_far_pts.append((x, y, z))
            t_far_rot.append(rz)
            t_far_sc.append((sc_adj, sc_adj, sc_adj * rng.uniform(0.82, 1.25)))
            t_far_idx.append(idx_far)

    # Crear nubes de puntos + modificadores Geometry Nodes (SIN Realize Instances)
    if len(b_pts_arr) > 0:
        o_bld = _create_point_cloud_obj(
            bpy, "Ent50k_Edificaciones_Pts",
            b_pts_arr, b_rot_ok, b_sc_ok, b_ty_ok,
            col_main,
        )
        _attach_gn_instancer(bpy, o_bld, col_tpl_bld, "GN_Ent50k_Edificaciones", pick_instance=True, show_viewport=False)

    if t_near_b_pts and has_shade:
        o_tb = _create_point_cloud_obj(
            bpy, "Ent50k_Bosque_Cerca_Broadleaf_Pts",
            np.asarray(t_near_b_pts, dtype=np.float32),
            np.asarray(t_near_b_rot, dtype=np.float32),
            np.asarray(t_near_b_sc, dtype=np.float32),
            None,
            col_main,
        )
        _attach_gn_instancer(bpy, o_tb, bpy.data.collections["_Tpl_shade_tree_a"], "GN_Ent50k_Bosque_Broadleaf", pick_instance=False, show_viewport=False)

    if t_near_p_pts and has_palm:
        o_tp = _create_point_cloud_obj(
            bpy, "Ent50k_Bosque_Cerca_Palmas_Pts",
            np.asarray(t_near_p_pts, dtype=np.float32),
            np.asarray(t_near_p_rot, dtype=np.float32),
            np.asarray(t_near_p_sc, dtype=np.float32),
            None,
            col_main,
        )
        _attach_gn_instancer(bpy, o_tp, bpy.data.collections["_Tpl_M4_palm_a"], "GN_Ent50k_Bosque_Palmas", pick_instance=False, show_viewport=False)

    if t_far_pts:
        o_tf = _create_point_cloud_obj(
            bpy, "Ent50k_Bosque_Lejano_Pts",
            np.asarray(t_far_pts, dtype=np.float32),
            np.asarray(t_far_rot, dtype=np.float32),
            np.asarray(t_far_sc, dtype=np.float32),
            np.asarray(t_far_idx, dtype=np.int32),
            col_main,
        )
        _attach_gn_instancer(bpy, o_tf, col_tpl_tfar, "GN_Ent50k_Bosque_Lejano", pick_instance=True, show_viewport=False)

    # Sede CONAS - GAES 52
    cx, cy = float(conas_xy[0]), float(conas_xy[1])
    cz = float(z_all[-1]) if bool(hit_all[-1]) else -0.22
    conas_info = _build_conas_gaes52(bpy, cx, cy, cz, col_conas)

    # Asegurar clip_end >= 50000 m en cámaras para ver los 25 km completos sin recorte
    for cam in bpy.data.cameras:
        if cam.clip_end < 50000.0:
            cam.clip_end = 50000.0

    import gc
    gc.collect()

    bpy.context.view_layer.update()
    rss_after = _get_rss_mb()

    b_hit_rate = (len(b_pts_arr) / max(1, n_b)) * 100.0
    t_hit_rate = ((len(t_near_b_pts) + len(t_near_p_pts) + len(t_far_pts)) / max(1, n_t)) * 100.0

    summary = {
        "npz_path": str(npz_file),
        "terrain_bvhs": n_terrain_meshes,
        "archetype_bld_tris": bld_tris,
        "archetype_tree_tris": tree_tris,
        "reused_tpl_shade_tree_a": has_shade,
        "reused_tpl_M4_palm_a": has_palm,
        "buildings_input": int(n_b),
        "buildings_placed": int(len(b_pts_arr)),
        "buildings_missed_ray": int(b_miss),
        "buildings_skipped_steep": int(b_steep),
        "buildings_ray_hit_rate_pct": round(b_hit_rate, 2),
        "buildings_z_range_m": [round(float(b_pts_arr[:, 2].min()), 2), round(float(b_pts_arr[:, 2].max()), 2)] if len(b_pts_arr) else [],
        "trees_input": int(n_t),
        "trees_near_broadleaf": int(len(t_near_b_pts)),
        "trees_near_palms": int(len(t_near_p_pts)),
        "trees_far_canopy": int(len(t_far_pts)),
        "trees_missed_ray": int(t_miss),
        "trees_ray_hit_rate_pct": round(t_hit_rate, 2),
        "conas_gaes52": conas_info,
        "rss_before_mb": round(rss_before, 1),
        "rss_after_mb": round(rss_after, 1),
        "rss_delta_mb": round(rss_after - rss_before, 1) if (rss_before > 0 and rss_after > 0) else -1.0,
        "realize_instances": False,
        "elapsed_s": round(time.time() - t0, 2),
        "meta_source": meta.get("projection"),
    }
    print("[ent50k] SUMMARY " + json.dumps(summary, indent=2), flush=True)
    return summary


def _parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="", help="Ruta a entorno_50km_data.npz")
    p.add_argument("--output", default="", help="Guardar .blend aquí (si está vacío o --dry-run, no guarda)")
    p.add_argument("--dry-run", action="store_true")
    return p.parse_args(argv)


def main() -> int:
    import bpy  # type: ignore

    args = _parse_args(sys.argv)
    build_entorno_50km(args.data or None)
    if args.dry_run or not args.output:
        print("[ent50k] DRY-RUN: sin guardar archivo .blend.", flush=True)
        return 0
    out_p = Path(args.output).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    tmp_p = out_p.with_name(out_p.name + ".part")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp_p), compress=True)
    os.replace(str(tmp_p), str(out_p))
    print(f"[ent50k] Guardado atómico -> {out_p} ({out_p.stat().st_size / 1048576:.1f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
