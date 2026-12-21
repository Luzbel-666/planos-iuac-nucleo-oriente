"""
scripts/modulos/m1_ensamblaje_edificio/pa_rooms/photogrammetry_base.py

Biblioteca compartida de reconstrucción arquitectónica, fotogrametría 3D y mobiliario
para Planta Alta (Blender 3.6.23 LTS, Principled BSDF estricto).
"""
from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector


# ---------------------------------------------------------------------------
# Materiales PBR Blender 3.6
# ---------------------------------------------------------------------------


def _set_bsdf_input(bsdf: bpy.types.Node, names: tuple[str, ...], value: Any) -> None:
    for n in names:
        sock = bsdf.inputs.get(n)
        if sock is not None:
            sock.default_value = value
            return


def make_pbr_mat(
    name: str,
    rgba: tuple[float, float, float, float],
    roughness: float = 0.65,
    metallic: float = 0.0,
    emission: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    transmission: float = 0.0,
    ior: float = 1.45,
) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    _set_bsdf_input(bsdf, ("Base Color",), rgba)
    _set_bsdf_input(bsdf, ("Roughness",), roughness)
    _set_bsdf_input(bsdf, ("Metallic",), metallic)
    _set_bsdf_input(bsdf, ("Transmission", "Transmission Weight"), transmission)
    _set_bsdf_input(bsdf, ("IOR",), ior)
    if emission is not None and emission_strength > 0.0:
        _set_bsdf_input(bsdf, ("Emission", "Emission Color"), emission)
        _set_bsdf_input(bsdf, ("Emission Strength",), emission_strength)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def boost_graphic_material(
    mat: bpy.types.Material | None,
    gamma: float = 1.55,
    contrast: float = 0.25,
    roughness: float = 0.82,
    specular: float = 0.12,
) -> bpy.types.Material | None:
    """Refuerza contraste y elimina brillo/emisión excesiva en láminas y mapas 2K sin editar originales."""
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return mat
    has_tex = any(
        n.type == "TEX_IMAGE" and getattr(n, "image", None) is not None
        for n in mat.node_tree.nodes
    )
    if not has_tex:
        return mat
    out_name = mat.name if mat.name.startswith("M1_Crisp_") else f"M1_Crisp_{mat.name}"
    existing = bpy.data.materials.get(out_name)
    if existing is not None:
        return existing
    copy_m = mat.copy()
    copy_m.name = out_name
    nt = copy_m.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return copy_m
    _set_bsdf_input(bsdf, ("Roughness",), roughness)
    _set_bsdf_input(bsdf, ("Specular", "Specular IOR Level"), specular)
    _set_bsdf_input(bsdf, ("Emission", "Emission Color"), (0.0, 0.0, 0.0, 1.0))
    _set_bsdf_input(bsdf, ("Emission Strength",), 0.0)
    bc_sock = bsdf.inputs.get("Base Color")
    if bc_sock is not None and bc_sock.is_linked:
        src_sock = bc_sock.links[0].from_socket
        for lk in list(bc_sock.links):
            nt.links.remove(lk)
        g_node = nt.nodes.new("ShaderNodeGamma")
        g_node.inputs["Gamma"].default_value = gamma
        bc_node = nt.nodes.new("ShaderNodeBrightContrast")
        bc_node.inputs["Bright"].default_value = -0.04
        bc_node.inputs["Contrast"].default_value = contrast
        nt.links.new(src_sock, g_node.inputs["Color"])
        nt.links.new(g_node.outputs["Color"], bc_node.inputs["Color"])
        nt.links.new(bc_node.outputs["Color"], bc_sock)
    return copy_m


def get_or_reuse_mat(names: str | tuple[str, ...], fallback_fn) -> bpy.types.Material:
    if isinstance(names, str):
        names = (names,)
    for nm in names:
        m = bpy.data.materials.get(nm)
        if m is not None:
            return m
    return fallback_fn()


# ---------------------------------------------------------------------------
# Biblioteca cargada desde escenas/planta_alta_colab.blend
# ---------------------------------------------------------------------------


