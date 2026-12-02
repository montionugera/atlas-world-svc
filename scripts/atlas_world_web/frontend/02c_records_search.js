// 02c_records_search.js — F-216 S1: one search over every record, and the record page.
// Server: GET /api/search, GET /api/record (scripts/atlas_world_web/records.py).
let CURRENT_RECORD = '';           // "<kind>:<id>" while a record page is open, else ''
let SEARCH_POPOVER_SEQ = 0;        // drops answers that arrive after a newer keystroke
let SEARCH_POPOVER_TIMER = 0;

function recordEntryLabel(viewUrl) {
  const group = navGroupOf(new URLSearchParams((viewUrl.split('?')[1] || '')).get('tab'));
  return group ? group.section : 'image';
}

let HOME_COUNTS;                   // undefined = not asked yet, null = loading, array = loaded (empty when the route failed)
function renderHome() {
  if (HOME_COUNTS === undefined) {
    HOME_COUNTS = null;
    fetch('/api/record-counts').then(r => r.json()).then(b => b.counts || [], () => [])
      .then(counts => { HOME_COUNTS = counts; if (CURRENT_TAB === 'home' && !CURRENT_RECORD) render(); });
  }
  const tiles = (HOME_COUNTS || []).map(c => {
    const tab = new URLSearchParams((c.viewUrl.split('?')[1] || '')).get('tab');
    const group = navGroupOf(tab);
    const inner = `<span class="home-count__n">${Number(c.n)}</span><span class="home-count__kind">${escapeHtml(c.kind.replace(/_/g, ' '))}</span>`;
    return group
      ? `<button type="button" class="home-count" data-kind="${escapeHtml(c.kind)}" onclick="switchTab('${group.items.find(it => it.id === tab).id}')">${inner}<span class="home-count__entry">${escapeHtml(group.section)}</span></button>`
      : `<div class="home-count" data-kind="${escapeHtml(c.kind)}">${inner}</div>`;
  }).join('');
  return `
    <article id="homePage" class="home-page">
      <h1>Atlas World DB</h1>
      <div class="wa-banner-cta">
        <div><strong>Living Godscar Open Map</strong><span>7 Surface Continents + 4 Vertical Realms (12 Floors) · Continuous Pan &amp; Zoom</span></div>
        <button type="button" class="wa-pill-btn wa-pill-btn--accent" onclick="switchTab('world')">Open World Map →</button>
      </div>
      <p><button type="button" class="joy-button joy-button--outline" onclick="document.getElementById('globalSearch').focus()">Search every record</button></p>
      <div class="home-counts" aria-busy="${HOME_COUNTS === null}">${HOME_COUNTS === null ? '<p role="status">...</p>' : tiles}</div>
    </article>`;
}

function closeSearchPopover() {
  SEARCH_POPOVER_SEQ++;              // a search still in flight must not reopen it
  clearTimeout(SEARCH_POPOVER_TIMER);
  const pop = document.getElementById('searchPopover');
  if (pop) { pop.hidden = true; document.getElementById('searchPopoverResults').innerHTML = ''; }
}

function placeSearchPopover() {
  const pop = document.getElementById('searchPopover');
  const r = document.querySelector('.topbar .sidebar-search__inner').getBoundingClientRect();
  const width = Math.min(480, window.innerWidth - 16);
  pop.style.top = `${Math.round(r.bottom + 6)}px`;
  pop.style.left = `${Math.round(Math.max(8, Math.min(r.left, window.innerWidth - width - 8)))}px`;
  pop.style.width = `${width}px`;
}

function showSearchMessage(html) {
  const pop = document.getElementById('searchPopover');
  document.getElementById('searchPopoverResults').innerHTML = `<div class="search-popover__message" role="status">${html}</div>`;
  placeSearchPopover();
  pop.hidden = false;
}

async function runRecordSearch(query) {
  const seq = ++SEARCH_POPOVER_SEQ;
  clearTimeout(SEARCH_POPOVER_TIMER);
  if (query.trim().length < 2) { closeSearchPopover(); return; }
  SEARCH_POPOVER_TIMER = setTimeout(() => { if (seq === SEARCH_POPOVER_SEQ) showSearchMessage('Searching...'); }, 150);
  const archive = document.getElementById('searchIncludeArchive').checked ? '1' : '0';
  let body;
  try {
    const res = await fetch(`/api/search?q=${encodeURIComponent(query)}&include_archive=${archive}`);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    body = await res.json();
  } catch (err) {
    if (seq !== SEARCH_POPOVER_SEQ) return;
    clearTimeout(SEARCH_POPOVER_TIMER);
    showSearchMessage('Search is unavailable <button type="button" id="searchRetryBtn" class="joy-button joy-button--outline joy-button--sm">Retry</button>');
    document.getElementById('searchRetryBtn').onclick = () => runRecordSearch(document.getElementById('globalSearch').value);
    return;
  }
  if (seq !== SEARCH_POPOVER_SEQ) return;
  clearTimeout(SEARCH_POPOVER_TIMER);
  if (!body.results.length) { showSearchMessage(`No record matches '${escapeHtml(query.trim())}'`); return; }
  const pop = document.getElementById('searchPopover');
  document.getElementById('searchPopoverResults').innerHTML = body.results.map((r, i) => `
    <button type="button" class="search-popover__row" role="option" aria-selected="${i === 0}" data-record="${escapeHtml(r.kind + ':' + r.id)}">
      <span class="joy-badge joy-badge--neutral joy-badge--sm">${escapeHtml(r.kind.replace(/_/g, ' '))}</span>
      <span class="search-popover__title">${escapeHtml(r.title)}</span>
      ${r.concept === 'legacy' ? '<span class="joy-badge joy-badge--neutral joy-badge--sm">Old concept</span>' : ''}
      <span class="search-popover__summary">${escapeHtml(r.summary)}</span>
    </button>`).join('');
  placeSearchPopover();
  pop.hidden = false;
}

function openRecord(kind, id) {
  CURRENT_RECORD = `${kind}:${id}`;
  closeSearchPopover();
  try {
    const url = new URL(window.location.href);
    if (url.searchParams.has('wa_realm') || url.searchParams.has('wa_view')) {
      url.searchParams.delete('wa_realm');
      url.searchParams.delete('wa_view');
      window.history.replaceState(window.history.state, '', url.toString());
    }
  } catch {}
  const main = document.getElementById('mainContent');
  if (main && kind === 'world') delete main.dataset.record;
  writeUrlState();
  render();
  const st = document.getElementById('scrollStage');
  if (st) st.scrollTop = 0;
}

function openRecordFromEl(el) {
  const key = el.dataset.record;
  const cut = key.indexOf(':');
  openRecord(key.slice(0, cut), key.slice(cut + 1));
}

