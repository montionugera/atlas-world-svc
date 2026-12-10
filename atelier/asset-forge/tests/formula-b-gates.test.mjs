// F-393: Formula B gate logic on synthetic geometry (CI has no private studio-cache GLBs).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  boundaryLoops,
  collarTop,
  evaluate,
  neckSeam,
  pokeCount,
  hairGate,
  restParity,
  runGates,
} from "../scripts/formula_b_gates.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const recipe = JSON.parse(
  readFileSync(join(HERE, "../recipes/formula_b_linde.json"), "utf8"),
);
const master = JSON.parse(
  readFileSync(
    join(HERE, "../rig-reference/meshy-humanoid.bones.json"),
    "utf8",
  ),
);
const B = recipe.budgets;
const f32 = (a) => Float32Array.from(a.flat());

test("closed tetrahedron has no open loop; one triangle has one", () => {
  const P = f32([
    [0, 0, 0],
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
  ]);
  assert.equal(
    boundaryLoops(P, [0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3]).length,
    0,
  );
  const loops = boundaryLoops(P, [0, 1, 2]);
  assert.equal(loops.length, 1);
  assert.equal(loops[0].edges, 3);
});

test("UV-seam split vertices weld, so a split closed surface stays closed", () => {
  const P = f32([
    [0, 0, 0],
    [1, 0, 0],
    [0, 1, 0],
    [0, 0, 1],
    [1, 0, 0],
    [0, 1, 0],
  ]);
  assert.equal(
    boundaryLoops(P, [0, 2, 1, 0, 1, 3, 0, 3, 5, 4, 5, 3]).length,
    0,
  );
});

test("two separate holes count as two loops with their heights", () => {
  const P = f32([
    [0, 0, 0],
    [1, 0, 0],
    [0, 1, 0],
    [5, 5, 0],
    [6, 5, 0],
    [5, 6, 0],
  ]);
  const loops = boundaryLoops(P, [0, 1, 2, 3, 4, 5]).sort(
    (a, b) => a.minY - b.minY,
  );
  assert.deepEqual(
    loops.map((l) => [l.minY, l.maxY]),
    [
      [0, 1],
      [5, 6],
    ],
  );
});

test("collar top takes only the neck column", () => {
  const P = f32([
    [0, 1.1, 0],
    [0.01, 1.13, 0.01],
    [0.2, 1.5, 0],
  ]);
  assert.equal(collarTop(P, [0, 1.135, 0], 0.07).toFixed(2), "1.13");
  assert.equal(collarTop(f32([[0.5, 1, 0]]), [0, 1, 0], 0.07), -Infinity);
});

test("HairBack behind the bangs is no poke; in front of them it is", () => {
  const bangs = f32([
    [0.001, 1.3, 0.08],
    [0.011, 1.3, 0.08],
  ]);
  assert.equal(pokeCount(f32([[0.001, 1.3, 0.06]]), bangs), 0);
  assert.equal(
    pokeCount(
      f32([
        [0.001, 1.3, 0.09],
        [0.011, 1.3, 0.081],
      ]),
      bangs,
    ),
    2,
  );
  assert.equal(
    pokeCount(f32([[0.3, 1.3, 0.5]]), bangs),
    0,
    "no bangs in that cell",
  );
  assert.equal(pokeCount(new Float32Array(), bangs), 0);
});

const I = (x, y, z) => [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1];
const rotY = (deg, x, y, z) => {
  const r = (deg * Math.PI) / 180;
  return [
    Math.cos(r),
    0,
    -Math.sin(r),
    0,
    0,
    1,
    0,
    0,
    Math.sin(r),
    0,
    Math.cos(r),
    0,
    x,
    y,
    z,
    1,
  ];
};

test("rest parity reports position and rotation drift", () => {
  const p = restParity(
    { a: I(0, 1.0005, 0), b: rotY(1, 0, 0, 0) },
    { a: I(0, 1, 0), b: I(0, 0, 0) },
  );
  assert.equal(p.shared, 2);
  assert.ok(Math.abs(p.mm - 0.5) < 1e-6);
  assert.ok(Math.abs(p.deg - 1) < 1e-6);
});

