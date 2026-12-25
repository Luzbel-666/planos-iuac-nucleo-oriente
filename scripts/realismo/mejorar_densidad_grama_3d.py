"""
scripts/realismo/mejorar_densidad_grama_3d.py

Actualiza la grama 3D instalada en `09_MAESTRO_REALISMO.blend` para que cubra
el suelo de forma **tupida y fotorrealista** (sin suelo pelado entre mechones):
  1. Reemplaza los mechones individuales diminutos por 4 parches compuestos
     ("Carpet Patches" de ~0.95 m de ancho con 14 mechones densamente
     solapados de `grass_medium_01` + `grass_bermuda_01`, apoyados en Z=0).
  2. Mantiene instanciación pura en Geometry Nodes (sin `Realize Instances`,
     `show_viewport = False`, `show_render = True`) sobre las mismas 43,368
     posiciones ya filtradas con BVHTree anti-colisión (cero briznas en cancha,
     aceras, brocales ni edificios).
  3. Oscurece y enriquece los materiales base `M3_Grama_Silvestre` y
     `M3_Cesped_Mediana` (verde oliva profundo + suelo oscuro mate) para crear
     sombras de contacto reales entre las briznas 3D.
"""
from __future__ import annotations

import argparse
import hashlib
import json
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

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
ASSETS_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")
STATS_JSON = PROJECT_ROOT / "04_Trabajo en equipo" / "00_Integracion_Final" / "grama_3d_stats.json"


def _get_bsdf(mat: Any) -> Any:
    if not mat.use_nodes or mat.node_tree is None:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None