// F-237: the record map. The server computes cells / positions from the studio files; this only draws them.
const RM_KIND_LABEL = {
  town: "Town",
  hunting: "Hunting",
  dungeon: "Dungeon",
  unbuilt: "Not built yet",
  outside: "Outside",
  district: "District",
};
// F-239: what a district map box says under its name. A dungeon shows its proposed verdict and level band.
const RM_VERDICT = { story_dungeon: "Story dungeon", optional_instance: "Optional instance", open_activity: "Open activity", boss_site: "Chapter boss site" };
const RM_HUB = { find_party: "Find a party", learn_party: "Learn party play", crossroads: "Crossroads", coordinated_combat: "Coordinated combat" };
function rmSubs(n, plane) {
  const range = n.level ? `Lv ${n.level[0]}-${n.level[1]}` : "";
  if (plane) return [RM_HUB[n.hub], range].filter(Boolean);
  if (n.kind === "unbuilt") return [RM_KIND_LABEL.unbuilt];
  const role = n.kind === "dungeon" && n.role && RM_VERDICT[n.role.verdict];
  if (!role) return [RM_KIND_LABEL[n.kind] || n.kind, range].filter(Boolean);
  const ch = /^ch(\d)$/.test(n.role.chapter || "") ? [`Ch ${n.role.chapter.slice(2)}`] : [];
  const b = n.role.band;
  const same = !b || !n.level || (b[0] === n.level[0] && b[1] === n.level[1]);
  const lv = same ? [range] : rmWrap(`${range} \u2192 ${b[0]}-${b[1]} proposed`, 14, 2);
  return [...(n.role.verdict === "story_dungeon" ? [role] : rmWrap(role, 14, 2)), ...ch, ...lv].filter(Boolean);
}
function rmWrap(text, max, lines) {
  const out = [];
  let cur = "";
  const words = String(text).split(/\s+/).flatMap((w) => w.match(new RegExp(`.{1,${max}}`, "g")) || []); // a long unbroken word is cut so it stays inside its box
  for (const w of words) {
    if (cur && (cur + " " + w).length > max) {
      out.push(cur);
      cur = w;
    } else cur = cur ? cur + " " + w : w;
  }
  if (cur) out.push(cur);
  if (out.length > lines) {
    out.length = lines;
    out[lines - 1] = out[lines - 1].slice(0, max - 1) + "…";
  }
  return out;
}
// F-240: the painted base map; markers are real buttons placed in percent of the image, so they stay on their features at any width.
const RM_SYMBOL_LABEL = { town: "Town", hub: "Party hub (find a party)", ...RM_VERDICT, hunting_area: "Hunting ground" };
// F-241: type classes for ring colour; only known symbols reach the class attribute, and towns get no ring
const rmType = (sym) => (RM_SYMBOL_LABEL[sym] && sym !== "town" ? ` rm-pin--${sym} rm-pin--ring` : "");
function renderPaintedMap(p) {
  const E = (v) => escapeHtml(v).replace(/"/g, "&quot;");
  const icon = (sym) => (p.symbols[sym] ? `<img class="rm-pin__icon" src="/${E(p.symbols[sym])}" alt="" draggable="false">` : "");
  const pins = p.markers
    .map((m) => {
      const dungeon = m.symbol !== "town" && m.symbol !== "hub";
      const proposed = m.status !== "applied" && m.status !== "decided";
      const tip = [m.label, RM_SYMBOL_LABEL[m.symbol], m.level ? `Lv ${m.level[0]}-${m.level[1]}` : "", proposed ? "proposed" : ""].filter(Boolean).join(" \u00b7 ");
      return `<button type="button" class="rm-pin rm-pin--${dungeon ? "dungeon" : "town"}${rmType(m.symbol)}${proposed ? " rm-pin--proposed" : ""}" style="left:${Number(m.x)}%;top:${Number(m.y)}%" data-record="${E(m.record)}" aria-label="${E(tip)}" onclick="openRecordFromEl(this)">${icon(m.symbol)}<span class="rm-pin__name">${E(dungeon ? tip : m.label.split(" \u00b7 ")[0])}</span></button>`;
    })
    .join("");
  const routes = Array.isArray(p.routes) ? p.routes : [];
  const rw = Number(p.width) || 1672,
    rh = Number(p.height) || 941;
  const routeShapes = routes
    .filter((r) => r && [r.ax, r.ay, r.bx, r.by].every((v) => typeof v === "number" && Number.isFinite(v)))
    .map((r) => {
      const x1 = ((r.ax / 100) * rw).toFixed(1),
        y1 = ((r.ay / 100) * rh).toFixed(1),
        x2 = ((r.bx / 100) * rw).toFixed(1),
        y2 = ((r.by / 100) * rh).toFixed(1);
      if (r.kind === "transport") {
        const mx = (Number(x1) + Number(x2)) / 2,
          my = (Number(y1) + Number(y2)) / 2;
        const dx = Number(x2) - Number(x1),
          dy = Number(y2) - Number(y1);
        const cx = (mx - dy * 0.14).toFixed(1),
          cy = (my + dx * 0.14).toFixed(1);
        const mode = ["caravan", "duct_route"].includes(r.mode) ? r.mode : "caravan";
        return `<path class="rm-route rm-route--transport rm-route--${mode}" d="M${x1},${y1} Q${cx},${cy} ${x2},${y2}"><title>${E(r.label || mode)}</title></path>`;
      }
      const pri = ["built", "P0", "P1", "P2"].includes(r.priority) ? r.priority : "P1";
      return `<line class="rm-route rm-route--${pri}" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"><title>${E(r.label || pri)}</title></line>`;
    })
    .join("");
  const routeSvg = routes.length ? `<svg class="rm-routes" viewBox="0 0 ${rw} ${rh}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">${routeShapes}</svg>` : "";
  const used = [...new Set(p.markers.map((m) => m.symbol))].filter((k) => p.symbols[k]);
  const hasProposed = p.markers.some((m) => m.status !== "applied" && m.status !== "decided");
  const huntingToggle = used.includes("hunting_area")
    ? `<li><button type="button" class="rm-hunting-toggle" aria-pressed="true" onclick="const fig=this.closest('.record-map--painted');const on=fig.classList.toggle('rm-painted--hide-hunting');this.setAttribute('aria-pressed',String(!on));this.textContent=on?'Show hunting grounds':'Hide hunting grounds';">Hide hunting grounds</button></li>`
    : "";
  const routeToggle = routes.length
    ? `<li><button type="button" class="rm-routes-toggle" data-state="off" aria-pressed="false" onclick="const fig=this.closest('.record-map--painted');const states=['off','core','all'];const labels={off:'Routes: Off',core:'Routes: Built + P0',all:'Routes: All + Transport'};const next=states[(states.indexOf(fig.dataset.routes||'off')+1)%states.length];fig.dataset.routes=next;this.dataset.state=next;this.setAttribute('aria-pressed',String(next!=='off'));this.textContent=labels[next];">Routes: Off</button></li>`
    : "";
  const note = hasProposed ? '<li class="rm-legend-note">Every role on this map is still a proposal, not decided yet.</li>' : "";
  const legend = used.map((k) => `<li><span class="rm-legend-chip${rmType(k)}"><img class="rm-legend-icon" src="/${E(p.symbols[k])}" alt=""></span>${E(RM_SYMBOL_LABEL[k] || k)}</li>`).join("") + huntingToggle + routeToggle + note;
  return `<figure class="record-map record-map--painted" data-routes="off" aria-label="Painted map"><div class="record-map__scroll"><div class="rm-painted" style="aspect-ratio:${E(p.width)}/${E(p.height)}"><img class="rm-painted__base" src="/${E(p.image)}" alt="Painted map of the continent" width="${E(p.width)}" height="${E(p.height)}" onerror="this.closest('.record-map--painted').style.display='none'">${routeSvg}${pins}</div></div><p class="record-map__hint">Swipe sideways to see the whole map</p><ul class="record-map__legend">${legend}</ul></figure>`;
}
function renderHeroPortrait(hp) {
  if (!hp || !hp.image) return "";
  const E = (v) => escapeHtml(v).replace(/"/g, "&quot;");
  return `<figure class="hero-portrait" id="heroPortrait"><img class="hero-portrait__img" src="/${E(hp.image)}" alt="${E(hp.title || "Hero landmark portrait")}" loading="lazy" decoding="async" width="1280" height="720"><figcaption class="hero-portrait__cap"><strong>${E(hp.title || "")}</strong>${hp.caption ? `<span>${E(hp.caption)}</span>` : ""}</figcaption></figure>`;
}

const WA_KIND_META = {
  continent: { tag: "CONT", label: "Continent", color: "#f5c451" },
  town: { tag: "TOWN", label: "Hub Town", color: "#facc15" },
  save_camp: { tag: "CAMP", label: "Save Camp", color: "#22c55e" },
  hunter: { tag: "HUNT", label: "Open Hunt", color: "#38bdf8" },
  elite: { tag: "ELITE", label: "Elite Hunt", color: "#fb923c" },
  mvp: { tag: "MVP", label: "Field / Reg MVP", color: "#c084fc" },
  raid: { tag: "RAID", label: "Raid Boss", color: "#f87171" },
  passage: { tag: "PATH", label: "Open-World Passage", color: "#fde047" },
};

function classifyVectorRouteTier(r) {
  if (!r) return "footpath";
  if (r.is_pilot || r.route_type === "main_road" || r.priority === "built" || r.priority === "P0") return "primary";
  if (r.priority === "P1" || (r.route_type === "wilderness_trail" && !r.is_loop_trail)) return "secondary";
  return "footpath";
}

function defaultBaseMapForView(v) {
  if (!v || !v.vector_map) return "aerial";
  if (!v.image && !v.vector_map.step5_image) return "vector";
  return v.vector_map.step5_image ? "hybrid" : "aerial";
}

function resolveTownVisualizerId(townId, townName) {
  const id = String(townId || "").toLowerCase();
  const name = String(townName || "").toLowerCase();
  if (id === "town-lantern-hollow" || id === "maro-bell" || id === "maro_bell" || name.includes("maro bell")) {
    return "maro_bell_v3_town";
  }
  return String(townId || "").replace(/^town-/, "").replace(/-/g, "_");
}

function openTownInVisualizer(townId, townName) {
  const targetId = resolveTownVisualizerId(townId, townName);
  if (typeof TOWN_VIZ_STATE !== "undefined" && TOWN_VIZ_STATE && targetId) {
    TOWN_VIZ_STATE.selectedTownId = targetId;
    TOWN_VIZ_STATE.selectedFeature = null;
    TOWN_VIZ_STATE.selectedDistrictId = "";
    TOWN_VIZ_STATE.zoom = 1.04;
    TOWN_VIZ_STATE.panX = 0;
    TOWN_VIZ_STATE.panY = 2;
  }
  if (typeof CURRENT_TAB !== "undefined" && CURRENT_TAB === "town-visualizer") {
    if (typeof townVizSelectTown === "function" && targetId) {
      Promise.resolve(townVizSelectTown(targetId)).catch(() => {});
    }
    return;
  }
  if (typeof switchTab === "function") {
    switchTab("town-visualizer");
  }
}

function renderHearthbloomVectorSvg(vm, bgImage) {
  const E = (s) => escapeHtml(s).replace(/"/g, "&quot;");
  const f = vm.frame_km || { width_km: 12, height_km: 10, walk_speed_mps: 3 };
  const W = 1200, H = Math.round((f.height_km / f.width_km) * W);
  const sx = (km) => +((Number(km) / f.width_km) * W).toFixed(1);
  const sy = (km) => +((Number(km) / f.height_km) * H).toFixed(1);
  const smoothCurve = (pts, closed) => {
    if (!pts || pts.length < 2) return "";
    const p = pts.map((pt) => [sx(pt[0]), sy(pt[1])]);
    if (p.length === 2) return `M${p[0][0]},${p[0][1]} L${p[1][0]},${p[1][1]}`;
    if (p.length === 3 && !closed) return `M${p[0][0]},${p[0][1]} Q${p[1][0]},${p[1][1]} ${p[2][0]},${p[2][1]}`;
    let d = `M${p[0][0]},${p[0][1]}`;
    const n = p.length;
    for (let i = 0; i < (closed ? n : n - 1); i++) {
      const p0 = p[(i - 1 + n) % n];
      const p1 = p[i];
      const p2 = p[(i + 1) % n];
      const p3 = p[(i + 2) % n];
      const c1x = +(p1[0] + (p2[0] - (i === 0 && !closed ? p1[0] : p0[0])) / 6).toFixed(1);
      const c1y = +(p1[1] + (p2[1] - (i === 0 && !closed ? p1[1] : p0[1])) / 6).toFixed(1);
      const c2x = +(p2[0] - ((i === n - 2 && !closed ? p2[0] : p3[0]) - p1[0]) / 6).toFixed(1);
      const c2y = +(p2[1] - ((i === n - 2 && !closed ? p2[1] : p3[1]) - p1[1]) / 6).toFixed(1);
      d += ` C${c1x},${c1y} ${c2x},${c2y} ${p2[0]},${p2[1]}`;
    }
    return closed ? d + " Z" : d;
  };

  const underlayHref = vm.underlay_image || bgImage;
  const underlay = underlayHref
    ? `<image data-vlayer="underlay" href="/${E(underlayHref)}" x="0" y="0" width="${W}" height="${H}" preserveAspectRatio="xMidYMid meet" opacity="0.86" style="pointer-events:none"/>`
    : `<g data-vlayer="underlay"></g>`;

  const landPath = vm.landmass_km ? smoothCurve(vm.landmass_km, true) : "";
  const islandPaths = (vm.islands_km || []).map((isl) => smoothCurve(isl, true));

  let grid = "";
  for (let x = 1; x < f.width_km; x++) {
    grid += `<line x1="${sx(x)}" y1="0" x2="${sx(x)}" y2="${H}" stroke="rgba(248,250,252,0.08)" stroke-width="1" vector-effect="non-scaling-stroke"/>`;
  }
  for (let y = 1; y < f.height_km; y++) {
    grid += `<line x1="0" y1="${sy(y)}" x2="${W}" y2="${sy(y)}" stroke="rgba(248,250,252,0.08)" stroke-width="1" vector-effect="non-scaling-stroke"/>`;
  }

  const elevContours = (vm.elevation_contours || []).filter((c) => c.band >= 1).map((c) =>
    `<path d="${smoothCurve(c.polygon_km, true)}" fill="${E(c.color || "#c9d49d")}" fill-opacity="0.22" stroke="#6f5838" stroke-opacity="0.30" stroke-width="1.2" vector-effect="non-scaling-stroke"><title>${E(c.label || "")}</title></path>`
  ).join("");

  const macroZonesSvg = (vm.macro_zones || []).map((mz) => {
    if (!Array.isArray(mz.poly_km) || mz.poly_km.length < 3) return "";
    const rgb = Array.isArray(mz.ground_rgb) && mz.ground_rgb.length >= 3 ? mz.ground_rgb : [116, 152, 92];
    const fill = `rgb(${Number(rgb[0]) || 0},${Number(rgb[1]) || 0},${Number(rgb[2]) || 0})`;
    return `<path d="${smoothCurve(mz.poly_km, true)}" fill="${fill}" fill-opacity="0.22" stroke="${fill}" stroke-opacity="0.35" stroke-width="1" vector-effect="non-scaling-stroke"/>`;
  }).join("");

  const ridgesSvg = (vm.ridges || []).map((rg) => {
    const cx = sx(rg.x_km), cy = sy(rg.y_km), rx = sx(rg.rx_km || 0.9), ry = sy(rg.ry_km || 0.7);
    return `<g opacity="0.45"><ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="#7c6345" fill-opacity="0.24" stroke="#5c472f" stroke-opacity="0.45" stroke-width="1.2" stroke-dasharray="6 4" vector-effect="non-scaling-stroke"/><ellipse cx="${cx}" cy="${cy}" rx="${(rx * 0.56).toFixed(1)}" ry="${(ry * 0.56).toFixed(1)}" fill="#9c8260" fill-opacity="0.24" stroke="#4a3824" stroke-opacity="0.42" stroke-width="1" vector-effect="non-scaling-stroke"/></g>`;
  }).join("");

  const tf = vm.terrain_features || {};
  const mountainsSvg = (tf.mountains || []).map(([mxKm, myKm, sc]) => {
    const mx = sx(mxKm), my = sy(myKm), s = (Number(sc) || 1) * 20;
    const p1 = `${mx - s * 1.15},${my + s * 0.45} ${mx - s * 0.28},${my - s * 0.42} ${mx + s * 0.35},${my + s * 0.45}`;
    const p2 = `${mx - s * 0.55},${my + s * 0.55} ${mx + s * 0.15},${my - s * 0.72} ${mx + s * 1.1},${my + s * 0.55}`;
    const sh = `${mx + s * 0.15},${my - s * 0.72} ${mx + s * 0.36},${my + s * 0.55} ${mx + s * 1.1},${my + s * 0.55}`;
    const sn = `${mx - s * 0.12},${my - s * 0.34} ${mx + s * 0.15},${my - s * 0.72} ${mx + s * 0.42},${my - s * 0.34} ${mx + s * 0.15},${my - s * 0.44}`;
    return `<g opacity="0.9">
      <polygon points="${p1}" fill="#a48866" stroke="#634d34" stroke-width="1" vector-effect="non-scaling-stroke"/>
      <polygon points="${p2}" fill="#947654" stroke="#57422b" stroke-width="1.15" vector-effect="non-scaling-stroke"/>
      <polygon points="${sh}" fill="#6e543a" opacity="0.62"/>
      <polygon points="${sn}" fill="#f3ead8" opacity="0.78"/>
    </g>`;
  }).join("");

  const forestsSvg = (tf.forests || []).map(([fxKm, fyKm]) => {
    const fx = sx(fxKm), fy = sy(fyKm);
    return `<g opacity="0.72">
      <circle cx="${fx - 6}" cy="${fy + 3}" r="6.5" fill="#739458" stroke="#4c6638" stroke-width="0.8"/>
      <circle cx="${fx + 6}" cy="${fy + 3.5}" r="6" fill="#628448" stroke="#4c6638" stroke-width="0.8"/>
      <circle cx="${fx}" cy="${fy - 3}" r="7.2" fill="#86a866" stroke="#4c6638" stroke-width="0.8"/>
    </g>`;
  }).join("");

  const validPt = (p) => Array.isArray(p) && p.length >= 2 && Number.isFinite(Number(p[0])) && Number.isFinite(Number(p[1]));
  const validPoly = (pts) => Array.isArray(pts) && pts.length >= 3 && pts.every(validPt);
  const polyPts = (pts) => pts.map(([x, y]) => `${sx(x)},${sy(y)}`).join(" ");
  const hydroPolyFor = (h) => (h && h.kind === "lake" ? (validPoly(h.polygon_km) ? h.polygon_km : null) : (h && validPoly(h.banks_polygon_km) ? h.banks_polygon_km : null));
  const cleanHydro = (vm.hydrology || []).filter((h) => h && typeof h === "object");
  const polyHydro = cleanHydro.filter((h) => hydroPolyFor(h) !== null);
  const legacyHydro = cleanHydro.filter((h) => hydroPolyFor(h) === null);
  const hydroClip = landPath ? "url(#hbLandClip)" : "url(#hbFrameClip)";
  const polyHydroSvg = polyHydro.length
    ? [
        `<g clip-path="${hydroClip}">`,
        ...polyHydro.map((h) => `<polygon points="${polyPts(hydroPolyFor(h))}" fill="none" stroke="#164e63" stroke-width="2.6" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>`),
        ...polyHydro.map((h) => `<polygon points="${polyPts(hydroPolyFor(h))}" fill="#2e839e" stroke="none"><title>${E(h.name || "")}</title></polygon>`),
        `</g>`,
      ].join("")
    : "";
  const legacyHydroSvg = legacyHydro.map((h) => {
    if (h.kind === "lake" && validPt(h.center_km)) {
      return `<g><ellipse cx="${sx(h.center_km[0])}" cy="${sy(h.center_km[1])}" rx="${sx(h.rx_km || 0.4)}" ry="${sy(h.ry_km || 0.25)}" fill="#4ba0b7" fill-opacity="0.58" stroke="#28687a" stroke-opacity="0.65" stroke-width="1.4" vector-effect="non-scaling-stroke"><title>${E(h.name || "")}</title></ellipse></g>`;
    }
    if (!Array.isArray(h.waypoints_km) || h.waypoints_km.length < 2 || !h.waypoints_km.every(validPt)) return "";
    const dPath = smoothCurve(h.waypoints_km, false);
    const sw = Math.max(3.0, (Number(h.width_m) || 20) / 7.5);
    return `<g><title>${E(h.name || "")} (${Number(h.width_m || 0)}m wide)</title>
      <path d="${dPath}" fill="none" stroke="#dce8d2" stroke-opacity="0.34" stroke-width="${(sw + 4.0).toFixed(1)}" vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="${dPath}" fill="none" stroke="#2e839e" stroke-opacity="0.72" stroke-width="${sw.toFixed(1)}" vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="${dPath}" fill="none" stroke="#a6e0ef" stroke-opacity="0.45" stroke-width="${Math.max(1.1, sw * 0.28).toFixed(1)}" vector-effect="non-scaling-stroke" stroke-linecap="round"/>
    </g>`;
  }).join("");
  const hydro = polyHydroSvg + legacyHydroSvg;

  const huntZonesSvg = (vm.hunting_zones || []).map((hz, idx) => {
    const cx = sx(hz.x_km), cy = sy(hz.y_km), rx = sx(hz.rx_km || 0.6), ry = sy(hz.ry_km || 0.4);
    const code = `H${idx + 1}`;
    return `<g data-vhzone="${idx}" data-vselect="hzone:${idx}" data-lod-min="2" role="button" tabindex="0" aria-label="${code}: ${E(hz.label)}" style="cursor:pointer"><title>${code}: ${E(hz.label)} · Lv ${(hz.level_range || [1, 15]).join("–")}</title>
      <ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="rgba(217,119,6,0.16)" stroke="#f59e0b" stroke-opacity="0.72" stroke-width="1.4" vector-effect="non-scaling-stroke"/>
      <circle cx="${cx + rx * 0.55}" cy="${cy - ry * 0.4}" r="9.5" fill="#d97706" stroke="#fffbeb" stroke-width="1.5"/>
      <text x="${cx + rx * 0.55}" y="${cy - ry * 0.4 + 3.5}" text-anchor="middle" fill="#fffbeb" font-size="9.5" font-weight="700">${code}</text>
    </g>`;
  }).join("");

  const distOffsets = {
    "district-teacup-meadows": [96, -54],
    "district-porcelain-cradle": [-112, -56],
    "district-kilnfire-terraces": [74, -56],
    "district-amber-root-hollows": [76, -60],
    "district-ash-bellows-trench": [72, -52],
    "district-saffron-kiln-orchards": [98, -42],
    "district-glaze-river-delta": [-145, 22],
    "district-ginger-steam-terraces": [-96, 48],
    "district-cinnamon-bellows-bluff": [-84, -54],
    "district-cardamom-kiln-caldera": [-56, -54],
    "district-terracotta-wind-chimes": [74, -52],
  };

  const distPolys = (vm.districts || []).map((d, idx) =>
    `<g data-vdistrict="${E(d.id)}" data-vselect="district:${idx}" role="button" tabindex="0" aria-label="District ${E(d.name)}" style="cursor:pointer"><path d="${smoothCurve(d.polygon_km, true)}" fill="none" stroke="#f8fafc" stroke-opacity="0.28" stroke-width="1.2" stroke-dasharray="5 5" vector-effect="non-scaling-stroke"/></g>`
  ).join("");

  const placedBoxes = [];
  const boxAreaOverlap = (a, b) => {
    const ox = Math.max(0, Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1));
    const oy = Math.max(0, Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1));
    return ox * oy;
  };
  const totalOverlap = (cand) => {
    let sum = 0;
    for (const b of placedBoxes) sum += boxAreaOverlap(cand, b);
    return sum;
  };

  for (const n of (vm.nodes || [])) {
    if (n.kind !== "town") continue;
    const nx = sx(n.x_km), ny = sy(n.y_km);
    placedBoxes.push({ x1: nx - 14, y1: ny - 14, x2: nx + 14, y2: ny + 14 });
  }

  const transports = (vm.transports || []).map((t, idx) => {
    const dPath = smoothCurve(t.waypoints_km, false);
    return `<g data-vtransport="${E(t.id)}" data-vselect="transport:${idx}" role="button" tabindex="0" aria-label="${E(t.mode)} transport line" style="cursor:pointer"><title>${E(t.mode)}: ${Number(t.length_km)} km — ${E(t.note)}</title>
      <path d="${dPath}" fill="none" stroke="#08111e" stroke-width="4.8" vector-effect="non-scaling-stroke" stroke-opacity="0.72" stroke-linecap="round"/>
      <path d="${dPath}" fill="none" stroke="#38bdf8" stroke-width="2.4" vector-effect="non-scaling-stroke" stroke-dasharray="10 7" stroke-opacity="0.94" stroke-linecap="round"/>
    </g>`;
  }).join("");

  const bridgesSvg = (vm.routes || []).flatMap((r) => (r.bridge_crossings || []).map((br) => {
    const bx = sx(br.x_km), by = sy(br.y_km);
    return `<g data-vbridge="${E(br.id)}" data-lod-min="3"><title>${E(br.label)} (${br.x_km}km, ${br.y_km}km)</title>
      <rect x="${bx - 7}" y="${by - 5}" width="14" height="10" rx="2" fill="#e7dcc3" stroke="#3f230b" stroke-width="1.8" vector-effect="non-scaling-stroke"/>
      <line x1="${bx - 5}" y1="${by}" x2="${bx + 5}" y2="${by}" stroke="#8b5e2b" stroke-width="1.4" vector-effect="non-scaling-stroke"/>
    </g>`;
  })).join("");

  const entrancesSvg = (vm.nodes || []).flatMap((n) => (n.entrances || []).map((ent) => {
    const ex = sx(ent.x_km), ey = sy(ent.y_km);
    return `<g data-ventrance="${E(ent.id)}" data-lod-min="3"><title>${E(ent.label)} (${ent.x_km}km, ${ent.y_km}km)</title>
      <circle cx="${ex}" cy="${ey}" r="4.2" fill="#fffbeb" stroke="#9a3412" stroke-width="2" vector-effect="non-scaling-stroke"/>
    </g>`;
  })).join("");

  const routes = (vm.routes || []).map((r, idx) => {
    const dPath = smoothCurve(r.waypoints_km, false);
    const tier = classifyVectorRouteTier(r);
    const lodMin = tier === "primary" ? "1" : tier === "secondary" ? "2" : "3";
    const col = tier === "primary" ? (r.is_pilot ? "#f5c451" : "#e59028") : tier === "secondary" ? "#d6b892" : "#b89f7d";
    const width = tier === "primary" ? (r.is_pilot ? 3.8 : 3.0) : tier === "secondary" ? 2.0 : 1.4;
    const dash = tier === "primary" ? "" : tier === "secondary" ? "7 5" : "3 4";
    return `<g data-vroute="${E(r.id)}" data-vselect="route:${idx}" data-route-tier="${tier}" data-lod-min="${lodMin}" role="button" tabindex="0" aria-label="${E(r.gateway || r.id)}" style="cursor:pointer"><title>${E(r.gateway || r.id)} · ${Number(r.length_km)} km · ${Number(r.walk_minutes ?? r.computed_walk_minutes)} min walk (${E(r.priority)})</title>
      <path d="${dPath}" fill="none" stroke="transparent" stroke-width="14" vector-effect="non-scaling-stroke"/>
      ${tier === "primary" ? `<path d="${dPath}" fill="none" stroke="#08111e" stroke-width="${r.is_pilot ? 6.8 : 5.8}" vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-opacity="0.82"/>` : `<path d="${dPath}" fill="none" stroke="#08111e" stroke-width="3.6" vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-opacity="0.58"/>`}
      <path d="${dPath}" fill="none" stroke="${col}" stroke-width="${width}" vector-effect="non-scaling-stroke" stroke-dasharray="${dash}" stroke-linecap="round"/>
    </g>`;
  }).join("") + bridgesSvg + entrancesSvg;

  const townOffsets = {
    "town-lantern-hollow": [28, -24],
    "town-porcelain-loom-sanctuary": [-64, -22],
    "town-kilnwatch-bastion": [0, -24],
    "town-root-train-roundhouse": [0, -24],
    "town-daro-post": [0, -24],
    "town-saffron-kiln-orchards": [0, -24],
    "town-glaze-barge-quay": [0, -24],
    "town-ginger-bathhouse-haven": [0, -24],
    "town-tava-fair": [0, -24],
    "town-cardamom-kiln-caldera": [0, -24],
    "town-silme-echo": [0, -24],
  };

  let dngSeq = 0;
  let huntSeq = 0;
  const huntingNodesSvg = (vm.nodes || []).map((n, idx) => {
    if (n.kind === "town" || n.kind === "dungeon") return "";
    huntSeq += 1;
    const nx = sx(n.x_km), ny = sy(n.y_km);
    const hCode = `H${huntSeq}`;
    return `<g data-vnode="${E(n.id)}" data-vkind="hunting_area" data-vselect="node:${idx}" data-lod-min="3" role="button" tabindex="0" aria-label="${E(n.name)}" style="cursor:pointer"><title>${hCode}: ${E(n.name)} (Hunting · Lv ${(n.level_range || [1, 15]).join("–")} · ${n.spawns_count || 0} spawns)</title>
      <circle cx="${nx}" cy="${ny}" r="5.5" fill="#d97706" stroke="#08111e" stroke-width="1.8"/>
    </g>`;
  }).join("");

  const dungeonNodesSvg = (vm.nodes || []).map((n, idx) => {
    if (n.kind !== "dungeon") return "";
    dngSeq += 1;
    const nx = sx(n.x_km), ny = sy(n.y_km);
    const dCode = `D${dngSeq}`;
    return `<g data-vnode="${E(n.id)}" data-vkind="dungeon" data-vselect="node:${idx}" data-lod-min="2" role="button" tabindex="0" aria-label="${dCode}: ${E(n.name)}" style="cursor:pointer"><title>${dCode}: ${E(n.name)} (Dungeon · Lv ${(n.level_range || [1, 15]).join("–")})</title>
      <polygon points="${nx},${ny - 10} ${nx + 10},${ny} ${nx},${ny + 10} ${nx - 10},${ny}" fill="#7e22ce" stroke="#faf5ff" stroke-width="2"/>
      <text x="${nx}" y="${ny + 3.2}" text-anchor="middle" fill="#ffffff" font-size="8.5" font-weight="700">${dCode}</text>
    </g>`;
  }).join("");

  const townMarkersSvg = (vm.nodes || []).map((n, idx) => {
    if (n.kind !== "town") return "";
    const nx = sx(n.x_km), ny = sy(n.y_km);
    return `<g data-vnode="${E(n.id)}" data-vkind="town" data-vselect="node:${idx}" data-lod-min="1" role="button" tabindex="0" aria-label="Town ${E(n.name)}" style="cursor:pointer"><title>${E(n.name)} (Town · Lv ${(n.level_range || [1, 15]).join("–")} · ${n.x_km}km, ${n.y_km}km)</title>
      <circle cx="${nx}" cy="${ny}" r="${n.is_starter_town ? 14 : 11.5}" fill="rgba(8,15,28,0.68)"/>
      <circle cx="${nx}" cy="${ny}" r="${n.is_starter_town ? 10 : 8.2}" fill="#f5c451" stroke="#08111e" stroke-width="2.4"/>
      <polygon points="${nx},${ny - 5} ${nx + 4.6},${ny + 3.5} ${nx - 4.6},${ny + 3.5}" fill="#08111e"/>
    </g>`;
  }).join("");

  const townLabelsSvg = (vm.nodes || []).map((n, idx) => {
    if (n.kind !== "town") return "";
    const nx = sx(n.x_km), ny = sy(n.y_km);
    const pillW = Math.max(80, n.name.length * 8.1 + 20);
    const pillH = 23;
    const hint = townOffsets[n.id];
    const cands = [
      ...(hint ? [hint] : []),
      [0, -26], [0, 30], [-56, -24], [56, -24], [0, -44], [0, 46], [-70, 4], [70, 4], [-56, 26], [56, 26],
    ];
    let best = null;
    for (const [ox, oy] of cands) {
      const lx = Math.max(pillW / 2 + 10, Math.min(W - pillW / 2 - 10, nx + ox));
      const ly = Math.max(24, Math.min(H - 18, ny + oy));
      const box = { x1: lx - pillW / 2 - 6, y1: ly - 16, x2: lx + pillW / 2 + 6, y2: ly + pillH - 10 };
      const ov = totalOverlap(box);
      if (!best || ov < best.ov) best = { lx, ly, box, ov };
      if (ov === 0) break;
    }
    placedBoxes.push(best.box);
    return `<g data-vselect="node:${idx}" data-vlabel="town" data-lod-min="1" style="cursor:pointer">
      <rect x="${(best.lx - pillW / 2).toFixed(1)}" y="${(best.ly - 14.5).toFixed(1)}" width="${pillW.toFixed(1)}" height="${pillH}" rx="6" fill="rgba(8,15,28,0.92)" stroke="#f5c451" stroke-opacity="0.72" stroke-width="1.2"/>
      <text x="${best.lx.toFixed(1)}" y="${(best.ly + 1.5).toFixed(1)}" text-anchor="middle" fill="#f8fafc" font-family="Inter,-apple-system,sans-serif" font-size="12.5" font-weight="700">${E(n.name)}</text>
    </g>`;
  }).join("");

  const distLabels = (vm.districts || []).map((d, idx) => {
    const cx = sx(d.center_km[0]), cy = sy(d.center_km[1]);
    const shortName = d.name.replace(/\s+Sanctuary$/i, "").toUpperCase();
    const estW = Math.max(96, shortName.length * 8.6);
    const hint = distOffsets[d.id];
    const cands = [
      ...(hint ? [hint] : []),
      [0, -52], [0, 54], [-92, -40], [92, -40], [-92, 44], [92, 44],
      [0, -82], [0, 82], [-126, 0], [126, 0], [-116, -68], [116, -68], [-116, 68], [116, 68],
    ];
    let best = null;
    for (const [ox, oy] of cands) {
      const lx = Math.max(estW / 2 + 12, Math.min(W - estW / 2 - 12, cx + ox));
      const ly = Math.max(66, Math.min(H - 64, cy + oy));
      const box = { x1: lx - estW / 2 - 6, y1: ly - 15, x2: lx + estW / 2 + 6, y2: ly + 8 };
      const ov = totalOverlap(box);
      if (!best || ov < best.ov) best = { lx, ly, box, ov };
      if (ov === 0) break;
    }
    const distLod = best.ov > 0 ? "2" : "1";
    if (distLod === "1") placedBoxes.push(best.box);
    const lvLabel = d.level_range ? `LV ${d.level_range.join("–")}` : "";
    return `<g data-vselect="district:${idx}" data-vlabel="district" data-lod-min="${distLod}" style="cursor:pointer">
      <text x="${best.lx.toFixed(1)}" y="${best.ly.toFixed(1)}" text-anchor="middle" fill="#f8fafc" font-family="Georgia,serif" font-size="11.8" font-weight="700" letter-spacing="1.1" paint-order="stroke" stroke="#08111e" stroke-width="4.8" stroke-linejoin="round">${E(shortName)}</text>
      ${lvLabel ? `<text data-lod-min="2" x="${best.lx.toFixed(1)}" y="${(best.ly + 14).toFixed(1)}" text-anchor="middle" fill="#f5c451" font-family="Inter,sans-serif" font-size="9.5" font-weight="700" letter-spacing="0.6" paint-order="stroke" stroke="#08111e" stroke-width="3.6">${E(lvLabel)}</text>` : ""}
    </g>`;
  }).join("");

  return `<svg class="wa-vector-svg" data-wa-vector-svg="1" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${E(vm.title || "True-Metric Vector Map")}">
    <defs>
      <filter id="hbLandShadow" x="-5%" y="-5%" width="110%" height="105%">
        <feDropShadow dx="0" dy="5" stdDeviation="6" flood-color="#04111a" flood-opacity="0.55"/>
      </filter>
      <clipPath id="hbFrameClip"><rect x="0" y="0" width="${W}" height="${H}"/></clipPath>
      ${landPath ? `<clipPath id="hbLandClip"><path d="${landPath}"/></clipPath>` : ""}
    </defs>
    <g clip-path="url(#hbFrameClip)">
    ${landPath ? `<path d="${landPath}" fill="none" stroke="#6cc2d8" stroke-width="18" stroke-opacity="0.16"/><path d="${landPath}" fill="none" stroke="#9ad9e8" stroke-width="7" stroke-opacity="0.30"/><path d="${landPath}" fill="#b7c294" stroke="#4f432e" stroke-width="2.2" filter="url(#hbLandShadow)"/>` : ""}
    ${islandPaths.map((ip) => `<path d="${ip}" fill="none" stroke="#8fd0e0" stroke-width="6" stroke-opacity="0.28"/><path d="${ip}" fill="#b1bc8e" stroke="#4f432e" stroke-width="1.6"/>`).join("")}
    </g>
    ${underlay}
    <g data-vlayer="elevation" clip-path="${hydroClip}">${macroZonesSvg}${elevContours}${ridgesSvg}${mountainsSvg}${forestsSvg}${grid}</g>
    <g data-vlayer="hydrology">${hydro}</g>
    <g data-vlayer="districts">${distPolys}</g>
    <g data-vlayer="transports">${transports}</g>
    <g data-vlayer="routes">${routes}</g>
    <g data-vlayer="hunts">${huntZonesSvg}${huntingNodesSvg}</g>
    <g data-vlayer="nodes">${dungeonNodesSvg}${townMarkersSvg}</g>
    <g data-vlayer="labels">${distLabels}${townLabelsSvg}</g>
  </svg>`;
}

// F-314: one hard-evidence pill + <details> body, shared by the map HUD, inspectors, town visualizer, record page and map directory.
const EV_META = { verified: ["✓", "Verified"], authored_unverified: ["⚠", "Unverified"], missing: ["✕", "Missing"] };
const evStatus = (ev) => (ev && EV_META[ev.status] ? ev.status : "missing");
const EV_ROLE = { studio_record: "Record", painted_art: "Painted map", step0_3: "Base map", step4_roads: "Roads", step5_underlay: "Underlay", step5_art: "Map art", town_plan: "Town plan", baked_scene: "Baked scene", screenshot: "Reference shot", asset_3d: "3D asset" };
const evShort = (sha) => (/^[0-9a-f]{64}$/.test(String(sha || "")) ? String(sha).slice(0, 8) : "no hash");
function evMiddle(path, max = 44) {
  const s = String(path || "");
  if (s.length <= max) return s;
  const head = Math.ceil((max - 1) * 0.4);
  return `${s.slice(0, head)}…${s.slice(s.length - (max - 1 - head))}`;
}

function renderEvidencePill(ev, { tag = "span", attrs = "", jump = false } = {}) {
  const st = evStatus(ev);
  const [icon, label] = EV_META[st];
  const E = (x) => escapeHtml(x).replace(/"/g, "&quot;");
  return `<${tag} class="ev-pill ev-pill--${st}" ${attrs} title="${E((ev && ev.canonical_path) || "")}" data-ev-sha="${E((ev && ev.sha256) || "")}"><span aria-hidden="true">${icon}</span> ${label} · <span class="ev-sha">${E(evShort(ev && ev.sha256))}</span>${jump ? ' <span aria-hidden="true">↓</span>' : ""}</${tag}>`;
}

function renderEvidenceBody(ev, ref) {
  const E = (x) => escapeHtml(String(x ?? "")).replace(/"/g, "&quot;");
  const e = ev || {};
  const path = e.canonical_path || "";
  const row = (k, v) => `<dt>${k}</dt><dd>${v}</dd>`;
  const arts = (e.artifacts || []).map((a) =>
    `<li><span class="ev-chip" title="${E(a.role)}">${E(EV_ROLE[a.role] || a.role)}</span> <code class="ev-path" title="${E(a.path)}">${E(evMiddle(a.path, 40))}</code> <code class="ev-sha" title="${E(a.sha256 || "")}">${E(evShort(a.sha256))}</code></li>`).join("");
  const refs = (e.verification_refs || []).map((r) =>
    `<li><span>${E(r.kind)} · <code class="ev-path" title="${E(r.ref)}">${E(evMiddle(r.ref, 40))}</code></span> <span class="ev-verdict ev-verdict--${r.verdict === "PASS" ? "pass" : "pending"}">${E(r.verdict)}</span></li>`).join("");
  return `<dl class="ev-dl">
    ${row("Status", renderEvidencePill(e))}
    ${row("Canonical", `<span class="ev-path-row"><code class="ev-path ev-path--full" data-ev-path title="${E(path)}">${E(path).replace(/\//g, "/<wbr>")}</code><button type="button" class="ev-copy" data-ev-copy="${E(path)}" aria-label="Copy canonical path ${E(path)}">Copy</button><span class="ev-copied" aria-live="polite"></span></span>`)}
    ${row("SHA-256", `<code class="ev-sha ev-sha--full">${E(/^[0-9a-f]{64}$/.test(String(e.sha256 || "")) ? e.sha256 : "no hash")}</code>`)}
    ${ref ? row("Layer", `${E(ref.layer)}${ref.recordId ? ` · <code>${E(ref.recordId)}</code>` : ""}`) : ""}
    ${row("Generator", `<code class="ev-path" title="${E(e.generator)}">${E(evMiddle(e.generator, 40))}</code>`)}
    ${e.commit_sha ? row("Commit", `<code>${E(e.commit_sha)}</code>`) : ""}
    ${arts ? row("Artifacts", `<ul class="ev-list">${arts}</ul>`) : ""}
    ${row("Verification", refs ? `<ul class="ev-list">${refs}</ul>` : '<span class="ev-none">No check covers this file yet</span>')}
  </dl>`;
}

function renderEvidenceBlock(ev, { cls = "", attrs = "", ref = null } = {}) {
  return `<details class="ev-block ${cls}" data-ev-block ${attrs}><summary class="ev-summary">${renderEvidencePill(ev)}<span class="ev-summary__hint">Evidence</span></summary>${renderEvidenceBody(ev, ref)}</details>`;
}

// An item that carries only {path, recordId, layer}: its file hash comes from the payload's registry, its check from its view.
function evidenceForRef(ref, registry, parent) {
  const hit = ref && registry && registry[ref.path];
  const p = parent || {};
  return {
    status: hit && hit.sha256 ? p.status : "missing",
    canonical_path: (ref && ref.path) || "",
    sha256: hit ? hit.sha256 : null,
    artifacts: [],
    generator: p.generator || "",
    verification_refs: p.verification_refs || [],
    commit_sha: p.commit_sha || null,
  };
}

if (typeof document !== "undefined" && !window.__evCopyBound) {
  window.__evCopyBound = true;
  document.addEventListener("click", (e) => {
    const btn = e.target.closest && e.target.closest("[data-ev-copy]");
    if (!btn) return;
    e.preventDefault();
    e.stopPropagation();
    const live = btn.parentElement && btn.parentElement.querySelector(".ev-copied");
    const done = (msg) => { if (live) { live.textContent = msg; setTimeout(() => { live.textContent = ""; }, 1600); } };
    (navigator.clipboard ? navigator.clipboard.writeText(btn.dataset.evCopy) : Promise.reject(new Error("no clipboard")))
      .then(() => done("Copied"), () => done("Copy failed"));
  }, true);
}

function renderWaLayersPopover(v, baseMap) {
  const E = (s) => escapeHtml(s).replace(/"/g, "&quot;");
  const vm = v && v.vector_map;
  const isVectorCanvas = !!(vm && baseMap !== "aerial");
  if (!isVectorCanvas) {
    if (vm && vm.step5_image) {
      const townCount = (vm.nodes || []).filter((n) => n.kind === "town").length;
      return `
      <div class="wa-layers-head">
        <strong>Layers</strong>
        <span class="wa-layers-lod">Step 5 Aerial Art</span>
      </div>
      <div class="wa-layer-group">
        <div class="wa-layer-group__title">Gameplay</div>
        <button type="button" class="wa-layer-row${townCount > 0 ? " is-active" : ""}" data-wa-vlayer="nodes" aria-pressed="${townCount > 0 ? "true" : "false"}"${townCount === 0 ? ' aria-disabled="true"' : ""}>
          <span class="wa-layer-row__main"><span class="wa-layer-row__dot" style="background:#f5c451"></span>Towns (${townCount})</span>
          <span class="wa-layer-row__state">${townCount > 0 ? "On" : "None"}</span>
        </button>
        <button type="button" class="wa-layer-row is-active" data-wa-toggle="labels" aria-pressed="true">
          <span class="wa-layer-row__main"><span class="wa-layer-row__dot" style="background:#f8fafc"></span>Labels</span>
          <span class="wa-layer-row__state">On</span>
        </button>
      </div>`;
    }
    const routesN = (v.routes || []).length;
    const zonesN = (v.zones || []).length;
    const routeDisabled = routesN === 0 ? ' aria-disabled="true"' : "";
    const zoneDisabled = zonesN === 0 ? ' aria-disabled="true"' : "";
    return `
      <div class="wa-layers-head">
        <strong>Layers</strong>
        <span class="wa-layers-lod">Aerial Overlays</span>
      </div>
      <div class="wa-layer-group">
        <div class="wa-layer-group__title">Network</div>
        <button type="button" class="wa-layer-row${routesN > 0 ? " is-active" : ""}" data-wa-toggle="routes" aria-pressed="${routesN > 0 ? "true" : "false"}"${routeDisabled}>
          <span class="wa-layer-row__main"><span class="wa-layer-row__dot" style="background:#f5c451"></span>Routes (${routesN})</span>
          <span class="wa-layer-row__state">${routesN > 0 ? "On" : "None"}</span>
        </button>
      </div>
      <div class="wa-layer-group">
        <div class="wa-layer-group__title">Gameplay</div>
        <button type="button" class="wa-layer-row${zonesN > 0 ? " is-active" : ""}" data-wa-toggle="zones" aria-pressed="${zonesN > 0 ? "true" : "false"}"${zoneDisabled}>
          <span class="wa-layer-row__main"><span class="wa-layer-row__dot" style="background:#38bdf8"></span>Hunt Zones (${zonesN})</span>
          <span class="wa-layer-row__state">${zonesN > 0 ? "On" : "None"}</span>
        </button>
        <button type="button" class="wa-layer-row is-active" data-wa-toggle="labels" aria-pressed="true">
          <span class="wa-layer-row__main"><span class="wa-layer-row__dot" style="background:#f8fafc"></span>Labels</span>
          <span class="wa-layer-row__state">On</span>
        </button>
      </div>`;
  }
  const counts = vm.layer_counts || {};
  const routesArr = vm.routes || [];
  const routesCount = Number.isFinite(counts.routes) ? counts.routes : routesArr.length;
  const districtsCount = Number.isFinite(counts.districts) ? counts.districts : (vm.districts || []).length;
  const transportsCount = Number.isFinite(counts.transports) ? counts.transports : (vm.transports || []).length;
  const nodesCount = Number.isFinite(counts.nodes) ? counts.nodes : (vm.nodes || []).length;
  const riversCount = (vm.hydrology || []).length;
  const elevCount = (vm.elevation_contours || []).length + (vm.ridges || []).length + (vm.macro_zones || []).length;
  const huntsCount = (vm.hunting_zones || []).length + (vm.nodes || []).filter((n) => n.kind !== "town" && n.kind !== "dungeon").length;
  const tierCounts = { primary: 0, secondary: 0, footpath: 0 };
  for (const rt of routesArr) tierCounts[classifyVectorRouteTier(rt)] += 1;

  const row = (attr, label, color, count, opts = {}) => {
    const zero = typeof count === "number" && count === 0;
    const text = typeof count === "number" ? `${label} (${count})` : label;
    const state = zero ? "None" : (opts.state || "On");
    return `<button type="button" class="wa-layer-row${zero ? "" : " is-active"}" ${attr} aria-pressed="${zero ? "false" : "true"}"${zero ? ' aria-disabled="true"' : ""}>
      <span class="wa-layer-row__main"><span class="wa-layer-row__dot" style="background:${color}"></span>${E(text)}</span>
      <span class="wa-layer-row__state">${E(state)}</span>
    </button>`;
  };

  const subTiersHtml = routesCount > 0
    ? `<div class="wa-layer-subtiers" role="group" aria-label="Road tiers">
        <button type="button" class="wa-tier-chip${tierCounts.primary ? " is-active" : ""}" data-wa-route-tier="primary" aria-pressed="${tierCounts.primary ? "true" : "false"}"${tierCounts.primary ? "" : ' aria-disabled="true"'}>Primary (${tierCounts.primary})</button>
        <button type="button" class="wa-tier-chip${tierCounts.secondary ? " is-active" : ""}" data-wa-route-tier="secondary" data-wa-lod-min="2" aria-pressed="${tierCounts.secondary ? "true" : "false"}"${tierCounts.secondary ? "" : ' aria-disabled="true"'}>Secondary (${tierCounts.secondary}) <span class="wa-tier-chip__lod">(≥1.4×)</span></button>
        <button type="button" class="wa-tier-chip${tierCounts.footpath ? " is-active" : ""}" data-wa-route-tier="footpath" data-wa-lod-min="3" aria-pressed="${tierCounts.footpath ? "true" : "false"}"${tierCounts.footpath ? "" : ' aria-disabled="true"'}>Footpaths (${tierCounts.footpath}) <span class="wa-tier-chip__lod">(≥2.4×)</span></button>
      </div>`
    : "";

  return `
    <div class="wa-layers-head">
      <strong>Layers</strong>
      <span class="wa-layers-lod" data-wa-lod-badge>LOD: Overview (&lt;1.4×)</span>
    </div>
    <div class="wa-layer-group">
      <div class="wa-layer-group__title">Terrain</div>
      ${row('data-wa-vlayer="elevation"', "Elevation", "#a3b87a", elevCount || undefined)}
      ${row('data-wa-vlayer="hydrology"', "Rivers", "#38bdf8", riversCount)}
    </div>
    <div class="wa-layer-group">
      <div class="wa-layer-group__title">Network</div>
      ${row('data-wa-vlayer="routes"', "Roads", "#e59028", routesCount)}
      ${subTiersHtml}
      ${row('data-wa-vlayer="transports"', "Transports", "#38bdf8", transportsCount)}
    </div>
    <div class="wa-layer-group">
      <div class="wa-layer-group__title">Gameplay</div>
      ${row('data-wa-vlayer="districts"', "Districts", "#cbd5e1", districtsCount)}
      ${row('data-wa-vlayer="hunts"', "Hunt Zones", "#fb923c", huntsCount)}
      ${row('data-wa-vlayer="nodes"', "Towns & Nodes", "#f5c451", nodesCount)}
      ${row('data-wa-toggle="labels"', "Labels", "#f8fafc", undefined)}
    </div>`;
}

function renderGodscarOpenMapView(v, realmId, canGoBack, modeArg, realmsList) {
  const E = (s) => escapeHtml(s).replace(/"/g, "&quot;");
  const hasVector = !!v.vector_map;
  const hasArt = Boolean((v.vector_map && v.vector_map.step5_image) || v.image);
  let baseMap;
  if (typeof modeArg === "string" && (modeArg === "aerial" || modeArg === "hybrid" || modeArg === "vector")) {
    baseMap = modeArg;
  } else if (typeof modeArg === "boolean") {
    baseMap = modeArg ? "vector" : defaultBaseMapForView(v);
  } else {
    baseMap = defaultBaseMapForView(v);
  }
  if (!hasVector) baseMap = "aerial";
  if (!hasArt && hasVector) baseMap = "vector";

  const isVectorCanvas = hasVector && baseMap !== "aerial";
  const usesStep5Aerial = !isVectorCanvas && Boolean(v.vector_map && v.vector_map.step5_image);
  const vmFrame = (v.vector_map && v.vector_map.frame_km) || { width_km: 12, height_km: 10 };
  const rw = usesStep5Aerial ? 1200 : (Number(v.width) || 1672);
  const rh = usesStep5Aerial ? Math.round((vmFrame.height_km / vmFrame.width_km) * 1200) : (Number(v.height) || 941);
  const artSrc = usesStep5Aerial ? v.vector_map.step5_image : (v.image || "");

  const routes = usesStep5Aerial ? "" : (v.routes || []).map((poly) => {
    const pts = (poly || []).filter((p) => Array.isArray(p) && p.length >= 2).map(([x, y]) => `${((x / 100) * rw).toFixed(1)},${((y / 100) * rh).toFixed(1)}`).join(" ");
    return pts ? `<polyline class="wa-route wa-route--halo" vector-effect="non-scaling-stroke" points="${pts}"/><polyline class="wa-route wa-route--line" vector-effect="non-scaling-stroke" points="${pts}"/>` : "";
  }).join("");
  const zonesSvg = usesStep5Aerial ? "" : (v.zones || []).map((z) => {
    const cx = ((z.x / 100) * rw).toFixed(1), cy = ((z.y / 100) * rh).toFixed(1);
    const rx = ((z.rx / 100) * rw).toFixed(1), ry = ((z.ry / 100) * rh).toFixed(1);
    const kind = z.kind === "elite" ? "elite" : "hunter";
    return `<ellipse class="wa-zone wa-zone--${kind}" vector-effect="non-scaling-stroke" cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}"><title>${E(z.label)} · ${E(z.sub || "")}</title></ellipse>`;
  }).join("");
  const zonePins = usesStep5Aerial ? "" : (v.zones || []).map((z, idx) => {
    const kind = z.kind === "elite" ? "elite" : "hunter";
    const meta = WA_KIND_META[kind];
    return `<button type="button" class="wa-pin wa-pin--${kind} wa-pin--zone" style="left:${Number(z.x)}%;top:${Number(z.y)}%" data-wa-zone="${idx}" aria-label="${E(z.label)} — ${E(z.sub || meta.label)}"><span class="wa-dot"></span><span class="wa-pill"><b>${meta.tag}</b> ${E(z.label)}</span></button>`;
  }).join("");
  const markerPins = usesStep5Aerial
    ? (v.vector_map.nodes || []).map((n, idx) => {
        if (n.kind !== "town") return "";
        const xp = +((Number(n.x_km) / vmFrame.width_km) * 100).toFixed(2);
        const yp = +((Number(n.y_km) / vmFrame.height_km) * 100).toFixed(2);
        const edgeCls = xp <= 14 ? " wa-pin--edge-left" : (xp >= 84 ? " wa-pin--edge-right" : "");
        return `<button type="button" class="wa-pin wa-pin--town${edgeCls}" style="left:${xp}%;top:${yp}%" data-vselect="node:${idx}" aria-label="Town ${E(n.name)}"><span class="wa-dot"></span><span class="wa-pill"><b>TOWN</b> ${E(n.name)}</span></button>`;
      }).join("")
    : (v.markers || []).map((m, idx) => {
        const kind = WA_KIND_META[m.kind] ? m.kind : "town";
        const meta = WA_KIND_META[kind];
        const shortName = String(m.label || "").replace(/^(Regional MVP:|Field MVP:|MVP:|RAID BOSS:|RAID:)\s*/i, "").replace(/\s*\(Godscar[^)]*\)\s*/i, "").split(" -> ")[0].split(" <- ")[0].trim();
        const mobileShort = shortName.replace(/^The\s+/i, "").replace(/\s+(Basin|Steppe)$/i, "");
        const edgeCls = [
          Number(m.x) <= 14 ? "wa-pin--edge-left" : (Number(m.x) >= 82 ? "wa-pin--edge-right" : ""),
          Number(m.y) >= 84 ? "wa-pin--edge-bottom" : "",
          (kind === "passage" && Number(m.y) <= 30 && Number(m.x) >= 82) ? "wa-pin--passage-offset" : "",
        ].filter(Boolean).join(" ");
        return `<button type="button" class="wa-pin wa-pin--${kind}${edgeCls ? ` ${edgeCls}` : ""}" style="left:${Number(m.x)}%;top:${Number(m.y)}%" data-wa-pin="${idx}" aria-label="${E(m.label)} — ${E(m.sub || meta.label)}"><span class="wa-dot"></span><span class="wa-pill"><b>${meta.tag}</b> <span class="wa-pill__full">${E(shortName)}</span><span class="wa-pill__short">${E(mobileShort)}</span></span></button>`;
      }).join("");

  const stageContent = isVectorCanvas
    ? renderHearthbloomVectorSvg(v.vector_map, v.image)
    : `<img class="wa-stage__img" src="/${E(artSrc)}" alt="${E(v.label)}" width="${rw}" height="${rh}" draggable="false">
        <svg class="wa-overlay-svg" viewBox="0 0 ${rw} ${rh}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">${routes}${zonesSvg}</svg>
        <div class="wa-pins">${zonePins}${markerPins}</div>`;

  const realms = Array.isArray(realmsList) ? realmsList : [];
  const activeRealmObj = realms.find((r) => r.id === realmId) || realms[0];
  const activeRealmLabel = activeRealmObj ? activeRealmObj.label : realmId;
  const activeViews = activeRealmObj && Array.isArray(activeRealmObj.views) ? activeRealmObj.views : [v];
  const isRootOverview = realmId === "surface" && !!v.is_overview;

  const realmMenuHtml = realms.map((r) =>
    `<button type="button" class="wa-menu-item${r.id === realmId ? " is-active" : ""}" data-wa-realm="${E(r.id)}" role="menuitemradio" aria-checked="${r.id === realmId}"><span>${E(r.label)}</span><span class="wa-menu-item__meta">${(r.views || []).length}</span></button>`
  ).join("");

  const viewMenuHtml = [
    ...activeViews.map((vw) =>
      `<button type="button" class="wa-menu-item${vw.id === v.id ? " is-active" : ""}" data-wa-realm="${E(realmId)}" data-wa-view="${E(vw.id)}" role="menuitemradio" aria-checked="${vw.id === v.id}"><span>${E(vw.label)}</span>${vw.vector_map ? `<span class="wa-menu-item__meta">${vw.vector_map.step5_image ? "Step 5" : "Vector"}</span>` : ""}</button>`
    ),
    ...(realms.length > 1
      ? [`<div class="wa-menu-group-label">Realms</div>`, ...realms.map((r) =>
          `<button type="button" class="wa-menu-item${r.id === realmId ? " is-active" : ""}" data-wa-realm="${E(r.id)}" role="menuitemradio" aria-checked="${r.id === realmId}"><span>${E(r.label)}</span><span class="wa-menu-item__meta">${(r.views || []).length}</span></button>`
        )]
      : []),
  ].join("");

  const histBackBtn = canGoBack ? `<button type="button" class="wa-hud-btn" data-wa-back aria-label="Previous map view">←</button>` : "";
  const recBtn = v.continent_record
    ? `<button type="button" class="wa-hud-btn" data-record="${E(v.continent_record)}" aria-label="Open Game DB Record">↗<span class="wa-crumb__db-text"> DB</span></button>`
    : "";

  const baseSwitchHtml = (hasVector && hasArt)
    ? `<div class="wa-hud wa-hud--tc" data-wa-hud-tc>
        <div class="wa-seg" role="group" aria-label="Base map style" data-wa-basemap-switch>
          <button type="button" class="wa-seg__btn${baseMap === "aerial" ? " is-active" : ""}" data-wa-basemap="aerial" aria-pressed="${baseMap === "aerial"}">Aerial Art</button>
          <button type="button" class="wa-seg__btn${baseMap === "hybrid" ? " is-active" : ""}" data-wa-basemap="hybrid" aria-pressed="${baseMap === "hybrid"}">Hybrid</button>
          <button type="button" class="wa-seg__btn${baseMap === "vector" ? " is-active" : ""}" data-wa-basemap="vector" aria-pressed="${baseMap === "vector"}">Vector</button>
        </div>
      </div>`
    : (hasVector && !hasArt)
      ? `<div class="wa-hud wa-hud--tc" data-wa-hud-tc>
          <div class="wa-seg" role="status" aria-label="Vector-only base map" data-wa-basemap-switch>
            <span class="wa-seg__badge" data-wa-basemap="vector">Vector (Step 0–3)</span>
          </div>
        </div>`
      : "";

  const presentArtKinds = [];
  if (!isVectorCanvas) {
    const seenKinds = new Set();
    for (const m of (v.markers || [])) seenKinds.add(WA_KIND_META[m.kind] ? m.kind : "town");
    for (const z of (v.zones || [])) seenKinds.add(z.kind === "elite" ? "elite" : "hunter");
    for (const k of ["continent", "town", "save_camp", "hunter", "elite", "mvp", "raid", "passage"]) {
      if (seenKinds.has(k)) presentArtKinds.push(k);
    }
  }
  const legendItemsHtml = isVectorCanvas
    ? `<span class="wa-legend__item"><span class="wa-legend__dot" style="background:#f5c451"></span>Town</span>
       <span class="wa-legend__item"><span class="wa-legend__dot" style="background:#7e22ce"></span>Dungeon</span>
       <span class="wa-legend__item"><span class="wa-legend__dot" style="background:#d97706"></span>Hunt</span>
       <span class="wa-legend__item"><span class="wa-legend__line"></span>Main Road</span>
       <span class="wa-legend__item"><span class="wa-legend__line wa-legend__line--dash"></span>Trail</span>
       <span class="wa-legend__item"><span class="wa-legend__line wa-legend__line--river"></span>River</span>`
    : (presentArtKinds.length ? presentArtKinds : ["continent", "passage"]).map((k) => {
        const col = k === "passage" ? "#38bdf8" : WA_KIND_META[k].color;
        const cls = k === "passage" ? "wa-legend__dot wa-legend__dot--dashed" : "wa-legend__dot";
        return `<span class="wa-legend__item"><span class="${cls}" style="background:${col}"></span>${E(WA_KIND_META[k].label.replace("Open-World ", ""))}</span>`;
      }).join("");

  const scalebarHtml = isVectorCanvas
    ? `<div class="wa-scalebar" data-wa-scalebar aria-label="Map scale">
        <div class="wa-scalebar__labels"><span>0</span><span data-wa-scale-mid>1 km</span><span data-wa-scale-max>2 km</span></div>
        <div class="wa-scalebar__bar"></div>
      </div>`
    : "";

  return `
    <div class="wa-viewport" data-wa-viewport tabindex="0" aria-label="Interactive pan and zoom map of ${E(v.label)}">
      <div class="wa-stage ${isVectorCanvas ? "wa-stage--vector" : "wa-stage--art"}" data-wa-stage data-wa-stage-kind="${isVectorCanvas ? "vector" : "art"}" data-wa-ar="${isVectorCanvas ? "1.2" : (rw / rh).toFixed(4)}">
        ${stageContent}
      </div>

      <div class="wa-hud wa-hud--tl" data-wa-hud-tl>
        <div class="wa-glass-pill wa-crumb" role="navigation" aria-label="Atlas navigation">
          ${histBackBtn}
          ${realms.length ? `<div class="wa-dropdown-anchor wa-crumb__realm-wrap">
            <button type="button" class="wa-hud-btn" data-wa-menu-btn="realm" aria-haspopup="menu" aria-expanded="false"><span class="wa-crumb__label">${E(activeRealmLabel.split(" (")[0])}</span><span class="wa-crumb__caret" aria-hidden="true">▾</span></button>
            <div class="wa-menu-popover" data-wa-menu="realm" role="menu" aria-label="Vertical Realms" hidden>${realmMenuHtml}</div>
          </div><span class="wa-crumb__sep" aria-hidden="true">/</span>` : ""}
          ${!isRootOverview ? `<span class="wa-crumb__overview-wrap"><button type="button" class="wa-hud-btn" data-wa-realm="surface" data-wa-view="${E(v.parent_view || "world-overview")}" aria-label="World Overview">Overview</button><span class="wa-crumb__sep" aria-hidden="true">›</span></span>` : ""}
          <div class="wa-dropdown-anchor">
            <button type="button" class="wa-hud-btn is-active" data-wa-menu-btn="view" aria-haspopup="menu" aria-expanded="false"><span class="wa-crumb__label">${E(v.label)}</span><span class="wa-crumb__caret" aria-hidden="true">▾</span></button>
            <div class="wa-menu-popover" data-wa-menu="view" role="menu" aria-label="Continents or Floors" hidden>${viewMenuHtml}</div>
          </div>
          ${recBtn}
        </div>
      </div>

      ${baseSwitchHtml}

      <div class="wa-hud wa-hud--tr" data-wa-hud-tr>
        <button type="button" class="wa-hud-btn wa-glass-pill wa-ev-btn wa-ev-btn--${evStatus(v.evidence)}" data-wa-ev-btn aria-haspopup="dialog" aria-expanded="false" aria-controls="waEvidencePopover" aria-label="Hard evidence for ${E(v.label)}: ${EV_META[evStatus(v.evidence)][1]}, sha ${E(evShort(v.evidence && v.evidence.sha256))}" data-ev-sha="${E((v.evidence && v.evidence.sha256) || "")}">
          <span aria-hidden="true">${EV_META[evStatus(v.evidence)][0]}</span><span class="wa-ev-btn__sha ev-sha">${E(evShort(v.evidence && v.evidence.sha256))}</span><span class="wa-ev-btn__ref">Map</span>
        </button>
        <button type="button" class="wa-hud-btn wa-glass-pill" data-wa-layers-btn aria-haspopup="true" aria-expanded="false" aria-controls="waLayersPopover" aria-label="Toggle map layers">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="12 2 2 7 12 12 22 7 12 2"></polygon><polyline points="2 17 12 22 22 17"></polyline><polyline points="2 12 12 17 22 12"></polyline></svg>
          <span class="wa-layers-btn__text">Layers</span>
        </button>
      </div>

      <div class="wa-layers-popover" id="waLayersPopover" data-wa-layers-popover role="region" aria-label="Map layers" hidden>
        ${renderWaLayersPopover(v, baseMap)}
      </div>

      <div class="wa-layers-popover wa-ev-popover" id="waEvidencePopover" data-wa-evidence-popover role="dialog" tabindex="-1" aria-label="Hard evidence for ${E(v.label)}" hidden>
        <div class="wa-layers-head"><strong>Hard Evidence</strong><span class="wa-layers-lod">${E(v.label)}</span></div>
        ${renderEvidenceBody(v.evidence, null)}
      </div>

      <div class="wa-hud wa-hud--bl" data-wa-hud-bl>
        ${scalebarHtml}
        <div class="wa-legend-wrap">
          <div class="wa-legend-pill" data-wa-legend-pill aria-label="Map legend">${legendItemsHtml}</div>
          <button type="button" class="wa-hud-btn wa-glass-pill wa-legend-mobile-btn" data-wa-legend-btn aria-expanded="false" aria-controls="waLegendPopover" aria-label="Toggle map legend">Key</button>
          <div class="wa-legend-popover" id="waLegendPopover" data-wa-legend-popover role="region" aria-label="Map legend" hidden>${legendItemsHtml}</div>
        </div>
      </div>

      <div class="wa-hud wa-hud--br" data-wa-hud-br>
        <div class="wa-compass" data-wa-compass role="img" aria-label="North arrow pointing up">
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
            <polygon points="12,3 15.5,12 12,10 8.5,12" fill="#f5c451"/>
            <polygon points="12,21 15.5,12 12,14 8.5,12" fill="#94a3b8"/>
            <text x="12" y="9" text-anchor="middle" fill="#08111e" font-size="0"></text>
          </svg>
        </div>
        <div class="wa-zoom-controls" data-wa-zoom-bar aria-label="Zoom controls">
          <button type="button" class="wa-zoom-btn" data-wa-zoom="in" aria-label="Zoom in">+</button>
          <span class="wa-zoom-readout" data-wa-zoom-label>100%</span>
          <button type="button" class="wa-zoom-btn" data-wa-zoom="out" aria-label="Zoom out">−</button>
          <button type="button" class="wa-zoom-btn wa-zoom-btn--reset" data-wa-zoom="reset" aria-label="Fit map to view">Fit</button>
          <button type="button" class="wa-zoom-btn wa-zoom-btn--reset" data-wa-fullscreen aria-label="Toggle fullscreen">⛶</button>
        </div>
      </div>

      <aside class="wa-inspector" data-wa-inspector role="dialog" aria-label="Selected map feature details" hidden aria-live="polite"></aside>
    </div>`;
}

function renderGodscarOpenMap(map, opts) {
  const E = (s) => escapeHtml(s).replace(/"/g, "&quot;");
  const realms = Array.isArray(map.realms) ? map.realms : [];
  if (!realms.length) return "";
  const activeRealm = realms.find((r) => r.id === map.default_realm) || realms[0];
  const activeView = activeRealm.views.find((v) => v.id === activeRealm.default_view) || activeRealm.views[0];
  const initialBaseMap = defaultBaseMapForView(activeView);
  const payload = JSON.stringify(map).replace(/</g, "\\u003c").replace(/>/g, "\\u003e").replace(/&/g, "\\u0026");
  return `
    <section class="world-atlas${opts && opts.immersive ? " world-atlas--immersive" : ""}" id="worldAtlas" data-basemap="${E(initialBaseMap)}" data-zoom-tier="1" data-show-zones="true" data-show-routes="true" data-show-labels="true" data-vlayer-elevation="true" data-vlayer-hydrology="true" data-vlayer-districts="true" data-vlayer-routes="true" data-vlayer-transports="true" data-vlayer-hunts="true" data-vlayer-nodes="true" data-rtier-primary="true" data-rtier-secondary="true" data-rtier-footpath="true" aria-label="${E(map.title || "Living Godscar Atlas")}">
      <script type="application/json" data-wa-data>${payload}${"</" + "script>"}
      <div class="wa-canvas-wrap" data-wa-canvas>${renderGodscarOpenMapView(activeView, activeRealm.id, false, initialBaseMap, realms)}</div>
    </section>`;
}

function initGodscarOpenMap(root) {
  const el = root.querySelector("#worldAtlas");
  if (!el || el.dataset.waBound) return;
  el.dataset.waBound = "1";
  const dataEl = el.querySelector("[data-wa-data]");
  if (!dataEl) return;
  let atlas;
  try { atlas = JSON.parse(dataEl.textContent); } catch { return; }
  const E = (s) => escapeHtml(s).replace(/"/g, "&quot;");
  let realmId = atlas.default_realm || atlas.realms[0].id;
  let viewId = (atlas.realms.find((r) => r.id === realmId) || atlas.realms[0]).default_view;
  const getRealm = (id) => atlas.realms.find((r) => r.id === id) || atlas.realms[0];
  const getView = (r, vid) => r.views.find((v) => v.id === vid) || r.views[0];
  let baseMap = defaultBaseMapForView(getView(getRealm(realmId), viewId));
  const viewHistory = [];
  let scale = 1, tx = 0, ty = 0, dragging = false, sx = 0, sy = 0, downX = 0, downY = 0, moved = false;
  let pinchDist = 0, pinchScale = 1;
  let resizeObs = null;

  function formatKmDist(km) {
    if (km >= 1) return `${Number(km.toFixed(km >= 2 ? 0 : 1))} km`;
    return `${Math.round(km * 1000)} m`;
  }

  function syncZoomTierAndScalebar() {
    const tier = scale < 1.4 ? "1" : scale <= 2.4 ? "2" : "3";
    el.dataset.zoomTier = tier;
    el.querySelectorAll("[data-wa-lod-min]").forEach((chip) => chip.classList.toggle("is-lod-hidden", Number(tier) < Number(chip.dataset.waLodMin)));
    const lodEl = el.querySelector("[data-wa-lod-badge]");
    if (lodEl) {
      lodEl.textContent = tier === "1" ? "LOD: Overview (<1.4×)" : tier === "2" ? "LOD: Regional (1.4–2.4×)" : "LOD: Detail (>2.4×)";
    }
    const maxEl = el.querySelector("[data-wa-scale-max]");
    const midEl = el.querySelector("[data-wa-scale-mid]");
    const barEl = el.querySelector(".wa-scalebar__bar");
    if (maxEl && midEl) {
      const r = getRealm(realmId);
      const v = getView(r, viewId);
      const vm = v && v.vector_map;
      const svg = el.querySelector("[data-wa-vector-svg]");
      let spanKm = 2 / Math.max(1, scale);
      let barPx = 88;
      if (vm && svg) {
        const f = vm.frame_km || { width_km: 12, height_km: 10 };
        const rect = svg.getBoundingClientRect();
        const svgAr = f.width_km / f.height_km;
        const drawnW = Math.min(rect.width, rect.height * svgAr);
        const pxPerKm = drawnW / f.width_km;
        if (pxPerKm > 1) {
          const targetPx = window.innerWidth <= 760 ? 64 : 88;
          const nice = [0.2, 0.5, 1, 2, 4, 5];
          spanKm = nice.reduce((best, n) => (Math.abs(n * pxPerKm - targetPx) < Math.abs(best * pxPerKm - targetPx) ? n : best), nice[0]);
          barPx = Math.max(48, Math.min(132, Math.round(spanKm * pxPerKm)));
        }
      }
      if (barEl) barEl.style.width = `${barPx}px`;
      maxEl.textContent = formatKmDist(spanKm);
      midEl.textContent = formatKmDist(spanKm / 2);
    }
  }

  function fitStage() {
    const vp = el.querySelector("[data-wa-viewport]");
    const stage = el.querySelector("[data-wa-stage]");
    if (!vp || !stage) return;
    const vw = vp.clientWidth;
    const vh = vp.clientHeight;
    if (!vw || !vh) return;
    if (stage.dataset.waStageKind === "vector") {
      stage.style.width = `${vw}px`;
      stage.style.height = `${vh}px`;
    } else {
      const ar = Number(stage.dataset.waAr) || (1672 / 941);
      const fitW = Math.min(vw, vh * ar);
      const fitH = fitW / ar;
      stage.style.width = `${fitW.toFixed(1)}px`;
      stage.style.height = `${fitH.toFixed(1)}px`;
    }
  }

  function applyTransform() {
    const vp = el.querySelector("[data-wa-viewport]");
    const stage = el.querySelector("[data-wa-stage]");
    const lbl = el.querySelector("[data-wa-zoom-label]");
    if (!stage) return;
    fitStage();
    scale = Math.max(1, Math.min(4, scale));
    const vw = vp ? vp.clientWidth : stage.offsetWidth;
    const vh = vp ? vp.clientHeight : stage.offsetHeight;
    const maxPanX = Math.max(0, (stage.offsetWidth * scale - vw) / 2);
    const maxPanY = Math.max(0, (stage.offsetHeight * scale - vh) / 2);
    tx = maxPanX <= 0 ? 0 : Math.max(-maxPanX, Math.min(maxPanX, tx));
    ty = maxPanY <= 0 ? 0 : Math.max(-maxPanY, Math.min(maxPanY, ty));
    stage.style.transform = `translate(${tx.toFixed(1)}px, ${ty.toFixed(1)}px) scale(${scale.toFixed(3)})`;
    if (lbl) lbl.textContent = `${Math.round(scale * 100)}%`;
    syncZoomTierAndScalebar();
  }

  function closeMenus() {
    el.querySelectorAll("[data-wa-menu]").forEach((m) => { m.hidden = true; });
    el.querySelectorAll("[data-wa-menu-btn]").forEach((b) => { b.setAttribute("aria-expanded", "false"); });
  }

  function closeLayersPopover() {
    const pop = el.querySelector("[data-wa-layers-popover]");
    const btn = el.querySelector("[data-wa-layers-btn]");
    if (pop) pop.hidden = true;
    if (btn) { btn.setAttribute("aria-expanded", "false"); btn.classList.remove("is-active"); }
  }

  function closeEvidencePopover() {
    const pop = el.querySelector("[data-wa-evidence-popover]");
    const btn = el.querySelector("[data-wa-ev-btn]");
    if (pop) pop.hidden = true;
    if (btn) { btn.setAttribute("aria-expanded", "false"); btn.classList.remove("is-active"); }
  }

  function closeLegendPopover() {
    const pop = el.querySelector("[data-wa-legend-popover]");
    const btn = el.querySelector("[data-wa-legend-btn]");
    if (pop) pop.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
  }

  function closeInspector() {
    const box = el.querySelector("[data-wa-inspector]");
    if (box) { box.hidden = true; box.innerHTML = ""; }
    el.querySelectorAll(".wa-pin.is-selected").forEach((p) => p.classList.remove("is-selected"));
  }

  function syncLayerButtonStates() {
    el.querySelectorAll("[data-wa-vlayer]").forEach((btn) => {
      if (btn.getAttribute("aria-disabled") === "true") return;
      const key = btn.dataset.waVlayer;
      const dataKey = `vlayer${key.charAt(0).toUpperCase()}${key.slice(1)}`;
      const on = el.dataset[dataKey] !== "false";
      btn.classList.toggle("is-active", on);
      btn.setAttribute("aria-pressed", String(on));
      const st = btn.querySelector(".wa-layer-row__state");
      if (st) st.textContent = on ? "On" : "Off";
    });
    el.querySelectorAll("[data-wa-route-tier]").forEach((btn) => {
      if (btn.getAttribute("aria-disabled") === "true") return;
      const tier = btn.dataset.waRouteTier;
      const dataKey = `rtier${tier.charAt(0).toUpperCase()}${tier.slice(1)}`;
      const on = el.dataset[dataKey] !== "false";
      btn.classList.toggle("is-active", on);
      btn.setAttribute("aria-pressed", String(on));
    });
    el.querySelectorAll("[data-wa-toggle]").forEach((btn) => {
      if (btn.getAttribute("aria-disabled") === "true") return;
      const key = btn.dataset.waToggle;
      const attr = key === "zones" ? "showZones" : key === "routes" ? "showRoutes" : "showLabels";
      const on = el.dataset[attr] !== "false";
      btn.classList.toggle("is-active", on);
      btn.setAttribute("aria-pressed", String(on));
      const st = btn.querySelector(".wa-layer-row__state");
      if (st) st.textContent = on ? "On" : "Off";
    });
  }

  function viewEvidenceBlock(v, layer, recordId) {
    return renderEvidenceBlock(v && v.evidence, { cls: "wa-inspector__evidence", ref: { layer, recordId } });
  }

  function showInspectorCard({ badge, color, title, sub, actionsHtml, evidenceHtml }) {
    const box = el.querySelector("[data-wa-inspector]");
    if (!box) return;
    closeLayersPopover();
    closeEvidencePopover();
    closeMenus();
    closeLegendPopover();
    box.innerHTML = `
      <div class="wa-inspector__head">
        <div>
          <span class="wa-inspector__badge" style="border-color:${color};color:${color}">${E(badge)}</span>
          <h3 class="wa-inspector__title">${E(title)}</h3>
        </div>
        <button type="button" class="wa-inspector__close" data-wa-close-inspector aria-label="Close details">×</button>
      </div>
      ${sub ? `<p class="wa-inspector__sub">${E(sub)}</p>` : ""}
      ${actionsHtml ? `<div class="wa-inspector__actions">${actionsHtml}</div>` : ""}
      ${evidenceHtml || ""}`;
    box.hidden = false;
  }

  function openZoneInspector(zoneIdx) {
    const r = getRealm(realmId);
    const v = getView(r, viewId);
    const z = (v.zones || [])[zoneIdx];
    if (!z) return;
    el.querySelectorAll(".wa-pin.is-selected").forEach((p) => p.classList.remove("is-selected"));
    const pinEl = el.querySelector(`[data-wa-zone="${zoneIdx}"]`);
    if (pinEl) pinEl.classList.add("is-selected");
    const kind = z.kind === "elite" ? "elite" : "hunter";
    const meta = WA_KIND_META[kind];
    const recBtn = z.record
      ? `<button type="button" class="wa-pill-btn wa-pill-btn--accent" data-record="${E(z.record)}">Open Game DB Record →</button>`
      : "";
    showInspectorCard({ badge: meta.label, color: meta.color, title: z.label, sub: z.sub || "", actionsHtml: recBtn, evidenceHtml: viewEvidenceBlock(v, "zones", z.record || z.label) });
  }

  function openInspector(markerIdx) {
    const r = getRealm(realmId);
    const v = getView(r, viewId);
    const m = (v.markers || [])[markerIdx];
    if (!m) return;
    if (m.kind === "continent" && m.target_view) {
      switchTo(m.target_realm || r.id, m.target_view);
      return;
    }
    el.querySelectorAll(".wa-pin.is-selected").forEach((p) => p.classList.remove("is-selected"));
    const pinEl = el.querySelector(`[data-wa-pin="${markerIdx}"]`);
    if (pinEl) pinEl.classList.add("is-selected");
    const kind = WA_KIND_META[m.kind] ? m.kind : "town";
    const meta = WA_KIND_META[kind];
    const townRecId = m.record && m.record.startsWith("node:") ? m.record.slice(5) : "";
    const townBtn = kind === "town"
      ? `<button type="button" class="wa-hud-btn wa-hud-btn--primary" data-wa-open-town="${E(townRecId)}" data-wa-town-name="${E(m.label)}">Open Town Map →</button>`
      : "";
    const enterBtn = m.target_view
      ? `<button type="button" class="wa-pill-btn wa-pill-btn--accent" data-wa-realm="${E(m.target_realm || r.id)}" data-wa-view="${E(m.target_view)}">${m.kind === "passage" ? "Walk Passage →" : "Enter Map →"}</button>`
      : "";
    const recBtn = m.record
      ? `<button type="button" class="wa-pill-btn" data-record="${E(m.record)}">Open Game DB Record →</button>`
      : "";
    showInspectorCard({ badge: meta.label, color: meta.color, title: m.label, sub: m.sub || "", actionsHtml: `${townBtn}${enterBtn}${recBtn}`, evidenceHtml: viewEvidenceBlock(v, "markers", m.record || m.label) });
  }

  function openVectorSelection(vselectVal) {
    const [vtype, vidxStr] = String(vselectVal || "").split(":");
    const vidx = Number(vidxStr);
    const r = getRealm(realmId);
    const v = getView(r, viewId);
    const vm = v && v.vector_map;
    if (!vm) return;
    let badge = "Vector", color = "#f5c451", title = "", sub = "", rec = "", townBtn = "";
    const layerKey = { district: "districts", route: "routes", transport: "transports", node: "nodes", hzone: "hunting_zones" }[vtype];
    const item = layerKey && (vm[layerKey] || [])[vidx];
    const evRef = (item && item.evidenceRef) || { path: (v.evidence && v.evidence.canonical_path) || "", recordId: item && (item.id || item.label), layer: layerKey };
    if (vtype === "district" && vm.districts[vidx]) {
      const d = vm.districts[vidx];
      badge = `District${d.elevation_band != null ? ` · E${d.elevation_band}` : ""}`; color = "#f5c451";
      title = d.name;
      sub = `Lv ${(d.level_range || [1, 15]).join("–")} · ${d.terrain_group || "basin"} · Center (${d.center_km[0]}km, ${d.center_km[1]}km)${d.weather_summary ? ` · Weather: ${d.weather_summary}` : ""}`;
      rec = d.record || (d.id ? `district:${d.id}` : "");
    } else if (vtype === "route" && vm.routes[vidx]) {
      const rt = vm.routes[vidx];
      badge = `Road · ${rt.priority || classifyVectorRouteTier(rt)}`; color = "#f5c451";
      title = rt.gateway || rt.id;
      sub = `${rt.length_km} km · ${rt.walk_minutes ?? rt.computed_walk_minutes} min walk${rt.computed_walk_minutes ? ` (computed ${rt.computed_walk_minutes}m @ 3m/s)` : ""}${rt.transition ? ` · ${rt.transition}` : ""}`;
    } else if (vtype === "transport" && vm.transports[vidx]) {
      const tr = vm.transports[vidx];
      badge = `Transport · ${tr.mode}`; color = "#38bdf8";
      title = `${String(tr.mode || "").toUpperCase()} Line (${tr.length_km} km)`;
      sub = tr.note || "";
    } else if (vtype === "hzone" && (vm.hunting_zones || [])[vidx]) {
      const hz = vm.hunting_zones[vidx];
      badge = "Hunting Zone"; color = "#fb923c";
      title = hz.label;
      sub = `Lv ${(hz.level_range || [1, 15]).join("–")} · Area (${hz.x_km}km, ${hz.y_km}km)`;
      rec = hz.record || "";
    } else if (vtype === "node" && vm.nodes[vidx]) {
      const nd = vm.nodes[vidx];
      badge = nd.kind === "town" ? "Town" : nd.kind === "dungeon" ? "Dungeon" : "Hunting Area";
      color = nd.kind === "town" ? "#f5c451" : nd.kind === "dungeon" ? "#c084fc" : "#fb923c";
      title = nd.name;
      sub = `Lv ${(nd.level_range || [1, 15]).join("–")} · Coords (${nd.x_km}km, ${nd.y_km}km)${nd.spawns_count ? ` · ${nd.spawns_count} monster packs` : ""}`;
      rec = nd.record || (nd.id ? `node:${nd.id}` : "");
      if (nd.kind === "town") {
        townBtn = `<button type="button" class="wa-hud-btn wa-hud-btn--primary" data-wa-open-town="${E(nd.id || "")}" data-wa-town-name="${E(nd.name || "")}">Open Town Map →</button>`;
      }
    }
    if (title) {
      const recBtn = rec ? `<button type="button" class="wa-pill-btn" data-record="${E(rec)}">Open Game DB Record →</button>` : "";
      const evidenceHtml = renderEvidenceBlock(evidenceForRef(evRef, atlas.evidenceRegistry, v.evidence), { cls: "wa-inspector__evidence", ref: evRef });
      showInspectorCard({ badge, color, title, sub, actionsHtml: `${townBtn}${recBtn}`, evidenceHtml });
    }
  }

  function syncFullscreenBtn() {
    const fsBtn = el.querySelector("[data-wa-fullscreen]");
    if (!fsBtn) return;
    const on = el.classList.contains("is-fullscreen");
    fsBtn.setAttribute("aria-pressed", String(on));
    fsBtn.textContent = on ? "✕" : "⛶";
  }

  function renderActiveView() {
    const r = getRealm(realmId);
    const v = getView(r, viewId);
    const hasVector = !!v.vector_map;
    const hasArt = Boolean((v.vector_map && v.vector_map.step5_image) || v.image);
    if (!hasVector) baseMap = "aerial";
    else if (!hasArt) baseMap = "vector";
    el.dataset.basemap = baseMap;
    const wrap = el.querySelector("[data-wa-canvas]");
    if (wrap) {
      scale = 1; tx = 0; ty = 0; dragging = false; moved = false; pinchDist = 0;
      wrap.innerHTML = renderGodscarOpenMapView(v, r.id, viewHistory.length > 0, baseMap, atlas.realms);
      syncLayerButtonStates();
      syncFullscreenBtn();
      bindViewport();
    }
  }

  function switchTo(nextRealm, nextView, opts) {
    const r = getRealm(nextRealm || realmId);
    const v = getView(r, nextView || r.default_view);
    if ((!opts || !opts.fromBack) && (r.id !== realmId || v.id !== viewId)) {
      viewHistory.push({ realmId, viewId });
      if (viewHistory.length > 30) viewHistory.shift();
    }
    realmId = r.id;
    viewId = v.id;
    baseMap = defaultBaseMapForView(v);
    try {
      const url = new URL(window.location.href);
      url.searchParams.set("wa_realm", realmId);
      url.searchParams.set("wa_view", viewId);
      if (opts && (opts.fromPopstate || opts.initialSync)) {
        window.history.replaceState(window.history.state, "", url.toString());
      } else {
        window.history.pushState(window.history.state, "", url.toString());
      }
    } catch {}
    renderActiveView();
  }

  function zoomAt(nextScale, clientX, clientY) {
    const clamped = Math.max(1, Math.min(4, nextScale));
    const vp = el.querySelector("[data-wa-viewport]");
    if (vp && clientX != null && clientY != null && scale > 0) {
      const rect = vp.getBoundingClientRect();
      const ox = clientX - (rect.left + rect.width / 2);
      const oy = clientY - (rect.top + rect.height / 2);
      const ratio = clamped / scale;
      tx = ox - (ox - tx) * ratio;
      ty = oy - (oy - ty) * ratio;
    }
    scale = clamped;
    applyTransform();
  }

  function bindViewport() {
    if (resizeObs) { resizeObs.disconnect(); resizeObs = null; }
    const vp = el.querySelector("[data-wa-viewport]");
    if (!vp) return;
    if (typeof ResizeObserver !== "undefined") {
      resizeObs = new ResizeObserver(() => applyTransform());
      resizeObs.observe(vp);
    }
    vp.addEventListener("wheel", (e) => {
      if (e.target.closest("[data-wa-layers-popover]") || e.target.closest("[data-wa-evidence-popover]") || e.target.closest("[data-wa-inspector]") || e.target.closest("[data-wa-menu]")) return;
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.15 : 0.87;
      zoomAt(scale * factor, e.clientX, e.clientY);
    }, { passive: false });
    vp.addEventListener("touchstart", (e) => {
      if (e.touches.length === 2) {
        dragging = false;
        vp.classList.remove("is-dragging");
        pinchDist = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
        pinchScale = scale;
      }
    }, { passive: true });
    vp.addEventListener("touchmove", (e) => {
      if (e.touches.length === 2 && pinchDist > 0) {
        e.preventDefault();
        const d = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
        const cx = (e.touches[0].clientX + e.touches[1].clientX) / 2;
        const cy = (e.touches[0].clientY + e.touches[1].clientY) / 2;
        zoomAt(pinchScale * (d / pinchDist), cx, cy);
      }
    }, { passive: false });
    vp.addEventListener("touchend", () => { pinchDist = 0; }, { passive: true });
    vp.addEventListener("pointerdown", (e) => {
      if (e.button !== 0 || e.target.closest("button") || e.target.closest(".wa-hud") || e.target.closest("[data-wa-inspector]") || e.target.closest("[data-wa-layers-popover]") || e.target.closest("[data-wa-evidence-popover]")) return;
      dragging = true; moved = false; downX = e.clientX; downY = e.clientY; sx = e.clientX - tx; sy = e.clientY - ty;
    });
    vp.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      if (!moved) {
        if (Math.hypot(e.clientX - downX, e.clientY - downY) <= 4) return;
        moved = true;
        vp.classList.add("is-dragging");
        try { vp.setPointerCapture(e.pointerId); } catch {}
      }
      tx = e.clientX - sx; ty = e.clientY - sy;
      applyTransform();
    });
    vp.addEventListener("pointerup", () => { dragging = false; vp.classList.remove("is-dragging"); if (moved) setTimeout(() => { moved = false; }, 0); });
    vp.addEventListener("pointercancel", () => { dragging = false; moved = false; vp.classList.remove("is-dragging"); });
    vp.addEventListener("dblclick", (e) => {
      if (e.target.closest(".wa-hud") || e.target.closest("[data-wa-inspector]") || e.target.closest("[data-wa-layers-popover]") || e.target.closest("[data-wa-evidence-popover]")) return;
      const zpin = e.target.closest("[data-wa-zone]");
      if (zpin) {
        const r = getRealm(realmId);
        const v = getView(r, viewId);
        const z = (v.zones || [])[Number(zpin.dataset.waZone)];
        if (z && z.record) {
          const cut = z.record.indexOf(":");
          if (cut > 0) openRecord(z.record.slice(0, cut), z.record.slice(cut + 1));
        }
        return;
      }
      const pin = e.target.closest("[data-wa-pin]");
      if (!pin) return;
      const r = getRealm(realmId);
      const v = getView(r, viewId);
      const m = (v.markers || [])[Number(pin.dataset.waPin)];
      if (m && m.target_view) switchTo(m.target_realm || r.id, m.target_view);
      else if (m && m.record && typeof openRecordFromEl === "function") {
        const cut = m.record.indexOf(":");
        if (cut > 0) openRecord(m.record.slice(0, cut), m.record.slice(cut + 1));
      }
    });
    applyTransform();
  }

  function handleEscape() {
    const openMenu = el.querySelector("[data-wa-menu]:not([hidden])");
    if (openMenu) {
      const key = openMenu.dataset.waMenu;
      closeMenus();
      const trigger = el.querySelector(`[data-wa-menu-btn="${key}"]`);
      if (trigger) trigger.focus();
      return true;
    }
    const evPop = el.querySelector("[data-wa-evidence-popover]:not([hidden])");
    if (evPop) {
      closeEvidencePopover();
      const trigger = el.querySelector("[data-wa-ev-btn]");
      if (trigger) trigger.focus();
      return true;
    }
    const layersPop = el.querySelector("[data-wa-layers-popover]:not([hidden])");
    if (layersPop) {
      closeLayersPopover();
      const trigger = el.querySelector("[data-wa-layers-btn]");
      if (trigger) trigger.focus();
      return true;
    }
    const legPop = el.querySelector("[data-wa-legend-popover]:not([hidden])");
    if (legPop) {
      closeLegendPopover();
      const trigger = el.querySelector("[data-wa-legend-btn]");
      if (trigger) trigger.focus();
      return true;
    }
    const insp = el.querySelector("[data-wa-inspector]:not([hidden])");
    if (insp) {
      closeInspector();
      const vp = el.querySelector("[data-wa-viewport]");
      if (vp) vp.focus();
      return true;
    }
    if (el.classList.contains("is-fullscreen")) {
      el.classList.remove("is-fullscreen");
      syncFullscreenBtn();
      applyTransform();
      return true;
    }
    return false;
  }

  el.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (handleEscape()) e.stopPropagation();
      return;
    }
    if (e.key === "Enter" || e.key === " ") {
      const vsel = e.target.closest("[data-vselect]");
      if (vsel) {
        e.preventDefault();
        openVectorSelection(vsel.dataset.vselect);
      }
    }
  });

  const isAtlasVisible = () => el.isConnected && !el.hidden && !el.closest("[hidden]");
  const onDocKeydown = (e) => {
    if (!el.isConnected) {
      document.removeEventListener("keydown", onDocKeydown);
      return;
    }
    if (!isAtlasVisible()) return;
    if (e.key === "Escape") handleEscape();
  };
  const onDocPointerDown = (e) => {
    if (!el.isConnected) {
      document.removeEventListener("pointerdown", onDocPointerDown);
      return;
    }
    if (!isAtlasVisible()) return;
    if (!e.target.closest("[data-wa-layers-btn]") && !e.target.closest("[data-wa-layers-popover]")) closeLayersPopover();
    if (!e.target.closest("[data-wa-ev-btn]") && !e.target.closest("[data-wa-evidence-popover]")) closeEvidencePopover();
    if (!e.target.closest("[data-wa-hud-tl]")) closeMenus();
    if (!e.target.closest(".wa-legend-wrap")) closeLegendPopover();
  };
  document.addEventListener("keydown", onDocKeydown);
  document.addEventListener("pointerdown", onDocPointerDown);

  el.addEventListener("click", (e) => {
    if (moved && e.target.closest("[data-wa-viewport]") && !e.target.closest(".wa-hud") && !e.target.closest("[data-wa-inspector]")) {
      moved = false;
      return;
    }
    moved = false;

    if (e.target.closest("[data-wa-close-inspector]")) { closeInspector(); return; }

    const openTownBtn = e.target.closest("[data-wa-open-town]");
    if (openTownBtn) {
      openTownInVisualizer(openTownBtn.dataset.waOpenTown, openTownBtn.dataset.waTownName);
      return;
    }

    const menuBtn = e.target.closest("[data-wa-menu-btn]");
    if (menuBtn) {
      const key = menuBtn.dataset.waMenuBtn;
      const menu = el.querySelector(`[data-wa-menu="${key}"]`);
      const wasOpen = menu && !menu.hidden;
      closeMenus();
      closeLayersPopover();
      closeEvidencePopover();
      closeLegendPopover();
      if (menu && !wasOpen) {
        menu.hidden = false;
        menuBtn.setAttribute("aria-expanded", "true");
      }
      return;
    }

    const evBtn = e.target.closest("[data-wa-ev-btn]");
    if (evBtn) {
      const pop = el.querySelector("[data-wa-evidence-popover]");
      if (pop) {
        const nextOpen = pop.hidden;
        closeMenus();
        closeLegendPopover();
        closeLayersPopover();
        if (nextOpen) closeInspector();
        pop.hidden = !nextOpen;
        if (nextOpen) pop.focus({ preventScroll: true });
        evBtn.setAttribute("aria-expanded", String(nextOpen));
        evBtn.classList.toggle("is-active", nextOpen);
      }
      return;
    }

    const layersBtn = e.target.closest("[data-wa-layers-btn]");
    if (layersBtn) {
      const pop = el.querySelector("[data-wa-layers-popover]");
      if (pop) {
        const nextOpen = pop.hidden;
        closeMenus();
        closeLegendPopover();
        closeEvidencePopover();
        if (nextOpen) closeInspector();
        pop.hidden = !nextOpen;
        layersBtn.setAttribute("aria-expanded", String(nextOpen));
        layersBtn.classList.toggle("is-active", nextOpen);
      }
      return;
    }

    const legBtn = e.target.closest("[data-wa-legend-btn]");
    if (legBtn) {
      const pop = el.querySelector("[data-wa-legend-popover]");
      if (pop) {
        const nextOpen = pop.hidden;
        closeMenus();
        closeLayersPopover();
        closeEvidencePopover();
        pop.hidden = !nextOpen;
        legBtn.setAttribute("aria-expanded", String(nextOpen));
      }
      return;
    }

    const bmBtn = e.target.closest("button[data-wa-basemap]");
    if (bmBtn) {
      const next = bmBtn.dataset.waBasemap;
      if (next && next !== baseMap) {
        baseMap = next;
        renderActiveView();
      }
      return;
    }

    const fsBtn = e.target.closest("[data-wa-fullscreen]");
    if (fsBtn) {
      const on = el.classList.toggle("is-fullscreen");
      fsBtn.setAttribute("aria-pressed", String(on));
      fsBtn.textContent = on ? "✕" : "⛶";
      applyTransform();
      return;
    }

    const toggle = e.target.closest("[data-wa-toggle]");
    if (toggle) {
      if (toggle.getAttribute("aria-disabled") === "true") return;
      const key = toggle.dataset.waToggle;
      const attr = key === "zones" ? "showZones" : key === "routes" ? "showRoutes" : "showLabels";
      const on = el.dataset[attr] === "false";
      el.dataset[attr] = String(on);
      syncLayerButtonStates();
      return;
    }

    const vlayerBtn = e.target.closest("[data-wa-vlayer]");
    if (vlayerBtn) {
      if (vlayerBtn.getAttribute("aria-disabled") === "true") return;
      const key = vlayerBtn.dataset.waVlayer;
      const dataKey = `vlayer${key.charAt(0).toUpperCase()}${key.slice(1)}`;
      const on = el.dataset[dataKey] === "false";
      el.dataset[dataKey] = String(on);
      syncLayerButtonStates();
      return;
    }

    const tierBtn = e.target.closest("[data-wa-route-tier]");
    if (tierBtn) {
      if (tierBtn.getAttribute("aria-disabled") === "true") return;
      const tier = tierBtn.dataset.waRouteTier;
      const dataKey = `rtier${tier.charAt(0).toUpperCase()}${tier.slice(1)}`;
      const on = el.dataset[dataKey] === "false";
      el.dataset[dataKey] = String(on);
      syncLayerButtonStates();
      return;
    }

    const vsel = e.target.closest("[data-vselect]");
    if (vsel) {
      openVectorSelection(vsel.dataset.vselect);
      return;
    }

    if (e.target.closest("[data-wa-back]")) {
      const prev = viewHistory.pop();
      if (prev) switchTo(prev.realmId, prev.viewId, { fromBack: true });
      return;
    }

    const zbtn = e.target.closest("[data-wa-zoom]");
    if (zbtn) {
      const act = zbtn.dataset.waZoom;
      if (act === "reset") { scale = 1; tx = 0; ty = 0; applyTransform(); return; }
      const next = Math.max(1, Math.min(4, scale * (act === "in" ? 1.25 : 0.8)));
      scale = next;
      applyTransform();
      return;
    }

    const zpin = e.target.closest("[data-wa-zone]");
    if (zpin) {
      openZoneInspector(Number(zpin.dataset.waZone));
      return;
    }

    const pin = e.target.closest("[data-wa-pin]");
    if (pin) {
      openInspector(Number(pin.dataset.waPin));
      return;
    }

    const nav = e.target.closest("[data-wa-realm], [data-wa-view]");
    if (nav) {
      closeMenus();
      switchTo(nav.dataset.waRealm, nav.dataset.waView);
      return;
    }

    const rec = e.target.closest("[data-record]");
    if (rec && typeof openRecordFromEl === "function") {
      openRecordFromEl(rec);
      return;
    }

    if (e.target.closest("[data-wa-viewport]") && !e.target.closest("[data-wa-inspector]") && !e.target.closest("[data-wa-layers-popover]") && !e.target.closest("[data-wa-evidence-popover]") && !e.target.closest(".wa-hud")) {
      closeInspector();
      closeLayersPopover();
      closeMenus();
      closeLegendPopover();
    }
  });

  window.syncGodscarOpenMapFromUrl = function () {
    if (!el.isConnected) return;
    try {
      const params = new URLSearchParams(window.location.search);
      const qr = params.get("wa_realm") || (atlas.default_realm || atlas.realms[0].id);
      const targetR = getRealm(qr);
      const qv = params.get("wa_view") || targetR.default_view;
      const targetV = targetR.views.find((v) => v.id === qv) || targetR.views[0];
      if (targetR.id !== realmId || targetV.id !== viewId) {
        switchTo(targetR.id, targetV.id, { fromBack: true, fromPopstate: true });
      }
    } catch {}
  };
  try {
    const params = new URLSearchParams(window.location.search);
    const qr = params.get("wa_realm"), qv = params.get("wa_view");
    if (qr && atlas.realms.some((r) => r.id === qr)) {
      const targetR = getRealm(qr);
      const targetV = qv ? targetR.views.find((v) => v.id === qv) : null;
      if (targetR.id !== realmId || (targetV && targetV.id !== viewId)) {
        switchTo(targetR.id, targetV ? targetV.id : targetR.default_view, { fromBack: true, initialSync: true });
        return;
      }
    }
  } catch {}
  syncLayerButtonStates();
  bindViewport();
}

