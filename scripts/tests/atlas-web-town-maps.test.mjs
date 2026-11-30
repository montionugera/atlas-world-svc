import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  cpSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../..",
);
const TOWNS = "game-client/assets/data/towns";

const townMaps = (repoRoot, expr) => {
  const code = `
import json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from atlas_world_web.town_maps import list_town_maps, load_town_map
root = Path(${JSON.stringify(repoRoot)})
print(json.dumps(${expr}))`;
  const r = spawnSync("python3", ["-c", code], { cwd: ROOT, encoding: "utf8" });
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};

const [list, town, slice, v2] = townMaps(
  ROOT,
  `[list_town_maps(root), load_town_map("maro_bell_v3_town", root), load_town_map("maro_bell_v3_slice", root), load_town_map("maro_bell_v2", root)]`,
);
const source = (name) =>
  JSON.parse(readFileSync(path.join(ROOT, TOWNS, name), "utf8"));
const meta = (id) => list.find((t) => t.id === id);

const isPolygon = (poly) =>
  Array.isArray(poly) &&
  poly.length >= 3 &&
  poly.every(
    (pt) =>
      Array.isArray(pt) &&
      pt.length === 2 &&
      pt.every((n) => typeof n === "number" && Number.isFinite(n)),
  );

test("list puts maro_bell_v3_town first and keeps the slice and v2", () => {
  const ids = list.map((t) => t.id);
  assert.equal(ids[0], "maro_bell_v3_town");
  assert.ok(ids.includes("maro_bell_v3_slice"));
  assert.ok(ids.includes("maro_bell_v2"));
  assert.ok(ids.every((id) => !id.includes(".")), ids.join(","));
});

test("v3 town counts come from the plan and the baked file", () => {
  assert.deepEqual(
    {
      building_lots: 55,
      paving_zones: 56,
      stairs: 8,
      districts: 6,
      landmarks: 4,
      garden_beds: 5,
      garden_trees: 8,
    },
    Object.fromEntries(
      Object.entries(meta("maro_bell_v3_town").counts).filter(([k]) =>
        [
          "building_lots",
          "paving_zones",
          "stairs",
          "districts",
          "landmarks",
          "garden_beds",
          "garden_trees",
        ].includes(k),
      ),
    ),
  );
});

test("v3 town bounds enclose every baked solid top and every water point", () => {
  const b = meta("maro_bell_v3_town").bounds_m;
  assert.notDeepEqual(b, { x0: -90, x1: 90, z0: -90, z1: 95 });
  assert.ok(b.x1 >= 108 && b.z1 >= 115.18, JSON.stringify(b));
  const baked = source("maro_bell_v3_town.baked.json");
  const pts = [
    ...baked.solids.flatMap((s) => s.top.map((p) => [p[0], p[2]])),
    ...source("maro_bell_v3_town.json").water.flatMap((w) => w.polygon),
  ];
  for (const [x, z] of pts)
    assert.ok(
      x >= b.x0 && x <= b.x1 && z >= b.z0 && z <= b.z1,
      `${x},${z} outside`,
    );
});

test("v3 town detail keeps the raw plan and derives drawable keys", () => {
  assert.deepEqual(town.plan, source("maro_bell_v3_town.json"));
  for (const key of ["nodes", "roads", "courts", "masses"])
    assert.deepEqual(town.spec[key], town.plan[key]);
  for (const key of ["paving_zones", "building_lots", "garden_beds"])
    for (const item of town.spec[key])
      assert.ok(isPolygon(item.polygon), `${key} ${item.id}`);
  for (const w of town.spec.terrace_walls)
    assert.ok(isPolygon(w.points), w.id);
  assert.equal(town.spec.player_spawn.x, -39.5);
  assert.equal(town.spec.player_spawn.z, 88.5);
  assert.equal(town.spec.stale_baked, false);
  assert.equal(town.spec.baked_missing, undefined);
  const zone = town.spec.paving_zones.find(
    (p) => p.id === "forecourt_approach",
  );
  assert.match(zone.summary, /road n_outer_gate→n_bridge_south · w 7\.4/);
  assert.deepEqual(town.spec.water, town.plan.water);
  assert.equal(town.spec.water.length, 3);
  for (const w of town.spec.water) assert.ok(isPolygon(w.polygon), w.id);
});

