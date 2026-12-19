import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdirSync, mkdtempSync, rmSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { after, test } from "node:test";
import { main } from "../verify-post-promote-parity.mjs";

const hash = (b) => createHash("sha256").update(b).digest("hex");
const OLD = Buffer.from("unchanged public weapon");
const RIG = Buffer.from("changed internal rig");
const PUBLIC_KEY = "weapon:old";
const RIG_KEY = "anim:humanoid_f_v1";
const boxes = [];
after(() => boxes.forEach((d) => rmSync(d, { recursive: true, force: true })));

const manifest = (entries) => JSON.stringify({
  entries: Object.fromEntries(Object.entries(entries).map(([key, [bytes, visibility]]) =>
    [key, { visibility, pull: { assetStudioAsset: key, tag: "t", sha256: hash(bytes) } }])),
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
  if (release) git(root, "worktree", "add", "-q", active, "-b", "release/1.0");
  commit(active, { [PUBLIC_KEY]: [OLD, "public"], [RIG_KEY]: [RIG, "internal_rig"] });
  const sha = git(active, "rev-parse", "HEAD");
  const cache = (checkout, bytes) => path.join(checkout, "game-client/studio-cache", `${hash(bytes)}.glb`);
  for (const checkout of new Set([root, active])) {
    mkdirSync(path.join(checkout, "game-client/studio-cache"), { recursive: true });
    for (const bytes of [OLD, RIG]) writeFileSync(cache(checkout, bytes), bytes);
  }
  const world = { mounted: true, dirty: false, mode: release ? "release" : "main", branch: release ? "release/1.0" : "main", sha: sha.slice(0, 7) };
  return { root, active, base, sha, cache, world, commit };
}

async function run(box, { index = {}, world = {}, serve = {}, args } = {}) {
  const bodies = new Map([OLD, RIG].map((b) => [hash(b), b]));
  const requested = [];
  const lines = [];
  const fetchImpl = async (url) => {
    const { pathname } = new URL(url);
    if (pathname === "/api/index") {
      return Response.json({ status: { degraded: false, stale: false }, sources: { world: { ...box.world, ...world } }, ...index });
    }
    const sha = path.basename(pathname, ".glb");
    requested.push(sha);
    const body = sha in serve ? serve[sha] : bodies.get(sha);
    return body === null ? new Response("", { status: 404 }) : new Response(body);
  };
  const code = await main(args ?? ["--base", box.base, "--head", box.sha], {
    repo: box.root, fetchImpl, log: (l) => lines.push(l), error: (l) => lines.push(l),
  });
  return { code, requested, out: lines.join("\n") };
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
