// F-431 (#590): S4 seed-hash deny runs before any studio call or manifest write.
import { after, test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { assertNotSeedDenied, main } from "../promote-glb.mjs";

const SHA = "ab".repeat(32);
const OTHER = "cd".repeat(32);
const dir = mkdtempSync(path.join(tmpdir(), "denylist-"));
after(() => rmSync(dir, { recursive: true, force: true }));
const list = (text) => {
  const f = path.join(dir, `${Math.random().toString(36).slice(2)}.sha256`);
  writeFileSync(f, text);
  return { ATLAS_SEED_DENYLIST: f };
};

test("missing denylist fails closed and names the path", () => {
  const env = { ATLAS_SEED_DENYLIST: path.join(dir, "nope.sha256") };
  assert.throws(() => assertNotSeedDenied(SHA, env), /seed-denylist: cannot read .*nope\.sha256/);
});

test("matching sha refuses: lowercase, uppercase, and '<hash>  filename' lines", () => {
  for (const line of [SHA, SHA.toUpperCase(), `${SHA}  seed.glb`]) {
    assert.throws(() => assertNotSeedDenied(SHA, list(`# seeds\n\n${OTHER}\n${line}\n`)), /seed-denylist: .*denied/);
  }
});

test("non-matching sha passes", () => {
  assert.doesNotThrow(() => assertNotSeedDenied(SHA, list(`${OTHER}  other.glb\n`)));
});

test("empty and comment-only denylists pass", () => {
  assert.doesNotThrow(() => assertNotSeedDenied(SHA, list("")));
  assert.doesNotThrow(() => assertNotSeedDenied(SHA, list("\n  \n# nothing yet\r\n")));
});

test("malformed line fails closed even when a later line would match", () => {
  for (const bad of ["not-a-hash", SHA.slice(1), `${SHA}z`, `${SHA}0`]) {
    assert.throws(() => assertNotSeedDenied(SHA, list(`${bad}\n${SHA}\n`)), /seed-denylist: .*:1 is not a 64-hex/);
  }
});

test("default path is used when ATLAS_SEED_DENYLIST is empty, and the real file (if present) loads", () => {
  const real = "/Users/pasitnusso/OpenBot/Agents/agent-8e260a41-83f4-40ff-bedd-b6565fb448da/seed-denylist.sha256";
  if (!existsSync(real)) return;
  assert.doesNotThrow(() => assertNotSeedDenied(SHA, { ATLAS_SEED_DENYLIST: "" }));
});

test("promote refuses a denied GLB before any fetch, token or manifest write", async () => {
  const { Document, NodeIO } = await import("../../atelier/asset-forge/node_modules/@gltf-transform/core/dist/index.js");
  const { createHash } = await import("node:crypto");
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
  const env = list(`${createHash("sha256").update(bytes).digest("hex")}\n`);
  let touched = 0;
  const errors = [];
  const code = await main([glb, "--key=weapon:test-blade", "--kind=weapon", "--tag=t1", "--source-commit=abc123",
    "--verdict=v", "--rights=owned", "--licence=own"], {
    env, error: (m) => errors.push(m), log: () => {}, root: dir, baseUrl: "http://studio.test",
    fetchImpl: async () => { touched += 1; return new Response("{}"); },
    tokenFn: () => { touched += 1; return "tok"; },
  });
  assert.equal(code, 1);
  assert.match(errors.join("\n"), /seed-denylist/);
  assert.equal(touched, 0);
  assert.equal(existsSync(path.join(dir, "game-client")), false);
});
