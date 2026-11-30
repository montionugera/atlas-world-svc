---
title: "Add toggleable route overlay to Hearthbloom painted map and sync node count test"
id: F-254
from_idea: I-350
status: refined
---

# Spec: Toggleable Route Overlay on Hearthbloom Painted Map + Node Count Test Sync (`I-350`)

## Governing Spec
- `docs/superpowers/specs/2026-11-22-step5-final-detailed-map-spec.md` (Section 2.3: Step 5 Toggleable Route Overlay).

## Goal
Expose the existing `18` `district_links` (`5` `built`, `6` `P0`, `4` `P1`, `3` `P2`) and `3` `transport_links` (`caravan` / `duct_route`) as a lightweight, default-off toggleable SVG overlay on the Hearthbloom Basin painted map (`?r=continent:continent-01-hearthbloom-basin`) with zero data rework, and sync the stale node-count assertion in `tests/test_studio_web_perspectives.py:45` (`129` -> `132`).

## Scope
- `scripts/atlas_world_web/records.py`: pass `transport_links` into `record_map.continent_map()`.
- `scripts/atlas_world_web/record_map.py`: emit `routes` inside `_painted()` anchored to `cfg["anchors"]`.
- `scripts/atlas_world_web/frontend/02c_records_search.js` & `01_shell_and_styles.html`: render `.rm-routes` SVG overlay + 3-state `.rm-routes-toggle` (`Routes: Off` -> `Routes: Built + P0` -> `Routes: All + Transport`, `>=44px` hit target, zero `#zoneBgmDock` overlap).
- `scripts/tests/atlas-web-record-map.test.mjs` & `tests/test_studio_web_perspectives.py`: add route-overlay test and update `129` -> `132`.

## Acceptance criteria
- [ ] `record_map.continent_map()` returns `18` district routes and `3` transport routes inside `painted.routes` for `continent-01-hearthbloom-basin`.
- [ ] Painted map renders `.rm-routes` SVG overlay (hidden by default) and `.rm-routes-toggle` (`>=44px`) cycling `off` -> `core` -> `all` without rebuilding DOM.
- [ ] `node --test scripts/tests/atlas-web-record-map.test.mjs`, `python3 -m unittest tests.test_studio_web_perspectives`, and `node scripts/probes/atlas_records_probe.mjs` pass with `0px` legend/BGM overlap.
- [ ] `ATLAS_MAX_WORKERS=1 psrw ship --no-deploy` passes Gate 1 (`RESULT: GATE 1 PASS`).
