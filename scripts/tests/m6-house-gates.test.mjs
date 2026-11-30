import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

const REPO_ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../..",
);
const DIR = path.join(REPO_ROOT, "game-client/assets/models/env/maro-bell");
const GLB = path.join(DIR, "maro_bell_m1_masterplan.glb");
const REPORT = path.join(DIR, "m6-kit/m6_gate_report.json");
const MANIFEST = path.join(DIR, "m6-kit/m6_kit_manifest.json");
const TEXTURES = path.join(DIR, "m6-kit/textures"); // P2b: external PNGs Godot loads by path
const sha256 = (file) =>
  crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
// The gates the builder writes (D1 gates + step_on_ground + plot_clearance + world_glb_matches_design). A missing or extra id goes red.
export const GATE_IDS = [
  "openings_real",
  "arch_segments_16",
  "door_height",
  "eaves_level",
  "ridge_band",
  "a1_ratio",
  "roof_top_plate_seam",
  "a2_brace_share",
  "a2_pattern_repeat",
  "a3_arch_only_doors",
  "foundation_below_terrain",
  "step_on_ground",
  "eaves_edge",
  "openings_layout",
  "shutter_layout",
  "balcony_balusters",
  "d1_tris_20000",
  "roof_tiles",
  "bevel_short_list",
  "offtrue_lines",
  "d1_prims_6",
  "f1_plaster",
  "f2_timber",
  "f3_roof_colour",
  "f5_foundation",
  "a4_plaster_tints",
  "uv_layout",
  "tex_budget",
  "uv_png_orient",
  "tx_timber",
  "tx_roof_tiles",
  "tx_stone_masonry",
  "tx_exposed_stone",
  "tx_plaster_stains",
  "tx_streaks",
  "tx_repairs",
  "tx_cracks",
  "tx_dirt",
  "ageing_visible",
  "glazing_bars",
  "flower_clusters",
  "door_hardware",
  "roof_verge_ridge",
  "roof_course_drift",
  "roof_junctions",
  "verge_closed",
  "openings_recessed",
  "plinth_continuous",
  "roof_edges_resolved",
  "kit_foot_damp",
  "kit_eaves_damp",
  "kit_plaster_tone",
  "kit_sill_stains",
  "kit_opening_cracks",
  "kit_scale_world",
  "plot_clearance",
  "world_glb_matches_design",
];
const BUDGET = { D1: { tris: 20000, prims: 6 } }; // spec "Budgets"; prims enforced from P2 Task 2.1 (merge_d1: 6 objects)

export function readGlbJson(buf) {
  if (buf.readUInt32LE(0) !== 0x46546c67) throw new Error("not a GLB (magic)");
  const len = buf.readUInt32LE(12);
  if (buf.readUInt32LE(16) !== 0x4e4f534a)
    throw new Error("first GLB chunk is not JSON");
  return JSON.parse(buf.subarray(20, 20 + len).toString("utf8"));
}

// Triangles and primitives (one primitive = one draw call before batching) of nodes whose name starts with prefix.
export function meshStats(gltf, prefix) {
  let tris = 0;
  let prims = 0;
  for (const n of gltf.nodes ?? []) {
    if (!n.name?.startsWith(prefix) || n.mesh === undefined) continue;
    for (const p of gltf.meshes[n.mesh].primitives) {
      prims += 1;
      const acc = gltf.accessors[p.indices ?? p.attributes.POSITION];
      tris += Math.floor(acc.count / 3);
    }
  }
  if (tris === 0)
    throw new Error(`no ${prefix}* triangles in the GLB (renamed nodes?)`);
  return { tris, prims };
}

// Primitives of nodes whose name starts with prefix that carry no vertex colour (P2 paints variation into COLOR_0).
export function vcolPrims(gltf, prefix) {
  const out = [];
  for (const n of gltf.nodes ?? []) {
    if (!n.name?.startsWith(prefix) || n.mesh === undefined) continue;
    gltf.meshes[n.mesh].primitives.forEach((p, i) => {
      if (p.attributes?.COLOR_0 === undefined) out.push(`${n.name}#${i}`);
    });
  }
  return out;
}

