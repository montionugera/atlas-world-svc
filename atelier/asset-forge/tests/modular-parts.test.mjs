// F-375: modular outfitPart / hairPart kinds (character pipeline v2, Wave 1).
// Parts are built in memory on the meshy-humanoid 24-bone master, so nothing
// depends on the LFS donor or the gitignored studio-cache.
import { test, after } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { Document, NodeIO } from "@gltf-transform/core";
import {
  validateGlb,
  validateManifest,
  loadConfig,
  readRestPose,
} from "../validate.mjs";
import { intake, checkSlotMeta } from "../intake.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FORGE = path.resolve(HERE, "..");
const MESHY = JSON.parse(
  readFileSync(
    path.join(FORGE, "rig-reference/meshy-humanoid.bones.json"),
    "utf8",
  ),
);
const TMP = mkdtempSync(path.join(os.tmpdir(), "modular-parts-"));
after(() => rmSync(TMP, { recursive: true, force: true }));

let counter = 0;
const tmpGlb = (stem) => path.join(TMP, `${stem}_${counter++}.glb`);

/**
 * Writes a skinned part. joints/parents default to the meshy master; extras
 * [{name,parent}] add secondary bones; nudge {joint: [dx,dy,dz]} shifts one
 * joint's rest translation (metres); mesh {minY,maxY,x} places the triangle.
 */
async function writePart(file, opts = {}) {
  const {
    joints = MESHY.joints,
    parents = MESHY.parents,
    extras = [],
    nudge = {},
    rotate = {},
    joints1 = false,
    mesh = { minY: 0, maxY: 1, x: 0 },
    padFloats = 0,
  } = opts;
  const doc = new Document();
  const buffer = doc.createBuffer();
  const parentOf = { ...parents };
  for (const e of extras) parentOf[e.name] = e.parent;
  const names = [...joints, ...extras.map((e) => e.name)];
  const nodes = {};
  names.forEach((name, i) => {
    const base = [((i % 5) - 2) * 0.01, 0.04, ((i % 3) - 1) * 0.005];
    const d = nudge[name] ?? [0, 0, 0];
    nodes[name] = doc
      .createNode(name)
      .setTranslation([base[0] + d[0], base[1] + d[1], base[2] + d[2]]);
    if (rotate[name]) nodes[name].setRotation(rotate[name]);
  });
  const scene = doc.createScene("s");
  const rig = doc.createNode("Rig");
  scene.addChild(rig);
  for (const name of names) {
    const p = parentOf[name];
    if (p && nodes[p]) nodes[p].addChild(nodes[name]);
    else rig.addChild(nodes[name]);
  }
  const skin = doc.createSkin("skin");
  for (const name of names) skin.addJoint(nodes[name]);
  const acc = (type, arr) =>
    doc.createAccessor().setBuffer(buffer).setType(type).setArray(arr);
  const { minY, maxY, x } = mesh;
  const prim = doc
    .createPrimitive()
    .setAttribute(
      "POSITION",
      acc(
        "VEC3",
        new Float32Array([x - 0.1, minY, 0, x + 0.1, minY, 0, x, maxY, 0]),
      ),
    )
    .setAttribute("JOINTS_0", acc("VEC4", new Uint8Array(12)))
    .setAttribute(
      "WEIGHTS_0",
      acc("VEC4", new Float32Array([1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0])),
    );
  if (joints1) {
    prim
      .setAttribute("JOINTS_1", acc("VEC4", new Uint8Array(12)))
      .setAttribute("WEIGHTS_1", acc("VEC4", new Float32Array(12)));
  }
  if (padFloats > 0) acc("SCALAR", new Float32Array(padFloats));
  rig.addChild(
    doc
      .createNode("part")
      .setMesh(doc.createMesh("m").addPrimitive(prim))
      .setSkin(skin),
  );
  await new NodeIO().write(file, doc);
  return file;
}

