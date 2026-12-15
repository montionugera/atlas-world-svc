// T1-42 (twin of atlas-character-forge tests/validate-rules.test.mjs): base socket contract, hairPart material-contract, weapon kind (OD-2 W3).
// Every GLB is built in memory, so nothing depends on LFS or the studio cache.
import { test, after } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import zlib from "node:zlib";
import { fileURLToPath } from "node:url";
import { Document, NodeIO } from "@gltf-transform/core";
import { validateGlb, loadConfig, PROP_BONE_RE } from "../validate.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const MESHY = JSON.parse(readFileSync(path.join(HERE, "../rig-reference/meshy-humanoid.bones.json"), "utf8"));
const TMP = mkdtempSync(path.join(os.tmpdir(), "validate-rules-"));
after(() => rmSync(TMP, { recursive: true, force: true }));
let counter = 0;
const tmpGlb = (stem) => path.join(TMP, `${stem}_${counter++}.glb`);
const ids = (r) => [...new Set(r.failures.map((f) => f.split(":")[0]))].sort();
const BASE_CLIPS = ["idle", "walk", "run", "attack", "death"];
const ANIMS = Object.fromEntries(BASE_CLIPS.map((c) => [c, c]));

const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    table[n] = c >>> 0;
  }
  return table;
})();

function crc32(buf) {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}

function pngChunk(type, data) {
  const body = Buffer.concat([Buffer.from(type, "ascii"), data]);
  const out = Buffer.alloc(body.length + 8);
  out.writeUInt32BE(data.length, 0);
  body.copy(out, 4);
  out.writeUInt32BE(crc32(body), body.length + 4);
  return out;
}

/** A real, decodable flat grey RGB PNG of size x size. */
function flatPng(size) {
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(size, 0);
  ihdr.writeUInt32BE(size, 4);
  ihdr.set([8, 2, 0, 0, 0], 8);
  const raw = Buffer.alloc((size * 3 + 1) * size, 128);
  for (let y = 0; y < size; y++) raw[y * (size * 3 + 1)] = 0;
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    pngChunk("IHDR", ihdr),
    pngChunk("IDAT", zlib.deflateSync(raw)),
    pngChunk("IEND", Buffer.alloc(0)),
  ]);
}

const acc = (doc, buffer, type, arr) => doc.createAccessor().setBuffer(buffer).setType(type).setArray(arr);

/** A skinned triangle (minY..maxY) on joints [...joints, ...extras] laid out by parents. */
function skinnedDoc({ joints, parents, extras = [], minY, maxY, material, clips = [] }) {
  const doc = new Document();
  const buffer = doc.createBuffer();
  const parentOf = { ...parents, ...Object.fromEntries(extras.map((e) => [e.name, e.parent])) };
  const names = [...joints, ...extras.map((e) => e.name)];
  const nodes = Object.fromEntries(names.map((n) => [n, doc.createNode(n).setTranslation([0, 0.04, 0])]));
  const rig = doc.createNode("Rig");
  doc.createScene("s").addChild(rig);
  for (const n of names) (nodes[parentOf[n]] ?? rig).addChild(nodes[n]);
  const skin = doc.createSkin("skin");
  for (const n of names) skin.addJoint(nodes[n]);
  const prim = doc
    .createPrimitive()
    .setAttribute("POSITION", acc(doc, buffer, "VEC3", new Float32Array([-0.1, minY, 0, 0.1, minY, 0, 0, maxY, 0])))
    .setAttribute("JOINTS_0", acc(doc, buffer, "VEC4", new Uint8Array(12)))
    .setAttribute("WEIGHTS_0", acc(doc, buffer, "VEC4", new Float32Array([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0])));
  if (material) prim.setMaterial(material(doc));
  rig.addChild(doc.createNode("body").setMesh(doc.createMesh("m").addPrimitive(prim)).setSkin(skin));
  for (const clip of clips) {
    const sampler = doc
      .createAnimationSampler()
      .setInput(acc(doc, buffer, "SCALAR", new Float32Array([0, 1])))
      .setOutput(acc(doc, buffer, "VEC3", new Float32Array([0, 0.04, 0, 0, 0.04, 0])));
    const channel = doc.createAnimationChannel().setTargetNode(nodes.Hips).setTargetPath("translation").setSampler(sampler);
    doc.createAnimation(clip).addSampler(sampler).addChannel(channel);
  }
  return doc;
}

const write = async (doc, stem) => {
  const file = tmpGlb(stem);
  await new NodeIO().write(file, doc);
  return file;
};

