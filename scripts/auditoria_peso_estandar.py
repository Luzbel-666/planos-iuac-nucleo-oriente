"""
scripts/auditoria_peso_estandar.py

Auditoría 100% de SOLO LECTURA del peso en disco, RAM, VRAM, geometría,
mallas duplicadas sin instanciar, modificadores SUBSURF, texturas
sobredimensionadas, materiales duplicados y vegetación en los 6 módulos
aislados (M1..M6) y la escena maestra completa (INT_FINAL).

Modos:
  1. Controlador (Python del sistema, por defecto):
       python scripts/auditoria_peso_estandar.py
     Ejecuta Blender 3.6.23 LTS secuencialmente sobre cada `.blend` con
     `--factory-startup`, consolida la duplicación cruzada de texturas y genera:
       - 04_Trabajo en equipo/00_Integracion_Final/auditoria_peso_y_estandar.json
       - 04_Trabajo en equipo/00_Integracion_Final/auditoria_peso_y_estandar.md

  2. Worker (ejecutado dentro de Blender 3.6.23):
       blender -b --factory-startup <file.blend> --python-exit-code 1 \
           --python scripts/auditoria_peso_estandar.py -- \
           --worker --module M1 --out-json <tmp.json>
     NUNCA llama a save_mainfile/save_as_mainfile ni lee `img.pixels`.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Configuración de rutas
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
BLENDER_EXE = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

REPORT_DIR = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final"
OUT_JSON = REPORT_DIR / "auditoria_peso_y_estandar.json"
OUT_MD = REPORT_DIR / "auditoria_peso_y_estandar.md"

TARGETS: list[tuple[str, str, str]] = [
    ("M1", "Fachada y Planta Alta", r"escenas\trabajo\M1_ensamblaje_edificio\escena_edificio_completo_m1.blend"),
    ("M2", "Torre de Control TWR", r"escenas\trabajo\M2_torre_control_twr\escena_twr_interior_m2.blend"),
    ("M3", "Zona Deportiva y Comedor", r"escenas\trabajo\M3_macro_zona_deportiva\escena_macro_zona_deportiva_m3.blend"),
    ("M4", "Aeropuerto SVBC", r"escenas\trabajo\M4_ecosistema_svbc\escena_aeropuerto_svbc_m4.blend"),
    ("M5", "Simulador APP Piso 2", r"escenas\trabajo\M5_simulador_app_piso2\escena_app_simulador_m5.blend"),
    ("M6", "Planta Baja RAO", r"escenas\trabajo\M6_auditoria_rao_pb\escena_rao_pb_m6.blend"),
    ("INT_FINAL", "Maestro Completo SVBC+IUAC", r"escenas\trabajo\00_integracion_final\escena_maestra_svbc_iuac_completa.blend"),
]

READABLE_TOKENS = {
    "sat", "ppi", "tma", "aip",
}
READABLE_SUBSTRINGS = (
    "ortho", "radar", "simulador", "proyeccion", "mural", "mapa", "logo",
    "iuac", "inac", "pizarra", "cartel", "senal", "letrero", "bandera",
    "seniat", "vccs", "awos", "pantalla", "screen", "satel",
)

VEG_REGEX = re.compile(
    r"(?i)(arbol|palmera|palma|arbusto|veg|tree|bush|plant|grass|pasto|cesped|foliage|hoja|tronco|seto|jardin)"
)
SUFFIX_NUM_RE = re.compile(r"\.\d{3}$")


# ---------------------------------------------------------------------------
# Utilidad de memoria pico (Windows sin dependencias externas)
# ---------------------------------------------------------------------------
def get_peak_ram_mb() -> float:
    if sys.platform == "win32":
        try:
            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", ctypes.c_ulong),
                    ("PageFaultCount", ctypes.c_ulong),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            pmc = PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(pmc)
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                return round(pmc.PeakWorkingSetSize / (1024 * 1024), 2)
        except Exception:
            pass
    else:
        try:
            with open("/proc/self/status", "r", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("VmPeak:"):
                        kb = float(line.split()[1])
                        return round(kb / 1024.0, 2)
        except Exception:
            pass
    return 0.0


# ---------------------------------------------------------------------------
# Parseo de encabezados de imagen en Python puro (sin img.pixels)
# ---------------------------------------------------------------------------
def _parse_jpeg_size(data: bytes) -> tuple[int, int]:
    n = len(data)
    if n < 4:
        return 0, 0
    pos = 2
    sof_markers = {
        0xC0, 0xC1, 0xC2, 0xC3,
        0xC5, 0xC6, 0xC7,
        0xC9, 0xCA, 0xCB,
        0xCD, 0xCE, 0xCF,
    }
    while pos < n - 1:
        if data[pos] != 0xFF:
            pos += 1
            continue
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = data[pos]
        pos += 1
        if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
            continue
        if pos + 2 > n:
            break
        seg_len = struct.unpack(">H", data[pos:pos + 2])[0]
        if seg_len < 2 or pos + seg_len > n:
            break
        if marker in sof_markers and seg_len >= 7:
            h, w = struct.unpack(">HH", data[pos + 3:pos + 7])
            return int(w), int(h)
        if marker == 0xDA:  # Start of Scan
            break
        pos += seg_len
    return 0, 0


def _parse_webp_size(data: bytes) -> tuple[int, int]:
    if len(data) < 30:
        return 0, 0
    chunk = data[12:16]
    if chunk == b"VP8X" and len(data) >= 30:
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return w, h
    if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
        b = struct.unpack("<I", data[21:25])[0]
        w = (b & 0x3FFF) + 1
        h = ((b >> 14) & 0x3FFF) + 1
        return w, h
    if chunk == b"VP8 " and len(data) >= 30:
        if data[23:26] == b"\x9d\x01\x2a":
            w, h = struct.unpack("<HH", data[26:30])
            return w & 0x3FFF, h & 0x3FFF
    return 0, 0


def _parse_exr_size(data: bytes) -> tuple[int, int]:
    # Cabecera EXR: 4 bytes magic + 4 bytes version + secuencia de atributos terminada por \x00
    n = min(len(data), 65536)
    pos = 8
    while pos < n:
        end_name = data.find(b"\x00", pos, n)
        if end_name == -1 or end_name == pos:
            break
        attr_name = data[pos:end_name]
        pos = end_name + 1
        end_type = data.find(b"\x00", pos, n)
        if end_type == -1:
            break
        attr_type = data[pos:end_type]
        pos = end_type + 1
        if pos + 4 > n:
            break
        attr_size = struct.unpack("<i", data[pos:pos + 4])[0]
        pos += 4
        if attr_size < 0 or pos + attr_size > n:
            break
        if attr_name == b"dataWindow" and attr_type == b"box2i" and attr_size == 16:
            xmin, ymin, xmax, ymax = struct.unpack("<iiii", data[pos:pos + 16])
            return max(0, xmax - xmin + 1), max(0, ymax - ymin + 1)
        pos += attr_size
    return 0, 0


def parse_image_header(data: bytes) -> tuple[str, int, int]:
    if not data:
        return "EMPTY", 0, 0
    if len(data) >= 24 and data.startswith(b"\x89PNG\r\n\x1a\n"):
        w, h = struct.unpack(">II", data[16:24])
        return "PNG", int(w), int(h)
    if data.startswith(b"\xff\xd8"):
        w, h = _parse_jpeg_size(data)
        return "JPEG", w, h
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        w, h = _parse_webp_size(data)
        return "WEBP", w, h
    if len(data) >= 8 and data.startswith(b"\x76\x2f\x31\x01"):
        w, h = _parse_exr_size(data)
        return "EXR", w, h
    if data.startswith(b"#?RADIANCE") or data.startswith(b"#?RGBE"):
        head = data[:1024].decode("ascii", errors="ignore")
        m = re.search(r"[-+]Y\s+(\d+)\s+[-+]X\s+(\d+)", head)
        if m:
            return "HDR", int(m.group(2)), int(m.group(1))
        return "HDR", 0, 0
    if len(data) >= 26 and data[:2] == b"BM":
        w, h = struct.unpack("<ii", data[18:26])
        return "BMP", abs(int(w)), abs(int(h))
    if len(data) >= 10 and data[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", data[6:10])
        return "GIF", int(w), int(h)
    if len(data) >= 18 and data[1] in (0, 1) and data[2] in (1, 2, 3, 9, 10, 11):
        w, h = struct.unpack("<HH", data[12:16])
        return "TGA", int(w), int(h)
    if data.startswith(b"II*\x00") or data.startswith(b"MM\x00*"):
        return "TIFF", 0, 0
    return "OTHER", 0, 0


def is_readable_image(name: str, filepath: str) -> bool:
    fp_base = filepath.replace("\\", "/").rsplit("/", 1)[-1] if filepath else ""
    base_lower = f"{name} {fp_base}".lower()
    tokens = {t for t in re.split(r"[^a-z0-9]+", base_lower) if t}
    return bool(tokens & READABLE_TOKENS) or any(s in base_lower for s in READABLE_SUBSTRINGS)


def est_vram_mb(w: int, h: int, fmt: str) -> float:
    if w <= 0 or h <= 0:
        return 0.0
    bpp = 8 if fmt in ("EXR", "HDR") else 4
    return (w * h * bpp) / (1024 * 1024)


def res_bucket(w: int, h: int) -> str:
    m = max(w, h)
    if m <= 0:
        return "unknown_0"
    if m <= 512:
        return "<=512"
    if m <= 1024:
        return "513..1024"
    if m <= 2048:
        return "1025..2048"
    return ">2048"


def veg_group_prefix(name: str) -> str:
    # Agrupa nombres tipo M3_Arbol_Pradera_35 -> M3_Arbol_Pradera
    cleaned = re.sub(r"(\.\d{3})+$", "", name)
    parts = cleaned.split("_")
    while len(parts) > 2 and parts[-1].isdigit():
        parts.pop()
    if len(parts) >= 2 and re.match(r"^(?:M\d+|INT|SVBC|Av|Avenida)$", parts[0], re.IGNORECASE):
        return "_".join(parts[: min(3, len(parts))])
    if len(parts) >= 2:
        return "_".join(parts[:2])
    return cleaned


# ---------------------------------------------------------------------------
# Modo WORKER (dentro de Blender 3.6.23 — SOLO LECTURA)
# ---------------------------------------------------------------------------
def run_worker(module_key: str, out_json_path: str) -> None:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore

    t0 = time.time()
    filepath = bpy.data.filepath
    file_size_mb = round(os.path.getsize(filepath) / (1024 * 1024), 2) if filepath and os.path.isfile(filepath) else 0.0

    scene = bpy.context.scene

    # Mapa de objeto -> lista de colecciones
    obj_cols: dict[str, list[str]] = defaultdict(list)
    for col in bpy.data.collections:
        for obj in col.objects:
            obj_cols[obj.name].append(col.name)

    def world_diag(obj: Any) -> float:
        try:
            mw = obj.matrix_world
            pts = [mw @ Vector(c) for c in obj.bound_box]
            xs = [p.x for p in pts]
            ys = [p.y for p in pts]
            zs = [p.z for p in pts]
            dx = max(xs) - min(xs)
            dy = max(ys) - min(ys)
            dz = max(zs) - min(zs)
            return float((dx * dx + dy * dy + dz * dz) ** 0.5)
        except Exception:
            return 0.0

    def world_z_range(obj: Any) -> tuple[float, float]:
        try:
            mw = obj.matrix_world
            zs = [(mw @ Vector(c)).z for c in obj.bound_box]
            return float(min(zs)), float(max(zs))
        except Exception:
            return 0.0, 0.0

    # --- 1. Geometría, SUBSURF y mapeo material -> diagonal máxima ---
    total_objects = len(bpy.data.objects)
    mesh_objects = 0
    hidden_render_objects = 0
    total_base_polygons = 0
    unique_meshes = len(bpy.data.meshes)
    orphan_meshes = sum(1 for m in bpy.data.meshes if m.users == 0)
    unique_mesh_polygons = sum(len(m.polygons) for m in bpy.data.meshes)

    subsurf_total = 0
    subsurf_hist: Counter[int] = Counter()
    subsurf_ge2_count = 0
    subsurf_extra_polys_est = 0
    subsurf_offenders: list[dict[str, Any]] = []

    mat_max_diag: dict[str, float] = {}
    mat_sample_objs: dict[str, list[str]] = defaultdict(list)

    top_poly_objs: list[dict[str, Any]] = []
    veg_groups: dict[str, dict[str, Any]] = {}

    for obj in bpy.data.objects:
        is_hidden = bool(obj.hide_render)
        if is_hidden:
            hidden_render_objects += 1

        # Inventario vegetación (MESH o EMPTY de instancia)
        if obj.type in ("MESH", "EMPTY"):
            cols = obj_cols.get(obj.name, [])
            is_veg = bool(VEG_REGEX.search(obj.name)) or any(VEG_REGEX.search(c) for c in cols)
            if is_veg and obj.type in ("MESH", "EMPTY"):
                gkey = veg_group_prefix(obj.name)
                g = veg_groups.setdefault(
                    gkey,
                    {
                        "group": gkey,
                        "objects": 0,
                        "hidden_render": 0,
                        "unique_meshes": set(),
                        "total_polys": 0,
                        "z_min": float("inf"),
                        "z_max": float("-inf"),
                        "collections": set(),
                        "sample_names": [],
                        "types": Counter(),
                    },
                )
                g["objects"] += 1
                g["types"][obj.type] += 1
                if is_hidden:
                    g["hidden_render"] += 1
                if obj.type == "MESH" and obj.data is not None:
                    g["unique_meshes"].add(obj.data.name)
                    g["total_polys"] += len(obj.data.polygons)
                z0, z1 = world_z_range(obj)
                if z0 < g["z_min"]:
                    g["z_min"] = z0
                if z1 > g["z_max"]:
                    g["z_max"] = z1
                for c in cols[:3]:
                    g["collections"].add(c)
                if len(g["sample_names"]) < 3:
                    g["sample_names"].append(obj.name)

        if obj.type != "MESH" or obj.data is None:
            continue

        mesh_objects += 1
        polys = len(obj.data.polygons)

        if not is_hidden:
            total_base_polygons += polys
            diag = world_diag(obj)
            for slot in obj.material_slots:
                mat = slot.material
                if mat is None:
                    continue
                prev = mat_max_diag.get(mat.name, -1.0)
                if diag > prev:
                    mat_max_diag[mat.name] = diag
                if len(mat_sample_objs[mat.name]) < 3 and obj.name not in mat_sample_objs[mat.name]:
                    mat_sample_objs[mat.name].append(obj.name)

            # Modificadores SUBSURF en objetos visibles a render
            for mod in obj.modifiers:
                if mod.type == "SUBSURF" and mod.show_render:
                    lvl = int(mod.render_levels)
                    subsurf_total += 1
                    subsurf_hist[lvl] += 1
                    extra = polys * (4 ** max(0, lvl) - 1) if lvl > 0 else 0
                    subsurf_extra_polys_est += extra
                    if lvl >= 2:
                        subsurf_ge2_count += 1
                    if lvl > 0:
                        subsurf_offenders.append(
                            {
                                "object": obj.name,
                                "mesh": obj.data.name,
                                "base_polys": polys,
                                "render_levels": lvl,
                                "extra_polys_est": extra,
                                "collections": obj_cols.get(obj.name, [])[:2],
                            }
                        )

        top_poly_objs.append(
            {
                "object": obj.name,
                "mesh": obj.data.name,
                "polys": polys,
                "mesh_users": obj.data.users,
                "hidden_render": is_hidden,
                "collections": obj_cols.get(obj.name, [])[:2],
            }
        )

    top_poly_objs.sort(key=lambda x: x["polys"], reverse=True)
    subsurf_offenders.sort(key=lambda x: x["extra_polys_est"], reverse=True)

    # --- 2. Detección de mallas duplicadas sin instanciar (>= 100 polys) ---
    dup_sig_groups: dict[tuple[Any, ...], list[tuple[str, int, int]]] = defaultdict(list)
    for m in bpy.data.meshes:
        pcount = len(m.polygons)
        if pcount < 100 or m.users == 0:
            continue
        vcount = len(m.vertices)
        ecount = len(m.edges)
        if vcount > 0:
            xs = [v.co.x for v in m.vertices]
            ys = [v.co.y for v in m.vertices]
            zs = [v.co.z for v in m.vertices]
            dims = (round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2), round(max(zs) - min(zs), 2))
        else:
            dims = (0.0, 0.0, 0.0)
        sig = (vcount, ecount, pcount, dims)
        dup_sig_groups[sig].append((m.name, pcount, m.users))

    dup_groups_list: list[dict[str, Any]] = []
    wasted_dup_polys = 0
    dup_mesh_datablocks = 0
    for sig, items in dup_sig_groups.items():
        if len(items) < 2:
            continue
        pcount = sig[2]
        wasted = pcount * (len(items) - 1)
        wasted_dup_polys += wasted
        dup_mesh_datablocks += len(items) - 1
        dup_groups_list.append(
            {
                "count": len(items),
                "verts": sig[0],
                "polys_each": pcount,
                "wasted_polys": wasted,
                "dims_local": list(sig[3]),
                "samples": [it[0] for it in items[:4]],
            }
        )
    dup_groups_list.sort(key=lambda x: x["wasted_polys"], reverse=True)

    # --- 3. Materiales, enlaces a imágenes y auditoría de colorspace ---
    total_materials = len(bpy.data.materials)
    orphan_materials = sum(1 for m in bpy.data.materials if m.users == 0)
    suffixed_dup_mats = sum(1 for m in bpy.data.materials if SUFFIX_NUM_RE.search(m.name))

    img_to_mats: dict[str, set[str]] = defaultdict(set)
    colorspace_issues = 0
    colorspace_issue_samples: list[dict[str, str]] = []

    def trace_to_bsdf_socket(node: Any, visited: set[str] | None = None) -> list[str]:
        if visited is None:
            visited = set()
        if node.name in visited:
            return []
        visited.add(node.name)
        hits: list[str] = []
        for out in node.outputs:
            for lk in out.links:
                to_n = lk.to_node
                to_s = lk.to_socket.name if lk.to_socket else ""
                if to_n.type == "BSDF_PRINCIPLED":
                    hits.append(to_s)
                elif to_n.type == "NORMAL_MAP":
                    hits.append("Normal")
                elif to_n.type == "BUMP":
                    hits.append("Bump")
                elif len(visited) < 8:
                    hits.extend(trace_to_bsdf_socket(to_n, visited))
        return hits

    for mat in bpy.data.materials:
        if not mat.use_nodes or not mat.node_tree:
            continue
        for node in mat.node_tree.nodes:
            if node.type == "TEX_IMAGE" and node.image is not None:
                img = node.image
                img_to_mats[img.name].add(mat.name)
                cs = img.colorspace_settings.name if hasattr(img, "colorspace_settings") else ""
                targets = set(trace_to_bsdf_socket(node))
                is_srgb = cs.lower() in ("srgb",)
                is_noncolor = cs.lower() in ("non-color", "raw", "linear")
                bad = False
                reason = ""
                if is_srgb and targets and (targets & {"Roughness", "Metallic", "Normal", "Bump"}):
                    if "Base Color" not in targets and "Emission" not in targets:
                        bad = True
                        reason = f"sRGB->{','.join(sorted(targets))}"
                elif is_noncolor and targets == {"Base Color"}:
                    bad = True
                    reason = f"{cs}->Base Color"
                if bad:
                    colorspace_issues += 1
                    if len(colorspace_issue_samples) < 15:
                        colorspace_issue_samples.append(
                            {"material": mat.name, "image": img.name, "issue": reason}
                        )

    # --- 4. Imágenes / Texturas (SOLO encabezados en bytes, NUNCA img.pixels) ---
    format_counts: Counter[str] = Counter()
    res_hist: Counter[str] = Counter()
    cs_counts: Counter[str] = Counter()

    total_packed_mb = 0.0
    total_vram_mb = 0.0
    webp_count = 0
    unpacked_count = 0
    orphan_images_count = 0
    zero_dim_packed = 0

    buckets: dict[str, dict[str, Any]] = {
        "unassigned_or_orphan": {"count": 0, "packed_mb": 0.0, "vram_mb": 0.0, "est_vram_after_mb": 0.0},
        "small_prop_over_1k": {"count": 0, "packed_mb": 0.0, "vram_mb": 0.0, "est_vram_after_mb": 0.0},
        "medium_prop_over_2k": {"count": 0, "packed_mb": 0.0, "vram_mb": 0.0, "est_vram_after_mb": 0.0},
        "hero_or_world": {"count": 0, "packed_mb": 0.0, "vram_mb": 0.0, "est_vram_after_mb": 0.0},
        "small_or_med_ok": {"count": 0, "packed_mb": 0.0, "vram_mb": 0.0, "est_vram_after_mb": 0.0},
    }

    images_detail: list[dict[str, Any]] = []
    small_prop_offenders: list[dict[str, Any]] = []
    compact_hashes: list[dict[str, Any]] = []
    intra_sha_groups: dict[str, list[str]] = defaultdict(list)

    for img in bpy.data.images:
        if img.type == "RENDER_RESULT" or img.name in ("Render Result", "Viewer Node"):
            continue
        is_packed = img.packed_file is not None
        cs = img.colorspace_settings.name if hasattr(img, "colorspace_settings") else ""
        cs_counts[cs or "NONE"] += 1

        packed_mb = 0.0
        fmt = "UNPACKED"
        w = h = 0
        sha16 = ""
        if is_packed:
            raw = img.packed_file.data
            packed_mb = len(raw) / (1024 * 1024)
            fmt, w, h = parse_image_header(raw)
            if w <= 0 or h <= 0:
                sw, sh = img.size[0], img.size[1]
                if sw > 0 and sh > 0:
                    w, h = int(sw), int(sh)
                else:
                    zero_dim_packed += 1
            sha16 = hashlib.sha256(raw).hexdigest()[:16]
            intra_sha_groups[sha16].append(img.name)
        else:
            unpacked_count += 1
            sw, sh = img.size[0], img.size[1]
            if sw > 0 and sh > 0:
                w, h = int(sw), int(sh)

        if fmt == "WEBP":
            webp_count += 1
        format_counts[fmt] += 1
        res_hist[res_bucket(w, h)] += 1

        vram_mb = est_vram_mb(w, h, fmt)
        total_packed_mb += packed_mb
        total_vram_mb += vram_mb

        mats = sorted(img_to_mats.get(img.name, set()))
        visible_diags = [mat_max_diag[mn] for mn in mats if mn in mat_max_diag]
        max_diag = max(visible_diags) if visible_diags else -1.0
        sample_objs: list[str] = []
        for mn in mats:
            for on in mat_sample_objs.get(mn, []):
                if on not in sample_objs and len(sample_objs) < 3:
                    sample_objs.append(on)

        is_orphan = (img.users == 0) or (not mats and fmt not in ("EXR", "HDR"))
        if img.users == 0:
            orphan_images_count += 1

        readable = is_readable_image(img.name, img.filepath or "")
        max_dim = max(w, h)

        # Clasificación bloat y ahorro estimado con Estándar IUAC
        if fmt in ("EXR", "HDR"):
            bucket = "hero_or_world"
            target_dim = max_dim
        elif is_orphan or (not visible_diags and not readable):
            bucket = "unassigned_or_orphan"
            target_dim = 0
        elif readable or max_diag >= 4.0:
            bucket = "hero_or_world"
            target_cap = 4096 if "ortho" in f"{img.name} {img.filepath}".lower() else 2048
            target_dim = min(max_dim, target_cap)
        elif max_diag < 1.5:
            if max_dim >= 2048:
                bucket = "small_prop_over_1k"
            else:
                bucket = "small_or_med_ok"
            target_dim = min(max_dim, 512)
        else:  # 1.5 <= max_diag < 4.0
            if max_dim >= 2048:
                bucket = "medium_prop_over_2k"
            else:
                bucket = "small_or_med_ok"
            target_dim = min(max_dim, 1024)

        if target_dim <= 0 or max_dim <= 0:
            est_after = 0.0
        elif target_dim >= max_dim:
            est_after = vram_mb
        else:
            scale = target_dim / max_dim
            est_after = est_vram_mb(max(1, int(round(w * scale))), max(1, int(round(h * scale))), fmt)

        b = buckets[bucket]
        b["count"] += 1
        b["packed_mb"] += packed_mb
        b["vram_mb"] += vram_mb
        b["est_vram_after_mb"] += est_after

        rec = {
            "name": img.name,
            "format": fmt,
            "width": w,
            "height": h,
            "packed_mb": round(packed_mb, 3),
            "vram_mb": round(vram_mb, 3),
            "colorspace": cs,
            "users": img.users,
            "is_packed": is_packed,
            "max_diag_m": round(max_diag, 2) if max_diag >= 0 else -1.0,
            "bucket": bucket,
            "materials": mats[:3],
            "sample_objects": sample_objs[:3],
        }
        images_detail.append(rec)
        if bucket == "small_prop_over_1k":
            small_prop_offenders.append(rec)
        if sha16:
            compact_hashes.append(
                {
                    "sha": sha16,
                    "name": img.name,
                    "packed_mb": round(packed_mb, 3),
                    "vram_mb": round(vram_mb, 3),
                    "w": w,
                    "h": h,
                    "fmt": fmt,
                }
            )

    images_detail.sort(key=lambda x: x["vram_mb"], reverse=True)
    small_prop_offenders.sort(key=lambda x: x["vram_mb"], reverse=True)

    intra_dup_groups = sum(1 for v in intra_sha_groups.values() if len(v) >= 2)
    intra_dup_extra_imgs = sum(len(v) - 1 for v in intra_sha_groups.values() if len(v) >= 2)

    est_total_vram_after = sum(b["est_vram_after_mb"] for b in buckets.values())
    for b in buckets.values():
        b["packed_mb"] = round(b["packed_mb"], 2)
        b["vram_mb"] = round(b["vram_mb"], 2)
        b["est_vram_after_mb"] = round(b["est_vram_after_mb"], 2)

    # --- 5. Luces y configuración de escena ---
    active_suns = [
        o.name for o in bpy.data.objects
        if o.type == "LIGHT" and o.data and o.data.type == "SUN" and not o.hide_render and o.data.energy > 0
    ]
    total_lights = sum(1 for o in bpy.data.objects if o.type == "LIGHT")
    world_name = scene.world.name if scene.world else ""
    view_transform = scene.view_settings.view_transform
    look = scene.view_settings.look
    render_engine = scene.render.engine
    res_x = scene.render.resolution_x
    res_y = scene.render.resolution_y
    samples = getattr(scene.cycles, "samples", 0) if render_engine == "CYCLES" else getattr(scene.eevee, "taa_render_samples", 0)
    denoiser = getattr(scene.cycles, "denoiser", "") if render_engine == "CYCLES" else ""

    # --- 6. Finalizar grupos de vegetación ---
    veg_list: list[dict[str, Any]] = []
    for g in veg_groups.values():
        veg_list.append(
            {
                "group": g["group"],
                "objects": g["objects"],
                "hidden_render": g["hidden_render"],
                "unique_meshes": len(g["unique_meshes"]),
                "instanced": g["objects"] > len(g["unique_meshes"]) and len(g["unique_meshes"]) > 0,
                "total_polys": g["total_polys"],
                "z_min": round(g["z_min"], 2) if g["z_min"] != float("inf") else None,
                "z_max": round(g["z_max"], 2) if g["z_max"] != float("-inf") else None,
                "collections": sorted(g["collections"])[:4],
                "types": dict(g["types"]),
                "sample_names": g["sample_names"],
            }
        )
    veg_list.sort(key=lambda x: (x["objects"], x["total_polys"]), reverse=True)

    payload = {
        "module": module_key,
        "filepath": filepath,
        "file_size_mb": file_size_mb,
        "blender_version": bpy.app.version_string,
        "elapsed_s": round(time.time() - t0, 2),
        "peak_ram_mb": get_peak_ram_mb(),
        "geometry": {
            "total_objects": total_objects,
            "mesh_objects": mesh_objects,
            "hidden_render_objects": hidden_render_objects,
            "unique_meshes": unique_meshes,
            "orphan_meshes": orphan_meshes,
            "total_base_polygons": total_base_polygons,
            "unique_mesh_polygons": unique_mesh_polygons,
            "dup_groups_count": len(dup_groups_list),
            "dup_mesh_datablocks": dup_mesh_datablocks,
            "wasted_dup_polys": wasted_dup_polys,
            "top_dup_groups": dup_groups_list[:15],
            "top_poly_objects": top_poly_objs[:15],
        },
        "subsurf": {
            "total_modifiers": subsurf_total,
            "hist_by_render_levels": {str(k): v for k, v in sorted(subsurf_hist.items())},
            "levels_ge_2": subsurf_ge2_count,
            "extra_polys_est": subsurf_extra_polys_est,
            "top_offenders": subsurf_offenders[:10],
        },
        "images": {
            "count": len(images_detail),
            "total_packed_mb": round(total_packed_mb, 2),
            "total_vram_mb": round(total_vram_mb, 2),
            "est_vram_after_standard_mb": round(est_total_vram_after, 2),
            "est_vram_saving_pct": round((1.0 - est_total_vram_after / total_vram_mb) * 100.0, 1) if total_vram_mb > 0 else 0.0,
            "format_counts": dict(format_counts),
            "resolution_hist": dict(res_hist),
            "colorspace_counts": dict(cs_counts),
            "webp_count": webp_count,
            "unpacked_count": unpacked_count,
            "orphan_images_count": orphan_images_count,
            "zero_dim_packed_count": zero_dim_packed,
            "intra_dup_groups": intra_dup_groups,
            "intra_dup_extra_imgs": intra_dup_extra_imgs,
            "buckets": buckets,
            "top_vram_images": images_detail[:20],
            "top_small_prop_over_1k": small_prop_offenders[:20],
            "hashes": compact_hashes,
        },
        "materials_and_scene": {
            "total_materials": total_materials,
            "orphan_materials": orphan_materials,
            "suffixed_duplicate_materials": suffixed_dup_mats,
            "colorspace_issues": colorspace_issues,
            "colorspace_issue_samples": colorspace_issue_samples,
            "active_suns": active_suns,
            "total_lights": total_lights,
            "world_name": world_name,
            "view_transform": view_transform,
            "look": look,
            "render_engine": render_engine,
            "res": [res_x, res_y],
            "samples": samples,
            "denoiser": denoiser,
        },
        "vegetation": {
            "total_groups": len(veg_list),
            "total_objects": sum(g["objects"] for g in veg_list),
            "total_polys": sum(g["total_polys"] for g in veg_list),
            "groups": veg_list,
        },
    }

    Path(out_json_path).parent.mkdir(parents=True, exist_ok=True)
    with open(out_json_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    print(
        f"[audit_worker] {module_key} OK | {file_size_mb:.1f} MB | RAM pico={payload['peak_ram_mb']:.0f} MB | "
        f"objs={total_objects} | imgs={len(images_detail)} | VRAM={total_vram_mb:.0f} MB -> {est_total_vram_after:.0f} MB | "
        f"zero_dim={zero_dim_packed} | {payload['elapsed_s']:.1f}s"
    )


# ---------------------------------------------------------------------------
# Modo CONTROLADOR (Python del sistema)
# ---------------------------------------------------------------------------
def resolve_blend_path(rel_path: str) -> Path:
    local_p = PROJECT_ROOT / rel_path
    if local_p.is_file():
        return local_p
    gd_p = GDRIVE_ROOT / rel_path
    if gd_p.is_file():
        return gd_p
    raise FileNotFoundError(f"No se encontró el .blend ni local ni en Drive: {rel_path}")


def fmt_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def generate_markdown_report(consolidated: dict[str, Any]) -> str:
    mods: dict[str, Any] = consolidated["modules"]
    cross: dict[str, Any] = consolidated["cross_module_duplication"]
    order = [t[0] for t in TARGETS if t[0] in mods]
    label_map = {t[0]: t[1] for t in TARGETS}

    lines: list[str] = []
    lines.append("# Auditoría de Peso, Memoria y Estandarización — `M1..M6` + `INT_FINAL`")
    lines.append("")
    lines.append(f"**Fecha:** {consolidated['generated_at']} · **Modo:** 100% solo lectura (ningún `.blend` modificado)")
    lines.append(f"**Motor:** Blender `3.6.23 LTS` (`--factory-startup`, parseo de encabezados sin `img.pixels`)")
    lines.append("")

    # 1. Resumen ejecutivo
    lines.append("## 1. Resumen ejecutivo")
    lines.append("")
    if "INT_FINAL" in mods:
        mf = mods["INT_FINAL"]
        im = mf["images"]
        ge = mf["geometry"]
        ss = mf["subsurf"]
        lines.append(
            f"La escena maestra **`INT_FINAL`** pesa **{mf['file_size_mb']:.1f} MB** en disco, "
            f"contiene **{fmt_int(ge['total_objects'])} objetos** y **{fmt_int(im['count'])} imágenes empaquetadas** "
            f"que ocupan **{im['total_packed_mb']:.1f} MB** comprimidas pero se expanden a **{im['total_vram_mb']:.0f} MB (~{im['total_vram_mb']/1024:.2f} GB)** "
            f"de memoria cruda sin comprimir (VRAM/RAM)."
        )
        lines.append("")
        lines.append(
            f"- **Ahorro directo estimado en VRAM de texturas solo aplicando el Estándar IUAC:** "
            f"**{im['total_vram_mb']:.0f} MB → {im['est_vram_after_standard_mb']:.0f} MB (`-{im['est_vram_saving_pct']:.1f}%`)**."
        )
        lines.append(
            f"- **Desperdicio de geometría en `INT_FINAL`:** **{fmt_int(ge['dup_mesh_datablocks'])} mallas duplicadas sin instanciar** "
            f"({fmt_int(ge['wasted_dup_polys'])} polígonos extra) y **{ss['levels_ge_2']} modificadores `SUBSURF` con nivel ≥ 2** "
            f"(~{fmt_int(ss['extra_polys_est'])} polígonos generados al renderizar)."
        )
        lines.append(
            f"- **Duplicación cruzada entre módulos aislados (`M1..M6`):** **{fmt_int(cross['shared_hashes_count'])} imágenes idénticas** "
            f"aparecen repetidas en ≥ 2 módulos ({cross['extra_packed_mb']:.1f} MB empaquetados y **{cross['extra_vram_mb']:.0f} MB VRAM** duplicados en Drive)."
        )
    lines.append("")

    # 2. Tabla comparativa
    lines.append("## 2. Comparativa por módulo (`M1..M6` + `INT_FINAL`)")
    lines.append("")
    lines.append(
        "| Módulo | Descripción | `.blend` (MB) | RAM pico abrir (MB) | Objetos | Mallas dup. | `SUBSURF≥2` | Imágenes | VRAM hoy (MB) | VRAM estándar (MB) | Ahorro | Mats `.001` | CS err. |"
    )
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for k in order:
        m = mods[k]
        g = m["geometry"]
        s = m["subsurf"]
        i = m["images"]
        ms = m["materials_and_scene"]
        lines.append(
            f"| **`{k}`** | {label_map.get(k, '')} | {m['file_size_mb']:.1f} | {m['peak_ram_mb']:.0f} | "
            f"{fmt_int(g['total_objects'])} | {fmt_int(g['dup_mesh_datablocks'])} | {s['levels_ge_2']} | "
            f"{fmt_int(i['count'])} | {i['total_vram_mb']:.0f} | {i['est_vram_after_standard_mb']:.0f} | "
            f"-{i['est_vram_saving_pct']:.1f}% | {ms['suffixed_duplicate_materials']} | {ms['colorspace_issues']} |"
        )
    lines.append("")

    # 3. Desglose de desperdicio en texturas (buckets)
    lines.append("## 3. Dónde se va la memoria de texturas (Buckets)")
    lines.append("")
    lines.append("| Módulo | Huérfanas / sin usar | Props `<1.5 m` con `≥2K` | Props `1.5–4 m` con `≥2K` | Hero / mundo / legibles | Props OK (`<2K`) |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for k in order:
        b = mods[k]["images"]["buckets"]
        lines.append(
            f"| **`{k}`** | "
            f"{b['unassigned_or_orphan']['count']} ({b['unassigned_or_orphan']['vram_mb']:.0f} MB) | "
            f"{b['small_prop_over_1k']['count']} ({b['small_prop_over_1k']['vram_mb']:.0f} MB) | "
            f"{b['medium_prop_over_2k']['count']} ({b['medium_prop_over_2k']['vram_mb']:.0f} MB) | "
            f"{b['hero_or_world']['count']} ({b['hero_or_world']['vram_mb']:.0f} MB) | "
            f"{b['small_or_med_ok']['count']} ({b['small_or_med_ok']['vram_mb']:.0f} MB) |"
        )
    lines.append("")

    # 4. Top desperdicios en INT_FINAL
    if "INT_FINAL" in mods:
        mf = mods["INT_FINAL"]
        lines.append("## 4. Principales culpables en `INT_FINAL`")
        lines.append("")
        lines.append("### 4.1 Texturas gigantes en objetos pequeños (`< 1.5 m`, `≥ 2048 px`)")
        lines.append("")
        sp = mf["images"]["top_small_prop_over_1k"][:15]
        if sp:
            lines.append("| Imagen | Res | VRAM (MB) | Diag obj (m) | Ejemplo de objeto | Material |")
            lines.append("|---|---|---:|---:|---|---|")
            for it in sp:
                obj_s = it["sample_objects"][0] if it["sample_objects"] else "-"
                mat_s = it["materials"][0] if it["materials"] else "-"
                lines.append(
                    f"| `{it['name']}` | {it['width']}×{it['height']} | {it['vram_mb']:.1f} | "
                    f"{it['max_diag_m']:.2f} | `{obj_s}` | `{mat_s}` |"
                )
        else:
            lines.append("Sin texturas `≥ 2048 px` en objetos `< 1.5 m`.")
        lines.append("")

        lines.append("### 4.2 Top 15 imágenes que más VRAM consumen")
        lines.append("")
        lines.append("| Imagen | Fmt | Res | Disco (MB) | VRAM (MB) | Bucket | Diag obj (m) |")
        lines.append("|---|---|---|---:|---:|---|---:|")
        for it in mf["images"]["top_vram_images"][:15]:
            lines.append(
                f"| `{it['name']}` | {it['format']} | {it['width']}×{it['height']} | "
                f"{it['packed_mb']:.2f} | {it['vram_mb']:.1f} | `{it['bucket']}` | {it['max_diag_m']:.2f} |"
            )
        lines.append("")

        lines.append("### 4.3 Top 10 grupos de mallas duplicadas sin instanciar")
        lines.append("")
        dg = mf["geometry"]["top_dup_groups"][:10]
        if dg:
            lines.append("| Copias | Polys c/u | Polys desperdiciados | Dim local (m) | Ejemplos |")
            lines.append("|---:|---:|---:|---|---|")
            for g in dg:
                ex = ", ".join(f"`{s}`" for s in g["samples"][:2])
                lines.append(
                    f"| {g['count']} | {fmt_int(g['polys_each'])} | {fmt_int(g['wasted_polys'])} | "
                    f"{g['dims_local']} | {ex} |"
                )
        else:
            lines.append("Sin mallas duplicadas relevantes.")
        lines.append("")

        lines.append("### 4.4 Peores modificadores `SUBSURF`")
        lines.append("")
        so = mf["subsurf"]["top_offenders"][:10]
        if so:
            lines.append("| Objeto | Base polys | `render_levels` | Polys extra est. | Colección |")
            lines.append("|---|---:|---:|---:|---|")
            for o in so:
                col_s = o["collections"][0] if o["collections"] else "-"
                lines.append(
                    f"| `{o['object']}` | {fmt_int(o['base_polys'])} | {o['render_levels']} | "
                    f"{fmt_int(o['extra_polys_est'])} | `{col_s}` |"
                )
        else:
            lines.append("Sin modificadores `SUBSURF` activos.")
        lines.append("")

    # 5. Inventario de árboles y vegetación
    lines.append("## 5. Inventario de árboles y vegetación actual")
    lines.append("")
    lines.append("| Módulo | Grupo / Prefijo | Objetos | Mallas únicas | ¿Instanciado? | Polys totales | Z min..max (m) | Colecciones |")
    lines.append("|---|---|---:|---:|:---:|---:|---|---|")
    for k in ("M3", "M4", "M1", "INT_FINAL"):
        if k not in mods:
            continue
        for g in mods[k]["vegetation"]["groups"][:25]:
            inst = "Sí" if g["instanced"] else "No"
            z_s = f"{g['z_min']}..{g['z_max']}" if g["z_min"] is not None else "-"
            c_s = ", ".join(f"`{c}`" for c in g["collections"][:2])
            lines.append(
                f"| **`{k}`** | `{g['group']}` | {g['objects']} | {g['unique_meshes']} | {inst} | "
                f"{fmt_int(g['total_polys'])} | {z_s} | {c_s} |"
            )
    lines.append("")

    # 6. Top duplicados entre módulos
    lines.append("## 6. Imágenes repetidas entre módulos aislados (`M1..M6`)")
    lines.append("")
    lines.append(
        f"- **Total hashes únicos en `M1..M6`:** {fmt_int(cross['unique_hashes_m1_m6'])}\n"
        f"- **Hashes repetidos en ≥ 2 módulos:** {fmt_int(cross['shared_hashes_count'])}\n"
        f"- **Peso extra empaquetado por repetición:** {cross['extra_packed_mb']:.1f} MB\n"
        f"- **VRAM extra por repetición:** {cross['extra_vram_mb']:.0f} MB"
    )
    lines.append("")
    if cross["top_shared"]:
        lines.append("| Imagen (ejemplo) | Res | Módulos | Copias | Extra VRAM (MB) |")
        lines.append("|---|---|---|---:|---:|")
        for it in cross["top_shared"][:15]:
            lines.append(
                f"| `{it['sample_name']}` | {it['w']}×{it['h']} | {', '.join(it['modules'])} | "
                f"{len(it['modules'])} | {it['extra_vram_mb']:.1f} |"
            )
    lines.append("")

    # 7. Propuesta concreta de Estándar Único IUAC
    lines.append("## 7. Propuesta de Estándar Único IUAC (para el Paso 2)")
    lines.append("")
    lines.append("1. **Script Filtro Automático (`scripts/estandarizar_blend_iuac.py`)** que cada colaborador corre antes de subir su `.blend` a la cola:")
    lines.append("   - **Texturas por tamaño real del objeto:** `< 1.5 m` → `512 px`; `1.5–4 m` → `1024 px`; `≥ 4 m` y mapas/pantallas/radares legibles → `2048 px`; ortofotos principales → `4096 px`. Formato `0` WebP (JPEG q=85 para `sRGB` opaco, PNG para `Non-Color`/alfa).")
    lines.append("   - **Purga segura:** elimina imágenes/materiales/mallas huérfanas, deduplica imágenes por `SHA-256 + colorspace` y corrige `colorspace` (`sRGB` ↔ `Non-Color`).")
    lines.append("   - **Tope `SUBSURF`:** `render_levels ≤ 1` por defecto (≤ 2 solo en piezas hero explícitas).")
    lines.append("   - **Instanciación automática:** detecta mallas idénticas repetidas y las enlaza a un único datablock compartido.")
    lines.append("2. **Librería Estándar IUAC (`libreria_estandar_iuac.blend` en Drive):**")
    lines.append("   - **4–5 especies tropicales fotorrealistas instanciadas** (palmeras, ficus/samán/neem, arbustos, grama 3D) con shader translúcido y variación automática vía `Object Info → Random`.")
    lines.append("   - **Materiales base compartidos** (asfalto SVBC, concreto envejecido, aceras, estuco azul/blanco, vidrio `IOR 1.52`) y **preset único de sol hora dorada + `Mist` + `AgX`** (en copia de render Blender 4.5 LTS).")
    lines.append("3. **Integración con la cola de GPU:** al bajar el peso y la VRAM antes de alquilar, las pruebas de cada worker en `M1..M6` corren mucho más rápido y con amplio margen en **RTX 4090 (24 GB VRAM / ≥ 64 GB RAM)**.")
    lines.append("")

    return "\n".join(lines)


def run_controller() -> int:
    if not BLENDER_EXE.is_file():
        print(f"[ERROR] No se encontró Blender 3.6 en: {BLENDER_EXE}", file=sys.stderr)
        return 1

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {}

    with tempfile.TemporaryDirectory(prefix="iuac_audit_") as tmp_dir:
        for mod_key, desc, rel_path in TARGETS:
            try:
                blend_path = resolve_blend_path(rel_path)
            except FileNotFoundError as exc:
                print(f"[ERROR] {mod_key}: {exc}", file=sys.stderr)
                return 1

            out_part = Path(tmp_dir) / f"{mod_key}.json"
            sz_mb = blend_path.stat().st_size / (1024 * 1024)
            print(f"[controller] Auditando {mod_key} ({desc}) — {sz_mb:.1f} MB ...")
            cmd = [
                str(BLENDER_EXE),
                "-b",
                "--factory-startup",
                str(blend_path),
                "--python-exit-code",
                "1",
                "--python",
                str(Path(__file__).resolve()),
                "--",
                "--worker",
                "--module",
                mod_key,
                "--out-json",
                str(out_part),
            ]
            t0 = time.time()
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            elapsed = time.time() - t0
            if proc.returncode != 0 or not out_part.is_file():
                print(f"[ERROR] Falló {mod_key} (rc={proc.returncode}, {elapsed:.1f}s)", file=sys.stderr)
                print(proc.stdout[-2000:], file=sys.stderr)
                print(proc.stderr[-2000:], file=sys.stderr)
                return 1

            with open(out_part, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            results[mod_key] = data
            im = data["images"]
            print(
                f"  -> OK en {elapsed:.1f}s | RAM pico={data['peak_ram_mb']:.0f} MB | "
                f"objs={data['geometry']['total_objects']} | imgs={im['count']} | "
                f"VRAM={im['total_vram_mb']:.0f}->{im['est_vram_after_standard_mb']:.0f} MB | "
                f"zero_dim={im['zero_dim_packed_count']}"
            )

    # Análisis cruzado entre M1..M6
    hash_map: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for k in ("M1", "M2", "M3", "M4", "M5", "M6"):
        if k not in results:
            continue
        seen_in_mod: set[str] = set()
        for hrec in results[k]["images"].get("hashes", []):
            sha = hrec["sha"]
            if sha in seen_in_mod:
                continue
            seen_in_mod.add(sha)
            hash_map[sha].append((k, hrec))

    shared_list: list[dict[str, Any]] = []
    extra_packed = 0.0
    extra_vram = 0.0
    for sha, entries in hash_map.items():
        if len(entries) >= 2:
            sample = entries[0][1]
            extra_copies = len(entries) - 1
            ep = sample["packed_mb"] * extra_copies
            ev = sample["vram_mb"] * extra_copies
            extra_packed += ep
            extra_vram += ev
            shared_list.append(
                {
                    "sha": sha,
                    "sample_name": sample["name"],
                    "w": sample["w"],
                    "h": sample["h"],
                    "modules": [e[0] for e in entries],
                    "extra_packed_mb": round(ep, 3),
                    "extra_vram_mb": round(ev, 2),
                }
            )
    shared_list.sort(key=lambda x: x["extra_vram_mb"], reverse=True)

    # Quitar listas grandes de hashes del JSON final para mantenerlo manejable
    for data in results.values():
        data["images"].pop("hashes", None)

    consolidated = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "modules": results,
        "cross_module_duplication": {
            "unique_hashes_m1_m6": len(hash_map),
            "shared_hashes_count": len(shared_list),
            "extra_packed_mb": round(extra_packed, 2),
            "extra_vram_mb": round(extra_vram, 2),
            "top_shared": shared_list[:30],
        },
    }

    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump(consolidated, fh, ensure_ascii=False, indent=2)

    md_text = generate_markdown_report(consolidated)
    with open(OUT_MD, "w", encoding="utf-8") as fh:
        fh.write(md_text)

    print(f"[controller] Guardado JSON: {OUT_JSON}")
    print(f"[controller] Guardado MD:   {OUT_MD}")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--worker", action="store_true")
    p.add_argument("--module", default="")
    p.add_argument("--out-json", default="")
    return p.parse_args(argv)


if __name__ == "__main__":
    args = parse_args(sys.argv)
    if args.worker:
        if not args.module or not args.out_json:
            raise SystemExit("Uso worker: --worker --module <KEY> --out-json <PATH>")
        run_worker(args.module, args.out_json)
    else:
        raise SystemExit(run_controller())