/** Writes a part whose .glb is exactly `target` bytes (GLB sizes step by 4). */
async function writeExactSize(file, target, opts = {}) {
  let pad = 0;
  for (let i = 0; i < 6; i++) {
    await writePart(file, { ...opts, padFloats: pad });
    const size = statSync(file).size;
    if (size === target) return file;
    pad += (target - size) / 4;
  }
  throw new Error(`could not hit ${target} bytes`);
}

const BASE = await writePart(path.join(TMP, "char_base.glb"));
const ids = (r) => r.failures.map((f) => f.split(":")[0]);
const outfit = (file, extra = {}) =>
  validateGlb(file, { kind: "outfitPart", baseGlb: BASE, ...extra });
const HAIR_JOINTS = ["Head"];
const HAIR_PARENTS = { Head: null };
const hairChain = (depth, chain = 0) =>
  Array.from({ length: depth }, (_, i) => ({
    name: `sec_hair_c${chain}_${i + 1}`,
    parent: i === 0 ? "Head" : `sec_hair_c${chain}_${i}`,
  }));
const writeHair = (opts = {}) =>
  writePart(tmpGlb("hair"), {
    joints: HAIR_JOINTS,
    parents: HAIR_PARENTS,
    extras: hairChain(3),
    mesh: { minY: 0.8, maxY: 1.0, x: 0 },
    ...opts,
  });

// --- config ---------------------------------------------------------------
test("config: modular kinds carry the SSoT caps; legacy pipelineCharacter keeps 3,145,728 B", () => {
  const { kinds } = loadConfig();
  assert.equal(kinds.outfitPart.maxBytes, 2936012);
  assert.equal(kinds.outfitPart.maxTriangles, 15000);
  assert.deepEqual(kinds.outfitPart.requiredStates, []);
  assert.equal(kinds.hairPart.maxBytes, 629145);
  assert.equal(kinds.hairPart.maxTriangles, 3500);
  assert.equal(kinds.hairPart.maxExtraBones, 12);
  assert.deepEqual(kinds.hairPart.requiredStates, []);
  assert.equal(kinds.pipelineCharacter.maxBytes, 3145728);
  assert.equal(kinds.chibiPlayer, undefined);
  assert.equal(kinds.pipelineCharacter.modular, undefined);
});

// --- 0 clips / pivot --------------------------------------------------------
test("outfitPart: a 0-clip outfit on the 24-bone master with identical rest pose passes clean", async () => {
  const r = await outfit(await writePart(tmpGlb("outfit")));
  assert.deepEqual(r.failures, []);
});

test("hairPart: a 0-clip hair chain floating at head height passes (|minY| skipped)", async () => {
  const r = await validateGlb(await writeHair(), { kind: "hairPart" });
  assert.deepEqual(r.failures, []);
});

test("hairPart: X/Z centering is still enforced", async () => {
  const r = await validateGlb(
    await writeHair({ mesh: { minY: 0.8, maxY: 1.0, x: 0.5 } }),
    { kind: "hairPart" },
  );
  assert.ok(ids(r).includes("pivot"), r.failures.join(" | "));
});

test("outfitPart: the |minY| grounding check still applies", async () => {
  const r = await outfit(
    await writePart(tmpGlb("outfit"), { mesh: { minY: 0.5, maxY: 1, x: 0 } }),
  );
  assert.ok(ids(r).includes("pivot"), r.failures.join(" | "));
});

// --- rest-pose parity -------------------------------------------------------
test("rest-pose: 0.9 mm off the base passes, 1.1 mm fails naming the joint", async () => {
  const ok = await outfit(
    await writePart(tmpGlb("outfit"), { nudge: { LeftHand: [0.0009, 0, 0] } }),
  );
  assert.ok(!ids(ok).includes("rest-pose"), ok.failures.join(" | "));
  const bad = await outfit(
    await writePart(tmpGlb("outfit"), { nudge: { LeftHand: [0.0011, 0, 0] } }),
  );
  assert.ok(ids(bad).includes("rest-pose"), bad.failures.join(" | "));
  assert.match(bad.failures.join(), /LeftHand/);
});

