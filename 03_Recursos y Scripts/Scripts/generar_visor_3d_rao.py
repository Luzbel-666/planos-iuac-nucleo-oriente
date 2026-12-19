"""
Generador del Visor 3D Interactivo (HTML + Three.js r147 offline-ready)
IUAC Núcleo Oriente — Planta Baja (RAO)

Lee:  rao_3d_spec.py (geometría, muros cortados, losas, fachada y mobiliario)
Crea: 01_Entregables y Finales/Vista_3D_RAO/Visor_3D_RAO_IUAC.html
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import rao_3d_spec  # noqa: E402

OUT_HTML = SCRIPT_DIR.parent.parent / "01_Entregables y Finales" / "Vista_3D_RAO" / "Visor_3D_RAO_IUAC.html"


def build_viewer_payload():
    spec = rao_3d_spec.build_rao_spec()
    sliced_walls = []
    for w in spec["walls"]:
        s = rao_3d_spec.slice_wall_boxes(w)
        sliced_walls.append({
            "id": w["id"],
            "z_base": w["z_base"],
            **s,
        })
    return {
        "meta": spec["meta"],
        "zones": spec["zones"],
        "slabs": spec["slabs"],
        "stairs_ramps": spec["stairs_ramps"],
        "walls_sliced": sliced_walls,
        "ceilings": spec["ceilings"],
        "unavailable_roofs": spec.get("unavailable_roofs", []),
        "exterior": spec["exterior"],
        "furniture": spec["furniture"],
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>IUAC Núcleo Oriente — Vista 3D Planta Baja (RAO)</title>
<style>
  :root {
    --bg: #0b1322;
    --panel: rgba(13, 23, 42, 0.90);
    --border: rgba(148, 163, 184, 0.22);
    --text: #f1f5f9;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --iuac-red: #d8232a;
    --iuac-blue: #0e3a73;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { width: 100%; height: 100%; overflow: hidden; background: var(--bg); font-family: 'Segoe UI', system-ui, -apple-system, sans-serif; color: var(--text); }
  #canvas-wrap { position: fixed; inset: 0; }

  /* Sidebar */
  #sidebar {
    position: fixed; top: 14px; left: 14px; bottom: 14px; width: 325px;
    background: var(--panel); backdrop-filter: blur(14px);
    border: 1px solid var(--border); border-radius: 14px;
    display: flex; flex-direction: column; z-index: 20;
    box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45);
    transition: transform 0.25s ease;
  }
  #sidebar.collapsed { transform: translateX(-345px); }
  #toggle-sidebar {
    position: fixed; top: 20px; left: 348px; z-index: 25;
    background: var(--panel); border: 1px solid var(--border); color: var(--text);
    border-radius: 10px; padding: 8px 11px; cursor: pointer; font-size: 13px; font-weight: 600;
    backdrop-filter: blur(12px); transition: left 0.25s ease, background 0.15s;
  }
  #toggle-sidebar.collapsed { left: 16px; }
  #toggle-sidebar:hover { background: rgba(30, 41, 59, 0.95); }

  .hdr { padding: 14px 16px 12px; border-bottom: 1px solid var(--border); }
  .hdr-top { display: flex; align-items: center; gap: 10px; }
  .badge { background: var(--iuac-red); color: #fff; font-weight: 800; font-size: 11px; padding: 3px 8px; border-radius: 6px; letter-spacing: 0.05em; }
  .hdr h1 { font-size: 15px; font-weight: 700; line-height: 1.25; }
  .hdr p { font-size: 11.5px; color: var(--muted); margin-top: 4px; }

  .sec { padding: 11px 14px; border-bottom: 1px solid var(--border); }
  .sec-title { font-size: 10.5px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); margin-bottom: 8px; }

  .btn-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  button.ctrl {
    background: rgba(30, 41, 59, 0.75); border: 1px solid var(--border); color: var(--text);
    padding: 7px 9px; border-radius: 8px; font-size: 11.5px; font-weight: 600; cursor: pointer;
    transition: all 0.15s; text-align: left;
  }
  button.ctrl:hover { background: rgba(56, 189, 248, 0.18); border-color: rgba(56, 189, 248, 0.5); }
  button.ctrl.active { background: rgba(14, 58, 115, 0.92); border-color: var(--accent); color: #fff; }

  .toggles { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  .tog {
    display: flex; align-items: center; gap: 7px; font-size: 11.5px; cursor: pointer;
    padding: 5px 7px; border-radius: 7px; background: rgba(15, 23, 42, 0.55); border: 1px solid rgba(148,163,184,0.12);
  }
  .tog input { accent-color: var(--accent); cursor: pointer; }

  .zones-list { flex: 1; overflow-y: auto; padding: 8px 10px 12px; }
  .zones-list::-webkit-scrollbar { width: 6px; }
  .zones-list::-webkit-scrollbar-thumb { background: rgba(148, 163, 184, 0.3); border-radius: 3px; }
  .zone-btn {
    width: 100%; display: flex; align-items: center; justify-content: space-between;
    background: rgba(15, 23, 42, 0.45); border: 1px solid transparent; border-radius: 8px;
    padding: 7px 10px; margin-bottom: 4px; color: var(--text); cursor: pointer; text-align: left;
    transition: all 0.12s;
  }
  .zone-btn:hover { background: rgba(30, 41, 59, 0.85); border-color: var(--border); }
  .zone-btn.active { background: rgba(14, 58, 115, 0.88); border-color: var(--accent); }
  .zone-btn.unavailable { opacity: 0.62; border-style: dashed; border-color: rgba(148, 163, 184, 0.25); }
  .zone-btn.unavailable .zone-area { color: #f59e0b; }
  .zone-name { font-size: 12px; font-weight: 600; }
  .zone-sub { font-size: 10.5px; color: var(--muted); }
  .zone-area { font-size: 11px; font-weight: 700; color: var(--accent); white-space: nowrap; margin-left: 8px; }

  /* Info card bottom right */
  #info-card {
    position: fixed; right: 16px; bottom: 16px; width: 340px; max-width: calc(100vw - 32px);
    background: var(--panel); backdrop-filter: blur(14px); border: 1px solid var(--border);
    border-radius: 12px; padding: 13px 15px; z-index: 20; box-shadow: 0 12px 35px rgba(0, 0, 0, 0.4);
  }
  #info-card h2 { font-size: 14px; font-weight: 700; color: #fff; }
  #info-meta { font-size: 11.5px; color: var(--accent); font-weight: 600; margin: 3px 0 6px; }
  #info-desc { font-size: 11.5px; color: #cbd5e1; line-height: 1.42; }

  #help-pill {
    position: fixed; top: 16px; right: 16px; z-index: 18;
    background: var(--panel); border: 1px solid var(--border); border-radius: 999px;
    padding: 7px 14px; font-size: 11.5px; color: #cbd5e1; backdrop-filter: blur(12px);
  }
  #walk-banner {
    position: fixed; top: 54px; right: 16px; z-index: 18; display: none;
    background: rgba(216, 35, 42, 0.92); color: #fff; border-radius: 8px;
    padding: 7px 12px; font-size: 11.5px; font-weight: 600;
  }
  .label-3d {
    position: fixed; pointer-events: none; z-index: 10; transform: translate(-50%, -50%);
    background: rgba(11, 19, 34, 0.82); color: #f8fafc; border: 1px solid rgba(56, 189, 248, 0.45);
    padding: 2px 7px; border-radius: 6px; font-size: 10.5px; font-weight: 700; white-space: nowrap;
    box-shadow: 0 4px 12px rgba(0,0,0,0.35);
  }
  .label-3d.unavailable {
    background: rgba(30, 41, 59, 0.90); color: #cbd5e1; border: 1px dashed rgba(245, 158, 11, 0.65);
  }
</style>
</head>
<body>
<div id="canvas-wrap"></div>
<div id="labels-layer"></div>

<button id="toggle-sidebar" title="Mostrar / Ocultar Panel">☰ Zonas</button>

<aside id="sidebar">
  <div class="hdr">
    <div class="hdr-top">
      <span class="badge">IUAC</span>
      <h1>Planta Baja — RAO 3D</h1>
    </div>
    <p>Núcleo Oriente • Aeropuerto G/D J. A. Anzoátegui • __TOTAL_AREA__ m²</p>
  </div>

  <div class="sec">
    <div class="sec-title">Vistas de Cámara</div>
    <div class="btn-grid">
      <button class="ctrl active" id="btn-iso">Vista Isométrica</button>
      <button class="ctrl" id="btn-top">Planta Cenital</button>
      <button class="ctrl" id="btn-facade">Fachada Exterior</button>
      <button class="ctrl" id="btn-walk">Caminar (WASD)</button>
    </div>
  </div>

  <div class="sec">
    <div class="sec-title">Capas del Modelo</div>
    <div class="toggles">
      <label class="tog"><input type="checkbox" id="tog-ceil"> Techos / LED</label>
      <label class="tog"><input type="checkbox" id="tog-ext" checked> Fachada Ext.</label>
      <label class="tog"><input type="checkbox" id="tog-furn" checked> Mobiliario</label>
      <label class="tog"><input type="checkbox" id="tog-labels" checked> Etiquetas</label>
    </div>
  </div>

  <div class="zones-list" id="zones-list"></div>
</aside>

<div id="help-pill">Rotar: Click izq. • Mover: Click der. • Zoom: Rueda • Caminar: WASD / Flechas</div>
<div id="walk-banner">Modo Recorrido activo — Usa WASD/Flechas para caminar, arrastra para mirar</div>

<div id="info-card">
  <h2 id="info-title">Planta Baja Completa (RAO)</h2>
  <div id="info-meta">__SUMMARY_META__</div>
  <div id="info-desc">Modelo 3D arquitectónico construido directamente sobre las coordenadas del Levantamiento Arquitectónico Oficial (RAO) y los renders/mockups de renovación del IUAC Núcleo Oriente. Selecciona cualquier recinto en el panel izquierdo para volar a su interior.</div>
</div>

<script src="assets/three.min.js"></script>
<script src="assets/OrbitControls.js"></script>
<script src="assets/rao_textures.js"></script>
<script>
window.RAO_SPEC = __RAO_SPEC_JSON__;
</script>
<script>
(function() {
  const SPEC = window.RAO_SPEC;
  const TEX_DATA = window.RAO_TEXTURES || {};

  // Conversión de coordenadas arquitectónicas (x=Este, y=Norte, z=Arriba) a Three.js (x, z, -y)
  function toT(x, y, z) { return new THREE.Vector3(x, z, -y); }

  const wrap = document.getElementById("canvas-wrap");
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0d182b);
  scene.fog = new THREE.FogExp2(0x0d182b, 0.0045);

  const camera = new THREE.PerspectiveCamera(48, window.innerWidth / window.innerHeight, 0.08, 300);
  camera.position.set(-18.5, 34.0, 23.0);

  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  wrap.appendChild(renderer.domElement);

  const controls = new THREE.OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.target.set(12.5, 0.8, -18.0);
  controls.maxPolarAngle = Math.PI * 0.495;
  controls.minDistance = 0.8;
  controls.maxDistance = 85;

  // Luces
  const hemi = new THREE.HemisphereLight(0xeef6ff, 0x3b4252, 0.82);
  scene.add(hemi);

  const sun = new THREE.DirectionalLight(0xfff6e8, 1.15);
  sun.position.set(-18, 38, 22);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.left = -40;
  sun.shadow.camera.right = 40;
  sun.shadow.camera.top = 48;
  sun.shadow.camera.bottom = -38;
  sun.shadow.camera.near = 2;
  sun.shadow.camera.far = 110;
  sun.shadow.bias = -0.0005;
  scene.add(sun);

  const fillLight = new THREE.DirectionalLight(0xcbe4ff, 0.35);
  fillLight.position.set(35, 22, -30);
  scene.add(fillLight);

  // Cargar texturas desde data URI sin CORS
  function loadDataTex(fname, repeatX, repeatY, isColor = true) {
    const uri = TEX_DATA[fname];
    if (!uri) return null;
    const img = new Image();
    const tex = new THREE.Texture(img);
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    if (repeatX && repeatY) tex.repeat.set(repeatX, repeatY);
    if (isColor) tex.encoding = THREE.sRGBEncoding;
    img.onload = () => { tex.needsUpdate = true; };
    img.src = uri;
    return tex;
  }

  function makeSingleTex(fname) {
    const uri = TEX_DATA[fname];
    if (!uri) return null;
    const img = new Image();
    const tex = new THREE.Texture(img);
    tex.encoding = THREE.sRGBEncoding;
    img.onload = () => { tex.needsUpdate = true; };
    img.src = uri;
    return tex;
  }

  const texTerrazzo = loadDataTex("terrazzo_tile.png", 1, 1);
  const texStony = loadDataTex("stony_wall.png", 2, 2);

  function makeMat(cfg) {
    return new THREE.MeshStandardMaterial(cfg);
  }

  const MATS = {
    terrazzo: makeMat({ color: 0xe6e3dc, map: texTerrazzo, roughness: 0.28, metalness: 0.04 }),
    tile_bath: makeMat({ color: 0xefefef, map: texTerrazzo, roughness: 0.25, metalness: 0.05 }),
    wall_ivory: makeMat({ color: 0xf2ece1, roughness: 0.78 }),
    wall_white_pure: makeMat({ color: 0xf8fafc, roughness: 0.65 }),
    wall_stony: makeMat({ color: 0xeee8db, map: texStony, roughness: 0.88 }),
    microcement: makeMat({ color: 0xadb1b5, roughness: 0.70 }),
    blue_aviation: makeMat({ color: 0x0d3b7a, roughness: 0.55 }),
    fuselage_stripes: makeMat({ color: 0x9b7225, roughness: 0.42, metalness: 0.35 }),
    alu_black: makeMat({ color: 0x16181d, roughness: 0.36, metalness: 0.75 }),
    alu_silver: makeMat({ color: 0xbac0c7, roughness: 0.28, metalness: 0.85 }),
    chrome: makeMat({ color: 0xe6ebf2, roughness: 0.12, metalness: 0.96 }),
    stainless: makeMat({ color: 0xc9cdd1, roughness: 0.22, metalness: 0.90 }),
    wood_oak: makeMat({ color: 0xb78452, roughness: 0.48 }),
    wood_walnut: makeMat({ color: 0x6f4828, roughness: 0.44 }),
    wood_door_dark: makeMat({ color: 0x8d5b32, roughness: 0.48 }),
    fabric_charcoal: makeMat({ color: 0x26282c, roughness: 0.85 }),
    fabric_leather: makeMat({ color: 0x1b1d22, roughness: 0.42, metalness: 0.08 }),
    fabric_blue: makeMat({ color: 0x12326e, roughness: 0.76 }),
    glass_clear: new THREE.MeshPhysicalMaterial({ color: 0x8cc8eb, transparent: true, opacity: 0.34, roughness: 0.08, metalness: 0.1, side: THREE.DoubleSide }),
    glass_storefront: new THREE.MeshPhysicalMaterial({ color: 0x264b73, transparent: true, opacity: 0.62, roughness: 0.06, metalness: 0.28, side: THREE.DoubleSide }),
    glass_aero: new THREE.MeshPhysicalMaterial({ color: 0x7bc2eb, transparent: true, opacity: 0.42, roughness: 0.08, metalness: 0.1, side: THREE.DoubleSide }),
    mirror_glass: makeMat({ color: 0xd0deeb, roughness: 0.06, metalness: 0.92 }),
    facade_pilaster: makeMat({ color: 0xe3ddd3, roughness: 0.72 }),
    glass_frosted: new THREE.MeshPhysicalMaterial({ color: 0xdce4ec, transparent: true, opacity: 0.72, roughness: 0.38, side: THREE.DoubleSide }),
    screen_black: makeMat({ color: 0x0b0f17, roughness: 0.18, metalness: 0.3 }),
    monitor_glow: makeMat({ color: 0x132038, emissive: 0x13284d, emissiveIntensity: 0.55, roughness: 0.12, metalness: 0.28 }),
    ceramic_white: makeMat({ color: 0xfafafa, roughness: 0.15 }),
    stone_beige: makeMat({ color: 0xdfd9cd, roughness: 0.28 }),
    concrete_pot: makeMat({ color: 0x87898c, roughness: 0.80 }),
    soil_dark: makeMat({ color: 0x3b2a1e, roughness: 0.95 }),
    plant_green: makeMat({ color: 0x1e6b25, roughness: 0.62 }),
    leaf_bright: makeMat({ color: 0x328a38, roughness: 0.56 }),
    partition_gray: makeMat({ color: 0xc9c6be, roughness: 0.45 }),
    asphalt: makeMat({ color: 0x2a2d33, roughness: 0.92 }),
    grass: makeMat({ color: 0x256922, roughness: 0.90 }),
    concrete_paving: makeMat({ color: 0xadafaf, roughness: 0.84 }),
    curb_yellow: makeMat({ color: 0xe6b414, roughness: 0.62 }),
    annex_floor: makeMat({ color: 0xbcc0c4, roughness: 0.78 }),
    led_warm: makeMat({ color: 0xffe4b5, emissive: 0xffc66e, emissiveIntensity: 0.9, roughness: 0.2 }),
    led_panel: makeMat({ color: 0xffffff, emissive: 0xfff8eb, emissiveIntensity: 0.95, roughness: 0.2 }),
    red_accent: makeMat({ color: 0xc31c24, roughness: 0.45 }),
    gold: makeMat({ color: 0xd9a830, roughness: 0.25, metalness: 0.88 }),
    binder_blue: makeMat({ color: 0x18439e, roughness: 0.6 }),
    binder_red: makeMat({ color: 0xaf2328, roughness: 0.6 }),
    binder_gray: makeMat({ color: 0x4b4f54, roughness: 0.6 }),
    banner_baer: new THREE.MeshBasicMaterial({ map: makeSingleTex("banner_baer.png"), side: THREE.DoubleSide }),
    flag_venezuela: new THREE.MeshStandardMaterial({ map: makeSingleTex("flag_venezuela.png"), roughness: 0.65, side: THREE.DoubleSide }),
    flag_inac: new THREE.MeshStandardMaterial({ map: makeSingleTex("flag_inac.png"), roughness: 0.65, side: THREE.DoubleSide }),
    logo_iuac: new THREE.MeshBasicMaterial({ map: makeSingleTex("logo_iuac.png"), transparent: true, side: THREE.DoubleSide }),
    logo_inac: new THREE.MeshBasicMaterial({ map: makeSingleTex("logo_inac.png"), transparent: true, side: THREE.DoubleSide }),
    logo_iuac_inac: new THREE.MeshBasicMaterial({ map: makeSingleTex("logo_iuac_inac.png"), transparent: true, side: THREE.DoubleSide }),
    artwork_aero: new THREE.MeshStandardMaterial({ map: makeSingleTex("artwork_aero.png"), roughness: 0.45 }),
  };

  // Grupos por capa
  const grpFloors = new THREE.Group();
  const grpWalls = new THREE.Group();
  const grpExt = new THREE.Group();
  const grpCeil = new THREE.Group();
  const grpUnavail = new THREE.Group();
  const grpFurn = new THREE.Group();
  scene.add(grpFloors, grpWalls, grpExt, grpCeil, grpUnavail, grpFurn);

  grpCeil.visible = false; // Oculto por defecto para vista arquitectónica abierta

  function addBox(parent, cx, cy, cz, sx, sy, sz, mat, rotZ = 0, rotY = 0, castShadow = true) {
    const geo = new THREE.BoxGeometry(sx, sz, sy);
    const m = new THREE.Mesh(geo, mat);
    m.position.set(cx, cz, -cy);
    m.rotation.order = "YXZ";
    m.rotation.y = rotZ;
    if (rotY) m.rotation.z = rotY;
    m.castShadow = castShadow;
    m.receiveShadow = true;
    parent.add(m);
    return m;
  }

  function addCyl(parent, cx, cy, cz, r, h, mat, segs = 20, rTop = null) {
    const geo = new THREE.CylinderGeometry(rTop === null ? r : rTop, r, h, segs);
    const m = new THREE.Mesh(geo, mat);
    m.position.set(cx, cz, -cy);
    m.castShadow = true;
    m.receiveShadow = true;
    parent.add(m);
    return m;
  }

  function addEllipsoid(parent, cx, cy, cz, rx, ry, rz, mat, rotZ = 0, segs = 14) {
    const geo = new THREE.SphereGeometry(1, segs, Math.max(8, Math.floor(segs * 0.7)));
    const m = new THREE.Mesh(geo, mat);
    m.position.set(cx, cz, -cy);
    m.scale.set(rx, rz, ry);
    m.rotation.y = rotZ;
    m.castShadow = true;
    m.receiveShadow = true;
    parent.add(m);
    return m;
  }

  function addPlane(parent, cx, cy, cz, w, h, mat, rotY = 0) {
    const geo = new THREE.PlaneGeometry(w, h);
    const m = new THREE.Mesh(geo, mat);
    m.position.set(cx, cz, -cy);
    m.rotation.y = rotY;
    parent.add(m);
    return m;
  }

  function makeTextSprite(text, bg = "rgba(17,24,39,0.92)", fg = "#ffffff") {
    const cvs = document.createElement("canvas");
    cvs.width = 512; cvs.height = 112;
    const ctx = cvs.getContext("2d");
    ctx.fillStyle = bg;
    ctx.fillRect(4, 14, 504, 84);
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 4;
    ctx.strokeRect(4, 14, 504, 84);
    ctx.fillStyle = fg;
    let fs = 46;
    ctx.font = `bold ${fs}px Segoe UI, Arial, sans-serif`;
    while (ctx.measureText(text).width > 468 && fs > 24) {
      fs -= 2;
      ctx.font = `bold ${fs}px Segoe UI, Arial, sans-serif`;
    }
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 256, 56);
    const tex = new THREE.CanvasTexture(cvs);
    tex.encoding = THREE.sRGBEncoding;
    return new THREE.MeshBasicMaterial({
      map: tex,
      transparent: true,
      side: THREE.DoubleSide,
      polygonOffset: true,
      polygonOffsetFactor: -2,
      polygonOffsetUnits: -2,
    });
  }

  // 1. Losas de piso (con escala UV real para terrazo)
  const floorPickMeshes = [];
  for (const s of SPEC.slabs) {
    const sx = s.x2 - s.x1;
    const sy = s.y2 - s.y1;
    let mat = MATS[s.mat] || MATS.terrazzo;
    if (s.mat === "terrazzo" && texTerrazzo) {
      mat = MATS.terrazzo.clone();
      const t2 = texTerrazzo.clone();
      t2.repeat.set(Math.max(1, sx / 1.2), Math.max(1, sy / 1.2));
      t2.needsUpdate = true;
      mat.map = t2;
    }
    const mesh = addBox(grpFloors, 0.5 * (s.x1 + s.x2), 0.5 * (s.y1 + s.y2), s.z + 0.5 * s.h, sx, sy, s.h, mat, 0, 0, false);
    mesh.userData = { slabId: s.id, x1: s.x1, y1: s.y1, x2: s.x2, y2: s.y2 };
    floorPickMeshes.push(mesh);
  }

  // Gradas y Rampa
  for (const st of SPEC.stairs_ramps.steps) {
    addBox(grpFloors, 0.5 * (st.x1 + st.x2), 0.5 * (st.y1 + st.y2), st.z + 0.5 * st.h, st.x2 - st.x1, st.y2 - st.y1, st.h, MATS.terrazzo);
  }
  const rmp = SPEC.stairs_ramps.ramp;
  // Cuña prismática exacta en coordenadas Three.js con UVs escalados al terrazo y pasamanos ADA
  {
    const x1 = rmp.x1, x2 = rmp.x2;
    const yl = rmp.y_low, yh = rmp.y_high;
    const zl = rmp.z_low + 0.002, zh = rmp.z_high;
    const pos = [];
    const uv = [];
    function pushTri(a, b, c, uva, uvb, uvc) {
      pos.push(a[0], a[2], -a[1], b[0], b[2], -b[1], c[0], c[2], -c[1]);
      uv.push(uva[0], uva[1], uvb[0], uvb[1], uvc[0], uvc[1]);
    }
    function pushQuad(p0, p1, p2, p3, uv0, uv1, uv2, uv3) {
      pushTri(p0, p1, p2, uv0, uv1, uv2);
      pushTri(p0, p2, p3, uv0, uv2, uv3);
    }
    const BW = [x1, yl, 0], BE = [x2, yl, 0], TW0 = [x1, yh, 0], TE0 = [x2, yh, 0];
    const SLW = [x1, yl, zl], SLE = [x2, yl, zl], SHW = [x1, yh, zh], SHE = [x2, yh, zh];
    const s = 1.2;
    // Cara inclinada superior (normal hacia +Z / -Y arriba)
    pushQuad(SHW, SHE, SLE, SLW, [x1 / s, yh / s], [x2 / s, yh / s], [x2 / s, yl / s], [x1 / s, yl / s]);
    // Caras laterales y frentes
    pushQuad(TW0, SHW, SLW, BW, [yh / s, 0], [yh / s, zh / s], [yl / s, zl / s], [yl / s, 0]);
    pushQuad(TE0, BE, SLE, SHE, [yh / s, 0], [yl / s, 0], [yl / s, zl / s], [yh / s, zh / s]);
    pushQuad(BW, SLW, SLE, BE, [x1 / s, 0], [x1 / s, zl / s], [x2 / s, zl / s], [x2 / s, 0]);
    pushQuad(TW0, TE0, SHE, SHW, [x1 / s, 0], [x2 / s, 0], [x2 / s, zh / s], [x1 / s, zh / s]);

    const rmpGeo = new THREE.BufferGeometry();
    rmpGeo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    rmpGeo.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    rmpGeo.computeVertexNormals();
    const rmpMesh = new THREE.Mesh(rmpGeo, MATS.terrazzo);
    rmpMesh.receiveShadow = true;
    rmpMesh.castShadow = true;
    grpFloors.add(rmpMesh);

    // Bandas antideslizantes de arranque/desembarco y pasamanos inoxidable divisorio (x=18.02)
    addBox(grpFloors, 0.5 * (x1 + 0.04 + Math.min(x2, 19.16)), yl - 0.04, rmp.z_low + 0.005, Math.min(x2, 19.16) - (x1 + 0.04), 0.05, 0.004, MATS.alu_black, 0, 0, false);
    addBox(grpFloors, 0.5 * (x1 + 0.04 + Math.min(x2, 19.16)), yh + 0.04, zh - 0.002, Math.min(x2, 19.16) - (x1 + 0.04), 0.05, 0.004, MATS.alu_black, 0, 0, false);

    function zAtY(yVal) {
      const t = (yl - yVal) / (yl - yh);
      return zl + t * (zh - zl);
    }
    function addRailTube(xA, yA, zA, xB, yB, zB, rad) {
      const vA = new THREE.Vector3(xA, zA, -yA);
      const vB = new THREE.Vector3(xB, zB, -yB);
      const dir = new THREE.Vector3().subVectors(vB, vA);
      const g = new THREE.CylinderGeometry(rad, rad, dir.length(), 10);
      const m = new THREE.Mesh(g, MATS.stainless);
      m.position.copy(vA).addScaledVector(dir, 0.5);
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize());
      m.castShadow = true;
      grpFloors.add(m);
    }
    const rxRail = x1 + 0.025;
    for (const py of [yl - 0.05, 0.5 * (yl + yh), yh + 0.05]) {
      const bz = zAtY(py);
      addCyl(grpFloors, rxRail, py, bz + 0.42, 0.018, 0.84, MATS.stainless, 10);
    }
    addRailTube(rxRail, yl - 0.05, zAtY(yl - 0.05) + 0.84, rxRail, yh + 0.05, zAtY(yh + 0.05) + 0.84, 0.020);
    addRailTube(rxRail, yl - 0.05, zAtY(yl - 0.05) + 0.45, rxRail, yh + 0.05, zAtY(yh + 0.05) + 0.45, 0.014);
  }

  // 2. Muros, revestimientos, marcos, vidrios y puertas
  for (const w of SPEC.walls_sliced) {
    for (const wb of w.wall_boxes) {
      addBox(grpWalls, wb.cx, wb.cy, wb.cz, wb.length, wb.thick, wb.height, MATS[wb.mat] || MATS.wall_ivory, wb.rot_z);
      if (wb.cz - wb.height / 2 <= w.z_base + 0.05) {
        addBox(grpWalls, wb.cx, wb.cy, w.z_base + 0.045, wb.length, wb.thick + 0.012, 0.09, MATS.alu_black, wb.rot_z, 0, false);
      }
    }
    for (const eb of w.ext_boxes) {
      addBox(grpWalls, eb.cx, eb.cy, eb.cz, eb.length, eb.thick, eb.height, MATS[eb.mat] || MATS.blue_aviation, eb.rot_z);
    }
    for (const fb of w.frame_boxes) {
      addBox(grpWalls, fb.cx, fb.cy, fb.cz, fb.length, fb.thick, fb.height, MATS[fb.mat] || MATS.alu_black, fb.rot_z);
    }
    for (const gb of w.glass_boxes) {
      addBox(grpWalls, gb.cx, gb.cy, gb.cz, gb.length, gb.thick, gb.height, MATS[gb.mat] || MATS.glass_clear, gb.rot_z, 0, false);
    }
    for (const dl of w.door_leaves) {
      const half = (dl.w / 2) * dl.dir;
      const cx = dl.hx + Math.cos(dl.rot_z) * half;
      const cy = dl.hy + Math.sin(dl.rot_z) * half;
      const cz = dl.hz + dl.h / 2;
      const ux = Math.cos(dl.rot_z), uy = Math.sin(dl.rot_z);
      const nx = -uy, ny = ux;
      const lx = cx + ux * (dl.w / 2 - 0.09) * dl.dir;
      const ly = cy + uy * (dl.w / 2 - 0.09) * dl.dir;
      const leafT = dl.kind === "storefront_door" ? 0.025 : dl.t;
      const dmat = dl.kind === "storefront_door" ? MATS.glass_storefront :
                   dl.kind === "glass_door" ? MATS.glass_clear :
                   dl.kind === "frosted_door" ? MATS.glass_frosted :
                   dl.kind === "black_door" ? MATS.alu_black :
                   dl.kind === "white_door" ? MATS.wall_white_pure : MATS.wood_door_dark;
      addBox(grpWalls, cx, cy, cz, dl.w, leafT, dl.h, dmat, dl.rot_z);
      if (dl.kind === "glass_door" || dl.kind === "frosted_door") {
        if (dl.kind === "glass_door") {
          addBox(grpWalls, cx, cy, dl.hz + 0.12, dl.w, 0.055, 0.22, MATS.alu_black, dl.rot_z);
        }
        // Agarraderas tubulares verticales en ambas caras de la hoja de vidrio
        for (const side of [-1, 1]) {
          addBox(grpWalls, lx + nx * side * 0.052, ly + ny * side * 0.052, dl.hz + 1.04, 0.024, 0.024, 0.56, MATS.chrome, dl.rot_z);
        }
        for (const hzOff of [-0.18, 0.18]) {
          addBox(grpWalls, lx, ly, dl.hz + 1.04 + hzOff, 0.022, 0.105, 0.022, MATS.chrome, dl.rot_z);
        }
      } else if (dl.kind === "storefront_door") {
        addBox(grpWalls, cx, cy, dl.hz + 0.05, dl.w, 0.052, 0.10, MATS.alu_black, dl.rot_z);
        addBox(grpWalls, cx, cy, dl.hz + dl.h - 0.03, dl.w, 0.052, 0.06, MATS.alu_black, dl.rot_z);
        for (const sEnd of [-dl.w / 2 + 0.025, dl.w / 2 - 0.025]) {
          addBox(grpWalls, cx + ux * sEnd, cy + uy * sEnd, cz, 0.05, 0.052, dl.h, MATS.alu_black, dl.rot_z);
        }
        addBox(grpWalls, cx, cy, dl.hz + 1.04, dl.w * 0.48, 0.075, 0.035, MATS.stainless, dl.rot_z);
        for (const side of [-1, 1]) {
          addBox(grpWalls, lx + nx * side * 0.052, ly + ny * side * 0.052, dl.hz + 1.06, 0.024, 0.024, 0.50, MATS.chrome, dl.rot_z);
        }
        for (const hzOff of [-0.16, 0.16]) {
          addBox(grpWalls, lx, ly, dl.hz + 1.06 + hzOff, 0.022, 0.105, 0.022, MATS.chrome, dl.rot_z);
        }
      } else {
        // Perillas cromadas con chapeta en ambas caras de puertas de madera / sólidas
        addBox(grpWalls, lx, ly, dl.hz + 0.98, 0.055, leafT + 0.014, 0.055, MATS.chrome, dl.rot_z);
        addBox(grpWalls, lx, ly, dl.hz + 0.98, 0.018, leafT + 0.095, 0.018, MATS.chrome, dl.rot_z);
        for (const side of [-1, 1]) {
          addEllipsoid(grpWalls, lx + nx * side * (leafT / 2 + 0.038), ly + ny * side * (leafT / 2 + 0.038), dl.hz + 0.98, 0.026, 0.026, 0.026, MATS.chrome, dl.rot_z, 10);
        }
      }
    }
    for (const ow of (w.oval_windows || [])) {
      const rx = Math.max(0.04, ow.w / 2 - 0.025);
      const ry = Math.max(0.06, ow.h / 2 - 0.025);
      const addOvalPart = (shape, depth, mat, px, py, pz) => {
        const g = new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: false, curveSegments: 24 });
        g.translate(0, 0, -depth / 2);
        const m = new THREE.Mesh(g, mat);
        m.position.set(px, pz, -py);
        m.rotation.y = ow.rot_z;
        m.castShadow = true;
        m.receiveShadow = true;
        grpWalls.add(m);
      };
      const spShape = new THREE.Shape();
      spShape.moveTo(-ow.w / 2, -ow.h / 2);
      spShape.lineTo(ow.w / 2, -ow.h / 2);
      spShape.lineTo(ow.w / 2, ow.h / 2);
      spShape.lineTo(-ow.w / 2, ow.h / 2);
      spShape.closePath();
      const spHole = new THREE.Path();
      spHole.absellipse(0, 0, rx, ry, 0, Math.PI * 2, true, 0);
      spShape.holes.push(spHole);
      addOvalPart(spShape, ow.thick, MATS[ow.mat] || MATS.wall_ivory, ow.cx, ow.cy, w.z_base + ow.cz);
      if (ow.ext_mat && ow.ext_mat !== ow.mat && ow.ext_dir) {
        const dm = { "+X": [1, 0], "-X": [-1, 0], "+Y": [0, 1], "-Y": [0, -1] }[ow.ext_dir];
        if (dm) {
          const off = ow.thick / 2 + 0.008;
          addOvalPart(spShape, 0.016, MATS[ow.ext_mat] || MATS.wall_white_pure, ow.cx + dm[0] * off, ow.cy + dm[1] * off, w.z_base + ow.cz);
        }
      }
      const bzShape = new THREE.Shape();
      bzShape.absellipse(0, 0, rx + 0.012, ry + 0.012, 0, Math.PI * 2, false, 0);
      const bzHole = new THREE.Path();
      bzHole.absellipse(0, 0, Math.max(0.02, rx - 0.026), Math.max(0.03, ry - 0.026), 0, Math.PI * 2, true, 0);
      bzShape.holes.push(bzHole);
      addOvalPart(bzShape, ow.thick + 0.024, MATS.alu_silver, ow.cx, ow.cy, w.z_base + ow.cz);
      const glShape = new THREE.Shape();
      glShape.absellipse(0, 0, Math.max(0.025, rx - 0.022), Math.max(0.035, ry - 0.022), 0, Math.PI * 2, false, 0);
      const glGeo = new THREE.ExtrudeGeometry(glShape, { depth: 0.022, bevelEnabled: false, curveSegments: 24 });
      glGeo.translate(0, 0, -0.011);
      const glMesh = new THREE.Mesh(glGeo, MATS.glass_aero);
      glMesh.position.set(ow.cx, w.z_base + ow.cz, -ow.cy);
      glMesh.rotation.y = ow.rot_z;
      grpWalls.add(glMesh);
    }
  }

  // 3. Fachada Exterior, Voladizo Corto y Pilastras Decorativas
  const ext = SPEC.exterior;
  const can = ext.canopy;
  if (can) {
    addBox(grpExt, 0.5 * (can.x1 + can.x2), 0.5 * (can.y1 + can.y2), can.z + 0.5 * can.h, can.x2 - can.x1, can.y2 - can.y1, can.h, MATS.blue_aviation);
    addBox(grpExt, 0.5 * (can.x1 + can.x2), 0.5 * (can.y1 + can.y2), can.z - 0.008, can.x2 - can.x1 - 0.03, can.y2 - can.y1 - 0.03, 0.025, MATS.wall_white_pure);
  }
  const colR = (can && can.column_r) || 0.14;
  const colH = (can && can.z) || 2.75;
  for (const [cx, cy] of ext.canopy_columns) {
    addCyl(grpExt, cx, cy, colH / 2, colR, colH, MATS.facade_pilaster, 24);
  }
  const rb = ext.red_banner;
  if (rb) {
    addBox(grpExt, 0.5 * (rb.x1 + rb.x2), rb.y + 0.03, 0.5 * (rb.z1 + rb.z2), rb.x2 - rb.x1, 0.05, rb.z2 - rb.z1, MATS.red_accent);
    addPlane(grpExt, 0.5 * (rb.x1 + rb.x2), rb.y - 0.01, 0.5 * (rb.z1 + rb.z2), rb.x2 - rb.x1, rb.z2 - rb.z1, MATS.banner_baer, 0);
  }

  const gt = ext.glass_tower_bay;
  if (gt) {
    addCyl(grpExt, gt.cx, gt.cy, gt.z_base + 0.5 * gt.h, gt.r, gt.h, MATS.glass_clear, 24);
    addCyl(grpExt, gt.cx, gt.cy, gt.z_base + gt.h + 0.18, gt.r + 0.08, 0.36, MATS.blue_aviation, 24);
    for (const bz of [0.20, 2.75, 5.10]) {
      addCyl(grpExt, gt.cx, gt.cy, bz, gt.r + 0.03, 0.14, MATS.blue_aviation, 24);
    }
  }
  addPlane(grpExt, 18.0, -0.115, 2.45, 2.20, 1.45, MATS.logo_iuac, 0);

  for (const fp of ext.flagpoles) {
    addCyl(grpExt, fp.x, fp.y, fp.h / 2, 0.04, fp.h, MATS.alu_silver, 10);
    addPlane(grpExt, fp.x + 0.72, fp.y, fp.h - 0.55, 1.40, 0.90, fp.flag === "venezuela" ? MATS.flag_venezuela : MATS.flag_inac, 0);
  }
  for (const [sx, sy, sh] of (ext.exterior_shrubs || [])) {
    const offsets = [[0, 0, sh * 0.45, sh * 0.46], [-0.22, 0.06, sh * 0.34, sh * 0.36], [0.22, -0.05, sh * 0.32, sh * 0.35], [0.06, 0.14, sh * 0.28, sh * 0.30]];
    for (const [ox, oy, oz, r] of offsets) {
      const m = new THREE.Mesh(new THREE.SphereGeometry(r, 12, 9), MATS.plant_green);
      m.position.set(sx + ox, oz, -(sy + oy));
      m.scale.set(1.15, 0.85, 1.0);
      m.castShadow = true;
      m.receiveShadow = true;
      grpExt.add(m);
    }
  }
  for (const [px, py] of ext.exterior_palms) {
    addCyl(grpExt, px, py, 1.50, 0.14, 3.00, MATS.wood_oak, 10);
    addCyl(grpExt, px, py, 3.05, 0.24, 0.30, MATS.plant_green, 10);
    for (let ad = 0; ad < 360; ad += 36) {
      const ar = (ad * Math.PI) / 180;
      addBox(grpExt, px + 0.55 * Math.cos(ar), py + 0.55 * Math.sin(ar), 3.12, 1.05, 0.26, 0.035, MATS.plant_green, ar, -0.20);
      addBox(grpExt, px + 1.25 * Math.cos(ar), py + 1.25 * Math.sin(ar), 2.86, 0.85, 0.20, 0.03, MATS.plant_green, ar, -0.65);
    }
  }

  // 4. Techos / Cielorrasos
  for (const c of SPEC.ceilings) {
    const cx = 0.5 * (c.x1 + c.x2);
    const cy = 0.5 * (c.y1 + c.y2);
    const wc = c.x2 - c.x1;
    const dc = c.y2 - c.y1;
    addBox(grpCeil, cx, cy, c.z + 0.06, wc, dc, 0.10, MATS.wall_white_pure, 0, 0, false);
    if (c.cove) {
      const mo = 0.14;
      addBox(grpCeil, cx, c.y1 + mo, c.z - 0.005, Math.max(0.2, wc - 0.28), 0.05, 0.02, MATS.led_warm, 0, 0, false);
      addBox(grpCeil, cx, c.y2 - mo, c.z - 0.005, Math.max(0.2, wc - 0.28), 0.05, 0.02, MATS.led_warm, 0, 0, false);
      addBox(grpCeil, c.x1 + mo, cy, c.z - 0.005, 0.05, Math.max(0.2, dc - 0.28), 0.02, MATS.led_warm, 0, 0, false);
      addBox(grpCeil, c.x2 - mo, cy, c.z - 0.005, 0.05, Math.max(0.2, dc - 0.28), 0.02, MATS.led_warm, 0, 0, false);
    }
    if (c.skylight) {
      for (let lx = 13; lx <= 20; lx++) {
        addBox(grpCeil, lx + 0.3, cy, c.z - 0.08, 0.12, dc - 0.6, 0.18, MATS.wall_white_pure);
      }
    } else {
      const nx = Math.max(1, Math.floor(wc / 2.6));
      const ny = Math.max(1, Math.floor(dc / 2.6));
      for (let ix = 0; ix < nx; ix++) {
        for (let iy = 0; iy < ny; iy++) {
          const px = c.x1 + (ix + 0.5) * (wc / nx);
          const py = c.y1 + (iy + 0.5) * (dc / ny);
          addBox(grpCeil, px, py, c.z - 0.005, 0.58, 0.58, 0.02, MATS.led_panel, 0, 0, false);
        }
      }
    }
  }

  // 4B. Cubiertas permanentes para espacios NO DISPONIBLES (siempre visibles)
  function makeHatchTex() {
    const cvs = document.createElement("canvas");
    cvs.width = 128; cvs.height = 128;
    const ctx = cvs.getContext("2d");
    ctx.fillStyle = "#3f4a5a";
    ctx.fillRect(0, 0, 128, 128);
    ctx.strokeStyle = "#5c6b80";
    ctx.lineWidth = 10;
    for (let o = -128; o <= 256; o += 32) {
      ctx.beginPath(); ctx.moveTo(o, 0); ctx.lineTo(o + 128, 128); ctx.stroke();
    }
    const tex = new THREE.CanvasTexture(cvs);
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }
  function makeUnavailBadgeTex(txt) {
    const cvs = document.createElement("canvas");
    cvs.width = 512; cvs.height = 128;
    const ctx = cvs.getContext("2d");
    ctx.fillStyle = "rgba(15, 23, 42, 0.88)";
    ctx.fillRect(8, 14, 496, 100);
    ctx.strokeStyle = "#f59e0b";
    ctx.lineWidth = 5;
    ctx.strokeRect(8, 14, 496, 100);
    ctx.fillStyle = "#fbbf24";
    ctx.font = "bold 48px Segoe UI, Arial, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(txt, 256, 64);
    const tex = new THREE.CanvasTexture(cvs);
    tex.encoding = THREE.sRGBEncoding;
    return tex;
  }
  const baseHatchTex = makeHatchTex();
  for (const u of (SPEC.unavailable_roofs || [])) {
    const ux = 0.5 * (u.x1 + u.x2);
    const uy = 0.5 * (u.y1 + u.y2);
    const uw = u.x2 - u.x1;
    const ud = u.y2 - u.y1;
    const ht = baseHatchTex.clone();
    ht.repeat.set(Math.max(1, uw / 0.9), Math.max(1, ud / 0.9));
    ht.needsUpdate = true;
    const uMat = new THREE.MeshStandardMaterial({
      map: ht, transparent: true, opacity: 0.90, roughness: 0.72, metalness: 0.05
    });
    addBox(grpUnavail, ux, uy, u.z, uw, ud, 0.05, uMat, 0, 0, false);
    // Borde oscuro perimetral
    addBox(grpUnavail, ux, u.y1 + 0.03, u.z + 0.028, uw, 0.06, 0.015, MATS.alu_black, 0, 0, false);
    addBox(grpUnavail, ux, u.y2 - 0.03, u.z + 0.028, uw, 0.06, 0.015, MATS.alu_black, 0, 0, false);
    addBox(grpUnavail, u.x1 + 0.03, uy, u.z + 0.028, 0.06, ud, 0.015, MATS.alu_black, 0, 0, false);
    addBox(grpUnavail, u.x2 - 0.03, uy, u.z + 0.028, 0.06, ud, 0.015, MATS.alu_black, 0, 0, false);
    if (u.label) {
      const bw = Math.min(3.4, uw * 0.75);
      const bh = bw * 0.25;
      const bGeo = new THREE.PlaneGeometry(bw, bh);
      const bMat = new THREE.MeshBasicMaterial({ map: makeUnavailBadgeTex(u.label), transparent: true, side: THREE.DoubleSide });
      const bm = new THREE.Mesh(bGeo, bMat);
      bm.position.set(ux, u.z + 0.036, -uy);
      bm.rotation.x = -Math.PI / 2;
      grpUnavail.add(bm);
    }
  }

  // 5. Mobiliario y Equipos (Detalle arquitectónico realista)
  function buildFurnItem(item) {
    const x = item.x, y = item.y, z = item.z;
    const rz = ((item.rot || 0) * Math.PI) / 180;
    const c = Math.cos(rz), s = Math.sin(rz);
    const lp = (lx, ly, lz) => [x + lx * c - ly * s, y + lx * s + ly * c, z + lz];
    const fbox = (lx, ly, lz, sx, sy, sz, mk, lrz = 0, lry = 0) => {
      const [px, py, pz] = lp(lx, ly, lz);
      addBox(grpFurn, px, py, pz, sx, sy, sz, MATS[mk], rz + lrz, lry);
    };
    const fcyl = (lx, ly, lz, r, h, mk, segs = 14, rTop = null) => {
      const [px, py, pz] = lp(lx, ly, lz);
      addCyl(grpFurn, px, py, pz, r, h, MATS[mk], segs, rTop);
    };
    const fellip = (lx, ly, lz, rx, ry, rzS, mk, lrz = 0, segs = 14) => {
      const [px, py, pz] = lp(lx, ly, lz);
      addEllipsoid(grpFurn, px, py, pz, rx, ry, rzS, MATS[mk], rz + lrz, segs);
    };
    const monitorAt = (lx, ly, lzBase, w = 0.54, h = 0.31) => {
      // Base + brazo inclinado + marco delgado + pantalla activa con reflejo
      fbox(lx + 0.02, ly, lzBase + 0.01, 0.16, 0.22, 0.014, "alu_black");
      fbox(lx + 0.04, ly, lzBase + 0.11, 0.032, 0.055, 0.20, "alu_silver", 0, -0.10);
      fbox(lx + 0.01, ly, lzBase + 0.24, 0.024, w, h, "alu_black", 0, -0.05);
      fbox(lx - 0.003, ly, lzBase + 0.24, 0.008, w - 0.03, h - 0.03, "monitor_glow", 0, -0.05);
    };
    const keyboardMouseAt = (lx, ly, lzBase) => {
      fbox(lx, ly + 0.04, lzBase + 0.012, 0.135, 0.36, 0.014, "alu_black", 0, 0.04);
      fbox(lx + 0.01, ly - 0.23, lzBase + 0.004, 0.20, 0.16, 0.004, "fabric_charcoal");
      fellip(lx + 0.01, ly - 0.23, lzBase + 0.016, 0.052, 0.032, 0.016, "alu_black");
    };
    const chairAt = (lx, ly, lrz = 0, exec = false) => {
      const lc = Math.cos(rz + lrz), ls = Math.sin(rz + lrz);
      const [wx, wy, wz] = lp(lx, ly, 0);
      const cp = (ax, ay, az) => [wx + ax * lc - ay * ls, wy + ax * ls + ay * lc, wz + az];
      const sw = exec ? 0.49 : 0.43, sd = exec ? 0.47 : 0.42, bh = exec ? 0.64 : 0.35;
      const seatMat = exec ? MATS.fabric_leather : MATS.fabric_charcoal;
      if (exec) {
        // Base ergonómica con asiento acolchado, respaldo inclinado, cabecera, apoyabrazos y estrella de 5 ruedas
        let p = cp(0, 0, 0.45);
        addBox(grpFurn, p[0], p[1], p[2], sd - 0.04, sw - 0.02, 0.065, seatMat, rz + lrz);
        p = cp(sd / 2 - 0.03, 0, 0.445);
        addCyl(grpFurn, p[0], p[1], p[2], 0.032, sw - 0.04, seatMat, 10);
        // Respaldo inclinado + soporte lumbar + cabecera
        p = cp(-sd / 2 + 0.01, 0, 0.46 + bh * 0.45);
        addBox(grpFurn, p[0], p[1], p[2], 0.055, sw - 0.04, bh * 0.82, seatMat, rz + lrz, 0.12);
        p = cp(-sd / 2 + 0.045, 0, 0.59);
        addBox(grpFurn, p[0], p[1], p[2], 0.035, sw - 0.10, 0.16, seatMat, rz + lrz, 0.10);
        p = cp(-sd / 2 - 0.025, 0, 0.46 + bh * 0.96);
        addBox(grpFurn, p[0], p[1], p[2], 0.05, 0.28, 0.13, seatMat, rz + lrz, 0.08);
        // Apoyabrazos en T
        for (const ay of [-sw / 2 + 0.01, sw / 2 - 0.01]) {
          p = cp(-0.02, ay, 0.55); addBox(grpFurn, p[0], p[1], p[2], 0.035, 0.028, 0.20, MATS.alu_black, rz + lrz);
          p = cp(0.01, ay, 0.655); addBox(grpFurn, p[0], p[1], p[2], 0.24, 0.065, 0.026, seatMat, rz + lrz);
        }
        // Pistón cromado y estrella de 5 patas con ruedines
        p = cp(0, 0, 0.24); addCyl(grpFurn, p[0], p[1], p[2], 0.026, 0.36, MATS.chrome, 12);
        p = cp(0, 0, 0.075); addCyl(grpFurn, p[0], p[1], p[2], 0.045, 0.06, MATS.alu_black, 12);
        for (let i = 0; i < 5; i++) {
          const ang = (i * 2 * Math.PI) / 5;
          p = cp(0.14 * Math.cos(ang), 0.14 * Math.sin(ang), 0.055);
          addBox(grpFurn, p[0], p[1], p[2], 0.26, 0.034, 0.028, MATS.alu_black, rz + lrz + ang, -0.08);
          p = cp(0.25 * Math.cos(ang), 0.25 * Math.sin(ang), 0.024);
          addCyl(grpFurn, p[0], p[1], p[2], 0.024, 0.035, MATS.alu_black, 10);
        }
      } else {
        // Silla escolar / visitante ergonómica con carcasa moldeada y patas tubulares
        let p = cp(0, 0, 0.45);
        addBox(grpFurn, p[0], p[1], p[2], sd, sw, 0.048, seatMat, rz + lrz);
        p = cp(0, 0, 0.422);
        addBox(grpFurn, p[0], p[1], p[2], sd - 0.03, sw - 0.03, 0.015, MATS.alu_black, rz + lrz);
        p = cp(-sd / 2 + 0.01, 0, 0.46 + bh * 0.56);
        addBox(grpFurn, p[0], p[1], p[2], 0.04, sw - 0.02, bh * 0.78, seatMat, rz + lrz, 0.11);
        for (const sy of [-0.12, 0.12]) {
          p = cp(-sd / 2 + 0.03, sy, 0.52);
          addBox(grpFurn, p[0], p[1], p[2], 0.02, 0.022, 0.22, MATS.chrome, rz + lrz, 0.10);
        }
        for (const sl of [-0.185, 0.185]) for (const sr of [-0.185, 0.185]) {
          p = cp(sl, sr, 0.22); addCyl(grpFurn, p[0], p[1], p[2], 0.013, 0.44, MATS.alu_black, 8);
          p = cp(sl, sr, 0.012); addCyl(grpFurn, p[0], p[1], p[2], 0.018, 0.024, MATS.alu_black, 8);
        }
      }
    };

    const k = item.kind;
    if (k === "student_desk") {
      // Cubierta roble con cantos oscuros, bandeja porta-libros metálica y patas nivelables
      fbox(0, 0, 0.74, 0.52, 0.70, 0.032, "wood_oak");
      fbox(0, 0, 0.62, 0.40, 0.56, 0.018, "alu_black");
      fbox(-0.21, 0, 0.68, 0.02, 0.56, 0.10, "alu_black");
      for (const sx of [-0.23, 0.23]) for (const sy of [-0.31, 0.31]) {
        fcyl(sx, sy, 0.365, 0.016, 0.72, "alu_black", 8);
        fcyl(sx, sy, 0.012, 0.022, 0.024, "chrome", 8);
      }
      chairAt(-0.42, 0, 0, false);
    } else if (k === "pc_desk") {
      fbox(0, 0, 0.74, 0.58, 0.84, 0.034, "wood_oak");
      fbox(-0.25, 0, 0.56, 0.02, 0.76, 0.34, "alu_black");
      for (const sx of [-0.25, 0.25]) for (const sy of [-0.38, 0.38]) {
        fcyl(sx, sy, 0.365, 0.018, 0.72, "alu_black", 8);
        fcyl(sx, sy, 0.012, 0.024, 0.024, "chrome", 8);
      }
      monitorAt(0.14, 0.00, 0.757, 0.54, 0.31);
      keyboardMouseAt(-0.07, 0.00, 0.757);
      // Torre compacta en esquina izquierda
      fbox(0.06, 0.34, 0.87, 0.24, 0.11, 0.22, "alu_black");
      fbox(-0.062, 0.34, 0.93, 0.005, 0.07, 0.01, "led_warm");
      chairAt(-0.45, 0, 0, true);
    } else if (k === "pc_station_compact") {
      monitorAt(0.06, 0.00, 0.77, 0.50, 0.29);
      keyboardMouseAt(-0.11, 0.00, 0.77);
      fbox(0.08, 0.34, 0.86, 0.20, 0.09, 0.18, "alu_black");
      chairAt(-0.46, 0, 0, true);
    } else if (k === "floating_bench") {
      const L = item.length || 2.8, D = item.depth || 0.50;
      fbox(0, 0, 0, D, L, 0.045, "wood_oak");
      fbox(-D / 2 + 0.05, 0, -0.03, 0.03, L - 0.10, 0.015, "led_warm");
      for (let bx = -L / 2 + 0.35; bx <= L / 2 - 0.35; bx += 1.1) {
        fbox(-D / 2 + 0.14, bx, -0.09, 0.24, 0.035, 0.14, "alu_black");
      }
    } else if (k === "exec_desk") {
      const W = item.w || 1.50, D = item.d || 0.72;
      // Tapa ejecutiva con canto biselado, faldón frontal, cajonera lateral de 3 gavetas y regatones
      fbox(0, 0, 0.745, D, W, 0.042, "wood_oak");
      fbox(0, 0, 0.716, D - 0.06, W - 0.06, 0.016, "alu_black");
      fbox(D / 2 - 0.08, 0, 0.44, 0.03, W - 0.08, 0.54, "wood_walnut");
      fbox(0, -W / 2 + 0.03, 0.36, D - 0.04, 0.04, 0.70, "wood_oak");
      // Cajonera lateral derecha con 3 gavetas y tiradores cromados
      const cw = Math.min(0.40, W * 0.28);
      fbox(0, W / 2 - cw / 2 - 0.02, 0.35, D - 0.08, cw, 0.66, "wood_walnut");
      for (const gz of [0.16, 0.36, 0.56]) {
        fbox(-D / 2 + 0.035, W / 2 - cw / 2 - 0.02, gz, 0.015, cw - 0.04, 0.16, "wood_oak");
        fbox(-D / 2 + 0.024, W / 2 - cw / 2 - 0.02, gz + 0.03, 0.014, 0.12, 0.014, "chrome");
      }
      // Pasacables sobre tablero
      fcyl(0.16, -W * 0.25, 0.768, 0.032, 0.008, "alu_black", 12);
      chairAt(-0.52, 0, 0, true);
      if (item.guest === true || item.guest === 1) chairAt(0.65, 0, Math.PI, false);
      if (item.guest === 2) { chairAt(0.72, -0.45, Math.PI, true); chairAt(0.72, 0.45, Math.PI, true); }
    } else if (k === "l_desk") {
      fbox(-0.10, 0, 0.74, 0.65, 1.60, 0.042, "wood_oak");
      fbox(0.35, 0.55, 0.74, 0.90, 0.55, 0.042, "wood_oak");
      fbox(-0.10, -0.76, 0.36, 0.62, 0.04, 0.72, "alu_black");
      fbox(0.35, 0.78, 0.36, 0.85, 0.04, 0.72, "alu_black");
      // Cajonera bajo el retorno + frente modesto
      fbox(0.35, 0.58, 0.34, 0.44, 0.38, 0.64, "wood_walnut");
      for (const gz of [0.18, 0.36, 0.54]) {
        fbox(0.12, 0.58, gz, 0.015, 0.10, 0.012, "chrome");
      }
      chairAt(0.35, -0.15, Math.PI, true);
    } else if (k === "corner_curved_desk") {
      // Escritorio esquinero semicircular: origen en la esquina de pared, arco hacia (+X, -Y)
      const R = item.radius || 1.65, D = item.depth || 0.62;
      const rMid = R - D / 2, rPanel = R - 0.05;
      const N = 16;
      const topSegLen = ((rMid * Math.PI) / 2 / N) * 1.18;
      const panSegLen = ((rPanel * Math.PI) / 2 / N) * 1.20;
      for (let i = 0; i < N; i++) {
        const a = -((i + 0.5) / N) * (Math.PI / 2);
        const ca = Math.cos(a), sa = Math.sin(a);
        fbox(rMid * ca, rMid * sa, 0.75, D, topSegLen, 0.036, "wood_oak", a);
        fbox(rPanel * ca, rPanel * sa, 0.37, 0.045, panSegLen, 0.72, "wall_white_pure", a);
        fbox(rPanel * ca, rPanel * sa, 0.03, 0.052, panSegLen, 0.06, "alu_black", a);
      }
      // Soportes laterales metálicos en ambos extremos y silla ejecutiva orientada hacia el arco
      fbox(rMid, -0.02, 0.37, D - 0.04, 0.04, 0.72, "alu_black");
      fbox(0.02, -rMid, 0.37, 0.04, D - 0.04, 0.72, "alu_black");
      chairAt(0.58, -0.58, -Math.PI / 4, true);
    } else if (k === "pc_unit") {
      if (item.dual) {
        for (const oy of [-0.28, 0.28]) monitorAt(0.08, oy, 0.0, 0.50, 0.29);
      } else {
        monitorAt(0.08, 0, 0.0, 0.54, 0.31);
      }
      keyboardMouseAt(-0.10, -0.02, 0.0);
    } else if (k === "office_chair") {
      chairAt(0, 0, 0, true);
    } else if (k === "reception_counter") {
      const L = item.length || 2.60, D = item.depth || 0.65;
      // Cuerpo escultural blanco con repisa superior elevada para atención, zócalo retranqueado y LED cálido
      fbox(0, 0, 0.48, D - 0.08, L - 0.04, 0.94, "wall_white_pure");
      fbox(0.04, 0, 0.975, D + 0.06, L + 0.04, 0.048, "wood_oak");
      fbox(D / 2 - 0.06, 0, 1.07, 0.26, L * 0.78, 0.14, "wall_white_pure");
      fbox(D / 2 - 0.06, 0, 1.155, 0.30, L * 0.80, 0.032, "wood_oak");
      fbox(D / 2 + 0.02, 0, 0.935, 0.03, L - 0.06, 0.022, "led_warm");
      fbox(0, 0, 0.03, D - 0.12, L - 0.08, 0.06, "alu_black");
      // Cajonera interior bajo el mostrador
      fbox(-0.08, -L * 0.28, 0.34, 0.42, 0.44, 0.62, "wood_walnut");
    } else if (k === "waiting_bench") {
      const seats = item.seats || 3, L = seats * 0.58;
      fbox(0, 0, 0.33, 0.065, L - 0.10, 0.045, "chrome");
      for (const ly of [-L / 2 + 0.22, L / 2 - 0.22]) {
        fbox(0, ly, 0.17, 0.04, 0.045, 0.32, "alu_black");
        fbox(0, ly, 0.02, 0.46, 0.055, 0.03, "chrome");
      }
      for (let i = 0; i < seats; i++) {
        const sy = -L / 2 + 0.29 + i * 0.58;
        fbox(0.03, sy, 0.42, 0.44, 0.48, 0.075, "fabric_blue");
        fbox(-0.18, sy, 0.66, 0.065, 0.48, 0.42, "fabric_blue", 0, 0.10);
        fbox(-0.11, sy, 0.45, 0.03, 0.06, 0.16, "chrome");
      }
      // Apoyabrazos cromados en los extremos
      for (const ay of [-L / 2 + 0.04, L / 2 - 0.04]) {
        fbox(0.02, ay, 0.54, 0.36, 0.035, 0.03, "chrome");
        fbox(0.02, ay, 0.44, 0.03, 0.03, 0.20, "chrome");
      }
    } else if (k === "sofa") {
      const L = item.w || 1.70, D = item.d || 0.78;
      // Zócalo roble/nogal, patas cónicas negras con punta dorada, 3 cojines individuales, respaldos y cojines decorativos
      fbox(0, 0, 0.145, D - 0.04, L - 0.04, 0.09, "wood_walnut");
      for (const lx of [-D / 2 + 0.09, D / 2 - 0.09]) {
        for (const ly of [-L / 2 + 0.09, L / 2 - 0.09]) {
          fcyl(lx, ly, 0.055, 0.026, 0.10, "alu_black", 10, 0.018);
          fcyl(lx, ly, 0.012, 0.018, 0.024, "gold", 10);
        }
      }
      const nCush = 3, innerL = L - 0.28, cw = innerL / nCush;
      for (let i = 0; i < nCush; i++) {
        const cy = -innerL / 2 + (i + 0.5) * cw;
        fbox(0.04, cy, 0.27, D - 0.18, cw - 0.02, 0.15, "fabric_blue");
        fbox(-D / 2 + 0.16, cy, 0.54, 0.13, cw - 0.03, 0.38, "fabric_blue", 0, 0.14);
      }
      fbox(-D / 2 + 0.08, 0, 0.49, 0.14, L - 0.04, 0.60, "fabric_blue");
      fbox(0, -L / 2 + 0.075, 0.39, D - 0.04, 0.14, 0.42, "fabric_blue");
      fbox(0, L / 2 - 0.075, 0.39, D - 0.04, 0.14, 0.42, "fabric_blue");
      // Cojines decorativos en los extremos
      for (const py of [-L / 2 + 0.23, L / 2 - 0.23]) {
        fellip(-0.04, py, 0.43, 0.07, 0.14, 0.13, "stone_beige", py > 0 ? -0.25 : 0.25, 12);
      }
    } else if (k === "auditorium_row") {
      const seats = item.seats || 3, pitch = 0.50, L = seats * pitch;
      fbox(0, 0, 0.28, 0.06, L - 0.08, 0.05, "alu_black");
      for (const ly of [-L / 2 + 0.16, L / 2 - 0.16]) {
        fbox(0, ly, 0.14, 0.05, 0.05, 0.28, "alu_black");
        fbox(0, ly, 0.015, 0.42, 0.055, 0.03, "alu_black");
      }
      for (let i = 0; i < seats; i++) {
        const sy = -L / 2 + (i + 0.5) * pitch;
        fbox(0.04, sy, 0.42, 0.44, 0.42, 0.085, "fabric_blue");
        fbox(-0.18, sy, 0.70, 0.075, 0.42, 0.50, "fabric_blue", 0, 0.10);
        fbox(-0.225, sy, 0.70, 0.015, 0.38, 0.44, "alu_black", 0, 0.10);
      }
      for (let ai = 0; ai <= seats; ai++) {
        const ay = -L / 2 + ai * pitch;
        fbox(0.02, ay, 0.55, 0.36, 0.038, 0.04, "alu_black");
        fbox(-0.06, ay, 0.42, 0.03, 0.032, 0.24, "alu_black");
      }
    } else if (k === "podium") {
      fbox(0, 0, 0.02, 0.48, 0.58, 0.04, "alu_black");
      fbox(-0.05, 0, 0.56, 0.18, 0.38, 1.04, "wood_oak");
      fbox(0.14, 0, 0.58, 0.04, 0.52, 1.06, "blue_aviation");
      fbox(0.165, 0, 0.88, 0.012, 0.44, 0.025, "gold");
      fbox(0.02, 0, 1.13, 0.44, 0.60, 0.036, "wood_oak", 0, 0.14);
      fbox(-0.18, 0, 1.12, 0.02, 0.56, 0.035, "wood_walnut", 0, 0.14);
      fcyl(0.06, 0.16, 1.24, 0.008, 0.18, "chrome", 8);
      fellip(0.02, 0.16, 1.34, 0.018, 0.018, 0.024, "alu_black", 0, 8);
    } else if (k === "whiteboard") {
      const W = item.w || 2.20, H = item.h || 1.05;
      fbox(0, 0, 0, 0.035, W + 0.05, H + 0.05, "alu_black");
      fbox(0.015, 0, 0, 0.02, W, H, "wall_white_pure");
      // Repisa inferior porta-marcadores
      fbox(0.05, 0, -H / 2 - 0.015, 0.065, W * 0.55, 0.02, "alu_silver");
    } else if (k === "projection_screen") {
      // Pantalla motorizada de proyección de gran formato con carcasa superior, borde negro y lienzo mate
      const W = item.w || 3.20, H = item.h || 1.65;
      fbox(0.04, 0, H / 2 + 0.05, 0.11, W + 0.12, 0.09, "alu_black");
      fbox(0.02, 0, 0, 0.025, W + 0.08, H + 0.08, "alu_black");
      fbox(0.03, 0, 0, 0.016, W, H, "wall_white_pure");
      fbox(0.035, 0, -H / 2 - 0.045, 0.04, W + 0.06, 0.025, "alu_silver");
    } else if (k === "projector") {
      // Proyector de techo con soporte vertical, cuerpo blanco, rejilla y lente cromado
      fcyl(0, 0, 0.16, 0.018, 0.28, "alu_black", 10);
      fbox(0, 0, 0, 0.28, 0.34, 0.10, "wall_white_pure");
      fbox(-0.142, 0.07, 0, 0.02, 0.12, 0.05, "alu_black");
      fbox(-0.155, -0.07, 0, 0.04, 0.06, 0.06, "chrome");
      fbox(-0.176, -0.07, 0, 0.012, 0.045, 0.045, "monitor_glow");
    } else if (k === "wood_slats") {
      const W = item.w || 3.0, H = item.h || 3.0, n = Math.max(6, Math.floor(W / 0.09));
      fbox(0.004, 0, 0, 0.008, W, H, "alu_black");
      for (let i = 0; i < n; i++) fbox(0.020, -W / 2 + (i + 0.5) * (W / n), 0, 0.032, 0.042, H, "wood_oak");
    } else if (k === "accent_wall") {
      fbox(0.01, 0, 0, 0.02, item.w || 4, item.h || 3, item.mat || "blue_aviation");
    } else if (k === "blue_stripe") {
      fbox(0.01, 0, 0, 0.015, item.w || 4, 0.18, "blue_aviation");
    } else if (k === "tarima") {
      const W = item.w || 3.8, D = item.d || 1.15, H = item.h || 0.20;
      fbox(0, 0, H / 2 - 0.01, W, D, H - 0.02, "blue_aviation");
      fbox(0, 0, H - 0.01, W + 0.02, D + 0.02, 0.024, "terrazzo");
    } else if (k === "copier") {
      // Copiadora multifunción: gavetas de papel, bandeja de salida, escáner ADF y panel táctil inclinado
      fbox(0, 0, 0.44, 0.58, 0.62, 0.86, "wall_white_pure");
      for (const tz of [0.18, 0.36, 0.54]) fbox(-0.292, 0, tz, 0.012, 0.52, 0.13, "partition_gray");
      fbox(0, 0, 0.91, 0.56, 0.60, 0.08, "fabric_charcoal");
      fbox(-0.04, 0, 1.00, 0.44, 0.52, 0.07, "wall_white_pure");
      fbox(-0.26, 0.16, 0.98, 0.12, 0.18, 0.02, "monitor_glow", 0, 0.45);
    } else if (k === "printer_cabinet") {
      fbox(0, 0, 0.40, 0.52, 0.72, 0.80, "wall_white_pure");
      fbox(-0.262, -0.17, 0.40, 0.012, 0.32, 0.74, "partition_gray");
      fbox(-0.262, 0.17, 0.40, 0.012, 0.32, 0.74, "partition_gray");
      fbox(0, 0, 0.82, 0.54, 0.74, 0.032, "wood_oak");
      fbox(0, 0, 0.98, 0.44, 0.52, 0.28, "fabric_charcoal");
      fbox(-0.225, 0, 0.96, 0.02, 0.36, 0.10, "alu_silver");
    } else if (k === "filing_cabinet") {
      // Archivador metálico vertical de 4 gavetas con tiradores cromados y portaetiquetas
      fbox(0, 0, 0.66, 0.52, 0.46, 1.32, "partition_gray");
      fbox(0, 0, 1.33, 0.54, 0.48, 0.025, "wood_oak");
      for (const gz of [0.20, 0.50, 0.80, 1.10]) {
        fbox(0.262, 0, gz, 0.014, 0.40, 0.26, "wall_white_pure");
        fbox(0.272, 0, gz + 0.05, 0.014, 0.14, 0.016, "chrome");
        fbox(0.270, 0, gz - 0.03, 0.008, 0.08, 0.035, "alu_black");
      }
    } else if (k === "water_cooler") {
      fbox(0, 0, 0.48, 0.34, 0.34, 0.96, "wall_white_pure");
      fbox(0.172, 0, 0.74, 0.02, 0.28, 0.24, "alu_black");
      fbox(0.175, -0.05, 0.74, 0.03, 0.025, 0.04, "binder_blue");
      fbox(0.175, 0.05, 0.74, 0.03, 0.025, 0.04, "red_accent");
      fcyl(0, 0, 1.16, 0.125, 0.38, "glass_aero", 16, 0.105);
    } else if (k === "bookshelf") {
      const W = item.w || 1.40;
      const bMats = ["binder_blue", "binder_red", "binder_gray", "stone_beige"];
      for (const sz of [-0.25, 0.22]) {
        fbox(0.13, 0, sz, 0.26, W, 0.032, "wood_oak");
        for (const by of [-W * 0.35, W * 0.35]) fbox(0.05, by, sz - 0.06, 0.10, 0.025, 0.09, "alu_black");
        for (let b = 0; b < 7; b++) {
          const bh = 0.25 + (b % 3) * 0.035;
          fbox(0.12, -W / 2 + 0.14 + b * 0.075, sz + 0.016 + bh / 2, 0.20, 0.056, bh, bMats[b % 4]);
          fbox(0.222, -W / 2 + 0.14 + b * 0.075, sz + 0.05 + bh * 0.6, 0.005, 0.035, 0.06, "wall_white_pure");
        }
      }
    } else if (k === "planter") {
      const sc = item.size || 1.1;
      // Maceta troncocónica de concreto + tierra + varios tallos y follaje en dos tonos
      fcyl(0, 0, 0.22 * sc, 0.16 * sc, 0.44 * sc, "concrete_pot", 16, 0.22 * sc);
      fcyl(0, 0, 0.43 * sc, 0.22 * sc, 0.03 * sc, "concrete_pot", 16, 0.23 * sc);
      fcyl(0, 0, 0.425 * sc, 0.19 * sc, 0.02 * sc, "soil_dark", 14);
      for (const [tx, ty] of [[0, 0], [-0.04, 0.03], [0.04, -0.03]]) {
        fcyl(tx * sc, ty * sc, 0.57 * sc, 0.022 * sc, 0.34 * sc, "wood_walnut", 8, 0.015 * sc);
      }
      for (let ad = 0; ad < 360; ad += 36) {
        const ar = (ad * Math.PI) / 180;
        const [px, py, pz] = lp(0.17 * sc * Math.cos(ar), 0.17 * sc * Math.sin(ar), 0.72 * sc);
        addBox(grpFurn, px, py, pz, 0.38 * sc, 0.085 * sc, 0.016 * sc, ad % 72 === 0 ? MATS.leaf_bright : MATS.plant_green, rz + ar, -0.45);
        const [px2, py2, pz2] = lp(0.10 * sc * Math.cos(ar + 0.3), 0.10 * sc * Math.sin(ar + 0.3), 0.80 * sc);
        addBox(grpFurn, px2, py2, pz2, 0.26 * sc, 0.07 * sc, 0.015 * sc, MATS.leaf_bright, rz + ar + 0.3, -0.25);
      }
    } else if (k === "artwork") {
      fbox(0.02, 0, 0, 0.03, 1.10, 0.82, "alu_black");
      const [px, py, pz] = lp(0.04, 0, 0);
      addPlane(grpFurn, px, py, pz, 0.96, 0.68, MATS.artwork_aero, rz + Math.PI / 2);
    } else if (k === "flag_indoor") {
      fcyl(0, 0, 1.16, 0.016, 2.32, "gold", 12);
      fcyl(0, 0, 2.35, 0.028, 0.06, "gold", 12, 0.005);
      fcyl(0, 0, 0.03, 0.16, 0.06, "gold", 16, 0.11);
      const [px, py, pz] = lp(0, 0.025, 1.85);
      addPlane(grpFurn, px, py, pz, 0.72, 0.48, item.flag === "venezuela" ? MATS.flag_venezuela : MATS.flag_inac, rz + Math.PI);
    } else if (k === "logo_wall") {
      const lk = { IUAC: "logo_iuac", INAC: "logo_inac", IUAC_INAC: "logo_iuac_inac" }[item.logo || "IUAC_INAC"];
      const wl = item.w || (lk === "logo_iuac_inac" ? 1.90 : 1.15);
      const hl = item.h || 0.78;
      const [px, py, pz] = lp(0.02, 0, 0);
      addPlane(grpFurn, px, py, pz, wl, hl, MATS[lk], rz + Math.PI / 2);
    } else if (k === "sign_3d") {
      const sw = item.text === "IUAC" ? 1.1 : 1.5;
      fbox(0, 0, 0, 0.020, sw + 0.04, 0.34, "alu_black");
      const matS = makeTextSprite(item.text);
      const [px, py, pz] = lp(0.015, 0, 0);
      addPlane(grpFurn, px, py, pz, sw, 0.30, matS, rz + Math.PI / 2);
    } else if (k === "round_column") {
      const rc = item.r || 0.16, hc = item.h || 3.05;
      fcyl(0, 0, hc / 2, rc, hc, "wall_stony", 22);
      fcyl(0, 0, 0.04, rc + 0.01, 0.08, "alu_black", 22);
    } else if (k === "square_column") {
      const w = item.w || 0.45, d = item.d || 0.45, hc = item.h || 3.05;
      fbox(0, 0, hc / 2, d, w, hc, "wall_stony");
      fbox(0, 0, 0.04, d + 0.02, w + 0.02, 0.08, "alu_black");
    } else if (k === "kitchen_galley") {
      const L = item.length || 2.25;
      // Mueble bajo inoxidable con puertas + tiradores + fregadero empotrado + tope vitrocerámico 4 hornillas + cafetera + campana
      fbox(0, 0, 0.43, 0.58, L, 0.84, "stainless");
      fbox(0, 0, 0.87, 0.62, L + 0.02, 0.04, "stone_beige");
      fbox(0, 0, 0.035, 0.54, L - 0.04, 0.07, "alu_black");
      // Tope cocina vitrocerámica + 4 quemadores
      fbox(0, -0.55, 0.90, 0.42, 0.54, 0.025, "alu_black");
      for (const qx of [-0.09, 0.09]) for (const qy of [-0.68, -0.42]) fcyl(qx, qy, 0.916, 0.065, 0.008, "fabric_charcoal", 12);
      // Fregadero inoxidable + grifería cuello de cisne
      fbox(0, 0.52, 0.892, 0.44, 0.58, 0.02, "stainless");
      fbox(0, 0.52, 0.896, 0.36, 0.50, 0.015, "alu_black");
      fcyl(-0.20, 0.52, 1.00, 0.016, 0.20, "chrome", 10);
      fbox(-0.12, 0.52, 1.10, 0.16, 0.025, 0.025, "chrome");
      // Campana extractora + repisa + cafetera
      fbox(-0.04, -0.55, 2.15, 0.56, 0.78, 0.36, "stainless");
      fbox(-0.14, 0.50, 1.55, 0.28, 0.95, 0.03, "stainless");
      fbox(-0.10, 0.08, 1.04, 0.26, 0.24, 0.30, "alu_black");
      fbox(-0.05, 0.08, 1.12, 0.24, 0.18, 0.04, "chrome");
    } else if (k === "kitchen_back") {
      const L = item.length || 1.05;
      fbox(0, 0, 0.43, 0.55, L, 0.84, "stainless");
      fbox(0, 0, 0.87, 0.58, L + 0.02, 0.04, "stone_beige");
      fbox(0, 0.15, 1.04, 0.36, 0.52, 0.30, "alu_black");
      fbox(-0.185, 0.06, 1.04, 0.015, 0.30, 0.22, "glass_storefront");
      fbox(-0.12, 0, 1.55, 0.26, L, 0.03, "stainless");
    } else if (k === "bar_ledge") {
      fbox(0, 0, 0, 0.34, item.length || 1.90, 0.048, "stone_beige");
    } else if (k === "bar_stool") {
      // Asiento acolchado/roble redondeado + columna cromada + reposapiés circular + base pesada
      fcyl(0, 0, 0.73, 0.185, 0.05, "wood_oak", 18);
      fcyl(0, 0, 0.76, 0.175, 0.03, "fabric_leather", 18);
      fcyl(0, 0, 0.37, 0.024, 0.70, "chrome", 12);
      fcyl(0, 0, 0.26, 0.15, 0.022, "chrome", 16);
      fcyl(0, 0, 0.26, 0.125, 0.026, "alu_black", 16);
      fcyl(0, 0, 0.02, 0.20, 0.032, "chrome", 18, 0.16);
    } else if (k === "bath_vanity") {
      const L = item.length || 2.40, n = item.basins || 3;
      // Mueble bajo + encimera de cuarzo + espejo con iluminación perimetral + lavabos cerámicos ovalados con grifería cromada
      fbox(-0.02, 0, 0.38, 0.44, L - 0.04, 0.76, "wood_walnut");
      fbox(0, 0, 0.795, 0.52, L, 0.05, "stone_beige");
      fbox(-0.23, 0, 1.48, 0.02, L - 0.14, 1.00, "alu_black");
      fbox(-0.222, 0, 1.48, 0.015, L - 0.18, 0.94, "mirror_glass");
      fbox(-0.235, 0, 1.48, 0.01, L - 0.12, 1.02, "led_warm");
      for (let i = 0; i < n; i++) {
        const by = -L / 2 + (i + 0.5) * (L / n);
        fellip(0.03, by, 0.84, 0.16, 0.21, 0.048, "ceramic_white", 0, 14);
        fcyl(0.03, by, 0.885, 0.13, 0.012, "alu_black", 14);
        fcyl(-0.15, by, 0.90, 0.016, 0.16, "chrome", 10);
        fbox(-0.09, by, 0.98, 0.12, 0.024, 0.024, "chrome");
      }
    } else if (k === "wc_stall") {
      fbox(0, -0.52, 0.95, 1.22, 0.038, 1.86, "partition_gray");
      fbox(0, 0.52, 0.95, 1.22, 0.038, 1.86, "partition_gray");
      fbox(0.58, 0, 0.95, 0.038, 0.96, 1.78, "wood_oak");
      fbox(0.56, 0.40, 0.95, 0.055, 0.06, 0.08, "chrome");
      // Inodoro cerámico detallado mirando al Este (+X)
      fbox(-0.44, 0, 0.62, 0.19, 0.38, 0.40, "ceramic_white");
      fbox(-0.44, 0, 0.83, 0.21, 0.40, 0.035, "ceramic_white");
      fcyl(-0.44, 0, 0.855, 0.024, 0.015, "chrome", 10);
      fcyl(-0.23, 0, 0.19, 0.13, 0.36, "ceramic_white", 14, 0.16);
      fellip(-0.17, 0, 0.36, 0.21, 0.17, 0.075, "ceramic_white", 0, 14);
      fellip(-0.17, 0, 0.425, 0.20, 0.165, 0.022, "wall_white_pure", 0, 14);
      // Portapapel higiénico cromado
      fcyl(-0.14, 0.47, 0.68, 0.055, 0.11, "wall_white_pure", 10);
    } else if (k === "urinal") {
      fbox(0.14, -0.28, 1.05, 0.34, 0.03, 0.85, "partition_gray");
      fellip(0.08, 0, 0.82, 0.13, 0.16, 0.26, "ceramic_white", 0, 14);
      fbox(0.02, 0, 0.85, 0.08, 0.32, 0.48, "ceramic_white");
      fcyl(0.04, 0, 1.16, 0.022, 0.14, "chrome", 10);
    } else if (k === "toilet_unit") {
      // Inodoro cerámico realista con tanque, tapa, botón cromado, pedestal y taza ovalada
      fbox(0.10, 0, 0.62, 0.19, 0.38, 0.40, "ceramic_white");
      fbox(0.10, 0, 0.83, 0.21, 0.40, 0.035, "ceramic_white");
      fcyl(0.10, 0, 0.855, 0.024, 0.015, "chrome", 10);
      fcyl(0.28, 0, 0.19, 0.13, 0.36, "ceramic_white", 14, 0.16);
      fellip(0.32, 0, 0.36, 0.21, 0.17, 0.075, "ceramic_white", 0, 14);
      fellip(0.32, 0, 0.425, 0.20, 0.165, 0.022, "wall_white_pure", 0, 14);
    } else if (k === "shower_set") {
      fbox(0, -0.68, 0.06, 1.05, 0.08, 0.12, "tile_bath");
      fbox(-0.32, -0.68, 1.05, 0.42, 0.02, 1.95, "glass_clear");
      fcyl(-0.18, 0, 1.48, 0.014, 0.96, "chrome", 10);
      fbox(-0.08, 0, 1.96, 0.22, 0.025, 0.025, "chrome");
      fcyl(0.02, 0, 1.92, 0.10, 0.025, "chrome", 14);
      fcyl(-0.18, 0, 1.08, 0.055, 0.03, "chrome", 10);
    } else if (k === "bench_simple") {
      const BW = item.w || 0.4, BD = item.d || 1.0;
      fbox(0, 0, 0.44, BW, BD, 0.045, "wood_oak");
      fbox(0, 0, 0.40, BW - 0.04, BD - 0.06, 0.03, "alu_black");
      for (const bx of [-BW / 2 + 0.06, BW / 2 - 0.06]) for (const by of [-BD / 2 + 0.08, BD / 2 - 0.08]) {
        fbox(bx, by, 0.21, 0.04, 0.04, 0.42, "alu_black");
      }
    } else if (k === "utility_sink") {
      fbox(0, 0, 0.33, 0.50, 0.60, 0.64, "wall_white_pure");
      fbox(0, 0, 0.67, 0.54, 0.64, 0.06, "ceramic_white");
      fcyl(-0.20, 0, 0.80, 0.015, 0.18, "chrome", 10);
      fbox(-0.12, 0, 0.88, 0.16, 0.024, 0.024, "chrome");
    } else if (k === "metal_rack") {
      for (const sz of [0.30, 0.90, 1.50]) {
        fbox(0, 0, sz, 0.40, 0.95, 0.032, "alu_silver");
        fbox(0, -0.22, sz + 0.14, 0.32, 0.34, 0.24, "binder_blue");
      }
      for (const lx of [-0.18, 0.18]) for (const ly of [-0.45, 0.45]) fbox(lx, ly, 0.85, 0.03, 0.03, 1.70, "alu_silver");
    } else if (k === "trash_bin") {
      fbox(0, -0.18, 0.29, 0.28, 0.28, 0.56, "stone_beige");
      fbox(0, -0.18, 0.585, 0.30, 0.30, 0.035, "binder_blue");
      fbox(0, 0.18, 0.29, 0.28, 0.28, 0.56, "microcement");
      fbox(0, 0.18, 0.585, 0.30, 0.30, 0.035, "fabric_charcoal");
    } else if (k === "workbench") {
      // Banco de trabajo pesado para aula taller: estructura metálica, tablero roble, cajonera roja, prensa y herramientas
      const L = item.length || 2.40, D = item.depth || 0.90;
      fbox(0, 0, 0.87, D, L, 0.055, "wood_oak");
      fbox(0, 0, 0.855, D + 0.012, L + 0.012, 0.022, "alu_black");
      // Repisa inferior metálica
      fbox(0, 0, 0.18, D - 0.14, L - 0.14, 0.028, "alu_silver");
      // Patas de acero pesado
      const legYs = L > 1.8 ? [-L / 2 + 0.06, 0, L / 2 - 0.06] : [-L / 2 + 0.06, L / 2 - 0.06];
      for (const lx of [-D / 2 + 0.06, D / 2 - 0.06]) {
        for (const ly of legYs) fbox(lx, ly, 0.42, 0.055, 0.055, 0.84, "alu_black");
      }
      // Cajonera roja integrada bajo un extremo
      fbox(0, L / 2 - 0.38, 0.58, D - 0.14, 0.56, 0.48, "red_accent");
      for (const dz of [0.42, 0.57, 0.72]) {
        fbox(D / 2 - 0.06, L / 2 - 0.38, dz, 0.02, 0.34, 0.022, "chrome");
        fbox(-D / 2 + 0.06, L / 2 - 0.38, dz, 0.02, 0.34, 0.022, "chrome");
      }
      // Prensa de banco (tornillo de banco) en esquina frontal
      fbox(D / 2 - 0.06, -L / 2 + 0.25, 0.94, 0.18, 0.14, 0.09, "alu_black");
      fcyl(D / 2 + 0.04, -L / 2 + 0.25, 0.95, 0.012, 0.18, "chrome", 8);
      // Caja de herramientas roja y bandejas/herramientas sobre la mesa
      fbox(-0.14, L / 2 - 0.42, 0.98, 0.24, 0.44, 0.16, "red_accent");
      fbox(-0.14, L / 2 - 0.42, 1.075, 0.04, 0.18, 0.025, "chrome");
      fbox(-0.10, -0.35, 0.918, 0.28, 0.40, 0.04, "binder_blue");
      fbox(0.14, 0.15, 0.922, 0.22, 0.30, 0.048, "curb_yellow");
      fbox(0.10, -0.08, 0.905, 0.035, 0.24, 0.014, "chrome");
      fbox(0.16, -0.10, 0.905, 0.03, 0.20, 0.014, "chrome");
    } else if (k === "tool_board") {
      // Estación de herramientas: armario modular rojo + tablero perforado con herramientas colgadas
      const W = item.w || 2.40;
      fbox(0.24, 0, 0.46, 0.46, W, 0.86, "red_accent");
      fbox(0.24, 0, 0.025, 0.42, W - 0.04, 0.05, "alu_black");
      fbox(0.24, 0, 0.905, 0.48, W + 0.02, 0.035, "alu_black");
      for (const dy of [-W * 0.26, W * 0.26]) {
        for (const dz of [0.22, 0.40, 0.58, 0.76]) {
          fbox(0.475, dy, dz, 0.02, W * 0.42, 0.022, "chrome");
        }
      }
      // Tablero perforado superior
      fbox(0.03, 0, 1.50, 0.04, W, 1.04, "alu_black");
      fbox(0.048, 0, 1.50, 0.02, W - 0.08, 0.96, "binder_gray");
      // Llaves fijas graduadas (izquierda)
      for (let i = 0; i < 6; i++) {
        const wy = -W * 0.38 + i * 0.08;
        const wh = 0.28 - i * 0.024;
        fbox(0.068, wy, 1.72, 0.014, 0.024, wh, "chrome");
      }
      // Destornilladores (centro-izquierda)
      for (let i = 0; i < 5; i++) {
        const sy = -W * 0.12 + i * 0.07;
        fbox(0.068, sy, 1.76, 0.024, 0.026, 0.10, i % 2 === 0 ? "red_accent" : "curb_yellow");
        fbox(0.068, sy, 1.63, 0.010, 0.010, 0.16, "chrome");
      }
      // Martillo y escuadra/serrucho (centro-derecha)
      fbox(0.068, W * 0.12, 1.66, 0.022, 0.028, 0.30, "wood_oak");
      fbox(0.068, W * 0.12, 1.81, 0.030, 0.14, 0.042, "alu_black");
      fbox(0.068, W * 0.28, 1.66, 0.012, 0.09, 0.34, "alu_silver");
      fbox(0.068, W * 0.28, 1.82, 0.024, 0.11, 0.06, "binder_blue");
      // Alicates (derecha)
      for (let i = 0; i < 3; i++) {
        const py = W * 0.37 + i * 0.065;
        fbox(0.068, py, 1.68, 0.016, 0.028, 0.18, "red_accent");
        fbox(0.068, py, 1.79, 0.014, 0.020, 0.07, "alu_silver");
      }
    } else if (k === "workshop_stool") {
      // Taburete alto de taller
      fcyl(0, 0, 0.62, 0.17, 0.055, "fabric_charcoal", 16);
      fcyl(0, 0, 0.59, 0.172, 0.018, "red_accent", 16);
      fcyl(0, 0, 0.32, 0.024, 0.54, "chrome", 12);
      fcyl(0, 0, 0.22, 0.16, 0.016, "alu_black", 16);
      for (let i = 0; i < 4; i++) {
        const ang = (i * Math.PI) / 2 + Math.PI / 4;
        fbox(0.11 * Math.cos(ang), 0.11 * Math.sin(ang), 0.03, 0.22, 0.028, 0.028, "alu_black");
      }
    }
  }
  for (const item of SPEC.furniture) buildFurnItem(item);

  // Etiquetas flotantes HTML proyectadas desde 3D
  const labelsLayer = document.getElementById("labels-layer");
  const zoneLabels = [];
  const zonesListEl = document.getElementById("zones-list");
  let activeZoneBtn = null;

  // Animación suave de cámara
  let tween = null;
  function flyTo(pos3, tgt3, durMs = 950) {
    tween = {
      startPos: camera.position.clone(),
      startTgt: controls.target.clone(),
      endPos: pos3.clone(),
      endTgt: tgt3.clone(),
      t0: performance.now(),
      dur: durMs,
    };
  }

  function selectZone(z, btnEl) {
    if (walkMode) setWalkMode(false);
    document.querySelectorAll(".btn-grid button").forEach(b => b.classList.remove("active"));
    if (activeZoneBtn) activeZoneBtn.classList.remove("active");
    if (btnEl) { btnEl.classList.add("active"); activeZoneBtn = btnEl; }
    document.getElementById("tog-ceil").checked = true;
    grpCeil.visible = true;
    document.getElementById("info-title").textContent = z.name + (z.unavailable ? " (No disponible)" : "");
    document.getElementById("info-meta").textContent = `${z.dims} • ${z.area_m2.toFixed(2)} m² • ${z.category}` + (z.unavailable ? " • Fuera de alcance" : "");
    document.getElementById("info-desc").textContent = z.desc;
    flyTo(toT(z.cam_pos[0], z.cam_pos[1], z.cam_pos[2]), toT(z.cam_target[0], z.cam_target[1], z.cam_target[2]), 1000);
  }

  for (const z of SPEC.zones) {
    const b = document.createElement("button");
    b.className = "zone-btn" + (z.unavailable ? " unavailable" : "");
    b.innerHTML = `<div><div class="zone-name">${z.name}</div><div class="zone-sub">${z.dims} • ${z.category}</div></div><span class="zone-area">${z.unavailable ? "No disp." : z.area_m2.toFixed(1) + " m²"}</span>`;
    b.onclick = () => selectZone(z, b);
    zonesListEl.appendChild(b);

    const lbl = document.createElement("div");
    lbl.className = "label-3d" + (z.unavailable ? " unavailable" : "");
    lbl.textContent = z.unavailable ? `${z.name} • No disp.` : z.name;
    labelsLayer.appendChild(lbl);
    zoneLabels.push({ el: lbl, pos: toT(z.center[0], z.center[1], z.floor_z + (z.unavailable ? 3.25 : 2.85)) });
  }

  // Presets de cámara
  function setPreset(btnId, pos, tgt, showCeil) {
    if (walkMode) setWalkMode(false);
    document.querySelectorAll(".btn-grid button").forEach(b => b.classList.remove("active"));
    document.getElementById(btnId).classList.add("active");
    if (activeZoneBtn) { activeZoneBtn.classList.remove("active"); activeZoneBtn = null; }
    document.getElementById("info-title").textContent = "Planta Baja Completa (RAO)";
    document.getElementById("info-meta").textContent = "__SUMMARY_META__";
    document.getElementById("info-desc").textContent = "Modelo 3D arquitectónico construido directamente sobre las coordenadas del Levantamiento Arquitectónico Oficial (RAO) y los renders/mockups de renovación del IUAC Núcleo Oriente. Selecciona cualquier recinto en el panel izquierdo para volar a su interior.";
    document.getElementById("tog-ceil").checked = showCeil;
    grpCeil.visible = showCeil;
    flyTo(pos, tgt, 950);
  }

  document.getElementById("btn-iso").onclick = () => setPreset("btn-iso", new THREE.Vector3(-18.5, 34.0, 23.0), new THREE.Vector3(12.5, 0.8, -18.0), false);
  document.getElementById("btn-top").onclick = () => setPreset("btn-top", new THREE.Vector3(13.2, 53.5, -18.0), new THREE.Vector3(13.2, 0, -18.2), false);
  document.getElementById("btn-facade").onclick = () => setPreset("btn-facade", new THREE.Vector3(4.5, 2.9, 18.0), new THREE.Vector3(7.2, 1.9, -0.5), true);

  // Modo Caminar (WASD)
  let walkMode = false;
  let yaw = 0, pitch = 0, isDragging = false, lastMX = 0, lastMY = 0;
  const keys = {};

  function setWalkMode(on) {
    walkMode = on;
    controls.enabled = !on;
    document.getElementById("btn-walk").classList.toggle("active", on);
    document.getElementById("walk-banner").style.display = on ? "block" : "none";
    if (on) {
      tween = null;
      if (camera.position.y > 4.5 || camera.position.z > 8) {
        camera.position.set(6.0, 1.65, 2.5);
        yaw = 0; pitch = 0;
      }
      const dir = new THREE.Vector3();
      camera.getWorldDirection(dir);
      yaw = Math.atan2(-dir.x, -dir.z);
      pitch = Math.asin(Math.max(-0.85, Math.min(0.85, dir.y)));
    }
  }
  document.getElementById("btn-walk").onclick = () => setWalkMode(!walkMode);

  window.addEventListener("keydown", e => { keys[e.code] = true; });
  window.addEventListener("keyup", e => { keys[e.code] = false; });

  renderer.domElement.addEventListener("pointerdown", e => {
    if (walkMode) { isDragging = true; lastMX = e.clientX; lastMY = e.clientY; }
  });
  window.addEventListener("pointerup", () => { isDragging = false; });
  window.addEventListener("pointermove", e => {
    if (!walkMode || !isDragging) return;
    yaw -= (e.clientX - lastMX) * 0.004;
    pitch = Math.max(-1.2, Math.min(1.2, pitch - (e.clientY - lastMY) * 0.004));
    lastMX = e.clientX; lastMY = e.clientY;
  });

  // Toggles de capas
  document.getElementById("tog-ceil").onchange = e => { grpCeil.visible = e.target.checked; };
  document.getElementById("tog-ext").onchange = e => { grpExt.visible = e.target.checked; };
  document.getElementById("tog-furn").onchange = e => { grpFurn.visible = e.target.checked; };
  document.getElementById("tog-labels").onchange = e => { labelsLayer.style.display = e.target.checked ? "block" : "none"; };

  // Sidebar collapse
  const sb = document.getElementById("sidebar");
  const tg = document.getElementById("toggle-sidebar");
  tg.onclick = () => {
    sb.classList.toggle("collapsed");
    tg.classList.toggle("collapsed");
  };

  // Click en pisos para identificar zona
  const raycaster = new THREE.Raycaster();
  const mouse = new THREE.Vector2();
  let downPos = { x: 0, y: 0 };
  renderer.domElement.addEventListener("pointerdown", e => { downPos = { x: e.clientX, y: e.clientY }; });
  renderer.domElement.addEventListener("pointerup", e => {
    if (walkMode || Math.hypot(e.clientX - downPos.x, e.clientY - downPos.y) > 5) return;
    mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
    mouse.y = -(e.clientY / window.innerHeight) * 2 + 1;
    raycaster.setFromCamera(mouse, camera);
    const hits = raycaster.intersectObjects(floorPickMeshes);
    if (hits.length > 0) {
      const p = hits[0].point;
      const ax = p.x, ay = -p.z;
      const found = SPEC.zones.find(z => ax >= z.bounds[0] && ax <= z.bounds[2] && ay >= z.bounds[1] && ay <= z.bounds[3]);
      if (found) {
        document.getElementById("info-title").textContent = found.name;
        document.getElementById("info-meta").textContent = `${found.dims} • ${found.area_m2.toFixed(2)} m² • ${found.category}`;
        document.getElementById("info-desc").textContent = found.desc;
      }
    }
  });

  window.addEventListener("resize", () => {
    camera.aspect = window.innerWidth / window.innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(window.innerWidth, window.innerHeight);
  });

  // Bucle principal
  let prevT = performance.now();
  function animate(now) {
    requestAnimationFrame(animate);
    const dt = Math.min(0.05, (now - prevT) / 1000);
    prevT = now;

    if (tween) {
      const u = Math.min(1, (now - tween.t0) / tween.dur);
      const ease = 1 - Math.pow(1 - u, 3);
      camera.position.lerpVectors(tween.startPos, tween.endPos, ease);
      controls.target.lerpVectors(tween.startTgt, tween.endTgt, ease);
      if (u >= 1) tween = null;
    }

    if (walkMode) {
      const euler = new THREE.Euler(pitch, yaw, 0, "YXZ");
      camera.quaternion.setFromEuler(euler);
      const spd = (keys["ShiftLeft"] || keys["ShiftRight"]) ? 7.5 : 4.2;
      const fwd = new THREE.Vector3(-Math.sin(yaw), 0, -Math.cos(yaw));
      const right = new THREE.Vector3(Math.cos(yaw), 0, -Math.sin(yaw));
      if (keys["KeyW"] || keys["ArrowUp"]) camera.position.addScaledVector(fwd, spd * dt);
      if (keys["KeyS"] || keys["ArrowDown"]) camera.position.addScaledVector(fwd, -spd * dt);
      if (keys["KeyD"] || keys["ArrowRight"]) camera.position.addScaledVector(right, spd * dt);
      if (keys["KeyA"] || keys["ArrowLeft"]) camera.position.addScaledVector(right, -spd * dt);
      // Ajustar altura de ojos según ala sur elevada
      const ax = camera.position.x, ay = -camera.position.z;
      const onRaised = ax >= 8.0 && ay <= 13.5 && !(ax >= 19.25 && ax <= 25.75 && ay >= 10.0);
      camera.position.y = (onRaised ? 0.24 : 0.0) + 1.62;
    } else {
      controls.update();
    }

    // Proyectar etiquetas 3D solo en vistas aéreas y evitar colisión con sidebar
    const showAerialLabels = (labelsLayer.style.display !== "none") && !walkMode && (camera.position.y > 7.5);
    const minLabelX = sb.classList.contains("collapsed") ? 40 : 352;
    if (!showAerialLabels) {
      for (const zl of zoneLabels) zl.el.style.display = "none";
    } else {
      const v = new THREE.Vector3();
      for (const zl of zoneLabels) {
        v.copy(zl.pos).project(camera);
        const sx = (v.x * 0.5 + 0.5) * window.innerWidth;
        const sy = (-v.y * 0.5 + 0.5) * window.innerHeight;
        if (v.z > 1 || v.z < -1 || sx < minLabelX || sx > window.innerWidth - 20 || sy < 40 || sy > window.innerHeight - 20) {
          zl.el.style.display = "none";
        } else {
          zl.el.style.display = "block";
          zl.el.style.left = sx + "px";
          zl.el.style.top = sy + "px";
        }
      }
    }

    renderer.render(scene, camera);
  }
  requestAnimationFrame(animate);
})();
</script>
</body>
</html>
"""


def main():
    payload = build_viewer_payload()
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    spec_json = json.dumps(payload, ensure_ascii=False)
    total_area = sum(float(z.get("area_m2") or 0.0) for z in payload["zones"])
    summary_meta = f"{len(payload['zones'])} Zonas • {total_area:.2f} m² • Escala 1:1"
    html = (
        HTML_TEMPLATE
        .replace("__RAO_SPEC_JSON__", spec_json)
        .replace("__TOTAL_AREA__", f"{total_area:.2f}")
        .replace("__SUMMARY_META__", summary_meta)
    )
    OUT_HTML.write_text(html, encoding="utf-8")
    print(f"Visor 3D interactivo generado: {OUT_HTML} ({OUT_HTML.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
