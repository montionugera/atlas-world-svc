---
title: "Wave 1B: optional local-creeks.json loader, creek-scaled carving, bridge-on-waterway clamp"
id: F-346
status: refined
from_idea: I-433
---

# Wave 1B: optional local-creeks.json loader, creek-scaled carving, bridge-on-waterway clamp

## Problem

Town plans (Tava Fair) need small creeks that the Step 0-3 hydrology does not have. The generator
can only build rivers from hard-coded specs, carves every waterway at river scale (0.48 km reach,
-4 m trench), and the Step 5 renderer's town-clearance push can shove a bridge icon off its own
waterway onto dry forest.

## Why now

Wave 1B of the town-contract pilot (`TASK-ATLASWORLD-LOCAL-CREEKS-TOOLING`, Audy §4 preflight PASS
`bcf4f423`) must land the tooling before Wave 2+3 adds Hearthbloom's `local-creeks.json` data.

## Sketch

Lane `tooling-tests` only: `scripts/continent_step0_3_pipeline.py` loads optional
`STUDIO/maps/local-creeks.json` per continent into `build_rivers()`; `carve_rivers()` uses creek
scale for `kind == "creek"`; `scripts/step5_map_art_renderer.py` gets `_clamp_bridge_to_waterway()`.
No content, docs or regenerated artifacts.

## Acceptance criteria

- [ ] Without `local-creeks.json`, Step 0-3 output for every continent is byte-identical to before
- [ ] With a tmp studio `local-creeks.json` holding `cinnamon-mill-creek`, Step 0-3 and Step 4 carry it as `kind == "creek"`, `sinuosity >= 1.03`, all rivers downhill, no disconnected mouths, no submerged towns, no towns without a safe gate
- [ ] Creek carving keeps Tava Fair (3.00, 5.65) `elev_m` within 0.5 m of baseline; river carving unchanged
- [ ] Step 4 bridges `link-ginger-steam-terraces--cinnamon-bellows-bluff` over the creek with `unbridged_water_routes == []`; Step4Water W and NW < 0.25 at (3.00, 5.65); `audit_town_plan.py` P1=0 P2=0 for a plan backed by the creek
- [ ] `_clamp_bridge_to_waterway` keeps a bridge 8 px from a town inside its waterway banks instead of pushing it 15 px onto dry land
- [ ] The 4 brief verification commands (pytest, node --test, validate_org check-diff, precheck.sh) exit 0
