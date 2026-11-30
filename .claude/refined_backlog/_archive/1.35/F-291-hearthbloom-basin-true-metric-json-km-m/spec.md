---
title: "Hearthbloom Basin True-Metric JSON (km/m) + Pure Layered SVG Bird's-Eye Vector Map with Scale Bar, Layer Toggles & Validator"
id: F-291
from_idea: I-375
status: refined
---

# I-375: Hearthbloom Basin True-Metric JSON (km/m) + Pure Layered SVG Bird's-Eye Vector Map

## Problem
Currently, Hearthbloom Basin (`continent-01-hearthbloom-basin`) is rendered as a bitmap painted plate with pinned markers, so true physical proportions (`km`/`m`), elevation contours, river hydrology, and road polyline lengths vs `walk_minutes` cannot be edited or validated from a single metric JSON source of truth.

## Context
Owner approved the Hybrid **True-Metric JSON → Pure Layered SVG** architecture (2026-11-27) starting with Continent 1 (`Hearthbloom Basin`), matching the `1 unit = 1m` contract (`docs/unit-contract.md`, `3.0 m/s` base walking speed) so editing 1 JSON file updates distances, walk times, web vector rendering, and future Godot 4.7 exports consistently.

## Proposed Approach
1. Create **`content/studio/maps/hearthbloom-vector.json`** as the Single Source of Truth metric vector dataset for Hearthbloom Basin (`12.0 km × 10.0 km`, NW origin `[0,0]`):
   - Elevation contours (`elev 0..4` polygons), hydrology (Glaze River, Teacup Creek, Lotus Pond, Delta Estuary),
   - All **11 districts** with true `center_km`, `polygon_km`, `elevation_band`, `terrain_group`, `level_range`, `record`,
   - All **18 `district_links`** as metric road polylines (`waypoints_km`, `route_type`, `gateway`, `priority`, `walk_minutes`, `length_km`),
   - All **3 `transport_links`** (`caravan`, `ferry`, `root-train`) as metric transit polylines,
   - All key **towns, dungeons, and hunting areas** placed at true `km` coordinates inside their parent district.
2. Add a deterministic Python validator **`scripts/validate_vector_map.py`** + Node unit test (`scripts/tests/hearthbloom-vector-map.test.mjs`) verifying bounds (`0..12 km`, `0..10 km`), 11/11 districts, 18/18 road routes, 3/3 transport lines, polyline `length_km` vs `walk_minutes` consistency, and valid record references (`<1s`).
3. Expose `vectorMap` on `continent:continent-01-hearthbloom-basin` (via `records.py` / `record_map.py`) and inside the Living Godscar Open Map's `hearthbloom` view (`02c_records_search.js`) with a clean **`📐 Vector Map (km)` / `🎨 Painted Art`** toggle, live metric Scale Bar (`0 — 1 — 2 km`), toggleable SVG layers (Elevation, Rivers, Roads + km/min, Transports, Labels), and click-to-Record navigation (preserving Hearthbloom's existing F-240 painted map test contract 100%).

## Acceptance criteria
- [ ] `content/studio/maps/hearthbloom-vector.json` contains true metric `km` geometry for all 11 Hearthbloom districts, 18 roads, 3 transports, hydrology, elevation contours, and key town/dungeon/hunting nodes.
- [ ] `python3 scripts/validate_vector_map.py` passes with 0 errors (bounds, 11/11 districts, 18/18 routes, 3/3 transports, polyline length vs walk_minutes).
- [ ] Clicking `📐 Vector Map (km)` on Hearthbloom renders the interactive Pure Layered SVG with live Scale Bar, layer toggles, metric hover/inspector (km + walk_minutes + elevation), and clickable Game DB records — without breaking F-240 painted map tests.
- [ ] `node --test scripts/tests/hearthbloom-vector-map.test.mjs`, `atlas-web-record-map.test.mjs`, and Gate 1 (`psrw ship --no-deploy`) all PASS, and `:8788` serves it live.
