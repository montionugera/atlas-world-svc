import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const read = (path) => JSON.parse(readFileSync(join(ROOT, path), "utf8"));
const law = read(
  "content/studio/world_history_and_concept.json",
).character_scale_law;
const walkable = read("content/mapkit/walkable-contract.json").scale;

test("avatar height and doorway agree with the character scale law", () => {
  assert.equal(walkable.avatarHeightM, law.reference_height_meters);
  assert.ok(
    walkable.doorwayClearMinM >= Math.max(...Object.values(law.race_heights_m)),
  );
});

test("stair riser and grass height agree with the walkable contract", () => {
  assert.equal(
    law.environment_metrics.max_stair_riser_meters,
    walkable.stairRiserM.max,
  );
  assert.equal(
    law.environment_metrics.max_grass_height_meters,
    walkable.grassBladeM.maxHeight,
  );
  assert.equal(walkable.stairRiserM.max, 0.22);
  assert.equal(walkable.grassBladeM.maxHeight, 0.22);
});

test("contracts bundle manifest is fresh", () => {
  const run = spawnSync(
    process.execPath,
    ["scripts/generate_contracts_bundle.mjs", "--check"],
    {
      cwd: ROOT,
      encoding: "utf8",
    },
  );
  assert.equal(run.status, 0, run.stderr);
});
