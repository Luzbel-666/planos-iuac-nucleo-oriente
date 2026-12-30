"""
scripts/iuac_core/sectores.py

Control declarativo de macro-sectores (SEC_01..SEC_09), View Layers nativos y
culling unificado para Planos IUAC - Nucleo Oriente (SVBC).

Propiedad exclusiva de Worker C. No requiere scripts/iuac_core/__init__.py
(compatible como namespace package PEP 420 y mediante importlib.util).
Funciona tanto en Python estandar (consulta del contrato JSON) como dentro de
Blender 3.6.23 LTS / 4.5.9 LTS (`bpy` importado bajo demanda).
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

DEFAULT_SECTORES_JSON = (
    Path(__file__).resolve().parents[2] / "04_Trabajo en equipo" / "sectores_escena.json"
)

EXTERIOR_PROTECTED_VLS: frozenset[str] = frozenset({
    "ViewLayer",
    "VL_Exterior_Aereo_50km",
    "VL_Exterior_Cercano_Fachada",
    "VL_Interior_TWR",
})
INTERIOR_NO_SEC05_VLS: tuple[str, ...] = (
    "VL_Interior_APP",
    "VL_Interior_PB_Ala_Este",
    "VL_Interior_PA",
    "VL_Interior_Comedor",
)
SEC05_NAME = "SEC_05_Aeropuerto_SVBC_Airside_y_Aeronaves"
RESPALDO_COL_NAME = "07_Respaldo_Interior_Temporal"

_CACHE: dict[str, dict[str, Any]] = {}


def obtener_sectores(json_path: str | Path | None = None) -> dict[str, Any]:
    """Carga y devuelve el contrato declarativo `sectores_escena.json`."""
    path = Path(json_path) if json_path is not None else DEFAULT_SECTORES_JSON
    key = str(path.resolve())
    if key not in _CACHE:
        if not path.is_file():
            raise FileNotFoundError(f"No se encontro sectores_escena.json en: {path}")
        _CACHE[key] = json.loads(path.read_text(encoding="utf-8"))
    return _CACHE[key]


def _resolve_perfil(cfg: dict[str, Any], perfil_id: str) -> tuple[str, dict[str, Any]]:
    raw = (perfil_id or "").strip()
    view_layers = cfg.get("view_layers", {})
    if raw in view_layers:
        return raw, view_layers[raw]
    aliases = cfg.get("aliases_perfil", {})
    mapped = aliases.get(raw) or aliases.get(raw.lower()) or aliases.get(raw.upper())
    if mapped and mapped in view_layers:
        return mapped, view_layers[mapped]
    valid = ", ".join(sorted(view_layers.keys()))
    raise KeyError(f"Perfil de sector desconocido: {perfil_id!r}. Validos: {valid}")


def _collect_protected_cols(
    bpy_mod: Any,
    cfg: dict[str, Any],
    extra: set[str] | None = None,
    *,
    vl_id: str | None = None,
) -> set[str]:
    protected = set(cfg.get("colecciones_protegidas_siempre", []))
    if extra:
        protected.update(extra)
    obj_names = list(cfg.get("objetos_protegidos_siempre", []))
    if vl_id is not None and vl_id in EXTERIOR_PROTECTED_VLS:
        obj_names.extend(cfg.get("objetos_protegidos_exteriores", []))
    for obj_name in obj_names:
        obj = bpy_mod.data.objects.get(obj_name)
        if obj is not None:
            for col in obj.users_collection:
                protected.add(col.name)
    return protected


def _has_sec_hierarchy(layer_col: Any) -> bool:
    return any(ch.name.startswith("SEC_0") for ch in layer_col.children)


def _walk_lc_apply(
    lc: Any,
    exclude_names: set[str],
    protected_cols: set[str],
    orig_exclude: dict[str, bool] | None,
    parent_excluded: bool,
    changed: list[str],
) -> None:
    cname = lc.collection.name
    # Nunca excluir un contenedor que aloje un objeto/coleccion protegida (salvo si el usuario lo excluyo originalmente)
    contains_protected = cname in protected_cols
    should_exclude = parent_excluded or (cname in exclude_names and not contains_protected)
    if orig_exclude is not None and orig_exclude.get(cname, False):
        should_exclude = True
    if cname in protected_cols and not parent_excluded:
        should_exclude = False

    if bool(lc.exclude) != bool(should_exclude):
        lc.exclude = bool(should_exclude)
        changed.append(cname)

    for ch in lc.children:
        _walk_lc_apply(ch, exclude_names, protected_cols, orig_exclude, bool(lc.exclude), changed)


def _all_descendant_col_names(col: Any, out: set[str]) -> None:
    for ch in col.children:
        out.add(ch.name)
        _all_descendant_col_names(ch, out)


def _find_lc_by_name(lc: Any, target: str) -> Any | None:
    if lc.collection.name == target:
        return lc
    for ch in lc.children:
        found = _find_lc_by_name(ch, target)
        if found is not None:
            return found
    return None


def _reexclude_subtree(lc: Any, protected_cols: set[str], changed: list[str]) -> None:
    if lc.collection.name in protected_cols:
        return
    if not lc.exclude:
        lc.exclude = True
        changed.append(lc.collection.name)
    for ch in lc.children:
        _reexclude_subtree(ch, protected_cols, changed)


def _ensure_protected_ancestors_active(
    root_lc: Any,
    protected_cols: set[str],
    exclude_names: set[str] | None = None,
    changed: list[str] | None = None,
) -> None:
    """Garantiza que ningun ancestro de una coleccion protegida quede excluido.

    Cuando un ancestro (ej. SEC_01) se des-excluye porque contiene un descendiente
    protegido (ej. 00_Slot_Edificio_IUAC_M1_M2), re-aplica `exclude = True` sobre
    sus hermanos en `exclude_names` (evitando la reactivacion RNA de Blender).
    """
    exc = exclude_names or set()
    chg = changed if changed is not None else []

    def _walk(lc: Any) -> bool:
        child_hits: list[tuple[Any, bool]] = []
        hit = lc.collection.name in protected_cols
        for ch in lc.children:
            ch_hit = _walk(ch)
            child_hits.append((ch, ch_hit))
            if ch_hit:
                hit = True
        if hit and lc.exclude:
            lc.exclude = False
            chg.append(lc.collection.name)
            for ch, ch_hit in child_hits:
                if not ch_hit and ch.collection.name in exc:
                    _reexclude_subtree(ch, protected_cols, chg)
        elif hit:
            for ch, ch_hit in child_hits:
                if not ch_hit and ch.collection.name in exc:
                    _reexclude_subtree(ch, protected_cols, chg)
        return hit

    _walk(root_lc)


def aplicar_perfil_sector(
    scene: Any,
    perfil_id: str,
    *,
    view_layer: Any = None,
    orig_exclude: dict[str, bool] | None = None,
    protected_cols: set[str] | None = None,
    incluir_horizonte: bool | None = None,
    sync_compositor: bool = True,
    json_path: str | Path | None = None,
) -> dict[str, Any]:
    """
    Aplica de forma idempotente un perfil/View Layer declarado en `sectores_escena.json`.

    - Soporta escenas ya organizadas con `SEC_01..SEC_09` y fallback seguro para
      escenas legadas sin `SEC_*` (incluyendo siempre `PB_Ala_Este_02B_Integrada`
      y `PB_02B_Techos_LED`).
    - Protege siempre `INT_FINAL_Edificio_IUAC_Root` (00_Slot_Edificio_IUAC_M1_M2)
      y `Sol_SVBC_Barcelona` (00_Camaras_y_Referencia).
    - Re-apunta opcionalmente nodos `CompositorNodeRLayers` (`R_LAYERS`) al View Layer
      destino para evitar salidas negras al renderizar con compositor activo.
    - No modifica `hide_render` de objetos ni el switch dual TWR (`M2_Sim_Estado_*`).
    """
    import bpy  # type: ignore

    cfg = obtener_sectores(json_path)
    vl_id, vl_spec = _resolve_perfil(cfg, perfil_id)
    vl = view_layer
    if vl is None:
        vl = scene.view_layers.get(vl_id) or scene.view_layers[0]

    has_sec = _has_sec_hierarchy(vl.layer_collection)
    if has_sec:
        exclude_set = set(vl_spec.get("exclude", []))
    else:
        exclude_set = set(cfg.get("fallback_legacy_excludes", {}).get(vl_id, []))

    opt_h = vl_spec.get("optional_horizonte_sector")
    if incluir_horizonte is True and opt_h:
        exclude_set.discard(opt_h)
        exclude_set.discard("Realismo_Entorno_50km")
        exclude_set.discard("Realismo_Horizonte_SVBC")
    elif incluir_horizonte is False:
        if has_sec:
            exclude_set.add("SEC_07_Entorno_50km_y_Horizonte")
        else:
            exclude_set.update(("Realismo_Entorno_50km", "Realismo_Horizonte_SVBC"))

    prot = _collect_protected_cols(bpy, cfg, protected_cols, vl_id=vl_id)
    # Solo des-protegemos subcolecciones explicitamente excluidas de SEC_01 (p.ej. fachadas en VL_Interior_Comedor / VL_Interior_APP)
    prot_effective = prot - (exclude_set - set(cfg.get("colecciones_protegidas_siempre", [])))
    # Asegurar que el contenedor de INT_FINAL_Edificio_IUAC_Root jamas entre en exclude_set
    iuac_root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    if iuac_root is not None:
        for col in iuac_root.users_collection:
            exclude_set.discard(col.name)
            prot_effective.add(col.name)

    changed: list[str] = []
    _walk_lc_apply(vl.layer_collection, exclude_set, prot_effective, orig_exclude, False, changed)
    _ensure_protected_ancestors_active(vl.layer_collection, prot_effective, exclude_set, changed)

    if vl_spec.get("use_pass_mist", True) and hasattr(vl, "use_pass_mist"):
        vl.use_pass_mist = True

    compositor_synced = 0
    if sync_compositor and getattr(scene, "use_nodes", False) and getattr(scene, "node_tree", None):
        for node in scene.node_tree.nodes:
            if node.type == "R_LAYERS" and node.layer != vl.name:
                node.layer = vl.name
                compositor_synced += 1

    return {
        "perfil_solicitado": perfil_id,
        "view_layer_perfil": vl_id,
        "view_layer_destino": vl.name,
        "usa_jerarquia_sec": has_sec,
        "colecciones_excluidas_config": sorted(exclude_set),
        "colecciones_modificadas": len(changed),
        "compositor_rlayers_sync": compositor_synced,
    }


def _expected_collections_map(cfg: dict[str, Any]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for sec_name, sec_spec in cfg.get("sectores", {}).items():
        for cn in sec_spec.get("colecciones", []):
            mapping[cn] = sec_name
        for sub_name, sub_spec in sec_spec.get("subsectores", {}).items():
            mapping[sub_name] = sec_name
            for cn in sub_spec.get("colecciones", []):
                mapping[cn] = sub_name
    return mapping


def _collect_lc_state(lc: Any, parent_excluded: bool, out: dict[str, dict[str, Any]]) -> None:
    eff_exc = parent_excluded or bool(lc.exclude)
    out[lc.collection.name] = {
        "exclude": bool(lc.exclude),
        "effective_exclude": eff_exc,
        "objs": len(lc.collection.objects),
    }
    for ch in lc.children:
        _collect_lc_state(ch, eff_exc, out)


def diagnosticar_sectores(scene: Any, json_path: str | Path | None = None) -> dict[str, Any]:
    """Diagnostico completo de sectores, enlaces duplicados, luces y estado en View Layers."""
    import bpy  # type: ignore

    cfg = obtener_sectores(json_path)
    expected_map = _expected_collections_map(cfg)

    col_parents: dict[str, list[str]] = defaultdict(list)
    reachable: set[str] = set()

    def _walk(col: Any) -> None:
        reachable.add(col.name)
        for ch in col.children:
            col_parents[ch.name].append(col.name)
            _walk(ch)

    _walk(scene.collection)
    dup_links = {k: v for k, v in sorted(col_parents.items()) if len(v) > 1}

    sec_names = list(cfg.get("sectores", {}).keys())
    present_secs = {sn: (bpy.data.collections.get(sn) is not None) for sn in sec_names}

    # Colecciones top-level (o hijas directas de SEC_*) no declaradas
    unclassified: list[str] = []
    for ch in scene.collection.children:
        if ch.name not in sec_names and ch.name not in expected_map:
            unclassified.append(ch.name)

    sector_stats: dict[str, dict[str, Any]] = {}
    for sn in sec_names:
        sc_col = bpy.data.collections.get(sn)
        if sc_col is None:
            sector_stats[sn] = {"presente": False, "colecciones_hijas": 0, "objetos_unicos": 0, "luces_visibles": 0}
            continue
        objs = {o for o in sc_col.all_objects}
        lights_vis = sum(1 for o in objs if o.type == "LIGHT" and not o.hide_render)
        meshes_vis = sum(1 for o in objs if o.type == "MESH" and not o.hide_render)
        sector_stats[sn] = {
            "presente": True,
            "hide_viewport": bool(sc_col.hide_viewport),
            "hide_render": bool(sc_col.hide_render),
            "colecciones_hijas": len(sc_col.children),
            "objetos_unicos": len(objs),
            "mallas_visibles": meshes_vis,
            "luces_visibles": lights_vis,
        }

    # Estado de INT_FINAL_Edificio_IUAC_Root y conteo efectivo por View Layer
    iuac_root = bpy.data.objects.get("INT_FINAL_Edificio_IUAC_Root")
    iuac_cols = [c.name for c in iuac_root.users_collection] if iuac_root else []
    sol_obj = bpy.data.objects.get("Sol_SVBC_Barcelona")
    sol_cols = [c.name for c in sol_obj.users_collection] if sol_obj else []

    vl_stats: dict[str, dict[str, Any]] = {}
    for vl in scene.view_layers:
        state: dict[str, dict[str, Any]] = {}
        _collect_lc_state(vl.layer_collection, False, state)
        active_objs = set()
        active_lights = 0
        for col_name, st in state.items():
            if st["effective_exclude"]:
                continue
            col = bpy.data.collections.get(col_name)
            if col is None:
                continue
            for o in col.objects:
                if o.name not in active_objs:
                    active_objs.add(o.name)
                    if o.type == "LIGHT" and not o.hide_render:
                        active_lights += 1
        root_active = any(not state.get(cn, {}).get("effective_exclude", True) for cn in iuac_cols) if iuac_cols else False
        sol_active = any(not state.get(cn, {}).get("effective_exclude", True) for cn in sol_cols) if sol_cols else False
        sec05_col = bpy.data.collections.get(SEC05_NAME)
        sec05_eff_exc = bool(state.get(SEC05_NAME, {}).get("effective_exclude", True))
        sec05_active_children = 0
        if sec05_col is not None:
            for ch in sec05_col.children:
                if not state.get(ch.name, {}).get("effective_exclude", True):
                    sec05_active_children += 1
        respaldo_eff_exc = bool(state.get(RESPALDO_COL_NAME, {}).get("effective_exclude", True))
        vl_stats[vl.name] = {
            "colecciones_excluidas": sum(1 for st in state.values() if st["effective_exclude"]),
            "objetos_activos": len(active_objs),
            "luces_visibles_activas": active_lights,
            "iuac_root_activo": root_active,
            "sol_activo": sol_active,
            "sec05_effective_exclude": sec05_eff_exc,
            "sec05_active_children": sec05_active_children,
            "respaldo_interior_effective_exclude": respaldo_eff_exc,
            "use_pass_mist": bool(getattr(vl, "use_pass_mist", False)),
        }

    sec05_excluido_en_interiores = {
        vn: (
            vl_stats[vn]["sec05_effective_exclude"] is True
            and vl_stats[vn]["sec05_active_children"] == 0
        )
        for vn in INTERIOR_NO_SEC05_VLS
        if vn in vl_stats
    }
    respaldo_interior_estado = {
        vn: not vl_stats[vn]["respaldo_interior_effective_exclude"]
        for vn in (
            "VL_Exterior_Aereo_50km",
            "VL_Exterior_Cercano_Fachada",
            "VL_Interior_APP",
            "VL_Interior_PB_Ala_Este",
            "VL_Interior_PA",
            "VL_Interior_TWR",
            "VL_Interior_Comedor",
        )
        if vn in vl_stats
    }

    return {
        "sectores_presentes": present_secs,
        "todos_sectores_presentes": all(present_secs.values()),
        "enlaces_duplicados": dup_links,
        "colecciones_sin_clasificar_raiz": sorted(unclassified),
        "por_sector": sector_stats,
        "view_layers": vl_stats,
        "sec05_excluido_en_interiores": sec05_excluido_en_interiores,
        "todos_interiores_sin_sec05": all(sec05_excluido_en_interiores.values()) if sec05_excluido_en_interiores else False,
        "respaldo_interior_estado": respaldo_interior_estado,
        "todos_vl_iuac_root_activo": all(v["iuac_root_activo"] for v in vl_stats.values()) if vl_stats else False,
        "todos_vl_sol_activo": all(v["sol_activo"] for v in vl_stats.values()) if vl_stats else False,
    }


def construir_bvhs_exclusion_airside_y_vialidad(bpy_mod: Any) -> dict[str, Any]:
    """
    Construye BVHTrees mundiales de todas las superficies prohibidas para arboles
    de horizonte: plataformas, rodajes, pistas, terminal y red vial completa.
    """
    from mathutils.bvhtree import BVHTree  # type: ignore

    bvhs: dict[str, Any] = {}
    for nm in (
        "SVBC_Plataformas_Aprons",
        "SVBC_Calles_de_Rodaje",
        "SVBC_Pistas_15_33_y_02_20",
        "SVBC_Terminal",
    ):
        o = bpy_mod.data.objects.get(nm)
        if o is not None and o.type == "MESH" and o.data and len(o.data.polygons) > 0:
            mw = o.matrix_world
            bvhs[nm] = BVHTree.FromPolygons(
                [mw @ v.co for v in o.data.vertices],
                [p.vertices[:] for p in o.data.polygons],
            )

    road_cols = (
        "B1_Vialidad_Reconstruida_WGS84",
        "Realismo_Vialidad_Bloque3_SEG09C",
        "Realismo_Vias_Acceso_Hangares_Oeste",
        "Realismo_Vialidad_Acceso_Terminal",
    )
    skip_tokens = ("brocal", "acera", "poste", "farola", "linea", "cebra", "flecha", "semaforo", "barrera", "vehiculo")
    keep_tokens = ("asfalto", "calzada", "ramal", "acceso", "retorno", "rampa", "bulevar", "enlac", "conector", "loop", "via_")
    road_objs: list[Any] = []
    seen: set[str] = set()

    for cn in road_cols:
        col = bpy_mod.data.collections.get(cn)
        if col is None:
            continue
        for o in col.all_objects:
            if o.name in seen or o.type != "MESH" or not o.data or o.hide_render or len(o.data.polygons) == 0:
                continue
            nl = o.name.lower()
            if any(t in nl for t in skip_tokens):
                continue
            if any(t in nl for t in keep_tokens):
                road_objs.append(o)
                seen.add(o.name)

    for o in bpy_mod.data.objects:
        if o.name in seen or o.type != "MESH" or not o.data or o.hide_render or len(o.data.polygons) == 0:
            continue
        if o.name.startswith(("M3_Av_Aeropuerto_", "INTB_Av_Sur_", "INTB_Aero_Bulevar_Piso")):
            nl = o.name.lower()
            if any(t in nl for t in skip_tokens):
                continue
            if any(t in nl for t in ("calzada", "ramal", "retorno", "acceso", "bulevar")):
                road_objs.append(o)
                seen.add(o.name)

    for o in road_objs:
        mw = o.matrix_world
        bvhs[f"ROAD:{o.name}"] = BVHTree.FromPolygons(
            [mw @ v.co for v in o.data.vertices],
            [p.vertices[:] for p in o.data.polygons],
        )

    return bvhs


def detectar_colision_airside_xy(
    px: float,
    py: float,
    bvhs: dict[str, Any],
    margin_m: float = 3.0,
) -> str | None:
    """Raycast vertical en el punto y en un anillo de seguridad `margin_m`."""
    from mathutils import Vector  # type: ignore

    offsets = [(0.0, 0.0)]
    if margin_m > 0.0:
        for k in range(8):
            a = k * math.pi / 4.0
            offsets.append((margin_m * math.cos(a), margin_m * math.sin(a)))
        for k in range(4):
            a = k * math.pi / 2.0 + math.pi / 4.0
            offsets.append((0.5 * margin_m * math.cos(a), 0.5 * margin_m * math.sin(a)))

    direction = Vector((0.0, 0.0, -1.0))
    for dx, dy in offsets:
        origin = Vector((px + dx, py + dy, 50.0))
        for label, bvh in bvhs.items():
            loc, _, _, _ = bvh.ray_cast(origin, direction, 100.0)
            if loc is not None:
                return label
    return None
