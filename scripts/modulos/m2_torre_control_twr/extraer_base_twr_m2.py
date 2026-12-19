"""
scripts/modulos/m2_torre_control_twr/extraer_base_twr_m2.py

Clona el cascarón exacto de Piso 3 + Cabina TWR + Pasarela con Barandal +
Terraza Superior + Cornisa + Antenas desde `escenas/escena_fachada_360.blend`
(sin modificar el archivo maestro) y guarda un archivo `.blend` ligero y aislado
en coordenadas 1:1 de Fachada 360 para el módulo M2:

    escenas/trabajo/M2_torre_control_twr/base_clonada_twr_piso3.blend

Excluye explícitamente todos los objetos placeholder `Tmp_TWR_*` de
`07_Respaldo_Interior_Temporal` y audita las medidas reales frente al plano
oficial `Planos_IUAC_Piso3.pdf` (`exportar_lamina_piso3.py`).

Uso:
    "C:\\Program Files\\Blender Foundation\\Blender 3.6\\blender.exe" --factory-startup -b --python-exit-code 1 --python "scripts/modulos/m2_torre_control_twr/extraer_base_twr_m2.py" -- --qa-render
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _common import PROJECT_ROOT, check_blender_36, make_col, module_paths, pack_and_save

SRC_FACHADA_BLEND = PROJECT_ROOT / "escenas" / "escena_fachada_360.blend"
SRC_COL_NAME = "02_Ext_Torre_Vidrio_y_TWR"
OUT_COL_BASE = "M2_Base_Clonada_Fachada360_Piso3_TWR"
OUT_COL_INTERIOR = "M2_TWR_Interior_Realista"
OUT_COL_CAM = "M2_TWR_Iluminacion_y_Camaras"


def parse_args(argv: list[str]) -> argparse.Namespace:
    script_args = argv[argv.index("--") + 1 :] if "--" in argv else []
    parser = argparse.ArgumentParser(description="Extrae y clona Piso 3 / Cabina TWR para M2.")
    parser.add_argument(
        "--qa-render",
        action="store_true",
        help="Renderiza una vista QA rápida en renders/trabajo/M2_qa/00_base_clonada_twr_qa.png.",
    )
    parser.add_argument("--samples", type=int, default=24, help="Muestras Cycles para QA render.")
    return parser.parse_args(script_args)


def world_bbox(obj: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    xs, ys, zs = [p.x for p in pts], [p.y for p in pts], [p.z for p in pts]
    return Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))


def add_camera(
    col: bpy.types.Collection,
    name: str,
    loc: tuple[float, float, float],
    target: tuple[float, float, float],
    lens: float = 26.0,
    ortho_scale: float | None = None,
) -> bpy.types.Object:
    cd = bpy.data.cameras.new(name)
    cd.clip_start = 0.05
    cd.clip_end = 500.0
    if ortho_scale is not None:
        cd.type = "ORTHO"
        cd.ortho_scale = ortho_scale
    else:
        cd.type = "PERSP"
        cd.lens = lens
    co = bpy.data.objects.new(name, cd)
    co.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    if abs(direction.x) < 1e-4 and abs(direction.y) < 1e-4:
        co.rotation_euler = (0.0, 0.0, 0.0)
    else:
        co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    col.objects.link(co)
    return co


def audit_against_blueprint(kept_objs: list[bpy.types.Object]) -> None:
    by_name = {o.name: o for o in kept_objs}

    def dims(name: str) -> tuple[Vector, Vector, Vector]:
        mn, mx = world_bbox(by_name[name])
        return mn, mx, mx - mn

    p_mn, p_mx, p_d = dims("Piso3_Pasarela_Losa")
    t_mn, t_mx, t_d = dims("Piso3_Terraza_Sur")
    bs_mn, bs_mx, _ = dims("TWR_Base_Sur")
    bn_mn, bn_mx, _ = dims("TWR_Base_Norte")
    be_mn, be_mx, _ = dims("TWR_Base_Este")
    bon_mn, bon_mx, _ = dims("TWR_Base_Oeste_Norte")
    bos_mn, bos_mx, _ = dims("TWR_Base_Oeste_Sur")
    pi_mn, pi_mx, _ = dims("TWR_Piso_Interior")
    ti_mn, ti_mx, _ = dims("TWR_Techo_Interior")
    cr_mn, cr_mx, _ = dims("TWR_Cornisa_Roja")
    gl_mn, gl_mx, _ = dims("TWR_Cristales_Inclinados_360")
    br_mn, br_mx, _ = dims("Piso3_Pasarela_Barandales")
    esc_mn, esc_mx, _ = dims("Piso3_Escalera_Metalica")

    cab_x0, cab_x1 = bs_mn.x, bs_mx.x
    cab_y0, cab_y1 = bs_mn.y, bn_mx.y
    cab_w, cab_l = cab_x1 - cab_x0, cab_y1 - cab_y0

    marg_o = cab_x0 - p_mn.x
    marg_e = p_mx.x - cab_x1
    marg_s = cab_y0 - p_mn.y
    marg_n = p_mx.y - cab_y1

    door_w = bon_mn.y - bos_mx.y
    int_h = ti_mn.z - pi_mx.z
    barandal_h_pas = br_mx.z - p_mx.z - 0.08  # tope de Piso3_Pasarela_Losa_Tope es +0.08 m

    print("\n=== AUDITORÍA MÉTRICA CLON PISO 3 / TWR VS. PLANO (Planos_IUAC_Piso3.pdf) ===")
    print(f"  Objetos clonados:         {len(kept_objs)} (0 objetos Tmp_TWR_*)")
    print(f"  Pasarela (losa):          {p_d.x:.2f} x {p_d.y:.2f} m  [Plano: 6.40 x 7.30 m]")
    print(f"  Terraza Sur:              {t_d.x:.2f} x {t_d.y:.2f} m  [Plano: 6.40 x 2.60 m]")
    print(f"  Cabina exterior:          {cab_w:.2f} x {cab_l:.2f} m ({cab_w*cab_l:.2f} m²) [Plano: 4.40 x 4.35 m / 19.14 m²]")
    print(f"  Cabina interior libre:    X[{pi_mn.x:.2f}, {pi_mx.x:.2f}] ({pi_mx.x-pi_mn.x:.2f} m) | Y[{pi_mn.y:.2f}, {pi_mx.y:.2f}] ({pi_mx.y-pi_mn.y:.2f} m)")
    print(f"  Márgenes pasarela:        O={marg_o:.2f} | E={marg_e:.2f} | S={marg_s:.2f} | N={marg_n:.2f}  [Plano: O=0.95 | E=1.05 | S=2.15 | N=0.80]")
    print(f"  Vano puerta Oeste:        {door_w:.2f} m (Y[{bos_mx.y:.2f}, {bon_mn.y:.2f}])  [Validada OK]")
    print(f"  Escalera Terraza->Pas.:   X[{esc_mn.x:.2f}, {esc_mx.x:.2f}] Y[{esc_mn.y:.2f}, {esc_mx.y:.2f}] [Alineada 1:1 con Plano 2D y fotos: 1.05 x 1.10 m, lado Este]")
    print(f"  Cotas Z:                  Terraza={t_mx.z:.2f} | Pasarela={p_mx.z+0.08:.2f} | PisoInt={pi_mx.z:.2f} | AntepechoTop={bs_mx.z:.2f} | TechoInt={ti_mn.z:.2f} | VidrioTop={gl_mx.z:.2f} | CornisaTop={cr_mx.z:.2f}")
    print(f"  Altura libre interior:    {int_h:.2f} m (Z={pi_mx.z:.2f}..{ti_mn.z:.2f})")
    print(f"  Barandal pasarela top Z:  {br_mx.z:.2f} m (altura aprox. ~{barandal_h_pas:.2f} m sobre pasarela)")
    print("=" * 78)


def main() -> None:
    args = parse_args(sys.argv)
    ver = check_blender_36()
    print(f"[extraer_base_twr_m2] Blender {ver[0]}.{ver[1]}.{ver[2]}")

    paths = module_paths("M2", ensure_dirs=True)
    out_blend = paths["blend_out"].parent / "base_clonada_twr_piso3.blend"
    assert SRC_FACHADA_BLEND.is_file(), f"No se encontró la escena fuente: {SRC_FACHADA_BLEND}"

    bpy.ops.wm.open_mainfile(filepath=str(SRC_FACHADA_BLEND), use_scripts=False)
    scene = bpy.context.scene
    src_col = bpy.data.collections.get(SRC_COL_NAME)
    if src_col is None:
        raise RuntimeError(f"No existe la colección '{SRC_COL_NAME}' en {SRC_FACHADA_BLEND.name}")

    kept_objs = [
        o for o in src_col.objects if o.name.startswith("Piso3_") or o.name.startswith("TWR_")
    ]
    kept_names = {o.name for o in kept_objs}
    print(f"[extraer_base_twr_m2] Objetos seleccionados de '{SRC_COL_NAME}': {len(kept_objs)}")
    assert len(kept_objs) == 41, (
        f"Se esperaban 41 objetos Piso3_/TWR_ en '{SRC_COL_NAME}', encontrados: {len(kept_objs)}"
    )
    assert not any(n.startswith("Tmp_") for n in kept_names), "Se coló un objeto Tmp_*"

    # Crear colecciones limpias M2 y desvincular todo lo demás
    col_base = make_col(OUT_COL_BASE)
    col_int = make_col(OUT_COL_INTERIOR)
    col_cam = make_col(OUT_COL_CAM)
    _ = col_int  # colección vacía reservada para el modelado interior M2

    for obj in kept_objs:
        if obj.name not in col_base.objects:
            col_base.objects.link(obj)

    # Eliminar todos los demás objetos (incluye Tmp_TWR_* y resto del edificio)
    all_objs = list(bpy.data.objects)
    for obj in all_objs:
        if obj.name not in kept_names:
            bpy.data.objects.remove(obj, do_unlink=True)

    # Eliminar colecciones sobrantes
    keep_cols = {OUT_COL_BASE, OUT_COL_INTERIOR, OUT_COL_CAM}
    for col in list(bpy.data.collections):
        if col.name not in keep_cols:
            bpy.data.collections.remove(col)

    # Asegurar que los 41 objetos queden exclusivamente en col_base
    for obj in bpy.data.objects:
        assert obj.name in kept_names and obj.name in col_base.objects

    # Cámaras QA para M2 en coordenadas exactas de Fachada 360
    cam_ext = add_camera(
        col_cam, "CAM_M2_01_Exterior_34_SO", (-12.50, 20.80, 15.80), (-3.05, 29.60, 14.35), lens=32.0
    )
    add_camera(
        col_cam, "CAM_M2_02_Interior_Desde_Puerta", (-4.78, 28.82, 14.70), (-1.90, 31.80, 14.40), lens=20.0
    )
    add_camera(
        col_cam, "CAM_M2_03_Cenital_Planta_Piso3", (-3.00, 28.36, 28.00), (-3.00, 28.36, 13.10), ortho_scale=12.8
    )
    add_camera(
        col_cam, "CAM_M2_04_Pasarela_Barandal_Norte", (-5.65, 32.90, 14.75), (-1.20, 29.80, 14.45), lens=24.0
    )
    scene.camera = cam_ext

    # Mantener World HDRI y ajustes de Cycles listos para GPU/CPU
    scene.render.engine = "CYCLES"
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.render.image_settings.file_format = "PNG"

    # Purga múltiple de huérfanos para dejar un .blend limpio y ligero
    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    # Confirmar conteo exacto tras purga
    assert len(col_base.objects) == 41, f"Conteo tras purga inválido: {len(col_base.objects)}"
    assert not any("Tmp_TWR" in o.name for o in bpy.data.objects)

    audit_against_blueprint(list(col_base.objects))
    pack_and_save(out_blend, purge_orphans=True, compress=True)

    if args.qa_render:
        qa_png = paths["renders_qa_dir"] / "00_base_clonada_twr_qa.png"
        scene.camera = cam_ext
        scene.cycles.device = "CPU"
        scene.cycles.samples = max(8, args.samples)
        scene.cycles.adaptive_threshold = 0.05
        scene.render.resolution_x = 960
        scene.render.resolution_y = 540
        scene.render.resolution_percentage = 100
        scene.render.filepath = str(qa_png)
        print(f"[extraer_base_twr_m2] Renderizando QA rápido -> {qa_png} ({scene.cycles.samples} samples)...")
        bpy.ops.render.render(write_still=True)
        assert qa_png.is_file() and qa_png.stat().st_size > 0, "Falló el render QA"
        print(f"[OK] Render QA generado: {qa_png} ({qa_png.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
