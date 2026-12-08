import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
function testPlan(entry) {
  const plan = join(mkdtempSync(join(tmpdir(), "pc-plan-")), "plan.sh");
  writeFileSync(plan, `GROUP_ORDER="godot"\nGROUP_godot=("${entry}")\nSERIAL_PLAN=("${entry}")\n`);
  return plan;
}
function gate(plan, extra = {}) {
  return spawnSync("bash", [join(ROOT, "scripts/precheck.sh"), "--no-install"], {
    cwd: ROOT, encoding: "utf8", timeout: 60000,
    env: {
      ...process.env, ATLAS_PRECHECK_TEST_MODE: "1", ATLAS_PRECHECK_TEST_PLAN: plan, PRECHECK_FULL: "1",
      STUDIO_TOKEN: "t", ATLAS_STUDIO_URL: "http://127.0.0.1:9",
      ATLAS_STUDIO_CACHE_DIR: mkdtempSync(join(tmpdir(), "pc-cache-")), ATLAS_SKIP_STUDIO: "", ...extra,
    },
  });
}
function precheck(flag, paths, env = {}) {
  const r = spawnSync("bash", [join(ROOT, "scripts/precheck.sh"), flag], {
    cwd: ROOT, input: `${paths.join("\n")}\n`, encoding: "utf8", timeout: 10000,
    env: { ...process.env, PRECHECK_FULL: "0", ...env },
  });
  assert.equal(r.status, 0, r.stderr || r.stdout);
  return r.stdout.trim();
}
const select = (paths) => precheck("--print-pipeline-char-selector", paths);
const SUB_GATES = ["manifest_hygiene_gate", "godot_char_env_probes", "town_v3_slice_gate"];
function subGates(paths, env) {
  const out = Object.fromEntries(precheck("--print-sub-gates", paths, env).split("\n").map((l) => l.split("=")));
  assert.deepEqual(Object.keys(out), SUB_GATES);
  return out;
}
// Asserts every sub-gate's YES and NO, never only the union.
function routes(paths, manifest, godot, town) {
  const want = { manifest_hygiene_gate: manifest, godot_char_env_probes: godot, town_v3_slice_gate: town };
  assert.deepEqual(subGates(paths), want, paths.join(", "));
  const flags = ["--print-manifest-hygiene-selector", "--print-godot-char-env-selector", "--print-town-v3-selector"];
  flags.forEach((f, i) => assert.equal(precheck(f, paths), want[SUB_GATES[i]] === "YES" ? "RUN" : "SKIP", `${f} ${paths}`));
}

test("runs for game-client, asset-forge, the gate's own files, its tests, fixtures and ledgers", () => {
  for (const p of [
    "game-client/assets/manifest.json", "game-client/src/World/AnimationController.cs", "game-client/export_presets.cfg",
    "atelier/asset-forge/validate.mjs", "atelier/asset-forge/tests/studio-report.fixture.json",
    "scripts/check_asset_manifest.mjs", "scripts/bake_thumbnails.mjs",
    "scripts/lib/anim-clips.mjs", "scripts/godot-verify.sh", "scripts/precheck.sh",
    "scripts/studio-pull.mjs", "scripts/lib/studio-pull.mjs", "scripts/lib/studio-token.mjs",
    "scripts/lib/pull-entry.mjs", "scripts/lib/license-policy.mjs", "scripts/lib/thumbkey.mjs",
    "content/generated/asset-keys.json",
    "scripts/tests/studio-pull.test.mjs", "scripts/tests/pull-entry.test.mjs", "scripts/tests/godot-verify.test.mjs",
    "scripts/tests/anim-clips.test.mjs", "scripts/tests/precheck-pipeline-char.test.mjs",
    "scripts/tests/bake-thumbnails-pull.test.mjs",
    "scripts/tests/fixtures/studio/sergeant-asset-record.json", "scripts/tests/fixtures/studio/pull-manifest.json",
    ".gitignore", ".github/workflows/ci.yml", "content/asset-taxonomy.json", "art-source/LICENSES.md",
    "tools/town_pipeline_v3/town_v3.py", "scripts/town-v3-slice-check.sh", "scripts/town-v3-town-check.sh",
  ]) assert.equal(select([p]), "RUN", p);
});

test("skips unrelated paths", () => {
  assert.equal(select(["docs/x.md", "server-rs/src/main.rs", "atelier/art-forge/a.mjs", "nakama/src/x.ts"]), "SKIP");
});

const Y = "YES";
const N = "NO";

test("PRECHECK_FULL=0: manifests and asset-catalog files run manifest hygiene, never town v3", () => {
  for (const p of [
    "game-client/assets/manifest.json", "game-client/assets/catalog-manifest.json",
    "game-client/assets/audio-manifest.json", "game-client/assets/music-manifest.json",
    "game-client/assets/art/art-manifest.json", "game-client/assets/render-spec.json",
    "game-client/assets/art/art-groups.json", "game-client/assets/.thumbs/index.json",
  ]) routes([p], Y, Y, N);
  for (const p of [
    "scripts/studio-pull.mjs", "scripts/lib/studio-pull.mjs", "scripts/tests/studio-pull.test.mjs",
    "scripts/tests/precheck-docs-fastpath.test.mjs", "scripts/tests/precheck-pipeline-char.test.mjs",
    "art-source/LICENSES.md", "content/asset-taxonomy.json", "content/generated/asset-keys.json",
    "scripts/tests/fixtures/studio/pull-manifest.json",
  ]) routes([p], Y, N, N);
});