test("rest-pose: a moved parent fails bone length even when it drags its children along", async () => {
  const r = await outfit(
    await writePart(tmpGlb("outfit"), {
      nudge: { LeftForeArm: [0, 0.003, 0] },
    }),
  );
  assert.match(r.failures.join("\n"), /rest-pose: .*bone length/);
});

test("rest-pose: a JSON rest-pose reference works like the base glb", async () => {
  const json = path.join(TMP, "base.rest.json");
  const pose = await readRestPose(BASE);
  writeFileSync(
    json,
    JSON.stringify({
      joints: Object.fromEntries(pose.positions),
      bases: Object.fromEntries(pose.bases),
      parents: pose.parents,
    }),
  );
  const ok = await validateGlb(await writePart(tmpGlb("outfit")), {
    kind: "outfitPart",
    baseGlb: json,
  });
  assert.deepEqual(ok.failures, []);
  const bad = await validateGlb(
    await writePart(tmpGlb("outfit"), { nudge: { Head: [0, 0, 0.002] } }),
    { kind: "outfitPart", baseGlb: json },
  );
  assert.ok(ids(bad).includes("rest-pose"), bad.failures.join(" | "));
});

test("rest-pose: outfitPart without a base reference fails closed", async () => {
  const r = await validateGlb(await writePart(tmpGlb("outfit")), {
    kind: "outfitPart",
  });
  assert.match(r.failures.join(), /rest-pose: .*base skeleton/);
});

test("rest-pose: a base reference path that does not exist fails", async () => {
  const r = await outfit(await writePart(tmpGlb("outfit")), {
    baseGlb: path.join(TMP, "nope.glb"),
  });
  assert.match(r.failures.join(), /rest-pose: .*not found/);
});

// --- skin influences ----------------------------------------------------------
test("JOINTS_1 (>4 influences) hard-fails outfitPart and hairPart", async () => {
  const o = await outfit(await writePart(tmpGlb("outfit"), { joints1: true }));
  assert.ok(ids(o).includes("skin-weights"), o.failures.join(" | "));
  assert.match(o.failures.join(), /JOINTS_1/);
  const h = await validateGlb(await writeHair({ joints1: true }), {
    kind: "hairPart",
  });
  assert.ok(ids(h).includes("skin-weights"), h.failures.join(" | "));
});

// --- sec_* depth / skirt ban / cap -------------------------------------------
test("sec_* depth: _1.._3 passes, _4 fails on outfitPart and hairPart", async () => {
  const cape = (depth) =>
    Array.from({ length: depth }, (_, i) => ({
      name: `sec_cape_c0_${i + 1}`,
      parent: i === 0 ? "Spine02" : `sec_cape_c0_${i}`,
    }));
  const ok = await outfit(
    await writePart(tmpGlb("outfit"), { extras: cape(3) }),
  );
  assert.deepEqual(ok.failures, []);
  const bad = await outfit(
    await writePart(tmpGlb("outfit"), { extras: cape(4) }),
  );
  assert.match(bad.failures.join(), /sec_cape_c0_4/);
  const hair = await validateGlb(await writeHair({ extras: hairChain(4) }), {
    kind: "hairPart",
  });
  assert.match(hair.failures.join(), /skeleton-grammar: sec_hair_c0_4/);
});

test("skirt_* bones are banned on modular parts", async () => {
  const r = await outfit(
    await writePart(tmpGlb("outfit"), {
      extras: [{ name: "skirt_l0_1", parent: "Hips" }],
    }),
  );
  assert.match(r.failures.join(), /skirt_l0_1: skirt_\* bones are banned/);
});

