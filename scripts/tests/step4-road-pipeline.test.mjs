import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { execFileSync, spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const ROOT = resolve(import.meta.dirname, '..', '..');
const PIPELINE = resolve(ROOT, 'scripts/step4_road_pipeline.py');
const COMMITTED = resolve(ROOT, 'content/studio/maps/step4/hearthbloom-step4-pilot-chain.json');

test('Step 4 bounded 2-route connected chain passes guardrail, junction continuity, grade cap, and byte-determinism', () => {
  const tmp = mkdtempSync(join(tmpdir(), 'step4-chain-'));
  try {
    const outPath = resolve(tmp, 'chain.json');
    execFileSync('python3', [PIPELINE, '--out-json', outPath], { cwd: ROOT });
    const genRaw = readFileSync(outPath, 'utf8');
    const committedRaw = readFileSync(COMMITTED, 'utf8');
    assert.equal(genRaw, committedRaw, 'Step 4 2-route chain must be byte-for-byte deterministic');
    const doc = JSON.parse(genRaw);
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
    const br = pilot.bridge_crossings[0];
    assert.ok(br, 'pilot route must have a bridge crossing');
    const brIdx = pilot.waypoints_km.reduce(
      (best, p, i) => (Math.hypot(p[0] - br.x_km, p[1] - br.y_km) < Math.hypot(pilot.waypoints_km[best][0] - br.x_km, pilot.waypoints_km[best][1] - br.y_km) ? i : best),
      0
    );
    assert.ok(brIdx > 0 && pilot.elevation_profile_m[brIdx] >= 50.0, 'bridge deck must sit above riverbed');
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test('Step 4 rejects unknown route_id with non-zero exit code', () => {
  const res = spawnSync('python3', [PIPELINE, '--route-id', 'link-nonexistent'], { cwd: ROOT, encoding: 'utf8' });
  assert.notEqual(res.status, 0);
  assert.match(res.stderr, /Unknown route_id/);
});

test('Step 4 3-continent connected mainland passes 100% routes, 3-tier road hierarchy, 100% land border continuity, and 0m/<=1m border highway seams', () => {
  const step4Dir = resolve(ROOT, 'content/studio/maps/step4');
  const docs = {};
  for (const cid of ['continent-04-verdant', 'continent-01-hearthbloom-basin', 'continent-02-clockwork-steppe']) {
    const doc = JSON.parse(readFileSync(resolve(step4Dir, `${cid}-step4.json`), 'utf8'));
    docs[cid] = doc;
    const v = doc.verification;
    assert.equal(v.guardrail_passed_count, v.routes_count, `${cid}: all routes must pass guardrail`);
    assert.deepEqual(v.failed_routes, [], cid);
    assert.deepEqual(v.unbridged_water_routes, [], cid);
    assert.deepEqual(v.lake_crossing_routes, [], cid);
    assert.deepEqual(v.sea_crossing_routes, [], cid);
    assert.deepEqual(v.broken_junctions, [], cid);
    assert.equal(v.land_border_continuity_pct, 100.0, `${cid}: mainland borders must be 100% land`);
    assert.ok(v.inter_continent_routes_count >= 2, `${cid}: must have >=2 inter-continent highways`);
    assert.ok(v.wilderness_trail_count >= 8, `${cid}: must have D#/H# feeder trails`);
    assert.ok(v.loop_trail_count >= 5, `${cid}: must have inter-zone H#/D# loop trails`);
    assert.equal(v.frame_overshoot_m, 0.0, cid);
    // Spatial Coverage Gate: routes/POIs must cover >= 65% (>= 8/12) of 4x3 walkable mainland sectors
    const covered = new Set();
    for (const r of doc.routes) {
      for (const [x, y] of r.waypoints_km) {
        if (y >= 0.3 && y <= 7.8) {
          const gx = Math.min(3, Math.max(0, Math.floor((x / 12.0) * 4)));
          const gy = Math.min(2, Math.max(0, Math.floor(((y - 0.3) / 7.5) * 3)));
          covered.add(`${gx},${gy}`);
        }
      }
    }
    assert.ok(covered.size >= 8, `${cid}: road spatial coverage ${covered.size}/12 < 8/12 (65% gate)`);
  }
  const seamPairs = [
    ['continent-04-verdant', 'highway-verdant-ne--hearthbloom-nw', 'continent-01-hearthbloom-basin', 'highway-hearthbloom-nw--verdant-ne'],
    ['continent-04-verdant', 'highway-verdant-se--hearthbloom-sw', 'continent-01-hearthbloom-basin', 'highway-hearthbloom-sw--verdant-se'],
    ['continent-01-hearthbloom-basin', 'highway-hearthbloom-ne--clockwork-nw', 'continent-02-clockwork-steppe', 'highway-clockwork-nw--hearthbloom-ne'],
    ['continent-01-hearthbloom-basin', 'highway-hearthbloom-se--clockwork-sw', 'continent-02-clockwork-steppe', 'highway-clockwork-sw--hearthbloom-se'],
  ];
  for (const [ca, raId, cb, rbId] of seamPairs) {
    const ra = docs[ca].routes.find((r) => r.id === raId);
    const rb = docs[cb].routes.find((r) => r.id === rbId);
    assert.ok(ra && rb, `missing seam pair ${raId} <-> ${rbId}`);
    assert.equal(ra.waypoints_km.at(-1)[0], 12.0);
    assert.equal(rb.waypoints_km.at(-1)[0], 0.0);
    assert.equal(ra.waypoints_km.at(-1)[1], rb.waypoints_km.at(-1)[1]);
    assert.ok(Math.abs(ra.elevation_profile_m.at(-1) - rb.elevation_profile_m.at(-1)) <= 1.0, `seam elev gap > 1m on ${raId}`);
  }
});
