// F-431 (#590): S4 seed-hash deny runs before any studio call or manifest write.
import { after, test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { Document, NodeIO } from "../../atelier/asset-forge/node_modules/@gltf-transform/core/dist/index.js";
import { assertNotSeedDenied, main } from "../promote-glb.mjs";

const CANDIDATE = "ab".repeat(32);
const OTHER = "cd".repeat(32);
const dir = mkdtempSync(path.join(tmpdir(), "denylist-"));
after(() => rmSync(dir, { recursive: true, force: true }));
let n = 0;
const list = (text) => {
  const f = path.join(dir, `${n++}.sha256`);
  writeFileSync(f, text);
  return f;
};

test("missing denylist fails closed and names the path", () => {
  assert.throws(() => assertNotSeedDenied(CANDIDATE, path.join(dir, "nope.sha256")), /seed-denylist: cannot read .*nope\.sha256/);
});

test("matching sha refuses, lowercase and uppercase, with CRLF and comments", () => {
  for (const line of [CANDIDATE, CANDIDATE.toUpperCase(), `  ${CANDIDATE}  `]) {
    assert.throws(() => assertNotSeedDenied(CANDIDATE, list(`# seeds\r\n\r\n${OTHER}\r\n${line}\r\n`)), /denied seed artifact/);
  }
});

test("non-matching sha, empty and comment-only denylists pass", () => {
  assert.doesNotThrow(() => assertNotSeedDenied(CANDIDATE, list(`${OTHER}\n`)));
  assert.doesNotThrow(() => assertNotSeedDenied(CANDIDATE, list("")));
  assert.doesNotThrow(() => assertNotSeedDenied(CANDIDATE, list("\n  \n# nothing yet\r\n")));
});

test("whole-record validation: tabs, second hashes, filenames and suffixes fail closed", () => {
  const bad = [
    `${OTHER}\t${CANDIDATE}`, `${OTHER} ${CANDIDATE}`, `${CANDIDATE}  seed.glb`, `${CANDIDATE}z`, `${CANDIDATE}0`,
    CANDIDATE.slice(1), "not-a-hash",
  ];
  for (const b of bad) {
    assert.throws(() => assertNotSeedDenied(CANDIDATE, list(`${b}\n${CANDIDATE}\n`)), /seed-denylist: .*:1 is not a bare 64-hex/, b);
  }
});

test("bare CR fails closed", () => {
  assert.throws(() => assertNotSeedDenied(CANDIDATE, list(`${OTHER}\r${CANDIDATE}\n`)), /bare CR/);
});

test("default path loads when the real file is present", () => {
  const real = "/Users/pasitnusso/OpenBot/Agents/agent-8e260a41-83f4-40ff-bedd-b6565fb448da/seed-denylist.sha256";
  if (existsSync(real)) assert.doesNotThrow(() => assertNotSeedDenied(CANDIDATE));
});

async function glbFile() {
  const doc = new Document();
  const buffer = doc.createBuffer();
  const position = doc.createAccessor().setType("VEC3").setBuffer(buffer).setArray(new Float32Array([0, 0, 0, 0.1, 0, 0, 0, 0.5, 0]));
  const prim = doc.createPrimitive().setAttribute("POSITION", position).setMaterial(doc.createMaterial("Weapon"));
  const scene = doc.createScene().addChild(doc.createNode("blade").setMesh(doc.createMesh("blade").addPrimitive(prim)));
  for (const name of ["grip_main", "tip", "butt", "rest_stow"]) scene.addChild(doc.createNode(name));
  doc.getRoot().getAsset().extras = { source: "test", license: "test", baked: "2026-01-01" };
  const bytes = Buffer.from(await new NodeIO().writeBinary(doc));
  const glb = path.join(dir, "blade.glb");
  writeFileSync(glb, bytes);
  return { glb, sha: createHash("sha256").update(bytes).digest("hex") };
}
const { glb, sha: REAL } = await glbFile();

async function promote(denylist, { dryRun = false, env } = {}) {
  const calls = { n: 0 };
  const errors = [];
  const argv = [glb, "--key=weapon:test-blade", "--kind=weapon", "--tag=t1", "--source-commit=abc123",
    "--verdict=v", "--rights=owned", "--licence=own", ...(dryRun ? ["--dry-run"] : [])];
  const deps = {
    error: (m) => errors.push(m), log: () => {}, root: dir, baseUrl: "http://studio.test",
    fetchImpl: async () => { calls.n += 1; return new Response("{}"); },
    tokenFn: () => { calls.n += 1; return "tok"; },
    ...(denylist === undefined ? {} : { seedDenylistPath: denylist }),
    ...(env ? { env } : {}),
  };
  const saved = process.env.ATLAS_SEED_DENYLIST;
  if (env) process.env.ATLAS_SEED_DENYLIST = env.ATLAS_SEED_DENYLIST;
  try {
    const code = await main(argv, deps);
    return { code, calls: calls.n, errors: errors.join("\n") };
  } finally {
    if (saved === undefined) delete process.env.ATLAS_SEED_DENYLIST;
    else process.env.ATLAS_SEED_DENYLIST = saved;
  }
}

for (const dryRun of [false, true]) {
  const mode = dryRun ? "--dry-run" : "live";
  const refused = async (denylist, pattern, opts = {}) => {
    const r = await promote(denylist, { dryRun, ...opts });
    assert.equal(r.code, 1, r.errors);
    assert.match(r.errors, pattern);
    assert.equal(r.calls, 0);
    assert.equal(existsSync(path.join(dir, "game-client")), false);
  };

  test(`${mode}: denied GLB refused with zero token/fetch/manifest calls`, () => refused(list(`${REAL}\n`), /denied seed artifact/));
  test(`${mode}: OTHER + tab + candidate rejected`, () => refused(list(`${OTHER}\t${REAL}\n`), /not a bare 64-hex/));
  test(`${mode}: OTHER + bare CR + candidate rejected`, () => refused(list(`${OTHER}\r${REAL}\n`), /bare CR/));
  test(`${mode}: ambiguous suffix rejected`, () => refused(list(`${REAL}  blade.glb\n`), /not a bare 64-hex/));
  test(`${mode}: missing denylist fails closed`, () => refused(path.join(dir, "gone.sha256"), /cannot read/));
  test(`${mode}: ATLAS_SEED_DENYLIST env var is ignored`, async () => {
    const emptyEnvList = list("");
    const r = await promote(path.join(dir, "gone.sha256"), { dryRun, env: { ATLAS_SEED_DENYLIST: emptyEnvList } });
    assert.equal(r.code, 1);
    assert.match(r.errors, /cannot read .*gone\.sha256/);
    assert.equal(r.calls, 0);
  });
}
