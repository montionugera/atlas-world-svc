import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const ROOT = fileURLToPath(new URL('../..', import.meta.url));
const src = readFileSync(resolve(ROOT, 'scripts/atlas_world_web/frontend/02c_records_search.js'), 'utf8');
// ATLAS_STUDIO_DIR (as records.py reads it) lets this suite run on a generated studio tree, not only the live one.
const STUDIO = process.env.ATLAS_STUDIO_DIR || resolve(ROOT, 'content/studio');
const index = JSON.parse(readFileSync(resolve(STUDIO, 'maps/index.json'), 'utf8'));

function surfaceViews() {
  const code = 'import json; from scripts.atlas_world_web import records;'
    + 'cfg = records._world_atlas_cfg(records._studio_dir());'
    + 'print(json.dumps(next(r for r in cfg["realms"] if r["id"] == "surface")["views"]))';
  const r = spawnSync('python3', ['-c', code], { cwd: ROOT, encoding: 'utf8', maxBuffer: 64 << 20 });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
}

function loadFrontend() {
  const ctx = {
    escapeHtml: (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'),
    window: {},
    document: { addEventListener() {}, getElementById() { return null; } },
  };
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  return ctx;
}

const views = surfaceViews();
const hearthbloom = views.find((v) => v.id === index.continents['continent-01-hearthbloom-basin'].view_id);

test('F-312 / F-313: Hearthbloom vector SVG draws every district, step4 road with 3-tier LOD, node, entrance and bridge without colliding in-SVG compass', () => {
  const vmap = hearthbloom.vector_map;
  const counts = index.continents['continent-01-hearthbloom-basin'].layer_counts;
  const ctx = loadFrontend();
  const svg = ctx.renderHearthbloomVectorSvg(vmap, hearthbloom.image);
  assert.ok(svg.includes('data-wa-vector-svg'));
  assert.ok(!svg.includes('data-vlayer="compass"'), 'colliding in-SVG compass rose is retired in favor of HUD North arrow');
  assert.ok(svg.includes(`data-vlayer="underlay" href="/${vmap.underlay_image}"`), 'step5 underlay is the SVG underlay');
  assert.ok(svg.includes('data-vselect="route:0"'), 'routes open Inspector Card on click');
  assert.ok(svg.includes('vector-effect="non-scaling-stroke"'), 'keeps strokes crisp at 400% zoom');
  assert.ok(!svg.includes('NaN'), 'step4 routes without walk_minutes still label a number');
  assert.equal((svg.match(/data-vdistrict="/g) || []).length, counts.districts);
  assert.equal((svg.match(/data-vroute="/g) || []).length, counts.routes);
  assert.equal((svg.match(/data-vtransport="/g) || []).length, counts.transports);
  assert.equal((svg.match(/data-vnode="/g) || []).length, counts.nodes);
  const primaryN = (svg.match(/data-route-tier="primary"/g) || []).length;
  const secondaryN = (svg.match(/data-route-tier="secondary"/g) || []).length;
  const footpathN = (svg.match(/data-route-tier="footpath"/g) || []).length;
  assert.equal(primaryN + secondaryN + footpathN, counts.routes, '3-tier routes partition all step4 routes');
  assert.ok(primaryN > 0 && secondaryN > 0 && footpathN > 0, 'all 3 road tiers populated for Hearthbloom');
  const entrances = vmap.nodes.flatMap((n) => n.entrances || []).length;
  const bridges = vmap.routes.flatMap((r) => r.bridge_crossings || []).length;
  assert.equal((svg.match(/data-ventrance="/g) || []).length, entrances);
  assert.equal((svg.match(/data-vbridge="/g) || []).length, bridges);
  assert.ok(counts.routes > 18 && bridges > 0, 'step4 roads, not the retired 18-road v1 map');
});

test('F-312 / F-313: collapsible Layers popover shows live payload counts, disabled empty states, HUD North arrow, and 3-state base switch', () => {
  const ctx = loadFrontend();
  const entries = Object.values(index.continents);
  assert.equal(views.filter((x) => x.vector_map).length, entries.length, 'every index continent has a vector view');
  for (const e of entries) {
    const v = views.find((x) => x.id === e.view_id);
    const html = ctx.renderGodscarOpenMapView(v, 'surface', false, 'hybrid');
    assert.ok(html.includes('data-wa-layers-popover') && html.includes('data-wa-compass'), `${v.id} has Layers popover + HUD North arrow`);
    assert.ok(html.includes('data-wa-scalebar'), `${v.id} has HUD scalebar`);
    for (const [k, label] of [['districts', 'Districts'], ['routes', 'Roads'], ['transports', 'Transports'], ['nodes', 'Towns &amp; Nodes']]) {
      assert.ok(html.includes(`data-wa-vlayer="${k}"`) && html.includes(`${label} (${e.layer_counts[k]})`), `${v.id} ${label} (${e.layer_counts[k]})`);
    }
    if (e.layer_counts.transports === 0) {
      assert.match(html, /data-wa-vlayer="transports"[^>]*aria-disabled="true"/, `${v.id} Transports (0) marked aria-disabled`);
    }
  }
  const hbDefault = ctx.renderGodscarOpenMapView(hearthbloom, 'surface', false);
  assert.match(hbDefault, /data-wa-basemap="hybrid" aria-pressed="true"/, 'Hearthbloom defaults to Hybrid when Step 5 exists');
  assert.ok(hbDefault.includes('data-wa-basemap="aerial"') && hbDefault.includes('data-wa-basemap="vector"'), 'all 3 base map modes available');
});

test('F-312 / F-313: a view with a vector map but no painted art opens in vector mode with no Aerial/Hybrid toggles', () => {
  const halo = views.find((v) => v.id === index.continents['continent-03-shattered-halo'].view_id);
  assert.ok(halo && !halo.image && halo.vector_map);
  const html = loadFrontend().renderGodscarOpenMapView(halo, 'surface', false);
  assert.ok(html.includes('data-wa-vector-svg') && html.includes('data-wa-layers-popover'));
  assert.ok(!html.includes('data-wa-basemap="aerial"') && !html.includes('data-wa-basemap="hybrid"') && !html.includes('wa-stage__img'));
  assert.ok(html.includes('Roads (0)') && html.includes('Districts (12)'));
});

test('F-291: renderHearthbloomVectorSvg escapes untrusted strings safely', () => {
  const sample = structuredClone(hearthbloom.vector_map);
  sample.districts[0].name = 'Bad <script>"x"</script>';
  const svg = loadFrontend().renderHearthbloomVectorSvg(sample);
  assert.ok(!svg.includes('<script>') && !svg.includes('<SCRIPT>'));
  assert.ok(svg.includes('&lt;SCRIPT&gt;'));
});

test('F-312: the World tab shows the load error, never a substitute map', async () => {
  const ctx = loadFrontend();
  ctx.renderWorldAtlas = () => 'FALLBACK-MAP';
  vm.runInContext('var CURRENT_TAB = "world"; CURRENT_RECORD = "";', ctx);
  const main = { innerHTML: '' };
  ctx.fetch = async () => ({ status: 500, json: async () => ({ ok: false, error: 'Record data is broken (JSONDecodeError): <x>' }) });
  await ctx.mountGodscarWorldTab(main);
  assert.ok(main.innerHTML.includes('role="alert"') && main.innerHTML.includes('Record data is broken') && main.innerHTML.includes('&lt;x&gt;'));
  assert.ok(!main.innerHTML.includes('FALLBACK-MAP'));
  ctx.fetch = async () => { throw new Error('offline'); };
  await ctx.mountGodscarWorldTab(main);
  assert.ok(main.innerHTML.includes('role="alert"') && main.innerHTML.includes('offline') && !main.innerHTML.includes('FALLBACK-MAP'));
});
