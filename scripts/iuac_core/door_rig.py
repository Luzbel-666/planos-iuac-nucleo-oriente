#!/usr/bin/env python3
"""
scripts/iuac_core/door_rig.py

Rig reutilizable de bisagras reales (`EMPTY` `Hinge_*` + reutilizacion de
`Puerta_w_*` en PB Ala Este) para:
  1. Abrir limpiamente todas las puertas transitables visibles en el Storyboard 2.0
     (sin borrar hojas con `hide_subs` ni dejar herrajes/mirillas flotando).
  2. Guardar metadatos estandar (`iuac_door_rig`, `door_id`,
     `door_closed_rot_z_deg`, `door_open_rot_z_deg`, `door_swing_dir`) en cada
     pivote `EMPTY` para animacion automatica `BEZIER` en el video 30 fps.

Compatible con importacion sin `bpy` para tests unitarios en `pytest`.
"""
from __future__ import annotations

import math
from collections import deque
from typing import Any

# Especificaciones declarativas de puertas que requieren creacion de `EMPTY` `Hinge_*`
# (las coordenadas pivot_local estan en espacio local de `INT_FINAL_Edificio_IUAC_Root`).
HINGE_DOOR_SPECS: tuple[dict[str, Any], ...] = (
    # --- Planta Alta / Escalera ---
    {
        "door_id": "int3a_doble_l",
        "hinge_name": "Hinge_Int3A_Doble_L",
        "collection": "07b_Int_Recorrido_Aeropuerto",
        "pivot_local": (-5.502, 4.520, 4.462),
        "open_deg": 72.0,
        "swing_dir": 1,
        "children": [
            "Int3A_Puerta_Doble_Blanca_Hoja_L",
            "Int3A_Puerta_Doble_Blanca_Tirador_1",
        ],
    },
    {
        "door_id": "int3a_doble_r",
        "hinge_name": "Hinge_Int3A_Doble_R",
        "collection": "07b_Int_Recorrido_Aeropuerto",
        "pivot_local": (-3.998, 4.520, 4.462),
        "open_deg": -72.0,
        "swing_dir": -1,
        "children": [
            "Int3A_Puerta_Doble_Blanca_Hoja_R",
            "Int3A_Puerta_Doble_Blanca_Tirador_2",
        ],
    },
    {
        "door_id": "pa_terr_puerta",
        "hinge_name": "Hinge_PA_Terr_Puerta",
        "collection": "02_Ext_Torre_Vidrio_y_TWR",
        "pivot_local": (-0.175, 3.788, 4.365),
        "open_deg": -82.0,
        "swing_dir": -1,
        "start_open": False,
        "children": [
            "PA_Terr_Puerta_Hoja",
            "PA_Terr_Puerta_Perilla",
            "PA_Terr_Puerta_Cerradura_Ranura",
            "Int3A_Puerta_Terraza_CaraInt",
            "Int3A_Puerta_Terraza_Manilla_Int",
        ],
    },
    {
        "door_id": "int5a_marmol_l",
        "hinge_name": "Hinge_Int5A_Marmol_L",
        "collection": "07b_Int_Recorrido_Aeropuerto",
        "pivot_local": (-5.732, 26.340, 4.622),
        "open_deg": 74.0,
        "swing_dir": 1,
        "children": [
            "Int5A_Puerta_Marmol_Norte_Hoja_L",
            "Int5A_Puerta_Marmol_Norte_Tirador_1",
        ],
    },
    {
        "door_id": "int5a_marmol_r",
        "hinge_name": "Hinge_Int5A_Marmol_R",
        "collection": "07b_Int_Recorrido_Aeropuerto",
        "pivot_local": (-4.228, 26.340, 4.622),
        "open_deg": -74.0,
        "swing_dir": -1,
        "children": [
            "Int5A_Puerta_Marmol_Norte_Hoja_R",
            "Int5A_Puerta_Marmol_Norte_Tirador_2",
        ],
    },
    {
        "door_id": "int5a_dep1",
        "hinge_name": "Hinge_Int5A_Dep1",
        "collection": "07b_Int_Recorrido_Aeropuerto",
        "pivot_local": (-3.720, 19.695, 4.621),
        "open_deg": -75.0,
        "swing_dir": -1,
        "children": [
            "Int5A_Puerta_Deposito1_Hoja",
            "Int5A_Puerta_Deposito1_Manilla",
            "Int5A_Puerta_Deposito1_Manilla_Placa",
            "Int5A_Puerta_Deposito1_Celosia_0",
            "Int5A_Puerta_Deposito1_Celosia_1",
            "Int5A_Puerta_Deposito1_Celosia_2",
            "Int5A_Puerta_Deposito1_Celosia_3",
            "Int5A_Puerta_Deposito1_Celosia_4",
            "Int5A_Puerta_Deposito1_Celosia_5",
        ],
    },
    {
        "door_id": "int5a_dep2",
        "hinge_name": "Hinge_Int5A_Dep2",
        "collection": "07b_Int_Recorrido_Aeropuerto",
        "pivot_local": (-3.720, 22.195, 4.621),
        "open_deg": -75.0,
        "swing_dir": -1,
        "children": [
            "Int5A_Puerta_Deposito2_Hoja",
            "Int5A_Puerta_Deposito2_Manilla",
            "Int5A_Puerta_Deposito2_Manilla_Placa",
        ],
    },
    {
        "door_id": "int3b_bano",
        "hinge_name": "Hinge_Int3B_Bano",
        "collection": "07b_Int_Recorrido_Aeropuerto",
        "pivot_local": (-21.520, 2.680, 4.462),
        "open_deg": 72.0,
        "swing_dir": 1,
        "children": [
            "Int3B_Puerta_Bano_Hoja",
            "Int3B_Cartel_Bano",
            "Int3B_Puerta_Bano_Manilla",
            "Int3B_Puerta_Bano_Manilla_Placa",
            "Int3B_Puerta_Bano_Rejilla_Fondo",
            "Int3B_Puerta_Bano_Rejilla_Marco",
            "Int3B_Puerta_Bano_Rejilla_Lama_0",
            "Int3B_Puerta_Bano_Rejilla_Lama_1",
            "Int3B_Puerta_Bano_Rejilla_Lama_2",
            "Int3B_Puerta_Bano_Rejilla_Lama_3",
            "Int3B_Puerta_Bano_Rejilla_Lama_4",
            "Int3B_Puerta_Bano_Rejilla_Lama_In_0",
            "Int3B_Puerta_Bano_Rejilla_Lama_In_1",
            "Int3B_Puerta_Bano_Rejilla_Lama_In_2",
            "Int3B_Puerta_Bano_Rejilla_Lama_In_3",
            "Int3B_Puerta_Bano_Rejilla_Lama_In_4",
        ],
    },
    {
        "door_id": "m1_int3b_ext",
        "hinge_name": "Hinge_M1_Int3B_Ext",
        "collection": "07b_Int_Recorrido_Aeropuerto",
        "pivot_local": (-27.880, 4.440, 4.472),
        "open_deg": 76.0,
        "swing_dir": 1,
        "children": [
            "M1_Int3B_Puerta_Ext_Gris_Hoja",
            "M1_Int3B_Puerta_Ext_Gris_Manilla_Ext",
            "M1_Int3B_Puerta_Ext_Gris_Manilla_Ext_Eje",
            "M1_Int3B_Puerta_Ext_Gris_Manilla_Int",
            "M1_Int3B_Puerta_Ext_Gris_Manilla_Int_Eje",
        ],
    },
    # --- Planta Alta Aulas ---
    {
        "door_id": "pa3_coord",
        "hinge_name": "Hinge_PA3_Coord",
        "collection": "M1_PA_Planta_Alta_Integrada",
        "pivot_local": (-24.210, 4.710, 4.467),
        "open_deg": -68.0,
        "swing_dir": -1,
        "children": [
            "PA3_Coord_Puerta_Hoja",
            "PA3_Coord_Puerta_Cartel",
            "PA3_Coord_Puerta_Manija_A",
            "PA3_Coord_Puerta_Manija_B",
            "PA3_Coord_Puerta_Rejilla",
        ],
    },
    {
        "door_id": "eco_este_n",
        "hinge_name": "Hinge_Eco_Este_N",
        "collection": "M1_PA_Planta_Alta_Integrada",
        "pivot_local": (-6.070, 28.410, 4.645),
        "open_deg": 78.0,
        "swing_dir": 1,
        "children": [
            "Eco_PuertaEste_HojaEco_N",
            "Eco_PuertaEste_HojaVest_N",
        ],
    },
    {
        "door_id": "eco_este_s",
        "hinge_name": "Hinge_Eco_Este_S",
        "collection": "M1_PA_Planta_Alta_Integrada",
        "pivot_local": (-6.070, 27.290, 4.645),
        "open_deg": -78.0,
        "swing_dir": -1,
        "children": [
            "Eco_PuertaEste_HojaEco_S",
            "Eco_PuertaEste_HojaVest_S",
            "Eco_PuertaEste_Astragal",
            "Eco_PuertaEste_Pomo_Eco",
            "Eco_PuertaEste_Pomo_Vest",
        ],
    },
    {
        "door_id": "vestn_puertan",
        "hinge_name": "Hinge_VestN_PuertaN",
        "collection": "M1_PA_Planta_Alta_Integrada",
        "pivot_local": (-5.510, 31.395, 4.630),
        "open_deg": -78.0,
        "swing_dir": -1,
        "start_open": False,
        "children": [
            "VestN_PuertaN_Hoja",
            "VestN_Cartel_Prohibido",
            "VestN_PuertaN_ManillaBase",
            "VestN_PuertaN_ManillaPal",
        ],
    },
    {
        "door_id": "pasab_alfa",
        "hinge_name": "Hinge_PasAB_Alfa",
        "collection": "M1_PA_Planta_Alta_Integrada",
        "pivot_local": (-15.110, 2.520, 4.467),
        "open_deg": -85.0,
        "swing_dir": -1,
        "children": [
            "PasAB_Puerta_Alfa_Hoja",
            "PasAB_Puerta_Alfa_Cartel",
            "PasAB_Puerta_Alfa_Pomo_Eje",
            "PasAB_Puerta_Alfa_Pomo_HeadE",
            "PasAB_Puerta_Alfa_Pomo_HeadO",
            "PasAB_Puerta_Alfa_Pomo_RoseE",
            "PasAB_Puerta_Alfa_Pomo_RoseO",
        ],
    },
    {
        "door_id": "pasab_bravo",
        "hinge_name": "Hinge_PasAB_Bravo",
        "collection": "M1_PA_Planta_Alta_Integrada",
        "pivot_local": (-12.930, -1.040, 4.467),
        "open_deg": -85.0,
        "swing_dir": -1,
        "children": [
            "PasAB_Puerta_Bravo_Hoja",
            "PasAB_Puerta_Bravo_Cartel",
            "PasAB_Puerta_Bravo_Pomo_Eje",
            "PasAB_Puerta_Bravo_Pomo_HeadE",
            "PasAB_Puerta_Bravo_Pomo_HeadO",
            "PasAB_Puerta_Bravo_Pomo_RoseE",
            "PasAB_Puerta_Bravo_Pomo_RoseO",
        ],
    },
    # --- Simulador APP Piso 2 ---
    {
        "door_id": "int6_reja_roja",
        "hinge_name": "Hinge_Int6_Reja_Roja",
        "collection": "07b_Int_Recorrido_Aeropuerto",
        "pivot_local": (-0.240, 25.820, 8.080),
        "open_deg": 52.0,
        "swing_dir": 1,
        "children": [
            "Int6_Reja_Roja_Norte",
            "Int6_Reja_Cerradura_Laton",
        ],
    },
    {
        "door_id": "m5_puerta_se",
        "hinge_name": "Hinge_M5_PuertaSE",
        "collection": "M5_APP_Reforma_Arquitectonica",
        "pivot_local": (-1.996, 27.291, 8.082),
        "open_deg": -84.0,
        "swing_dir": -1,
        "children": [
            "M5_Arq_PuertaSE_Hoja",
            "M5_Arq_PuertaSE_ZocaloInox",
            "M5_Arq_PuertaSE_Manilla_00",
            "M5_Arq_PuertaSE_Manilla_01",
            "M5_Arq_PuertaSE_Brazo",
            "M5_Arq_PuertaSE_Cierrapuertas",
            "M5_Arq_SenalRestringida_Cara",
            "M5_Arq_SenalRestringida_Placa",
        ],
    },
    {
        "door_id": "m5_puerta_d6",
        "hinge_name": "Hinge_M5_PuertaD6",
        "collection": "M5_APP_Reforma_Arquitectonica",
        "pivot_local": (-5.346, 33.060, 8.082),
        "open_deg": 82.0,
        "swing_dir": 1,
        "children": [
            "M5_Arq_PuertaD6_Hoja",
            "M5_Arq_PuertaD6_ZocaloInox",
            "M5_Arq_PuertaD6_MirillaMarco",
            "M5_Arq_PuertaD6_MirillaVidrio",
            "M5_Arq_PuertaD6_Cierrapuertas",
            "M5_Arq_PuertaD6_Antipanico_Barra",
            "M5_Arq_PuertaD6_Antipanico_CajaL",
            "M5_Arq_PuertaD6_Antipanico_CajaR",
            "M5_Arq_PuertaD6_Antipanico_SopL",
            "M5_Arq_PuertaD6_Antipanico_SopR",
        ],
    },
    # --- Torre de Control TWR (se cierra solo durante blackout v6_3..v6_6) ---
    {
        "door_id": "twr_puerta",
        "hinge_name": "Hinge_TWR_Puerta",
        "collection": "02_Ext_Torre_Vidrio_y_TWR",
        "pivot_local": (-5.174, 28.437, 13.134),
        "open_deg": 95.0,
        "swing_dir": 1,
        "children": [
            "TWR_Puerta_Hoja",
            "TWR_Puerta_Herrajes",
            "TWR_Puerta_Mirilla_Marco",
            "TWR_Puerta_Mirilla_Vidrio",
            "M2_Sim_Cajon_Puerta_Oeste",
        ],
    },
)

