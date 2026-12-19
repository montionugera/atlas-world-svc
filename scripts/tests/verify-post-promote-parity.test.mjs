import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { after, test } from "node:test";
import { main } from "../verify-post-promote-parity.mjs";

const hash = (b) => createHash("sha256").update(b).digest("hex");
const OLD = Buffer.from("unchanged public weapon");
const RIG = Buffer.from("changed internal rig");
const NEW = Buffer.from("new release asset");
const PUBLIC_KEY = "weapon:old";
const RIG_KEY = "anim:humanoid_f_v1";
const boxes = [];
after(() => boxes.forEach((d) => rmSync(d, { recursive: true, force: true })));

const manifest = (entries) => JSON.stringify({
  entries: Object.fromEntries(Object.entries(entries).map(([key, [bytes, visibility, kind]]) =>
    [key, { kind, visibility, pull: { assetStudioAsset: key, tag: "t", sha256: hash(bytes) } }])),
});

function fixture({ release = true } = {}) {
  const root = mkdtempSync(path.join(tmpdir(), "parity-"));
  boxes.push(root);
  const git = (cwd, ...args) => execFileSync("git", ["-C", cwd, "-c", "user.name=t", "-c", "user.email=t@t",
    "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", ...args], { encoding: "utf8" }).trim();
  const commit = (cwd, entries) => {
    mkdirSync(path.join(cwd, "game-client/assets"), { recursive: true });
    writeFileSync(path.join(cwd, "game-client/assets/manifest.json"), manifest(entries));
    git(cwd, "add", "game-client/assets/manifest.json");
    git(cwd, "commit", "-qm", "manifest");
  };
  git(root, "init", "-q", "-b", "main");
  commit(root, { [PUBLIC_KEY]: [OLD, "public"] });
  const base = git(root, "rev-parse", "HEAD");
  const active = release ? path.join(root, ".claude/worktrees/_release") : root;
  const meta = (text) => writeFileSync(path.join(active, ".release.json"), text);
  if (release) {
    git(root, "worktree", "add", "-q", active, "-b", "release/1.0");
    meta('{"in_progress":true}');
  }
  commit(active, { [PUBLIC_KEY]: [OLD, "public"], [RIG_KEY]: [RIG, "internal_rig"] });
  const sha = git(active, "rev-parse", "HEAD");
  const cache = (checkout, bytes) => path.join(checkout, "game-client/studio-cache", `${hash(bytes)}.glb`);
  for (const checkout of new Set([root, active])) {
    mkdirSync(path.join(checkout, "game-client/studio-cache"), { recursive: true });
    for (const bytes of [OLD, RIG]) writeFileSync(cache(checkout, bytes), bytes);
  }
  const world = { mounted: true, dirty: false, mode: release ? "release" : "main", branch: release ? "release/1.0" : "main", sha: sha.slice(0, 7) };
  return { root, active, base, sha, cache, world, commit, git, meta };
}

function servedRows(box) {
  const file = path.join(box.world.mode === "release" ? box.active : box.root, "game-client/assets/manifest.json");
  return Object.entries(JSON.parse(readFileSync(file, "utf8")).entries).map(([id, e]) => ({
    id, visibility: e.visibility ?? "public",
    manifest: { pullSha256: e.pull.sha256, visibility: e.visibility }, glb: { sha256: e.pull.sha256 },
  }));
}

async function run(box, { index = {}, world = {}, serve = {}, rows = (r) => r, onGlb, lastIndex, args } = {}) {
  const bodies = new Map([OLD, RIG, NEW].map((b) => [hash(b), b]));
  const served = rows(servedRows(box));
  const requested = [];
  const lines = [];
  let indexReads = 0;
  const fetchImpl = async (url) => {
    const { pathname } = new URL(url);
    if (pathname === "/api/index") {
      const good = { status: { degraded: false, stale: false }, sources: { world: { ...box.world, ...world } }, rows: served, ...index };
      return Response.json(++indexReads > 1 && lastIndex ? lastIndex(good) : good);
    }
    const sha = path.basename(pathname, ".glb");
    requested.push(sha);
    onGlb?.();
    const body = sha in serve ? serve[sha] : bodies.get(sha);
    return body === null ? new Response("", { status: 404 }) : new Response(body);
  };
  const code = await main(args ?? ["--base", box.base, "--head", box.sha], {
    repo: box.root, fetchImpl, log: (l) => lines.push(l), error: (l) => lines.push(l),
  });
  return { code, requested, indexReads, out: lines.join("\n") };
}

/** Second release commit on top of the fixture, served by the Inspector. */
function advance(box, entries) {
  box.commit(box.active, entries);
  const previous = box.sha;
  box.sha = box.git(box.active, "rev-parse", "HEAD");
  box.world.sha = box.sha.slice(0, 7);
  return previous;
}

