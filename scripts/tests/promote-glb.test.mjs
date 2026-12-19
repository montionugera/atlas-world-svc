// T1-02 (F-426). Every studio call is an injected fetch double; intake() is the real one.
import { after, test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { Document, NodeIO } from "../../atelier/asset-forge/node_modules/@gltf-transform/core/dist/index.js";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { checkSlotMeta, intake } from "../../atelier/asset-forge/intake.mjs";
import {
  CLICKTHROUGH_SCHEMA, CONTRACT_PATHS, createPinnedFetch, deriveDestName, main, PLAYBACK_SCHEMA, promoteGlb, SLOT_FIELDS,
  validateSlotJson,
} from "../promote-glb.mjs";

const BASE = "http://studio.test";
const KEY = "weapon:test-blade";
const hash = (b) => createHash("sha256").update(b).digest("hex");
const TMP = [];
const tmp = () => {
  const d = mkdtempSync(path.join(tmpdir(), "promote-glb-"));
  TMP.push(d);
  return d;
};
after(() => TMP.forEach((d) => rmSync(d, { recursive: true, force: true })));

// The smallest GLB that passes the real `weapon` rules.
async function weaponGlb() {
  const doc = new Document();
  const buffer = doc.createBuffer();
  const position = doc.createAccessor().setType("VEC3").setBuffer(buffer)
    .setArray(new Float32Array([0, 0, 0, 0.1, 0, 0, 0, 0.5, 0]));
  const prim = doc.createPrimitive().setAttribute("POSITION", position).setMaterial(doc.createMaterial("Weapon"));
  const scene = doc.createScene().addChild(doc.createNode("blade").setMesh(doc.createMesh("blade").addPrimitive(prim)));
  for (const name of ["grip_main", "tip", "butt", "rest_stow"]) scene.addChild(doc.createNode(name));
  doc.getRoot().getAsset().extras = { source: "test", license: "test", baked: "2026-01-01" };
  return Buffer.from(await new NodeIO().writeBinary(doc));
}
const GLB = await weaponGlb();
const SHA = hash(GLB);

async function animatedGlb(names) {
  const doc = new Document();
  const buffer = doc.createBuffer();
  const position = doc.createAccessor().setType("VEC3").setBuffer(buffer)
    .setArray(new Float32Array([0, 0, 0, 0.1, 0, 0, 0, 0.5, 0]));
  const node = doc.createNode("body").setMesh(doc.createMesh("body").addPrimitive(doc.createPrimitive().setAttribute("POSITION", position)));
  doc.createScene().addChild(node);
  for (const name of names) {
    const input = doc.createAccessor().setType("SCALAR").setBuffer(buffer).setArray(new Float32Array([0, 1]));
    const output = doc.createAccessor().setType("VEC3").setBuffer(buffer).setArray(new Float32Array([0, 0, 0, 0, 1, 0]));
    const sampler = doc.createAnimationSampler().setInput(input).setOutput(output).setInterpolation("LINEAR");
    const channel = doc.createAnimationChannel().setTargetNode(node).setTargetPath("translation").setSampler(sampler);
    doc.createAnimation(name).addSampler(sampler).addChannel(channel);
  }
  return Buffer.from(await new NodeIO().writeBinary(doc));
}
const ANIM_GLB = await animatedGlb(["Idle", "Walk", "Run", "Attack", "Attack2", "Death", "Block"]);
const FULL = { idle: "Idle", walk: "Walk", run: "Run", attack: "Attack", death: "Death" };
const ANIM_SHA = hash(ANIM_GLB);
const ANIM_ASSET = { id: "a1", sha256: ANIM_SHA, tags: ["t1"], rights: "owned", mediaUrl: "/media/a1.glb" };
const EMPTY_DENYLIST = path.join(tmp(), "seed-denylist.sha256");
writeFileSync(EMPTY_DENYLIST, "");

function sandbox() {
  const root = tmp();
  mkdirSync(path.join(root, "game-client/assets"), { recursive: true });
  mkdirSync(path.join(root, "art-source"), { recursive: true });
  const manifest = path.join(root, "game-client/assets/manifest.json");
  writeFileSync(manifest, `${JSON.stringify({ version: 2, entries: {} }, null, 2)}\n`);
  writeFileSync(path.join(root, "art-source/LICENSES.md"), "- test_blade: test\n");
  const glb = path.join(root, "blade.glb");
  writeFileSync(glb, GLB);
  return { root, manifest, glb, before: readFileSync(manifest, "utf8") };
}

const json = (body, status = 200) => new Response(JSON.stringify(body), { status });
const ASSET = { id: "a1", sha256: SHA, tags: ["t1"], rights: "owned", mediaUrl: "/media/a1.glb" };

// list: assets already in the studio; record: what a by-id refetch returns; uploaded: POST response.
function studio({
  list = [], record = ASSET, uploaded = ASSET, media = GLB,
  verdictStatus = 200, verdictBody = { verdict: { sha256: SHA, value: "keep", note: "alle-1" } },
} = {}) {
  const calls = [];
  const fetchImpl = async (url, init = {}) => {
    const { pathname } = new URL(url);
    const method = init.method ?? "GET";
    calls.push({ method, pathname, init });
    if (pathname === "/v1/library/assets") return json({ items: list, nextCursor: null });
    if (pathname === "/v1/library/assets/upload") return json(uploaded, 201);
    if (pathname.startsWith("/v1/library/verdicts/")) return json(verdictBody, verdictStatus);
    if (pathname === "/v1/library/assets/a1") return json(record);
    if (pathname === "/media/a1.glb") return new Response(media);
    return json({}, 404);
  };
  return { calls, fetchImpl, writes: () => calls.filter((c) => c.method !== "GET") };
}

async function run(box, fake, { args = {}, drop = [], flags = [], deps = {} } = {}) {
  const all = {
    key: KEY, kind: "weapon", tag: "t1", "source-commit": "abc123", verdict: "alle-1",
    rights: "owned", licence: "own work", ...args,
  };
  for (const d of drop) delete all[d];
  const errors = [];
  const argv = [box.glb, ...Object.entries(all).map(([k, v]) => `--${k}=${v}`), ...flags];
  const code = await main(argv, {
    fetchImpl: fake.fetchImpl, tokenFn: () => "tok", root: box.root, baseUrl: BASE,
    driftGate: async () => ({ ok: true }), log: () => {}, error: (m) => errors.push(m),
    seedDenylistPath: EMPTY_DENYLIST, ...deps,
  });
  return { code, errors: errors.join("\n") };
}

const REPO = fileURLToPath(new URL("../..", import.meta.url));
const CLIP_NAMES = Object.keys(JSON.parse(readFileSync(path.join(REPO, CONTRACT_PATHS.clipContract), "utf8")).clips);
const OUTFITS = ["outfit:elf_f_glaze_singer", "outfit:elf_f_silvercrest_vanguard", "outfit:elf_f_hearthbloom_scout"];

/** Copies the real F-441 contracts into a sandbox root; returns { relPath: sha256 }. */
function withContracts(root) {
  return Object.fromEntries(Object.values(CONTRACT_PATHS).map((rel) => {
    const bytes = readFileSync(path.join(REPO, rel));
    mkdirSync(path.dirname(path.join(root, rel)), { recursive: true });
    writeFileSync(path.join(root, rel), bytes);
    return [rel, hash(bytes)];
  }));
}

const POSE_CONTRACT = JSON.parse(readFileSync(path.join(REPO, CONTRACT_PATHS.animatedPoseContract), "utf8"));
const OUTFIT_SHAS = Object.fromEntries(OUTFITS.map((o, i) => [o, String(i + 1).repeat(64)]));
const OUTFIT_ENTRIES = Object.fromEntries(OUTFITS.map((o) => [o, { pull: { sha256: OUTFIT_SHAS[o] } }]));
const VIEWS = { phone: [390, 844], desktop: [1280, 800] };

/** 54 measured rows: every outfit x clip x viewport, within the pose contract's tolerances, with real motion. */
const evidenceRows = () => OUTFITS.flatMap((outfit) => CLIP_NAMES.flatMap((clip) => Object.entries(VIEWS).map(([viewport, [width, height]]) => ({
  outfit, clip, viewport, width, height, sampleFractions: [...POSE_CONTRACT.sampleFractions],
  maxAngularErrDeg: 0.12, maxPosErrM: 0.0004, nonZeroMotion: true, motionDeg: 14.5, pass: true,
}))));

/** Adds the 3 outfit manifest entries the evidence check pins against, keeping box.before in step. */
function withOutfitEntries(box) {
  const m = JSON.parse(readFileSync(box.manifest, "utf8"));
  Object.assign(m.entries, structuredClone(OUTFIT_ENTRIES));
  writeFileSync(box.manifest, `${JSON.stringify(m, null, 2)}\n`);
  box.before = readFileSync(box.manifest, "utf8");
}

/** Writes a passing Forge playback report for candidate sha into box (mutate edits it first); returns its path. */
function playbackReport(box, sha, mutate = () => {}) {
  const root = box.root;
  withOutfitEntries(box);
  const shas = withContracts(root);
  const report = {
    schema: PLAYBACK_SCHEMA,
    candidate: { sha256: sha },
    retargetContract: { path: CONTRACT_PATHS.retargetContract, sha256: shas[CONTRACT_PATHS.retargetContract] },
    clipContract: { path: CONTRACT_PATHS.clipContract, sha256: shas[CONTRACT_PATHS.clipContract] },
    animatedPoseContract: { path: CONTRACT_PATHS.animatedPoseContract, sha256: shas[CONTRACT_PATHS.animatedPoseContract] },
    servedOutfitSha256: { ...OUTFIT_SHAS },
    results: evidenceRows(),
    all_pass: true,
  };
  mutate(report);
  const file = path.join(root, `playback-${TMP.length}-${Math.random().toString(36).slice(2)}.json`);
  writeFileSync(file, JSON.stringify(report));
  return file;
}

const SOURCES = {
  forge: { mounted: true, mode: "release", branch: "release/1.6", sha: "6b75081", dirty: false },
  world: { mounted: true, mode: "release", branch: "release/1.48", sha: "661a383", dirty: false },
};
const healthyIndex = () => ({ sources: structuredClone(SOURCES), warnings: [], status: { stale: false, lastError: null, degraded: false } });

/** Inspector double: /api/index answers index(), every other path answers glb(). */
function inspector({ index = healthyIndex, glb = () => new Response(GLB) } = {}) {
  const seen = [];
  const fetchImpl = async (url, init = {}) => {
    seen.push({ url, init });
    return new URL(url).pathname === "/api/index" ? json(index()) : glb();
  };
  return { seen, fetchImpl };
}

const untouched = (box) => {
  assert.equal(readFileSync(box.manifest, "utf8"), box.before);
};
const noCache = (box) => assert.equal(existsSync(path.join(box.root, "game-client/studio-cache")), false);

test("SHA reuse: no upload, keep verdict, pinned intake writes the entry", async () => {
  const box = sandbox();
  const fake = studio({ list: [ASSET] });
  const r = await run(box, fake);
  assert.equal(r.code, 0, r.errors);
  assert.deepEqual(fake.writes().map((c) => `${c.method} ${c.pathname}`), [`PUT /v1/library/verdicts/${SHA}`]);
  assert.deepEqual(JSON.parse(fake.writes()[0].init.body), { value: "keep", note: "alle-1" });
  const entry = JSON.parse(readFileSync(box.manifest, "utf8")).entries[KEY];
  assert.equal(entry.pull.sha256, SHA);
  assert.equal(entry.sourceCommit, "abc123");
});

test("new asset: multipart upload carries the rights fields, then verdict", async () => {
  const box = sandbox();
  const fake = studio();
  const r = await run(box, fake);
  assert.equal(r.code, 0, r.errors);
  assert.deepEqual(fake.writes().map((c) => c.method), ["POST", "PUT"]);
  const form = fake.writes()[0].init.body;
  assert.equal(form.get("kind"), "prop");
  assert.equal(form.get("tags"), '["t1"]');
  assert.equal(form.get("rights"), "owned");
  assert.equal(form.get("licence"), "own work");
  assert.equal(form.get("originNote"), "abc123");
  assert.equal(form.get("file").name, "blade.glb");
});

test("verdict 403 is a hard fail with no intake", async () => {
  const box = sandbox();
  let intakes = 0;
  const r = await run(box, studio({ list: [ASSET], verdictStatus: 403 }), { deps: { intakeFn: async () => { intakes++; } } });
  assert.equal(r.code, 1);
  assert.match(r.errors, /http 403/);
  assert.equal(intakes, 0);
  untouched(box);
  noCache(box);
});

test("rights and licence guard rejects before any network call", async () => {
  const cases = [
    { args: { rights: "studio-private" } },
    { args: { rights: "owned" }, drop: ["licence"] },
    { args: { rights: "restricted" }, drop: ["licence"] },
    { args: { rights: "licensed" }, drop: ["licence"] },
    { args: { rights: "licensed" } },
  ];
  for (const c of cases) {
    const box = sandbox();
    const fake = studio();
    assert.equal((await run(box, fake, c)).code, 1, JSON.stringify(c));
    assert.equal(fake.calls.length, 0, JSON.stringify(c));
  }
});

test("server rights downgrade, lost tag or wrong sha exits 1", async () => {
  const bad = [{ rights: "reference" }, { rights: undefined }, { tags: [] }, { sha256: "0".repeat(64) }];
  for (const patch of bad) {
    const box = sandbox();
    const fake = studio({ uploaded: { ...ASSET, ...patch } });
    assert.equal((await run(box, fake)).code, 1, JSON.stringify(patch));
    assert.deepEqual(fake.writes().map((c) => c.method), ["POST"]);
    untouched(box);
  }
  for (const patch of [{ rights: "reference" }, { tags: ["other"] }]) {
    const box = sandbox();
    const fake = studio({ list: [{ ...ASSET, ...patch }] });
    assert.equal((await run(box, fake)).code, 1, JSON.stringify(patch));
    assert.equal(fake.writes().length, 0);
  }
});

test("dest-name is derived when omitted and rejected when invalid", async () => {
  assert.equal(deriveDestName(KEY), "test_blade.glb");
  assert.equal(deriveDestName("a:b:Big.Sword"), "big_sword.glb");
  assert.throws(() => deriveDestName("weapon:--"), /dest-name/);
  for (const bad of ["../x.glb", "Blade.glb", "a-b.glb", "blade", ""]) {
    const box = sandbox();
    const fake = studio();
    assert.equal((await run(box, fake, { args: { "dest-name": bad } })).code, 1, bad);
    assert.equal(fake.calls.length, 0, bad);
  }
});

test("reserved, unknown and conflicting slot keys are rejected before mutations", async () => {
  const slots = [
    ...["scene", "source", "license", "tier", "kind", "pull", "gen", "anims"].map((k) => ({ [k]: "x" })),
    { nope: 1 }, { sourceCommit: "other" }, { visibility: "public" }, [], "text",
  ];
  for (const slot of slots) {
    const box = sandbox();
    const fake = studio();
    const r = await run(box, fake, { args: { slot: JSON.stringify(slot), visibility: "internal_rig" } });
    assert.equal(r.code, 1, JSON.stringify(slot));
    assert.equal(fake.calls.length, 0, JSON.stringify(slot));
  }
  assert.throws(() => validateSlotJson("{"), /not valid JSON/);
});

test("SLOT_FIELDS matches the list intake() enforces", () => {
  const [message] = checkSlotMeta("weapon", { nope: 1 });
  assert.equal(message, `slot: unknown field(s) nope (allowed: ${SLOT_FIELDS.join(", ")})`);
});

test("record drift on the intake refetch aborts, live and dry-run", async () => {
  const drifts = [{ sha256: "0".repeat(64) }, { tags: [] }, { rights: undefined }, { rights: "reference" }, { rights: "weird" }];
  for (const patch of drifts) {
    for (const flags of [[], ["--dry-run"]]) {
      const box = sandbox();
      const r = await run(box, studio({ list: [ASSET], record: { ...ASSET, ...patch } }), { flags });
      assert.equal(r.code, 1, `${JSON.stringify(patch)} ${flags}`);
      assert.match(r.errors, /pin: /);
      untouched(box);
      noCache(box);
    }
  }
});

test("pinned fetch passes other routes and failed responses through", async () => {
  const pinned = createPinnedFetch(async (url) => json({}, url.endsWith("a1") ? 404 : 200),
    { assetId: "a1", expectedSha: SHA, expectedTag: "t1", expectedRights: "owned" });
  assert.equal((await pinned(`${BASE}/v1/library/assets/a1`)).status, 404);
  assert.equal((await pinned(`${BASE}/media/a1.glb`)).status, 200);
});

test("real intake: failing drift gate runs once and rolls the manifest back byte for byte", async () => {
  const box = sandbox();
  let gates = 0;
  const r = await run(box, studio({ list: [ASSET] }), { deps: { driftGate: async () => { gates++; return { ok: false }; } } });
  assert.equal(r.code, 1);
  assert.match(r.errors, /drift-gate: failed/);
  assert.equal(gates, 1);
  untouched(box);
});

test("pulled bytes that do not match the pinned sha exit 1", async () => {
  const box = sandbox();
  const r = await run(box, studio({ list: [ASSET], media: Buffer.from("other") }));
  assert.equal(r.code, 1);
  assert.match(r.errors, /sha256/);
  untouched(box);
  noCache(box);
});

test("--dry-run sends no POST/PUT and writes nothing", async () => {
  for (const list of [[], [ASSET]]) {
    const box = sandbox();
    const fake = studio({ list });
    const r = await run(box, fake, { flags: ["--dry-run"] });
    assert.equal(r.code, 0, r.errors);
    assert.equal(fake.writes().length, 0);
    assert.equal(fake.calls.some((c) => c.pathname.startsWith("/media/")), false);
    untouched(box);
    noCache(box);
  }
});

test("asset lookup follows the cursor and fails closed on a shapeless page", async () => {
  const box = sandbox();
  const fake = studio();
  const pages = [{ items: [], nextCursor: "n 2" }, { items: [ASSET] }];
  const paged = async (url, init) =>
    new URL(url).pathname === "/v1/library/assets" ? json(pages.shift()) : fake.fetchImpl(url, init);
  assert.equal((await run(box, { fetchImpl: paged })).code, 0);
  assert.equal(fake.writes().some((c) => c.method === "POST"), false);
  assert.equal((await run(sandbox(), { fetchImpl: async () => json({}) })).code, 1);
});

test("--verify-live requests the studio-cache path and exits 0 only on a byte match", async () => {
  const box = sandbox();
  writeFileSync(box.manifest, JSON.stringify({ entries: { [KEY]: { pull: { sha256: SHA } }, bad: { pull: { sha256: "x" } } } }));
  const seen = [];
  const check = (key, res, env = {}) => main(["--verify-live", key, "--manifest", box.manifest], {
    env, log: () => {}, error: () => {},
    fetchImpl: async (url) => {
      if (new URL(url).pathname === "/api/index") return json(healthyIndex());
      seen.push(url);
      return res();
    },
  });
  assert.equal(await check(KEY, () => new Response(GLB)), 0);
  assert.equal(seen[0], `http://127.0.0.1:4177/assets/world/game-client/studio-cache/${SHA}.glb`);
  assert.equal(await check(KEY, () => new Response(GLB), { ATLAS_INSPECTOR_URL: "http://other/" }), 0);
  assert.equal(seen[1], `http://other/assets/world/game-client/studio-cache/${SHA}.glb`);
  for (const status of [403, 404]) assert.equal(await check(KEY, () => new Response(GLB, { status })), 1);
  assert.equal(await check(KEY, () => new Response("other")), 1);
  assert.equal(await check(KEY, () => { throw new Error("network"); }), 1);
  assert.equal(await check("missing", () => new Response(GLB)), 1);
  assert.equal(await check("bad", () => new Response(GLB)), 1);
});

test("a GLB under Shared/reviews needs a non-empty --verdict", async () => {
  const box = sandbox();
  const dir = path.join(box.root, "Shared/reviews/x");
  mkdirSync(dir, { recursive: true });
  box.glb = path.join(dir, "blade.glb");
  writeFileSync(box.glb, GLB);
  for (const c of [{ drop: ["verdict"] }, { args: { verdict: "" } }]) {
    const fake = studio();
    const r = await run(box, fake, c);
    assert.equal(r.code, 1);
    assert.match(r.errors, /Shared\/reviews/);
    assert.equal(fake.calls.length, 0);
  }
});

test("the CLI itself runs and exits 1 on a refused invocation", () => {
  const cli = fileURLToPath(new URL("../promote-glb.mjs", import.meta.url));
  const r = spawnSync(process.execPath, [cli, "nope.glb"], { encoding: "utf8" });
  assert.equal(r.status, 1);
  assert.match(r.stderr, /promote-glb: --verdict is required/);
});

test("H1: redirects and unverified verdict responses are rejected on studio and verify-live", async () => {
  for (const verdictStatus of [301, 302, 303, 307]) {
    const box = sandbox();
    const fake = studio({ list: [ASSET], verdictStatus });
    const r = await run(box, fake);
    assert.equal(r.code, 1, `status ${verdictStatus}`);
    assert.match(r.errors, /redirect/);
    assert.equal(fake.calls.every((c) => c.init.redirect === "manual"), true);
    untouched(box);
    noCache(box);
  }
  for (const verdictBody of [{}, { verdict: { sha256: "0".repeat(64), value: "keep" } }, { verdict: { sha256: SHA, value: "reject" } }]) {
    const box = sandbox();
    const fake = studio({ list: [ASSET], verdictBody });
    const r = await run(box, fake);
    assert.equal(r.code, 1, JSON.stringify(verdictBody));
    assert.match(r.errors, /verdict: unexpected response/);
    untouched(box);
    noCache(box);
  }
  const box = sandbox();
  writeFileSync(box.manifest, JSON.stringify({ entries: { [KEY]: { pull: { sha256: SHA } } } }));
  const seenInit = [];
  const checkLive = (resFactory) => main(["--verify-live", KEY, "--manifest", box.manifest], {
    log: () => {}, error: () => {},
    fetchImpl: async (_url, init) => { seenInit.push(init); return resFactory(); },
  });
  assert.equal(await checkLive(() => new Response(GLB, { status: 302 })), 1);
  assert.equal(seenInit[0]?.redirect, "manual");
  const redirectedOk = new Response(GLB, { status: 200 });
  Object.defineProperty(redirectedOk, "redirected", { value: true });
  assert.equal(await checkLive(() => redirectedOk), 1);
});

test("H2: non-GLB (e.g. PNG) and corrupt GLB bytes are rejected before any token or network call", async () => {
  const png = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13, 73, 72, 68, 82, 0, 0, 0, 1]);
  const badMagic = Buffer.alloc(24, 0);
  const badLen = Buffer.from(GLB);
  badLen.writeUInt32LE(GLB.length + 4, 8);

  // Case A: remove BIN chunk and fix total header length while leaving JSON buffer.byteLength intact.
  const jsonLen = GLB.readUInt32LE(12);
  const binOffset = 20 + jsonLen;
  const missingBin = Buffer.from(GLB.subarray(0, binOffset));
  missingBin.writeUInt32LE(missingBin.length, 8);

  // Case B: declare BIN chunk length larger than available bytes.
  const badBinLen = Buffer.from(GLB);
  badBinLen.writeUInt32LE(badBinLen.readUInt32LE(binOffset) + 4, binOffset);

  // Case C: set asset.version to "1.0" inside JSON chunk while keeping valid chunk/total lengths.
  const doc = JSON.parse(GLB.subarray(20, binOffset).toString("utf8"));
  doc.asset.version = "1.0";
  let rawJson = Buffer.from(JSON.stringify(doc), "utf8");
  const pad = (4 - (rawJson.length % 4)) % 4;
  if (pad) rawJson = Buffer.concat([rawJson, Buffer.alloc(pad, 0x20)]);
  const jsonChunkHdr = Buffer.alloc(8);
  jsonChunkHdr.writeUInt32LE(rawJson.length, 0);
  jsonChunkHdr.writeUInt32LE(0x4e4f534a, 4);
  const binChunk = GLB.subarray(binOffset);
  const v1Glb = Buffer.concat([Buffer.from(GLB.subarray(0, 12)), jsonChunkHdr, rawJson, binChunk]);
  v1Glb.writeUInt32LE(v1Glb.length, 8);

  // Case D & E: truncated BIN chunk with rewritten container/chunk lengths (32/36 and 24/36) while JSON buffer stays 36.
  const truncateBin = (dropBytes) => {
    const out = Buffer.from(GLB.subarray(0, GLB.length - dropBytes));
    out.writeUInt32LE(out.length, 8);
    out.writeUInt32LE(GLB.readUInt32LE(binOffset) - dropBytes, binOffset);
    return out;
  };
  const truncBin32 = truncateBin(4);
  const truncBin24 = truncateBin(12);

  const cases = [
    ["png", png],
    ["badMagic", badMagic],
    ["badLen", badLen],
    ["missingBin", missingBin],
    ["badBinLen", badBinLen],
    ["v1Asset", v1Glb],
    ["truncBin32", truncBin32],
    ["truncBin24", truncBin24],
  ];
  for (const [label, payload] of cases) {
    for (const flags of [[], ["--dry-run"]]) {
      const box = sandbox();
      writeFileSync(box.glb, payload);
      const fake = studio();
      let tokenCalls = 0;
      const r = await run(box, fake, { flags, deps: { tokenFn: () => { tokenCalls++; return "tok"; } } });
      assert.equal(r.code, 1, `${label} ${flags}`);
      assert.match(r.errors, /glb: /, `${label} ${flags}`);
      assert.equal(tokenCalls, 0, `${label} ${flags}`);
      assert.equal(fake.calls.length, 0, `${label} ${flags}`);
      untouched(box);
      noCache(box);
    }
  }
});

