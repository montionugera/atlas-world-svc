// godot-perf-gate.sh must never trust an exit code or a stale report: it needs a fresh, well-typed
// JSON report from a real Forward+ GPU run, and it must never hang.
import { test } from "node:test";
import assert from "node:assert/strict";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, rmdirSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const MONO = "4.7.2.stable.mono.official.ed1daf0bf";
const PASS_LINE = 'echo "[RuntimePerfVerify] VERDICT PASS"';

const goodReport = (over = {}) => ({
  scene_path: "res://scenes/VerticalSlice.tscn", display_server: "macos", rendering_method: "forward_plus",
  rendering_driver: "metal", os: "macOS", window_size: "1280x720", load_time_ms: 410.5, frame_time_p50_ms: 8.1,
  frame_time_p95_ms: 8.9, frame_time_p99_ms: 9.4, fps_avg: 120, gpu_timing_available: false, gpu_time_p95_ms: null,
  forced_draw_p50_ms: 4.2, forced_draw_max_ms: 6.1, cpu_time_p95_ms: 1.2, draw_calls_max: 327, vram_mb_max: 270.6,
  total_probe_ms: 3190, gpu_active: true, verdict: "PASS", reasons: [], ...over,
});

// Stub godot: --version prints `version`; --import runs `importBody`; any other call is logged with its env and runs `body`.
function stubs({ version = MONO, body, importBody = ":", report }) {
  const bin = mkdtempSync(join(tmpdir(), "gp-"));
  writeFileSync(join(bin, "dotnet"), "#!/bin/sh\nexit 0\n");
  if (report !== undefined) writeFileSync(join(bin, "report.json"), typeof report === "string" ? report : JSON.stringify(report));
  writeFileSync(join(bin, "godot"), [
    "#!/bin/sh",
    `if [ "$1" = "--version" ]; then echo ${version}; exit 0; fi`,
    'echo "$*" >> "$ATLAS_STUB_LOG"',
    'echo "REPORT_ENV=$ATLAS_PERF_REPORT_PATH" >> "$ATLAS_STUB_LOG"',
    `case " $* " in *" --import "*) ${importBody}; exit 0;; esac`,
    body.replaceAll("@REPORT", `cp "${join(bin, "report.json")}" "$ATLAS_PERF_REPORT_PATH"`), "",
  ].join("\n"));
  chmodSync(join(bin, "dotnet"), 0o755); chmodSync(join(bin, "godot"), 0o755);
  return bin;
}
function project({ imported = true } = {}) {
  const p = mkdtempSync(join(tmpdir(), "gp-proj-"));
  if (imported) mkdirSync(join(p, ".godot/imported"), { recursive: true });
  return p;
}
function run(bin, { proj = project(), env = {}, cwd, reportPath } = {}) {
  const log = join(proj, "stub.log");
  const rp = reportPath ?? join(proj, "report-out.json");
  const r = spawnSync("bash", [join(ROOT, "scripts/godot-perf-gate.sh")], {
    encoding: "utf8", timeout: 30000, cwd,
    env: { ...process.env, PATH: `${bin}:${process.env.PATH}`, ATLAS_GODOT_MONO: join(bin, "godot"),
      ATLAS_GODOT_PROJECT: proj, ATLAS_STUB_LOG: log, ATLAS_PERF_REPORT_PATH: rp,
      ATLAS_PERF_REQUIRE_GPU: "", ATLAS_PERF_ALLOW_HEADLESS: "", ...env },
  });
  const calls = existsSync(log) ? readFileSync(log, "utf8").trim().split("\n") : [];
  return { ...r, calls, godotCalls: calls.filter((c) => !c.startsWith("REPORT_ENV=")), rp };
}
const pass = (report = goodReport()) => stubs({ report, body: `@REPORT; ${PASS_LINE}; exit 0` });

