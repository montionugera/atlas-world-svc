import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { meshStats, readGlbJson } from "./m6-house-gates.test.mjs";

const REPO_ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../..",
);
const DIR = path.join(REPO_ROOT, "game-client/assets/models/env/maro-bell");
const M6_DIR = path.join(DIR, "m6-kit");
const GLB_PATH = path.join(DIR, "maro_bell_m1_masterplan.glb");
const MANIFEST_PATH = path.join(M6_DIR, "m6_kit_manifest.json");
const GATE_REPORT_PATH = path.join(M6_DIR, "m6_gate_report.json");
const KIT_REPORT_PATH = path.join(M6_DIR, "m6_kit_report.json");
const STREET_LAYOUT_PATH = path.join(M6_DIR, "m6_street_layout.json");

const sha256 = (buf) => crypto.createHash("sha256").update(buf).digest("hex");

export const STREET_GATE_IDS = [
  "street_clearance",
  "street_build_line",
  "street_passages",
  "street_density",
  "street_terrain",
  "street_variety",
  "street_roof_split",
  "street_gables",
  "street_budget",
];

function mergedIntervalCoverage(spans, lo, hi) {
  const clipped = spans
    .map(([a, b]) => [Math.max(lo, a), Math.min(hi, b)])
    .filter(([a, b]) => b > a)
    .sort((x, y) => x[0] - y[0]);
  if (clipped.length === 0) return 0;
  let total = 0;
  let [curA, curB] = clipped[0];
  for (const [a, b] of clipped.slice(1)) {
    if (a <= curB) {
      curB = Math.max(curB, b);
    } else {
      total += curB - curA;
      [curA, curB] = [a, b];
    }
  }
  return total + (curB - curA);
}

function localNodeMat(n) {
  if (n.matrix) return n.matrix;
  const [tx, ty, tz] = n.translation ?? [0, 0, 0];
  const [qx, qy, qz, qw] = n.rotation ?? [0, 0, 0, 1];
  const [sx, sy, sz] = n.scale ?? [1, 1, 1];
  const x2 = qx + qx,
    y2 = qy + qy,
    z2 = qz + qz;
  const xx = qx * x2,
    xy = qx * y2,
    xz = qx * z2;
  const yy = qy * y2,
    yz = qy * z2,
    zz = qz * z2;
  const wx = qw * x2,
    wy = qw * y2,
    wz = qw * z2;
  return [
    (1 - (yy + zz)) * sx,
    (xy + wz) * sx,
    (xz - wy) * sx,
    0,
    (xy - wz) * sy,
    (1 - (xx + zz)) * sy,
    (yz + wx) * sy,
    0,
    (xz + wy) * sz,
    (yz - wx) * sz,
    (1 - (xx + yy)) * sz,
    0,
    tx,
    ty,
    tz,
    1,
  ];
}

function mulMat4(a, b) {
  const o = new Array(16).fill(0);
  for (let c = 0; c < 4; c += 1) {
    for (let r = 0; r < 4; r += 1) {
      let s = 0;
      for (let k = 0; k < 4; k += 1) s += a[k * 4 + r] * b[c * 4 + k];
      o[c * 4 + r] = s;
    }
  }
  return o;
}

/**
 * Compute world X bounds (Blender X == glTF X) for nodes matching prefix.
 * Resolves full glTF parent->child TRS/matrix transforms across all 8 local AABB corners.
 */
export function nodeWorldXAabb(gltf, prefix) {
  const nodes = gltf.nodes ?? [];
  const parent = new Map();
  nodes.forEach((n, idx) => {
    for (const ch of n.children ?? []) parent.set(ch, idx);
  });
  const worldCache = new Map();
  const worldMat = (idx) => {
    if (worldCache.has(idx)) return worldCache.get(idx);
    const l = localNodeMat(nodes[idx]);
    const p = parent.get(idx);
    const w = p !== undefined ? mulMat4(worldMat(p), l) : l;
    worldCache.set(idx, w);
    return w;
  };
  let minX = Infinity;
  let maxX = -Infinity;
  let found = 0;
  nodes.forEach((n, idx) => {
    if (!n.name?.startsWith(prefix) || n.mesh === undefined) return;
    found += 1;
    const m = worldMat(idx);
    for (const p of gltf.meshes[n.mesh].primitives) {
      const acc = gltf.accessors[p.attributes.POSITION];
      if (!acc?.min || !acc?.max) continue;
      for (const cx of [acc.min[0], acc.max[0]]) {
        for (const cy of [acc.min[1], acc.max[1]]) {
          for (const cz of [acc.min[2], acc.max[2]]) {
            const wx = m[0] * cx + m[4] * cy + m[8] * cz + m[12];
            minX = Math.min(minX, wx);
            maxX = Math.max(maxX, wx);
          }
        }
      }
    }
  });
  if (found === 0 || !Number.isFinite(minX)) {
    throw new Error(`no positioned ${prefix}* nodes found in GLB`);
  }
  return [minX, maxX];
}