test("H3: cross-mode CLI flags are rejected before any mutation or fetch", async () => {
  const box = sandbox();
  for (const args of [{ manifest: box.manifest }, { "inspector-url": "http://127.0.0.1:4177" }]) {
    const fake = studio({ list: [ASSET] });
    const r = await run(box, fake, { args });
    assert.equal(r.code, 1, JSON.stringify(args));
    assert.match(r.errors, /only supported with --verify-live/);
    assert.equal(fake.calls.length, 0);
    untouched(box);
  }
  for (const extra of [["--key", KEY], ["--dry-run"], ["--rights", "owned"]]) {
    let fetched = 0;
    const errors = [];
    const code = await main(["--verify-live", KEY, "--manifest", box.manifest, ...extra], {
      log: () => {}, error: (m) => errors.push(m),
      fetchImpl: async () => { fetched++; return new Response(GLB); },
    });
    assert.equal(code, 1, extra.join(" "));
    assert.match(errors.join("\n"), /cannot be used with --verify-live/);
    assert.equal(fetched, 0);
  }
});

test("non-array tags, invalid asset id, and refetched id mismatch fail closed before writes", async () => {
  for (const patch of [{ tags: "t1" }, { id: "" }, { id: "../evil" }]) {
    const box = sandbox();
    const fake = studio({ list: [{ ...ASSET, ...patch }] });
    assert.equal((await run(box, fake)).code, 1, `reuse ${JSON.stringify(patch)}`);
    assert.equal(fake.writes().length, 0);
  }
  for (const patch of [{ tags: "t1" }, { id: "" }, { id: "a/b" }]) {
    const box = sandbox();
    const fake = studio({ uploaded: { ...ASSET, ...patch } });
    assert.equal((await run(box, fake)).code, 1, `upload ${JSON.stringify(patch)}`);
    assert.deepEqual(fake.writes().map((c) => c.method), ["POST"]);
    untouched(box);
  }
  const box = sandbox();
  const r = await run(box, studio({ list: [ASSET], record: { ...ASSET, id: "other-id" } }));
  assert.equal(r.code, 1);
  assert.match(r.errors, /pin: record id/);
  untouched(box);
  noCache(box);
});

