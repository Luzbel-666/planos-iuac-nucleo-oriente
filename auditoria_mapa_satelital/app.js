(() => {
  "use strict";

  const DATA = window.IUAC_AUDIT_DATA;
  if (!DATA) {
    document.getElementById("meta-subtitle").textContent = "ERROR: No se cargó data/audit_data.js";
    return;
  }

  const META = DATA.meta;
  const MODULES = DATA.modules;
  const ZONES = DATA.zones;
  const MACROS = DATA.macros;
  const COLLISIONS = DATA.collisions;
  const ANOMALIES = DATA.anomalies;
  const BLENDS = DATA.blends;
  const SCRIPTS = DATA.scripts;

  const zoneById = new Map(ZONES.map(z => [z.id, z]));
  const macroById = new Map(MACROS.map(m => [m.id, m]));
  const colById = new Map(COLLISIONS.map(c => [c.id, c]));
  const anomById = new Map(ANOMALIES.map(a => [a.id, a]));
  const blendByPath = new Map(BLENDS.map(b => [b.path, b]));
  const scriptByPath = new Map(SCRIPTS.map(s => [s.path, s]));

  // Pre-indexar colisiones por zona
  const colsByZone = new Map();
  for (const c of COLLISIONS) {
    if (!colsByZone.has(c.a_id)) colsByZone.set(c.a_id, []);
    if (!colsByZone.has(c.b_id)) colsByZone.set(c.b_id, []);
    colsByZone.get(c.a_id).push(c);
    colsByZone.get(c.b_id).push(c);
  }

  // Estado UI
  const state = {
    mode: "subzones", // 'subzones' | 'macros'
    zFilter: "all",
    opacity: 0.42,
    showCol3d: true,
    showZf: true,
    showOv2d: false,
    showVeg: true,
    showBg: false,
    showRef: false,
    showLegacy: false,
    showAnom: true,
    zoneSearch: "",
    colTab: "colision_3d",
    colCrossOnly: false,
    colNoVeg: true,
    colSort: "severity",
    colSearch: "",
    fileTab: "blends",
    fileSearch: "",
    activeFileFilter: null, // { type: 'blend'|'script', key, label, zoneIds: Set }
    hiddenZones: new Set(),
    hiddenMacros: new Set(),
    collapsedMods: new Set(["REF", "OCULTOS", "09R"]),
    selectedZoneId: null,
    selectedColId: null,
    selectedAnomId: null,
  };

  // =========================================================================
  // UTILIDADES GEODÉSICAS & SEGURIDAD
  // =========================================================================
  const RAD = Math.PI / 180;
  const DEG = 180 / Math.PI;
  const IT = META.inta_transform;
  const IT_COS = Math.cos(IT.rot_z_deg * RAD);
  const IT_SIN = Math.sin(IT.rot_z_deg * RAD);

  function latlonToSvbc(lat, lon) {
    const y = (lat - META.origin_lat) * RAD * META.r_m;
    const x = (lon - META.origin_lon) * RAD * META.r_n * META.cos_phi0;
    return [x, y];
  }

  function svbcToLocalEdif(sx, sy) {
    const dx = sx - IT.loc_x;
    const dy = sy - IT.loc_y;
    return [dx * IT_COS + dy * IT_SIN, -dx * IT_SIN + dy * IT_COS];
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtArea(a) {
    if (a >= 1000000) return (a / 1000000).toFixed(2) + " km²";
    if (a >= 10000) return (a / 1000).toFixed(1) + "k m²";
    return Number(a).toFixed(a < 10 ? 2 : 1) + " m²";
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 2200);
  }

  function copyText(txt) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(() => showToast("Copiado: " + txt)).catch(() => fallbackCopy(txt));
    } else {
      fallbackCopy(txt);
    }
  }
  function fallbackCopy(txt) {
    const ta = document.createElement("textarea");
    ta.value = txt;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
    showToast("Copiado: " + txt);
  }

  // Point-in-Polygon exacto (GeoJSON [lon, lat] con soporte para huecos)
  function pointInRing(lon, lat, ring) {
    let inside = false;
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const xi = ring[i][0], yi = ring[i][1];
      const xj = ring[j][0], yj = ring[j][1];
      if (((yi > lat) !== (yj > lat)) && (lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-15) + xi)) {
        inside = !inside;
      }
    }
    return inside;
  }

  function pointInGeoJSON(lon, lat, geom, bounds_ll) {
    if (bounds_ll) {
      if (lat < bounds_ll[0] || lat > bounds_ll[2] || lon < bounds_ll[1] || lon > bounds_ll[3]) return false;
    }
    if (!geom) return false;
    if (geom.type === "Polygon") {
      if (!pointInRing(lon, lat, geom.coordinates[0])) return false;
      for (let h = 1; h < geom.coordinates.length; h++) {
        if (pointInRing(lon, lat, geom.coordinates[h])) return false;
      }
      return true;
    }
    if (geom.type === "MultiPolygon") {
      for (const poly of geom.coordinates) {
        if (!pointInRing(lon, lat, poly[0])) continue;
        let inHole = false;
        for (let h = 1; h < poly.length; h++) {
          if (pointInRing(lon, lat, poly[h])) { inHole = true; break; }
        }
        if (!inHole) return true;
      }
      return false;
    }
    return false;
  }

  // =========================================================================
  // MAPA LEAFLET
  // =========================================================================
  const map = L.map("map", {
    center: [META.origin_lat + 0.0005, META.origin_lon + 0.0008],
    zoom: 17,
    maxZoom: 24,
    minZoom: 10,
    zoomSnap: 0.5,
    zoomDelta: 0.5,
    preferCanvas: true,
    wheelPxPerZoomLevel: 90,
  });

  // Panes ordenados
  map.createPane("paneBg").style.zIndex = 310;
  map.createPane("paneRef").style.zIndex = 320;
  map.createPane("paneZones").style.zIndex = 350;
  map.createPane("paneHighlight").style.zIndex = 420;
  map.createPane("paneCollisions").style.zIndex = 450;
  map.createPane("paneAnomalies").style.zIndex = 480;
  map.createPane("paneProbe").style.zIndex = 490;

  const canvasBg = L.canvas({ pane: "paneBg", tolerance: 2 });
  const canvasRef = L.canvas({ pane: "paneRef", tolerance: 3 });
  const canvasZones = L.canvas({ pane: "paneZones", tolerance: 4 });
  const canvasCols = L.canvas({ pane: "paneCollisions", tolerance: 4 });

  // Capas Base
  const baseLayers = {
    google_sat: L.tileLayer("https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}", {
      maxNativeZoom: 19, maxZoom: 24, attribution: "© Google Satellite",
    }),
    google_hyb: L.tileLayer("https://mt1.google.com/vt/lyrs=y&x={x}&y={y}&z={z}", {
      maxNativeZoom: 19, maxZoom: 24, attribution: "© Google Hybrid",
    }),
    esri_sat: L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", {
      maxNativeZoom: 19, maxZoom: 24, attribution: "© Esri World Imagery",
    }),
    osm: L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxNativeZoom: 19, maxZoom: 24, attribution: "© OpenStreetMap",
    }),
    cad_dark: null,
  };
  let activeBase = baseLayers.google_sat.addTo(map);

  // Overlays Ortofotos Calibradas Locales
  const orthoLayers = {};
  for (const ov of DATA.overlays || []) {
    orthoLayers[ov.id] = L.imageOverlay(ov.url, ov.bounds_ll, { opacity: 0.75, interactive: false, pane: "tilePane" });
  }

  // Grupos de capas
  const grpBg = L.layerGroup().addTo(map);
  const grpRef = L.layerGroup().addTo(map);
  const grpZones = L.layerGroup().addTo(map);
  const grpHighlight = L.layerGroup().addTo(map);
  const grpCols = L.layerGroup().addTo(map);
  const grpAnoms = L.layerGroup().addTo(map);
  const grpProbe = L.layerGroup().addTo(map);

  // Capas Leaflet pre-creadas
  const zoneLayers = new Map();
  const macroLayers = new Map();
  const colLayers = new Map();

  for (const z of ZONES) {
    const renderer = z.is_ref ? canvasRef : (z.is_bg ? canvasBg : canvasZones);
    const layer = L.geoJSON(z.geometry, {
      pane: z.is_ref ? "paneRef" : (z.is_bg ? "paneBg" : "paneZones"),
      renderer,
      interactive: false, // Usamos nuestro motor de Sonda Multi-Capa en map.on('click')!
      style: () => styleForZone(z),
    });
    zoneLayers.set(z.id, layer);
  }

  for (const m of MACROS) {
    const layer = L.geoJSON(m.geometry, {
      pane: "paneZones",
      renderer: canvasZones,
      interactive: false,
      style: () => styleForMacro(m),
    });
    macroLayers.set(m.id, layer);
  }

  for (const c of COLLISIONS) {
    const layer = L.geoJSON(c.geometry, {
      pane: "paneCollisions",
      renderer: canvasCols,
      interactive: false,
      style: () => styleForCol(c),
    });
    colLayers.set(c.id, layer);
  }

  // Estilos
  function isZoneMatchingFileFilter(z) {
    if (!state.activeFileFilter) return true;
    return state.activeFileFilter.zoneIds.has(z.id);
  }

  function styleForZone(z) {
    const dim = state.activeFileFilter && !isZoneMatchingFileFilter(z);
    if (z.is_ref) {
      return {
        color: z.id.startsWith("REF_M3") ? "#e2e8f0" : "#94a3b8",
        weight: 1.5,
        dashArray: "5,4",
        fillColor: "#94a3b8",
        fillOpacity: dim ? 0.02 : 0.08,
      };
    }
    if (z.is_bg) {
      return {
        color: z.color,
        weight: 1,
        dashArray: "3,4",
        fillColor: z.color,
        fillOpacity: dim ? 0.01 : Math.min(0.14, state.opacity * 0.35),
      };
    }
    if (z.is_legacy) {
      return {
        color: "#94a3b8",
        weight: 1.2,
        dashArray: "4,3",
        fillColor: "#64748b",
        fillOpacity: dim ? 0.02 : Math.min(0.28, state.opacity * 0.6),
      };
    }
    const isSel = state.selectedZoneId === z.id;
    const isAnom = z.anomaly_tag === "orphan_at_origin" || z.anomaly_tag === "stale_matrix_world";
    return {
      color: isSel ? "#ffffff" : z.color,
      weight: isSel ? 2.8 : (isAnom ? 2.2 : 1.2),
      fillColor: z.color,
      fillOpacity: dim ? 0.04 : (isSel ? Math.min(0.75, state.opacity + 0.25) : state.opacity),
      opacity: dim ? 0.2 : 0.92,
    };
  }

  function styleForMacro(m) {
    const dim = state.activeFileFilter && ![...state.activeFileFilter.zoneIds].some(id => (zoneById.get(id)?.module_id) === m.module_id);
    return {
      color: m.color,
      weight: 2.2,
      fillColor: m.color,
      fillOpacity: dim ? 0.04 : state.opacity * 0.8,
      opacity: dim ? 0.2 : 0.95,
    };
  }

  function styleForCol(c) {
    const isSel = state.selectedColId === c.id;
    if (c.kind === "colision_3d") {
      return {
        color: isSel ? "#ffffff" : "#ff2a55",
        weight: isSel ? 3 : (c.cross_module ? 2.1 : 1.4),
        fillColor: "#ff2a55",
        fillOpacity: isSel ? 0.72 : (c.cross_module ? 0.45 : 0.30),
        opacity: 0.98,
      };
    }
    if (c.kind === "z_fighting") {
      return {
        color: isSel ? "#ffffff" : "#f59e0b",
        weight: isSel ? 2.8 : 1.5,
        fillColor: "#f59e0b",
        fillOpacity: isSel ? 0.65 : 0.34,
        opacity: 0.95,
      };
    }
    return {
      color: isSel ? "#ffffff" : "#22d3ee",
      weight: isSel ? 2.5 : 1.2,
      dashArray: "4,3",
      fillColor: "#22d3ee",
      fillOpacity: isSel ? 0.45 : 0.16,
      opacity: 0.85,
    };
  }

  function isZoneVisibleOnMap(z) {
    if (state.hiddenZones.has(z.id)) return false;
    if (z.is_ref) return state.showRef;
    if (z.is_bg) return state.showBg;
    if (z.is_legacy) return state.showLegacy;
    if (z.is_veg && !state.showVeg) return false;
    if (state.zFilter !== "all" && z.z_cat !== state.zFilter) return false;
    if (state.activeFileFilter && !state.activeFileFilter.zoneIds.has(z.id)) return false;
    return true;
  }

  function isColVisibleOnMap(c) {
    if (c.kind === "colision_3d" && !state.showCol3d) return false;
    if (c.kind === "z_fighting" && !state.showZf) return false;
    if (c.kind === "solape_2d_vertical" && !state.showOv2d) return false;
    if (state.colNoVeg && c.involves_veg) return false;
    if (state.colCrossOnly && !c.cross_module) return false;
    if (state.activeFileFilter) {
      if (!state.activeFileFilter.zoneIds.has(c.a_id) && !state.activeFileFilter.zoneIds.has(c.b_id)) return false;
    }
    return true;
  }

  function syncMapLayers() {
    grpBg.clearLayers();
    grpRef.clearLayers();
    grpZones.clearLayers();
    grpCols.clearLayers();
    grpAnoms.clearLayers();

    if (state.mode === "subzones") {
      for (const z of ZONES) {
        if (!isZoneVisibleOnMap(z)) continue;
        const lyr = zoneLayers.get(z.id);
        lyr.setStyle(styleForZone(z));
        if (z.is_ref) grpRef.addLayer(lyr);
        else if (z.is_bg) grpBg.addLayer(lyr);
        else grpZones.addLayer(lyr);
      }
    } else {
      for (const m of MACROS) {
        if (state.hiddenMacros.has(m.id)) continue;
        const lyr = macroLayers.get(m.id);
        lyr.setStyle(styleForMacro(m));
        grpZones.addLayer(lyr);
      }
      if (state.showRef) {
        for (const z of ZONES) if (z.is_ref) grpRef.addLayer(zoneLayers.get(z.id));
      }
      if (state.showBg) {
        for (const z of ZONES) if (z.is_bg) grpBg.addLayer(zoneLayers.get(z.id));
      }
    }

    for (const c of COLLISIONS) {
      if (!isColVisibleOnMap(c)) continue;
      const lyr = colLayers.get(c.id);
      lyr.setStyle(styleForCol(c));
      grpCols.addLayer(lyr);
    }

    if (state.showAnom) {
      for (const a of ANOMALIES) {
        const icon = L.divIcon({
          className: "",
          html: `<div class="anom-marker ${esc(a.severity)}" title="${esc(a.title)}">${a.severity === "info" ? "i" : "!"}</div>`,
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        });
        const mk = L.marker(a.center_ll, { icon, pane: "paneAnomalies" });
        mk.on("click", (ev) => {
          L.DomEvent.stopPropagation(ev);
          selectAnomaly(a.id, false);
        });
        grpAnoms.addLayer(mk);

        // Línea desde posición real a matrix_world obsoleta
        if (a.stale_raw_ll) {
          const line = L.polyline([a.center_ll, a.stale_raw_ll], {
            color: "#f97316", weight: 2, dashArray: "6,5", pane: "paneAnomalies", interactive: false,
          });
          grpAnoms.addLayer(line);
          const rawMk = L.circleMarker(a.stale_raw_ll, {
            radius: 5, color: "#f97316", fillColor: "#f97316", fillOpacity: 0.4, pane: "paneAnomalies",
          }).bindTooltip(`matrix_world obsoleta (${a.id})`, { direction: "top" });
          grpAnoms.addLayer(rawMk);
        }
      }
    }

    syncHighlight();
  }

  function syncHighlight() {
    grpHighlight.clearLayers();
    if (state.selectedZoneId && zoneById.has(state.selectedZoneId)) {
      const z = zoneById.get(state.selectedZoneId);
      grpHighlight.addLayer(L.geoJSON(z.geometry, {
        pane: "paneHighlight",
        interactive: false,
        style: { color: "#ffffff", weight: 3, fillColor: z.color, fillOpacity: 0.25 },
      }));
    }
    if (state.selectedColId && colById.has(state.selectedColId)) {
      const c = colById.get(state.selectedColId);
      const za = zoneById.get(c.a_id);
      const zb = zoneById.get(c.b_id);
      if (za) grpHighlight.addLayer(L.geoJSON(za.geometry, { pane: "paneHighlight", interactive: false, style: { color: "#38bdf8", weight: 2.2, fillOpacity: 0.08, dashArray: "5,3" } }));
      if (zb) grpHighlight.addLayer(L.geoJSON(zb.geometry, { pane: "paneHighlight", interactive: false, style: { color: "#facc15", weight: 2.2, fillOpacity: 0.08, dashArray: "5,3" } }));
      grpHighlight.addLayer(L.geoJSON(c.geometry, { pane: "paneHighlight", interactive: false, style: { color: "#ffffff", weight: 3.2, fillColor: c.kind === "colision_3d" ? "#ff2a55" : "#f59e0b", fillOpacity: 0.62 } }));
    }
  }

  // =========================================================================
  // SONDA MULTI-CAPA (CLICK EN MAPA)
  // =========================================================================
  function runProbe(lat, lon) {
    grpProbe.clearLayers();
    grpProbe.addLayer(L.circleMarker([lat, lon], {
      radius: 6, color: "#fff", weight: 2, fillColor: "#38bdf8", fillOpacity: 0.85, pane: "paneProbe", interactive: false,
    }));

    const [sx, sy] = latlonToSvbc(lat, lon);
    const [lx, ly] = svbcToLocalEdif(sx, sy);

    document.getElementById("probe-coords").innerHTML =
      `GPS: ${lat.toFixed(6)}, ${lon.toFixed(6)} · SVBC: (${sx.toFixed(2)}, ${sy.toFixed(2)}) m · Edif: (${lx.toFixed(2)}, ${ly.toFixed(2)}) m`;

    const hitZones = [];
    for (const z of ZONES) {
      if (!isZoneVisibleOnMap(z)) continue;
      if (pointInGeoJSON(lon, lat, z.geometry, z.bounds_ll)) {
        hitZones.push(z);
      }
    }
    hitZones.sort((a, b) => (b.z_max - a.z_max) || (a.area_m2 - b.area_m2));

    const hitCols = [];
    for (const c of COLLISIONS) {
      if (!isColVisibleOnMap(c)) continue;
      if (pointInGeoJSON(lon, lat, c.geometry, c.bounds_ll)) {
        hitCols.push(c);
      }
    }
    hitCols.sort((a, b) => (a.kind === "colision_3d" ? 0 : 1) - (b.kind === "colision_3d" ? 0 : 1) || b.area_m2 - a.area_m2);

    document.getElementById("probe-count").textContent = hitZones.length;

    const pColEl = document.getElementById("probe-collisions");
    if (hitCols.length) {
      pColEl.innerHTML = hitCols.slice(0, 6).map(c => `
        <div class="probe-col-alert" data-col="${esc(c.id)}">
          <b>${c.kind === "colision_3d" ? "🔴 COLISIÓN 3D" : (c.kind === "z_fighting" ? "🟠 Z-FIGHT" : "🔵 2D/Z")}</b>
          ${esc(c.a_id)} ↔ ${esc(c.b_id)} (${fmtArea(c.area_m2)})
        </div>`).join("");
      pColEl.querySelectorAll("[data-col]").forEach(el => {
        el.addEventListener("click", () => selectCollision(el.dataset.col, true));
      });
    } else {
      pColEl.innerHTML = "";
    }

    const pListEl = document.getElementById("probe-list");
    if (!hitZones.length) {
      pListEl.innerHTML = `<div class="hint-text" style="padding:6px">Ninguna zona visible en este punto. Activa "Terreno/50k" u "Ocultos" para auditar planos base.</div>`;
    } else {
      pListEl.innerHTML = hitZones.map(z => `
        <div class="probe-item" data-zone="${esc(z.id)}">
          <span class="zone-swatch" style="background:${z.color}"></span>
          <span class="zone-name" title="${esc(z.label)}">${esc(z.label)}</span>
          <span class="zone-sub">Z:${z.z_min}..${z.z_max}m</span>
        </div>`).join("");
      pListEl.querySelectorAll("[data-zone]").forEach(el => {
        el.addEventListener("click", () => selectZone(el.dataset.zone, false));
      });
      if (!state.selectedZoneId && !state.selectedColId) {
        selectZone(hitZones[0].id, false);
      } else {
        selectZone(hitZones[0].id, false);
      }
    }
  }

  map.on("click", (ev) => {
    runProbe(ev.latlng.lat, ev.latlng.lng);
  });

  map.on("mousemove", (ev) => {
    const { lat, lng } = ev.latlng;
    const [sx, sy] = latlonToSvbc(lat, lng);
    const [lx, ly] = svbcToLocalEdif(sx, sy);
    document.getElementById("cur-ll").textContent = `Lat ${lat.toFixed(6)}, Lon ${lng.toFixed(6)}`;
    document.getElementById("cur-svbc").textContent = `SVBC: (${sx.toFixed(1)}, ${sy.toFixed(1)}) m`;
    document.getElementById("cur-local").textContent = `Edif: (${lx.toFixed(1)}, ${ly.toFixed(1)}) m`;
    document.getElementById("cur-zoom").textContent = `Z: ${map.getZoom().toFixed(1)}`;
  });
  map.on("zoomend", () => {
    document.getElementById("cur-zoom").textContent = `Z: ${map.getZoom().toFixed(1)}`;
  });

  // =========================================================================
  // RENDERIZADO DE PANELES
  // =========================================================================
  function renderZonesTree() {
    const el = document.getElementById("zones-tree");
    const q = state.zoneSearch.trim().toLowerCase();

    if (state.mode === "macros") {
      el.innerHTML = MACROS.map(m => {
        if (q && !m.label.toLowerCase().includes(q) && !m.module_id.toLowerCase().includes(q)) return "";
        const checked = !state.hiddenMacros.has(m.id);
        return `
          <div class="zone-row" data-macro="${esc(m.id)}">
            <input type="checkbox" ${checked ? "checked" : ""} data-macro-chk="${esc(m.id)}" />
            <span class="zone-swatch" style="background:${m.color}"></span>
            <div class="zone-info">
              <div class="zone-name">${esc(m.label)}</div>
              <div class="zone-sub">${fmtArea(m.area_m2)} · ${m.subzone_count} sub-z · ${m.obj_count} obj</div>
            </div>
            <button class="row-btn" data-macro-zoom="${esc(m.id)}" title="Zoom">⌖</button>
          </div>`;
      }).join("");
      el.querySelectorAll("[data-macro-chk]").forEach(inp => {
        inp.addEventListener("change", (ev) => {
          ev.stopPropagation();
          if (inp.checked) state.hiddenMacros.delete(inp.dataset.macroChk);
          else state.hiddenMacros.add(inp.dataset.macroChk);
          syncMapLayers();
        });
      });
      el.querySelectorAll("[data-macro-zoom]").forEach(btn => {
        btn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          const m = macroById.get(btn.dataset.macroZoom);
          if (m) fitBoundsLL(m.bounds_ll, 40);
        });
      });
      return;
    }

    // Modo Sub-Zonas agrupadas por Módulo
    const modOrder = ["M6", "M1", "M5", "M2", "M3", "INT_B", "M4", "09R", "REF", "OCULTOS"];
    const html = [];
    for (const mid of modOrder) {
      const mMeta = MODULES[mid];
      if (!mMeta) continue;
      let items = ZONES.filter(z => z.module_id === mid);
      if (q) {
        items = items.filter(z =>
          z.label.toLowerCase().includes(q) ||
          z.id.toLowerCase().includes(q) ||
          (z.collection || "").toLowerCase().includes(q) ||
          z.blends.some(b => b.toLowerCase().includes(q)) ||
          z.scripts.some(s => s.toLowerCase().includes(q)) ||
          (z.sample_objects || []).some(o => o.toLowerCase().includes(q))
        );
      }
      if (!items.length) continue;
      items.sort((a, b) => (b.anomaly_tag ? 1 : 0) - (a.anomaly_tag ? 1 : 0) || b.collision_count - a.collision_count || b.area_m2 - a.area_m2);
      const visCount = items.filter(z => !state.hiddenZones.has(z.id)).length;
      const allChecked = visCount === items.length;
      const collapsed = !q && state.collapsedMods.has(mid);
      const rowsHtml = collapsed ? "" : items.map(z => {
        const chk = !state.hiddenZones.has(z.id);
        const sel = state.selectedZoneId === z.id;
        return `
          <div class="zone-row ${sel ? "selected" : ""}" data-zrow="${esc(z.id)}">
            <input type="checkbox" ${chk ? "checked" : ""} data-zchk="${esc(z.id)}" />
            <span class="zone-swatch" style="background:${z.color}"></span>
            <div class="zone-info">
              <div class="zone-name" title="${esc(z.label)}">${esc(z.label)}</div>
              <div class="zone-sub">${fmtArea(z.area_m2)} · Z ${z.z_min}..${z.z_max}m · ${z.obj_count} obj</div>
            </div>
            <div class="zone-badges">
              ${z.anomaly_tag ? `<span class="b-anom" title="Anomalía: ${esc(z.anomaly_tag)}">⚠</span>` : ""}
              ${z.collision_count > 0 ? `<span class="b-col" title="Colisiones/Z-fight">${z.collision_count}</span>` : ""}
              <button class="row-btn" data-zsolo="${esc(z.id)}" title="Aislar solo esta zona">S</button>
              <button class="row-btn" data-zzoom="${esc(z.id)}" title="Zoom">⌖</button>
            </div>
          </div>`;
      }).join("");

      html.push(`
        <div class="mod-group">
          <div class="mod-header" data-mhead="${esc(mid)}">
            <span class="mod-caret">${collapsed ? "▸" : "▾"}</span>
            <input type="checkbox" ${allChecked ? "checked" : ""} data-mchk="${esc(mid)}" />
            <span class="mod-swatch" style="background:${mMeta.color}"></span>
            <span class="mod-title" title="${esc(mMeta.label)}">${esc(mMeta.short)}</span>
            <span class="mod-meta">${items.length}</span>
          </div>
          ${collapsed ? "" : `<div class="mod-children">${rowsHtml}</div>`}
        </div>`);
    }
    el.innerHTML = html.join("") || `<div class="hint-text" style="padding:10px">Sin coincidencias.</div>`;

    el.querySelectorAll("[data-mhead]").forEach(hd => {
      hd.addEventListener("click", (ev) => {
        if (ev.target.tagName === "INPUT") return;
        const mid = hd.dataset.mhead;
        if (state.collapsedMods.has(mid)) state.collapsedMods.delete(mid);
        else state.collapsedMods.add(mid);
        renderZonesTree();
      });
    });
    el.querySelectorAll("[data-mchk]").forEach(inp => {
      inp.addEventListener("change", (ev) => {
        ev.stopPropagation();
        const mid = inp.dataset.mchk;
        for (const z of ZONES) {
          if (z.module_id !== mid) continue;
          if (inp.checked) state.hiddenZones.delete(z.id);
          else state.hiddenZones.add(z.id);
        }
        renderZonesTree();
        syncMapLayers();
      });
    });
    el.querySelectorAll("[data-zchk]").forEach(inp => {
      inp.addEventListener("change", (ev) => {
        ev.stopPropagation();
        if (inp.checked) state.hiddenZones.delete(inp.dataset.zchk);
        else state.hiddenZones.add(inp.dataset.zchk);
        syncMapLayers();
      });
    });
    el.querySelectorAll("[data-zrow]").forEach(row => {
      row.addEventListener("click", (ev) => {
        if (ev.target.tagName === "INPUT" || ev.target.tagName === "BUTTON") return;
        selectZone(row.dataset.zrow, true);
      });
    });
    el.querySelectorAll("[data-zzoom]").forEach(btn => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        selectZone(btn.dataset.zzoom, true);
      });
    });
    el.querySelectorAll("[data-zsolo]").forEach(btn => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const zid = btn.dataset.zsolo;
        state.hiddenZones.clear();
        for (const z of ZONES) {
          if (z.id !== zid) state.hiddenZones.add(z.id);
        }
        const z = zoneById.get(zid);
        if (z?.is_bg) state.showBg = true;
        if (z?.is_legacy) state.showLegacy = true;
        if (z?.is_ref) state.showRef = true;
        syncFlagInputs();
        selectZone(zid, true);
        renderZonesTree();
      });
    });
  }

  function renderCollisionsList() {
    const el = document.getElementById("collisions-list");
    const q = state.colSearch.trim().toLowerCase();
    const filterRow = document.getElementById("col-filter-row");

    if (state.colTab === "anomalies") {
      filterRow.classList.add("hidden");
      const list = ANOMALIES.filter(a => !q || a.title.toLowerCase().includes(q) || a.desc.toLowerCase().includes(q));
      el.innerHTML = list.map(a => `
        <div class="card sev-${esc(a.severity)} ${state.selectedAnomId === a.id ? "selected" : ""}" data-anom="${esc(a.id)}">
          <div class="card-top">
            <span class="card-title">${esc(a.title)}</span>
            <span class="tag tag-anom">${esc(a.severity)}</span>
          </div>
          <div class="card-sub">${esc(a.desc)}</div>
        </div>`).join("") || `<div class="hint-text" style="padding:10px">Sin anomalías.</div>`;
      el.querySelectorAll("[data-anom]").forEach(cd => {
        cd.addEventListener("click", () => selectAnomaly(cd.dataset.anom, true));
      });
      return;
    }

    filterRow.classList.remove("hidden");
    let items = COLLISIONS.filter(c => c.kind === state.colTab);
    if (state.colCrossOnly) items = items.filter(c => c.cross_module);
    if (state.colNoVeg) items = items.filter(c => !c.involves_veg);
    if (q) {
      items = items.filter(c =>
        c.a_label.toLowerCase().includes(q) ||
        c.b_label.toLowerCase().includes(q) ||
        c.a_id.toLowerCase().includes(q) ||
        c.b_id.toLowerCase().includes(q) ||
        c.top_pairs.some(p => p.a.toLowerCase().includes(q) || p.b.toLowerCase().includes(q))
      );
    }
    if (state.colSort === "area") items.sort((a, b) => b.area_m2 - a.area_m2);
    else if (state.colSort === "pct") items.sort((a, b) => b.pct_of_smaller - a.pct_of_smaller);
    else if (state.colSort === "pairs") items.sort((a, b) => b.pair_count - a.pair_count);

    const kTag = state.colTab === "colision_3d" ? `<span class="tag tag-kind-col3d">3D</span>` : (state.colTab === "z_fighting" ? `<span class="tag tag-kind-zf">Z-F</span>` : `<span class="tag tag-kind-ov2d">2D/Z</span>`);
    el.innerHTML = items.map(c => `
      <div class="card kind-${esc(c.kind)} ${state.selectedColId === c.id ? "selected" : ""}" data-col="${esc(c.id)}">
        <div class="card-top">
          <span class="card-title">${esc(c.a_id)} ↔ ${esc(c.b_id)}</span>
          <span>${c.cross_module ? `<span class="tag tag-cross">CROSS</span>` : `<span class="tag tag-intra">INTRA</span>`} ${kTag}</span>
        </div>
        <div class="card-sub">
          ${fmtArea(c.area_m2)} (${c.pct_of_smaller}%) · ${c.pair_count} pares ·
          ${c.kind === "colision_3d" ? `ov=${c.z_ov_max}m` : `gap=${c.z_gap_min}m`} · Z:${c.z_range[0]}..${c.z_range[1]}m
        </div>
        ${c.top_pairs[0] ? `<div class="card-sub" style="margin-top:2px;color:#cbd5e1">${esc(c.top_pairs[0].a)} × ${esc(c.top_pairs[0].b)}</div>` : ""}
      </div>`).join("") || `<div class="hint-text" style="padding:10px">Sin colisiones con estos filtros.</div>`;

    el.querySelectorAll("[data-col]").forEach(cd => {
      cd.addEventListener("click", () => selectCollision(cd.dataset.col, true));
    });
  }

  function renderFilesList() {
    const el = document.getElementById("files-list");
    const q = state.fileSearch.trim().toLowerCase();

    if (state.fileTab === "blends") {
      const items = BLENDS.filter(b =>
        !q || b.name.toLowerCase().includes(q) || b.nombre_claro.toLowerCase().includes(q) || b.path.toLowerCase().includes(q)
      );
      el.innerHTML = items.map(b => {
        const covered = ZONES.filter(z => z.blends.includes(b.path)).length;
        const active = state.activeFileFilter?.type === "blend" && state.activeFileFilter.key === b.path;
        return `
          <div class="card ${active ? "selected" : ""}" data-blend="${esc(b.path)}">
            <div class="card-top">
              <span class="card-title">${esc(b.name)}</span>
              <span class="tag tag-intra">${b.size_mb} MB</span>
            </div>
            <div class="card-sub">${esc(b.nombre_claro)} · ${esc(b.drive_group)} · ${covered} zonas</div>
            <div class="card-sub" style="font-size:9px;margin-top:2px">${esc(b.mtime)}</div>
          </div>`;
      }).join("") || `<div class="hint-text" style="padding:10px">Sin archivos .blend.</div>`;
      el.querySelectorAll("[data-blend]").forEach(cd => {
        cd.addEventListener("click", () => activateFileFilter("blend", cd.dataset.blend));
      });
    } else {
      const items = SCRIPTS.filter(s =>
        !q || s.name.toLowerCase().includes(q) || s.path.toLowerCase().includes(q) || (s.desc || "").toLowerCase().includes(q)
      ).sort((a, b) => b.zone_ids.length - a.zone_ids.length || a.path.localeCompare(b.path));
      el.innerHTML = items.map(s => {
        const active = state.activeFileFilter?.type === "script" && state.activeFileFilter.key === s.path;
        return `
          <div class="card ${active ? "selected" : ""}" data-script="${esc(s.path)}">
            <div class="card-top">
              <span class="card-title">${esc(s.name)}</span>
              <span class="tag ${s.zone_ids.length ? "tag-veg" : "tag-intra"}">${s.zone_ids.length} zonas</span>
            </div>
            <div class="card-sub">${esc(s.folder)} · ${s.size_kb} KB</div>
            ${s.desc ? `<div class="card-sub" style="margin-top:2px;color:#cbd5e1">${esc(s.desc)}</div>` : ""}
          </div>`;
      }).join("") || `<div class="hint-text" style="padding:10px">Sin scripts .py.</div>`;
      el.querySelectorAll("[data-script]").forEach(cd => {
        cd.addEventListener("click", () => activateFileFilter("script", cd.dataset.script));
      });
    }
  }

  // =========================================================================
  // SELECCIÓN E INSPECTOR DETALLADO
  // =========================================================================
  function fitBoundsLL(b, pad = 36) {
    if (!b || b.length !== 4) return;
    map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: [pad, pad], maxZoom: 20 });
  }

  function renderSummaryInspector() {
    document.getElementById("detail-title").textContent = "Resumen de Auditoría";
    document.getElementById("btn-detail-zoom").hidden = true;
    const cTot = META.collision_totals || {};
    document.getElementById("detail-body").innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-card"><div class="kpi-num">${META.zone_count}</div><div class="kpi-lbl">Zonas y Sub-zonas</div></div>
        <div class="kpi-card"><div class="kpi-num danger">${cTot.colision_3d || 0}</div><div class="kpi-lbl">Colisiones 3D (${META.collision_cross_module_3d} cross)</div></div>
        <div class="kpi-card"><div class="kpi-num amber">${cTot.z_fighting || 0}</div><div class="kpi-lbl">Riesgos Z-Fighting</div></div>
        <div class="kpi-card"><div class="kpi-num">${META.anomaly_count}</div><div class="kpi-lbl">Anomalías detectadas</div></div>
      </div>
      <div class="kv-grid">
        <div class="kv-box"><div class="kv-label">Objetos escena</div><div class="kv-val">${META.total_scene_objects}</div></div>
        <div class="kv-box"><div class="kv-label">Poligonizados</div><div class="kv-val">${META.polygonized_objects}</div></div>
        <div class="kv-box"><div class="kv-label">Blends en disco</div><div class="kv-val">${META.blend_count}</div></div>
        <div class="kv-box"><div class="kv-label">Scripts Python</div><div class="kv-val">${META.script_count}</div></div>
        <div class="kv-box"><div class="kv-label">Blender origen</div><div class="kv-val">${esc(META.blender_version)}</div></div>
        <div class="kv-box"><div class="kv-label">Sin clasificar</div><div class="kv-val">${META.unclassified_objects}</div></div>
      </div>
      <div class="detail-subhead">Fuente analizada (solo lectura)</div>
      <div class="file-row">
        <div class="file-path">${esc(META.blend_source)}</div>
        <div class="file-actions"><button class="btn-xs" data-copy="${esc(META.blend_source)}">Copiar ruta</button></div>
      </div>
      <div class="detail-subhead">Cómo usar la auditoría</div>
      <ul style="padding-left:16px;margin:0;color:var(--text-dim);line-height:1.45">
        <li><b>Click en el mapa:</b> lanza la Sonda Multi-Capa con todas las zonas apiladas en ese punto exacto.</li>
        <li><b>Pestaña Colisiones:</b> inspecciona polígonos reales de intersección y pares exactos de objetos Blender.</li>
        <li><b>Pestaña .blend / .py:</b> haz click en cualquier archivo para resaltar TODO su espacio en el mapa.</li>
        <li><b>Botones rápidos arriba:</b> salta directo a Edificio IUAC, Deportiva M3, Hangares o la Anomalía M6 en (0, 0).</li>
      </ul>`;
    bindCopyButtons(document.getElementById("detail-body"));
  }

  function bindCopyButtons(container) {
    container.querySelectorAll("[data-copy]").forEach(btn => {
      btn.addEventListener("click", () => copyText(btn.dataset.copy));
    });
    container.querySelectorAll("[data-filter-blend]").forEach(btn => {
      btn.addEventListener("click", () => activateFileFilter("blend", btn.dataset.filterBlend));
    });
    container.querySelectorAll("[data-filter-script]").forEach(btn => {
      btn.addEventListener("click", () => activateFileFilter("script", btn.dataset.filterScript));
    });
    container.querySelectorAll("[data-jump-col]").forEach(btn => {
      btn.addEventListener("click", () => selectCollision(btn.dataset.jumpCol, true));
    });
    container.querySelectorAll("[data-jump-zone]").forEach(btn => {
      btn.addEventListener("click", () => selectZone(btn.dataset.jumpZone, true));
    });
  }

  function selectZone(zid, doZoom) {
    const z = zoneById.get(zid);
    if (!z) return;
    state.selectedZoneId = zid;
    state.selectedColId = null;
    state.selectedAnomId = null;

    if (doZoom) fitBoundsLL(z.bounds_ll, 42);
    syncHighlight();

    document.getElementById("detail-title").textContent = z.label;
    const zBtn = document.getElementById("btn-detail-zoom");
    zBtn.hidden = false;
    zBtn.onclick = () => fitBoundsLL(z.bounds_ll, 42);

    const zCols = (colsByZone.get(zid) || []).slice(0, 15);
    const body = document.getElementById("detail-body");
    body.innerHTML = `
      <div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:8px">
        <span class="tag" style="background:${z.color}33;color:#fff;border:1px solid ${z.color}">${esc(z.module_id)}</span>
        <span class="tag tag-intra">${esc(z.z_cat)}</span>
        ${z.is_bg ? `<span class="tag tag-intra">FONDO</span>` : ""}
        ${z.is_legacy ? `<span class="tag tag-anom">LEGACY/OCULTO</span>` : ""}
        ${z.is_ref ? `<span class="tag tag-kind-ov2d">REF 2D/JSON</span>` : ""}
        ${z.anomaly_tag ? `<span class="tag tag-cross">⚠ ${esc(z.anomaly_tag)}</span>` : ""}
      </div>
      <div class="kv-grid">
        <div class="kv-box"><div class="kv-label">Área real</div><div class="kv-val">${fmtArea(z.area_m2)}</div></div>
        <div class="kv-box"><div class="kv-label">ΔX × ΔY</div><div class="kv-val">${z.dx_dy[0]} × ${z.dx_dy[1]} m</div></div>
        <div class="kv-box"><div class="kv-label">Rango Z</div><div class="kv-val">${z.z_min} .. ${z.z_max} m</div></div>
        <div class="kv-box"><div class="kv-label">Perímetro</div><div class="kv-val">${z.perim_m} m</div></div>
        <div class="kv-box"><div class="kv-label">Centro SVBC</div><div class="kv-val">${z.center_svbc[0]}, ${z.center_svbc[1]}</div></div>
        <div class="kv-box"><div class="kv-label">Objetos</div><div class="kv-val">${z.obj_vis} vis / ${z.obj_hid} oc</div></div>
        <div class="kv-box"><div class="kv-label">Vértices / Caras</div><div class="kv-val">${z.verts.toLocaleString()} / ${z.polys.toLocaleString()}</div></div>
        <div class="kv-box"><div class="kv-label">Colección</div><div class="kv-val">${esc(z.collection)}</div></div>
      </div>

      <div class="detail-subhead">Archivos .blend asociados (${z.blends.length})</div>
      ${z.blends.map(bp => `
        <div class="file-row">
          <div class="file-path">${esc(bp)}</div>
          <div class="file-actions">
            <button class="btn-xs" data-copy="${esc(bp)}">Copiar ruta</button>
            <button class="btn-xs" data-filter-blend="${esc(bp)}">Ver todo de este .blend</button>
          </div>
        </div>`).join("") || `<div class="hint-text">Sin .blend</div>`}

      <div class="detail-subhead">Scripts .py asociados (${z.scripts.length})</div>
      ${z.scripts.map(sp => `
        <div class="file-row">
          <div class="file-path">${esc(sp)}</div>
          <div class="file-actions">
            <button class="btn-xs" data-copy="${esc(sp)}">Copiar ruta</button>
            <button class="btn-xs" data-filter-script="${esc(sp)}">Ver todo de este script</button>
          </div>
        </div>`).join("") || `<div class="hint-text">Sin scripts</div>`}

      ${z.pdfs?.length ? `
        <div class="detail-subhead">Planos PDF de referencia</div>
        ${z.pdfs.map(p => `<div class="file-row"><div class="file-path">${esc(p)}</div><button class="btn-xs" data-copy="${esc(p)}">Copiar</button></div>`).join("")}` : ""}

      <div class="detail-subhead">Colisiones / Solapes de esta zona (${(colsByZone.get(zid) || []).length})</div>
      ${zCols.map(c => {
        const other = c.a_id === zid ? c.b_id : c.a_id;
        return `
          <div class="file-row" style="cursor:pointer;border-left:3px solid ${c.kind === "colision_3d" ? "#ff2a55" : (c.kind === "z_fighting" ? "#f59e0b" : "#22d3ee")}" data-jump-col="${esc(c.id)}">
            <div style="display:flex;justify-content:space-between;gap:5px">
              <b style="font-size:10.5px">${esc(other)}</b>
              <span style="font-family:var(--mono);font-size:10px">${fmtArea(c.area_m2)}</span>
            </div>
            <div class="card-sub">${esc(c.kind)} · ${c.pair_count} pares · Z:${c.z_range[0]}..${c.z_range[1]}m</div>
          </div>`;
      }).join("") || `<div class="hint-text">Sin colisiones registradas.</div>`}

      ${z.sample_objects?.length ? `
        <div class="detail-subhead">Objetos muestra (por área)</div>
        <div class="obj-list">${z.sample_objects.map(o => `<span class="obj-pill">${esc(o)}</span>`).join("")}</div>` : ""}
    `;
    bindCopyButtons(body);
    renderZonesTree();
  }

  function selectCollision(cid, doZoom) {
    const c = colById.get(cid);
    if (!c) return;
    state.selectedColId = cid;
    state.selectedZoneId = null;
    state.selectedAnomId = null;
    if (doZoom) fitBoundsLL(c.bounds_ll, 48);
    syncHighlight();

    document.getElementById("detail-title").textContent = `${c.id} · ${c.kind.toUpperCase()}`;
    const zBtn = document.getElementById("btn-detail-zoom");
    zBtn.hidden = false;
    zBtn.onclick = () => fitBoundsLL(c.bounds_ll, 48);

    const body = document.getElementById("detail-body");
    body.innerHTML = `
      <div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:8px">
        <span class="tag ${c.kind === "colision_3d" ? "tag-kind-col3d" : (c.kind === "z_fighting" ? "tag-kind-zf" : "tag-kind-ov2d")}">${esc(c.kind)}</span>
        ${c.cross_module ? `<span class="tag tag-cross">INTER-MÓDULO</span>` : `<span class="tag tag-intra">MISMO MÓDULO</span>`}
        ${c.involves_veg ? `<span class="tag tag-veg">VEGETACIÓN</span>` : ""}
      </div>
      <div class="kv-grid">
        <div class="kv-box"><div class="kv-label">Área intersección</div><div class="kv-val">${fmtArea(c.area_m2)}</div></div>
        <div class="kv-box"><div class="kv-label">% zona menor</div><div class="kv-val">${c.pct_of_smaller}%</div></div>
        <div class="kv-box"><div class="kv-label">Pares objetos</div><div class="kv-val">${c.pair_count}</div></div>
        <div class="kv-box"><div class="kv-label">${c.kind === "colision_3d" ? "Solape Z máx" : "Separación Z mín"}</div><div class="kv-val">${c.kind === "colision_3d" ? c.z_ov_max : c.z_gap_min} m</div></div>
        <div class="kv-box"><div class="kv-label">Rango Z choque</div><div class="kv-val">${c.z_range[0]} .. ${c.z_range[1]} m</div></div>
        <div class="kv-box"><div class="kv-label">Centro SVBC</div><div class="kv-val">${c.center_svbc[0]}, ${c.center_svbc[1]}</div></div>
      </div>

      <div class="detail-subhead">Zonas involucradas</div>
      <div class="file-row">
        <div class="file-path" style="color:#38bdf8">A: ${esc(c.a_label)} (${esc(c.a_mod)})</div>
        <button class="btn-xs" data-jump-zone="${esc(c.a_id)}">Inspeccionar A</button>
      </div>
      <div class="file-row">
        <div class="file-path" style="color:#facc15">B: ${esc(c.b_label)} (${esc(c.b_mod)})</div>
        <button class="btn-xs" data-jump-zone="${esc(c.b_id)}">Inspeccionar B</button>
      </div>

      <div class="detail-subhead">Top pares de objetos Blender reales</div>
      <table class="pair-table">
        <thead><tr><th>Objeto A × Objeto B</th><th>Área</th><th>Z</th></tr></thead>
        <tbody>
          ${c.top_pairs.map(p => `
            <tr>
              <td class="pair-objs">${esc(p.a)}<br><span style="color:var(--text-dim)">× ${esc(p.b)}</span></td>
              <td>${p.area_m2}m²</td>
              <td>${p.z_ov > 0 ? `ov ${p.z_ov}m` : `gap ${p.z_gap}m`}</td>
            </tr>`).join("")}
        </tbody>
      </table>
    `;
    bindCopyButtons(body);
    renderCollisionsList();
  }

  function selectAnomaly(aid, doZoom) {
    const a = anomById.get(aid);
    if (!a) return;
    state.selectedAnomId = aid;
    state.selectedZoneId = a.zone_id;
    state.selectedColId = null;

    const z = zoneById.get(a.zone_id);
    if (z?.is_legacy && !state.showLegacy) {
      state.showLegacy = true;
      syncFlagInputs();
      syncMapLayers();
    }
    if (doZoom) fitBoundsLL(a.bounds_ll, 60);
    syncHighlight();

    document.getElementById("detail-title").textContent = `⚠ ${a.title}`;
    const zBtn = document.getElementById("btn-detail-zoom");
    zBtn.hidden = false;
    zBtn.onclick = () => fitBoundsLL(a.bounds_ll, 60);

    const body = document.getElementById("detail-body");
    body.innerHTML = `
      <span class="tag tag-anom" style="margin-bottom:8px;display:inline-block">Severidad: ${esc(a.severity)}</span>
      <p style="margin:6px 0 10px;line-height:1.45;color:var(--text)">${esc(a.desc)}</p>
      <div class="kv-grid">
        <div class="kv-box"><div class="kv-label">Centro SVBC</div><div class="kv-val">${a.center_svbc[0]}, ${a.center_svbc[1]}</div></div>
        <div class="kv-box"><div class="kv-label">Zona</div><div class="kv-val">${esc(a.zone_id)}</div></div>
        ${a.max_delta_m ? `<div class="kv-box"><div class="kv-label">Desfase raw</div><div class="kv-val">${a.max_delta_m.toFixed(2)} m</div></div>` : ""}
      </div>
      <div class="file-actions" style="margin-bottom:10px">
        <button class="btn-xs" data-jump-zone="${esc(a.zone_id)}">Abrir ficha de zona</button>
        ${a.stale_raw_ll ? `<button class="btn-xs" id="btn-jump-raw">Ir a pos. obsoleta raw</button>` : ""}
      </div>
      <div class="detail-subhead">Objetos afectados</div>
      <div class="obj-list">${a.objects.map(o => `<span class="obj-pill">${esc(o)}</span>`).join("")}</div>
    `;
    bindCopyButtons(body);
    const jr = document.getElementById("btn-jump-raw");
    if (jr) jr.addEventListener("click", () => map.setView(a.stale_raw_ll, 20));
  }

  function activateFileFilter(type, key) {
    let label = key;
    let zoneIds = new Set();
    let infoObj = null;

    if (type === "blend") {
      infoObj = blendByPath.get(key);
      label = infoObj ? infoObj.name : key.split(/[\\/]/).pop();
      for (const z of ZONES) if (z.blends.includes(key)) zoneIds.add(z.id);
    } else {
      infoObj = scriptByPath.get(key);
      label = infoObj ? infoObj.name : key.split("/").pop();
      for (const z of ZONES) if (z.scripts.includes(key)) zoneIds.add(z.id);
    }

    state.activeFileFilter = { type, key, label, zoneIds };
    document.getElementById("active-filter-banner").hidden = false;
    document.getElementById("active-filter-text").textContent =
      `Filtro ${type === "blend" ? ".blend" : ".py"}: ${label} (${zoneIds.size} zonas)`;

    // Asegurar que las zonas asociadas se muestren incluso si eran Ref/Legacy/Bg
    let bMinLat = 999, bMinLon = 999, bMaxLat = -999, bMaxLon = -999;
    const matched = [];
    for (const zid of zoneIds) {
      const z = zoneById.get(zid);
      if (!z) continue;
      matched.push(z);
      state.hiddenZones.delete(zid);
      if (z.is_bg) state.showBg = true;
      if (z.is_legacy) state.showLegacy = true;
      if (z.is_ref) state.showRef = true;
      bMinLat = Math.min(bMinLat, z.bounds_ll[0]);
      bMinLon = Math.min(bMinLon, z.bounds_ll[1]);
      bMaxLat = Math.max(bMaxLat, z.bounds_ll[2]);
      bMaxLon = Math.max(bMaxLon, z.bounds_ll[3]);
    }
    syncFlagInputs();
    syncMapLayers();
    renderFilesList();
    if (matched.length) fitBoundsLL([bMinLat, bMinLon, bMaxLat, bMaxLon], 45);

    document.getElementById("detail-title").textContent = `${type === "blend" ? "Blend" : "Script"}: ${label}`;
    document.getElementById("btn-detail-zoom").hidden = matched.length === 0;
    document.getElementById("btn-detail-zoom").onclick = () => fitBoundsLL([bMinLat, bMinLon, bMaxLat, bMaxLon], 45);

    const body = document.getElementById("detail-body");
    body.innerHTML = `
      <div class="file-row">
        <div class="file-path">${esc(key)}</div>
        <div class="file-actions"><button class="btn-xs" data-copy="${esc(key)}">Copiar ruta</button></div>
      </div>
      ${infoObj?.size_mb != null ? `<div class="kv-grid"><div class="kv-box"><div class="kv-label">Peso</div><div class="kv-val">${infoObj.size_mb} MB</div></div><div class="kv-box"><div class="kv-label">Modificado</div><div class="kv-val">${esc(infoObj.mtime)}</div></div></div>` : ""}
      ${infoObj?.desc ? `<p style="color:var(--text-dim);line-height:1.4">${esc(infoObj.desc)}</p>` : ""}
      ${infoObj?.que_contiene ? `<p style="color:var(--text-dim);line-height:1.4">${esc(infoObj.que_contiene)}</p>` : ""}
      <div class="detail-subhead">Zonas asociadas (${matched.length})</div>
      ${matched.map(z => `
        <div class="probe-item" data-jump-zone="${esc(z.id)}">
          <span class="zone-swatch" style="background:${z.color}"></span>
          <span class="zone-name">${esc(z.label)}</span>
          <span class="zone-sub">${fmtArea(z.area_m2)}</span>
        </div>`).join("") || `<div class="hint-text">Este archivo es auxiliar/orquestador o no tiene zonas directas en 09R.</div>`}
    `;
    bindCopyButtons(body);
  }

  function clearFileFilter() {
    state.activeFileFilter = null;
    document.getElementById("active-filter-banner").hidden = true;
    syncMapLayers();
    renderFilesList();
  }

  function syncFlagInputs() {
    document.getElementById("chk-show-col3d").checked = state.showCol3d;
    document.getElementById("chk-show-zf").checked = state.showZf;
    document.getElementById("chk-show-ov2d").checked = state.showOv2d;
    document.getElementById("chk-show-veg").checked = state.showVeg;
    document.getElementById("chk-show-bg").checked = state.showBg;
    document.getElementById("chk-show-ref").checked = state.showRef;
    document.getElementById("chk-show-legacy").checked = state.showLegacy;
    document.getElementById("chk-show-anom").checked = state.showAnom;
  }

  // =========================================================================
  // FLY-TO VISTAS RÁPIDAS
  // =========================================================================
  function flyTo(target) {
    if (target === "svbc") {
      const m4 = macroById.get("MACRO_M4");
      if (m4) fitBoundsLL(m4.bounds_ll, 25);
    } else if (target === "iuac") {
      const z = zoneById.get("M1_Ext_Ala_Derecha_IUAC");
      const m1 = macroById.get("MACRO_M1");
      if (m1) fitBoundsLL(m1.bounds_ll, 45);
      else if (z) fitBoundsLL(z.bounds_ll, 45);
    } else if (target === "m3") {
      const m3 = macroById.get("MACRO_M3");
      if (m3) fitBoundsLL(m3.bounds_ll, 35);
    } else if (target === "intb") {
      const ib = macroById.get("MACRO_INT_B");
      if (ib) fitBoundsLL(ib.bounds_ll, 35);
    } else if (target === "hangares") {
      const h1 = zoneById.get("M4_HANAGARES_1");
      if (h1) fitBoundsLL(h1.bounds_ll, 55);
    } else if (target === "anom_m6") {
      if (anomById.has("ANOM_M6_ORPHANS_0_0")) selectAnomaly("ANOM_M6_ORPHANS_0_0", true);
      else map.setView([META.origin_lat, META.origin_lon], 21);
    } else if (target === "conas") {
      const cz = zoneById.get("Realismo_CONAS_GAES52_Sede");
      if (cz) selectZone(cz.id, true);
    }
  }

  // =========================================================================
  // CONEXIÓN DE EVENTOS DOM
  // =========================================================================
  document.getElementById("meta-subtitle").textContent =
    `09_MAESTRO_REALISMO.blend (Blender ${META.blender_version}) · Generado ${META.generated_at} · Extracción fiel de solo lectura`;

  const cTot = META.collision_totals || {};
  document.getElementById("tab-col-badge").textContent = (cTot.colision_3d || 0);
  document.getElementById("status-kpis").innerHTML = `
    <span>Zonas: <b>${META.zone_count}</b></span>
    <span class="k-red">Col 3D: <b>${cTot.colision_3d || 0}</b></span>
    <span class="k-amber">Z-Fight: <b>${cTot.z_fighting || 0}</b></span>
    <span>Anomalías: <b>${META.anomaly_count}</b></span>`;

  document.querySelectorAll("[data-fly]").forEach(b => b.addEventListener("click", () => flyTo(b.dataset.fly)));

  document.getElementById("base-layer-select").addEventListener("change", (ev) => {
    const val = ev.target.value;
    if (activeBase) { map.removeLayer(activeBase); activeBase = null; }
    const mapEl = document.getElementById("map");
    if (val === "cad_dark") {
      mapEl.classList.add("cad-dark");
    } else {
      mapEl.classList.remove("cad-dark");
      activeBase = baseLayers[val].addTo(map);
      activeBase.bringToBack();
    }
  });

  function bindOrtho(chkId, ovId) {
    document.getElementById(chkId).addEventListener("change", (ev) => {
      const lyr = orthoLayers[ovId];
      if (!lyr) { showToast(`Ortofoto ${ovId} no disponible`); ev.target.checked = false; return; }
      if (ev.target.checked) lyr.addTo(map);
      else map.removeLayer(lyr);
    });
  }
  bindOrtho("chk-ortho-z19", "ortho_z19");
  bindOrtho("chk-ortho-z18", "ortho_z18");
  document.getElementById("ortho-opacity").addEventListener("input", (ev) => {
    const v = parseFloat(ev.target.value);
    Object.values(orthoLayers).forEach(l => l.setOpacity(v));
  });

  document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById("panel-" + btn.dataset.tab).classList.add("active");
      if (btn.dataset.tab === "collisions") renderCollisionsList();
      if (btn.dataset.tab === "files") renderFilesList();
    });
  });

  document.querySelectorAll("#mode-segmented .seg-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#mode-segmented .seg-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      state.mode = btn.dataset.mode;
      renderZonesTree();
      syncMapLayers();
    });
  });

  document.getElementById("btn-all-on").addEventListener("click", () => {
    state.hiddenZones.clear();
    state.hiddenMacros.clear();
    renderZonesTree();
    syncMapLayers();
  });
  document.getElementById("btn-all-off").addEventListener("click", () => {
    if (state.mode === "subzones") ZONES.forEach(z => state.hiddenZones.add(z.id));
    else MACROS.forEach(m => state.hiddenMacros.add(m.id));
    renderZonesTree();
    syncMapLayers();
  });

  document.querySelectorAll("#z-filter-pills .z-pill").forEach(pill => {
    pill.addEventListener("click", () => {
      document.querySelectorAll("#z-filter-pills .z-pill").forEach(p => p.classList.remove("active"));
      pill.classList.add("active");
      state.zFilter = pill.dataset.z;
      syncMapLayers();
    });
  });

  [
    ["chk-show-col3d", "showCol3d"],
    ["chk-show-zf", "showZf"],
    ["chk-show-ov2d", "showOv2d"],
    ["chk-show-veg", "showVeg"],
    ["chk-show-bg", "showBg"],
    ["chk-show-ref", "showRef"],
    ["chk-show-legacy", "showLegacy"],
    ["chk-show-anom", "showAnom"],
  ].forEach(([id, key]) => {
    document.getElementById(id).addEventListener("change", (ev) => {
      state[key] = ev.target.checked;
      syncMapLayers();
    });
  });

  document.getElementById("zone-opacity").addEventListener("input", (ev) => {
    state.opacity = parseFloat(ev.target.value);
    document.getElementById("zone-opacity-val").textContent = Math.round(state.opacity * 100) + "%";
    syncMapLayers();
  });

  document.getElementById("search-zones").addEventListener("input", (ev) => {
    state.zoneSearch = ev.target.value;
    renderZonesTree();
  });

  document.querySelectorAll("#col-subtabs .csub-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#col-subtabs .csub-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      state.colTab = btn.dataset.ckind;
      renderCollisionsList();
    });
  });
  document.getElementById("chk-col-cross").addEventListener("change", (ev) => {
    state.colCrossOnly = ev.target.checked;
    renderCollisionsList();
    syncMapLayers();
  });
  document.getElementById("chk-col-noveg").addEventListener("change", (ev) => {
    state.colNoVeg = ev.target.checked;
    renderCollisionsList();
    syncMapLayers();
  });
  document.getElementById("col-sort").addEventListener("change", (ev) => {
    state.colSort = ev.target.value;
    renderCollisionsList();
  });
  document.getElementById("search-collisions").addEventListener("input", (ev) => {
    state.colSearch = ev.target.value;
    renderCollisionsList();
  });

  document.querySelectorAll("#files-segmented .seg-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#files-segmented .seg-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      state.fileTab = btn.dataset.ftype;
      renderFilesList();
    });
  });
  document.getElementById("search-files").addEventListener("input", (ev) => {
    state.fileSearch = ev.target.value;
    renderFilesList();
  });

  document.getElementById("btn-clear-filter").addEventListener("click", clearFileFilter);

  document.getElementById("btn-toggle-left").addEventListener("click", (ev) => {
    const sb = document.getElementById("sidebar-left");
    sb.classList.toggle("collapsed");
    ev.target.textContent = sb.classList.contains("collapsed") ? "▶" : "◀";
    setTimeout(() => map.invalidateSize(), 180);
  });
  document.getElementById("btn-toggle-right").addEventListener("click", (ev) => {
    const sb = document.getElementById("sidebar-right");
    sb.classList.toggle("collapsed");
    ev.target.textContent = sb.classList.contains("collapsed") ? "◀" : "▶";
    setTimeout(() => map.invalidateSize(), 180);
  });

  // Arranque inicial
  renderZonesTree();
  renderCollisionsList();
  renderFilesList();
  renderSummaryInspector();
  syncMapLayers();
  flyTo("iuac");
})();