export function checkStreetLayout(layout, manifest, measuredHouses = null) {
  const errors = [];
  const plots = layout.plots ?? [];
  if (plots.length !== 10) {
    errors.push(`plots count ${plots.length} != 10`);
  }
  const vmap = new Map((manifest.variations ?? []).map((v) => [v.id, v]));
  const ids = plots.map((p) => p.variation_id);
  if (new Set(ids).size !== plots.length) {
    errors.push(`duplicate variation_id in street plots: ${ids.join(", ")}`);
  }

  // Build line + recesses
  for (const p of plots) {
    const recess = Math.abs(p.front_x) - 12.5;
    if (recess < -1e-6 || recess > 0.5 + 1e-6) {
      errors.push(`${p.slot}: recess ${recess.toFixed(3)} outside [0, 0.5]`);
    }
    const v = vmap.get(p.variation_id);
    if (!v) {
      errors.push(`${p.slot}: unknown variation ${p.variation_id}`);
    } else if (v.roof !== p.roof) {
      errors.push(`${p.slot}: roof ${p.roof} != manifest ${v.roof}`);
    }
  }

  // Passages + core lengths + neighbouring distinctness
  const [gapLo, gapHi] = layout.budgets.passage_gap_m;
  for (const side of ["W", "E"]) {
    const sp = plots
      .filter((p) => p.side === side)
      .sort((a, b) => a.y0 - b.y0);
    if (sp.length !== 5) {
      errors.push(`${side}: ${sp.length} houses != 5`);
      continue;
    }
    const coreLen = Number((sp[4].y1 - sp[0].y0).toFixed(4));
    const wantCore = side === "W" ? 32.0 : 35.5;
    if (Math.abs(coreLen - wantCore) > 0.05) {
      errors.push(`${side}: core length ${coreLen} != ${wantCore}`);
    }
    for (let i = 0; i < sp.length - 1; i += 1) {
      const a = sp[i];
      const b = sp[i + 1];
      const gap = Number((b.y0 - a.y1).toFixed(4));
      if (gap < gapLo - 1e-6 || gap > gapHi + 1e-6) {
        errors.push(
          `${a.slot}-${b.slot}: passage gap ${gap} outside [${gapLo}, ${gapHi}]`,
        );
      }
      if (a.variation_id === b.variation_id || a.design === b.design) {
        errors.push(
          `${a.slot}-${b.slot}: twin/same-design neighbours (${a.variation_id}, ${b.variation_id})`,
        );
      }
    }
    const gables = sp.reduce((acc, p) => acc + (p.street_gables ?? 0), 0);
    if (gables < layout.budgets.gables_min_per_side) {
      errors.push(
        `${side}: street gables ${gables} < ${layout.budgets.gables_min_per_side}`,
      );
    }
  }

  // Four end setbacks >= 70% coverage
  const covMin = layout.budgets.end_setback_min_coverage;
  const endSetbacks = layout.end_setbacks ?? [];
  if (endSetbacks.length !== 4) {
    errors.push(`end_setbacks count ${endSetbacks.length} != 4`);
  }
  for (const sb of endSetbacks) {
    const spans = (sb.elements ?? []).map((e) => e.y);
    const cov = mergedIntervalCoverage(spans, sb.y0, sb.y1);
    const ratio = cov / sb.length_m;
    if (ratio < covMin - 1e-6) {
      errors.push(
        `end_setback ${sb.id}: coverage ${(ratio * 100).toFixed(1)}% < ${covMin * 100}%`,
      );
    }
  }

  // Roof split 7 / 2 / 1 + D1 blue
  const split = { blue: 0, terracotta: 0, slate: 0 };
  for (const p of plots) split[p.roof] = (split[p.roof] ?? 0) + 1;
  const want = layout.budgets.roof_split;
  if (
    split.blue !== want.blue ||
    split.terracotta !== want.terracotta ||
    split.slate !== want.slate
  ) {
    errors.push(
      `roof split ${split.blue}/${split.terracotta}/${split.slate} != ${want.blue}/${want.terracotta}/${want.slate}`,
    );
  }
  const d1 = plots.find((p) => p.design === "D1");
  if (!d1 || d1.roof !== "blue") {
    errors.push("D1 must be present on the street with a blue roof");
  }

  // Dressing clearances + budget
  const [roadLo, roadHi] = layout.road_x;
  const allDressing = [
    ...endSetbacks.flatMap((sb) => sb.elements ?? []),
    ...(layout.street_dressing?.frontage_items ?? []),
    ...(layout.street_dressing?.passage_markers ?? []),
  ];
  for (const d of allDressing) {
    if (d.x[1] > roadLo + 1e-6 && d.x[0] < roadHi - 1e-6) {
      errors.push(`dressing ${d.name ?? d.passage} enters road x -8..+8`);
    }
  }
  const dressingPrims = (layout.street_dressing?.primitives ?? []).length;
  if (dressingPrims > layout.budgets.dressing_prims_cap) {
    errors.push(
      `dressing prims ${dressingPrims} > ${layout.budgets.dressing_prims_cap}`,
    );
  }

  // Total triangle & primitive budget using measured house stats when supplied
  let houseTris = 0;
  let housePrims = 0;
  for (const p of plots) {
    const m = measuredHouses?.[p.variation_id];
    houseTris += m?.tris ?? p.tris_est;
    housePrims += m?.prims ?? p.prims_est;
  }
  const dressingTris = allDressing.reduce((a, d) => a + (d.tris ?? 0), 0);
  const totalTris = houseTris + dressingTris;
  const totalPrims = housePrims + dressingPrims;
  if (totalTris > layout.budgets.street_tris_cap) {
    errors.push(`street tris ${totalTris} > ${layout.budgets.street_tris_cap}`);
  }
  if (totalPrims > layout.budgets.street_prims_cap) {
    errors.push(
      `street prims ${totalPrims} > ${layout.budgets.street_prims_cap}`,
    );
  }
  return errors;
}

