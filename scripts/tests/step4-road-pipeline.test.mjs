import test, { before, after } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { execFileSync, spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = fileURLToPath(new URL('../..', import.meta.url));
const PIPELINE = resolve(ROOT, 'scripts/step4_road_pipeline.py');
const STEP03 = resolve(ROOT, 'scripts/continent_step0_3_pipeline.py');
const TOPOLOGY = JSON.parse(readFileSync(resolve(ROOT, 'content/studio/world-topology.json'), 'utf8'));
const SCALE = 100 / (TOPOLOGY.px_per_km ?? 100);
const THREE = ['continent-04-verdant', 'continent-01-hearthbloom-basin', 'continent-02-clockwork-steppe'];

// Step 0-3 and Step 4 are generated from L0 into a tmp dir; nothing under content/ is read back as an expected answer.
let TMP;
let S03;
let S4;
before(() => {
  TMP = mkdtempSync(join(tmpdir(), 'step4-l0-'));
  S03 = resolve(TMP, 'step0-3');
  S4 = resolve(TMP, 'step4');
  execFileSync('python3', [STEP03, '--all-surface', '--out-dir', S03], { cwd: ROOT });
  execFileSync('python3', [PIPELINE, '--three-continents', '--step0-3-dir', S03, '--out-dir', S4], { cwd: ROOT });
});
after(() => rmSync(TMP, { recursive: true, force: true }));

test('Step 4 bounded 2-route connected chain passes guardrail, junction continuity, grade cap, and byte-determinism', () => {
  const runs = ['chain-a.json', 'chain-b.json'].map((name) => {
    const outPath = resolve(TMP, name);
    execFileSync('python3', [PIPELINE, '--step0-3-dir', S03, '--out-json', outPath], { cwd: ROOT });
    return readFileSync(outPath, 'utf8');
  });
  assert.equal(runs[0], runs[1], 'Step 4 2-route chain must be byte-for-byte deterministic');
  const doc = JSON.parse(runs[0]);
  const v = doc.verification;
  assert.equal(v.routes_count, 2);
  assert.equal(v.guardrail_passed_count, 2);
  assert.deepEqual(v.failed_routes, []);
  assert.deepEqual(v.unbridged_water_routes, []);
  assert.equal(v.junction_checks.length, 1);
  assert.deepEqual(v.broken_junctions, []);
  assert.equal(v.junction_checks[0].xy_gap_m, 0.0);
  assert.equal(v.junction_checks[0].elev_gap_m, 0.0);
  assert.ok(v.junction_checks[0].approach_angle_deg >= 15.0, 'junction must not overlap');
  assert.ok(v.max_grade_pct <= 25.0, `max_grade_pct ${v.max_grade_pct} > 25%`);
  assert.equal(v.frame_overshoot_m, 0.0);
  const pilot = doc.routes.find((r) => r.is_pilot);
  const s03 = JSON.parse(readFileSync(resolve(S03, 'continent-01-hearthbloom-basin-step0-3.json'), 'utf8'));
  const maro = s03.nodes.find((n) => n.id === 'town-lantern-hollow');
  assert.deepEqual(pilot.waypoints_km[0], [maro.x_km, maro.y_km], 'pilot starts at Maro Bell');
  for (const br of pilot.bridge_crossings) {
    assert.ok(s03.hydrology.some((h) => h.id === br.hydrology_id), `bridge ${br.id} crosses a live river`);
  }
});

test('Step 4 rejects unknown route_id with non-zero exit code', () => {
  const res = spawnSync('python3', [PIPELINE, '--step0-3-dir', S03, '--route-id', 'link-nonexistent', '--out-json', resolve(TMP, 'x.json')], { cwd: ROOT, encoding: 'utf8' });
  assert.notEqual(res.status, 0);
  assert.match(res.stderr, /Unknown route_id/);
});

test('Step 4 refuses a stale or missing Step 0-3 parent', () => {
  const res = spawnSync('python3', [PIPELINE, '--step0-3-dir', resolve(TMP, 'no-such-dir'), '--out-json', resolve(TMP, 'y.json')], { cwd: ROOT, encoding: 'utf8' });
  assert.equal(res.status, 2);
  assert.match(res.stderr, /missing or stale/);
});

test('Step 4 3-continent mainland: 100% routes, L0 portal highways, lineage, and 0.01 m / 1 m border seams', () => {
  const docs = {};
  for (const cid of THREE) {
    const raw = readFileSync(resolve(S4, `${cid}-step4.json`), 'utf8');
    const doc = JSON.parse(raw);
    docs[cid] = doc;
    const v = doc.verification;
    assert.equal(v.guardrail_passed_count, v.routes_count, `${cid}: all routes must pass guardrail`);
    assert.deepEqual(v.failed_routes, [], cid);
    assert.deepEqual(v.unbridged_water_routes, [], cid);
    assert.deepEqual(v.lake_crossing_routes, [], cid);
    assert.deepEqual(v.sea_crossing_routes, [], cid);
    assert.deepEqual(v.broken_junctions, [], cid);
    const s03Doc = JSON.parse(readFileSync(resolve(S03, `${cid}-step0-3.json`), 'utf8'));
    let bridges = 0;
    for (const r of doc.routes) {
      for (const br of r.bridge_crossings || []) {
        bridges += 1;
        assert.ok(s03Doc.hydrology.some((h) => h.id === br.hydrology_id), `${cid}/${r.id}: bridge ${br.id} crosses a live river`);
        if (cid !== 'continent-01-hearthbloom-basin') continue; // 50 m at 100 px/km is the Hearthbloom basin riverbed floor (scaled with px_per_km); Clockwork's valley sits at ~20-30 m
        const wps = r.waypoints_km;
        const brIdx = wps.reduce((best, p, i) => (Math.hypot(p[0] - br.x_km, p[1] - br.y_km) < Math.hypot(wps[best][0] - br.x_km, wps[best][1] - br.y_km) ? i : best), 0);
        const deckM = r.elevation_profile_m[brIdx];
        const riverbedFloorM = 50.0 * SCALE;
        const lakeZ = s03Doc.hydrology.find((h) => h.id === 'hearthbloom-great-lake')?.surface_z_m;
        assert.ok(deckM >= riverbedFloorM, `${cid}/${r.id}: bridge ${br.id} deck ${deckM} m must sit above riverbed floor ${riverbedFloorM} m`);
        assert.ok(Number.isFinite(lakeZ) && deckM >= lakeZ, `${cid}/${r.id}: bridge ${br.id} deck ${deckM} m must sit above lake surface ${lakeZ} m`);
      }
    }
    if (cid === 'continent-01-hearthbloom-basin') assert.ok(bridges >= 1, 'Hearthbloom must keep at least one bridge');
    assert.equal(v.land_border_continuity_pct, 100.0, `${cid}: mainland borders must be 100% land`);
    const gates = TOPOLOGY.border_portals.filter((p) => p.continents.includes(cid)).length + TOPOLOGY.vertical_anchors.filter((a) => a.surface_region === cid).length;
    assert.equal(v.inter_continent_routes_count, gates, `${cid}: one highway per L0 border portal / vertical anchor`);
    assert.ok(v.wilderness_trail_count >= 8, `${cid}: must have D#/H# feeder trails`);
    assert.ok(v.loop_trail_count >= 5, `${cid}: must have inter-zone H#/D# loop trails`);
    assert.equal(v.frame_overshoot_m, 0.0, cid);
    const s03Sha = createHash('sha256').update(readFileSync(resolve(S03, `${cid}-step0-3.json`))).digest('hex');
    assert.equal(doc.step0_3_sha256, s03Sha, `${cid}: step0_3_sha256 is the parent's bytes`);
    for (const key of ['world_overview_sha256', 'topology_sha256', 'step0_3_sha256']) {
      assert.equal(doc.lineage[key], doc[key], `${cid}: lineage.${key} mirrors the top-level key`);
    }
    // Spatial Coverage Gate: routes must reach >= 8 of 12 (4x3) sectors of the region's own frame.
    const { width_km: w, height_km: h } = doc.frame_km;
    const covered = new Set();
    for (const r of doc.routes) {
      for (const [x, y] of r.waypoints_km) {
        covered.add(`${Math.min(3, Math.floor((x / w) * 4))},${Math.min(2, Math.floor((y / h) * 3))}`);
      }
    }
    assert.ok(covered.size >= 8, `${cid}: road spatial coverage ${covered.size}/12 < 8/12`);
  }
  const ends = {};
  for (const [cid, doc] of Object.entries(docs)) {
    const [x0, y0] = doc.world_bbox_km;
    for (const r of doc.routes.filter((x) => x.portal_id)) {
      const [x, y] = r.waypoints_km.at(-1);
      (ends[r.portal_id] ||= []).push({ cid, xy: [x0 + x, y0 + y], z: r.elevation_profile_m.at(-1) });
    }
  }
  const shared = Object.entries(ends).filter(([, sides]) => sides.length === 2);
  assert.deepEqual(shared.map(([id]) => id).sort(), ['canopy-causeway-crossing', 'kettle-whistle-viaduct']);
  for (const [id, [a, b]] of shared) {
    assert.ok(Math.hypot(a.xy[0] - b.xy[0], a.xy[1] - b.xy[1]) * 1000 <= 0.01, `${id}: XY seam gap`);
    assert.ok(Math.abs(a.z - b.z) <= 1.0, `${id}: seam elevation gap > 1 m`);
  }
});