let _GODSCAR_WORLD_MAP_CACHE = null;
async function mountGodscarWorldTab(main) {
  if (!main) return;
  if (_GODSCAR_WORLD_MAP_CACHE) {
    main.innerHTML = `<article class="record-page record-page--world-atlas">${renderGodscarOpenMap(_GODSCAR_WORLD_MAP_CACHE, { immersive: true })}</article>`;
    initGodscarOpenMap(main);
    return;
  }
  main.innerHTML = `<article class="record-page record-page--world-atlas" aria-busy="true"><div class="record-page__skeleton">&nbsp;</div></article>`;
  let problem;
  try {
    const res = await fetch('/api/record?kind=world&id=world-history-cradle-of-embers');
    const body = await res.json().catch(() => ({ error: `HTTP ${res.status}: the server sent no JSON` }));
    if (CURRENT_TAB !== 'world' || CURRENT_RECORD) return;
    if (body && body.ok && body.map) {
      _GODSCAR_WORLD_MAP_CACHE = body.map;
      main.innerHTML = `<article class="record-page record-page--world-atlas">${renderGodscarOpenMap(body.map, { immersive: true })}</article>`;
      initGodscarOpenMap(main);
      return;
    }
    problem = (body && body.error) || `HTTP ${res.status}: no world map in the reply`;
  } catch (err) {
    problem = `World map request failed: ${err && err.message ? err.message : err}`;
  }
  if (CURRENT_TAB === 'world' && !CURRENT_RECORD) {
    main.innerHTML = `<article class="record-page"><p role="alert">${escapeHtml(problem)}</p></article>`;
  }
}

