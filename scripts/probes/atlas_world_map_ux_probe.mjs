// F-313: World Map-First UX Redesign layout, geometry, overlap, LOD, a11y, and screenshot probe.
// usage: node scripts/probes/atlas_world_map_ux_probe.mjs [--url http://127.0.0.1:8788/] [--screenshots-dir /abs/dir]
// Exit: 0 pass, 1 assertion failed, 2 setup error, 3 Chrome missing.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { launch, waitFor, settle, tap, chromeAvailable } from './atlas_audit_lib.mjs';

const argv = process.argv.slice(2);
const arg = (flag) => {
  const i = argv.indexOf(flag);
  return i >= 0 ? argv[i + 1] : '';
};
const BASE = (arg('--url') || 'http://127.0.0.1:8788/').replace(/\/?(\?.*)?$/, '/');
const SHOT_DIR = arg('--screenshots-dir') || '';
if (!chromeAvailable()) { console.error('SKIP: Chrome not found (set CHROME_BIN)'); process.exit(3); }
if (SHOT_DIR) mkdirSync(SHOT_DIR, { recursive: true });

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const readRepoJson = (rel) => JSON.parse(readFileSync(join(ROOT, rel), 'utf8'));
const hearthbloom = readRepoJson('content/studio/maps/index.json').continents['continent-01-hearthbloom-basin'];
const expectedRoutes = hearthbloom.layer_counts.routes;
if (!(expectedRoutes > 0)) { console.error(`SETUP: Hearthbloom layer_counts.routes must be > 0, got ${expectedRoutes}`); process.exit(2); }
const hbFrame = readRepoJson(hearthbloom.step0_3).frame_km;
// Same integer-rounded stage height as 02c_records_search.js (rh = round(h/w*1200), ar = 1200/rh).
const expectedAr = (1200 / Math.round((hbFrame.height_km / hbFrame.width_km) * 1200)).toFixed(4);