# Puertas de PB Ala Este (`EMPTY` `Puerta_w_*` ya existentes en el maestro).
PB_EXISTING_HINGE_SPECS: tuple[dict[str, Any], ...] = (
    {"name": "Puerta_w_kilo_s_0", "door_id": "pb_kilo_s", "closed_deg": 0.0, "open_deg": 76.0, "swing_dir": 1},
    {"name": "Puerta_w_golf_e_0", "door_id": "pb_golf_e", "closed_deg": 90.0, "open_deg": 165.0, "swing_dir": 1},
    {"name": "Puerta_w_nov_n_0", "door_id": "pb_nov_n", "closed_deg": 0.0, "open_deg": -78.0, "swing_dir": -1},
    {"name": "Puerta_w_sec_e_0", "door_id": "pb_sec_e", "closed_deg": 90.0, "open_deg": 165.0, "swing_dir": 1},
    {"name": "Puerta_w_caf_e_0", "door_id": "pb_caf_e", "closed_deg": 0.0, "open_deg": -75.0, "swing_dir": -1},
    {"name": "Puerta_w_caf_s_0", "door_id": "pb_caf_s", "closed_deg": 0.0, "open_deg": 75.0, "swing_dir": 1},
)

# Entrada Principal PB (se parte antes de emparentar y abrir hacia afuera -Y).
IUAC_MAIN_ENTRANCE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "door_id": "iuac_entrada_l",
        "hinge_name": "Hinge_IUAC_Entrada_L",
        "collection": "01_Ext_Ala_Derecha_IUAC",
        "pivot_local": (7.780, 0.440, 0.000),
        "open_deg": -78.0,
        "swing_dir": -1,
        "children": [
            "IUAC_Puerta_Vidrio_L",
            "IUAC_Puerta_Cabezal_L",
            "IUAC_Puerta_Zocalo_L",
            "IUAC_Puerta_Cerradura_L",
            "IUAC_Puerta_Manillon_L",
            "IUAC_Puerta_Perfil_7.78",
            "IUAC_Puerta_Perfil_8.56",
            "IUAC_Puerta_Tirador_Vert_8.48",
            "IUAC_Puerta_Decal_INAC",
        ],
    },
    {
        "door_id": "iuac_entrada_r",
        "hinge_name": "Hinge_IUAC_Entrada_R",
        "collection": "01_Ext_Ala_Derecha_IUAC",
        "pivot_local": (9.420, 0.440, 0.000),
        "open_deg": 78.0,
        "swing_dir": 1,
        "children": [
            "IUAC_Puerta_Vidrio_R",
            "IUAC_Puerta_Cabezal_R",
            "IUAC_Puerta_Zocalo_R",
            "IUAC_Puerta_Cerradura_R",
            "IUAC_Puerta_Manillon_R",
            "IUAC_Puerta_Perfil_8.64",
            "IUAC_Puerta_Perfil_9.42",
            "IUAC_Puerta_Tirador_Vert_8.72",
            "IUAC_Puerta_Decal_IUAC",
        ],
    },
)

