---
title: "Map 5-step catch-up wave 1: dynamic-frame Step 4/5 tooling, NW river, STEP5_STALE gate"
id: F-340
status: refined
from_idea: I-426
---

# Map 5-step catch-up wave 1: dynamic-frame Step 4/5 tooling, NW river, STEP5_STALE gate

Canonical brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-map-5step-wave1-tooling-tests.md` (lane `tooling-tests`; owns `scripts/**`, `tools/**`, `atelier/**`, `tests/**`; zero `content/**` edits).

## Problem

Step 4 viewer and Step 5 renderer/QA gate still assume a legacy 12x10 km / 1D `ORDERED_THREE` strip; Hearthbloom's northern river enters NE instead of the real NW crossing (`world_x=19.09km`); lake islands are counted but their polygons are dropped; live Step 5 manifests carry no lineage hashes, so staleness is invisible.

## Why now

Wave 2 (`content-docs`) regenerates Hearthbloom at 15.36 x 12.285 km (1536x1229 blueprint) and needs the tooling to accept it.

## Sketch

- `continent_step0_3_pipeline.py`: NW river crossing override for 05->01, emit `island_polygons_km`.
- `export_step4_vector_viewer.py`: 2D `world_bbox_km` layout, `--continent`, `--out-html`, PIL `--export-png`.
- `step5_map_art_renderer.py` / `step5_gpt_painterly_pipeline.py`: dynamic frame from `frame_km`, `--continent`, emit 4 lineage SHA-256 keys.
- `step5_qa_gate.py`: blueprint size from `frame_km`, island cutouts + panel headers, `--check-step5-freshness [--strict]` emitting `STEP5_STALE`.

## Acceptance criteria

- [ ] Regenerated Hearthbloom `hearthbloom-basin-inflow` starts at 4.5 <= x <= 6.5 km, y <= 0.3 km, matching Frostbound outflow within 100 m; WORLD-01..05 = 0 under `--no-waivers` (tmp_path).
- [ ] `hearthbloom-great-lake` emits non-empty `island_polygons_km` with `lake_islands >= 1`.
- [ ] `step4_road_pipeline.py` on regenerated Hearthbloom: `unbridged_water_routes == []`, `failed_routes == []`, `broken_junctions == []`.
- [ ] `export_step4_vector_viewer.py --continent continent-01-hearthbloom-basin` writes HTML + labeled PNG for the 15.36 x 12.285 km frame, 43 nodes, 89+ routes; no 36000x10000 leak.
- [ ] `step5_map_art_renderer.py --layout-blueprint --continent continent-01-hearthbloom-basin` writes a frame_km*100 px blueprint with max drift <= 8 m; manifests carry `step0_3_sha256`, `step4_sha256`, `world_overview_sha256`, `topology_sha256`.
- [ ] `step5_qa_gate.py --check-blueprints` derives blueprint size from `frame_km` (no hardcoded 1200x1000 / strip layout).
- [ ] `step5_qa_gate.py --check-step5-freshness` flags live Dec 3 manifests (missing lineage keys) as `STEP5_STALE`; a temp manifest with matching hashes passes `--strict`.
- [ ] 3-panel Step 0-1 compare PNG has on-image headers and island cutouts in panel 2.
- [ ] Step 0-1 lock tests prove fail-closed `Step01GateError` on broken/unverified input; 1D strip test coverage kept; no bypass flags added.
- [ ] pytest + node suites listed in the brief pass; `validate_org.py check-diff --lane tooling-tests` OK; `./scripts/precheck.sh --no-install` Gate 1 PASS.
