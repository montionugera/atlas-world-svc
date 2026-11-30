---
title: "Living Godscar Open Map: fix renderWorldAtlas collision, redesign Atlas UX/UI, and populate Game DB for 6 continents + 4 vertical realms"
id: F-271
from_idea: I-355
status: refined
---

# Spec: Living Godscar Open Map — Collision Fix, UX/UI Redesign & Full Game DB Population

## Root Causes Found on Live `:8788`
1. **Old Map Showing (`renderWorldAtlas` global collision):** `scripts/atlas_world_web/frontend/08_catalog_and_3d_modal_views.js:880` defines `function renderWorldAtlas()` (legacy Maxion 6x5 / L2Hub Aden Parchment widget) AFTER `02c_records_search.js:266` defines `function renderWorldAtlas(map)`. Because frontend scripts share a single global scope, `08` silently overwrote `02c`, so the 19 new painted maps never rendered on `/?r=world:world-history-cradle-of-embers`.
2. **UX/UI Needs Major Improvement:** Even after fixing the collision, the Open Map sits inside a narrow `.record-page` column, dumps 10–15 multi-line pills over the artwork at once, lacks a marker Inspector card, lacks cursor-anchored zoom / pinch-to-zoom / fullscreen mode, and isn't directly reachable from the sidebar World tab.
3. **New Game DB Data Missing:** Only 3 legacy continents (`Hearthbloom Basin`, `Clockwork Steppe`, `Shattered Halo`) exist in `content/studio/continents/`. The 6 new Surface Continents (`Verdant`, `Frostbound`, `Cindervast`, `Stormtide`, `Umbral`, `Astral`) and 4 Vertical Realms (`Underwater A1–A3`, `Under-Earth U1–U3`, `Sky Tower S1–S3`, `Death Realm D1–D3`) have zero Game DB records (`continent`, `district`, `node`) and zero `record` links in `world-godscar-atlas.json`.

## Acceptance criteria
- [ ] `renderGodscarOpenMap` renders the 19 new painted maps on `/?r=world:world-history-cradle-of-embers` with zero global collision against `08_catalog_and_3d_modal_views.js`.
- [ ] Redesigned Open Map UX/UI (full-width stage, clean non-overlapping markers, interactive Inspector Card, cursor-anchored wheel + pinch zoom, fullscreen toggle, mobile 390×844 clean layout) passes `ui-visual-verify` on desktop and phone.
- [ ] All 6 new Surface Continents (`Verdant`, `Frostbound`, `Cindervast`, `Stormtide`, `Umbral`, `Astral`) + 4 Vertical Realms (`Underwater`, `Under-Earth`, `Sky Tower`, `Death Realm`) exist in `content/studio/` (continents, districts, nodes), pass `scripts/validate_studio_hierarchy.py` with 0 errors, and are wired into `world-godscar-atlas.json` + `catalog.db`.
- [ ] Gate 1 passes and live `:8788` serves the updated Open Map and Game DB records.

## Scope & Implementation Details
1. **Collision Fix & Entry Points:**
   - Rename `renderWorldAtlas` / `renderWorldAtlasView` / `initWorldAtlas` in `02c_records_search.js` to `renderGodscarOpenMap` / `renderGodscarOpenMapView` / `initGodscarOpenMap` (zero global collision with `08_catalog_and_3d_modal_views.js`).
   - Add a direct "Living Godscar Open Map (7 Continents + 4 Realms)" banner/entry button at the top of the World tab (`08_catalog_and_3d_modal_views.js`) and Home page so users reach the new Open Map in one click.
2. **UX/UI Redesign (`02c_records_search.js` + `01_shell_and_styles.html`):**
   - Expand `.record-page--atlas` to full workspace width (`max-width: 1480px`) so the painted maps breathe.
   - Clean two-row navigation header: Realm tabs (`Surface · 7 Continents`, `Underwater · A1–A3`, `Under-Earth · U1–U3`, `Sky Tower · S1–S3`, `Death Realm · D1–D3`) + horizontally scrollable Continent/Floor strip + compact overlay toggles (`Hunt Zones`, `Routes`, `Labels`, `Fullscreen`).
   - Clean, non-cluttered markers: distinct color-coded circular icon dots + concise single-line title tags (subtitles shown on hover/select or zoom ≥150%), keeping the painted map clearly readable.
   - Interactive **Inspector Card** floating cleanly at bottom-left (desktop) / below canvas (phone) when clicking any pin: shows type badge, title, level/subtitle, quick navigation (`Enter Continent / Floor →`, `Open Game DB Record →`), and close button.
   - Smooth **cursor-anchored wheel zoom** (`80%–320%`), **2-finger pinch-to-zoom** on touch, drag-to-pan with `4px` jitter guard, and **Fullscreen** toggle.
   - Clean desktop (`1280×800`) and phone (`390×844`) layout verified by `ui-visual-verify` (`shoot.mjs`) with ≥44px touch targets on all Atlas controls.
3. **Full Game DB Population (`content/studio/` + `world-godscar-atlas.json`):**
   - Add `content/studio/continents/` JSONs (status: `mystery` with full `core_rationale`, `parent_world_history_causes`, `level_band`, `climate_profile`, `civilization_style`, `travel_links`, `district_ids`, `mystery_hook`, `quality_checklist`) for all 6 new Surface Continents (`continent-04-verdant`, `continent-05-frostbound`, `continent-06-cindervast`, `continent-07-stormtide`, `continent-08-umbral`, `continent-09-astral`) and 4 Vertical Realms (`continent-10-abyssal-underwater`, `continent-11-buried-maw-underearth`, `continent-12-astral-sky-tower`, `continent-13-pale-crossing-death-realm`).
   - Add matching `content/studio/districts/<cid>/` (1–3 districts per continent/floor) and `content/studio/nodes/<cid>/<did>/` (hub towns, Save Camps, Hunter/Elite zones, MVPs, Raid Boss lairs) — all passing `scripts/validate_studio_hierarchy.py` with 0 errors.
   - Wire `record` links on EVERY continent, floor hub, Save Camp, MVP, and Raid Boss marker in `content/studio/maps/world-godscar-atlas.json` so clicking any pin opens a real Game DB record.
   - Rebuild `catalog.db` and verify `validate_studio_hierarchy.py`, `atlas_ux_probe.py`, and live `:8788`.