export function checkStreetGlbAndReport({ layout, manifest, report, gltf, glbSha }) {
  const errors = [];
  if (report.glb_sha256 !== glbSha) {
    errors.push(`report glb_sha256 mismatch`);
  }
  const streetRep = report.street;
  if (!streetRep) {
    errors.push("report missing street section");
    return errors;
  }
  const gotIds = (streetRep.gates ?? []).map((g) => g.id).sort();
  const wantIds = [...STREET_GATE_IDS].sort();
  if (gotIds.join(",") !== wantIds.join(",")) {
    errors.push(`street gate ids ${gotIds.join(",")} != ${wantIds.join(",")}`);
  }
  for (const g of streetRep.gates ?? []) {
    if (!g.ok) errors.push(`street gate ${g.id} FAIL: ${g.detail}`);
  }

  // GLB nodes for 10 houses + M6_StreetDressing_
  const streetRows = manifest.street ?? layout.plots;
  let totalTris = 0;
  let totalPrims = 0;
  for (const row of streetRows) {
    const prefix = row.node_prefix ?? (row.design === "D1" ? "M6_D1_" : `M6_${row.slot}_`);
    const s = meshStats(gltf, prefix);
    totalTris += s.tris;
    totalPrims += s.prims;
    const [x0, x1] = nodeWorldXAabb(gltf, prefix);
    if (x1 > -8.0 + 1e-6 && x0 < 8.0 - 1e-6) {
      errors.push(`${prefix} vertices enter road x -8..+8 (${x0.toFixed(2)}..${x1.toFixed(2)})`);
    }
  }
  const ds = meshStats(gltf, "M6_StreetDressing_");
  if (ds.prims > 6) {
    errors.push(`M6_StreetDressing_ prims ${ds.prims} > 6`);
  }
  totalTris += ds.tris;
  totalPrims += ds.prims;
  if (totalTris > 110000) {
    errors.push(`street GLB tris ${totalTris} > 110000`);
  }
  if (totalPrims > 48) {
    errors.push(`street GLB prims ${totalPrims} > 48`);
  }

  // Check manifest rows roof split + distinctness + layout sync
  const split = { blue: 0, terracotta: 0, slate: 0 };
  const plotBySlot = new Map((layout.plots ?? []).map((p) => [p.slot, p]));
  for (const row of streetRows) {
    split[row.roof] = (split[row.roof] ?? 0) + 1;
    if (manifest.street) {
      const lp = plotBySlot.get(row.slot);
      if (!lp || lp.variation_id !== row.variation_id || lp.roof !== row.roof) {
        errors.push(`manifest.street ${row.slot} out of sync with m6_street_layout.json`);
      }
    }
  }
  if (split.blue !== 7 || split.terracotta !== 2 || split.slate !== 1) {
    errors.push(`manifest street roof split ${split.blue}/${split.terracotta}/${split.slate} != 7/2/1`);
  }
  const vids = streetRows.map((r) => r.variation_id);
  if (new Set(vids).size !== 10) {
    errors.push(`manifest street variations not 10 distinct`);
  }
  for (const side of ["W", "E"]) {
    const sp = streetRows
      .filter((r) => r.side === side)
      .sort((a, b) => a.y0 - b.y0);
    for (let i = 0; i < sp.length - 1; i += 1) {
      if (sp[i].variation_id === sp[i + 1].variation_id) {
        errors.push(`adjacent identical variations: ${sp[i].slot} & ${sp[i + 1].slot}`);
      }
    }
  }
  return errors;
}

