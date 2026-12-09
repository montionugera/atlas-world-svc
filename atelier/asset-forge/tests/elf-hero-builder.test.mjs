// F-386: build_elf_modular_hero.py's Blender-free contract — license firewall, slot sidecar, rest-pose parity.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import { checkSlotMeta } from "../intake.mjs";

const SCRIPT = join(
  dirname(fileURLToPath(import.meta.url)),
  "../scripts/build_elf_modular_hero.py",
);
const dir = mkdtempSync(join(tmpdir(), "elf-hero-"));

function glb(name, json) {
  const text = JSON.stringify(json);
  const body = Buffer.from(text.padEnd(Math.ceil(text.length / 4) * 4, " "));
  const head = Buffer.alloc(20);
  head.write("glTF", 0);
  head.writeUInt32LE(2, 4);
  head.writeUInt32LE(20 + body.length, 8);
  head.writeUInt32LE(body.length, 12);
  head.write("JSON", 16);
  const path = join(dir, name);
  writeFileSync(path, Buffer.concat([head, body]));
  return path;
}
const vrm0 = (meta) => ({
  asset: { version: "2.0" },
  extensions: { VRM: { meta } },
});
const license = (path) =>
  spawnSync("python3", [SCRIPT, "--check-license", path], { encoding: "utf8" });
const py = (code) =>
  spawnSync(
    "python3",
    [
      "-c",
      `import sys; sys.path.insert(0, ${JSON.stringify(dirname(SCRIPT))})\n${code}`,
    ],
    {
      encoding: "utf8",
    },
  );

test("a CC0 + commercial-Allow VRM 0.x donor is accepted", () => {
  const r = license(
    glb("cc0.vrm", vrm0({ licenseName: "CC0", commercialUssageName: "Allow" })),
  );
  assert.equal(r.status, 0, r.stderr);
});

for (const [name, json] of [
  ["other.vrm", vrm0({ licenseName: "Other", commercialUssageName: "Allow" })],
  [
    "prohibited.vrm",
    vrm0({
      licenseName: "Redistribution_Prohibited",
      commercialUssageName: "Disallow",
    }),
  ],
  [
    "cc0-no-commercial.vrm",
    vrm0({ licenseName: "CC0", commercialUssageName: "Disallow" }),
  ],
  [
    "vrm1.vrm",
    {
      asset: { version: "2.0" },
      extensions: { VRMC_vrm: { meta: { licenseUrl: "x" } } },
    },
  ],
  ["no-ext.vrm", { asset: { version: "2.0" } }],
]) {
  test(`donor ${name} is refused fail-closed (exit 2)`, () => {
    const r = license(glb(name, json));
    assert.equal(r.status, 2, r.stdout + r.stderr);
    assert.match(r.stderr, /LICENSE_REFUSED/);
  });
}

test("a file that is not a binary glTF is refused", () => {
  const path = join(dir, "junk.vrm");
  writeFileSync(path, "not a vrm");
  assert.equal(license(path).status, 2);
});

test("the slot sidecar passes intake checkSlotMeta for every slot", () => {
  const r = py(
    "import json, build_elf_modular_hero as h; print(json.dumps(h.slots_doc(['A.vrm', 'B.vrm'])))",
  );
  assert.equal(r.status, 0, r.stderr);
  const doc = JSON.parse(r.stdout);
  assert.equal(doc.base, "res://studio-cache/char_elf_f_base.glb");
  for (const [key, entry] of Object.entries(doc.slots)) {
    assert.deepEqual(checkSlotMeta(entry.kind, entry.slot), [], key);
    assert.match(entry.slot.rights, /CC0/);
  }
});

test("rest-pose parity: identical joints are 0 mm / 0 deg, a 2 mm shift and a 5 deg turn are measured", () => {
  const skel = (tx, rot) => ({
    asset: { version: "2.0" },
    nodes: [
      { name: "Hips", translation: [0, 0.5, 0], children: [1] },
      { name: "Head", translation: [tx, 0.4, 0], rotation: rot },
    ],
    skins: [{ joints: [0, 1] }],
  });
  const s = Math.sin((5 * Math.PI) / 360);
  const c = Math.cos((5 * Math.PI) / 360);
  const base = glb("base.glb", skel(0, [0, 0, 0, 1]));
  const same = glb("same.glb", skel(0, [0, 0, 0, 1]));
  const moved = glb("moved.glb", skel(0.002, [0, s, 0, c]));
  const r = py(`import json, build_elf_modular_hero as h
b = h.rest_pose(${JSON.stringify(base)})
print(json.dumps([h.rest_parity(h.rest_pose(${JSON.stringify(same)}), b)[:2], h.rest_parity(h.rest_pose(${JSON.stringify(moved)}), b)[:2]]))`);
  assert.equal(r.status, 0, r.stderr);
  const [[mm0, deg0], [mm1, deg1]] = JSON.parse(r.stdout);
  assert.ok(mm0 < 1e-9 && deg0 < 1e-4, `${mm0} ${deg0}`);
  assert.ok(Math.abs(mm1 - 2) < 1e-6, `${mm1}`);
  assert.ok(Math.abs(deg1 - 5) < 1e-3, `${deg1}`);
});

