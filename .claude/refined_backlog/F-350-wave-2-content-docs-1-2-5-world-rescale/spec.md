---
title: "Wave 2 content-docs 1:2.5 world rescale: L0 px_per_km 250, Step 0-4 regen, Step 5 re-composite, docs"
id: F-350
status: refined
from_idea: I-437
---

# Wave 2 content-docs 1:2.5 world rescale: L0 px_per_km 250, Step 0-4 regen, Step 5 re-composite, docs

## Problem

F-349 (Wave 1) made the Step 0-5 tooling read `px_per_km` from L0 and proved the 1:2.5 world in tmp_path
only. The live content is still 100 px/km (48.0 x 27.0 km surface world), so the owner's rescale is not
visible in any review surface.

## Why now

Brief `TASK-ATLASWORLD-SCALE-1TO2P5-WAVE2` Rev 3 (Audy Wave 1 audit folds), lane `content-docs`.
Blocked-by F-349, shipped on release/1.38 @ 6c546a23.

## Sketch

- Checkpoint 2A: schema gains `px_per_km` (integer, minimum 1); `world-topology.json` becomes the reviewed
  250 px/km L0 (same transform as `tests/test_l0_derived_map_pipeline.py::rescale_topology`);
  waiver ledger baseline sha follows; `local-creeks.json` and step4 seeds km / 2.5;
  regenerate Step 0-3 (9 surface continents) + Step 4 (3 connected); export Step 4 vector viewers and
  Step 0-1 compare PNGs; pause for Audy's blind Step 0-1 verdicts.
- Checkpoint 2B: $0 Step 5 re-composite over unchanged underlays, index + spatial bundle, docs, Audy Step 5 QA.
- Touches only `content/**`, `docs/**`. Zero edits to `scripts/**`, `tests/**`, `tools/**`, `game-client/**`, `server-rs/**`.

## Acceptance criteria

- [ ] `sha256sum content/studio/world-topology.json` == `7ba1a5f850da0d6a0c6d4094b3655b4803a18921c5fcfbd6fb3970bc8c4f162d`
- [ ] Step 0-3 regenerated for 9 surface continents; Hearthbloom frame 6.144 x 4.914 km, DEM 308x247, STEP_M 20 m
- [ ] WORLD-00..06 PASS with no waivers; EV-1..3 PASS
- [ ] Step 4 for Hearthbloom, Clockwork, Verdant: no failed/unbridged routes, no broken junctions, max grade <= 20%
- [ ] Step 4 vector viewer PNGs and 3-panel Step 0-1 compare PNGs exported to the shared review folder
- [ ] Audy blind Step 0-1 verdicts written by Audy (never by the implementer) before Step 5
- [ ] Step 5 re-composite leaves every `*-underlay.png` byte-identical; Audy Step 5 QA verdict PASS
- [ ] `docs/unit-contract.md` and `docs/map-pipeline-checklist.md` state the 1:2.5 contract
- [ ] Gate 1 `./scripts/precheck.sh --no-install` passes before ship
