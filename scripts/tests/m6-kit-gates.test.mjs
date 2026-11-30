import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { GATE_IDS as HERO_GATE_IDS, meshStats, readGlbJson } from "./m6-house-gates.test.mjs";

// F-234 P3 Task 3.9: the kit report (m6_kit_report.json) is bound by sha256 to the committed kit, sheet and lineup GLBs
// and the manifest; every kit house passed its gates; budgets (spec "Budgets") hold on the committed bytes.
const REPO_ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../..",
);
const DIR = path.join(
  REPO_ROOT,
  "game-client/assets/models/env/maro-bell/m6-kit",
);
const FILES = {
  kit: path.join(DIR, "m6_kit.glb"),
  sheet: path.join(DIR, "m6_kit_sheet.glb"),
  lineup: path.join(DIR, "m6_lineup.glb"),
  manifest: path.join(DIR, "m6_kit_manifest.json"),
};
const REPORT = path.join(DIR, "m6_kit_report.json");
const sha256 = (buf) => crypto.createHash("sha256").update(buf).digest("hex");

// Frozen generic gate ids of every kit variation (lane contract section 6, m6_core.DESIGN_GATE_IDS) + each design's own.
export const KIT_GATE_IDS = [
  "openings_real",
  "openings_recessed",
  "eaves_level",
  "ridge_band",
  "a1_ratio",
  "a2_brace_share",
  "a2_pattern_repeat",
  "a3_arch_only_doors",
  "a4_plaster_tints",
  "a5_roof_feature",
  "module_seams",
  "foundation_below_terrain",
  "plinth_continuous",
  "upper_wall_dressed",
  "verge_closed",
  "roof_edges_resolved",
  "house_tris_12000",
  "house_prims_4",
  "kit_normals_outward",
  "kit_foot_damp",
  "kit_eaves_damp",
  "kit_plaster_tone",
  "kit_bay_tint_soft",
  "kit_no_masonry_patch",
  "kit_roof_patches",
  "kit_bands_mid",
  "kit_sill_stains",
  "kit_age_variety",
  "kit_opening_cracks",
  "kit_repairs",
  "kit_uv1_layout",
  "kit_stone_tone",
  "kit_roof_relief",
  "kit_scale_world",
  "world_glb_matches_design",
];
export const OWN_GATE_IDS = {
  D2: ["d2_street_gable"],
  D3: ["d3_one_storey", "d4_shopfront", "sign_clearance"],
  D4: ["d4_shopfront", "sign_clearance"],
  D5: ["d5_wing_valley"],
  D6: ["d6_no_timber"],
  D7: ["d7_party_wall"],
};
// Kit-level gates (m6_core.kit_main / kit_houses_main) and per-design gates (DESIGN_LEVEL_GATE_IDS), pinned like KIT_GATE_IDS.
export const KIT_LEVEL_GATE_IDS = [
  "module_snap",
  "module_seams",
  "kit_budget",
  "kit_house_budget",
  "design_pair_distinct",
];
export const DESIGN_LEVEL_GATE_IDS = ["roof_quota", "design_tris_target", "variation_distinct"];
const D1_KIT_GATE_IDS = HERO_GATE_IDS.filter((id) => id !== "plot_clearance");
const KIT_DESIGNS = ["D2", "D3", "D4", "D5", "D6", "D7"];
const HOUSE = { tris: 12000, prims: 4, meanTris: 9000 };
const D1_HOUSE = { tris: 20000, prims: 6 };
const KIT = { tris: 60000, mb: 15 };
const COMPRESSION = [
  "KHR_draco_mesh_compression",
  "EXT_meshopt_compression",
  "KHR_mesh_quantization",
];
const REUSE = ["M6_D2v1_", "M6_D2v1r_"]; // the lineup's second D2-v1 node reuses the first one's meshes

const nodeMeshes = (gltf, prefix) =>
  (gltf.nodes ?? [])
    .filter((n) => n.name?.startsWith(prefix) && n.mesh !== undefined)
    .map((n) => [n.name.slice(prefix.length), n.mesh]);

