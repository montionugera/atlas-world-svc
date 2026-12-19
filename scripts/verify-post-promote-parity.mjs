#!/usr/bin/env node
// Incident #191 (#709): read-only proof that the live Inspector serves the promoted pull-only bytes from the expected checkout.
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, readFileSync, realpathSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { isCached, isSha, pullEntries } from "./lib/studio-pull.mjs";

const MANIFEST = "game-client/assets/manifest.json";
const INSPECTOR_URL = "http://127.0.0.1:4177";
const FETCH_MS = 30000;
// Mirrors NON_CHARACTER_KINDS in atlas-character-forge inspector/lib/index.mjs: /api/index builds no row from these.
const ROWLESS_KINDS = new Set(["environment", "prop", "vfx", "dungeon", "loot"]);
const USAGE = "usage: verify-post-promote-parity (--base <ref> [--head <ref>] | --all-pull-entries [--head <ref>]) [--inspector-url <url>]";

const git = (cwd, ...args) =>
  execFileSync("git", ["-C", cwd, ...args], { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"], maxBuffer: 1 << 26 }).trim();

function pullRows(repo, ref) {
  const manifest = JSON.parse(git(repo, "show", `${ref}:${MANIFEST}`));
  const rows = pullEntries(manifest).map((r) => ({
    ...r, kind: manifest.entries[r.id].kind, visibility: manifest.entries[r.id].visibility,
  }));
  if (!rows.length) throw new Error(`${ref}:${MANIFEST} has no pull-only entries`);
  const bad = rows.find((r) => !isSha(r.sha256));
  if (bad) throw new Error(`${ref}: entries["${bad.id}"].pull.sha256 is not 64 lowercase hex`);
  return rows;
}

/** Same rule as the Inspector's resolveRepoRoot: release only for a registered _release worktree with in_progress === true. */
function releaseActive(commonDir, releaseRoot) {
  if (!existsSync(path.join(commonDir, "worktrees/_release/HEAD"))) return { registered: false, active: false };
  const file = path.join(releaseRoot, ".release.json");
  let meta;
  try {
    meta = JSON.parse(readFileSync(file, "utf8"));
  } catch (err) {
    throw new Error(`cannot read ${file} (${err.code ?? err.message}); the active source is ambiguous`);
  }
  if (typeof meta?.in_progress !== "boolean") throw new Error(`${file}: in_progress is not a boolean; the active source is ambiguous`);
  return { registered: true, active: meta.in_progress };
}

/** Local identity of every checkout, plus which one the Inspector must be serving. */
function snapshot(repo) {
  const commonDir = git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir");
  const mainRoot = path.dirname(commonDir);
  const releaseRoot = path.join(mainRoot, ".claude/worktrees/_release");
  const { registered, active } = releaseActive(commonDir, releaseRoot);
  const checkouts = Object.fromEntries(
    Object.entries({ main: mainRoot, ...(registered ? { _release: releaseRoot } : {}) }).map(([name, root]) => [name, {
      root,
      branch: git(root, "rev-parse", "--abbrev-ref", "HEAD"),
      sha: git(root, "rev-parse", "HEAD"),
      disk: git(root, "hash-object", MANIFEST),
      index: git(root, "rev-parse", `:${MANIFEST}`),
    }]),
  );
  const { root, branch, sha, disk, index } = checkouts[active ? "_release" : "main"];
  if (active ? !branch.startsWith("release/") : branch !== "main") {
    throw new Error(`${root} is on '${branch}', not ${active ? "a release/* branch" : "main"}`);
  }
  const committed = git(root, "rev-parse", `${sha}:${MANIFEST}`);
  for (const [where, blob] of Object.entries({ disk, index })) {
    if (blob !== committed) throw new Error(`${root}: ${MANIFEST} ${where} differs from commit ${sha}`);
  }
  return { checkouts, mode: active ? "release" : "main", branch, sha, manifest: committed };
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

function checkRows(index, changed, rows) {
  if (!Array.isArray(index.rows)) throw new Error("/api/index has no rows array");
  const required = new Map([...changed, ...rows.filter((r) => r.visibility === "internal_rig")].map((r) => [r.id, r]));
  const failures = [];
  for (const r of required.values()) {
    const found = index.rows.filter((row) => row?.id === r.id);
    const rig = r.visibility === "internal_rig";
    if (!found.length && !rig && ROWLESS_KINDS.has(r.kind)) continue;
    const fail = (m) => failures.push(`row: ${r.id} ${m}`);
    if (found.length !== 1) {
      fail(found.length ? `is duplicated (${found.length} rows)` : "is missing from /api/index");
      continue;
    }
    const [row] = found;
    if (row.manifest?.pullSha256 !== r.sha256) fail(`manifest.pullSha256 ${row.manifest?.pullSha256} != ${r.sha256}`);
    if (row.glb?.sha256 !== r.sha256) fail(`glb.sha256 ${row.glb?.sha256} != ${r.sha256}`);
    if (rig && !(row.visibility === "internal_rig" && row.manifest?.visibility === "internal_rig")) {
      fail(`internal_rig is exposed (visibility=${row.visibility}, manifest.visibility=${row.manifest?.visibility})`);
    }
  }
  if (failures.length) throw new Error(`${failures.length} failure(s)\n  ${failures.join("\n  ")}`);
}

function cacheFailures(repo, want, rows) {
  const failures = [];
  for (const [name, { root, sha }] of Object.entries(want.checkouts)) {
    const needed = new Map([...pullRows(root, sha), ...rows].map((r) => [`${r.id} ${r.sha256}`, r]));
    for (const r of needed.values()) {
      if (!isCached(path.join(root, "game-client/studio-cache"), r.sha256)) {
        failures.push(`${name}: ${r.id} has no matching studio-cache/${r.sha256}.glb`);
      }
    }
  }
  return failures;
}

export async function verifyParity({ base, head = "HEAD", all = false, inspectorUrl = INSPECTOR_URL }, deps) {
  const { repo, fetchImpl = fetch, log = console.log } = deps;
  if (all === (base !== undefined)) throw new Error(USAGE);
  const commit = (ref) => git(repo, "rev-parse", "--verify", `${ref}^{commit}`);
  const headSha = commit(head);
  const baseSha = all ? undefined : commit(base);
  if (baseSha === headSha) throw new Error("--base and --head are the same commit; nothing would be compared");
  const want = snapshot(repo);
  if (git(repo, "rev-parse", `${headSha}:${MANIFEST}`) !== want.manifest) {
    throw new Error(`${head}:${MANIFEST} differs from the served checkout ${want.branch}@${want.sha}`);
  }
  const rows = pullRows(repo, headSha);
  let changed = rows;
  if (!all) {
    const before = new Map(pullRows(repo, baseSha).map((r) => [r.id, r.sha256]));
    changed = rows.filter((r) => before.get(r.id) !== r.sha256);
  }

  const url = inspectorUrl.replace(/\/$/, "");
  const get = (route) => fetchImpl(`${url}${route}`, { redirect: "manual", signal: AbortSignal.timeout(FETCH_MS) });
  const checkInspector = async () => {
    const res = await get("/api/index");
    if (res.status !== 200) throw new Error(`/api/index -> http ${res.status}`);
    const index = await res.json();
    checkIndex(index, want);
    checkRows(index, changed, rows);
  };
  await checkInspector();

  const failures = cacheFailures(repo, want, rows);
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
  if (JSON.stringify(snapshot(repo)) !== JSON.stringify(want)) throw new Error("local checkouts changed during verification");
  await checkInspector();
  // The Inspector falls back to another checkout's cache, so bytes served mid-run prove nothing about a cache emptied since.
  const lost = cacheFailures(repo, want, rows);
  if (lost.length) throw new Error(`studio-cache changed during verification\n  ${lost.join("\n  ")}`);
  log(`PASS: world ${want.mode} ${want.branch}@${want.sha}; cache verified for ${rows.length} head entries on ${Object.keys(want.checkouts).join(" + ")}; live ${changed.length} ${all ? "pull-only" : "changed"}`);
}

/** Returns the process exit code. */
export async function main(argv, deps = {}) {
  try {
    const { values: v, tokens } = parseArgs({
      args: argv,
      tokens: true,
      options: { base: { type: "string" }, head: { type: "string" }, "all-pull-entries": { type: "boolean" }, "inspector-url": { type: "string" } },
    });
    const flags = tokens.filter((t) => t.kind === "option").map((t) => t.name);
    const repeated = flags.find((name, i) => flags.indexOf(name) !== i);
    if (repeated) throw new Error(`--${repeated} given more than once`);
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