function renderRecordMap(map) {
  if (map && map.kind === "world_atlas") return renderGodscarOpenMap(map);
  const E = (v) => escapeHtml(v).replace(/"/g, "&quot;"); // escapeHtml leaves quotes, and some values land in attributes
  const plane = map.nodes.every((n) => n.kind === "district"); // continent: 0-100 coordinates; district: grid cells
  const names = map.nodes.map((n) => rmWrap(plane ? n.label.split(" \u00b7 ")[0] : n.label, plane ? 20 : 10, plane ? 2 : 3)); // continent: full "new · old" name stays in the tooltip
  const subsAll = map.nodes.map((n) => rmSubs(n, plane));
  const BW = plane ? 176 : 100, // district: narrow boxes so the whole 4-column map fits a phone
    BH = plane ? 76 : Math.max(92, 38 + 15 * (Math.max(...names.map((l) => l.length)) - 1) + 15 * Math.max(...subsAll.map((l) => l.length))), // grows when a dungeon has a long verdict + band
    PAD = 24;
  const xs = map.nodes.map((n) => n.x),
    ys = map.nodes.map((n) => n.y);
  const minX = Math.min(...xs),
    minY = Math.min(...ys);
  const ux = plane ? (860 - BW) / Math.max(1, Math.max(...xs) - minX) : 104;
  const uy = plane ? 12 : BH + 26;
  const W = Math.ceil((Math.max(...xs) - minX) * ux + BW + PAD * 2),
    H = Math.ceil((Math.max(...ys) - minY) * uy + BH + PAD * 2);
  const at = Object.fromEntries(
    map.nodes.map((n) => [
      n.id,
      {
        cx: PAD + (n.x - minX) * ux + BW / 2,
        cy: PAD + (n.y - minY) * uy + BH / 2,
      },
    ]),
  );
  let dangerMarks = ""; // drawn after the boxes so nothing hides them
  const edges = map.edges
    .map((e) => {
      const a = at[e.a],
        b = at[e.b];
      if (!a || !b) return "";
      const cls = e.danger
        ? "rm-edge rm-edge--danger"
        : e.state === "open"
          ? "rm-edge"
          : "rm-edge rm-edge--closed";
      // the mark sits on the edge at the point least covered by a box: halfway if that is clear, else the nearest clear spot
      const dx = b.cx - a.cx,
        dy = b.cy - a.cy;
      const covered = (f) =>
        Object.values(at).some(
          (c) => Math.abs(a.cx + dx * f - c.cx) < BW / 2 + 14 && Math.abs(a.cy + dy * f - c.cy) < BH / 2 + 14,
        );
      const f = [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8].find((q) => !covered(q)) ?? 0.5;
      const mx = a.cx + dx * f,
        my = a.cy + dy * f;
      if (e.danger) dangerMarks += `<g class="rm-warn"><circle cx="${mx}" cy="${my}" r="13"/><text x="${mx}" y="${my + 5}" text-anchor="middle">!</text></g>`;
      const mark = e.danger
        ? ""
        : e.label
          ? `<g class="rm-pill"><rect x="${mx - 22}" y="${my - 11}" width="44" height="22" rx="11"/><text x="${mx}" y="${my + 4}" text-anchor="middle">${E(e.label)}</text></g>`
          : "";
      return `<g><title>${E(e.state === "open" ? "open" : "closed")}${e.danger ? " - big level jump" : ""}</title><line class="${cls}" x1="${a.cx}" y1="${a.cy}" x2="${b.cx}" y2="${b.cy}"/>${mark}</g>`;
    })
    .join("");
  const boxes = map.nodes
    .map((n, ni) => {
      const x = at[n.id].cx - BW / 2,
        y = at[n.id].cy - BH / 2;
      const subs = subsAll[ni];
      const lines = names[ni]
        .map(
          (t, i) =>
            `<tspan x="${x + BW / 2}" dy="${i ? 15 : 0}">${E(t)}</tspan>`,
        )
        .join("");
      const link = n.record
        ? ` data-record="${E(n.record)}" role="link" tabindex="0" onclick="openRecordFromEl(this)" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();openRecordFromEl(this)}"`
        : "";
      return (
        `<g class="rm-node rm-node--${E(n.kind)}"${link}><title>${E(n.label)}</title><rect x="${x}" y="${y}" width="${BW}" height="${BH}" rx="10"/>` +
        `<text class="rm-name" x="${x + BW / 2}" y="${y + 20}" text-anchor="middle">${lines}</text>` +
        subs.filter(Boolean).map((t, i, all) => `<text class="rm-sub" x="${x + BW / 2}" y="${y + BH - 9 - (all.length - 1 - i) * 15}" text-anchor="middle">${E(t)}</text>`).join("") + "</g>"
      );
    })
    .join("");
  const kinds = [...new Set(map.nodes.map((n) => n.kind))];
  const legend =
    kinds
      .map(
        (k) =>
          `<li><span class="rm-swatch rm-swatch--${E(k)}"></span>${E(RM_KIND_LABEL[k] || k)}</li>`,
      )
      .join("") +
    // continent edges are routes between districts, district edges are doors
    `<li><span class="rm-line"></span>${plane ? "Route built, walkable now" : "Door open"}</li><li><span class="rm-line rm-line--closed"></span>${plane ? "Route planned, not built yet" : "Door closed"}</li>` +
    (!plane && map.nodes.some((n) => n.role)
      ? "<li class=\"rm-legend-note\"><span>Story dungeon: a chapter climax. Optional instance: side group content. Open activity: repeatable, no instance. Level reads now \u2192 proposed.</span></li>"
      : "") +
    (plane ? "<li>P0 build first · P1 next · P2 later</li>" : "") +
    (map.edges.some((e) => e.danger)
      ? '<li><span class="rm-line rm-line--danger"></span><b>!</b> Open door to a much higher level</li>'
      : "");
  return (map.painted ? renderPaintedMap(map.painted) : "") + `<figure class="record-map${plane ? " record-map--plane" : ""}" aria-label="Map"><div class="record-map__scroll"><svg viewBox="0 0 ${W} ${H}" style="${plane ? `min-width:${W}px` : `max-width:${Math.round(W * 1.3)}px;margin:0 auto`}" role="group" aria-label="Map of ${E(map.nodes.length)} places">${edges}${boxes}${dangerMarks}</svg></div>${plane ? '<p class="record-map__hint">Swipe sideways to see the whole map</p>' : ""}<ul class="record-map__legend">${legend}</ul></figure>`;
}

// F-239: the district's step 4 roles in plain words. Proposed data, so the heading says so.
function renderGameplay(g) {
  const rows = [["New players", g.new_player], ["Veterans return for", g.veteran_return], ["Party content", g.party_content], ["Why races meet here", g.cross_race_reason]];
  return `<section class="record-gameplay"><h2>Gameplay (${escapeHtml(g.status || 'proposed')})</h2><dl>${rows.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd>`).join('')}</dl></section>`;
}

function renderNodeSpawns(spawns) {
  if (!Array.isArray(spawns) || !spawns.length) return '';
  const items = spawns.map(s => {
    const drops = (s.item_drops || []).map(d => `${d.item_name} (${d.drop_chance_percent}%)`).join(', ') || '—';
    const c = s.monster_card_drop;
    const card = c ? `${c.card_name} (${c.drop_chance_percent}% · ${c.equipment_slot}${c.modifier_summary ? ': ' + c.modifier_summary : ''})` : '—';
    const meta = `Lv ${s.level} · ${s.element} · ${s.size} · ${s.family} · ${s.spawn_count} spawns (${s.respawn_seconds}s)`;
    return `<dt>${escapeHtml(s.monster_name)}</dt><dd><div><strong>${escapeHtml(meta)}</strong></div><div>Drops: ${escapeHtml(drops)}</div><div>Card: ${escapeHtml(card)}</div></dd>`;
  }).join('');
  return `<section class="record-gameplay" id="recordSpawns"><h2>Monsters &amp; Drops (${spawns.length})</h2><dl>${items}</dl></section>`;
}

function renderDistrictGeography(geo) {
  if (!geo) return '';
  const rows = [];
  if (geo.climate) rows.push(["Climate", `${geo.climate.temperature || ''} / ${geo.climate.moisture || ''}${geo.terrainGroup ? ' · ' + geo.terrainGroup : ''}`]);
  if (geo.biome) rows.push(["Biome", geo.biome]);
  if (Array.isArray(geo.weather) && geo.weather.length) {
    rows.push(["Weather", geo.weather.map(w => `${w.name} (${w.when}): ${w.feel}`).join(' | ')]);
  }
  if (geo.water) rows.push(["Water", geo.water]);
  if (geo.farLandmark) rows.push(["Far Landmark", geo.farLandmark]);
  if (Array.isArray(geo.discoveryHooks) && geo.discoveryHooks.length) {
    rows.push(["Discovery Hooks", geo.discoveryHooks.join(' · ')]);
  }
  if (!rows.length) return '';
  return `<section class="record-gameplay" id="recordGeography"><h2>Geography &amp; Weather</h2><dl>${rows.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(String(v))}</dd>`).join('')}</dl></section>`;
}