function makeSyntheticStreetFixture(layout) {
  const nodes = [];
  const meshes = [];
  const accessors = [];
  const addObj = (name, x0, x1, prims, trisPerPrim) => {
    const primList = [];
    for (let k = 0; k < prims; k += 1) {
      const posIdx = accessors.length;
      accessors.push({ count: trisPerPrim * 3, min: [x0, 8, 90], max: [x1, 15, 95] });
      primList.push({ attributes: { POSITION: posIdx } });
    }
    const meshIdx = meshes.length;
    meshes.push({ primitives: primList });
    nodes.push({ name, mesh: meshIdx, translation: [0, 0, 0] });
  };
  for (const p of layout.plots) {
    const prefix = p.design === "D1" ? "M6_D1_" : `M6_${p.slot}_`;
    const x0 = Math.min(p.front_x, p.back_x);
    const x1 = Math.max(p.front_x, p.back_x);
    addObj(`${prefix}Opaque`, x0, x1, p.prims_est, Math.floor(p.tris_est / p.prims_est));
  }
  addObj("M6_StreetDressing_Opaque", -12.3, -10.6, 1, 2400);
  addObj("M6_StreetDressing_Canvas", 10.6, 12.3, 1, 1200);
  const gltf = { nodes, meshes, accessors };
  const glbSha = "deadbeef";
  const report = {
    glb_sha256: glbSha,
    street: {
      gates: STREET_GATE_IDS.map((id) => ({ id, ok: true, detail: "pass" })),
    },
  };
  return { gltf, glbSha, report };
}

test("live street layout passes compact core, passages, setbacks >= 70%, 7/2/1 roof split, variety, and budget against measured kit counts", () => {
  const layout = JSON.parse(fs.readFileSync(STREET_LAYOUT_PATH, "utf8"));
  const manifest = JSON.parse(fs.readFileSync(MANIFEST_PATH, "utf8"));
  const kitRep = JSON.parse(fs.readFileSync(KIT_REPORT_PATH, "utf8"));
  const gateRep = JSON.parse(fs.readFileSync(GATE_REPORT_PATH, "utf8"));
  const measured = {
    ...kitRep.houses,
    "D1-v1": { tris: gateRep.houses.D1.tris, prims: gateRep.houses.D1.prims },
  };
  assert.deepEqual(checkStreetLayout(layout, manifest, measured), []);
  // When post-4.1c/4.2 town export adds report.street + manifest.street, verify the live town GLB too.
  if (gateRep.street || manifest.street) {
    const buf = fs.readFileSync(GLB_PATH);
    assert.deepEqual(
      checkStreetGlbAndReport({
        layout,
        manifest,
        report: gateRep,
        gltf: readGlbJson(buf),
        glbSha: sha256(buf),
      }),
      [],
    );
  }
});

