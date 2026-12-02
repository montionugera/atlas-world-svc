// F-216 S1: search box, result popover and record page in a real Chrome, desktop and phone.
// usage: node scripts/probes/atlas_records_probe.mjs [--url http://127.0.0.1:8788/]
// Needs a running catalog_explorer_web.py. Exit: 0 pass, 1 assertion failed, 2 setup error, 3 Chrome missing.
import { launch, waitFor, settle, tap, chromeAvailable } from './atlas_audit_lib.mjs';

const argv = process.argv.slice(2);
const ui = argv.indexOf('--url');
const BASE = (ui >= 0 ? argv[ui + 1] : 'http://127.0.0.1:8788/').replace(/\/?(\?.*)?$/, '/');
if (!chromeAvailable()) { console.error('SKIP: Chrome not found (set CHROME_BIN)'); process.exit(3); }

const rows = [];
const ck = (name, ok, detail = '') => { rows.push(!!ok); console.log(`${ok ? 'PASS' : 'FAIL'} ${name} | ${detail}`); };
const rect = (c, sel) => c.eval(`(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(!e) return null; const r=e.getBoundingClientRect(); const x=r.left+r.width/2, y=r.top+r.height/2; const top=document.elementFromPoint(x,y); return {x,y,w:r.width,h:r.height,left:r.left,right:r.right,vw:innerWidth,hit:!!top&&(top===e||e.contains(top)||top.contains(e))}})()`);
const click = async (c, p, touch) => {
  if (!p || !Number.isFinite(p.x) || !Number.isFinite(p.y)) throw new Error(`click target missing rect: ${JSON.stringify(p)}`);
  if (touch) return tap(c, p.x, p.y);
  for (const type of ['mousePressed', 'mouseReleased']) await c.send('Input.dispatchMouseEvent', { type, x: p.x, y: p.y, button: 'left', clickCount: 1 });
};
const clickSel = async (c, sel, touch, timeoutMs = 8000) => {
  await waitFor(c, `(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(!e) return false; const r=e.getBoundingClientRect(); return r.width>0 && r.height>0;})()`, timeoutMs);
  let p = await rect(c, sel);
  if (!p || p.w <= 0 || p.h <= 0) {
    await settle(c);
    p = await rect(c, sel);
  }
  await click(c, p, touch);
  return p;
};
const typeInto = async (c, touch, text) => {
  await clickSel(c, '#globalSearch', touch, 12000);
  await c.eval(`(()=>{const i=document.getElementById('globalSearch'); if(!i) throw new Error('missing #globalSearch'); i.focus(); i.select(); 0})()`);
  await c.send('Input.insertText', { text });
};
const back = async (c) => {  // what the browser Back button does
  const h = await c.send('Page.getNavigationHistory');
  await c.send('Page.navigateToHistoryEntry', { entryId: h.entries[h.currentIndex - 1].id });
};
// The library's launch(url) and navigate() wait 15 s for the Studio map; these pages have none.
const goto = async (c, url) => {
  await c.send('Page.navigate', { url });
  await waitFor(c, `typeof DATA !== 'undefined' && !!DATA && !!document.getElementById('globalSearch')`, 20000);
  await settle(c);
};
const FIRST = `#searchPopover:not([hidden]) [data-record]`;
const MSG = `#searchPopover:not([hidden]) .search-popover__message`;

