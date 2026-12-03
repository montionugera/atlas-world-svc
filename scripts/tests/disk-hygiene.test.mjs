import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  realpathSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const SCRIPTS = join(dirname(fileURLToPath(import.meta.url)), "..");
const GUARD = join(SCRIPTS, "lint_file_size.py");
const RESOLVER = join(SCRIPTS, "lib", "cargo-target-dir.sh");
const MIB5 = 5 * 1024 * 1024;
const PRECHECK = join(SCRIPTS, "precheck.sh");
const LEGACY = "content/studio/maps/step5/three-continents-step5.png";
const LEGACY_SHA = "bfea3517dd9a4700b3db55e978a3d2cf599b29b6";
const LFS_POINTER =
  "version https://git-lfs.github.com/spec/v1\noid sha256:" +
  "a".repeat(64) +
  `\nsize ${MIB5 + 1}\n`;

const env = { ...process.env, GIT_CONFIG_NOSYSTEM: "1" };
delete env.CARGO_TARGET_DIR;
delete env.ATLAS_CARGO_TARGET_DIR;

function repo(t) {
  const root = realpathSync(mkdtempSync(join(tmpdir(), "disk-hygiene-")));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const git = (...args) =>
    execFileSync(
      "git",
      ["-C", root, "-c", "core.hooksPath=/dev/null", ...args],
      { env, encoding: "utf8" },
    ).trim();
  git("init", "-q");
  const put = (path, data) => {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), data);
  };
  // Stage exact bytes, bypassing any clean filter: the guard reads the index, not the disk.
  const stage = (path, blob) => {
    put(path, blob);
    const sha = execFileSync(
      "git",
      ["-C", root, "hash-object", "-w", "--no-filters", "--", path],
      { env, encoding: "utf8" },
    ).trim();
    git("update-index", "--add", "--cacheinfo", `100644,${sha},${path}`);
  };
  const guard = (base) =>
    spawnSync(
      "python3",
      [
        GUARD,
        "--binary-guard",
        "--repo",
        root,
        ...(base ? ["--range", `${base}..HEAD`] : []),
      ],
      { env, encoding: "utf8" },
    );
  const commit = (msg) =>
    git(
      "-c",
      "user.name=t",
      "-c",
      "user.email=t@t",
      "-c",
      "commit.gpgsign=false",
      "commit",
      "-qm",
      msg,
    );
  return { root, git, put, stage, guard, commit };
}

test("a raw blob above 5 MiB fails with path, size and the LFS fix", (t) => {
  const r = repo(t);
  r.stage("art/big.bin", Buffer.alloc(MIB5 + 1));
  const res = r.guard();
  assert.equal(res.status, 1);
  assert.match(
    res.stderr,
    /art\/big\.bin \([0-9a-f]{10}\) is a 5\.00 MB raw blob/,
  );
  assert.match(res.stderr, /git lfs track/);
});

test("a raw blob that .gitattributes routes to LFS still fails, naming renormalize", (t) => {
  const r = repo(t);
  r.put(".gitattributes", "*.bin filter=lfs diff=lfs merge=lfs -text\n");
  r.stage("art/big.bin", Buffer.alloc(MIB5 + 1));
  const res = r.guard();
  assert.equal(res.status, 1);
  assert.match(res.stderr, /committed raw/);
  assert.match(res.stderr, /git add --renormalize/);
});

test("an LFS pointer for a file above 5 MiB passes", (t) => {
  const r = repo(t);
  r.put(".gitattributes", "*.bin filter=lfs diff=lfs merge=lfs -text\n");
  r.stage("art/big.bin", LFS_POINTER);
  r.put("art/big.bin", Buffer.alloc(MIB5 + 1));
  const res = r.guard();
  assert.equal(res.status, 0, res.stderr);
});

test("a blob of exactly 5 MiB passes", (t) => {
  const r = repo(t);
  r.stage("art/edge.bin", Buffer.alloc(MIB5));
  assert.equal(r.guard().status, 0);
});

test("a frozen legacy blob passes only with its pinned bytes", (t) => {
  const r = repo(t);
  const legacy = execFileSync(
    "git",
    ["-C", SCRIPTS, "cat-file", "blob", LEGACY_SHA],
    {
      env,
      maxBuffer: 64 * 1024 * 1024,
    },
  );
  r.stage(LEGACY, legacy);
  assert.equal(r.guard().status, 0);
  r.stage(
    LEGACY,
    Buffer.concat([
      legacy.subarray(0, legacy.length - 1),
      Buffer.from([legacy.at(-1) ^ 1]),
    ]),
  );
  const res = r.guard();
  assert.equal(res.status, 1, "a regenerated copy of the same size must fail");
  assert.match(res.stderr, /three-continents-step5\.png/);
});