class PAAssetLibrary:
    """Carga limpia en escena temporal de templates, mallas y materiales 2K PBR."""

    def __init__(self, pa_blend_path: Path):
        self.pa_blend_path = Path(pa_blend_path)
        self.tmp_scene = bpy.data.scenes.new("_PA_ASSET_STAGE_TMP")
        before_objs = set(bpy.data.objects)
        before_cols = set(bpy.data.collections)
        excluded_cols = {"PA_Cubierta_Exterior", "PA_Camaras"}

        with bpy.data.libraries.load(str(self.pa_blend_path), link=False) as (data_from, data_to):
            data_to.collections = [c for c in data_from.collections if c not in excluded_cols]

        self.staged_cols = [c for c in bpy.data.collections if c not in before_cols]
        self.staged_objs: dict[str, bpy.types.Object] = {}
        self.col_by_name: dict[str, bpy.types.Collection] = {
            c.name: c for c in bpy.data.collections
        }

        for c in self.staged_cols:
            if c.name not in excluded_cols:
                for o in c.objects:
                    if o not in before_objs:
                        self.staged_objs[o.name] = o
                        if o.name not in self.tmp_scene.collection.objects:
                            self.tmp_scene.collection.objects.link(o)

        # Garantizar que ningún template quedó enlazado al scene principal
        main_scene = bpy.context.scene
        for c in self.staged_cols:
            if c.name in main_scene.collection.children:
                main_scene.collection.children.unlink(c)

        self._tpl_min_z_cache: dict[str, float] = {}
        self._init_palette()

    def _init_palette(self) -> None:
        self.mats: dict[str, bpy.types.Material] = {
            "wall_white": get_or_reuse_mat(
                ("Pared_Pintura_Blanca_Cepillada", "RecP_Techo_Blanco_Mate", "M1_PA_Wall_White"),
                lambda: make_pbr_mat("M1_PA_Wall_White", (0.90, 0.90, 0.89, 1.0), roughness=0.72),
            ),
            "ceiling_tile": get_or_reuse_mat(
                ("PA_Techo_Modular_Acustico_BK", "M1_PA_Ceiling_Acoustic"),
                lambda: make_pbr_mat("M1_PA_Ceiling_Acoustic", (0.86, 0.86, 0.85, 1.0), roughness=0.80),
            ),
            "ceiling_grid": make_pbr_mat(
                "M1_PA_Ceiling_Grid_White",
                (0.86, 0.87, 0.88, 1.0),
                roughness=0.45,
                metallic=0.08,
            ),
            "ceiling_smooth": get_or_reuse_mat(
                ("RecP_Techo_Blanco_Mate", "Pared_Pintura_Blanca_Cepillada", "M1_PA_Ceiling_Smooth"),
                lambda: make_pbr_mat("M1_PA_Ceiling_Smooth", (0.91, 0.91, 0.90, 1.0), roughness=0.78),
            ),
            "ceiling_black_dep1": get_or_reuse_mat(
                ("PA_Techo_Oscuro_Dep1", "M1_PA_Ceiling_Black_Dep1"),
                lambda: make_pbr_mat("M1_PA_Ceiling_Black_Dep1", (0.04, 0.04, 0.045, 1.0), roughness=0.85),
            ),
            "floor_ceramica": get_or_reuse_mat(
                ("PA_Piso_Ceramica_Aula_BK", "M1_PA_Floor_Ceramica"),
                lambda: make_pbr_mat("M1_PA_Floor_Ceramica", (0.76, 0.71, 0.63, 1.0), roughness=0.28),
            ),
            "floor_terrazzo": get_or_reuse_mat(
                ("PA_Piso_Terrazo_Pasillo_BK", "M1_PA_Floor_Terrazzo"),
                lambda: make_pbr_mat("M1_PA_Floor_Terrazzo", (0.69, 0.64, 0.50, 1.0), roughness=0.32),
            ),
            "floor_bano": get_or_reuse_mat(
                ("PA_Piso_Bano_Beige_BK", "M1_PA_Floor_Bano"),
                lambda: make_pbr_mat("M1_PA_Floor_Bano", (0.48, 0.40, 0.28, 1.0), roughness=0.38),
            ),
            "floor_jef_strip": get_or_reuse_mat(
                ("PA_Baldosa_Beige_Jef", "M1_PA_Baldosa_Beige_Jef"),
                lambda: make_pbr_mat("M1_PA_Baldosa_Beige_Jef", (0.74, 0.68, 0.52, 1.0), roughness=0.34),
            ),
            "wall_bano_tile": get_or_reuse_mat(
                ("PA_Pared_Bano_Blanca_BK", "PA_Ceramica_Blanca", "M1_PA_Wall_Bano_Tile"),
                lambda: make_pbr_mat("M1_PA_Wall_Bano_Tile", (0.88, 0.88, 0.87, 1.0), roughness=0.20),
            ),
            "wall_bano_marmol": get_or_reuse_mat(
                ("PA_Marmol_Bano_Este_BK", "M1_PA_Wall_Bano_Marmol"),
                lambda: make_pbr_mat("M1_PA_Wall_Bano_Marmol", (0.78, 0.77, 0.75, 1.0), roughness=0.22),
            ),
            "wall_teal_dep1": get_or_reuse_mat(
                ("PA_Pared_Depositos_Interior", "M1_PA_Wall_Teal_Dep1"),
                lambda: make_pbr_mat("M1_PA_Wall_Teal_Dep1", (0.04, 0.34, 0.35, 1.0), roughness=0.68),
            ),
            "baseboard_black": make_pbr_mat("M1_PA_Baseboard_Black", (0.035, 0.035, 0.040, 1.0), roughness=0.52),
            "baseboard_red": get_or_reuse_mat(
                ("PA_Rodapie_Rojo_Charlie", "M1_PA_Baseboard_Red"),
                lambda: make_pbr_mat("M1_PA_Baseboard_Red", (0.50, 0.04, 0.04, 1.0), roughness=0.50),
            ),
            "tabique_crema": make_pbr_mat("M1_PA_Tabique_Crema", (0.79, 0.72, 0.49, 1.0), roughness=0.52),
            "tabique_madera": get_or_reuse_mat(
                ("Puerta_BK_Madera_2K", "M1_PA_Tabique_Madera"),
                lambda: make_pbr_mat("M1_PA_Tabique_Madera", (0.62, 0.44, 0.26, 1.0), roughness=0.48),
            ),
            "alu_silver": get_or_reuse_mat(
                ("PA_Marco_Aluminio_Plata", "M1_PA_Alu_Silver"),
                lambda: make_pbr_mat("M1_PA_Alu_Silver", (0.76, 0.77, 0.79, 1.0), roughness=0.28, metallic=0.85),
            ),
            "metal_black": get_or_reuse_mat(
                ("RecP_Metal_Negro_Mate", "M1_PA_Metal_Black"),
                lambda: make_pbr_mat("M1_PA_Metal_Black", (0.05, 0.05, 0.055, 1.0), roughness=0.45, metallic=0.6),
            ),
            "door_crema": make_pbr_mat("M1_PA_Puerta_Crema", (0.78, 0.71, 0.47, 1.0), roughness=0.50),
            "door_marmol": get_or_reuse_mat(
                ("Int_Puerta_Marmol_PA", "PA_Puerta_Marmol_Carrara_BK", "M1_PA_Puerta_Marmol"),
                lambda: make_pbr_mat("M1_PA_Puerta_Marmol", (0.82, 0.83, 0.84, 1.0), roughness=0.28),
            ),
            "door_gris": get_or_reuse_mat(
                ("PA_Puerta_Gris_Satinada", "M1_PA_Puerta_Gris"),
                lambda: make_pbr_mat("M1_PA_Puerta_Gris", (0.48, 0.50, 0.52, 1.0), roughness=0.42),
            ),
            "door_nogal": get_or_reuse_mat(
                ("PA_Puerta_Nogal_Oscuro_BK", "M1_PA_Puerta_Nogal"),
                lambda: make_pbr_mat("M1_PA_Puerta_Nogal", (0.20, 0.11, 0.06, 1.0), roughness=0.45),
            ),
            "door_azul": get_or_reuse_mat(
                ("PA_Puerta_Azul_Pizarra", "M1_PA_Puerta_Azul"),
                lambda: make_pbr_mat("M1_PA_Puerta_Azul", (0.16, 0.22, 0.28, 1.0), roughness=0.48),
            ),
            "door_dark": get_or_reuse_mat(
                ("Puerta_BK_Grafito_Mate", "M1_PA_Puerta_Dark"),
                lambda: make_pbr_mat("M1_PA_Puerta_Dark", (0.14, 0.15, 0.16, 1.0), roughness=0.45),
            ),
            "grille_white": get_or_reuse_mat(
                ("PA_Reja_Hierro_Blanco", "M1_PA_Grille_White"),
                lambda: make_pbr_mat("M1_PA_Grille_White", (0.88, 0.88, 0.87, 1.0), roughness=0.38, metallic=0.35),
            ),
            "cortina_azul": get_or_reuse_mat(
                ("PA_Cortina_Azul_Rey", "M1_PA_Cortina_Azul"),
                lambda: make_pbr_mat("M1_PA_Cortina_Azul", (0.04, 0.25, 0.65, 1.0), roughness=0.82),
            ),
            "cortina_bano": make_pbr_mat(
                "M1_PA_Cortina_Bano",
                (0.66, 0.82, 0.96, 1.0),
                roughness=0.64,
                transmission=0.22,
                ior=1.38,
            ),
            "vidrio_claro": get_or_reuse_mat(
                ("Puerta_BK_Vidrio_Claro", "M1_PA_Vidrio_Claro"),
                lambda: make_pbr_mat("M1_PA_Vidrio_Claro", (0.85, 0.92, 0.96, 1.0), roughness=0.05, transmission=0.90, ior=1.50),
            ),
            "vidrio_frosted": get_or_reuse_mat(
                ("Puerta_BK_Vidrio_Esmerilado", "M1_PA_Vidrio_Frosted"),
                lambda: make_pbr_mat("M1_PA_Vidrio_Frosted", (0.88, 0.91, 0.93, 1.0), roughness=0.35, transmission=0.55, ior=1.45),
            ),
            "cabinet_yellow": get_or_reuse_mat(
                ("PA_Gabinete_Amarillo_Eco", "M1_PA_Cabinet_Yellow"),
                lambda: make_pbr_mat("M1_PA_Cabinet_Yellow", (0.88, 0.62, 0.02, 1.0), roughness=0.38, metallic=0.25),
            ),
            "armario_carbon": get_or_reuse_mat(
                ("PA_Armario_Carbon_Dep2", "M1_PA_Armario_Carbon"),
                lambda: make_pbr_mat("M1_PA_Armario_Carbon", (0.14, 0.15, 0.16, 1.0), roughness=0.52),
            ),
            "cubiculo_wood": get_or_reuse_mat(
                ("PA_Madera_Cubiculo_Coord", "M1_PA_Madera_Cubiculo"),
                lambda: make_pbr_mat("M1_PA_Madera_Cubiculo", (0.52, 0.30, 0.14, 1.0), roughness=0.55),
            ),
            "pvc_white": get_or_reuse_mat(
                ("PA_PVC_Blanco", "M1_PA_PVC_Blanco"),
                lambda: make_pbr_mat("M1_PA_PVC_Blanco", (0.89, 0.89, 0.88, 1.0), roughness=0.36),
            ),
            "pizarra_white": get_or_reuse_mat(
                ("PA_Pizarra_Acrilica_Blanca", "M1_PA_Pizarra_Blanca"),
                lambda: make_pbr_mat("M1_PA_Pizarra_Blanca", (0.94, 0.94, 0.94, 1.0), roughness=0.18),
            ),
            "led_neutro": make_pbr_mat(
                "M1_PA_LED_Neutro", (1.0, 0.99, 0.96, 1.0), roughness=0.25,
                emission=(1.0, 0.98, 0.94, 1.0), emission_strength=9.5,
            ),
            "led_calido": make_pbr_mat(
                "M1_PA_LED_Calido", (1.0, 0.95, 0.86, 1.0), roughness=0.25,
                emission=(1.0, 0.92, 0.80, 1.0), emission_strength=9.5,
            ),
            "wire_black": make_pbr_mat("M1_PA_Wire_Black", (0.04, 0.04, 0.04, 1.0), roughness=0.5),
            "sand_bag": make_pbr_mat("M1_PA_Saco_Kraft", (0.56, 0.44, 0.30, 1.0), roughness=0.88),
            "green_hose": make_pbr_mat("M1_PA_Manguera_Verde", (0.04, 0.38, 0.14, 1.0), roughness=0.35),
            "box_brown": make_pbr_mat("M1_PA_Carton_Caja", (0.52, 0.37, 0.22, 1.0), roughness=0.82),
            "red_cap": make_pbr_mat("M1_PA_Tapa_Roja", (0.65, 0.06, 0.06, 1.0), roughness=0.35),
            "chrome": get_or_reuse_mat(
                ("PA_Cromo_Satinado", "M1_PA_Chrome"),
                lambda: make_pbr_mat("M1_PA_Chrome", (0.85, 0.86, 0.88, 1.0), roughness=0.14, metallic=0.95),
            ),
        }

        # Lift hardcoded colab Z/Y shader cutoffs for Planta Alta world coordinates
        m_tile = self.mats.get("wall_bano_tile")
        if m_tile and m_tile.use_nodes and m_tile.node_tree:
            for node in m_tile.node_tree.nodes:
                if node.type == "MATH" and getattr(node, "operation", "") == "GREATER_THAN":
                    if len(node.inputs) > 1 and not node.inputs[1].is_linked and float(node.inputs[1].default_value) < 9.0:
                        node.inputs[1].default_value = 99.0

        m_teal = self.mats.get("wall_teal_dep1")
        if m_teal and m_teal.use_nodes and m_teal.node_tree:
            for lk in m_teal.node_tree.links:
                if lk.from_node.type == "SEPXYZ" and lk.to_node.type == "MATH" and getattr(lk.to_node, "operation", "") == "GREATER_THAN":
                    thr_in = lk.to_node.inputs[1] if len(lk.to_node.inputs) > 1 else None
                    if thr_in is not None and not thr_in.is_linked:
                        if lk.from_socket.name == "Z":
                            thr_in.default_value = -99.0
                        elif lk.from_socket.name == "Y":
                            thr_in.default_value = 99.0

        # Eliminar Brick Texture duplicado en PA_Techo_Modular_Acustico_BK:
        # la retícula T-bar ya se modela en 3D en add_modular_ceiling (*_Grid),
        # por lo que la losa solo conserva la textura acústica fibrosa continua.
        m_ceil = self.mats.get("ceiling_tile")
        if m_ceil and m_ceil.use_nodes and m_ceil.node_tree:
            nt = m_ceil.node_tree
            tex_img = next(
                (n.image for n in nt.nodes if n.type == "TEX_IMAGE" and n.image is not None),
                None,
            )
            if tex_img is not None:
                tex_img.colorspace_settings.name = "sRGB"
                nt.nodes.clear()
                out_n = nt.nodes.new("ShaderNodeOutputMaterial")
                bsdf_n = nt.nodes.new("ShaderNodeBsdfPrincipled")
                _set_bsdf_input(bsdf_n, ("Roughness",), 0.85)
                _set_bsdf_input(bsdf_n, ("Metallic",), 0.0)
                _set_bsdf_input(bsdf_n, ("Specular", "Specular IOR Level"), 0.20)

                tc_n = nt.nodes.new("ShaderNodeTexCoord")
                map_n = nt.nodes.new("ShaderNodeMapping")
                map_n.inputs["Scale"].default_value = (1.0, 1.0, 1.0)

                img_n = nt.nodes.new("ShaderNodeTexImage")
                img_n.image = tex_img

                ramp_n = nt.nodes.new("ShaderNodeValToRGB")
                ramp_n.color_ramp.elements[0].position = 0.0
                ramp_n.color_ramp.elements[0].color = (0.72, 0.72, 0.71, 1.0)
                ramp_n.color_ramp.elements[1].position = 1.0
                ramp_n.color_ramp.elements[1].color = (0.94, 0.94, 0.93, 1.0)

                bump_n = nt.nodes.new("ShaderNodeBump")
                bump_n.inputs["Strength"].default_value = 0.18
                bump_n.inputs["Distance"].default_value = 0.012

                nt.links.new(tc_n.outputs["UV"], map_n.inputs["Vector"])
                nt.links.new(map_n.outputs["Vector"], img_n.inputs["Vector"])
                nt.links.new(img_n.outputs["Color"], ramp_n.inputs["Fac"])
                nt.links.new(ramp_n.outputs["Color"], bsdf_n.inputs["Base Color"])
                nt.links.new(img_n.outputs["Color"], bump_n.inputs["Height"])
                nt.links.new(bump_n.outputs["Normal"], bsdf_n.inputs["Normal"])
                nt.links.new(bsdf_n.outputs["BSDF"], out_n.inputs["Surface"])

    def get_obj(self, name: str) -> bpy.types.Object | None:
        return self.staged_objs.get(name) or bpy.data.objects.get(name)

    def get_tpl(self, name: str) -> bpy.types.Collection | None:
        return self.col_by_name.get(name) or bpy.data.collections.get(name)

    def tpl_local_bbox(self, tpl_name: str) -> tuple[float, float, float, float, float, float] | None:
        col = self.get_tpl(tpl_name)
        if col is None:
            return None
        xs, ys, zs = [], [], []
        for o in col.all_objects:
            if o.type == "MESH" and o.data and len(o.data.vertices) > 0:
                for pt in o.bound_box:
                    v = o.matrix_world @ Vector(pt)
                    xs.append(v.x)
                    ys.append(v.y)
                    zs.append(v.z)
        if not xs:
            return None
        return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))

    def release(self, keep_collections: set[bpy.types.Collection] | None = None) -> None:
        keep_collections = keep_collections or set()
        keep_cols_all: set[bpy.types.Collection] = set()
        for kc in keep_collections:
            keep_cols_all.add(kc)
            keep_cols_all.update(kc.children_recursive)

        keep_objs: set[bpy.types.Object] = set()
        for kc in keep_cols_all:
            keep_objs.update(kc.objects)

        for o in list(self.staged_objs.values()):
            if o in keep_objs:
                if o.name in self.tmp_scene.collection.objects:
                    self.tmp_scene.collection.objects.unlink(o)
                continue
            if o.name in bpy.data.objects:
                bpy.data.objects.remove(o, do_unlink=True)
        for c in list(self.staged_cols):
            if c in keep_cols_all:
                continue
            if c.name in bpy.data.collections and len(c.objects) == 0:
                bpy.data.collections.remove(c)
        if self.tmp_scene.name in bpy.data.scenes:
            bpy.data.scenes.remove(self.tmp_scene, do_unlink=True)
        bpy.ops.outliner.orphans_purge(do_recursive=True)


