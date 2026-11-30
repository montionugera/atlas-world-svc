---
title: "generic-step0-3-continent-vector-pipeline"
id: F-297
from_idea: I-381
status: refined
---

# I-381 — Generic Deterministic Step 0–3 Continent Vector Pipeline

## Problem
Currently only Hearthbloom Basin has a hand-authored v1 vector map (`hearthbloom-vector.json`), and it lacked deterministic Step 0–3 geography invariants (smooth 3-pass coastlines, variable-width meandering rivers with acute Y-confluences, organic lakes, downhill DEM carving, and dry-bank POI/gate verification). Other Surface Continents have zero vector maps.

## Why now
Pasit approved integrating the verified Step 0–3 deterministic pipeline into the repo and auto-generating Step 0–3 vector maps across other Surface Continents (without activating Step 4 canonical routes or breaking existing `F-240`/`F-294` contracts).

## Proposed approach
1. Add `scripts/continent_step0_3_pipeline.py` — a generic, 100% deterministic Step 0–3 generator + validator + SVG/PNG renderer that reads real `content/studio/continents/`, `districts/`, and `nodes/` JSONs for any Surface Continent.
2. Generate Step 0–3 vector outputs under `content/studio/maps/step0-3/<continent-id>-step0-3.json` for all 8 Surface Continents (`continent-01`, `02`, `04`, `05`, `06`, `07`, `08`, `09`).
3. Upgrade `02c_records_search.js` vector SVG renderer with `<clipPath>` frame clipping (eliminating Catmull-Rom side-ears) and 2-pass seamless variable-width river/lake water rendering.
4. Add automated test `scripts/tests/continent-step0-3-pipeline.test.mjs` verifying determinism, `all_downhill=True`, `submerged=[]`, `no_safe_gate=[]`, and `0 m` frame overshoot across all 8 generated continents.

## Acceptance criteria
- [ ] `scripts/continent_step0_3_pipeline.py --all-surface` runs cleanly and deterministically (identical SHA-256 across 2 consecutive runs).
- [ ] All 8 Surface Continents generate valid Step 0–3 JSONs with `all_downhill=True`, `submerged=[]`, `no_safe_gate=[]`, and `0 m` frame overshoot.
- [ ] `02c_records_search.js` supports `<clipPath>` frame clipping, `banks_polygon_km` 2-pass seamless water rendering, and organic lake `polygon_km`.
- [ ] `scripts/tests/continent-step0-3-pipeline.test.mjs` and existing vector/web tests pass cleanly.
