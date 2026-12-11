// F-401 (#336 Wave 1A): wholeBodyOutfit kind — one capped-scalp rigged GLB per outfit on the 24-bone master,
// a dedicated Face material on the standard Face UV layout, and crown clearance inside every fitted wig.
// Fixtures are built in memory, so nothing depends on the gitignored studio-cache.
import { test, after } from "node:test";
import assert from "node:assert/strict";
import {
  cpSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { inflateSync } from "node:zlib";
import { Document, NodeIO } from "@gltf-transform/core";
import { validateGlb, validateManifest, loadConfig } from "../validate.mjs";
import { checkSlotMeta } from "../intake.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const MESHY = JSON.parse(
  readFileSync(
    path.join(HERE, "..", "rig-reference/meshy-humanoid.bones.json"),
    "utf8",
  ),
);
const TMP = mkdtempSync(path.join(os.tmpdir(), "whole-body-"));
after(() => rmSync(TMP, { recursive: true, force: true }));
let counter = 0;
const tmpGlb = (stem) => path.join(TMP, `${stem}_${counter++}.glb`);

// Skull centre = mean(Head 1.20, head_end 1.36) = y 1.28; the crown vertex sits CROWN_R above it.
const CENTRE_Y = 1.28;
const CROWN_R = 0.09;
const PNG_1PX = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);
// Face triangles over each eye; their UVs are the standard front projection: Head joint y 1.20, frame x
// [-0.10, 0.10] and y [1.16, 1.36], glTF v down (u = (x + 0.1) / 0.2, v = 1 - (y - 1.16) / 0.2).
const FACE_POS = [
  0.03, 1.25, 0.08, 0.05, 1.25, 0.08, 0.04, 1.27, 0.08, -0.03, 1.25, 0.08,
  -0.05, 1.25, 0.08, -0.04, 1.27, 0.08,
];
const project = (pos) =>
  Array.from({ length: pos.length / 3 }, (_, i) => [
    (pos[i * 3] + 0.1) / 0.2,
    1 - (pos[i * 3 + 1] - 1.16) / 0.2,
  ]).flat();
const EYE_UVS = project(FACE_POS);

const translationOf = (name) =>
  ({
    Hips: [0, 0.9, 0],
    Head: [0, 0.3, 0],
    head_end: [0, 0.16, 0],
    LeftArm: [0.1, 0, 0],
    RightArm: [-0.1, 0, 0],
  })[name] ?? [0, 0, 0];

/** A skinned glb on the meshy master. prims: [{material, positions, uvs?, texture?}]. */
async function writeSkinned(
  file,
  {
    prims,
    joints = MESHY.joints,
    parents = MESHY.parents,
    extras = [],
    nudge = {},
    meshNodeOffset = [0, 0, 0],
  },
) {
  const doc = new Document();
  const buffer = doc.createBuffer();
  const parentOf = { ...parents };
  for (const e of extras) parentOf[e.name] = e.parent;
  const names = [...joints, ...extras.map((e) => e.name)];
  const nodes = {};
  for (const name of names) {
    const t = translationOf(name);
    const d = nudge[name] ?? [0, 0, 0];
    nodes[name] = doc
      .createNode(name)
      .setTranslation([t[0] + d[0], t[1] + d[1], t[2] + d[2]]);
  }
  const scene = doc.createScene("s");
  const rig = doc.createNode("Rig");
  scene.addChild(rig);
  for (const name of names)
    (parentOf[name] && nodes[parentOf[name]]
      ? nodes[parentOf[name]]
      : rig
    ).addChild(nodes[name]);
  const skin = doc.createSkin("skin");
  for (const name of names) skin.addJoint(nodes[name]);
  const acc = (type, arr) =>
    doc.createAccessor().setBuffer(buffer).setType(type).setArray(arr);
  const mesh = doc.createMesh("body");
  for (const p of prims) {
    const n = p.positions.length / 3;
    const weights = new Float32Array(n * 4);
    for (let i = 0; i < n; i++) weights[i * 4] = 1;
    const material = doc.createMaterial(p.material);
    if (p.texture !== false && p.uvs) {
      material.setBaseColorTexture(
        doc.createTexture("t").setImage(PNG_1PX).setMimeType("image/png"),
      );
    }
    const prim = doc
      .createPrimitive()
      .setMaterial(material)
      .setAttribute("POSITION", acc("VEC3", new Float32Array(p.positions)))
      .setAttribute("JOINTS_0", acc("VEC4", new Uint8Array(n * 4)))
      .setAttribute("WEIGHTS_0", acc("VEC4", weights));
    if (p.uvs)
      prim.setAttribute("TEXCOORD_0", acc("VEC2", new Float32Array(p.uvs)));
    mesh.addPrimitive(prim);
  }
  rig.addChild(
    doc
      .createNode("WholeBody")
      .setTranslation(meshNodeOffset)
      .setMesh(mesh)
      .setSkin(skin),
  );
  await new NodeIO().write(file, doc);
  return file;
}

