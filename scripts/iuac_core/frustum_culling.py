#!/usr/bin/env python3
"""
scripts/iuac_core/frustum_culling.py

Culling seguro por camara / frustum en 3 zonas para Cycles GPU en Colab T4:
  - Zona 1 IN_FRUSTUM: bbox proyectado intersecta [-margin, 1+margin] y z > -2.5 m
    -> geometria intacta + elegible para Swap 4K Hero.
  - Zona 2 REFLECTION_OR_SHADOW_KEEP: fuera de frustum pero estructural, grande
    (diag >= small_diag_m), luz, camara, portal, SEC_01/fachada/pistas/terreno/
    07_Respaldo_Interior_Temporal/M2_Sim_* o referenciado por Zona 1/2
    -> geometria intacta (0 fugas de luz, 0 reflejos perdidos), excluida de Swap 4K.
  - Zona 3 SAFE_TO_PRUNE: props pequenos (diag < small_diag_m) fuera de frustum
    (detras de camara > behind_dist_m o fuera de margen y no referenciados)
    -> eliminados EN MEMORIA + orphans_purge + malloc_trim(0).

Jamas guarda cambios al archivo `.blend`. Testeable con stubs en pytest.
"""
from __future__ import annotations

import ctypes
import gc
import math
from typing import Any

ALWAYS_KEEP_OBJECT_NAMES: frozenset[str] = frozenset({
    "INT_FINAL_Edificio_IUAC_Root",
    "Sol_SVBC_Barcelona",
    "SVBC_Pistas_15_33_y_02_20",
})
ALWAYS_KEEP_COL_PREFIXES: tuple[str, ...] = (
    "SEC_01_",
    "01_Ext_",
    "02_Ext_",
    "03_Ext_",
    "04_Ext_",
    "05_Ext_",
    "07_Respaldo_Interior_Temporal",
    "00_Slot_Edificio_IUAC_M1_M2",
    "Realismo_Light_Portals",
    "Realismo_Cloud_Gobo",
    "Realismo_Volumetria_Hero",
    "M2_Sim_",
    "02_Pistas_Calles_Plataformas",
    "01_Terreno_Satelital_SVBC",
    "M4_SVBC_Pistas_PBR",
    "M4_SVBC_Terreno_AltaRes",
    "Realismo_Horizonte_SVBC",
    "Realismo_Entorno_50km",
    # Colecciones de arboles focales y luminarias protegidas (props pequenos fuera de frustum si se podan)
    "PB_02B_Techos_LED",
    "07b_Int_Recorrido_Aeropuerto",
    "Realismo_Mango_Tree",
)
STRUCTURAL_NAME_TOKENS: tuple[str, ...] = (
    "muro", "pared", "wall", "piso", "suelo", "floor", "techo", "cielo", "ceiling",
    "roof", "azotea", "losa", "puerta", "door", "ventana", "window", "vidrio", "glass",
    "fachada", "facade", "columna", "viga", "alero", "pista", "rodaje", "apron",
    "hangar", "terminal", "terreno", "ortofoto", "ortho", "acera", "brocal", "asfalto",
    "calzada", "ramal", "bulevar", "escalera", "stair", "barandal", "marquesina",
    "obelisco", "isla_central", "cesped", "grama3d", "cerca", "porton", "arff",
    "subestacion", "seniat", "cancha", "root", "anchor", "portal",
    # Luminarias, climatizacion, mobiliario hero y vegetacion focal protegidos
    "panel_l_", "difusor", "carcasa", "splitac", "mango", "entorno_arbol",
    "monitor", "consola", "dualarm", "lampbk", "silla", "pupitre", "escritorio",
    "teclado", "pizarra", "cartel_iuac", "arbol", "palma", "led", "lamp", "split",
    # Pivotes, hojas, manillas, tiradores, herrajes y rejas de puertas riggeadas
    "hinge_", "hoja_", "tirador", "manilla", "herraje", "reja_",
    # Transicion TWR, proyectores, haces volumetricos y sillas evaluadores
    "sb_twr_", "m2_sim_", "m2_eb810e_", "m2_silla_evaluador_",
)


def _trim_ram() -> None:
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass


def _vec_tuple(v: Any) -> tuple[float, float, float]:
    return (float(v[0]), float(v[1]), float(v[2]))