for (const v of [{ name: 'desktop 1280x800', w: 1280, h: 800, dpr: 1 }, { name: 'phone 390x844', w: 390, h: 844, dpr: 2, mobile: true, touch: true }]) {
  let c;
  try {
    c = await launch({ ...v, url: 'about:blank' });
    await goto(c, `${BASE}?tab=mobs`);

    const box = await rect(c, '#globalSearch');
    ck(`A14 ${v.name}: search box is on screen and on top without opening the nav drawer`,
      box && box.h > 0 && box.left >= 0 && box.right <= box.vw && box.hit && (await c.eval(`document.body.getAttribute('data-mobile-nav-open')!=='true'`)), JSON.stringify(box));

    await typeInto(c, v.touch, 'hearthbloom');
    await waitFor(c, `!!document.querySelector(${JSON.stringify(FIRST)})`, 8000);
    const first = await c.eval(`(document.querySelector(${JSON.stringify(FIRST)})||{dataset:{}}).dataset.record||''`);
    ck(`R6 ${v.name}: typing shows ranked results, the continent first`, first === 'continent:continent-01-hearthbloom-basin', first);
    const pop = await rect(c, '#searchPopover');
    ck(`R6 ${v.name}: the popover fits the viewport`, pop && pop.left >= 0 && pop.right <= pop.vw + 1, JSON.stringify(pop));
    ck(`R6 ${v.name}: the tab under the popover stays mounted`, await c.eval(`CURRENT_TAB==='mobs' && !document.getElementById('recordPage')`));

    await clickSel(c, FIRST, v.touch);
    await waitFor(c, `!!document.querySelector('#recordPage h1')`, 8000);
    ck(`R7 ${v.name}: a real click opens the record page`,
      await c.eval(`document.querySelector('#recordPage h1').textContent.includes('Hearthbloom Basin') && new URLSearchParams(location.search||location.hash.slice(1)).get('r')==='continent:continent-01-hearthbloom-basin'`),
      await c.eval('location.href'));
    ck(`R7 ${v.name}: related records are grouped, with an "Open in" link`,
      await c.eval(`document.querySelectorAll('#recordPage section[data-relation="Contains"] [data-record]').length>0 && /^Open in World$/.test((document.getElementById('recordOpenLink')||{}).textContent||'')`));

    await back(c);
    await waitFor(c, `!document.getElementById('recordPage')`, 8000);
    ck(`A9 ${v.name}: browser Back restores the previous tab and query`,
      await c.eval(`CURRENT_TAB==='mobs' && document.getElementById('globalSearch').value==='hearthbloom' && !document.getElementById('recordPage')`),
      await c.eval('location.href'));

    await typeInto(c, v.touch, 'zzqqxxnomatch');
    await waitFor(c, `(document.querySelector(${JSON.stringify(MSG)})?.textContent || '').includes('No record matches')`, 8000);
    ck(`R6f ${v.name}: nothing matches`, (await c.eval(`document.querySelector(${JSON.stringify(MSG)}).textContent`)).includes(`No record matches 'zzqqxxnomatch'`));

    // A closed popover stays closed: a slow answer must not reopen it after a click outside.
    // (Escape is not the case to test: Chrome clears a type=search input on Escape, which starts a new search.)
    const ESC = async () => { for (const type of ['keyDown', 'keyUp']) await c.send('Input.dispatchKeyEvent', { type, key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 }); };
    await c.eval(`(()=>{window.__realFetch=window.fetch; window.fetch=(...a)=>new Promise(r=>setTimeout(r,500)).then(()=>window.__realFetch(...a)); 0})()`);
    await typeInto(c, v.touch, 'hearth');
    await click(c, { x: v.w - 6, y: v.h - 6 }, v.touch);
    await new Promise((r) => setTimeout(r, 1200));
    ck(`R6 ${v.name}: a click outside during a slow search keeps the popover closed`, await c.eval(`document.getElementById('searchPopover').hidden`));
    await c.eval(`(()=>{window.fetch=window.__realFetch; 0})()`);
    await ESC();  // closes anything the outside click opened

    // Browser Back with the popover open must not carry it onto the previous page.
    await c.eval(`(()=>{switchTab('gear'); 0})()`);
    await typeInto(c, v.touch, 'hearthbloom');
    await waitFor(c, `!!document.querySelector(${JSON.stringify(FIRST)})`, 8000);
    await back(c);
    await waitFor(c, `CURRENT_TAB==='mobs'`, 8000);
    await settle(c);
    ck(`R8 ${v.name}: browser Back closes an open popover`, await c.eval(`document.getElementById('searchPopover').hidden`));

    await c.send('Network.enable');
    await c.send('Network.setBlockedURLs', { urls: ['*/api/search*'] });
    await typeInto(c, v.touch, 'hearth');
    await waitFor(c, `!!document.getElementById('searchRetryBtn')`, 8000);
    ck(`R6g ${v.name}: a failed search says so and offers Retry`,
      await c.eval(`(document.querySelector(${JSON.stringify(MSG)})||{textContent:''}).textContent.includes('Search is unavailable') && document.getElementById('searchRetryBtn').textContent.trim()==='Retry'`));
    await c.send('Network.setBlockedURLs', { urls: [] });

    await goto(c, `${BASE}?r=district:district-amber-root-hollows`);
    await waitFor(c, `!!document.querySelector('#recordPage section[data-relation="Part of"]') && !!document.getElementById('zoneBgmContainer')`, 20000);
    await settle(c);
    ck(`A8 ${v.name}: a record link shows "Part of" and "Contains"`,
      await c.eval(`document.querySelector('#recordPage section[data-relation="Part of"]').textContent.includes('Hearthbloom Basin') && document.querySelectorAll('#recordPage section[data-relation="Contains"] [data-record]').length>0`));
    ck(`A8 ${v.name}: the record page does not overflow sideways`, await c.eval(`document.documentElement.scrollWidth<=innerWidth+1`), await c.eval(`document.documentElement.scrollWidth+'/'+innerWidth`));
    {
      const ov = await c.eval(`(()=>{
        const z = document.getElementById('zoneBgmContainer');
        const st = document.getElementById('scrollStage');
        if (!z || !st) return { err: 'missing #zoneBgmContainer or #scrollStage' };
        const zr = z.getBoundingClientRect();
        const sr = st.getBoundingClientRect();
        const hit = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
        const lg = document.querySelector('.record-map__legend');
        let lgHit = false;
        if (lg && lg.offsetParent !== null) {
          const lr = lg.getBoundingClientRect();
          const vr = { left: Math.max(lr.left, sr.left), top: Math.max(lr.top, sr.top), right: Math.min(lr.right, sr.right), bottom: Math.min(lr.bottom, sr.bottom) };
          if (vr.right > vr.left + 0.5 && vr.bottom > vr.top + 0.5 && hit(zr, vr)) lgHit = true;
        }
        return { srBottom: sr.bottom, zrTop: zr.top, disjoint: sr.bottom <= zr.top + 0.5, lgHit };
      })()`);
      ck(`M3 ${v.name} (district): #zoneBgmContainer is disjoint from #scrollStage and .record-map__legend`,
        !ov.err && ov.disjoint && !ov.lgHit, JSON.stringify(ov));
    }

    await goto(c, `${BASE}?r=node:dungeon-sap-heart-cistern`);
    await waitFor(c, `!!document.querySelector('#recordPage h1') && !!document.getElementById('zoneBgmContainer')`, 20000);
    await settle(c);
    {
      await c.eval(`(()=>{const st=document.getElementById('scrollStage'); if(st) st.scrollTo({top:st.scrollHeight,behavior:'instant'}); 0})()`);
      await settle(c);
      const ov = await c.eval(`(()=>{
        const z = document.getElementById('zoneBgmContainer');
        const st = document.getElementById('scrollStage');
        const rp = document.getElementById('recordPage');
        if (!z || !st || !rp) return { err: 'missing element' };
        const zr = z.getBoundingClientRect();
        const sr = st.getBoundingClientRect();
        const hit = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
        const tail = [...rp.querySelectorAll('.record-page__tags, section, .record-page__source')].filter(e => e.offsetParent !== null);
        let tailHit = false;
        for (const el of tail) {
          const tr = el.getBoundingClientRect();
          const vr = { left: Math.max(tr.left, sr.left), top: Math.max(tr.top, sr.top), right: Math.min(tr.right, sr.right), bottom: Math.min(tr.bottom, sr.bottom) };
          if (vr.right > vr.left + 0.5 && vr.bottom > vr.top + 0.5 && hit(zr, vr)) tailHit = true;
        }
        return { srBottom: sr.bottom, zrTop: zr.top, disjoint: sr.bottom <= zr.top + 0.5, tailHit, overflowX: document.documentElement.scrollWidth > innerWidth + 1 };
      })()`);
      ck(`M3 ${v.name} (node bottom): #zoneBgmContainer is disjoint from #scrollStage and bottom sections`,
        !ov.err && ov.disjoint && !ov.tailHit && !ov.overflowX, JSON.stringify(ov));
    }

    const LABELS = ['Home', 'World', 'Archive'];
    await goto(c, `${BASE}?tab=bestiary`);
    ck(`F-219 A1 ${v.name}: the sidebar has exactly the 3 entries`,
      JSON.stringify(await c.eval(`[...document.querySelectorAll('#sidebarNav .nav-item')].map(e=>e.textContent.trim())`)) === JSON.stringify(LABELS),
      await c.eval(`document.querySelectorAll('#sidebarNav .nav-item').length`));
    const open = `({entry:(document.querySelector('#sidebarNav .nav-item[aria-current="page"]')||{textContent:''}).textContent.trim(), pill:(document.querySelector('#subViewBar [data-tab-pill][aria-pressed="true"]')||{dataset:{}}).dataset.tabPill||'', view:(document.querySelector('#subViewBar [data-subview][aria-pressed="true"]')||{dataset:{}}).dataset.subview||''})`;
    let o = await c.eval(open);
    ck(`F-219 A2 ${v.name}: ?tab=bestiary opens Archive with the bestiary pill`, o.entry === 'Archive' && o.pill === 'bestiary', JSON.stringify(o));
    await goto(c, `${BASE}?tab=map-sheets`);
    o = await c.eval(open);
    ck(`F-219 A2 ${v.name}: ?tab=map-sheets opens Archive with the map-sheets pill`, o.entry === 'Archive' && o.pill === 'map-sheets', JSON.stringify(o));
    await goto(c, `${BASE}?tab=story&view=reader`);
    o = await c.eval(open);
    ck(`F-219 A2 ${v.name}: ?tab=story&view=reader opens Archive with the Reader pill`, o.entry === 'Archive' && o.view === 'reader', JSON.stringify(o));

    // A4: every tab is reachable by a real click on an entry and then a pill, and shows something.
    await goto(c, `${BASE}?tab=home`);
    const tabs = await c.eval(`NAV_GROUPS.flatMap(g => g.items.map(it => ({ entry: g.items[0].id, id: it.id, solo: g.items.length === 1 })))`);
    const dead = [];
    for (const tb of tabs) {
      if (v.touch) {
        await clickSel(c, '#mobileNavMenuBtn', true);
        await waitFor(c, `document.body.getAttribute('data-mobile-nav-open')==='true'`, 4000);
        await settle(c);
      }
      await clickSel(c, `#sidebarNav .nav-item[data-entry="${tb.entry}"]`, v.touch);
      await waitFor(c, `navGroupOf(CURRENT_TAB)?.items[0]?.id==='${tb.entry}'`, 4000);
      await settle(c);
      if (!tb.solo) {
        await waitFor(c, `!!document.querySelector('#subViewBar [data-tab-pill="${tb.id}"]')`, 8000);
        await c.eval(`(()=>{document.querySelector('#subViewBar [data-tab-pill="${tb.id}"]').scrollIntoView({inline:'center',block:'nearest'}); 0})()`);
        await clickSel(c, `#subViewBar [data-tab-pill="${tb.id}"]`, v.touch);
        await settle(c);
      }
      // panels mount after a module load, so wait instead of looking once
      try { await waitFor(c, `CURRENT_TAB==='${tb.id}' && ['mainContent','panelHost'].some(id => { const e = document.getElementById(id); return e && !e.hidden && e.getBoundingClientRect().height > 40 && e.textContent.trim().length > 0; })`, 8000); }
      catch { dead.push(tb.id); }
    }
    ck(`F-219 A4 ${v.name}: ${tabs.length} tabs reachable by entry click then pill click`, tabs.length === 30 && dead.length === 0, dead.join(','));

    if (v.touch) {
      await clickSel(c, '#mobileNavMenuBtn', true);
      await settle(c);
      const navH = await c.eval(`document.getElementById('sidebarNav').scrollHeight`);
      ck(`F-219 A8 ${v.name}: nav drawer shows all 11 entries within two screens`, navH <= 2 * v.h, String(navH));
      await clickSel(c, '#sidebarNav .nav-item[data-entry="studio"]', true);
      await settle(c);
      const pillBar = await c.eval(`(()=>{const b=document.getElementById('subViewBar'); const cs=getComputedStyle(b); const r=b.getBoundingClientRect(); return {wrap:cs.flexWrap, ox:cs.overflowX, h:r.height, sw:b.scrollWidth, cw:b.clientWidth};})()`);
      ck(`F-219 A8 ${v.name}: pills row scrolls sideways without wrapping`, pillBar.wrap === 'nowrap' && pillBar.h <= 60 && pillBar.sw > pillBar.cw, JSON.stringify(pillBar));
    } else {
      for (const w of [1024, 1280, 1440]) {
        await c.send('Emulation.setDeviceMetricsOverride', { width: w, height: 800, deviceScaleFactor: 1, mobile: false });
        await settle(c);
        const tb = await c.eval(`(()=>{
          const st = document.getElementById('topbarStatus');
          st.textContent = 'Editable · atlas-edit.joymify.local.com';
          const bar = document.querySelector('.topbar').getBoundingClientRect();
          const sKids = [...document.querySelectorAll('.topbar__start > *')].filter(e => e.offsetParent);
          const eKids = [...document.querySelectorAll('.topbar__end > *')].filter(e => e.offsetParent);
          let overlap = false;
          for (const a of sKids) for (const b of eKids) {
            const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
            if (ra.left < rb.right - 0.5 && rb.left < ra.right - 0.5 && ra.top < rb.bottom - 0.5 && rb.top < ra.bottom - 0.5) overlap = true;
          }
          const gs = document.getElementById('globalSearch').getBoundingClientRect();
          const ss = document.querySelector('.topbar .sidebar-search').getBoundingClientRect();
          const trunc = st.scrollWidth > st.clientWidth + 1;
          return { h: Math.round(bar.height), overlap, trunc, gsW: Math.round(gs.width), ssW: Math.round(ss.width) };
        })()`);
        const ok = !tb.overlap && !tb.trunc && (w !== 1280 || (tb.gsW >= 200 && tb.ssW >= 200)) && (w < 1280 || tb.h <= 56);
        ck(`F-219 A10 desktop ${w}px: topbar no overlap, status untruncated, search >=200px at 1280, single-row >=1280`, ok, JSON.stringify(tb));
      }
      await c.send('Emulation.setDeviceMetricsOverride', { width: v.w, height: v.h, deviceScaleFactor: v.dpr, mobile: false });
      await settle(c);
    }

    // A6: real click on "Open in World" from continent record opens World with studio pill selected.
    await goto(c, `${BASE}?r=continent:continent-01-hearthbloom-basin`);
    await waitFor(c, `!!document.getElementById('recordOpenLink')`, 20000);
    ck(`F-219 A6 ${v.name}: continent record shows "Open in World"`,
      (await c.eval(`document.getElementById('recordOpenLink').textContent.trim()`)) === 'Open in World');
    await waitFor(c, `!!document.getElementById('zoneBgmContainer') && !!document.querySelector('.record-map__legend') && !!document.querySelector('.rm-hunting-toggle')`, 10000);
    await settle(c);
    const checkLegendClear = async (label) => {
      const ov = await c.eval(`(()=>{
        const z = document.getElementById('zoneBgmContainer');
        const st = document.getElementById('scrollStage');
        if (!z || !st) return { err: 'missing #zoneBgmContainer or #scrollStage' };
        const zr = z.getBoundingClientRect();
        const sr = st.getBoundingClientRect();
        const hit = (a, b) => a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
        const clipToScrollStage = (r) => ({
          left: Math.max(r.left, sr.left),
          top: Math.max(r.top, sr.top),
          right: Math.min(r.right, sr.right),
          bottom: Math.min(r.bottom, sr.bottom),
        });
        const targets = [...document.querySelectorAll('.record-map__legend, .rm-hunting-toggle, .record-map__hint')]
          .filter((e) => e.offsetParent !== null && e.getBoundingClientRect().height > 0 && e.getBoundingClientRect().width > 0);
        const overlaps = [];
        for (const t of targets) {
          const vr = clipToScrollStage(t.getBoundingClientRect());
          if (vr.right <= vr.left + 0.5 || vr.bottom <= vr.top + 0.5) continue;
          if (hit(zr, vr)) overlaps.push({ cls: t.className, zr: [zr.left, zr.top, zr.right, zr.bottom], vr: [vr.left, vr.top, vr.right, vr.bottom] });
        }
        const disjoint = sr.bottom <= zr.top + 0.5;
        return { targets: targets.length, disjoint, srBottom: sr.bottom, zrTop: zr.top, overlaps };
      })()`);
      ck(`M3 ${v.name} (${label}): #zoneBgmContainer has 0px visible overlap with legend/toggle/hint`,
        !ov.err && ov.targets >= 2 && ov.disjoint && ov.overlaps.length === 0, JSON.stringify(ov));
    };
    await c.eval(`(()=>{const st=document.getElementById('scrollStage'); if(st) st.scrollTo({top:0,behavior:'instant'}); 0})()`);
    await settle(c);
    await checkLegendClear('top');
    await c.eval(`(()=>{const lg=document.querySelector('.record-map__legend'); if(lg) lg.scrollIntoView({block:'end',behavior:'instant'}); 0})()`);
    await settle(c);
    await checkLegendClear('legend-in-view');
    await c.eval(`(()=>{const st=document.getElementById('scrollStage'); if(st) st.scrollTo({top:st.scrollHeight,behavior:'instant'}); 0})()`);
    await settle(c);
    await checkLegendClear('bottom');
    await c.eval(`(()=>{document.querySelector('.rm-hunting-toggle').scrollIntoView({block:'center',behavior:'instant'}); 0})()`);
    await settle(c);
    const toggleRect = await rect(c, '.rm-hunting-toggle');
    ck(`M3 ${v.name}: .rm-hunting-toggle >=44x44 and topmost`,
      toggleRect && toggleRect.w >= 44 && toggleRect.h >= 44 && toggleRect.hit, JSON.stringify(toggleRect));
    const beforePressed = await c.eval(`document.querySelector('.rm-hunting-toggle').getAttribute('aria-pressed')`);
    await click(c, toggleRect, v.touch);
    await settle(c);
    const afterPressed = await c.eval(`document.querySelector('.rm-hunting-toggle').getAttribute('aria-pressed')`);
    await clickSel(c, '.rm-hunting-toggle', v.touch);
    await settle(c);
    const restoredPressed = await c.eval(`document.querySelector('.rm-hunting-toggle').getAttribute('aria-pressed')`);
    ck(`M3 ${v.name}: clicking .rm-hunting-toggle toggles aria-pressed`,
      beforePressed !== afterPressed && restoredPressed === beforePressed, `${beforePressed}->${afterPressed}->${restoredPressed}`);
    // F-237: the record map can push the link below the fold on a phone; a user scrolls to it.
    await c.eval(`document.getElementById('recordOpenLink').scrollIntoView({block:'center'})`);
    await clickSel(c, '#recordOpenLink', v.touch);
    await waitFor(c, `typeof DATA !== 'undefined' && !!DATA && CURRENT_TAB==='world' && !document.getElementById('recordPage')`, 20000);
    await settle(c);
    o = await c.eval(open);
    ck(`F-219 A6 ${v.name}: clicking "Open in World" opens World with world pill selected`, o.entry === 'World' && o.pill === 'world', JSON.stringify(o));

    for (const gone of ['sim', 'overview', 'nope']) {
      await goto(c, `${BASE}?tab=${gone}`);
      ck(`F-219 A3 ${v.name}: ?tab=${gone} opens Home`, await c.eval(`CURRENT_TAB==='home' && !!document.getElementById('homePage')`), await c.eval('CURRENT_TAB'));
    }
    await waitFor(c, `!!document.querySelector('#homePage [data-kind="district"]')`, 8000);
    const wantCounts = await c.eval(`fetch('/api/record-counts').then(r=>r.json()).then(b=>Object.fromEntries(b.counts.map(x=>[x.kind,String(x.n)])))`);
    for (const kind of ['continent', 'district', 'node']) {
      ck(`F-219 A5 ${v.name}: Home shows the ${kind} count`,
        (await c.eval(`(document.querySelector('#homePage [data-kind="${kind}"] .home-count__n')||{textContent:''}).textContent.trim()`)) === wantCounts[kind], wantCounts[kind]);
    }
    await clickSel(c, '#homePage [data-kind="district"]', v.touch);
    await waitFor(c, `CURRENT_TAB==='world'`, 8000);
    ck(`F-219 A5 ${v.name}: a real click on the district count opens its tab`, await c.eval(`CURRENT_TAB==='world' && !document.getElementById('homePage')`));
    o = await c.eval(open);
    ck(`F-219 A5 ${v.name}: clicking district count highlights World`, o.entry === 'World' && o.pill === 'world', JSON.stringify(o));

    await goto(c, `${BASE}?r=district:nope`);
    await waitFor(c, `!!document.getElementById('recordPage')`, 20000);
    await settle(c);
    ck(`R7f ${v.name}: an unknown record says so and focuses the search box`,
      await c.eval(`document.getElementById('recordPage').textContent.includes('No such record: district:nope') && document.activeElement===document.getElementById('globalSearch')`));
  } catch (e) {
    console.error('SETUP ERROR:', e.message); await c?.kill(); process.exit(e.message === 'CHROME_MISSING' ? 3 : 2);
  }
  await c.kill();
}

