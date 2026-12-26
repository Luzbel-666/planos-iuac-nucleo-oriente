"""
scripts/construir_aeropuerto_svbc_blender.py

Decodifica el escenario completo FSX SVBC - Barcelona (Aeropuerto Internacional
G/D José Antonio Anzoátegui):
  - Ortofoto satelital georreferenciada (Esri World Imagery z=16)
  - Pistas 15/33 y 02/20 con señalización horizontal, 21 plataformas pre-trianguladas
    y calles de rodaje exactas desde SVBC_ADEX_DM.bgl (Sec 0x03)
  - 27 modelos 3D MDLX personalizados + 3 banderas de Venezuela (Flag_ven*.BGL)
    con grafo de escena SCEN/AMAP/TRAN, UVs calibradas y materiales PBR/alpha FSX
  - Exportación de modelos individuales .GLB reutilizables
  - Guardado en escenas/escena_aeropuerto_svbc.blend (sin tocar escena_ala_este_planta_baja.blend — Ala Este Planta Baja)

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" -b --python scripts/construir_aeropuerto_svbc_blender.py
"""
from __future__ import annotations

import json
import math
import os
import re
import struct
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_SCENERY = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "raw" / "app" / "Addon Scenery" / "SVBC - Barcelona" / "Scenery"
CONV_DIR = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "converted"
TEX_DIR = CONV_DIR / "textures"
GLB_DIR = CONV_DIR / "models"
OUT_BLEND = PROJECT_ROOT / "escenas" / "escena_aeropuerto_svbc.blend"
OUT_SUMMARY = CONV_DIR / "resumen_escena_svbc.json"

# Origen local (0, 0, 0) centrado exactamente en Terminal_2 (sede IUAC / RAO / Torre)
ORIGIN_LAT = 10.107926
ORIGIN_LON = -64.685611
AIRPORT_ELEV_M = 7.62

_A_WGS84 = 6378137.0
_E2_WGS84 = 0.00669437999014
_PHI0 = math.radians(ORIGIN_LAT)
_SIN_PHI0 = math.sin(_PHI0)
_R_N = _A_WGS84 / math.sqrt(1.0 - _E2_WGS84 * _SIN_PHI0 * _SIN_PHI0)
_R_M = _A_WGS84 * (1.0 - _E2_WGS84) / ((1.0 - _E2_WGS84 * _SIN_PHI0 * _SIN_PHI0) ** 1.5)


def decode_bgl_lon(rlon: int) -> float:
    return rlon * (360.0 / (3.0 * 0x10000000)) - 180.0


def decode_bgl_lat(rlat: int) -> float:
    return 90.0 - rlat * (180.0 / (2.0 * 0x10000000))


def latlon_to_xy(lat: float, lon: float) -> tuple[float, float]:
    x = math.radians(lon - ORIGIN_LON) * _R_N * math.cos(_PHI0)
    y = math.radians(lat - ORIGIN_LAT) * _R_M
    return x, y


def safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_\-]+", "_", name.strip()).strip("_") or "model"


# Mapa de colecciones semánticas
COLLECTION_MAP = {
    "SVBC_Terminal": "03_Edificios_Terminales_IUAC",
    "Terminal_2": "03_Edificios_Terminales_IUAC",
    "aduanaseniat": "03_Edificios_Terminales_IUAC",
    "HANAGARES_1": "04_Hangares_y_Base_Aerea",
    "HANAGARES_2": "04_Hangares_y_Base_Aerea",
    "B_Aerea1": "04_Hangares_y_Base_Aerea",
    "B_Aerea2": "04_Hangares_y_Base_Aerea",
    "Galpon1": "04_Hangares_y_Base_Aerea",
    "ESDG": "04_Hangares_y_Base_Aerea",
    "LightTower": "05_Torres_Antenas_Iluminacion",
    "4ltclstr": "05_Torres_Antenas_Iluminacion",
    "cellAndWeatherTowerFinal": "05_Torres_Antenas_Iluminacion",
    "Ant_1": "05_Torres_Antenas_Iluminacion",
    "AM_US_Navy_Flag": "05_Torres_Antenas_Iluminacion",
    "Blue Dome Light": "05_Torres_Antenas_Iluminacion",
    "Light_Green": "05_Torres_Antenas_Iluminacion",
    "aia_737_200": "06_Aeronaves_y_Vehiculos",
    "aia_emb_120": "06_Aeronaves_y_Vehiculos",
    "CITATION II": "06_Aeronaves_y_Vehiculos",
    "C-130H Hercules": "06_Aeronaves_y_Vehiculos",
    "su30mk": "06_Aeronaves_y_Vehiculos",
    "su30mk_2": "06_Aeronaves_y_Vehiculos",
    "viper": "06_Aeronaves_y_Vehiculos",
    "Mi8_EVU": "06_Aeronaves_y_Vehiculos",
    "as332 pp-mum no px": "06_Aeronaves_y_Vehiculos",
    "bell 214st": "06_Aeronaves_y_Vehiculos",
    "panther": "06_Aeronaves_y_Vehiculos",
    "Grass": "07_Vegetacion_y_Detalles",
}

ALL_COLLECTIONS = [
    "00_Camaras_y_Referencia",
    "01_Terreno_Satelital_SVBC",
    "02_Pistas_Calles_Plataformas",
    "03_Edificios_Terminales_IUAC",
    "04_Hangares_y_Base_Aerea",
    "05_Torres_Antenas_Iluminacion",
    "06_Aeronaves_y_Vehiculos",
    "07_Vegetacion_y_Detalles",
]

IMAGE_CACHE: dict[str, bpy.types.Image] = {}
MISSING_TEXTURES: set[str] = set()


def load_png_image(tex_name: str) -> bpy.types.Image | None:
    stem = os.path.splitext(tex_name.strip())[0].upper()
    if not stem:
        return None
    if stem in IMAGE_CACHE:
        return IMAGE_CACHE[stem]
    png_path = TEX_DIR / f"{stem}.png"
    if not png_path.exists():
        MISSING_TEXTURES.add(tex_name)
        return None
    img = bpy.data.images.load(str(png_path.resolve()), check_existing=True)
    img.colorspace_settings.name = "sRGB"
    IMAGE_CACHE[stem] = img
    return img