# ---------------------------------------------------------------------------
# Helpers geométricos con UVs métricas y etiquetado M1
# ---------------------------------------------------------------------------


def tag_obj(
    obj: bpy.types.Object,
    wing: str,
    room: str,
    role: str,
    collision_group: str | None = None,
    stack_on: str | None = None,
) -> bpy.types.Object:
    obj["m1_wing"] = wing
    obj["m1_room"] = room
    obj["m1_role"] = role
    if collision_group:
        obj["m1_collision_group"] = collision_group
    if stack_on:
        obj["m1_stack_on"] = stack_on
    if obj.type == "EMPTY" and obj.instance_collection is not None:
        obj["m1_orig_scale"] = [round(float(v), 4) for v in obj.scale]
    return obj


def assign_box_metric_uvs(mesh: bpy.types.Mesh, tile_m: float = 1.0) -> None:
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
    uv_layer = mesh.uv_layers.active.data
    verts = mesh.vertices
    scale = 1.0 / max(tile_m, 1e-4)
    for poly in mesh.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            co = verts[mesh.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            uv_layer[li].uv = (u, v)


def add_box(
    col: bpy.types.Collection,
    name: str,
    bounds: tuple[float, float, float, float, float, float],
    mat: bpy.types.Material,
    wing: str,
    room: str,
    role: str = "lining_wall",
    uv_tile: float = 1.0,
    collision_group: str | None = None,
    stack_on: str | None = None,
) -> bpy.types.Object:
    x0, x1, y0, y1, z0, z1 = bounds
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    dx, dy, dz = max(x1 - x0, 1e-4), max(y1 - y0, 1e-4), max(z1 - z0, 1e-4)

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.transform(bm, matrix=Matrix.Diagonal((dx, dy, dz, 1.0)), verts=bm.verts)
    bm.normal_update()

    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False

    # Assign world-metric UVs offset by center so tiles stay seamless across adjacent slabs
    if not me.uv_layers:
        me.uv_layers.new(name="UVMap")
    uv_layer = me.uv_layers.active.data
    verts = me.vertices
    scale = 1.0 / max(uv_tile, 1e-4)
    center = Vector((cx, cy, cz))
    for poly in me.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            w = verts[me.loops[li].vertex_index].co + center
            if az >= ax and az >= ay:
                u, v = w.x * scale, w.y * scale
            elif ax >= ay and ax >= az:
                u, v = w.y * scale, w.z * scale
            else:
                u, v = w.x * scale, w.z * scale
            uv_layer[li].uv = (u, v)

    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.location = (cx, cy, cz)
    col.objects.link(ob)
    return tag_obj(ob, wing, room, role, collision_group=collision_group, stack_on=stack_on)


def add_cyl(
    col: bpy.types.Collection,
    name: str,
    p0: tuple[float, float, float] | Vector,
    p1: tuple[float, float, float] | Vector,
    radius: float,
    mat: bpy.types.Material,
    wing: str,
    room: str,
    role: str = "fixture",
    segs: int = 16,
    collision_group: str | None = None,
    stack_on: str | None = None,
) -> bpy.types.Object:
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = max(dv.length, 1e-4)
    mid = 0.5 * (v0 + v1)

    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=radius,
        radius2=radius,
        depth=length,
    )
    if dv.length > 1e-6:
        q = Vector((0.0, 0.0, 1.0)).rotation_difference(dv.normalized())
        bmesh.ops.transform(bm, matrix=q.to_matrix().to_4x4(), verts=bm.verts)
    bm.normal_update()

    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)

    ob = bpy.data.objects.new(name, me)
    ob.location = mid
    col.objects.link(ob)
    return tag_obj(ob, wing, room, role, collision_group=collision_group, stack_on=stack_on)