test("hairPart: 12 secondary bones pass, 13 fail the cap", async () => {
  const twelve = [
    ...hairChain(3, 0),
    ...hairChain(3, 1),
    ...hairChain(3, 2),
    ...hairChain(3, 3),
  ];
  const ok = await validateGlb(await writeHair({ extras: twelve }), {
    kind: "hairPart",
  });
  assert.deepEqual(ok.failures, []);
  const bad = await validateGlb(
    await writeHair({ extras: [...twelve, ...hairChain(1, 4)] }),
    { kind: "hairPart" },
  );
  assert.match(bad.failures.join(), /skeleton-cap: 13 extra bones > 12/);
});

test("legacy: pipelineCharacter still accepts sec_*_4 (npc:maro_folk_girl shape)", async () => {
  const file = await writePart(tmpGlb("legacy"), {
    extras: [1, 2, 3, 4].map((k) => ({
      name: `sec_hair_c1_${k}`,
      parent: k === 1 ? "Head" : `sec_hair_c1_${k - 1}`,
    })),
  });
  const r = await validateGlb(file, { kind: "pipelineCharacter" });
  const skel = r.failures.filter((f) => /^(skeleton|skin-weights)/.test(f));
  assert.deepEqual(skel, []);
});

// --- byte cap -----------------------------------------------------------------
test("bytes: outfitPart at 2,936,012 B passes the cap, 2,936,016 B fails it", async () => {
  const at = await outfit(await writeExactSize(tmpGlb("outfit"), 2936012));
  assert.ok(!ids(at).includes("bytes"), at.failures.join(" | "));
  const over = await outfit(await writeExactSize(tmpGlb("outfit"), 2936016));
  assert.match(over.failures.join(), /bytes: 2936016 > 2936012 budget/);
});

// --- manifest mode ------------------------------------------------------------
test("manifest: outfitPart resolves baseSkeleton by manifest key; without it the entry fails closed", async () => {
  const root = mkdtempSync(path.join(TMP, "root-"));
  const configDir = path.join(root, "atelier/asset-forge");
  mkdirSync(configDir, { recursive: true });
  cpSync(
    path.join(FORGE, "forge.config.json"),
    path.join(configDir, "forge.config.json"),
  );
  cpSync(
    path.join(FORGE, "rig-reference"),
    path.join(configDir, "rig-reference"),
    { recursive: true },
  );
  mkdirSync(path.join(root, "art-source"));
  const part = await writePart(path.join(root, "outfit_elf_scout.glb"));
  writeFileSync(
    path.join(root, "art-source/LICENSES.md"),
    "- outfit_elf_scout\n- outfit:bare\n",
  );
  const manifest = path.join(root, "manifest.json");
  writeFileSync(
    manifest,
    JSON.stringify({
      entries: {
        "char:elf_base": {
          scene: BASE,
          kind: "pipelineCharacter",
          tier: "seed",
        },
        "outfit:elf_scout": {
          scene: part,
          kind: "outfitPart",
          baseSkeleton: "char:elf_base",
        },
        "outfit:bare": { scene: part, kind: "outfitPart" },
      },
    }),
  );
  const r = await validateManifest(manifest, { configDir });
  const scout = r.failures.filter((f) => f.startsWith("outfit:elf_scout"));
  assert.deepEqual(scout, []);
  assert.match(
    r.failures.join("\n"),
    /outfit:bare: rest-pose: .*base skeleton/,
  );
});

// --- intake: pull-only + slot metadata ---------------------------------------
const SLOT_OUTFIT = {
  slot: "outfit",
  hideBodyRegions: ["torso", "legs"],
  baseSkeleton: "char:elf_base",
  rights: "studio-private (owner-commissioned)",
};
const SLOT_HAIR = {
  slot: "hair",
  attachBone: "Head",
  rights: "studio-private (owner-commissioned)",
};

test("checkSlotMeta: good outfit and hair metadata pass", () => {
  assert.deepEqual(checkSlotMeta("outfitPart", SLOT_OUTFIT), []);
  assert.deepEqual(checkSlotMeta("hairPart", SLOT_HAIR), []);
});