function renderContinentClimateTravel(ct) {
  if (!ct) return '';
  const rows = [];
  const cl = ct.climate || {};
  if (cl.macro_biome) rows.push(["Macro Biome", cl.macro_biome]);
  if (Array.isArray(cl.weather_phenomena) && cl.weather_phenomena.length) rows.push(["Weather", cl.weather_phenomena.join(' · ')]);
  if (cl.skybox_palette) rows.push(["Sky & Atmosphere", cl.skybox_palette]);
  if (Array.isArray(ct.travel) && ct.travel.length) {
    rows.push(["Travel Routes", ct.travel.map(t => typeof t === 'string' ? t : `${t.hub_name || t.target_continent_id || ''} → ${t.target_continent_id || ''} (${(t.travel_mode || t.travel_method || 'route').replace(/_/g, ' ')}): ${t.unlock_rationale || t.route_summary || ''}`).join(' | ')]);
  }
  if (!rows.length) return '';
  return `<section class="record-gameplay" id="recordClimateTravel"><h2>Climate &amp; Travel</h2><dl>${rows.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(String(v))}</dd>`).join('')}</dl></section>`;
}

function renderFeatureProvenance(f) {
  const rows = [
    ["Status", f.status + (f.inActiveRelease ? " (active release)" : "")],
    ["Release", f.releaseVersion || "—"],
    ["From idea", f.fromIdea || "—"],
    ["Claimed by", f.claimedBy || "—"],
    ["Shipped at", f.shippedAt || "—"],
    ["Shipped SHA", f.shippedSha || "—"],
    ["Promoted at", f.promotedAt || "—"],
  ].filter(([, v]) => v && v !== "—");
  return `<section class="record-gameplay" id="featureProvenance"><h2>Feature Provenance</h2><dl>${rows.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(String(v))}</dd>`).join('')}</dl></section>`;
}

