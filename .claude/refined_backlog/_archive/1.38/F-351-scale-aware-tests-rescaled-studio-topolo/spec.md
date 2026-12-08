---
title: "Scale-aware tests: rescaled_studio, topology pin and synthetic frames work at live 100 or 250 px/km"
id: F-351
status: refined
from_idea: I-438
---

# Scale-aware tests: rescaled_studio, topology pin and synthetic frames work at live 100 or 250 px/km

## Problem

Four unit tests and the six `world250` (`rescaled_studio`) tests assume the live L0 is 100 px/km.
Once F-350 sets `world-topology.json` `px_per_km` to 250, `rescaled_studio` divides by 2.5 again
(1:6.25, "river leaves the land"), the reviewed-pin test re-rescales the live topology, and the
synthetic 15.36 km frames inherit 250 px/km (`15.36 km != 6.144 km`).

## Why now

Brief `TASK-ATLASWORLD-SCALE-1TO2P5-TESTFIX` (Audy `659343dc`), lane `tooling-tests`. Blocks the
clean Gate 1 ship of F-350.

## Sketch

- `tests/test_l0_derived_map_pipeline.py`: `rescaled_studio` applies `/2.5` only when live L0 is 100 px/km; at 250 it uses the live studio 1:1.
- `tests/test_world_topology_gates.py`: reviewed-pin test checks the live SHA directly when live is 250 (tamper check kept); synthetic 15.36 km frames pin `px_per_km: 100`.
- `tests/test_early_map_parity.py`: synthetic EV-3 frame pins `px_per_km: 100`.
- Edits only those 3 `tests/**` files.

## Acceptance criteria

- [ ] The three test files pass against the live 100 px/km studio
- [ ] The 10 formerly failing tests pass with `ATLAS_STUDIO_DIR` pointed at the F-350 250 px/km studio
- [ ] `validate_org.py check-diff --lane tooling-tests` exits 0 with 3 files in scope
- [ ] Gate 1 `./scripts/precheck.sh --no-install` passes