test("--anims forwards parsed clip map to intake and rejects malformed JSON or non-object before writes", async () => {
  for (const bad of ["{bad", "[]", '"idle"', "7"]) {
    const box = sandbox();
    const fake = studio({ list: [ASSET] });
    const r = await run(box, fake, { args: { anims: bad } });
    assert.equal(r.code, 1, bad);
    assert.match(r.errors, /--anims must be/);
    assert.equal(fake.calls.length, 0);
    untouched(box);
  }
  const positives = [
    ["character", FULL],
    ["character", { ...FULL, attack: ["Attack", "Attack2"] }],
    ["modularBase", FULL],
    ["modularBase", { ...FULL, attack: ["Attack", "Attack2"], block: "Block" }],
  ];
  for (const [kind, anims] of positives) {
    const box = animBox();
    const fake = studio({ list: [ANIM_ASSET], verdictBody: { verdict: { sha256: ANIM_SHA, value: "keep" } } });
    let captured = null;
    const r = await run(box, fake, {
      args: { kind, anims: JSON.stringify(anims), ...(kind === "character" ? { "playback-report": playbackReport(box, ANIM_SHA) } : {}) },
      deps: {
        intakeFn: async (_p, opts) => {
          captured = opts.anims;
          mkdirSync(path.join(box.root, "game-client/studio-cache"), { recursive: true });
          writeFileSync(path.join(box.root, "game-client/studio-cache", `${ANIM_SHA}.glb`), ANIM_GLB);
          return { ok: true, actions: [] };
        },
      },
    });
    assert.equal(r.code, 0, r.errors);
    assert.deepEqual(captured, anims);
  }
});

