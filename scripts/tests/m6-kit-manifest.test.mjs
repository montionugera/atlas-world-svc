import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const REPO_ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../..",
);
export const MANIFEST_PATH = path.join(
  REPO_ROOT,
  "game-client/assets/models/env/maro-bell/m6-kit/m6_kit_manifest.json",
);
const TAN50 = Math.tan((50 * Math.PI) / 180);
const RIDGE_TOL = 0.01; // design-table numbers are rounded to 1 cm
const LEVEL_TOL = 0.05; // spec scale gate: eaves on snap level +/- 0.05

export function expectedRidge(eaves, span, cap) {
  return eaves + (span / 2) * TAN50 + cap;
}

// A1 (spec "Art-direction checks"): ridge (cap included) >= 1.3 x every street-facade unit width,
// declared ridges agree with eaves + span/2 x tan 50 + cap, eaves on their snap level, ridge in its band.
export function checkProportion(manifest) {
  const cap = manifest.snap.ridge_cap_m;
  const errors = [];
  for (const d of manifest.designs) {
    const want = expectedRidge(d.eaves_m, d.roof_span_m, cap);
    if (Math.abs(want - d.ridge_m) > RIDGE_TOL)
      errors.push(
        `${d.id}: ridge_m ${d.ridge_m} != eaves + span/2 x tan50 + cap = ${want.toFixed(3)}`,
      );
    for (const w of d.unit_widths_m) {
      if (d.ridge_m < 1.3 * w)
        errors.push(
          `${d.id}: A1 ridge ${d.ridge_m} < 1.3 x unit width ${w} (ratio ${(d.ridge_m / w).toFixed(2)})`,
        );
    }
    const level = d.storeys === 1 ? 3.5 : 7.75;
    if (Math.abs(d.eaves_m - level) > LEVEL_TOL)
      errors.push(`${d.id}: eaves ${d.eaves_m} not on the ${level} snap level`);
    const [lo, hi] = d.storeys === 1 ? [6, 7] : [11, 14];
    if (d.ridge_m < lo || d.ridge_m > hi)
      errors.push(`${d.id}: ridge ${d.ridge_m} outside the ${lo}-${hi} m band`);
    for (const r of d.secondary_roofs) {
      const w2 = expectedRidge(d.eaves_m, r.roof_span_m, cap);
      if (Math.abs(w2 - r.ridge_m) > RIDGE_TOL)
        errors.push(
          `${d.id} ${r.name}: ridge_m ${r.ridge_m} != ${w2.toFixed(3)}`,
        );
      if (r.ridge_m >= d.ridge_m)
        errors.push(
          `${d.id} ${r.name}: ridge ${r.ridge_m} not below the main ridge ${d.ridge_m}`,
        );
    }
  }
  return errors;
}

// A3: arched heads only on door modules.
export function checkArches(manifest) {
  return manifest.modules
    .filter((m) => m.head === "arched" && m.kind !== "door")
    .map((m) => `${m.id}: A3 ${m.kind} has an arched head; only doors may`);
}

// Spec pins exactly 7 designs, 54 modules and 35 variations (P3: no phase exemption; a "phase" key is red).
export function checkCounts(manifest) {
  const errors = [];
  if ("phase" in manifest)
    errors.push(`phase: ${JSON.stringify(manifest.phase)} (no exemption)`);
  const n = (k, want, got) =>
    got !== want && errors.push(`${k}: ${got} != ${want}`);
  n("designs", 7, manifest.designs?.length);
  n("modules", 54, manifest.modules?.length);
  n("variations", 35, manifest.variations?.length);
  return errors;
}

// Roof quota (spec, Task 3.2 ROOF_QUOTA, blue / terracotta / slate): 16 / 16 / 3 over the 35 variations, D1-v1 blue.
export const ROOF_QUOTA = {
  D1: [3, 2, 0],
  D2: [2, 2, 1],
  D3: [2, 3, 0],
  D4: [3, 2, 0],
  D5: [2, 3, 0],
  D6: [1, 2, 2],
  D7: [3, 2, 0],
};
const ROOFS = ["blue", "terracotta", "slate"];
export function checkRoofSplit(manifest) {
  const v = manifest.variations ?? [];
  const count = (rows) =>
    ROOFS.map((c) => rows.filter((r) => r.roof === c).length);
  const errors = [];
  const all = count(v);
  if (all.join("/") !== "16/16/3")
    errors.push(`roofs ${all.join("/")} != 16/16/3`);
  if (v.find((r) => r.id === "D1-v1")?.roof !== "blue")
    errors.push("D1-v1 roof is not blue");
  for (const [d, want] of Object.entries(ROOF_QUOTA)) {
    const got = count(v.filter((r) => r.design === d));
    if (got.join("/") !== want.join("/"))
      errors.push(`${d}: roofs ${got.join("/")} != quota ${want.join("/")}`);
  }
  return errors;
}

