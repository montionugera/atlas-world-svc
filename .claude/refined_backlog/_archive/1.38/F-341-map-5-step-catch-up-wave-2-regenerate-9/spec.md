---
title: "Map 5-step catch-up wave 2: regenerate 9 surface step0-3, step4 01/02/04, bundle, index; Step 4 review pack"
id: F-341
status: refined
from_idea: I-427
---

# Map 5-step catch-up wave 2: regenerate 9 surface step0-3, step4 01/02/04, bundle, index; Step 4 review pack

Canonical brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-map-5step-wave2-content-docs.md` (lane `content-docs`; owns `content/**`, `docs/**`; zero edits under `scripts/**`, `tools/**`, `tests/**`, `content/studio/maps/step5/**`).

## Problem

Wave 1 (F-340) upgraded the pipeline (40 m border river inset, `outer_polygon_km`, `island_polygons_km`, NW Frostbound->Hearthbloom inflow at `world_x=19.09km`) but the committed content still carries the old Step 0-3 / Step 4 outputs, and Hearthbloom's route-specs seed still names the removed `bridge-amber-creek-north`.

## Why now

Owner Step 4 sign-off (which unblocks the paid Step 5 repaint) needs regenerated content plus a labeled review pack.

## Sketch

- Re-run `continent_step0_3_pipeline.py` for all 9 surface continents; `step4_road_pipeline.py` for 01/02/04; rebuild `world-spatial-bundle.json` and `index.json`.
- Drop the stale bridge entry from `step4/seeds/continent-01-hearthbloom-basin-route-specs.json`.
- Export Step 4 viewer HTML+PNG and the 3-panel Step 0-1 compare PNG to `/Users/pasitnusso/OpenBot/Shared/reviews/` (never committed). `$0` credits.

## Acceptance criteria

- [ ] All 9 surface `step0-3` JSONs regenerated; topology gate `--no-waivers` reports 0 WORLD-01..06 violations, 0 waivers.
- [ ] `bridge-amber-creek-north` absent from the Hearthbloom route-specs seed; step4 01/02/04 regenerated with no warning about it.
- [ ] Studio hierarchy validator and `compile_world_maps.py --check` exit 0.
- [ ] World-topology gate and L0-derived map pipeline pytest suites 100% PASS.
- [ ] `step5_qa_gate.py --check-step5-freshness` reports `STEP5_STALE` for the legacy Step 5 plates; `content/studio/maps/step5/**` untouched.
- [ ] `/Users/pasitnusso/OpenBot/Shared/reviews/` holds `5step-hearthbloom-step4-viewer.{html,png}`, `5step-3continents-step4-viewer.png`, `5step-hearthbloom-compare.png`; no PNG committed.
- [ ] `validate_org.py check-diff --lane content-docs --base release/1.38` OK; `./scripts/precheck.sh --no-install` Gate 1 PASS; clean `git status --short`; stop before `psrw ship`.