function animBox() {
  const box = sandbox();
  writeFileSync(box.glb, ANIM_GLB);
  return box;
}

test("#619: invalid --anims is refused in prepare with zero token, fetch or intake calls", async () => {
  const cases = [
    { kind: "character", anims: '{"idle":123}', err: /anims: 'idle' must be a clip name/ },
    { kind: "character", anims: '{"idle":"absent"}', err: /anims: 'idle' references missing GLB clip 'absent'/ },
    { kind: "character", anims: '{"idle":["Idle","absent"]}', err: /anims: 'idle' references missing GLB clip 'absent'/ },
    { kind: "character", anims: '{"bogus_state":"Idle"}', err: /anims: unknown state\(s\) bogus_state/ },
    { kind: "character", anims: "{}", err: /anims: required state 'idle' has no clip/ },
    { kind: "character", anims: '{"idle":"Idle"}', err: /anims: required state 'walk' has no clip/ },
    { kind: "modularBase", anims: '{"idle":"Idle"}', err: /anims: required state 'walk' has no clip/ },
    { kind: "character", anims: undefined, err: /anims: 'idle' references missing GLB clip 'idle'/ },
    { kind: "character", anims: "null", err: /anims: 'idle' references missing GLB clip 'idle'/ },
    { kind: "modularBase", anims: undefined, err: /anims: 'idle' references missing GLB clip 'idle'/ },
    { kind: "modularBase", anims: "null", err: /anims: 'idle' references missing GLB clip 'idle'/ },
    { kind: "weapon", anims: '{"idle":"Idle"}', err: /anims: unknown state\(s\) idle/ },
    { kind: "outfitPart", anims: '{"idle":"Idle"}', err: /anims: outfitPart carries no clips; anims must be null/ },
    { kind: "hairPart", anims: '{"idle":"Idle"}', err: /anims: hairPart carries no clips; anims must be null/ },
  ];
  const paths = [
    { name: "dry-run fresh", list: [], flags: ["--dry-run"] },
    { name: "fresh upload", list: [], flags: [] },
    { name: "reuse", list: [ANIM_ASSET], flags: [] },
  ];
  for (const c of cases) {
    for (const p of paths) {
      const box = animBox();
      const fake = studio({ list: p.list });
      let tokens = 0;
      let intakes = 0;
      const r = await run(box, fake, {
        args: { kind: c.kind, ...(c.anims === undefined ? {} : { anims: c.anims }) },
        flags: p.flags,
        deps: { tokenFn: () => { tokens += 1; return "tok"; }, intakeFn: async () => { intakes += 1; return { ok: true }; } },
      });
      const label = `${c.kind} ${c.anims} ${p.name}`;
      assert.equal(r.code, 1, label);
      assert.match(r.errors, c.err, label);
      assert.equal(tokens, 0, label);
      assert.equal(fake.calls.length, 0, label);
      assert.equal(intakes, 0, label);
      untouched(box);
      noCache(box);
    }
  }
});

