import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync, cpSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const GATE = join(ROOT, "scripts/check_content.mjs");

const KEYS = {
  version: 1,
  keys: [
    { id: "mob:aggressive", kind: "character" },
    { id: "mob:balanced", kind: "character" },
    { id: "projectile:arrow", kind: "vfx" },
  ],
};
const MANIFEST = {
  version: 2,
  entries: {
    "mob:aggressive": { scene: "res://a.glb", tier: "bespoke", kind: "character", license: "CC0", source: "internal" },
    "mob:balanced": { scene: "res://b.glb", tier: "seed", kind: "character", license: "CC0", source: "market" },
  },
};

const MOB_TYPES_FIXTURE = { version: 1, mobTypes: ["aggressive", "balanced"] };

// F-031: the runtime spawn table these fixtures pair against. GOOD_MAP declares
// `area-1`, so the default mirrors it — otherwise every map test would trip
// G-SPAWN-PAIR on an unrelated rule. Tests that exercise the pairing rule pass
// their own via fixture({ spawnAreas: ... }).
const SPAWN_AREAS_FIXTURE = {
  version: 1,
  areas: [{ id: "area-1", mobType: "aggressive", count: 2 }],
};

const GOOD_MAP = `---
id: test-map
title: Test Map
world: { width: 100, height: 100 }
playerSpawn: { x: 10, y: 10 }
regions:
  - { id: zone-a, title: Zone A, bounds: { x: 0, y: 0, width: 100, height: 100 } }
mobSpawnAreas:
  - { id: area-1, x: 10, y: 10, width: 20, height: 20, mobType: aggressive, count: 2 }
links: []
---

Body prose.
`;

const GOOD_SHEET = `---
id: mob-aggressive-brute
assetKey: "mob:aggressive"
name: "Ashfang Brute"
role: enemy
status: shipped
tier: bespoke
stats:
  archetype: bruiser
  durability: high
  speed: low
  threat: melee
links:
  story: [faction-ashfang]
---

## Lore

Pack hunter.

## Visual Brief

Bulked Kenney kitbash, ember palette, 1.8u.
`;

function fixture({ sheets = {}, maps = {}, keys = KEYS, manifest = MANIFEST, mobTypes = MOB_TYPES_FIXTURE, spawnAreas = SPAWN_AREAS_FIXTURE } = {}) {
  const dir = mkdtempSync(join(tmpdir(), "content-gate-"));
  mkdirSync(join(dir, "content/characters"), { recursive: true });
  mkdirSync(join(dir, "content/schemas"), { recursive: true });
  cpSync(join(ROOT, "content/schemas/character.schema.json"),
         join(dir, "content/schemas/character.schema.json"));
  for (const [name, body] of Object.entries(sheets))
    writeFileSync(join(dir, "content/characters", name), body);
  if (Object.keys(maps).length) {
    mkdirSync(join(dir, "content/maps"), { recursive: true });
    cpSync(join(ROOT, "content/schemas/map.schema.json"),
           join(dir, "content/schemas/map.schema.json"));
    for (const [name, body] of Object.entries(maps))
      writeFileSync(join(dir, "content/maps", name), body);
  }
  writeFileSync(join(dir, "keys.json"), JSON.stringify(keys));
  writeFileSync(join(dir, "manifest.json"), JSON.stringify(manifest));
  // mobTypes: null = deliberately absent (exercises the hard-FAIL loader path).
  if (mobTypes !== null)
    writeFileSync(join(dir, "mob-types.json"), JSON.stringify(mobTypes));
  // spawnAreas: null = deliberately absent (same hard-FAIL loader discipline).
  if (spawnAreas !== null)
    writeFileSync(join(dir, "spawn-areas.json"), JSON.stringify(spawnAreas));
  return dir;
}

function runGate(dir, extra = []) {
  try {
    const out = execFileSync(process.execPath, [
      GATE,
      "--content-root", join(dir, "content"),
      "--keys", join(dir, "keys.json"),
      "--manifest", join(dir, "manifest.json"),
      // Explicit fixture path — hermeticity: without it the default resolves to
      // the REAL committed artifact and these tests silently track the live
      // server mob set.
      "--mob-types", join(dir, "mob-types.json"),
      "--spawn-areas", join(dir, "spawn-areas.json"),
      ...extra,
    ], { encoding: "utf8" });
    return { code: 0, out };
  } catch (e) {
    return { code: e.status, out: `${e.stdout ?? ""}${e.stderr ?? ""}` };
  }
}

test("valid sheet passes with coverage warn for unsheeted key", () => {
  const dir = fixture({ sheets: { "mob-aggressive-brute.md": GOOD_SHEET } });
  const r = runGate(dir);
  assert.equal(r.code, 0);
  assert.match(r.out, /WARN.*mob:balanced/);
});

