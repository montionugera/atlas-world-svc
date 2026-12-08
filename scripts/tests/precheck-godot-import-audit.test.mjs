import { test } from "node:test";
import assert from "node:assert/strict";
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const SCRIPT = join(ROOT, "scripts/precheck.sh");
const SKILL = ".agents/skills/godot-asset-integration/scripts";
const UNIT = `${SKILL}/test_audit_godot_imports.py`;
const AUDIT = `${SKILL}/audit_godot_imports.py`;
const PBR = "tests/test_audit_godot_imports_pbr.py";

const FN = readFileSync(SCRIPT, "utf8").match(/^godot_import_audit\(\) \{\n[\s\S]*?\n\}$/m)?.[0];

function tmp(t) {
  const dir = mkdtempSync(join(tmpdir(), "precheck-godot-audit-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  return dir;
}

function put(dir, rel, body) {
  mkdirSync(dirname(join(dir, rel)), { recursive: true });
  writeFileSync(join(dir, rel), body);
}

// `if` mirrors a caller that disables errexit, so only the function's own guards can stop it.
function runAudit(repoRoot, env = {}) {
  assert.ok(FN, "godot_import_audit() not found in precheck.sh");
  return spawnSync("bash", ["-c", `set -euo pipefail\n${FN}\nif godot_import_audit; then exit 0; else exit 1; fi`], {
    cwd: repoRoot,
    encoding: "utf8",
    timeout: 60000,
    env: { ...process.env, REPO_ROOT: repoRoot, ...env },
  });
}

function runStubbed(t, failOn = "") {
  const dir = tmp(t);
  const log = join(dir, "calls.log");
  put(dir, "bin/python3", '#!/bin/sh\necho "$*" >> "$CALL_LOG"\n[ -n "$FAIL_ON" ] && case "$*" in *"$FAIL_ON"*) exit 1;; esac\nexit 0\n');
  chmodSync(join(dir, "bin/python3"), 0o755);
  const r = runAudit(dir, { PATH: `${join(dir, "bin")}:${process.env.PATH}`, CALL_LOG: log, FAIL_ON: failOn });
  return { r, calls: readFileSync(log, "utf8").trim().split("\n"), dir };
}

const expected = (dir) => [`${dir}/${UNIT}`, `-m pytest ${dir}/${PBR} -q`, `${dir}/${AUDIT} --strict-3d`];

test("runs unit tests, PBR pytest, then strict audit, in order, and exits 0", (t) => {
  const { r, calls, dir } = runStubbed(t);
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(calls, expected(dir));
});

for (const [step, failOn] of [[1, UNIT], [2, PBR], [3, "--strict-3d"]]) {
  test(`fails closed when step ${step} fails and runs nothing after it`, (t) => {
    const { r, calls, dir } = runStubbed(t, failOn);
    assert.notEqual(r.status, 0);
    assert.deepEqual(calls, expected(dir).slice(0, step));
  });
}

test("fails closed when the PBR test file is missing (real pytest)", (t) => {
  const dir = tmp(t);
  put(dir, UNIT, "");
  put(dir, AUDIT, 'print("AUDIT-RAN")\n');
  const r = runAudit(dir);
  assert.notEqual(r.status, 0);
  assert.match(r.stdout + r.stderr, /file or directory not found: .*test_audit_godot_imports_pbr\.py/);
  assert.doesNotMatch(r.stdout, /AUDIT-RAN/);
});

for (const path of [PBR, AUDIT]) {
  test(`docs fast path selector returns FULL for ${path}`, () => {
    const r = spawnSync("bash", [SCRIPT, "--print-docs-fastpath-selector"], {
      cwd: ROOT,
      input: `${path}\n`,
      encoding: "utf8",
      timeout: 10000,
    });
    assert.equal(r.status, 0, r.stderr);
    assert.equal(r.stdout.trim(), "FULL");
  });
}
