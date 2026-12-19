// The real `node scripts/promote-glb.mjs` as a child process against an in-process mock Asset Studio.
// cwd is a throwaway git repo, so repoRoot() (manifest, LICENSES.md, studio-cache) never reaches the real tree.
import { after, before, test } from "node:test";
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import http from "node:http";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { CONTRACT_PATHS, DEFAULT_SEED_DENYLIST as DENYLIST, PLAYBACK_SCHEMA, VIEWPORTS } from "../promote-glb.mjs";

const SCRIPT = fileURLToPath(new URL("../promote-glb.mjs", import.meta.url));
const SKIP = existsSync(DENYLIST) ? false : `promote-glb fails closed without its seed denylist (${DENYLIST})`;
const TOKEN = "mock-token";
const CLIPS = ["Idle", "Walk", "Run", "CombatIdle", "Attack_1H_1", "Attack_1H_2", "Attack_1H_3", "Hit", "Death"];
const ANIMS = JSON.stringify({
  idle: "Idle", walk: "Walk", run: "Run", combat_idle: "CombatIdle",
  attack: ["Attack_1H_1", "Attack_1H_2", "Attack_1H_3"], hit: "Hit", death: "Death",
});
const LICENCE_ROW =
  "| `studio-cache/delivery_fixture.glb` (pull-only, not in repo) | studio | mock asset; made-up test fixture | studio-private | owner | 2026-12-16 | pull-only; temp test row |\n";

const sha256 = (b) => createHash("sha256").update(b).digest("hex");

// Two made-up bones, nine made-up swings, no vendor data (same shape as the live delivery fixture).
function makeFixture() {
  const parts = [], views = [], acc = [];
  let offset = 0;
  const add = (arr, type, n) => {
    const b = Buffer.from(new Float32Array(arr).buffer);
    views.push({ buffer: 0, byteOffset: offset, byteLength: b.length });
    parts.push(b);
    offset += b.length;
    const a = { bufferView: views.length - 1, componentType: 5126, count: arr.length / n, type };
    if (n === 1) { a.min = [arr[0]]; a.max = [arr.at(-1)]; }
    acc.push(a);
    return acc.length - 1;
  };
  const animations = CLIPS.map((name, i) => {
    const time = add([0, 0.5, 1], "SCALAR", 1);
    const a = (i + 1) * 0.05;
    const rot = add([0, 0, 0, 1, Math.fround(Math.sin(a)), 0, 0, Math.fround(Math.cos(a)), 0, 0, 0, 1], "VEC4", 4);
    return {
      name,
      samplers: [{ input: time, output: rot, interpolation: "LINEAR" }],
      channels: [{ sampler: 0, target: { node: 1, path: "rotation" } }],
    };
  });
  let json = Buffer.from(JSON.stringify({
    asset: { version: "2.0", generator: "atlas delivery fixture" }, scene: 0, scenes: [{ nodes: [0] }],
    nodes: [{ name: "fixture_root", children: [1] }, { name: "fixture_bone", translation: [0, 1, 0] }],
    buffers: [{ byteLength: offset }], bufferViews: views, accessors: acc, animations,
  }));
  json = Buffer.concat([json, Buffer.alloc((4 - (json.length % 4)) % 4, 32)]);
  const bin = Buffer.concat(parts);
  const chunk = (len, type) => { const x = Buffer.alloc(8); x.writeUInt32LE(len, 0); x.writeUInt32LE(type, 4); return x; };
  const head = Buffer.alloc(12);
  head.write("glTF");
  head.writeUInt32LE(2, 4);
  head.writeUInt32LE(28 + json.length + bin.length, 8);
  return Buffer.concat([head, chunk(json.length, 0x4e4f534a), json, chunk(bin.length, 0x004e4942), bin]);
}

const REPO = fileURLToPath(new URL("../..", import.meta.url));

// A passing Forge playback report for the fixture, against copies of the real contracts in the mock repo.
function writePlaybackReport(candidateSha) {
  const contracts = Object.fromEntries(Object.entries(CONTRACT_PATHS).map(([name, rel]) => {
    const bytes = readFileSync(path.join(REPO, rel));
    mkdirSync(path.dirname(path.join(repo, rel)), { recursive: true });
    writeFileSync(path.join(repo, rel), bytes);
    return [name, { path: rel, sha256: sha256(bytes), json: JSON.parse(bytes) }];
  }));
  const poses = contracts.animatedPoseContract.json;
  const outfits = poses.outfits.map((o) => o.key);
  const served = Object.fromEntries(outfits.map((o) => [o, sha256(o)]));
  const entries = Object.fromEntries(outfits.map((o) => [o, { pull: { sha256: served[o] } }]));
  writeFileSync(manifestPath, JSON.stringify({ version: 2, entries }, null, 2) + "\n");
  const results = outfits.flatMap((outfit) => Object.keys(contracts.clipContract.json.clips).flatMap((clip) =>
    Object.entries(VIEWPORTS).map(([viewport, [width, height]]) => ({
      outfit, clip, viewport, width, height, sampleFractions: poses.sampleFractions,
      maxAngularErrDeg: 0, maxPosErrM: 0, nonZeroMotion: true, motionDeg: 1, pass: true,
    }))));
  const pinned = Object.fromEntries(Object.entries(contracts).map(([name, { path: rel, sha256: sha }]) => [name, { path: rel, sha256: sha }]));
  writeFileSync(reportPath, JSON.stringify({
    schema: PLAYBACK_SCHEMA, candidate: { sha256: candidateSha }, ...pinned, servedOutfitSha256: served, results, all_pass: true,
  }));
}

let reportPath, dir, repo, server, baseUrl, fixture, fixturePath, fixtureSha, requests, store;
let manifestPath, licencesPath;

