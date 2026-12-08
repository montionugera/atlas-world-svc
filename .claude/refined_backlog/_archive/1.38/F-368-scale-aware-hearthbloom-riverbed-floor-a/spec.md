---
title: "Scale-aware Hearthbloom riverbed floor and lake surface assertion in step4-road-pipeline.test.mjs"
id: F-368
status: refined
from_idea: I-455
---

# Scale-aware Hearthbloom riverbed floor and lake surface assertion in step4-road-pipeline.test.mjs

## Problem

Gate 2 fails on `scripts/tests/step4-road-pipeline.test.mjs:92`: the Hearthbloom riverbed floor is hardcoded to 50.0 m (100 px/km assumption). F-350 (afe982d9) moved L0 to 250 px/km (SCALE = 0.4), so bridge decks sit at 28-32 m and the literal fails 11 bridges.

## Why now

release/1.38 cannot promote to main until Gate 2 is 17/17.

## Sketch

Add `SCALE = 100 / (TOPOLOGY.px_per_km ?? 100)`; floor = 50.0 * SCALE; also assert deck >= hearthbloom-great-lake surface_z_m. Optionally tighten the seam tolerance to 1.0 * SCALE. One file, tooling-tests lane; no map content changes.

## Acceptance criteria

- [ ] `node --test scripts/tests/step4-road-pipeline.test.mjs` passes
- [ ] Gate 2 (scripts/integration.sh) is 17/17 PASS on release/1.38
- [ ] Only scripts/tests/step4-road-pipeline.test.mjs changes outside backlog metadata
