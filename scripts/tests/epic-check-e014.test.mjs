// F-337: check_e014 asserts the 7 E-014 Slice 3 pilot entries stay pinned pull-only, then runs every gate.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const SCRIPT = join(ROOT, "scripts/epic-check.sh");
const MANIFEST = join(ROOT, "game-client/assets/manifest.json");

function check(manifestPath) {
  return spawnSync("bash", [SCRIPT, "E-014-manifest", manifestPath], {
    encoding: "utf8",
  });
}

function mutated(fn) {
  const m = JSON.parse(readFileSync(MANIFEST, "utf8"));
  fn(m.entries);
  const dir = mkdtempSync(join(tmpdir(), "e014-"));
  try {
    writeFileSync(join(dir, "manifest.json"), JSON.stringify(m));
    return check(join(dir, "manifest.json"));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

function assertFails(r, pattern) {
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stderr, pattern);
}

test("the committed manifest pins all 7 pilot entries", () => {
  const r = check(MANIFEST);
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /7 pilot entries pinned pull-only/);
});

test("a missing pilot entry fails", () => {
  assertFails(
    mutated((e) => delete e["mob:frost_wolf_raid"]),
    /mob:frost_wolf_raid: missing/,
  );
});

test("a wrong kind fails", () => {
  assertFails(
    mutated((e) => (e["npc:vivi_h1"].kind = "pipelineCharacter")),
    /npc:vivi_h1: kind pipelineCharacter != h1Vrm/,
  );
  assertFails(
    mutated((e) => (e["mob:hobgoblin_h3"].kind = "creature")),
    /mob:hobgoblin_h3: kind creature != humanoidMob/,
  );
});

test("a malformed sha256 fails", () => {
  assertFails(
    mutated((e) => (e["mob:frost_wolf_mvp"].pull.sha256 = "ABC")),
    /mob:frost_wolf_mvp: pull.sha256 ABC is not 64 lowercase hex/,
  );
});

test("a scene that does not match the pinned sha fails", () => {
  assertFails(
    mutated(
      (e) =>
        (e["mob:frost_wolf_elite"].scene =
          "res://assets/mobs/frost_wolf_elite.glb"),
    ),
    /mob:frost_wolf_elite: scene res:\/\/assets\/mobs\/frost_wolf_elite.glb != res:\/\/studio-cache\//,
  );
});

test("a non studio-private license or non asset-studio pull fails", () => {
  assertFails(
    mutated((e) => (e["mob:frost_wolf_normal"].license = "CC0")),
    /mob:frost_wolf_normal: license CC0 != studio-private/,
  );
  assertFails(
    mutated((e) => (e["mob:frost_wolf_minion"].pull.from = "git")),
    /mob:frost_wolf_minion: pull is not an asset-studio record/,
  );
});

test("two pilot entries pinning the same bytes fail", () => {
  assertFails(
    mutated((e) => {
      e["mob:frost_wolf_minion"].pull.sha256 =
        e["mob:frost_wolf_normal"].pull.sha256;
      e["mob:frost_wolf_minion"].scene = e["mob:frost_wolf_normal"].scene;
    }),
    /mob:frost_wolf_minion: pull.sha256 collides with mob:frost_wolf_normal/,
  );
});

test("check_e014 has no fail-closed stub and runs every gate in order", () => {
  const src = readFileSync(SCRIPT, "utf8");
  const body = src.slice(
    src.indexOf("check_e014() {"),
    src.indexOf("\n}\n", src.indexOf("check_e014() {")),
  );
  const lines = body.split("\n").filter((l) => !/^\s*#/.test(l));
  assert.doesNotMatch(lines.join("\n"), /fail-closed/);
  const at = (g) => lines.findIndex((l) => l.includes(g));
  const gates = [
    "check_e014_manifest",
    "scripts/studio-pull.mjs",
    "scripts/check_asset_manifest.mjs",
    "npm test",
    "asset-forge/validate.mjs",
    'audit_godot_imports.py" --strict-3d',
    "ATLAS_VERIFY_PIPELINE_CHAR",
  ];
  const idx = gates.map(at);
  gates.forEach((g, i) => assert.ok(idx[i] >= 0, `check_e014 must run ${g}`));
  assert.deepEqual(
    [...idx].sort((a, b) => a - b),
    idx,
  );
});

test("E-014 refuses ATLAS_SKIP_STUDIO=1 before running any gate", () => {
  const r = spawnSync("bash", [SCRIPT, "E-014"], {
    encoding: "utf8",
    env: { ...process.env, ATLAS_SKIP_STUDIO: "1" },
  });
  assert.equal(r.status, 1, r.stdout + r.stderr);
  assert.match(r.stderr, /unset ATLAS_SKIP_STUDIO/);
});