test("#619: explicit --anims null is treated like omission", async () => {
  const box = sandbox();
  const r = await run(box, studio({ list: [ASSET] }), { args: { anims: "null" } });
  assert.equal(r.code, 0, r.errors);
  const entry = JSON.parse(readFileSync(box.manifest, "utf8")).entries[KEY];
  assert.equal(entry.pull.sha256, SHA);
  assert.equal(entry.anims, undefined);
  for (const kind of ["outfitPart", "hairPart"]) {
    const mbox = sandbox();
    const fake = studio({ list: [ASSET] });
    const m = await run(mbox, fake, { args: { kind, anims: "null" } });
    assert.equal(m.code, 1, kind);
    assert.doesNotMatch(m.errors, /anims/, kind);
    assert.match(m.errors, /slot/, kind);
    assert.equal(fake.calls.length, 0, kind);
  }
});

test("#619: prepare() and real intake() agree on --anims", async () => {
  const intakeOnly = async (kind, anims) => {
    const box = animBox();
    const fake = studio({ list: [ANIM_ASSET], record: ANIM_ASSET, media: ANIM_GLB });
    return intake(null, {
      key: "char:test", kind, root: box.root, destName: "test.glb", anims, sourceCommit: "abc123", dryRun: false,
      driftGate: async () => ({ ok: true }),
      studio: { assetId: "a1", tag: "t1", token: "tok", baseUrl: BASE, fetchImpl: fake.fetchImpl },
    });
  };
  const rejected = [
    ["character", { idle: "Idle" }, /required state 'walk' has no clip/, /clips: state 'walk' -> expected clip 'undefined'/],
    ["character", { ...FULL, idle: "absent" }, /'idle' references missing GLB clip 'absent'/, /clips: state 'idle' -> expected clip 'absent'/],
    ["character", { bogus_state: "Idle" }, /unknown state\(s\) bogus_state/, /unknown state\(s\) bogus_state/],
    ["character", null, /'idle' references missing GLB clip 'idle'/, /clips: state 'idle' -> expected clip 'idle'/],
    ["outfitPart", { idle: "Idle" }, /carries no clips/, /unknown state\(s\) idle/],
  ];
  for (const [kind, anims, prepareErr, intakeErr] of rejected) {
    const label = `${kind} ${JSON.stringify(anims)}`;
    const real = await intakeOnly(kind, anims);
    assert.equal(real.ok, false, label);
    assert.match(real.failures.join("; "), intakeErr, `intake ${label}`);
    const box = animBox();
    const fake = studio({ list: [ANIM_ASSET] });
    const r = await run(box, fake, { args: { kind, anims: JSON.stringify(anims) }, flags: ["--dry-run"] });
    assert.equal(r.code, 1, label);
    assert.match(r.errors, prepareErr, `prepare ${label}`);
    assert.equal(fake.calls.length, 0);
  }
  const real = await intakeOnly("character", FULL);
  assert.doesNotMatch(real.failures?.join("; ") ?? "", /anims|clip/, "real intake accepts the clip map prepare accepts");
});

