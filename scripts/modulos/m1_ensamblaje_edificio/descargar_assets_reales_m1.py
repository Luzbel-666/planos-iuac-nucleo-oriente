"""
scripts/modulos/m1_ensamblaje_edificio/descargar_assets_reales_m1.py

Descarga y normaliza modelos 3D reales gratuitos de BlenderKit y Poly Haven (CC0)
para reemplazar geometría cúbica/procedural en M1 (Planta Alta y Piso 2),
convirtiendo activos a Blender 3.6.23 LTS estricto (Principled BSDF + sRGB/Non-Color
+ texturas empaquetadas) dentro de `escenas/assets/models/m1_ensamblaje/`.

Uso:
  blender -b --factory-startup --python scripts/modulos/m1_ensamblaje_edificio/descargar_assets_reales_m1.py -- --previews
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

SCRIPTS_M1_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_M1_DIR.parent))
from _common import PROJECT_ROOT, check_blender_36  # noqa: E402

CATALOG_PATH = SCRIPTS_M1_DIR / "assets_reales_catalog.json"
OUT_MODELS_DIR = PROJECT_ROOT / "escenas/assets/models/m1_ensamblaje"
MANIFEST_PATH = OUT_MODELS_DIR / "manifest_assets_reales_m1.json"
RAW_CACHE_DIR = Path("/tmp/m1_raw_assets")
PREVIEW_DIR_DEFAULT = Path("/tmp/m1_asset_previews")

UA_HEADER = {"User-Agent": "Blender/3.6.23 (Planos-IUAC-M1)"}
SCENE_UUID = "11111111-1111-4111-8111-111111111111"

EXCLUDE_KEYWORDS = (
    "shadow_catcher",
    "shadowcatcher",
    "backdrop",
    "studio_floor",
    "cyclone",
    "floor_plane",
    "camera",
    "light",
)


def _http_json(url: str, timeout: int = 20) -> dict[str, Any]:
    req = urllib.request.Request(url, headers=UA_HEADER)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_file(url: str, dest: Path, timeout: int = 60) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 256:
        return dest
    req = urllib.request.Request(url, headers=UA_HEADER)
    with urllib.request.urlopen(req, timeout=timeout) as resp, dest.open("wb") as fh:
        shutil.copyfileobj(resp, fh)
    return dest


def _parse_version_tuple(ver_str: Any) -> tuple[int, int]:
    if not ver_str:
        return (0, 0)
    parts = []
    for tok in str(ver_str).split(".")[:2]:
        digits = "".join(c for c in tok if c.isdigit())
        parts.append(int(digits) if digits else 0)
    while len(parts) < 2:
        parts.append(0)
    return (parts[0], parts[1])


def _fetch_blenderkit_candidate(asset_id: str, cache_dir: Path) -> list[dict[str, Any]]:
    """Devuelve lista ordenada de intentos (gltf / blend) descargables para `asset_id`."""
    q_url = f"https://www.blenderkit.com/api/v1/search/?query={urllib.parse.quote('asset_base_id:' + asset_id)}"
    data = _http_json(q_url)
    results = data.get("results", [])
    if not results:
        raise RuntimeError(f"BlenderKit sin resultados para asset_base_id={asset_id}")
    res = results[0]
    ver = _parse_version_tuple(res.get("sourceAppVersion"))
    fdict = {f.get("fileType"): f for f in res.get("files", [])}

    # Para Blender >= 4.0 usamos glTF primero para evitar incompatibilidad de malla/BSDF en 3.6
    if ver >= (4, 0):
        order = ("gltf", "resolution_1K", "blend")
    else:
        order = ("resolution_1K", "resolution_2K", "blend", "gltf")

    candidates: list[dict[str, Any]] = []
    for ftype in order:
        finfo = fdict.get(ftype)
        if not finfo or not finfo.get("downloadUrl"):
            continue
        dl_url = finfo["downloadUrl"]
        sep = "&" if "?" in dl_url else "?"
        dl_meta = _http_json(f"{dl_url}{sep}scene_uuid={SCENE_UUID}")
        fpath = dl_meta.get("filePath")
        if not fpath:
            continue
        ext = ".glb" if ftype == "gltf" else ".blend"
        local_raw = cache_dir / f"bk_{asset_id}_{ftype}{ext}"
        candidates.append(
            {
                "kind": "glb" if ftype == "gltf" else "blend",
                "file_type": ftype,
                "url": fpath,
                "local_path": local_raw,
                "asset_name": res.get("name", asset_id),
                "source_app_version": res.get("sourceAppVersion"),
                "author": (res.get("author") or {}).get("fullName", ""),
            }
        )
    return candidates


import io
import os
import struct
import subprocess


def _convert_webp_bytes_to_png(raw_bytes: bytes, max_dim: int = 1024) -> bytes:
    try:
        from PIL import Image  # type: ignore

        im = Image.open(io.BytesIO(raw_bytes))
        if max(im.size) > max_dim:
            im.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        im.save(out, format="PNG")
        return out.getvalue()
    except ImportError:
        py_sys = shutil.which("python3") or "/usr/bin/python3"
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        code = (
            "import sys, io; from PIL import Image; "
            "im=Image.open(io.BytesIO(sys.stdin.buffer.read())); "
            f"im.thumbnail(({max_dim}, {max_dim}), Image.Resampling.LANCZOS) if max(im.size)>{max_dim} else None; "
            "b=io.BytesIO(); im.save(b, format='PNG'); sys.stdout.buffer.write(b.getvalue())"
        )
        proc = subprocess.run(
            [py_sys, "-c", code],
            input=raw_bytes,
            env=clean_env,
            capture_output=True,
            check=True,
        )
        return proc.stdout


def _patch_glb_webp_to_png(glb_path: Path) -> Path:
    """Convierte imagenes WebP embebidas (EXT_texture_webp) en GLB a PNG para Blender 3.6."""
    data = glb_path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        return glb_path
    _magic, version, _total_len = struct.unpack("<III", data[:12])
    if version != 2:
        return glb_path

    offset = 12
    json_bytes = b""
    bin_bytes = b""
    while offset + 8 <= len(data):
        clen, ctype = struct.unpack("<II", data[offset : offset + 8])
        cdata = data[offset + 8 : offset + 8 + clen]
        if ctype == 0x4E4F534A:
            json_bytes = cdata
        elif ctype == 0x004E4942:
            bin_bytes = cdata
        offset += 8 + clen

    gltf = json.loads(json_bytes.decode("utf-8"))
    if "EXT_texture_webp" not in (gltf.get("extensionsUsed") or []) and not any(
        (img.get("mimeType") == "image/webp" or "EXT_texture_webp" in str(img))
        for img in gltf.get("images", [])
    ):
        return glb_path

    # Quitar EXT_texture_webp de texturas moviendo source desde extensions
    for tex in gltf.get("textures", []):
        ext = tex.get("extensions", {})
        if "EXT_texture_webp" in ext:
            wp = ext.pop("EXT_texture_webp")
            if isinstance(wp, dict) and "source" in wp and "source" not in tex:
                tex["source"] = wp["source"]
            if not ext:
                tex.pop("extensions", None)

    for key in ("extensionsUsed", "extensionsRequired"):
        if key in gltf and "EXT_texture_webp" in gltf[key]:
            gltf[key] = [e for e in gltf[key] if e != "EXT_texture_webp"]
            if not gltf[key]:
                del gltf[key]

    # Mapear bufferViews originales y reemplazar WebPs en el buffer binario
    bviews = gltf.get("bufferViews", [])
    bv_chunks: list[bytes] = []
    for bv in bviews:
        boff = bv.get("byteOffset", 0)
        blen = bv.get("byteLength", 0)
        bv_chunks.append(bin_bytes[boff : boff + blen])

    for img in gltf.get("images", []):
        ext = img.get("extensions", {})
        if "EXT_texture_webp" in ext:
            ext.pop("EXT_texture_webp", None)
            if not ext:
                img.pop("extensions", None)
        bv_idx = img.get("bufferView")
        if bv_idx is not None and 0 <= bv_idx < len(bv_chunks):
            raw_im = bv_chunks[bv_idx]
            is_webp = (img.get("mimeType") == "image/webp") or (raw_im[:4] == b"RIFF" and raw_im[8:12] == b"WEBP")
            if is_webp:
                bv_chunks[bv_idx] = _convert_webp_bytes_to_png(raw_im)
                img["mimeType"] = "image/png"

    # Reconstruir buffer binario alineado a 4 bytes
    new_bin = bytearray()
    for idx_bv, bv in enumerate(bviews):
        while len(new_bin) % 4 != 0:
            new_bin.append(0)
        chunk = bv_chunks[idx_bv]
        bv["byteOffset"] = len(new_bin)
        bv["byteLength"] = len(chunk)
        new_bin.extend(chunk)
    while len(new_bin) % 4 != 0:
        new_bin.append(0)

    if gltf.get("buffers"):
        gltf["buffers"][0]["byteLength"] = len(new_bin)

    new_json = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(new_json) % 4 != 0:
        new_json += b" "

    total_len = 12 + 8 + len(new_json) + 8 + len(new_bin)
    patched_path = glb_path.with_name(glb_path.stem + "_patched36.glb")
    with patched_path.open("wb") as fh:
        fh.write(struct.pack("<III", 0x46546C67, 2, total_len))
        fh.write(struct.pack("<II", len(new_json), 0x4E4F534A))
        fh.write(new_json)
        fh.write(struct.pack("<II", len(new_bin), 0x004E4942))
        fh.write(new_bin)
    return patched_path


def _fetch_polyhaven_candidate(asset_id: str, cache_dir: Path) -> list[dict[str, Any]]:
    data = _http_json(f"https://api.polyhaven.com/files/{urllib.parse.quote(asset_id)}")
    candidates: list[dict[str, Any]] = []
    for res_key in ("1k", "2k"):
        b_entry = ((data.get("blend") or {}).get(res_key) or {}).get("blend")
        if b_entry and b_entry.get("url"):
            sub_dir = cache_dir / f"ph_{asset_id}_{res_key}"
            blend_local = sub_dir / Path(urllib.parse.urlparse(b_entry["url"]).path).name
            includes = []
            for rel_p, inc_meta in (b_entry.get("include") or {}).items():
                if inc_meta.get("url"):
                    includes.append((inc_meta["url"], sub_dir / rel_p))
            candidates.append(
                {
                    "kind": "blend",
                    "file_type": f"polyhaven_blend_{res_key}",
                    "url": b_entry["url"],
                    "local_path": blend_local,
                    "includes": includes,
                    "asset_name": asset_id,
                    "source_app_version": "PolyHaven CC0",
                    "author": "Poly Haven (CC0)",
                }
            )
        g_entry = ((data.get("gltf") or {}).get(res_key) or {}).get("gltf")
        if g_entry and g_entry.get("url"):
            sub_dir = cache_dir / f"ph_{asset_id}_gltf_{res_key}"
            gltf_local = sub_dir / Path(urllib.parse.urlparse(g_entry["url"]).path).name
            includes = []
            for rel_p, inc_meta in (g_entry.get("include") or {}).items():
                if inc_meta.get("url"):
                    includes.append((inc_meta["url"], sub_dir / rel_p))
            candidates.append(
                {
                    "kind": "gltf",
                    "file_type": f"polyhaven_gltf_{res_key}",
                    "url": g_entry["url"],
                    "local_path": gltf_local,
                    "includes": includes,
                    "asset_name": asset_id,
                    "source_app_version": "PolyHaven CC0",
                    "author": "Poly Haven (CC0)",
                }
            )
    return candidates


def _clear_scene_empty() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _import_candidate(cand: dict[str, Any]) -> list[bpy.types.Object]:
    _clear_scene_empty()
    local_path = _download_file(cand["url"], cand["local_path"])
    for inc_url, inc_dest in cand.get("includes", []):
        _download_file(inc_url, inc_dest)

    before_objs = set(bpy.data.objects)
    if cand["kind"] in ("glb", "gltf"):
        import_path = _patch_glb_webp_to_png(local_path) if local_path.suffix.lower() == ".glb" else local_path
        bpy.ops.import_scene.gltf(filepath=str(import_path))
        new_objs = [o for o in bpy.data.objects if o not in before_objs]
    else:
        with bpy.data.libraries.load(str(local_path), link=False) as (df, dt):
            dt.objects = list(df.objects)
        main_col = bpy.context.scene.collection
        new_objs = []
        for o in dt.objects:
            if o is not None:
                if o.name not in main_col.objects:
                    main_col.objects.link(o)
                new_objs.append(o)

    return new_objs


def _world_bbox_objs(objs: list[bpy.types.Object]) -> tuple[float, float, float, float, float, float] | None:
    xs, ys, zs = [], [], []
    for o in objs:
        if o.type != "MESH" or o.data is None or len(o.data.vertices) == 0:
            continue
        mw = o.matrix_world
        for v in o.data.vertices:
            w = mw @ v.co
            xs.append(w.x)
            ys.append(w.y)
            zs.append(w.z)
    if not xs:
        return None
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


def _obj_world_dims(o: bpy.types.Object) -> tuple[float, float, float]:
    bb = _world_bbox_objs([o])
    if bb is None:
        return (0.0, 0.0, 0.0)
    return (bb[1] - bb[0], bb[3] - bb[2], bb[5] - bb[4])


def _is_studio_helper(o: bpy.types.Object, all_meshes: list[bpy.types.Object]) -> bool:
    lname = o.name.lower()
    if any(k in lname for k in EXCLUDE_KEYWORDS):
        return True
    if getattr(o, "is_shadow_catcher", False):
        return True
    if len(all_meshes) > 1 and o.type == "MESH" and o.data is not None:
        nverts = len(o.data.vertices)
        dx, dy, dz = _obj_world_dims(o)
        if nverts <= 8 and dz < 0.004 and max(dx, dy) > 1.5:
            return True
    return False


def _enforce_pbr_36(mat: bpy.types.Material) -> None:
    if mat is None:
        return
    if not mat.use_nodes or mat.node_tree is None:
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        return

    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if out is None:
        out = nt.nodes.new("ShaderNodeOutputMaterial")
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Limpiar TEX_IMAGE rotos sin imagen
    for n in list(nt.nodes):
        if n.type == "TEX_IMAGE" and n.image is None:
            nt.nodes.remove(n)

    # Clasificar espacio de color segun destino en el arbol de nodos (hasta 5 saltos)
    def _trace_targets(start_node: bpy.types.Node) -> tuple[bool, bool]:
        non_color = False
        srgb = False
        visited = set()
        queue = [start_node]
        depth = {start_node: 0}
        while queue:
            cur = queue.pop(0)
            if cur in visited or depth[cur] > 5:
                continue
            visited.add(cur)
            for out_sock in cur.outputs:
                for lk in out_sock.links:
                    to_n = lk.to_node
                    to_name = lk.to_socket.name.lower()
                    if to_n.type in ("NORMAL_MAP", "BUMP", "DISPLACEMENT", "SEPRGB", "SEPARATE_COLOR"):
                        non_color = True
                    elif to_n.type == "BSDF_PRINCIPLED":
                        if any(k in to_name for k in ("roughness", "metallic", "normal", "height", "specular", "alpha", "coat", "transmission", "ior", "subsurface")):
                            non_color = True
                        elif "color" in to_name or "emission" in to_name:
                            srgb = True
                    else:
                        if to_n not in visited:
                            depth[to_n] = depth[cur] + 1
                            queue.append(to_n)
        return non_color, srgb

    for n in nt.nodes:
        if n.type != "TEX_IMAGE" or n.image is None:
            continue
        is_nc, is_srgb = _trace_targets(n)
        if n.image.colorspace_settings:
            if is_nc:
                n.image.colorspace_settings.name = "Non-Color"
            elif is_srgb:
                n.image.colorspace_settings.name = "sRGB"

    # Asegurar que Alpha sea opaco salvo textura alfa conectada
    alpha_sock = bsdf.inputs.get("Alpha")
    if alpha_sock is not None and not alpha_sock.is_linked and alpha_sock.default_value < 0.05:
        alpha_sock.default_value = 1.0


def _normalize_and_save(
    slug: str,
    spec: dict[str, Any],
    cand: dict[str, Any],
    imported_objs: list[bpy.types.Object],
) -> dict[str, Any]:
    scene = bpy.context.scene
    bpy.context.view_layer.update()

    # Convertir curvas/superficies/texto en mallas antes de filtrar (conserva asas, correas y cables)
    for o in list(imported_objs):
        if o.name in bpy.data.objects and o.type in ("CURVE", "SURFACE", "META", "FONT"):
            try:
                bpy.ops.object.select_all(action="DESELECT")
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                bpy.ops.object.convert(target="MESH")
            except Exception:
                pass

    all_meshes = [o for o in imported_objs if o.name in bpy.data.objects and o.type == "MESH" and o.data is not None and len(o.data.vertices) > 0]
    keep_meshes = [o for o in all_meshes if not _is_studio_helper(o, all_meshes)]
    keep_indices = spec.get("keep_mesh_indices")
    if isinstance(keep_indices, list) and keep_indices:
        all_sorted = sorted(keep_meshes, key=lambda obj: obj.name)
        picked = [all_sorted[i] for i in keep_indices if 0 <= i < len(all_sorted)]
        if picked:
            keep_meshes = picked
    if not keep_meshes:
        keep_meshes = all_meshes
    if not keep_meshes:
        raise RuntimeError(f"El activo {slug} no contiene mallas validas")

    # Eliminar objetos no usados (luces, camaras, empties, ayudantes) preservando matrix_world primero
    saved_mw = {o: o.matrix_world.copy() for o in keep_meshes}
    for o in list(bpy.data.objects):
        if o not in keep_meshes:
            bpy.data.objects.remove(o, do_unlink=True)

    for o in keep_meshes:
        o.parent = None
        o.matrix_world = saved_mw[o]
        if o.data.users > 1:
            o.data = o.data.copy()

    bpy.context.view_layer.update()

    # Aplicar modificadores de forma segura (capando Subsurf antes)
    for o in keep_meshes:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        for mod in list(o.modifiers):
            try:
                if mod.type == "SUBSURF" and mod.levels > 1:
                    mod.levels = 1
                    mod.render_levels = min(mod.render_levels, 1)
                bpy.ops.object.modifier_apply(modifier=mod.name)
            except Exception:
                try:
                    o.modifiers.remove(mod)
                except Exception:
                    pass

    # Decimacion si excede presupuesto de caras
    max_faces = int(spec.get("max_faces", 25000))
    total_faces = sum(len(o.data.polygons) for o in keep_meshes if o.type == "MESH")
    if total_faces > max_faces and total_faces > 0:
        ratio = max(0.08, min(0.95, float(max_faces) / float(total_faces)))
        for o in keep_meshes:
            if len(o.data.polygons) > 600:
                bpy.ops.object.select_all(action="DESELECT")
                o.select_set(True)
                bpy.context.view_layer.objects.active = o
                dec = o.modifiers.new(name="_M1Dec", type="DECIMATE")
                dec.ratio = ratio
                try:
                    bpy.ops.object.modifier_apply(modifier=dec.name)
                except Exception:
                    try:
                        o.modifiers.remove(dec)
                    except Exception:
                        pass

    # Rotacion opcional de catalogo antes de centrar
    rot_deg = spec.get("rot_deg", [0.0, 0.0, 0.0])
    rot_mat = Euler(tuple(math.radians(float(a)) for a in rot_deg), "XYZ").to_matrix().to_4x4()

    # Hornear matrix_world + rot_mat directamente en vertices locales
    for o in keep_meshes:
        mw = rot_mat @ o.matrix_world
        me = o.data
        for v in me.vertices:
            v.co = mw @ v.co
        if mw.to_3x3().determinant() < 0.0 and len(me.polygons) > 0:
            bm = bmesh.new()
            bm.from_mesh(me)
            bmesh.ops.reverse_faces(bm, faces=bm.faces)
            bm.normal_update()
            bm.to_mesh(me)
            bm.free()
        me.update()
        o.location = (0.0, 0.0, 0.0)
        o.rotation_euler = (0.0, 0.0, 0.0)
        o.scale = (1.0, 1.0, 1.0)

    bpy.context.view_layer.update()
    bb = _world_bbox_objs(keep_meshes)
    if bb is None:
        raise RuntimeError(f"Bbox vacia tras hornear en {slug}")
    cx = 0.5 * (bb[0] + bb[1])
    cy = 0.5 * (bb[2] + bb[3])
    min_z = bb[4]
    shift = Vector((-cx, -cy, -min_z))
    for o in keep_meshes:
        me = o.data
        for v in me.vertices:
            v.co = v.co + shift
        me.update()

    # Coleccion limpia M1_BK_<slug> y nombres limpios sin sufijos colisionantes
    col_name = f"M1_BK_{slug}"
    col = bpy.data.collections.new(col_name)
    scene.collection.children.link(col)

    for idx, o in enumerate(keep_meshes, start=1):
        new_obj_name = f"M1BK_{slug}_{idx:02d}"
        o.name = new_obj_name
        o.data.name = f"{new_obj_name}_m"
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)

    # Normalizar materiales PBR 3.6
    mat_names = []
    for o in keep_meshes:
        for slot in o.material_slots:
            if slot.material is not None:
                _enforce_pbr_36(slot.material)
                if slot.material.name not in mat_names:
                    mat_names.append(slot.material.name)

    # Purgar huérfanos y empaquetar imágenes
    for c in list(bpy.data.collections):
        if c != col and len(c.objects) == 0 and len(c.children) == 0:
            bpy.data.collections.remove(c)

    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
    for img in list(bpy.data.images):
        if img.source == "FILE" and img.packed_file is None:
            p = Path(bpy.path.abspath(img.filepath))
            if not p.exists():
                bpy.data.images.remove(img)
    bpy.ops.file.pack_all()
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    OUT_MODELS_DIR.mkdir(parents=True, exist_ok=True)
    out_blend = OUT_MODELS_DIR / f"{slug}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)

    final_bb = _world_bbox_objs(keep_meshes)
    final_faces = sum(len(o.data.polygons) for o in keep_meshes)
    packed_imgs = sum(1 for i in bpy.data.images if i.source == "FILE" and i.packed_file is not None)
    sha = hashlib.sha256(out_blend.read_bytes()).hexdigest()

    return {
        "slug": slug,
        "source": spec["source"],
        "asset_id": cand["used_asset_id"],
        "asset_name": cand["asset_name"],
        "file_type": cand["file_type"],
        "source_app_version": cand.get("source_app_version"),
        "author": cand.get("author", ""),
        "collection": col_name,
        "mesh_objects": len(keep_meshes),
        "faces": final_faces,
        "dims_xyz": [
            round(final_bb[1] - final_bb[0], 4),
            round(final_bb[3] - final_bb[2], 4),
            round(final_bb[5] - final_bb[4], 4),
        ],
        "bbox": [round(v, 4) for v in final_bb],
        "materials": mat_names,
        "images_packed": packed_imgs,
        "blend_file": str(out_blend.relative_to(PROJECT_ROOT)),
        "bytes": out_blend.stat().st_size,
        "sha256": sha,
        "usage": spec.get("usage", ""),
    }


def _render_asset_preview(blend_path: Path, png_path: Path) -> None:
    bpy.ops.wm.open_mainfile(filepath=str(blend_path))
    scene = bpy.context.scene
    meshes = [o for o in scene.objects if o.type == "MESH"]
    bb = _world_bbox_objs(meshes)
    if bb is None:
        return
    dx = max(bb[1] - bb[0], 0.05)
    dy = max(bb[3] - bb[2], 0.05)
    dz = max(bb[5] - bb[4], 0.05)
    radius = max(dx, dy, dz) * 0.65
    center = Vector((0.5 * (bb[0] + bb[1]), 0.5 * (bb[2] + bb[3]), 0.5 * (bb[4] + bb[5])))

    # Fondo gris neutro para distinguir colores y silueta
    w = bpy.data.worlds.new("_PreviewWorld")
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.38, 0.40, 0.42, 1.0)
        bg.inputs[1].default_value = 1.2
    scene.world = w

    sun_d = bpy.data.lights.new("_KeySun", type="SUN")
    sun_d.energy = 2.8
    sun_o = bpy.data.objects.new("_KeySun", sun_d)
    sun_o.rotation_euler = (math.radians(48), math.radians(15), math.radians(38))
    scene.collection.objects.link(sun_o)

    fill_d = bpy.data.lights.new("_FillSun", type="SUN")
    fill_d.energy = 1.1
    fill_o = bpy.data.objects.new("_FillSun", fill_d)
    fill_o.rotation_euler = (math.radians(55), 0.0, math.radians(-140))
    scene.collection.objects.link(fill_o)

    cam_d = bpy.data.cameras.new("_PreviewCam")
    cam_d.lens = 50.0
    cam_o = bpy.data.objects.new("_PreviewCam", cam_d)
    # Mirando desde (+X, -Y, +Z) hacia el centro para verificar frente +Y/-Y y eje Z arriba
    dist = max(radius * 3.1, 0.45)
    cam_o.location = center + Vector((0.72 * dist, -0.82 * dist, 0.55 * dist))
    direction = center - cam_o.location
    cam_o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.08
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO"
    scene.render.use_persistent_data = False
    scene.render.resolution_x = 320
    scene.render.resolution_y = 320
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(png_path)
    bpy.ops.render.render(write_still=True)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Descarga y normaliza modelos 3D reales M1")
    parser.add_argument("--only", default="", help="Lista separada por comas de slugs a procesar")
    parser.add_argument("--force", action="store_true", help="Re-normaliza aunque ya exista el .blend")
    parser.add_argument("--previews", action="store_true", help="Renderiza miniaturas 320x320 en /tmp/m1_asset_previews")
    args = parser.parse_args(argv)

    check_blender_36()
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    only_set = {s.strip() for s in args.only.split(",") if s.strip()}

    manifest: dict[str, Any] = {}
    if MANIFEST_PATH.exists():
        try:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")).get("assets", {})
        except Exception:
            manifest = {}

    errors: list[str] = []
    for spec in catalog["assets"]:
        slug = spec["slug"]
        if only_set and slug not in only_set:
            continue
        out_blend = OUT_MODELS_DIR / f"{slug}.blend"
        if out_blend.exists() and not args.force and slug in manifest:
            print(f"[ASSETS] SKIP existente: {slug}")
            if args.previews:
                PREVIEW_DIR_DEFAULT.mkdir(parents=True, exist_ok=True)
                _render_asset_preview(out_blend, PREVIEW_DIR_DEFAULT / f"{slug}.png")
            continue

        id_list = [spec["asset_id"], *spec.get("fallback_ids", [])]
        done = False
        for aid in id_list:
            try:
                if spec["source"] == "blenderkit":
                    cands = _fetch_blenderkit_candidate(aid, RAW_CACHE_DIR)
                elif spec["source"] == "polyhaven":
                    cands = _fetch_polyhaven_candidate(aid, RAW_CACHE_DIR)
                else:
                    raise ValueError(f"Fuente no soportada: {spec['source']}")
            except Exception as exc:
                print(f"[ASSETS] WARN fetch {slug} ({aid}): {exc}")
                continue

            for cand in cands:
                cand["used_asset_id"] = aid
                try:
                    objs = _import_candidate(cand)
                    meta = _normalize_and_save(slug, spec, cand, objs)
                    manifest[slug] = meta
                    print(
                        f"[ASSETS] OK {slug}: '{meta['asset_name']}' ({cand['file_type']}, "
                        f"{meta['faces']} faces, dims={meta['dims_xyz']}, packed={meta['images_packed']})"
                    )
                    if args.previews:
                        PREVIEW_DIR_DEFAULT.mkdir(parents=True, exist_ok=True)
                        _render_asset_preview(OUT_MODELS_DIR / f"{slug}.blend", PREVIEW_DIR_DEFAULT / f"{slug}.png")
                    done = True
                    break
                except Exception as exc:
                    print(f"[ASSETS] WARN import/norm {slug} ({aid}, {cand['file_type']}): {exc}")
            if done:
                break

        if not done:
            errors.append(slug)
            print(f"[ASSETS] ERROR: No se pudo descargar/normalizar {slug}")

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps({"blender_version": "3.6.23", "assets": manifest}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    if errors:
        print(f"[ASSETS] COMPLETADO CON ERRORES: {errors}")
        return 1
    print(f"[ASSETS] 100% COMPLETADO -> {len(manifest)} activos en {OUT_MODELS_DIR}")
    return 0


if __name__ == "__main__":
    raw_argv = sys.argv
    script_argv = raw_argv[raw_argv.index("--") + 1 :] if "--" in raw_argv else []
    raise SystemExit(main(script_argv))