def _collection_local_bounds(col: Any, _cache: dict[int, tuple[float, float, float, float, float, float] | None] | None = None) -> tuple[float, float, float, float, float, float] | None:
    """Calcula el AABB local (minx, maxx, miny, maxy, minz, maxz) de una instance_collection."""
    if col is None:
        return None
    cache = _cache if _cache is not None else {}
    cid = id(col)
    if cid in cache:
        return cache[cid]
    cache[cid] = None  # evita ciclos infinitos
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    vec_cls = None
    try:
        from mathutils import Vector as _Vec  # type: ignore

        vec_cls = _Vec
    except Exception:
        vec_cls = None

    for member in getattr(col, "objects", ()):
        mbb = getattr(member, "bound_box", None)
        mmw = getattr(member, "matrix_world", None)
        if mbb:
            for c in mbb:
                if mmw is not None and hasattr(mmw, "__matmul__"):
                    pt = mmw @ (vec_cls(c) if vec_cls is not None else c)
                else:
                    pt = c
                xs.append(float(pt[0]))
                ys.append(float(pt[1]))
                zs.append(float(pt[2]))
        elif getattr(member, "type", "") == "EMPTY" and getattr(member, "instance_collection", None) is not None:
            sub = _collection_local_bounds(member.instance_collection, cache)
            if sub is not None:
                for sx in (sub[0], sub[1]):
                    for sy in (sub[2], sub[3]):
                        for sz in (sub[4], sub[5]):
                            if mmw is not None and hasattr(mmw, "__matmul__"):
                                pt = mmw @ (vec_cls((sx, sy, sz)) if vec_cls is not None else (sx, sy, sz))
                            else:
                                pt = (sx, sy, sz)
                            xs.append(float(pt[0]))
                            ys.append(float(pt[1]))
                            zs.append(float(pt[2]))

    for ch in getattr(col, "children", ()):
        sub = _collection_local_bounds(ch, cache)
        if sub is not None:
            xs.extend((sub[0], sub[1]))
            ys.extend((sub[2], sub[3]))
            zs.extend((sub[4], sub[5]))

    res = (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)) if xs else None
    cache[cid] = res
    return res


def _world_bbox_corners_and_diag(
    obj: Any,
    col_bounds_cache: dict[int, tuple[float, float, float, float, float, float] | None] | None = None,
) -> tuple[list[tuple[float, float, float]], float]:
    mw = obj.matrix_world
    bb = getattr(obj, "bound_box", None)
    vec_cls = None
    if hasattr(mw, "__matmul__"):
        try:
            from mathutils import Vector as _Vec  # type: ignore

            vec_cls = _Vec
        except Exception:
            vec_cls = None

    raw_corners: list[tuple[float, float, float]] | None = None
    if bb:
        raw_corners = [_vec_tuple(c) for c in bb]
    elif getattr(obj, "type", "") == "EMPTY" and getattr(obj, "instance_collection", None) is not None:
        cb = _collection_local_bounds(obj.instance_collection, col_bounds_cache)
        if cb is not None:
            raw_corners = [
                (cx, cy, cz)
                for cx in (cb[0], cb[1])
                for cy in (cb[2], cb[3])
                for cz in (cb[4], cb[5])
            ]

    if not raw_corners:
        tr = getattr(mw, "translation", (0.0, 0.0, 0.0))
        pt = _vec_tuple(tr)
        return [pt], 0.0

    corners: list[tuple[float, float, float]] = []
    for c in raw_corners:
        if hasattr(mw, "__matmul__"):
            wc = mw @ (vec_cls(c) if vec_cls is not None else c)
        else:
            wc = c
        corners.append(_vec_tuple(wc))
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    zs = [p[2] for p in corners]
    diag = math.sqrt((max(xs) - min(xs)) ** 2 + (max(ys) - min(ys)) ** 2 + (max(zs) - min(zs)) ** 2)
    return corners, diag


def _obj_material_images(obj: Any) -> set[str]:
    imgs: set[str] = set()
    if getattr(obj, "type", "") != "MESH":
        return imgs
    for sl in getattr(obj, "material_slots", ()):
        mat = getattr(sl, "material", None)
        if mat is None or not getattr(mat, "use_nodes", False) or getattr(mat, "node_tree", None) is None:
            continue
        stack = [mat.node_tree]
        seen: set[int] = set()
        while stack:
            nt = stack.pop()
            key = id(nt) if not hasattr(nt, "as_pointer") else nt.as_pointer()
            if key in seen:
                continue
            seen.add(key)
            for nd in getattr(nt, "nodes", ()):
                if getattr(nd, "type", "") in ("TEX_IMAGE", "TEX_ENVIRONMENT"):
                    im = getattr(nd, "image", None)
                    if im is not None and getattr(im, "name", ""):
                        imgs.add(im.name)
                elif getattr(nd, "type", "") == "GROUP" and getattr(nd, "node_tree", None) is not None:
                    stack.append(nd.node_tree)
    return imgs