// Texture names whose PNG in dir is missing or differs (sha256) from the gate report's `textures` (P2b.1).
// The 5 maps Godot loads (MaroBellVerify.M6.cs M6TexFiles, m6_textures.py TEX_NAMES).
export const TEX_NAMES = [
  "m6_kit_basecolor.png",
  "m6_kit_normal.png",
  "m6_kit_orm.png",
  "m6_d1_detail.png",
  "m6_kit_detail.png",
];

export function texHashes(report, dir, names = TEX_NAMES) {
  const want = report.textures ?? {};
  if (Object.keys(want).length === 0) return ["report has no textures"];
  const keys = Object.keys(want).sort();
  if (JSON.stringify(keys) !== JSON.stringify([...names].sort()))
    return [
      `report textures ${keys.join(",")} != ${[...names].sort().join(",")}`,
    ];
  return Object.entries(want)
    .filter(([name, sha]) => {
      const file = path.join(dir, name);
      return !fs.existsSync(file) || sha256(file) !== sha;
    })
    .map(([name]) => name);
}

export function checkReport(
  report,
  glbSha,
  statsByHouse,
  { enforcePrims = false, manifestSha } = {},
) {
  const errors = [];
  if (manifestSha !== undefined && report.manifest_sha256 !== manifestSha)
    errors.push(
      `report is for another manifest (${report.manifest_sha256?.slice(0, 12)} != ${manifestSha.slice(0, 12)})`,
    );
  if (report.mutate) errors.push(`report built with --mutate ${report.mutate}`);
  if (report.allow_fail_export !== false)
    errors.push(
      "report has no allow_fail_export=false (failed-gate export possible)",
    );
  if (report.glb_sha256 !== glbSha)
    errors.push(
      `report is for another GLB (${report.glb_sha256?.slice(0, 12)} != ${glbSha.slice(0, 12)})`,
    );
  for (const [id, h] of Object.entries(report.houses ?? {})) {
    const ids = h.gates.map((g) => g.id);
    for (const want of GATE_IDS)
      if (!ids.includes(want)) errors.push(`${id}: gate ${want} missing`);
    for (const got of ids)
      if (!GATE_IDS.includes(got)) errors.push(`${id}: unexpected gate ${got}`);
    for (const g of h.gates)
      if (!g.ok) errors.push(`${id}: gate ${g.id} FAIL ${g.detail}`);
    const s = statsByHouse[id];
    const b = BUDGET[id];
    if (!s || !b) continue;
    if (s.tris > b.tris) errors.push(`${id}: ${s.tris} triangles > ${b.tris}`);
    if (enforcePrims && s.prims > b.prims)
      errors.push(`${id}: ${s.prims} draw calls > ${b.prims}`);
  }
  if (!report.houses?.D1) errors.push("report has no D1");
  return errors;
}

test("committed M6 gate report matches the committed GLB and manifest, all gates pass, D1 within budget", () => {
  const sha = sha256(GLB);
  const gltf = readGlbJson(fs.readFileSync(GLB));
  const report = JSON.parse(fs.readFileSync(REPORT, "utf8"));
  assert.deepEqual(
    checkReport(
      report,
      sha,
      { D1: meshStats(gltf, "M6_D1_") },
      { enforcePrims: true, manifestSha: sha256(MANIFEST) },
    ),
    [],
  );
  assert.deepEqual(vcolPrims(gltf, "M6_D1_"), []);
  assert.deepEqual(texHashes(report, TEXTURES), []);
});

test("a texture PNG that differs from the report by one byte goes red", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "m6tex-"));
  const file = path.join(dir, "m6_kit_orm.png");
  fs.writeFileSync(file, Buffer.from([1, 2, 3, 4]));
  const one = ["m6_kit_orm.png"];
  const report = { textures: { "m6_kit_orm.png": sha256(file) } };
  assert.deepEqual(texHashes(report, dir, one), []);
  fs.writeFileSync(file, Buffer.from([1, 2, 3, 5]));
  assert.deepEqual(texHashes(report, dir, one), ["m6_kit_orm.png"]);
  assert.deepEqual(texHashes({}, dir), ["report has no textures"]);
  // Fix B (Mb): a report that hashes only a subset (or an extra name) of the 4 maps is red, not a pass on what it lists
  assert.equal(texHashes(report, dir).length, 1);
  assert.match(
    texHashes(report, dir)[0],
    /^report textures m6_kit_orm.png != /,
  );
});

