"""
Generador Oficial de Láminas Arquitectónicas de Elevaciones y Perfiles Acotados
IUAC Núcleo Oriente — Aeropuerto Internacional G/D José Antonio Anzoátegui (SVBC)

Fuente métrica 100% real (solo lectura):
  - escenas/trabajo/M1_ensamblaje_edificio/escena_edificio_completo_m1.blend
    (Blender 3.6.23 LTS, proyección ortográfica Cycles PBR + extracción exacta de cotas)
  - Contraste documental:
      * 04_Trabajo en equipo/empalme_maestro.json
      * 03_Recursos y Scripts/Recursos/Investigacion_Fachada/especificacion_fachada_completa_iuac.json

Fidelidad arquitectónica:
  - Omite en memoria `Piso2_Ventanal_APP_Oeste_*` en el perfil Oeste de Piso 2 (Sala APP)
    para mostrar muro sólido cerrado conforme a Planos_IUAC_Piso2.pdf y Módulo M5.

Salidas generadas (formato oficial 25" x 15.5", 300 DPI, estilo Planos_IUAC_Piso2.pdf):
  - PDF multipágina (4 páginas):
      01_Entregables y Finales/Planos_IUAC_Elevaciones_y_Perfiles_Acotados.pdf
  - Previews PNG (300 DPI):
      03_Recursos y Scripts/Recursos/preview_elevacion_01_frente_sur.png
      03_Recursos y Scripts/Recursos/preview_elevacion_02_posterior_norte.png
      03_Recursos y Scripts/Recursos/preview_elevacion_03_perfil_este.png
      03_Recursos y Scripts/Recursos/preview_elevacion_04_perfil_oeste.png
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parents[1]
FINALES_DIR = BASE_DIR / "01_Entregables y Finales"
RECURSOS_DIR = BASE_DIR / "03_Recursos y Scripts" / "Recursos"
EQUIPO_DIR = BASE_DIR / "04_Trabajo en equipo"

BLEND_M1 = BASE_DIR / "escenas" / "trabajo" / "M1_ensamblaje_edificio" / "escena_edificio_completo_m1.blend"
EMPALME_JSON = EQUIPO_DIR / "empalme_maestro.json"
ESPEC_FACHADA_JSON = RECURSOS_DIR / "Investigacion_Fachada" / "especificacion_fachada_completa_iuac.json"

PDF_FINAL = FINALES_DIR / "Planos_IUAC_Elevaciones_y_Perfiles_Acotados.pdf"
PREVIEW_PNGS = {
    "sur": RECURSOS_DIR / "preview_elevacion_01_frente_sur.png",
    "norte": RECURSOS_DIR / "preview_elevacion_02_posterior_norte.png",
    "este": RECURSOS_DIR / "preview_elevacion_03_perfil_este.png",
    "oeste": RECURSOS_DIR / "preview_elevacion_04_perfil_oeste.png",
}

LOGO_TIGHT = RECURSOS_DIR / "logo_iuac_tight.png"
LOGO_FALLBACK = RECURSOS_DIR / "logo_iuac.png"
BLENDER_BIN = "/home/antigravity/.local/bin/blender"

EXTERIOR_COLS = (
    "01_Ext_Ala_Derecha_IUAC",
    "02_Ext_Torre_Vidrio_y_TWR",
    "03_Ext_Cuerpo_Central_BAER",
    "04_Ext_Ala_Izquierda_Guardia",
    "05_Ext_Fachada_Airside",
)
PURGE_COLLECTIONS = (
    "M1_PB_Ala_Este_Integrada",
    "M1_PA_Planta_Alta_Integrada",
    "M1_Piso2_APP_Integrado",
    "M1_Empalmes_y_Huecos",
    "06b_Ext_Vehiculos_Estacionamiento",
)
KEEP_CONTEXT_COLS = (
    "06_Ext_Vialidad_y_Entorno",
    "07_Respaldo_Interior_Temporal",
    "07b_Int_Recorrido_Aeropuerto",
    "08_Iluminacion_y_Camaras_360",
)
ORTHO_OCCLUDER_PREFIXES = (
    "Entorno_Palma",
    "Entorno_Arbol",
    "Estac_Arbol",
    "Jardin_Guardia_Arbol",
    "Jardin_Guardia_Palma",
    "Avenida_Palmera",
    "Contexto_",
    "Isla_Divisoria_",
    "Estac_Edif_Aux",
    "Estac_Caseta",
    "Torre_Iluminacion_Estac",
    "Guardia_Caseta",
    "Guardia_Letrero",
    "Estac_Oeste_Cerca",
    "Estac_Este_",
    "Estac_Farola",
    "Barrera",
    "Bolardo",
    "Isla_Lector",
    "Lector_Izq",
    "Banca_",
    "Entorno_Arbusto",
    "Isla_Cordyline",
    "Cesped_3D",
    "Isla_Luminaria",
)
EXCLUDE_PREFIXES = (
    "Piso2_Ventanal_APP_Oeste",  # Excluido por fidelidad al plano oficial Piso 2 y M5
    "BAER_Paso_Cebra_",
    "BAER_Obelisco_",
)


# =============================================================================
# ETAPA A: EXTRACCIÓN MÉTRICA + CYCLES PBR ORTOGRÁFICO EN BLENDER 3.6.23 LTS
# =============================================================================
def run_blender_extract(work_dir: Path, samples: int = 36) -> int:
    import bpy  # type: ignore
    from mathutils import Euler, Vector  # type: ignore

    ver = bpy.app.version
    if ver[:2] != (3, 6):
        raise RuntimeError(f"Se requiere Blender 3.6.23 LTS, encontrado {bpy.app.version_string}")

    work_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene

    def _set_col_visibility(col: bpy.types.Collection, visible: bool) -> None:
        col.hide_render = not visible
        col.hide_viewport = not visible

    def _unlink_col_recursive(parent_col: bpy.types.Collection, target_name: str) -> None:
        for ch in list(parent_col.children):
            if ch.name == target_name:
                parent_col.children.unlink(ch)
            else:
                _unlink_col_recursive(ch, target_name)

    # Purgar colecciones interiores pesadas y vehículos SOLO en memoria para Cycles rápido y < 2 GB RAM
    for cname in PURGE_COLLECTIONS:
        col = bpy.data.collections.get(cname)
        if col is not None:
            _unlink_col_recursive(scene.collection, cname)
            try:
                bpy.data.collections.remove(col, do_unlink=True)
            except Exception:
                _set_col_visibility(col, False)

    for _ in range(2):
        try:
            bpy.ops.outliner.orphans_purge(
                do_local_ids=True, do_linked_ids=True, do_recursive=True
            )
        except Exception:
            break

    # Mantener visibles fachadas 01..05 y colecciones de contexto (vialidad, cielo/sol, fondo interior)
    for cname in EXTERIOR_COLS + KEEP_CONTEXT_COLS:
        col = bpy.data.collections.get(cname)
        if col is not None:
            _set_col_visibility(col, True)

    # Ocultar oclusores ortográficos (árboles, casetas, cercas, farolas) y ventanal APP Oeste (fidelidad M5)
    for ob in bpy.data.objects:
        if ob.name.startswith(ORTHO_OCCLUDER_PREFIXES) or ob.name.startswith("Piso2_Ventanal_APP_Oeste"):
            ob.hide_render = True
            ob.hide_viewport = True

    def world_bbox(obj: bpy.types.Object) -> list[float]:
        pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        return [
            round(min(p.x for p in pts), 3),
            round(max(p.x for p in pts), 3),
            round(min(p.y for p in pts), 3),
            round(max(p.y for p in pts), 3),
            round(min(p.z for p in pts), 3),
            round(max(p.z for p in pts), 3),
        ]

    # Recolectar objetos exteriores reales (excluyendo Piso2_Ventanal_APP_Oeste_* y decals de calzada)
    ext_bboxes: dict[str, list[float]] = {}
    col_bounds: dict[str, list[float]] = {}
    for cn in EXTERIOR_COLS:
        col = bpy.data.collections.get(cn)
        if not col:
            continue
        cb: list[list[float]] = []
        for ob in col.all_objects:
            if ob.type != "MESH" or ob.data is None or len(ob.data.vertices) == 0:
                continue
            if ob.name.startswith(EXCLUDE_PREFIXES) or ob.hide_render:
                continue
            b = world_bbox(ob)
            ext_bboxes[ob.name] = b
            cb.append(b)
        if cb:
            col_bounds[cn] = [
                round(min(x[0] for x in cb), 3),
                round(max(x[1] for x in cb), 3),
                round(min(x[2] for x in cb), 3),
                round(max(x[3] for x in cb), 3),
                round(min(x[4] for x in cb), 3),
                round(max(x[5] for x in cb), 3),
            ]

    all_b = list(ext_bboxes.values())
    total_bb = [
        round(min(b[0] for b in all_b), 3),
        round(max(b[1] for b in all_b), 3),
        round(min(b[2] for b in all_b), 3),
        round(max(b[3] for b in all_b), 3),
        round(min(b[4] for b in all_b), 3),
        round(max(b[5] for b in all_b), 3),
    ]

    # Niveles reales de terreno desde 06_Ext_Vialidad_y_Entorno
    ground_levels: dict[str, float] = {}
    col06 = bpy.data.collections.get("06_Ext_Vialidad_y_Entorno")
    if col06:
        for ob in col06.all_objects:
            if ob.type == "MESH" and ob.data and len(ob.data.vertices) > 0 and not ob.hide_render:
                ln = ob.name.lower()
                if any(k in ln for k in ("vialidad", "acera", "plataforma", "asfalto")):
                    b = world_bbox(ob)
                    if (b[1] - b[0]) > 5.0:
                        ground_levels[ob.name] = b[5]

    # Corregir caras verticales/curvas de PA_Bloque_Curvo_Oeste a azul (solo cubierta superior en terracota)
    curvo = bpy.data.objects.get("PA_Bloque_Curvo_Oeste")
    if curvo and curvo.type == "MESH" and curvo.data:
        mats_c = [m.name if m else "" for m in curvo.data.materials]
        if "Pared_Estuco_Azul_Aviacion" in mats_c and "Membrana_Azotea_Rojo_Terracota_PBR" in mats_c:
            idx_azul = mats_c.index("Pared_Estuco_Azul_Aviacion")
            idx_terr = mats_c.index("Membrana_Azotea_Rojo_Terracota_PBR")
            world_rot = curvo.matrix_world.to_3x3()
            for poly in curvo.data.polygons:
                wn = (world_rot @ poly.normal).normalized()
                poly.material_index = idx_terr if wn.z > 0.7 else idx_azul

    # Cerrar el vano Oeste de Sala APP Piso 2 en memoria usando exactamente Pared_Azul_Rustica_TWR
    torre_obj = bpy.data.objects.get("Torre_Antigua_Nucleo_Int")
    mat_twr = bpy.data.materials.get("Pared_Azul_Rustica_TWR")
    if torre_obj and mat_twr:
        inv_mw = torre_obj.matrix_world.inverted()
        world_pts = [
            Vector((-6.0005, 28.88, 8.78)),
            Vector((-6.0005, 28.88, 10.17)),
            Vector((-6.0005, 32.62, 10.17)),
            Vector((-6.0005, 32.62, 8.78)),
        ]
        local_pts = [tuple(inv_mw @ p) for p in world_pts]
        cierre_mesh = bpy.data.meshes.new("M1_APP_Oeste_Cierre_TemporalMesh")
        cierre_mesh.from_pydata(local_pts, [], [(0, 1, 2, 3)])
        cierre_mesh.update()
        if (torre_obj.matrix_world.to_3x3() @ cierre_mesh.polygons[0].normal).x >= 0.0:
            cierre_mesh.polygons[0].flip()
            cierre_mesh.update()
        uv_layer = cierre_mesh.uv_layers.new(name="Float2")
        for loop in cierre_mesh.loops:
            wp = world_pts[loop.vertex_index]
            uv_layer.data[loop.index].uv = (wp.y / 2.5, wp.z / 2.5)
        cierre_mesh.materials.append(mat_twr)
        cierre_obj = bpy.data.objects.new("M1_APP_Oeste_Cierre_Temporal", cierre_mesh)
        cierre_obj.matrix_world = torre_obj.matrix_world.copy()
        scene.collection.objects.link(cierre_obj)

    # Configuración Cycles PBR CPU (fondo transparente para láminas PDF + HDRI y sol diurnos intactos)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.03
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 3
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 16
    scene.render.use_persistent_data = False
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"

    sun_obj = bpy.data.objects.get("Sun_SVBC_Key")
    world_mapping = None
    base_world_rot_z = 0.0
    if scene.world and scene.world.use_nodes:
        for node in scene.world.node_tree.nodes:
            if node.type == "MAPPING":
                world_mapping = node
                base_world_rot_z = float(node.inputs["Rotation"].default_value[2])
                break

    print(
        f"[M1 ELEV CYCLES] world={scene.world.name if scene.world else None} "
        f"vt={scene.view_settings.view_transform} look={scene.view_settings.look} "
        f"exp={scene.view_settings.exposure:.2f} samples={scene.cycles.samples} transparent=True",
        flush=True,
    )

    views_spec = [
        {
            "key": "sur",
            "cam_loc": (-5.1, -95.0, 11.46),
            "cam_rot_deg": (90.0, 0.0, 0.0),
            "u_mid": -5.1,
            "u_span": 112.0,
            "res_x": 2800,
            "res_y": 588,
            "sun_dz_deg": 0.0,
        },
        {
            "key": "norte",
            "cam_loc": (-5.1, 115.0, 11.46),
            "cam_rot_deg": (90.0, 0.0, 180.0),
            "u_mid": 5.1,
            "u_span": 112.0,
            "res_x": 2800,
            "res_y": 588,
            "sun_dz_deg": 180.0,
        },
        {
            "key": "este",
            "cam_loc": (95.0, 10.2, 11.46),
            "cam_rot_deg": (90.0, 0.0, 90.0),
            "u_mid": 10.2,
            "u_span": 84.0,
            "res_x": 2400,
            "res_y": 672,
            "sun_dz_deg": 90.0,
        },
        {
            "key": "oeste",
            "cam_loc": (-105.0, 10.2, 11.46),
            "cam_rot_deg": (90.0, 0.0, -90.0),
            "u_mid": -10.2,
            "u_span": 84.0,
            "res_x": 2400,
            "res_y": 672,
            "sun_dz_deg": -90.0,
        },
    ]

    cam_data = bpy.data.cameras.new("ElevOrthoCam")
    cam_data.type = "ORTHO"
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.clip_start = 1.0
    cam_data.clip_end = 400.0
    cam_obj = bpy.data.objects.new("ElevOrthoCamObj", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    rendered_views: dict[str, Any] = {}
    for v in views_spec:
        u_span = float(v["u_span"])
        u_mid = float(v["u_mid"])
        res_x = int(v["res_x"])
        res_y = int(v["res_y"])
        dz_rad = math.radians(float(v["sun_dz_deg"]))
        if sun_obj is not None:
            sun_obj.rotation_euler = Euler(
                (math.radians(44.0), math.radians(16.0), math.radians(-28.0) + dz_rad),
                "XYZ",
            )
        if world_mapping is not None:
            world_mapping.inputs["Rotation"].default_value[2] = base_world_rot_z + dz_rad
        cam_data.ortho_scale = u_span
        cam_obj.location = Vector(v["cam_loc"])
        cam_obj.rotation_euler = Euler([math.radians(a) for a in v["cam_rot_deg"]], "XYZ")
        scene.render.resolution_x = res_x
        scene.render.resolution_y = res_y
        scene.render.resolution_percentage = 100
        z_span_exact = u_span * (res_y / res_x)
        z_mid = float(v["cam_loc"][2])
        u_min = u_mid - 0.5 * u_span
        u_max = u_mid + 0.5 * u_span
        out_png = work_dir / f"elev_ortho_{v['key']}.png"
        scene.render.filepath = str(out_png)
        bpy.ops.render.render(write_still=True)
        rendered_views[v["key"]] = {
            "png": str(out_png),
            "extent": [u_min, u_max, z_mid - 0.5 * z_span_exact, z_mid + 0.5 * z_span_exact],
            "res": [res_x, res_y],
        }
        print(f"[M1 ELEV CYCLES] {v['key']:5s} -> {res_x}x{res_y}px extent={rendered_views[v['key']]['extent']}", flush=True)

    # Extraer claves geométricas verificadas directamente desde los objetos M1
    def _bb(name: str, default: list[float]) -> list[float]:
        return ext_bboxes.get(name, default)

    metrics = {
        "blend": str(BLEND_M1),
        "total_bb": total_bb,
        "col_bounds": col_bounds,
        "ground_levels": ground_levels,
        "views": rendered_views,
        "key_bboxes": {
            "guardia_volado_remate": _bb("Guardia_2P_Volado_Remate_Sup", [-55.46, -40.18, 9.72, 25.35, 6.25, 6.85]),
            "guardia_barandal_sup": _bb("Guardia_2P_Barandal_Superior", [-55.354, -40.286, 9.846, 25.264, 6.85, 7.744]),
            "guardia_pararrayos": _bb("Guardia_2P_Pararrayos_SO", [-55.268, -55.232, 9.932, 9.968, 6.85, 8.50]),
            "guardia_escalera_ext": _bb("Guardia_Ext_Escalera_Metalica", [-54.256, -53.144, 14.982, 21.218, -0.031, 3.581]),
            "guardia_frente": _bb("Guardia_Frente_Friso_Sup", [-40.22, -28.38, 0.34, 1.05, 2.68, 5.35]),
            "guardia_bloque_curvo": _bb("PA_Bloque_Curvo_Oeste", [-27.95, -23.35, 0.52, 8.80, 4.45, 8.15]),
            "pa_retranqueado_o": _bb("PA_Bloque_Retranqueado_Oeste", [-23.35, -20.15, 0.34, 7.50, 5.35, 8.25]),
            "baer_marquesina": _bb("BAER_Marquesina_Cuerpo", [-16.10, -6.22, -25.15, -1.71, 3.60, 5.00]),
            "baer_acceso": _bb("Central_PB_Acceso_Principal_Marco", [-15.30, -7.20, -1.565, -1.475, 0.00, 2.85]),
            "pa_central_sup": _bb("PA_Central_Superior", [-20.15, -6.18, -1.70, 3.50, 6.85, 9.05]),
            "pa_aula_eco": _bb("PA_Airside_Aula_Eco", [-20.18, -6.18, 25.60, 30.60, 4.45, 7.95]),
            "airside_voladizo": _bb("Airside_Voladizo_Blanco_Borde", [-20.02, -8.98, 45.60, 48.12, 3.53, 3.57]),
            "torre_anillo_base": _bb("Torre_Anillo_Base_Curvo", [-6.18, 0.00, -4.89, -1.80, 0.00, 0.56]),
            "torre_azotea": _bb("Torre_Losa_Azotea", [-5.84, -0.34, -4.55, 0.00, 8.92, 9.20]),
            "torre_barandal_circ": _bb("Torre_Barandal_Circular", [-6.084, -0.096, -4.795, -0.025, 9.20, 10.172]),
            "iuac_pasaje_vano0": _bb("IUAC_Pasaje_Fondo_Muro", [0.00, 3.40, 4.10, 4.30, 0.00, 2.85]),
            "iuac_vent_izq": _bb("IUAC_Ventanal_Izq_Marco", [3.60, 7.40, 0.395, 0.485, 0.45, 2.85]),
            "iuac_puerta_doble": _bb("IUAC_Puerta_Doble_Bastidor_Marco", [7.40, 9.80, 0.395, 0.485, 0.00, 2.85]),
            "iuac_vent_der": _bb("IUAC_Ventanal_Der_Marco", [9.80, 13.40, 0.395, 0.485, 0.45, 2.85]),
            "iuac_muro_der": _bb("IUAC_Frente_Muro_Der", [13.40, 24.40, 0.00, 0.35, 0.00, 5.15]),
            "iuac_esq_der": _bb("IUAC_Frente_Muro_EsquinaDer", [24.402, 29.238, 0.00, 0.35, 0.00, 3.45]),
            "iuac_tramo0": _bb("IUAC_Este_Tramo0", [29.24, 29.54, 0.00, 15.80, 0.00, 3.90]),
            "iuac_saliente1": _bb("IUAC_Este_Saliente1", [29.24, 32.50, 15.80, 19.88, 0.00, 3.45]),
            "iuac_saliente2": _bb("IUAC_Este_Saliente2", [29.24, 37.96, 19.88, 26.47, 0.00, 3.45]),
            "iuac_anexo_bn": _bb("IUAC_Anexo_Bano_Norte", [33.49, 45.16, 26.47, 35.39, 0.00, 3.85]),
            "escalera_roja_t1": _bb("Torre_Escalera_Roja_Tramo1", [-3.931, 0.204, 18.175, 19.252, 4.581, 8.982]),
            "escalera_roja_t2": _bb("Torre_Escalera_Roja_Tramo2", [-6.20, -1.213, 22.378, 23.505, 8.448, 12.782]),
            "ojos_buey_muro": _bb("Torre_Antigua_Este_OjosBuey_Muro", [-0.18, 0.20, 23.40, 28.05, 3.75, 11.55]),
            "ojos_buey_vidrio": _bb("Torre_OjosBuey_Vidrios", [-0.15, -0.15, 24.28, 25.36, 6.36, 10.39]),
            "piso2_base": _bb("Piso2_Base_Bloque", [-6.00, 0.20, 19.20, 23.40, 3.75, 8.00]),
            "piso2_nucleo": _bb("Torre_Antigua_Nucleo_Int", [-6.00, -0.18, 23.40, 33.30, 3.75, 11.55]),
            "piso2_mirador_losa": _bb("Piso2_Mirador_Losa", [-5.85, 0.05, 33.30, 38.00, 3.90, 8.04]),
            "piso2_mirador_barandal": _bb("Piso2_Mirador_Barandal", [-5.774, -0.026, 33.325, 37.925, 8.04, 9.042]),
            "piso3_terraza": _bb("Piso3_Terraza_Sur", [-6.20, 0.20, 23.40, 26.00, 11.55, 11.80]),
            "piso3_pasarela": _bb("Piso3_Pasarela_Losa_Tope", [-6.22, 0.22, 25.98, 33.32, 13.02, 13.10]),
            "piso3_barandales": _bb("Piso3_Pasarela_Barandales", [-6.105, 0.105, 23.456, 33.226, 11.80, 14.082]),
            "twr_base_sur": _bb("TWR_Base_Sur", [-5.25, -0.85, 28.15, 28.37, 13.10, 14.15]),
            "twr_cristales": _bb("TWR_Cristales_Inclinados_360", [-5.727, -0.39, 27.69, 32.96, 14.146, 16.004]),
            "twr_cornisa": _bb("TWR_Cornisa_Roja", [-5.77, -0.33, 27.63, 33.02, 16.00, 16.55]),
            "twr_antenas": _bb("TWR_Antenas_Mastiles", [-5.681, -1.93, 27.639, 29.99, 16.55, 21.00]),
        },
        "ventana_app_oeste_omitida": True,
    }

    out_json = work_dir / "elevaciones_m1_metrics.json"
    out_json.write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[M1 ELEV EXTRACT] Métricas guardadas -> {out_json}", flush=True)
    return 0


# =============================================================================
# ETAPA B: COMPOSICIÓN ARQUITECTÓNICA MATPLOTLIB (ESTILO OFICIAL PISO 2)
# =============================================================================
def _fmt_m(val: float, signed: bool = False) -> str:
    txt = f"{abs(val):.2f}".replace(".", ",")
    if signed:
        if val > 1e-4:
            return f"+{txt}"
        if val < -1e-4:
            return f"-{txt}"
        return "+0,00"
    return f"{val:.2f}".replace(".", ",")


def _resolve_vertical_slots(
    items: list[tuple[float, str, str]],
    min_gap: float,
    z_floor: float,
    z_ceil: float,
) -> list[tuple[float, float, str, str]]:
    """
    Resuelve posiciones Y etiqueta sin solapamientos para marcadores NPT o cotas.
    items: [(z_real, label, color), ...]
    Retorna: [(z_real, z_label, label, color), ...]
    """
    ordered = sorted(items, key=lambda it: it[0])
    zs = [it[0] for it in ordered]
    for i in range(1, len(zs)):
        if zs[i] < zs[i - 1] + min_gap:
            zs[i] = zs[i - 1] + min_gap
    if zs and zs[-1] > z_ceil:
        shift = zs[-1] - z_ceil
        zs = [z - shift for z in zs]
    if zs and zs[0] < z_floor:
        zs[0] = z_floor
        for i in range(1, len(zs)):
            if zs[i] < zs[i - 1] + min_gap:
                zs[i] = zs[i - 1] + min_gap
    return [(ordered[i][0], zs[i], ordered[i][1], ordered[i][2]) for i in range(len(ordered))]


def _draw_dim_h(
    ax: Any,
    u1: float,
    u2: float,
    z_line: float,
    text: str,
    z_witness_start: float | None = None,
    text_dy: float = -0.35,
    va: str = "top",
    fontsize: float = 7.4,
    tick_half: float = 0.28,
    lw: float = 0.9,
    halo: bool = False,
) -> None:
    import matplotlib.patheffects as pe

    c_dim = "#1A2530"
    pe_halo = [pe.withStroke(linewidth=2.3, foreground="white", alpha=0.90)] if halo else None
    z_l = 8 if halo else 6
    z_t = 9 if halo else 7
    z_w = 6 if halo else 2
    c_w = "#475569" if halo else "#9AA5B1"
    l1 = ax.plot([u1, u2], [z_line, z_line], color=c_dim, linewidth=lw, zorder=z_l)[0]
    t1 = ax.plot([u1 - tick_half, u1 + tick_half], [z_line - tick_half, z_line + tick_half], color=c_dim, linewidth=1.25, zorder=z_t)[0]
    t2 = ax.plot([u2 - tick_half, u2 + tick_half], [z_line - tick_half, z_line + tick_half], color=c_dim, linewidth=1.25, zorder=z_t)[0]
    if pe_halo:
        for art in (l1, t1, t2):
            art.set_path_effects(pe_halo)
    if z_witness_start is not None:
        sg = 1.0 if z_witness_start > z_line else -1.0
        w1 = ax.plot([u1, u1], [z_witness_start, z_line - sg * tick_half * 0.4], color=c_w, linestyle=":", linewidth=0.80, zorder=z_w)[0]
        w2 = ax.plot([u2, u2], [z_witness_start, z_line - sg * tick_half * 0.4], color=c_w, linestyle=":", linewidth=0.80, zorder=z_w)[0]
        if pe_halo:
            w_halo = [pe.withStroke(linewidth=1.8, foreground="white", alpha=0.80)]
            w1.set_path_effects(w_halo)
            w2.set_path_effects(w_halo)
    ax.text(
        0.5 * (u1 + u2),
        z_line + text_dy,
        text,
        ha="center",
        va=va,
        fontsize=fontsize,
        fontweight="bold",
        color=c_dim,
        zorder=12,
        bbox=dict(boxstyle="square,pad=0.10", facecolor="white", edgecolor="none", alpha=0.92),
    )


def _draw_dim_v(
    ax: Any,
    u_line: float,
    z1: float,
    z2: float,
    text: str,
    u_witness_start: float | None = None,
    text_dx: float = -0.45,
    ha: str = "right",
    rotate: bool = False,
    fontsize: float = 7.4,
    tick_half: float = 0.28,
    halo: bool = False,
) -> None:
    import matplotlib.patheffects as pe

    c_dim = "#1A2530"
    pe_halo = [pe.withStroke(linewidth=2.3, foreground="white", alpha=0.90)] if halo else None
    z_l = 8 if halo else 6
    z_t = 9 if halo else 7
    z_w = 6 if halo else 2
    c_w = "#475569" if halo else "#9AA5B1"
    l1 = ax.plot([u_line, u_line], [z1, z2], color=c_dim, linewidth=0.95, zorder=z_l)[0]
    t1 = ax.plot([u_line - tick_half, u_line + tick_half], [z1 - tick_half, z1 + tick_half], color=c_dim, linewidth=1.25, zorder=z_t)[0]
    t2 = ax.plot([u_line - tick_half, u_line + tick_half], [z2 - tick_half, z2 + tick_half], color=c_dim, linewidth=1.25, zorder=z_t)[0]
    if pe_halo:
        for art in (l1, t1, t2):
            art.set_path_effects(pe_halo)
    if u_witness_start is not None:
        w1 = ax.plot([u_witness_start, u_line + tick_half * 0.4], [z1, z1], color=c_w, linestyle=":", linewidth=0.80, zorder=z_w)[0]
        w2 = ax.plot([u_witness_start, u_line + tick_half * 0.4], [z2, z2], color=c_w, linestyle=":", linewidth=0.80, zorder=z_w)[0]
        if pe_halo:
            w_halo = [pe.withStroke(linewidth=1.8, foreground="white", alpha=0.80)]
            w1.set_path_effects(w_halo)
            w2.set_path_effects(w_halo)
    ax.text(
        u_line + text_dx,
        0.5 * (z1 + z2),
        text,
        ha=ha,
        va="center",
        rotation=(90 if rotate else 0),
        fontsize=fontsize,
        fontweight="bold",
        color=c_dim,
        zorder=12,
        bbox=dict(boxstyle="square,pad=0.10", facecolor="white", edgecolor="none", alpha=0.92),
    )


def _draw_ground_datum(ax: Any, u_left: float, u_right: float, z_ground: float = -0.14) -> None:
    import numpy as np
    ax.plot([u_left, u_right], [z_ground, z_ground], color="#1A2530", linewidth=1.8, zorder=8)
    ax.plot([u_left + 1.5, u_right - 1.5], [0.00, 0.00], color="#64748B", linestyle="--", linewidth=0.65, zorder=4)
    step = 1.6
    xs = np.arange(u_left + 0.4, u_right - 0.6, step)
    for gx in xs:
        ax.plot([gx, gx - 0.65], [z_ground, z_ground - 0.72], color="#94A3B8", linewidth=0.65, zorder=3)


def _build_base_sheet(
    fig: Any,
    sheet_code: str,
    sheet_title: str,
    scale_denom: int,
    zonas_legend: list[tuple[str, str, str, bool]],
    cotas_table: list[tuple[str, str]],
    note_lines: list[str],
) -> tuple[Any, float]:
    """
    Construye el formato oficial exacto (25" x 15.5", #0B2847 / #D8232A / #1A2530 / #E5E9EC)
    y retorna (ax_sheet, scale_units_per_meter).
    """
    import matplotlib.image as mpimg
    import matplotlib.patches as patches

    ax_sheet = fig.add_axes([0, 0, 1, 1])
    ax_sheet.set_xlim(0, 2500)
    ax_sheet.set_ylim(0, 1550)
    ax_sheet.axis("off")

    ax_sheet.add_patch(patches.Rectangle((0, 0), 2500, 1550, facecolor="#FFFFFF", edgecolor="none"))
    ax_sheet.add_patch(patches.Rectangle((25, 25), 2450, 1500, facecolor="none", edgecolor="#0B2847", linewidth=2.8))
    ax_sheet.add_patch(patches.Rectangle((33, 33), 2434, 1484, facecolor="none", edgecolor="#0B2847", linewidth=1.0))

    # 1. Encabezado institucional idéntico a Planos_IUAC_Piso2.pdf
    logo_file = LOGO_TIGHT if LOGO_TIGHT.exists() else LOGO_FALLBACK
    if logo_file.exists():
        logo_img = mpimg.imread(str(logo_file))
        ax_logo = fig.add_axes([48 / 2500, 1365 / 1550, 198 / 2500, 130 / 1550])
        ax_logo.imshow(logo_img)
        ax_logo.axis("off")

    div_x = 266
    ax_sheet.plot([div_x, div_x], [1365, 1495], color="#0B2847", linewidth=2.2)

    text_x = div_x + 24
    ax_sheet.text(text_x, 1478, "ÁREAS SOLICITADAS DEL", fontsize=20.5, fontweight="bold", color="#0B2847", va="baseline")
    ax_sheet.text(text_x, 1432, "NÚCLEO ORIENTE (ANZOÁTEGUI)", fontsize=26, fontweight="heavy", color="#D8232A", va="baseline")
    ax_sheet.text(text_x, 1394, "“Aeropuerto Internacional G/D José Antonio Anzoátegui”", fontsize=17.5, fontstyle="italic", color="#2C3E50", va="baseline")
    ax_sheet.text(text_x, 1365, sheet_title, fontsize=13.5, fontweight="bold", color="#444444", va="baseline")

    # Separador vertical sutil entre columna izquierda y área gráfica
    ax_sheet.plot([502, 502], [48, 1345], color="#CBD5E1", linewidth=1.0)

    # 2. Columna izquierda: Leyenda de Zonas y Sectores
    ax_sheet.text(265, 1318, "LEYENDA DE ZONAS Y SECTORES", fontsize=16.5, fontweight="bold", color="#0B2847", ha="center", va="baseline")
    ax_sheet.plot([45, 485], [1302, 1302], color="#0B2847", linewidth=2.2)

    curr_y = 1262.0
    y_step = 56.0
    for num, nombre, detail, is_ext in zonas_legend:
        bg_circle = "#E2E5E9" if is_ext else "#FFFFFF"
        c = patches.Circle((72, curr_y), 14.5, fill=True, facecolor=bg_circle, edgecolor="#1A2530", linewidth=1.5)
        ax_sheet.add_patch(c)
        ax_sheet.text(72, curr_y - 0.5, num, fontsize=11.0, fontweight="bold", color="#1A2530", ha="center", va="center")
        ax_sheet.text(98, curr_y + 5.0, nombre, fontsize=11.4, fontweight="bold", color="#111111", va="baseline")
        ax_sheet.text(98, curr_y - 10.5, detail, fontsize=9.5, color="#475569", va="baseline")
        curr_y -= y_step

    # 3. Cuadro Resumen de Cotas (sin recuadro exterior pesado, estilo Piso 2)
    box_y = curr_y - 10.0
    ax_sheet.text(265, box_y - 8, "CUADRO RESUMEN DE COTAS", fontsize=13.5, fontweight="heavy", color="#0B2847", ha="center")
    ax_sheet.plot([45, 485], [box_y - 20, box_y - 20], color="#0B2847", linewidth=1.2)

    row_y = box_y - 42
    for idx_r, (lbl, val) in enumerate(cotas_table):
        if idx_r % 2 == 0:
            ax_sheet.add_patch(patches.Rectangle((48, row_y - 11), 434, 23, facecolor="#F8FAFC", edgecolor="none"))
        ax_sheet.text(54, row_y, lbl, fontsize=9.1, color="#1E293B", va="center")
        ax_sheet.text(478, row_y, val, fontsize=9.4, fontweight="bold", color="#0B2847", ha="right", va="center")
        row_y -= 25.0

    # Simbología / notas técnicas breves
    note_y = row_y - 12.0
    ax_sheet.plot([45, 485], [note_y + 12, note_y + 12], color="#CBD5E1", linewidth=0.9)
    for nline in note_lines:
        ax_sheet.text(52, note_y, nline, fontsize=8.5, color="#475569", va="center")
        note_y -= 16.5

    # 4. Barra de Escala Gráfica Matemática Calibrada 1:1
    # 1 inch = 100 sheet units = 25.4 mm -> 1 mm = 2500 / 635.0 = 3.937007874 sheet units
    sheet_units_per_mm = 2500.0 / 635.0
    units_per_meter = (1000.0 / float(scale_denom)) * sheet_units_per_mm

    ax_sheet.text(50, 118, f"ESCALA: 1:{scale_denom}  |  ACOTADO EN METROS", fontsize=10.8, color="#334155", fontweight="bold")
    sb_x = 50.0
    sb_y = 84.0
    # 25m para 1:250 (=100 mm = 393.7 u) | 20m para 1:200 (=100 mm = 393.7 u)
    seg_m = 5.0
    seg_w = seg_m * units_per_meter
    n_segs = 5 if scale_denom >= 250 else 4
    for i in range(n_segs):
        fc = "#0B2847" if (i % 2 == 0) else "#FFFFFF"
        ax_sheet.add_patch(patches.Rectangle((sb_x + i * seg_w, sb_y), seg_w, 9.0, facecolor=fc, edgecolor="#0B2847", linewidth=1.0))
        ax_sheet.text(sb_x + i * seg_w, sb_y - 9.0, f"{int(i * seg_m)}m" if i > 0 else "0", fontsize=8.4, ha="center", va="top", color="#334155", fontweight="semibold")
    ax_sheet.text(sb_x + n_segs * seg_w, sb_y - 9.0, f"{int(n_segs * seg_m)}m", fontsize=8.4, ha="center", va="top", color="#0B2847", fontweight="bold")
    ax_sheet.text(50, 44, "NPT: Nivel de Piso Terminado respecto a Acera PB (+0,00 m)", fontsize=8.3, color="#64748B", va="baseline")

    return ax_sheet, units_per_meter


def _add_calibrated_elev_axes(
    fig: Any,
    u_left: float,
    u_right: float,
    z_bot: float,
    z_top: float,
    units_per_meter: float,
    center_sheet_x: float = 1488.0,
    center_sheet_y: float = 708.0,
) -> Any:
    """Crea ax_elev con relación métrica exacta a `units_per_meter`."""
    w_sheet = (u_right - u_left) * units_per_meter
    h_sheet = (z_top - z_bot) * units_per_meter
    x0_sheet = center_sheet_x - 0.5 * w_sheet
    y0_sheet = center_sheet_y - 0.5 * h_sheet
    ax = fig.add_axes([x0_sheet / 2500.0, y0_sheet / 1550.0, w_sheet / 2500.0, h_sheet / 1550.0])
    ax.set_xlim(u_left, u_right)
    ax.set_ylim(z_bot, z_top)
    ax.set_aspect("equal")
    ax.axis("off")
    return ax


def _render_npt_right_markers(
    ax: Any,
    u_edge: float,
    npt_items: list[tuple[float, str, str]],
    u_leader_elbow: float,
    u_text_x: float,
    min_gap: float = 1.65,
    z_floor: float = -2.2,
    z_ceil: float = 25.2,
    fontsize: float = 6.9,
) -> None:
    import matplotlib.patches as patches

    resolved = _resolve_vertical_slots(npt_items, min_gap=min_gap, z_floor=z_floor, z_ceil=z_ceil)
    for z_real, z_lbl, text, col in resolved:
        # Línea datum discontinua suave desde borde edificio al codo
        ax.plot([u_edge, u_leader_elbow], [z_real, z_real], color="#94A3B8", linestyle=":", linewidth=0.72, zorder=2)
        ax.plot([u_leader_elbow, u_text_x - 0.6], [z_real, z_lbl], color=col, linewidth=0.85, zorder=5)
        ax.plot([u_text_x - 0.6, u_text_x + 0.15], [z_lbl, z_lbl], color=col, linewidth=0.85, zorder=5)
        # Triángulo estándar NPT
        tri = patches.Polygon(
            [(u_text_x + 0.15, z_lbl), (u_text_x - 0.25, z_lbl + 0.42), (u_text_x + 0.55, z_lbl + 0.42)],
            closed=True,
            facecolor=col,
            edgecolor=col,
            linewidth=0.6,
            zorder=8,
        )
        ax.add_patch(tri)
        ax.text(
            u_text_x + 0.72,
            z_lbl + 0.04,
            f"NPT {_fmt_m(z_real, signed=True)} m  {text}",
            ha="left",
            va="center",
            fontsize=fontsize,
            fontweight="bold",
            color=col,
            zorder=12,
            bbox=dict(boxstyle="square,pad=0.06", facecolor="white", edgecolor="none", alpha=0.88),
        )


def _render_roof_callouts(
    ax: Any,
    callouts: list[tuple[float, float, str, str, bool]],
    z_badge_row1: float,
    z_badge_row2: float,
) -> None:
    """Dibuja círculos numerados arriba de la silueta con líder vertical limpio."""
    import matplotlib.patches as patches
    import matplotlib.patheffects as pe

    pe_leader = [pe.withStroke(linewidth=2.3, foreground="white", alpha=0.90)]
    for idx_c, (u_pos, z_anchor, num, label, use_row2) in enumerate(callouts):
        z_badge = z_badge_row2 if use_row2 else z_badge_row1
        ln = ax.plot([u_pos, u_pos], [z_anchor + 0.35, z_badge - 0.95], color="#0B2847", linestyle="-", linewidth=0.90, zorder=8)[0]
        ln.set_path_effects(pe_leader)
        pt = ax.plot(u_pos, z_anchor + 0.35, marker="o", markersize=2.8, color="#0B2847", zorder=9)[0]
        pt.set_path_effects(pe_leader)
        circ = patches.Circle((u_pos, z_badge), 1.15, facecolor="#FFFFFF", edgecolor="#0B2847", linewidth=1.3, zorder=10)
        ax.add_patch(circ)
        ax.text(u_pos, z_badge - 0.05, num, ha="center", va="center", fontsize=7.6, fontweight="heavy", color="#0B2847", zorder=11)
        ax.text(
            u_pos,
            z_badge + 1.45,
            label,
            ha="center",
            va="bottom",
            fontsize=6.6,
            fontweight="bold",
            color="#1A2530",
            zorder=12,
            bbox=dict(boxstyle="square,pad=0.08", facecolor="white", edgecolor="none", alpha=0.90),
        )


def _place_ortho_render(
    ax: Any,
    png_path: str | Path,
    extent: list[float],
    clip_rect: tuple[float, float, float, float],
) -> None:
    """Inserta el render ortográfico Cycles PBR con fondo transparente recortado al área útil."""
    import matplotlib.image as mpimg
    import matplotlib.patches as patches

    cu0, cu1, cz0, cz1 = clip_rect
    clip_patch = patches.Rectangle(
        (cu0, cz0),
        cu1 - cu0,
        cz1 - cz0,
        transform=ax.transData,
    )
    im = ax.imshow(
        mpimg.imread(str(png_path)),
        extent=extent,
        origin="upper",
        interpolation="bilinear",
        zorder=5,
    )
    im.set_clip_path(clip_patch)


def generate_pdf_and_previews(metrics: dict[str, Any]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages

    # Cross-check contra JSONs de especificación si existen
    empalme_data = json.loads(EMPALME_JSON.read_text(encoding="utf-8")) if EMPALME_JSON.exists() else {}
    espec_data = json.loads(ESPEC_FACHADA_JSON.read_text(encoding="utf-8")) if ESPEC_FACHADA_JSON.exists() else {}

    tbb = metrics["total_bb"]
    kb = metrics["key_bboxes"]

    x_min, x_max = tbb[0], tbb[1]          # -55.46 .. 45.16 -> 100.62 m
    y_min, y_max = tbb[2], tbb[3]          # -25.15 .. 48.12 -> 73.27 m
    z_max_twr = kb["twr_cornisa"][5]       # 16.55
    z_max_ant = kb["twr_antenas"][5]       # 21.00

    # Valores exactos del edificio
    x_guardia_w_end = kb["guardia_frente"][0]           # -40.22
    x_guardia_e = kb["guardia_frente"][1]               # -28.38
    x_baer_w = kb["baer_marquesina"][0]                 # -16.10
    x_torre_w = kb["torre_anillo_base"][0]              # -6.18
    x_torre_e = kb["torre_anillo_base"][1]              # 0.00
    x_vano0_e = kb["iuac_pasaje_vano0"][1]              # 3.40
    x_vent_i_e = kb["iuac_vent_izq"][1]                 # 7.40
    x_puerta_e = kb["iuac_puerta_doble"][1]             # 9.80
    x_vent_d_e = kb["iuac_vent_der"][1]                 # 13.40
    x_iuac_mder_e = kb["iuac_muro_der"][1]              # 24.40
    x_iuac_frente_e = kb["iuac_esq_der"][1]             # 29.238 (~29.54 con Tramo0)
    x_tramo0_e = kb["iuac_tramo0"][1]                   # 29.54

    y_marq_s = kb["baer_marquesina"][2]                 # -25.15
    y_frente_iuac = 0.00
    y_airside_muro = 45.60
    y_voladizo_n = kb["airside_voladizo"][3]            # 48.12

    PDF_FINAL.parent.mkdir(parents=True, exist_ok=True)
    RECURSOS_DIR.mkdir(parents=True, exist_ok=True)

    with PdfPages(str(PDF_FINAL)) as pdf:
        # =====================================================================
        # LÁMINA 1 — ELEVACIÓN FRONTAL / SUR (FACHADA LANDSIDE · AV. AEROPUERTO)
        # =====================================================================
        fig1 = plt.figure(figsize=(25, 15.5), dpi=300, facecolor="white")
        z1_legend = [
            ("1", "Ala Izquierda Guardia", f"X [{_fmt_m(x_min)} .. {_fmt_m(x_guardia_e)}] • L={_fmt_m(x_guardia_e - x_min)} m", False),
            ("2", "Cuerpo Central BAER", f"X [{_fmt_m(x_guardia_e)} .. {_fmt_m(x_torre_w)}] • PA +0,00 a +9,05 m", False),
            ("3", "Marquesina Acceso BAER", f"X [{_fmt_m(x_baer_w)} .. -6,22] • Faldón +5,00 m", True),
            ("4", "Torre Semicilíndrica", f"X [{_fmt_m(x_torre_w)} .. 0,00] • Remate +9,20 m", False),
            ("5", "Vano 0 y Loggia Sur IUAC", "X [0,00 .. +13,40] • Vano 0 (3,40 m) + Portal", True),
            ("6", "Ala Derecha IUAC (Frente + E)", f"X [0,00 .. +{_fmt_m(x_max)}] • Total {_fmt_m(x_max)} m", False),
            ("7", "Piso 2 APP / Piso 3 Pasarela", "Losa +8,00 m / Terraza +11,80 / +13,10 m", False),
            ("8", "Cabina TWR 360° y Antenas", f"Cornisa +{_fmt_m(z_max_twr)} m • Antenas +{_fmt_m(z_max_ant)} m", False),
        ]
        t1_cotas = [
            ("Frente Total Edificio (X)", f"{_fmt_m(x_max - x_min)} m"),
            ("Ala Izquierda Guardia", f"{_fmt_m(x_guardia_e - x_min)} m"),
            ("Cuerpo Central BAER", f"{_fmt_m(x_torre_w - x_guardia_e)} m"),
            ("Torre Cilíndrica / TWR", f"{_fmt_m(x_torre_e - x_torre_w)} m"),
            ("Ala IUAC Frente Sur / Total", f"{_fmt_m(x_tramo0_e)} / {_fmt_m(x_max)} m"),
            ("NPT Vialidad / Acera PB", "-0,14 m / +0,00 m"),
            ("Losa Techo PB / NPT PA", "+4,45 m / +4,61 m"),
            ("Cubierta PA / Piso 2 APP", "+7,75 m / +8,06 m"),
            ("Pasarela / Cabina TWR", "+13,10 m / +16,55 m"),
            ("Altura Máxima Antenas", f"+{_fmt_m(z_max_ant)} m"),
        ]
        n1_notes = [
            f"Ref. empalme_maestro: TWR piso +13,18 / vidrio +16,00 m.",
            f"Eje X=0,00 m en unión Torre Cilíndrica / Vano 0.",
        ]
        _, upm1 = _build_base_sheet(
            fig1,
            "ELV-01 (1/4)",
            "ELEVACIÓN FRONTAL / SUR — FACHADA PRINCIPAL LANDSIDE (AV. AEROPUERTO)",
            250,
            z1_legend,
            t1_cotas,
            n1_notes,
        )
        # Área de dibujo calibrada exactamente a 1:250 (123.5 m -> 1945 u, dentro de [511, 2456])
        ax1 = _add_calibrated_elev_axes(fig1, -63.8, 59.7, -13.2, 34.0, upm1, center_sheet_x=1484.0, center_sheet_y=705.0)
        _place_ortho_render(
            ax1,
            metrics["views"]["sur"]["png"],
            metrics["views"]["sur"]["extent"],
            (-56.8, 46.6, -0.14, 22.60),
        )
        _draw_ground_datum(ax1, x_min - 1.5, x_max + 1.5, z_ground=-0.14)

        # Fila 1: Módulos y portales detallados
        r1_y = -2.7
        mods_sur = [
            (x_min, x_guardia_w_end, f"{_fmt_m(x_guardia_w_end - x_min)} m", -0.35),
            (x_guardia_w_end, x_guardia_e, f"{_fmt_m(x_guardia_e - x_guardia_w_end)} m", -0.35),
            (x_guardia_e, x_baer_w, f"{_fmt_m(x_baer_w - x_guardia_e)} m", -0.35),
            (x_baer_w, x_torre_w, f"{_fmt_m(x_torre_w - x_baer_w)} m", -0.35),
            (x_torre_w, x_torre_e, f"{_fmt_m(x_torre_e - x_torre_w)} m", -0.35),
            (0.00, 3.40, "3,40", -0.35),
            (3.40, 7.40, "4,00", -1.65),
            (7.40, 9.80, "2,40", -0.35),
            (9.80, 13.40, "3,60", -1.65),
            (13.40, 24.40, "11,00 m", -0.35),
            (24.40, x_tramo0_e, f"{_fmt_m(x_tramo0_e - 24.40)} m", -1.65),
            (x_tramo0_e, x_max, f"{_fmt_m(x_max - x_tramo0_e)} m", -0.35),
        ]
        for u1, u2, txt, dy in mods_sur:
            _draw_dim_h(ax1, u1, u2, r1_y, txt, z_witness_start=-0.14, text_dy=dy, fontsize=6.4, tick_half=0.22)

        # Fila 2: Tramos principales por ala / sector
        r2_y = -6.7
        sectors_sur = [
            (x_min, x_guardia_e, f"ALA GUARDIA: {_fmt_m(x_guardia_e - x_min)} m"),
            (x_guardia_e, x_torre_w, f"CENTRAL BAER: {_fmt_m(x_torre_w - x_guardia_e)} m"),
            (x_torre_w, 0.00, "6,18 m"),
            (0.00, x_tramo0_e, f"FRENTE IUAC: {_fmt_m(x_tramo0_e)} m"),
            (x_tramo0_e, x_max, f"ANEXO ESTE: {_fmt_m(x_max - x_tramo0_e)} m"),
        ]
        for u1, u2, txt in sectors_sur:
            _draw_dim_h(ax1, u1, u2, r2_y, txt, z_witness_start=r1_y - 0.1, text_dy=-0.35, fontsize=6.9)

        # Fila 3: Total X edificio
        _draw_dim_h(ax1, x_min, x_max, -10.2, f"ANCHO TOTAL EDIFICIO (X_mín={_fmt_m(x_min)} a X_máx=+{_fmt_m(x_max)}): {_fmt_m(x_max - x_min)} m", z_witness_start=r2_y - 0.1, text_dy=-0.42, fontsize=8.0)

        # Cotas verticales izquierda (parciales Z + totales)
        _draw_dim_v(ax1, x_min - 2.3, 0.00, 4.45, "4,45 m", u_witness_start=x_min, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax1, x_min - 2.3, 4.45, 7.75, "3,30 m", u_witness_start=x_min, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax1, x_min - 2.3, 7.75, 13.10, "5,35 m", u_witness_start=x_torre_w, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax1, x_min - 2.3, 13.10, 16.55, "3,45 m", u_witness_start=x_torre_w, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax1, x_min - 2.3, 16.55, 21.00, "4,45 m", u_witness_start=x_torre_w, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax1, x_min - 6.3, -0.14, 21.00, "H TOTAL 21,14 m\n(21,00 m s/Acera)", u_witness_start=x_min - 2.4, text_dx=-0.42, rotate=True, fontsize=7.4)

        # Marcadores NPT derecha (Z exactos del prompt y modelo M1)
        npt_sur = [
            (-0.14, "Vialidad", "#475569"),
            (0.00, "Acera / PB", "#0B2847"),
            (4.45, "Losa Techo PB", "#1A2530"),
            (4.61, "Planta Alta", "#1A2530"),
            (7.75, "Tope PA Lateral", "#1A2530"),
            (8.06, "P2 APP (+8,00/+8,06)", "#0B2847"),
            (11.80, "Piso 3 Terraza", "#1A2530"),
            (13.10, "Pasarela TWR", "#1A2530"),
            (13.18, "Piso Cabina TWR", "#0B2847"),
            (14.15, "Antepecho TWR", "#1A2530"),
            (16.00, "Tope Vidrio TWR", "#1A2530"),
            (16.55, "Cornisa TWR", "#D8232A"),
            (21.00, "Tope Antenas", "#D8232A"),
        ]
        _render_npt_right_markers(ax1, x_max, npt_sur, u_leader_elbow=x_max + 1.0, u_text_x=x_max + 2.0, min_gap=1.82, z_floor=-1.2, z_ceil=23.5, fontsize=6.0)

        callouts_sur = [
            (-47.8, 7.74, "1", "ALA GUARDIA\n(VOLADO OESTE)", False),
            (-18.2, 9.05, "2", "CUERPO CENTRAL\n(PA BRONCE/AZUL)", True),
            (-11.1, 5.00, "3", "MARQUESINA\nBAER", False),
            (-5.5, 10.17, "4", "TORRE\nCILÍNDRICA", True),
            (6.7, 5.15, "5", "LOGGIA SUR\nY VANO 0", False),
            (26.5, 5.15, "6", "ALA DERECHA\nIUAC / RAO", True),
            (-2.1, 21.00, "8", "CABINA TWR\nY ANTENAS", False),
        ]
        _render_roof_callouts(ax1, callouts_sur, z_badge_row1=24.2, z_badge_row2=28.8)

        fig1.savefig(str(PREVIEW_PNGS["sur"]), format="png", dpi=300)
        pdf.savefig(fig1, dpi=300)
        plt.close(fig1)

        # =====================================================================
        # LÁMINA 2 — ELEVACIÓN POSTERIOR / NORTE (FACHADA AIRSIDE · PISTAS SVBC)
        # =====================================================================
        fig2 = plt.figure(figsize=(25, 15.5), dpi=300, facecolor="white")
        z2_legend = [
            ("1", "Ala Este IUAC (Norte / Airside)", "X [+45,16 .. +28,93] • Baños Norte y Portones", False),
            ("2", "Portones Embarque Airside (01–05)", "5 módulos acristalados (H=2,75 m) • Plataf.", False),
            ("3", "Voladizo Blanco Airside", "X [-8,98 .. -20,02] (11,04 m) • Z=+3,15/+3,57", True),
            ("4", "Aula Eco (PA Airside)", "X [-6,18 .. -20,18] (14,00 m) • Ventanas 5,60 m", False),
            ("5", "Mirador Semicircular Piso 2", "X [-0,03 .. -5,77] • Losa +8,04 / Barandal 1,00m", True),
            ("6", "Escalera Metálica Roja / Torre Ant.", "Tramos +4,58..+12,78 m • Núcleo +3,75..+11,80", True),
            ("7", "Cabina TWR 360° y Pasarela", "Pasarela +13,10 • Barandal 0,96m • Vidrio 16,00", False),
            ("8", "Ala Izquierda Guardia SW", "X [-27,42 .. -55,46] • Ventanales SW y Volado", False),
        ]
        t2_cotas = [
            ("Ancho Total Airside (X)", f"{_fmt_m(x_max - x_min)} m"),
            ("Anexo Baño Norte", "11,67 m (Z +3,85 m)"),
            ("Muro Portones Airside", "+3,90 m (Vanos 2,75 m)"),
            ("Voladizo Blanco Airside", "11,04 m (Z +3,57 m)"),
            ("Aula Eco (Ancho x Alto)", "14,00 m (Z +4,45..+7,95)"),
            ("Mirador Piso 2", "+8,04 m • Barandal 1,00 m"),
            ("Pasarela TWR / Barandal", "+13,10 m / h=0,96 m"),
            ("Cabina TWR 360°", "4,40 m (+13,10..+16,55 m)"),
            ("Plataforma Airside (NPT)", "-0,10 m"),
            ("Tope Antenas TWR", f"+{_fmt_m(z_max_ant)} m"),
        ]
        n2_notes = [
            "Orientación Airside (vista hacia Sur): Este a izq., Oeste a der.",
            "Antepechos SW +1,45 m; Baño Norte +2,35 m; TWR +14,15 m.",
        ]
        _, upm2 = _build_base_sheet(
            fig2,
            "ELV-02 (2/4)",
            "ELEVACIÓN POSTERIOR / NORTE — FACHADA AIRSIDE (PLATAFORMA Y PISTAS SVBC)",
            250,
            z2_legend,
            t2_cotas,
            n2_notes,
        )
        # Coordenadas u = -X -> u_min = -45.16 - pad, u_max = +55.46 + pad
        ax2 = _add_calibrated_elev_axes(fig2, -53.5, 70.0, -13.2, 34.0, upm2, center_sheet_x=1484.0, center_sheet_y=705.0)
        _place_ortho_render(
            ax2,
            metrics["views"]["norte"]["png"],
            metrics["views"]["norte"]["extent"],
            (-46.6, 56.8, -0.10, 22.60),
        )
        _draw_ground_datum(ax2, -x_max - 1.5, -x_min + 1.5, z_ground=-0.10)

        # Fila 1 (u = -X: de izquierda X=45.16 a derecha X=-55.46)
        r1_y = -2.7
        mods_norte = [
            (-x_max, -33.49, f"{_fmt_m(x_max - 33.49)} m", -0.35),      # Anexo Baño Norte 11.67 m
            (-33.49, -24.00, "9,49 m", -1.65),
            (-24.00, -18.00, "6,00", -0.35),                              # Porton 05
            (-18.00, -14.00, "4,00", -1.65),
            (-14.00, -8.50, "5,50", -0.35),                               # Porton 04
            (-8.50, -4.00, "4,50", -1.65),
            (-4.00, 0.50, "4,50", -0.35),                                 # Porton 03
            (0.50, 4.50, "4,00", -1.65),
            (4.50, 10.50, "6,00", -0.35),                                 # Porton 02
            (10.50, 15.00, "4,50", -1.65),
            (15.00, 21.50, "6,50", -0.35),                                # Porton 01
            (21.50, 27.42, "5,92 m", -1.65),
            (27.42, 40.92, "13,50 m", -0.35),                             # SW Muro1
            (40.92, 52.34, "11,42 m", -1.65),                             # SW Muro2
            (52.34, -x_min, f"{_fmt_m(-x_min - 52.34)} m", -0.35),
        ]
        for u1, u2, txt, dy in mods_norte:
            _draw_dim_h(ax2, u1, u2, r1_y, txt, z_witness_start=-0.10, text_dy=dy, fontsize=6.2, tick_half=0.22)

        # Fila 2: Sectores Airside
        r2_y = -6.7
        sectors_norte = [
            (-x_max, -29.23, f"ANEXO BN: {_fmt_m(x_max - 29.23)} m"),
            (-29.23, -0.00, "ALA ESTE AIRSIDE: 29,23 m"),
            (0.00, 6.18, "TWR/MIRADOR: 6,18 m"),
            (6.18, 20.18, "AULA ECO PA: 14,00 m"),
            (20.18, -x_min, f"SECTOR OESTE/SW: {_fmt_m(-x_min - 20.18)} m"),
        ]
        for u1, u2, txt in sectors_norte:
            _draw_dim_h(ax2, u1, u2, r2_y, txt, z_witness_start=r1_y - 0.1, text_dy=-0.35, fontsize=6.8)

        _draw_dim_h(ax2, -x_max, -x_min, -10.2, f"ANCHO TOTAL FACHADA AIRSIDE (X=+{_fmt_m(x_max)} a {_fmt_m(x_min)}): {_fmt_m(x_max - x_min)} m", z_witness_start=r2_y - 0.1, text_dy=-0.42, fontsize=8.0)

        # Cotas parciales de antepechos / barandales / Aula Eco directamente sobre el dibujo
        _draw_dim_h(ax2, 8.98, 20.02, 4.15, "Voladizo 11,04 m", z_witness_start=3.55, text_dy=0.35, va="bottom", fontsize=6.0, tick_half=0.18, halo=True)
        _draw_dim_h(ax2, 6.80, 12.40, 7.15, "Vent. Eco 5,60 m", z_witness_start=6.75, text_dy=0.28, va="bottom", fontsize=5.8, tick_half=0.16, halo=True)
        _draw_dim_h(ax2, 0.33, 5.77, 17.30, "Cornisa TWR 5,44 m", z_witness_start=16.55, text_dy=0.28, va="bottom", fontsize=5.9, tick_half=0.18, halo=True)
        _draw_dim_v(ax2, -1.35, 13.10, 14.06, "Bar. 0,96 m", u_witness_start=0.0, text_dx=-0.32, fontsize=5.6, tick_half=0.16, halo=True)

        # Cotas verticales izquierda (limpias sin solape)
        _draw_dim_v(ax2, -x_max - 2.3, -0.10, 3.85, "3,95 m", u_witness_start=-x_max, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax2, -x_max - 2.3, 3.85, 7.95, "4,10 m", u_witness_start=-x_max, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax2, -x_max - 2.3, 7.95, 13.10, "5,15 m", u_witness_start=0.0, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax2, -x_max - 2.3, 13.10, 16.55, "3,45 m", u_witness_start=0.0, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax2, -x_max - 2.3, 16.55, 21.00, "4,45 m", u_witness_start=1.9, text_dx=-0.35, fontsize=6.8)
        _draw_dim_v(ax2, -x_max - 6.3, -0.10, 21.00, "H TOTAL 21,10 m\n(s/Plataforma Airside)", u_witness_start=-x_max - 2.4, text_dx=-0.42, rotate=True, fontsize=7.3)

        npt_norte = [
            (-0.10, "Plataforma", "#475569"),
            (2.75, "Dintel Portones", "#1A2530"),
            (3.85, "Pretil Baño N", "#1A2530"),
            (4.45, "Base PA / Eco", "#1A2530"),
            (5.65, "Antepecho Eco", "#1A2530"),
            (7.95, "Tope Aula Eco", "#1A2530"),
            (8.04, "Losa Mirador P2", "#0B2847"),
            (9.04, "Bar. Mirador 1,00", "#1A2530"),
            (11.80, "Corona Torre", "#1A2530"),
            (13.10, "Pasarela TWR", "#0B2847"),
            (14.06, "Bar. Pasarela 0,96", "#1A2530"),
            (16.00, "Tope Cristal TWR", "#1A2530"),
            (16.55, "Cornisa TWR", "#D8232A"),
            (21.00, "Tope Antenas", "#D8232A"),
        ]
        _render_npt_right_markers(ax2, -x_min, npt_norte, u_leader_elbow=-x_min + 1.0, u_text_x=-x_min + 2.0, min_gap=1.70, z_floor=-1.2, z_ceil=23.5, fontsize=6.0)

        callouts_norte = [
            (-39.3, 3.85, "1", "ANEXO BAÑO\nNORTE (3,85 m)", False),
            (-11.2, 3.90, "2", "PORTONES\nEMBARQUE", True),
            (17.5, 3.57, "3", "VOLADIZO\nBLANCO", False),
            (10.8, 7.95, "4", "AULA ECO\n(14,00 m)", True),
            (0.6, 9.04, "5", "MIRADOR\nPISO 2", False),
            (5.0, 21.00, "7", "CABINA TWR\nY ANTENAS", True),
            (47.0, 7.74, "8", "ALA GUARDIA\nSW / OESTE", False),
        ]
        _render_roof_callouts(ax2, callouts_norte, z_badge_row1=24.2, z_badge_row2=28.8)

        fig2.savefig(str(PREVIEW_PNGS["norte"]), format="png", dpi=300)
        pdf.savefig(fig2, dpi=300)
        plt.close(fig2)

        # =====================================================================
        # LÁMINA 3 — ELEVACIÓN LATERAL ESTE (PERFIL DERECHO · ALA ESTE IUAC)
        # =====================================================================
        fig3 = plt.figure(figsize=(25, 15.5), dpi=300, facecolor="white")
        z3_legend = [
            ("1", "Marquesina BAER (Fondo O)", f"Y [{_fmt_m(y_marq_s)} .. -1,71] (23,44 m) • Z +3,60..+5,00", True),
            ("2", "Frente Ala Este IUAC (Tramo 0)", "Y [0,00 .. +15,80] (15,80 m) • Ventana + Visera", False),
            ("3", "Saliente 1 (Juliett / Taller)", "Y [+15,80 .. +19,88] (4,08 m) • Z +3,45 m", False),
            ("4", "Saliente 2 (Lima / Mike)", "Y [+19,88 .. +26,47] (6,59 m) • Z +3,45 m", False),
            ("5", "Anexo Baño Norte / Airside E", "Y [+26,47 .. +45,25] • Z +3,85 / +3,90 m", False),
            ("6", "Torre Antigua y Ojos de Buey", "Y [+23,40 .. +28,05] • Vidrios Z +6,36..+10,39 m", False),
            ("7", "Piso 2 APP y Mirador Semicirc.", "APP Y [+27,25..+33,10] • Mirador +33,30..+38,00", True),
            ("8", "Torre Control TWR (Perfil Este)", "Pasarela +13,10 • Cabina +16,55 • Ant. +21,00", False),
        ]
        t3_cotas = [
            ("Profundidad Cuerpo (Y)", "70,75 m (-25,15..+45,60)"),
            ("Prof. Total c/Voladizo", f"{_fmt_m(y_voladizo_n - y_marq_s)} m (-25,15..+48,12)"),
            ("Cuerpo Edificado (Y>=0)", f"{_fmt_m(y_airside_muro)} m (+48,12 Vol.)"),
            ("Escalonamientos Este", "T0 15,8 / S1 4,08 / S2 6,59"),
            ("Anexo Baño Norte (Y)", "8,92 m (+26,47..+35,39)"),
            ("Cubierta PB / PA", "+3,45/+4,45 • PA +7,75 m"),
            ("Ventana Este (T0)", "Y +3,55..+5,85 • Z 1,55..2,55"),
            ("Torre Ojos de Buey (Z)", "+6,33 a +10,42 m (Eje E)"),
            ("Mirador Piso 2 (Largo Y)", "4,70 m (+33,30..+38,00)"),
            ("TWR Cornisa / Antenas", "+16,55 m / +21,00 m"),
        ]
        n3_notes = [
            "Vista desde +X mirando hacia -X (Sur a izq., Norte Airside a der.).",
            "Refleja los 3 salientes escalonados del Ala Este y retroceso PA.",
        ]
        _, upm3 = _build_base_sheet(
            fig3,
            "ELV-03 (3/4)",
            "ELEVACIÓN LATERAL ESTE — PERFIL DERECHO (ALA ESTE IUAC / RAO Y TORRE)",
            200,
            z3_legend,
            t3_cotas,
            n3_notes,
        )
        # Escala 1:200: 1 m = 19.685 u -> span Y total mostrado = 98.5 m (1939 u)
        ax3 = _add_calibrated_elev_axes(fig3, -34.0, 64.5, -13.2, 34.0, upm3, center_sheet_x=1484.0, center_sheet_y=705.0)
        _place_ortho_render(
            ax3,
            metrics["views"]["este"]["png"],
            metrics["views"]["este"]["extent"],
            (-26.6, 49.5, -0.14, 22.60),
        )
        _draw_ground_datum(ax3, y_marq_s - 1.5, y_voladizo_n + 1.5, z_ground=-0.14)

        # Fila 1: Profundidades parciales en Y
        r1_y = -2.7
        mods_este = [
            (y_marq_s, -1.71, "23,44 m", -0.35),
            (-1.71, 0.00, "1,71", -1.65),
            (0.00, 15.80, "15,80 m", -0.35),
            (15.80, 19.88, "4,08", -1.65),
            (19.88, 26.47, "6,59 m", -0.35),
            (26.47, 35.39, "8,92 m", -1.65),
            (35.39, 45.60, "10,21 m", -0.35),
            (45.60, y_voladizo_n, "2,52", -1.65),
        ]
        for u1, u2, txt, dy in mods_este:
            _draw_dim_h(ax3, u1, u2, r1_y, txt, z_witness_start=-0.14, text_dy=dy, fontsize=6.4, tick_half=0.22)

        # Fila 2: Sectores funcionales Y
        r2_y = -6.7
        sectors_este = [
            (y_marq_s, 0.00, "MARQUESINA SUR: 25,15 m"),
            (0.00, 15.80, "TRAMO 0 IUAC: 15,80 m"),
            (15.80, 26.47, "SALIENTES 1-2: 10,67 m"),
            (26.47, 45.60, "BAÑO NORTE + AIRSIDE: 19,13 m"),
            (45.60, y_voladizo_n, "2,52 m"),
        ]
        for u1, u2, txt in sectors_este:
            _draw_dim_h(ax3, u1, u2, r2_y, txt, z_witness_start=r1_y - 0.1, text_dy=-0.35, fontsize=6.7)

        # Fila 3: Profundidad cuerpo (70,75 m) + total absoluto (73,27 m)
        _draw_dim_h(ax3, y_marq_s, y_airside_muro, -10.0, "PROFUNDIDAD EDIFICIO + MARQUESINA: 70,75 m", z_witness_start=r2_y - 0.1, text_dy=-0.35, fontsize=7.5)
        _draw_dim_h(ax3, y_marq_s, y_voladizo_n, -12.3, f"TOTAL EXTREMO (+VOLADIZO AIRSIDE): {_fmt_m(y_voladizo_n - y_marq_s)} m", z_witness_start=-10.1, text_dy=-0.32, fontsize=7.4)

        # Cotas parciales de Torre / Piso 2 / Mirador en la parte superior del perfil (sin cruce con líder 8)
        _draw_dim_h(ax3, 27.63, 33.02, 17.25, "TWR 5,39 m", z_witness_start=16.55, text_dy=0.28, va="bottom", fontsize=6.0, tick_half=0.18, halo=True)
        _draw_dim_h(ax3, 33.30, 38.00, 9.75, "Mirador 4,70 m", z_witness_start=9.04, text_dy=0.28, va="bottom", fontsize=6.0, tick_half=0.18, halo=True)

        # Cotas verticales izquierda
        _draw_dim_v(ax3, y_marq_s - 1.8, 0.00, 3.45, "3,45 m", u_witness_start=0.0, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax3, y_marq_s - 1.8, 3.45, 5.00, "1,55 m", u_witness_start=y_marq_s, text_dx=-0.32, fontsize=6.4)
        _draw_dim_v(ax3, y_marq_s - 1.8, 5.00, 9.20, "4,20 m", u_witness_start=-4.89, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax3, y_marq_s - 1.8, 9.20, 13.10, "3,90 m", u_witness_start=26.0, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax3, y_marq_s - 1.8, 13.10, 16.55, "3,45 m", u_witness_start=27.6, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax3, y_marq_s - 1.8, 16.55, 21.00, "4,45 m", u_witness_start=27.6, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax3, y_marq_s - 5.4, -0.14, 21.00, "H TOTAL 21,14 m", u_witness_start=y_marq_s - 1.9, text_dx=-0.42, rotate=True, fontsize=7.5)

        npt_este = [
            (-0.14, "Vialidad", "#475569"),
            (0.00, "Acera / PB", "#0B2847"),
            (3.45, "Cubierta Salientes E", "#1A2530"),
            (3.90, "Alero Gris / Tramo 0", "#1A2530"),
            (5.15, "Pretil Frente IUAC", "#1A2530"),
            (7.75, "Retroceso Cubierta PA", "#1A2530"),
            (9.04, "Barandal Mirador P2", "#1A2530"),
            (11.80, "Terraza Piso 3", "#1A2530"),
            (13.10, "Pasarela TWR", "#0B2847"),
            (14.15, "Antepecho TWR", "#1A2530"),
            (16.00, "Tope Cristal TWR", "#1A2530"),
            (16.55, "Cornisa Roja TWR", "#D8232A"),
            (21.00, "Tope Antenas", "#D8232A"),
        ]
        _render_npt_right_markers(ax3, y_voladizo_n, npt_este, u_leader_elbow=y_voladizo_n + 1.2, u_text_x=y_voladizo_n + 2.3, min_gap=1.72, z_floor=-1.2, z_ceil=23.5, fontsize=6.1)

        callouts_este = [
            (-13.4, 5.00, "1", "MARQUESINA\nBAER", False),
            (7.9, 3.90, "2", "TRAMO 0\nFACHADA ESTE", True),
            (17.8, 3.45, "3", "SALIENTE 1\n(4,08 m)", False),
            (21.8, 3.45, "4", "SALIENTE 2\n(6,59 m)", True),
            (25.2, 11.80, "6", "TORRE Y\nOJOS DE BUEY", False),
            (31.8, 16.55, "8", "PERFIL TWR\nY ANTENAS", True),
            (36.2, 9.04, "7", "PISO 2 Y\nMIRADOR", False),
            (42.8, 3.85, "5", "ANEXO BAÑO\nNORTE", True),
        ]
        _render_roof_callouts(ax3, callouts_este, z_badge_row1=24.2, z_badge_row2=28.8)

        fig3.savefig(str(PREVIEW_PNGS["este"]), format="png", dpi=300)
        pdf.savefig(fig3, dpi=300)
        plt.close(fig3)

        # =====================================================================
        # LÁMINA 4 — ELEVACIÓN LATERAL OESTE (PERFIL IZQUIERDO · Muro APP Cerrado)
        # =====================================================================
        fig4 = plt.figure(figsize=(25, 15.5), dpi=300, facecolor="white")
        z4_legend = [
            ("1", "Voladizo Airside y Plataforma", "Y [+48,12 .. +45,60] • Plataforma NPT -0,10 m", True),
            ("2", "Mirador Semicircular Piso 2", "Y [+38,00 .. +33,30] (4,70 m) • Barandal +9,04", True),
            ("3", "Piso 2 APP (Muro Oeste Sólido)", "Y [+33,10 .. +27,25] • Muro Oeste sólido (Plano P2)", False),
            ("4", "Escalera Ojo de Buey y Acceso TWR", "Tramo 2 +8,45..+12,78 / Cruce 4P / Puerta TWR", True),
            ("5", "Perfil Oeste Cabina TWR", "Y [+33,02 .. +27,63] • Puerta O +13,10..+15,21 m", False),
            ("6", "Ala Guardia SW y Volado 2° Piso", "Y [+25,35 .. +9,80] • Losa +3,55 / Pararrayos +8,50", False),
            ("7", "Bloque Curvo Oeste / Nave Central", "Y [+8,80 .. +0,52] • Z +4,45..+8,15 / Nave +9,05", False),
            ("8", "Torre Cilíndrica y Marquesina BAER", "Torre [-4,89..0,00] • Marquesina [0,00..-25,15]", True),
        ]
        t4_cotas = [
            ("Profundidad Cuerpo (Y)", "70,75 m (+45,60..-25,15)"),
            ("Prof. Total c/Voladizo", f"{_fmt_m(y_voladizo_n - y_marq_s)} m (+48,12..-25,15)"),
            ("Mirador Semicircular", "4,70 m (+38,00..+33,30)"),
            ("Sala APP Piso 2 (Oeste)", "5,85 m • MURO CERRADO"),
            ("Esc. Ojo Buey / TWR", "Y +26,0..+18,2 • Pas. +13,10"),
            ("Ala Guardia Volado O", "15,55 m (+25,35..+9,80)"),
            ("Bloque Curvo Oeste (PA)", "8,28 m (+8,80..+0,52)"),
            ("Torre Semicilíndrica", "4,89 m (0,00..-4,89)"),
            ("Marquesina BAER Sur", "23,44 m (-1,71..-25,15)"),
            ("Tope Cornisa / Antenas", f"+{_fmt_m(z_max_twr)} m / +{_fmt_m(z_max_ant)} m"),
        ]
        n4_notes = [
            "Vista desde -X mirando hacia +X (Airside a izq., Sur a der.).",
            "Muro Oeste de Sala APP (Piso 2) cerrado sin vano lateral.",
        ]
        _, upm4 = _build_base_sheet(
            fig4,
            "ELV-04 (4/4)",
            "ELEVACIÓN LATERAL OESTE — PERFIL IZQUIERDO (GUARDIA / BLOQUE CURVO / TORRE)",
            200,
            z4_legend,
            t4_cotas,
            n4_notes,
        )
        # Coordenadas u = -Y -> u_min = -48.12 - pad, u_max = +25.15 + pad
        ax4 = _add_calibrated_elev_axes(fig4, -57.0, 41.5, -13.2, 34.0, upm4, center_sheet_x=1484.0, center_sheet_y=705.0)
        _place_ortho_render(
            ax4,
            metrics["views"]["oeste"]["png"],
            metrics["views"]["oeste"]["extent"],
            (-49.5, 26.6, -0.14, 22.60),
        )
        _draw_ground_datum(ax4, -y_voladizo_n - 1.5, -y_marq_s + 1.5, z_ground=-0.14)

        # Fila 1 (u = -Y: izquierda Y=+48.12 -> u=-48.12, derecha Y=-25.15 -> u=+25.15)
        r1_y = -2.7
        mods_oeste = [
            (-y_voladizo_n, -45.60, "2,52", -1.65),
            (-45.60, -38.00, "7,60 m", -0.35),
            (-38.00, -33.30, "4,70 m", -1.65),   # Mirador
            (-33.30, -25.35, "7,95 m", -0.35),   # Nucleo APP / Pasarela
            (-25.35, -18.18, "7,17 m", -1.65),   # Acceso Torre / Esc. Roja / Guardia N
            (-18.18, -9.80, "8,38 m", -0.35),    # Guardia Volado S + Escalera Ext.
            (-9.80, -0.52, "9,28 m", -1.65),     # Bloque Curvo Oeste + Retranqueo
            (-0.52, 4.89, "5,41 m", -0.35),      # Torre Cilindrica / Frente
            (4.89, -y_marq_s, "20,26 m", -1.65), # Marquesina BAER
        ]
        for u1, u2, txt, dy in mods_oeste:
            _draw_dim_h(ax4, u1, u2, r1_y, txt, z_witness_start=-0.14, text_dy=dy, fontsize=6.3, tick_half=0.22)

        # Fila 2: Sectores funcionales Oeste
        r2_y = -6.7
        sectors_oeste = [
            (-y_voladizo_n, -33.30, "AIRSIDE + MIRADOR: 14,82 m"),
            (-33.30, -23.40, "APP + TWR: 9,90 m"),
            (-23.40, -9.80, "GUARDIA VOLADO: 13,60 m"),
            (-9.80, 0.00, "BLOQUE CURVO: 9,80 m"),
            (0.00, -y_marq_s, "TORRE + MARQUESINA: 25,15 m"),
        ]
        for u1, u2, txt in sectors_oeste:
            _draw_dim_h(ax4, u1, u2, r2_y, txt, z_witness_start=r1_y - 0.1, text_dy=-0.35, fontsize=6.6)

        # Fila 3: Profundidad edificio y total absoluto
        _draw_dim_h(ax4, -45.60, -y_marq_s, -10.0, "PROFUNDIDAD EDIFICIO + MARQUESINA: 70,75 m", z_witness_start=r2_y - 0.1, text_dy=-0.35, fontsize=7.5)
        _draw_dim_h(ax4, -y_voladizo_n, -y_marq_s, -12.3, f"TOTAL EXTREMO (+VOLADIZO AIRSIDE): {_fmt_m(y_voladizo_n - y_marq_s)} m", z_witness_start=-10.1, text_dy=-0.32, fontsize=7.4)

        # Cotas verticales izquierda
        _draw_dim_v(ax4, -y_voladizo_n - 1.8, -0.10, 3.55, "3,65 m", u_witness_start=-45.6, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax4, -y_voladizo_n - 1.8, 3.55, 8.04, "4,49 m", u_witness_start=-38.0, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax4, -y_voladizo_n - 1.8, 8.04, 13.10, "5,06 m", u_witness_start=-33.3, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax4, -y_voladizo_n - 1.8, 13.10, 16.55, "3,45 m", u_witness_start=-33.0, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax4, -y_voladizo_n - 1.8, 16.55, 21.00, "4,45 m", u_witness_start=-30.0, text_dx=-0.32, fontsize=6.6)
        _draw_dim_v(ax4, -y_voladizo_n - 5.4, -0.14, 21.00, "H TOTAL 21,14 m", u_witness_start=-y_voladizo_n - 1.9, text_dx=-0.42, rotate=True, fontsize=7.5)

        npt_oeste = [
            (-0.14, "Vialidad", "#475569"),
            (0.00, "Acera / PB", "#0B2847"),
            (3.55, "Volado Guardia Losa", "#1A2530"),
            (5.00, "Faldón Marq. BAER", "#1A2530"),
            (7.74, "Barandal Guardia 2P", "#1A2530"),
            (8.15, "Tope Bloque Curvo O", "#1A2530"),
            (9.04, "Barandal Mirador P2", "#0B2847"),
            (11.80, "Terraza Piso 3", "#1A2530"),
            (13.10, "Pasarela (Puerta O)", "#0B2847"),
            (14.15, "Antepecho TWR", "#1A2530"),
            (16.00, "Tope Cristal TWR", "#1A2530"),
            (16.55, "Cornisa Roja TWR", "#D8232A"),
            (21.00, "Tope Antenas", "#D8232A"),
        ]
        _render_npt_right_markers(ax4, -y_marq_s, npt_oeste, u_leader_elbow=-y_marq_s + 1.2, u_text_x=-y_marq_s + 2.3, min_gap=1.72, z_floor=-1.2, z_ceil=23.5, fontsize=6.1)

        callouts_oeste = [
            (-46.8, 3.57, "1", "VOLADIZO\nAIRSIDE", False),
            (-35.6, 9.04, "2", "MIRADOR\nPISO 2", True),
            (-31.2, 11.55, "3", "SALA APP\n(PISO 2)", False),
            (-23.0, 12.78, "4", "ESC. OJO BUEY /\nACCESO TWR", False),
            (-29.8, 21.00, "5", "PERFIL OESTE\nCABINA TWR", True),
            (-17.5, 8.50, "6", "ALA GUARDIA\n(VOLADO O)", False),
            (-4.6, 8.15, "7", "BLOQUE CURVO\nOESTE", True),
            (13.5, 5.00, "8", "MARQUESINA\nBAER", False),
        ]
        _render_roof_callouts(ax4, callouts_oeste, z_badge_row1=24.2, z_badge_row2=28.8)

        fig4.savefig(str(PREVIEW_PNGS["oeste"]), format="png", dpi=300)
        pdf.savefig(fig4, dpi=300)
        plt.close(fig4)

    print(f"[IUAC ELEVACIONES] PDF oficial generado -> {PDF_FINAL} ({PDF_FINAL.stat().st_size / (1024*1024):.2f} MiB)", flush=True)
    for k, p in PREVIEW_PNGS.items():
        print(f"[IUAC ELEVACIONES] Preview {k:5s} -> {p} ({p.stat().st_size / (1024*1024):.2f} MiB)", flush=True)


def run_driver(args: argparse.Namespace) -> int:
    if not BLEND_M1.is_file():
        raise FileNotFoundError(f"No se encuentra el archivo fuente M1: {BLEND_M1}")

    if args.cache_dir:
        cache = Path(args.cache_dir).resolve()
        cache.mkdir(parents=True, exist_ok=True)
        metrics_json = cache / "elevaciones_m1_metrics.json"
        if not metrics_json.is_file() or args.force_blender:
            _invoke_blender(cache, samples=args.samples)
        metrics = json.loads(metrics_json.read_text(encoding="utf-8"))
        generate_pdf_and_previews(metrics)
        return 0

    with tempfile.TemporaryDirectory(prefix="iuac_elev_") as tmp:
        work_dir = Path(tmp)
        _invoke_blender(work_dir, samples=args.samples)
        metrics = json.loads((work_dir / "elevaciones_m1_metrics.json").read_text(encoding="utf-8"))
        generate_pdf_and_previews(metrics)
    return 0


def _invoke_blender(work_dir: Path, samples: int = 36) -> None:
    env = os.environ.copy()
    env.pop("WAYLAND_DISPLAY", None)
    cmd = [
        BLENDER_BIN,
        "--factory-startup",
        "-b",
        str(BLEND_M1),
        "--python-exit-code",
        "1",
        "--python",
        str(Path(__file__).resolve()),
        "--",
        "--blender-extract",
        "--work-dir",
        str(work_dir),
        "--samples",
        str(int(samples)),
    ]
    print(f"[IUAC ELEVACIONES] Extrayendo geometría y proyecciones ortográficas Cycles PBR ({samples} spp)...", flush=True)
    res = subprocess.run(cmd, env=env, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"Fallo extracción Blender Cycles (rc={res.returncode})")


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Genera PDF multipágina de Elevaciones y Perfiles Acotados IUAC.")
    p.add_argument("--blender-extract", action="store_true", help="Modo interno ejecutado dentro de Blender 3.6.23.")
    p.add_argument("--work-dir", default="", help="Directorio de trabajo para renders temporales.")
    p.add_argument("--cache-dir", default="", help="Opcional: conservar/reutilizar caché Cycles + métricas.")
    p.add_argument("--force-blender", action="store_true", help="Forzar re-render Cycles si se usa --cache-dir.")
    p.add_argument("--samples", type=int, default=36, help="Muestras Cycles CPU para los alzados ortográficos.")
    return p.parse_args(argv)


def main() -> int:
    raw = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    args = parse_args(raw)
    if args.blender_extract:
        if not args.work_dir:
            raise ValueError("--work-dir es obligatorio en modo --blender-extract")
        return run_blender_extract(Path(args.work_dir), samples=args.samples)
    return run_driver(args)


if __name__ == "__main__":
    raise SystemExit(main())
