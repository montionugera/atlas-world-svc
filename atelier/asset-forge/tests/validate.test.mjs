import { test } from "node:test";
import assert from "node:assert/strict";
import {
  mkdtempSync,
  readFileSync,
  writeFileSync,
  rmSync,
  existsSync,
} from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { mkdirSync } from "node:fs";
import { Document, getBounds } from "@gltf-transform/core";
import {
  validateGlb,
  validateManifest,
  textureBudgetStatus,
} from "../validate.mjs";
import { loadGlb, jointNames, skinnedBounds } from "../lib/gltf.mjs";

const fx = (n) => new URL(`../fixtures/${n}`, import.meta.url).pathname;
const kind = "character";

// Kind config mirroring forge.config.json's "character" entry (kept in sync
// by hand -- these multi-rig tests build their own isolated configDir so
// they never depend on whether rig-reference/kaykit-adventurer.bones.json
// has landed yet in the real config).
const CHARACTER_KIND_CONFIG = {
  heightRange: [1.6, 2.0],
  maxTriangles: 10000,
  maxTextureSize: 1024,
  requiredStates: ["idle", "walk", "run", "attack", "death"],
};
const DEFAULT_CLIP_MAP = {
  idle: "idle",
  walk: "walk",
  run: "sprint",
  attack: "attack-melee-right",
  death: "die",
};

/**
 * Builds an isolated configDir with forge.config.json (character kind +
 * defaultClipMap mirrored from the real config) whose rigReference is the
 * given list of *relative* paths -- callers write whichever of those files
 * they want to exist under `<dir>/rig-reference/`.
 */
function makeMultiRigConfigDir(rigReference) {
  const dir = mkdtempSync(path.join(tmpdir(), "asset-forge-multirig-"));
  mkdirSync(path.join(dir, "rig-reference"), { recursive: true });
  writeFileSync(
    path.join(dir, "forge.config.json"),
    JSON.stringify({
      kinds: { character: CHARACTER_KIND_CONFIG },
      defaultClipMap: DEFAULT_CLIP_MAP,
      rigReference,
    }),
  );
  return dir;
}

const PNG_1X1 = Buffer.from(
  "89504e470d0a1a0a0000000d4948445200000001000000010806000000" +
    "1f15c4890000000a4944415478da63000100000500010d0a2db400000000" +
    "49454e44ae426082",
  "hex",
);

// Rewrites a .glb so its images reference an external URI instead of an
// embedded bufferView (the layout the real seed glbs use for
// Textures/colormap.png). glTF-Transform can't author this shape (its writer
// requires image bytes), so patch the GLB's JSON chunk directly:
// 12-byte header | JSON chunk (len, 'JSON', data) | BIN chunk (unchanged).
function writeExternalTextureGlb(srcPath, destPath, uri) {
  const glb = readFileSync(srcPath);
  const jsonLength = glb.readUInt32LE(12); // chunk 0 data length (padded)
  const json = JSON.parse(glb.subarray(20, 20 + jsonLength).toString("utf8"));
  for (const image of json.images ?? []) {
    delete image.bufferView;
    image.uri = uri;
  }
  let jsonText = JSON.stringify(json);
  while (Buffer.byteLength(jsonText) % 4 !== 0) jsonText += " ";
  const jsonBuf = Buffer.from(jsonText, "utf8");
  const remainingChunks = glb.subarray(20 + jsonLength);

  const header = Buffer.alloc(12);
  header.write("glTF", 0, "ascii");
  header.writeUInt32LE(2, 4);
  header.writeUInt32LE(12 + 8 + jsonBuf.length + remainingChunks.length, 8);
  const jsonChunkHeader = Buffer.alloc(8);
  jsonChunkHeader.writeUInt32LE(jsonBuf.length, 0);
  jsonChunkHeader.writeUInt32LE(0x4e4f534a, 4); // 'JSON'

  writeFileSync(
    destPath,
    Buffer.concat([header, jsonChunkHeader, jsonBuf, remainingChunks]),
  );
}