test("a big blob added then removed on the branch fails the range scan", (t) => {
  const r = repo(t);
  r.put("README.md", "x\n");
  r.git("add", "README.md");
  r.commit("base");
  const base = r.git("rev-parse", "HEAD");
  r.stage("art/big.bin", Buffer.alloc(MIB5 + 1));
  r.commit("add big");
  r.git("rm", "-q", "--cached", "art/big.bin");
  r.commit("remove big");
  assert.equal(r.guard().status, 0, "the index alone no longer holds it");
  const res = r.guard(base);
  assert.equal(res.status, 1);
  assert.match(res.stderr, /art\/big\.bin/);
});

test("precheck runs the guard before the docs-only fast path can exit", () => {
  const text = readFileSync(PRECHECK, "utf8");
  const guard = text.indexOf(
    'run_section "git: no non-LFS blob above 5 MB (F-316)" raw_blob_guard',
  );
  const fastpath = text.indexOf('    run_docs_fastpath "$FASTPATH_PATHS"');
  assert.ok(guard > 0 && fastpath > 0, "both anchors must exist");
  assert.ok(guard < fastpath);
  assert.match(text, /lint_file_size\.py" --binary-guard --repo "\$REPO_ROOT" --range "\$revs"/);
  assert.match(text, /local base revs=HEAD\n/, "no gate base must widen to full history, not shrink to the index");
});

test("cargo target resolves to <main>/server-rs/target-agy from main and from a worktree", (t) => {
  const r = repo(t);
  r.put("README.md", "x\n");
  r.git("add", "README.md");
  r.git(
    "-c",
    "user.name=t",
    "-c",
    "user.email=t@t",
    "-c",
    "commit.gpgsign=false",
    "commit",
    "-qm",
    "init",
  );
  const wt = join(r.root, ".claude", "worktrees", "F-999-probe");
  r.git("worktree", "add", "-q", "-b", "feat/F-999", wt);
  const resolve = (cwd, extra = {}) =>
    execFileSync("bash", [RESOLVER, cwd], {
      env: { ...env, ...extra },
      encoding: "utf8",
    }).trim();
  const shared = join(r.root, "server-rs", "target-agy");
  assert.equal(resolve(r.root), shared);
  assert.equal(resolve(wt), shared);
  assert.equal(
    resolve(wt, { ATLAS_CARGO_TARGET_DIR: "/tmp/atlas-x" }),
    "/tmp/atlas-x",
  );
  assert.equal(
    resolve(wt, {
      CARGO_TARGET_DIR: "/tmp/cargo-y",
      ATLAS_CARGO_TARGET_DIR: "/tmp/atlas-x",
    }),
    "/tmp/cargo-y",
  );
});

function sourced(script, extra = {}) {
  return spawnSync(
    "bash",
    ["-euo", "pipefail", "-c", `source "${RESOLVER}"; ${script}`],
    {
      env: { ...env, ...extra },
      encoding: "utf8",
    },
  );
}

test("scrub drops another checkout's server-rs fingerprint, keeps ours, survives set -euo pipefail", (t) => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "disk-hygiene-scrub-")));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const fp = (name, path) => {
    mkdirSync(join(dir, "target", "debug", ".fingerprint", name), {
      recursive: true,
    });
    writeFileSync(
      join(dir, "target", "debug", ".fingerprint", name, "dep-lib-server_rs"),
      `\0${path}\0`,
    );
  };
  fp("server-rs-foreign", "/elsewhere/checkout/server-rs/src/lib.rs");
  fp("server-rs-own", `${dir}/server-rs/src/lib.rs`);
  const res = sourced(
    `scrub_foreign_server_rs_depinfo "${dir}/target" "${dir}"; echo REACHED`,
  );
  assert.equal(res.status, 0, res.stderr);
  assert.match(res.stdout, /REACHED/);
  assert.equal(
    existsSync(
      join(dir, "target", "debug", ".fingerprint", "server-rs-foreign"),
    ),
    false,
  );
  assert.equal(
    existsSync(join(dir, "target", "debug", ".fingerprint", "server-rs-own")),
    true,
  );
});

test("a second holder of the cargo lock fails after its timeout, naming the lock", (t) => {
  const dir = realpathSync(mkdtempSync(join(tmpdir(), "disk-hygiene-lock-")));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const target = join(dir, "target-agy");
  const holder = spawnSync(
    "bash",
    [
      "-c",
      `source "${RESOLVER}"; atlas_cargo_lock "${target}"; ( ATLAS_CARGO_LOCK_TIMEOUT=0 bash -c 'source "${RESOLVER}"; exec 9>&-; atlas_cargo_lock "${target}"' )`,
    ],
    { env, encoding: "utf8" },
  );
  assert.equal(holder.status, 1, holder.stdout + holder.stderr);
  assert.match(
    holder.stderr,
    /timed out waiting for the shared cargo target lock .*target-agy\.lock/,
  );
});