// Snap (spec "Snap conventions"): every module origin on the 2.5 m grid, its level a listed snap level.
// Spec "Snap conventions" literals: the manifest is checked against these, never against its own snap block.
export const SPEC_GRID = 2.5;
export const SPEC_LEVELS = [0, 3.5, 4.0, 4.25, 7.75];
export function checkSnap(manifest) {
  const g = SPEC_GRID;
  const on = (x) => Math.abs(x / g - Math.round(x / g)) * g <= 1e-6;
  const head = [];
  if (manifest.snap.grid_m !== SPEC_GRID)
    head.push(`snap.grid_m ${manifest.snap.grid_m} != spec ${SPEC_GRID}`);
  if (JSON.stringify(manifest.snap.levels_m) !== JSON.stringify(SPEC_LEVELS))
    head.push(
      `snap.levels_m ${JSON.stringify(manifest.snap.levels_m)} != spec ${JSON.stringify(SPEC_LEVELS)}`,
    );
  return head.concat(
    manifest.modules.flatMap((m) => {
      const e = [];
      if (
        !Array.isArray(m.origin_m) ||
        m.origin_m.length !== 2 ||
        !m.origin_m.every(on)
      )
        e.push(
          `${m.id}: origin_m ${JSON.stringify(m.origin_m)} off the ${g} m grid`,
        );
      if (!SPEC_LEVELS.includes(m.level_m))
        e.push(`${m.id}: level_m ${m.level_m} not a snap level`);
      return e;
    }),
  );
}

// Task 4.2 A-P4-7 fallback: D1 v2-v5 remain recorded rows in unbuilt_variations until M7; built: 31 of 35 (D1-v1 + 30 D2-D7).
export const UNBUILT = ["D1-v2", "D1-v3", "D1-v4", "D1-v5"];
export function checkUnbuilt(manifest) {
  const u = manifest.unbuilt_variations?.ids ?? [];
  const e = [];
  if (JSON.stringify(u) !== JSON.stringify(UNBUILT))
    e.push(`unbuilt_variations ${JSON.stringify(u)} != ${JSON.stringify(UNBUILT)}`);
  const ids = new Set((manifest.variations ?? []).map((r) => r.id));
  for (const id of u)
    if (!ids.has(id)) e.push(`unbuilt ${id} is not a variation row`);
  const built = (manifest.variations ?? []).length - u.length;
  if (built !== 31) e.push(`built variations ${built} != 31`);
  return e;
}

// Variation rows (Task 4.2 schema, m6_core.VARIATION_KEYS): 5 per design in order, unique id and seed, exact keys.
export const VARIATION_KEYS = [
  "id",
  "design",
  "seed",
  "roof",
  "plaster_tint",
  "timber_stain",
  "shutter_colour",
  "dormers",
  "balcony",
  "flower_boxes",
  "awning_stripe",
  "sign_shape",
  "mirrored",
  "unit_tint",
  "window_pattern",
  "chimney",
  "upper_dressing",
];
export function checkVariations(manifest) {
  const v = manifest.variations ?? [];
  const errors = [];
  for (const d of manifest.designs.map((x) => x.id)) {
    const ids = v.filter((r) => r.design === d).map((r) => r.id);
    const want = [1, 2, 3, 4, 5].map((k) => `${d}-v${k}`);
    if (ids.join(",") !== want.join(","))
      errors.push(`${d}: rows ${ids.join(",")} != ${want.join(",")}`);
  }
  for (const k of ["id", "seed"]) {
    const seen = new Set();
    for (const r of v) {
      if (seen.has(r[k])) errors.push(`duplicate ${k} ${r[k]}`);
      seen.add(r[k]);
    }
  }
  const keys = [...VARIATION_KEYS].sort().join(",");
  for (const r of v) {
    if (Object.keys(r).sort().join(",") !== keys)
      errors.push(
        `${r.id}: keys ${Object.keys(r).sort().join(",")} != ${keys}`,
      );
    if (!Number.isInteger(r.plaster_tint) || r.plaster_tint < 0 || r.plaster_tint > 3)
      errors.push(`${r.id}: plaster_tint ${r.plaster_tint} not in 0-3`);
    if (r.design === "D7") {
      if (!Number.isInteger(r.unit_tint) || r.unit_tint < 0 || r.unit_tint > 3)
        errors.push(`${r.id}: unit_tint ${r.unit_tint} not in 0-3`);
    } else if (r.unit_tint !== null) {
      errors.push(`${r.id}: unit_tint ${r.unit_tint} != null`);
    }
    if (!Number.isInteger(r.window_pattern) || r.window_pattern < 0 || r.window_pattern > 2)
      errors.push(`${r.id}: window_pattern ${r.window_pattern} not in 0-2`);
    if (!Number.isInteger(r.chimney) || r.chimney < 0 || r.chimney > 2)
      errors.push(`${r.id}: chimney ${r.chimney} not in 0-2`);
    if (!Number.isInteger(r.upper_dressing) || r.upper_dressing < 0 || r.upper_dressing > 3)
      errors.push(`${r.id}: upper_dressing ${r.upper_dressing} not in 0-3`);
  }
  return errors;
}