def add_wall_with_openings(
    col: bpy.types.Collection,
    prefix: str,
    axis: str,
    fixed_coord: float,
    thickness: float,
    s0: float,
    s1: float,
    z0: float,
    z1: float,
    openings: list[dict[str, Any]],
    mat_wall: bpy.types.Material,
    wing: str,
    room: str,
    role: str = "lining_wall",
    dado_mat: bpy.types.Material | None = None,
    dado_z: float | None = None,
    baseboard_mat: bpy.types.Material | None = None,
    baseboard_side: int = 0,
    baseboard_h: float = 0.10,
    baseboard_t: float = 0.015,
    wall_uv_tile: float = 1.0,
    dado_uv_tile: float = 1.0,
) -> list[bpy.types.Object]:
    """
    Construye un muro recto en eje X (corre en Y de s0..s1) o Y (corre en X de s0..s1),
    recortando vanos exactos para puertas/ventanas/nichos sin huecos ni solapes coplanares.
    """
    created: list[bpy.types.Object] = []
    half_t = 0.5 * thickness
    c0, c1 = fixed_coord - half_t, fixed_coord + half_t

    def _emit_span(tag: str, a0: float, a1: float, za: float, zb: float, mat: bpy.types.Material, uvt: float, r: str = role):
        if a1 - a0 < 0.005 or zb - za < 0.005:
            return
        if axis == "X":
            bnds = (c0, c1, a0, a1, za, zb)
        else:
            bnds = (a0, a1, c0, c1, za, zb)
        created.append(add_box(col, f"{prefix}_{tag}", bnds, mat, wing, room, r, uv_tile=uvt))

    def _emit_wall_zone(tag: str, a0: float, a1: float, za: float, zb: float):
        if zb - za < 0.005 or a1 - a0 < 0.005:
            return
        if dado_mat is not None and dado_z is not None and za < dado_z - 0.005:
            z_split = min(zb, dado_z)
            _emit_span(f"{tag}_Dado", a0, a1, za, z_split, dado_mat, dado_uv_tile)
            if zb > z_split + 0.005:
                _emit_span(f"{tag}_Sup", a0, a1, z_split, zb, mat_wall, wall_uv_tile)
        else:
            _emit_span(tag, a0, a1, za, zb, mat_wall, wall_uv_tile)

    ops = sorted(openings or [], key=lambda d: d["s0"])
    cur = s0
    for idx, op in enumerate(ops, start=1):
        os0, os1 = max(s0, op["s0"]), min(s1, op["s1"])
        oz0, oz1 = max(z0, op["z0"]), min(z1, op["z1"])
        op_tag = op.get("tag", f"Op{idx}")
        if os0 > cur + 0.005:
            _emit_wall_zone(f"Seg{idx}", cur, os0, z0, z1)
        if oz0 > z0 + 0.005:
            _emit_wall_zone(f"Ante_{op_tag}", os0, os1, z0, oz0)
        if oz1 < z1 - 0.005:
            _emit_wall_zone(f"Dint_{op_tag}", os0, os1, oz1, z1)

        recess_d = float(op.get("recess_depth", 0.0))
        recess_dir = int(op.get("recess_dir", 0))
        if recess_d > 0.01 and recess_dir in (-1, 1):
            # Nicho real rehundido con fondo y 4 derrames cerrados
            back_coord = (c0 - recess_d) if recess_dir < 0 else (c1 + recess_d)
            rc0 = min(c0, back_coord) if recess_dir < 0 else c1
            rc1 = c0 if recess_dir < 0 else max(c1, back_coord)
            rb_thk = float(op.get("recess_back_t", 0.04))
            rt = float(op.get("recess_trim_t", 0.03))
            if axis == "X":
                bx0 = (back_coord - rb_thk, back_coord) if recess_dir < 0 else (back_coord, back_coord + rb_thk)
                created.append(add_box(col, f"{prefix}_NichoFondo_{op_tag}", (*bx0, os0 - rt, os1 + rt, oz0 - rt, oz1 + rt), mat_wall, wing, room, role))
                created.append(add_box(col, f"{prefix}_NichoBot_{op_tag}", (rc0, rc1, os0, os1, oz0 - rt, oz0), mat_wall, wing, room, role))
                created.append(add_box(col, f"{prefix}_NichoTop_{op_tag}", (rc0, rc1, os0, os1, oz1, oz1 + rt), mat_wall, wing, room, role))
                created.append(add_box(col, f"{prefix}_NichoS_{op_tag}", (rc0, rc1, os0 - rt, os0, oz0 - rt, oz1 + rt), mat_wall, wing, room, role))
                created.append(add_box(col, f"{prefix}_NichoN_{op_tag}", (rc0, rc1, os1, os1 + rt, oz0 - rt, oz1 + rt), mat_wall, wing, room, role))
            else:
                by0 = (back_coord - rb_thk, back_coord) if recess_dir < 0 else (back_coord, back_coord + rb_thk)
                created.append(add_box(col, f"{prefix}_NichoFondo_{op_tag}", (os0 - rt, os1 + rt, *by0, oz0 - rt, oz1 + rt), mat_wall, wing, room, role))
                created.append(add_box(col, f"{prefix}_NichoBot_{op_tag}", (os0, os1, rc0, rc1, oz0 - rt, oz0), mat_wall, wing, room, role))
                created.append(add_box(col, f"{prefix}_NichoTop_{op_tag}", (os0, os1, rc0, rc1, oz1, oz1 + rt), mat_wall, wing, room, role))
                created.append(add_box(col, f"{prefix}_NichoW_{op_tag}", (os0 - rt, os0, rc0, rc1, oz0 - rt, oz1 + rt), mat_wall, wing, room, role))
                created.append(add_box(col, f"{prefix}_NichoE_{op_tag}", (os1, os1 + rt, rc0, rc1, oz0 - rt, oz1 + rt), mat_wall, wing, room, role))

        cur = max(cur, os1)
    if s1 > cur + 0.005:
        _emit_wall_zone("SegEnd", cur, s1, z0, z1)

    if baseboard_mat is not None and baseboard_side in (-1, 1):
        bc0 = (c0 - baseboard_t, c0) if baseboard_side < 0 else (c1, c1 + baseboard_t)
        bz1 = z0 + baseboard_h
        cur_b = s0
        for idx, op in enumerate(ops, start=1):
            skip_bb = op.get("skip_baseboard", op["z0"] <= z0 + 0.08)
            if not skip_bb:
                continue
            os0, os1 = max(s0, op["s0"]), min(s1, op["s1"])
            if os0 > cur_b + 0.005:
                bnds = (*bc0, cur_b, os0, z0, bz1) if axis == "X" else (cur_b, os0, *bc0, z0, bz1)
                created.append(add_box(col, f"{prefix}_Rod_{idx}", bnds, baseboard_mat, wing, room, "baseboard"))
            cur_b = max(cur_b, os1)
        if s1 > cur_b + 0.005:
            bnds = (*bc0, cur_b, s1, z0, bz1) if axis == "X" else (cur_b, s1, *bc0, z0, bz1)
            created.append(add_box(col, f"{prefix}_Rod_End", bnds, baseboard_mat, wing, room, "baseboard"))

    return created


