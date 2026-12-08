---
title: "World map Phase 2B: L0-derived Step 0-4 pipeline and spatial bundle compiler"
id: F-329
status: refined
from_idea: I-415
---

# World map Phase 2B: L0-derived Step 0-4 pipeline and spatial bundle compiler

Canonical approved brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-map-phase2b-tooling-tests.md`. Lane: `tooling-tests` (scripts/**, tools/**, atelier/**, tests/** only; zero content/** edits).

## Problem

`continent_step0_3_pipeline.py` hardcodes a 12x10 km frame and a `coast_side`, `step4_road_pipeline.py` stitches continents on a fake 1D `ORDERED_THREE` strip (x == 0 / 12), and Step 0-3/Step 4 JSON carry no top-level lineage hashes. The generated maps therefore violate WORLD-01/02/04/05 (sea on non-ocean edges, IoU vs the frozen surface mask, Hearthbloom without its Great Central Lake, missing lineage SHA-256), held only by waivers.

## Why now

Phase 2A (F-327) and F-328 shipped on release/1.38; Wave 2C cannot regenerate live studio maps and burn the remaining waivers until the generators derive everything from L0.

## Sketch

- Step 0-3: per-region frame from `world_bbox_km`, masks sampled from the frozen 4-class surface mask, lakes/chasms from mask classes, islands only in ocean pockets, rivers terminate at ocean edge / inland lake / neighbour inflow, Maro Bell on the E/SE Great Central Lake cliff, top-level lineage keys, `--out-dir`.
- Step 4: portals from L0 `border_portals`, `--step0-3-dir` / `--out-dir`, top-level lineage keys incl. `step0_3_sha256`.
- `compile_world_maps.py --emit-spatial-bundle` (canonical sorted JSON, schema-valid via Node Ajv).
- Migrate the legacy 12x10 / 1D-seam Node tests to L0-derived, tmp-dir, two-run determinism assertions.

## Acceptance criteria

- [ ] `tests/test_l0_derived_map_pipeline.py` proves in tmp_path: Step 0-3 (01..09) + Step 4 (01, 02, 04) give 0 WORLD-01, 02 (IoU >= 0.80 on 8 masked continents), 04, 05 violations under `--no-waivers`
- [ ] Hearthbloom: Great Central Lake present, 0 southern ocean, 0 islands, Maro Bell < 200 m from the lake shore
- [ ] `world-spatial-bundle.json` byte-identical across 2 runs and schema-valid
- [ ] `python3 -m pytest tests/test_world_topology_gates.py tests/test_l0_derived_map_pipeline.py` 100% PASS
- [ ] continent-step0-3-pipeline, step4-road-pipeline, step5-map-art Node tests updated and passing; hearthbloom-vector-map + studio-maps-index compatible
- [ ] `validate_org.py check-diff --lane tooling-tests --base release/1.38` OK
- [ ] `./scripts/precheck.sh --no-install` passes