def _is_structural_keep(obj: Any, diag: float, small_diag_m: float) -> bool:
    otype = getattr(obj, "type", "")
    name = getattr(obj, "name", "")
    if otype in ("LIGHT", "CAMERA", "LIGHT_PROBE", "SPEAKER"):
        return True
    if name in ALWAYS_KEEP_OBJECT_NAMES:
        return True
    if diag >= small_diag_m:
        return True
    cols = [getattr(c, "name", "") for c in getattr(obj, "users_collection", ())]
    if any(cn.startswith(ALWAYS_KEEP_COL_PREFIXES) for cn in cols):
        return True
    nl = name.lower()
    if any(tok in nl for tok in STRUCTURAL_NAME_TOKENS):
        return True
    # Empties sin instanciar suelen ser padres/anclajes
    if otype == "EMPTY" and getattr(obj, "instance_collection", None) is None:
        return True
    return False


def _point_in_camera_margin(
    corners: list[tuple[float, float, float]],
    scene: Any,
    cam: Any,
    w2c_fn: Any,
    margin: float,
) -> tuple[bool, float]:
    """Devuelve (in_frustum, min_signed_depth_z)."""
    lo = -float(margin)
    hi = 1.0 + float(margin)
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    any_front_in = False
    for pt in corners:
        ndc = w2c_fn(scene, cam, pt)
        x, y, z = float(ndc[0]), float(ndc[1]), float(ndc[2])
        xs.append(x)
        ys.append(y)
        zs.append(z)
        if z > -2.5 and lo <= x <= hi and lo <= y <= hi:
            any_front_in = True
    if any_front_in:
        return True, max(zs)
    # Caso de bbox grande que cruza todo el frustum sin caer una esquina dentro
    if max(zs) > 0.0 and min(xs) <= hi and max(xs) >= lo and min(ys) <= hi and max(ys) >= lo:
        return True, max(zs)
    return False, max(zs) if zs else -999.0