test("checkSlotMeta: missing, unknown and malformed fields are refused", () => {
  assert.match(checkSlotMeta("outfitPart", null).join(), /needs slot metadata/);
  assert.match(
    checkSlotMeta("outfitPart", {
      ...SLOT_OUTFIT,
      baseSkeleton: undefined,
    }).join(),
    /baseSkeleton/,
  );
  assert.match(
    checkSlotMeta("hairPart", { ...SLOT_HAIR, attachBone: "" }).join(),
    /attachBone/,
  );
  assert.match(
    checkSlotMeta("outfitPart", {
      ...SLOT_OUTFIT,
      hideBodyRegions: ["torso", "tail"],
    }).join(),
    /hideBodyRegions/,
  );
  assert.match(
    checkSlotMeta("outfitPart", { ...SLOT_OUTFIT, colour: "red" }).join(),
    /unknown field\(s\) colour/,
  );
  assert.match(
    checkSlotMeta("hairPart", { ...SLOT_HAIR, rights: " " }).join(),
    /rights/,
  );
});

function sandbox() {
  const root = mkdtempSync(path.join(TMP, "intake-"));
  mkdirSync(path.join(root, "game-client/assets/characters"), {
    recursive: true,
  });
  mkdirSync(path.join(root, "art-source"));
  cpSync(
    BASE,
    path.join(root, "game-client/assets/characters/char_elf_base.glb"),
  );
  const manifestPath = path.join(root, "game-client/assets/manifest.json");
  writeFileSync(
    manifestPath,
    JSON.stringify(
      {
        version: 2,
        entries: {
          "char:elf_base": {
            scene: "res://assets/characters/char_elf_base.glb",
            kind: "pipelineCharacter",
            license: "x",
            tier: "seed",
          },
        },
      },
      null,
      2,
    ),
  );
  writeFileSync(
    path.join(root, "art-source/LICENSES.md"),
    "- outfit_elf_scout\n- hair_elf_long_wave\n",
  );
  return { root, manifestPath };
}

function studioFor(bytes) {
  const sha256 = createHash("sha256").update(bytes).digest("hex");
  const record = {
    id: "a-9",
    sha256,
    tags: ["t-1"],
    mediaUrl: "/v1/library/assets/a-9/media",
  };
  return {
    assetId: "a-9",
    tag: "t-1",
    token: "t",
    fetchImpl: async (url) =>
      new URL(String(url)).pathname.endsWith("/media")
        ? new Response(bytes, { status: 200 })
        : new Response(JSON.stringify({ asset: record }), { status: 200 }),
    sha256,
  };
}

test("intake: modular kinds refuse copy mode (pull-only)", async () => {
  const { root, manifestPath } = sandbox();
  const before = readFileSync(manifestPath, "utf8");
  const r = await intake(await writePart(tmpGlb("outfit_elf_scout")), {
    key: "outfit:x",
    license: "CC0",
    root,
    kind: "outfitPart",
    slot: SLOT_OUTFIT,
    driftGate: async () => ({ ok: true }),
  });
  assert.equal(r.ok, false);
  assert.match(r.failures.join(), /outfitPart is pull-only/);
  assert.equal(readFileSync(manifestPath, "utf8"), before);
});

test("intake: modular kinds refuse any anims map, even an empty one", async () => {
  const { root } = sandbox();
  const s = studioFor(readFileSync(await writePart(tmpGlb("outfit"))));
  const r = await intake(null, {
    key: "outfit:x",
    root,
    kind: "outfitPart",
    destName: "outfit_elf_scout.glb",
    anims: {},
    slot: SLOT_OUTFIT,
    studio: s,
    driftGate: async () => ({ ok: true }),
  });
  assert.equal(r.ok, false);
  assert.match(r.failures.join(), /anims: outfitPart carries no clips/);
});

