---
title: "Map tests read live content counts, schema and frame instead of legacy 12x10 literals"
id: F-331
status: refined
from_idea: I-417
---

# Map tests read live content counts, schema and frame instead of legacy 12x10 literals

Lane: `tooling-tests` (scripts/** only; zero content/** edits). Unblocks F-330 (Phase 2C) Gate 1. Owner chose a separate tooling fix over out-of-lane edits in F-330 (2026-12-05).

## Problem

Four assertions hard-code pre-L0 content, so F-330's regenerated maps fail Gate 1 although the content gates pass:
1. `scripts/tests/atlas-web-record-map.test.mjs:446` expects `schema_version === "3.0.0-step0-3"` (L0 output is `3.1.0-step0-3-l0`).
2. `scripts/tests/studio-maps-index.test.mjs:47` makes the index stale by replacing the literal `"routes": 85` (Hearthbloom is 89 after F-330, so nothing changes).
3. `scripts/probes/atlas_world_map_ux_probe.mjs:158` expects `Roads (85)`.
4. Same probe `:192` expects stage `ar === '1.2000'` (the frame is 15.36x12.285 km after F-330 -> 1.2500).

## Why now

F-330 is committed and waiting on Gate 1; Step 5 repaint and Phase 3 follow it.

## Sketch

- (1) accept `/^3\.\d+\.\d+-step0-3/`.
- (2) decrement whatever the first `"routes": N` is.
- (3) read Hearthbloom `layer_counts.routes` from `content/studio/maps/index.json`.
- (4) expected ar = `(1200 / Math.round(h / w * 1200)).toFixed(4)` from the Hearthbloom step0-3 `frame_km`, the same formula as `02c_records_search.js:793-794`.

## Acceptance criteria

- [ ] The 2 node suites and `atlas_world_map_ux_probe.mjs` pass on release/1.38 content (old maps)
- [ ] The same 3 pass on F-330 content (L0 maps) with the patch applied
- [ ] `validate_org.py check-diff --lane tooling-tests` OK
- [ ] `./scripts/precheck.sh --no-install` exits 0
