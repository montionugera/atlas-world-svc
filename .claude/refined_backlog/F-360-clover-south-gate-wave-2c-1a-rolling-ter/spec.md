---
title: "Clover South Gate Wave 2C-1A: rolling terrain relief, bridge Y fix, concept-aligned landmarks, lush foliage"
id: F-360
status: refined
from_idea: I-447
---

# Clover South Gate Wave 2C-1A: rolling terrain relief, bridge Y fix, concept-aligned landmarks, lush foliage

Task `TASK-ATLASWORLD-CLOVER-SOUTH-GATE-W2C`, sub-wave 2C-1A. Lane `content-docs` only:
the diff touches `content/maps/clover-south-gate.json` and nothing else. Source brief:
`/Users/pasitnusso/OpenBot/Shared/briefs/clover-south-gate-wave2c-1a-content-map.md`
(Audy §4 preflight `GO WITH NOTES`, msg `98c2e183`). Builds on F-358 (route-obstacle
gate) and F-359 (water_basin builder + 5-cam verify probe). `$0` paid credits.

## Problem

Audy visual audit `360386ec` flagged five P1s on the Wave 2B renders: flat terrain
(`terrainAmplitude: 0.0`), the L3 stone arch bridge buried at `y: -1.09`, off-concept
landmarks (detached blue-roof guard huts at L1, an ivory `env:maro-porcelain-rib` tusk
at L3), a `15.5` h beige afternoon haze, and sparse repeated pole trees.

## Why now

Wave 2C-1B (rimless NW lake, sky fog, colliders) and Wave 4 (monster spawns) build on
this map; the terrain and landmark layout must settle first.

## Sketch

1. `terrainAmplitude: 0.75`; rebalance additive `heightTerraces[]` (L1 +0.9 m, L2 apron
   +1.2 m + plinth +0.8 m, L3 basin footprint flat, L4 +1.4 m stepping to a -0.8 m NW
   shoreline shelf). No new `water_basin`.
2. `l3_stone_arch_bridge` `y: 0.0`, scale 0.34–0.42.
3. Landmarks from verified `env:maro-*` keys only: L1 `env:maro-bell-sanctuary-arch` toll
   arch, L2 terraced kiln mill dressing, L3 mossy aqueduct ruin (porcelain rib removed),
   L4 Tovin shrine overlook with pink blossom tree.
4. `concept.skyPreset: golden_alpine_meadow`, `defaultTimeOfDayHours: 11.0`.
5. ~320–420 props: multi-species tree clusters and non-blocking meadow dressing, zero
   route overlaps.

## Acceptance criteria

- [ ] Diff touches only `content/maps/clover-south-gate.json`; `validate_org.py check-diff --lane content-docs --base release/1.38` prints OK.
- [ ] `node scripts/check_content.mjs` reports 0 failures and no waiver is added for `clover-south-gate`.
- [ ] Map has `terrainAmplitude: 0.75`, `defaultTimeOfDayHours: 11.0`, `concept.skyPreset: golden_alpine_meadow`, `l3_stone_arch_bridge.y == 0.0`, no `env:maro-porcelain-rib` or `env:maro-gate-tower`, exactly one `water_basin` structure, and 320–420 props, every `assetPath` present in the game-client asset manifest.
- [ ] `ATLAS_VERIFY_CLOVER_SOUTH_GATE=1 godot-bg --path game-client` (no `--headless`) refreshes the 5 PNGs in `/Users/pasitnusso/OpenBot/Shared/reviews/hunting-zone-clover-south-gate/wave2-godot/`, prints `VERDICT PASS` with 0 capsule misses and no buried-bridge (authored Y delta) WARN.
- [ ] `./scripts/precheck.sh --no-install` prints GATE 1 PASS.
- [ ] Committed on `feat/F-NNN`, not shipped: stops before `psrw ship` for Gina inspection and Audy §4 audit.
