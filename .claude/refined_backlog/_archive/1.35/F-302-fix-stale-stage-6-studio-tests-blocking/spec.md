---
title: "Fix stale Stage 6 studio tests blocking 1.35 promote (13 continents, map overlay aspect guard)"
id: F-302
status: refined
from_idea: I-386
---

# Fix stale Stage 6 studio tests blocking 1.35 promote

## Problem

`psrw promote --direct` for 1.35 stops at G-E3: the E-012 outcome check runs `scripts/run_world_pipeline.py`, whose Stage 6 (`python3 -B -m unittest tests/test_validate_studio_hierarchy.py tests/test_studio_web_perspectives.py`, run from the repo root) has 2 failures out of 117. Gate 1 does not run this suite, so the failures came in unnoticed:

1. `test_perspectives_bundle_contains_four_layers_and_checklists`: `len(bundle["continents"])` is 13, the test expects 3. F-260, F-276 and F-278..F-282 deliberately added continent files (content/studio/continents has 13 files).
2. `test_wave_ux8_unified_spatial_engine_ol2d_map3d_and_glb_exporter`: the guard says the page has zero `preserveAspectRatio="none"` and at least one `xMidYMid meet`. `scripts/atlas_world_web/frontend/02c_records_search.js` has 3 `"none"` uses (lines ~200, ~260 and ~537): route and zone overlays over a map image, and the Hearthbloom vector underlay (F-254, F-260, F-293).

## Decision

The continent count follows content: assert 13, the current canon, with a message that points at content/studio/continents. The aspect guard stays as strict as it is. Each `"none"` becomes `"xMidYMid meet"` only where the drawn box has the same aspect as the viewBox or image, so that meet and none render identically, and this is proven with before/after screenshots of the affected maps. If some use needs `"none"` (a real non-uniform stretch), keep it, fix the cause of the mismatch instead, and say so. The test is never loosened.

## Acceptance criteria

- [ ] Stage 6 command: 117 tests, 0 failures.
- [ ] `psrw epic verify --force E-012` passes.
- [ ] Before/after screenshots (desktop 1280x800 and phone 390x844) of every map view that renders the changed SVGs show no misregistration: pins, routes and zones sit on the same image features. A pixel diff is ~0, or the differences are explained.
- [ ] atlas-web node tests and fastcheck stay green.
