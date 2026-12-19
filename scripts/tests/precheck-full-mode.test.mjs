// #613: the promote-glb suites and PRECHECK_FULL=1, run through the real
// precheck.sh in a throwaway git repo (ATLAS_PRECHECK_TEST_MODE: a clean stub run exits 3, a failure exits 1).
import { test } from "node:test";
import assert from "node:assert/strict";
import { appendFileSync, chmodSync, cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const TOOL = "scripts/promote-glb.mjs";
const SUITE = "scripts/tests/promote-glb.test.mjs";
const DENY = "scripts/tests/promote-glb-denylist.test.mjs";
const PARITY = "scripts/tests/verify-post-promote-parity.test.mjs";
const ONE = 'import test from "node:test"; test("a", () => {});\n';

function repo() {
  const dir = mkdtempSync(join(tmpdir(), "pc-full-"));
  const git = (...a) => {
    const r = spawnSync("git", ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", ...a], { cwd: dir, encoding: "utf8" });
    assert.equal(r.status, 0, r.stderr);
    return r.stdout.trim();
  };
  const put = (p, s = "x\n") => { mkdirSync(dirname(join(dir, p)), { recursive: true }); writeFileSync(join(dir, p), s); };
  mkdirSync(join(dir, "scripts"), { recursive: true });
  cpSync(join(ROOT, "scripts/precheck.sh"), join(dir, "scripts/precheck.sh"));
  for (const s of ["scripts/godot-verify.sh", "scripts/town-v3-slice-check.sh"]) { put(s, "#!/bin/sh\nexit 0\n"); chmodSync(join(dir, s), 0o755); }
  put(TOOL); put(SUITE, ONE); put(DENY, ONE); put(PARITY, ONE); put("scripts/other.mjs"); put("docs/a.md");
  put(".gitignore", "node_modules\n"); mkdirSync(join(dir, "atelier/asset-forge/node_modules"), { recursive: true });
  git("init", "-q", "-b", "release/9.9"); git("add", "-A"); git("commit", "-qm", "base");
  const base = git("rev-parse", "HEAD");
  git("checkout", "-qb", "feat/F-1");
  return { dir, git, put, base, commit: () => { git("add", "-A"); git("commit", "-qm", "change"); } };
}
// Runs the named real sections with every heavy tool stubbed; returns { status, out, of(section) }.
function run(r, sections, env = {}, stubs = "") {
  const plan = join(mkdtempSync(join(tmpdir(), "pc-plan-")), "plan.sh");
  const entries = sections.map((s) => `"${s}|${s}"`).join(" ");
  writeFileSync(plan, `GROUP_ORDER="g"\nGROUP_g=(${entries})\nSERIAL_PLAN=(${entries})\npython3() { :; }\nnode() { :; }\nstudio_pull_required() { :; }\n${stubs}\n`);
  const p = spawnSync("bash", [join(r.dir, "scripts/precheck.sh"), "--no-install"], {
    cwd: r.dir, encoding: "utf8", timeout: 60000,
    env: { ...process.env, ATLAS_PRECHECK_TEST_MODE: "1", ATLAS_PRECHECK_TEST_PLAN: plan, PSRW_GATE_BASE: r.base,
      PRECHECK_FULL: "0", ATLAS_SKIP_STUDIO: "", STORYBOOK_SMOKE_REQUIRED: "", ATLAS_PARALLEL_FREE_GB_OVERRIDE: "64", GATE_PARALLEL: "1", ...env },
  });
  return { status: p.status, out: p.stdout + p.stderr, of: (s) => p.stdout.match(new RegExp(`${s} — (PASS|FAIL|SKIP)`))?.[1] };
}
const edit = (r) => { appendFileSync(join(r.dir, TOOL), "// e\n"); };
const BAD = {
  failing: 'import test from "node:test"; test("a", () => { throw new Error("x"); });\n',
  empty: "",
  "all skipped": 'import test from "node:test"; test.skip("a", () => {});\n',
  "one skipped": `${ONE}test.skip("b", () => {});\n`,
  "early exit 0": `${ONE}process.exit(0);\n`,
  "fabricated totals": 'console.log("# tests 1\\n# pass 1\\n");\n',
  "import only fabricated totals": 'import "node:test"; console.log("# tests 1\\n# pass 1\\n");\n',
  missing: null,
};
for (const file of [SUITE, DENY, PARITY]) for (const [name, body] of Object.entries(BAD)) test(`promote suites FAIL: ${file} ${name}`, () => {
  const r = repo();
  if (body === null) rmSync(join(r.dir, file)); else r.put(file, body);
  r.commit();
  for (const env of [{}, { GATE_PARALLEL: "0" }, { PRECHECK_FULL: "1" }, { PRECHECK_FULL: "1", GATE_PARALLEL: "0" }]) {
    const g = run(r, ["promote_glb_tests"], env);
    assert.equal(g.status, 1, g.out); assert.equal(g.of("promote_glb_tests"), "FAIL");
  }
});
test("promote suites PASS and report how many tests ran, whatever changed", () => {
  const r = repo(); r.put("atelier/asset-forge/a.mjs"); r.commit();
  const g = run(r, ["promote_glb_tests"]);
  assert.equal(g.status, 3, g.out);
  assert.match(g.out, /promote-glb: 1 tests passed\npromote-glb-denylist: 1 tests passed\nverify-post-promote-parity: 1 tests passed/);
});
test("promote_glb_tests is in the serial plan and in a group, with no skip path", () => {
  const out = spawnSync("bash", [join(ROOT, "scripts/precheck.sh"), "--print-plan"], { encoding: "utf8" }).stdout;
  assert.deepEqual(out.split("\n").filter((l) => l.endsWith("|promote_glb_tests")).map((l) => l.split("\t")[0]), ["serial", "godot"]);
  const body = readFileSync(join(ROOT, "scripts/precheck.sh"), "utf8").match(/^promote_glb_tests\(\) \{[\s\S]*?^\}/m)[0];
  assert.doesNotMatch(body, /SKIP_R|changed_paths/);
});

test("PRECHECK_FULL=1 overrides the storybook and explorer path skips", () => {
  const r = repo(); edit(r); r.commit();
  const stubs = 'explorer_probes() { explorer_probes_skip_reason && return 77; return 0; }';
  const g = (full) => run(r, ["storybook_smoke", "explorer_probes"], { PRECHECK_FULL: full }, stubs);
  assert.deepEqual(["storybook_smoke", "explorer_probes"].map(g("0").of), ["SKIP", "SKIP"]);
  assert.deepEqual(["storybook_smoke", "explorer_probes"].map(g("1").of), ["PASS", "PASS"]);
});
test("PRECHECK_FULL=1 makes the storybook smoke require Chrome", () => {
  const r = repo(); edit(r); r.commit();
  const g = run(r, ["storybook_smoke"], { PRECHECK_FULL: "1", STORYBOOK_SMOKE_REQUIRED: "0" }, 'node() { [ "$STORYBOOK_SMOKE_REQUIRED" = 1 ]; }');
  assert.equal(g.of("storybook_smoke"), "PASS", g.out);
});
test("PRECHECK_FULL=1 unsets SMOKE_BASE for storybook_smoke", () => {
  const r = repo(); edit(r); r.commit();
  const g = run(r, ["storybook_smoke"], { PRECHECK_FULL: "1", SMOKE_BASE: "http://127.0.0.1:9999", STORYBOOK_SMOKE_REQUIRED: "0" }, 'node() { [ -z "${SMOKE_BASE+x}" ] && [ "$STORYBOOK_SMOKE_REQUIRED" = 1 ]; }');
  assert.equal(g.of("storybook_smoke"), "PASS", g.out);
});
test("an absent component is a SKIP, and any SKIP fails a full run", () => {
  const r = repo(); edit(r); r.commit();
  for (const s of ["client_tests", "combat_lab", "rust_gates"]) for (const mode of ["0", "1"]) {
    const part = run(r, [s], { GATE_PARALLEL: mode }); assert.equal(part.of(s), "SKIP"); assert.equal(part.status, 3);
    const full = run(r, [s], { GATE_PARALLEL: mode, PRECHECK_FULL: "1" });
    assert.equal(full.status, 1, full.out); assert.match(full.out, new RegExp(`PRECHECK_FULL=1 but '${s}' was skipped`));
  }
});
