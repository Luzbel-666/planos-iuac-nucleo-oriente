#!/usr/bin/env python3
"""
scripts/realismo/restaurar_recepcion_pb_textura_original.py

Restaura en `10_MAESTRO_REALISMO_L8_OPT.blend` el material crema original
`RecP_Estuco_Crema` de `09_MAESTRO_REALISMO.blend` (solo lectura) sobre la pared
de Recepcion PB (`PB_RecP_Estuco_Pedroso_Renovado`), reutilizando las imagenes
empaquetadas ya existentes en L8_OPT (sin duplicar ni desempaquetar) y
verificando que `Bano_Piso_Granito_Gris.002` y los 9 `LOCKED_MATERIALS` queden
intactos.

Uso (Blender 3.6.23 LTS):
  blender -b --factory-startup escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend \
    --python-exit-code 1 --python scripts/realismo/restaurar_recepcion_pb_textura_original.py -- \
    --source-09 escenas/trabajo/00_realismo/09_MAESTRO_REALISMO.blend \
    --output escenas/trabajo/00_realismo/10_MAESTRO_REALISMO_L8_OPT.blend
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from iuac_core.mesh_ops import safe_save_blend  # noqa: E402

LOCKED_MATERIALS: tuple[str, ...] = (
    "Pared_Estuco_Azul_Aviacion",
    "Int_Terrazzo_PB_Gris",
    "Int_Azul_Liso_PB",
    "Int_Techo_Blanco_Mate",
    "Int_Pared_Blanca_Satin",
    "Int_Zocalo_Gris_Medio",
    "Int_Terrazzo_Escalera_Claro",
    "Int_Gris_Tablero_Medio",
    "Int_Metal_Oscuro",
)

ANCHOR_OBJECTS: tuple[str, ...] = (
    "INT_FINAL_Edificio_IUAC_Root",
    "SVBC_Pistas_15_33_y_02_20",
)

SRC_MAT_NAME = "RecP_Estuco_Crema"
DST_MAT_NAME = "PB_RecP_Estuco_Pedroso_Renovado"
FLOOR_MAT_NAME = "Bano_Piso_Granito_Gris.002"
FLOOR_IMG_NAME = "piso_granito_gris_color.png.002"

EXISTING_IMG_MAP: tuple[tuple[str, str, str], ...] = (
    ("diffuseoriginal", "Stucco Wall V3_diffuseOriginal.jpg.001", "sRGB"),
    ("normal", "Stucco Wall V3_normal.jpg", "Non-Color"),
    ("smoothness", "Stucco Wall V3_smoothness.jpg", "Non-Color"),
    ("height", "Stucco Wall V3_height.tiff", "Non-Color"),
)


def _mat_signature(mat: Any) -> str:
    payload: dict[str, Any] = {
        "name": mat.name,
        "use_nodes": bool(mat.use_nodes),
        "nodes": [],
        "links": [],
    }
    if mat.use_nodes and mat.node_tree is not None:
        nt = mat.node_tree
        for nd in sorted(nt.nodes, key=lambda n: n.name):
            inputs = []
            for inp in nd.inputs:
                dv = getattr(inp, "default_value", None)
                if dv is not None:
                    try:
                        val = [round(float(x), 5) for x in dv]
                    except TypeError:
                        try:
                            val = round(float(dv), 5)
                        except (TypeError, ValueError):
                            val = str(dv)
                else:
                    val = None
                inputs.append((inp.name, val))
            img = getattr(nd, "image", None)
            payload["nodes"].append({
                "name": nd.name,
                "type": nd.type,
                "image": img.name if img is not None else None,
                "inputs": inputs,
            })
        for lk in sorted(
            nt.links,
            key=lambda l: (l.from_node.name, l.from_socket.name, l.to_node.name, l.to_socket.name),
        ):
            payload["links"].append([lk.from_node.name, lk.from_socket.name, lk.to_node.name, lk.to_socket.name])
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _matrix_flat(obj: Any) -> list[float]:
    return [float(v) for row in obj.matrix_world for v in row]


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Restaura RecP_Estuco_Crema original en recepcion PB de L8_OPT.")
    ap.add_argument(
        "--source-09",
        default=str(REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"),
    )
    ap.add_argument(
        "--output",
        default=str(REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L8_OPT.blend"),
    )
    return ap.parse_args(argv)


def main() -> int:
    import bpy  # type: ignore

    args = _parse_args()
    src09 = Path(args.source_09).resolve()
    out_p = Path(args.output).resolve()

    if out_p.name in ("09_MAESTRO_REALISMO.blend", "10_MAESTRO_REALISMO_L4.blend"):
        raise PermissionError(f"Bloqueado: no se permite sobrescribir maestro inmutable {out_p.name}")
    if not src09.is_file():
        raise FileNotFoundError(f"No existe source-09: {src09}")

    # 1. Snapshots de integridad
    locked_pre = {}
    for mn in LOCKED_MATERIALS:
        m = bpy.data.materials.get(mn)
        if m is not None:
            locked_pre[mn] = _mat_signature(m)

    anchors_pre = {}
    for an in ANCHOR_OBJECTS:
        o = bpy.data.objects.get(an)
        if o is not None:
            anchors_pre[an] = _matrix_flat(o)

    old_mat = bpy.data.materials.get(DST_MAT_NAME)
    if old_mat is None:
        raise RuntimeError(f"No se encontro material destino {DST_MAT_NAME}")

    # Idempotencia: si ya esta restaurado (scale ~7.5, normal 1.45, 0 voronoi), solo verificar
    already_ok = False
    if old_mat.use_nodes and old_mat.node_tree is not None:
        nds = list(old_mat.node_tree.nodes)
        has_vor = any(n.type == "TEX_VORONOI" for n in nds)
        has_75 = any(
            n.type == "MAPPING" and all(abs(float(n.inputs["Scale"].default_value[i]) - 7.5) < 1e-2 for i in range(3))
            for n in nds
        )
        has_145 = any(
            n.type == "NORMAL_MAP" and abs(float(n.inputs["Strength"].default_value) - 1.45) < 1e-2
            for n in nds
        )
        already_ok = (not has_vor) and has_75 and has_145

    if already_ok:
        print(f"[RESTAURAR_RECP] {DST_MAT_NAME} ya coincide con {SRC_MAT_NAME} (idempotente).", flush=True)
    else:
        # 2. Verificar imagenes empaquetadas destino existentes en L8_OPT
        resolved_imgs: list[tuple[str, Any, str]] = []
        for token, img_name, cs in EXISTING_IMG_MAP:
            im = bpy.data.images.get(img_name)
            if im is None:
                raise RuntimeError(f"Falta imagen empaquetada esperada en L8_OPT: {img_name}")
            if im.packed_file is None:
                raise RuntimeError(f"Imagen no esta empaquetada en L8_OPT: {img_name}")
            resolved_imgs.append((token, im, cs))

        # 3. Importar RecP_Estuco_Crema desde 09_MAESTRO_REALISMO.blend (solo lectura)
        existing_mats_before = set(bpy.data.materials.keys())
        with bpy.data.libraries.load(str(src09), link=False) as (data_from, data_to):
            if SRC_MAT_NAME not in data_from.materials:
                raise RuntimeError(f"No existe {SRC_MAT_NAME} en {src09}")
            data_to.materials = [SRC_MAT_NAME]

        new_mat = next((m for m in data_to.materials if m is not None), None)
        if new_mat is None:
            raise RuntimeError(f"Fallo la importacion de {SRC_MAT_NAME}")
        if new_mat.name in existing_mats_before:
            raise RuntimeError(f"Colision inesperada de nombre al importar {SRC_MAT_NAME}")

        # 4. Re-vincular TEX_IMAGE a las imagenes ya empaquetadas en L8_OPT
        relinked = []
        if new_mat.use_nodes and new_mat.node_tree is not None:
            for nd in new_mat.node_tree.nodes:
                if nd.type == "TEX_IMAGE" and nd.image is not None:
                    nm_low = nd.image.name.lower()
                    matched = False
                    for token, target_im, target_cs in resolved_imgs:
                        if token in nm_low:
                            nd.image = target_im
                            nd.image.colorspace_settings.name = target_cs
                            relinked.append((nd.name, target_im.name, target_cs))
                            matched = True
                            break
                    if not matched:
                        raise RuntimeError(f"Imagen no mapeada en {SRC_MAT_NAME}: {nd.image.name}")

        # 5. Remapear usuarios y conservar nombre canonico
        old_mat.user_remap(new_mat)
        bpy.data.materials.remove(old_mat)
        new_mat.name = DST_MAT_NAME
        print(f"[RESTAURAR_RECP] Remapeado {SRC_MAT_NAME} -> {DST_MAT_NAME} | relinked={relinked}", flush=True)

        # 6. Purga de duplicados huerfanos importados temporalmente
        purged_passes = []
        for _ in range(3):
            try:
                p = bpy.data.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
                purged_passes.append(int(p))
            except Exception as exc:
                purged_passes.append(f"err:{exc}")
        print(f"[RESTAURAR_RECP] orphans_purge={purged_passes}", flush=True)

    # 7. Aserciones obligatorias post-proceso
    final_mat = bpy.data.materials.get(DST_MAT_NAME)
    assert final_mat is not None and final_mat.use_nodes and final_mat.node_tree is not None
    nds = list(final_mat.node_tree.nodes)
    assert not any(n.type == "TEX_VORONOI" for n in nds), "Aun hay nodos TEX_VORONOI en PB_RecP_Estuco_Pedroso_Renovado"
    assert any(
        n.type == "MAPPING" and all(abs(float(n.inputs["Scale"].default_value[i]) - 7.5) < 1e-2 for i in range(3))
        for n in nds
    ), "Mapping scale != (7.5, 7.5, 7.5)"
    assert any(
        n.type == "NORMAL_MAP" and abs(float(n.inputs["Strength"].default_value) - 1.45) < 1e-2
        for n in nds
    ), "Normal Map strength != 1.45"

    floor_mat = bpy.data.materials.get(FLOOR_MAT_NAME)
    assert floor_mat is not None and floor_mat.use_nodes and floor_mat.node_tree is not None
    floor_imgs = [
        n.image.name for n in floor_mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image is not None
    ]
    assert FLOOR_IMG_NAME in floor_imgs, f"{FLOOR_IMG_NAME} no presente en {FLOOR_MAT_NAME}: {floor_imgs}"

    for mn, sig0 in locked_pre.items():
        m = bpy.data.materials.get(mn)
        assert m is not None and _mat_signature(m) == sig0, f"LOCKED_MATERIAL alterado: {mn}"

    max_delta = 0.0
    for an, m0 in anchors_pre.items():
        o = bpy.data.objects.get(an)
        assert o is not None, f"Anclaje perdido: {an}"
        m1 = _matrix_flat(o)
        max_delta = max(max_delta, max(abs(a - b) for a, b in zip(m0, m1)))
    assert max_delta < 1e-6, f"Matrix delta excedido: {max_delta}"

    unpacked = [
        im.name
        for im in bpy.data.images
        if im.name not in ("Render Result", "Viewer Node")
        and im.type != "RENDER_RESULT"
        and im.source == "FILE"
        and im.packed_file is None
    ]
    assert len(unpacked) == 0, f"Imagenes sin empaquetar detectadas ({len(unpacked)}): {unpacked[:10]}"

    # 8. Guardado atomico
    saved = safe_save_blend(
        bpy,
        out_p,
        protected_paths=(
            src09,
            REPO_ROOT / "escenas" / "trabajo" / "00_realismo" / "10_MAESTRO_REALISMO_L4.blend",
        ),
        compress=True,
    )
    print(
        f"[RESTAURAR_RECP] OK -> {saved} ({saved.stat().st_size / 1048576:.2f} MiB) | "
        f"locked_intact={len(locked_pre)} max_delta={max_delta:.2e} unpacked=0",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
