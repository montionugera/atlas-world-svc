import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { execFileSync, spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const ROOT = fileURLToPath(new URL('../..', import.meta.url));
const PIPELINE = resolve(ROOT, 'scripts/continent_step0_3_pipeline.py');
const TOPOLOGY = JSON.parse(readFileSync(resolve(ROOT, 'content/studio/world-topology.json'), 'utf8'));
const CONTINENTS = [
  'continent-01-hearthbloom-basin',
  'continent-02-clockwork-steppe',
  'continent-03-shattered-halo',
  'continent-04-verdant',
  'continent-05-frostbound',
  'continent-06-embercaldera',
  'continent-07-stormtide',
  'continent-08-umbral',
  'continent-09-astral',
];

// Every map here is generated from L0 (world-topology.json + the surface mask) into a tmp dir, twice.
let RUN_A;
let RUN_B;
let STEP03_DIR;
before(() => {
  RUN_A = mkdtempSync(join(tmpdir(), 'step03-a-'));
  RUN_B = mkdtempSync(join(tmpdir(), 'step03-b-'));
  for (const dir of [RUN_A, RUN_B]) execFileSync('python3', [PIPELINE, '--all-surface', '--out-dir', dir], { cwd: ROOT });
  STEP03_DIR = RUN_A;
});
after(() => {
  for (const dir of [RUN_A, RUN_B]) rmSync(dir, { recursive: true, force: true });
});

const ptInPoly = (x, y, poly) => {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi + 1e-12) + xi) {
      inside = !inside;
    }
  }
  return inside;
};

function loadRenderVectorSvg() {
  const src = readFileSync(resolve(ROOT, 'scripts/atlas_world_web/frontend/02c_records_search.js'), 'utf8');
  const ctx = {
    escapeHtml: (s) => String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'),
  };
  vm.createContext(ctx);
  vm.runInContext(src, ctx);
  return ctx.renderHearthbloomVectorSvg;
}

test('Step 0-3 pipeline derives valid, downhill, connected, in-frame maps for all 9 Surface Continents from L0, byte-deterministically', () => {
  const regions = Object.fromEntries(TOPOLOGY.regions.map((r) => [r.id, r]));
  for (const cid of CONTINENTS) {
    const genRaw = readFileSync(resolve(RUN_A, `${cid}-step0-3.json`), 'utf8');
    assert.equal(genRaw, readFileSync(resolve(RUN_B, `${cid}-step0-3.json`), 'utf8'), `${cid} two runs must be byte-identical`);
    const doc = JSON.parse(genRaw);
    assert.equal(doc.schema_version, '3.1.0-step0-3-l0', cid);
    assert.equal(doc.vector_continent_id, cid);
    assert.equal(doc.clip_to_frame, true, cid);
    const [x0, y0, x1, y1] = regions[cid].world_bbox_km;
    const w = doc.frame_km.width_km;
    const h = doc.frame_km.height_km;
    assert.deepEqual([w, h], [Math.round((x1 - x0) * 1e4) / 1e4, Math.round((y1 - y0) * 1e4) / 1e4], `${cid} frame comes from world_bbox_km`);
    for (const key of ['world_overview_sha256', 'topology_sha256', 'surface_mask_sha256']) {
      assert.match(doc[key], /^[0-9a-f]{64}$/, `${cid} top-level ${key}`);
      assert.equal(doc.lineage[key], doc[key], `${cid} lineage.${key} mirrors the top-level key`);
    }
    assert.ok(doc.districts.length > 0, `${cid} must have districts`);
    assert.ok(doc.verification.towns_count > 0, `${cid} must have towns`);
    assert.equal(doc.verification.all_rivers_downhill, true, `${cid} rivers must flow downhill`);
    assert.deepEqual(doc.verification.disconnected_river_mouths, [], `${cid} must have 0 disconnected river mouths`);
    assert.deepEqual(doc.verification.submerged_towns, [], `${cid} must have 0 submerged towns`);
    assert.deepEqual(doc.verification.towns_without_safe_gate, [], `${cid} must have safe gates`);
    const g = doc.verification.world_gates;
    assert.equal(g.false_sea_edge_pct, 0, `${cid} WORLD-01 false sea edge`);
    assert.equal(g.forbidden_islands_count, 0, `${cid} WORLD-01 forbidden islands`);
    assert.equal(g.watershed_drainage_errors, 0, `${cid} WORLD-04 drainage`);
    assert.ok(g.parent_mask_iou === null || g.parent_mask_iou >= 0.8, `${cid} WORLD-02 IoU ${g.parent_mask_iou}`);
    const hasOcean = Object.values(regions[cid].edge_types).includes('ocean');
    assert.equal(doc.verification.land_border_continuity_pct, cid === 'continent-07-stormtide' ? null : 100.0, `${cid} land border continuity (ocean edges: ${hasOcean})`);
    assert.deepEqual(doc.nodes.filter((n) => n.in_water).map((n) => n.id), [], `${cid} must have 0 submerged POIs`);
    assert.equal(doc.verification.frame_overshoot_m, 0.0, cid);
    for (const p of doc.landmass_km) {
      assert.ok(p[0] >= 0 && p[0] <= w && p[1] >= 0 && p[1] <= h, `${cid} landmass out of frame`);
    }
    for (const lake of doc.hydrology.filter((x) => x.kind === 'lake')) {
      assert.ok(Array.isArray(lake.polygon_km) && lake.polygon_km.length >= 12, `${cid} organic lake polygon`);
    }
    const rivers = doc.hydrology.filter((x) => Array.isArray(x.banks_polygon_km));
    assert.ok(rivers.length >= 1, `${cid} variable-width rivers`);
    for (const r of rivers) assert.ok(r.flows_to, `${cid}/${r.id} names its sink`);
  }
});