test("#619: a sparse clip array is refused in prepare with zero token, fetch or intake calls", async () => {
  const sparse = [{ ...FULL, idle: Array(1) }, { ...FULL, attack: ["Attack", , "Attack2"] }]; // eslint-disable-line no-sparse-arrays
  for (const anims of sparse) {
    for (const [name, list, dryRun] of [["dry-run fresh", [], true], ["fresh upload", [], false], ["reuse", [ANIM_ASSET], false]]) {
      const box = animBox();
      const fake = studio({ list });
      let tokens = 0;
      let intakes = 0;
      await assert.rejects(promoteGlb({
        glb: box.glb, key: KEY, kind: "character", tag: "t1", sourceCommit: "abc123", verdict: "alle-1",
        rights: "owned", licence: "own work", anims, dryRun,
      }, {
        fetchImpl: fake.fetchImpl, tokenFn: () => { tokens += 1; return "tok"; },
        intakeFn: async () => { intakes += 1; return { ok: true }; },
        root: box.root, baseUrl: BASE, log: () => {}, seedDenylistPath: EMPTY_DENYLIST,
      }), /anims: '(idle|attack)' must be a clip name or a non-empty list of clip names/, name);
      assert.equal(tokens, 0, name);
      assert.equal(fake.calls.length, 0, name);
      assert.equal(intakes, 0, name);
      untouched(box);
      noCache(box);
    }
  }
});

// F-441: Forge playback report gate (pre-promotion) and live Inspector parity gate (post-pull).
const ANIM_FULL = JSON.stringify(FULL);
const LIB_GLB = await animatedGlb(CLIP_NAMES);
const LIB_ANIMS = JSON.stringify({ idle: "Idle", walk: "Walk", run: "Run", combat_idle: "CombatIdle", attack: "Attack_1H_1", hit: "Hit", death: "Death" });
const OUTFIT_SLOT = JSON.stringify({
  slot: "outfit", hideBodyRegions: ["head", "torso", "arms", "legs", "hands", "feet"], baseSkeleton: "char_elf_f_base",
  cappedScalp: true, faceMaterial: "Face", rights: "owned",
});
async function promoteAnim(box, { report, kind = "character", flags = [], anims = ANIM_FULL, slot } = {}) {
  const fake = studio({ list: [ANIM_ASSET], verdictBody: { verdict: { sha256: ANIM_SHA, value: "keep" } } });
  let intakes = 0;
  const r = await run(box, fake, {
    args: { kind, anims, ...(slot ? { slot } : {}), ...(report ? { "playback-report": report } : {}) },
    flags,
    deps: {
      intakeFn: async () => {
        intakes += 1;
        mkdirSync(path.join(box.root, "game-client/studio-cache"), { recursive: true });
        writeFileSync(path.join(box.root, "game-client/studio-cache", `${ANIM_SHA}.glb`), ANIM_GLB);
        return { ok: true, actions: [] };
      },
    },
  });
  return { ...r, intakes, fake };
}

test("F-441 playback report: a valid 3 x 9 report promotes; a missing one refuses rigged kinds before any network", async () => {
  const ok = animBox();
  const pass = await promoteAnim(ok, { report: playbackReport(ok, ANIM_SHA) });
  assert.equal(pass.code, 0, pass.errors);
  assert.equal(pass.intakes, 1);
  for (const kind of ["character", "animationLibrary", "wholeBodyOutfit"]) {
    const box = animBox();
    if (kind === "animationLibrary") writeFileSync(box.glb, LIB_GLB);
    const r = await promoteAnim(box, {
      kind, anims: { animationLibrary: LIB_ANIMS, wholeBodyOutfit: "null" }[kind], slot: kind === "wholeBodyOutfit" ? OUTFIT_SLOT : undefined,
    });
    assert.equal(r.code, 1, kind);
    assert.match(r.errors, /--playback-report is required/, kind);
    assert.equal(r.fake.calls.length, 0, kind);
    assert.equal(r.intakes, 0, kind);
    untouched(box);
  }
  const weapon = sandbox();
  const w = await run(weapon, studio({ list: [ASSET] }));
  assert.equal(w.code, 0, `weapons need no playback report: ${w.errors}`);
});