def add_modular_ceiling(
    col: bpy.types.Collection,
    prefix: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z: float,
    mat_tile: bpy.types.Material,
    mat_grid: bpy.types.Material,
    wing: str,
    room: str,
    tile_x: float = 0.60,
    tile_y: float = 1.20,
    slab_thick: float = 0.04,
) -> list[bpy.types.Object]:
    created: list[bpy.types.Object] = []
    # Placa acústica superior
    created.append(add_box(col, f"{prefix}_Losa", (x0, x1, y0, y1, z, z + slab_thick), mat_tile, wing, room, "ceiling", uv_tile=0.60))

    # Perfilería metálica T-bar en una sola malla bmesh ligera (ahorra objetos)
    bm = bmesh.new()
    bar_w = 0.024
    bar_h = 0.016
    bar_zc = z - 0.004
    cross_h = 0.014
    cross_zc = z - 0.003

    x = x0 + tile_x
    while x < x1 - 0.05:
        m = Matrix.Translation((x, 0.5 * (y0 + y1), bar_zc)) @ Matrix.Diagonal((bar_w, max(y1 - y0, 0.05), bar_h, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        x += tile_x

    y = y0 + tile_y
    while y < y1 - 0.05:
        m = Matrix.Translation((0.5 * (x0 + x1), y, cross_zc)) @ Matrix.Diagonal((max(x1 - x0, 0.05), bar_w, cross_h, 1.0))
        bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        y += tile_y

    if len(bm.verts) > 0:
        bm.normal_update()
        me = bpy.data.meshes.new(f"{prefix}_Grid_m")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat_grid)
        ob = bpy.data.objects.new(f"{prefix}_Grid", me)
        col.objects.link(ob)
        created.append(tag_obj(ob, wing, room, "ceiling"))
    else:
        bm.free()
    return created


def add_ceiling_light(
    col: bpy.types.Collection,
    name: str,
    pos: tuple[float, float, float],
    style: str,
    sx: float,
    sy: float,
    energy: float,
    lib: PAAssetLibrary,
    wing: str,
    room: str,
    warm: bool = False,
    rot_z: float = 0.0,
) -> list[bpy.types.Object]:
    created: list[bpy.types.Object] = []
    px, py, pz = pos
    mat_led = lib.mats["led_calido" if warm else "led_neutro"]
    mat_housing = lib.mats["pvc_white"]
    l_color = (1.0, 0.92, 0.80) if warm else (0.98, 0.98, 1.0)

    if style == "round_surface":
        r = max(0.5 * sx, 0.12)
        created.append(add_cyl(col, f"{name}_Carcasa", (px, py, pz - 0.025), (px, py, pz), r + 0.02, mat_housing, wing, room, "light", segs=20))
        created.append(add_cyl(col, f"{name}_Difusor", (px, py, pz - 0.032), (px, py, pz - 0.022), r, mat_led, wing, room, "light", segs=20))
    else:
        hx = 0.5 * sx if abs(math.cos(rot_z)) > 0.7 else 0.5 * sy
        hy = 0.5 * sy if abs(math.cos(rot_z)) > 0.7 else 0.5 * sx
        created.append(add_box(col, f"{name}_Carcasa", (px - hx - 0.015, px + hx + 0.015, py - hy - 0.015, py + hy + 0.015, pz - 0.028, pz), mat_housing, wing, room, "light"))
        created.append(add_box(col, f"{name}_Difusor", (px - hx, px + hx, py - hy, py + hy, pz - 0.034, pz - 0.026), mat_led, wing, room, "light"))

    ld = bpy.data.lights.new(name=f"{name}_Luz", type="AREA")
    ld.shape = "DISK" if style == "round_surface" else "RECTANGLE"
    if style == "round_surface":
        ld.size = max(sx, 0.28)
    else:
        ld.size = max(sx, 0.25)
        ld.size_y = max(sy, 0.25)
    ld.energy = energy
    ld.color = l_color
    lo = bpy.data.objects.new(f"{name}_Luz", ld)
    lo.location = (px, py, pz - 0.06)
    lo.rotation_euler = (0.0, 0.0, rot_z)
    col.objects.link(lo)
    created.append(tag_obj(lo, wing, room, "light"))
    return created


def spawn_tpl(
    col: bpy.types.Collection,
    name: str,
    lib: PAAssetLibrary,
    tpl_name: str,
    pos: tuple[float, float, float],
    rot_z: float = 0.0,
    wing: str = "",
    room: str = "",
    role: str = "furniture",
    scale: float | tuple[float, float, float] | None = None,
    ground_z: float | None = None,
    collision_group: str | None = None,
    stack_on: str | None = None,
) -> bpy.types.Object | None:
    tpl_col = lib.get_tpl(tpl_name)
    if tpl_col is None:
        return None
    ob = bpy.data.objects.new(name, None)
    ob.instance_type = "COLLECTION"
    ob.instance_collection = tpl_col

    if scale is None:
        sc = (1.0, 1.0, 1.0)
    elif isinstance(scale, (int, float)):
        s = float(scale)
        sc = (s, s, s)
    else:
        sc = tuple(float(v) for v in scale)

    pz = pos[2]
    if ground_z is not None:
        tbb = lib.tpl_local_bbox(tpl_name)
        if tbb is not None:
            pz = ground_z - (tbb[4] * sc[2])

    ob.location = (pos[0], pos[1], pz)
    ob.rotation_euler = (0.0, 0.0, rot_z)
    ob.scale = sc
    col.objects.link(ob)
    return tag_obj(ob, wing, room, role, collision_group=collision_group or name, stack_on=stack_on)


def clone_obj_to_room(
    col: bpy.types.Collection,
    name: str,
    lib: PAAssetLibrary,
    src_name: str,
    target_pos: tuple[float, float, float] | None = None,
    rot_z: float = 0.0,
    wing: str = "",
    room: str = "",
    role: str = "furniture",
    anchor: str = "bottom_center",
    delta: tuple[float, float, float] | None = None,
    collision_group: str | None = None,
    stack_on: str | None = None,
    mat_override: bpy.types.Material | None = None,
) -> bpy.types.Object | None:
    """Clona una malla de planta_alta_colab.blend horneando sus vértices respecto a su anclaje local."""
    src = lib.get_obj(src_name)
    if src is None or src.type != "MESH" or src.data is None:
        return None

    me = src.data.copy()
    me.name = f"{name}_m"
    ob = bpy.data.objects.new(name, me)

    if delta is not None:
        mw = src.matrix_world
        dx, dy, dz = delta
        for v in me.vertices:
            wp = mw @ v.co
            v.co = Vector((wp.x + dx, wp.y + dy, wp.z + dz))
        me.update()
        ob.location = (0.0, 0.0, 0.0)
        ob.rotation_euler = (0.0, 0.0, 0.0)
        ob.scale = (1.0, 1.0, 1.0)
    else:
        mw = src.matrix_world
        pts = [mw @ v.co for v in me.vertices]
        if pts:
            xs = [p.x for p in pts]
            ys = [p.y for p in pts]
            zs = [p.z for p in pts]
            ax = 0.5 * (min(xs) + max(xs))
            ay = 0.5 * (min(ys) + max(ys))
            az = min(zs) if anchor == "bottom_center" else 0.5 * (min(zs) + max(zs))
            piv = Vector((ax, ay, az))
            for v in me.vertices:
                v.co = (mw @ v.co) - piv
            me.update()
        ob.location = target_pos or (0.0, 0.0, 0.0)
        ob.rotation_euler = (0.0, 0.0, rot_z)
        ob.scale = (1.0, 1.0, 1.0)

    if src.matrix_world.to_3x3().determinant() < 0.0 and len(me.polygons) > 0:
        bm_rev = bmesh.new()
        bm_rev.from_mesh(me)
        bmesh.ops.reverse_faces(bm_rev, faces=bm_rev.faces)
        bm_rev.normal_update()
        bm_rev.to_mesh(me)
        bm_rev.free()
        me.update()

    if mat_override is not None:
        me.materials.clear()
        me.materials.append(mat_override)

    col.objects.link(ob)
    return tag_obj(ob, wing, room, role, collision_group=collision_group or name, stack_on=stack_on)


def add_whiteboard(
    col: bpy.types.Collection,
    name: str,
    pos: tuple[float, float, float],
    normal_axis: str,
    w: float,
    h: float,
    lib: PAAssetLibrary,
    wing: str,
    room: str,
    frame_kind: str = "alu",
) -> list[bpy.types.Object]:
    """Construye pizarra acrílica blanca con marco y bandeja porta-borrador."""
    px, py, pz = pos
    created: list[bpy.types.Object] = []
    mat_board = lib.mats["pizarra_white"]
    mat_frame = lib.mats["alu_silver"] if frame_kind == "alu" else lib.mats["cubiculo_wood"]
    ft = 0.035
    hw, hh = 0.5 * w, 0.5 * h

    if normal_axis in ("+X", "-X"):
        sign = 1.0 if normal_axis == "+X" else -1.0
        bx0, bx1 = (px, px + 0.025) if sign > 0 else (px - 0.025, px)
        tx0, tx1 = (bx1, bx1 + 0.05) if sign > 0 else (bx0 - 0.05, bx0)
        created.append(add_box(col, f"{name}_Tablero", (bx0, bx1, py - hw, py + hw, pz - hh, pz + hh), mat_board, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_FB", (bx0, bx1, py - hw - ft, py + hw + ft, pz - hh - ft, pz - hh), mat_frame, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_FT", (bx0, bx1, py - hw - ft, py + hw + ft, pz + hh, pz + hh + ft), mat_frame, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_FL", (bx0, bx1, py - hw - ft, py - hw, pz - hh, pz + hh), mat_frame, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_FR", (bx0, bx1, py + hw, py + hw + ft, pz - hh, pz + hh), mat_frame, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_Bandeja", (tx0, tx1, py - 0.25, py + 0.25, pz - hh - 0.02, pz - hh), mat_frame, wing, room, "fixture", collision_group=name))
    else:
        sign = 1.0 if normal_axis == "+Y" else -1.0
        by0, by1 = (py, py + 0.025) if sign > 0 else (py - 0.025, py)
        ty0, ty1 = (by1, by1 + 0.05) if sign > 0 else (by0 - 0.05, by0)
        created.append(add_box(col, f"{name}_Tablero", (px - hw, px + hw, by0, by1, pz - hh, pz + hh), mat_board, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_FB", (px - hw - ft, px + hw + ft, by0, by1, pz - hh - ft, pz - hh), mat_frame, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_FT", (px - hw - ft, px + hw + ft, by0, by1, pz + hh, pz + hh + ft), mat_frame, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_FL", (px - hw - ft, px - hw, by0, by1, pz - hh, pz + hh), mat_frame, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_FR", (px + hw, px + hw + ft, by0, by1, pz - hh, pz + hh), mat_frame, wing, room, "fixture", collision_group=name))
        created.append(add_box(col, f"{name}_Bandeja", (px - 0.25, px + 0.25, ty0, ty1, pz - hh - 0.02, pz - hh), mat_frame, wing, room, "fixture", collision_group=name))
    return created


def add_pleated_curtain(
    col: bpy.types.Collection,
    name: str,
    x0: float,
    x1: float,
    y_center: float,
    z0: float,
    z1: float,
    lib: PAAssetLibrary,
    wing: str,
    room: str,
    mat_key: str = "cortina_azul",
    axis: str = "Y",
) -> list[bpy.types.Object]:
    """Crea cortina plisada 3D limpia y barra metálica sin sobresalir."""
    created: list[bpy.types.Object] = []
    mat_c = lib.mats[mat_key]
    mat_bar = lib.mats["alu_silver"]

    if axis == "Y":
        w = max(x1 - x0, 0.2)
        n_pleats = max(int(w / 0.14), 4)
        bm = bmesh.new()
        verts_bot, verts_top = [], []
        for i in range(n_pleats * 2 + 1):
            t = i / (n_pleats * 2)
            vx = x0 + t * w
            vy = y_center + (0.022 if i % 2 == 0 else -0.022)
            verts_bot.append(bm.verts.new((vx, vy, z0)))
            verts_top.append(bm.verts.new((vx, vy, z1)))
        for i in range(len(verts_bot) - 1):
            bm.faces.new((verts_bot[i], verts_bot[i + 1], verts_top[i + 1], verts_top[i]))
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.008)
        bm.normal_update()
        me = bpy.data.meshes.new(f"{name}_m")
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        me.materials.append(mat_c)
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        created.append(tag_obj(ob, wing, room, "fixture", collision_group=name))
        created.append(add_cyl(col, f"{name}_Barra", (x0 - 0.04, y_center, z1 + 0.015), (x1 + 0.04, y_center, z1 + 0.015), 0.012, mat_bar, wing, room, "fixture", collision_group=name))
    else:
        # En eje X (ventanal oeste de Baño): x0..x1 son y0..y1 y y_center es fixed_x
        y0_c, y1_c = x0, x1
        fx = y_center
        w = max(y1_c - y0_c, 0.2)
        n_pleats = max(int(w / 0.14), 4)
        bm = bmesh.new()
        verts_bot, verts_top = [], []
        for i in range(n_pleats * 2 + 1):
            t = i / (n_pleats * 2)
            vy = y0_c + t * w
            vx = fx + (0.022 if i % 2 == 0 else -0.022)
            verts_bot.append(bm.verts.new((vx, vy, z0)))
            verts_top.append(bm.verts.new((vx, vy, z1)))
        for i in range(len(verts_bot) - 1):
            bm.faces.new((verts_bot[i], verts_bot[i + 1], verts_top[i + 1], verts_top[i]))
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.008)
        bm.normal_update()
        me = bpy.data.meshes.new(f"{name}_m")
        bm.to_mesh(me)
        bm.free()
        for p in me.polygons:
            p.use_smooth = True
        me.materials.append(mat_c)
        ob = bpy.data.objects.new(name, me)
        col.objects.link(ob)
        created.append(tag_obj(ob, wing, room, "fixture", collision_group=name))
        created.append(add_cyl(col, f"{name}_Barra", (fx, y0_c - 0.04, z1 + 0.015), (fx, y1_c + 0.04, z1 + 0.015), 0.012, mat_bar, wing, room, "fixture", collision_group=name))
    return created


def add_door_assembly(
    col: bpy.types.Collection,
    name: str,
    axis: str,
    fixed_coord: float,
    hinge_pos: float,
    width: float,
    z0: float,
    z1: float,
    open_deg: float,
    swing_sign: int,
    dir_sign: int,
    mat_leaf: bpy.types.Material,
    mat_frame: bpy.types.Material,
    lib: PAAssetLibrary,
    wing: str,
    room: str,
    louver_bot: bool = False,
) -> list[bpy.types.Object]:
    """Crea marco + hoja batiente (cerrada o abierta) sin atravesar mobiliario."""
    created: list[bpy.types.Object] = []
    s_a = min(hinge_pos, hinge_pos + dir_sign * width)
    s_b = max(hinge_pos, hinge_pos + dir_sign * width)
    ft = 0.04

    if axis == "X":
        c0, c1 = fixed_coord - 0.055, fixed_coord + 0.055
        created.append(add_box(col, f"{name}_MarcoA", (c0, c1, s_a, s_a + ft, z0, z1), mat_frame, wing, room, "door", collision_group=f"{name}_Frame"))
        created.append(add_box(col, f"{name}_MarcoB", (c0, c1, s_b - ft, s_b, z0, z1), mat_frame, wing, room, "door", collision_group=f"{name}_Frame"))
        created.append(add_box(col, f"{name}_MarcoT", (c0, c1, s_a, s_b, z1 - ft, z1), mat_frame, wing, room, "door", collision_group=f"{name}_Frame"))
    else:
        c0, c1 = fixed_coord - 0.055, fixed_coord + 0.055
        created.append(add_box(col, f"{name}_MarcoA", (s_a, s_a + ft, c0, c1, z0, z1), mat_frame, wing, room, "door", collision_group=f"{name}_Frame"))
        created.append(add_box(col, f"{name}_MarcoB", (s_b - ft, s_b, c0, c1, z0, z1), mat_frame, wing, room, "door", collision_group=f"{name}_Frame"))
        created.append(add_box(col, f"{name}_MarcoT", (s_a, s_b, c0, c1, z1 - ft, z1), mat_frame, wing, room, "door", collision_group=f"{name}_Frame"))

    # Hoja con origen en la bisagra
    leaf_w = max(width - 0.06, 0.40)
    leaf_h = max(z1 - z0 - 0.04, 1.80)
    leaf_t = 0.042
    bm = bmesh.new()
    if axis == "X":
        # En reposo se extiende sobre Y (de 0 a dir_sign * leaf_w)
        y_center = 0.5 * dir_sign * leaf_w
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.0, y_center, 0.5 * leaf_h)) @ Matrix.Diagonal((leaf_t, leaf_w, leaf_h, 1.0)))
        pivot = (fixed_coord, hinge_pos + dir_sign * 0.03, z0 + 0.005)
        rz = swing_sign * dir_sign * math.radians(open_deg)
    else:
        x_center = 0.5 * dir_sign * leaf_w
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((x_center, 0.0, 0.5 * leaf_h)) @ Matrix.Diagonal((leaf_w, leaf_t, leaf_h, 1.0)))
        pivot = (hinge_pos + dir_sign * 0.03, fixed_coord, z0 + 0.005)
        rz = -swing_sign * dir_sign * math.radians(open_deg)

    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_Hoja_m")
    bm.to_mesh(me)
    bm.free()
    assign_box_metric_uvs(me, tile_m=1.0)
    me.materials.append(mat_leaf)

    ob_leaf = bpy.data.objects.new(f"{name}_Hoja", me)
    ob_leaf.location = pivot
    ob_leaf.rotation_euler = (0.0, 0.0, rz)
    col.objects.link(ob_leaf)
    created.append(tag_obj(ob_leaf, wing, room, "door", collision_group=f"{name}_Leaf"))

    # Manija realista BlenderKit (o perilla cilíndrica si faltara el activo)
    hk_x = 0.0 if axis == "X" else dir_sign * (leaf_w - 0.10)
    hk_y = dir_sign * (leaf_w - 0.10) if axis == "X" else 0.0
    rot_m = Euler((0.0, 0.0, rz)).to_matrix()
    hk_p = Vector(pivot) + rot_m @ Vector((hk_x, hk_y, 0.96))
    col_lever = load_real_asset_collection("bk_door_lever")
    if col_lever is not None:
        hinge_local = Vector((0.0, -float(dir_sign), 0.0)) if axis == "X" else Vector((-float(dir_sign), 0.0, 0.0))
        normal_base = Vector((1.0, 0.0, 0.0)) if axis == "X" else Vector((0.0, 1.0, 0.0))
        half_lt = 0.5 * leaf_t
        scale_lv = 0.78  # ~13.5 cm largo real
        for side_tag, sgn in (("A", 1.0), ("B", -1.0)):
            n_dir = (rot_m @ (normal_base * sgn)).normalized()
            x_dir = (rot_m @ hinge_local).normalized()
            z_dir = n_dir
            y_dir = z_dir.cross(x_dir).normalized()
            x_dir = y_dir.cross(z_dir).normalized()
            r_mat = Matrix((x_dir, y_dir, z_dir)).transposed().to_euler()
            # Compensar offset de roseta en bk_door_lever (x = -0.0575 local)
            pos_lv = hk_p + n_dir * (half_lt - 0.002) - x_dir * (-0.0575 * scale_lv)
            ob_lv = bpy.data.objects.new(f"{name}_Manija_{side_tag}", None)
            ob_lv.instance_type = "COLLECTION"
            ob_lv.instance_collection = col_lever
            ob_lv.location = pos_lv
            ob_lv.rotation_euler = r_mat
            ob_lv.scale = (scale_lv, scale_lv, scale_lv)
            col.objects.link(ob_lv)
            created.append(tag_obj(ob_lv, wing, room, "door", collision_group=f"{name}_Leaf"))
    else:
        created.append(
            add_cyl(
                col,
                f"{name}_Perilla",
                (hk_p.x - (0.05 if axis == "X" else 0.0), hk_p.y - (0.05 if axis == "Y" else 0.0), hk_p.z),
                (hk_p.x + (0.05 if axis == "X" else 0.0), hk_p.y + (0.05 if axis == "Y" else 0.0), hk_p.z),
                0.025,
                lib.mats["chrome"],
                wing,
                room,
                "door",
                collision_group=f"{name}_Leaf",
            )
        )
    if louver_bot:
        # Pequeña rejilla inferior visible en puertas de Jefatura y Baño
        lv_w = 0.44
        bm_l = bmesh.new()
        lx_c = 0.0 if axis == "X" else 0.5 * dir_sign * leaf_w
        ly_c = 0.5 * dir_sign * leaf_w if axis == "X" else 0.0
        for k in range(5):
            lz = 0.18 + k * 0.028
            diag = Matrix.Diagonal((leaf_t + 0.012, lv_w, 0.014, 1.0)) if axis == "X" else Matrix.Diagonal((lv_w, leaf_t + 0.012, 0.014, 1.0))
            bmesh.ops.create_cube(bm_l, size=1.0, matrix=Matrix.Translation((lx_c, ly_c, lz)) @ diag)
        bm_l.normal_update()
        me_l = bpy.data.meshes.new(f"{name}_Rej_m")
        bm_l.to_mesh(me_l)
        bm_l.free()
        me_l.materials.append(lib.mats["pvc_white"])
        ob_l = bpy.data.objects.new(f"{name}_Rejilla", me_l)
        ob_l.location = pivot
        ob_l.rotation_euler = (0.0, 0.0, rz)
        col.objects.link(ob_l)
        created.append(tag_obj(ob_l, wing, room, "door", collision_group=f"{name}_Leaf"))

    return created