# Segunda Entrada PB Vidrio Ahumado (se extrae de PB_PP_Zona2_Cuerpo y abre hacia +X).
PB_SEGUNDA_ENTRADA_SPECS: tuple[dict[str, Any], ...] = (
    {
        "door_id": "pb_segunda_ent_s",
        "hinge_name": "Hinge_PB_SegundaEnt_S",
        "collection": "PB_Ala_Este_02B_Integrada",
        "pivot_local": (11.750, 15.390, 0.000),
        "open_deg": -82.0,
        "swing_dir": -1,
        "children": ["PB_PP_SegundaEnt_Hoja_S"],
    },
    {
        "door_id": "pb_segunda_ent_n",
        "hinge_name": "Hinge_PB_SegundaEnt_N",
        "collection": "PB_Ala_Este_02B_Integrada",
        "pivot_local": (11.750, 17.290, 0.000),
        "open_deg": 82.0,
        "swing_dir": 1,
        "children": ["PB_PP_SegundaEnt_Hoja_N"],
    },
)


def _get_col(bpy: Any, col_name: str) -> Any:
    return bpy.data.collections.get(col_name) or bpy.context.scene.collection


def _remove_obj_if_exists(bpy: Any, name: str) -> None:
    ob = bpy.data.objects.get(name)
    if ob is not None:
        me = ob.data if ob.type == "MESH" else None
        bpy.data.objects.remove(ob, do_unlink=True)
        if me is not None and me.users == 0:
            bpy.data.meshes.remove(me)