// M3 / F-247 L6: landscape-short (812x375) ?tab=studio coverage across mobile:false and mobile:true and all 3 engines
const TH_SEL = '.joy-spatial-shell__hud--top-right button[onclick*="toggleAtlasTheaterMode"]';
for (const mob of [false, true]) {
  let c;
  try {
    c = await launch({ w: 812, h: 375, dpr: mob ? 3 : 1, mobile: mob, touch: mob, url: 'about:blank' });
    await c.send('Page.navigate', { url: `${BASE}?tab=studio&perspective=world-history-and-concept` });
    await waitFor(c, `typeof DATA !== 'undefined' && !!DATA && !!document.getElementById('dedicatedWorldAtlasSvg') && !!document.getElementById('zoneBgmContainer')`, 20000);
    await settle(c);

    const lens = await c.eval(`(()=>{
      const tabsEl = document.querySelector('#joyPersonaLensBar .joy-lens-bar__tabs');
      const trailEl = document.querySelector('#joyPersonaLensBar .joy-lens-bar__trailing');
      const tabs = [...document.querySelectorAll('#joyPersonaLensBar .joy-lens-bar__tab')];
      const rOf = (el) => { if (!el) return null; const r = el.getBoundingClientRect(); return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, w: r.width, h: r.height }; };
      const hit = (a, b) => a && b && a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
      const tr = rOf(tabsEl);
      const tlr = rOf(trailEl);
      const tabRects = tabs.map(rOf);
      const first = tabs[0];
      const fr = first ? first.getBoundingClientRect() : null;
      const topEl = fr && fr.width > 0 && fr.height > 0 ? document.elementFromPoint(fr.left + fr.width / 2, fr.top + fr.height / 2) : null;
      return {
        tabsW: tr ? tr.w : 0,
        tabCount: tabs.length,
        allPositive: tabRects.length === 5 && tabRects.every((x) => x && x.w > 0 && x.h > 0),
        noTrailOverlap: !hit(tr, tlr),
        firstTabHit: !!first && !!topEl && (topEl === first || first.contains(topEl)),
      };
    })()`);
    ck(`M3 L6 812x375 mobile=${mob}: .joy-lens-bar__tabs visible and first persona tab clickable`,
      lens.tabsW > 40 && lens.allPositive && lens.noTrailOverlap && lens.firstTabHit, JSON.stringify(lens));

    for (const eng of ['2d_svg', '2d_ol', '3d_map3d']) {
      if (eng !== '2d_svg') {
        await c.eval(`setAtlasEngineMode('${eng}'); 0`);
        await waitFor(c, `document.querySelector('.joy-spatial-shell')?.getAttribute('data-engine')==='${eng}'`, 10000);
        if (eng === '2d_ol') await waitFor(c, `!!document.querySelector('#atlasOlToolbarPanel button')`, 10000);
        if (eng === '3d_map3d') await waitFor(c, `!!document.querySelector('#atlasMap3dToolbarPanel button')`, 10000);
        await settle(c);
      }
      const st = await c.eval(`(()=>{
        const rOf = (el) => { if (!el) return null; const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') return null; const r = el.getBoundingClientRect(); return (r.width <= 0 || r.height <= 0) ? null : { x: r.left + r.width/2, y: r.top + r.height/2, left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height }; };
        const hit = (a, b) => a && b && a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5;
        const topmost = (el) => { const r = rOf(el); if (!r) return false; const e = document.elementFromPoint(r.x, r.y); return !!e && (e === el || el.contains(e)); };
        const ss = document.getElementById('scrollStage').getBoundingClientRect();
        const zg = document.getElementById('zoneBgmContainer').getBoundingClientRect();
        const cv = document.querySelector('.joy-spatial-shell__canvas').getBoundingClientRect();
        const svg = rOf(document.getElementById('dedicatedWorldAtlasSvg'));
        const lg = rOf(document.querySelector('.atlas-map-legend'));
        const hudBtn = document.getElementById('atlasHudToggleBtn');
        const legBtn = document.getElementById('atlasLegendToggleBtn');
        const sbW = rOf(document.getElementById('studioGoogleScaleBarWidget'));
        const hudTR = rOf(document.querySelector('.joy-spatial-shell__hud--top-right'));
        const thBtnEl = document.querySelector(${JSON.stringify(TH_SEL)});
        const thBtn = rOf(thBtnEl);
        const tb = rOf(document.querySelector('#atlasOlToolbarPanel, #atlasMap3dToolbarPanel'));
        return {
          svgH: svg ? svg.height : 0,
          cvB: cv.bottom, srB: ss.bottom, zrT: zg.top,
          disjoint: ss.bottom <= zg.top + 0.5 && cv.bottom <= ss.bottom + 0.5,
          legCollapsed: !lg,
          hudTop: topmost(hudBtn), legTop: topmost(legBtn),
          hudTRFits: !!hudTR && hudTR.bottom <= cv.bottom + 0.5 && hudTR.right <= cv.right + 0.5,
          thBtn,
          thBtnOk: !!thBtn && thBtn.bottom <= cv.bottom + 0.5 && thBtn.right <= cv.right + 0.5 && topmost(thBtnEl),
          sbClear: !sbW || (!hit(sbW, rOf(hudBtn)) && !hit(sbW, rOf(legBtn)) && !hit(sbW, hudTR) && (!tb || !hit(sbW, tb)))
        };
      })()`);
      ck(`M3 L6 812x375 mobile=${mob} ${eng}: canvas/toggles/scaleBar/right-HUD/collapsed legend fit above #zoneBgmDock`,
        st.disjoint && (eng !== '2d_svg' || st.svgH >= 120) && st.legCollapsed && st.hudTop && st.legTop && st.hudTRFits && st.thBtnOk && st.sbClear, JSON.stringify(st));

      await clickSel(c, '#atlasLegendToggleBtn', mob);
      await settle(c);
      const exp = await c.eval(`(()=>{ const ss = document.getElementById('scrollStage').getBoundingClientRect(); const lg = document.querySelector('.atlas-map-legend'); const lr = lg ? lg.getBoundingClientRect() : null; return { lrB: lr ? lr.bottom : 999, lrH: lr ? lr.height : 0, srB: ss.bottom }; })()`);
      await clickSel(c, '#atlasLegendToggleBtn', mob);
      await settle(c);
      ck(`M3 L6 812x375 mobile=${mob} ${eng}: expanded legend fits inside #scrollStage.bottom`,
        exp.lrH > 0 && exp.lrB <= exp.srB + 0.5, JSON.stringify(exp));

      await clickSel(c, '#atlasHudToggleBtn', mob);
      await waitFor(c, `document.querySelector('.joy-spatial-shell')?.getAttribute('data-hud-hidden')==='false'`, 4000);
      await settle(c);
      const hudExp = await c.eval(`(()=>{
        const rOf = (el) => { if (!el) return null; const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden') return null; const r = el.getBoundingClientRect(); return (r.width <= 0 || r.height <= 0) ? null : { x: r.left + r.width/2, y: r.top + r.height/2, left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height }; };
        const topmost = (el) => { const r = rOf(el); if (!r) return false; const e = document.elementFromPoint(r.x, r.y); return !!e && (e === el || el.contains(e)); };
        const cv = document.querySelector('.joy-spatial-shell__canvas').getBoundingClientRect();
        const hudTL = rOf(document.querySelector('.joy-spatial-shell__hud--top-left'));
        const hudTR = rOf(document.querySelector('.joy-spatial-shell__hud--top-right'));
        const tb = rOf(document.querySelector('#atlasOlToolbarPanel, #atlasMap3dToolbarPanel'));
        return {
          hudTL, hudTRLeft: hudTR ? hudTR.left : 0, cvB: cv.bottom, tbTop: tb ? tb.top : null,
          fitsCanvas: !!hudTL && hudTL.bottom <= cv.bottom + 0.5,
          clearRight: !!hudTL && !!hudTR && hudTL.right <= hudTR.left + 0.5,
          clearToolbar: !tb || (!!hudTL && hudTL.bottom <= tb.top + 0.5),
          togglesTop: topmost(document.getElementById('atlasHudToggleBtn')) && topmost(document.getElementById('atlasLegendToggleBtn'))
        };
      })()`);
      ck(`M3 L6 812x375 mobile=${mob} ${eng}: expanded --top-left HUD clears right-HUD and toolbar`,
        hudExp.fitsCanvas && hudExp.clearRight && hudExp.clearToolbar && hudExp.togglesTop, JSON.stringify(hudExp));
      await clickSel(c, '#atlasHudToggleBtn', mob);
      await waitFor(c, `document.querySelector('.joy-spatial-shell')?.getAttribute('data-hud-hidden')==='true'`, 4000);
      await settle(c);

      await click(c, st.thBtn, mob);
      await waitFor(c, `ATLAS_THEATER_MODE === true`, 4000);
      await settle(c);
      const th = await c.eval(`(()=>{
        const sh = document.querySelector('.joy-spatial-shell').getBoundingClientRect();
        const zg = document.getElementById('zoneBgmContainer');
        const el = document.elementFromPoint(innerWidth/2, innerHeight-10);
        const btn = document.querySelector(${JSON.stringify(TH_SEL)});
        const r = btn ? btn.getBoundingClientRect() : null;
        const cx = r ? r.left + r.width / 2 : 0, cy = r ? r.top + r.height / 2 : 0;
        const topEl = r && r.width > 0 && r.height > 0 ? document.elementFromPoint(cx, cy) : null;
        return {
          w: sh.width, h: sh.height,
          coversDock: !(zg && (el === zg || zg.contains(el))),
          exitBtn: r ? { x: cx, y: cy, left: r.left, top: r.top, right: r.right, bottom: r.bottom, w: r.width, h: r.height } : null,
          exitHit: !!btn && !!topEl && (topEl === btn || btn.contains(topEl))
        };
      })()`);
      ck(`M3 L6 812x375 mobile=${mob} ${eng}: theater mode covers #zoneBgmDock and H3 exit button is clickable`,
        th.w >= 811.5 && th.h >= 374.5 && th.coversDock && !!th.exitBtn && th.exitBtn.w > 0 && th.exitBtn.h > 0 &&
        (!mob || (th.exitBtn.w >= 43.5 && th.exitBtn.h >= 43.5)) &&
        th.exitBtn.left >= 0 && th.exitBtn.top >= 0 && th.exitBtn.right <= 812.5 && th.exitBtn.bottom <= 375.5 && th.exitHit,
        JSON.stringify(th));
      await click(c, th.exitBtn, mob);
      await waitFor(c, `ATLAS_THEATER_MODE === false`, 4000);
      await settle(c);
    }
  } catch (e) {
    console.error('SETUP ERROR:', e.message); await c?.kill(); process.exit(e.message === 'CHROME_MISSING' ? 3 : 2);
  }
  await c.kill();
}
// F-312 / F-313: on the live page the Layers popover counts, the SVG and the step5 underlay all come from the served payload.
{
  let c;
  try {
    c = await launch({ w: 1280, h: 800, dpr: 1, url: 'about:blank' });
    const selectWorldView = async (view) => {
      await clickSel(c, '#worldAtlas [data-wa-menu-btn="view"]', false, 15000);
      await clickSel(c, `#worldAtlas [data-wa-menu="view"] [data-wa-view="${view}"]`, false, 10000);
      await waitFor(c, `!!document.querySelector('#worldAtlas [data-wa-vector-svg]')`, 10000);
      await settle(c);
    };
    for (const view of ['hearthbloom', 'clockwork']) {
      await goto(c, `${BASE}?r=continent:continent-02-clockwork-steppe`);
      await waitFor(c, `!!document.querySelector('#worldAtlas [data-wa-menu-btn="view"]')`, 20000);
      await selectWorldView(view);
      await waitFor(c, `document.querySelector('#worldAtlas').dataset.basemap === 'hybrid'`, 8000);
      await clickSel(c, '#worldAtlas [data-wa-layers-btn]', false, 8000);
      await waitFor(c, `!document.querySelector('#worldAtlas [data-wa-layers-popover]').hidden`, 8000);
      const o = await c.eval(`(async()=>{
        const data = JSON.parse(document.querySelector('[data-wa-data]').textContent);
        const vm = data.realms.flatMap((r) => r.views).find((v) => v.id === ${JSON.stringify(view)}).vector_map;
        const index = await (await fetch('/content/studio/maps/index.json')).json();
        const counts = Object.values(index.continents).find((e) => e.view_id === ${JSON.stringify(view)}).layer_counts;
        const label = (k) => ((document.querySelector('[data-wa-vlayer="' + k + '"] .wa-layer-row__main') || {}).textContent || '').trim();
        const want = { districts: 'Districts', routes: 'Roads', transports: 'Transports', nodes: 'Towns & Nodes' };
        const buttons = Object.fromEntries(Object.entries(want).map(([k, name]) => [k, [label(k), name + ' (' + counts[k] + ')', (vm[k] || []).length]]));
        const transportsDisabled = document.querySelector('[data-wa-vlayer="transports"]')?.getAttribute('aria-disabled') === 'true';
        const svg = document.querySelector('[data-wa-vector-svg]');
        const drawn = { districts: svg.querySelectorAll('[data-vdistrict]').length, routes: svg.querySelectorAll('[data-vroute]').length, nodes: svg.querySelectorAll('[data-vnode]').length };
        const href = (svg.querySelector('image[data-vlayer="underlay"]') || { getAttribute: () => '' }).getAttribute('href') || '';
        const status = href ? (await fetch(href)).status : 0;
        const img = new Image(); img.src = href;
        const naturalWidth = href ? await img.decode().then(() => img.naturalWidth, () => 0) : 0;
        return { buttons, transportsDisabled, drawn, routes: (vm.routes || []).length, href, want: vm.underlay_image, status, naturalWidth };
      })()`);
      ck(`F-312 ${view}: layer buttons equal index.json layer_counts and the live payload`,
        Object.values(o.buttons).every(([got, exp, payload]) => got === exp && exp.endsWith(`(${payload})`)) && o.transportsDisabled, JSON.stringify(o.buttons));
      ck(`F-312 ${view}: SVG draws districts, step4 roads and nodes`, o.drawn.districts > 0 && o.drawn.nodes > 0 && o.drawn.routes > 0 && o.drawn.routes === o.routes, JSON.stringify(o.drawn));
      ck(`F-312 ${view}: underlay is the step5 file, HTTP 200, decodes`,
        o.href === `/${o.want}` && /\/step5\/[^/]+-underlay\.png$/.test(o.href) && !o.href.includes('hearthbloom-vector') && o.status === 200 && o.naturalWidth > 0,
        `${o.href} ${o.status} w=${o.naturalWidth}`);
    }
    await goto(c, `${BASE}?r=continent:continent-02-clockwork-steppe`);
    await waitFor(c, `!!document.querySelector('#worldAtlas [data-wa-menu-btn="view"]')`, 20000);
    await selectWorldView('shattered-halo');
    await clickSel(c, '#worldAtlas [data-wa-layers-btn]', false, 8000);
    await waitFor(c, `!document.querySelector('#worldAtlas [data-wa-layers-popover]').hidden`, 8000);
    const h = await c.eval(`({ svg: !!document.querySelector('[data-wa-vector-svg]'),
      aerialBtn: !!document.querySelector('button[data-wa-basemap="aerial"]'),
      hybridBtn: !!document.querySelector('button[data-wa-basemap="hybrid"]'),
      basemap: document.querySelector('#worldAtlas')?.dataset.basemap || '',
      districts: document.querySelectorAll('[data-wa-vector-svg] [data-vdistrict]').length,
      roads: ((document.querySelector('[data-wa-vlayer="routes"] .wa-layer-row__main') || {}).textContent || '').trim() })`);
    ck('F-312 shattered-halo: vector-only view opens in vector mode, no Aerial/Hybrid toggle',
      h.svg && !h.aerialBtn && !h.hybridBtn && h.basemap === 'vector' && h.districts > 0 && h.roads === 'Roads (0)', JSON.stringify(h));
  } catch (e) {
    console.error('SETUP ERROR (F-312):', e.message); await c?.kill(); process.exit(e.message === 'CHROME_MISSING' ? 3 : 2);
  }
  await c.kill();
}
// F-314: every Evidence drawer shows the server payload's hash and a real canonical path, on desktop and phone.
// ATLAS_EVIDENCE_SHOTS=<dir> also saves the review screenshots.
{
  const SHOTS = process.env.ATLAS_EVIDENCE_SHOTS || '';
  const BAD_PATH = ['', 'N/A', 'unknown', '—'];
  const key = async (c, k, code, vk) => { for (const type of ['keyDown', 'keyUp']) await c.send('Input.dispatchKeyEvent', { type, key: k, code, windowsVirtualKeyCode: vk }); };
  const shot = async (c, name) => {
    if (!SHOTS) return;
    const { mkdirSync, writeFileSync } = await import('node:fs');
    mkdirSync(SHOTS, { recursive: true });
    const { data } = await c.send('Page.captureScreenshot', { format: 'png' });
    writeFileSync(`${SHOTS}/${name}.png`, Buffer.from(data, 'base64'));
  };
  // a drawer shows the payload hash prefix and the payload path, and wide paths do not widen the page
  const drawer = (sel) => `(()=>{const b=document.querySelector(${JSON.stringify(sel)}); if(!b) return {err:'missing ${sel}'};
    const sha=(b.querySelector('.ev-sha--full')||{}).textContent||''; const path=(b.querySelector('[data-ev-path]')||{title:''}).title;
    const r=b.getBoundingClientRect(); return {sha, path, overflowX: document.documentElement.scrollWidth > innerWidth + 1 || r.right > innerWidth + 1 || r.left < -1};})()`;
  const focusRing = (sel) => `(()=>{const e=document.querySelector(${JSON.stringify(sel)}); if(!e) return {err:'missing ${sel}'}; e.focus();
    const cs=getComputedStyle(e); return {fv:e.matches(':focus-visible'), style:cs.outlineStyle, width:parseFloat(cs.outlineWidth)};})()`;
  const ringOk = (f) => !f.err && f.fv && f.style !== 'none' && f.width >= 2;
  const hudOverlap = `(()=>{const hit=(a,b)=>a.left<b.right-0.5&&b.left<a.right-0.5&&a.top<b.bottom-0.5&&b.top<a.bottom-0.5;
    const boxes=[...document.querySelectorAll('#worldAtlas .wa-hud')].filter(e=>e.offsetParent!==null).map(e=>[e.className,e.getBoundingClientRect()]);
    const out=[]; for(let i=0;i<boxes.length;i++) for(let j=i+1;j<boxes.length;j++) if(hit(boxes[i][1],boxes[j][1])) out.push(boxes[i][0]+'<->'+boxes[j][0]); return out;})()`;
  const idx = await (await fetch(`${BASE}api/evidence-index`)).json();
  const firstOf = (kind) => Object.keys(idx.records).find((k) => k.startsWith(`${kind}:`));
  let step = '';
  for (const v of [{ name: 'desktop 1440x900', tag: 'desktop', w: 1440, h: 900, dpr: 1 }, { name: 'phone 375x812', tag: 'phone', w: 375, h: 812, dpr: 2, mobile: true, touch: true }]) {
    let c;
    try {
      c = await launch({ ...v, url: 'about:blank' });
      await goto(c, `${BASE}?r=continent:continent-02-clockwork-steppe`);
      await waitFor(c, `!!document.querySelector('#worldAtlas [data-wa-ev-btn]')`, 20000);
      await settle(c);
      step = 'payload';
      const pay = await c.eval(`(()=>{const d=JSON.parse(document.querySelector('#worldAtlas [data-wa-data]').textContent);
        const r=d.realms.find(r=>r.id===d.default_realm); const vw=r.views.find(x=>x.id===r.default_view); return {id:vw.id, ev:vw.evidence, reg:d.evidenceRegistry};})()`);
      const btn = await c.eval(`(()=>{const b=document.querySelector('#worldAtlas [data-wa-ev-btn]'); const r=b.getBoundingClientRect(); return {sha:b.dataset.evSha, text:b.textContent.replace(/\\s+/g,' ').trim(), w:r.width, h:r.height};})()`);
      ck(`F-314 ${v.name} ${pay.id}: HUD evidence pill carries the payload sha${v.mobile ? ' and is >=44x44' : ' and shows its 8-char prefix'}`,
        pay.ev && pay.ev.status === 'verified' && /^[0-9a-f]{64}$/.test(pay.ev.sha256) && btn.sha === pay.ev.sha256
          && (v.mobile ? btn.w >= 43.5 && btn.h >= 43.5 && btn.text.includes('Map') : btn.text.includes(pay.ev.sha256.slice(0, 8))), JSON.stringify(btn));
      await key(c, 'Shift', 'ShiftLeft', 16);
      const ring = await c.eval(focusRing('#worldAtlas [data-wa-ev-btn]'));
      await clickSel(c, '#worldAtlas [data-wa-ev-btn]', v.touch, 8000);
      await waitFor(c, `!document.querySelector('#waEvidencePopover').hidden`, 5000);
      const pop = await c.eval(drawer('#waEvidencePopover'));
      const excl = await c.eval(`document.querySelector('#waLayersPopover').hidden && document.querySelector('[data-wa-inspector]').hidden`);
      const ov = await c.eval(hudOverlap);
      const copy = await c.eval(`(()=>{const r=document.querySelector('#waEvidencePopover [data-ev-copy]').getBoundingClientRect(); return {w:r.width,h:r.height};})()`);
      ck(`F-314 ${v.name}: #waEvidencePopover shows the payload sha + canonical path, closes Layers/inspector, 0px HUD overlap, no overflow`,
        pop.sha === pay.ev.sha256 && pop.path === pay.ev.canonical_path && !BAD_PATH.includes(pop.path) && excl && ov.length === 0 && !pop.overflowX
          && (!v.mobile || (copy.w >= 43.5 && copy.h >= 43.5)), JSON.stringify({ pop, excl, ov, copy }));
      await key(c, 'Shift', 'ShiftLeft', 16);
      const copyRing = await c.eval(focusRing('#waEvidencePopover [data-ev-copy]'));
      ck(`F-314 ${v.name}: :focus-visible outline on the evidence pill and Copy button`, ringOk(ring) && ringOk(copyRing), JSON.stringify({ ring, copyRing }));
      await shot(c, `world-map-evidence-${v.tag}`);
      await key(c, 'Escape', 'Escape', 27);
      await waitFor(c, `document.querySelector('#waEvidencePopover').hidden`, 5000);
      ck(`F-314 ${v.name}: Esc closes #waEvidencePopover and returns focus to its trigger`,
        await c.eval(`document.activeElement === document.querySelector('#worldAtlas [data-wa-ev-btn]')`));

      step = 'route';
      // route inspector: keyboard-open the first road, then expand its evidence
      await c.eval(`(()=>{const g=document.querySelector('[data-wa-vector-svg] [data-vselect^="route:"]'); g.focus(); 0})()`);
      await key(c, 'Enter', 'Enter', 13);
      await waitFor(c, `!document.querySelector('[data-wa-inspector]').hidden && !!document.querySelector('[data-wa-inspector] details[data-ev-block]')`, 5000);
      const closed = await c.eval(`!document.querySelector('[data-wa-inspector] details[data-ev-block]').open`);
      await key(c, 'Shift', 'ShiftLeft', 16);
      const sumRing = await c.eval(focusRing('[data-wa-inspector] details[data-ev-block] > summary'));
      await c.eval(`document.querySelector('[data-wa-inspector] details[data-ev-block] > summary').scrollIntoView({block:'center'})`);
      await settle(c);
      await clickSel(c, '[data-wa-inspector] details[data-ev-block] > summary', v.touch, 5000);
      const opened = await c.eval(`document.querySelector('[data-wa-inspector] details[data-ev-block]').open`);
      const route = await c.eval(`(()=>{const d=JSON.parse(document.querySelector('#worldAtlas [data-wa-data]').textContent);
        const r=d.realms.find(r=>r.id===d.default_realm); const vw=r.views.find(x=>x.id===r.default_view);
        return (vw.vector_map.routes||[])[0].evidenceRef;})()`);
      const insp = await c.eval(drawer('[data-wa-inspector] details[data-ev-block]'));
      const want = (pay.reg[route.path] || {}).sha256 || '';
      ck(`F-314 ${v.name}: route inspector evidence is collapsed by default, focus-visible, and shows evidenceRegistry[evidenceRef.path]`,
        closed && opened && ringOk(sumRing) && /^[0-9a-f]{64}$/.test(want) && insp.sha === want && insp.path === route.path && !insp.overflowX,
        JSON.stringify({ closed, opened, sumRing, insp, route }));
      await c.eval(`(()=>{const b=document.querySelector('[data-wa-inspector]'); b.scrollTop=b.querySelector('details[data-ev-block]').offsetTop-8; b.scrollIntoView({block:'nearest'}); 0})()`);
      await shot(c, `route-inspector-evidence-${v.tag}`);

      step = 'town';
      // town map visualizer
      await goto(c, `${BASE}?tab=town-visualizer`);
      await waitFor(c, `!!document.querySelector('details[data-ev-town] .ev-sha--full')`, 20000);
      const town = await c.eval(`(async()=>{const id=TOWN_VIZ_STATE.selectedTownId; const b=await (await fetch('/api/town-maps/'+encodeURIComponent(id))).json();
        return {id, ev:b.evidence, dom:${drawer('details[data-ev-town]')}};})()`);
      ck(`F-314 ${v.name}: Town Map Visualizer evidence panel shows the /api/town-maps payload sha + path`,
        town.ev && /^[0-9a-f]{64}$/.test(town.ev.sha256) && town.dom.sha === town.ev.sha256 && town.dom.path === town.ev.canonical_path && !town.dom.overflowX,
        JSON.stringify({ id: town.id, dom: town.dom }));

      step = 'records';
      // record pages: three kinds, two of them empty before F-314
      for (const rk of ['bestiary', 'dungeon', 'district']) {
        const rec = firstOf(rk);
        await goto(c, `${BASE}?r=${encodeURIComponent(rec)}`);
        await waitFor(c, `!!document.querySelector('#recordEvidence .ev-sha--full')`, 15000);
        const got = await c.eval(`(async()=>{const [k,...i]=${JSON.stringify(rec)}.split(':'); const b=await (await fetch('/api/record?kind='+k+'&id='+encodeURIComponent(i.join(':')))).json();
          const jump=document.querySelector('.page-hero__eyebrow [data-ev-jump]');
          return {ev:b.evidence, dom:${drawer('#recordEvidence')}, jump: jump ? jump.dataset.evSha : null};})()`);
        ck(`F-314 ${v.name} record ${rec}: #recordEvidence + jump chip show the /api/record sha and canonical path`,
          got.ev && got.ev.status === 'verified' && got.dom.sha === got.ev.sha256 && got.jump === got.ev.sha256
            && got.dom.path === got.ev.canonical_path && !BAD_PATH.includes(got.dom.path) && !got.dom.overflowX, JSON.stringify({ dom: got.dom, jump: got.jump }));
        if (rk === 'bestiary') {
          await c.eval(`document.getElementById('recordEvidence').scrollIntoView({block:'start'})`);
          await settle(c);
          await shot(c, `record-page-evidence-${v.tag}`);
        }
      }

      step = 'directory';
      // map directory: one badge per card, studio badges carry the indexed sha
      await goto(c, `${BASE}?tab=maps`);
      await waitFor(c, `document.querySelectorAll('.lineage-map-card').length > 0 && !document.querySelector('.ev-badge--loading')`, 15000);
      const dir = await c.eval(`(()=>{const cards=[...document.querySelectorAll('.lineage-map-card')]; const badges=cards.map(cd=>cd.querySelector('.ev-badge[data-ev-dir]'));
        return {cards:cards.length, badges:badges.filter(Boolean).length, sample:badges.filter(Boolean).slice(0,40).map(b=>[b.dataset.evDir,b.dataset.evSha,b.title])};})()`);
      const dirOk = dir.sample.every(([id, sha, title]) => {
        const r = idx.records[`node:${id}`];
        return r ? title === r.path && sha === idx.registry[r.path].sha256 : title === idx.mapDirectoryBenchmark.canonical_path && sha === idx.mapDirectoryBenchmark.sha256;
      });
      ck(`F-314 ${v.name}: every Map Directory card has an evidence badge matching /api/evidence-index`, dir.cards > 0 && dir.badges === dir.cards && dirOk, JSON.stringify({ cards: dir.cards, badges: dir.badges }));
    } catch (e) {
      console.error('SETUP ERROR (F-314):', e.message, '| at', step); await c?.kill(); process.exit(e.message === 'CHROME_MISSING' ? 3 : 2);
    }
    await c.kill();
  }
}
const failed = rows.filter((x) => !x).length;
console.log(`\n${rows.length - failed}/${rows.length} assertions passed`);
process.exit(failed ? 1 : 0);