def add_security_grille_door(
    col: bpy.types.Collection,
    name: str,
    axis: str,
    fixed_coord: float,
    hinge_pos: float,
    width: float,
    z0: float,
    z1: float,
    open_deg: float,
    swing_sign: int,
    dir_sign: int,
    lib: PAAssetLibrary,
    wing: str,
    room: str,
) -> bpy.types.Object:
    """Reja de hierro blanca (fotos 02 Jefatura y 04 Coordinación)."""
    bm = bmesh.new()
    h = z1 - z0
    n_bars = 7
    step = width / (n_bars + 1)
    # Marco + barras verticales + 2 traviesas
    for idx_b in range(n_bars + 2):
        s_off = dir_sign * (idx_b * step)
        if axis == "X":
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.0, s_off, 0.5 * h)) @ Matrix.Diagonal((0.028, 0.026, h, 1.0)))
        else:
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((s_off, 0.0, 0.5 * h)) @ Matrix.Diagonal((0.026, 0.028, h, 1.0)))
    for z_frac in (0.02, 0.36, 0.68, 0.98):
        if axis == "X":
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.0, 0.5 * dir_sign * width, z_frac * h)) @ Matrix.Diagonal((0.028, width, 0.03, 1.0)))
        else:
            bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.5 * dir_sign * width, 0.0, z_frac * h)) @ Matrix.Diagonal((width, 0.028, 0.03, 1.0)))

    bm.normal_update()
    me = bpy.data.meshes.new(f"{name}_m")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(lib.mats["grille_white"])
    ob = bpy.data.objects.new(name, me)
    ob.location = (fixed_coord, hinge_pos, z0) if axis == "X" else (hinge_pos, fixed_coord, z0)
    rz = (swing_sign * dir_sign * math.radians(open_deg)) if axis == "X" else (-swing_sign * dir_sign * math.radians(open_deg))
    ob.rotation_euler = (0.0, 0.0, rz)
    col.objects.link(ob)
    return tag_obj(ob, wing, room, "door", collision_group=f"{name}_Grille")