function renderAssetProvenance(a) {
  const keys = (a.manifestEntries || []).map(e => `${e.manifest}:${e.key}`).join(", ") || "none";
  const budgetStr = a.budget
    ? [
        a.budget.maxTriangles != null ? `maxTris ${a.budget.maxTriangles}` : "",
        a.budget.maxTextureSize != null ? `maxTex ${a.budget.maxTextureSize}px` : "",
        a.budget.maxBytes != null ? `maxBytes ${Math.round(a.budget.maxBytes / 1024)} KB (${a.bytesOk === false ? "OVER" : "OK"})` : "",
      ].filter(Boolean).join(" · ")
    : "no kind budget";
  const rows = [
    ["Path", a.path],
    ["Res path", a.resPath],
    ["Size", `${Math.max(1, Math.round((a.bytes || 0) / 1024))} KB (${a.bytes || 0} bytes)`],
    ["Provenance", a.provenanceStatus],
    ["Kind / Tier", [a.kind || "—", a.tier || "—"].join(" · ")],
    ["Source / License", [a.source || "—", a.license || "—"].join(" · ")],
    ["Manifest keys", keys],
    ["Budget", budgetStr],
    ["Godot .import", a.hasImport ? "present" : "missing"],
  ];
  return `<section class="record-gameplay" id="assetProvenance"><h2>3D Asset Provenance</h2><dl>${rows.map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(String(v))}</dd>`).join('')}</dl></section>`;
}

async function renderRecordPage(main) {
  const key = CURRENT_RECORD;
  if (main.dataset.record === key) return;   // typing in the box re-renders; do not refetch the same page
  main.dataset.record = key;
  const cut = key.indexOf(':');
  const kind = cut < 0 ? key : key.slice(0, cut), id = cut < 0 ? '' : key.slice(cut + 1);
  document.getElementById('topbarTitle').textContent = 'Record';
  main.innerHTML = `<article id="recordPage" class="record-page" aria-busy="true"><div class="record-page__skeleton">&nbsp;</div></article>`;
  let res, body;
  try {
    res = await fetch(`/api/record?kind=${encodeURIComponent(kind)}&id=${encodeURIComponent(id)}`);
    body = await res.json();
  } catch (err) { body = { ok: false, error: 'Search is unavailable' }; }
  if (CURRENT_RECORD !== key) return;         // the user moved on while this was loading
  if (!body.ok) {
    main.innerHTML = `<article id="recordPage" class="record-page"><p role="alert">${escapeHtml(res && res.status === 404 ? `No such record: ${key}` : body.error)}</p></article>`;
    document.getElementById('globalSearch').focus();
    return;
  }
  const r = body.record;
  const groups = body.relations.map(g => `
    <section data-relation="${escapeHtml(g.label)}">
      <h2>${escapeHtml(g.label)} <span class="nav-section-count">${g.items.length}</span></h2>
      <ul>${g.items.map(it => `<li><button type="button" class="rms-link" data-record="${escapeHtml(it.kind + ':' + it.id)}" onclick="openRecordFromEl(this)"><span class="joy-badge joy-badge--neutral joy-badge--sm">${escapeHtml(it.kind.replace(/_/g, ' '))}</span> ${escapeHtml(it.title)}</button></li>`).join('')}</ul>
    </section>`).join('');
  main.innerHTML = `
    <article id="recordPage" class="record-page">
      <div class="page-hero__eyebrow">${escapeHtml(r.kind.replace(/_/g, ' '))}${r.concept === 'legacy' ? ' · <span class="joy-badge joy-badge--neutral joy-badge--sm">Old concept</span>' : ''}${['continent', 'district', 'node'].includes(r.kind) ? ' · <button type="button" class="wa-pill-btn" onclick="switchTab(\'world\')">← Back to World Map</button>' : ''} · ${renderEvidencePill(body.evidence, { tag: 'a', attrs: `href="#recordEvidence" data-ev-jump aria-label="Jump to hard evidence: ${EV_META[evStatus(body.evidence)][1]}, sha ${escapeHtml(evShort(body.evidence && body.evidence.sha256))}" ` + 'onclick="event.preventDefault();document.getElementById(\'recordEvidence\').scrollIntoView({behavior:matchMedia(\'(prefers-reduced-motion: reduce)\').matches?\'auto\':\'smooth\',block:\'start\'});document.getElementById(\'recordEvidence\').focus({preventScroll:true})"', jump: true })}</div>
      <h1>${escapeHtml(r.title)}</h1>
      ${r.summary ? `<p class="record-page__summary">${escapeHtml(r.summary)}</p>` : ''}
      ${body.heroPortrait ? renderHeroPortrait(body.heroPortrait) : ''}
      ${body.map ? renderRecordMap(body.map) : ''}
      ${body.spawns ? renderNodeSpawns(body.spawns) : ''}
      ${body.geography ? renderDistrictGeography(body.geography) : ''}
      ${body.climateTravel ? renderContinentClimateTravel(body.climateTravel) : ''}
      ${body.gameplay ? renderGameplay(body.gameplay) : ''}
      ${body.feature ? renderFeatureProvenance(body.feature) : ''}
      ${body.assetProvenance ? renderAssetProvenance(body.assetProvenance) : ''}
      <p class="record-page__tags">${body.tags.map(t => `<span class="joy-badge joy-badge--neutral joy-badge--sm">${escapeHtml(t)}</span>`).join(' ')}</p>
      ${r.viewUrl ? `<p><a id="recordOpenLink" class="joy-button joy-button--outline joy-button--sm" href="${escapeHtml(r.viewUrl)}">Open in ${escapeHtml(recordEntryLabel(r.viewUrl))}</a></p>` : ''}
      ${groups || '<p class="record-page__empty">Nothing is linked to this yet</p>'}
      <section id="recordEvidence" class="record-gameplay ev-section" tabindex="-1" aria-labelledby="recordEvidenceTitle"><h2 id="recordEvidenceTitle">Hard Evidence</h2>${renderEvidenceBody(body.evidence, null)}</section>
    </article>`;
  document.getElementById('topbarTitle').textContent = r.title;
  initGodscarOpenMap(main);
  main.querySelectorAll('.record-map__scroll').forEach(el => { el.scrollLeft = (el.scrollWidth - el.clientWidth) / 2; });   // phone: open on the middle, where the start town is
}

function initRecordSearch() {
  const input = document.getElementById('globalSearch');
  const pop = document.getElementById('searchPopover');
  input.addEventListener('input', () => runRecordSearch(input.value));
  input.addEventListener('focus', () => { if (input.value.trim().length >= 2) runRecordSearch(input.value); });
  document.getElementById('searchIncludeArchive').addEventListener('change', () => runRecordSearch(input.value));
  pop.addEventListener('click', e => { const row = e.target.closest('[data-record]'); if (row) openRecordFromEl(row); });
  document.addEventListener('pointerdown', e => {
    if (!pop.hidden && !pop.contains(e.target) && !e.target.closest('.sidebar-search')) closeSearchPopover();
  });
  window.addEventListener('resize', () => { if (!pop.hidden) placeSearchPopover(); });
  document.getElementById('searchIncludeArchive').addEventListener('keydown', e => {
    if (e.key === 'Escape' || (e.key === 'Tab' && e.shiftKey)) { e.preventDefault(); input.focus(); if (e.key === 'Escape') closeSearchPopover(); }
  });
  input.addEventListener('keydown', e => {
    const rows = [...pop.querySelectorAll('[data-record]')];
    const at = rows.findIndex(row => row.getAttribute('aria-selected') === 'true');
    if (e.key === 'Escape') { closeSearchPopover(); return; }
    if (e.key === 'Tab' && !e.shiftKey && !pop.hidden) { e.preventDefault(); document.getElementById('searchIncludeArchive').focus(); return; }
    if (pop.hidden || !rows.length) return;
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const next = (at + (e.key === 'ArrowDown' ? 1 : rows.length - 1)) % rows.length;
      rows.forEach((row, i) => row.setAttribute('aria-selected', String(i === next)));
      rows[next].scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter') {
      e.preventDefault();
      openRecordFromEl(rows[Math.max(0, at)]);
    }
  });
}
