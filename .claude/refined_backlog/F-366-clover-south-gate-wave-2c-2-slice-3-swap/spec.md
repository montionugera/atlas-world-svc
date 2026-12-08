---
title: "Clover South Gate Wave 2C-2 Slice 3: swap L1-L4 to Hearthbloom landmarks with per-pier colliders and density polish"
id: F-366
status: refined
from_idea: I-453
---

# Clover South Gate Wave 2C-2 Slice 3: swap L1-L4 to Hearthbloom landmarks with per-pier colliders and density polish

## Problem

`content/maps/clover-south-gate.json` still places legacy `env:maro-*` landmarks (gate towers, windmill, aqueduct fragments, tovin shrine). Cold vision QA (5.5/10) flagged wrong landmark silhouettes (P1 #3/#4, P2 #1), a sparse lawn with oversized paths (P1 #1) and an L4 shrine blocking the Shot 05 lake vista (P2 #3). Audy preflight H2 requires spanning props to be non-blocking and collide only through per-pier `staticObstacles`. F-361 advisories: `windbreak_nw_tree_03` stands in NW lake water, an NW terrain hump shows in Shot 01, and the `l3_dew_basin_level_*` terraces are redundant.

## Why now

F-365 registered `env:hearthbloom-{toll-arch,kiln-mill,aqueduct-triple,tovin-shrine}` on release/1.38. Brief: `wave2c2-landmarks-and-lookdev-brief.md` Phase C, §4 Slice 3.

## Sketch

content-docs lane only (`content/**`). Swap L1-L4 props to the 4 keys; `blocksMovement: false` on toll-arch, aqueduct-triple and `env:maro-stone-arch-bridge` with per-pier `staticObstacles` measured from the GLBs; solid footprints for kiln-mill and shrine; denser flowerbeds, bush+boulder clusters, fences and groves; shrine moved to about (-49,-24); F-361 advisories folded in.

## Acceptance criteria

- [ ] L1-L4 landmarks use the 4 `env:hearthbloom-*` keys; no `env:maro-gate-tower`, `env:maro-windmill`, `env:maro-aqueduct-arch` or `env:maro-tovin-shrine` prop remains.
- [ ] Toll-arch, aqueduct-triple and stone-arch-bridge props have `blocksMovement: false`; their colliders are per-pier `staticObstacles`; the L1 pier obstacles leave >= 6.0 m clear across `main_cobble_highway`; aqueduct pier obstacles keep >= 0.5 m from `l3_lavender_02` and `l3_ivy_bank_ne`.
- [ ] `node scripts/check_content.mjs` (incl. the F-358 route-vs-obstacle gate), `--only=spine`, `node scripts/check_world_digest.mjs --check` and `python3 scripts/compile_world_maps.py --check` pass.
- [ ] Committed diff stays inside `content/**` (`validate_org.py check-diff --lane content-docs`); `client/react-client/src/data/generatedWorldMaps.json` is not committed.