def get_bsdf(mat: bpy.types.Material):
    return [n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"][0]


def make_simple_pbr_mat(
    name: str,
    color: tuple[float, float, float, float] = (0.5, 0.5, 0.5, 1.0),
    tex_stem: str | None = None,
    roughness: float = 0.82,
    specular: float = 0.15,
    tint: tuple[float, float, float] | None = None,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular" in bsdf.inputs:
        bsdf.inputs["Specular"].default_value = specular

    if tex_stem:
        img = load_png_image(tex_stem)
        if img is not None:
            tex_node = nt.nodes.new("ShaderNodeTexImage")
            tex_node.image = img
            tex_node.location = (-450, 200)
            if tint is not None:
                mix = nt.nodes.new("ShaderNodeMix")
                mix.data_type = "RGBA"
                mix.blend_type = "MULTIPLY"
                mix.inputs["Factor"].default_value = 1.0
                mix.inputs[7].default_value = (tint[0], tint[1], tint[2], 1.0)
                mix.location = (-200, 200)
                nt.links.new(tex_node.outputs["Color"], mix.inputs[6])
                nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
            else:
                nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
            return mat

    bsdf.inputs["Base Color"].default_value = color
    return mat


def make_mdlx_material(
    model_name: str,
    mat_idx: int,
    mate_bytes: bytes,
    texts: list[str],
) -> bpy.types.Material:
    flags = struct.unpack_from("<I", mate_bytes, 0)[0]
    has_diff_tex = (flags & 0x02) != 0
    diff_tex_idx = struct.unpack_from("<i", mate_bytes, 8)[0]
    rgba = struct.unpack_from("<4f", mate_bytes, 36)
    src_blend, dest_blend = struct.unpack_from("<2I", mate_bytes, 104)

    tex_name = None
    if has_diff_tex and 0 <= diff_tex_idx < len(texts):
        tex_name = texts[diff_tex_idx]

    is_transparent = (
        (src_blend == 5 and dest_blend == 6)
        or ((flags & 0x00410000) != 0)
        or (rgba[3] < 0.98)
    )

    mname = f"{safe_filename(model_name)}_mat{mat_idx:02d}"
    if tex_name:
        mname += f"_{safe_filename(os.path.splitext(tex_name)[0])[:24]}"

    mat = bpy.data.materials.new(mname)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = get_bsdf(mat)

    upper_tex = (tex_name or "").upper()
    if "GLASS" in upper_tex or "VISOR" in upper_tex or "WINDSHIELD" in upper_tex:
        bsdf.inputs["Roughness"].default_value = 0.14
        if "Specular" in bsdf.inputs:
            bsdf.inputs["Specular"].default_value = 0.65
    elif "METAL" in upper_tex or "ALUMINUM" in upper_tex or "CHROME" in upper_tex or "SILVER" in upper_tex:
        bsdf.inputs["Roughness"].default_value = 0.35
        bsdf.inputs["Metallic"].default_value = 0.55
    else:
        bsdf.inputs["Roughness"].default_value = 0.72
        if "Specular" in bsdf.inputs:
            bsdf.inputs["Specular"].default_value = 0.25

    img = load_png_image(tex_name) if tex_name else None
    if img is not None:
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        tex_node.location = (-360, 220)
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
        if is_transparent:
            nt.links.new(tex_node.outputs["Alpha"], bsdf.inputs["Alpha"])
            mat.blend_method = "HASHED"
            if hasattr(mat, "shadow_method"):
                mat.shadow_method = "HASHED"
        else:
            mat.blend_method = "OPAQUE"
            mat.use_backface_culling = True
    else:
        r = max(0.0, min(1.0, rgba[0]))
        g = max(0.0, min(1.0, rgba[1]))
        b = max(0.0, min(1.0, rgba[2]))
        a = max(0.05, min(1.0, rgba[3])) if is_transparent else 1.0
        bsdf.inputs["Base Color"].default_value = (r, g, b, 1.0)
        bsdf.inputs["Alpha"].default_value = a
        if is_transparent and a < 0.98:
            mat.blend_method = "BLEND"
            bsdf.inputs["Roughness"].default_value = 0.12
        else:
            mat.blend_method = "OPAQUE"
            mat.use_backface_culling = True

    return mat


def compute_scenegraph_world_mats(
    scen_buf: bytes, amap_buf: bytes, tran_buf: bytes
) -> list[np.ndarray]:
    """Calcula matrices 4x4 acumuladas en convención DirectX vector-fila [v, 1] @ M."""
    n_trans = len(tran_buf) // 64
    trans = []
    for i in range(n_trans):
        vals = struct.unpack_from("<16f", tran_buf, i * 64)
        trans.append(np.array(vals, dtype=np.float64).reshape((4, 4)))
    if not trans:
        trans = [np.eye(4, dtype=np.float64)]

    if len(scen_buf) < 8:
        return [trans[0]]

    n_nodes = len(scen_buf) // 8
    children = []
    peers = []
    amap_offs = []
    for i in range(n_nodes):
        ch, pr, aoff = struct.unpack_from("<hhI", scen_buf, i * 8)
        children.append(ch)
        peers.append(pr)
        amap_offs.append(aoff)

    parent = [-1] * n_nodes
    for n in range(n_nodes):
        c = children[n]
        visited = set()
        while 0 <= c < n_nodes and c not in visited:
            visited.add(c)
            parent[c] = n
            c = peers[c]

    local_mats = []
    for n in range(n_nodes):
        aoff = amap_offs[n]
        tidx = 0
        if aoff + 8 <= len(amap_buf):
            _, tidx = struct.unpack_from("<2I", amap_buf, aoff)
        if 0 <= tidx < len(trans):
            local_mats.append(trans[tidx])
        else:
            local_mats.append(np.eye(4, dtype=np.float64))

    world_mats: list[np.ndarray | None] = [None] * n_nodes

    def get_world(idx: int, stack: set[int]) -> np.ndarray:
        if world_mats[idx] is not None:
            return world_mats[idx]
        p = parent[idx]
        if p < 0 or p == idx or p in stack:
            world_mats[idx] = local_mats[idx]
        else:
            stack.add(idx)
            world_mats[idx] = local_mats[idx] @ get_world(p, stack)
            stack.remove(idx)
        return world_mats[idx]

    return [get_world(i, set()) for i in range(n_nodes)]


def parse_mdlx_block(buf: bytes, riff_start: int) -> dict | None:
    """Parsea un bloque RIFF....MDLX completo sin padding de 2 bytes."""
    if buf[riff_start : riff_start + 4] != b"RIFF" or buf[riff_start + 8 : riff_start + 12] != b"MDLX":
        return None
    riff_size = struct.unpack_from("<I", buf, riff_start + 4)[0]
    end = min(len(buf), riff_start + 8 + riff_size)
    p = riff_start + 12

    name = "Unnamed_MDLX"
    guid = ""
    texts: list[str] = []
    mates: list[bytes] = []
    inde_buf = b""
    vert_bufs: list[bytes] = []
    tran_buf = b""
    scen_buf = b""
    amap_buf = b""
    lodes: list[tuple[int, list[tuple[int, ...]]]] = []

    while p + 8 <= end:
        cid = buf[p : p + 4]
        csz = struct.unpack_from("<I", buf, p + 4)[0]
        cs = p + 8
        ce = min(end, cs + csz)
        if cid == b"MDLN":
            name = buf[cs:ce].rstrip(b"\x00").decode("latin1", "replace").strip()
        elif cid == b"MDLG" and csz == 16:
            guid = buf[cs:ce].hex()
        elif cid == b"MDLD":
            dp = cs
            while dp + 8 <= ce:
                dc = buf[dp : dp + 4]
                ds = struct.unpack_from("<I", buf, dp + 4)[0]
                dcs = dp + 8
                dce = min(ce, dcs + ds)
                if dc == b"TEXT":
                    for off in range(0, ds, 64):
                        s = buf[dcs + off : dcs + off + 64].split(b"\x00", 1)[0].decode("latin1", "replace").strip()
                        texts.append(s)
                elif dc == b"MATE":
                    for off in range(0, ds - (ds % 120), 120):
                        mates.append(buf[dcs + off : dcs + off + 120])
                elif dc == b"INDE":
                    inde_buf = buf[dcs:dce]
                elif dc == b"VERB":
                    vp = dcs
                    while vp + 8 <= dce:
                        vc = buf[vp : vp + 4]
                        vs = struct.unpack_from("<I", buf, vp + 4)[0]
                        if vc == b"VERT":
                            vert_bufs.append(buf[vp + 8 : min(dce, vp + 8 + vs)])
                        vp += 8 + vs
                elif dc == b"TRAN":
                    tran_buf = buf[dcs:dce]
                elif dc == b"SCEN":
                    scen_buf = buf[dcs:dce]
                elif dc == b"AMAP":
                    amap_buf = buf[dcs:dce]
                elif dc == b"LODT":
                    lp = dcs
                    while lp + 8 <= dce:
                        lc = buf[lp : lp + 4]
                        ls = struct.unpack_from("<I", buf, lp + 4)[0]
                        if lc == b"LODE" and ls >= 4:
                            lod_val = struct.unpack_from("<I", buf, lp + 8)[0]
                            parts = []
                            pp = lp + 12
                            l_end = min(dce, lp + 8 + ls)
                            while pp + 8 <= l_end:
                                pc = buf[pp : pp + 4]
                                ps = struct.unpack_from("<I", buf, pp + 4)[0]
                                if pc == b"PART" and ps >= 36:
                                    parts.append(struct.unpack_from("<9i", buf, pp + 8))
                                pp += 8 + ps
                            lodes.append((lod_val, parts))
                        lp += 8 + ls
                dp += 8 + ds
        p += 8 + csz

    return {
        "name": name,
        "guid": guid,
        "texts": texts,
        "mates": mates,
        "inde_buf": inde_buf,
        "vert_bufs": vert_bufs,
        "tran_buf": tran_buf,
        "scen_buf": scen_buf,
        "amap_buf": amap_buf,
        "lodes": lodes,
    }


def build_blender_mesh_from_mdlx(model: dict) -> bpy.types.Mesh | None:
    lodes = model["lodes"]
    vert_bufs = model["vert_bufs"]
    inde_buf = model["inde_buf"]
    if not lodes or not vert_bufs or not inde_buf:
        return None

    # Calcular stride exacto de cada VERT buffer usando TODOS los PART de TODOS los LODE
    max_v_per_vb: dict[int, int] = {}
    for _, parts in lodes:
        for pt in parts:
            vb_idx, v_off, v_cnt = pt[3], pt[4], pt[5]
            max_v_per_vb[vb_idx] = max(max_v_per_vb.get(vb_idx, 0), v_off + v_cnt)

    strides: dict[int, int] = {}
    for vb_idx, vb in enumerate(vert_bufs):
        mv = max_v_per_vb.get(vb_idx, 0)
        if mv > 0 and len(vb) % mv == 0:
            strides[vb_idx] = len(vb) // mv
        elif len(vb) % 32 == 0:
            strides[vb_idx] = 32
        elif len(vb) % 40 == 0:
            strides[vb_idx] = 40
        elif len(vb) % 36 == 0:
            strides[vb_idx] = 36
        else:
            strides[vb_idx] = 32

    # Seleccionar el LODE con mayor lod_value (máximo detalle)
    best_lod_val, best_parts = max(lodes, key=lambda x: x[0])
    world_mats = compute_scenegraph_world_mats(model["scen_buf"], model["amap_buf"], model["tran_buf"])

    indices_arr = np.frombuffer(inde_buf, dtype="<u2")

    # Crear materiales Blender
    bl_mats = [
        make_mdlx_material(model["name"], mi, mb, model["texts"])
        for mi, mb in enumerate(model["mates"])
    ]
    if not bl_mats:
        bl_mats = [make_simple_pbr_mat(f"{safe_filename(model['name'])}_default")]

    all_verts: list[tuple[float, float, float]] = []
    all_faces: list[tuple[int, int, int]] = []
    all_face_mats: list[int] = []
    all_uvs: list[tuple[float, float]] = []
    seen_tris: dict[tuple[tuple[int, int, int], ...], int] = {}

    for pt in best_parts:
        part_type, sg_ref, mat_idx, vb_idx, v_off, v_cnt, i_off, i_cnt, _ = pt
        if part_type != 1 or v_cnt <= 0 or i_cnt < 3:
            continue
        if not (0 <= vb_idx < len(vert_bufs)):
            continue
        vb = vert_bufs[vb_idx]
        stride = strides[vb_idx]
        if (v_off + v_cnt) * stride > len(vb):
            continue
        if i_off + i_cnt > len(indices_arr):
            continue

        # Extraer <8f de los primeros 32 bytes de cada vértice con numpy
        raw_slice = np.frombuffer(vb, dtype=np.uint8, count=v_cnt * stride, offset=v_off * stride)
        raw_2d = raw_slice.reshape((v_cnt, stride))
        floats = np.ascontiguousarray(raw_2d[:, :32]).view("<f4").reshape((v_cnt, 8)).astype(np.float64)

        pos = floats[:, 0:3]
        uv = floats[:, 6:8]

        # Aplicar matriz DirectX row-vector [x, y, z, 1] @ M_world[sg_ref]
        if 0 <= sg_ref < len(world_mats):
            mat_w = world_mats[sg_ref]
            if not np.allclose(mat_w, np.eye(4)):
                ones = np.ones((v_cnt, 1), dtype=np.float64)
                pos4 = np.hstack((pos, ones))
                pos = (pos4 @ mat_w)[:, 0:3]

        # DirectX Left-Handed (dx, dy_up, dz_north) -> Blender Right-Handed (dx, dz_north, dy_up)
        base_vert_idx = len(all_verts)
        bx = pos[:, 0]
        by = pos[:, 2]
        bz = pos[:, 1]
        for j in range(v_cnt):
            all_verts.append((float(bx[j]), float(by[j]), float(bz[j])))
            all_uvs.append((float(uv[j, 0]), float(uv[j, 1])))

        # Triángulos invertidos (i0, i1, i2) -> (i0, i2, i1) por cambio de mano det=-1
        # Deduplicar/desplazar caras dobles coplanares de SketchUp para evitar negro en Cycles
        part_idx = indices_arr[i_off : i_off + i_cnt]
        safe_mat_idx = mat_idx if 0 <= mat_idx < len(bl_mats) else 0
        n_tris = i_cnt // 3
        for t in range(n_tris):
            a = int(part_idx[t * 3 + 0])
            b = int(part_idx[t * 3 + 1])
            c = int(part_idx[t * 3 + 2])
            if a >= v_cnt or b >= v_cnt or c >= v_cnt:
                continue
            if a == b or b == c or a == c:
                continue
            ia, ic, ib = base_vert_idx + a, base_vert_idx + c, base_vert_idx + b
            va, vc, vb_pt = all_verts[ia], all_verts[ic], all_verts[ib]
            tri_key = tuple(sorted((
                (round(va[0] * 1000), round(va[1] * 1000), round(va[2] * 1000)),
                (round(vc[0] * 1000), round(vc[1] * 1000), round(vc[2] * 1000)),
                (round(vb_pt[0] * 1000), round(vb_pt[1] * 1000), round(vb_pt[2] * 1000)),
            )))
            if tri_key in seen_tris:
                if seen_tris[tri_key] == safe_mat_idx:
                    continue
                # Distinto material en cara opuesta sin espesor: desplazar +4 mm según normal geométrica
                e1x, e1y, e1z = vc[0] - va[0], vc[1] - va[1], vc[2] - va[2]
                e2x, e2y, e2z = vb_pt[0] - va[0], vb_pt[1] - va[1], vb_pt[2] - va[2]
                nx = e1y * e2z - e1z * e2y
                ny = e1z * e2x - e1x * e2z
                nz = e1x * e2y - e1y * e2x
                nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
                if nlen < 1e-9:
                    continue
                off = 0.004 / nlen
                ox, oy, oz = nx * off, ny * off, nz * off
                new_base = len(all_verts)
                all_verts.append((va[0] + ox, va[1] + oy, va[2] + oz))
                all_verts.append((vc[0] + ox, vc[1] + oy, vc[2] + oz))
                all_verts.append((vb_pt[0] + ox, vb_pt[1] + oy, vb_pt[2] + oz))
                all_uvs.append(all_uvs[ia])
                all_uvs.append(all_uvs[ic])
                all_uvs.append(all_uvs[ib])
                all_faces.append((new_base, new_base + 1, new_base + 2))
                all_face_mats.append(safe_mat_idx)
            else:
                seen_tris[tri_key] = safe_mat_idx
                all_faces.append((ia, ic, ib))
                all_face_mats.append(safe_mat_idx)

    if not all_verts or not all_faces:
        return None

    mesh = bpy.data.meshes.new(f"Mesh_{safe_filename(model['name'])}")
    mesh.from_pydata(all_verts, [], all_faces)
    for m in bl_mats:
        mesh.materials.append(m)

    if all_face_mats and len(mesh.polygons) == len(all_face_mats):
        mesh.polygons.foreach_set("material_index", all_face_mats)

    uv_layer = mesh.uv_layers.new(name="UVMap")
    uv_data = uv_layer.data
    loops = mesh.loops
    for li in range(len(loops)):
        vi = loops[li].vertex_index
        uv_data[li].uv = all_uvs[vi]

    mesh.update(calc_edges=True)
    return mesh


def extract_bgl_models_and_placements(bgl_path: Path) -> tuple[dict[str, dict], list[dict]]:
    """Extrae todos los bloques RIFF MDLX y registros SceneryObject (0x000B) de un BGL estándar."""
    data = bgl_path.read_bytes()
    if len(data) < 0x38 or struct.unpack_from("<I", data, 0)[0] != 0x19920201:
        return {}, []

    models: dict[str, dict] = {}
    idx = 0
    while True:
        fnd = data.find(b"RIFF", idx)
        if fnd == -1:
            break
        if data[fnd + 8 : fnd + 12] == b"MDLX":
            parsed = parse_mdlx_block(data, fnd)
            if parsed and parsed["guid"]:
                models[parsed["guid"]] = parsed
            rsz = struct.unpack_from("<I", data, fnd + 4)[0]
            idx = fnd + 8 + max(4, rsz)
        else:
            idx = fnd + 4

    placements: list[dict] = []
    hdr_size = struct.unpack_from("<I", data, 4)[0]
    sec_count = struct.unpack_from("<I", data, 0x14)[0]
    pos = hdr_size
    for _ in range(min(sec_count, 64)):
        if pos + 20 > len(data):
            break
        stype, _, sub_cnt, first_off, _ = struct.unpack_from("<5I", data, pos)
        if stype == 0x25:  # SceneryObject section in FSX BGL
            for si in range(sub_cnt):
                so = first_off + si * 16
                if so + 16 > len(data):
                    break
                _, _, foff, sz = struct.unpack_from("<4I", data, so)
                rp = foff
                rend = min(len(data), foff + sz)
                while rp + 4 <= rend:
                    rtype, rsz = struct.unpack_from("<2H", data, rp)
                    if rsz == 0 or rp + rsz > rend:
                        break
                    if rtype == 0x000B and rsz >= 64:
                        rlon, rlat, ralt_mm = struct.unpack_from("<2Ii", data, rp + 4)
                        flags, pitch_raw, bank_raw, hdg_raw = struct.unpack_from("<4H", data, rp + 16)
                        guid = data[rp + 44 : rp + 60].hex()
                        scale = struct.unpack_from("<f", data, rp + 60)[0]
                        lat = decode_bgl_lat(rlat)
                        lon = decode_bgl_lon(rlon)
                        z_m = (ralt_mm / 1000.0) if (flags & 1) else ((ralt_mm / 1000.0) - AIRPORT_ELEV_M)
                        placements.append({
                            "guid": guid,
                            "lat": lat,
                            "lon": lon,
                            "z_m": z_m,
                            "hdg_deg": hdg_raw * 360.0 / 65536.0,
                            "pitch_deg": pitch_raw * 360.0 / 65536.0,
                            "bank_deg": bank_raw * 360.0 / 65536.0,
                            "scale": scale if 0.01 <= scale <= 100.0 else 1.0,
                            "source": bgl_path.name,
                        })
                    rp += rsz
        pos += 20

    return models, placements


def build_satellite_terrain(col: bpy.types.Collection) -> None:
    bounds_path = CONV_DIR / "ortho_bounds.json"
    if bounds_path.exists():
        b = json.loads(bounds_path.read_text(encoding="utf-8"))
        x_w, y_n = latlon_to_xy(b["north_lat"], b["west_lon"])
        x_e, y_s = latlon_to_xy(b["south_lat"], b["east_lon"])
        mat = make_simple_pbr_mat(
            "Mat_SVBC_Ortofoto_Satelital",
            tex_stem="SVBC_ORTHOPHOTO_SAT",
            roughness=0.95,
            specular=0.05,
        )
    else:
        x_w, y_s, x_e, y_n = -3000.0, -3000.0, 3000.0, 3000.0
        mat = make_simple_pbr_mat("Mat_Terreno_Fallback", color=(0.24, 0.30, 0.20, 1.0), roughness=0.95, specular=0.05)

    z = -0.10
    verts = [(x_w, y_s, z), (x_e, y_s, z), (x_e, y_n, z), (x_w, y_n, z)]
    faces = [(0, 1, 2, 3)]
    mesh = bpy.data.meshes.new("Mesh_Terreno_Satelital_SVBC")
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uv_coords = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for i, uv in enumerate(uv_coords):
        uv_layer.data[i].uv = uv
    mesh.update()

    obj = bpy.data.objects.new("SVBC_Terreno_Satelital", mesh)
    col.objects.link(obj)
    print(f"[TERRENO] Plano satelital creado: X=[{x_w:.1f}, {x_e:.1f}] m, Y=[{y_s:.1f}, {y_n:.1f}] m")


def add_oriented_rect(
    bm: bmesh.types.BMesh,
    cx: float,
    cy: float,
    z: float,
    length: float,
    width: float,
    hdg_deg: float,
    mat_idx: int = 0,
) -> None:
    rad = math.radians(hdg_deg)
    # Vector forward (compás: 0° = +Y Norte, 90° = +X Este)
    fx, fy = math.sin(rad), math.cos(rad)
    # Vector right
    rx, ry = math.cos(rad), -math.sin(rad)
    hl, hw = length * 0.5, width * 0.5
    pts = [
        (cx - fx * hl - rx * hw, cy - fy * hl - ry * hw, z),
        (cx - fx * hl + rx * hw, cy - fy * hl + ry * hw, z),
        (cx + fx * hl + rx * hw, cy + fy * hl + ry * hw, z),
        (cx + fx * hl - rx * hw, cy + fy * hl - ry * hw, z),
    ]
    bvs = [bm.verts.new(p) for p in pts]
    f = bm.faces.new(bvs)
    f.material_index = mat_idx


def build_afcad_pavement(col: bpy.types.Collection) -> dict:
    adex_path = RAW_SCENERY / "SVBC_ADEX_DM.bgl"
    data = adex_path.read_bytes()
    _, _, foff, _ = struct.unpack_from("<4I", data, 0xD8)
    _, ap_sz = struct.unpack_from("<HI", data, foff)

    mat_asphalt_rwy = make_simple_pbr_mat(
        "Mat_Pista_Asfalto_SVBC", tex_stem="ASPHALT1", roughness=0.86, specular=0.12, tint=(0.45, 0.45, 0.48)
    )
    mat_asphalt_twy = make_simple_pbr_mat(
        "Mat_Rodaje_Asfalto_SVBC", tex_stem="ASPHALT1", roughness=0.88, specular=0.10, tint=(0.68, 0.68, 0.70)
    )
    mat_concrete_apron = make_simple_pbr_mat(
        "Mat_Plataforma_Concreto_SVBC", tex_stem="CONCRETE", roughness=0.88, specular=0.10, tint=(0.88, 0.88, 0.86)
    )
    mat_white_mark = make_simple_pbr_mat(
        "Mat_Demarcacion_Blanca_Pista", color=(0.92, 0.92, 0.90, 1.0), roughness=0.75, specular=0.10
    )
    mat_yellow_line = make_simple_pbr_mat(
        "Mat_Linea_Amarilla_Rodaje", color=(0.92, 0.72, 0.08, 1.0), roughness=0.70, specular=0.10
    )

    runways = []
    taxi_pts: list[tuple[float, float]] = []
    taxi_paths: list[tuple[int, int, int, float]] = []
    aprons: list[tuple[int, list[tuple[float, float]], list[tuple[int, int, int]]]] = []

    p = foff + 0x44
    ap_end = foff + ap_sz
    while p + 6 <= ap_end:
        sid, ssz = struct.unpack_from("<HI", data, p)
        if ssz < 6 or p + ssz > ap_end:
            break
        if sid == 0x0004:  # Runway
            rnum = data[p + 8]
            rlon, rlat, ralt_mm = struct.unpack_from("<2Ii", data, p + 20)
            length_m, width_m, hdg_deg = struct.unpack_from("<3f", data, p + 32)
            runways.append({
                "rnum": rnum,
                "lat": decode_bgl_lat(rlat),
                "lon": decode_bgl_lon(rlon),
                "length_m": length_m,
                "width_m": width_m,
                "hdg_deg": hdg_deg,
            })
        elif sid == 0x001A:  # TaxiwayPoints
            cnt = struct.unpack_from("<H", data, p + 6)[0]
            for i in range(cnt):
                ep = p + 8 + i * 12
                if ep + 12 <= p + ssz:
                    rlon, rlat = struct.unpack_from("<2I", data, ep + 4)
                    taxi_pts.append(latlon_to_xy(decode_bgl_lat(rlat), decode_bgl_lon(rlon)))
        elif sid == 0x001C:  # TaxiwayPaths
            cnt = struct.unpack_from("<H", data, p + 6)[0]
            for i in range(cnt):
                ep = p + 8 + i * 20
                if ep + 20 <= p + ssz:
                    s_idx, e_idx = struct.unpack_from("<2H", data, ep)
                    e_idx &= 0x0FFF
                    ptype = data[ep + 4] & 0x0F
                    width_m = struct.unpack_from("<f", data, ep + 8)[0]
                    taxi_paths.append((s_idx, e_idx, ptype, width_m))
        elif sid == 0x0030:  # ApronSecond (pre-triangulated!)
            surf = data[p + 6]
            vcnt, tcnt = struct.unpack_from("<2H", data, p + 8)
            verts_xy = []
            vp = p + 12
            for i in range(vcnt):
                rlon, rlat = struct.unpack_from("<2I", data, vp + i * 8)
                verts_xy.append(latlon_to_xy(decode_bgl_lat(rlat), decode_bgl_lon(rlon)))
            tp = vp + vcnt * 8
            tris = []
            for i in range(tcnt):
                i0, i1, i2 = struct.unpack_from("<3H", data, tp + i * 6)
                tris.append((i0, i1, i2))
            aprons.append((surf, verts_xy, tris))
        p += ssz

    # 1. Plataformas / Aprons (Z = -0.050 m con ligero escalonamiento para evitar coplanaridad)
    apron_verts: list[tuple[float, float, float]] = []
    apron_faces: list[tuple[int, int, int]] = []
    apron_mat_ids: list[int] = []
    for ap_idx, (surf, vxy, tris) in enumerate(aprons):
        base = len(apron_verts)
        z_ap = -0.050 + (ap_idx % 25) * 0.0002
        for x, y in vxy:
            apron_verts.append((x, y, z_ap))
        m_id = 0 if surf == 0 else 1  # 0=Concreto, 1=Asfalto
        for i0, i1, i2 in tris:
            if i0 >= len(vxy) or i1 >= len(vxy) or i2 >= len(vxy):
                continue
            x0, y0 = vxy[i0]
            x1, y1 = vxy[i1]
            x2, y2 = vxy[i2]
            cross_z = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
            if cross_z >= 0:
                apron_faces.append((base + i0, base + i1, base + i2))
            else:
                apron_faces.append((base + i0, base + i2, base + i1))
            apron_mat_ids.append(m_id)

    if apron_verts and apron_faces:
        mesh_ap = bpy.data.meshes.new("Mesh_Plataformas_SVBC")
        mesh_ap.from_pydata(apron_verts, [], apron_faces)
        mesh_ap.materials.append(mat_concrete_apron)
        mesh_ap.materials.append(mat_asphalt_twy)
        mesh_ap.polygons.foreach_set("material_index", apron_mat_ids)
        uvl = mesh_ap.uv_layers.new(name="UVMap")
        for li, loop in enumerate(mesh_ap.loops):
            co = mesh_ap.vertices[loop.vertex_index].co
            uvl.data[li].uv = (co.x / 18.0, co.y / 18.0)
        mesh_ap.update()
        obj_ap = bpy.data.objects.new("SVBC_Plataformas_Aprons", mesh_ap)
        col.objects.link(obj_ap)

    # 2. Calles de Rodaje / Taxiways (solo ptype 1=TAXI y 4=PATH; ptype 3=PARKING usa índice de TaxiwayParkings)
    bm_twy = bmesh.new()
    bm_yel = bmesh.new()
    node_radius: dict[int, float] = {}
    twy_segments_built = 0
    for s_idx, e_idx, ptype, width_m in taxi_paths:
        if ptype not in (1, 4):  # Solo Taxi y Path (ambos extremos indexan TaxiwayPoints 0x001A)
            continue
        if not (0 <= s_idx < len(taxi_pts) and 0 <= e_idx < len(taxi_pts)):
            continue
        if not (1.0 <= width_m <= 100.0):
            continue
        x0, y0 = taxi_pts[s_idx]
        x1, y1 = taxi_pts[e_idx]
        dx, dy = x1 - x0, y1 - y0
        seg_len = math.hypot(dx, dy)
        if seg_len < 0.2:
            continue
        nx, ny = -dy / seg_len, dx / seg_len
        hw = width_m * 0.5
        z_seg = -0.035 + (twy_segments_built % 37) * 0.0002
        pts = [
            (x0 - nx * hw, y0 - ny * hw, z_seg),
            (x0 + nx * hw, y0 + ny * hw, z_seg),
            (x1 + nx * hw, y1 + ny * hw, z_seg),
            (x1 - nx * hw, y1 - ny * hw, z_seg),
        ]
        bm_twy.faces.new([bm_twy.verts.new(pt) for pt in pts])
        node_radius[s_idx] = max(node_radius.get(s_idx, 0.0), hw)
        node_radius[e_idx] = max(node_radius.get(e_idx, 0.0), hw)

        # Línea amarilla central en rodajes
        lw = 0.22
        z_yel = -0.022 + (twy_segments_built % 37) * 0.00015
        lpts = [
            (x0 - nx * lw, y0 - ny * lw, z_yel),
            (x0 + nx * lw, y0 + ny * lw, z_yel),
            (x1 + nx * lw, y1 + ny * lw, z_yel),
            (x1 - nx * lw, y1 - ny * lw, z_yel),
        ]
        bm_yel.faces.new([bm_yel.verts.new(pt) for pt in lpts])
        twy_segments_built += 1

    # Discos de unión en nodos para cerrar curvas de rodaje (escalonados debajo de z_seg)
    for disk_idx, (nidx, rad) in enumerate(node_radius.items()):
        cx, cy = taxi_pts[nidx]
        z_disk = -0.043 + (disk_idx % 23) * 0.0002
        ring = []
        for k in range(10):
            ang = 2.0 * math.pi * k / 10.0
            ring.append(bm_twy.verts.new((cx + math.cos(ang) * rad, cy + math.sin(ang) * rad, z_disk)))
        bm_twy.faces.new(ring)

    def _enforce_upward_normals_bm(bm: bmesh.types.BMesh) -> None:
        bm.normal_update()
        for f in bm.faces:
            if f.normal.z < 0.0:
                f.normal_flip()
        bm.normal_update()

    _enforce_upward_normals_bm(bm_twy)
    mesh_twy = bpy.data.meshes.new("Mesh_Calles_Rodaje_SVBC")
    bm_twy.to_mesh(mesh_twy)
    bm_twy.free()
    mesh_twy.materials.append(mat_asphalt_twy)
    uvl_t = mesh_twy.uv_layers.new(name="UVMap")
    for li, loop in enumerate(mesh_twy.loops):
        co = mesh_twy.vertices[loop.vertex_index].co
        uvl_t.data[li].uv = (co.x / 16.0, co.y / 16.0)
    mesh_twy.update()
    col.objects.link(bpy.data.objects.new("SVBC_Calles_de_Rodaje", mesh_twy))

    _enforce_upward_normals_bm(bm_yel)
    mesh_yel = bpy.data.meshes.new("Mesh_Lineas_Amarillas_Rodaje")
    bm_yel.to_mesh(mesh_yel)
    bm_yel.free()
    mesh_yel.materials.append(mat_yellow_line)
    mesh_yel.update()
    col.objects.link(bpy.data.objects.new("SVBC_Lineas_Rodaje", mesh_yel))

    # 3. Pistas 15/33 y 02/20 (Z = 0.0 m) + demarcación blanca (Z = +0.015 m)
    bm_rwy = bmesh.new()
    bm_mrk = bmesh.new()
    for ri, rw in enumerate(runways):
        cx, cy = latlon_to_xy(rw["lat"], rw["lon"])
        L, W, hdg = rw["length_m"], rw["width_m"], rw["hdg_deg"]
        z_rwy = 0.0 + ri * 0.004  # Evita z-fighting en la intersección de pistas
        z_mrk = 0.016 + ri * 0.004
        add_oriented_rect(bm_rwy, cx, cy, z_rwy, L, W, hdg, 0)

        rad = math.radians(hdg)
        fx, fy = math.sin(rad), math.cos(rad)
        rx, ry = math.cos(rad), -math.sin(rad)

        # Franjas laterales de borde de pista
        for side in (-1.0, 1.0):
            ex = cx + rx * side * (W * 0.5 - 0.9)
            ey = cy + ry * side * (W * 0.5 - 0.9)
            add_oriented_rect(bm_mrk, ex, ey, z_mrk, L - 8.0, 0.9, hdg, 0)

        # Barras de umbral ("piano keys") y bloques de punto de mira en ambos extremos
        for end_sign in (-1.0, 1.0):
            # 8 barras de umbral
            thr_dist = L * 0.5 - 24.0
            for bi in range(8):
                lat_off = -W * 0.38 + bi * (W * 0.76 / 7.0)
                if abs(lat_off) < 2.2:
                    continue
                bx = cx + fx * end_sign * thr_dist + rx * lat_off
                by = cy + fy * end_sign * thr_dist + ry * lat_off
                add_oriented_rect(bm_mrk, bx, by, z_mrk, 30.0, 1.7, hdg, 0)

            # Bloques de aiming point a 300 m del umbral
            aim_dist = L * 0.5 - 300.0
            for side in (-1.0, 1.0):
                ax = cx + fx * end_sign * aim_dist + rx * side * 9.5
                ay = cy + fy * end_sign * aim_dist + ry * side * 9.5
                add_oriented_rect(bm_mrk, ax, ay, z_mrk, 45.0, 5.5, hdg, 0)

        # Eje central discontinuo
        d = -L * 0.5 + 95.0
        while d < L * 0.5 - 95.0:
            add_oriented_rect(bm_mrk, cx + fx * d, cy + fy * d, z_mrk, 32.0, 0.9, hdg, 0)
            d += 58.0

    mesh_rwy = bpy.data.meshes.new("Mesh_Pistas_SVBC")
    bm_rwy.to_mesh(mesh_rwy)
    bm_rwy.free()
    mesh_rwy.materials.append(mat_asphalt_rwy)
    uvl_r = mesh_rwy.uv_layers.new(name="UVMap")
    for li, loop in enumerate(mesh_rwy.loops):
        co = mesh_rwy.vertices[loop.vertex_index].co
        uvl_r.data[li].uv = (co.x / 20.0, co.y / 20.0)
    mesh_rwy.update()
    col.objects.link(bpy.data.objects.new("SVBC_Pistas_15_33_y_02_20", mesh_rwy))

    mesh_mrk = bpy.data.meshes.new("Mesh_Demarcacion_Pistas_SVBC")
    bm_mrk.to_mesh(mesh_mrk)
    bm_mrk.free()
    mesh_mrk.materials.append(mat_white_mark)
    mesh_mrk.update()
    col.objects.link(bpy.data.objects.new("SVBC_Demarcacion_Pistas", mesh_mrk))

    print(f"[AFCAD] Pistas={len(runways)}, Plataformas={len(aprons)}, Segmentos rodaje={twy_segments_built}")
    return {
        "runways": runways,
        "apron_count": len(aprons),
        "taxiway_segments": twy_segments_built,
    }


def export_mesh_glb(name: str, mesh: bpy.types.Mesh, out_dir: Path) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    glb_path = out_dir / f"{safe_filename(name)}.glb"
    tmp_obj = bpy.data.objects.new(f"TMP_EXP_{safe_filename(name)}", mesh)
    bpy.context.scene.collection.objects.link(tmp_obj)
    bpy.ops.object.select_all(action="DESELECT")
    tmp_obj.select_set(True)
    bpy.context.view_layer.objects.active = tmp_obj
    bpy.ops.export_scene.gltf(
        filepath=str(glb_path.resolve()),
        export_format="GLB",
        use_selection=True,
        export_materials="EXPORT",
        export_texcoords=True,
        export_normals=True,
    )
    bpy.data.objects.remove(tmp_obj, do_unlink=True)
    return str(glb_path)


def setup_world_and_sun(scene: bpy.types.Scene, ref_col: bpy.types.Collection) -> None:
    world = bpy.data.worlds.new("SVBC_Daylight_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_disc = False
    sky.sun_elevation = math.radians(42.0)
    sky.sun_rotation = math.radians(135.0)
    sky.air_density = 1.0
    sky.dust_density = 1.0
    sky.location = (-400, 100)

    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.25
    bg.location = (-120, 100)

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (120, 100)
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Sol direccional compatible con Cycles y EEVEE
    sun_data = bpy.data.lights.new("Sol_SVBC_Barcelona", type="SUN")
    sun_data.energy = 3.8
    sun_data.angle = math.radians(0.6)
    sun_data.color = (1.0, 0.97, 0.92)
    sun_obj = bpy.data.objects.new("Sol_SVBC_Barcelona", sun_data)
    sun_obj.location = (0.0, 0.0, 400.0)
    sun_obj.rotation_euler = (math.radians(48.0), math.radians(12.0), math.radians(-45.0))
    ref_col.objects.link(sun_obj)

    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "Medium Contrast"
    scene.view_settings.exposure = 0.0


def obj_world_bounds(obj: bpy.types.Object) -> tuple[list[float], list[float]]:
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    mn = [round(min(p[i] for p in pts), 2) for i in range(3)]
    mx = [round(max(p[i] for p in pts), 2) for i in range(3)]
    return mn, mx


def add_camera(
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.clip_start = 0.5
    cd.clip_end = 15000.0
    co = bpy.data.objects.new(name, cd)
    co.location = loc
    direction = Vector(target) - Vector(loc)
    co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(co)
    return co


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    # Crear colecciones organizadas
    cols: dict[str, bpy.types.Collection] = {}
    for cname in ALL_COLLECTIONS:
        c = bpy.data.collections.new(cname)
        scene.collection.children.link(c)
        cols[cname] = c

    setup_world_and_sun(scene, cols["00_Camaras_y_Referencia"])

    # Empty de origen IUAC / Terminal_2
    empty = bpy.data.objects.new("ORIGEN_IUAC_TERMINAL2", None)
    empty.empty_display_type = "ARROWS"
    empty.empty_display_size = 15.0
    empty.location = (0.0, 0.0, 0.0)
    empty["origin_lat"] = ORIGIN_LAT
    empty["origin_lon"] = ORIGIN_LON
    empty["airport_icao"] = "SVBC"
    cols["00_Camaras_y_Referencia"].objects.link(empty)

    # 1. Terreno satelital georreferenciado
    build_satellite_terrain(cols["01_Terreno_Satelital_SVBC"])

    # 2. Pistas, calles de rodaje y plataformas AFCAD
    afcad_info = build_afcad_pavement(cols["02_Pistas_Calles_Plataformas"])

    # 3. Extraer modelos MDLX y colocaciones desde SVBC_ADEX_DM_OBJ.bgl y Flag_ven*.BGL
    bgl_sources = [
        RAW_SCENERY / "SVBC_ADEX_DM_OBJ.bgl",
        RAW_SCENERY / "Flag_ven.BGL",
        RAW_SCENERY / "Flag_ven2.BGL",
        RAW_SCENERY / "Flag_ven3.BGL",
    ]
    all_models: dict[str, dict] = {}
    all_placements: list[dict] = []
    for bp in bgl_sources:
        if not bp.exists():
            continue
        m_dict, pl_list = extract_bgl_models_and_placements(bp)
        for g, md in m_dict.items():
            if g not in all_models:
                all_models[g] = md
        all_placements.extend(pl_list)

    print(f"[MDLX] Modelos únicos decodificados: {len(all_models)} | Colocaciones totales leídas: {len(all_placements)}")

    # Construir mallas maestras Blender + exportar .GLB individuales
    mesh_by_guid: dict[str, tuple[str, bpy.types.Mesh]] = {}
    exported_glbs: list[str] = []
    model_stats: dict[str, dict] = {}

    for guid, mdata in all_models.items():
        nm = mdata["name"]
        mesh = build_blender_mesh_from_mdlx(mdata)
        if mesh is None:
            print(f"  [WARN] Modelo vacío omitido: {nm}")
            continue
        mesh_by_guid[guid] = (nm, mesh)
        glb_name = "Terminal_2_IUAC" if nm == "Terminal_2" else ("HANAGARES_2_Avior" if nm == "HANAGARES_2" else nm)
        glb_path = export_mesh_glb(glb_name, mesh, GLB_DIR)
        exported_glbs.append(glb_path)
        model_stats[nm] = {
            "verts": len(mesh.vertices),
            "polys": len(mesh.polygons),
            "materials": len(mesh.materials),
            "glb": glb_path,
        }
        print(f"  [OK] {nm:26s}: {len(mesh.vertices):6d} verts, {len(mesh.polygons):6d} tris, {len(mesh.materials):2d} mats -> {Path(glb_path).name}")

    # Instanciar todas las colocaciones en sus colecciones con mesh compartido
    instance_counter: dict[str, int] = {}
    key_objects: dict[str, bpy.types.Object] = {}
    placed_custom_count = 0

    for pl in all_placements:
        guid = pl["guid"]
        if guid not in mesh_by_guid:
            continue
        nm, mesh = mesh_by_guid[guid]
        idx = instance_counter.get(nm, 0)
        instance_counter[nm] = idx + 1
        obj_name = safe_filename(nm) if idx == 0 else f"{safe_filename(nm)}_{idx:02d}"
        obj = bpy.data.objects.new(obj_name, mesh)
        x_m, y_m = latlon_to_xy(pl["lat"], pl["lon"])
        obj.location = (x_m, y_m, pl["z_m"])
        obj.rotation_euler = (0.0, 0.0, -math.radians(pl["hdg_deg"]))
        sc = pl["scale"]
        obj.scale = (sc, sc, sc)

        cname = COLLECTION_MAP.get(nm, "07_Vegetacion_y_Detalles")
        cols[cname].objects.link(obj)
        placed_custom_count += 1
        if idx == 0 and nm in ("Terminal_2", "SVBC_Terminal", "HANAGARES_1", "HANAGARES_2", "B_Aerea1", "B_Aerea2", "aduanaseniat", "ESDG"):
            key_objects[nm] = obj

    # Actualizar matriz mundial para calcular bounding boxes reales
    bpy.context.view_layer.update()

    key_bounds: dict[str, dict] = {}
    for nm, obj in key_objects.items():
        mn, mx = obj_world_bounds(obj)
        ctr = [round((mn[i] + mx[i]) * 0.5, 2) for i in range(3)]
        dims = [round(mx[i] - mn[i], 2) for i in range(3)]
        key_bounds[nm] = {"min": mn, "max": mx, "center": ctr, "dims": dims, "location": [round(v, 2) for v in obj.location]}
        print(f"  [BBOX] {nm:15s}: center={ctr} dims={dims}")

    # Cámaras preconfiguradas basadas en las posiciones reales de los complejos
    cam_col = cols["00_Camaras_y_Referencia"]
    cam_aerea = add_camera("Cam_Aerea_General", (750.0, -1100.0, 780.0), (-220.0, -120.0, 0.0), 32.0, cam_col)
    scene.camera = cam_aerea

    if "SVBC_Terminal" in key_bounds:
        c = key_bounds["SVBC_Terminal"]["center"]
        add_camera("Cam_Terminal_Internacional", (c[0] - 180.0, c[1] - 165.0, 72.0), (c[0], c[1], 8.0), 38.0, cam_col)
    if "Terminal_2" in key_bounds:
        c = key_bounds["Terminal_2"]["center"]
        add_camera("Cam_Terminal2_IUAC", (c[0] - 145.0, c[1] - 125.0, 62.0), (c[0] + 25.0, c[1] - 40.0, 8.0), 38.0, cam_col)
    if "B_Aerea1" in key_bounds:
        c = key_bounds["B_Aerea1"]["center"]
        add_camera("Cam_Base_Aerea", (c[0] + 220.0, c[1] - 240.0, 95.0), (c[0] + 20.0, c[1] + 20.0, 8.0), 36.0, cam_col)

    # Guardar primero para que make_paths_relative() resuelva correctamente respecto al .blend
    OUT_BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND.resolve()))
    try:
        bpy.ops.file.make_paths_relative()
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT_BLEND.resolve()))
    except Exception:
        pass

    total_verts = sum(len(o.data.vertices) for o in bpy.data.objects if o.type == "MESH")
    total_polys = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH")

    summary = {
        "blend_file": str(OUT_BLEND),
        "blend_size_bytes": OUT_BLEND.stat().st_size,
        "origin": {"name": "Terminal_2 (IUAC / RAO / Torre)", "lat": ORIGIN_LAT, "lon": ORIGIN_LON, "elev_m": AIRPORT_ELEV_M},
        "unique_mdlx_models": len(mesh_by_guid),
        "placed_custom_instances": placed_custom_count,
        "total_mesh_objects": sum(1 for o in bpy.data.objects if o.type == "MESH"),
        "total_vertices_instanced": total_verts,
        "total_polygons_instanced": total_polys,
        "exported_glb_count": len(exported_glbs),
        "missing_textures_count": len(MISSING_TEXTURES),
        "missing_textures": sorted(MISSING_TEXTURES),
        "afcad": afcad_info,
        "key_buildings_bounds_m": key_bounds,
        "models": model_stats,
    }
    OUT_SUMMARY.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[LISTO] Escena guardada en: {OUT_BLEND} ({OUT_BLEND.stat().st_size / (1024*1024):.2f} MB)")
    print(f"[LISTO] Modelos .GLB exportados: {len(exported_glbs)} | Texturas faltantes: {len(MISSING_TEXTURES)}")
    if MISSING_TEXTURES:
        print("  Faltantes:", sorted(MISSING_TEXTURES))


if __name__ == "__main__":
    main()