test("good passes", async () => {
  const r = await validateGlb(fx("good.glb"), { kind });
  assert.deepEqual(r.failures, []);
});

test("too short fails on height (bespoke) / warns (seed)", async () => {
  assert.match(
    (await validateGlb(fx("too_short.glb"), { kind })).failures.join(),
    /height/,
  );
  const seed = await validateGlb(fx("too_short.glb"), { kind, tier: "seed" });
  assert.deepEqual(seed.failures, []);
  assert.match(seed.warnings.join(), /height/);
});

test("missing clip fails naming the state", async () => {
  assert.match(
    (await validateGlb(fx("missing_clip.glb"), { kind })).failures.join(),
    /death.*die/,
  );
});

test("renamed bone fails skeleton", async () => {
  assert.match(
    (await validateGlb(fx("renamed_bone.glb"), { kind })).failures.join(),
    /skeleton/,
  );
});

test("multi-rig: skeleton passes when it matches the SECOND reference in the list", async () => {
  // The "other" rig's joint set is the renamed_bone fixture's own joints --
  // i.e. a rig reference that doesn't exist in the real repo yet (it's what
  // rig-reference/kaykit-adventurer.bones.json would look like for this
  // fixture), built here so the test never depends on that file landing.
  const otherJoints = jointNames(await loadGlb(fx("renamed_bone.glb")));
  const dir = makeMultiRigConfigDir([
    "rig-reference/kenney-mini.bones.json",
    "rig-reference/other.bones.json",
  ]);
  try {
    writeFileSync(
      path.join(dir, "rig-reference/kenney-mini.bones.json"),
      JSON.stringify({
        joints: [
          "arm-left",
          "arm-right",
          "head",
          "leg-left",
          "leg-right",
          "root",
          "torso",
        ],
      }),
    );
    writeFileSync(
      path.join(dir, "rig-reference/other.bones.json"),
      JSON.stringify({ joints: otherJoints }),
    );
    const r = await validateGlb(fx("renamed_bone.glb"), {
      kind,
      configDir: dir,
    });
    assert.ok(
      !r.failures.some((f) => f.startsWith("skeleton:")),
      `unexpected skeleton failure: ${r.failures.join(" | ")}`,
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("multi-rig: a listed reference missing on disk warns and is skipped, not a hard failure", async () => {
  const dir = makeMultiRigConfigDir([
    "rig-reference/kenney-mini.bones.json",
    "rig-reference/kaykit-adventurer.bones.json", // deliberately never written
  ]);
  try {
    writeFileSync(
      path.join(dir, "rig-reference/kenney-mini.bones.json"),
      JSON.stringify({
        joints: [
          "arm-left",
          "arm-right",
          "head",
          "leg-left",
          "leg-right",
          "root",
          "torso",
        ],
      }),
    );
    const r = await validateGlb(fx("good.glb"), { kind, configDir: dir });
    assert.ok(
      !r.failures.some((f) => f.startsWith("skeleton:")),
      `unexpected skeleton failure: ${r.failures.join(" | ")}`,
    );
    assert.match(
      r.warnings.join(),
      /skeleton: reference .*kaykit-adventurer\.bones\.json missing/,
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("multi-rig: backward compat -- a plain string rigReference still works", async () => {
  const dir = makeMultiRigConfigDir("rig-reference/kenney-mini.bones.json");
  try {
    writeFileSync(
      path.join(dir, "rig-reference/kenney-mini.bones.json"),
      JSON.stringify({
        joints: [
          "arm-left",
          "arm-right",
          "head",
          "leg-left",
          "leg-right",
          "root",
          "torso",
        ],
      }),
    );
    const r = await validateGlb(fx("good.glb"), { kind, configDir: dir });
    assert.deepEqual(r.failures, []);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// Real-world repro: a KayKit knight whose bone-parented sword/shield meshes
// (unskinned attachments) drag the whole-scene bbox center off-axis
// (center=(0.074, 0.350) before the fix). Lives in the session scratchpad,
// not the repo, so skip when absent rather than fail.
const KNIGHT_REPRO =
  "/private/tmp/claude-502/-Users-pasitnusso-workspace-repos-atlas-world-svc/" +
  "0e27871a-d050-4d1a-bc0e-e53ce910f923/scratchpad/player_knight.glb";

test(
  "pivot: skinned-only bounds ignore bone-parented attachments (knight repro)",
  {
    skip: !existsSync(KNIGHT_REPRO) && "repro glb not present on this machine",
  },
  async () => {
    const r = await validateGlb(KNIGHT_REPRO, {
      kind,
      anims: {
        idle: "Idle",
        walk: "Walking_A",
        run: "Running_A",
        attack: "1H_Melee_Attack_Slice_Diagonal",
        death: "Death_A",
      },
    });
    assert.ok(
      !r.failures.some((f) => f.startsWith("pivot:")),
      `unexpected pivot failure: ${r.failures.join(" | ")}`,
    );
  },
);

test("skinnedBounds: falls back to full scene bounds when nothing is skinned (plain prop)", () => {
  const doc = new Document();
  const buffer = doc.createBuffer();
  const position = doc
    .createAccessor()
    .setType("VEC3")
    .setArray(new Float32Array([0, 0, 0, 1, 2, 3, -1, 0.5, 2]))
    .setBuffer(buffer);
  const prim = doc.createPrimitive().setAttribute("POSITION", position);
  const mesh = doc.createMesh().addPrimitive(prim);
  const node = doc.createNode("prop").setMesh(mesh);
  const scene = doc.createScene().addChild(node);
  assert.deepEqual(skinnedBounds(doc), getBounds(scene));
});

test("no provenance warns only", async () => {
  const r = await validateGlb(fx("no_provenance.glb"), { kind });
  assert.deepEqual(r.failures, []);
  assert.match(r.warnings.join(), /provenance/);
});

test("big texture fails texture budget (bespoke) / warns (seed)", async () => {
  const bespoke = await validateGlb(fx("big_texture.glb"), { kind });
  assert.match(bespoke.failures.join(), /textures/);
  assert.match(bespoke.failures.join(), /2048/);

  const seed = await validateGlb(fx("big_texture.glb"), {
    kind,
    tier: "seed",
  });
  assert.deepEqual(seed.failures, []);
  assert.match(seed.warnings.join(), /textures/);
});

test("textureBudgetStatus: no textures at all is not a warning", () => {
  const doc = new Document();
  assert.deepEqual(textureBudgetStatus(doc, 1024), { status: "empty" });
});

test("textureBudgetStatus: texture with no image data warns, never silently passes or fails", () => {
  const doc = new Document();
  doc.createTexture("unbacked");
  assert.deepEqual(textureBudgetStatus(doc, 1024), { status: "unreadable" });
});

test("textureBudgetStatus: readable texture within budget passes silently", () => {
  const doc = new Document();
  doc.createTexture("t").setImage(PNG_1X1).setMimeType("image/png");
  assert.deepEqual(textureBudgetStatus(doc, 1024), { status: "ok", size: 1 });
});

test("external texture URI that resolves on disk validates clean", async () => {
  const dir = mkdtempSync(path.join(tmpdir(), "asset-forge-exttex-"));
  try {
    const glbPath = path.join(dir, "ext_texture.glb");
    writeExternalTextureGlb(fx("good.glb"), glbPath, "colormap.png");
    writeFileSync(path.join(dir, "colormap.png"), PNG_1X1);
    const r = await validateGlb(glbPath, { kind });
    assert.deepEqual(r.failures, []);
    assert.ok(
      !r.warnings.some((w) => w.startsWith("resources:")),
      `unexpected resources warning: ${r.warnings.join(" | ")}`,
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("missing external texture warns, never fails structurally (bespoke)", async () => {
  const dir = mkdtempSync(path.join(tmpdir(), "asset-forge-exttex-"));
  try {
    const glbPath = path.join(dir, "ext_texture.glb");
    writeExternalTextureGlb(fx("good.glb"), glbPath, "colormap.png");
    // colormap.png deliberately NOT written next to the glb.
    const r = await validateGlb(glbPath, { kind });
    assert.deepEqual(r.failures, []);
    assert.match(r.warnings.join(), /resources: colormap\.png unresolved/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("manifest mode: bespoke entry fails, seed entry warns only", async () => {
  const dir = mkdtempSync(path.join(tmpdir(), "asset-forge-manifest-"));
  const manifestPath = path.join(dir, "manifest.json");
  try {
    const manifest = {
      version: 1,
      entries: {
        "mob:too_short": {
          scene: fx("too_short.glb"),
          source: "market",
          license: "CC0",
          tier: "bespoke",
          kind: "character",
        },
      },
    };
    writeFileSync(manifestPath, JSON.stringify(manifest));
    const bespoke = await validateManifest(manifestPath);
    assert.ok(bespoke.failures.length > 0);

    manifest.entries["mob:too_short"].tier = "seed";
    writeFileSync(manifestPath, JSON.stringify(manifest));
    const seed = await validateManifest(manifestPath);
    assert.deepEqual(seed.failures, []);
    assert.ok(seed.warnings.length > 0);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("manifest mode: unknown kind is skipped with a warning", async () => {
  const dir = mkdtempSync(path.join(tmpdir(), "asset-forge-manifest-"));
  const manifestPath = path.join(dir, "manifest.json");
  try {
    const manifest = {
      version: 1,
      entries: {
        "vfx:thing": {
          scene: fx("good.glb"),
          source: "market",
          license: "CC0",
          tier: "seed",
          kind: "vfx",
        },
      },
    };
    writeFileSync(manifestPath, JSON.stringify(manifest));
    const r = await validateManifest(manifestPath);
    assert.deepEqual(r.failures, []);
    assert.match(r.warnings.join(), /unknown kind/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("manifest mode: missing file is skipped silently (drift-gate's job)", async () => {
  const dir = mkdtempSync(path.join(tmpdir(), "asset-forge-manifest-"));
  const manifestPath = path.join(dir, "manifest.json");
  try {
    const manifest = {
      version: 1,
      entries: {
        "mob:ghost": {
          scene: path.join(dir, "does-not-exist.glb"),
          source: "market",
          license: "CC0",
          tier: "seed",
          kind: "character",
        },
      },
    };
    writeFileSync(manifestPath, JSON.stringify(manifest));
    const r = await validateManifest(manifestPath);
    assert.deepEqual(r.failures, []);
    assert.deepEqual(r.warnings, []);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

// --- F-174 pipelineCharacter -------------------------------------------------
import { NodeIO } from "@gltf-transform/core";
import { stateKeysForKind } from "../validate.mjs";

const REPO = path.resolve(new URL("../../..", import.meta.url).pathname);
// Pull-only (F-174): the sergeant is never in git. Task 1a's `node scripts/studio-pull.mjs` fills
// the gitignored cache; ATLAS_SERGEANT_GLB overrides the path.
const SERGEANT_SHA =
  "bec60a2994f76864c029a127334bfba61f47711f2038d563218d8d51a4a7eb96";
const SERGEANT =
  process.env.ATLAS_SERGEANT_GLB ??
  path.join(REPO, `game-client/studio-cache/${SERGEANT_SHA}.glb`);
// ATLAS_SKIP_STUDIO=1 with a cold cache: the sergeant cases are SKIPPED (visible in the TAP
// output), never silently passed. Without it, a missing cache fails loudly in assertRealGlb.
// Only CI sets the variable; local Gate 1 refuses it before this suite runs (Task 8).
const SERGEANT_SKIP =
  process.env.ATLAS_SKIP_STUDIO === "1" && !existsSync(SERGEANT)
    ? "ATLAS_SKIP_STUDIO=1 and the sergeant is not in game-client/studio-cache"
    : false;
const SERGEANT_ANIMS = {
  idle: "idle",
  walk: "walk",
  run: "run",
  attack: ["attack", "attack_2", "attack_3"],
  death: "death",
  combat_idle: "combat_idle",
  block: "block",
  hit: "hit",
};

function assertRealGlb(p) {
  assert.ok(
    existsSync(p),
    `${p} missing (the pull-only sergeant: run node scripts/studio-pull.mjs)`,
  );
  assert.notEqual(
    readFileSync(p).subarray(0, 4).toString(),
    "vers",
    `${p} is a Git LFS pointer — run git lfs pull`,
  );
}

test(
  "pipelineCharacter: the sergeant passes with list + optional anims",
  { skip: SERGEANT_SKIP },
  async () => {
    assertRealGlb(SERGEANT);
    // validate under the shipped basename so the naming rule is exercised for real
    const dir = mkdtempSync(path.join(tmpdir(), "pc-"));
    const staged = path.join(dir, "lantern_hollow_watch_sergeant.glb");
    writeFileSync(staged, readFileSync(SERGEANT));
    try {
      const r = await validateGlb(staged, {
        kind: "pipelineCharacter",
        anims: SERGEANT_ANIMS,
      });
      assert.deepEqual(r.failures, []);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  },
);

test(
  "pipelineCharacter: a missing attack variant clip fails naming the clip",
  { skip: SERGEANT_SKIP },
  async () => {
    assertRealGlb(SERGEANT);
    const r = await validateGlb(SERGEANT, {
      kind: "pipelineCharacter",
      anims: { ...SERGEANT_ANIMS, attack: ["attack", "attack_9"] },
    });
    assert.match(r.failures.join("\n"), /attack.*attack_9/);
  },
);

test(
  "pipelineCharacter: an optional state mapped to a missing clip fails",
  { skip: SERGEANT_SKIP },
  async () => {
    assertRealGlb(SERGEANT);
    const r = await validateGlb(SERGEANT, {
      kind: "pipelineCharacter",
      anims: { ...SERGEANT_ANIMS, hit: "hit_RENAMED" },
    });
    assert.match(r.failures.join("\n"), /hit.*hit_RENAMED/);
  },
);

test("pipelineCharacter: a non-humanoid glb fails on skeleton (per-kind rig ref)", async () => {
  const prop = path.join(REPO, "game-client/assets/vfx/projectile-arrow.glb");
  assertRealGlb(prop);
  const r = await validateGlb(prop, {
    kind: "pipelineCharacter",
    tier: "bespoke",
  });
  assert.match(r.failures.join("\n"), /^skeleton/m);
});

test(
  "pipelineCharacter: a 16k-triangle copy of the sergeant fails the triangle budget",
  { skip: SERGEANT_SKIP },
  async () => {
    assertRealGlb(SERGEANT);
    const io = new NodeIO();
    const doc = await io.read(SERGEANT);
    const prim = doc
      .getRoot()
      .listMeshes()
      .flatMap((m) => m.listPrimitives())
      .find((p) => p.getAttribute("JOINTS_0") && p.getIndices());
    const idx = prim.getIndices();
    const src = idx.getArray();
    const extra = 1600 * 3; // 14,448 + 1,600 = 16,048 triangles
    const grown = new src.constructor(src.length + extra);
    grown.set(src);
    grown.set(src.subarray(0, extra), src.length);
    idx.setArray(grown);
    const dir = mkdtempSync(path.join(tmpdir(), "pc16k-"));
    const out = path.join(dir, "sergeant_16k.glb");
    await io.write(out, doc);
    try {
      const r = await validateGlb(out, {
        kind: "pipelineCharacter",
        anims: SERGEANT_ANIMS,
      });
      assert.match(r.failures.join("\n"), /triangles: 16048 > 15000/);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  },
);

test(
  "pipelineCharacter: bytes over maxBytes fail; handslot.r with a wrong parent fails topology",
  { skip: SERGEANT_SKIP },
  async () => {
    assertRealGlb(SERGEANT);
    const cfgDir = mkdtempSync(path.join(tmpdir(), "pccfg-"));
    const real = JSON.parse(
      readFileSync(new URL("../forge.config.json", import.meta.url), "utf8"),
    );
    const ref = JSON.parse(
      readFileSync(
        new URL("../rig-reference/mixamo-65.bones.json", import.meta.url),
        "utf8",
      ),
    );
    mkdirSync(path.join(cfgDir, "rig-reference"));
    writeFileSync(
      path.join(cfgDir, "rig-reference/mixamo-65.bones.json"),
      JSON.stringify({
        ...ref,
        fixedExtras: { "handslot.r": "mixamorig:Head" },
      }),
    );
    real.kinds.pipelineCharacter.maxBytes = 1000;
    real.kinds.pipelineCharacter.rigReference = ["rig-reference/mixamo-65.bones.json"];
    writeFileSync(path.join(cfgDir, "forge.config.json"), JSON.stringify(real));
    try {
      const r = await validateGlb(SERGEANT, {
        kind: "pipelineCharacter",
        anims: SERGEANT_ANIMS,
        configDir: cfgDir,
      });
      const all = r.failures.join("\n");
      assert.match(all, /bytes: \d+ > 1000 budget/);
      assert.match(
        all,
        /skeleton-topology: handslot\.r parent is prop_weapon_r, expected mixamorig:Head/,
      );
    } finally {
      rmSync(cfgDir, { recursive: true, force: true });
    }
  },
);

test(
  "pipelineCharacter: a missing rig reference file fails (never skips)",
  { skip: SERGEANT_SKIP },
  async () => {
    assertRealGlb(SERGEANT);
    const cfgDir = mkdtempSync(path.join(tmpdir(), "pccfg-missing-"));
    const real = JSON.parse(
      readFileSync(new URL("../forge.config.json", import.meta.url), "utf8"),
    );
    writeFileSync(path.join(cfgDir, "forge.config.json"), JSON.stringify(real));
    try {
      const r = await validateGlb(SERGEANT, {
        kind: "pipelineCharacter",
        configDir: cfgDir,
      });
      assert.match(
        r.failures.join("\n"),
        /rig reference missing for kind pipelineCharacter/,
      );
      // empty reference file fails too
      mkdirSync(path.join(cfgDir, "rig-reference"));
      writeFileSync(path.join(cfgDir, "rig-reference/mixamo-65.bones.json"), "");
      const r2 = await validateGlb(SERGEANT, {
        kind: "pipelineCharacter",
        configDir: cfgDir,
      });
      assert.match(
        r2.failures.join("\n"),
        /rig reference missing for kind pipelineCharacter/,
      );
    } finally {
      rmSync(cfgDir, { recursive: true, force: true });
    }
  },
);

test(
  "empty anims list fails with anims.<state> is empty and leaves the caller's array alone",
  { skip: SERGEANT_SKIP },
  async () => {
    assertRealGlb(SERGEANT);
    const anims = { idle: [] };
    const r = await validateGlb(SERGEANT, { kind: "pipelineCharacter", anims });
    assert.match(r.failures.join("\n"), /anims\.idle is empty/);
    assert.deepEqual(anims.idle, []);
  },
);

test("stateKeysForKind lists required then optional states", () => {
  assert.deepEqual(
    stateKeysForKind({ requiredStates: ["idle"], optionalStates: ["hit"] }),
    ["idle", "hit"],
  );
  assert.deepEqual(stateKeysForKind({ requiredStates: ["idle"] }), ["idle"]);
});

test("existing character kind is unchanged: good.glb still passes", async () => {
  const r = await validateGlb(fx("good.glb"), { kind: "character" });
  assert.deepEqual(r.failures, []);
});

test("manifest mode: pull-only entry checks LICENSES.md by manifest key, not 64-hex sha256 basename", async () => {
  const dir = mkdtempSync(path.join(tmpdir(), "asset-forge-pull-lic-"));
  const sha = "a".repeat(64);
  const shaGlb = path.join(dir, `${sha}.glb`);
  writeFileSync(shaGlb, readFileSync(fx("good.glb")));
  const manifestPath = path.join(dir, "manifest.json");
  try {
    // 1. Key present in art-source/LICENSES.md -> passes license check despite 64-hex filename.
    writeFileSync(
      manifestPath,
      JSON.stringify({
        version: 2,
        entries: {
          "npc:lantern_hollow_watch_sergeant": {
            scene: shaGlb,
            source: "Asset Studio",
            license: "studio-private",
            tier: "bespoke",
            kind: "character",
            pull: { from: "asset-studio", assetStudioAsset: "0000", tag: "t", sha256: sha },
          },
        },
      }),
    );
    const ok = await validateManifest(manifestPath);
    assert.deepEqual(ok.failures, []);

    // 2. Key absent from art-source/LICENSES.md -> still fails license check (never silently skipped).
    writeFileSync(
      manifestPath,
      JSON.stringify({
        version: 2,
        entries: {
          "npc:definitely_not_in_licenses_ledger": {
            scene: shaGlb,
            source: "Asset Studio",
            license: "studio-private",
            tier: "bespoke",
            kind: "character",
            pull: { from: "asset-studio", assetStudioAsset: "0000", tag: "t", sha256: sha },
          },
        },
      }),
    );
    const bad = await validateManifest(manifestPath);
    assert.equal(bad.failures.length, 1);
    assert.match(bad.failures[0], /license: 'npc:definitely_not_in_licenses_ledger' not found/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test("h1Vrm and --rig-mode humanoid enforce sec_hair_*, weapon socket, and core humanoid bones", async () => {
  const h1Fail = await validateGlb(fx("good.glb"), { kind: "character", rigMode: "h1-vrm" });
  assert.match(h1Fail.failures.join("\n"), /skeleton-sec-hair/);
  assert.match(h1Fail.failures.join("\n"), /skeleton-socket/);

  const humFail = await validateGlb(fx("good.glb"), { kind: "humanoidMob", rigMode: "humanoid" });
  assert.match(humFail.failures.join("\n"), /humanoid rig mode missing required core bones/);
});

test("rigMode defaults from kind config and entry-level rigMode overrides it", async () => {
  const humanoidCore = /humanoid rig mode missing required core bones/;
  const glbDefault = await validateGlb(fx("good.glb"), { kind: "humanoidMob" });
  assert.match(glbDefault.failures.join("\n"), humanoidCore);
  await assert.rejects(
    validateGlb(fx("good.glb"), { kind: "humanoidMob", rigMode: "humanoids" }),
    /unknown rigMode "humanoids"/,
  );

  const dir = mkdtempSync(path.join(tmpdir(), "asset-forge-manifest-"));
  const manifestPath = path.join(dir, "manifest.json");
  const entry = (extra) => ({
    scene: fx("good.glb"),
    source: "market",
    license: "CC0",
    tier: "bespoke",
    ...extra,
  });
  try {
    writeFileSync(
      manifestPath,
      JSON.stringify({
        version: 1,
        entries: {
          "mob:kind_default": entry({ kind: "humanoidMob" }),
          "mob:entry_override": entry({
            kind: "humanoidMob",
            rigMode: "h1-vrm",
          }),
          "mob:no_rig_mode": entry({ kind: "character" }),
        },
      }),
    );
    const r = await validateManifest(manifestPath);
    const forKey = (key) =>
      r.failures.filter((f) => f.startsWith(`${key}: `)).join("\n");

    assert.match(forKey("mob:kind_default"), humanoidCore);
    assert.match(forKey("mob:entry_override"), /skeleton-sec-hair/);
    assert.doesNotMatch(forKey("mob:entry_override"), humanoidCore);
    assert.doesNotMatch(forKey("mob:no_rig_mode"), humanoidCore);
    assert.doesNotMatch(forKey("mob:no_rig_mode"), /skeleton-sec-hair/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
