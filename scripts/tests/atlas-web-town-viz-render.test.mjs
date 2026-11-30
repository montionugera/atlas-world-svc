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
    navigator: { clipboard: { writeText: async (t) => copied.push(t) } },
    document: { getElementById: () => null },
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