test("schema violation is a hard fail", () => {
  const bad = GOOD_SHEET.replace("archetype: bruiser", "archetype: chonker");
  const dir = fixture({ sheets: { "mob-aggressive-brute.md": bad } });
  assert.equal(runGate(dir).code, 1);
});

test("id/filename mismatch is a hard fail", () => {
  const dir = fixture({ sheets: { "wrong-name.md": GOOD_SHEET } });
  assert.equal(runGate(dir).code, 1);
});

test("unknown assetKey is a hard fail", () => {
  const bad = GOOD_SHEET.replace('assetKey: "mob:aggressive"', 'assetKey: "mob:nope"');
  const dir = fixture({ sheets: { "mob-aggressive-brute.md": bad } });
  assert.equal(runGate(dir).code, 1);
});

test("non-character assetKey is a hard fail", () => {
  const bad = GOOD_SHEET.replace('assetKey: "mob:aggressive"', 'assetKey: "projectile:arrow"');
  const dir = fixture({ sheets: { "mob-aggressive-brute.md": bad } });
  assert.equal(runGate(dir).code, 1);
});

test("forged/shipped tier mismatch vs manifest is a hard fail", () => {
  const bad = GOOD_SHEET.replace("tier: bespoke", "tier: seed");
  const dir = fixture({ sheets: { "mob-aggressive-brute.md": bad } });
  assert.equal(runGate(dir).code, 1);
});

test("concept sheet skips manifest cross-check", () => {
  const concept = GOOD_SHEET
    .replace("status: shipped", "status: concept")
    .replace('assetKey: "mob:aggressive"', 'assetKey: "mob:balanced"')
    .replace("id: mob-aggressive-brute", "id: mob-balanced-x")
    .replace("tier: bespoke", "tier: bespoke"); // intent tier differs from manifest seed — allowed at concept
  const dir = fixture({ sheets: { "mob-balanced-x.md": concept, "mob-aggressive-brute.md": GOOD_SHEET } });
  assert.equal(runGate(dir).code, 0);
});

test("missing required heading is a warn, not a fail", () => {
  const noBrief = GOOD_SHEET.replace("## Visual Brief", "## Whatever");
  const dir = fixture({ sheets: { "mob-aggressive-brute.md": noBrief } });
  const r = runGate(dir);
  assert.equal(r.code, 0);
  assert.match(r.out, /WARN.*Visual Brief/);
});

test("--require-complete escalates coverage warns to failure", () => {
  const dir = fixture({ sheets: { "mob-aggressive-brute.md": GOOD_SHEET } });
  assert.equal(runGate(dir, ["--require-complete"]).code, 1);
});

test("underscore-prefixed files are ignored", () => {
  const dir = fixture({ sheets: { "_template.md": "not: [valid", "mob-aggressive-brute.md": GOOD_SHEET } });
  assert.equal(runGate(dir).code, 0);
});

test("CRLF line endings are normalized, not a false failure", () => {
  const crlf = GOOD_SHEET.replace(/\n/g, "\r\n");
  const dir = fixture({ sheets: { "mob-aggressive-brute.md": crlf } });
  assert.equal(runGate(dir).code, 0);
});

// --- F-031: G-SPAWN-PAIR, authored spawn table <-> runtime spawn table -------
// These go through the REAL gate binary, so they cover the WIRING. The pure
// comparison has its own unit tests in spawn-pairing.test.mjs; a green suite
// there would not notice check_content.mjs forgetting to call it.

test("G-SPAWN-PAIR: an authored area with no runtime counterpart is a hard FAIL", () => {
  const dir = fixture({ maps: { "test-map.md": GOOD_MAP }, spawnAreas: { version: 1, areas: [] } });
  const r = runGate(dir);
  assert.equal(r.code, 1);
  assert.match(r.out, /FAIL.*G-SPAWN-PAIR.*area-1.*no runtime counterpart/);
});

test("G-SPAWN-PAIR: a count mismatch is a hard FAIL", () => {
  const dir = fixture({
    maps: { "test-map.md": GOOD_MAP },
    spawnAreas: { version: 1, areas: [{ id: "area-1", mobType: "aggressive", count: 99 }] },
  });
  const r = runGate(dir);
  assert.equal(r.code, 1);
  assert.match(r.out, /FAIL.*G-SPAWN-PAIR.*count differs/);
});

test("G-SPAWN-PAIR: a shape-invalid spawn-areas artifact is one hard FAIL", () => {
  const dir = fixture({ maps: { "test-map.md": GOOD_MAP }, spawnAreas: { version: 1 } });
  const r = runGate(dir);
  assert.equal(r.code, 1);
  assert.match(r.out, /FAIL.*spawn-areas.*shape-invalid/);
});

// --- F-013: map mobType hard-FAIL against mob-types.json ---------------------