test("a non-mono Godot binary is refused", () => {
  assert.equal(run(stubs({ version: "4.7.2.stable.official.ed1daf0bf", report: goodReport(), body: `@REPORT; ${PASS_LINE}; exit 0` })).status, 1);
});
test("a stale PASS report is removed first, so a crashing probe cannot go green", () => {
  const proj = project(); const rp = join(proj, "stale.json");
  writeFileSync(rp, JSON.stringify(goodReport()));
  const r = run(stubs({ body: "exit 3" }), { proj, reportPath: rp });
  assert.equal(r.status, 1, r.stdout);
  assert.equal(existsSync(rp), false);
});
test("a valid real-GPU run passes without --headless and prints p95 and forced-draw metrics", () => {
  const r = run(pass());
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.equal(r.godotCalls.length, 1);
  assert.doesNotMatch(r.godotCalls[0], /--headless/);
  assert.match(r.stdout, /p50\/p95\/p99_ms=8\.10\/8\.90\/9\.40/);
  assert.match(r.stdout, /forced_draw_p50\/max_ms=4\.20\/6\.10/);
  assert.match(r.stdout, /gpu_p95_ms=n\/a/);
});
for (const [name, over] of [["gpu_active false", { gpu_active: false }], ["draw_calls_max 0", { draw_calls_max: 0 }],
  ["vram_mb_max 0", { vram_mb_max: 0 }], ["gl_compatibility", { rendering_method: "gl_compatibility" }],
  ["headless display server", { display_server: "headless" }]]) {
  test(`a forged PASS is rejected under REQUIRE_GPU=1: ${name}`, () => {
    assert.equal(run(pass(goodReport(over))).status, 1);
  });
}
test("exit 0 without the PASS line is a failure", () => {
  assert.equal(run(stubs({ report: goodReport(), body: '@REPORT; echo "[RuntimePerfVerify] BEGIN"; exit 0' })).status, 1);
});
test("PASS line with a non-zero exit is a failure", () => {
  assert.equal(run(stubs({ report: goodReport(), body: `@REPORT; ${PASS_LINE}; exit 1` })).status, 1);
});
test("a missing report fails even with the PASS line and exit 0", () => {
  assert.equal(run(stubs({ body: `${PASS_LINE}; exit 0` })).status, 1);
});
test("a malformed report fails even with the PASS line and exit 0", () => {
  assert.equal(run(stubs({ report: "{not json", body: `@REPORT; ${PASS_LINE}; exit 0` })).status, 1);
});
test("a probe that never quits fails on the timeout and names it", () => {
  const r = run(stubs({ body: "sleep 20; exit 0" }), { env: { ATLAS_GODOT_TIMEOUT: "2" } });
  assert.equal(r.status, 1, r.stdout);
  assert.match(r.stdout, /timed out after 2s/);
});
test("REQUIRE_GPU=1 with ALLOW_HEADLESS=1 is rejected before Godot runs", () => {
  const r = run(pass(), { env: { ATLAS_PERF_REQUIRE_GPU: "1", ATLAS_PERF_ALLOW_HEADLESS: "1" } });
  assert.equal(r.status, 1);
  assert.match(r.stdout, /contradictory/);
  assert.equal(r.calls.length, 0);
});
test("a p95 FAIL on macOS with a cheap forced draw prints the WindowServer diagnostic and still exits 1", () => {
  const r = run(stubs({ body: '@REPORT; echo "[RuntimePerfVerify] VERDICT FAIL: x"; exit 1',
    report: goodReport({ verdict: "FAIL", frame_time_p95_ms: 22.4, forced_draw_max_ms: 7.8, reasons: ["frame_time_p95_ms=22.40>16.6"] }) }));
  assert.equal(r.status, 1);
  assert.match(r.stdout, /WindowServer/);
});
test("a p95 FAIL with an expensive forced draw gets no WindowServer excuse", () => {
  const r = run(stubs({ body: '@REPORT; exit 1',
    report: goodReport({ verdict: "FAIL", frame_time_p95_ms: 22.4, forced_draw_max_ms: 19, reasons: ["frame_time_p95_ms=22.40>16.6"] }) }));
  assert.equal(r.status, 1);
  assert.doesNotMatch(r.stdout, /WindowServer/);
});
test("headless smoke mode passes --headless and accepts a gpu_active=false report", () => {
  const smoke = goodReport({ display_server: "headless", rendering_method: "gl_compatibility", gpu_active: false,
    forced_draw_p50_ms: null, forced_draw_max_ms: null, draw_calls_max: 0, vram_mb_max: 0 });
  const r = run(pass(smoke), { env: { ATLAS_PERF_REQUIRE_GPU: "0", ATLAS_PERF_ALLOW_HEADLESS: "1" } });
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.godotCalls[0], /--headless/);
});
test("a fresh project (no .godot/imported) is imported headless before the probe", () => {
  const r = run(pass(), { proj: project({ imported: false }) });
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.godotCalls[0], /--headless --path \S+ --import/);
  assert.doesNotMatch(r.godotCalls[1], /--import|--headless/);
});
test("a relative ATLAS_PERF_REPORT_PATH resolves against the repo root, not the cwd", (t) => {
  const rel = `.claude/state/perf-gate-test-${process.pid}.json`, abs = join(ROOT, rel);
  mkdirSync(dirname(abs), { recursive: true });
  t.after(() => { rmSync(abs, { force: true }); try { rmdirSync(dirname(abs)); } catch { /* not empty */ } });
  const cwd = mkdtempSync(join(tmpdir(), "gp-cwd-"));
  writeFileSync(abs, JSON.stringify(goodReport()));
  const crash = run(stubs({ body: "exit 3" }), { cwd, reportPath: rel });
  assert.equal(crash.status, 1);
  assert.equal(existsSync(abs), false, "stale report at the repo-root path must be deleted");
  const ok = run(pass(), { cwd, reportPath: rel });
  assert.equal(ok.status, 0, ok.stdout + ok.stderr);
  assert.ok(ok.calls.includes(`REPORT_ENV=${abs}`), ok.calls.join("\n"));
});
for (const v of ["ATLAS_PERF_REQUIRE_GPU", "ATLAS_PERF_ALLOW_HEADLESS"]) {
  test(`${v}=2 fails closed before Godot runs`, () => {
    const r = run(pass(), { env: { [v]: "2" } });
    assert.equal(r.status, 1);
    assert.equal(r.calls.length, 0);
  });
}
test("PASS with non-empty reasons fails closed", () => {
  assert.equal(run(pass(goodReport({ reasons: ["x"] }))).status, 1);
});
for (const [name, over] of [["NaN as null", { frame_time_p95_ms: null }], ["a string", { fps_avg: "120" }], ["missing", { cpu_time_p95_ms: undefined }]]) {
  test(`PASS with a non-finite metric fails closed: ${name}`, () => {
    assert.equal(run(pass(goodReport(over))).status, 1);
  });
}