export function checkStreet(manifest) {
  const s = manifest.street ?? [];
  const e = [];
  if (s.length !== 10) e.push(`street rows ${s.length} != 10`);
  const slots = ["W1", "W2", "W3", "W4", "W5", "E1", "E2", "E3", "E4", "E5"];
  const gotSlots = s.map((r) => r.slot);
  if (JSON.stringify(gotSlots) !== JSON.stringify(slots))
    e.push(`street slots ${JSON.stringify(gotSlots)} != ${JSON.stringify(slots)}`);
  const vmap = new Map((manifest.variations ?? []).map((v) => [v.id, v]));
  const seen = new Set();
  const split = { blue: 0, terracotta: 0, slate: 0 };
  for (const r of s) {
    const v = vmap.get(r.variation_id);
    if (!v) e.push(`${r.slot}: unknown variation ${r.variation_id}`);
    else {
      if (v.design !== r.design) e.push(`${r.slot}: design ${r.design} != ${v.design}`);
      if (v.roof !== r.roof) e.push(`${r.slot}: roof ${r.roof} != ${v.roof}`);
    }
    if (seen.has(r.variation_id)) e.push(`duplicate street variation ${r.variation_id}`);
    seen.add(r.variation_id);
    if (r.roof in split) split[r.roof] += 1;
  }
  const w3 = s.find((r) => r.slot === "W3");
  if (w3?.variation_id !== "D1-v1") e.push(`W3 variation ${w3?.variation_id} != D1-v1`);
  if (split.blue !== 7 || split.terracotta !== 2 || split.slate !== 1)
    e.push(`street roofs ${split.blue}/${split.terracotta}/${split.slate} != 7/2/1`);
  return e;
}

// A4 plaster tints (P2 Task 2.2): exactly 4, each warm (R >= G >= B) and no channel above 240.
export function checkPlaster(manifest) {
  const t = manifest.plaster_tints;
  if (!Array.isArray(t) || t.length !== 4)
    return [`plaster_tints: ${t?.length} != 4`];
  return t.flatMap((h) => {
    const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
    const e = [];
    if (!(r >= g && g >= b)) e.push(`${h}: not R >= G >= B`);
    if (Math.max(r, g, b) > 240) e.push(`${h}: channel > 240`);
    return e;
  });
}

const load = () => JSON.parse(fs.readFileSync(MANIFEST_PATH, "utf8"));

test("kit_scale (owner 2026-11-19: world = design x 0.7) is a number in (0, 1] and is 0.7", () => {
  const s = load().kit_scale;
  assert.equal(typeof s, "number");
  assert.ok(s > 0 && s <= 1, `kit_scale ${s} not in (0, 1]`);
  assert.equal(s, 0.7);
});

test("live plaster tints pass A4; B > G and a channel of 241 go red", () => {
  const m = load();
  assert.deepEqual(checkPlaster(m), []);
  m.plaster_tints[1] = "D5A1C3";
  assert.deepEqual(checkPlaster(m), ["D5A1C3: not R >= G >= B"]);
  m.plaster_tints[1] = "F1E3C8";
  assert.deepEqual(checkPlaster(m), ["F1E3C8: channel > 240"]);
});

test("live M6 kit manifest has D1-D7 and passes A1 and A3", () => {
  const m = load();
  assert.deepEqual(
    m.designs.map((d) => d.id),
    ["D1", "D2", "D3", "D4", "D5", "D6", "D7"],
  );
  assert.deepEqual(checkProportion(m), []);
  assert.deepEqual(checkArches(m), []);
  assert.deepEqual(checkCounts(m), []);
});

test("A1 goes red when D2 is widened to 10.0 m", () => {
  const m = load();
  m.designs.find((d) => d.id === "D2").unit_widths_m = [10.0];
  assert.match(
    checkProportion(m).join("\n"),
    /D2: A1 ridge 12\.37 < 1\.3 x unit width 10/,
  );
});

