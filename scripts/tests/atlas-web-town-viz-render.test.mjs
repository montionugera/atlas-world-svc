import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const SRC = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../atlas_world_web/frontend/09_town_map_visualizer.js",
);

const load = () => {
  const copied = [];
  const ctx = {
    escapeHtml: (s) => String(s),
    renderEvidenceBlock: () => "",
    evidenceForRef: () => ({}),
    navigator: { clipboard: { writeText: async (t) => copied.push(t) } },
    document: {
      getElementById: () => null,
      createElement: () => ({ id: "", textContent: "" }),
      head: { appendChild: () => {} },
    },
    copied,
  };
  vm.createContext(ctx);
  vm.runInContext(
    `${readFileSync(SRC, "utf8")}\nthis.TOWN_VIZ_STATE = TOWN_VIZ_STATE;`,
    ctx,
  );
  return ctx;
};

const stairSpec = (extra) => ({
  stairs: [
    { id: "s", x_bot: 0, z_bot: 0, x_top: 10, z_top: 0, y_bot: 1, y_top: 3, width: 4, ...extra },
  ],
});

test("ramps draw no treads and no step count", () => {
  const viz = load();
  const ramp = viz.renderTownVizStairs(stairSpec({ kind: "ramp" }));
  assert.equal((ramp.match(/<line /g) || []).length, 1);
  assert.doesNotMatch(ramp, /steps/);
  const stair = viz.renderTownVizStairs(stairSpec({ kind: "stair", steps: 7 }));
  assert.match(stair, /7 steps/);
  assert.equal((stair.match(/<line /g) || []).length, 7);
  const v2 = viz.renderTownVizStairs(stairSpec({}));
  assert.match(v2, /12 steps/);
});

test("spawn ring sits outside a gate badge at the same spot", () => {
  const viz = load();
  const svg = viz.renderTownVizSpawn({ masses: [], player_spawn: { x: -39.5, z: 88.5, yaw_deg: 155.9 } });
  const radii = [...svg.matchAll(/<circle[^>]* r="([\d.]+)"/g)].map((m) => Number(m[1]));
  assert.ok(radii.length > 0 && radii.every((r) => r > 3.6), svg);
  assert.match(svg, /fill="none"/);
});

test("gate pillars clear the gate badge", () => {
  const viz = load();
  const svg = viz.renderTownVizLandmarks({ masses: [], landmarks: [{ id: "g", kind: "gate", x: 0, z: 0, y: 0, yaw_deg: 0 }] });
  const xs = [...svg.matchAll(/<rect x="(-?[\d.]+)" y="-1.6" width="([\d.]+)" height="3.2"/g)];
  assert.equal(xs.length, 2);
  for (const [, x, w] of xs) {
    const inner = Math.min(Math.abs(Number(x)), Math.abs(Number(x) + Number(w)));
    assert.ok(inner >= 4.4, `pillar edge ${inner}`);
  }
});

test("v2 gate and spawn glyphs stay as they were", () => {
  const viz = load();
  const gate = viz.renderTownVizLandmarks({ landmarks: [{ id: "g", kind: "gate", x: 0, z: 0, y: 0, yaw_deg: 0 }] });
  assert.match(gate, /<rect x="-4.4" y="-1.6"/);
  assert.match(gate, /<rect x="2.1" y="-1.6"/);
  const spawn = viz.renderTownVizSpawn({ player_spawn: { x: 1, z: 2, yaw_deg: 0 } });
  assert.match(spawn, /r="1.6" fill="rgba\(34,197,94,0.3\)"/);
  assert.match(spawn, /points="0,1.3 -0.75,-0.85 0,-0.28 0.75,-0.85"/);
});

test("Copy JSON copies the raw plan the modal shows", async () => {
  const viz = load();
  viz.TOWN_VIZ_STATE.selectedTownId = "t";
  viz.TOWN_VIZ_STATE.specs = { t: { spec: { view: 1 }, plan: { raw: 1 } } };
  await viz.townVizCopyRawJson();
  assert.deepEqual(JSON.parse(viz.copied[0]), { raw: 1 });
  viz.TOWN_VIZ_STATE.specs = { t: { spec: { view: 1 } } };
  await viz.townVizCopyRawJson();
  assert.deepEqual(JSON.parse(viz.copied[1]), { view: 1 });
});