test("in-test mutations: drop house (street_drop_house) and drop end setback (street_drop_end) go red", () => {
  const layout = JSON.parse(fs.readFileSync(STREET_LAYOUT_PATH, "utf8"));
  const manifest = JSON.parse(fs.readFileSync(MANIFEST_PATH, "utf8"));

  const dropHouse = structuredClone(layout);
  dropHouse.plots = dropHouse.plots.filter((p) => p.slot !== "W4");
  const eHouse = checkStreetLayout(dropHouse, manifest).join("\n");
  assert.match(eHouse, /W: 4 houses != 5/);

  const dropEnd = structuredClone(layout);
  dropEnd.end_setbacks.find((s) => s.id === "SE").elements = [];
  const eEnd = checkStreetLayout(dropEnd, manifest).join("\n");
  assert.match(eEnd, /end_setback SE: coverage 0\.0% < 70%/);
});

test("in-test mutations on GLB + manifest: road intrusion, twin neighbours, blue roof swap, and > 48 prims go red", () => {
  const layout = JSON.parse(fs.readFileSync(STREET_LAYOUT_PATH, "utf8"));
  const manifest = JSON.parse(fs.readFileSync(MANIFEST_PATH, "utf8"));
  const { gltf, glbSha, report } = makeSyntheticStreetFixture(layout);
  assert.deepEqual(
    checkStreetGlbAndReport({ layout, manifest, report, gltf, glbSha }),
    [],
  );

  // 1. House node translated 1 m into the road (E2 front_x 12.8 -> 7.8)
  const gRoad = structuredClone(gltf);
  gRoad.nodes.find((n) => n.name === "M6_E2_Opaque").translation[0] = -5.0;
  assert.match(
    checkStreetGlbAndReport({ layout, manifest, report, gltf: gRoad, glbSha }).join("\n"),
    /M6_E2_ vertices enter road x -8\.\.\+8/,
  );

  // 2. Two identical neighbours (W2 takes W1's variation)
  const lTwin = structuredClone(layout);
  const mTwin = structuredClone(manifest);
  const w1Var = lTwin.plots.find((p) => p.slot === "W1").variation_id;
  lTwin.plots.find((p) => p.slot === "W2").variation_id = w1Var;
  if (mTwin.street) mTwin.street.find((r) => r.slot === "W2").variation_id = w1Var;
  assert.match(
    checkStreetGlbAndReport({ layout: lTwin, manifest: mTwin, report, gltf, glbSha }).join("\n"),
    /manifest street variations not 10 distinct/,
  );

  // 3. One blue roof swapped to terracotta
  const lSwap = structuredClone(layout);
  const mSwap = structuredClone(manifest);
  lSwap.plots.find((p) => p.slot === "W1").roof = "terracotta";
  if (mSwap.street) mSwap.street.find((r) => r.slot === "W1").roof = "terracotta";
  assert.match(
    checkStreetGlbAndReport({ layout: lSwap, manifest: mSwap, report, gltf, glbSha }).join("\n"),
    /manifest street roof split 6\/3\/1 != 7\/2\/1/,
  );

  // 4. Extra primitives past 48 (40 -> 49, and dressing > 6)
  const gPrims = structuredClone(gltf);
  const dIdx = gPrims.nodes.find((n) => n.name === "M6_StreetDressing_Opaque").mesh;
  for (let i = 0; i < 9; i += 1) {
    gPrims.meshes[dIdx].primitives.push({ attributes: { POSITION: 0 } });
  }
  const ePrims = checkStreetGlbAndReport({ layout, manifest, report, gltf: gPrims, glbSha }).join("\n");
  assert.match(ePrims, /M6_StreetDressing_ prims 11 > 6/);
  assert.match(ePrims, /street GLB prims 49 > 48/);
});