function model() {
  const matrices = Object.fromEntries(
    master.joints.map((j, i) => [j, I(0, i * 0.05, 0)]),
  );
  const part = (role, extra = {}) => ({
    role,
    tris: 0,
    bytes: 1000,
    texPx: 1024,
    matrices,
    joints: [],
    ...extra,
  });
  return {
    base: {
      neckY: 1.135,
      headY: 1.196,
      kneeY: 0.464,
      tris: 4646,
      faceTris: 2198,
      matrices,
    },
    parts: {
      hair: part("hair", {
        tris: 3400,
        joints: [
          "Head",
          ...[1, 2, 3].flatMap((k) =>
            ["lf0", "rf0", "lb0", "rb0"].map((c) => `sec_hair_${c}_${k}`),
          ),
        ],
        poke: { ok: true, detail: "poke 0" },
      }),
      scout: part("outfit", {
        tris: 8500,
        joints: [
          ...master.joints,
          ...[1, 2, 3].flatMap((k) =>
            ["lb0", "rb0", "lf0", "rf0"].map((c) => `sec_hem_${c}_${k}`),
          ),
        ],
        collarTop: 1.133,
        loops: [],
        seam: { stepMm: 1.2, pokeMm: -0.8, rimY: 1.115, visibleNeckM: 0.03 },
        withCapelet: false,
      }),
      vanguard: part("outfit", {
        tris: 8300,
        joints: [...master.joints],
        collarTop: 1.12,
        loops: [],
        seam: { stepMm: 1.5, pokeMm: -1, rimY: 1.115, visibleNeckM: 0.04 },
        withCapelet: true,
      }),
      cape: part("capelet", {
        tris: 484,
        joints: [
          "Spine",
          ...[1, 2, 3].flatMap((k) =>
            ["l", "r"].map((s) => `sec_cape_${s}b0_${k}`),
          ),
        ],
      }),
    },
    looks: { scout: ["hair", "scout"], vanguard: ["hair", "vanguard", "cape"] },
  };
}
const failed = (m) =>
  evaluate(m, B, master.joints)
    .filter((r) => !r.pass)
    .map((r) => r.gate);

test("a compliant Formula B set passes every gate", () => {
  assert.deepEqual(failed(model()), []);
});

test("collar above the neck threshold fails the neck gate", () => {
  const m = model();
  m.parts.scout.collarTop = 1.152;
  assert.deepEqual(failed(m), ["scout:neck"]);
});

test("sec_coat_* is banned and over-budget tris fail", () => {
  const m = model();
  m.parts.scout.joints = [
    ...m.parts.scout.joints.slice(0, -1),
    "sec_coat_lb0_1",
  ];
  m.parts.vanguard.tris = 8801;
  assert.deepEqual(failed(m).sort(), ["scout:bones", "vanguard:budget"]);
});

test("boot holes, HairBack poke and too few spring links fail; a neck-ring loop does not", () => {
  const m = model();
  m.parts.scout.loops = [
    { edges: 12, minY: 0.05, maxY: 0.1 },
    { edges: 8, minY: 1.12, maxY: 1.14 },
  ];
  m.parts.hair.poke = { ok: false, count: 3 };
  m.parts.hair.joints = ["Head"];
  assert.deepEqual(failed(m).sort(), [
    "hair:hairback-poke",
    "look:scout",
    "look:vanguard",
    "scout:integrity",
  ]);
});

test("per-part caps sum to the 15,000 combined cap exactly", () => {
  const m = model();
  Object.assign(m.parts.hair, { tris: B.hairTris });
  Object.assign(m.parts.vanguard, { tris: B.outfitTris });
  Object.assign(m.parts.cape, { tris: B.capeletTris });
  m.base.faceTris = B.faceTris;
  assert.deepEqual(failed(m), []);
  m.parts.cape.tris += 1;
  assert.deepEqual(failed(m).sort(), ["cape:budget", "look:vanguard"]);
});