const okReport = {
  glb_sha256: "aa",
  manifest_sha256: "mm",
  mutate: null,
  allow_fail_export: false,
  houses: {
    D1: { gates: GATE_IDS.map((id) => ({ id, ok: true, detail: "" })) },
  },
};

test("stale report (GLB rebuilt, report not) goes red", () => {
  assert.match(
    checkReport(okReport, "bb", {}).join("\n"),
    /report is for another GLB/,
  );
});

test("a failed builder gate goes red", () => {
  const r = structuredClone(okReport);
  r.houses.D1.gates[0] = {
    id: "openings_real",
    ok: false,
    detail: "window W1 hit wall at 0.2 m",
  };
  assert.match(
    checkReport(r, "aa", {}).join("\n"),
    /D1: gate openings_real FAIL/,
  );
});

test("D1 over the triangle budget goes red; draw calls only when enforced", () => {
  assert.match(
    checkReport(okReport, "aa", { D1: { tris: 20001, prims: 1 } }).join("\n"),
    /20001 triangles > 20000/,
  );
  assert.deepEqual(
    checkReport(okReport, "aa", { D1: { tris: 100, prims: 9 } }),
    [],
  );
  assert.match(
    checkReport(
      okReport,
      "aa",
      { D1: { tris: 100, prims: 9 } },
      { enforcePrims: true },
    ).join("\n"),
    /9 draw calls > 6/,
  );
});

test("a missing or extra gate id goes red", () => {
  const miss = structuredClone(okReport);
  miss.houses.D1.gates.pop();
  assert.match(
    checkReport(miss, "aa", {}).join("\n"),
    /gate world_glb_matches_design missing/,
  );
  const extra = structuredClone(okReport);
  extra.houses.D1.gates.push({ id: "surprise", ok: true, detail: "" });
  assert.match(
    checkReport(extra, "aa", {}).join("\n"),
    /unexpected gate surprise/,
  );
});

test("readGlbJson rejects a non-GLB buffer", () => {
  assert.throws(() => readGlbJson(Buffer.alloc(32)), /not a GLB/);
});

test("manifest hash, --mutate and ALLOW_FAIL_EXPORT in the report go red", () => {
  assert.deepEqual(checkReport(okReport, "aa", {}, { manifestSha: "mm" }), []);
  assert.match(
    checkReport(okReport, "aa", {}, { manifestSha: "nn" }).join("\n"),
    /another manifest/,
  );
  assert.match(
    checkReport({ ...okReport, mutate: "scale_1_2" }, "aa", {}).join("\n"),
    /--mutate scale_1_2/,
  );
  assert.match(
    checkReport({ ...okReport, allow_fail_export: true }, "aa", {}).join("\n"),
    /allow_fail_export/,
  );
});

test("meshStats fails when no M6_D1_ triangles are found", () => {
  assert.throws(
    () => meshStats({ nodes: [], meshes: [] }, "M6_D1_"),
    /no M6_D1_\* triangles/,
  );
});

test("an M6_D1_ primitive without COLOR_0 goes red", () => {
  const gltf = {
    nodes: [
      { name: "M6_D1_Opaque", mesh: 0 },
      { name: "M1_Other", mesh: 1 },
    ],
    meshes: [
      {
        primitives: [
          { attributes: { POSITION: 0, COLOR_0: 1 } },
          { attributes: { POSITION: 0 } },
        ],
      },
      { primitives: [{ attributes: { POSITION: 0 } }] },
    ],
  };
  assert.deepEqual(vcolPrims(gltf, "M6_D1_"), ["M6_D1_Opaque#1"]);
});
