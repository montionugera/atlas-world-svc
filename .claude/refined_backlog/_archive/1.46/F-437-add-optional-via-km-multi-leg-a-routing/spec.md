---
title: "Add optional via_km multi-leg A* routing support to step4_road_pipeline.py (#625)"
id: F-437
from_idea: I-526
status: refined
---

# Add optional via_km multi-leg A* routing support to step4_road_pipeline.py (#625)

## Problem
`scripts/step4_road_pipeline.py:728-740` runs a single `astar_dem_leg(start_km, goal_km, None)` for every non-pilot route, so `content/**`-only seed edits cannot route around forbidden hunting-zone footprints or undeclared crossings (`MM-R07`/`MM-RD04`).

## Why now
Unblocks `#618` (`F-435` `content-docs` lane) and Wave 6C Maro Bell alignment (`#585`).

## Approach
Add optional opt-in `via_km` (list of `[x_km, y_km]` intermediate waypoints) with fail-closed validation, multi-leg `astar_dem_leg` chaining with bridge-hint support, preservation across `overlong_straight`, and zero behavior change for routes without `via_km`, plus unit tests in `tests/test_step4_road_pipeline.py`.

## Acceptance criteria
- [ ] Routes without `via_km` follow the exact existing code path with 0 byte diff on existing `content/studio/maps/step4/**`.
- [ ] Routes with valid `via_km` chain `astar_dem_leg` through each stop in order (with bridge hint support and no duplicate vertices) and preserve authored stops across `overlong_straight`.
- [ ] Malformed or out-of-bounds `via_km` raises `ValueError` fail-closed.
- [ ] `pytest tests/test_step4_road_pipeline.py` passes 100% with zero edits outside `scripts/step4_road_pipeline.py` and `tests/test_step4_road_pipeline.py`.