test("F-441 playback report: unreadable, mismatched, stale or incomplete reports fail closed with zero network", async () => {
  const cases = [
    ["missing file", (box) => path.join(box.root, "nope.json"), /playback-report: cannot read/],
    ["not JSON", (box) => { const f = path.join(box.root, "bad.json"); writeFileSync(f, "{"); return f; }, /playback-report: cannot read/],
    ["wrong schema", (box) => playbackReport(box, ANIM_SHA, (r) => { r.schema = "x"; }), /schema/],
    ["other candidate", (box) => playbackReport(box, SHA), /candidate sha256/],
    ["stale retarget contract", (box) => playbackReport(box, ANIM_SHA, (r) => { r.retargetContract.sha256 = "0".repeat(64); }), /retargetContract sha256 .*\(stale report\)/],
    ["stale clip contract", (box) => playbackReport(box, ANIM_SHA, (r) => { r.clipContract.sha256 = SHA; }), /clipContract sha256/],
    ["one clip failed", (box) => playbackReport(box, ANIM_SHA, (r) => { r.results[13].pass = false; }), /did not pass/],
    ["53 of 54", (box) => playbackReport(box, ANIM_SHA, (r) => { r.results.pop(); }), /53\/54 outfit x clip x viewport results; missing outfit:elf_f_hearthbloom_scout x Death @ desktop/],
    ["duplicate row", (box) => playbackReport(box, ANIM_SHA, (r) => { r.results[1] = { ...r.results[0] }; }), /duplicate result/],
    ["two outfits", (box) => playbackReport(box, ANIM_SHA, (r) => { r.results = r.results.filter((x) => x.outfit !== OUTFITS[2]); }), /36\/54 outfit x clip x viewport results/],
    ["made-up outfits", (box) => playbackReport(box, ANIM_SHA, (r) => { r.results.forEach((x, i) => { x.outfit = "abc"[Math.floor(i / 18)]; }); }), /unknown outfit 'a'/],
    ["stale animated pose contract", (box) => playbackReport(box, ANIM_SHA, (r) => { delete r.animatedPoseContract; }), /animatedPoseContract sha256 undefined/],
    ["unknown clip", (box) => playbackReport(box, ANIM_SHA, (r) => { r.results[0].clip = "Dance"; }), /unknown clip 'Dance'/],
    ["all_pass false", (box) => playbackReport(box, ANIM_SHA, (r) => { r.all_pass = false; }), /all_pass/],
    ["results not array", (box) => playbackReport(box, ANIM_SHA, (r) => { r.results = {}; }), /results is not an array/],
  ];
  for (const [name, make, err] of cases) {
    for (const flags of [[], ["--dry-run"]]) {
      const box = animBox();
      const r = await promoteAnim(box, { report: make(box), flags });
      assert.equal(r.code, 1, name);
      assert.match(r.errors, err, name);
      assert.equal(r.fake.calls.length, 0, name);
      assert.equal(r.intakes, 0, name);
      untouched(box);
      noCache(box);
    }
  }
  const box = animBox();
  const report = playbackReport(box, ANIM_SHA);
  writeFileSync(path.join(box.root, CONTRACT_PATHS.clipContract), "{\"clips\":{}}");
  const edited = await promoteAnim(box, { report });
  assert.equal(edited.code, 1, "a contract edited after the playback run makes the report stale");
  assert.match(edited.errors, /clipContract sha256/);
});

/** A live sandbox: manifest with KEY pulled at SHA, contracts on disk, and a matching passing clickthrough report. */
function liveBox(mutate = () => {}) {
  const box = sandbox();
  writeFileSync(box.manifest, JSON.stringify({ entries: { [KEY]: { pull: { sha256: SHA } }, ...structuredClone(OUTFIT_ENTRIES) } }));
  const contracts = withContracts(box.root);
  const report = {
    schema: CLICKTHROUGH_SCHEMA, all_pass: true, clickthrough_verified: true, failures: [],
    sources: { forge: { branch: SOURCES.forge.branch, sha: SOURCES.forge.sha }, world: { branch: SOURCES.world.branch, sha: SOURCES.world.sha } },
    manifestSha256: hash(readFileSync(box.manifest)), contracts, live_glb_sha256s: { [KEY]: SHA },
    servedOutfitSha256: { ...OUTFIT_SHAS }, results: evidenceRows(),
  };
  mutate(report);
  const file = path.join(box.root, "clickthrough-report.json");
  writeFileSync(file, JSON.stringify(report));
  return { ...box, report: file };
}

async function live(box, { index, glb, click = true } = {}) {
  const errors = [];
  const fake = inspector({ index, glb });
  const code = await main(["--verify-live", KEY, "--manifest", box.manifest, ...(click ? ["--require-live-clickthrough", box.report] : [])], {
    log: () => {}, error: (m) => errors.push(m), fetchImpl: fake.fetchImpl,
  });
  return { code, errors: errors.join("\n"), seen: fake.seen };
}

test("F-441 --verify-live: healthy index + served bytes + pinned clickthrough passes; index is checked first", async () => {
  const box = liveBox();
  const r = await live(box);
  assert.equal(r.code, 0, r.errors);
  assert.equal(new URL(r.seen[0].url).pathname, "/api/index");
  assert.equal(r.seen.every((s) => s.init.redirect === "manual"), true);
  assert.equal((await live(box, { click: false })).code, 0, "clickthrough is opt-in on the command line");
});

test("F-441 --verify-live: a degraded, stale or non-release /api/index fails even when the GLB bytes match", async () => {
  const bad = [
    ["degraded", (i) => { i.status.degraded = true; i.warnings = ["x"]; }, /degraded/],
    ["no status", (i) => { delete i.status; }, /degraded/],
    ["stale", (i) => { i.status.stale = true; i.status.lastError = "scan failed"; }, /stale \(scan failed\)/],
    ["forge unmounted", (i) => { i.sources.forge.mounted = false; }, /forge source is not a clean active release/],
    ["world on main", (i) => { i.sources.world.mode = "main"; }, /world source is not a clean active release/],
    ["world dirty", (i) => { i.sources.world.dirty = true; }, /world source/],
    ["world-only build", (i) => { delete i.sources.forge; }, /forge source/],
  ];
  for (const [name, edit, err] of bad) {
    const box = liveBox();
    const r = await live(box, { index: () => { const i = healthyIndex(); edit(i); return i; }, click: false });
    assert.equal(r.code, 1, name);
    assert.match(r.errors, err, name);
  }
  const box = liveBox();
  const r503 = await main(["--verify-live", KEY, "--manifest", box.manifest], {
    log: () => {}, error: () => {}, fetchImpl: async () => json({ error: "no snapshot yet" }, 503),
  });
  assert.equal(r503, 1);
});

test("F-441 --require-live-clickthrough: missing, failing, stale-revision and mismatched-SHA reports fail closed", async () => {
  const cases = [
    ["missing report", null, /live-clickthrough: cannot read/],
    ["wrong schema", (r) => { r.schema = "atlas.inspector-clickthrough/v0"; }, /schema/],
    ["failing run", (r) => { r.all_pass = false; }, /not a pass/],
    ["failures listed", (r) => { r.failures = [{ id: "x" }]; }, /not a pass/],
    ["no failures field", (r) => { delete r.failures; }, /not a pass/],
    ["failures not an array", (r) => { r.failures = ""; }, /not a pass/],
    ["stale forge revision", (r) => { r.sources.forge.sha = "735a28a"; }, /forge revision .*\(stale report\)/],
    ["stale world branch", (r) => { r.sources.world.branch = "release/1.47"; }, /world revision/],
    ["no revisions", (r) => { delete r.sources; }, /forge revision/],
    ["manifest changed", (r) => { r.manifestSha256 = "0".repeat(64); }, /manifestSha256/],
    ["retarget contract sha", (r) => { r.contracts[CONTRACT_PATHS.retargetContract] = SHA; }, /contract .*humanoid_retarget_v1/],
    ["animated pose contract missing", (r) => { delete r.contracts[CONTRACT_PATHS.animatedPoseContract]; }, /animated_poses/],
    ["served glb sha", (r) => { r.live_glb_sha256s[KEY] = "0".repeat(64); }, /live_glb_sha256s/],
    ["glb missing from report", (r) => { r.live_glb_sha256s = {}; }, /live_glb_sha256s/],
  ];
  for (const [name, mutate, err] of cases) {
    const box = liveBox(mutate ?? (() => {}));
    if (mutate === null) rmSync(box.report);
    const r = await live(box);
    assert.equal(r.code, 1, name);
    assert.match(r.errors, err, name);
  }
  const edited = liveBox();
  writeFileSync(path.join(edited.root, CONTRACT_PATHS.clipContract), "{}");
  const e = await live(edited);
  assert.equal(e.code, 1, "a contract edited after the clickthrough makes it stale");
  assert.match(e.errors, /humanoid_f_v1\.contract\.json/);
  const wrongBytes = liveBox();
  const w = await live(wrongBytes, { glb: () => new Response("other") });
  assert.equal(w.code, 1);
  assert.match(w.errors, /served sha256/);
});