test("ridge formula goes red when D1 roof drops 10 cm", () => {
  const m = load();
  m.designs.find((d) => d.id === "D1").ridge_m = 13.76;
  assert.match(checkProportion(m).join("\n"), /D1: ridge_m 13\.76 !=/);
});

test("scale goes red when a 2-storey eaves leaves its snap level", () => {
  const m = load();
  const d4 = m.designs.find((d) => d.id === "D4");
  d4.eaves_m = 7.85;
  d4.ridge_m = expectedRidge(7.85, 10, 0.15);
  assert.match(
    checkProportion(m).join("\n"),
    /D4: eaves 7\.85 not on the 7\.75 snap level/,
  );
});

test("secondary roof above the main ridge goes red", () => {
  const m = load();
  m.designs.find((d) => d.id === "D1").secondary_roofs[0].ridge_m = 14.5;
  assert.match(
    checkProportion(m).join("\n"),
    /D1 front cross-gable: ridge 14\.5 not below/,
  );
});

test("A3 goes red when a window gets an arched head", () => {
  const m = load();
  m.modules.find((x) => x.id === "frame_ground_rect").head = "arched";
  assert.deepEqual(checkArches(m), [
    "frame_ground_rect: A3 window has an arched head; only doors may",
  ]);
});

test("live manifest passes the roof split, snap, variation and street gates", () => {
  const m = load();
  assert.deepEqual(checkRoofSplit(m), []);
  assert.deepEqual(checkSnap(m), []);
  assert.deepEqual(checkVariations(m), []);
  assert.deepEqual(checkUnbuilt(m), []);
  assert.deepEqual(checkStreet(m), []);
});

test("unbuilt D1 rows cannot silently count as built, and bad street rows go red", () => {
  const m = load();
  m.unbuilt_variations.ids = ["D1-v2", "D1-v3"];
  assert.match(checkUnbuilt(m).join("\n"), /built variations 33 != 31/);
  delete m.unbuilt_variations;
  assert.match(checkUnbuilt(m).join("\n"), /unbuilt_variations \[\] !=/);
  const s = load();
  s.street[0].variation_id = "D4-v1";
  s.street[0].roof = "blue";
  assert.match(checkStreet(s).join("\n"), /duplicate street variation D4-v1/);
});

test("snap goes red when the manifest's own grid and levels move with a module (spec literals, not self-reference)", () => {
  const m = load();
  m.snap.grid_m = 2.0;
  m.snap.levels_m = [0, 3.0, 4.0, 4.25, 7.75];
  m.modules[4].level_m = 3.0;
  const e = checkSnap(m).join("\n");
  assert.match(e, /snap\.grid_m 2 != spec 2\.5/);
  assert.match(e, /snap\.levels_m .* != spec/);
  assert.match(e, /level_m 3 not a snap level/);
});

// negative test removed above -> covered by unbuilt_variations present check

test("count gate goes red for a phase key and for counts that are not 54 / 35", () => {
  const m = load();
  m.phase = "P0";
  m.modules = m.modules.slice(1);
  m.variations = m.variations.slice(1);
  assert.deepEqual(checkCounts(m), [
    'phase: "P0" (no exemption)',
    "modules: 53 != 54",
    "variations: 34 != 35",
  ]);
});

test("roof split goes red when one blue row turns terracotta", () => {
  const m = load();
  m.variations.find((r) => r.design === "D4" && r.roof === "blue").roof =
    "terracotta";
  assert.deepEqual(checkRoofSplit(m), [
    "roofs 15/17/3 != 16/16/3",
    "D4: roofs 2/3/0 != quota 3/2/0",
  ]);
});

test("snap goes red when one module origin moves 5 cm", () => {
  const m = load();
  m.modules[3].origin_m[0] += 0.05;
  assert.match(checkSnap(m).join("\n"), /off the 2\.5 m grid/);
  m.modules[3].origin_m[0] -= 0.05;
  m.modules[4].level_m = 3.0;
  assert.match(checkSnap(m).join("\n"), /level_m 3 not a snap level/);
});

test("variations go red for a duplicated seed, a wrong key set and a tint of 4", () => {
  const m = load();
  m.variations[7].seed = m.variations[6].seed;
  assert.deepEqual(checkVariations(m), [
    `duplicate seed ${m.variations[6].seed}`,
  ]);
  const n = load();
  delete n.variations[0].mirrored;
  n.variations[1].plaster_tint = 4;
  const e = checkVariations(n).join("\n");
  assert.match(e, /D1-v1: keys /);
  assert.match(e, /D1-v2: plaster_tint 4 not in 0-3/);
});
