#!/usr/bin/env node
// Incident #191 (#709): read-only proof that the live Inspector serves the promoted pull-only bytes from the expected checkout.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, realpathSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { isCached, isSha, pullEntries } from "./lib/studio-pull.mjs";

const MANIFEST = "game-client/assets/manifest.json";
const INSPECTOR_URL = "http://127.0.0.1:4177";
const FETCH_MS = 30000;
const USAGE = "usage: verify-post-promote-parity (--base <ref> [--head <ref>] | --all-pull-entries [--head <ref>]) [--inspector-url <url>]";

const git = (cwd, ...args) =>
  execFileSync("git", ["-C", cwd, ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], maxBuffer: 1 << 26 }).trim();

function pullRows(repo, ref) {
  const rows = pullEntries(JSON.parse(git(repo, "show", `${ref}:${MANIFEST}`)));
  if (!rows.length) throw new Error(`${ref}:${MANIFEST} has no pull-only entries`);
  const bad = rows.find((r) => !isSha(r.sha256));
  if (bad) throw new Error(`${ref}: entries["${bad.id}"].pull.sha256 is not 64 lowercase hex`);
  return rows;
}

/** What the Inspector must be serving: the _release worktree when one exists, else the main checkout on main. */
function expectedSource(repo) {
  const mainRoot = path.dirname(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"));
  const releaseRoot = path.join(mainRoot, ".claude/worktrees/_release");
  const release = existsSync(releaseRoot);
  const root = release ? releaseRoot : mainRoot;
  const branch = git(root, "rev-parse", "--abbrev-ref", "HEAD");
  if (release ? !branch.startsWith("release/") : branch !== "main") {
    throw new Error(`${root} is on '${branch}', not ${release ? "a release/* branch" : "main"}`);
  }
  const checkouts = { main: mainRoot, ...(release ? { _release: releaseRoot } : {}) };
  return { checkouts, mode: release ? "release" : "main", branch, sha: git(root, "rev-parse", "HEAD") };
}

function checkIndex(index, want) {
  const fail = (m) => { throw new Error(`/api/index ${m}`); };
  if (index?.status?.degraded !== false) fail(`is degraded (status.degraded=${index?.status?.degraded})`);
  if (index.status.stale !== false) fail(`is stale (${index.status.lastError ?? "status.stale is not false"})`);
  const world = index.sources?.world;
  if (world?.mounted !== true || world.dirty !== false) fail(`sources.world is not clean and mounted (mounted=${world?.mounted}, dirty=${world?.dirty})`);
  for (const k of ["mode", "branch"]) if (world[k] !== want[k]) fail(`sources.world.${k} '${world[k]}' != expected '${want[k]}'`);
  if (!(typeof world.sha === "string" && world.sha.length >= 7 && want.sha.startsWith(world.sha))) {
    fail(`sources.world.sha '${world.sha}' != expected ${want.sha}`);
  }
}

export async function verifyParity({ base, head = "HEAD", all = false, inspectorUrl = INSPECTOR_URL }, deps) {
  const { repo, fetchImpl = fetch, log = console.log } = deps;
  if (all === (base !== undefined)) throw new Error(USAGE);
  const want = expectedSource(repo);
  if (git(repo, "rev-parse", `${head}:${MANIFEST}`) !== git(repo, "rev-parse", `${want.sha}:${MANIFEST}`)) {
    throw new Error(`${head}:${MANIFEST} differs from the served checkout ${want.branch}@${want.sha}`);
  }
  const rows = pullRows(repo, head);
  let changed = rows;
  if (!all) {
    if (git(repo, "rev-parse", `${base}^{commit}`) === git(repo, "rev-parse", `${head}^{commit}`)) {
      throw new Error("--base and --head are the same commit; nothing would be compared");
    }
    const before = new Map(pullRows(repo, base).map((r) => [r.id, r.sha256]));
    changed = rows.filter((r) => before.get(r.id) !== r.sha256);
  }

  const url = inspectorUrl.replace(/\/$/, "");
  const get = (route) => fetchImpl(`${url}${route}`, { redirect: "manual", signal: AbortSignal.timeout(FETCH_MS) });
  const index = await get("/api/index");
  if (index.status !== 200) throw new Error(`/api/index -> http ${index.status}`);
  checkIndex(await index.json(), want);

  const failures = [];
  for (const [name, root] of Object.entries(want.checkouts)) {
    const needed = new Map([...pullRows(root, "HEAD"), ...changed].map((r) => [`${r.id} ${r.sha256}`, r]));
    for (const r of needed.values()) {
      if (!isCached(path.join(root, "game-client/studio-cache"), r.sha256)) {
        failures.push(`${name}: ${r.id} has no matching studio-cache/${r.sha256}.glb`);
      }
    }
  }
  for (const r of changed) {
    try {
      const res = await get(`/assets/world/game-client/studio-cache/${r.sha256}.glb`);
      if (res.status !== 200) throw new Error(`http ${res.status}`);
      const got = createHash("sha256").update(Buffer.from(await res.arrayBuffer())).digest("hex");
      if (got !== r.sha256) throw new Error(`served sha256 ${got} != ${r.sha256}`);
      log(`live OK ${r.id} ${r.sha256}`);
    } catch (err) {
      failures.push(`live: ${r.id} ${err.message}`);
    }
  }
  if (failures.length) throw new Error(`${failures.length} failure(s)\n  ${failures.join("\n  ")}`);
  log(`PASS: world ${want.mode} ${want.branch}@${want.sha}; cache verified for ${rows.length} head entries on ${Object.keys(want.checkouts).join(" + ")}; live ${changed.length} ${all ? "pull-only" : "changed"}`);
}

/** Returns the process exit code. */
export async function main(argv, deps = {}) {
  try {
    const { values: v } = parseArgs({
      args: argv,
      options: { base: { type: "string" }, head: { type: "string" }, "all-pull-entries": { type: "boolean" }, "inspector-url": { type: "string" } },
    });
    await verifyParity(
      { base: v.base, head: v.head, all: v["all-pull-entries"] ?? false, inspectorUrl: v["inspector-url"] },
      { ...deps, repo: deps.repo ?? path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..") },
    );
    return 0;
  } catch (err) {
    (deps.error ?? console.error)(`verify-post-promote-parity: FAIL: ${err.message}`);
    return 1;
  }
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = await main(process.argv.slice(2));
}