test("F-441 cross-mode: --playback-report is promote-only and --require-live-clickthrough verify-only", async () => {
  const box = liveBox();
  const errors = [];
  const code = await main(["--verify-live", KEY, "--manifest", box.manifest, "--playback-report", box.report], {
    log: () => {}, error: (m) => errors.push(m), fetchImpl: inspector().fetchImpl,
  });
  assert.equal(code, 1);
  assert.match(errors.join("\n"), /--playback-report cannot be used with --verify-live/);
  const p = sandbox();
  const fake = studio({ list: [ASSET] });
  const r = await run(p, fake, { args: { "require-live-clickthrough": box.report } });
  assert.equal(r.code, 1);
  assert.match(r.errors, /only supported with --verify-live/);
  assert.equal(fake.calls.length, 0);
});

// F-441 tightening: aggregate pass booleans are never evidence; both paths need measured rows per outfit x clip x viewport.
const EVIDENCE_CASES = [
  ["missing phone viewport", (r) => { r.results = r.results.filter((x) => x.viewport !== "phone"); }, /27\/54 .*missing outfit:elf_f_glaze_singer x Idle @ phone/],
  ["missing desktop viewport", (r) => { r.results = r.results.filter((x) => x.viewport !== "desktop"); }, /27\/54 .*missing outfit:elf_f_glaze_singer x Idle @ desktop/],
  ["one desktop tuple missing", (r) => { r.results.splice(r.results.findIndex((x) => x.clip === "Attack_1H_2" && x.viewport === "desktop"), 1); }, /53\/54 .*Attack_1H_2 @ desktop/],
  ["unknown viewport", (r) => { r.results[0].viewport = "tablet"; }, /unknown viewport 'tablet'/],
  ["phone at the wrong size", (r) => { r.results[0].width = 1280; }, /viewport 1280x844 != 390x844/],
  ["absent angular evidence", (r) => { delete r.results[5].maxAngularErrDeg; }, /maxAngularErrDeg undefined is not a measured value/],
  ["non-numeric angular evidence", (r) => { r.results[5].maxAngularErrDeg = "0.1"; }, /maxAngularErrDeg "0.1"/],
  ["angular error over tolerance", (r) => { r.results[5].maxAngularErrDeg = 1.5; }, /maxAngularErrDeg 1.5 is not a measured value <= 1/],
  ["absent positional evidence", (r) => { delete r.results[6].maxPosErrM; }, /maxPosErrM undefined/],
  ["positional error over tolerance", (r) => { r.results[6].maxPosErrM = 0.01; }, /maxPosErrM 0.01 is not a measured value <= 0.002/],
  ["null positional evidence", (r) => { r.results[6].maxPosErrM = null; }, /maxPosErrM null/],
  ["no motion flag", (r) => { r.results[7].nonZeroMotion = false; }, /no measured motion/],
  ["zero measured motion", (r) => { r.results[7].motionDeg = 0; }, /no measured motion \(nonZeroMotion=true, motionDeg=0\)/],
  ["empty sample fractions", (r) => { r.results[8].sampleFractions = []; }, /sampleFractions \[\] !=/],
  ["missing sample fractions", (r) => { delete r.results[8].sampleFractions; }, /sampleFractions undefined !=/],
  ["bare boolean-only rows", (r) => { r.results = r.results.map(({ outfit, clip, viewport, pass }) => ({ outfit, clip, viewport, pass })); }, /viewport undefinedxundefined/],
  ["bare aggregate pass, no rows", (r) => { delete r.results; }, /results is not an array/],
  ["row is not an object", (r) => { r.results[0] = true; }, /a result row is not an object/],
  ["missing per-outfit sha map", (r) => { delete r.servedOutfitSha256; }, /servedOutfitSha256\["outfit:elf_f_glaze_singer"\] undefined != manifest/],
  ["one per-outfit sha missing", (r) => { delete r.servedOutfitSha256[OUTFITS[2]]; }, /servedOutfitSha256\["outfit:elf_f_hearthbloom_scout"\] undefined/],
  ["per-outfit sha swapped", (r) => { r.servedOutfitSha256[OUTFITS[0]] = OUTFIT_SHAS[OUTFITS[1]]; }, /servedOutfitSha256\["outfit:elf_f_glaze_singer"\] 2{64} != manifest 1{64}/],
];

test("F-441 playback report: missing viewports, measured evidence or per-outfit SHAs fail closed with zero network", async () => {
  for (const [name, mutate, err] of EVIDENCE_CASES) {
    const box = animBox();
    const r = await promoteAnim(box, { report: playbackReport(box, ANIM_SHA, mutate) });
    assert.equal(r.code, 1, name);
    assert.match(r.errors, new RegExp(`playback-report: .*${err.source}`), name);
    assert.equal(r.fake.calls.length, 0, name);
    assert.equal(r.intakes, 0, name);
    untouched(box);
  }
  const unpulled = animBox();
  const report = playbackReport(unpulled, ANIM_SHA);
  writeFileSync(unpulled.manifest, JSON.stringify({ version: 2, entries: {} }));
  unpulled.before = readFileSync(unpulled.manifest, "utf8");
  const u = await promoteAnim(unpulled, { report });
  assert.equal(u.code, 1);
  assert.match(u.errors, /manifest entries\["outfit:elf_f_glaze_singer"\]\.pull\.sha256 is missing/);
});

test("F-441 --require-live-clickthrough: the same measured evidence and per-outfit SHAs are required post-pull", async () => {
  for (const [name, mutate, err] of EVIDENCE_CASES) {
    const box = liveBox(mutate);
    const r = await live(box);
    assert.equal(r.code, 1, name);
    assert.match(r.errors, new RegExp(`live-clickthrough: .*${err.source}`), name);
  }
  const moved = liveBox();
  const m = JSON.parse(readFileSync(moved.manifest, "utf8"));
  m.entries[OUTFITS[1]].pull.sha256 = "f".repeat(64);
  writeFileSync(moved.manifest, JSON.stringify(m));
  const r = await live(moved);
  assert.equal(r.code, 1, "an outfit re-pulled after the clickthrough fails (manifest and per-outfit SHA)");
  assert.match(r.errors, /manifestSha256|servedOutfitSha256/);
});