def _enrich_soil_turf_material(bpy: Any, mat_name: str) -> bool:
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return False
    nt = mat.node_tree
    bsdf = _get_bsdf(mat)
    if bsdf is None:
        return False

    # Rescatar el enlace original de Base Color y Normal antes de borrar nodos IUAC_Grama_*
    base_inp = bsdf.inputs.get("Base Color")
    n_inp = bsdf.inputs.get("Normal")
    orig_color_sock = None
    orig_normal_sock = None

    # Si ya existía nuestro HSV/Mix previo, rastrear el socket original aguas arriba
    hsv_prev = nt.nodes.get("IUAC_Grama_Darken_HSV")
    if hsv_prev and hsv_prev.inputs["Color"].is_linked:
        orig_color_sock = hsv_prev.inputs["Color"].links[0].from_socket
    elif base_inp and base_inp.is_linked and not base_inp.links[0].from_node.name.startswith("IUAC_Grama_"):
        orig_color_sock = base_inp.links[0].from_socket
    else:
        # Recuperar el último Mix (Legacy) de color original (ej. Mix (Legacy).005) que quedó suelto
        for cand_name in ("Mix (Legacy).005", "Mix (Legacy).004", "Mix (Legacy).003", "Mix (Legacy)"):
            cn = nt.nodes.get(cand_name)
            if cn and cn.type == "MIX_RGB" and not cn.name.startswith("IUAC_"):
                orig_color_sock = cn.outputs["Color"]
                break
        if orig_color_sock is None:
            for n in nt.nodes:
                if n.type == "TEX_IMAGE" and n.image and "diff" in n.image.name.lower():
                    orig_color_sock = n.outputs["Color"]
                    break

    if n_inp and n_inp.is_linked and not n_inp.links[0].from_node.name.startswith("IUAC_Grama_"):
        orig_normal_sock = n_inp.links[0].from_socket
    else:
        for cand_type in ("BUMP", "NORMAL_MAP"):
            for n in nt.nodes:
                if n.type == cand_type and not n.name.startswith("IUAC_"):
                    orig_normal_sock = n.outputs["Normal"]
                    break
            if orig_normal_sock is not None:
                break

    # Quitar nodos anteriores IUAC_Grama_* para reconstruir limpio
    for n in list(nt.nodes):
        if n.name.startswith("IUAC_Grama_"):
            nt.nodes.remove(n)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.name = "IUAC_Grama_Macro_TexCoord"
    tex_coord.location = (bsdf.location.x - 860, bsdf.location.y - 240)

    noise_macro = nt.nodes.new("ShaderNodeTexNoise")
    noise_macro.name = "IUAC_Grama_Macro_Noise"
    noise_macro.location = (bsdf.location.x - 640, bsdf.location.y - 180)
    noise_macro.inputs["Scale"].default_value = 0.08
    noise_macro.inputs["Detail"].default_value = 7.0
    noise_macro.inputs["Roughness"].default_value = 0.68
    nt.links.new(tex_coord.outputs["Object"], noise_macro.inputs["Vector"])

    # Verde oliva tropical profundo emparejado con las briznas 3D (elimina moteado aéreo)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.name = "IUAC_Grama_Macro_Ramp"
    ramp.location = (bsdf.location.x - 420, bsdf.location.y - 180)
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.022, 0.038, 0.010, 1.0)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.048, 0.072, 0.018, 1.0)
    nt.links.new(noise_macro.outputs["Fac"], ramp.inputs["Fac"])

    if base_inp is not None:
        hsv = nt.nodes.new("ShaderNodeHueSaturation")
        hsv.name = "IUAC_Grama_Darken_HSV"
        hsv.location = (bsdf.location.x - 420, bsdf.location.y + 120)
        hsv.inputs["Hue"].default_value = 0.505
        hsv.inputs["Saturation"].default_value = 1.05
        hsv.inputs["Value"].default_value = 0.28

        mix_col = nt.nodes.new("ShaderNodeMixRGB")
        mix_col.name = "IUAC_Grama_Macro_Mix"
        mix_col.blend_type = "MIX"
        mix_col.inputs["Fac"].default_value = 0.72
        mix_col.location = (bsdf.location.x - 190, bsdf.location.y + 90)
        if orig_color_sock is not None:
            nt.links.new(orig_color_sock, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = (0.08, 0.11, 0.03, 1.0)
        nt.links.new(hsv.outputs["Color"], mix_col.inputs["Color1"])
        nt.links.new(ramp.outputs["Color"], mix_col.inputs["Color2"])
        nt.links.new(mix_col.outputs["Color"], base_inp)

    if n_inp is not None and orig_normal_sock is not None:
        nt.links.new(orig_normal_sock, n_inp)

    r_inp = bsdf.inputs.get("Roughness")
    if r_inp is not None:
        for lk in list(r_inp.links):
            nt.links.remove(lk)
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.name = "IUAC_Grama_Rough_Range"
        mr.location = (bsdf.location.x - 210, bsdf.location.y - 120)
        mr.inputs["To Min"].default_value = 0.80
        mr.inputs["To Max"].default_value = 0.94
        nt.links.new(noise_macro.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], r_inp)

    spec_inp = bsdf.inputs.get("Specular")
    if spec_inp is not None and not spec_inp.is_linked:
        spec_inp.default_value = 0.22

    return True


