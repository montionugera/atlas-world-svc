// 09_town_map_visualizer.js — Interactive Bird's-Eye Town Map Visualizer for Town Pipeline v2 JSON masterplans.

const TOWN_VIZ_LAYERS = [
  { id: 'terrain', label: 'Terrain & Cliffs', swatch: '#2d5a3d' },
  { id: 'paving', label: 'Streets & Walls', swatch: '#9c8d77' },
  { id: 'river', label: 'River & Falls', swatch: '#22a6c7' },
  { id: 'districts', label: 'District Badges', swatch: '#e5a93c' },
  { id: 'stairs', label: 'Stairs', swatch: '#fbbf24' },
  { id: 'gardens', label: 'Gardens & Trees', swatch: '#4ade80' },
  { id: 'lots', label: 'Buildings', swatch: '#d96b43' },
  { id: 'props', label: 'Plaza & Stalls', swatch: '#e879f9' },
  { id: 'landmarks', label: 'Gates', swatch: '#f59e0b' },
  { id: 'labels', label: 'All Labels', swatch: '#e2e8f0' },
  { id: 'patrol', label: 'Patrol', swatch: '#38bdf8' },
  { id: 'grid', label: 'Grid', swatch: '#64748b' },
];

const TOWN_VIZ_STATE = {
  towns: null,
  specs: {},
  selectedTownId: '',
  loading: false,
  error: '',
  layers: {
    terrain: true,
    paving: true,
    river: true,
    districts: true,
    stairs: true,
    gardens: true,
    lots: true,
    props: true,
    landmarks: true,
    labels: false,
    patrol: false,
    grid: true,
  },
  zoom: 1.04,
  panX: 0,
  panY: 2,
  baseBox: { cx: 0, cz: 4, w: 228, h: 210 },
  selectedFeature: null,
  selectedDistrictId: '',
  rawJsonOpen: false,
  refModalOpen: false,
  copiedJson: false,
  drag: null,
  winBound: false,
};

const TOWN_VIZ_ELEVATION_STOPS = [
  { maxY: 0.5, fill: '#1b556b', stroke: '#38bdf8', label: 'Water / Wade (≤0.5m)' },
  { maxY: 1.8, fill: '#7c5534', stroke: '#e5a96c', label: 'Dock (1.2m)' },
  { maxY: 3.6, fill: '#8c6d46', stroke: '#e6c58b', label: 'Forecourt (3.2m)' },
  { maxY: 6.4, fill: '#4e6957', stroke: '#9fd1a8', label: 'Lower Town (5.2m)' },
  { maxY: 9.4, fill: '#7a7052', stroke: '#e0d09b', label: 'Terrace (8.4m)' },
  { maxY: 999, fill: '#6c5c8a', stroke: '#d4c2f2', label: 'Citadel (12.4m)' },
];

const TOWN_VIZ_TIER_STYLE = {
  river_wade: { fill: '#1b556b', stroke: '#67e8f9', short: 'Wade' },
  river_wade_stone: { fill: '#1b556b', stroke: '#67e8f9', short: 'Wade' },
  dock: { fill: '#7c5534', stroke: '#e5a96c', short: 'Dock' },
  dock_timber: { fill: '#7c5534', stroke: '#e5a96c', short: 'Dock' },
  forecourt: { fill: '#8c6d46', stroke: '#e6c58b', short: 'Forecourt' },
  forecourt_cobble: { fill: '#8c6d46', stroke: '#e6c58b', short: 'Forecourt' },
  town_lower: { fill: '#4e6957', stroke: '#9fd1a8', short: 'Lower' },
  town_flagstone: { fill: '#4e6957', stroke: '#9fd1a8', short: 'Lower' },
  terrace: { fill: '#7a7052', stroke: '#e0d09b', short: 'Terrace' },
  terrace_slate: { fill: '#7a7052', stroke: '#e0d09b', short: 'Terrace' },
  citadel: { fill: '#6c5c8a', stroke: '#d4c2f2', short: 'Citadel' },
  citadel_marble: { fill: '#6c5c8a', stroke: '#d4c2f2', short: 'Citadel' },
};

const TOWN_VIZ_SCALE_CLASS_STYLE = {
  '1F': { roofLight: '#d87d4a', roofDark: '#b25b31', stroke: '#fbe0c2', short: '1F' },
  '2F': { roofLight: '#c95a3d', roofDark: '#9e3e27', stroke: '#f7c5b4', short: '2F' },
  Civic: { roofLight: '#4973c9', roofDark: '#305299', stroke: '#b9d4ff', short: 'Civic' },
  Landmark: { roofLight: '#5a78c7', roofDark: '#3b5399', stroke: '#f5d276', short: 'Sanctuary' },
};

function ensureTownVizStyles() {
  if (typeof document === 'undefined' || document.getElementById('townVizStyles')) return;
  const style = document.createElement('style');
  style.id = 'townVizStyles';
  style.textContent = `
    .tv-root { display: flex; flex-direction: column; gap: 5px; padding: 0 2px 4px; }
    .tv-header {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 6px 12px; padding-bottom: 5px; border-bottom: 1px solid var(--joy-border-subtle);
    }
    .tv-header__title-wrap { min-width: 220px; flex: 1 1 300px; display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
    .tv-header .page-hero__title { font-size: 1.18rem; margin: 0; line-height: 1.2; }
    .tv-header .page-hero__sub { font-size: 11.5px; margin: 0; color: var(--joy-text-secondary); }
    .tv-header__controls { display: flex; flex-wrap: nowrap; align-items: center; gap: 6px; flex: 0 0 auto; }
    @media (max-width: 480px) {
      .tv-header__controls { flex-wrap: wrap; flex: 1 1 100%; }
      .tv-header__controls .joy-select { min-width: 0; flex: 1 1 100%; max-width: none; }
    }
    .tv-header__controls .joy-select { width: auto; max-width: 240px; min-width: 170px; height: 30px; padding: 0 9px; font-size: 11.5px; }
    .tv-toolbar {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 5px 10px;
      padding: 5px 8px; border-radius: 10px;
      background: var(--joy-surface-card); border: 1px solid var(--joy-border-default);
    }
    .tv-layer-group { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }
    .tv-layer-pill {
      display: inline-flex; align-items: center; gap: 4px; padding: 3px 8px;
      border-radius: 999px; border: 1px solid var(--joy-border-default);
      background: var(--joy-surface-sunken); color: var(--joy-text-secondary);
      font-size: 11px; font-weight: 600; cursor: pointer; user-select: none;
      transition: border-color 120ms, color 120ms, background 120ms;
    }
    .tv-layer-pill input { position: absolute; opacity: 0; pointer-events: none; }
    .tv-layer-pill.is-on {
      border-color: color-mix(in srgb, var(--joy-accent-primary) 65%, var(--joy-border-default));
      background: var(--joy-accent-subtle); color: var(--joy-text-primary);
    }
    .tv-layer-swatch { width: 7px; height: 7px; border-radius: 2px; flex: none; }
    .tv-workspace {
      display: grid; grid-template-columns: minmax(0, 1fr) 334px; gap: 10px; align-items: stretch;
    }
    @media (max-width: 1180px) { .tv-workspace { grid-template-columns: 1fr; } }
    .tv-viewport {
      position: relative; min-height: 440px; height: clamp(440px, calc(100dvh - 290px), 850px);
      border-radius: 14px; overflow: hidden;
      border: 1px solid var(--joy-border-strong);
      background: radial-gradient(circle at 50% 42%, #13251f 0%, #0b1619 72%, #071015 100%);
      box-shadow: var(--joy-elevation-2);
      cursor: grab; user-select: none; touch-action: none;
    }
    .tv-viewport.is-dragging { cursor: grabbing; }
    @media (max-width: 767px) { .tv-viewport { min-height: 0; height: auto; aspect-ratio: 1 / 1; } }
    .tv-svg { display: block; width: 100%; height: 100%; }
    .tv-svg .tv-detail-label { opacity: 0; transition: opacity 150ms ease; pointer-events: none; }
    .tv-svg.tv-show-details .tv-detail-label,
    .tv-svg.tv-force-labels .tv-detail-label { opacity: 1; }
    .tv-hud { position: absolute; z-index: 5; pointer-events: none; }
    .tv-hud--tr { right: 10px; top: 10px; display: flex; align-items: center; gap: 7px; pointer-events: auto; }
    .tv-hud--bl { left: 10px; bottom: 10px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .tv-hud--br { right: 10px; bottom: 10px; display: flex; align-items: center; gap: 6px; }
    .tv-hud-card {
      padding: 5px 9px; border-radius: 9px;
      background: rgba(8, 14, 24, 0.86); border: 1px solid rgba(148, 163, 184, 0.24);
      backdrop-filter: blur(8px); color: #e2e8f0; font-size: 11px;
      box-shadow: 0 4px 16px rgba(0, 0, 0, 0.45);
    }
    .tv-elev-legend { display: flex; flex-wrap: wrap; gap: 5px 9px; align-items: center; font-size: 10.5px; }
    .tv-elev-item { display: inline-flex; align-items: center; gap: 4px; font-weight: 600; color: #cbd5e1; }
    .tv-elev-chip { width: 9px; height: 9px; border-radius: 2px; border: 1px solid rgba(255,255,255,0.35); }
    .tv-zoom-bar {
      display: inline-flex; align-items: center; gap: 2px; padding: 2px; border-radius: 999px;
      background: rgba(8, 14, 24, 0.9); border: 1px solid rgba(255, 255, 255, 0.2);
      backdrop-filter: blur(8px);
    }
    .tv-zoom-btn {
      min-width: 28px; height: 28px; padding: 0 8px; border-radius: 999px; border: 0;
      background: transparent; color: #f8fafc; font: inherit; font-size: 12px; font-weight: 700;
      cursor: pointer;
    }
    .tv-zoom-btn:hover { background: rgba(255, 255, 255, 0.14); }
    .tv-zoom-readout {
      min-width: 40px; text-align: center; font-family: var(--joy-font-family-mono);
      font-size: 11px; font-weight: 700; color: #fde047;
    }
    .tv-compass {
      width: 40px; height: 40px; border-radius: 50%;
      background: rgba(8, 14, 24, 0.9); border: 1px solid rgba(245, 196, 81, 0.45);
      display: grid; place-items: center; box-shadow: 0 4px 16px rgba(0,0,0,0.45);
    }
    .tv-scalebar { display: inline-flex; align-items: center; gap: 7px; font-family: var(--joy-font-family-mono); }
    .tv-scalebar__track {
      height: 6px; border: 1.5px solid #e2e8f0; border-top: none; position: relative;
      background: linear-gradient(90deg, rgba(245,196,81,0.55) 50%, rgba(255,255,255,0.2) 50%);
    }
    .tv-coord-readout { font-family: var(--joy-font-family-mono); font-weight: 650; color: #7dd3fc; }
    .tv-sidebar {
      display: flex; flex-direction: column; gap: 7px;
      max-height: clamp(440px, calc(100dvh - 290px), 850px); overflow-y: auto; padding-right: 2px;
    }
    @media (max-width: 1180px) { .tv-sidebar { max-height: none; } }
    .tv-panel {
      background: var(--joy-surface-card); border: 1px solid var(--joy-border-default);
      border-radius: 11px; padding: 9px 11px; display: flex; flex-direction: column; gap: 7px;
    }
    .tv-panel__title {
      margin: 0; font-size: 11px; font-weight: 700; text-transform: uppercase;
      letter-spacing: 0.06em; color: var(--joy-text-secondary);
      display: flex; align-items: center; justify-content: space-between; gap: 8px;
    }
    .tv-stat-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 5px; }
    .tv-stat-chip {
      padding: 5px 7px; border-radius: 7px; background: var(--joy-surface-sunken);
      border: 1px solid var(--joy-border-subtle); display: flex; flex-direction: column; gap: 1px;
    }
    .tv-stat-chip strong { font-size: 13.5px; font-family: var(--joy-font-family-mono); color: var(--joy-text-primary); }
    .tv-stat-chip span { font-size: 9.5px; color: var(--joy-text-secondary); }
    .tv-ref-thumb-btn {
      position: relative; display: block; width: 100%; padding: 0; border: 1px solid var(--joy-border-default);
      border-radius: 8px; overflow: hidden; background: #071015; cursor: zoom-in;
    }
    .tv-ref-thumb-btn img { width: 100%; display: block; transition: transform 160ms ease; }
    .tv-ref-thumb-btn:hover img { transform: scale(1.02); }
    .tv-ref-expand-badge {
      position: absolute; right: 8px; bottom: 8px; padding: 3px 8px; border-radius: 999px;
      background: rgba(8, 14, 24, 0.88); border: 1px solid rgba(245, 196, 81, 0.55);
      color: #fef08a; font-size: 10.5px; font-weight: 700;
    }
    .tv-district-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px; }
    .tv-district-btn {
      display: inline-flex; align-items: center; gap: 5px; padding: 4px 7px;
      border-radius: 7px; border: 1px solid var(--joy-border-default);
      background: var(--joy-surface-sunken); color: var(--joy-text-primary);
      font-size: 10.5px; font-weight: 600; cursor: pointer; text-align: left;
      overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
      transition: border-color 120ms, background 120ms;
    }
    .tv-district-btn span:last-child { overflow: hidden; text-overflow: ellipsis; }
    .tv-district-btn:hover { border-color: var(--joy-border-strong); }
    .tv-district-btn.is-active {
      border-color: var(--joy-accent-primary); background: var(--joy-accent-subtle);
    }
    .tv-district-dot { width: 8px; height: 8px; border-radius: 50%; flex: none; }
    .tv-inspector-kv {
      display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 5px 10px;
      font-size: 11.5px; align-items: baseline;
    }
    .tv-inspector-kv dt { color: var(--joy-text-secondary); font-weight: 600; }
    .tv-inspector-kv dd {
      margin: 0; color: var(--joy-text-primary); font-family: var(--joy-font-family-mono);
      word-break: break-word; font-size: 11px;
    }
    .tv-interactive { cursor: pointer; }
    .tv-lot .tv-lot__apron { opacity: 0; transition: opacity 120ms ease; pointer-events: none; }
    .tv-lot:hover .tv-lot__apron,
    .tv-lot.is-selected .tv-lot__apron { opacity: 1; }
    .tv-lot:hover .tv-lot__body,
    .tv-lot.is-selected .tv-lot__body { stroke: #fef08a; stroke-width: 0.65; }
    .tv-feature-selected { filter: drop-shadow(0 0 2.5px rgba(250, 204, 21, 0.9)); }
    .tv-modal-backdrop {
      position: fixed; inset: 0; z-index: 1050; background: rgba(2, 6, 14, 0.78);
      display: flex; align-items: center; justify-content: center; padding: 18px;
    }
    .tv-modal {
      width: min(940px, 100%); max-height: 90vh; display: flex; flex-direction: column;
      background: var(--joy-surface-card); border: 1px solid var(--joy-border-strong);
      border-radius: 14px; overflow: hidden; box-shadow: 0 24px 64px rgba(0, 0, 0, 0.72);
    }
    .tv-modal__head {
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      padding: 11px 16px; border-bottom: 1px solid var(--joy-border-default);
      background: var(--joy-surface-sunken);
    }
    .tv-modal__body {
      margin: 0; padding: 14px 16px; overflow: auto; flex: 1;
      font-family: var(--joy-font-family-mono); font-size: 12px; line-height: 1.5;
      color: var(--joy-text-primary); background: #070c14;
    }
    .tv-ref-modal-img-wrap {
      padding: 16px; display: flex; align-items: center; justify-content: center; background: #060b12; overflow: auto;
    }
    .tv-ref-modal-img-wrap img { max-width: 100%; max-height: 76vh; border-radius: 10px; border: 1px solid rgba(255,255,255,0.16); }
    @media (max-width: 767px) {
      .tv-root { padding-bottom: 16px; }
      .tv-hud--tr { top: 8px; left: 8px; right: 8px; justify-content: flex-start; }
      .tv-hud--bl { left: 8px; right: 8px; top: 60px; bottom: auto; }
      .tv-compass { display: none; }
      .tv-zoom-bar { max-width: 100%; flex-wrap: nowrap; }
    }
    @media (max-width: 640px) {
      .tv-header__controls .joy-button,
      .tv-header__controls .joy-select { min-height: 44px; height: 44px; min-width: 44px; }
      .tv-layer-group { gap: 6px; }
      .tv-layer-pill { min-height: 44px; min-width: 44px; padding: 6px 11px; font-size: 12px; }
      .tv-zoom-btn { min-width: 44px; min-height: 44px; height: 44px; padding: 0 8px; font-size: 13px; }
      .tv-district-list { grid-template-columns: 1fr; }
      .tv-district-btn { min-height: 44px; padding: 8px 10px; font-size: 12px; }
      .tv-modal__head { flex-wrap: wrap; }
      .tv-modal__head > div:first-child { min-width: 0; overflow-wrap: anywhere; }
      .tv-modal__head button { min-height: 44px; min-width: 44px; }
    }
  `;
  document.head.appendChild(style);
}