def world_bbox_room(obj: bpy.types.Object) -> list[float] | None:
    if obj.type == "MESH":
        if not obj.data or len(obj.data.vertices) == 0:
            return None
        mw = obj.matrix_world
        xs, ys, zs = [], [], []
        for v in obj.data.vertices:
            p = mw @ v.co
            xs.append(p.x)
            ys.append(p.y)
            zs.append(p.z)
        return [min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)]
    if obj.type == "EMPTY" and obj.instance_collection:
        bb = None
        for co in obj.instance_collection.objects:
            if co.type == "MESH" and co.data and len(co.data.vertices) > 0:
                m = obj.matrix_world @ co.matrix_world
                pts = [m @ Vector(c) for c in co.bound_box]
                sub = [
                    min(p.x for p in pts), max(p.x for p in pts),
                    min(p.y for p in pts), max(p.y for p in pts),
                    min(p.z for p in pts), max(p.z for p in pts),
                ]
                if bb is None:
                    bb = sub
                else:
                    bb = [
                        min(bb[0], sub[0]), max(bb[1], sub[1]),
                        min(bb[2], sub[2]), max(bb[3], sub[3]),
                        min(bb[4], sub[4]), max(bb[5], sub[5]),
                    ]
        return bb
    return None


def _aabb_overlap(a: list[float], b: list[float], margin: float = -0.008) -> bool:
    return (
        a[1] > b[0] - margin
        and a[0] < b[1] + margin
        and a[3] > b[2] - margin
        and a[2] < b[3] + margin
        and a[5] > b[4] - margin
        and a[4] < b[5] + margin
    )


def check_room_aabb_collisions(
    col: bpy.types.Collection,
    room_id: str,
    margin: float = -0.008,
) -> list[dict[str, Any]]:
    """
    Detecta colisiones reales entre grupos de mobiliario/equipos dentro de una sala
    (excluyendo apilamientos explícitos vía `m1_stack_on`).
    """
    groups: dict[str, dict[str, Any]] = {}
    for o in col.objects:
        if o.get("m1_room") != room_id:
            continue
        role = o.get("m1_role", "")
        if role not in ("furniture", "fixture"):
            continue
        bb = world_bbox_room(o)
        if bb is None:
            continue
        g = o.get("m1_collision_group") or o.name
        stk = o.get("m1_stack_on")
        if g not in groups:
            groups[g] = {"bbox": bb, "stack_on": stk, "objs": [o.name]}
        else:
            prev = groups[g]["bbox"]
            groups[g]["bbox"] = [
                min(prev[0], bb[0]), max(prev[1], bb[1]),
                min(prev[2], bb[2]), max(prev[3], bb[3]),
                min(prev[4], bb[4]), max(prev[5], bb[5]),
            ]
            if stk and not groups[g]["stack_on"]:
                groups[g]["stack_on"] = stk
            groups[g]["objs"].append(o.name)

    keys = sorted(groups.keys())
    hits: list[dict[str, Any]] = []
    for i in range(len(keys)):
        k1 = keys[i]
        g1 = groups[k1]
        for j in range(i + 1, len(keys)):
            k2 = keys[j]
            g2 = groups[k2]
            if g1["stack_on"] == k2 or g2["stack_on"] == k1:
                continue
            if _aabb_overlap(g1["bbox"], g2["bbox"], margin=margin):
                hits.append({
                    "a": k1,
                    "b": k2,
                    "a_bbox": [round(v, 3) for v in g1["bbox"]],
                    "b_bbox": [round(v, 3) for v in g2["bbox"]],
                })
    return hits


# ---------------------------------------------------------------------------
# Cargador y colocación exacta de modelos reales BlenderKit / Poly Haven CC0
# ---------------------------------------------------------------------------

REAL_ASSETS_DIR = Path(__file__).resolve().parents[4] / "escenas/assets/models/m1_ensamblaje"
_REAL_ASSET_COL_CACHE: dict[str, bpy.types.Collection] = {}
_TINTED_MAT_CACHE: dict[tuple[str, str], bpy.types.Material] = {}


def load_real_asset_collection(slug: str) -> bpy.types.Collection | None:
    """Importa `M1_BK_<slug>` desde escenas/assets/models/m1_ensamblaje sin enlazar a scene."""
    col_name = f"M1_BK_{slug}"
    cached = bpy.data.collections.get(col_name)
    if cached is not None and len(cached.all_objects) > 0:
        _REAL_ASSET_COL_CACHE[slug] = cached
        return cached

    blend_path = REAL_ASSETS_DIR / f"{slug}.blend"
    if not blend_path.exists():
        return None

    with bpy.data.libraries.load(str(blend_path), link=False) as (df, dt):
        if col_name in df.collections:
            dt.collections = [col_name]
        elif df.collections:
            dt.collections = [df.collections[0]]

    imported_col = bpy.data.collections.get(col_name) or (dt.collections[0] if dt.collections else None)
    if imported_col is None:
        return None
    if imported_col.name != col_name:
        imported_col.name = col_name

    # Garantizar que jamás quede enlazada al Scene root ni duplicada como *_Tpl_*
    main_scene = bpy.context.scene
    if imported_col.name in main_scene.collection.children:
        main_scene.collection.children.unlink(imported_col)

    _REAL_ASSET_COL_CACHE[slug] = imported_col
    return imported_col


def _make_tinted_mat(
    mat: bpy.types.Material | None,
    mat_prefix: str = "M1_Tint",
    tint_rgba: tuple[float, float, float, float] | None = None,
    tint_mix: float = 0.72,
    tint_roughness: float | None = None,
    tint_metallic: float | None = None,
    hue_shift: float | None = None,
    saturation: float | None = None,
    value_mult: float | None = None,
    blend_type: str = "MIX",
    skip_keywords: tuple[str, ...] = (),
) -> bpy.types.Material | None:
    if mat is None:
        return None
    if skip_keywords and any(k.lower() in mat.name.lower() for k in skip_keywords):
        return mat
    cache_key = (
        mat.name,
        f"{mat_prefix}:{tint_rgba}:{tint_mix}:{tint_roughness}:{tint_metallic}:{hue_shift}:{saturation}:{value_mult}:{blend_type}",
    )
    if cache_key in _TINTED_MAT_CACHE and _TINTED_MAT_CACHE[cache_key].name in bpy.data.materials:
        return _TINTED_MAT_CACHE[cache_key]

    new_m = mat.copy()
    new_m.name = f"{mat_prefix}_{mat.name}"
    if not new_m.use_nodes or new_m.node_tree is None:
        new_m.use_nodes = True
    nt = new_m.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        _TINTED_MAT_CACHE[cache_key] = new_m
        return new_m

    if tint_roughness is not None:
        r_sock = bsdf.inputs.get("Roughness")
        if r_sock is not None:
            for lk in list(r_sock.links):
                nt.links.remove(lk)
            r_sock.default_value = float(tint_roughness)

    if tint_metallic is not None:
        m_sock = bsdf.inputs.get("Metallic")
        if m_sock is not None:
            for lk in list(m_sock.links):
                nt.links.remove(lk)
            m_sock.default_value = float(tint_metallic)

    bc_sock = bsdf.inputs.get("Base Color")
    if bc_sock is not None:
        if bc_sock.is_linked:
            src_sock = bc_sock.links[0].from_socket
            if hue_shift is not None or saturation is not None or value_mult is not None:
                hsv = nt.nodes.new("ShaderNodeHueSaturation")
                hsv.inputs["Hue"].default_value = 0.5 if hue_shift is None else float(hue_shift)
                hsv.inputs["Saturation"].default_value = 1.0 if saturation is None else float(saturation)
                hsv.inputs["Value"].default_value = 1.0 if value_mult is None else float(value_mult)
                nt.links.remove(bc_sock.links[0])
                nt.links.new(src_sock, hsv.inputs["Color"])
                src_sock = hsv.outputs["Color"]
                nt.links.new(src_sock, bc_sock)
            if tint_rgba is not None:
                mix_n = nt.nodes.new("ShaderNodeMixRGB")
                mix_n.blend_type = blend_type
                mix_n.inputs["Fac"].default_value = float(tint_mix)
                mix_n.inputs["Color2"].default_value = tuple(tint_rgba)
                for lk in list(bc_sock.links):
                    nt.links.remove(lk)
                nt.links.new(src_sock, mix_n.inputs["Color1"])
                nt.links.new(mix_n.outputs["Color"], bc_sock)
        elif tint_rgba is not None:
            c0 = tuple(bc_sock.default_value)
            f = float(tint_mix)
            if blend_type == "MULTIPLY":
                bc_sock.default_value = tuple(
                    c0[i] * ((1.0 - f) + f * tint_rgba[i]) if i < 3 else c0[i]
                    for i in range(4)
                )
            else:
                bc_sock.default_value = tuple((1.0 - f) * c0[i] + f * tint_rgba[i] for i in range(4))

    _TINTED_MAT_CACHE[cache_key] = new_m
    return new_m