test('Anti-Clone Cross-Continent Diversity Gate: L0-derived coastlines and lake counts differ across continents', () => {
  const docs = CONTINENTS.map((cid) => JSON.parse(readFileSync(resolve(STEP03_DIR, `${cid}-step0-3.json`), 'utf8')));
  const lakeCounts = docs.map((d) => d.hydrology.filter((x) => x.kind === 'lake').length);
  assert.ok(new Set(lakeCounts).size >= 3, `lake counts must vary across biomes, got ${lakeCounts}`);
  const coastlines = docs.filter((d) => d.vector_continent_id !== 'continent-03-shattered-halo').map((d) => JSON.stringify([d.landmass_km, d.islands_km]));
  assert.equal(new Set(coastlines).size, coastlines.length, 'two continents share a cloned coastline');
});

test('Step 0-3 pipeline rejects unknown continent ID with non-zero exit code', () => {
  const res = spawnSync('python3', [PIPELINE, '--continent', 'continent-99-unknown'], { cwd: ROOT, encoding: 'utf8' });
  assert.equal(res.status, 2);
  assert.match(res.stderr, /unknown continent/i);
});

test('02c_records_search.js renders hbFrameClip, hbLandClip, 2-pass banks_polygon_km, lake polygon_km, and mixed legacy hydrology fallback', () => {
  const renderSvg = loadRenderVectorSvg();
  const hb = JSON.parse(readFileSync(resolve(STEP03_DIR, 'continent-01-hearthbloom-basin-step0-3.json'), 'utf8'));
  hb.hydrology.push({
    id: 'legacy-stream',
    name: 'Legacy Stream',
    kind: 'creek',
    width_m: 18,
    waypoints_km: [[2.0, 2.0], [2.5, 2.5], [3.0, 3.0]],
  });
  const svg = renderSvg(hb, '');
  assert.match(svg, /id="hbFrameClip"/);
  assert.match(svg, /id="hbLandClip"/);
  assert.match(svg, /clip-path="url\(#hbLandClip\)"/);
  assert.match(svg, /Great Central Lake/);
  assert.match(svg, /Legacy Stream/);
});