def classify_scene_objects(
    bpy_module: Any,
    scene: Any,
    cameras: list[Any],
    *,
    frame_samples: list[int] | None = None,
    margin: float = 0.30,
    small_diag_m: float = 2.5,
    behind_dist_m: float = 6.0,
    w2c_fn: Any = None,
) -> dict[str, Any]:
    """Clasifica objetos en IN_FRUSTUM, REFLECTION_OR_SHADOW_KEEP y SAFE_TO_PRUNE."""
    if w2c_fn is None:
        from bpy_extras.object_utils import world_to_camera_view  # type: ignore
        from mathutils import Vector  # type: ignore

        def _real_w2c(sc: Any, cam_o: Any, pt: tuple[float, float, float]) -> Any:
            return world_to_camera_view(sc, cam_o, Vector(pt))

        w2c_fn = _real_w2c

    # Garantizar matrices_world actualizadas (critico para camaras recien creadas)
    try:
        ctx = getattr(bpy_module, "context", None)
        vl = getattr(ctx, "view_layer", None) if ctx is not None else None
        if vl is not None and hasattr(vl, "update"):
            vl.update()
    except Exception:
        pass

    all_objs = list(getattr(bpy_module.data, "objects", ()))
    frames = frame_samples if frame_samples else [None]
    col_bounds_cache: dict[int, tuple[float, float, float, float, float, float] | None] = {}

    in_frustum_names: set[str] = set()
    min_depth_by_name: dict[str, float] = {}
    diags: dict[str, float] = {}

    orig_frame = getattr(scene, "frame_current", None)
    for fr in frames:
        if fr is not None and hasattr(scene, "frame_set"):
            scene.frame_set(int(fr))
            try:
                ctx = getattr(bpy_module, "context", None)
                vl = getattr(ctx, "view_layer", None) if ctx is not None else None
                if vl is not None and hasattr(vl, "update"):
                    vl.update()
            except Exception:
                pass
        for obj in all_objs:
            nm = getattr(obj, "name", "")
            corners, diag = _world_bbox_corners_and_diag(obj, col_bounds_cache)
            if diag > diags.get(nm, 0.0):
                diags[nm] = diag
            if nm in in_frustum_names:
                continue
            for cam in cameras:
                if cam is None:
                    continue
                hit, max_z = _point_in_camera_margin(corners, scene, cam, w2c_fn, margin)
                if hit:
                    in_frustum_names.add(nm)
                    min_depth_by_name[nm] = max_z
                    break
                if nm not in min_depth_by_name or max_z > min_depth_by_name[nm]:
                    min_depth_by_name[nm] = max_z

    if orig_frame is not None and frame_samples and hasattr(scene, "frame_set"):
        scene.frame_set(int(orig_frame))

    in_frustum: list[Any] = []
    keep_refl_shadow: list[Any] = []
    safe_prune: list[Any] = []

    for obj in all_objs:
        nm = getattr(obj, "name", "")
        diag = diags.get(nm, 0.0)
        otype = getattr(obj, "type", "")
        if nm in in_frustum_names:
            in_frustum.append(obj)
            continue
        if _is_structural_keep(obj, diag, small_diag_m):
            keep_refl_shadow.append(obj)
            continue
        # Solo podar MESH o EMPTY instanciados pequenos fuera de frustum
        if otype not in ("MESH", "EMPTY"):
            keep_refl_shadow.append(obj)
            continue
        max_z = min_depth_by_name.get(nm, -999.0)
        # Si esta justo detras de la camara (< behind_dist_m), conservar por seguridad de sombras/reflejos cercanos
        if -float(behind_dist_m) <= max_z <= 0.0:
            keep_refl_shadow.append(obj)
            continue
        safe_prune.append(obj)

    # Proteger cualquier parent / instance_collection / Geometry Nodes referenciado por Zona 1 o Zona 2
    protected_set = {getattr(o, "name", "") for o in in_frustum} | {getattr(o, "name", "") for o in keep_refl_shadow}
    name_to_obj = {getattr(o, "name", ""): o for o in all_objs}
    tpl_cols: dict[int, Any] = {}
    seen_cols: set[int] = set()
    seen_objs: set[str] = set()

    changed = True
    while changed:
        changed = False
        for cid, c in list(tpl_cols.items()):
            if cid in seen_cols:
                continue
            seen_cols.add(cid)
            changed = True
            for ch in getattr(c, "children", ()):
                tpl_cols[id(ch)] = ch
            for co in getattr(c, "objects", ()):
                cnm = getattr(co, "name", "")
                if cnm and cnm not in protected_set:
                    protected_set.add(cnm)
        for nm in list(protected_set):
            if nm in seen_objs:
                continue
            seen_objs.add(nm)
            o = name_to_obj.get(nm)
            if o is None:
                continue
            par = getattr(o, "parent", None)
            if par is not None and getattr(par, "name", "") not in protected_set:
                protected_set.add(par.name)
                changed = True
            ic = getattr(o, "instance_collection", None)
            if ic is not None and id(ic) not in tpl_cols:
                tpl_cols[id(ic)] = ic
                changed = True
            for mod in getattr(o, "modifiers", ()):
                if getattr(mod, "type", "") == "NODES":
                    ng = getattr(mod, "node_group", None)
                    for nd in getattr(ng, "nodes", ()) if ng else ():
                        c_ref = getattr(nd, "collection", None)
                        o_ref = getattr(nd, "object", None)
                        if c_ref is not None and id(c_ref) not in tpl_cols:
                            tpl_cols[id(c_ref)] = c_ref
                            changed = True
                        if o_ref is not None and getattr(o_ref, "name", "") not in protected_set:
                            protected_set.add(o_ref.name)
                            changed = True
                        for inp in getattr(nd, "inputs", ()):
                            dv = getattr(inp, "default_value", None)
                            if dv is None:
                                continue
                            if hasattr(dv, "objects") and hasattr(dv, "children") and id(dv) not in tpl_cols:
                                tpl_cols[id(dv)] = dv
                                changed = True
                            elif hasattr(dv, "matrix_world") and getattr(dv, "name", "") not in protected_set:
                                protected_set.add(dv.name)
                                changed = True

    final_prune: list[Any] = []
    for o in safe_prune:
        if getattr(o, "name", "") in protected_set:
            keep_refl_shadow.append(o)
        else:
            final_prune.append(o)

    return {
        "in_frustum": in_frustum,
        "keep_refl_shadow": keep_refl_shadow,
        "safe_prune": final_prune,
        "diags": diags,
    }


