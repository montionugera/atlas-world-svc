import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import {
  mkdirSync,
  mkdtempSync,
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
const LEGACY = "content/studio/maps/step5/three-continents-step5.png";
const LEGACY_CEILING = 6_962_118;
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
  const guard = () =>
    spawnSync("python3", [GUARD, "--binary-guard", "--repo", root], {
      env,
      encoding: "utf8",
    });
  return { root, git, put, stage, guard };
}

test("a raw blob above 5 MiB fails with path, size and the LFS fix", (t) => {
  const r = repo(t);
  r.stage("art/big.bin", Buffer.alloc(MIB5 + 1));
  const res = r.guard();
  assert.equal(res.status, 1);
  assert.match(res.stderr, /art\/big\.bin is a 5\.00 MB raw blob/);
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

test("a frozen legacy blob passes at its ceiling and fails one byte past it", (t) => {
  const r = repo(t);
  r.stage(LEGACY, Buffer.alloc(LEGACY_CEILING));
  assert.equal(r.guard().status, 0);
  r.stage(LEGACY, Buffer.alloc(LEGACY_CEILING + 1));
  const res = r.guard();
  assert.equal(res.status, 1);
  assert.match(res.stderr, /three-continents-step5\.png/);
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
