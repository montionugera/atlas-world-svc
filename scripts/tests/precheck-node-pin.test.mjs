import test from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const script = resolve(dirname(fileURLToPath(import.meta.url)), "../precheck.sh");

function fixture(t, { shipped = 0, nodeMajor = 18 } = {}) {
  const root = mkdtempSync(join(tmpdir(), "precheck-pin-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  mkdirSync(join(root, ".claude/refined_backlog"), { recursive: true });
  writeFileSync(join(root, ".release.json"), JSON.stringify({ version: "9.9", in_progress: true, nodeMajor }));
  const rows = Array.from({ length: shipped }, (_, i) => ({ id: `F-${i}`, status: "shipped", release_version: "9.9" }));
  rows.push({ id: "F-other", status: "shipped", release_version: "9.8" }, { id: "F-open", status: "open", release_version: null });
  writeFileSync(join(root, ".claude/refined_backlog/_catalog.json"), JSON.stringify(rows));
  return root;
}
const run = (flag, root, env = {}) =>
  spawnSync("bash", [script, flag, root], { encoding: "utf8", timeout: 10000, env: { ...process.env, ...env } });

test("node below the pin fails with an actionable message", (t) => {
  const r = run("--check-node-pin", fixture(t), { PRECHECK_NODE_MAJOR: "16" });
  assert.equal(r.status, 1);
  assert.match(r.stdout, /Node 16 is older than the CI pin 18/);
});

test("node equal to the pin passes silently", (t) => {
  const r = run("--check-node-pin", fixture(t), { PRECHECK_NODE_MAJOR: "18" });
  assert.equal(r.status, 0);
  assert.equal(r.stdout, "");
});

test("node above the pin warns but exits 0", (t) => {
  const r = run("--check-node-pin", fixture(t), { PRECHECK_NODE_MAJOR: "24" });
  assert.equal(r.status, 0);
  assert.match(r.stdout, /Node 24 is newer than the CI pin 18/);
});

test("promote reminder prints at 8 shipped and stays exit 0", (t) => {
  const r = run("--promote-reminder", fixture(t, { shipped: 8 }));
  assert.equal(r.status, 0);
  assert.match(r.stdout, /release\/9\.9 has 8 shipped features/);
});

test("promote reminder is silent at 7 shipped", (t) => {
  const r = run("--promote-reminder", fixture(t, { shipped: 7 }));
  assert.equal(r.status, 0);
  assert.equal(r.stdout, "");
});

test("promote reminder never fails on a missing catalog", (t) => {
  const root = fixture(t);
  rmSync(join(root, ".claude/refined_backlog/_catalog.json"));
  const r = run("--promote-reminder", root);
  assert.equal(r.status, 0);
  assert.equal(r.stdout, "");
});