def _build_merged_real_mesh(
    slug: str,
    name: str,
    rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
    mesh_filter: Any = None,
) -> bpy.types.Mesh | None:
    col_src = load_real_asset_collection(slug)
    if col_src is None:
        return None
    src_objs = [o for o in sorted(col_src.all_objects, key=lambda x: x.name) if o.type == "MESH" and o.data and len(o.data.vertices) > 0]
    if mesh_filter is not None:
        src_objs = [o for o in src_objs if mesh_filter(o)]
    if not src_objs:
        return None

    rot_mat = Euler(rot_euler, "XYZ").to_matrix().to_4x4()

    mat_list: list[bpy.types.Material | None] = []
    mat_idx_map: dict[str, int] = {}
    all_uv_names: list[str] = []
    for o in src_objs:
        for uvl in o.data.uv_layers:
            if uvl.name not in all_uv_names:
                all_uv_names.append(uvl.name)
    if not all_uv_names:
        all_uv_names.append("UVMap")

    bm_all = bmesh.new()
    uv_layers_dst = {nm: bm_all.loops.layers.uv.new(nm) for nm in all_uv_names}

    for o in src_objs:
        me = o.data
        local_mats = list(me.materials)
        slot_remap: dict[int, int] = {}
        if not local_mats:
            slot_remap[0] = 0
            if "__NONE__" not in mat_idx_map:
                mat_idx_map["__NONE__"] = len(mat_list)
                mat_list.append(None)
        else:
            for si, smat in enumerate(local_mats):
                mkey = smat.name if smat else "__NONE__"
                if mkey not in mat_idx_map:
                    mat_idx_map[mkey] = len(mat_list)
                    mat_list.append(smat)
                slot_remap[si] = mat_idx_map[mkey]

        mw = rot_mat @ o.matrix_world
        flip_n = mw.to_3x3().determinant() < 0.0

        bm_part = bmesh.new()
        bm_part.from_mesh(me)
        bmesh.ops.transform(bm_part, matrix=mw, verts=bm_part.verts)
        if flip_n and len(bm_part.faces) > 0:
            bmesh.ops.reverse_faces(bm_part, faces=bm_part.faces)

        part_uvs = {uvl.name: bm_part.loops.layers.uv.get(uvl.name) for uvl in me.uv_layers}
        v_map: dict[int, bmesh.types.BMVert] = {}
        for v in bm_part.verts:
            v_map[v.index] = bm_all.verts.new(v.co)

        for f in bm_part.faces:
            verts_dst = [v_map[lp.vert.index] for lp in f.loops]
            try:
                fdst = bm_all.faces.new(verts_dst)
            except ValueError:
                continue
            fdst.smooth = f.smooth
            fdst.material_index = slot_remap.get(f.material_index, 0)
            for l_src, l_dst in zip(f.loops, fdst.loops):
                for nm, dst_lay in uv_layers_dst.items():
                    src_lay = part_uvs.get(nm)
                    if src_lay is not None:
                        l_dst[dst_lay].uv = l_src[src_lay].uv

        bm_part.free()

    bm_all.normal_update()
    me_out = bpy.data.meshes.new(f"{name}_m")
    bm_all.to_mesh(me_out)
    bm_all.free()
    for m in mat_list:
        me_out.materials.append(m)
    return me_out


def place_real_asset_mesh(
    col: bpy.types.Collection,
    name: str,
    slug: str,
    bounds: tuple[float, float, float, float, float, float],
    rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
    wing: str = "",
    room: str = "",
    role: str = "furniture",
    fit_mode: str = "uniform",
    align_x: str = "center",
    align_y: str = "center",
    align_z: str = "min",
    collision_group: str | None = None,
    stack_on: str | None = None,
    mat_override: bpy.types.Material | None = None,
    tint_kwargs: dict[str, Any] | None = None,
    mesh_filter: Any = None,
) -> bpy.types.Object | None:
    """Coloca una malla real BlenderKit/PolyHaven ajustada con precisión al bbox objetivo."""
    me = _build_merged_real_mesh(slug, name, rot_euler=rot_euler, mesh_filter=mesh_filter)
    if me is None or len(me.vertices) == 0:
        return None

    x0, x1, y0, y1, z0, z1 = bounds
    tdx, tdy, tdz = max(x1 - x0, 1e-4), max(y1 - y0, 1e-4), max(z1 - z0, 1e-4)

    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    rx0, rx1 = min(xs), max(xs)
    ry0, ry1 = min(ys), max(ys)
    rz0, rz1 = min(zs), max(zs)
    rdx, rdy, rdz = max(rx1 - rx0, 1e-5), max(ry1 - ry0, 1e-5), max(rz1 - rz0, 1e-5)

    if fit_mode in ("exact", "stretch"):
        sx, sy, sz = tdx / rdx, tdy / rdy, tdz / rdz
    else:
        s = min(tdx / rdx, tdy / rdy, tdz / rdz)
        sx = sy = sz = s

    # Escalar y re-centrar en origen local (XY centro = 0, base Z = 0)
    cx_raw, cy_raw = 0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1)
    for v in me.vertices:
        v.co = Vector(((v.co.x - cx_raw) * sx, (v.co.y - cy_raw) * sy, (v.co.z - rz0) * sz))
    me.update()

    ndy = rdy * sy
    ndx = rdx * sx
    ndz = rdz * sz
    if align_x == "min":
        loc_x = x0 + 0.5 * ndx
    elif align_x == "max":
        loc_x = x1 - 0.5 * ndx
    else:
        loc_x = 0.5 * (x0 + x1)

    if align_y == "min":
        loc_y = y0 + 0.5 * ndy
    elif align_y == "max":
        loc_y = y1 - 0.5 * ndy
    else:
        loc_y = 0.5 * (y0 + y1)

    if align_z == "max":
        loc_z = z1 - ndz
    elif align_z == "center":
        loc_z = 0.5 * (z0 + z1) - 0.5 * ndz
    else:
        loc_z = z0

    if mat_override is not None:
        me.materials.clear()
        me.materials.append(mat_override)
    elif tint_kwargs:
        for i in range(len(me.materials)):
            me.materials[i] = _make_tinted_mat(me.materials[i], **tint_kwargs)

    ob = bpy.data.objects.new(name, me)
    ob.location = (loc_x, loc_y, loc_z)
    col.objects.link(ob)
    bpy.context.view_layer.update()
    if wing or room:
        return tag_obj(ob, wing, room, role, collision_group=collision_group or name, stack_on=stack_on)
    return ob


def spawn_real_asset_tpl(
    col: bpy.types.Collection,
    name: str,
    slug: str,
    bounds: tuple[float, float, float, float, float, float],
    rot_euler: tuple[float, float, float] = (0.0, 0.0, 0.0),
    wing: str = "",
    room: str = "",
    role: str = "furniture",
    fit_mode: str = "uniform",
    align_x: str = "center",
    align_y: str = "center",
    align_z: str = "min",
    collision_group: str | None = None,
    stack_on: str | None = None,
) -> bpy.types.Object | None:
    """Instancia colección real M1_BK_<slug> como EMPTY ajustado exactamente al bbox objetivo."""
    col_src = load_real_asset_collection(slug)
    if col_src is None:
        return None
    rot_m = Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    pts = [
        rot_m @ o.matrix_world @ v.co
        for o in col_src.all_objects
        if o.type == "MESH" and o.data and len(o.data.vertices) > 0
        for v in o.data.vertices
    ]
    if not pts:
        return None

    rx0, rx1 = min(p.x for p in pts), max(p.x for p in pts)
    ry0, ry1 = min(p.y for p in pts), max(p.y for p in pts)
    rz0, rz1 = min(p.z for p in pts), max(p.z for p in pts)
    rdx, rdy, rdz = max(rx1 - rx0, 1e-5), max(ry1 - ry0, 1e-5), max(rz1 - rz0, 1e-5)

    x0, x1, y0, y1, z0, z1 = bounds
    tdx, tdy, tdz = max(x1 - x0, 1e-4), max(y1 - y0, 1e-4), max(z1 - z0, 1e-4)
    if fit_mode in ("exact", "stretch") and abs(rot_euler[0]) < 1e-3 and abs(rot_euler[1]) < 1e-3:
        # Solo axis-aligned en Z cuando rot_euler no mezcla ejes locales
        if abs(math.sin(rot_euler[2])) > 0.707:
            sx, sy, sz = tdy / rdy, tdx / rdx, tdz / rdz
            ndx, ndy, ndz = tdx, tdy, tdz
        else:
            sx, sy, sz = tdx / rdx, tdy / rdy, tdz / rdz
            ndx, ndy, ndz = tdx, tdy, tdz
    else:
        s = min(tdx / rdx, tdy / rdy, tdz / rdz)
        sx = sy = sz = s
        ndx, ndy, ndz = rdx * s, rdy * s, rdz * s

    rcx, rcy = 0.5 * (rx0 + rx1), 0.5 * (ry0 + ry1)
    if align_x == "min":
        tx = x0 + 0.5 * ndx
    elif align_x == "max":
        tx = x1 - 0.5 * ndx
    else:
        tx = 0.5 * (x0 + x1)

    if align_y == "min":
        ty = y0 + 0.5 * ndy
    elif align_y == "max":
        ty = y1 - 0.5 * ndy
    else:
        ty = 0.5 * (y0 + y1)

    if align_z == "max":
        tz = z1 - ndz
    elif align_z == "center":
        tz = 0.5 * (z0 + z1) - 0.5 * ndz
    else:
        tz = z0

    ob = bpy.data.objects.new(name, None)
    ob.instance_type = "COLLECTION"
    ob.instance_collection = col_src
    ob.scale = (sx, sy, sz)
    ob.rotation_euler = rot_euler
    s_eff_z = (ndz / rdz)
    ob.location = (tx - rcx * (ndx / rdx), ty - rcy * (ndy / rdy), tz - rz0 * s_eff_z)
    col.objects.link(ob)
    bpy.context.view_layer.update()
    if wing or room:
        return tag_obj(ob, wing, room, role, collision_group=collision_group or name, stack_on=stack_on)
    return ob