function townVizElevationStyle(yVal) {
  const y = Number.isFinite(Number(yVal)) ? Number(yVal) : 5.2;
  return TOWN_VIZ_ELEVATION_STOPS.find(s => y <= s.maxY) || TOWN_VIZ_ELEVATION_STOPS[TOWN_VIZ_ELEVATION_STOPS.length - 1];
}

function townVizPavingStyle(zone) {
  if (zone && zone.elevation_tier && TOWN_VIZ_TIER_STYLE[zone.elevation_tier]) {
    return TOWN_VIZ_TIER_STYLE[zone.elevation_tier];
  }
  if (zone && zone.style && TOWN_VIZ_TIER_STYLE[zone.style]) {
    return TOWN_VIZ_TIER_STYLE[zone.style];
  }
  return townVizElevationStyle(zone ? zone.y : 5.2);
}

function townVizComputeBaseBox(meta, spec) {
  const b = (spec && spec.bounds_m) || (meta && meta.bounds_m) || { x0: -108, x1: 108, z0: -92, z1: 106 };
  const pad = 6;
  const x0 = Number(b.x0) - pad;
  const x1 = Number(b.x1) + pad;
  const z0 = Number(b.z0) - pad;
  const z1 = Number(b.z1) + pad;
  return {
    cx: (x0 + x1) / 2,
    cz: (z0 + z1) / 2,
    w: Math.max(40, x1 - x0),
    h: Math.max(40, z1 - z0),
  };
}

function townVizViewBoxString() {
  const b = TOWN_VIZ_STATE.baseBox;
  const z = Math.max(0.4, Math.min(6.0, TOWN_VIZ_STATE.zoom));
  const vw = b.w / z;
  const vh = b.h / z;
  const vx = b.cx + TOWN_VIZ_STATE.panX - vw / 2;
  const vy = b.cz + TOWN_VIZ_STATE.panY - vh / 2;
  return `${vx.toFixed(2)} ${vy.toFixed(2)} ${vw.toFixed(2)} ${vh.toFixed(2)}`;
}

function townVizApplySvgViewBox() {
  const svg = document.getElementById('townVizSvg');
  if (svg) {
    svg.setAttribute('viewBox', townVizViewBoxString());
    svg.classList.toggle('tv-show-details', TOWN_VIZ_STATE.zoom >= 1.85);
    svg.classList.toggle('tv-force-labels', !!TOWN_VIZ_STATE.layers.labels);
  }
  const zoomReadout = document.getElementById('townVizZoomReadout');
  if (zoomReadout) zoomReadout.textContent = `${TOWN_VIZ_STATE.zoom.toFixed(2)}×`;
  townVizUpdateScaleBar();
}

function townVizUpdateScaleBar() {
  const svg = document.getElementById('townVizSvg');
  const track = document.getElementById('townVizScaleTrack');
  const label = document.getElementById('townVizScaleLabel');
  if (!svg || !track || !label) return;
  const ctm = svg.getScreenCTM();
  const pxPerMetre = ctm && ctm.a > 0 ? ctm.a : 4;
  const candidates = [2, 5, 10, 20, 25, 50, 100];
  let chosen = 20;
  for (const m of candidates) {
    const px = m * pxPerMetre;
    if (px >= 56 && px <= 145) {
      chosen = m;
      break;
    }
    if (px < 56) chosen = m;
  }
  const widthPx = Math.max(24, Math.min(180, Math.round(chosen * pxPerMetre)));
  track.style.width = `${widthPx}px`;
  label.textContent = `${chosen} m`;
}

function townVizSelectFeature(kind, id, title, data) {
  TOWN_VIZ_STATE.selectedFeature = { kind, id, title, data };
  const panel = document.getElementById('townVizInspectorBody');
  if (panel) panel.innerHTML = renderTownVizInspectorBody();
  const svg = document.getElementById('townVizSvg');
  if (!svg) return;
  svg.querySelectorAll('.is-selected, .tv-feature-selected').forEach(el => {
    el.classList.remove('is-selected', 'tv-feature-selected');
  });
  const target = svg.querySelector(`[data-tv-kind="${CSS.escape(kind)}"][data-tv-id="${CSS.escape(id)}"]`);
  if (target) {
    target.classList.add(kind === 'building_lot' ? 'is-selected' : 'tv-feature-selected');
  }
}

function townVizFocusDistrict(districtId) {
  const entry = TOWN_VIZ_STATE.specs[TOWN_VIZ_STATE.selectedTownId];
  const spec = entry && entry.spec;
  if (!spec) return;
  if (!districtId) {
    TOWN_VIZ_STATE.selectedDistrictId = '';
    TOWN_VIZ_STATE.zoom = 1.04;
    TOWN_VIZ_STATE.panX = 0;
    TOWN_VIZ_STATE.panY = 2;
    townVizApplySvgViewBox();
    document.querySelectorAll('.tv-district-btn').forEach(b => b.classList.toggle('is-active', !b.dataset.districtId));
    return;
  }
  const d = (spec.districts || []).find(item => item.id === districtId);
  if (!d || !Array.isArray(d.center)) return;
  TOWN_VIZ_STATE.selectedDistrictId = districtId;
  const b = TOWN_VIZ_STATE.baseBox;
  const radius = Math.max(14, Number(d.radius || 20));
  const targetSpan = radius * 2.8;
  const fitZoom = Math.min(b.w / targetSpan, b.h / targetSpan);
  TOWN_VIZ_STATE.zoom = Math.max(1.35, Math.min(4.8, +fitZoom.toFixed(2)));
  TOWN_VIZ_STATE.panX = Number(d.center[0]) - b.cx;
  TOWN_VIZ_STATE.panY = Number(d.center[1]) - b.cz;
  townVizApplySvgViewBox();
  townVizSelectFeature('district', d.id, d.name || d.id, d);
  document.querySelectorAll('.tv-district-btn').forEach(bEl => {
    bEl.classList.toggle('is-active', bEl.dataset.districtId === districtId);
  });
}

function townVizZoomBy(factor, clientX = null, clientY = null) {
  const svg = document.getElementById('townVizSvg');
  const prevZoom = TOWN_VIZ_STATE.zoom;
  const nextZoom = Math.max(0.4, Math.min(6.0, +(prevZoom * factor).toFixed(3)));
  if (nextZoom === prevZoom) return;

  if (svg && clientX !== null && clientY !== null) {
    const ctm = svg.getScreenCTM();
    if (ctm) {
      const pt = svg.createSVGPoint();
      pt.x = clientX;
      pt.y = clientY;
      const before = pt.matrixTransform(ctm.inverse());
      TOWN_VIZ_STATE.zoom = nextZoom;
      townVizApplySvgViewBox();
      const ctmAfter = svg.getScreenCTM();
      if (ctmAfter) {
        const after = pt.matrixTransform(ctmAfter.inverse());
        TOWN_VIZ_STATE.panX += before.x - after.x;
        TOWN_VIZ_STATE.panY += before.y - after.y;
      }
    } else {
      TOWN_VIZ_STATE.zoom = nextZoom;
    }
  } else {
    TOWN_VIZ_STATE.zoom = nextZoom;
  }
  townVizApplySvgViewBox();
}

function townVizResetView(fit = false) {
  TOWN_VIZ_STATE.zoom = fit ? 1.12 : 1.04;
  TOWN_VIZ_STATE.panX = 0;
  TOWN_VIZ_STATE.panY = 2;
  TOWN_VIZ_STATE.selectedDistrictId = '';
  townVizApplySvgViewBox();
  document.querySelectorAll('.tv-district-btn').forEach(b => b.classList.toggle('is-active', !b.dataset.districtId));
}

function townVizToggleLayer(layerId, checked) {
  TOWN_VIZ_STATE.layers[layerId] = !!checked;
  const main = document.getElementById('mainContent');
  if (main && CURRENT_TAB === 'town-visualizer') renderTownMapVisualizer(main);
}

function townVizToggleRawJson(open) {
  TOWN_VIZ_STATE.rawJsonOpen = !!open;
  TOWN_VIZ_STATE.copiedJson = false;
  const main = document.getElementById('mainContent');
  if (main && CURRENT_TAB === 'town-visualizer') renderTownMapVisualizer(main);
}

function townVizToggleRefModal(open) {
  TOWN_VIZ_STATE.refModalOpen = !!open;
  const main = document.getElementById('mainContent');
  if (main && CURRENT_TAB === 'town-visualizer') renderTownMapVisualizer(main);
}