test("healthy release: only the changed internal_rig key is fetched and passes", async () => {
  const r = await run(fixture());
  assert.equal(r.code, 0, r.out);
  assert.deepEqual(r.requested, [hash(RIG)]);
  assert.match(r.out, /PASS/);
});

test("--all-pull-entries fetches every pull-only key; no _release expects main mode", async () => {
  const r = await run(fixture({ release: false }), { args: ["--all-pull-entries"] });
  assert.equal(r.code, 0, r.out);
  assert.deepEqual(r.requested.sort(), [hash(OLD), hash(RIG)].sort());
});

for (const [name, opts, pattern] of [
  ["degraded index", { index: { status: { degraded: true, stale: false } } }, /degraded/],
  ["stale index", { index: { status: { degraded: false, stale: true } } }, /stale/],
  ["fallback to main while _release is active", { world: { mode: "main", branch: "main" } }, /mode/],
  ["wrong sha", { world: { sha: "0000000" } }, /sha/],
  ["too short sha", { world: { sha: "" } }, /sha/],
  ["dirty mount", { world: { dirty: true } }, /dirty/],
  ["HTTP 404 on an internal_rig key", { serve: { [hash(RIG)]: null } }, /anim:humanoid_f_v1.*404/],
  ["wrong served bytes on an internal_rig key", { serve: { [hash(RIG)]: "tampered" } }, /anim:humanoid_f_v1.*served sha256/],
]) {
  test(`fails closed: ${name}`, async () => {
    const r = await run(fixture(), opts);
    assert.equal(r.code, 1, r.out);
    assert.match(r.out, pattern);
  });
}

for (const [where, checkoutOf] of [["main", (b) => b.root], ["_release", (b) => b.active]]) {
  test(`fails closed: missing or corrupt studio-cache on ${where}, even for an unchanged key`, async () => {
    const box = fixture();
    unlinkSync(box.cache(checkoutOf(box), OLD));
    assert.match((await run(box)).out, new RegExp(`${where}: ${PUBLIC_KEY}.*studio-cache`));
    writeFileSync(box.cache(checkoutOf(box), OLD), "corrupt");
    assert.equal((await run(box)).code, 1);
  });
}

test("fails closed: a main-only hotfix entry is cold in main's cache", async () => {
  const box = fixture();
  box.commit(box.root, { [PUBLIC_KEY]: [OLD, "public"], "weapon:hotfix": [Buffer.from("hotfix"), "public"] });
  const r = await run(box);
  assert.equal(r.code, 1, r.out);
  assert.match(r.out, /main: weapon:hotfix.*studio-cache/);
});

test("fails closed: bad arguments, unknown ref, same base and head, head manifest not the served one", async () => {
  const box = fixture();
  for (const args of [[], ["--base", box.base, "--all-pull-entries"], ["--base", "nope"], ["--base", box.sha, "--head", box.sha],
    ["--base", box.sha, "--head", box.base]]) {
    const r = await run(box, { args });
    assert.equal(r.code, 1, `${args.join(" ")}: ${r.out}`);
  }
});

const rigRow = (change) => ({ rows: (rows) => rows.flatMap((r) => (r.id === RIG_KEY ? change(r) : [r])) });
for (const [name, change, pattern] of [
  ["missing", () => [], /missing from/],
  ["duplicate", (r) => [r, r], /duplicated/],
  ["stale manifest digest", (r) => [{ ...r, manifest: { ...r.manifest, pullSha256: hash(OLD) } }], /manifest\.pullSha256/],
  ["stale served glb", (r) => [{ ...r, glb: { sha256: hash(OLD) } }], /glb\.sha256/],
  ["leaked as public", (r) => [{ ...r, visibility: "public" }], /exposed/],
  ["leaked in the indexed manifest", (r) => [{ ...r, manifest: { ...r.manifest, visibility: "public" } }], /exposed/],
]) {
  test(`H1 fails closed: rig row ${name}, even when the rig did not change`, async () => {
    const box = fixture();
    const changedRig = await run(box, rigRow(change));
    assert.equal(changedRig.code, 1, changedRig.out);
    assert.match(changedRig.out, pattern);
    const previous = advance(box, { [PUBLIC_KEY]: [NEW, "public"], [RIG_KEY]: [RIG, "internal_rig"] });
    writeFileSync(box.cache(box.root, NEW), NEW);
    writeFileSync(box.cache(box.active, NEW), NEW);
    const unchangedRig = await run(box, { ...rigRow(change), args: ["--base", previous, "--head", box.sha] });
    assert.equal(unchangedRig.code, 1, unchangedRig.out);
    assert.match(unchangedRig.out, pattern);
  });
}

