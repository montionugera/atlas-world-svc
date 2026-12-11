import test from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { runSpineGateInProcess } from "../scripts/check_content.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const SHA = "a".repeat(64);
const OTHER = "b".repeat(64);
const tmpDirs = [];
const tmp = () => tmpDirs[tmpDirs.push(mkdtempSync(join(tmpdir(), "contract-lock-"))) - 1];
test.after(() => tmpDirs.forEach((d) => rmSync(d, { recursive: true, force: true })));
const writeJson = (path, doc) => {
  mkdirSync(dirname(path), { recursive: true });
  writeFileSync(path, JSON.stringify(doc));
};

// bundle: undefined = no bundle file.
function checkManifest({ top, entry, bundle }) {
  const dir = tmp();
  const manifest = JSON.parse(readFileSync(join(ROOT, "game-client/assets/manifest.json"), "utf8"));
  // Pull-only entries need the Asset Studio cache, which a fresh worktree does not have.
  manifest.entries = Object.fromEntries(Object.entries(manifest.entries).filter(([, e]) => !e.pull));
  if (top) manifest.contractsBundleSha256 = top;
  if (entry) Object.values(manifest.entries)[0].contractsBundleSha256 = entry;
  writeJson(join(dir, "manifest.json"), manifest);
  if (bundle) writeJson(join(dir, "bundle.json"), { bundleSha256: bundle });
  const r = spawnSync(
    process.execPath,
    [join(ROOT, "scripts/check_asset_manifest.mjs"), "--manifest", join(dir, "manifest.json"), "--contracts-bundle", join(dir, "bundle.json")],
    { encoding: "utf8" },
  );
  return { code: r.status, out: r.stdout + r.stderr };
}

function checkBakedMap({ declared, bundle }) {
  const dir = tmp();
  const content = join(dir, "content");
  cpSync(join(ROOT, "scripts/tests/fixtures/world/base"), content, { recursive: true });
  cpSync(join(ROOT, "content/schemas"), join(content, "schemas"), { recursive: true });
  for (const f of ["walkable-contract.json", "socket-types.json"])
    cpSync(join(ROOT, "content/mapkit", f), join(content, "mapkit", f));
  writeJson(join(content, "maps/locked.json"), declared ? { contractsBundleSha256: declared } : {});
  if (bundle) writeJson(join(dir, "contracts/bundle-sha256.json"), { bundleSha256: bundle });
  return runSpineGateInProcess({ argv: ["--only=spine", "--content-root", content] });
}

const passes = (r) => assert.equal(r.code, 0, r.out);
const mismatches = (r) => {
  assert.notEqual(r.code, 0, r.out);
  assert.match(r.out, /CONTRACT_LOCK_MISMATCH/);
};

test("manifest: no contractsBundleSha256 passes without a bundle", () => passes(checkManifest({})));
test("manifest: matching top-level and entry SHA passes", () => passes(checkManifest({ top: SHA, entry: SHA, bundle: SHA })));
test("manifest: top-level mismatch fails", () => mismatches(checkManifest({ top: OTHER, bundle: SHA })));
test("manifest: entry mismatch fails", () => mismatches(checkManifest({ entry: OTHER, bundle: SHA })));
test("manifest: declared with no bundle file fails", () => mismatches(checkManifest({ top: SHA })));

test("mapkit: no contractsBundleSha256 passes without a bundle", () => passes(checkBakedMap({})));
test("mapkit: matching SHA passes", () => passes(checkBakedMap({ declared: SHA, bundle: SHA })));
test("mapkit: mismatch fails", () => mismatches(checkBakedMap({ declared: OTHER, bundle: SHA })));
test("mapkit: declared with no bundle file fails", () => mismatches(checkBakedMap({ declared: SHA })));