// An existing .godot/imported dir is not proof of a complete import (a partial one silently measures a degraded scene).
function glbProject(dir, { sidecar, target }) {
  const proj = project();
  mkdirSync(join(proj, dir), { recursive: true });
  writeFileSync(join(proj, dir, "x.glb"), "glb");
  const scn = ".godot/imported/x.glb-abc.scn";
  if (sidecar) writeFileSync(join(proj, dir, "x.glb.import"), `[remap]\npath="res://${scn}"\n`);
  if (target) writeFileSync(join(proj, scn), "scn");
  return proj;
}
for (const dir of ["assets/models", "studio-cache"]) {
  test(`a missing .import sidecar under ${dir} imports first even when .godot/imported exists`, () => {
    const r = run(pass(), { proj: glbProject(dir, { sidecar: false, target: false }) });
    assert.equal(r.status, 0, r.stdout + r.stderr);
    assert.match(r.godotCalls[0], /--headless --path \S+ --import/);
    assert.doesNotMatch(r.godotCalls[1], /--import/);
  });
}
test("a sidecar whose imported .scn target is missing (partial import) imports first", () => {
  const r = run(pass(), { proj: glbProject("assets/models", { sidecar: true, target: false }) });
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.godotCalls[0], /--headless --path \S+ --import/);
});
test("a complete, fresh import is not re-imported", () => {
  const proj = glbProject("assets/models", { sidecar: true, target: true });
  const t = new Date(Date.now() + 5000);
  utimesSync(join(proj, ".godot/imported/x.glb-abc.scn"), t, t);
  const r = run(pass(), { proj });
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.equal(r.godotCalls.length, 1);
  assert.doesNotMatch(r.godotCalls[0], /--import/);
});
test("an imported .scn older than its .glb (stale import) imports first", () => {
  const proj = glbProject("assets/models", { sidecar: true, target: true });
  const old = new Date(Date.now() - 60000);
  utimesSync(join(proj, ".godot/imported/x.glb-abc.scn"), old, old);
  const r = run(pass(), { proj });
  assert.match(r.godotCalls[0], /--import/);
});