test("PRECHECK_FULL=0 (#78): town plan diffs run town v3 only, for _v3, -v3 and any case", () => {
  for (const p of [
    "game-client/assets/data/towns/maro_bell_v3_town.json", "game-client/assets/data/towns/linde_glaze_v3_town.json",
    "game-client/assets/data/towns/linde-glaze-v3-town.json", "game-client/assets/data/towns/Linde_Glaze_V3_Town.json",
    "game-client/assets/data/towns/linde_glaze_v3_slice.baked.json",
  ]) routes([p], N, N, Y);
});

test("PRECHECK_FULL=0 (#78): a new GLB under game-client/assets runs manifest + Godot, not town v3", () => {
  for (const p of [
    "game-client/assets/characters/hero/hero.glb", "game-client/assets/weapons/new_sword.glb",
    "game-client/assets/env/linde_glaze/kiln_arch.glb",
  ]) routes([p], Y, Y, N);
});

test("PRECHECK_FULL=0 (#78): inventory JSONs route by owner (v3 town vs asset)", () => {
  routes(["game-client/assets/data/towns/linde_glaze_v3_inventory.json"], N, N, Y);
  routes(["game-client/assets/data/towns/maro-bell-v3-inventory.json"], N, N, Y);
  routes(["game-client/assets/props/prop_inventory.json"], Y, Y, N);
  routes(["game-client/assets/data/towns/maro_bell_v2.json"], Y, Y, N);
});

test("PRECHECK_FULL=0 (#78): new gate scripts route to their own sub-gate", () => {
  routes(["scripts/town-v3-finish-check.sh"], N, N, Y);
  routes(["scripts/town_v3_inventory_gate.py"], N, N, Y);
  routes(["tools/town_pipeline_v3/town_falsifier_gate.py"], N, N, Y);
  routes(["scripts/check_asset_manifest.mjs"], Y, N, N);
  routes(["scripts/godot-verify.sh"], N, Y, N);
  routes(["scripts/precheck.sh"], Y, Y, Y);
  routes([".github/workflows/ci.yml"], Y, Y, Y);
});

test("PRECHECK_FULL=0 (F-373): map JSON, ALHG heightgrids and the Stage-1 oracle run the Godot probes only", () => {
  for (const p of [
    "content/maps/clover-south-gate.json", "content/maps/maro-bell.json",
    "content/maps/clover-south-gate.height.bin", "scripts/verify_hunting_zone_stage1.py",
  ]) routes([p], N, Y, N);
  routes(["content/maps/atlas-frontier.md"], N, N, N);
  routes(["content/maps/notes.txt"], N, N, N);
});

test("PRECHECK_FULL=0: town v3 runtime scenes, scripts and build files", () => {
  routes(["game-client/scenes/towns/linde_glaze_v3_slice_greybox.tscn"], Y, Y, Y);
  routes(["game-client/src/World/LindeGlazeV3Verify.cs"], Y, Y, Y);
  routes(["game-client/src/World/TownV3Finish.gd"], Y, Y, Y);
  routes(["game-client/src/World/EntityView.cs"], Y, Y, Y);
  routes(["game-client/GameClient.csproj"], Y, Y, Y);
  routes(["game-client/project.godot"], Y, Y, Y);
  routes(["game-client/src/World/LindeGlazeVerify.cs"], Y, Y, N);
  routes(["game-client/src/World/AnimationController.cs"], Y, Y, N);
});

test("PRECHECK_FULL=0: studio-cache leaks and scenes outside assets/ still reach the manifest leak guard (W)", () => {
  for (const p of [
    "game-client/studio-cache/hero.glb", "game-client/scenes/props/new.tscn",
    "game-client/materials/stone.tres", "game-client/.gitignore",
  ]) routes([p], Y, Y, N);
  routes(["game-client/studio-cache/notes.md"], Y, N, N);
  routes(["game-client/assets/data/towns/maro_bell_v3_town/leak.glb"], Y, Y, Y);
  routes(["game-client/assets/data/towns/maro_bell_v3_town/leak.tscn"], Y, Y, Y);
});

test("PRECHECK_FULL=0: docs never run a sub-gate; town v3 docs stay out of town v3 and Godot", () => {
  routes(["tools/town_pipeline_v3/README.md", "server-rs/src/main.rs"], N, N, N);
  routes(["game-client/assets/data/towns/maro_bell_v3_notes.md"], N, N, N);
  routes(["game-client/README.md"], N, N, N);
});

test("PRECHECK_FULL=0: mixed .gitignore + Rust runs manifest hygiene only", () => {
  routes([".gitignore", "server-rs/src/main.rs"], Y, N, N);
  routes(["server-rs/src/main.rs", "docs/design.md"], N, N, N);
});