const BODY = {
  material: "Body_SKIN",
  positions: [
    -0.1,
    0,
    0,
    0.1,
    0,
    0,
    0,
    1.0,
    0,
    0.02,
    CENTRE_Y + CROWN_R - 0.002,
    0,
    -0.02,
    CENTRE_Y + CROWN_R - 0.002,
    0,
    0,
    CENTRE_Y + CROWN_R,
    0.01,
  ],
};
const face = (uvs = EYE_UVS, extra = {}) => ({
  material: "Face",
  positions: FACE_POS,
  uvs,
  ...extra,
});
const writeOutfit = (opts = {}) =>
  writeSkinned(tmpGlb("outfit"), { prims: [BODY, face()], ...opts });

/** A wig roof: one quad at height CENTRE_Y + h covering the crown (ray-cast from the skull centre). */
async function writeHair(h) {
  const y = CENTRE_Y + h;
  const doc = new Document();
  const buffer = doc.createBuffer();
  const acc = (type, arr) =>
    doc.createAccessor().setBuffer(buffer).setType(type).setArray(arr);
  const prim = doc
    .createPrimitive()
    .setAttribute(
      "POSITION",
      acc(
        "VEC3",
        new Float32Array([
          -0.3,
          y,
          -0.3,
          0.3,
          y,
          -0.3,
          0.3,
          y,
          0.3,
          -0.3,
          y,
          0.3,
        ]),
      ),
    )
    .setIndices(acc("SCALAR", new Uint16Array([0, 1, 2, 0, 2, 3])));
  doc
    .createScene("s")
    .addChild(
      doc
        .createNode("HairMesh")
        .setMesh(doc.createMesh("hair").addPrimitive(prim)),
    );
  const file = tmpGlb("hair");
  await new NodeIO().write(file, doc);
  return file;
}

const BASE = await writeSkinned(path.join(TMP, "char_base.glb"), {
  prims: [BODY],
});
const HAIR_OK = await writeHair(CROWN_R + 0.01);
const wholeBody = (file, extra = {}) =>
  validateGlb(file, {
    kind: "wholeBodyOutfit",
    baseGlb: BASE,
    hairGlbs: [HAIR_OK],
    ...extra,
  });
const rules = (r) => r.failures.map((f) => f.split(":")[0]);
const SLOT = {
  slot: "outfit",
  hideBodyRegions: ["head", "torso", "arms", "legs", "hands", "feet"],
  baseSkeleton: "char_elf_f_base",
  cappedScalp: true,
  faceMaterial: "Face",
  rights: "CC0 (VRoid Studio sample HairSample_Female.vrm)",
};

// --- schema -----------------------------------------------------------------
test("config: wholeBodyOutfit carries the Option 1 contract", () => {
  const { kinds, faceUvLayout, scalpClearance } = loadConfig();
  const k = kinds.wholeBodyOutfit;
  for (const flag of [
    "modular",
    "wholeBody",
    "cappedScalp",
    "requireFaceMaterial",
    "standardFaceUvLayout",
    "requireRestPose",
  ]) {
    assert.equal(k[flag], true, flag);
  }
  assert.equal(k.faceMaterialName, "Face");
  assert.deepEqual(k.requiredStates, []);
  assert.deepEqual(k.rigReference, ["rig-reference/meshy-humanoid.bones.json"]);
  assert.equal(k.masterRig, "rig-reference/meshy-humanoid.bones.json");
  assert.deepEqual(k.heightRange, [1.1, 1.6]);
  assert.equal(k.maxTriangles, 15000);
  assert.equal(k.maxBytes, 3145728);
  assert.equal(k.maxExtraBones, 12);
  assert.equal(k.maxTextureSize, 1024);
  assert.deepEqual(k.requiredSlotFields, [
    "slot",
    "hideBodyRegions",
    "baseSkeleton",
    "cappedScalp",
    "faceMaterial",
    "rights",
  ]);
  assert.equal(faceUvLayout.anchorJoint, "Head");
  for (const box of ["leftEye", "rightEye", "browBand"]) {
    const [u0, v0, u1, v1] = faceUvLayout[box];
    assert.ok(
      0 <= u0 && u0 < u1 && u1 <= 1 && 0 <= v0 && v0 < v1 && v1 <= 1,
      box,
    );
  }
  assert.ok(
    faceUvLayout.leftEye[0] >= 0.5 && faceUvLayout.rightEye[2] <= 0.5,
    "left eye is the +X (image-right) half",
  );
  assert.ok(
    scalpClearance.minM >= 0.003 &&
      scalpClearance.targetM >= scalpClearance.minM,
  );
  assert.ok(scalpClearance.minCoverage > 0 && scalpClearance.minCoverage <= 1);
});