def _make_box_obj_local(
    bpy: Any,
    bmesh: Any,
    Matrix: Any,
    name: str,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
    z0: float,
    z1: float,
    mat: Any,
    col: Any,
    root: Any,
) -> Any:
    _remove_obj_if_exists(bpy, name)
    bm = bmesh.new()
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    sx, sy, sz = max(1e-4, x1 - x0), max(1e-4, y1 - y0), max(1e-4, z1 - z0)
    bmesh.ops.create_cube(
        bm,
        size=1.0,
        matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0)),
    )
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        for lp in f.loops:
            co = lp.vert.co
            if abs(n.z) >= 0.7:
                lp[uv_layer].uv = (co.x, co.y)
            elif abs(n.x) >= 0.7:
                lp[uv_layer].uv = (co.y, co.z)
            else:
                lp[uv_layer].uv = (co.x, co.z)
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = root
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Identity(4)
    return ob


def _make_handle_bar_obj_local(
    bpy: Any,
    bmesh: Any,
    Matrix: Any,
    name: str,
    x0: float,
    x1: float,
    y_bar: float,
    y_door: float,
    z_bar: float,
    radius: float,
    mat: Any,
    col: Any,
    root: Any,
) -> Any:
    """Crea barra horizontal cilindrica + 2 soportes hacia la hoja (malla estanca)."""
    _remove_obj_if_exists(bpy, name)
    bm = bmesh.new()
    length = max(0.05, x1 - x0)
    cx = 0.5 * (x0 + x1)
    # Barra horizontal en eje X
    rot_x = Matrix.Rotation(math.radians(90.0), 4, "Y")
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=16,
        radius1=radius,
        radius2=radius,
        depth=length,
        matrix=Matrix.Translation((cx, y_bar, z_bar)) @ rot_x,
    )
    # 2 soportes perpendiculares hacia el vidrio/perfil
    sup_len = max(0.02, abs(y_door - y_bar))
    sup_y = 0.5 * (y_bar + y_door)
    rot_y = Matrix.Rotation(math.radians(90.0), 4, "X")
    for sx in (x0 + 0.04, x1 - 0.04):
        bmesh.ops.create_cone(
            bm,
            cap_ends=True,
            cap_tris=False,
            segments=12,
            radius1=radius * 0.78,
            radius2=radius * 0.78,
            depth=sup_len,
            matrix=Matrix.Translation((sx, sup_y, z_bar)) @ rot_y,
        )
    me = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    for poly in me.polygons:
        poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = root
    ob.matrix_parent_inverse = Matrix.Identity(4)
    ob.matrix_basis = Matrix.Identity(4)
    return ob