for (const where of ["index", "disk"]) {
  test(`H1 fails closed: visibility drift only in the ${where}`, async () => {
    const box = fixture();
    const file = path.join(box.active, "game-client/assets/manifest.json");
    const committed = readFileSync(file, "utf8");
    writeFileSync(file, committed.replace("internal_rig", "public"));
    if (where === "index") {
      box.git(box.active, "add", "game-client/assets/manifest.json");
      writeFileSync(file, committed);
    }
    const r = await run(box);
    assert.equal(r.code, 1, r.out);
    assert.match(r.out, new RegExp(`manifest\\.json ${where} differs`));
  });
}

test("H1: kinds the Inspector never lists need no row; an internal_rig of such a kind still does", async () => {
  for (const [visibility, code] of [["public", 0], ["internal_rig", 1]]) {
    const box = fixture();
    const previous = advance(box, { [PUBLIC_KEY]: [OLD, "public"], [RIG_KEY]: [RIG, "internal_rig"], "env:prop": [NEW, visibility, "environment"] });
    writeFileSync(box.cache(box.root, NEW), NEW);
    writeFileSync(box.cache(box.active, NEW), NEW);
    const r = await run(box, { rows: (rows) => rows.filter((x) => x.id !== "env:prop"), args: ["--base", previous, "--head", box.sha] });
    assert.equal(r.code, code, r.out);
  }
});

test("H2: an inactive retained _release means main is served; a stale release index fails", async () => {
  const box = fixture();
  const release = { ...box.world };
  box.meta('{"in_progress":false}');
  box.world = { ...release, mode: "main", branch: "main", sha: box.base.slice(0, 7) };
  const args = ["--all-pull-entries", "--head", box.base];
  const healthy = await run(box, { args });
  assert.equal(healthy.code, 0, healthy.out);
  const stale = await run(box, { args, world: release });
  assert.equal(stale.code, 1, stale.out);
  assert.match(stale.out, /sources\.world\.mode/);
});

for (const [name, text] of [["unreadable", "{"], ["without in_progress", "{}"], ["non-boolean", '{"in_progress":"true"}']]) {
  test(`H2 fails closed: .release.json ${name}`, async () => {
    const box = fixture();
    box.meta(text);
    const r = await run(box);
    assert.equal(r.code, 1, r.out);
    assert.match(r.out, /ambiguous/);
  });
}

test("H3 fails closed: HEAD advances while GLBs download", async () => {
  const box = fixture();
  const r = await run(box, { onGlb: () => box.commit(box.active, { [PUBLIC_KEY]: [OLD, "public"] }) });
  assert.equal(r.code, 1, r.out);
  assert.match(r.out, /changed during verification/);
});

test("H3 fails closed: the Inspector drifts while GLBs download", async () => {
  const r = await run(fixture(), { lastIndex: (i) => ({ ...i, sources: { world: { ...i.sources.world, sha: "0000000" } } }) });
  assert.equal(r.indexReads, 2);
  assert.equal(r.code, 1, r.out);
});

for (const [where, checkoutOf] of [["main", (b) => b.root], ["_release", (b) => b.active]]) {
  for (const [how, damage] of [["deleted", unlinkSync], ["corrupted", (file) => writeFileSync(file, "corrupt")]]) {
    test(`H5 fails closed: ${where} cache entry ${how} while GLBs download`, async () => {
      const box = fixture();
      const r = await run(box, { onGlb: () => damage(box.cache(checkoutOf(box), RIG)) });
      assert.equal(r.code, 1, r.out);
      assert.match(r.out, new RegExp(`changed during verification[^]*${where}: anim:humanoid_f_v1`));
    });
  }
}

test("H4 fails closed: an unchanged release-only rig is cold in main's cache", async () => {
  const box = fixture();
  const previous = advance(box, { [PUBLIC_KEY]: [NEW, "public"], [RIG_KEY]: [RIG, "internal_rig"] });
  writeFileSync(box.cache(box.root, NEW), NEW);
  writeFileSync(box.cache(box.active, NEW), NEW);
  unlinkSync(box.cache(box.root, RIG));
  const r = await run(box, { args: ["--base", previous, "--head", box.sha] });
  assert.equal(r.code, 1, r.out);
  assert.match(r.out, /main: anim:humanoid_f_v1.*studio-cache/);
  assert.deepEqual(r.requested, [hash(NEW)]);
});

for (const args of [
  ["--base", "a", "--base", "b"], ["--base=a", "--base", "b"], ["--base", "a", "--head", "b", "--head=c"],
  ["--all-pull-entries", "--inspector-url", "http://a", "--inspector-url=http://b"], ["--all-pull-entries", "--all-pull-entries"],
]) {
  test(`M1 rejects a repeated flag before git or HTTP: ${args.join(" ")}`, async () => {
    const lines = [];
    const code = await main(args, {
      repo: "/nonexistent", fetchImpl: () => assert.fail("HTTP before the flag check"), error: (l) => lines.push(l),
    });
    assert.equal(code, 1);
    assert.match(lines.join("\n"), /given more than once/);
  });
}