def apply_safe_frustum_culling(
    bpy_module: Any,
    scene: Any,
    *,
    cameras: list[Any] | None = None,
    frame_samples: list[int] | None = None,
    margin: float = 0.30,
    small_diag_m: float = 2.5,
    behind_dist_m: float = 6.0,
    enable_cycles_camera_cull: bool = True,
    dry_run: bool = False,
    w2c_fn: Any = None,
) -> dict[str, Any]:
    """Ejecuta culling seguro en 3 zonas en memoria y devuelve metricas + `in_frustum_images`."""
    cam_list = list(cameras) if cameras else ([scene.camera] if getattr(scene, "camera", None) else [])
    if not cam_list:
        return {
            "in_frustum_count": 0,
            "reflection_shadow_keep_count": 0,
            "safe_pruned_count": 0,
            "in_frustum_images": [],
            "est_ram_saved_mb": 0.0,
            "top_kept_heavy_textures": [],
            "skipped": "no_camera",
        }

    cls = classify_scene_objects(
        bpy_module,
        scene,
        cam_list,
        frame_samples=frame_samples,
        margin=margin,
        small_diag_m=small_diag_m,
        behind_dist_m=behind_dist_m,
        w2c_fn=w2c_fn,
    )
    in_frustum = cls["in_frustum"]
    keep_objs = cls["keep_refl_shadow"]
    prune_objs = cls["safe_prune"]
    diags = cls["diags"]

    in_frustum_imgs: set[str] = set()
    for o in in_frustum:
        in_frustum_imgs.update(_obj_material_images(o))

    # Estimar imagenes exclusivas de safe_prune para metrica est_ram_saved_mb
    kept_imgs = set(in_frustum_imgs)
    for o in keep_objs:
        kept_imgs.update(_obj_material_images(o))
    pruned_only_imgs: set[str] = set()
    for o in prune_objs:
        pruned_only_imgs.update(_obj_material_images(o) - kept_imgs)

    imgs_by_name = {getattr(im, "name", ""): im for im in getattr(bpy_module.data, "images", ())}

    def _safe_img_size(im: Any) -> tuple[int, int]:
        had_data = bool(getattr(im, "has_data", True))
        try:
            sz = getattr(im, "size", (0, 0))
            return (int(sz[0]), int(sz[1])) if len(sz) >= 2 else (0, 0)
        finally:
            if not had_data and hasattr(im, "buffers_free"):
                try:
                    im.buffers_free()
                except Exception:
                    pass

    est_saved_mb = 0.0
    for inm in pruned_only_imgs:
        im = imgs_by_name.get(inm)
        if im is not None:
            w, h = _safe_img_size(im)
            est_saved_mb += (w * h * 4) / 1048576.0

    # Top texturas pesadas mantenidas en Zona 2
    kept_heavy: list[tuple[float, str]] = []
    for inm in kept_imgs:
        im = imgs_by_name.get(inm)
        if im is not None:
            w, h = _safe_img_size(im)
            if w > 0 and h > 0:
                mb = (w * h * 4) / 1048576.0
                kept_heavy.append((mb, inm))
    kept_heavy.sort(reverse=True)

    # Podar en memoria los objetos SAFE_TO_PRUNE
    pruned_count = len(prune_objs)
    if not dry_run and prune_objs:
        if hasattr(bpy_module.data, "batch_remove"):
            bpy_module.data.batch_remove(prune_objs)
        else:
            for o in prune_objs:
                bpy_module.data.objects.remove(o, do_unlink=True)
        for _ in range(2):
            try:
                bpy_module.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
            except Exception:
                break
        _trim_ram()

    # Activar Camera Cull nativo de Cycles solo para props pequenos
    if enable_cycles_camera_cull and hasattr(scene, "cycles"):
        if hasattr(scene.cycles, "use_camera_cull"):
            scene.cycles.use_camera_cull = True
        if hasattr(scene.cycles, "camera_cull_margin"):
            scene.cycles.camera_cull_margin = 0.25
        for o in in_frustum + keep_objs:
            try:
                if getattr(o, "type", "") != "MESH":
                    continue
                nm = getattr(o, "name", "")
                diag = diags.get(nm, 999.0)
                is_small_non_struct = (diag < small_diag_m) and not _is_structural_keep(o, diag, small_diag_m)
                if hasattr(o, "use_camera_cull"):
                    o.use_camera_cull = bool(is_small_non_struct)
            except ReferenceError:
                continue

    return {
        "in_frustum_count": len(in_frustum),
        "reflection_shadow_keep_count": len(keep_objs),
        "safe_pruned_count": pruned_count,
        "in_frustum_images": sorted(in_frustum_imgs),
        "pruned_only_images_count": len(pruned_only_imgs),
        "est_ram_saved_mb": round(est_saved_mb, 2),
        "top_kept_heavy_textures": [{"image": nm, "est_vram_mb": round(mb, 2)} for mb, nm in kept_heavy[:10]],
        "margin": float(margin),
        "small_diag_m": float(small_diag_m),
        "dry_run": bool(dry_run),
    }


__all__ = [
    "ALWAYS_KEEP_OBJECT_NAMES",
    "ALWAYS_KEEP_COL_PREFIXES",
    "classify_scene_objects",
    "apply_safe_frustum_culling",
]