// --- PROP_BONE_RE ----------------------------------------------------------
test("PROP_BONE_RE: hip stow sockets join weapon/shield/back; junk still fails", () => {
  for (const [name, ok] of [
    ["prop_weapon_r", true],
    ["prop_shield_l", true],
    ["prop_back_c", true],
    ["prop_hip_l", true],
    ["prop_hip_r", true],
    ["prop_hip_x", false],
    ["prop_hips_l", false],
    ["prop_thigh_l", false],
  ]) {
    assert.equal(PROP_BONE_RE.test(name), ok, name);
  }
});

// --- modularBase sockets -------------------------------------------------
const SOCKET_EXTRAS = {
  prop_weapon_r: { name: "prop_weapon_r", parent: "RightHand" },
  "handslot.r": { name: "handslot.r", parent: "prop_weapon_r" },
  prop_shield_l: { name: "prop_shield_l", parent: "LeftHand" },
  "handslot.l": { name: "handslot.l", parent: "prop_shield_l" },
  prop_hip_l: { name: "prop_hip_l", parent: "Hips" },
  prop_back_c: { name: "prop_back_c", parent: "Spine02" },
};
const writeBase = (drop = []) =>
  write(
    skinnedDoc({
      joints: MESHY.joints,
      parents: MESHY.parents,
      extras: Object.values(SOCKET_EXTRAS).filter((e) => !drop.includes(e.name)),
      minY: 0,
      maxY: 1.4,
      clips: BASE_CLIPS,
    }),
    "base",
  );
const base = (file) => validateGlb(file, { kind: "modularBase", anims: ANIMS });

test("config: modularBase declares required + optional sockets; weapon kind carries the W3 budget", () => {
  const { kinds } = loadConfig();
  assert.deepEqual(kinds.modularBase.sockets, {
    required: ["prop_weapon_r", "prop_shield_l"],
    optional: ["prop_back_c", "prop_hip_l"],
  });
  assert.equal(kinds.pipelineCharacter.sockets, undefined);
  assert.equal(kinds.hairPart.doubleSidedAlphaCards, true);
  const w = kinds.weapon;
  assert.equal(w.maxTriangles, 3000);
  assert.equal(w.maxBytes, 524288);
  assert.equal(w.maxTextureSize, 512);
  assert.equal(w.maxTextures, 1);
  assert.equal(w.requiredMaterialName, "Weapon");
  assert.deepEqual(w.requiredEmpties, ["grip_main", "tip", "butt", "rest_stow"]);
  assert.deepEqual(w.optionalEmpties, ["grip_off"]);
});

test("modularBase: all four sockets (prop_hip_l under Hips, prop_back_c) pass clean", async () => {
  const r = await base(await writeBase());
  assert.deepEqual(r.failures, []);
});

test("modularBase: stow sockets are optional", async () => {
  const r = await base(await writeBase(["prop_hip_l", "prop_back_c"]));
  assert.deepEqual(r.failures, []);
});

for (const drop of [["prop_weapon_r", "handslot.r"], ["prop_shield_l", "handslot.l"]]) {
  test(`modularBase: a base without ${drop[0]} fails the sockets gate naming it`, async () => {
    const r = await base(await writeBase(drop));
    assert.deepEqual(ids(r), ["sockets"]);
    assert.match(r.failures[0], new RegExp(`missing required socket bone\\(s\\) ${drop[0]}$`));
  });
}

test("modularBase: the sockets gate stays a failure at seed tier (fail-closed)", async () => {
  const r = await validateGlb(await writeBase(["prop_weapon_r", "handslot.r"]), {
    kind: "modularBase",
    anims: ANIMS,
    tier: "seed",
  });
  assert.deepEqual(r.failures, ["sockets: missing required socket bone(s) prop_weapon_r"]);
});

test("modularBase: a declared socket off the prop grammar is a config error, not an asset failure", async () => {
  const dir = mkdtempSync(path.join(TMP, "cfg-"));
  writeFileSync(
    path.join(dir, "forge.config.json"),
    JSON.stringify({ kinds: { modularBase: { maxTriangles: 1e4, maxTextureSize: 1024, requiredStates: [], rigReference: [], sockets: { required: ["prop_wepon"] } } } }),
  );
  await assert.rejects(validateGlb(await writeBase(), { kind: "modularBase", configDir: dir }), /declares socket\(s\) prop_wepon off prop_<kind>_<side>/);
});

// --- hairPart material-contract ------------------------------------------
const HAIR_CHAIN = [1, 2, 3].map((k) => ({ name: `sec_hair_c0_${k}`, parent: k === 1 ? "Head" : `sec_hair_c0_${k - 1}` }));
const writeHair = (alphaMode, doubleSided, name = "Hair") =>
  write(
    skinnedDoc({
      joints: ["Head"],
      parents: { Head: null },
      extras: HAIR_CHAIN,
      minY: 0.8,
      maxY: 1.0,
      material: (doc) => doc.createMaterial(name).setAlphaMode(alphaMode).setDoubleSided(doubleSided),
    }),
    "hair",
  );