test("intake: modular kinds refuse missing slot metadata before any download", async () => {
  const { root } = sandbox();
  const calls = [];
  const s = studioFor(readFileSync(await writePart(tmpGlb("outfit"))));
  const fetchImpl = s.fetchImpl;
  s.fetchImpl = async (url) => {
    calls.push(String(url));
    return fetchImpl(url);
  };
  const r = await intake(null, {
    key: "outfit:x",
    root,
    kind: "outfitPart",
    destName: "outfit_elf_scout.glb",
    studio: s,
    driftGate: async () => ({ ok: true }),
  });
  assert.equal(r.ok, false);
  assert.match(r.failures.join(), /needs slot metadata/);
  assert.equal(calls.length, 0);
});

test("intake: outfitPart pull writes a flat slot entry with anims null, checked against the base by manifest key", async () => {
  const { root, manifestPath } = sandbox();
  const s = studioFor(readFileSync(await writePart(tmpGlb("outfit"))));
  const r = await intake(null, {
    key: "outfit:elf_scout",
    root,
    kind: "outfitPart",
    destName: "outfit_elf_scout.glb",
    slot: SLOT_OUTFIT,
    studio: s,
    driftGate: async () => ({ ok: true }),
  });
  assert.equal(r.ok, true, r.failures?.join());
  const e = JSON.parse(readFileSync(manifestPath, "utf8")).entries[
    "outfit:elf_scout"
  ];
  assert.equal(e.kind, "outfitPart");
  assert.equal(e.scene, `res://studio-cache/${s.sha256}.glb`);
  assert.equal(e.license, "studio-private");
  assert.equal(e.anims, undefined);
  assert.equal(e.slot, "outfit");
  assert.deepEqual(e.hideBodyRegions, ["torso", "legs"]);
  assert.equal(e.baseSkeleton, "char:elf_base");
  assert.equal(e.rights, SLOT_OUTFIT.rights);
  assert.equal(
    existsSync(
      path.join(root, "game-client/assets/characters/outfit_elf_scout.glb"),
    ),
    false,
  );
});

test("intake: an outfit off the base rest pose is refused with zero manifest writes", async () => {
  const { root, manifestPath } = sandbox();
  const before = readFileSync(manifestPath, "utf8");
  const s = studioFor(
    readFileSync(
      await writePart(tmpGlb("outfit"), {
        nudge: { RightHand: [0, 0.002, 0] },
      }),
    ),
  );
  const r = await intake(null, {
    key: "outfit:elf_scout",
    root,
    kind: "outfitPart",
    destName: "outfit_elf_scout.glb",
    slot: SLOT_OUTFIT,
    studio: s,
    driftGate: async () => ({ ok: true }),
  });
  assert.equal(r.ok, false);
  assert.match(r.failures.join(), /rest-pose/);
  assert.equal(readFileSync(manifestPath, "utf8"), before);
});

test("intake: hairPart pull writes attachBone and needs no base skeleton", async () => {
  const { root, manifestPath } = sandbox();
  const s = studioFor(readFileSync(await writeHair()));
  const r = await intake(null, {
    key: "hair:elf_long_wave",
    root,
    kind: "hairPart",
    destName: "hair_elf_long_wave.glb",
    slot: SLOT_HAIR,
    studio: s,
    driftGate: async () => ({ ok: true }),
  });
  assert.equal(r.ok, true, r.failures?.join());
  const e = JSON.parse(readFileSync(manifestPath, "utf8")).entries[
    "hair:elf_long_wave"
  ];
  assert.equal(e.attachBone, "Head");
  assert.equal(e.kind, "hairPart");
});

// --- review round (F-375): fail-closed seed tier, partial base, rotation, topology
test("seed tier never demotes modular rules (fail-closed)", async () => {
  const file = await writePart(tmpGlb("outfit"), { joints1: true });
  const r = await validateGlb(file, { kind: "outfitPart", tier: "seed" });
  assert.match(r.failures.join("\n"), /skin-weights: .*JOINTS_1/);
  assert.match(r.failures.join("\n"), /rest-pose: .*base skeleton reference/);
});

