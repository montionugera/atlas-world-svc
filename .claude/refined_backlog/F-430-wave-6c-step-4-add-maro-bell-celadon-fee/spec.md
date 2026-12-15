---
title: "Wave 6C Step 4: Add Maro Bell -> Celadon feeder route"
id: F-430
from_idea: I-519
status: refined
---

# I-519 — Wave 6C Step 4: Add Maro Bell -> Celadon feeder route

## Problem
`atlas-map-forge` Wave 6C Maro Bell (`#585` / `F-030`) fails `d1_world_gate_north_celadon` because `atlas-world-svc` Step 4 has no route from `town-lantern-hollow` (`district-teacup-meadows`) to `hunting-area-celadon-causeway` (`district-porcelain-cradle`), even though Game DB portal `portal-lantern-hollow-north-celadon` is open.

## Why now
Unblocks Zoni's `F-030` Maro Bell Wave 6C alignment immediately after `#583` (`F-429`) landed on `release/1.46`.

## Proposed shape
Add explicit feeder route `feeder-01-town-lantern-hollow--hunting-area-celadon-causeway` (`from_poi_id: town-lantern-hollow`, `to_poi_id: hunting-area-celadon-causeway`) in `content/studio/maps/step4/seeds/continent-01-hearthbloom-basin-route-specs.json`, regenerate C01 Step 4, re-render deterministic Step 5 art/manifest over existing committed underlays, and refresh `content/studio/maps/index.json` + `content/generated/world-spatial-bundle.json`. Strictly `content/**` (`content-docs` lane).

## Acceptance criteria
- [ ] `feeder-01-town-lantern-hollow--hunting-area-celadon-causeway` exists in `content/studio/maps/step4/continent-01-hearthbloom-basin-step4.json` (90 routes, `failed_routes: []`, `broken_junctions: []`, `guardrail_passed_count: 90`), starts within `<= 1.0 m` of `town-lantern-hollow`, leaves northward (`330°..30°`), ends within `<= 1.0 m` of `hunting-area-celadon-causeway`, and has finite `elevation_profile_m` matching `waypoints_km`.
- [ ] `content/studio/maps/step5/three-continents-step5-manifest.json`, `content/studio/maps/index.json`, and `content/generated/world-spatial-bundle.json` are synced with the updated `step4_sha256` (zero paid image generation).
- [ ] `step5_qa_gate.py`, `compile_world_maps.py --check`, `check_content.mjs --only=spine`, `check_world_digest.mjs --check`, `tests/test_world_topology_gates.py`, Step 4/5/index Node tests, and `validate_master_map.py` on C01 all pass with 0 failures.
- [ ] All modified files are strictly within `content/**`.