for (const [alphaMode, doubleSided, failing] of [
  ["BLEND", false, true],
  ["MASK", false, true],
  ["BLEND", true, false],
  ["MASK", true, false],
  ["OPAQUE", false, false],
]) {
  test(`hairPart material-contract: ${alphaMode} doubleSided=${doubleSided} ${failing ? "fails" : "passes"}`, async () => {
    const r = await validateGlb(await writeHair(alphaMode, doubleSided, "HairBack"), { kind: "hairPart" });
    if (failing) {
      assert.deepEqual(ids(r), ["material-contract"]);
      assert.match(r.failures[0], new RegExp(`'HairBack' \\(${alphaMode}\\) must be doubleSided: true`));
    } else {
      assert.deepEqual(r.failures, []);
    }
  });
}

test("material-contract is hairPart-only: outfitPart alpha cards stay single-sided-legal", async () => {
  const { kinds } = loadConfig();
  assert.equal(kinds.outfitPart.doubleSidedAlphaCards, undefined);
  assert.equal(kinds.wholeBodyOutfit.doubleSidedAlphaCards, undefined);
});

// --- weapon kind ---------------------------------------------------------
const WEAPON_EMPTIES = { grip_main: [0, -0.2, 0], grip_off: [0, -0.24, 0], rest_stow: [0, 0, 0], tip: [0, 0.27, 0], butt: [0, -0.27, 0] };

/** An unskinned weapon: weapon_root holding a mesh of `tris` triangles plus mount empties. */
function weaponDoc({
  tris = 100,
  materials = ["Weapon"],
  textures = [256],
  empties = Object.keys(WEAPON_EMPTIES),
  meshOn = null,
  padBytes = 0,
} = {}) {
  const doc = new Document();
  const buffer = doc.createBuffer();
  const root = doc.createNode("weapon_root");
  doc.createScene("s").addChild(root);
  const pos = new Float32Array(tris * 9);
  for (let i = 0; i < tris; i++) pos.set([-0.01, -0.27 + i * 1e-4, 0, 0.01, -0.27 + i * 1e-4, 0, 0, 0.27, 0], i * 9);
  const uv = new Float32Array(tris * 6);
  const mats = materials.map((n, i) => {
    const m = doc.createMaterial(n);
    if (textures[i] != null) m.setBaseColorTexture(doc.createTexture(`t${i}`).setImage(flatPng(textures[i])).setMimeType("image/png"));
    return m;
  });
  for (let i = materials.length; i < textures.length; i++) {
    mats[0].setEmissiveTexture(doc.createTexture(`t${i}`).setImage(flatPng(textures[i])).setMimeType("image/png"));
  }
  const mesh = doc.createMesh("blade");
  const split = Math.max(1, mats.length);
  const per = Math.ceil(tris / split);
  for (let p = 0; p < split; p++) {
    const from = p * per;
    const to = Math.min(tris, from + per);
    if (to <= from) continue;
    const prim = doc
      .createPrimitive()
      .setAttribute("POSITION", acc(doc, buffer, "VEC3", pos.slice(from * 9, to * 9)))
      .setAttribute("TEXCOORD_0", acc(doc, buffer, "VEC2", uv.slice(from * 6, to * 6)));
    if (mats[p]) prim.setMaterial(mats[p]);
    mesh.addPrimitive(prim);
  }
  root.addChild(doc.createNode("blade").setMesh(mesh));
  for (const name of empties) {
    const node = doc.createNode(name).setTranslation(WEAPON_EMPTIES[name]);
    if (name === meshOn) node.setMesh(doc.createMesh(`${name}_m`).addPrimitive(mesh.listPrimitives()[0]));
    root.addChild(node);
  }
  if (padBytes) acc(doc, buffer, "SCALAR", new Float32Array(padBytes / 4));
  return doc;
}

const weapon = async (opts) => validateGlb(await write(weaponDoc(opts), "weapon"), { kind: "weapon" });

test("weapon: a contract-clean weapon (1 material 'Weapon', 512 px, 3000 tris, all empties) passes", async () => {
  const r = await weapon({ tris: 3000, textures: [512] });
  assert.deepEqual(r.failures, []);
});

test("weapon: grip_off is optional (1H)", async () => {
  const r = await weapon({ empties: ["grip_main", "rest_stow", "tip", "butt"] });
  assert.deepEqual(r.failures, []);
});

