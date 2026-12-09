import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const FORGE = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const REPO = path.resolve(FORGE, "../..");
const law = JSON.parse(
  readFileSync(
    path.join(REPO, "content/studio/world_history_and_concept.json"),
    "utf8",
  ),
).character_scale_law;
const forge = JSON.parse(
  readFileSync(path.join(FORGE, "forge.config.json"), "utf8"),
);
const scripts = readdirSync(path.join(FORGE, "scripts"))
  .filter((f) => f.endsWith(".py"))
  .map((f) => [f, readFileSync(path.join(FORGE, "scripts", f), "utf8")]);

const BANNED = [
  /default\s*=\s*0\.94\b/,
  /"height_meters"\s*:\s*0\.94\b/,
  /BODY_TOP_M\s*=\s*1\.10\b/,
];

test("no builder script hardcodes a deprecated player height", () => {
  const hits = scripts.flatMap(([f, src]) =>
    BANNED.filter((re) => re.test(src)).map((re) => `${f}: ${re}`),
  );
  assert.deepEqual(hits, []);
});

test("playerScaleAnchor mirrors character_scale_law", () => {
  const a = forge.playerScaleAnchor;
  assert.equal(a.archetype, "slim_adventurer");
  assert.deepEqual(a.heightRangeM, law.height_range_meters);
  assert.equal(a.targetHeightM, law.reference_height_meters);
});

test("mvpBoss floor is the scale-law boss minimum", () => {
  assert.equal(
    forge.kinds.mvpBoss.heightRange[0],
    law.boss_scale_law.min_height_meters,
  );
});

test("playable kinds span the law, floored only by the transitional validator floor", () => {
  const floor = forge.playerScaleAnchor.transitionalValidatorFloorM;
  assert.ok(floor <= law.height_range_meters[0]);
  for (const kind of ["pipelineCharacter", "h1Vrm"]) {
    assert.deepEqual(
      forge.kinds[kind].heightRange,
      [floor, law.height_range_meters[1]],
      kind,
    );
  }
  assert.equal(forge.kinds.chibiPlayer, undefined);
});