test("F-389 M1/M2: cloth routes to the region its garment covers, never to FaceMesh or BodyLegsMesh", () => {
  const r = py(`import json, build_elf_modular_hero as h
print(json.dumps({
  "collar": [h.is_head_skin("F00_002_01_Tops_01_CLOTH", "neck"), h.region_of("F00_002_01_Tops_01_CLOTH", "neck")],
  "neck_skin": h.is_head_skin("F00_002_02_Body_00_SKIN", "neck"),
  "head_skin": h.is_head_skin("F00_002_02_Body_00_SKIN", "Head"),
  "shoe_cuff": h.region_of("F00_002_01_Shoes_01_CLOTH", "LeftLeg"),
  "shin_skin": h.region_of("F00_002_02_Body_00_SKIN", "LeftLeg"),
  "hand_skin": h.region_of("F00_002_02_Body_00_SKIN", "RightHand")}))`);
  assert.equal(r.status, 0, r.stderr);
  const got = JSON.parse(r.stdout);
  assert.deepEqual(got.collar, [false, "BodyTorsoMesh"]);
  assert.equal(got.neck_skin, true);
  assert.equal(got.head_skin, true);
  assert.equal(got.shoe_cuff, "BodyFeetMesh");
  assert.equal(got.shin_skin, "BodyLegsMesh");
  assert.equal(got.hand_skin, "BodyHandsMesh");
});

test("F-389 slot sidecar with outfits: Audy M1 regions, capelet rights, cala_knight alias, all pass checkSlotMeta", () => {
  const r = py(
    "import json, build_elf_modular_hero as h; print(json.dumps(h.slots_doc(['A.vrm', 'B.vrm'], outfits=True)))",
  );
  assert.equal(r.status, 0, r.stderr);
  const doc = JSON.parse(r.stdout);
  for (const [key, entry] of Object.entries(doc.slots)) {
    assert.deepEqual(checkSlotMeta(entry.kind, entry.slot), [], key);
    assert.equal(entry.scene, `res://studio-cache/${key}.glb`);
  }
  assert.deepEqual(
    doc.slots.outfit_elf_silvercrest_vanguard.slot.hideBodyRegions,
    ["torso", "arms", "legs", "feet"],
  );
  assert.deepEqual(
    doc.slots.outfit_elf_hearthbloom_scout.slot.hideBodyRegions,
    ["torso", "feet"],
  );
  const cape = doc.slots.acc_elf_silvercrest_capelet;
  assert.equal(cape.slot.attachBone, "Spine");
  assert.match(cape.slot.rights, /atlas-original/);
  assert.equal(
    doc.aliases.outfit_elf_cala_knight,
    "outfit_elf_silvercrest_vanguard",
  );
  assert.equal(
    doc.slots.outfit_elf_cala_knight,
    undefined,
    "the alias is a path shim, not a second slot",
  );
});

const BUILT_BASE = join(
  dirname(SCRIPT),
  "../../../game-client/studio-cache/char_elf_f_base.glb",
);
test(
  "F-389 built base: FaceMesh has 0 Tops tris and BodyLegsMesh has 0 Shoes tris",
  { skip: !existsSync(BUILT_BASE) && "base GLB not built (gitignored cache)" },
  () => {
    const buf = readFileSync(BUILT_BASE);
    const doc = JSON.parse(
      buf.subarray(20, 20 + buf.readUInt32LE(12)).toString("utf8"),
    );
    const tris = (mesh, key) =>
      doc.meshes
        .find((m) => m.name === mesh)
        .primitives.filter((p) => doc.materials[p.material].name.includes(key))
        .reduce((n, p) => n + doc.accessors[p.indices].count / 3, 0);
    assert.equal(tris("FaceMesh", "Tops"), 0);
    assert.equal(tris("BodyLegsMesh", "Shoes"), 0);
    assert.ok(
      tris("BodyTorsoMesh", "Tops") > 0,
      "the collar moved to the hideable torso",
    );
    assert.ok(
      tris("BodyFeetMesh", "Shoes") > 0,
      "the shoe cuff moved to the feet",
    );
  },
);

const SOURCE = readFileSync(SCRIPT, "utf8");
test("F-390 #L139: no colour-based trim, no legacy concept refs", () => {
  assert.doesNotMatch(SOURCE, /is_grey/);
  assert.doesNotMatch(SOURCE, /race-elf\.png|elf-swordsman\.png/);
  assert.match(SOURCE, /character-race-lunar-glaze-singer\.webp/);
  assert.match(SOURCE, /character-race-lineup-six-races\.webp/);
});