def _create_hinge_and_parent(
    bpy: Any,
    col: Any,
    root: Any,
    pivot_local: tuple[float, float, float],
    hinge_name: str,
    door_id: str,
    child_names: list[str],
    open_deg: float,
    swing_dir: int,
    closed_deg: float = 0.0,
    start_open: bool = True,
) -> dict[str, Any]:
    """Crea `EMPTY` bisagra en `pivot_local`, emparenta hijos preservando matrix_world y rota Z."""
    from mathutils import Matrix, Vector

    old = bpy.data.objects.get(hinge_name)
    if old is not None:
        # Si ya existe, restaurar a 0 y desemparentar sus hijos antes de recrear
        old.rotation_euler = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()
        for ch in list(old.children):
            mw = ch.matrix_world.copy()
            ch.parent = root
            ch.matrix_world = mw
        bpy.data.objects.remove(old, do_unlink=True)

    hinge = bpy.data.objects.new(hinge_name, None)
    hinge.empty_display_type = "ARROWS"
    hinge.empty_display_size = 0.25
    col.objects.link(hinge)
    hinge.parent = root
    hinge.matrix_parent_inverse = Matrix.Identity(4)
    hinge.location = Vector(pivot_local)
    hinge.rotation_euler = (0.0, 0.0, 0.0)
    hinge.scale = (1.0, 1.0, 1.0)
    bpy.context.view_layer.update()

    attached: list[str] = []
    missing: list[str] = []
    max_drift_m = 0.0
    for nm in child_names:
        ob = bpy.data.objects.get(nm)
        if ob is None:
            missing.append(nm)
            continue
        saved_mw = ob.matrix_world.copy()
        saved_pos = saved_mw.translation.copy()
        ob.parent = hinge
        ob.matrix_parent_inverse = hinge.matrix_world.inverted_safe()
        ob.matrix_world = saved_mw
        bpy.context.view_layer.update()
        drift = (ob.matrix_world.translation - saved_pos).length
        if drift > max_drift_m:
            max_drift_m = drift
        attached.append(nm)

    if max_drift_m > 0.001:
        raise RuntimeError(
            f"[door_rig] Deriva de emparentado excesiva en {hinge_name}: {max_drift_m:.5f} m"
        )

    init_deg = float(open_deg) if start_open else float(closed_deg)
    hinge.rotation_euler = (0.0, 0.0, math.radians(init_deg))
    hinge["iuac_door_rig"] = True
    hinge["door_id"] = str(door_id)
    hinge["door_closed_rot_z_deg"] = float(closed_deg)
    hinge["door_open_rot_z_deg"] = float(open_deg)
    hinge["door_swing_dir"] = int(swing_dir)
    bpy.context.view_layer.update()

    return {
        "hinge": hinge_name,
        "door_id": door_id,
        "open_deg": float(open_deg),
        "initial_deg": init_deg,
        "start_open": bool(start_open),
        "attached_count": len(attached),
        "missing": missing,
        "max_rest_drift_mm": round(max_drift_m * 1000.0, 4),
    }