// bufs: {kit, sheet, lineup, manifest} file bytes. Returns a list of errors (empty = green).
export function checkKitReport(report, bufs) {
  const errors = [];
  for (const [k, key] of [
    ["kit", "kit_glb_sha256"],
    ["sheet", "sheet_glb_sha256"],
    ["lineup", "lineup_glb_sha256"],
    ["manifest", "manifest_sha256"],
  ])
    if (report[key] !== sha256(bufs[k]))
      errors.push(
        `${key} ${report[key]?.slice(0, 12)} != ${k} file ${sha256(bufs[k]).slice(0, 12)}`,
      );
  const manifest = JSON.parse(bufs.manifest.toString("utf8"));
  const unbuilt = new Set(manifest.unbuilt_variations?.ids ?? []);
  const want = manifest.variations.filter((v) => !unbuilt.has(v.id)).map((v) => v.id);
  const got = Object.keys(report.houses ?? {});
  if (got.sort().join(",") !== [...want].sort().join(","))
    errors.push(
      `report houses ${got.length} != the manifest's ${want.length} variations`,
    );
  const lineup = readGlbJson(bufs.lineup);
  const tris = [];
  for (const [id, h] of Object.entries(report.houses ?? {})) {
    const d = id.split("-")[0];
    const ids = h.gates.map((g) => g.id).sort();
    const pinned = (
      d === "D1"
        ? [...D1_KIT_GATE_IDS]
        : [...KIT_GATE_IDS, ...(OWN_GATE_IDS[d] ?? [])]
    ).sort();
    if (ids.join(",") !== pinned.join(","))
      errors.push(
        `${id}: gate ids differ from the pinned list (${ids.length} vs ${pinned.length})`,
      );
    for (const g of h.gates)
      if (!g.ok) errors.push(`${id}: gate ${g.id} FAIL ${g.detail}`);
    const cap = d === "D1" ? D1_HOUSE : HOUSE;
    if (h.tris > cap.tris)
      errors.push(`${id}: ${h.tris} triangles > ${cap.tris}`);
    if (h.prims > cap.prims)
      errors.push(`${id}: ${h.prims} primitives > ${cap.prims}`);
    if (d !== "D1") tris.push(h.tris);
    if (id.endsWith("-v1")) {
      const prefix = d === "D1" ? "M6_D1_" : `M6_${id.replace("-", "")}_`;
      const s = meshStats(lineup, prefix);
      if (s.tris !== h.tris || s.prims !== h.prims)
        errors.push(
          `${id}: lineup GLB ${s.tris} tris / ${s.prims} prims != report ${h.tris} / ${h.prims}`,
        );
    }
  }
  const mean = tris.reduce((a, b) => a + b, 0) / Math.max(tris.length, 1);
  if (mean > HOUSE.meanTris)
    errors.push(`mean house triangles ${mean.toFixed(0)} > ${HOUSE.meanTris}`);
  const pin = (what, got, want) =>
    got.join(",") !== want.join(",") &&
    errors.push(`${what} ${got.join(",")} != pinned ${want.join(",")}`);
  pin(
    "kit gate ids",
    (report.kit_gates ?? []).map((g) => g.id),
    KIT_LEVEL_GATE_IDS,
  );
  pin("report designs", Object.keys(report.designs ?? {}).sort(), KIT_DESIGNS);
  for (const [d, v] of Object.entries(report.designs ?? {})) {
    pin(
      `${d} design gate ids`,
      v.gates.map((g) => g.id).sort(),
      [...DESIGN_LEVEL_GATE_IDS].sort(),
    );
    for (const g of v.gates)
      if (!g.ok) errors.push(`${d}: design gate ${g.id} FAIL ${g.detail}`);
  }
  for (const g of report.kit_gates ?? [])
    if (!g.ok) errors.push(`kit gate ${g.id} FAIL ${g.detail}`);
  const kit = readGlbJson(bufs.kit);
  const kt = meshStats(kit, "M6K_").tris;
  const rt = Object.values(report.modules ?? {}).reduce(
    (a, m) => a + m.tris,
    0,
  );
  if (Object.keys(report.modules ?? {}).length !== 54)
    errors.push(
      `report modules ${Object.keys(report.modules ?? {}).length} != 54`,
    );
  if (kt !== rt) errors.push(`kit GLB ${kt} tris != report modules ${rt}`);
  if (kt > KIT.tris) errors.push(`kit ${kt} triangles > ${KIT.tris}`);
  if (bufs.kit.length / 1e6 > KIT.mb)
    errors.push(
      `m6_kit.glb ${(bufs.kit.length / 1e6).toFixed(2)} MB > ${KIT.mb}`,
    );
  for (const [k, g] of [
    ["kit", kit],
    ["sheet", readGlbJson(bufs.sheet)],
    ["lineup", lineup],
  ]) {
    const ext = (g.extensionsUsed ?? []).filter((e) => COMPRESSION.includes(e));
    if (ext.length) errors.push(`${k} GLB not plain: ${ext.join(",")}`);
  }
  return [...errors, ...checkMeshReuse(lineup)];
}