before(async () => {
  dir = mkdtempSync(path.join(tmpdir(), "promote-anim-cli-"));
  repo = path.join(dir, "repo");
  mkdirSync(path.join(repo, "game-client/assets"), { recursive: true });
  mkdirSync(path.join(repo, "art-source"), { recursive: true });
  mkdirSync(path.join(repo, "scripts"), { recursive: true });
  writeFileSync(path.join(repo, "scripts/check_asset_manifest.mjs"), "process.exit(0);\n"); // intake's drift gate runs from the repo root; not under test here
  manifestPath = path.join(repo, "game-client/assets/manifest.json");
  licencesPath = path.join(repo, "art-source/LICENSES.md");
  writeFileSync(licencesPath, "# Licences\n\n| File | Origin | Class | Owner | Date | Notes |\n|---|---|---|---|---|---|\n");
  execFileSync("git", ["init", "-q"], { cwd: repo });
  fixture = makeFixture();
  fixtureSha = sha256(fixture);
  fixturePath = path.join(dir, "fixture.glb");
  writeFileSync(fixturePath, fixture);
  reportPath = path.join(dir, "playback.json");
  writePlaybackReport(fixtureSha);

  requests = { all: 0, uploads: 0 };
  store = new Map();
  server = http.createServer(async (req, res) => {
    requests.all++;
    const url = new URL(req.url, "http://x");
    const json = (o, code = 200) => { res.writeHead(code, { "content-type": "application/json" }); res.end(JSON.stringify(o)); };
    const chunks = [];
    for await (const c of req) chunks.push(c);
    const body = Buffer.concat(chunks);
    if (req.headers.authorization !== `Bearer ${TOKEN}` && !url.pathname.startsWith("/media/")) return json({}, 401);
    if (req.method === "POST") {
      requests.uploads++;
      const form = await new Response(body, { headers: { "content-type": req.headers["content-type"] } }).formData();
      const bytes = Buffer.from(await form.get("file").arrayBuffer());
      const id = `mock-${store.size + 1}`;
      const asset = { id, sha256: sha256(bytes), tags: JSON.parse(form.get("tags")), rights: form.get("rights"), kind: form.get("kind"), mediaUrl: `/media/${id}` };
      store.set(id, { asset, bytes });
      return json({ asset });
    }
    if (req.method === "PUT") return json({ value: JSON.parse(body).value, sha256: url.pathname.split("/").pop() });
    const media = url.pathname.match(/^\/media\/(.+)$/);
    if (media) { res.writeHead(200); return res.end(store.get(media[1]).bytes); }
    if (url.pathname === "/v1/library/assets") return json({ items: [...store.values()].map((x) => x.asset) });
    const hit = store.get(url.pathname.split("/").pop());
    return hit ? json({ asset: hit.asset }) : json({}, 404);
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  baseUrl = `http://127.0.0.1:${server.address().port}`;
});

after(() => {
  server?.close();
  rmSync(dir, { recursive: true, force: true });
});

const run = (args) =>
  new Promise((resolve) => {
    const env = { ...process.env, STUDIO_TOKEN: TOKEN, ATLAS_STUDIO_URL: baseUrl };
    const p = spawn("node", [SCRIPT, ...args], { cwd: repo, env });
    let out = "";
    p.stdout.on("data", (d) => (out += d));
    p.stderr.on("data", (d) => (out += d));
    p.on("close", (code) => resolve({ code, out }));
  });

const promoteArgs = (extra = []) => [
  ...extra, "--key", "anim:delivery_fixture", "--kind", "animationLibrary", "--tag", "anim-delivery-fixture",
  "--source-commit", "atlas-world-svc@test", "--verdict", "delivery fixture", "--rights", "owned",
  "--licence", "own work", "--visibility", "internal_rig", "--anims", ANIMS, "--dest-name", "delivery_fixture.glb",
  "--playback-report", reportPath,
];

test("--glb is not an option: exit 1, nothing sent, manifest unchanged", { skip: SKIP }, async () => {
  const before = readFileSync(manifestPath);
  const r = await run(promoteArgs(["--glb", fixturePath]));
  assert.equal(r.code, 1);
  assert.match(r.out, /Unknown option '--glb'/);
  assert.equal(requests.all, 0);
  assert.ok(readFileSync(manifestPath).equals(before));
});

test("positional fixture without a licence row is refused, manifest unchanged", { skip: SKIP }, async () => {
  const before = readFileSync(manifestPath);
  const r = await run(promoteArgs([fixturePath]));
  assert.equal(r.code, 1);
  assert.match(r.out, /license: 'delivery_fixture' not found/);
  assert.ok(readFileSync(manifestPath).equals(before));
  store.clear();
  rmSync(path.join(repo, "game-client/studio-cache", `${fixtureSha}.glb`), { force: true });
});

test("positional fixture with a temp licence row: exit 0, animationLibrary entry, cached bytes match", { skip: SKIP }, async () => {
  const ledger = readFileSync(licencesPath);
  writeFileSync(licencesPath, ledger + LICENCE_ROW);
  try {
    const uploads = requests.uploads;
    const r = await run(promoteArgs([fixturePath]));
    assert.equal(r.code, 0, r.out);
    assert.equal(requests.uploads, uploads + 1);
    const entry = JSON.parse(readFileSync(manifestPath, "utf8")).entries["anim:delivery_fixture"];
    assert.equal(entry.kind, "animationLibrary");
    assert.equal(entry.pull.sha256, fixtureSha);
    assert.equal(sha256(readFileSync(path.join(repo, "game-client/studio-cache", `${fixtureSha}.glb`))), fixtureSha);
  } finally {
    writeFileSync(licencesPath, ledger);
  }
});
