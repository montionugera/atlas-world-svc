---
title: "Game DB Wave 1: 120 Hunting Zones monsters/drops/cards + 24 Districts weather/travel/Living World + Record Page display"
id: F-287
from_idea: I-371
status: refined
---

# I-371: Game DB Wave 1 — 120 Hunting Zones Monsters/Drops/Cards + 24 Districts Weather/Travel/Living World + Record Page Display

## Problem
Only 9 of the 120 clickable Hunting Zones on the Living Godscar Open Map have `resident_spawns` (monsters, item drops, monster cards), and all 24 districts across the 6 new surface continents (`continent-04..09`) and 4 vertical dungeons (`continent-10..13`) lack `geography` (climate, weather phenomena, water, far landmarks, discovery hooks, encounter bands, and Living World gameplay return reasons). Clicking a hunting zone or district record on `:8788` shows only a bare summary without monsters, drops, or weather/travel context.

## Context
Owner selected Option A (2026-11-27) to deepen the Game DB for all 120 Hunting Zones, 6 new continents, and 4 vertical dungeons while honoring Living World design principles (reasons for veterans to return, party hooks, ecological coherence) and all `validate_studio_hierarchy.py` invariants (`INV-01..07`, `check_canon_names.mjs`, `catalog.db` 0 unresolved links).

## Proposed Approach
1. Populate ecologically coherent `resident_spawns` (2–3 monsters per zone, item drops, RO-style monster cards) across all 111 missing Hunting Zones (`hunting-area-*.json`) so 120/120 Open Map zones have complete spawn and loot tables conforming to `INV-06` (family in parent district's `ecological_monster_families`, level inside `node.level_range`, valid size/drop/card bounds).
2. Populate schema-valid `geography` (climate, >=2 weather phenomena, water, far_landmark, >=2 discovery_hooks, encounter_bands, and Living World `gameplay`) across all 24 districts of `continent-04..13`, and enrich `travel_links` / `climate_profile` on `continent-04..13` (without adding `district_links` on non-Hearthbloom continents so `GEO-08` perpetual-spring check remains scoped to Hearthbloom).
3. Update `scripts/atlas_world_web/records.py` and `scripts/atlas_world_web/frontend/02c_records_search.js` (reusing `.record-gameplay` styles, zero CSS changes) to render Monsters/Drops/Cards on `node:hunting-area-*` Record Pages and Weather/Climate/Travel on `district:*` and `continent:*` Record Pages.

## Acceptance criteria
- [ ] All 120/120 clickable Hunting Zones in `world-godscar-atlas.json` have non-empty `resident_spawns` (monsters, `item_drops`, `monster_card_drop`) passing `validate_studio_hierarchy.py` `INV-06`.
- [ ] All 24 districts in `continent-04..13` have schema-valid `geography` including `climate`, `weather` (>=2 entries), `water`, `far_landmark`, `discovery_hooks` (>=2 entries), `encounter_bands`, and Living World `gameplay`.
- [ ] `records.py` API returns `spawns` for `node` records and `geography` / `travel` for `district` / `continent` records, and `02c_records_search.js` renders them cleanly on Record Pages without breaking Hearthbloom F-240 tests.
- [ ] `validate_studio_hierarchy.py`, `check_canon_names.mjs`, `build_catalog_db.py` (0 unresolved links), and Gate 1 (`precheck.sh`) all PASS.
