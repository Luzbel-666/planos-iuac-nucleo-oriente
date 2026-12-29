"""
scripts/realismo/alinear_losas_plaza_obelisco_baer.py

Alinea las juntas de dilatación (Brick Texture) y la proyección de textura
de las losas de concreto de la plaza central frente a la marquesina BAER
(`Isla_Central_Relleno`, bajo `BAER_Obelisco_Blanco`) con la grilla exacta
del aeropuerto (+10.22° CCW) y con los bordes de las caminerías y parterres
de césped (`NC`, `SC`, `NE`, `SE`).

Causa raíz:
  - En `Ext_Acera_Concreto_Losas`, el nodo `Brick Texture` estaba conectado
    directamente a `Geometry.Position` (ejes del mundo 0°), generando juntas
    en diagonal a ~10.22° respecto a las aceras en cruz y al obelisco.
  - Los 2 nodos `Mapping` del concreto también tenían `rot_z = 0°`.

Solución quirúrgica e idempotente:
  - Clona `Ext_Acera_Concreto_Losas` -> `Ext_Acera_Concreto_Losas_BAER_1022`
    para NO alterar otras 51 aceras que puedan tener distinta orientación.
  - Inserta un nodo `ShaderNodeMapping` (POINT, `rot_z = -10.22°`,
    `loc = (12.085, -10.892, 0.0)`) entre `Geometry.Position` y `Brick Texture`
    con `Brick Width = 1.80 m` y `Row Height = 2.00 m`, de modo que las juntas
    coinciden al milímetro con el cruce de caminerías (1.80 m × 2.00 m) y el
    obelisco descansa centrado sobre una losa completa sin cortes diagonales.
  - Rota también `Mapping` y `Mapping.001` a `rot_z = -10.22°` en el clon.
  - Asigna el clon a ambos slots de `Isla_Central_Relleno`.

Compatible con Blender 3.6.23 LTS y Blender 4.5.9 LTS (save atómico).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

WORKSPACE = Path(r"c:\Users\javie\OneDrive\Escritorio\Javier\IUAC\Planos IUAC")
MASTER_BLEND = WORKSPACE / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L4.blend"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")

SCRIPT_VERSION = "baer_obelisco_losas_1022_v1"
TARGET_OBJ = "Isla_Central_Relleno"
SRC_MAT = "Ext_Acera_Concreto_Losas"
DST_MAT = "Ext_Acera_Concreto_Losas_BAER_1022"

# Grilla aeropuerto exacta medida en Isla_Central_Cesped_NC/SC/NE/SE y BAER_Obelisco_Blanco
AIRPORT_DEG = 10.22
U_ORIGIN = -12.085   # borde oeste de caminería E-O (ancho 1.80 m: -12.085..-10.285)
V_ORIGIN = 10.892    # borde sur de caminería N-S (ancho 2.00 m: 10.892..12.892)
SLAB_W = 1.80
SLAB_H = 2.00


def run_in_blender(args: argparse.Namespace) -> None:
    import bpy

    obj = bpy.data.objects.get(TARGET_OBJ)
    if obj is None:
        raise RuntimeError(f"No se encontró {TARGET_OBJ}")

    existing_ver = bpy.context.scene.get("realismo_baer_losas_1022_sig", "")
    mat_dst = bpy.data.materials.get(DST_MAT)
    already_applied = (
        existing_ver == SCRIPT_VERSION
        and mat_dst is not None
        and all(m == mat_dst for m in obj.data.materials if m is not None)
    )

    report: dict[str, Any] = {
        "blend": bpy.data.filepath,
        "script_version": SCRIPT_VERSION,
        "target_obj": TARGET_OBJ,
        "src_mat": SRC_MAT,
        "dst_mat": DST_MAT,
        "airport_deg": AIRPORT_DEG,
        "slab_size_m": [SLAB_W, SLAB_H],
        "uv_origin": [U_ORIGIN, V_ORIGIN],
        "already_applied": already_applied,
        "changed": False,
        "dry_run": args.dry_run,
    }

    if args.dry_run:
        report["changed"] = not already_applied
        _write_report(args.report, report)
        print(json.dumps(report, indent=2), flush=True)
        return

    if already_applied and not args.force:
        _write_report(args.report, report)
        print(json.dumps(report, indent=2), flush=True)
        return

    src = bpy.data.materials.get(SRC_MAT)
    if src is None:
        raise RuntimeError(f"No se encontró material fuente {SRC_MAT}")

    if mat_dst is not None:
        bpy.data.materials.remove(mat_dst, do_unlink=True)
    mat_dst = src.copy()
    mat_dst.name = DST_MAT
    mat_dst.use_nodes = True

    nt = mat_dst.node_tree
    geom = next((n for n in nt.nodes if n.type == "NEW_GEOMETRY"), None)
    brk = next((n for n in nt.nodes if n.type == "TEX_BRICK"), None)
    if geom is None or brk is None:
        raise RuntimeError(f"Faltan nodos Geometry/Brick Texture en {SRC_MAT}")

    rot_rad = -math.radians(AIRPORT_DEG)

    # 1. Nodo Mapping dedicado para alinear Brick Texture (M = T @ R @ I)
    mp_brk = nt.nodes.new("ShaderNodeMapping")
    mp_brk.name = "BAER_Losas_Brick_Map_1022"
    mp_brk.vector_type = "POINT"
    mp_brk.location = (brk.location.x - 240, brk.location.y)
    mp_brk.inputs["Location"].default_value = (-U_ORIGIN, -V_ORIGIN, 0.0)
    mp_brk.inputs["Rotation"].default_value = (0.0, 0.0, rot_rad)
    mp_brk.inputs["Scale"].default_value = (1.0, 1.0, 1.0)

    # Quitar enlaces previos hacia Brick Texture.Vector
    for lk in list(nt.links):
        if lk.to_node == brk and lk.to_socket.name == "Vector":
            nt.links.remove(lk)
    nt.links.new(geom.outputs["Position"], mp_brk.inputs["Vector"])
    nt.links.new(mp_brk.outputs["Vector"], brk.inputs["Vector"])

    # Tamaño exacto de losa para empatar con las 2 caminerías de 1.80 m y 2.00 m
    brk.inputs["Scale"].default_value = 1.0
    brk.inputs["Brick Width"].default_value = SLAB_W
    brk.inputs["Row Height"].default_value = SLAB_H
    brk.offset = 0.0

    # 2. Alinear también la veta/textura de los nodos Mapping del concreto a -10.22°
    rotated_mappings = []
    for n in nt.nodes:
        if n.type == "MAPPING" and n != mp_brk:
            n.inputs["Rotation"].default_value = (0.0, 0.0, rot_rad)
            rotated_mappings.append(n.name)

    # 3. Asignar el clon únicamente a Isla_Central_Relleno
    slots_updated = 0
    for i in range(len(obj.data.materials)):
        obj.data.materials[i] = mat_dst
        slots_updated += 1

    bpy.context.scene["realismo_baer_losas_1022_sig"] = SCRIPT_VERSION
    report["rotated_mappings"] = rotated_mappings
    report["slots_updated"] = slots_updated
    report["unpacked_file_images"] = [
        im.name for im in bpy.data.images if im.source == "FILE" and im.packed_file is None
    ]
    report["changed"] = True

    blend_path = Path(bpy.data.filepath)
    tmp_path = blend_path.with_suffix(".baer_losas.tmp.blend")
    bpy.ops.wm.save_as_mainfile(filepath=str(tmp_path), compress=True)
    os.replace(tmp_path, blend_path)
    report["saved_bytes"] = blend_path.stat().st_size

    _write_report(args.report, report)
    print(json.dumps(report, indent=2), flush=True)


def _write_report(path_str: str | None, data: dict[str, Any]) -> None:
    if not path_str:
        return
    rp = Path(path_str)
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    if "--" in sys.argv:
        argv = sys.argv[sys.argv.index("--") + 1 :]
        ap = argparse.ArgumentParser()
        ap.add_argument("--dry-run", action="store_true")
        ap.add_argument("--force", action="store_true")
        ap.add_argument("--report", type=str, default=None)
        args = ap.parse_args(argv)
        run_in_blender(args)
        return

    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=str, default=str(MASTER_BLEND))
    ap.add_argument("--blender", type=str, default=str(DEFAULT_BLENDER))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--report", type=str, default=None)
    args = ap.parse_args()

    cmd = [args.blender, "--background", args.blend, "--python", __file__, "--"]
    if args.dry_run:
        cmd.append("--dry-run")
    if args.force:
        cmd.append("--force")
    if args.report:
        cmd.extend(["--report", args.report])
    raise SystemExit(subprocess.call(cmd))


if __name__ == "__main__":
    main()