test("v3 town draws baked wall and gate tower masses as city walls", () => {
  assert.equal(town.spec.city_walls.length, 20);
  assert.ok(
    town.spec.city_walls.some((w) => w.id === "mass__Wall_South_Main_E"),
  );
  for (const w of town.spec.city_walls) assert.ok(isPolygon(w.points), w.id);
});

test("v3 trees stand on their bed top and ramps carry their kind", () => {
  const tree = town.spec.garden_trees.find((t) => t.id === "tree_1_a");
  assert.equal(tree.y, 5.294);
  const ramp = town.spec.stairs.find((s) => s.id === "bridge_south_main");
  assert.equal(ramp.kind, "ramp");
  assert.equal("steps" in ramp, false);
  assert.ok(town.spec.stairs.some((s) => s.kind === "stair" && s.steps > 0));
});

test("v3 slice stays listed with no districts", () => {
  const counts = meta("maro_bell_v3_slice").counts;
  assert.equal(counts.districts, 0);
  assert.equal(counts.building_lots, 7);
  assert.equal(counts.landmarks, 2);
  assert.equal(slice.spec.stale_baked, false);
});

test("a changed plan is flagged stale and a missing bake keeps the town listed", (t) => {
  const tmp = mkdtempSync(path.join(os.tmpdir(), "town-maps-"));
  t.after(() => rmSync(tmp, { recursive: true, force: true }));
  const towns = path.join(tmp, TOWNS);
  cpSync(path.join(ROOT, TOWNS), towns, { recursive: true });
  const planPath = path.join(towns, "maro_bell_v3_town.json");
  const plan = JSON.parse(readFileSync(planPath, "utf8"));
  plan.levels.citadel += 1;
  writeFileSync(planPath, JSON.stringify(plan));
  const stale = townMaps(tmp, `load_town_map("maro_bell_v3_town", root)`);
  assert.equal(stale.spec.stale_baked, true);

  rmSync(path.join(towns, "maro_bell_v3_town.baked.json"));
  const [missingList, missing] = townMaps(
    tmp,
    `[list_town_maps(root), load_town_map("maro_bell_v3_town", root)]`,
  );
  const row = missingList.find((x) => x.id === "maro_bell_v3_town");
  assert.ok(row, "town still listed");
  assert.equal(row.counts.building_lots, 55);
  assert.equal(missing.spec.baked_missing, true);
});

test("a broken v3 plan or bake never takes the other towns down", (t) => {
  const tmp = mkdtempSync(path.join(os.tmpdir(), "town-maps-"));
  t.after(() => rmSync(tmp, { recursive: true, force: true }));
  const towns = path.join(tmp, TOWNS);
  cpSync(path.join(ROOT, TOWNS), towns, { recursive: true });
  writeFileSync(
    path.join(towns, "maro_bell_v3_town.baked.json"),
    JSON.stringify({
      plan_sha: "x",
      solids: [{ id: "a", kind: "walk", top: [[0, 0, 0], [1, 0, 0], [1, 0, 1]] }],
    }),
  );
  const slicePath = path.join(towns, "maro_bell_v3_slice.json");
  const slicePlan = JSON.parse(readFileSync(slicePath, "utf8"));
  slicePlan.gates[0].node = "n_typo";
  writeFileSync(slicePath, JSON.stringify(slicePlan));
  const [rows, badBake, badPlan] = townMaps(
    tmp,
    `[list_town_maps(root), load_town_map("maro_bell_v3_town", root), load_town_map("maro_bell_v3_slice", root)]`,
  );
  const ids = rows.map((x) => x.id);
  assert.ok(ids.includes("maro_bell_v2"), ids.join(","));
  assert.ok(ids.includes("maro_bell_v3_town"), ids.join(","));
  assert.equal(ids.includes("maro_bell_v3_slice"), false);
  assert.equal(badBake.spec.baked_invalid, true);
  assert.equal(badBake.spec.building_lots.length, 55);
  assert.equal(badPlan, null);
});

test("v2 passes through unchanged", () => {
  assert.deepEqual(v2.spec, source("maro_bell_v2.json"));
  assert.ok(v2.spec.building_lots.every((lot) => !("polygon" in lot)));
  assert.equal("stale_baked" in v2.spec, false);
  const counts = meta("maro_bell_v2").counts;
  assert.equal(counts.building_lots, 56);
  assert.equal(counts.paving_zones, 6);
});