test("rest-pose: a partial base (only Hips) fails instead of passing on the shared joint", async () => {
  const json = path.join(TMP, "partial.rest.json");
  const pose = await readRestPose(BASE);
  writeFileSync(
    json,
    JSON.stringify({
      joints: { Hips: pose.positions.get("Hips") },
      parents: { Hips: null },
    }),
  );
  const r = await validateGlb(
    await writePart(tmpGlb("outfit"), { nudge: { Head: [0.05, 0, 0] } }),
    {
      kind: "outfitPart",
      baseGlb: json,
    },
  );
  assert.match(
    r.failures.join(),
    /rest-pose: base skeleton lacks master joint\(s\) .*Head/,
  );
});

test("rest-pose: a leaf joint rotated 90 deg in place fails on rotation", async () => {
  const q = [0, 0, Math.SQRT1_2, Math.SQRT1_2];
  const r = await outfit(
    await writePart(tmpGlb("outfit"), { rotate: { head_end: q } }),
  );
  assert.match(
    r.failures.join(),
    /rest-pose: 1 joint rotation\(s\) .*head_end/,
  );
});

test("hairPart: a sec_*_1 bone must hang off a master secParent", async () => {
  const r = await validateGlb(
    await writeHair({
      joints: ["Head", "LeftHand"],
      parents: { Head: null, LeftHand: null },
      extras: [{ name: "sec_hair_c0_1", parent: "LeftHand" }],
    }),
    { kind: "hairPart" },
  );
  assert.match(
    r.failures.join(),
    /skeleton-topology: sec_hair_c0_1 parent LeftHand not in/,
  );
});

test("manifest: a baseSkeleton key whose entry has no scene fails that entry, not the run", async () => {
  const root = mkdtempSync(path.join(TMP, "root-"));
  const configDir = path.join(root, "atelier/asset-forge");
  mkdirSync(configDir, { recursive: true });
  cpSync(
    path.join(FORGE, "forge.config.json"),
    path.join(configDir, "forge.config.json"),
  );
  cpSync(
    path.join(FORGE, "rig-reference"),
    path.join(configDir, "rig-reference"),
    { recursive: true },
  );
  mkdirSync(path.join(root, "art-source"));
  writeFileSync(path.join(root, "art-source/LICENSES.md"), "- outfit_x\n");
  const part = await writePart(path.join(root, "outfit_x.glb"));
  const manifest = path.join(root, "manifest.json");
  writeFileSync(
    manifest,
    JSON.stringify({
      entries: {
        "char:noscene": { kind: "unlistedKind" },
        "outfit:x": {
          scene: part,
          kind: "outfitPart",
          baseSkeleton: "char:noscene",
        },
      },
    }),
  );
  const r = await validateManifest(manifest, { configDir });
  assert.match(
    r.failures.join("\n"),
    /outfit:x: rest-pose: base skeleton char:noscene \(manifest entry has no scene\) not found/,
  );
});

test("checkSlotMeta: attachBone must be a master rig joint", () => {
  assert.match(
    checkSlotMeta("hairPart", { ...SLOT_HAIR, attachBone: "Skull" }).join(),
    /attachBone 'Skull' is not a master rig joint/,
  );
});

test("rest-pose: a JSON base without rotations fails instead of skipping the rotation check", async () => {
  const json = path.join(TMP, "nobases.rest.json");
  const pose = await readRestPose(BASE);
  writeFileSync(
    json,
    JSON.stringify({
      joints: Object.fromEntries(pose.positions),
      parents: pose.parents,
    }),
  );
  const r = await validateGlb(await writePart(tmpGlb("outfit")), {
    kind: "outfitPart",
    baseGlb: json,
  });
  assert.match(
    r.failures.join(),
    /rest-pose: base skeleton has no rotation for master joint\(s\)/,
  );
});