const rows = [];
const ck = (name, ok, detail = '') => { rows.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'} ${name} | ${detail}`); };
const rect = (c, sel) => c.eval(`(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(!e) return null; const r=e.getBoundingClientRect(); return {x:r.left+r.width/2,y:r.top+r.height/2,left:r.left,top:r.top,right:r.right,bottom:r.bottom,w:r.width,h:r.height};})()`);
const click = async (c, p, touch) => {
  if (!p || !Number.isFinite(p.x) || !Number.isFinite(p.y)) throw new Error(`missing click rect: ${JSON.stringify(p)}`);
  if (touch) return tap(c, p.x, p.y);
  for (const type of ['mousePressed', 'mouseReleased']) await c.send('Input.dispatchMouseEvent', { type, x: p.x, y: p.y, button: 'left', clickCount: 1 });
};
const clickSel = async (c, sel, touch, timeoutMs = 10000) => {
  await waitFor(c, `(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(!e) return false; const r=e.getBoundingClientRect(); return r.width>0 && r.height>0;})()`, timeoutMs);
  let p = await rect(c, sel);
  if (!p || p.w <= 0 || p.h <= 0) { await settle(c); p = await rect(c, sel); }
  await click(c, p, touch);
  return p;
};
const pressKey = async (c, key, code, keyCode) => {
  for (const type of ['keyDown', 'keyUp']) {
    await c.send('Input.dispatchKeyEvent', { type, key, code, windowsVirtualKeyCode: keyCode });
  }
};
const shoot = async (c, filename) => {
  if (!SHOT_DIR) return;
  await settle(c);
  const { data } = await c.send('Page.captureScreenshot', { format: 'png' });
  writeFileSync(join(SHOT_DIR, filename), Buffer.from(data, 'base64'));
};
const gotoWorld = async (c, query = '') => {
  const url = `${BASE}?tab=world${query ? `&${query}` : ''}`;
  await c.send('Page.navigate', { url });
  await waitFor(c, `!!document.querySelector('#worldAtlas [data-wa-viewport]')`, 20000);
  await settle(c);
};

const HUD_OVERLAP_EXPR = `(()=>{
  const hit = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
  const vis = (el) => {
    if (!el || el.hidden) return null;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || Number(cs.opacity) === 0) return null;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1 ? { left: r.left, top: r.top, right: r.right, bottom: r.bottom, w: r.width, h: r.height } : null;
  };
  const boxes = [
    ['tl', vis(document.querySelector('#worldAtlas [data-wa-hud-tl]'))],
    ['tc', vis(document.querySelector('#worldAtlas [data-wa-hud-tc]'))],
    ['tr', vis(document.querySelector('#worldAtlas [data-wa-layers-btn]'))],
    ['bl', vis(document.querySelector('#worldAtlas [data-wa-hud-bl]'))],
    ['br', vis(document.querySelector('#worldAtlas [data-wa-hud-br]'))],
  ].filter(([, r]) => r);
  const overlaps = [];
  for (let i = 0; i < boxes.length; i++) {
    for (let j = i + 1; j < boxes.length; j++) {
      if (hit(boxes[i][1], boxes[j][1])) overlaps.push(boxes[i][0] + '<->' + boxes[j][0]);
    }
  }
  const vp = document.querySelector('#worldAtlas [data-wa-viewport]').getBoundingClientRect();
  return {
    vpTop: Math.round(vp.top),
    vpH: Math.round(vp.height),
    vhPct: +(vp.height / innerHeight * 100).toFixed(1),
    overflowX: document.documentElement.scrollWidth > innerWidth + 1,
    sw: document.documentElement.scrollWidth,
    iw: innerWidth,
    overlaps,
    layersClosed: !!document.querySelector('#worldAtlas [data-wa-layers-popover]')?.hidden,
  };
})()`;

const CONTRAST_EXPR = `(()=>{
  const parse = (s) => {
    const m = String(s || '').match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
    return m ? [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]] : null;
  };
  const blend = (fg, bg) => [
    fg[0] * fg[3] + bg[0] * (1 - fg[3]),
    fg[1] * fg[3] + bg[1] * (1 - fg[3]),
    fg[2] * fg[3] + bg[2] * (1 - fg[3]),
  ];
  const lum = ([r, g, b]) => {
    const t = [r, g, b].map((v) => { const c = v / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * t[0] + 0.7152 * t[1] + 0.0722 * t[2];
  };
  const ratio = (a, b) => { const l1 = lum(a), l2 = lum(b); return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05); };
  const checks = [];
  for (const [sel, fallbackBg] of [
    ['#worldAtlas [data-wa-layers-btn]', [255, 255, 255]],
    ['#worldAtlas [data-wa-hud-tl] .wa-hud-btn.is-active', [8, 15, 28]],
    ['#worldAtlas .wa-seg__btn.is-active', [8, 15, 28]],
    ['#worldAtlas [data-wa-zoom-label]', [8, 15, 28]],
    ['#worldAtlas .wa-layer-row[aria-disabled="true"]', [8, 15, 28]],
  ]) {
    const el = document.querySelector(sel);
    if (!el) continue;
    const cs = getComputedStyle(el);
    const fg = parse(cs.color);
    const bg = parse(cs.backgroundColor);
    const effBg = bg && bg[3] > 0 ? blend(bg, fallbackBg) : fallbackBg;
    if (fg) checks.push({ sel, cr: +ratio(fg, effBg).toFixed(2) });
  }
  return checks;
})()`;

// 1. Desktop 1440x900
{
  let c;
  try {
    c = await launch({ w: 1440, h: 900, dpr: 1, url: 'about:blank' });
    await gotoWorld(c);
    const ov = await c.eval(HUD_OVERLAP_EXPR);
    ck('F-313 desktop 1440x900 overview: y<=120, >=78% vh, no overflow, 0px HUD overlap, Layers closed',
      ov.vpTop <= 120 && ov.vhPct >= 78 && !ov.overflowX && ov.overlaps.length === 0 && ov.layersClosed, JSON.stringify(ov));
    await shoot(c, 'desktop-1440-overview.png');

    // Single-click continent pin on overview drills into Hearthbloom Basin (default Hybrid)
    await clickSel(c, '#worldAtlas [data-wa-pin="0"]', false, 10000);
    await waitFor(c, `document.querySelector('#worldAtlas')?.dataset.basemap === 'hybrid' && !!document.querySelector('[data-wa-vector-svg]')`, 10000);
    await settle(c);
    const hb = await c.eval(`({ ...(${HUD_OVERLAP_EXPR}), crumbH: Math.round(document.querySelector('#worldAtlas .wa-crumb').getBoundingClientRect().height) })`);
    ck('F-313 desktop 1440x900 Hearthbloom Hybrid: y<=120, >=78% vh, 0px HUD overlap, single-row breadcrumb',
      hb.vpTop <= 120 && hb.vhPct >= 78 && !hb.overflowX && hb.overlaps.length === 0 && hb.crumbH <= 50, JSON.stringify(hb));

    // Open Layers popover & check live counts + Transports (0) disabled empty-state
    await clickSel(c, '#worldAtlas [data-wa-layers-btn]', false, 8000);
    await waitFor(c, `!document.querySelector('#worldAtlas [data-wa-layers-popover]').hidden`, 8000);
    const layerState = await c.eval(`(()=>{
      const pop = document.querySelector('#worldAtlas [data-wa-layers-popover]');
      const tr = pop.querySelector('[data-wa-vlayer="transports"]');
      const rd = pop.querySelector('[data-wa-vlayer="routes"]');
      const groups = [...pop.querySelectorAll('.wa-layer-group__title')].map((e) => e.textContent.trim());
      return {
        groups,
        roadsText: (rd?.querySelector('.wa-layer-row__main')?.textContent || '').trim(),
        transportsText: (tr?.querySelector('.wa-layer-row__main')?.textContent || '').trim(),
        transportsDisabled: tr?.getAttribute('aria-disabled') === 'true',
        transportsState: (tr?.querySelector('.wa-layer-row__state')?.textContent || '').trim(),
        tiers: [...pop.querySelectorAll('[data-wa-route-tier]')].map((b) => b.textContent.trim()),
      };
    })()`);
    ck('F-313 desktop Hearthbloom Layers popover: Terrain/Network/Gameplay + live counts + Transports (0) disabled',
      JSON.stringify(layerState.groups) === JSON.stringify(['Terrain', 'Network', 'Gameplay']) &&
      layerState.roadsText === `Roads (${expectedRoutes})` &&
      layerState.transportsText === 'Transports (0)' &&
      layerState.transportsDisabled &&
      layerState.transportsState === 'None' &&
      layerState.tiers.length === 3, JSON.stringify(layerState));

    const cr = await c.eval(CONTRAST_EXPR);
    ck('F-313 desktop WCAG AA contrast >= 4.5:1 on HUD pills & disabled rows',
      cr.length >= 4 && cr.every((x) => x.cr >= 4.5), JSON.stringify(cr));
    await shoot(c, 'desktop-1440-hybrid-layers.png');

    // Toggle Labels off -> assert DOM/computed change -> toggle back on, then dismiss via outside click
    await clickSel(c, '#worldAtlas [data-wa-layers-popover] [data-wa-toggle="labels"]', false, 8000);
    const labelOff = await c.eval(`getComputedStyle(document.querySelector('#worldAtlas [data-vlayer="labels"]')).display === 'none'`);
    await clickSel(c, '#worldAtlas [data-wa-layers-popover] [data-wa-toggle="labels"]', false, 8000);
    const labelOn = await c.eval(`getComputedStyle(document.querySelector('#worldAtlas [data-vlayer="labels"]')).display !== 'none'`);
    ck('F-313 desktop Layers toggle actually hides/shows SVG labels layer', labelOff && labelOn, `${labelOff}/${labelOn}`);

    await click(c, { x: 400, y: 400 }, false);
    await waitFor(c, `document.querySelector('#worldAtlas [data-wa-layers-popover]').hidden`, 5000);
    ck('F-313 desktop outside-click dismisses Layers popover', await c.eval(`document.querySelector('#worldAtlas [data-wa-layers-popover]').hidden`));

    // Switch to Step 5 Aerial Art, verify 1200x1000 art & active-only Layers (no dead Routes/Hunt Zones)
    await clickSel(c, '#worldAtlas button[data-wa-basemap="aerial"]', false, 8000);
    await waitFor(c, `document.querySelector('#worldAtlas').dataset.basemap === 'aerial'`, 8000);
    await clickSel(c, '#worldAtlas [data-wa-layers-btn]', false, 8000);
    const aerialCheck = await c.eval(`({
      src: document.querySelector('#worldAtlas .wa-stage__img')?.getAttribute('src') || '',
      ar: document.querySelector('#worldAtlas [data-wa-stage]')?.dataset.waAr || '',
      hasDeadRoutes: !!document.querySelector('#worldAtlas [data-wa-layers-popover] [data-wa-toggle="routes"]'),
      hasDeadZones: !!document.querySelector('#worldAtlas [data-wa-layers-popover] [data-wa-toggle="zones"]'),
      townsText: (document.querySelector('#worldAtlas [data-wa-layers-popover] [data-wa-vlayer="nodes"] .wa-layer-row__main')?.textContent || '').trim(),
    })`);
    ck('F-313 desktop Step 5 Aerial Art: 1200x1000 step5 PNG + active-only Layers (no dead Routes/Zones)',
      /\/step5\/.*-step5\.png$/.test(aerialCheck.src) && aerialCheck.ar === expectedAr && !aerialCheck.hasDeadRoutes && !aerialCheck.hasDeadZones && aerialCheck.townsText === 'Towns (10)',
      JSON.stringify(aerialCheck));

    // Esc dismisses Layers popover and returns focus to trigger
    await pressKey(c, 'Escape', 'Escape', 27);
    await waitFor(c, `document.querySelector('#worldAtlas [data-wa-layers-popover]').hidden`, 5000);
    ck('F-313 desktop a11y: Esc dismisses Layers popover and returns focus to trigger',
      await c.eval(`document.querySelector('#worldAtlas [data-wa-layers-popover]').hidden && document.activeElement === document.querySelector('#worldAtlas [data-wa-layers-btn]')`));
    await clickSel(c, '#worldAtlas button[data-wa-basemap="hybrid"]', false, 8000);
    await waitFor(c, `document.querySelector('#worldAtlas').dataset.basemap === 'hybrid'`, 8000);

    // Verify :focus-visible outline style on real keyboard Tab
    await pressKey(c, 'Tab', 'Tab', 9);
    const focusStyle = await c.eval(`(()=>{
      const el = document.activeElement;
      const cs = el ? getComputedStyle(el) : null;
      return { tag: el?.tagName || '', outlineStyle: cs?.outlineStyle || '', outlineWidth: cs?.outlineWidth || '' };
    })()`);
    ck('F-313 desktop a11y: :focus-visible outline active after real keyboard Tab',
      focusStyle.outlineStyle !== 'none' && parseFloat(focusStyle.outlineWidth) >= 2, JSON.stringify(focusStyle));

    // Verify 3-Tier Zoom LOD (<1.4x -> 1, 1.4-2.4x -> 2, >2.4x -> 3)
    const lodStart = await c.eval(`document.querySelector('#worldAtlas').dataset.zoomTier`);
    for (let i = 0; i < 2; i++) await clickSel(c, '#worldAtlas [data-wa-zoom="in"]', false, 5000);
    const lodMid = await c.eval(`document.querySelector('#worldAtlas').dataset.zoomTier`);
    for (let i = 0; i < 4; i++) await clickSel(c, '#worldAtlas [data-wa-zoom="in"]', false, 5000);
    const lodHigh = await c.eval(`document.querySelector('#worldAtlas').dataset.zoomTier`);
    await clickSel(c, '#worldAtlas [data-wa-zoom="reset"]', false, 5000);
    const lodReset = await c.eval(`document.querySelector('#worldAtlas').dataset.zoomTier`);
    ck('F-313 desktop 3-tier Zoom LOD transitions 1 -> 2 -> 3 -> 1',
      lodStart === '1' && lodMid === '2' && lodHigh === '3' && lodReset === '1', `${lodStart}->${lodMid}->${lodHigh}->${lodReset}`);

    // Switch to Vector mode, open Maro Bell town inspector, verify Open Town Map CTA + 0px overlap
    await clickSel(c, '#worldAtlas button[data-wa-basemap="vector"]', false, 8000);
    await waitFor(c, `document.querySelector('#worldAtlas').dataset.basemap === 'vector'`, 8000);
    await clickSel(c, '#worldAtlas [data-vnode="town-lantern-hollow"]', false, 8000);
    await waitFor(c, `!document.querySelector('#worldAtlas [data-wa-inspector]').hidden`, 8000);
    const insp = await c.eval(`(()=>{
      const box = document.querySelector('#worldAtlas [data-wa-inspector]');
      const br = box.getBoundingClientRect();
      const tr = document.querySelector('#worldAtlas [data-wa-layers-btn]').getBoundingClientRect();
      const zm = document.querySelector('#worldAtlas [data-wa-hud-br]').getBoundingClientRect();
      const hit = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
      const townBtn = box.querySelector('[data-wa-open-town]');
      return {
        w: Math.round(br.width),
        title: (box.querySelector('.wa-inspector__title')?.textContent || '').trim(),
        openTownText: (townBtn?.textContent || '').trim(),
        clearTR: !hit(br, tr),
        clearBR: !hit(br, zm),
      };
    })()`);
    ck('F-313 desktop Vector inspector: 320px non-blocking, Open Town Map -> CTA, 0px overlap with HUD',
      insp.w === 320 && insp.title === 'Maro Bell' && insp.openTownText === 'Open Town Map →' && insp.clearTR && insp.clearBR, JSON.stringify(insp));
    await shoot(c, 'desktop-1440-vector-inspector.png');

    // Esc closes inspector
    await pressKey(c, 'Escape', 'Escape', 27);
    await waitFor(c, `document.querySelector('#worldAtlas [data-wa-inspector]').hidden`, 5000);
    ck('F-313 desktop a11y: Esc closes inspector', await c.eval(`document.querySelector('#worldAtlas [data-wa-inspector]').hidden`));

    // Verify Town Map drill-down actually switches to town-visualizer and renders #townVizSvg
    await clickSel(c, '#worldAtlas [data-vnode="town-lantern-hollow"]', false, 8000);
    await clickSel(c, '#worldAtlas [data-wa-open-town]', false, 8000);
    await waitFor(c, `CURRENT_TAB === 'town-visualizer' && !!document.getElementById('townVizSvg')`, 12000);
    ck('F-313 desktop Town Map drill-down switches into town-visualizer and renders #townVizSvg',
      await c.eval(`CURRENT_TAB === 'town-visualizer' && TOWN_VIZ_STATE.selectedTownId === 'maro_bell_v3_town' && !!document.getElementById('townVizSvg')`));

    // Shattered Halo (vector-only continent, image: null) on desktop
    await gotoWorld(c, 'wa_realm=surface&wa_view=shattered-halo');
    await waitFor(c, `document.querySelector('#worldAtlas')?.dataset.basemap === 'vector' && !!document.querySelector('[data-wa-vector-svg]')`, 10000);
    const sh = await c.eval(`({
      ...(${HUD_OVERLAP_EXPR}),
      basemap: document.querySelector('#worldAtlas').dataset.basemap,
      hasAerialBtn: !!document.querySelector('button[data-wa-basemap="aerial"]'),
      hasHybridBtn: !!document.querySelector('button[data-wa-basemap="hybrid"]'),
      districts: document.querySelectorAll('[data-wa-vector-svg] [data-vdistrict]').length,
      nodes: document.querySelectorAll('[data-wa-vector-svg] [data-vnode]').length,
    })`);
    ck('F-313 desktop shattered-halo (vector-only): renders cleanly, no painted toggles, 0px overlap',
      sh.basemap === 'vector' && !sh.hasAerialBtn && !sh.hasHybridBtn && sh.districts === 12 && sh.nodes === 45 && sh.overlaps.length === 0 && !sh.overflowX, JSON.stringify(sh));
    await shoot(c, 'desktop-1440-shattered-halo.png');

    const mapErrors = c.errors.filter((e) => !String(e).includes('ATLAS_PANELS'));
    ck('F-313 desktop zero uncaught JS exceptions', mapErrors.length === 0, JSON.stringify(mapErrors));
  } catch (e) {
    console.error('SETUP ERROR (desktop):', e.message); await c?.kill(); process.exit(e.message === 'CHROME_MISSING' ? 3 : 2);
  }
  await c.kill();
}

// 2. Phone 375x812
{
  let c;
  try {
    c = await launch({ w: 375, h: 812, dpr: 2, mobile: true, touch: true, url: 'about:blank' });
    await gotoWorld(c);
    const ov = await c.eval(HUD_OVERLAP_EXPR);
    const touchAudit = await c.eval(`(()=>{
      const bad = [];
      for (const b of document.querySelectorAll('#worldAtlas .wa-hud button')) {
        if (b.hidden || b.closest('[hidden]')) continue;
        const cs = getComputedStyle(b);
        if (cs.display === 'none' || cs.visibility === 'hidden') continue;
        const r = b.getBoundingClientRect();
        if (r.width === 0 && r.height === 0) continue;
        if (r.width < 43.5 || r.height < 43.5) bad.push({ text: b.textContent.trim() || b.getAttribute('aria-label'), w: Math.round(r.width), h: Math.round(r.height) });
      }
      return bad;
    })()`);
    const pillOverlap = await c.eval(`(()=>{
      const pills = [...document.querySelectorAll('#worldAtlas .wa-pin--continent .wa-pill')].map((p) => {
        const r = p.getBoundingClientRect();
        return { text: p.textContent.trim(), left: r.left, top: r.top, right: r.right, bottom: r.bottom };
      });
      const hit = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
      const pairs = [];
      for (let i = 0; i < pills.length; i++) for (let j = i + 1; j < pills.length; j++) {
        if (hit(pills[i], pills[j])) pairs.push(pills[i].text + '<->' + pills[j].text);
      }
      return pairs;
    })()`);
    ck('F-313 phone 375x812 overview: >=70% vh, no overflow, 0px HUD/pill overlap, Layers closed, >=44x44 touch targets',
      ov.vhPct >= 70 && !ov.overflowX && ov.overlaps.length === 0 && pillOverlap.length === 0 && ov.layersClosed && touchAudit.length === 0,
      JSON.stringify({ ov, pillOverlap, touchAudit }));
    await shoot(c, 'phone-375-overview.png');

    // Navigate to Hearthbloom Basin (Hybrid) + open Layers popover
    await gotoWorld(c, 'wa_realm=surface&wa_view=hearthbloom');
    await waitFor(c, `document.querySelector('#worldAtlas')?.dataset.basemap === 'hybrid' && !!document.querySelector('[data-wa-vector-svg]')`, 10000);
    const hbPhone = await c.eval(HUD_OVERLAP_EXPR);
    const hbTouch = await c.eval(`(()=>{
      const bad = [];
      for (const b of document.querySelectorAll('#worldAtlas .wa-hud button')) {
        if (b.hidden || b.closest('[hidden]')) continue;
        const cs = getComputedStyle(b);
        if (cs.display === 'none' || cs.visibility === 'hidden') continue;
        const r = b.getBoundingClientRect();
        if (r.width === 0 && r.height === 0) continue;
        if (r.width < 43.5 || r.height < 43.5) bad.push({ text: b.textContent.trim() || b.getAttribute('aria-label'), w: Math.round(r.width), h: Math.round(r.height) });
      }
      return bad;
    })()`);
    ck('F-313 phone 375x812 Hearthbloom Hybrid: >=70% vh, no overflow, 0px HUD overlap, >=44x44 touch targets',
      hbPhone.vhPct >= 70 && !hbPhone.overflowX && hbPhone.overlaps.length === 0 && hbPhone.layersClosed && hbTouch.length === 0,
      JSON.stringify({ hbPhone, hbTouch }));

    await clickSel(c, '#worldAtlas [data-wa-layers-btn]', true, 8000);
    await waitFor(c, `!document.querySelector('#worldAtlas [data-wa-layers-popover]').hidden`, 8000);
    const phoneTr = await c.eval(`(()=>{
      const tr = document.querySelector('#worldAtlas [data-wa-vlayer="transports"]');
      const r = tr ? tr.getBoundingClientRect() : null;
      const topEl = r ? document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) : null;
      const chipBad = [...document.querySelectorAll('#worldAtlas .wa-tier-chip')].filter((b) => b.getBoundingClientRect().height < 43.5).length;
      return {
        text: (tr?.querySelector('.wa-layer-row__main')?.textContent || '').trim(),
        disabled: tr?.getAttribute('aria-disabled') === 'true',
        topmost: !!tr && !!topEl && (topEl === tr || tr.contains(topEl)),
        chipBad,
      };
    })()`);
    ck('F-313 phone Hearthbloom Layers popover shows Transports (0) disabled, topmost over HUD, >=44px chips',
      phoneTr.text === 'Transports (0)' && phoneTr.disabled && phoneTr.topmost && phoneTr.chipBad === 0, JSON.stringify(phoneTr));
    await shoot(c, 'phone-375-hybrid-layers.png');

    // Dismiss Layers via Esc, switch to Vector, open Maro Bell bottom-sheet inspector
    await pressKey(c, 'Escape', 'Escape', 27);
    await waitFor(c, `document.querySelector('#worldAtlas [data-wa-layers-popover]').hidden`, 5000);
    await clickSel(c, '#worldAtlas button[data-wa-basemap="vector"]', true, 8000);
    await waitFor(c, `document.querySelector('#worldAtlas').dataset.basemap === 'vector'`, 8000);
    await clickSel(c, '#worldAtlas [data-vnode="town-lantern-hollow"]', true, 8000);
    await waitFor(c, `!document.querySelector('#worldAtlas [data-wa-inspector]').hidden`, 8000);
    const phoneInsp = await c.eval(`(()=>{
      const box = document.querySelector('#worldAtlas [data-wa-inspector]');
      const r = box.getBoundingClientRect();
      return { title: (box.querySelector('.wa-inspector__title')?.textContent || '').trim(), openTown: !!box.querySelector('[data-wa-open-town]'), bottom: Math.round(r.bottom), vh: innerHeight, h: Math.round(r.height) };
    })()`);
    ck('F-313 phone Vector bottom-sheet inspector stays inside viewport with Open Town Map CTA',
      phoneInsp.title === 'Maro Bell' && phoneInsp.openTown && phoneInsp.bottom <= phoneInsp.vh + 1 && phoneInsp.h < phoneInsp.vh * 0.5, JSON.stringify(phoneInsp));
    await shoot(c, 'phone-375-vector-inspector.png');

    // Shattered Halo (vector-only) on phone 375x812
    await gotoWorld(c, 'wa_realm=surface&wa_view=shattered-halo');
    await waitFor(c, `document.querySelector('#worldAtlas')?.dataset.basemap === 'vector' && !!document.querySelector('[data-wa-vector-svg]')`, 10000);
    const shPhone = await c.eval(`({
      ...(${HUD_OVERLAP_EXPR}),
      basemap: document.querySelector('#worldAtlas').dataset.basemap,
      hasAerialBtn: !!document.querySelector('button[data-wa-basemap="aerial"]'),
      districts: document.querySelectorAll('[data-wa-vector-svg] [data-vdistrict]').length,
    })`);
    ck('F-313 phone 375x812 shattered-halo (vector-only): renders cleanly, >=70% vh, 0px HUD overlap',
      shPhone.basemap === 'vector' && !shPhone.hasAerialBtn && shPhone.districts === 12 && shPhone.vhPct >= 70 && !shPhone.overflowX && shPhone.overlaps.length === 0, JSON.stringify(shPhone));
    await shoot(c, 'phone-375-shattered-halo.png');

    const phoneErrors = c.errors.filter((e) => !String(e).includes('ATLAS_PANELS'));
    ck('F-313 phone zero uncaught JS exceptions', phoneErrors.length === 0, JSON.stringify(phoneErrors));
  } catch (e) {
    console.error('SETUP ERROR (phone):', e.message); await c?.kill(); process.exit(e.message === 'CHROME_MISSING' ? 3 : 2);
  }
  await c.kill();
}

const failed = rows.filter((x) => !x).length;
console.log(`\n${rows.length - failed}/${rows.length} assertions passed`);
process.exit(failed ? 1 : 0);