def _split_iuac_main_entrance_doors(bpy: Any, root: Any, R: Any, R_inv: Any) -> dict[str, Any]:
    """Parte los 5 objetos compartidos de `IUAC_Puerta_*` en Hoja L y Hoja R."""
    import bmesh
    from mathutils import Matrix

    col = _get_col(bpy, "01_Ext_Ala_Derecha_IUAC")
    mat_glass = bpy.data.materials.get("Vidrio_Loggia_Oscuro_Reflectivo")
    mat_alu = bpy.data.materials.get("Aluminio_Anodizado_Negro")
    mat_inox = bpy.data.materials.get("Aluminio_Asta_Plata")

    # Respaldo de materiales desde los originales si existen
    gv = bpy.data.objects.get("IUAC_Puerta_Doble_Bastidor_Vidrio")
    if gv and gv.data and gv.data.materials:
        mat_glass = gv.data.materials[0] or mat_glass
    cb = bpy.data.objects.get("IUAC_Puerta_Cabezal_Hojas")
    if cb and cb.data and cb.data.materials:
        mat_alu = cb.data.materials[0] or mat_alu
    mn = bpy.data.objects.get("IUAC_Puerta_Manillones_Inox")
    if mn and mn.data and mn.data.materials:
        mat_inox = mn.data.materials[0] or mat_inox

    # 1. Reconstruir IUAC_Puerta_Doble_Bastidor_Vidrio SOLO con los 3 panos fijos
    if gv is not None and gv.type == "MESH":
        bm_f = bmesh.new()
        fixed_boxes = (
            (7.444, 7.752, 0.433, 0.447, 0.044, 2.180),   # lateral izq
            (9.448, 9.756, 0.433, 0.447, 0.044, 2.180),   # lateral der
            (7.444, 9.756, 0.433, 0.447, 2.180, 2.806),   # montante sup
        )
        for x0, x1, y0, y1, z0, z1 in fixed_boxes:
            bmesh.ops.create_cube(
                bm_f,
                size=1.0,
                matrix=Matrix.Translation((0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)))
                @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1.0)),
            )
        me_f = bpy.data.meshes.new("IUAC_Puerta_Doble_Bastidor_Vidrio_Fijo_Mesh")
        bm_f.to_mesh(me_f)
        bm_f.free()
        if mat_glass is not None:
            me_f.materials.append(mat_glass)
        old_me = gv.data
        gv.data = me_f
        gv.parent = root
        gv.matrix_parent_inverse = Matrix.Identity(4)
        gv.matrix_basis = Matrix.Identity(4)
        if old_me and old_me.users == 0:
            bpy.data.meshes.remove(old_me)

    # 2. Vidrios de ambas hojas
    _make_box_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Vidrio_L", 7.808, 8.532, 0.433, 0.447, 0.110, 2.110, mat_glass, col, root)
    _make_box_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Vidrio_R", 8.668, 9.392, 0.433, 0.447, 0.110, 2.110, mat_glass, col, root)

    # 3. Cabezales, zocalos y placas de cerradura separados L / R
    _make_box_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Cabezal_L", 7.760, 8.588, 0.385, 0.495, 2.110, 2.180, mat_alu, col, root)
    _make_box_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Cabezal_R", 8.612, 9.440, 0.385, 0.495, 2.110, 2.180, mat_alu, col, root)
    _make_box_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Zocalo_L", 7.760, 8.588, 0.385, 0.495, 0.020, 0.110, mat_alu, col, root)
    _make_box_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Zocalo_R", 8.612, 9.440, 0.385, 0.495, 0.020, 0.110, mat_alu, col, root)
    _make_box_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Cerradura_L", 8.520, 8.590, 0.365, 0.515, 0.860, 1.160, mat_alu, col, root)
    _make_box_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Cerradura_R", 8.610, 8.680, 0.365, 0.515, 0.860, 1.160, mat_alu, col, root)

    # 4. Manillones inox limpios separados L / R (mismas cotas y=[0.340, 0.370], z~1.00)
    _make_handle_bar_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Manillon_L", 7.800, 8.555, 0.355, 0.433, 1.000, 0.015, mat_inox, col, root)
    _make_handle_bar_obj_local(bpy, bmesh, Matrix, "IUAC_Puerta_Manillon_R", 8.645, 9.400, 0.355, 0.433, 1.000, 0.015, mat_inox, col, root)

    # Eliminar los 4 objetos originales unidos
    for old_nm in (
        "IUAC_Puerta_Cabezal_Hojas",
        "IUAC_Puerta_Zocalo_Hojas",
        "IUAC_Puerta_Placa_Cerradura",
        "IUAC_Puerta_Manillones_Inox",
    ):
        _remove_obj_if_exists(bpy, old_nm)

    bpy.context.view_layer.update()
    return {"split_ok": True, "fixed_glass_kept": gv is not None}