test('I1 Coast-Hydrology Lock: all 9 continents have meandering rivers (no straight spears) and coast-snapped harbors', () => {
  const distToPoly = (x, y, poly) => {
    let best = Infinity;
    for (let i = 0; i < poly.length; i++) {
      const [x1, y1] = poly[i];
      const [x2, y2] = poly[(i + 1) % poly.length];
      const dx = x2 - x1;
      const dy = y2 - y1;
      const l2 = dx * dx + dy * dy || 1e-12;
      const t = Math.max(0, Math.min(1, ((x - x1) * dx + (y - y1) * dy) / l2));
      best = Math.min(best, Math.hypot(x - (x1 + t * dx), y - (y1 + t * dy)));
    }
    return best;
  };

  for (const cid of CONTINENTS) {
    const doc = JSON.parse(readFileSync(resolve(STEP03_DIR, `${cid}-step0-3.json`), 'utf8'));
    const lm = doc.landmass_km;
    for (const hc of doc.verification.hydrology_checks) {
      assert.ok(hc.sinuosity >= 1.03, `${cid}/${hc.id} ruler-straight river (sinuosity=${hc.sinuosity} < 1.03)`);
    }
    for (const h of doc.hydrology) {
      if (h.banks_polygon_km) {
        const outside = h.banks_polygon_km.filter(([x, y]) => !ptInPoly(x, y, lm) && distToPoly(x, y, lm) > 0.02);
        assert.equal(outside.length, 0, `${cid}/${h.id} has ${outside.length} river bank pts protruding outside landmass`);
      }
    }
    for (const icon of doc.iconic_landmarks || []) {
      if (icon.kind === 'harbor_docks') {
        const dCoast = distToPoly(icon.x_km, icon.y_km, lm);
        assert.ok(dCoast <= 0.06, `${cid}/${icon.id} harbor not snapped to coast (dist=${(dCoast * 1000).toFixed(1)}m)`);
      }
    }
  }
});

test('I5 Supercontinent Continuity Lock: every shared L0 land portal is dry on both sides, zero boxy <12-vertex zones, zero delta blobs', () => {
  const docs = Object.fromEntries(CONTINENTS.map((cid) => [cid, JSON.parse(readFileSync(resolve(STEP03_DIR, `${cid}-step0-3.json`), 'utf8'))]));
  const bbox = Object.fromEntries(TOPOLOGY.regions.map((r) => [r.id, r.world_bbox_km]));
  const landPortals = TOPOLOGY.border_portals.filter((p) => p.travel_mode !== 'sea_ship' && p.continents.every((c) => docs[c]));
  assert.ok(landPortals.length >= 2, 'L0 must define shared land portals between surface continents');
  for (const p of landPortals) {
    for (const cid of p.continents) {
      const [x0, y0, x1, y1] = bbox[cid];
      // The pipeline snaps an L0 portal lying off a region onto its border; clamp the same way, then step inward.
      const px = Math.min(x1, Math.max(x0, p.world_xy_km[0]));
      const py = Math.min(y1, Math.max(y0, p.world_xy_km[1]));
      const cx = (x0 + x1) / 2;
      const cy = (y0 + y1) / 2;
      const len = Math.hypot(cx - px, cy - py);
      const lx = px + ((cx - px) / len) * 0.15 - x0;
      const ly = py + ((cy - py) / len) * 0.15 - y0;
      const doc = docs[cid];
      const dry = [doc.landmass_km, ...doc.islands_km].some((poly) => ptInPoly(lx, ly, poly));
      assert.ok(dry, `${p.id}: ${cid} side is not land 150 m inside the border`);
    }
  }
  for (const doc of Object.values(docs)) {
    for (const z of [...(doc.macro_zones || []), ...(doc.plateau_terraces || [])]) {
      assert.ok((z.poly_km || []).length >= 12, `${doc.vector_continent_id}/${z.id} is boxy (<12 vertices)`);
    }
    assert.equal((doc.delta_islands_km || []).length, 0, `${doc.vector_continent_id} must not have river-blocking delta_islands blobs`);
  }
});