test("validate: the crown and Face checks read a skinned mesh in bind space (node transform ignored, per glTF)", async () => {
  const r = await wholeBody(await writeOutfit({ meshNodeOffset: [0, 5, 0] }));
  const owned = rules(r).filter((id) =>
    ["scalp-clearance", "face-uv"].includes(id),
  );
  assert.deepEqual(owned, []);
});

test("validate: a broken scalpClearance or faceUvLayout config fails closed", async () => {
  const dir = mkdtempSync(path.join(TMP, "cfg-"));
  const raw = JSON.parse(
    readFileSync(path.join(HERE, "..", "forge.config.json"), "utf8"),
  );
  delete raw.scalpClearance.minCoverage;
  raw.faceUvLayout.frameXM = [0, 0];
  writeFileSync(path.join(dir, "forge.config.json"), JSON.stringify(raw));
  cpSync(
    path.join(HERE, "..", "rig-reference"),
    path.join(dir, "rig-reference"),
    { recursive: true },
  );
  const r = await wholeBody(await writeOutfit(), { configDir: dir });
  assert.match(
    r.failures.join(),
    /scalpClearance config needs minM > 0 and minCoverage/,
  );
  assert.match(
    r.failures.join(),
    /faceUvLayout frame must have a positive width and height/,
  );
});

test("slot: wholeBodyOutfit accepts cappedScalp, faceMaterial and all six lowercase regions incl. head", () => {
  assert.deepEqual(checkSlotMeta("wholeBodyOutfit", SLOT), []);
});

test("slot: wholeBodyOutfit rejects a non-boolean cappedScalp, an empty faceMaterial and missing fields", () => {
  assert.match(
    checkSlotMeta("wholeBodyOutfit", { ...SLOT, cappedScalp: "yes" }).join(),
    /cappedScalp' must be a boolean/,
  );
  assert.match(
    checkSlotMeta("wholeBodyOutfit", { ...SLOT, faceMaterial: " " }).join(),
    /faceMaterial' must be a non-empty string/,
  );
  const { cappedScalp, faceMaterial, ...bare } = SLOT;
  const missing = checkSlotMeta("wholeBodyOutfit", bare).join();
  assert.match(missing, /cappedScalp/);
  assert.match(missing, /faceMaterial/);
  assert.match(
    checkSlotMeta("wholeBodyOutfit", {
      ...SLOT,
      hideBodyRegions: ["Head", "torso"],
    }).join(),
    /hideBodyRegions/,
  );
});

