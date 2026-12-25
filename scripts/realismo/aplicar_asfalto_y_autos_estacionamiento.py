"""
scripts/realismo/aplicar_asfalto_y_autos_estacionamiento.py

Mejoras puntuales sobre `09_MAESTRO_REALISMO.blend` (Blender 3.6.23 / 4.5.9,
idempotente, guardado atómico en %TEMP%, empaca texturas 2K):
  1. Reemplaza `Ext_Asfalto_Aeropuerto_PBR` y `Ext_Asfalto_Bahias_PBR` por un
     shader World Space dual-escala realista usando Poly Haven:
       - `aerial_asphalt_01` (2K: parches, grietas y desgaste visibles desde 32 m)
       - `road_damaged_clean` (2K: agregado grueso realista visible de cerca)
     con anti-tiling, variación macro de desgaste/polvo costero, Roughness
     0.54..0.90 y relieve Normal (1.15) + Bump (0.22).
  2. Alinea matemáticamente `Estac_Vehiculo_16` .. `Estac_Vehiculo_29` al centro
     y ángulo exacto de los cajones reales formados por las líneas blancas
     `Estac_Linea_*` (excluyendo `Espina`), respetando la altura Z original y
     sin tocar `Estac_Vehiculo_11..15` (isla Bismarckia).

Uso:
  C:\\Python314\\python.exe scripts/realismo/aplicar_asfalto_y_autos_estacionamiento.py --prepare-assets
  C:\\Python314\\python.exe scripts/realismo/aplicar_asfalto_y_autos_estacionamiento.py
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

GDRIVE_ROOT = Path(r"G:\Mi unidad\Planos IUAC")
MASTER_REALISMO = GDRIVE_ROOT / "escenas" / "trabajo" / "00_realismo" / "09_MAESTRO_REALISMO.blend"
PH_ASPH_DIR = GDRIVE_ROOT / "escenas" / "assets" / "polyhaven_realismo" / "asphalt_realismo"
DEFAULT_BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 3.6\blender.exe")
UA = {"User-Agent": "Mozilla/5.0"}

ASPH_CANDIDATES = {
    "macro": ("aerial_asphalt_01", "asphalt_06"),
    "micro": ("road_damaged_clean", "asphalt_07"),
}
TARGET_MATS = ("Ext_Asfalto_Aeropuerto_PBR", "Ext_Asfalto_Bahias_PBR")


def _download_file(url: str, dst: Path, min_bytes: int = 15_000, timeout: int = 90) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_size >= min_bytes:
        return
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    if len(data) < min_bytes:
        raise RuntimeError(f"Archivo demasiado pequeño ({len(data)} B): {url}")
    tmp = dst.with_suffix(dst.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(str(tmp), str(dst))
    print(f"[asphalt_assets] DL {dst.name} ({len(data) / 1024.0:.1f} KB)", flush=True)


def prepare_assets() -> int:
    PH_ASPH_DIR.mkdir(parents=True, exist_ok=True)
    chosen: dict[str, dict[str, str]] = {}
    for role, ids in ASPH_CANDIDATES.items():
        ok = False
        for aid in ids:
            try:
                with urllib.request.urlopen(
                    urllib.request.Request(f"https://api.polyhaven.com/files/{aid}", headers=UA),
                    timeout=30,
                ) as r:
                    meta = json.loads(r.read().decode("utf-8"))
                urls = {}
                for k, tag in (("Diffuse", "diff"), ("nor_gl", "nor"), ("Rough", "rough")):
                    urls[tag] = meta[k]["2k"]["jpg"]["url"]
                files = {}
                for tag, url in urls.items():
                    fname = f"{role}_{aid}_{tag}_2k.jpg"
                    dst = PH_ASPH_DIR / fname
                    _download_file(url, dst)
                    files[tag] = fname
                chosen[role] = {"id": aid, **files}
                print(f"[asphalt_assets] {role} -> {aid}", flush=True)
                ok = True
                break
            except Exception as e:
                print(f"[asphalt_assets] WARN {aid} falló: {e}", flush=True)
        if not ok:
            raise RuntimeError(f"No se pudo descargar ninguna textura Poly Haven para {role}")

    (PH_ASPH_DIR / "manifest.json").write_text(json.dumps(chosen, indent=2), encoding="utf-8")
    return 0


def _spec_input(bsdf: Any) -> Any:
    return bsdf.inputs.get("Specular IOR Level") or bsdf.inputs.get("Specular")


def _mix_node(nt: Any, data_type: str, blend_type: str = "MIX", loc: tuple[float, float] = (0, 0)) -> tuple[Any, Any, Any, Any, Any]:
    if data_type == "RGBA":
        try:
            n = nt.nodes.new("ShaderNodeMix")
            n.data_type = "RGBA"
            n.blend_type = blend_type
            n.location = loc
            return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]
        except Exception:
            n = nt.nodes.new("ShaderNodeMixRGB")
            n.blend_type = blend_type
            n.location = loc
            return n, n.inputs["Fac"], n.inputs["Color1"], n.inputs["Color2"], n.outputs["Color"]
    else:
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type = "FLOAT"
        n.location = loc
        return n, n.inputs[0], n.inputs[2], n.inputs[3], n.outputs[0]


def _load_and_pack(bpy: Any, fp: Path, colorspace: str) -> Any:
    img = bpy.data.images.get(fp.name) or bpy.data.images.load(str(fp), check_existing=True)
    img.colorspace_settings.name = colorspace
    if img.packed_file is None:
        img.pack()
    return img


def _upgrade_asphalt_material(bpy: Any, mat_name: str, imgs: dict[str, Any], value_mult: float) -> bool:
    mat = bpy.data.materials.get(mat_name)
    if mat is None:
        print(f"[asphalt] WARN no existe material {mat_name}", flush=True)
        return False
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (1180, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (860, 0)
    sp = _spec_input(bsdf)
    if sp is not None:
        sp.default_value = 0.28
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    geom = nt.nodes.new("ShaderNodeNewGeometry")
    geom.location = (-1560, 0)

    # Anti-tiling macro (aéreo)
    mp_m1 = nt.nodes.new("ShaderNodeMapping")
    mp_m1.location = (-1280, 420)
    mp_m1.inputs["Scale"].default_value = (0.065, 0.065, 0.065)
    nt.links.new(geom.outputs["Position"], mp_m1.inputs["Vector"])

    mp_m2 = nt.nodes.new("ShaderNodeMapping")
    mp_m2.location = (-1280, 120)
    mp_m2.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(37.0))
    mp_m2.inputs["Scale"].default_value = (0.032, 0.032, 0.032)
    nt.links.new(geom.outputs["Position"], mp_m2.inputs["Vector"])

    # Capa micro cercana (agregado grueso)
    mp_mic = nt.nodes.new("ShaderNodeMapping")
    mp_mic.location = (-1280, -340)
    mp_mic.inputs["Scale"].default_value = (0.28, 0.28, 0.28)
    nt.links.new(geom.outputs["Position"], mp_mic.inputs["Vector"])

    # Ruido anti-tiling + variación de desgaste/polvo costero
    n_tile = nt.nodes.new("ShaderNodeTexNoise")
    n_tile.location = (-1280, -680)
    n_tile.inputs["Scale"].default_value = 0.045
    n_tile.inputs["Detail"].default_value = 6.0
    n_tile.inputs["Roughness"].default_value = 0.65
    nt.links.new(geom.outputs["Position"], n_tile.inputs["Vector"])

    n_wear = nt.nodes.new("ShaderNodeTexNoise")
    n_wear.location = (-1280, -940)
    n_wear.inputs["Scale"].default_value = 0.14
    n_wear.inputs["Detail"].default_value = 5.0
    n_wear.inputs["Roughness"].default_value = 0.60
    nt.links.new(geom.outputs["Position"], n_wear.inputs["Vector"])

    def dual_macro(key: str, y: float) -> Any:
        t1 = nt.nodes.new("ShaderNodeTexImage")
        t1.location = (-980, y + 120)
        t1.image = imgs[key]
        nt.links.new(mp_m1.outputs["Vector"], t1.inputs["Vector"])

        t2 = nt.nodes.new("ShaderNodeTexImage")
        t2.location = (-980, y - 120)
        t2.image = imgs[key]
        nt.links.new(mp_m2.outputs["Vector"], t2.inputs["Vector"])

        _, mf, m1, m2, mo = _mix_node(nt, "RGBA", "MIX", (-680, y))
        nt.links.new(n_tile.outputs["Fac"], mf)
        nt.links.new(t1.outputs["Color"], m1)
        nt.links.new(t2.outputs["Color"], m2)
        return mo

    def micro_tex(key: str, y: float) -> Any:
        tm = nt.nodes.new("ShaderNodeTexImage")
        tm.location = (-680, y)
        tm.image = imgs[key]
        nt.links.new(mp_mic.outputs["Vector"], tm.inputs["Vector"])
        return tm.outputs["Color"]

    mac_diff = dual_macro("macro_diff", 620)
    mac_nor = dual_macro("macro_nor", 180)
    mac_rgh = dual_macro("macro_rough", -240)

    mic_diff = micro_tex("micro_diff", 420)
    mic_nor = micro_tex("micro_nor", -40)
    mic_rgh = micro_tex("micro_rough", -480)

    # Mezcla macro (65%) + micro (35%)
    _, df, d1, d2, d_out = _mix_node(nt, "RGBA", "MIX", (-340, 520))
    df.default_value = 0.35
    nt.links.new(mac_diff, d1)
    nt.links.new(mic_diff, d2)

    # Variación macro de desgaste (±16% rodaduras oscuras vs polvo soleado)
    mr_w = nt.nodes.new("ShaderNodeMapRange")
    mr_w.clamp = True
    mr_w.location = (-340, 780)
    mr_w.inputs["From Min"].default_value = 0.28
    mr_w.inputs["From Max"].default_value = 0.72
    mr_w.inputs["To Min"].default_value = 0.84
    mr_w.inputs["To Max"].default_value = 1.16
    nt.links.new(n_tile.outputs["Fac"], mr_w.inputs["Value"])

    hsv_col = nt.nodes.new("ShaderNodeHueSaturation")
    hsv_col.location = (-80, 540)
    hsv_col.inputs["Saturation"].default_value = 0.82
    hsv_col.inputs["Value"].default_value = value_mult
    nt.links.new(d_out, hsv_col.inputs["Color"])

    _, wm_f, wm_1, wm_2, wm_out = _mix_node(nt, "RGBA", "MULTIPLY", (220, 540))
    wm_f.default_value = 0.75
    nt.links.new(hsv_col.outputs["Color"], wm_1)
    nt.links.new(mr_w.outputs["Result"], wm_2)

    # Toque sutil de polvo costero en zonas altas del ruido
    _, dust_f, dust_1, dust_2, dust_out = _mix_node(nt, "RGBA", "MIX", (480, 500))
    mr_dust = nt.nodes.new("ShaderNodeMapRange")
    mr_dust.clamp = True
    mr_dust.location = (220, 300)
    mr_dust.inputs["From Min"].default_value = 0.56
    mr_dust.inputs["From Max"].default_value = 0.88
    mr_dust.inputs["To Min"].default_value = 0.0
    mr_dust.inputs["To Max"].default_value = 0.16
    nt.links.new(n_wear.outputs["Fac"], mr_dust.inputs["Value"])
    nt.links.new(mr_dust.outputs["Result"], dust_f)
    nt.links.new(wm_out, dust_1)
    dust_2.default_value = (0.28, 0.25, 0.20, 1.0)
    nt.links.new(dust_out, bsdf.inputs["Base Color"])

    # Roughness 0.54..0.90 modulado por textura + desgaste
    _, rf, r1, r2, r_out = _mix_node(nt, "RGBA", "MIX", (-120, -280))
    rf.default_value = 0.35
    nt.links.new(mac_rgh, r1)
    nt.links.new(mic_rgh, r2)

    _, rw_f, rw_1, rw_2, rw_out = _mix_node(nt, "FLOAT", "MIX", (180, -300))
    rw_f.default_value = 0.30
    nt.links.new(r_out, rw_1)
    nt.links.new(n_wear.outputs["Fac"], rw_2)

    mr_rgh = nt.nodes.new("ShaderNodeMapRange")
    mr_rgh.clamp = True
    mr_rgh.location = (460, -280)
    mr_rgh.inputs["From Min"].default_value = 0.0
    mr_rgh.inputs["From Max"].default_value = 1.0
    mr_rgh.inputs["To Min"].default_value = 0.54
    mr_rgh.inputs["To Max"].default_value = 0.90
    nt.links.new(rw_out, mr_rgh.inputs["Value"])
    nt.links.new(mr_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    # Relieve físico: Normal Map (1.15) + Bump fino (0.22, dist 0.03)
    _, nf, n1, n2, n_out = _mix_node(nt, "RGBA", "MIX", (-120, 80))
    nf.default_value = 0.42
    nt.links.new(mac_nor, n1)
    nt.links.new(mic_nor, n2)

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (220, 80)
    nmap.inputs["Strength"].default_value = 1.15
    nt.links.new(n_out, nmap.inputs["Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (520, -40)
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.03
    nt.links.new(n_wear.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(nmap.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    print(f"[asphalt] Shader realista aplicado -> {mat_name} (value={value_mult:.2f})", flush=True)
    return True


def _align_public_parking_cars(bpy: Any) -> None:
    from mathutils import Matrix, Vector  # type: ignore

    # 1. Leer todas las líneas blancas de cajón en el estacionamiento público
    #    Agrupadas por prefijo de fila (ej. Estac_Linea_SO4N, Estac_Linea_SO4S, Estac_Linea_SO5...)
    rows: dict[str, list[dict[str, Any]]] = {}
    pat = re.compile(r"^(Estac_Linea_[A-Za-z0-9]+)_(\d+)$")
    for o in bpy.data.objects:
        if o.type != "MESH" or "espina" in o.name.lower():
            continue
        m = pat.match(o.name)
        if not m:
            continue
        verts_w = [o.matrix_world @ v.co for v in o.data.vertices]
        if len(verts_w) < 2:
            continue
        xs = [p.x for p in verts_w]
        ys = [p.y for p in verts_w]
        if max(xs) < -25.0 or min(xs) > 120.0 or max(ys) < -90.0 or min(ys) > 75.0:
            continue
        # Calcular eje longitudinal principal en XY mediante pares más lejanos
        mx = sum(xs) / len(xs)
        my = sum(ys) / len(ys)
        best_d2 = -1.0
        best_dx, best_dy = 1.0, 0.0
        for i in range(len(verts_w)):
            for j in range(i + 1, len(verts_w)):
                dx = verts_w[j].x - verts_w[i].x
                dy = verts_w[j].y - verts_w[i].y
                d2 = dx * dx + dy * dy
                if d2 > best_d2:
                    best_d2 = d2
                    best_dx, best_dy = dx, dy
        ln = math.hypot(best_dx, best_dy)
        if ln < 2.2:
            continue
        ux, uy = best_dx / ln, best_dy / ln
        # Normalizar dirección para comparar ángulos de manera consistente
        if ux < -1e-4 or (abs(ux) <= 1e-4 and uy < 0.0):
            ux, uy = -ux, -uy
        prefix = m.group(1)
        idx = int(m.group(2))
        rows.setdefault(prefix, []).append({
            "name": o.name,
            "idx": idx,
            "mx": mx,
            "my": my,
            "ux": ux,
            "uy": uy,
            "len": ln,
            "angle": math.atan2(uy, ux),
        })

    # 2. Construir todos los cajones válidos entre líneas consecutivas paralelas (2.2..3.4 m)
    bays: list[dict[str, Any]] = []
    for prefix, lines in sorted(rows.items()):
        if len(lines) < 2:
            continue
        lines.sort(key=lambda d: d["idx"])
        for i in range(len(lines) - 1):
            a, b = lines[i], lines[i + 1]
            # Paralelas: producto punto cercano a 1
            dot = abs(a["ux"] * b["ux"] + a["uy"] * b["uy"])
            if dot < 0.96:
                continue
            vx, vy = b["mx"] - a["mx"], b["my"] - a["my"]
            dist = math.hypot(vx, vy)
            # Distancia perpendicular entre las dos líneas del cajón
            perp = abs(vx * (-a["uy"]) + vy * a["ux"])
            if not (2.1 <= perp <= 3.5 and dist <= 4.5):
                continue
            cx = 0.5 * (a["mx"] + b["mx"])
            cy = 0.5 * (a["my"] + b["my"])
            bays.append({
                "row": prefix,
                "cx": cx,
                "cy": cy,
                "angle": a["angle"],
                "perp": perp,
                "used": False,
                "label": f"{prefix}[{a['idx']}-{b['idx']}]",
            })

    print(f"[cars] Filas detectadas: {len(rows)} | Cajones válidos: {len(bays)}", flush=True)

    # 3. Calibrar el offset angular local del eje longitudinal de los coches usando
    #    Estac_Vehiculo_11..15 (isla Bismarckia, ya bien alineados respecto a sus líneas).
    ref_offsets = []
    for o in bpy.data.objects:
        if any(o.name.startswith(f"Estac_Vehiculo_{k}_") for k in range(11, 16)):
            p = o.matrix_world.translation
            # Buscar cajón más cercano
            nearest = min(bays, key=lambda bb: math.hypot(bb["cx"] - p.x, bb["cy"] - p.y), default=None)
            if nearest and math.hypot(nearest["cx"] - p.x, nearest["cy"] - p.y) < 3.0:
                car_rz = o.matrix_world.to_euler().z
                diff = math.atan2(math.sin(car_rz - nearest["angle"]), math.cos(car_rz - nearest["angle"]))
                # Reducir módulo pi para saber si el coche está a 0° o +90° respecto a la línea
                diff_mod = (diff + math.pi * 0.5) % math.pi - math.pi * 0.5
                ref_offsets.append(diff_mod)
    # Si la mayoría está cerca de ±90°, el eje largo del modelo es Y (+pi/2); si cerca de 0°, es X (0)
    if ref_offsets:
        avg_abs = sum(abs(v) for v in ref_offsets) / len(ref_offsets)
        model_axis_offset = math.pi * 0.5 if avg_abs > math.pi * 0.25 else 0.0
        print(f"[cars] Calibración isla Bismarckia: avg_abs={math.degrees(avg_abs):.1f}° -> offset={math.degrees(model_axis_offset):.1f}°", flush=True)
    else:
        # Fallback: el modelo Audi/Sedan en este blend tiene eje largo en Y (+90°)
        model_axis_offset = math.pi * 0.5
        print("[cars] Calibración fallback -> offset=90.0°", flush=True)

    # 4. Marcar cajones ya ocupados por Estac_Vehiculo_11..15 (no se mueven)
    for o in bpy.data.objects:
        if any(o.name.startswith(f"Estac_Vehiculo_{k}_") for k in range(11, 16)):
            p = o.matrix_world.translation
            for bb in bays:
                if math.hypot(bb["cx"] - p.x, bb["cy"] - p.y) < 1.8:
                    bb["used"] = True

    # 5. Reubicar Estac_Vehiculo_16..29 al cajón libre más cercano con orientación exacta
    rng = random.Random(2026)
    targets = []
    for k in range(16, 30):
        for o in bpy.data.objects:
            if o.name.startswith(f"Estac_Vehiculo_{k}_"):
                targets.append(o)
                break

    def _angle_diff_mod_pi(a: float, b: float) -> float:
        d = (a - b + math.pi * 0.5) % math.pi - math.pi * 0.5
        return d

    aligned_count = 0
    for o in targets:
        p0 = o.matrix_world.translation.copy()
        rz0 = o.matrix_world.to_euler().z
        free_bays = [bb for bb in bays if not bb["used"]]
        if not free_bays:
            print(f"[cars] WARN sin cajones libres para {o.name}", flush=True)
            continue
        best = min(free_bays, key=lambda bb: math.hypot(bb["cx"] - p0.x, bb["cy"] - p0.y))
        dist_m = math.hypot(best["cx"] - p0.x, best["cy"] - p0.y)
        best["used"] = True

        # Mantener sentido (de frente o en reversa) más cercano al ángulo mundo original
        cand1 = best["angle"] + model_axis_offset
        cand2 = cand1 + math.pi
        d1 = abs(math.atan2(math.sin(cand1 - rz0), math.cos(cand1 - rz0)))
        d2 = abs(math.atan2(math.sin(cand2 - rz0), math.cos(cand2 - rz0)))
        new_rz = (cand1 if d1 <= d2 else cand2) + math.radians(rng.uniform(-1.5, 1.5))

        # Aplicar posición y rotación en espacio MUNDO (respetando transform del parent)
        if o.parent is not None:
            sc_vec = o.matrix_world.to_scale()
            mw_new = (
                Matrix.Translation(Vector((best["cx"], best["cy"], p0.z)))
                @ Matrix.Rotation(new_rz, 4, "Z")
                @ Matrix.Diagonal((sc_vec.x, sc_vec.y, sc_vec.z, 1.0))
            )
            local_new = o.parent.matrix_world.inverted() @ mw_new
            loc_l, rot_q, sc_l = local_new.decompose()
            o.location = loc_l
            o.rotation_euler = rot_q.to_euler(o.rotation_mode if o.rotation_mode != "QUATERNION" else "XYZ")
            o.scale = sc_l
        else:
            o.location = Vector((best["cx"], best["cy"], p0.z))
            o.rotation_euler.z = new_rz
        aligned_count += 1
        print(
            f"[cars] {o.name}: ({p0.x:.2f},{p0.y:.2f}) rz_w={math.degrees(rz0):.1f}° "
            f"-> {best['label']} ({best['cx']:.2f},{best['cy']:.2f}) rz_w={math.degrees(new_rz):.1f}° (Δ={dist_m:.2f}m)",
            flush=True,
        )

    print(f"[cars] Vehículos alineados: {aligned_count}/{len(targets)}", flush=True)


def run_blender_worker(args: argparse.Namespace) -> int:
    import bpy  # type: ignore

    t0 = time.time()
    in_blend = Path(args.input).resolve()
    out_blend = Path(args.output).resolve()
    assets_dir = Path(args.assets_dir).resolve()
    manifest_p = assets_dir / "manifest.json"
    if not manifest_p.is_file():
        raise FileNotFoundError(f"Falta manifest.json en {assets_dir}; ejecuta --prepare-assets primero.")
    manifest = json.loads(manifest_p.read_text(encoding="utf-8"))

    print(f"[asphalt_cars] Abriendo {in_blend} ...", flush=True)
    bpy.ops.wm.open_mainfile(filepath=str(in_blend))
    size_before_mb = in_blend.stat().st_size / 1048576.0

    imgs = {}
    for role in ("macro", "micro"):
        for tag in ("diff", "nor", "rough"):
            cs = "sRGB" if tag == "diff" else "Non-Color"
            imgs[f"{role}_{tag}"] = _load_and_pack(bpy, assets_dir / manifest[role][tag], cs)

    _upgrade_asphalt_material(bpy, "Ext_Asfalto_Aeropuerto_PBR", imgs, value_mult=0.78)
    _upgrade_asphalt_material(bpy, "Ext_Asfalto_Bahias_PBR", imgs, value_mult=0.84)
    _upgrade_asphalt_material(bpy, "M3_Asfalto_Vial_PBR", imgs, value_mult=0.76)
    _upgrade_asphalt_material(bpy, "M3_Asfalto_Interseccion_PBR", imgs, value_mult=0.78)
    if not args.skip_cars:
        _align_public_parking_cars(bpy)

    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print(f"[asphalt_cars] WARN pack_all: {e}", flush=True)

    unpacked = [
        img.name for img in bpy.data.images
        if img.source == "FILE" and img.packed_file is None and img.users > 0
    ]
    webp_imgs = [
        img.name for img in bpy.data.images
        if img.name.lower().endswith(".webp") or (img.filepath and img.filepath.lower().endswith(".webp"))
    ]
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend), compress=True)
    size_after_mb = out_blend.stat().st_size / 1048576.0
    print(
        f"[asphalt_cars] LISTO | {size_before_mb:.1f} -> {size_after_mb:.1f} MB | "
        f"unpacked={len(unpacked)} | webp={len(webp_imgs)} | {time.time() - t0:.1f}s",
        flush=True,
    )
    return 0


def run_controller(args: argparse.Namespace) -> int:
    in_blend = Path(args.input).resolve() if args.input else MASTER_REALISMO
    assets_dir = Path(args.assets_dir).resolve() if args.assets_dir else PH_ASPH_DIR
    if not (assets_dir / "manifest.json").is_file():
        prepare_assets()

    with tempfile.TemporaryDirectory(prefix="iuac_asph_") as tmp_dir:
        tmp_out = Path(tmp_dir) / in_blend.name
        cmd = [
            str(DEFAULT_BLENDER), "-b", "--factory-startup", "--python-exit-code", "1",
            "--python", str(Path(__file__).resolve()),
            "--", "--blender-worker",
            "--input", str(in_blend),
            "--output", str(tmp_out),
            "--assets-dir", str(assets_dir),
        ]
        if args.skip_cars:
            cmd.append("--skip-cars")
        proc = subprocess.run(cmd)
        if proc.returncode != 0 or not tmp_out.is_file():
            return 1
        part = in_blend.with_name(f"{in_blend.name}.part")
        part.unlink(missing_ok=True)
        shutil.copy2(tmp_out, part)
        os.replace(str(part), str(in_blend))
        print(f"[controller] Guardado atómico -> {in_blend} ({in_blend.stat().st_size / 1048576.0:.1f} MB)", flush=True)
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = argv[1:]
    p = argparse.ArgumentParser()
    p.add_argument("--prepare-assets", action="store_true")
    p.add_argument("--blender-worker", action="store_true")
    p.add_argument("--skip-cars", action="store_true")
    p.add_argument("--input", default="")
    p.add_argument("--output", default="")
    p.add_argument("--assets-dir", default=str(PH_ASPH_DIR))
    return p.parse_args(argv)


if __name__ == "__main__":
    a = parse_args(sys.argv)
    if a.prepare_assets:
        raise SystemExit(prepare_assets())
    if a.blender_worker:
        raise SystemExit(run_blender_worker(a))
    raise SystemExit(run_controller(a))