async function townVizCopyRawJson() {
  const entry = TOWN_VIZ_STATE.specs[TOWN_VIZ_STATE.selectedTownId];
  if (!entry) return;
  try {
    await navigator.clipboard.writeText(JSON.stringify(entry.plan || entry.spec, null, 2));
    TOWN_VIZ_STATE.copiedJson = true;
    const btn = document.getElementById('townVizCopyBtn');
    if (btn) btn.textContent = 'Copied!';
  } catch {
    /* clipboard blocked in headless mode */
  }
}

function townVizDownloadJson() {
  const entry = TOWN_VIZ_STATE.specs[TOWN_VIZ_STATE.selectedTownId];
  if (!entry) return;
  const blob = new Blob([JSON.stringify(entry.plan || entry.spec, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${TOWN_VIZ_STATE.selectedTownId || 'town_masterplan'}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function townVizSelectTown(townId) {
  if (!townId) return;
  TOWN_VIZ_STATE.selectedTownId = townId;
  TOWN_VIZ_STATE.selectedFeature = null;
  TOWN_VIZ_STATE.selectedDistrictId = '';
  TOWN_VIZ_STATE.zoom = 1.04;
  TOWN_VIZ_STATE.panX = 0;
  TOWN_VIZ_STATE.panY = 2;
  await townVizEnsureLoaded(townId);
  const main = document.getElementById('mainContent');
  if (main && CURRENT_TAB === 'town-visualizer') renderTownMapVisualizer(main);
}

async function townVizEnsureLoaded(requestedId = '') {
  if (TOWN_VIZ_STATE.loading) return;
  TOWN_VIZ_STATE.loading = true;
  TOWN_VIZ_STATE.error = '';
  try {
    if (!TOWN_VIZ_STATE.towns) {
      const listRes = await fetch('/api/town-maps');
      if (!listRes.ok) throw new Error(`GET /api/town-maps failed (${listRes.status})`);
      const listBody = await listRes.json();
      if (!listBody.ok) throw new Error(listBody.error || 'Failed to load town maps list');
      TOWN_VIZ_STATE.towns = listBody.towns || [];
    }
    const towns = TOWN_VIZ_STATE.towns;
    if (!towns.length) return;

    let targetId = requestedId || TOWN_VIZ_STATE.selectedTownId;
    if (!targetId || !towns.some(t => t.id === targetId)) {
      const preferred = towns.find(t => t.id === 'maro_bell_v3_town') || towns.find(t => t.id === 'maro_bell_v2');
      targetId = preferred ? preferred.id : towns[0].id;
    }
    TOWN_VIZ_STATE.selectedTownId = targetId;

    if (!TOWN_VIZ_STATE.specs[targetId]) {
      const detailRes = await fetch(`/api/town-maps/${encodeURIComponent(targetId)}`);
      if (!detailRes.ok) throw new Error(`GET /api/town-maps/${targetId} failed (${detailRes.status})`);
      const detailBody = await detailRes.json();
      if (!detailBody.ok || !detailBody.spec) throw new Error(detailBody.error || 'Invalid town map payload');
      TOWN_VIZ_STATE.specs[targetId] = {
        source_path: detailBody.source_path,
        evidence: detailBody.evidence,
        spec: detailBody.spec,
        plan: detailBody.plan,
      };
    }

    const meta = towns.find(t => t.id === targetId);
    const spec = TOWN_VIZ_STATE.specs[targetId].spec;
    TOWN_VIZ_STATE.baseBox = townVizComputeBaseBox(meta, spec);
  } catch (err) {
    TOWN_VIZ_STATE.error = String(err && err.message ? err.message : err);
  } finally {
    TOWN_VIZ_STATE.loading = false;
  }
}

function townVizShortLotLabel(id) {
  return String(id || '')
    .replace(/^Lot_/, '')
    .replace(/_/g, ' ');
}

function townVizBindViewportEvents() {
  const vp = document.getElementById('townVizViewport');
  const svg = document.getElementById('townVizSvg');
  if (!vp || !svg) return;

  vp.addEventListener('wheel', evt => {
    evt.preventDefault();
    const factor = evt.deltaY < 0 ? 1.14 : 1 / 1.14;
    townVizZoomBy(factor, evt.clientX, evt.clientY);
  }, { passive: false });

  vp.addEventListener('pointerdown', evt => {
    if (evt.button !== 0) return;
    if (evt.target && evt.target.closest && evt.target.closest('.tv-hud--tr')) return;
    TOWN_VIZ_STATE.drag = {
      moved: false,
      startX: evt.clientX,
      startY: evt.clientY,
      startPanX: TOWN_VIZ_STATE.panX,
      startPanY: TOWN_VIZ_STATE.panY,
    };
    vp.classList.add('is-dragging');
  });

  if (!TOWN_VIZ_STATE.winBound) {
    TOWN_VIZ_STATE.winBound = true;
    window.addEventListener('pointermove', evt => {
      const liveSvg = document.getElementById('townVizSvg');
      const coordEl = document.getElementById('townVizCursorCoord');
      if (coordEl && liveSvg && CURRENT_TAB === 'town-visualizer') {
        const ctm = liveSvg.getScreenCTM();
        if (ctm) {
          const pt = liveSvg.createSVGPoint();
          pt.x = evt.clientX;
          pt.y = evt.clientY;
          const w = pt.matrixTransform(ctm.inverse());
          coordEl.textContent = `X: ${w.x.toFixed(1)}m · Z: ${w.y.toFixed(1)}m`;
        }
      }
      const d = TOWN_VIZ_STATE.drag;
      if (!d || !liveSvg) return;
      const dxPx = evt.clientX - d.startX;
      const dyPx = evt.clientY - d.startY;
      if (Math.abs(dxPx) > 3 || Math.abs(dyPx) > 3) d.moved = true;
      const ctm = liveSvg.getScreenCTM();
      const pxPerMetre = ctm && ctm.a > 0 ? ctm.a : 4;
      TOWN_VIZ_STATE.panX = d.startPanX - dxPx / pxPerMetre;
      TOWN_VIZ_STATE.panY = d.startPanY - dyPx / pxPerMetre;
      townVizApplySvgViewBox();
    });

    window.addEventListener('pointerup', () => {
      const d = TOWN_VIZ_STATE.drag;
      if (!d) return;
      if (d.moved) TOWN_VIZ_STATE.suppressClickUntil = Date.now() + 80;
      TOWN_VIZ_STATE.drag = null;
      const liveVp = document.getElementById('townVizViewport');
      if (liveVp) liveVp.classList.remove('is-dragging');
    });

    window.addEventListener('keydown', evt => {
      if (evt.key === 'Escape' && CURRENT_TAB === 'town-visualizer') {
        if (TOWN_VIZ_STATE.rawJsonOpen) townVizToggleRawJson(false);
        if (TOWN_VIZ_STATE.refModalOpen) townVizToggleRefModal(false);
      }
    });
  }

  svg.addEventListener('click', evt => {
    if (TOWN_VIZ_STATE.suppressClickUntil && Date.now() < TOWN_VIZ_STATE.suppressClickUntil) return;
    const el = evt.target && evt.target.closest && evt.target.closest('[data-tv-kind][data-tv-id]');
    if (!el) return;
    const kind = el.getAttribute('data-tv-kind');
    const id = el.getAttribute('data-tv-id');
    const item = townVizLookupFeature(kind, id);
    if (item) townVizSelectFeature(kind, id, item.title, item.data);
  });

  townVizUpdateScaleBar();
}

function townVizLookupFeature(kind, id) {
  const entry = TOWN_VIZ_STATE.specs[TOWN_VIZ_STATE.selectedTownId];
  const spec = entry && entry.spec;
  if (!spec) return null;
  if (kind === 'hero_fountain' && spec.hero_fountain) {
    return { title: spec.hero_fountain.id || 'Hero Fountain', data: spec.hero_fountain };
  }
  const mapList = {
    district: spec.districts,
    paving_zone: spec.paving_zones,
    stair: spec.stairs,
    dock: spec.docks,
    bridge: spec.bridges,
    waterfall: spec.waterfalls,
    garden_bed: spec.garden_beds,
    building_lot: spec.building_lots,
    market_stall: spec.market_stalls,
    potted_planter: spec.potted_planters,
    garden_bush: spec.garden_bushes,
    garden_tree: spec.garden_trees,
    landmark: spec.landmarks,
    patrol_waypoint: spec.patrol_waypoints,
  };
  const arr = mapList[kind] || [];
  const found = arr.find(x => String(x.id) === String(id));
  if (!found) return null;
  return { title: found.label || found.name || found.id, data: found };
}

function renderTownVizSvgDefs() {
  return `
    <defs>
      <pattern id="tvPatCobble" width="2.4" height="2.4" patternUnits="userSpaceOnUse">
        <rect width="2.4" height="2.4" fill="none" />
        <rect x="0.15" y="0.15" width="0.95" height="0.95" rx="0.2" fill="rgba(255,255,255,0.045)" />
        <rect x="1.25" y="1.25" width="0.9" height="0.9" rx="0.2" fill="rgba(255,255,255,0.035)" />
      </pattern>
      <pattern id="tvPatFlagstone" width="4" height="4" patternUnits="userSpaceOnUse">
        <path d="M0 2 H4 M2 0 V2 M0 4 H4 M4 2 V4" stroke="rgba(255,255,255,0.07)" stroke-width="0.18" fill="none" />
      </pattern>
      <pattern id="tvPatSlate" width="3.2" height="3.2" patternUnits="userSpaceOnUse">
        <path d="M0 1.6 H3.2 M1.6 0 V3.2" stroke="rgba(255,255,255,0.05)" stroke-width="0.15" fill="none" />
      </pattern>
      <pattern id="tvStallRed" width="0.9" height="0.9" patternUnits="userSpaceOnUse">
        <rect width="0.45" height="0.9" fill="#dc2626" />
        <rect x="0.45" width="0.45" height="0.9" fill="#fef2f2" />
      </pattern>
      <pattern id="tvStallBlue" width="0.9" height="0.9" patternUnits="userSpaceOnUse">
        <rect width="0.45" height="0.9" fill="#2563eb" />
        <rect x="0.45" width="0.45" height="0.9" fill="#eff6ff" />
      </pattern>
      <linearGradient id="tvWaterGrad" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stop-color="#0e7490" />
        <stop offset="55%" stop-color="#0284c7" />
        <stop offset="100%" stop-color="#0369a1" />
      </linearGradient>
      <marker id="tvArrowGold" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="3.8" markerHeight="3.8" orient="auto">
        <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#fde047" />
      </marker>
      <marker id="tvArrowCyan" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="3.8" markerHeight="3.8" orient="auto">
        <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#38bdf8" />
      </marker>
      <marker id="tvArrowDoor" viewBox="0 0 10 10" refX="7.5" refY="5" markerWidth="3.2" markerHeight="3.2" orient="auto">
        <path d="M 1 1.8 L 8.5 5 L 1 8.2 z" fill="#fef08a" />
      </marker>
    </defs>
  `;
}

function renderTownVizGrid(box) {
  const xStart = Math.floor((box.cx - box.w * 1.2) / 20) * 20;
  const xEnd = Math.ceil((box.cx + box.w * 1.2) / 20) * 20;
  const zStart = Math.floor((box.cz - box.h * 1.2) / 20) * 20;
  const zEnd = Math.ceil((box.cz + box.h * 1.2) / 20) * 20;
  const lines = [];
  for (let x = xStart; x <= xEnd; x += 20) {
    const axis = x === 0;
    lines.push(`<line x1="${x}" y1="${zStart}" x2="${x}" y2="${zEnd}" stroke="${axis ? 'rgba(245,196,81,0.18)' : 'rgba(148,163,184,0.08)'}" stroke-width="${axis ? 0.3 : 0.16}" />`);
  }
  for (let z = zStart; z <= zEnd; z += 20) {
    const axis = z === 0;
    lines.push(`<line x1="${xStart}" y1="${z}" x2="${xEnd}" y2="${z}" stroke="${axis ? 'rgba(245,196,81,0.18)' : 'rgba(148,163,184,0.08)'}" stroke-width="${axis ? 0.3 : 0.16}" />`);
  }
  return `<g id="tvLayerGrid" pointer-events="none">${lines.join('')}</g>`;
}

function renderTownVizTerrainAndCliffs(spec) {
  const toneFill = {
    meadow_low: '#1f3b2c',
    meadow_mid: '#284a35',
    meadow_high: '#325a3e',
    tier_land: '#152b24',
    tier_river_wade: '#16353a',
    tier_dock: '#213c2f',
    tier_forecourt: '#274634',
    tier_town_lower: '#2f523b',
    tier_terrace: '#3a5d42',
    tier_citadel: '#48595f',
  };
  const toneStroke = {
    meadow_low: 'rgba(134, 239, 172, 0.14)',
    meadow_mid: 'rgba(167, 243, 208, 0.22)',
    meadow_high: 'rgba(209, 250, 229, 0.28)',
    tier_land: 'rgba(103, 232, 249, 0.2)',
    tier_river_wade: 'rgba(56, 189, 248, 0.26)',
    tier_dock: 'rgba(229, 169, 108, 0.24)',
    tier_forecourt: 'rgba(230, 197, 139, 0.28)',
    tier_town_lower: 'rgba(159, 209, 168, 0.3)',
    tier_terrace: 'rgba(224, 208, 155, 0.34)',
    tier_citadel: 'rgba(212, 194, 242, 0.42)',
  };
  const contours = (spec.terrain_contours || []).map(tc => {
    const pts = (tc.polygon || []).map(p => `${p[0]},${p[1]}`).join(' ');
    if (!pts) return '';
    return `<polygon points="${pts}" fill="${toneFill[tc.tone] || '#1f3b2c'}" stroke="${toneStroke[tc.tone] || 'rgba(134,239,172,0.16)'}" stroke-width="0.6" stroke-linejoin="round" pointer-events="none" />`;
  }).join('');

  const ambient = (spec.ambient_trees || []).map(t => {
    const r = Number(t.r || 3.2);
    return `
      <g pointer-events="none" opacity="0.62">
        <circle cx="${Number(t.x) + 0.5}" cy="${Number(t.z) + 0.6}" r="${r}" fill="rgba(0,0,0,0.28)" />
        <circle cx="${t.x}" cy="${t.z}" r="${r}" fill="#2b6b3f" stroke="#529e67" stroke-width="0.28" />
        <circle cx="${(Number(t.x) - r * 0.25).toFixed(1)}" cy="${(Number(t.z) - r * 0.25).toFixed(1)}" r="${(r * 0.45).toFixed(1)}" fill="#86efac" fill-opacity="0.22" />
      </g>`;
  }).join('');

  const hachures = (spec.cliff_edges || []).map(cl => {
    const pts = cl.points || [];
    if (pts.length < 2) return '';
    const linePts = pts.map(p => `${p[0]},${p[1]}`).join(' ');
    const ticks = [];
    for (let i = 0; i < pts.length - 1; i++) {
      const [x0, z0] = pts[i];
      const [x1, z1] = pts[i + 1];
      const dx = x1 - x0;
      const dz = z1 - z0;
      const segLen = Math.hypot(dx, dz);
      if (segLen < 0.8) continue;
      // Normal vector pointing downhill
      let nx = -dz / segLen;
      let nz = dx / segLen;
      const mx = (x0 + x1) * 0.5;
      const mz = (z0 + z1) * 0.5;
      if (cl.side === 'out' && (nx * mx + nz * mz) < 0) {
        nx = -nx;
        nz = -nz;
      } else if (cl.side === 'in' && (nx * mx + nz * mz) > 0) {
        nx = -nx;
        nz = -nz;
      } else if (cl.side === 'down' && nz < 0) {
        nx = -nx;
        nz = -nz;
      }
      const steps = Math.max(1, Math.floor(segLen / 3.2));
      for (let s = 0; s < steps; s++) {
        const u = (s + 0.5) / steps;
        const px = x0 + dx * u;
        const pz = z0 + dz * u;
        const tLen = s % 2 === 0 ? 3.2 : 2.1;
        ticks.push(`<line x1="${px.toFixed(1)}" y1="${pz.toFixed(1)}" x2="${(px + nx * tLen).toFixed(1)}" y2="${(pz + nz * tLen).toFixed(1)}" stroke="#94a3b8" stroke-opacity="0.72" stroke-width="0.45" stroke-linecap="round" />`);
      }
    }
    return `
      <g pointer-events="none">
        <polyline points="${linePts}" fill="none" stroke="#64748b" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
        <polyline points="${linePts}" fill="none" stroke="#cbd5e1" stroke-width="0.55" stroke-linecap="round" stroke-linejoin="round" />
        ${ticks.join('')}
      </g>`;
  }).join('');

  return `<g id="tvLayerTerrain">${contours}${ambient}${hachures}</g>`;
}

function renderTownVizRiverAndDocks(spec) {
  const parts = [];
  for (const poly of [spec.river_polygon || [], ...(spec.water || []).map(w => w.polygon || [])]) {
    if (poly.length < 3) continue;
    const pts = poly.map(p => `${p[0]},${p[1]}`).join(' ');
    const clPts = (spec.river_centerline || []).map(p => `${p[0]},${p[1]}`).join(' ');
    parts.push(`
      <g class="tv-layer-river">
        <polygon points="${pts}" fill="url(#tvWaterGrad)" fill-opacity="0.88" stroke="#7dd3fc" stroke-width="0.75" stroke-linejoin="round" />
        <polygon points="${pts}" fill="none" stroke="rgba(186, 230, 253, 0.28)" stroke-width="2.6" stroke-linejoin="round" />
        ${clPts ? `<polyline points="${clPts}" fill="none" stroke="rgba(224,242,254,0.34)" stroke-width="0.6" stroke-dasharray="4.5 3.5" stroke-linecap="round" />` : ''}
      </g>
    `);
  }

  const streams = (spec.upper_streams || []).map(st => {
    const pts = (st.points || []).map(p => `${p[0]},${p[1]}`).join(' ');
    if (!pts) return '';
    const w = Number(st.width || 6.5);
    return `
      <g pointer-events="none">
        <polyline points="${pts}" fill="none" stroke="#7dd3fc" stroke-width="${(w + 1.2).toFixed(1)}" stroke-linecap="round" stroke-linejoin="round" stroke-opacity="0.5" />
        <polyline points="${pts}" fill="none" stroke="#0284c7" stroke-width="${w.toFixed(1)}" stroke-linecap="round" stroke-linejoin="round" />
        <polyline points="${pts}" fill="none" stroke="#e0f2fe" stroke-width="0.85" stroke-dasharray="2.4 2.0" stroke-opacity="0.7" />
      </g>`;
  }).join('');

  const waterfalls = (spec.waterfalls || []).map(wf => {
    const dx = Number(wf.x_bot) - Number(wf.x_top);
    const dz = Number(wf.z_bot) - Number(wf.z_top);
    const len = Math.max(1, Math.hypot(dx, dz));
    const ux = -dz / len;
    const uz = dx / len;
    const hw = Number(wf.width || 9) / 2;
    const poolR = Number(wf.pool_r || hw * 1.5);
    const p1 = `${(wf.x_top - ux * hw * 0.78).toFixed(2)},${(wf.z_top - uz * hw * 0.78).toFixed(2)}`;
    const p2 = `${(wf.x_top + ux * hw * 0.78).toFixed(2)},${(wf.z_top + uz * hw * 0.78).toFixed(2)}`;
    const p3 = `${(wf.x_bot + ux * hw * 1.15).toFixed(2)},${(wf.z_bot + uz * hw * 1.15).toFixed(2)}`;
    const p4 = `${(wf.x_bot - ux * hw * 1.15).toFixed(2)},${(wf.z_bot - uz * hw * 1.15).toFixed(2)}`;
    return `
      <g class="tv-interactive" data-tv-kind="waterfall" data-tv-id="${escapeHtml(wf.id)}">
        <title>${escapeHtml(wf.label || wf.id)} (y=${wf.y_top}m → ${wf.y_bot}m)</title>
        <circle cx="${wf.x_bot}" cy="${wf.z_bot}" r="${poolR.toFixed(1)}" fill="rgba(186,230,253,0.34)" stroke="#e0f2fe" stroke-width="0.55" stroke-dasharray="2.2 1.4" />
        <circle cx="${wf.x_bot}" cy="${wf.z_bot}" r="${(poolR * 0.56).toFixed(1)}" fill="rgba(240,249,255,0.58)" />
        <polygon points="${p1} ${p2} ${p3} ${p4}" fill="rgba(125,211,252,0.92)" stroke="#f0f9ff" stroke-width="0.55" />
        <line x1="${(wf.x_top - ux * hw * 0.32).toFixed(1)}" y1="${(wf.z_top - uz * hw * 0.32).toFixed(1)}" x2="${(wf.x_bot - ux * hw * 0.45).toFixed(1)}" y2="${(wf.z_bot - uz * hw * 0.45).toFixed(1)}" stroke="#ffffff" stroke-width="1.05" stroke-dasharray="2.2 1.1" />
        <line x1="${wf.x_top}" y1="${wf.z_top}" x2="${wf.x_bot}" y2="${wf.z_bot}" stroke="#ffffff" stroke-width="1.35" stroke-dasharray="2.5 1.0" />
        <line x1="${(wf.x_top + ux * hw * 0.32).toFixed(1)}" y1="${(wf.z_top + uz * hw * 0.32).toFixed(1)}" x2="${(wf.x_bot + ux * hw * 0.45).toFixed(1)}" y2="${(wf.z_bot + uz * hw * 0.45).toFixed(1)}" stroke="#ffffff" stroke-width="1.05" stroke-dasharray="2.2 1.1" />
        <text class="tv-detail-label" x="${wf.x_bot}" y="${(Number(wf.z_bot) + poolR + 3.2).toFixed(1)}" text-anchor="middle" fill="#e0f2fe" font-size="2.2" font-weight="700" stroke="#082f49" stroke-width="0.55" paint-order="stroke">${escapeHtml(wf.label || wf.id)}</text>
      </g>`;
  }).join('');

  const docks = (spec.docks || []).map(d => {
    const x = Math.min(d.x0, d.x1);
    const z = Math.min(d.z0, d.z1);
    const w = Math.abs(d.x1 - d.x0);
    const h = Math.abs(d.z1 - d.z0);
    const planks = [];
    for (let pz = z + 0.9; pz < z + h - 0.4; pz += 0.9) {
      planks.push(`<line x1="${x + 0.2}" y1="${pz.toFixed(2)}" x2="${(x + w - 0.2).toFixed(2)}" y2="${pz.toFixed(2)}" stroke="rgba(67,40,24,0.6)" stroke-width="0.18" />`);
    }
    return `
      <g class="tv-interactive" data-tv-kind="dock" data-tv-id="${escapeHtml(d.id)}">
        <title>${escapeHtml(d.id)} (y=${d.y}m)</title>
        <rect x="${x}" y="${z}" width="${w}" height="${h}" rx="0.4" fill="#926239" stroke="#e6ba86" stroke-width="0.45" />
        ${planks.join('')}
      </g>
    `;
  }).join('');

  return parts.join('') + (streams ? `<g id="tvLayerStreams">${streams}</g>` : '') + (waterfalls ? `<g id="tvLayerWaterfalls">${waterfalls}</g>` : '') + (docks ? `<g id="tvLayerDocks">${docks}</g>` : '');
}

function renderTownVizBridges(spec) {
  const bridges = (spec.bridges || []).map(br => {
    const dx = Number(br.x1) - Number(br.x0);
    const dz = Number(br.z1) - Number(br.z0);
    const len = Math.max(1, Math.hypot(dx, dz));
    let ang = Math.atan2(dz, dx) * 180 / Math.PI;
    if (ang > 90) ang -= 180;
    else if (ang < -90) ang += 180;
    const w = Number(br.width || 7);
    const cx = (Number(br.x0) + Number(br.x1)) / 2;
    const cz = (Number(br.z0) + Number(br.z1)) / 2;
    return `
      <g class="tv-interactive" data-tv-kind="bridge" data-tv-id="${escapeHtml(br.id)}" transform="translate(${cx.toFixed(2)},${cz.toFixed(2)}) rotate(${ang.toFixed(1)})">
        <title>${escapeHtml(br.label || br.id)} (${len.toFixed(1)}m × ${w}m)</title>
        <rect x="${(-len / 2).toFixed(2)}" y="${(-w / 2 + 0.5).toFixed(2)}" width="${len.toFixed(2)}" height="${w.toFixed(2)}" rx="0.5" fill="rgba(0,0,0,0.4)" />
        <rect x="${(-len / 2).toFixed(2)}" y="${(-w / 2).toFixed(2)}" width="${len.toFixed(2)}" height="${w.toFixed(2)}" rx="0.4" fill="#c7b89e" stroke="#f5ebd6" stroke-width="0.55" />
        <line x1="${(-len / 2).toFixed(2)}" y1="${(-w / 2 + 0.75).toFixed(2)}" x2="${(len / 2).toFixed(2)}" y2="${(-w / 2 + 0.75).toFixed(2)}" stroke="#57534e" stroke-width="0.6" />
        <line x1="${(-len / 2).toFixed(2)}" y1="${(w / 2 - 0.75).toFixed(2)}" x2="${(len / 2).toFixed(2)}" y2="${(w / 2 - 0.75).toFixed(2)}" stroke="#57534e" stroke-width="0.6" />
        <line x1="${(-len / 2 + 1.2).toFixed(2)}" y1="0" x2="${(len / 2 - 1.2).toFixed(2)}" y2="0" stroke="rgba(255,255,255,0.42)" stroke-width="0.35" stroke-dasharray="1.8 1.4" />
        <text class="tv-detail-label" x="0" y="${(-w / 2 - 1.2).toFixed(1)}" text-anchor="middle" fill="#fef3c7" font-size="2.1" font-weight="700" stroke="#1c1917" stroke-width="0.5" paint-order="stroke">${escapeHtml(br.label || br.id)}</text>
      </g>`;
  }).join('');
  return bridges ? `<g id="tvLayerBridges">${bridges}</g>` : '';
}

function renderTownVizPaving(spec) {
  const patMap = {
    promenade_cobble: 'url(#tvPatCobble)',
    market_cobble: 'url(#tvPatCobble)',
    plaza_flagstone: 'url(#tvPatFlagstone)',
    terrace_slate: 'url(#tvPatSlate)',
    river_wade_stone: 'url(#tvPatCobble)',
    dock_timber: 'url(#tvPatSlate)',
    forecourt_cobble: 'url(#tvPatCobble)',
    town_flagstone: 'url(#tvPatFlagstone)',
    citadel_marble: 'url(#tvPatFlagstone)',
  };
  const zones = (spec.paving_zones || []).map(p => {
    const st = townVizPavingStyle(p);
    const pat = patMap[p.style] || 'url(#tvPatFlagstone)';
    const isPlaza = p.id === 'central_compass_plaza';
    const tierSuffix = p.elevation_tier ? ` · ${p.elevation_tier}` : '';
    if (Array.isArray(p.polygon) && p.polygon.length >= 3) {
      const pts = p.polygon.map(pt => `${pt[0]},${pt[1]}`).join(' ');
      const cx = p.polygon.reduce((a, pt) => a + Number(pt[0]), 0) / p.polygon.length;
      const cz = p.polygon.reduce((a, pt) => a + Number(pt[1]), 0) / p.polygon.length;
      return `
        <g class="tv-interactive" data-tv-kind="paving_zone" data-tv-id="${escapeHtml(p.id)}">
          <title>${escapeHtml(p.id)} · y=${Number(p.y).toFixed(1)}m${escapeHtml(tierSuffix)}</title>
          <polygon points="${pts}" fill="${isPlaza ? '#b8a98e' : st.fill}" stroke="${isPlaza ? '#e8dcc4' : st.stroke}" stroke-width="${isPlaza ? 0.6 : 0.5}" stroke-linejoin="round" />
          <polygon points="${pts}" fill="${pat}" pointer-events="none" />
          ${isPlaza ? `
            <circle cx="0" cy="0" r="9.4" fill="none" stroke="rgba(255,248,225,0.45)" stroke-width="0.45" pointer-events="none" />
            <path d="M -9.2 0 L 9.2 0 M 0 -9.2 L 0 9.2 M -6.5 -6.5 L 6.5 6.5 M -6.5 6.5 L 6.5 -6.5" stroke="rgba(255,248,225,0.34)" stroke-width="0.32" pointer-events="none" />
          ` : `<text class="tv-detail-label" x="${cx.toFixed(1)}" y="${(cz + 1.0).toFixed(1)}" text-anchor="middle" fill="rgba(241,245,249,0.78)" font-size="1.8" font-weight="700" font-family="monospace">y=${Number(p.y).toFixed(1)}m</text>`}
        </g>`;
    }
    const x = Math.min(p.x0, p.x1);
    const z = Math.min(p.z0, p.z1);
    const w = Math.abs(p.x1 - p.x0);
    const h = Math.abs(p.z1 - p.z0);
    return `
      <g class="tv-interactive" data-tv-kind="paving_zone" data-tv-id="${escapeHtml(p.id)}">
        <rect x="${x}" y="${z}" width="${w}" height="${h}" rx="0.6" fill="${st.fill}" stroke="${st.stroke}" stroke-width="0.42" />
        <rect x="${x}" y="${z}" width="${w}" height="${h}" rx="0.6" fill="${pat}" pointer-events="none" />
      </g>`;
  }).join('');

  const roads = (spec.roads || []).map(rd => {
    const pts = (rd.points || []).map(pt => `${pt[0]},${pt[1]}`).join(' ');
    if (!pts) return '';
    const tag = rd.closed ? 'polygon' : 'polyline';
    const w = Number(rd.width || 5.4);
    const col = rd.kind === 'royal' ? '#dfd0b3' : rd.kind === 'main' ? '#cfc0a5' : rd.kind === 'ring' ? '#bfb096' : '#ada089';
    return `
      <g pointer-events="none">
        <${tag} points="${pts}" fill="none" stroke="rgba(24,31,38,0.68)" stroke-width="${(w + 1.1).toFixed(1)}" stroke-linecap="round" stroke-linejoin="round" />
        <${tag} points="${pts}" fill="none" stroke="${col}" stroke-opacity="0.92" stroke-width="${w.toFixed(1)}" stroke-linecap="round" stroke-linejoin="round" />
      </g>`;
  }).join('');

  const terraceWalls = (spec.terrace_walls || []).map(tw => {
    const pts = (tw.points || []).map(pt => `${pt[0]},${pt[1]}`).join(' ');
    if (!pts) return '';
    const isCitadel = String(tw.id || '').includes('citadel');
    return `
      <g pointer-events="none">
        <polyline points="${pts}" fill="none" stroke="#1e293b" stroke-width="${isCitadel ? 2.5 : 1.5}" stroke-linecap="round" stroke-linejoin="round" />
        <polyline points="${pts}" fill="none" stroke="${isCitadel ? '#e2e8f0' : '#cbd5e1'}" stroke-width="${isCitadel ? 1.35 : 0.78}" stroke-dasharray="${isCitadel ? '2.2 0.9' : 'none'}" stroke-linecap="round" stroke-linejoin="round" />
      </g>`;
  }).join('');

  const walls = (spec.city_walls || []).map(wl => {
    const pts = (wl.points || []).map(pt => `${pt[0]},${pt[1]}`).join(' ');
    if (!pts) return '';
    return `
      <g pointer-events="none">
        <polyline points="${pts}" fill="none" stroke="#0f172a" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round" />
        <polyline points="${pts}" fill="none" stroke="#94a3b8" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" />
        <polyline points="${pts}" fill="none" stroke="#f1f5f9" stroke-width="1.15" stroke-dasharray="2.4 1.3" stroke-linecap="round" stroke-linejoin="round" />
      </g>`;
  }).join('');

  const towers = (spec.wall_towers || []).map(tw =>
    `<circle cx="${tw.x}" cy="${tw.z}" r="${Number(tw.radius || 1.75)}" fill="#475569" stroke="#e2e8f0" stroke-width="0.4" pointer-events="none" />`
  ).join('');

  return `<g id="tvLayerPaving">${zones}${roads}${terraceWalls}${walls}${towers}</g>`;
}

function renderTownVizDistrictGlyph(icon) {
  if (icon === 'compass') {
    return `<polygon points="0,-3.0 0.85,-0.85 3.0,0 0.85,0.85 0,3.0 -0.85,0.85 -3.0,0 -0.85,-0.85" fill="#fef3c7" />`;
  }
  if (icon === 'bell') {
    return `<path d="M 0,-2.6 C -1.4,-2.6 -2.0,-1.4 -2.0,0.4 L -2.6,1.6 L 2.6,1.6 L 2.0,0.4 C 2.0,-1.4 1.4,-2.6 0,-2.6 Z M -0.7,1.9 A 0.7,0.7 0 0,0 0.7,1.9 Z" fill="#fef3c7" />`;
  }
  if (icon === 'hammer') {
    return `<path d="M -2.3,-1.2 L -0.4,-2.6 L 0.9,-1.3 L -0.2,-0.2 L 2.2,2.1 L 1.3,2.9 L -1.1,0.6 L -1.9,1.2 Z" fill="#fef3c7" />`;
  }
  if (icon === 'scales') {
    return `<path d="M 0,-2.5 V 2.3 M -2.3,-1.4 H 2.3 M -1.6,2.3 H 1.6 M -2.4,-1.4 L -3.0,0.5 H -1.4 Z M 2.4,-1.4 L 1.4,0.5 H 3.0 Z" fill="none" stroke="#fef3c7" stroke-width="0.52" stroke-linecap="round" stroke-linejoin="round" />`;
  }
  if (icon === 'guild' || icon === 'shield') {
    return `<circle cx="0" cy="-1.2" r="0.85" fill="#fef3c7" /><circle cx="-1.7" cy="-0.6" r="0.65" fill="#fef3c7" /><circle cx="1.7" cy="-0.6" r="0.65" fill="#fef3c7" /><path d="M -1.3,1.8 C -1.3,0.4 1.3,0.4 1.3,1.8 Z M -2.8,1.8 C -2.8,0.8 -1.2,0.8 -1.2,1.8 Z M 1.2,1.8 C 1.2,0.8 2.8,0.8 2.8,1.8 Z" fill="#fef3c7" />`;
  }
  if (icon === 'tree') {
    return `<circle cx="0" cy="-1.2" r="1.45" fill="#fef3c7" /><circle cx="-1.1" cy="-0.2" r="1.05" fill="#fef3c7" /><circle cx="1.1" cy="-0.2" r="1.05" fill="#fef3c7" /><rect x="-0.4" y="0.6" width="0.8" height="2.0" fill="#fef3c7" />`;
  }
  if (icon === 'bed') {
    return `<path d="M -2.5,1.6 V -1.6 M 2.5,1.6 V -0.4 M -2.5,0.6 H 2.5 M -1.7,-0.4 H -0.3 V 0.4 H -1.7 Z M 0.1,-0.3 H 2.1 V 0.4 H 0.1 Z" fill="#fef3c7" stroke="#fef3c7" stroke-width="0.45" stroke-linecap="round" />`;
  }
  return `<path d="M 0,-2.3 V 2.1 M -1.6,-1.1 H 1.6 M -2.3,0.8 C -1.6,2.3 1.6,2.3 2.3,0.8" fill="none" stroke="#fef3c7" stroke-width="0.58" stroke-linecap="round" />`;
}

function renderTownVizDistricts(spec) {
  const items = (spec.districts || []).map(d => {
    const bp = Array.isArray(d.badge_pos) ? d.badge_pos : (Array.isArray(d.center) ? d.center : [0, 0]);
    const bx = Number(bp[0] || 0);
    const bz = Number(bp[1] || 0);
    const col = d.color || '#e5a93c';
    const isCenter = d.id === 'central_plaza';
    const rBadge = isCenter ? 4.4 : 4.9;
    return `
      <g class="tv-interactive" data-tv-kind="district" data-tv-id="${escapeHtml(d.id)}" transform="translate(${bx}, ${bz})">
        <title>${escapeHtml(d.name || d.id)}${d.name_th ? ' · ' + escapeHtml(d.name_th) : ''} (y=${d.elevation_m}m)</title>
        <circle cx="0.35" cy="0.55" r="${rBadge}" fill="rgba(0,0,0,0.45)" pointer-events="none" />
        <circle cx="0" cy="0" r="${rBadge}" fill="#5c4218" fill-opacity="0.93" stroke="#fef3c7" stroke-width="0.65" />
        <circle cx="0" cy="0" r="${(rBadge - 0.72).toFixed(2)}" fill="none" stroke="${escapeHtml(col)}" stroke-opacity="0.85" stroke-width="0.35" />
        ${renderTownVizDistrictGlyph(d.icon)}
        <g class="tv-detail-label" transform="translate(0, ${(rBadge + 2.9).toFixed(1)})">
          <rect x="-15" y="-1.8" width="30" height="3.2" rx="1.0" fill="rgba(8,14,24,0.9)" stroke="${escapeHtml(col)}" stroke-width="0.28" />
          <text x="0" y="0.45" text-anchor="middle" fill="#f8fafc" font-size="1.8" font-weight="700">${escapeHtml(d.name || d.id)}</text>
        </g>
      </g>
    `;
  }).join('');
  return `<g id="tvLayerDistricts">${items}</g>`;
}

function renderTownVizStairs(spec) {
  const items = (spec.stairs || []).map(s => {
    const w = Number(s.width || 4);
    const isRamp = s.kind === 'ramp';
    const steps = isRamp ? 1 : Math.max(2, Math.min(24, Number(s.steps || 12)));
    if (Number.isFinite(Number(s.x_bot)) && Number.isFinite(Number(s.z_bot)) && Number.isFinite(Number(s.x_top)) && Number.isFinite(Number(s.z_top))) {
      const xb = Number(s.x_bot), zb = Number(s.z_bot), xt = Number(s.x_top), zt = Number(s.z_top);
      const dx = xt - xb, dz = zt - zb;
      const len = Math.max(0.8, Math.hypot(dx, dz));
      const ang = Math.atan2(dz, dx) * 180 / Math.PI;
      const cx = (xb + xt) / 2, cz = (zb + zt) / 2;
      const treads = [];
      for (let i = 1; i < steps; i++) {
        const lx = -len / 2 + (len * i) / steps;
        treads.push(`<line x1="${lx.toFixed(2)}" y1="${(-w / 2).toFixed(2)}" x2="${lx.toFixed(2)}" y2="${(w / 2).toFixed(2)}" stroke="rgba(254,243,199,0.58)" stroke-width="0.16" />`);
      }
      return `
        <g class="tv-interactive" data-tv-kind="stair" data-tv-id="${escapeHtml(s.id)}" transform="translate(${cx.toFixed(2)},${cz.toFixed(2)}) rotate(${ang.toFixed(1)})">
          <title>${escapeHtml(s.id)} (${s.y_bot}m → ${s.y_top}m${isRamp ? ' · ramp' : ` · ${steps} steps`})</title>
          <rect x="${(-len / 2).toFixed(2)}" y="${(-w / 2).toFixed(2)}" width="${len.toFixed(2)}" height="${w.toFixed(2)}" rx="0.25" fill="#7c7366" stroke="#fde047" stroke-width="0.32" />
          ${treads.join('')}
          <line x1="${(-len / 2 + 0.6).toFixed(2)}" y1="0" x2="${(len / 2 - 0.6).toFixed(2)}" y2="0" stroke="#fde047" stroke-width="0.48" marker-end="url(#tvArrowGold)" />
        </g>`;
    }
    return '';
  }).join('');
  return `<g id="tvLayerStairs">${items}</g>`;
}

function renderTownVizGardens(spec) {
  const beds = (spec.garden_beds || []).map(b => {
    if (Array.isArray(b.polygon) && b.polygon.length >= 3) {
      const [cx, cz] = townVizCentroid(b.polygon);
      return `
      <g class="tv-interactive" data-tv-kind="garden_bed" data-tv-id="${escapeHtml(b.id)}">
        <title>${escapeHtml(b.label || b.id)}</title>
        <polygon points="${townVizPolyPoints(b.polygon)}" fill="#2c5231" stroke="#8fb880" stroke-width="0.45" stroke-linejoin="round" />
        <text class="tv-detail-label" x="${cx.toFixed(1)}" y="${(cz + 0.4).toFixed(1)}" text-anchor="middle" fill="#bbf7d0" font-size="1.1" font-weight="700">${escapeHtml(b.label || b.id)}</text>
      </g>
    `;
    }
    const x = Math.min(b.x0, b.x1);
    const z = Math.min(b.z0, b.z1);
    const w = Math.abs(b.x1 - b.x0);
    const h = Math.abs(b.z1 - b.z0);
    return `
      <g class="tv-interactive" data-tv-kind="garden_bed" data-tv-id="${escapeHtml(b.id)}">
        <title>${escapeHtml(b.label || b.id)}</title>
        <rect x="${x}" y="${z}" width="${w}" height="${h}" rx="1.4" fill="#2c5231" stroke="#8fb880" stroke-width="0.45" />
        <rect x="${x + 0.55}" y="${z + 0.55}" width="${Math.max(0.2, w - 1.1)}" height="${Math.max(0.2, h - 1.1)}" rx="1.0" fill="none" stroke="rgba(187,247,208,0.28)" stroke-width="0.18" stroke-dasharray="1.0 0.7" />
      </g>
    `;
  }).join('');

  const bushes = (spec.garden_bushes || []).map(bu => {
    const r = 0.9 * Number(bu.scale || 1);
    const isBlossom = bu.type === 'blossom';
    const fill = isBlossom ? '#f472b6' : '#22c55e';
    const stroke = isBlossom ? '#fce7f3' : '#bbf7d0';
    return `
      <g class="tv-interactive" data-tv-kind="garden_bush" data-tv-id="${escapeHtml(bu.id)}">
        <circle cx="${bu.x}" cy="${bu.z}" r="${r.toFixed(2)}" fill="${fill}" fill-opacity="0.88" stroke="${stroke}" stroke-width="0.22" />
      </g>
    `;
  }).join('');

  const trees = (spec.garden_trees || []).map(tr => {
    const r = 2.15 * Number(tr.scale || 1);
    const isBlossom = tr.type === 'blossom';
    const crown = isBlossom ? '#f472b6' : '#2ea043';
    const hi = isBlossom ? '#fbcfe8' : '#86efac';
    return `
      <g class="tv-interactive" data-tv-kind="garden_tree" data-tv-id="${escapeHtml(tr.id)}">
        <title>${escapeHtml(tr.id)}</title>
        <circle cx="${Number(tr.x) + 0.4}" cy="${Number(tr.z) + 0.5}" r="${r.toFixed(2)}" fill="rgba(0,0,0,0.36)" pointer-events="none" />
        <circle cx="${tr.x}" cy="${tr.z}" r="${r.toFixed(2)}" fill="${crown}" fill-opacity="0.9" stroke="${hi}" stroke-width="0.32" />
        <circle cx="${(Number(tr.x) - r * 0.24).toFixed(2)}" cy="${(Number(tr.z) - r * 0.24).toFixed(2)}" r="${(r * 0.45).toFixed(2)}" fill="${hi}" fill-opacity="0.38" pointer-events="none" />
      </g>
    `;
  }).join('');

  return `<g id="tvLayerGardens">${beds}${bushes}${trees}</g>`;
}

function renderTownVizSanctuaryRoof(w, d, st) {
  const hw = w / 2;
  const hd = d / 2;
  return `
    <rect x="${(-hw + 0.55).toFixed(2)}" y="${(-hd + 0.65).toFixed(2)}" width="${w.toFixed(2)}" height="${d.toFixed(2)}" rx="0.7" fill="rgba(0,0,0,0.48)" pointer-events="none" />
    <rect class="tv-lot__body" x="${(-hw).toFixed(2)}" y="${(-hd * 0.86).toFixed(2)}" width="${w.toFixed(2)}" height="${(d * 0.72).toFixed(2)}" rx="0.6" fill="${st.roofDark}" stroke="${st.stroke}" stroke-width="0.45" />
    <rect x="${(-hw * 0.58).toFixed(2)}" y="${(-hd).toFixed(2)}" width="${(w * 0.58).toFixed(2)}" height="${d.toFixed(2)}" rx="0.5" fill="${st.roofLight}" stroke="${st.stroke}" stroke-width="0.42" />
    <circle cx="0" cy="-0.4" r="${(Math.min(hw, hd) * 0.56).toFixed(2)}" fill="#eab308" stroke="#fef9c3" stroke-width="0.45" />
    <circle cx="0" cy="-0.4" r="${(Math.min(hw, hd) * 0.28).toFixed(2)}" fill="#b45309" stroke="#fef08a" stroke-width="0.3" />
    <rect x="-2.1" y="${(hd - 1.1).toFixed(2)}" width="4.2" height="1.35" rx="0.25" fill="#fef3c7" stroke="#92400e" stroke-width="0.25" />
  `;
}

function townVizPolyPoints(poly) {
  return poly.map(pt => `${pt[0]},${pt[1]}`).join(' ');
}

function townVizCentroid(poly) {
  return [0, 1].map(i => poly.reduce((a, pt) => a + Number(pt[i]), 0) / poly.length);
}

function renderTownVizBuildingLots(spec) {
  const apronDepth = Number((spec.scale_contract && spec.scale_contract.min_door_apron_width_m) || 3.5);
  const lots = (spec.building_lots || []).map(lot => {
    if (Array.isArray(lot.polygon) && lot.polygon.length >= 3) {
      const st = TOWN_VIZ_SCALE_CLASS_STYLE['1F'];
      const [cx, cz] = townVizCentroid(lot.polygon);
      return `
      <g class="tv-lot tv-interactive" data-tv-kind="building_lot" data-tv-id="${escapeHtml(lot.id)}">
        <title>${escapeHtml(lot.id)} · ${escapeHtml(lot.district || '')} · y=${lot.y}m</title>
        <polygon class="tv-lot__body" points="${townVizPolyPoints(lot.polygon)}" fill="${st.roofDark}" stroke="${st.stroke}" stroke-width="0.4" stroke-linejoin="round" />
        <text class="tv-detail-label" x="${cx.toFixed(1)}" y="${(cz + 0.45).toFixed(1)}" text-anchor="middle" fill="#ffffff" font-size="1.35" font-weight="700" stroke="rgba(15,23,42,0.88)" stroke-width="0.36" paint-order="stroke">${escapeHtml(townVizShortLotLabel(lot.id))}</text>
      </g>
    `;
    }
    const size = lot.size || [7.2, 8, 5.8];
    const w = Number(size[0] || 7.2);
    const d = Number(size[2] || 5.8);
    const yaw = Number(lot.yaw_deg || 0);
    const doorZ = Number(lot.door_local_z != null ? lot.door_local_z : d / 2);
    const st = TOWN_VIZ_SCALE_CLASS_STYLE[lot.scale_class] || TOWN_VIZ_SCALE_CLASS_STYLE['1F'];
    const apronW = Math.min(w, 4.0);
    const shortName = townVizShortLotLabel(lot.id);
    const isSanctuary = lot.scale_class === 'Landmark';

    const roofSvg = isSanctuary
      ? renderTownVizSanctuaryRoof(w, d, st)
      : `
        <rect x="${(-w / 2 + 0.45).toFixed(2)}" y="${(-d / 2 + 0.55).toFixed(2)}" width="${w.toFixed(2)}" height="${d.toFixed(2)}" rx="0.45" fill="rgba(0,0,0,0.4)" pointer-events="none" />
        <rect class="tv-lot__body" x="${(-w / 2).toFixed(2)}" y="${(-d / 2).toFixed(2)}" width="${w.toFixed(2)}" height="${d.toFixed(2)}" rx="0.4" fill="${st.roofDark}" stroke="${st.stroke}" stroke-width="0.36" />
        <rect x="${(-w / 2 + 0.18).toFixed(2)}" y="${(-d / 2 + 0.18).toFixed(2)}" width="${(w - 0.36).toFixed(2)}" height="${(d / 2 - 0.18).toFixed(2)}" rx="0.25" fill="${st.roofLight}" pointer-events="none" />
        <line x1="${(-w / 2 + 0.45).toFixed(2)}" y1="0" x2="${(w / 2 - 0.45).toFixed(2)}" y2="0" stroke="rgba(255,248,230,0.52)" stroke-width="0.32" pointer-events="none" />
        <rect x="-1.0" y="${(doorZ - 0.32).toFixed(2)}" width="2.0" height="0.64" rx="0.18" fill="#fde047" stroke="#451a03" stroke-width="0.14" pointer-events="none" />
        <line x1="0" y1="${doorZ.toFixed(2)}" x2="0" y2="${(doorZ + 1.85).toFixed(2)}" stroke="#fef08a" stroke-width="0.34" marker-end="url(#tvArrowDoor)" pointer-events="none" />
      `;

    return `
      <g class="tv-lot tv-interactive" data-tv-kind="building_lot" data-tv-id="${escapeHtml(lot.id)}" transform="translate(${lot.x}, ${lot.z}) rotate(${-yaw})">
        <title>${escapeHtml(lot.id)} · ${escapeHtml(lot.scale_class || '')} · ${w}×${d}m · y=${lot.y}m · yaw ${yaw}°</title>
        <rect class="tv-lot__apron" x="${(-apronW / 2).toFixed(2)}" y="${doorZ.toFixed(2)}" width="${apronW.toFixed(2)}" height="${apronDepth.toFixed(2)}" rx="0.35" fill="rgba(56, 189, 248, 0.24)" stroke="#38bdf8" stroke-width="0.28" stroke-dasharray="0.65 0.45" />
        ${roofSvg}
        <g class="tv-detail-label" transform="rotate(${yaw})">
          <text x="0" y="0.45" text-anchor="middle" fill="#ffffff" font-size="1.35" font-weight="700" stroke="rgba(15,23,42,0.88)" stroke-width="0.36" paint-order="stroke">${escapeHtml(shortName)}</text>
        </g>
      </g>
    `;
  }).join('');
  return `<g id="tvLayerLots">${lots}</g>`;
}

function renderTownVizPropsAndFountain(spec) {
  const parts = [];
  const f = spec.hero_fountain;
  if (f && Number.isFinite(Number(f.x)) && Number.isFinite(Number(f.z))) {
    const r = Number((f.size && f.size[0]) || 5.6) / 2;
    const splash = (f.spout_splash_points || []).map(sp => `
      <circle cx="${Number(f.x) + Number(sp[0])}" cy="${Number(f.z) + Number(sp[2])}" r="0.34" fill="#bae6fd" />
    `).join('');
    parts.push(`
      <g class="tv-interactive" data-tv-kind="hero_fountain" data-tv-id="${escapeHtml(f.id || 'hero_fountain')}">
        <title>${escapeHtml(f.id || 'Astrolabe Fountain')} (Live)</title>
        <circle cx="${f.x}" cy="${f.z}" r="${(r + 0.7).toFixed(2)}" fill="rgba(245,196,81,0.18)" stroke="#f5c451" stroke-width="0.35" />
        <circle cx="${f.x}" cy="${f.z}" r="${r.toFixed(2)}" fill="#0284c7" stroke="#fde047" stroke-width="0.45" />
        <circle cx="${f.x}" cy="${f.z}" r="${(r * 0.56).toFixed(2)}" fill="none" stroke="#bae6fd" stroke-width="0.24" />
        ${splash}
      </g>
    `);
  }

  for (const st of spec.market_stalls || []) {
    const isBlue = String(st.prefab || st.id || '').toLowerCase().includes('blue');
    const pat = isBlue ? 'url(#tvStallBlue)' : 'url(#tvStallRed)';
    const yaw = Number(st.yaw_deg || 0);
    parts.push(`
      <g class="tv-interactive" data-tv-kind="market_stall" data-tv-id="${escapeHtml(st.id)}" transform="translate(${st.x}, ${st.z}) rotate(${-yaw})">
        <title>${escapeHtml(st.id)}</title>
        <rect x="-1.4" y="-0.95" width="2.8" height="1.9" rx="0.22" fill="${pat}" stroke="#f8fafc" stroke-width="0.2" />
      </g>
    `);
  }

  for (const pl of spec.potted_planters || []) {
    parts.push(`
      <g class="tv-interactive" data-tv-kind="potted_planter" data-tv-id="${escapeHtml(pl.id)}">
        <circle cx="${pl.x}" cy="${pl.z}" r="0.65" fill="#78716c" stroke="#d6d3d1" stroke-width="0.16" />
        <circle cx="${pl.x}" cy="${pl.z}" r="0.42" fill="#e879f9" />
      </g>
    `);
  }

  return `<g id="tvLayerProps">${parts.join('')}</g>`;
}

function renderTownVizLandmarks(spec) {
  const [left, right] = spec.masses ? [-6.7, 4.4] : [-4.4, 2.1];
  const items = (spec.landmarks || []).map(lm => {
    const yaw = Number(lm.yaw_deg || 0);
    if (lm.kind === 'gate') {
      return `
        <g class="tv-interactive" data-tv-kind="landmark" data-tv-id="${escapeHtml(lm.id)}" transform="translate(${lm.x}, ${lm.z})">
          <title>${escapeHtml(lm.label || lm.id)} (y=${lm.y}m)</title>
          <g transform="rotate(${-yaw})">
            <rect x="${left}" y="-1.6" width="2.3" height="3.2" rx="0.4" fill="#cbd5e1" stroke="#334155" stroke-width="0.35" />
            <rect x="${right}" y="-1.6" width="2.3" height="3.2" rx="0.4" fill="#cbd5e1" stroke="#334155" stroke-width="0.35" />
          </g>
          <circle cx="0" cy="0" r="3.6" fill="#5c4218" stroke="#fef3c7" stroke-width="0.58" />
          <path d="M -1.7,1.8 V -0.4 A 1.7,1.7 0 0,1 1.7,-0.4 V 1.8 H 0.7 V -0.3 A 0.7,0.7 0 0,0 -0.7,-0.3 V 1.8 Z" fill="#fef3c7" />
          <g class="tv-detail-label" transform="translate(0, -5.6)">
            <rect x="-12" y="-1.6" width="24" height="3.0" rx="0.8" fill="rgba(8,14,24,0.9)" stroke="#f59e0b" stroke-width="0.25" />
            <text x="0" y="0.45" text-anchor="middle" fill="#fef3c7" font-size="1.65" font-weight="700">${escapeHtml(lm.label || lm.id)}</text>
          </g>
        </g>`;
    }
    return '';
  }).join('');
  return `<g id="tvLayerLandmarks">${items}</g>`;
}

function renderTownVizPatrol(spec) {
  const wps = spec.patrol_waypoints || [];
  if (!wps.length) return '';
  const pts = wps.map(w => `${w.x},${w.z}`).join(' ');
  const nodes = wps.map((w, idx) => {
    const num = String(idx + 1).padStart(2, '0');
    return `
      <g class="tv-interactive" data-tv-kind="patrol_waypoint" data-tv-id="${escapeHtml(w.id)}">
        <title>${escapeHtml(w.id)}</title>
        <circle cx="${w.x}" cy="${w.z}" r="1.1" fill="#0f172a" stroke="#38bdf8" stroke-width="0.32" />
        <text x="${w.x}" y="${Number(w.z) + 0.4}" text-anchor="middle" fill="#7dd3fc" font-size="1.0" font-weight="800" font-family="monospace" pointer-events="none">${num}</text>
      </g>
    `;
  }).join('');
  return `
    <g id="tvLayerPatrol">
      <polyline points="${pts}" fill="none" stroke="rgba(56,189,248,0.72)" stroke-width="0.48" stroke-dasharray="1.8 1.1" stroke-linejoin="round" marker-mid="url(#tvArrowCyan)" />
      ${nodes}
    </g>
  `;
}

function renderTownVizSpawn(spec) {
  const sp = spec.player_spawn;
  if (!sp || !Number.isFinite(Number(sp.x)) || !Number.isFinite(Number(sp.z))) return '';
  const yaw = Number(sp.yaw_deg || 0);
  return `
    <g transform="translate(${sp.x}, ${sp.z}) rotate(${-yaw})" pointer-events="none">
      ${spec.masses ? `<circle cx="0" cy="0" r="7.6" fill="none" stroke="#4ade80" stroke-width="0.6" stroke-dasharray="1.6 0.9" />
      <polygon points="0,10.2 -1.3,7.4 0,8.1 1.3,7.4" fill="#4ade80" />` : `<circle cx="0" cy="0" r="1.6" fill="rgba(34,197,94,0.3)" stroke="#4ade80" stroke-width="0.34" />
      <polygon points="0,1.3 -0.75,-0.85 0,-0.28 0.75,-0.85" fill="#4ade80" />`}
    </g>
  `;
}

function renderTownVizInspectorBody() {
  const sel = TOWN_VIZ_STATE.selectedFeature;
  if (!sel) {
    return `
      <div style="font-size:11.5px;color:var(--joy-text-secondary);line-height:1.45">
        Click any <strong>Building</strong>, <strong>District Badge</strong>, <strong>Gate</strong>, <strong>Bridge</strong>, <strong>Waterfall</strong>, or <strong>Stair</strong> to inspect exact metres-v1 coordinates. Zoom ≥ 1.85× (or toggle <em>All Labels</em>) to show every lot name.
      </div>
    `;
  }
  const d = sel.data || {};
  const rows = [
    ['Type', sel.kind.replace(/_/g, ' ')],
    ['ID', d.id || sel.id],
  ];
  if (d.district) rows.push(['District', d.district]);
  if (d.scale_class) rows.push(['Scale Class', d.scale_class]);
  if (Array.isArray(d.size)) rows.push(['Size (W×H×D)', `${d.size.join(' × ')} m`]);
  if (Number.isFinite(Number(d.x)) && Number.isFinite(Number(d.z))) {
    const yStr = Number.isFinite(Number(d.y)) ? `, y=${Number(d.y).toFixed(2)}m` : '';
    rows.push(['Pos (X, Z)', `(${Number(d.x).toFixed(2)}m, ${Number(d.z).toFixed(2)}m${yStr})`]);
  }
  if (Number.isFinite(Number(d.x_top)) && Number.isFinite(Number(d.x_bot))) {
    rows.push(['Span', `(${d.x_top},${d.z_top}) → (${d.x_bot},${d.z_bot}) · y=${d.y_top}m→${d.y_bot}m`]);
  }
  if (Number.isFinite(Number(d.x0)) && Number.isFinite(Number(d.x1)) && Number.isFinite(Number(d.z0))) {
    rows.push(['Bounds', `[${d.x0}..${d.x1}] × [${d.z0}..${d.z1}] m`]);
    if (Number.isFinite(Number(d.y))) rows.push(['Elevation', `${Number(d.y).toFixed(2)} m`]);
  }
  if (Number.isFinite(Number(d.yaw_deg))) rows.push(['Yaw', `${Number(d.yaw_deg).toFixed(1)}°`]);
  if (d.front_road) rows.push(['Front Road', d.front_road]);
  if (d.prefab) rows.push(['Prefab', d.prefab]);
  if (Number.isFinite(Number(d.steps))) rows.push(['Stairs', `${d.steps} steps (${d.y_bot}m → ${d.y_top}m)`]);
  if (d.name_th) rows.push(['Thai Name', d.name_th]);
  if (d.summary) rows.push(['Summary', d.summary]);

  const townEv = (TOWN_VIZ_STATE.specs[TOWN_VIZ_STATE.selectedTownId] || {}).evidence;
  const layerPath = townEv && townEv.layers && townEv.layers[`${sel.kind}s`];
  const evRef = { path: layerPath || (townEv && townEv.canonical_path) || '', recordId: d.id || sel.id, layer: layerPath ? `${sel.kind}s` : sel.kind };
  const artifactSha = Object.fromEntries(((townEv && townEv.artifacts) || []).map(a => [a.path, { sha256: a.sha256 }]));
  return `
    <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
      <strong style="font-size:13px;color:var(--joy-text-primary)">${escapeHtml(sel.title)}</strong>
      <span class="joy-badge joy-badge--brand joy-badge--sm">${escapeHtml(sel.kind)}</span>
    </div>
    <dl class="tv-inspector-kv">
      ${rows.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(String(v))}</dd>`).join('')}
    </dl>
    ${renderEvidenceBlock(evidenceForRef(evRef, artifactSha, townEv), { cls: 'tv-inspector-evidence', ref: evRef })}
  `;
}

function renderTownVizRawModal(entry) {
  if (!TOWN_VIZ_STATE.rawJsonOpen || !entry) return '';
  return `
    <div class="tv-modal-backdrop" id="townVizJsonModal" onclick="if(event.target===this)townVizToggleRawJson(false)">
      <div class="tv-modal" role="dialog" aria-modal="true" aria-label="Town Masterplan Raw JSON">
        <div class="tv-modal__head">
          <div>
            <strong style="font-size:14px">${escapeHtml(entry.spec.name || TOWN_VIZ_STATE.selectedTownId)}</strong>
            <span class="mono" style="margin-left:8px;font-size:11.5px;color:var(--joy-text-secondary)">${escapeHtml(entry.source_path)}</span>
          </div>
          <div style="display:flex;gap:8px">
            <button type="button" id="townVizCopyBtn" class="joy-button joy-button--outline joy-button--sm" onclick="townVizCopyRawJson()">${TOWN_VIZ_STATE.copiedJson ? 'Copied!' : 'Copy JSON'}</button>
            <button type="button" class="joy-button joy-button--solid joy-button--sm" onclick="townVizDownloadJson()">Download JSON</button>
            <button type="button" class="joy-button joy-button--ghost joy-button--sm" onclick="townVizToggleRawJson(false)">Close</button>
          </div>
        </div>
        <pre class="tv-modal__body">${escapeHtml(JSON.stringify(entry.plan || entry.spec, null, 2))}</pre>
      </div>
    </div>
  `;
}

function renderTownVizRefModal(spec) {
  if (!TOWN_VIZ_STATE.refModalOpen || !spec || !spec.ref_image) return '';
  return `
    <div class="tv-modal-backdrop" id="townVizRefModal" onclick="if(event.target===this)townVizToggleRefModal(false)">
      <div class="tv-modal" role="dialog" aria-modal="true" aria-label="Concept Reference Aerial Map">
        <div class="tv-modal__head">
          <div>
            <strong style="font-size:14px">Concept Reference · ref_10 Circular Town Aerial</strong>
            <span class="mono" style="margin-left:8px;font-size:11.5px;color:var(--joy-text-secondary)">1:1 Canonical Target</span>
          </div>
          <button type="button" class="joy-button joy-button--ghost joy-button--sm" onclick="townVizToggleRefModal(false)">Close</button>
        </div>
        <div class="tv-ref-modal-img-wrap">
          <img src="/api/town-maps/${encodeURIComponent(TOWN_VIZ_STATE.selectedTownId)}/ref" alt="Enlarged ref_10 circular town aerial map" />
        </div>
      </div>
    </div>
  `;
}

async function renderTownMapVisualizer(main) {
  ensureTownVizStyles();
  if (!TOWN_VIZ_STATE.towns && !TOWN_VIZ_STATE.loading && !TOWN_VIZ_STATE.error) {
    main.innerHTML = '<div class="empty-state"><p>Loading town masterplans…</p></div>';
    await townVizEnsureLoaded();
    if (CURRENT_TAB !== 'town-visualizer') return;
  }

  if (TOWN_VIZ_STATE.error) {
    main.innerHTML = `
      <div class="empty-state">
        <p>Could not load town maps: ${escapeHtml(TOWN_VIZ_STATE.error)}</p>
        <button type="button" class="joy-button joy-button--solid joy-button--sm" onclick="TOWN_VIZ_STATE.error='';TOWN_VIZ_STATE.towns=null;render();">Retry</button>
      </div>
    `;
    return;
  }

  const towns = TOWN_VIZ_STATE.towns || [];
  if (!towns.length) {
    main.innerHTML = '<div class="empty-state"><p>No town masterplan JSON files found under game-client/assets/data/towns/.</p></div>';
    return;
  }

  const entry = TOWN_VIZ_STATE.specs[TOWN_VIZ_STATE.selectedTownId];
  if (!entry) {
    main.innerHTML = '<div class="empty-state"><p>Loading town masterplan…</p></div>';
    await townVizEnsureLoaded(TOWN_VIZ_STATE.selectedTownId);
    if (CURRENT_TAB === 'town-visualizer') renderTownMapVisualizer(main);
    return;
  }

  const spec = entry.spec;
  const meta = towns.find(t => t.id === TOWN_VIZ_STATE.selectedTownId) || {};
  const counts = meta.counts || {};
  const elevVals = Object.values(spec.elevations || {}).map(Number).filter(Number.isFinite);
  const elevRange = elevVals.length ? `${Math.min(...elevVals).toFixed(1)}..${Math.max(...elevVals).toFixed(1)}m` : 'n/a';
  const waterfallCount = (spec.waterfalls || []).length;
  const bridgeCount = (spec.bridges || []).length;
  const tierLegend = [...new Map(
    (spec.paving_zones || [])
      .filter(p => p && p.elevation_tier && TOWN_VIZ_TIER_STYLE[p.elevation_tier])
      .sort((a, b) => Number(a.tier_index ?? 0) - Number(b.tier_index ?? 0))
      .map(p => [p.elevation_tier, TOWN_VIZ_TIER_STYLE[p.elevation_tier]])
  ).values()];
  const L = TOWN_VIZ_STATE.layers;
  const svgClass = `tv-svg${TOWN_VIZ_STATE.zoom >= 1.85 ? ' tv-show-details' : ''}${L.labels ? ' tv-force-labels' : ''}`;

  main.innerHTML = `
    <div class="tv-root">
      <div class="tv-header">
        <div class="tv-header__title-wrap">
          <h1 class="page-hero__title">${escapeHtml(spec.name || TOWN_VIZ_STATE.selectedTownId)}</h1>
          <p class="page-hero__sub">
            <span class="mono">${escapeHtml(entry.source_path)}</span> ·
            <strong>${escapeHtml(spec.unit_contract || '1u = 1m')}</strong> ${spec.version ? ` · v${escapeHtml(String(spec.version))}` : ''}
          </p>
        </div>
        <div class="tv-header__controls">
          <select id="townVizSelect" class="joy-select" aria-label="Select town masterplan" onchange="townVizSelectTown(this.value)">
            ${towns.map(t => `<option value="${escapeHtml(t.id)}" ${t.id === TOWN_VIZ_STATE.selectedTownId ? 'selected' : ''}>${escapeHtml(t.name)} (${escapeHtml(t.id)})</option>`).join('')}
          </select>
          <button type="button" class="joy-button joy-button--outline joy-button--sm" onclick="townVizToggleRawJson(true)">Raw JSON</button>
          <button type="button" class="joy-button joy-button--solid joy-button--sm" onclick="townVizDownloadJson()">Download</button>
        </div>
      </div>

      ${spec.stale_baked || spec.baked_missing || spec.baked_invalid ? `<div class="tv-stale-banner" role="status" style="margin:0 0 8px;padding:6px 10px;border-radius:6px;background:rgba(245,158,11,0.16);border:1px solid #f59e0b;color:#fde68a;font-size:12.5px">${spec.baked_missing ? 'baked geometry missing' : spec.baked_invalid ? 'baked geometry unreadable' : 'baked geometry older than plan'}, run town_v3.py bake</div>` : ''}
      <div class="tv-toolbar">
        <div class="tv-layer-group" role="group" aria-label="Map layers">
          ${TOWN_VIZ_LAYERS.map(ly => `
            <label class="tv-layer-pill ${L[ly.id] ? 'is-on' : ''}">
              <input type="checkbox" ${L[ly.id] ? 'checked' : ''} onchange="townVizToggleLayer('${ly.id}', this.checked)" />
              <span class="tv-layer-swatch" style="background:${ly.swatch}"></span>
              <span>${escapeHtml(ly.label)}</span>
            </label>
          `).join('')}
        </div>
        <div class="tv-elev-legend">
          ${tierLegend.map(t =>
            `<span class="tv-elev-item"><span class="tv-elev-chip" style="background:${t.fill};border-color:${t.stroke}"></span>${escapeHtml(t.short)}</span>`
          ).join('')}
          ${Object.entries(TOWN_VIZ_SCALE_CLASS_STYLE).map(([k, v]) =>
            `<span class="tv-elev-item"><span class="tv-elev-chip" style="background:${v.roofLight};border-color:${v.stroke}"></span>${escapeHtml(v.short)}</span>`
          ).join('')}
        </div>
      </div>

      <div class="tv-workspace">
        <div class="tv-viewport" id="townVizViewport">
          <div class="tv-hud tv-hud--tr">
            <div class="tv-zoom-bar">
              <button type="button" class="tv-zoom-btn" title="Zoom out" onclick="townVizZoomBy(1/1.25)">−</button>
              <span class="tv-zoom-readout" id="townVizZoomReadout">${TOWN_VIZ_STATE.zoom.toFixed(2)}×</span>
              <button type="button" class="tv-zoom-btn" title="Zoom in" onclick="townVizZoomBy(1.25)">+</button>
              <button type="button" class="tv-zoom-btn" title="Reset view" onclick="townVizResetView(false)">Reset</button>
              <button type="button" class="tv-zoom-btn" title="Fit town bounds" onclick="townVizResetView(true)">Fit</button>
            </div>
            <div class="tv-compass" title="North (Godot −Z)">
              <svg viewBox="0 0 36 36" width="28" height="28" aria-hidden="true">
                <circle cx="18" cy="18" r="15" fill="none" stroke="rgba(245,196,81,0.45)" stroke-width="1" />
                <polygon points="18,4 21.5,17 18,14.5 14.5,17" fill="#f5c451" />
                <polygon points="18,32 21,19 18,21 15,19" fill="#64748b" />
                <text x="18" y="13.5" text-anchor="middle" fill="#fef08a" font-size="6.5" font-weight="800">N</text>
              </svg>
            </div>
          </div>
          <div class="tv-hud tv-hud--bl">
            <div class="tv-hud-card tv-coord-readout" id="townVizCursorCoord">X: 0.0m · Z: 0.0m</div>
            <div class="tv-hud-card tv-scalebar">
              <div class="tv-scalebar__track" id="townVizScaleTrack" style="width:80px"></div>
              <span id="townVizScaleLabel">25 m</span>
            </div>
          </div>

          <svg id="townVizSvg" class="${svgClass}" viewBox="${townVizViewBoxString()}" preserveAspectRatio="xMidYMid meet">
            ${renderTownVizSvgDefs()}
            ${L.terrain ? renderTownVizTerrainAndCliffs(spec) : ''}
            ${L.grid ? renderTownVizGrid(TOWN_VIZ_STATE.baseBox) : ''}
            ${L.river ? renderTownVizRiverAndDocks(spec) : ''}
            ${L.paving ? renderTownVizPaving(spec) : ''}
            ${L.stairs ? renderTownVizStairs(spec) : ''}
            ${L.river ? renderTownVizBridges(spec) : ''}
            ${L.gardens ? renderTownVizGardens(spec) : ''}
            ${L.lots ? renderTownVizBuildingLots(spec) : ''}
            ${L.props ? renderTownVizPropsAndFountain(spec) : ''}
            ${L.landmarks ? renderTownVizLandmarks(spec) : ''}
            ${L.districts ? renderTownVizDistricts(spec) : ''}
            ${L.patrol ? renderTownVizPatrol(spec) : ''}
            ${renderTownVizSpawn(spec)}
          </svg>
        </div>

        <aside class="tv-sidebar" aria-label="Town Inspector and Stats">
          ${spec.ref_image ? `
            <section class="tv-panel">
              <h2 class="tv-panel__title"><span>Concept Ref (ref_10 Aerial)</span><span>Click to Zoom</span></h2>
              <button type="button" class="tv-ref-thumb-btn" onclick="townVizToggleRefModal(true)" title="Open full-size ref_10 comparison">
                <img src="/api/town-maps/${encodeURIComponent(TOWN_VIZ_STATE.selectedTownId)}/ref" alt="Concept reference aerial map" />
                <span class="tv-ref-expand-badge">Enlarge ⤢</span>
              </button>
            </section>
          ` : ''}

          <section class="tv-panel">
            <h2 class="tv-panel__title"><span>Masterplan Summary</span><span class="joy-badge joy-badge--neutral joy-badge--sm">${escapeHtml(spec.unit_contract || 'metres-v1')}</span></h2>
            <div class="tv-stat-grid">
              <div class="tv-stat-chip"><strong>${counts.districts ?? (spec.districts || []).length}</strong><span>Districts</span></div>
              <div class="tv-stat-chip"><strong>${counts.building_lots ?? (spec.building_lots || []).length}</strong><span>Building Lots</span></div>
              <div class="tv-stat-chip"><strong>${counts.stairs ?? (spec.stairs || []).length}</strong><span>Stairs</span></div>
              <div class="tv-stat-chip"><strong>${(counts.garden_bushes ?? 0) + (counts.garden_trees ?? 0)}</strong><span>Flora</span></div>
              <div class="tv-stat-chip"><strong>${waterfallCount > 0 ? `${waterfallCount} / ${bridgeCount}` : bridgeCount}</strong><span>${waterfallCount > 0 ? 'Falls / Bridges' : 'Bridges'}</span></div>
              <div class="tv-stat-chip"><strong style="font-size:11.5px">${escapeHtml(elevRange)}</strong><span>Elevation</span></div>
            </div>
          </section>

          ${renderEvidenceBlock((TOWN_VIZ_STATE.specs[TOWN_VIZ_STATE.selectedTownId] || {}).evidence, { cls: 'tv-panel ev-panel', attrs: 'data-ev-town' })}

          <section class="tv-panel" id="townVizInspectorCard">
            <h2 class="tv-panel__title"><span>Feature Inspector</span><span>Click map item</span></h2>
            <div id="townVizInspectorBody">${renderTownVizInspectorBody()}</div>
          </section>

          <section class="tv-panel">
            <h2 class="tv-panel__title"><span>District Quick-Focus</span><span>${(spec.districts || []).length} zones</span></h2>
            <div class="tv-district-list">
              <button type="button" class="tv-district-btn ${!TOWN_VIZ_STATE.selectedDistrictId ? 'is-active' : ''}" data-district-id="" onclick="townVizFocusDistrict('')">
                <span>All Town</span>
              </button>
              ${(spec.districts || []).map(d => `
                <button type="button" class="tv-district-btn ${TOWN_VIZ_STATE.selectedDistrictId === d.id ? 'is-active' : ''}" data-district-id="${escapeHtml(d.id)}" onclick="townVizFocusDistrict('${escapeHtml(d.id)}')" title="${escapeHtml(d.name || d.id)}">
                  <span class="tv-district-dot" style="background:${escapeHtml(d.color || '#e5a93c')}"></span>
                  <span>${escapeHtml(d.name || d.id)}</span>
                </button>
              `).join('')}
            </div>
          </section>
        </aside>
      </div>
    </div>
    ${renderTownVizRawModal(entry)}
    ${renderTownVizRefModal(spec)}
  `;

  townVizBindViewportEvents();
  if (TOWN_VIZ_STATE.selectedFeature) {
    const sf = TOWN_VIZ_STATE.selectedFeature;
    const svg = document.getElementById('townVizSvg');
    const target = svg && svg.querySelector(`[data-tv-kind="${CSS.escape(sf.kind)}"][data-tv-id="${CSS.escape(sf.id)}"]`);
    if (target) target.classList.add(sf.kind === 'building_lot' ? 'is-selected' : 'tv-feature-selected');
  }
}