test("slot: wholeBodyOutfit pins cappedScalp true, faceMaterial to the config name and all six regions", () => {
  const bad = (extra) =>
    checkSlotMeta("wholeBodyOutfit", { ...SLOT, ...extra }).join();
  assert.match(bad({ cappedScalp: false }), /cappedScalp' must be true/);
  assert.match(bad({ faceMaterial: "Skin" }), /faceMaterial' must be 'Face'/);
  assert.match(
    bad({ hideBodyRegions: ["head", "torso"] }),
    /must be all of head, torso/,
  );
});

test("slot: outfitPart keeps its contract: no head region, no whole-body fields", () => {
  const part = {
    slot: "outfit",
    hideBodyRegions: ["torso"],
    baseSkeleton: "b",
    rights: "r",
  };
  assert.match(
    checkSlotMeta("outfitPart", {
      ...part,
      hideBodyRegions: ["head", "torso"],
    }).join(),
    /only a whole-body kind may hide the head/,
  );
  assert.match(
    checkSlotMeta("outfitPart", {
      ...part,
      cappedScalp: true,
      faceMaterial: "Face",
    }).join(),
    /cappedScalp, faceMaterial only apply to whole-body kinds/,
  );
});

test("slot: outfitPart / hairPart do not require the whole-body fields", () => {
  assert.deepEqual(
    checkSlotMeta("outfitPart", {
      slot: "outfit",
      hideBodyRegions: ["torso"],
      baseSkeleton: "b",
      rights: "r",
    }),
    [],
  );
  assert.deepEqual(
    checkSlotMeta("hairPart", {
      slot: "hair",
      attachBone: "Head",
      rights: "r",
    }),
    [],
  );
});

// --- validator ----------------------------------------------------------------
test("validate: a clean whole-body outfit passes (Face material, standard UVs, crown 10 mm inside the wig)", async () => {
  const r = await wholeBody(await writeOutfit());
  assert.deepEqual(r.failures, []);
});

test("validate: no Face material fails; a Face-only body fails; an untextured Face fails", async () => {
  assert.ok(
    rules(await wholeBody(await writeOutfit({ prims: [BODY] }))).includes(
      "face-material",
    ),
  );
  const only = await wholeBody(
    await writeSkinned(tmpGlb("faceonly"), {
      prims: [
        {
          ...BODY,
          material: "Face",
          uvs: [...EYE_UVS, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5].slice(0, 12),
        },
      ],
    }),
  );
  assert.match(only.failures.join(), /only material/);
  const bare = await wholeBody(
    await writeOutfit({ prims: [BODY, face(EYE_UVS, { texture: false })] }),
  );
  assert.match(bare.failures.join(), /no base colour texture/);
});

test("validate: Face UVs outside [0,1] or missing an eye box fail the standard layout", async () => {
  const outside = await wholeBody(
    await writeOutfit({
      prims: [BODY, face([...EYE_UVS.slice(0, 10), 1.2, -0.1])],
    }),
  );
  assert.match(
    outside.failures.join(),
    /face-uv: 1\/6 'Face' UVs outside \[0,1\]/,
  );
  const noLeft = await wholeBody(
    await writeOutfit({
      prims: [
        BODY,
        face([0.3, 0.5, 0.4, 0.55, 0.35, 0.6, 0.3, 0.5, 0.4, 0.55, 0.35, 0.6]),
      ],
    }),
  );
  assert.match(noLeft.failures.join(), /leftEye box/);
  assert.doesNotMatch(noLeft.failures.join(), /rightEye box/);
});

test("validate: a vertically flipped or left/right mirrored Face layout fails the projection check", async () => {
  const flipped = EYE_UVS.map((c, i) => (i % 2 ? 1 - c : c));
  const mirrored = EYE_UVS.map((c, i) => (i % 2 ? c : 1 - c));
  for (const uvs of [flipped, mirrored]) {
    const r = await wholeBody(await writeOutfit({ prims: [BODY, face(uvs)] }));
    assert.match(r.failures.join(), /UVs off the standard front projection/);
  }
});

test("validate: a non-opaque Face fails", async () => {
  const file = await writeOutfit();
  const doc = await new NodeIO().read(file);
  doc
    .getRoot()
    .listMaterials()
    .find((m) => m.getName() === "Face")
    .setAlphaMode("BLEND");
  await new NodeIO().write(file, doc);
  assert.match(
    (await wholeBody(file)).failures.join(),
    /'Face' must be OPAQUE/,
  );
});

test("validate: a scalp through the wig, or within 3 mm of it, fails; a missing hair reference fails", async () => {
  const through = await wholeBody(await writeOutfit(), {
    hairGlbs: [await writeHair(CROWN_R - 0.002)],
  });
  assert.match(
    through.failures.join(),
    /scalp-clearance: hair_\d+\.glb: \d+\/\d+ crown vertices within 3\.0 mm/,
  );
  const tight = await wholeBody(await writeOutfit(), {
    hairGlbs: [await writeHair(CROWN_R + 0.002)],
  });
  assert.ok(rules(tight).includes("scalp-clearance"));
  const loose = await wholeBody(await writeOutfit(), {
    hairGlbs: [HAIR_OK, await writeHair(CROWN_R + 0.0045)],
  });
  assert.deepEqual(loose.failures, []);
  const none = await wholeBody(await writeOutfit(), { hairGlbs: [] });
  assert.match(none.failures.join(), /needs fitted hair references/);
});

test("validate: a wig that misses the crown (wrong space or offset) fails instead of passing silently", async () => {
  const far = await writeHair(-0.5); // the roof sits below the skull centre: every upward crown ray misses it
  const r = await wholeBody(await writeOutfit(), { hairGlbs: [far] });
  assert.match(r.failures.join(), /covers 0\/\d+ crown rays/);
  const gone = await wholeBody(await writeOutfit(), {
    hairGlbs: [path.join(TMP, "absent.glb")],
  });
  assert.match(gone.failures.join(), /absent\.glb not found/);
});

test("validate: core rest pose holds to 1.0 mm", async () => {
  assert.deepEqual(
    (await wholeBody(await writeOutfit({ nudge: { LeftArm: [0.0005, 0, 0] } })))
      .failures,
    [],
  );
  assert.ok(
    rules(
      await wholeBody(
        await writeOutfit({ nudge: { LeftArm: [0.0015, 0, 0] } }),
      ),
    ).includes("rest-pose"),
  );
});

test("validate: <= 12 extra sec_* bones, <= 15k triangles, <= 3 MiB", async () => {
  const hem = (n) =>
    Array.from({ length: n }, (_, i) => ({
      name: `sec_hem_${i < 10 ? "c" : "l"}${i % 10}_1`,
      parent: "Hips",
    }));
  assert.deepEqual(
    (await wholeBody(await writeOutfit({ extras: hem(12) }))).failures,
    [],
  );
  assert.match(
    (await wholeBody(await writeOutfit({ extras: hem(13) }))).failures.join(),
    /13 extra bones > 12 cap/,
  );
  const many = {
    material: "Outfit_CLOTH",
    positions: Array.from({ length: 15001 * 9 }, (_, i) =>
      i % 3 === 1 ? 0.5 : (i % 7) * 0.01,
    ),
  };
  assert.match(
    (
      await wholeBody(await writeOutfit({ prims: [BODY, face(), many] }))
    ).failures.join(),
    /triangles: \d+ > 15000 budget/,
  );
  const fat = {
    material: "Outfit_CLOTH",
    positions: Array.from({ length: 330000 }, (_, i) =>
      i % 3 === 1 ? 0.5 : 0,
    ),
  };
  assert.match(
    (
      await wholeBody(await writeOutfit({ prims: [BODY, face(), fat] }))
    ).failures.join(),
    /bytes: \d+ > 3145728 budget/,
  );
});

test("manifest: every hairPart entry is a wig the capped scalp must clear", async () => {
  const outfitPath = await writeOutfit();
  const entries = {
    "outfit:elf_f_test": {
      kind: "wholeBodyOutfit",
      scene: outfitPath,
      ...SLOT,
      baseSkeleton: BASE,
    },
  };
  const run = async (extra) => {
    const manifest = path.join(TMP, `manifest_${counter++}.json`);
    writeFileSync(
      manifest,
      JSON.stringify({ entries: { ...entries, ...extra } }),
    );
    return validateManifest(manifest);
  };
  assert.match(
    (await run({})).failures.join(),
    /scalp-clearance: capped scalp needs fitted hair references/,
  );
  const tight = await run({
    "hair:tight": { kind: "hairPart", scene: await writeHair(CROWN_R + 0.001) },
  });
  assert.match(tight.failures.join(), /outfit:elf_f_test: scalp-clearance/);
  const ok = await run({ "hair:ok": { kind: "hairPart", scene: HAIR_OK } });
  assert.doesNotMatch(ok.failures.join(), /outfit:elf_f_test: scalp-clearance/);
  const unpulled = await run({
    "hair:ok": { kind: "hairPart", scene: HAIR_OK },
    "hair:unpulled": {
      kind: "hairPart",
      scene: path.join(TMP, "unpulled.glb"),
    },
  });
  assert.match(
    unpulled.failures.join(),
    /outfit:elf_f_test: scalp-clearance: hair reference .*unpulled\.glb not found/,
  );
});

// --- M1/M2 regression guards (Audy H4, 2026-12-10) ------------------------------------
const PILOT_PY = readFileSync(
  path.join(HERE, "..", "scripts", "build_whole_body_pilot.py"),
  "utf8",
);

test("M1 regression: front_render reads baseColorFactor from doc['materials'], not Principled BSDF", () => {
  // Audy H4 rule: Blender glTF importer leaves BSDF base color white when both texture and factor exist
  assert.match(
    PILOT_PY,
    /mat_factors\.get\(m\.name\)/,
    "front_render must look up baseColorFactor by material name from doc",
  );
  assert.match(
    PILOT_PY,
    /doc\.get\(["']materials["']/,
    "build_body must extract mat_factors from doc['materials']",
  );
  assert.match(
    PILOT_PY,
    /pbrMetallicRoughness.*baseColorFactor/s,
    "must read pbrMetallicRoughness.baseColorFactor",
  );
});

test("M2 regression: dither_intensity = 0.0 and zero-clamp < 0.02 on iris mask", () => {
  assert.match(
    PILOT_PY,
    /dither_intensity\s*=\s*0\.0/,
    "front_render must set dither_intensity = 0.0 to eliminate 1/255 noise",
  );
  assert.match(
    PILOT_PY,
    /mask\[mask\s*<\s*0\.02\]\s*=\s*0\.0/,
    "bake_face must zero-clamp mask < 0.02",
  );
});

// --- F-403 Wave 2: --only / merge-write / mouthless pixel gate / hero recipe --------------------------------
const py = (code) => {
  const r = spawnSync(
    "python3",
    [
      "-c",
      `import sys, json; sys.path.insert(0, ${JSON.stringify(path.join(HERE, "..", "scripts"))})\n${code}`,
    ],
    {
      encoding: "utf8",
    },
  );
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout);
};

test("pilot: never builds a wave 2 hero, so a pilot re-bake cannot clobber a hero GLB", () => {
  const { pilot, heroes } = py(
    "import build_whole_body_pilot as p, build_whole_body_wave2 as w\n" +
      "print(json.dumps({'pilot': sorted(p.OUTFITS), 'heroes': sorted(w.HEROES)}))",
  );
  assert.deepEqual(pilot, ["elf_f_hearthbloom_scout"]);
  assert.deepEqual(heroes, [
    "elf_f_glaze_singer",
    "elf_f_silvercrest_vanguard",
  ]);
  assert.match(
    PILOT_PY,
    /ap\.add_argument\("--only", nargs="\+", choices=sorted\(OUTFITS\)/,
  );
});

test("merge_slots: a rebuild replaces only its own keys; every entry passes checkSlotMeta", () => {
  const slots = path.join(TMP, "slots.json");
  writeFileSync(
    slots,
    JSON.stringify({
      "outfit:elf_f_glaze_singer": { keep: 1 },
      "outfit:elf_f_hearthbloom_scout": { old: 1 },
    }),
  );
  const doc = py(
    "import build_whole_body_pilot as p, build_whole_body_wave2 as w\n" +
      `d = p.merge_slots(${JSON.stringify(slots)}, {'outfit:elf_f_hearthbloom_scout': p.outfit_slot('elf_f_hearthbloom_scout', p.RIGHTS)})\n` +
      "d['hero'] = p.outfit_slot('elf_f_silvercrest_vanguard', w.HERO_RIGHTS)\nprint(json.dumps(d))",
  );
  assert.deepEqual(doc["outfit:elf_f_glaze_singer"], { keep: 1 });
  for (const key of ["outfit:elf_f_hearthbloom_scout", "hero"]) {
    const { scene, kind, ...meta } = doc[key];
    assert.equal(kind, "wholeBodyOutfit");
    assert.deepEqual(checkSlotMeta(kind, meta), []);
  }
  assert.match(doc.hero.rights, /Meshy/);
  assert.doesNotMatch(doc.hero.rights, /^CC0/);
  assert.equal(
    doc.hero.scene,
    "res://studio-cache/elf_f_silvercrest_vanguard.glb",
  );
});

test("mouth_defects: a dark lip line or white gloss in the canonical mouth patch fails; clean skin passes", () => {
  const { clean, line, gloss, outside } = py(
    "import build_whole_body_pilot as p\n" +
      "skin = [0.96, 0.84, 0.78, 1]\n" +
      "img = lambda f: [[f(r, c) for c in range(100)] for r in range(100)]\n" +
      "print(json.dumps({'clean': len(p.mouth_defects(img(lambda r, c: skin))),\n" +
      " 'line': len(p.mouth_defects(img(lambda r, c: [0.55, 0.32, 0.3, 1] if r == 75 and 45 <= c < 55 else skin))),\n" +
      " 'gloss': len(p.mouth_defects(img(lambda r, c: [1, 1, 1, 1] if r == 80 and 48 <= c < 52 else skin))),\n" +
      " 'outside': len(p.mouth_defects(img(lambda r, c: [0, 0, 0, 1] if r < 60 else skin)))}))",
  );
  assert.equal(clean, 0);
  assert.equal(line, 10);
  assert.equal(gloss, 4);
  assert.equal(
    outside,
    0,
    "texels outside u 0.38..0.62, v 0.68..0.85 are not the mouth patch",
  );
});

test("pilot: FaceMouth is never baked and is dropped after the bake; the wave 2 builder re-asserts the mouth patch", () => {
  assert.match(PILOT_PY, /DROPPED_AFTER_BAKE = \([^)]*"FaceMouth"\)/);
  assert.match(PILOT_PY, /NOT_BAKED = \("FaceBrow", "FaceMouth"\)/);
  assert.match(PILOT_PY, /MOUTH_UV = \(\(0\.38, 0\.62\), \(0\.68, 0\.85\)\)/);
  const wave2 = readFileSync(
    path.join(HERE, "..", "scripts", "build_whole_body_wave2.py"),
    "utf8",
  );
  assert.match(wave2, /mouth_defects\(pixels\(image_of\(face\)\)\[::-1\]\)/);
});

test("hero_recipe: the two heroes reuse the formula B outfit entries, minus capelet and aliases, from the given sources", () => {
  const r = py(
    "import build_whole_body_wave2 as w, build_whole_body_pilot as p\n" +
      "rec = p.read_json(w.os.path.join(w.FORGE, 'recipes', 'formula_b_linde.json'))\n" +
      "print(json.dumps(w.hero_recipe(rec, {n: '/src/' + n for n in w.HEROES}, {n: 1000 for n in w.HEROES})))",
  );
  assert.deepEqual(Object.keys(r.outfits).sort(), [
    "elf_f_glaze_singer",
    "elf_f_silvercrest_vanguard",
  ]);
  assert.deepEqual(r.hair, {});
  for (const [name, o] of Object.entries(r.outfits)) {
    assert.equal(o.source, `/src/${name}`);
    assert.equal(o.collapseTris, 1000);
    assert.equal(o.capelet, undefined);
    assert.equal(o.aliases, undefined);
  }
  assert.equal(r.outfits.elf_f_glaze_singer.hemChains, true);
  assert.equal(r.outfits.elf_f_silvercrest_vanguard.rigid.length, 4);
});

test("ring_params + ring_cuts: two neck rings of different counts resample to equal counts that pair in order", () => {
  const r = py(
    "import math, build_whole_body_wave2 as w\n" +
      "ring = lambda n, r, ph, cw: [(r * math.cos(s * (2 * math.pi * i / n + ph)), r * math.sin(s * (2 * math.pi * i / n + ph))) for i in range(n) for s in [-1 if cw else 1]]\n" +
      "a, b = ring(6, 0.03, 0.3, False), ring(9, 0.025, 1.1, True)\n" +
      "(oa, fa), (ob, fb) = w.ring_params(a), w.ring_params(b)\n" +
      "ca, cb = w.ring_cuts(fa, fb), w.ring_cuts(fb, fa)\n" +
      "na, nb = len(fa) + sum(map(len, ca)), len(fb) + sum(map(len, cb))\n" +
      "merged = lambda f, c: [x for i, s in enumerate(f) for x in [s] + [s + t * ((f + [1.0])[i + 1] - s) for t in c[i]]]\n" +
      "ma, mb = merged(fa, ca), merged(fb, cb)\n" +
      "area = lambda p, o: sum(p[o[i - 1]][0] * p[o[i]][1] - p[o[i]][0] * p[o[i - 1]][1] for i in range(len(o)))\n" +
      "print(json.dumps({'na': na, 'nb': nb, 'gap': max(abs(x - y) for x, y in zip(ma, mb)), 'starts': [min(p[1] for p in a) == a[oa[0]][1], min(p[1] for p in b) == b[ob[0]][1]],\n" +
      " 'ccw': [area(a, oa) > 0, area(b, ob) > 0], 'fr0': [fa[0], fb[0]], 'cuts_in_unit': all(0 < t < 1 for c in ca + cb for t in c),\n" +
      " 'same': w.ring_cuts([0, 0.5], [0, 0.5]), 'near': w.ring_cuts([0, 0.5], [0, 0.50001, 0.75])}))",
  );
  assert.equal(
    r.na,
    12,
    "6 + 9 vertices, minus the 3 fractions (0, 1/3, 2/3) the two regular rings share",
  );
  assert.equal(
    r.nb,
    12,
    "every vertex of one ring gets a partner on the other",
  );
  assert.ok(r.gap < 1e-9, `paired fractions differ by ${r.gap}`);
  assert.deepEqual(
    r.starts,
    [true, true],
    "both rings start at their front-most (lowest y) vertex",
  );
  assert.deepEqual(r.ccw, [true, true], "a clockwise ring is reversed");
  assert.deepEqual(r.fr0, [0, 0]);
  assert.ok(r.cuts_in_unit);
  assert.deepEqual(r.same, [[], []], "coincident fractions add no cuts");
  assert.deepEqual(
    r.near,
    [[], [0.5]],
    "a fraction within eps of a vertex is that vertex",
  );
});

test("wave 2 neck: a topological bridge (no overlap seat), stump and smear UVs refilled; pilot smooths mouth normals and pads the Face albedo", () => {
  const wave2 = readFileSync(
    path.join(HERE, "..", "scripts", "build_whole_body_wave2.py"),
    "utf8",
  );
  assert.match(wave2, /ring_cuts\(fr, other\)/);
  assert.match(
    wave2,
    /bm\.faces\.new\(\(outer\[i\], outer\[\(i \+ 1\) % n\], head\[\(i \+ 1\) % n\], head\[i\]\)\)/,
  );
  assert.doesNotMatch(wave2, /def seat_neck|NECK_OUTSET/);
  assert.match(wave2, /assert not seam\["smear_unreached"\]/);
  assert.doesNotMatch(
    wave2,
    /donor_uv/,
    "F-406: the bridge carries its head ring texels, no donor projection fallback blotches",
  );
  assert.match(
    wave2,
    /lp\[uv\]\.uv = geometry\.barycentric_transform\(p, \*co, \*tuv\)\.xy/,
    "F-406: smeared collar faces re-project onto one clean triangle, never a flat texel",
  );
  assert.match(
    wave2,
    /try:\n\s+report\["sheet"\] = render_sheet\([^\n]+\n\s+finally:\n\s+os\.remove\(hair_link\)/,
    "F-406: the staged wig link is removed even when the sheet fails",
  );
  assert.match(PILOT_PY, /mouth\["smoothed_loops"\] = smooth_mouth_normals\(/);
  assert.match(
    PILOT_PY,
    /pad_outside\(albedo, face_coverage\(body, polys, fr\) & solid, np\)/,
  );
});

// F-406 Wave 2b: the git-tracked brow overlays Godot loads must read as two different shapes at sheet scale.
const FACE_DIR = path.join(
  HERE,
  "..",
  "..",
  "..",
  "game-client",
  "assets",
  "characters",
  "face",
);
const readAlpha = (file) => {
  const buf = readFileSync(file);
  const chunks = [];
  let width = 0,
    height = 0;
  for (let p = 8; p < buf.length;) {
    const len = buf.readUInt32BE(p),
      type = buf.toString("latin1", p + 4, p + 8),
      data = buf.subarray(p + 8, p + 8 + len);
    if (type === "IHDR") {
      [width, height] = [data.readUInt32BE(0), data.readUInt32BE(4)];
      assert.deepEqual(
        [data[8], data[9], data[12]],
        [8, 6, 0],
        `${file}: expected 8-bit RGBA, not interlaced`,
      );
    } else if (type === "IDAT") chunks.push(data);
    p += 12 + len;
  }
  const raw = inflateSync(Buffer.concat(chunks)),
    stride = width * 4;
  const out = Buffer.alloc(height * stride);
  for (let y = 0; y < height; y++) {
    const ft = raw[y * (stride + 1)];
    assert.ok(ft <= 4, `${file}: unknown PNG filter ${ft} on row ${y}`);
    for (let x = 0; x < stride; x++) {
      const a = x >= 4 ? out[y * stride + x - 4] : 0,
        b = y ? out[(y - 1) * stride + x] : 0;
      const c = x >= 4 && y ? out[(y - 1) * stride + x - 4] : 0,
        pa = Math.abs(b - c),
        pb = Math.abs(a - c),
        pc = Math.abs(a + b - 2 * c);
      const pred = [
        0,
        a,
        b,
        (a + b) >> 1,
        pa <= pb && pa <= pc ? a : pb <= pc ? b : c,
      ][ft];
      out[y * stride + x] = (raw[y * (stride + 1) + 1 + x] + pred) & 0xff;
    }
  }
  return { width, height, alpha: (x, y) => out[y * stride + x * 4 + 3] };
};
const browStats = (name) => {
  const { width, height, alpha } = readAlpha(path.join(FACE_DIR, name));
  const on = new Set();
  let top = height;
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++)
      if (alpha(x, y) > 127) {
        on.add(y * width + x);
        top = Math.min(top, y);
      }
  return { on, top };
};

test("brows: EB01 soft arch and EB03 confident are boosted, distinct silhouettes in the git-tracked Godot overlays", () => {
  const soft = browStats("eyebrow_01_soft_arch.png");
  const bold = browStats("eyebrow_03_confident.png");
  for (const [name, b] of [
    ["EB01", soft],
    ["EB03", bold],
  ])
    assert.ok(
      b.on.size >= 5000,
      `${name} has ${b.on.size} opaque px: too faint to read at sheet scale (the donor brow had 1719)`,
    );
  const both = [...soft.on].filter((i) => bold.on.has(i)).length;
  const iou = both / (soft.on.size + bold.on.size - both);
  assert.ok(
    iou < 0.5,
    `EB01/EB03 opaque overlap IoU ${iou.toFixed(3)}: the two styles read as one shape`,
  );
  assert.ok(
    soft.top - bold.top >= 8,
    `EB03 peaks ${soft.top - bold.top} px above EB01: its angled arch must stand >= 8 px taller`,
  );
});

test("brows: EB01 is a smooth round arch and EB03 two straight legs meeting at a sharp peak", () => {
  const r = py(
    "import build_whole_body_pilot as p\n" +
      "ys = {n: [p.brow_centre_y(t / 100, *s[:5]) for t in range(101)] for n, s in p.BROW_STYLES.items()}\n" +
      "turn = lambda y: max(abs(y[i - 1] - 2 * y[i] + y[i + 1]) for i in range(1, 100))\n" +
      "print(json.dumps({n: {'peak': max(y), 'at': y.index(max(y)) / 100, 'ends': [y[0], y[-1]], 'turn': turn(y)} for n, y in ys.items()}))",
  );
  const soft = r["eyebrow_01_soft_arch.png"],
    bold = r["eyebrow_03_confident.png"];
  assert.ok(
    bold.peak - soft.peak >= 1.5,
    `EB03 peak ${bold.peak} vs EB01 ${soft.peak} stroke widths`,
  );
  assert.ok(
    bold.ends[0] < soft.ends[0],
    "EB03's inner end drops below EB01's (a determined, lowered head)",
  );
  assert.ok(
    bold.turn > 5 * soft.turn,
    `EB03 corner ${bold.turn} must turn far sharper than EB01's ${soft.turn}`,
  );
  assert.deepEqual(r["eyebrow_02_straight.png"].ends, [0, -0.3]);
});

test("mouth: MOUTH_TOL is 0.05, so a pale philtrum wedge 0.06 off the skin fails and 0.04 passes", () => {
  const r = py(
    "import build_whole_body_pilot as p\n" +
      "skin = [0.96, 0.84, 0.78, 1]\n" +
      "img = lambda d: [[[min(1, c + d) for c in skin[:3]] + [1] if 70 <= r < 74 and 48 <= c < 52 else skin for c in range(100)] for r in range(100)]\n" +
      "print(json.dumps({'tol': p.MOUTH_TOL, 'wedge': len(p.mouth_defects(img(0.06))), 'faint': len(p.mouth_defects(img(0.04)))}))",
  );
  assert.equal(r.tol, 0.05);
  assert.equal(r.wedge, 16);
  assert.equal(r.faint, 0);
  assert.match(PILOT_PY, /def inpaint_mouth\(albedo, np, tol=MOUTH_TOL \/ 2/);
  assert.match(
    PILOT_PY,
    /known = ~patch & \(np\.abs\(win - skin\)\.max\(-1\) <= tol\)/,
    "the membrane is seeded only from clean skin",
  );
});