def _build_carpet_patch_mesh(
    bpy: Any,
    bmesh: Any,
    patch_name: str,
    source_objs: list[Any],
    clump_count: int,
    patch_radius: float,
    scale_range: tuple[float, float],
    rng: random.Random,
) -> Any:
    """Combina N mechones solapados en 1 sola malla compacta (patch) de ~0.95 m de ancho."""
    from mathutils import Matrix  # type: ignore

    bm_out = bmesh.new()
    mat_list: list[Any] = []
    mat_to_idx: dict[str, int] = {}

    # Mapa de uv layer por nombre
    uv_layer_name = "UVMap"
    out_uv = bm_out.loops.layers.uv.new(uv_layer_name)

    for i in range(clump_count):
        src = rng.choice(source_objs)
        src_mesh = src.data
        if len(src_mesh.polygons) == 0:
            continue

        # Distribución tipo disco uniforme (centro denso + borde orgánico)
        if i == 0:
            r = 0.0
        else:
            r = patch_radius * math.sqrt(rng.random())
        ang = rng.uniform(0.0, 2.0 * math.pi)
        tx = r * math.cos(ang)
        ty = r * math.sin(ang)
        rz = rng.uniform(0.0, 2.0 * math.pi)
        sc_xy = rng.uniform(scale_range[0], scale_range[1])
        sc_z = rng.uniform(scale_range[0] * 0.92, scale_range[1] * 1.18)

        mat_xform = (
            Matrix.Translation((tx, ty, 0.0))
            @ Matrix.Rotation(rz, 4, "Z")
            @ Matrix.Diagonal((sc_xy, sc_xy, sc_z, 1.0))
        )

        # Mapear material slots del src al patch combinado
        slot_remap: dict[int, int] = {}
        for si, m in enumerate(src_mesh.materials):
            if m is None:
                continue
            if m.name not in mat_to_idx:
                mat_to_idx[m.name] = len(mat_list)
                mat_list.append(m)
            slot_remap[si] = mat_to_idx[m.name]

        bm_src = bmesh.new()
        bm_src.from_mesh(src_mesh)
        bm_src.transform(mat_xform)
        src_uv = bm_src.loops.layers.uv.active

        vert_map = {}
        for v in bm_src.verts:
            vert_map[v.index] = bm_out.verts.new(v.co)
        for f in bm_src.faces:
            try:
                nf = bm_out.faces.new([vert_map[v.index] for v in f.verts])
                nf.smooth = f.smooth
                nf.material_index = slot_remap.get(f.material_index, 0)
                if src_uv is not None:
                    for ol, nl in zip(f.loops, nf.loops):
                        nl[out_uv].uv = ol[src_uv].uv
            except ValueError:
                pass
        bm_src.free()

    mesh_out = bpy.data.meshes.new(f"{patch_name}_Mesh")
    bm_out.to_mesh(mesh_out)
    bm_out.free()
    for m in mat_list:
        mesh_out.materials.append(m)
    mesh_out.update()

    obj = bpy.data.objects.new(patch_name, mesh_out)
    obj.hide_render = False
    obj.hide_viewport = False
    return obj


def _rebuild_gn_node_group(bpy: Any, ng_name: str, col: Any) -> Any:
    ng = bpy.data.node_groups.get(ng_name)
    if ng is not None:
        bpy.data.node_groups.remove(ng, do_unlink=True)
    ng = bpy.data.node_groups.new(name=ng_name, type="GeometryNodeTree")
    ng.inputs.new("NodeSocketGeometry", "Geometry")
    ng.outputs.new("NodeSocketGeometry", "Geometry")

    n_in = ng.nodes.new("NodeGroupInput")
    n_in.location = (-600, 0)
    n_out = ng.nodes.new("NodeGroupOutput")
    n_out.location = (420, 0)

    n_col = ng.nodes.new("GeometryNodeCollectionInfo")
    n_col.location = (-360, -200)
    n_col.transform_space = "RELATIVE"
    n_col.inputs["Collection"].default_value = col
    n_col.inputs["Separate Children"].default_value = True
    n_col.inputs["Reset Children"].default_value = True

    n_rz = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_rz.data_type = "FLOAT"
    n_rz.inputs["Name"].default_value = "grama_rot_z"
    n_rz.location = (-560, -400)
    n_tx = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_tx.data_type = "FLOAT"
    n_tx.inputs["Name"].default_value = "grama_tilt_x"
    n_tx.location = (-560, -560)
    n_ty = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_ty.data_type = "FLOAT"
    n_ty.inputs["Name"].default_value = "grama_tilt_y"
    n_ty.location = (-560, -720)

    def _active_out(node: Any) -> Any:
        return next(o for o in node.outputs if o.enabled)

    n_rot = ng.nodes.new("ShaderNodeCombineXYZ")
    n_rot.location = (-320, -480)
    ng.links.new(_active_out(n_tx), n_rot.inputs["X"])
    ng.links.new(_active_out(n_ty), n_rot.inputs["Y"])
    ng.links.new(_active_out(n_rz), n_rot.inputs["Z"])

    n_sc_attr = ng.nodes.new("GeometryNodeInputNamedAttribute")
    n_sc_attr.data_type = "FLOAT"
    n_sc_attr.inputs["Name"].default_value = "grama_scale"
    n_sc_attr.location = (-560, -900)
    n_sc = ng.nodes.new("ShaderNodeCombineXYZ")
    n_sc.location = (-320, -900)
    ng.links.new(_active_out(n_sc_attr), n_sc.inputs["X"])
    ng.links.new(_active_out(n_sc_attr), n_sc.inputs["Y"])
    ng.links.new(_active_out(n_sc_attr), n_sc.inputs["Z"])

    n_inst = ng.nodes.new("GeometryNodeInstanceOnPoints")
    n_inst.location = (80, 0)
    n_inst.inputs["Pick Instance"].default_value = True

    ng.links.new(n_in.outputs["Geometry"], n_inst.inputs["Points"])
    ng.links.new(n_col.outputs["Instances"], n_inst.inputs["Instance"])
    ng.links.new(n_rot.outputs["Vector"], n_inst.inputs["Rotation"])
    ng.links.new(n_sc.outputs["Vector"], n_inst.inputs["Scale"])
    ng.links.new(n_inst.outputs["Instances"], n_out.inputs["Geometry"])
    return ng


