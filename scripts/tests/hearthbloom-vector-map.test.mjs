import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import vm from 'node:vm';

const ROOT = resolve(import.meta.dirname, '../..');
const vectorDoc = JSON.parse(readFileSync(resolve(ROOT, 'content/studio/maps/hearthbloom-vector.json'), 'utf8'));
const src = readFileSync(resolve(ROOT, 'scripts/atlas_world_web/frontend/02c_records_search.js'), 'utf8');

function loadRenderer() {
  const ctx = {
    escapeHtml: (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'),
    window: {},
    document: { addEventListener() {}, getElementById() { return null; } },
  };
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  return ctx.renderHearthbloomVectorSvg;
}

test('F-291: renderHearthbloomVectorSvg draws all 11 districts, 18 routes, 3 transports, 43 nodes & metric scale bar', () => {
  const render = loadRenderer();
  const svg = render(vectorDoc, 'content/studio/maps/hearthbloom.webp');
  assert.ok(svg.includes('data-wa-vector-svg'), 'has vector SVG marker');
  assert.ok(svg.includes('data-vlayer="underlay"'), 'has painted underlay layer');
  assert.ok(svg.includes('data-vlayer="compass"'), 'has cartographic compass rose');
  assert.ok(svg.includes('data-vselect="route:0"'), 'routes open Inspector Card on click');
  assert.ok(svg.includes('vector-effect="non-scaling-stroke"'), 'keeps strokes crisp at 400% zoom');
  assert.ok(svg.includes('12×10 km · 1u = 1m') && svg.includes('2 km'), 'includes metric scale bar and cartouche');
  assert.equal((svg.match(/data-vdistrict="/g) || []).length, 11, 'all 11 districts rendered');
  assert.equal((svg.match(/data-vroute="/g) || []).length, 18, 'all 18 routes rendered');
  assert.equal((svg.match(/data-vtransport="/g) || []).length, 3, 'all 3 transports rendered');
  assert.equal((svg.match(/data-vnode="/g) || []).length, 43, 'all 43 nodes rendered');
  assert.equal((svg.match(/data-ventrance="/g) || []).length, 2, 'pilot POI entrances rendered');
  assert.equal((svg.match(/data-vbridge="/g) || []).length, 1, 'pilot stone bridge rendered');
});

test('F-291: renderHearthbloomVectorSvg escapes untrusted strings safely', () => {
  const render = loadRenderer();
  const sample = structuredClone(vectorDoc);
  sample.districts[0].name = 'Bad <script>"x"</script>';
  const svg = render(sample);
  assert.ok(!svg.includes('<script>') && !svg.includes('<SCRIPT>'));
  assert.ok(svg.includes('&lt;SCRIPT&gt;'));
});