test("v3 elevation tiers render distinct paving fills and bridges render cleanly", () => {
  const viz = load();
  const pavingSvg = viz.renderTownVizPaving({
    paving_zones: [
      { id: "z1", y: 1.2, elevation_tier: "dock", style: "dock_timber", polygon: [[0, 0], [4, 0], [4, 4]] },
      { id: "z2", y: 3.2, elevation_tier: "forecourt", style: "forecourt_cobble", polygon: [[5, 0], [9, 0], [9, 4]] },
      { id: "z3", y: 5.2, elevation_tier: "town_lower", style: "town_flagstone", polygon: [[10, 0], [14, 0], [14, 4]] },
      { id: "z4", y: 8.4, elevation_tier: "terrace", style: "terrace_slate", polygon: [[15, 0], [19, 0], [19, 4]] },
      { id: "z5", y: 12.4, elevation_tier: "citadel", style: "citadel_marble", polygon: [[20, 0], [24, 0], [24, 4]] },
    ],
  });
  const fills = new Set([...pavingSvg.matchAll(/fill="(#[0-9a-f]{6})"/gi)].map((m) => m[1]));
  assert.ok(fills.size >= 5, `expected >=5 distinct fills, got ${[...fills].join(",")}`);

  const bridgeSvg = viz.renderTownVizBridges({
    bridges: [
      { id: "bridge_south_main", label: "Bridge South Main", x0: 0, z0: 0, x1: 10, z1: 0, width: 7.4 },
    ],
  });
  assert.match(bridgeSvg, /id="tvLayerBridges"/);
  assert.match(bridgeSvg, /Bridge South Main/);

  const terrainSvg = viz.renderTownVizTerrainAndCliffs({
    terrain_contours: [
      { id: "terrain_base_envelope", tone: "tier_land", polygon: [[0, 0], [10, 0], [10, 10]] },
      { id: "terrain_tier_citadel", tone: "tier_citadel", polygon: [[2, 2], [8, 2], [8, 8]] },
    ],
  });
  assert.match(terrainSvg, /#152b24/);
  assert.match(terrainSvg, /#48595f/);
});

test("bridge labels normalize obtuse angles and townVizPavingStyle preserves v2 fallback", () => {
  const viz = load();
  const bridgeSvg = viz.renderTownVizBridges({
    bridges: [
      { id: "br_v2", label: "West River Arch Bridge", x0: -64, z0: 5.6, x1: -87.5, z1: 7.6, width: 6.6 },
    ],
  });
  const m = bridgeSvg.match(/rotate\((-?[\d.]+)\)/);
  assert.ok(m, bridgeSvg);
  const angle = Number(m[1]);
  assert.ok(angle >= -90 && angle <= 90, `expected upright angle in [-90,90], got ${angle}`);

  const v2Fallback = viz.townVizPavingStyle({ id: "v2_plaza", y: 5.2, style: "market_cobble" });
  assert.equal(v2Fallback.fill, viz.townVizElevationStyle(5.2).fill);
});

test("renderTownMapVisualizer orders bridges above stairs and formats Bridges vs Falls / Bridges", async () => {
  const viz = load();
  viz.CURRENT_TAB = "town-visualizer";
  viz.townVizBindViewportEvents = () => {};
  const main = { innerHTML: "" };

  viz.TOWN_VIZ_STATE.towns = [{ id: "v3", name: "Maro v3", counts: {} }, { id: "v2", name: "Maro v2", counts: {} }];
  viz.TOWN_VIZ_STATE.selectedTownId = "v3";
  viz.TOWN_VIZ_STATE.specs = {
    v3: {
      source_path: "maro_bell_v3_town.json",
      spec: {
        name: "Maro v3",
        bridges: [{ id: "bridge_south_main", label: "Bridge South Main", x0: 0, z0: 0, x1: 0, z1: 10, width: 7.4 }],
        stairs: [{ id: "bridge_south_main", x_bot: 0, z_bot: 0, x_top: 0, z_top: 10, y_bot: 3.2, y_top: 5.2, width: 7.4, kind: "ramp" }],
        paving_zones: [{ id: "z1", y: 5.2, elevation_tier: "town_lower", style: "town_flagstone", polygon: [[0, 0], [4, 0], [4, 4]] }],
        waterfalls: [],
      },
    },
    v2: {
      source_path: "maro_bell_v2.json",
      spec: {
        name: "Maro v2",
        bridges: [{ id: "b1", label: "B1", x0: 0, z0: 0, x1: 10, z1: 0, width: 7 }],
        waterfalls: [{ id: "w1", x_top: 0, z_top: 0, x_bot: 0, z_bot: 10, y_top: 10, y_bot: 0 }],
        paving_zones: [{ id: "z1", y: 5.2, style: "market_cobble", polygon: [[0, 0], [4, 0], [4, 4]] }],
      },
    },
  };

  await viz.renderTownMapVisualizer(main);
  assert.match(main.innerHTML, /<strong>1<\/strong><span>Bridges<\/span>/);
  assert.match(main.innerHTML, />Lower</);
  const stairsIdx = main.innerHTML.indexOf('id="tvLayerStairs"');
  const bridgesIdx = main.innerHTML.indexOf('id="tvLayerBridges"');
  assert.ok(stairsIdx > 0 && bridgesIdx > stairsIdx, "tvLayerBridges must render after tvLayerStairs");

  viz.TOWN_VIZ_STATE.selectedTownId = "v2";
  await viz.renderTownMapVisualizer(main);
  assert.match(main.innerHTML, /<strong>1 \/ 1<\/strong><span>Falls \/ Bridges<\/span>/);
  assert.doesNotMatch(main.innerHTML, />Lower</);
});
