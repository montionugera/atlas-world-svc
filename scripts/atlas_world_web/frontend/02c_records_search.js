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

function renderHearthbloomVectorSvg(vm, bgImage) {
  const E = (s) => escapeHtml(s).replace(/"/g, "&quot;");
  const f = vm.frame_km || { width_km: 12, height_km: 10, walk_speed_mps: 3 };
  const W = 1200, H = Math.round((f.height_km / f.width_km) * W);
  const sx = (km) => +((Number(km) / f.width_km) * W).toFixed(1);
  const sy = (km) => +((Number(km) / f.height_km) * H).toFixed(1);
  const ptsStr = (pts) => (pts || []).map((p) => `${sx(p[0])},${sy(p[1])}`).join(" ");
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
    ? `<image data-vlayer="underlay" href="/${E(underlayHref)}" x="0" y="0" width="${W}" height="${H}" preserveAspectRatio="xMidYMid meet" opacity="0.74" style="pointer-events:none"/>`
    : `<g data-vlayer="underlay"></g>`;

  const landPath = vm.landmass_km ? smoothCurve(vm.landmass_km, true) : "";
  const islandPaths = (vm.islands_km || []).map((isl) => smoothCurve(isl, true));

  let grid = "";
  for (let x = 1; x < f.width_km; x++) {
    grid += `<line x1="${sx(x)}" y1="0" x2="${sx(x)}" y2="${H}" stroke="rgba(68,52,32,0.08)" stroke-width="1" vector-effect="non-scaling-stroke"/>`;
  }
  for (let y = 1; y < f.height_km; y++) {
    grid += `<line x1="0" y1="${sy(y)}" x2="${W}" y2="${sy(y)}" stroke="rgba(68,52,32,0.08)" stroke-width="1" vector-effect="non-scaling-stroke"/>`;
  }

  const elevContours = (vm.elevation_contours || []).filter((c) => c.band >= 1).map((c) =>
    `<path d="${smoothCurve(c.polygon_km, true)}" fill="${E(c.color || "#c9d49d")}" fill-opacity="0.22" stroke="#6f5838" stroke-opacity="0.30" stroke-width="1.2" vector-effect="non-scaling-stroke"><title>${E(c.label || "")}</title></path>`
  ).join("");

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
    return `<g data-vhzone="${idx}" data-vselect="hzone:${idx}" style="cursor:pointer"><title>${code}: ${E(hz.label)} · Lv ${(hz.level_range || [1, 15]).join("–")}</title>
      <ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="rgba(217,119,6,0.13)" stroke="#b45309" stroke-opacity="0.5" stroke-width="1.2" vector-effect="non-scaling-stroke"/>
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
    `<g data-vdistrict="${E(d.id)}" data-vselect="district:${idx}" style="cursor:pointer"><path d="${smoothCurve(d.polygon_km, true)}" fill="none" stroke="#6d5235" stroke-opacity="0.22" stroke-width="1" stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/></g>`
  ).join("");

  const distLabels = (vm.districts || []).map((d, idx) => {
    const cx = sx(d.center_km[0]), cy = sy(d.center_km[1]);
    const [ox, oy] = distOffsets[d.id] || [0, -44];
    const lx = Math.max(108, Math.min(W - 108, cx + ox));
    const ly = Math.max(92, Math.min(H - 110, cy + oy));
    const shortName = d.name.replace(/\s+Sanctuary$/i, "").toUpperCase();
    return `<g data-vselect="district:${idx}" style="cursor:pointer"><text x="${lx}" y="${ly}" text-anchor="middle" fill="#3f2812" font-family="Georgia,serif" font-size="11.5" font-weight="700" letter-spacing="1.2" paint-order="stroke" stroke="#fbf3df" stroke-width="5.2">${E(shortName)}</text></g>`;
  }).join("");

  const transports = (vm.transports || []).map((t, idx) => {
    const dPath = smoothCurve(t.waypoints_km, false);
    return `<g data-vtransport="${E(t.id)}" data-vselect="transport:${idx}" style="cursor:pointer"><title>${E(t.mode)}: ${Number(t.length_km)} km — ${E(t.note)}</title>
      <path d="${dPath}" fill="none" stroke="#fdf6e3" stroke-width="4.6" vector-effect="non-scaling-stroke" stroke-opacity="0.72" stroke-linecap="round"/>
      <path d="${dPath}" fill="none" stroke="#9f1239" stroke-width="2.4" vector-effect="non-scaling-stroke" stroke-dasharray="10 7" stroke-opacity="0.92" stroke-linecap="round"/>
    </g>`;
  }).join("");

  const bridgesSvg = (vm.routes || []).flatMap((r) => (r.bridge_crossings || []).map((br) => {
    const bx = sx(br.x_km), by = sy(br.y_km);
    return `<g data-vbridge="${E(br.id)}"><title>${E(br.label)} (${br.x_km}km, ${br.y_km}km)</title>
      <rect x="${bx - 7}" y="${by - 5}" width="14" height="10" rx="2" fill="#e7dcc3" stroke="#5b3d1e" stroke-width="1.8" vector-effect="non-scaling-stroke"/>
      <line x1="${bx - 5}" y1="${by}" x2="${bx + 5}" y2="${by}" stroke="#8b5e2b" stroke-width="1.4" vector-effect="non-scaling-stroke"/>
    </g>`;
  })).join("");

  const entrancesSvg = (vm.nodes || []).flatMap((n) => (n.entrances || []).map((ent) => {
    const ex = sx(ent.x_km), ey = sy(ent.y_km);
    return `<g data-ventrance="${E(ent.id)}"><title>${E(ent.label)} (${ent.x_km}km, ${ent.y_km}km)</title>
      <circle cx="${ex}" cy="${ey}" r="4.2" fill="#fffbeb" stroke="#9a3412" stroke-width="2" vector-effect="non-scaling-stroke"/>
    </g>`;
  })).join("");

  const prioColor = { built: "#c2620a", P0: "#b45309", P1: "#6b563c", P2: "#7d6b52" };
  const routes = (vm.routes || []).map((r, idx) => {
    const dPath = smoothCurve(r.waypoints_km, false);
    const col = r.is_pilot ? "#d97706" : (prioColor[r.priority] || "#6b563c");
    const isMain = r.is_pilot || r.priority === "built" || r.priority === "P0";
    return `<g data-vroute="${E(r.id)}" data-vselect="route:${idx}" style="cursor:pointer"><title>${E(r.gateway || r.id)} · ${Number(r.length_km)} km · ${Number(r.walk_minutes)} min walk (${E(r.priority)})</title>
      <path d="${dPath}" fill="none" stroke="transparent" stroke-width="14" vector-effect="non-scaling-stroke"/>
      ${isMain ? `<path d="${dPath}" fill="none" stroke="#fcf5e3" stroke-width="${r.is_pilot ? 7.2 : 6.2}" vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-opacity="0.95"/>` : ""}
      <path d="${dPath}" fill="none" stroke="${col}" stroke-width="${r.is_pilot ? 3.8 : isMain ? 3.2 : 1.7}" vector-effect="non-scaling-stroke" stroke-dasharray="${isMain ? "" : "5 4"}" stroke-linecap="round"/>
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
  const minorNodes = (vm.nodes || []).map((n, idx) => {
    if (n.kind === "town") return "";
    const nx = sx(n.x_km), ny = sy(n.y_km);
    if (n.kind === "dungeon") {
      dngSeq += 1;
      const dCode = `D${dngSeq}`;
      return `<g data-vnode="${E(n.id)}" data-vselect="node:${idx}" style="cursor:pointer"><title>${dCode}: ${E(n.name)} (Dungeon · Lv ${(n.level_range || [1, 15]).join("–")})</title>
        <polygon points="${nx},${ny - 10} ${nx + 10},${ny} ${nx},${ny + 10} ${nx - 10},${ny}" fill="#7e22ce" stroke="#faf5ff" stroke-width="2"/>
        <text x="${nx}" y="${ny + 3.2}" text-anchor="middle" fill="#ffffff" font-size="8.5" font-weight="700">${dCode}</text>
      </g>`;
    }
    return `<g data-vnode="${E(n.id)}" data-vselect="node:${idx}" style="cursor:pointer"><title>${E(n.name)} (Hunting · Lv ${(n.level_range || [1, 15]).join("–")} · ${n.spawns_count || 0} spawns)</title>
      <circle cx="${nx}" cy="${ny}" r="4.2" fill="#d97706" stroke="#fffbeb" stroke-width="1.5"/>
    </g>`;
  }).join("");

  const townNodes = (vm.nodes || []).map((n, idx) => {
    if (n.kind !== "town") return "";
    const nx = sx(n.x_km), ny = sy(n.y_km);
    const [tox, toy] = townOffsets[n.id] || [0, -24];
    const lx = nx + tox, ly = ny + toy;
    const pillW = Math.max(76, n.name.length * 7.8 + 18);
    return `<g data-vnode="${E(n.id)}" data-vselect="node:${idx}" style="cursor:pointer"><title>${E(n.name)} (Town · Lv ${(n.level_range || [1, 15]).join("–")} · ${n.x_km}km, ${n.y_km}km)</title>
      <circle cx="${nx}" cy="${ny}" r="${n.is_starter_town ? 14 : 11.5}" fill="rgba(253,246,227,0.85)"/>
      <circle cx="${nx}" cy="${ny}" r="${n.is_starter_town ? 10 : 8.2}" fill="#f5c451" stroke="#3f230b" stroke-width="2.4"/>
      <polygon points="${nx},${ny - 5} ${nx + 4.6},${ny + 3.5} ${nx - 4.6},${ny + 3.5}" fill="#7c2d12"/>
      <rect x="${lx - pillW / 2}" y="${ly - 13.5}" width="${pillW}" height="20" rx="5" fill="rgba(253,246,227,0.96)" stroke="#8b6b3e" stroke-width="1.2"/>
      <text x="${lx}" y="${ly}" text-anchor="middle" fill="#1f1004" font-family="Georgia,serif" font-size="12.5" font-weight="700">${E(n.name)}</text>
    </g>`;
  }).join("");
  const nodes = minorNodes + townNodes;

  const bar2km = sx(2.0);
  return `<svg class="wa-vector-svg" data-wa-vector-svg="1" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" style="width:100%;height:100%;display:block;background:#4c8ca0;border-radius:10px;" aria-label="${E(vm.title || "True-Metric Vector Map")}">
    <defs>
      <radialGradient id="hbSeaGrad" cx="50%" cy="85%" r="70%">
        <stop offset="0%" stop-color="#69acc0"/>
        <stop offset="100%" stop-color="#3a748a"/>
      </radialGradient>
      <filter id="hbLandShadow" x="-5%" y="-5%" width="110%" height="110%">
        <feDropShadow dx="0" dy="5" stdDeviation="6" flood-color="#193b49" flood-opacity="0.45"/>
      </filter>
      <clipPath id="hbFrameClip"><rect x="0" y="0" width="${W}" height="${H}"/></clipPath>
      ${landPath ? `<clipPath id="hbLandClip"><path d="${landPath}"/></clipPath>` : ""}
    </defs>
    <rect width="${W}" height="${H}" fill="url(#hbSeaGrad)"/>
    <g clip-path="url(#hbFrameClip)">
    ${landPath ? `<path d="${landPath}" fill="none" stroke="#9ad4e3" stroke-width="18" stroke-opacity="0.28"/><path d="${landPath}" fill="none" stroke="#c3e7ef" stroke-width="8" stroke-opacity="0.45"/><path d="${landPath}" fill="#d8dfb3" stroke="#6f5b3e" stroke-width="2.2" filter="url(#hbLandShadow)"/>` : ""}
    ${islandPaths.map((ip) => `<path d="${ip}" fill="none" stroke="#b9e2ec" stroke-width="7" stroke-opacity="0.4"/><path d="${ip}" fill="#d2d8aa" stroke="#6f5b3e" stroke-width="1.6"/>`).join("")}
    </g>
    ${underlay}
    <g data-vlayer="elevation">${elevContours}${grid}</g>
    <g data-vlayer="hydrology">${hydro}</g>
    <g data-vlayer="districts">${huntZonesSvg}${distPolys}</g>
    <g data-vlayer="transports">${transports}</g>
    <g data-vlayer="routes">${routes}</g>
    <g data-vlayer="nodes">${distLabels}${nodes}</g>
    <g data-vlayer="cartouche" transform="translate(20,18)">
      <rect x="0" y="0" width="352" height="58" rx="8" fill="rgba(250,242,222,0.95)" stroke="#8b6b3e" stroke-width="1.6"/>
      <text x="16" y="25" fill="#2c1708" font-family="Georgia,serif" font-size="16.5" font-weight="700" letter-spacing="0.6">${E((vm.title || "HEARTHBLOOM BASIN").split("—")[0].trim().toUpperCase())}</text>
      <text x="16" y="45" fill="#5e4224" font-size="12" font-weight="600">True-Metric Vector Atlas · ${f.width_km}×${f.height_km} km · 1u = 1m</text>
    </g>
    <g data-vlayer="compass" transform="translate(${W - 62},62)">
      <circle cx="0" cy="0" r="34" fill="rgba(250,242,222,0.94)" stroke="#8b6b3e" stroke-width="1.6"/>
      <polygon points="0,-24 6,-4 0,-9 -6,-4" fill="#8c2d19"/>
      <polygon points="0,24 6,4 0,9 -6,4" fill="#6b4e2e"/>
      <polygon points="24,0 4,6 9,0 4,-6" fill="#6b4e2e"/>
      <polygon points="-24,0 -4,6 -9,0 -4,-6" fill="#6b4e2e"/>
      <text x="0" y="-38" text-anchor="middle" fill="#2c1708" font-family="Georgia,serif" font-size="13" font-weight="700" paint-order="stroke" stroke="#faf2de" stroke-width="3.5">N</text>
      <text x="41" y="4" text-anchor="middle" fill="#5e4224" font-family="Georgia,serif" font-size="11" font-weight="700" paint-order="stroke" stroke="#faf2de" stroke-width="3">E</text>
      <text x="-41" y="4" text-anchor="middle" fill="#5e4224" font-family="Georgia,serif" font-size="11" font-weight="700" paint-order="stroke" stroke="#faf2de" stroke-width="3">W</text>
      <text x="0" y="46" text-anchor="middle" fill="#5e4224" font-family="Georgia,serif" font-size="11" font-weight="700" paint-order="stroke" stroke="#faf2de" stroke-width="3">S</text>
    </g>
    <g data-vlayer="scalebar" transform="translate(24,${H - 60})">
      <rect x="-10" y="-18" width="${bar2km + 38}" height="46" rx="7" fill="rgba(250,242,222,0.95)" stroke="#8b6b3e" stroke-width="1.5"/>
      <line x1="8" y1="12" x2="${8 + bar2km}" y2="12" stroke="#2c1708" stroke-width="3.5"/>
      <line x1="8" y1="4" x2="8" y2="18" stroke="#2c1708" stroke-width="2.2"/>
      <line x1="${8 + bar2km / 2}" y1="6" x2="${8 + bar2km / 2}" y2="16" stroke="#2c1708" stroke-width="1.8"/>
      <line x1="${8 + bar2km}" y1="4" x2="${8 + bar2km}" y2="18" stroke="#2c1708" stroke-width="2.2"/>
      <text x="8" y="-1" fill="#2c1708" font-size="12.5" font-weight="700">0</text>
      <text x="${8 + bar2km / 2}" y="-1" text-anchor="middle" fill="#2c1708" font-size="12.5" font-weight="600">1 km</text>
      <text x="${8 + bar2km}" y="-1" text-anchor="end" fill="#8c2d19" font-size="12.5" font-weight="700">2 km</text>
    </g>
    <g data-vlayer="legend" transform="translate(${W - 434},${H - 94})">
      <rect x="0" y="0" width="414" height="76" rx="8" fill="rgba(250,242,222,0.95)" stroke="#8b6b3e" stroke-width="1.5"/>
      <circle cx="22" cy="24" r="7" fill="#f5c451" stroke="#3f230b" stroke-width="1.8"/>
      <text x="36" y="28" fill="#2c1708" font-size="12.5" font-weight="700">Town</text>
      <polygon points="102,16 110,24 102,32 94,24" fill="#7e22ce" stroke="#faf5ff" stroke-width="1.5"/>
      <text x="118" y="28" fill="#2c1708" font-size="12.5" font-weight="700">Dungeon (D#)</text>
      <circle cx="224" cy="24" r="7.5" fill="#d97706" stroke="#fffbeb" stroke-width="1.4"/>
      <text x="239" y="28" fill="#2c1708" font-size="12.5" font-weight="700">Hunt (H#)</text>
      <line x1="322" y1="24" x2="348" y2="24" stroke="#2e839e" stroke-width="3.6" stroke-linecap="round"/>
      <text x="356" y="28" fill="#2c1708" font-size="12.5" font-weight="700">River</text>
      <line x1="16" y1="54" x2="46" y2="54" stroke="#c2620a" stroke-width="3.2" stroke-linecap="round"/>
      <text x="54" y="58" fill="#2c1708" font-size="12.5" font-weight="600">Main Road</text>
      <line x1="142" y1="54" x2="172" y2="54" stroke="#6b563c" stroke-width="2" stroke-dasharray="5 4" stroke-linecap="round"/>
      <text x="180" y="58" fill="#2c1708" font-size="12.5" font-weight="600">Frontier Trail</text>
      <line x1="282" y1="54" x2="314" y2="54" stroke="#9f1239" stroke-width="2.5" stroke-dasharray="8 5" stroke-linecap="round"/>
      <text x="322" y="58" fill="#2c1708" font-size="12.5" font-weight="600">Transport</text>
    </g>
  </svg>`;
}

function renderGodscarOpenMapView(v, realmId, canGoBack, vectorMode) {
  const E = (s) => escapeHtml(s).replace(/"/g, "&quot;");
  const rw = Number(v.width) || 1672, rh = Number(v.height) || 941;
  const routes = (v.routes || []).map((poly) => {
    const pts = (poly || []).filter((p) => Array.isArray(p) && p.length >= 2).map(([x, y]) => `${((x / 100) * rw).toFixed(1)},${((y / 100) * rh).toFixed(1)}`).join(" ");
    return pts ? `<polyline class="wa-route wa-route--halo" vector-effect="non-scaling-stroke" points="${pts}"/><polyline class="wa-route wa-route--line" vector-effect="non-scaling-stroke" points="${pts}"/>` : "";
  }).join("");
  const zonesSvg = (v.zones || []).map((z) => {
    const cx = ((z.x / 100) * rw).toFixed(1), cy = ((z.y / 100) * rh).toFixed(1);
    const rx = ((z.rx / 100) * rw).toFixed(1), ry = ((z.ry / 100) * rh).toFixed(1);
    const kind = z.kind === "elite" ? "elite" : "hunter";
    return `<ellipse class="wa-zone wa-zone--${kind}" vector-effect="non-scaling-stroke" cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}"><title>${E(z.label)} · ${E(z.sub || "")}</title></ellipse>`;
  }).join("");
  const zonePins = (v.zones || []).map((z, idx) => {
    const kind = z.kind === "elite" ? "elite" : "hunter";
    const meta = WA_KIND_META[kind];
    return `<button type="button" class="wa-pin wa-pin--${kind} wa-pin--zone" style="left:${Number(z.x)}%;top:${Number(z.y)}%" data-wa-zone="${idx}" aria-label="${E(z.label)} — ${E(z.sub || meta.label)}"><span class="wa-dot"></span><span class="wa-pill"><b>${meta.tag}</b> ${E(z.label)}</span></button>`;
  }).join("");
  const markerPins = (v.markers || []).map((m, idx) => {
    const kind = WA_KIND_META[m.kind] ? m.kind : "town";
    const meta = WA_KIND_META[kind];
    const shortName = String(m.label || "").replace(/^(Regional MVP:|Field MVP:|MVP:|RAID BOSS:|RAID:)\s*/i, "").split(" -> ")[0].split(" <- ")[0];
    return `<button type="button" class="wa-pin wa-pin--${kind}" style="left:${Number(m.x)}%;top:${Number(m.y)}%" data-wa-pin="${idx}" aria-label="${E(m.label)} — ${E(m.sub || meta.label)}"><span class="wa-dot"></span><span class="wa-pill"><b>${meta.tag}</b> ${E(shortName)}</span></button>`;
  }).join("");
  const histBackBtn = canGoBack ? `<button type="button" class="wa-pill-btn" data-wa-back>← Back</button>` : "";
  const isRootOverview = realmId === "surface" && !!v.is_overview;
  const overviewBtn = !isRootOverview
    ? `<button type="button" class="wa-pill-btn wa-pill-btn--accent" data-wa-realm="surface" data-wa-view="${E(v.parent_view || "world")}">World Overview</button>`
    : "";
  const vecToggleBtn = v.vector_map
    ? `<button type="button" class="wa-pill-btn${vectorMode ? " wa-pill-btn--accent" : ""}" data-wa-vector-toggle aria-pressed="${Boolean(vectorMode)}">${vectorMode ? "🎨 Painted Art" : "📐 Vector Map (km)"}</button>`
    : "";
  const recBtn = v.continent_record ? `<button type="button" class="wa-pill-btn" data-record="${E(v.continent_record)}">Open Game DB Record →</button>` : "";
  const stageContent = (vectorMode && v.vector_map)
    ? renderHearthbloomVectorSvg(v.vector_map, v.image)
    : `<img class="wa-stage__img" src="/${E(v.image)}" alt="${E(v.label)}" width="${rw}" height="${rh}" draggable="false">
        <svg class="wa-overlay-svg" viewBox="0 0 ${rw} ${rh}" preserveAspectRatio="xMidYMid meet" aria-hidden="true">${routes}${zonesSvg}</svg>
        <div class="wa-pins">${zonePins}${markerPins}</div>`;
  const vLayerBar = (vectorMode && v.vector_map)
    ? `<div class="wa-filters" data-wa-vlayer-bar role="group" aria-label="Vector map layers" style="padding:6px 0 8px;display:flex;flex-wrap:wrap;gap:6px;">
        <button type="button" class="wa-filter-btn is-active" data-wa-vlayer="elevation" aria-pressed="true">Elevation</button>
        <button type="button" class="wa-filter-btn is-active" data-wa-vlayer="hydrology" aria-pressed="true">Rivers</button>
        <button type="button" class="wa-filter-btn is-active" data-wa-vlayer="districts" aria-pressed="true">Districts (11)</button>
        <button type="button" class="wa-filter-btn is-active" data-wa-vlayer="routes" aria-pressed="true">Roads (18)</button>
        <button type="button" class="wa-filter-btn is-active" data-wa-vlayer="transports" aria-pressed="true">Transports (3)</button>
        <button type="button" class="wa-filter-btn is-active" data-wa-vlayer="nodes" aria-pressed="true">Nodes (43)</button>
        <button type="button" class="wa-filter-btn is-active" data-wa-vlayer="underlay" aria-pressed="true">Painted Underlay</button>
      </div>`
    : "";
  return `
    <div class="wa-meta-bar">
      <div class="wa-meta-text"><strong>${E(v.label)}${vectorMode && v.vector_map ? " · True-Metric Vector (km)" : ""}</strong>${v.subtitle ? `<span>${E(v.subtitle)}</span>` : ""}</div>
      <div class="wa-meta-actions">${histBackBtn}${overviewBtn}${vecToggleBtn}${recBtn}</div>
    </div>
    ${vLayerBar}
    <div class="wa-viewport" data-wa-viewport tabindex="0" aria-label="Interactive pan and zoom map of ${E(v.label)}">
      <div class="wa-stage" data-wa-stage style="aspect-ratio:${vectorMode && v.vector_map ? "12/10" : `${rw}/${rh}`}">
        ${stageContent}
      </div>
      <div class="wa-zoom-controls" aria-label="Zoom controls">
        <button type="button" class="wa-zoom-btn" data-wa-zoom="in" aria-label="Zoom in">+</button>
        <span class="wa-zoom-readout" data-wa-zoom-label>100%</span>
        <button type="button" class="wa-zoom-btn" data-wa-zoom="out" aria-label="Zoom out">−</button>
        <button type="button" class="wa-zoom-btn wa-zoom-btn--reset" data-wa-zoom="reset" aria-label="Reset zoom">Reset</button>
        <button type="button" class="wa-zoom-btn wa-zoom-btn--reset" data-wa-fullscreen aria-label="Toggle fullscreen">⛶</button>
      </div>
    </div>
    <aside class="wa-inspector" data-wa-inspector hidden aria-live="polite"></aside>`;
}

function renderGodscarOpenMap(map) {
  const E = (s) => escapeHtml(s).replace(/"/g, "&quot;");
  const realms = Array.isArray(map.realms) ? map.realms : [];
  if (!realms.length) return "";
  const activeRealm = realms.find((r) => r.id === map.default_realm) || realms[0];
  const activeView = activeRealm.views.find((v) => v.id === activeRealm.default_view) || activeRealm.views[0];
  const realmTabs = realms.map((r) => `<button type="button" class="wa-tab${r.id === activeRealm.id ? " is-active" : ""}" data-wa-realm="${E(r.id)}" aria-pressed="${r.id === activeRealm.id}">${E(r.label)}</button>`).join("");
  const viewTabs = activeRealm.views.map((v) => `<button type="button" class="wa-subtab${v.id === activeView.id ? " is-active" : ""}" data-wa-realm="${E(activeRealm.id)}" data-wa-view="${E(v.id)}" aria-pressed="${v.id === activeView.id}">${E(v.label)}</button>`).join("");
  const legendItems = ["continent", "town", "save_camp", "hunter", "elite", "mvp", "raid", "passage"]
    .map((k) => `<span class="wa-legend__item"><span class="wa-legend__dot" style="background:${WA_KIND_META[k].color}"></span>${WA_KIND_META[k].label}</span>`)
    .join("");
  const payload = JSON.stringify(map).replace(/</g, "\\u003c").replace(/>/g, "\\u003e").replace(/&/g, "\\u0026");
  return `
    <section class="world-atlas" id="worldAtlas" data-show-zones="true" data-show-routes="true" data-show-labels="true" aria-label="${E(map.title || "Living Godscar Atlas")}">
      <script type="application/json" data-wa-data>${payload}${"</" + "script>"}
      <div class="wa-toolbar">
        <div class="wa-realms" role="group" aria-label="Vertical Realms">${realmTabs}</div>
        <div class="wa-filters" role="group" aria-label="Map overlays">
          <button type="button" class="wa-filter-btn is-active" data-wa-toggle="zones" aria-pressed="true">Hunt Zones</button>
          <button type="button" class="wa-filter-btn is-active" data-wa-toggle="routes" aria-pressed="true">Routes</button>
          <button type="button" class="wa-filter-btn is-active" data-wa-toggle="labels" aria-pressed="true">Labels</button>
        </div>
      </div>
      <div class="wa-subtabs" data-wa-subtabs role="group" aria-label="Continents or Floors">${viewTabs}</div>
      <div class="wa-canvas-wrap" data-wa-canvas>${renderGodscarOpenMapView(activeView, activeRealm.id)}</div>
      <div class="wa-legend" aria-label="Map legend">${legendItems}</div>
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
  let vectorMode = false;
  const viewHistory = [];
  let scale = 1, tx = 0, ty = 0, dragging = false, sx = 0, sy = 0, downX = 0, downY = 0, moved = false;
  let pinchDist = 0, pinchScale = 1;

  const getRealm = (id) => atlas.realms.find((r) => r.id === id) || atlas.realms[0];
  const getView = (r, vid) => r.views.find((v) => v.id === vid) || r.views[0];

  function applyTransform() {
    const vp = el.querySelector("[data-wa-viewport]");
    const stage = el.querySelector("[data-wa-stage]");
    const lbl = el.querySelector("[data-wa-zoom-label]");
    if (!stage) return;
    scale = Math.max(1, Math.min(4, scale));
    const vw = vp ? vp.clientWidth : stage.offsetWidth;
    const vh = vp ? vp.clientHeight : stage.offsetHeight;
    const maxPanX = Math.max(0, (stage.offsetWidth * scale - vw) / 2);
    const maxPanY = Math.max(0, (stage.offsetHeight * scale - vh) / 2);
    tx = maxPanX <= 0 ? 0 : Math.max(-maxPanX, Math.min(maxPanX, tx));
    ty = maxPanY <= 0 ? 0 : Math.max(-maxPanY, Math.min(maxPanY, ty));
    stage.style.transform = `translate(${tx.toFixed(1)}px, ${ty.toFixed(1)}px) scale(${scale.toFixed(3)})`;
    if (lbl) lbl.textContent = `${Math.round(scale * 100)}%`;
  }

  function closeInspector() {
    const box = el.querySelector("[data-wa-inspector]");
    if (box) { box.hidden = true; box.innerHTML = ""; }
    el.querySelectorAll(".wa-pin.is-selected").forEach((p) => p.classList.remove("is-selected"));
  }

  function openZoneInspector(zoneIdx) {
    const r = getRealm(realmId);
    const v = getView(r, viewId);
    const z = (v.zones || [])[zoneIdx];
    const box = el.querySelector("[data-wa-inspector]");
    if (!z || !box) return;
    el.querySelectorAll(".wa-pin.is-selected").forEach((p) => p.classList.remove("is-selected"));
    const pinEl = el.querySelector(`[data-wa-zone="${zoneIdx}"]`);
    if (pinEl) pinEl.classList.add("is-selected");
    const kind = z.kind === "elite" ? "elite" : "hunter";
    const meta = WA_KIND_META[kind];
    const recBtn = z.record
      ? `<button type="button" class="wa-pill-btn wa-pill-btn--accent" data-record="${E(z.record)}">Open Game DB Record →</button>`
      : "";
    box.innerHTML = `
      <div class="wa-inspector__head">
        <div>
          <span class="wa-inspector__badge" style="border-color:${meta.color};color:${meta.color}">${E(meta.label)}</span>
          <h3 class="wa-inspector__title">${E(z.label)}</h3>
        </div>
        <button type="button" class="wa-inspector__close" data-wa-close-inspector aria-label="Close details">×</button>
      </div>
      ${z.sub ? `<p class="wa-inspector__sub">${E(z.sub)}</p>` : ""}
      ${recBtn ? `<div class="wa-inspector__actions">${recBtn}</div>` : ""}`;
    box.hidden = false;
  }

  function openInspector(markerIdx) {
    const r = getRealm(realmId);
    const v = getView(r, viewId);
    const m = (v.markers || [])[markerIdx];
    const box = el.querySelector("[data-wa-inspector]");
    if (!m || !box) return;
    el.querySelectorAll(".wa-pin.is-selected").forEach((p) => p.classList.remove("is-selected"));
    const pinEl = el.querySelector(`[data-wa-pin="${markerIdx}"]`);
    if (pinEl) pinEl.classList.add("is-selected");
    const kind = WA_KIND_META[m.kind] ? m.kind : "town";
    const meta = WA_KIND_META[kind];
    const enterBtn = m.target_view
      ? `<button type="button" class="wa-pill-btn wa-pill-btn--accent" data-wa-realm="${E(m.target_realm || r.id)}" data-wa-view="${E(m.target_view)}">${m.kind === "passage" ? "Walk Passage →" : "Enter Map →"}</button>`
      : "";
    const recBtn = m.record
      ? `<button type="button" class="wa-pill-btn" data-record="${E(m.record)}">Open Game DB Record →</button>`
      : "";
    box.innerHTML = `
      <div class="wa-inspector__head">
        <div>
          <span class="wa-inspector__badge" style="border-color:${meta.color};color:${meta.color}">${E(meta.label)}</span>
          <h3 class="wa-inspector__title">${E(m.label)}</h3>
        </div>
        <button type="button" class="wa-inspector__close" data-wa-close-inspector aria-label="Close details">×</button>
      </div>
      ${m.sub ? `<p class="wa-inspector__sub">${E(m.sub)}</p>` : ""}
      ${(enterBtn || recBtn) ? `<div class="wa-inspector__actions">${enterBtn}${recBtn}</div>` : ""}`;
    box.hidden = false;
  }

  function syncFullscreenBtn() {
    const fsBtn = el.querySelector("[data-wa-fullscreen]");
    if (!fsBtn) return;
    const on = el.classList.contains("is-fullscreen");
    fsBtn.setAttribute("aria-pressed", String(on));
    fsBtn.textContent = on ? "✕" : "⛶";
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
    scale = 1; tx = 0; ty = 0; dragging = false; moved = false; pinchDist = 0;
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
    el.querySelectorAll(".wa-tab").forEach((b) => {
      const on = b.dataset.waRealm === realmId;
      b.classList.toggle("is-active", on);
      b.setAttribute("aria-pressed", String(on));
    });
    const sub = el.querySelector("[data-wa-subtabs]");
    if (sub) {
      sub.innerHTML = r.views.map((vw) => `<button type="button" class="wa-subtab${vw.id === viewId ? " is-active" : ""}" data-wa-realm="${E(r.id)}" data-wa-view="${E(vw.id)}" aria-pressed="${vw.id === viewId}">${E(vw.label)}</button>`).join("");
    }
    const wrap = el.querySelector("[data-wa-canvas]");
    if (wrap) {
      wrap.innerHTML = renderGodscarOpenMapView(v, r.id, viewHistory.length > 0, vectorMode && !!v.vector_map);
      syncFullscreenBtn();
      bindViewport();
    }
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
    const vp = el.querySelector("[data-wa-viewport]");
    if (!vp) return;
    vp.addEventListener("wheel", (e) => {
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
      if (e.button !== 0 || e.target.closest("button") || e.target.closest("[data-wa-inspector]")) return;
      dragging = true; moved = false; downX = e.clientX; downY = e.clientY; sx = e.clientX - tx; sy = e.clientY - ty;
      vp.classList.add("is-dragging");
      vp.setPointerCapture(e.pointerId);
    });
    vp.addEventListener("pointermove", (e) => {
      if (!dragging) return;
      if (!moved && Math.hypot(e.clientX - downX, e.clientY - downY) <= 4) return;
      moved = true;
      tx = e.clientX - sx; ty = e.clientY - sy;
      applyTransform();
    });
    vp.addEventListener("pointerup", () => { dragging = false; vp.classList.remove("is-dragging"); if (moved) setTimeout(() => { moved = false; }, 0); });
    vp.addEventListener("pointercancel", () => { dragging = false; moved = false; vp.classList.remove("is-dragging"); });
    vp.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && el.classList.contains("is-fullscreen")) {
        el.classList.remove("is-fullscreen");
        syncFullscreenBtn();
      }
    });
    vp.addEventListener("dblclick", (e) => {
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

  el.addEventListener("click", (e) => {
    if (moved && e.target.closest("[data-wa-viewport]")) { moved = false; return; }
    moved = false;
    if (e.target.closest("[data-wa-close-inspector]")) { closeInspector(); return; }
    const fsBtn = e.target.closest("[data-wa-fullscreen]");
    if (fsBtn) {
      const on = el.classList.toggle("is-fullscreen");
      fsBtn.setAttribute("aria-pressed", String(on));
      fsBtn.textContent = on ? "✕" : "⛶";
      return;
    }
    const toggle = e.target.closest("[data-wa-toggle]");
    if (toggle) {
      const key = toggle.dataset.waToggle;
      const attr = key === "zones" ? "showZones" : key === "routes" ? "showRoutes" : "showLabels";
      const on = el.dataset[attr] !== "true";
      el.dataset[attr] = String(on);
      toggle.classList.toggle("is-active", on);
      toggle.setAttribute("aria-pressed", String(on));
      return;
    }
    const vsel = e.target.closest("[data-vselect]");
    if (vsel) {
      const [vtype, vidxStr] = String(vsel.dataset.vselect || "").split(":");
      const vidx = Number(vidxStr);
      const r = getRealm(realmId);
      const v = getView(r, viewId);
      const vm = v && v.vector_map;
      const box = el.querySelector("[data-wa-inspector]");
      if (vm && box) {
        let badge = "Vector", color = "#f5c451", title = "", sub = "", rec = "";
        if (vtype === "district" && vm.districts[vidx]) {
          const d = vm.districts[vidx];
          badge = `District · E${d.elevation_band}`; color = "#f5c451";
          title = d.name;
          sub = `Lv ${(d.level_range || [1, 15]).join("–")} · ${d.terrain_group} · Center (${d.center_km[0]}km, ${d.center_km[1]}km) · Weather: ${d.weather_summary || "mild"}`;
          rec = d.record || "";
        } else if (vtype === "route" && vm.routes[vidx]) {
          const rt = vm.routes[vidx];
          badge = `Road · ${rt.priority}`; color = "#d97706";
          title = rt.gateway || rt.id;
          sub = `${rt.length_km} km · ${rt.walk_minutes} min walk (computed ${rt.computed_walk_minutes}m @ 3m/s) · ${rt.transition || ""}`;
        } else if (vtype === "transport" && vm.transports[vidx]) {
          const tr = vm.transports[vidx];
          badge = `Transport · ${tr.mode}`; color = "#38bdf8";
          title = `${tr.mode.toUpperCase()} Line (${tr.length_km} km)`;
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
          rec = nd.record || "";
        }
        if (title) {
          const recBtn = rec ? `<button type="button" class="wa-pill-btn wa-pill-btn--accent" data-record="${E(rec)}">Open Game DB Record →</button>` : "";
          box.innerHTML = `<div class="wa-inspector__head"><div><span class="wa-inspector__badge" style="border-color:${color};color:${color}">${E(badge)}</span><h3 class="wa-inspector__title">${E(title)}</h3></div><button type="button" class="wa-inspector__close" data-wa-close-inspector aria-label="Close details">×</button></div>${sub ? `<p class="wa-inspector__sub">${E(sub)}</p>` : ""}${recBtn ? `<div class="wa-inspector__actions">${recBtn}</div>` : ""}`;
          box.hidden = false;
        }
      }
      return;
    }
    const vlayerBtn = e.target.closest("[data-wa-vlayer]");
    if (vlayerBtn) {
      const key = vlayerBtn.dataset.waVlayer;
      const on = vlayerBtn.getAttribute("aria-pressed") !== "true";
      vlayerBtn.classList.toggle("is-active", on);
      vlayerBtn.setAttribute("aria-pressed", String(on));
      const layerEl = el.querySelector(`[data-vlayer="${key}"]`);
      if (layerEl) layerEl.style.display = on ? "" : "none";
      return;
    }
    if (e.target.closest("[data-wa-vector-toggle]")) {
      vectorMode = !vectorMode;
      const r = getRealm(realmId);
      const v = getView(r, viewId);
      const wrap = el.querySelector("[data-wa-canvas]");
      if (wrap) {
        scale = 1; tx = 0; ty = 0;
        wrap.innerHTML = renderGodscarOpenMapView(v, r.id, viewHistory.length > 0, vectorMode && !!v.vector_map);
        syncFullscreenBtn();
        bindViewport();
      }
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
      switchTo(nav.dataset.waRealm, nav.dataset.waView);
      return;
    }
    if (e.target.closest("[data-wa-viewport]") && !e.target.closest("[data-wa-inspector]")) {
      closeInspector();
    }
    const rec = e.target.closest("[data-record]");
    if (rec && typeof openRecordFromEl === "function") openRecordFromEl(rec);
  });
  window.syncGodscarOpenMapFromUrl = function () {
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
  bindViewport();
}

let _GODSCAR_WORLD_MAP_CACHE = null;
async function mountGodscarWorldTab(main) {
  if (!main) return;
  if (_GODSCAR_WORLD_MAP_CACHE) {
    main.innerHTML = `<article class="record-page">${renderGodscarOpenMap(_GODSCAR_WORLD_MAP_CACHE)}</article>`;
    initGodscarOpenMap(main);
    return;
  }
  main.innerHTML = `<article class="record-page" aria-busy="true"><div class="record-page__skeleton">&nbsp;</div></article>`;
  try {
    const res = await fetch('/api/record?kind=world&id=world-history-cradle-of-embers');
    const body = await res.json();
    if (CURRENT_TAB !== 'world' || CURRENT_RECORD) return;
    if (body && body.ok && body.map) {
      _GODSCAR_WORLD_MAP_CACHE = body.map;
      main.innerHTML = `<article class="record-page">${renderGodscarOpenMap(body.map)}</article>`;
      initGodscarOpenMap(main);
      return;
    }
  } catch {}
  if (CURRENT_TAB === 'world' && !CURRENT_RECORD) {
    main.innerHTML = renderWorldAtlas();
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
      <div class="page-hero__eyebrow">${escapeHtml(r.kind.replace(/_/g, ' '))}${r.concept === 'legacy' ? ' · <span class="joy-badge joy-badge--neutral joy-badge--sm">Old concept</span>' : ''}${['continent', 'district', 'node'].includes(r.kind) ? ' · <button type="button" class="wa-pill-btn" onclick="switchTab(\'world\')">← Back to World Map</button>' : ''}</div>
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
      ${r.sourceFile ? `<p class="mono record-page__source">${escapeHtml(r.sourceFile)}</p>` : ''}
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