test("F-390 Option A: native donor bangs kept by protected decimation, no procedural bangs", () => {
  assert.doesNotMatch(
    SOURCE,
    /curtain_bangs|bang_edge|HairCards|FRINGE_HALF|fringe_cards/,
  );
  assert.doesNotMatch(SOURCE, /delete_faces\(hair, fringe\)/);
  assert.match(SOURCE, /def decimate\(obj, target, protect_vg=None\)/);
  assert.match(SOURCE, /mod\.vertex_group, mod\.invert_vertex_group/);
  assert.match(SOURCE, /protect_vg=bangs\.name/);
  assert.match(
    SOURCE,
    /find_nearest_range/,
    "poke scan tracks every tied face (Audy M1)",
  );
  const r = py(`import build_elf_modular_hero as h; print(h.BLOSSOM_SCALE)`);
  assert.equal(r.status, 0, r.stderr);
  assert.equal(Number(r.stdout), 2.2);
});

test("F-390 slate crust: the mannequin slate only, never warm ivory or navy cloth", () => {
  const r = py(`import json, build_elf_modular_hero as h
c = lambda *rgb: h.is_slate([x / 255 for x in rgb])
print(json.dumps([c(153, 157, 173), c(152, 159, 178), c(249, 239, 228), c(33, 46, 90), c(212, 175, 55), c(240, 200, 180)]))`);
  assert.equal(r.status, 0, r.stderr);
  assert.deepEqual(JSON.parse(r.stdout), [
    true,
    true,
    false,
    false,
    false,
    false,
  ]);
});

test("F-390 #L141 H3b: the leg axis holds under wide coat tails", () => {
  // a 5 cm leg ring at (0.10, 0); from the 4th slice up, a dense coat-tail shell flares beside and behind it
  const r = py(`import json, math, build_elf_modular_hero as h
slices = []
for k in range(9):
    pts = [(0.10 + 0.05 * math.cos(a / 40 * 2 * math.pi), 0.05 * math.sin(a / 40 * 2 * math.pi)) for a in range(40)]
    if k >= 3:
        pts += [(0.20 + 0.10 * t / 200, 0.04 - 0.12 * (t % 7) / 6) for t in range(200)]
    slices.append(pts)
naive = [sum(p[0] for p in s) / len(s) for s in slices]
core = h.leg_core_centres(slices, (0.10, 0.0), 0.05 * 1.9)
print(json.dumps({"naive": naive, "core": core}))`);
  assert.equal(r.status, 0, r.stderr);
  const { naive, core } = JSON.parse(r.stdout);
  assert.ok(naive[8] > 0.2, `the naive mean is dragged out: ${naive[8]}`);
  for (const [x, y] of core) {
    assert.ok(Math.hypot(x - 0.1, y) < 0.002, `core centre (${x}, ${y})`);
  }
});

const REPORT = join(
  dirname(SCRIPT),
  "../../../game-client/studio-cache/elf_hero_report.json",
);
test(
  "F-390 built outfits: L/R symmetric, vanguard wrists overlap the hands, zero clip poke-through, draped capelet",
  {
    skip:
      !(
        existsSync(REPORT) &&
        JSON.parse(readFileSync(REPORT, "utf8")).outfit_elf_hearthbloom_scout
      ) &&
      "F-390 outfits not in the cache (absent, or superseded by Formula B)",
  },
  () => {
    const rep = JSON.parse(readFileSync(REPORT, "utf8"));
    for (const name of [
      "outfit_elf_hearthbloom_scout",
      "outfit_elf_silvercrest_vanguard",
    ]) {
      assert.ok(
        rep[name].x_sym_m <= 0.01,
        `${name} x_sym ${rep[name].x_sym_m}`,
      );
      const { _covered, ...clips } = rep[name].clip_poke;
      assert.ok(_covered > 0, `${name}: no covered skin was checked`);
      assert.equal(Object.keys(clips).length, 5, JSON.stringify(clips));
      for (const [clip, n] of Object.entries(clips)) {
        assert.equal(n, 0, `${name} ${clip}: ${n} skin vertices poke through`);
      }
    }
    const wrists = rep.outfit_elf_silvercrest_vanguard.wrist_overlap_m;
    assert.deepEqual(Object.keys(wrists).sort(), ["Left", "Right"]);
    for (const [side, m] of Object.entries(wrists)) {
      assert.ok(m >= 0.015, `${side} wrist overlap ${m}`);
    }
    assert.ok(
      rep.hair_elf_long_wave.bang_verts_kept > 500,
      `native bangs kept: ${rep.hair_elf_long_wave.bang_verts_kept}`,
    );
    assert.ok(
      rep.outfit_elf_hearthbloom_scout.relief.max_mm <= 40,
      "relief stays under the bulge guard",
    );
    const cape = rep.acc_elf_silvercrest_capelet;
    assert.ok(
      cape.tris >= 350 && cape.tris <= 600,
      `capelet ${cape.tris} tris`,
    );
    assert.ok(
      cape.drop_m >= 0.22 && cape.drop_m <= 0.28,
      `drop ${cape.drop_m}`,
    );
    assert.ok(cape.sec_cape_bones <= 6);
  },
);