def _split_pb_segunda_entrada(bpy: Any, root: Any, R: Any, R_inv: Any) -> dict[str, Any]:
    """Extrae las islas conectadas de las hojas Sur/Norte (y sus tiradores) de `PB_PP_Zona2_Cuerpo`."""
    import bmesh
    from mathutils import Matrix

    z2 = bpy.data.objects.get("PB_PP_Zona2_Cuerpo")
    if z2 is None or z2.type != "MESH" or z2.data is None:
        return {"split_ok": False, "reason": "missing_PB_PP_Zona2_Cuerpo"}

    col = z2.users_collection[0] if z2.users_collection else _get_col(bpy, "PB_Ala_Este_02B_Integrada")
    src_mats = list(z2.data.materials)
    l2r = R_inv @ z2.matrix_world

    # Descubrir islas conectadas por vertices compartidos usando bmesh
    bm = bmesh.new()
    bm.from_mesh(z2.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    visited_v: set[int] = set()
    islands_s: list[int] = []
    islands_n: list[int] = []

    for v0 in bm.verts:
        if v0.index in visited_v:
            continue
        q = deque([v0])
        visited_v.add(v0.index)
        comp_v = []
        comp_f: set[int] = set()
        while q:
            cur = q.popleft()
            comp_v.append(cur)
            for f in cur.link_faces:
                comp_f.add(f.index)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited_v:
                    visited_v.add(ov.index)
                    q.append(ov)
        if not comp_f:
            continue
        pts = [l2r @ v.co for v in comp_v]
        x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
        y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
        z0, z1 = min(p.z for p in pts), max(p.z for p in pts)
        cy = 0.5 * (y0 + y1)
        # Solo islas contenidas en el vano abatible de las hojas + tiradores
        if 11.60 <= x0 and x1 <= 11.83 and 0.000 <= z0 and z1 <= 2.205:
            if 15.385 <= y0 and y1 <= 16.345 and cy < 16.340:
                islands_s.extend(comp_f)
            elif 16.335 <= y0 and y1 <= 17.295 and cy >= 16.340:
                islands_n.extend(comp_f)

    # Extraer sub-mallas preservando material_index, UVs y smooth
    def _build_sub_obj(new_name: str, face_indices: list[int]) -> int:
        _remove_obj_if_exists(bpy, new_name)
        idx_set = set(face_indices)
        bm_sub = bmesh.new()
        bm_sub.from_mesh(z2.data)
        bm_sub.faces.ensure_lookup_table()
        del_faces = [f for f in bm_sub.faces if f.index not in idx_set]
        if del_faces:
            bmesh.ops.delete(bm_sub, geom=del_faces, context="FACES")
        # Convertir vertices a espacio local de root para parentesco limpio
        for v in bm_sub.verts:
            v.co = l2r @ v.co
        bm_sub.normal_update()
        me_sub = bpy.data.meshes.new(f"{new_name}_Mesh")
        bm_sub.to_mesh(me_sub)
        n_faces = len(bm_sub.faces)
        bm_sub.free()
        for m in src_mats:
            me_sub.materials.append(m)
        ob_sub = bpy.data.objects.new(new_name, me_sub)
        col.objects.link(ob_sub)
        ob_sub.parent = root
        ob_sub.matrix_parent_inverse = Matrix.Identity(4)
        ob_sub.matrix_basis = Matrix.Identity(4)
        return n_faces

    n_s = _build_sub_obj("PB_PP_SegundaEnt_Hoja_S", islands_s)
    n_n = _build_sub_obj("PB_PP_SegundaEnt_Hoja_N", islands_n)

    # Borrar las caras extraidas del cuerpo original
    all_del = set(islands_s) | set(islands_n)
    del_orig = [f for f in bm.faces if f.index in all_del]
    if del_orig:
        bmesh.ops.delete(bm, geom=del_orig, context="FACES")

    # Verificar que no queden caras residuales en el vano abierto
    residuals = 0
    for f in bm.faces:
        c = l2r @ f.calc_center_median()
        if 11.65 <= c.x <= 11.83 and 15.44 <= c.y <= 17.24 and 0.05 <= c.z <= 2.15:
            residuals += 1

    bm.to_mesh(z2.data)
    bm.free()
    z2.data.update()
    bpy.context.view_layer.update()

    if n_s < 50 or n_n < 50:
        raise RuntimeError(
            f"[door_rig] Extraccion incompleta de Segunda Entrada PB: hoja_S={n_s}, hoja_N={n_n} (esperado >=50)"
        )
    if residuals != 0:
        raise RuntimeError(
            f"[door_rig] Quedaron {residuals} caras residuales en el vano de Segunda Entrada PB"
        )

    return {"split_ok": True, "faces_S": n_s, "faces_N": n_n, "residuals": residuals}


def rig_and_open_all_storyboard_doors(bpy: Any, root: Any, R: Any, R_inv: Any) -> dict[str, Any]:
    """Riggea con `EMPTY` `Hinge_*` y abre todas las puertas transitables del Storyboard 2.0."""
    split_main = _split_iuac_main_entrance_doors(bpy, root, R, R_inv)
    split_seg = _split_pb_segunda_entrada(bpy, root, R, R_inv)

    hinges_report: list[dict[str, Any]] = []
    all_specs = list(IUAC_MAIN_ENTRANCE_SPECS) + list(PB_SEGUNDA_ENTRADA_SPECS) + list(HINGE_DOOR_SPECS)
    for sp in all_specs:
        col = _get_col(bpy, sp["collection"])
        res = _create_hinge_and_parent(
            bpy,
            col=col,
            root=root,
            pivot_local=tuple(sp["pivot_local"]),
            hinge_name=sp["hinge_name"],
            door_id=sp["door_id"],
            child_names=list(sp["children"]),
            open_deg=float(sp["open_deg"]),
            swing_dir=int(sp["swing_dir"]),
            closed_deg=float(sp.get("closed_deg", 0.0)),
            start_open=bool(sp.get("start_open", True)),
        )
        hinges_report.append(res)

    pb_updated: list[dict[str, Any]] = []
    for sp in PB_EXISTING_HINGE_SPECS:
        ob = bpy.data.objects.get(sp["name"])
        if ob is None or ob.type != "EMPTY":
            pb_updated.append({"name": sp["name"], "status": "MISSING"})
            continue
        prev_deg = math.degrees(float(ob.rotation_euler.z))
        ob.rotation_euler = (
            float(ob.rotation_euler.x),
            float(ob.rotation_euler.y),
            math.radians(float(sp["open_deg"])),
        )
        ob["iuac_door_rig"] = True
        ob["door_id"] = str(sp["door_id"])
        ob["door_closed_rot_z_deg"] = float(sp["closed_deg"])
        ob["door_open_rot_z_deg"] = float(sp["open_deg"])
        ob["door_swing_dir"] = int(sp["swing_dir"])
        pb_updated.append({
            "name": sp["name"],
            "door_id": sp["door_id"],
            "prev_deg": round(prev_deg, 1),
            "open_deg": float(sp["open_deg"]),
            "status": "OK",
        })

    bpy.context.view_layer.update()
    total_missing = sum(len(h["missing"]) for h in hinges_report)
    return {
        "split_main_entrance": split_main,
        "split_pb_segunda_entrada": split_seg,
        "hinges_created": len(hinges_report),
        "pb_existing_updated": len([p for p in pb_updated if p["status"] == "OK"]),
        "missing_child_objects": total_missing,
        "hinges": hinges_report,
        "pb_existing": pb_updated,
    }