test("rest drift past 1 mm fails parity", () => {
  const m = model();
  m.parts.vanguard.matrices = {
    ...m.parts.vanguard.matrices,
    Hips: I(0, 0.0015, 0),
  };
  assert.deepEqual(failed(m), ["vanguard:rest-parity"]);
});

test("a missing cache file is a FAIL result, not a crash", async () => {
  const recipe = join(
    dirname(fileURLToPath(import.meta.url)),
    "..",
    "recipes",
    "formula_b_linde.json",
  );
  const out = await runGates(recipe, "/nonexistent-formula-b-cache");
  assert.ok(
    out.length > 0 &&
      out.every(
        (r) => r.gate === "files" && !r.pass && r.detail.startsWith("missing "),
      ),
  );
  const none = await runGates("/nonexistent/recipe.json", "/tmp");
  assert.deepEqual(
    none.map((r) => r.pass),
    [false],
  );
});

// Open n-gon tube of radius r(y) (open at both ends) between y0 and y1 around axis (0, 0), as an indexed mesh.
function tube(rOf, y0, y1, n = 24, rows = 8) {
  const pos = [];
  const idx = [];
  for (let j = 0; j <= rows; j++) {
    const y = y0 + ((y1 - y0) * j) / rows;
    for (let i = 0; i < n; i++) {
      const a = (2 * Math.PI * i) / n;
      pos.push(rOf(y, a) * Math.cos(a), y, rOf(y, a) * Math.sin(a));
    }
  }
  for (let j = 0; j < rows; j++)
    for (let i = 0; i < n; i++) {
      const [a, b] = [j * n + i, j * n + ((i + 1) % n)];
      idx.push(a, b, b + n, a, b + n, a + n);
    }
  return { pos: Float32Array.from(pos), idx };
}
// Face: neck column r 4 cm from the rim (1.115) to 1.165, then the chin juts to 6 cm in front (+Z) only.
const faceNeck = tube(
  (y, a) => (y > 1.165 && Math.sin(a) > 0.5 ? 0.06 : 0.04),
  1.115,
  1.2,
  24,
  17,
);

test("an outfit flush under the face rim passes; jaw height gives the visible neck", () => {
  const outfit = tube(
    (y) => (y > 1.115 ? 0.039 : 0.039 + (1.115 - y)),
    1.09,
    1.135,
  );
  const s = neckSeam([faceNeck], [outfit], [0, 0], 1.135);
  assert.ok(Math.abs(s.rimY - 1.115) < 1e-6);
  assert.ok(s.stepMm < 3, `step ${s.stepMm}`);
  assert.ok(s.pokeMm <= 0.5, `poke ${s.pokeMm}`);
  assert.ok(
    Math.abs(s.visibleNeckM - 0.03) <= 0.006,
    `visible ${s.visibleNeckM}`,
  );
});

test("an outfit neck poking out of the face neck, or a gap under the rim, fails the seam", () => {
  const wide = tube(() => 0.047, 1.09, 1.135);
  const s = neckSeam([faceNeck], [wide], [0, 0], 1.135);
  assert.ok(s.stepMm > 3 && s.pokeMm > 0.5, JSON.stringify(s));
  const narrow = tube(() => 0.03, 1.09, 1.135);
  assert.ok(neckSeam([faceNeck], [narrow], [0, 0], 1.135).stepMm > 3);
  const low = tube(() => 0.039, 1.09, 1.11);
  assert.equal(neckSeam([faceNeck], [low], [0, 0], 1.11).stepMm, Infinity);
  const m = model();
  m.parts.scout.seam = neckSeam([faceNeck], [wide], [0, 0], 1.135);
  delete m.parts.vanguard.seam;
  assert.deepEqual(failed(m).sort(), ["scout:neck-seam", "vanguard:neck-seam"]);
});

test("hairGate fails closed without bangs and passes a stripped HairBack only behind real bangs", () => {
  const bangs = new Float32Array([0, 1.3, 0.1]);
  assert.equal(hairGate(new Float32Array(), new Float32Array()).ok, false);
  assert.equal(hairGate(new Float32Array(), bangs).ok, true);
  assert.equal(hairGate(new Float32Array([0, 1.3, 0.2]), bangs).ok, false);
});