def run_blender_worker(args: argparse.Namespace) -> int:
    import bmesh  # type: ignore
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()

    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = round(in_blend.stat().st_size / (1024 * 1024), 2)

    # Seleccionar SOLO los mechones frondosos y ricos ya importados
    col_hero_old = bpy.data.collections.get("_Tpl_PH_Grama_Hero")
    col_prad_old = bpy.data.collections.get("_Tpl_PH_Grama_Pradera")

    hero_src = []
    if col_hero_old:
        for o in col_hero_old.objects:
            if o.type == "MESH" and o.data and len(o.data.polygons) >= 450:
                if "dead" not in o.name.lower() and "geometry_nodes" not in o.name.lower():
                    hero_src.append(o)
    prad_src = []
    if col_prad_old:
        for o in col_prad_old.objects:
            if o.type == "MESH" and o.data and 200 <= len(o.data.polygons) <= 1300:
                if "dead" not in o.name.lower() and "lod2" in o.name.lower():
                    prad_src.append(o)
    if not prad_src:
        prad_src = hero_src

    print(f"[carpet] Fuentes frondosas Hero={len(hero_src)} | Pradera LOD2={len(prad_src)}")
    for o in hero_src[:5]:
        print(f"  src_hero: {o.name} (p={len(o.data.polygons)})")
    for o in prad_src[:5]:
        print(f"  src_prad: {o.name} (p={len(o.data.polygons)})")

    if not hero_src:
        raise RuntimeError("No hay mechones frondosos en _Tpl_PH_Grama_Hero.")

    # Crear colecciones de parches compuestos (no enlazadas a scene.collection, fake_user=True)
    for cname in ("_Tpl_PH_Carpet_Hero", "_Tpl_PH_Carpet_Pradera"):
        old = bpy.data.collections.get(cname)
        if old:
            for o in list(old.objects):
                bpy.data.objects.remove(o, do_unlink=True)
            bpy.data.collections.remove(old)

    col_cp_hero = bpy.data.collections.new("_Tpl_PH_Carpet_Hero")
    col_cp_hero.use_fake_user = True
    col_cp_prad = bpy.data.collections.new("_Tpl_PH_Carpet_Pradera")
    col_cp_prad.use_fake_user = True

    rng = random.Random(101)
    hero_patches = []
    for i in range(4):
        pobj = _build_carpet_patch_mesh(
            bpy, bmesh, f"TplPH_Carpet_Hero_{i+1:02d}",
            hero_src, clump_count=16, patch_radius=0.65, scale_range=(1.45, 2.05), rng=rng
        )
        col_cp_hero.objects.link(pobj)
        hero_patches.append((pobj.name, len(pobj.data.polygons)))
        print(f"  PATCH HERO: {pobj.name} | polys={len(pobj.data.polygons)}")

    prad_patches = []
    for i in range(4):
        pobj = _build_carpet_patch_mesh(
            bpy, bmesh, f"TplPH_Carpet_Prad_{i+1:02d}",
            prad_src, clump_count=14, patch_radius=0.90, scale_range=(2.00, 2.80), rng=rng
        )
        col_cp_prad.objects.link(pobj)
        prad_patches.append((pobj.name, len(pobj.data.polygons)))
        print(f"  PATCH PRAD: {pobj.name} | polys={len(pobj.data.polygons)}")

    # Re-apuntar Geometry Nodes a los nuevos Carpet Patches (sin tocar nubes de puntos)
    ng_hero = _rebuild_gn_node_group(bpy, "GN_IUAC_Grama3D_Hero", col_cp_hero)
    ng_prad = _rebuild_gn_node_group(bpy, "GN_IUAC_Grama3D_Pradera", col_cp_prad)

    o_hero = bpy.data.objects.get("Realismo_Grama3D_Puntos_Hero")
    if o_hero:
        mod = o_hero.modifiers.get("GN_Grama3D")
        if mod:
            mod.node_group = ng_hero
            mod.show_viewport = False
            mod.show_render = True
    o_prad = bpy.data.objects.get("Realismo_Grama3D_Puntos_Pradera")
    if o_prad:
        mod = o_prad.modifiers.get("GN_Grama3D")
        if mod:
            mod.node_group = ng_prad
            mod.show_viewport = False
            mod.show_render = True

    # Oscurecer/enriquecer suelo base bajo los parches 3D
    soil_mats = []
    for mn in ("M3_Grama_Silvestre", "M3_Cesped_Mediana"):
        if _enrich_soil_turf_material(bpy, mn):
            soil_mats.append(mn)
    print(f"[carpet] Suelos base enriquecidos: {soil_mats}")

    # Ajustar brillo/translucidez/hoja seca en grass_medium_01.002 para un verde tropical vivo
    gm_mat = bpy.data.materials.get("grass_medium_01.002")
    if gm_mat and gm_mat.use_nodes and gm_mat.node_tree:
        for node in gm_mat.node_tree.nodes:
            if node.type == "GROUP" and node.node_tree and "grass_medium_01" in node.node_tree.name.lower():
                for sock_nm, val in (("Value", 1.22), ("Translucency", 0.35), ("Dead Amount", 0.15)):
                    inp = node.inputs.get(sock_nm)
                    if inp is not None and not inp.is_linked:
                        inp.default_value = val
                print(f"[carpet] Ajustado grupo {node.name} en grass_medium_01.002 (Value=1.22, Translucency=0.35, Dead=0.15)")

    # Limpiar ligeramente el brillo excesivo de los mechones de Poly Haven
    for mat in bpy.data.materials:
        if "grass_medium" in mat.name.lower() or "grass_bermuda" in mat.name.lower():
            bsdf = _get_bsdf(mat)
            if bsdf:
                sp = bsdf.inputs.get("Specular")
                if sp and not sp.is_linked:
                    sp.default_value = 0.28

    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = round(out_blend.stat().st_size / (1024 * 1024), 2)
    print(f"[carpet] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | {time.time() - t0:.1f}s")
    return 0


def run_controller() -> int:
    with tempfile.TemporaryDirectory(prefix="iuac_carpet_") as tmp_dir:
        tmp_out = Path(tmp_dir) / MASTER_REALISMO.name
        cmd = [
            str(DEFAULT_BLENDER),
            "-b",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            "--blender-worker",
            "--input",
            str(MASTER_REALISMO),
            "--output",
            str(tmp_out),
        ]
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            print(f"[ERROR] rc={proc.returncode}", file=sys.stderr)
            return 1
        part = MASTER_REALISMO.with_name(f"{MASTER_REALISMO.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(MASTER_REALISMO))
        print(f"[controller] Guardado -> {MASTER_REALISMO} ({MASTER_REALISMO.stat().st_size / 1048576:.1f} MB)")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller())