test("map with a valid mobType is green", () => {
  const dir = fixture({ maps: { "test-map.md": GOOD_MAP } });
  const r = runGate(dir);
  assert.equal(r.code, 0);
  assert.doesNotMatch(r.out, /FAIL/);
});

test("map with a typo'd mobType is a hard fail naming file, area, and valid ids", () => {
  const bad = GOOD_MAP.replace("mobType: aggressive", "mobType: agressive");
  const dir = fixture({ maps: { "test-map.md": bad } });
  const r = runGate(dir);
  assert.equal(r.code, 1);
  assert.match(r.out, /FAIL.*maps\/test-map\.md: mobType "agressive" \(area "area-1"\) is not a server mob id \(valid: aggressive, balanced\)/);
});

test("missing mob-types.json is a single hard fail; mob checks are skipped", () => {
  const dir = fixture({ maps: { "test-map.md": GOOD_MAP }, mobTypes: null });
  const r = runGate(dir);
  assert.equal(r.code, 1);
  assert.match(r.out, /FAIL.*mob-types: cannot read\/parse/);
  assert.match(r.out, /0 nodes, 1 failures/);
});

test("shape-invalid mob-types.json is a single hard fail", () => {
  const dir = fixture({ maps: { "test-map.md": GOOD_MAP }, mobTypes: { version: 1, mobTypes: "nope" } });
  const r = runGate(dir);
  assert.equal(r.code, 1);
  assert.match(r.out, /FAIL.*mob-types.*shape-invalid/);
  assert.match(r.out, /0 nodes, 1 failures/);
});

test("mob-types.json parsing to a JSON-falsy value (literal null) is a single hard fail, not a silent skip", () => {
  // JSON.parse("null") succeeds, so readJson records no failure — the loader
  // must still FAIL shape-invalid rather than silently skipping mob checks.
  const dir = fixture({ maps: { "test-map.md": GOOD_MAP }, mobTypes: null });
  writeFileSync(join(dir, "mob-types.json"), "null");
  const r = runGate(dir);
  assert.equal(r.code, 1);
  assert.match(r.out, /FAIL.*mob-types.*shape-invalid/);
  assert.match(r.out, /0 nodes, 1 failures/);
});

// F-358: route-vs-obstacle gate over v3 content/maps/*.json. Route runs along
// x=0 (centred coords), width 4 => half-width 2. Obstacles are authored in
// [0..100], so min_x 52 is centred x=2, i.e. exactly touching the road edge.
function routeMap({ obstacles = [], props = [], mapId = "route-test" } = {}) {
  return JSON.stringify({
    version: 3, mapId, width: 100, height: 100,
    routes: [{ id: "main-road", width: 4, points: [[0, -20], [0, 20]] }],
    staticObstacles: obstacles,
    props,
  });
}
const box = (id, minX) => ({ id, min_x: minX, min_y: 40, max_x: minX + 2, max_y: 60 });
const prop = (x, extra = {}) => ({ id: "pillar", x, y: 0, z: 0, scale: 1, colliderHalfExtent: 1, ...extra });
const runRoute = (doc) => runGate(fixture({ maps: { "route-test.json": doc } }));

test("route gate: clean map with a +0.10 m margin passes", () => {
  const r = runRoute(routeMap({ obstacles: [box("tight", 52.1)], props: [prop(3)] }));
  assert.equal(r.code, 0, r.out);
});

test("route gate: obstacle penetrating the road fails naming map, route, obstacle and depth", () => {
  const r = runRoute(routeMap({ obstacles: [box("wall", 51.8)] }));
  assert.equal(r.code, 1);
  assert.match(r.out, /route "main-road" overlaps obstacle:wall — penetration 0\.200 m/);
  assert.match(r.out, /maps\/route-test\.json/);
});

test("route gate: obstacle straddling the segment fails with clearance 0", () => {
  const r = runRoute(routeMap({ obstacles: [{ id: "across", min_x: 40, min_y: 45, max_x: 60, max_y: 55 }] }));
  assert.equal(r.code, 1);
  assert.match(r.out, /obstacle:across — penetration 2\.000 m \(clearance 0\.000 m/);
});

test("route gate: blocking prop uses the runtime 0.72 collider and fails on overlap", () => {
  const r = runRoute(routeMap({ props: [prop(2.5)] }));
  assert.equal(r.code, 1);
  assert.match(r.out, /prop:pillar — penetration 0\.220 m/);
});

test("route gate: blocksMovement:false prop on the road passes", () => {
  const r = runRoute(routeMap({ props: [prop(0, { blocksMovement: false })] }));
  assert.equal(r.code, 0, r.out);
});

test("route gate: a waiver that no longer reproduces fails as stale", () => {
  const r = runRoute(routeMap({ mapId: "alderlow-head" }));
  assert.equal(r.code, 1);
  assert.match(r.out, /route-obstacle waiver is stale .*alderlow-head\|alderlow_head_main_trunk_road\|/);
});