// glTF mesh reuse (spec assumption, Godot check in Task 3.10): both D2-v1 nodes point at the same mesh indices.
export function checkMeshReuse(lineup) {
  const [a, b] = REUSE.map((p) => nodeMeshes(lineup, p));
  return a.length === 0 || JSON.stringify(a) !== JSON.stringify(b)
    ? [
        `lineup ${REUSE[1]}* nodes do not reuse the ${REUSE[0]}* meshes (${JSON.stringify(a)} vs ${JSON.stringify(b)})`,
      ]
    : [];
}

const loadAll = () => ({
  report: JSON.parse(fs.readFileSync(REPORT, "utf8")),
  bufs: Object.fromEntries(
    Object.entries(FILES).map(([k, f]) => [k, fs.readFileSync(f)]),
  ),
});

test("committed kit report matches the committed kit, sheet and lineup GLBs and the manifest; every house green and in budget", () => {
  const { report, bufs } = loadAll();
  assert.deepEqual(checkKitReport(report, bufs), []);
});

test("a byte flipped in the lineup GLB goes red", () => {
  const { report, bufs } = loadAll();
  const lineup = Buffer.from(bufs.lineup);
  lineup[lineup.length - 1] ^= 0xff;
  assert.match(
    checkKitReport(report, { ...bufs, lineup }).join("\n"),
    /^lineup_glb_sha256 /,
  );
});

test("a dropped gate id goes red", () => {
  const { report, bufs } = loadAll();
  report.houses["D5-v3"].gates = report.houses["D5-v3"].gates.filter(
    (g) => g.id !== "kit_roof_patches",
  );
  assert.deepEqual(checkKitReport(report, bufs), [
    "D5-v3: gate ids differ from the pinned list (35 vs 36)",
  ]);
});

test("a builder that stops emitting a kit-level or a design-level gate goes red", () => {
  const { report, bufs } = loadAll();
  report.kit_gates = report.kit_gates.filter((g) => g.id !== "module_seams");
  report.designs.D4.gates = report.designs.D4.gates.filter(
    (g) => g.id !== "design_tris_target",
  );
  assert.deepEqual(checkKitReport(report, bufs), [
    "kit gate ids module_snap,kit_budget,kit_house_budget,design_pair_distinct != pinned module_snap,module_seams,kit_budget,kit_house_budget,design_pair_distinct",
    "D4 design gate ids roof_quota,variation_distinct != pinned design_tris_target,roof_quota,variation_distinct",
  ]);
});

test("a house at 12,001 triangles goes red", () => {
  const { report, bufs } = loadAll();
  report.houses["D7-v3"].tris = 12001;
  assert.deepEqual(checkKitReport(report, bufs), [
    "D7-v3: 12001 triangles > 12000",
  ]);
});

test("lineup triangles that disagree with the report and a lost mesh reuse go red", () => {
  const { report, bufs } = loadAll();
  report.houses["D2-v1"].tris -= 1;
  assert.match(
    checkKitReport(report, bufs).join("\n"),
    /D2-v1: lineup GLB \d+ tris \/ 4 prims != report/,
  );
  const lineup = readGlbJson(bufs.lineup);
  assert.deepEqual(checkMeshReuse(lineup), []);
  const n = lineup.nodes.find((x) => x.name === "M6_D2v1r_Opaque");
  n.mesh = lineup.meshes.length; // a deep copy would get its own mesh index
  assert.equal(checkMeshReuse(lineup).length, 1);
});