test("PRECHECK_FULL=1 forces all three sub-gates on, whatever changed", () => {
  for (const paths of [["server-rs/src/main.rs"], ["docs/x.md"], [".gitignore"]]) {
    assert.deepEqual(subGates(paths, { PRECHECK_FULL: "1" }), Object.fromEntries(SUB_GATES.map((g) => [g, Y])));
  }
});

// The plan file is sourced after precheck.sh defines its functions, so it can stub them:
// each stubbed first step prints RAN and fails, proving the section got past its path guard.
function guardPlan(gateName, changed) {
  const plan = testPlan(`pipeline char|${gateName}`);
  const cp = changed === null ? "return 1" : `printf '%s\\n' ${changed.map((p) => `'${p}'`).join(" ")}`;
  writeFileSync(plan, `${readFileSync(plan, "utf8")}changed_paths() { ${cp}; }\n` +
    `studio_pull_required() { echo RAN; return 1; }\npython3() { echo RAN; return 1; }\n`);
  return plan;
}

test("PRECHECK_FULL=0 section guard: SKIP off-route, RUN on-route, RUN when changed paths are unknown (fail closed)", () => {
  const onRoute = {
    manifest_hygiene_gate: "scripts/check_asset_manifest.mjs",
    godot_char_env_probes: "scripts/godot-verify.sh",
    town_v3_slice_gate: "tools/town_pipeline_v3/town_v3.py",
  };
  for (const g of SUB_GATES) {
    const skip = gate(guardPlan(g, ["server-rs/src/main.rs"]), { PRECHECK_FULL: "0" });
    assert.equal(skip.status, 3, `${g} skip\n${skip.stdout}`);
    assert.match(skip.stdout, /pipeline char — SKIP/);
    assert.doesNotMatch(skip.stdout, /RAN/);
    for (const changed of [[onRoute[g]], null]) {
      const run = gate(guardPlan(g, changed), { PRECHECK_FULL: "0" });
      assert.equal(run.status, 1, `${g} ${changed}\n${run.stdout}`);
      assert.match(run.stdout, /RAN/);
      assert.match(run.stdout, /pipeline char — FAIL/);
    }
    const full = gate(guardPlan(g, ["server-rs/src/main.rs"]), { PRECHECK_FULL: "1" });
    assert.equal(full.status, 1, `${g} PRECHECK_FULL=1\n${full.stdout}`);
    assert.match(full.stdout, /RAN/, `${g} PRECHECK_FULL=1\n${full.stdout}`);
  }
});

test("cold cache + unreachable studio: the studio step FAILS loudly (exit 1)", () => {
  const r = gate(testPlan("studio|studio_pull_required"));
  assert.equal(r.status, 1, r.stdout);
  assert.match(r.stdout, /Asset Studio unreachable and the cache is cold/);
  assert.match(r.stdout, /Gate 1 never skips pull-only checks/);
});

test("ATLAS_SKIP_STUDIO=1 in local Gate 1 FAILS every sub-gate (exit 1), never SKIP, with or without PRECHECK_FULL", () => {
  for (const g of SUB_GATES) for (const full of ["0", "1"]) {
    const r = gate(testPlan(`pipeline char|${g}`), { ATLAS_SKIP_STUDIO: "1", PRECHECK_FULL: full });
    assert.equal(r.status, 1, `${g} PRECHECK_FULL=${full}\n${r.stdout}`);
    assert.match(r.stdout, /studio skip not allowed in Gate 1/);
    assert.match(r.stdout, /pipeline char — FAIL/);
    assert.doesNotMatch(r.stdout, /pipeline char — (PASS|SKIP)/);
  }
});

test("ci.yml: the manifest-gate step sets ATLAS_SKIP_STUDIO=1 and prints a visible ::warning:: line", () => {
  const y = readFileSync(join(ROOT, ".github/workflows/ci.yml"), "utf8");
  const start = y.indexOf("- name: Asset manifest drift-gate");
  const end = y.indexOf("node scripts/check_asset_manifest.mjs", start);
  assert.ok(start >= 0 && end > start, "manifest-gate step not found");
  const step = y.slice(start, end);
  assert.match(step, /ATLAS_SKIP_STUDIO: "1"/);
  assert.match(step, /echo "::warning[^"]*::[^"]*NOT verified/);
});

test("each sub-gate is in the serial plan and the godot group exactly once; the old section is gone", () => {
  const r = spawnSync("bash", [join(ROOT, "scripts/precheck.sh"), "--print-plan"], { cwd: ROOT, encoding: "utf8", timeout: 10000 });
  for (const g of SUB_GATES) {
    const rows = r.stdout.split("\n").filter((l) => l.endsWith(`|${g}`));
    assert.equal(rows.filter((l) => l.startsWith("serial\t")).length, 1, `${g}\n${r.stdout}`);
    assert.equal(rows.filter((l) => l.startsWith("godot\t")).length, 1, `${g}\n${r.stdout}`);
  }
  assert.doesNotMatch(r.stdout, /pipeline_char_section/);
});
