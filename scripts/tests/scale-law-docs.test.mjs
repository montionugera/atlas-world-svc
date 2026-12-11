// F-409: active instructions and the Observatory lineup follow
// content/studio/world_history_and_concept.json#character_scale_law (1.40 m, 1.10-1.60 m).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
import { scaleDocs, staleHits } from "../lib/scale-law-docs.mjs";

const ROOT = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../..",
);
const VIEW = "scripts/atlas_world_web/frontend/07_studio_perspectives_views.js";

const ELEVEN = [
  ".claude/agents/asset-forge-director.md",
  ".claude/agents/town-canon-reviewer.md",
  ".claude/agents/technical-artist-pipeline-dcc.md",
  ".agents/skills/world-studio-director/SKILL.md",
  ".agents/skills/gr-iteration-loop/SKILL.md",
  ".agents/skills/env-architecture-3d/SKILL.md",
  ".agents/skills/godot-asset-integration/SKILL.md",
  ".agents/skills/creature-monster-3d/SKILL.md",
  ".agents/skills/prop-weapon-3d/SKILL.md",
  ".cursor/rules/atlas-world-project.mdc",
  "README.md",
  ".claude/rules/3d-env-town.md",
];
const SCALE_DOCS = scaleDocs(ROOT);

test("the scan covers the #409 docs and the Observatory views", () => {
  for (const doc of [...ELEVEN, VIEW]) assert.ok(SCALE_DOCS.includes(doc), doc);
});

test("active scale docs carry no retired scale rule", () => {
  const hits = SCALE_DOCS.flatMap((doc) =>
    staleHits(readFileSync(path.join(ROOT, doc), "utf8")).map(
      (hit) => `${doc}:${hit}`,
    ),
  );
  assert.deepEqual(
    hits,
    [],
    `retired scale law still taught (SSoT: character_scale_law):\n${hits.join("\n")}`,
  );
});

test("each stale rule fires on a synthetic drift line", () => {
  const drift = [
    "Player reference `1.05 m`.",
    "90 to 120 Centimeter (`1.05` Meter Reference) law",
    "slim-adventurer band `0.90–1.20 m`",
    "band 0.9 - 1.2 m",
    "`player_scale_band_meters: [0.90, 1.20]`",
    "the 90–120 cm law",
    "| `chibiPlayer` | target |",
    "Cute Toddler and Kid Character Scale Law",
    "Cute Character Scale Law",
    "band 0.9m-1.2m",
    "band 0.90 m – 1.20 m",
    "between 0.90 and 1.20 m",
    "90cm-120cm",
    "90 cm to 120 cm",
    "a 105 cm player",
    "5 POLY/BONE/90-120CM SCALE VALIDATORS",
    "| `chibiPlayer` | (target `1.05`) |",
    "${scale.reference_height_meters || 1.05}m",
    "referenceHeightM: 1.05,",
    '"reference_height_meters": 1.05',
    "player height: 1.05",
  ];
  for (const line of drift)
    assert.notDeepEqual(staleHits(line), [], `not caught: ${line}`);
});

test("canonical scale text passes the stale scan", () => {
  const clean = [
    "Reference `1.40 m`, band `[1.10, 1.60] m` (`character_scale_law`).",
    "`pipelineCharacter` | `0.90–1.60` (transitional validator floor)",
    "race heights `1.15–1.58 m`; collider radius `0.90 m`",
    '<h3 style="font-size:1.05rem">',
    "boss is 1.05x wider",
    "boss is 1.05× wider",
    "schema v1.05",
    "takes 1.05 s",
    'stroke-width="1.05"',
    "if (STUDIO_MAP_ZOOM > 1.05) {",
  ];
  for (const line of clean) assert.deepEqual(staleHits(line), [], line);
});

const loadView = () => {
  const ctx = { escapeHtml: (s) => String(s) };
  vm.createContext(ctx);
  vm.runInContext(readFileSync(path.join(ROOT, VIEW), "utf8"), ctx);
  return ctx;
};

test("lineup SVG reads the player height from scaleAnchor", () => {
  const view = loadView();
  const anchor = { referenceHeightM: 1.25, heightRangeM: [1.1, 1.6] };
  const boss = view.renderPlayerLineupSvg(
    { kind: "db_entity", takes: [{ heightM: 10 }] },
    anchor,
  );
  assert.match(boss, /1\.25m Slim Player Anchor \[1\.10m-1\.60m\]/);
  assert.match(boss, /Slim Player \(1\.25m\)/);
  assert.match(boss, /\(8\.00x Player\)/);
  assert.match(
    boss,
    /y1="141"/,
    "player line sits at 158 - 1.25 m * 13.4 px/m",
  );
  assert.doesNotMatch(boss, /1\.40m/);

  const ground = view.renderPlayerLineupSvg({ kind: "ground_palette" }, anchor);
  assert.match(ground, /1\.25m Slim Player Head Always Above Foliage/);
  assert.doesNotMatch(ground, /1\.40m/);

  const canon = view.renderPlayerLineupSvg(
    { kind: "db_entity", takes: [{ heightM: 9.8 }] },
    { referenceHeightM: 1.4, heightRangeM: [1.1, 1.6] },
  );
  assert.match(canon, /\(7\.00x Player\)/);
});

test("review inbox hands its resolved scaleAnchor to the lineup", () => {
  const src = readFileSync(path.join(ROOT, VIEW), "utf8");
  const calls = [...src.matchAll(/renderPlayerLineupSvg\(([^)]*)\)/g)].map(
    (m) => m[1],
  );
  assert.deepEqual(calls, ["proposal, scaleAnchor", "prop, scaleAnchor"]);
});

test("the Observatory scale anchor in review-queue.json mirrors character_scale_law", () => {
  const json = (f) => JSON.parse(readFileSync(path.join(ROOT, f), "utf8"));
  const law = json(
    "content/studio/world_history_and_concept.json",
  ).character_scale_law;
  const anchor = json("content/review-queue.json").playerScaleAnchor;
  assert.equal(anchor.referenceHeightM, law.reference_height_meters);
  assert.deepEqual(anchor.heightRangeM, law.height_range_meters);
});