test("weapon: a mesh hanging off-centre is not judged by the bbox pivot", async () => {
  const doc = weaponDoc();
  doc.getRoot().listNodes().find((n) => n.getName() === "blade").setTranslation([0.4, 0, 0.4]);
  const r = await validateGlb(await write(doc, "weapon"), { kind: "weapon" });
  assert.deepEqual(r.failures, []);
});

for (const [label, opts, rule, detail] of [
  ["3001 tris", { tris: 3001 }, "triangles", /3001 > 3000 budget/],
  ["over 512 KB", { padBytes: 524288 }, "bytes", /> 524288 budget/],
  ["a 1024 px texture", { textures: [1024] }, "textures", /1024px > 512px budget/],
  ["two textures", { textures: [256, 256] }, "textures", /2 textures > 1 budget/],
  ["a tripo_material_* name", { materials: ["tripo_material_def103f8"] }, "material-contract", /expected exactly one material 'Weapon', found \['tripo_material_def103f8'\]/],
  ["two materials", { materials: ["Weapon", "Gem"], textures: [256] }, "material-contract", /found \['Weapon', 'Gem'\]/],
  ["no material", { materials: [], textures: [] }, "material-contract", /found \[none\]/],
  ["no grip_main", { empties: ["grip_off", "rest_stow", "tip", "butt"] }, "empties", /missing required empty grip_main$/],
  ["no rest_stow", { empties: ["grip_main", "tip", "butt"] }, "empties", /missing required empty rest_stow$/],
  ["no tip or butt", { empties: ["grip_main", "rest_stow"] }, "empties", /missing required empties tip, butt$/],
  ["a grip_main carrying a mesh", { meshOn: "grip_main" }, "empties", /grip_main must be empties/],
]) {
  test(`weapon: ${label} fails ${rule}`, async () => {
    const r = await weapon(opts);
    assert.deepEqual(ids(r), [rule]);
    assert.ok(r.failures.some((f) => detail.test(f)), r.failures.join("\n"));
  });
}

test("weapon: contract rules stay failures at seed tier; budgets demote as usual", async () => {
  const file = await write(weaponDoc({ tris: 3001, materials: ["tripo_material_x"], empties: ["grip_main"] }), "weapon");
  const r = await validateGlb(file, { kind: "weapon", tier: "seed" });
  assert.deepEqual(ids(r), ["empties", "material-contract"]);
  assert.ok(r.warnings.some((w) => w.startsWith("triangles: 3001 > 3000")));
});

test("weapon: a meshed node cannot hide behind a same-named empty", async () => {
  const doc = weaponDoc({ empties: ["grip_off", "rest_stow", "tip", "butt"] });
  const root = doc.getRoot().listNodes().find((n) => n.getName() === "weapon_root");
  const blade = doc.getRoot().listMeshes()[0];
  root.addChild(doc.createNode("grip_main").setMesh(doc.createMesh("dup").addPrimitive(blade.listPrimitives()[0])));
  root.addChild(doc.createNode("grip_main"));
  const r = await validateGlb(await write(doc, "weapon"), { kind: "weapon" });
  assert.deepEqual(r.failures, ["empties: grip_main must be empties (carry a mesh)"]);
});

test("weapon: a primitive with no material fails even when 'Weapon' is the only material", async () => {
  const doc = weaponDoc();
  const blade = doc.getRoot().listMeshes()[0];
  const bare = doc.createPrimitive().setAttribute("POSITION", blade.listPrimitives()[0].getAttribute("POSITION"));
  blade.addPrimitive(bare);
  const r = await validateGlb(await write(doc, "weapon"), { kind: "weapon" });
  assert.deepEqual(r.failures, ["material-contract: mesh(es) 'blade' have a primitive with no material"]);
});

// The owned sergeant sword lives in the private asset studio (never mutated here). Pre-rebake it must fail
// only the W3 budget/material/naming checks: empties, triangles and structure already hold.
const SERGEANT = "/Users/pasitnusso/asset-studio-private/atlas-3d-plan/lib/weapons/sword-p4-sergeant.glb";
test("weapon: sword-p4-sergeant.glb fails only the expected pre-rebake checks", { skip: !existsSync(SERGEANT) && "PRIV not on disk" }, async () => {
  const r = await validateGlb(SERGEANT, { kind: "weapon" });
  assert.deepEqual(ids(r), ["bytes", "material-contract", "naming", "textures"]);
  assert.ok(r.failures.some((f) => /^material-contract: .*found \['tripo_material_/.test(f)));
  assert.ok(r.failures.some((f) => /^textures: 4096px > 512px budget/.test(f)));
  assert.ok(r.failures.some((f) => /^textures: 3 textures > 1 budget/.test(f)));
});
