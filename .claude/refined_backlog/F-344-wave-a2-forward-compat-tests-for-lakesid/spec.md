---
title: "Wave A2: forward-compat tests for lakeside_peninsula (L0 bearing + EV-1/EV-3 self-contained)"
id: F-344
status: refined
from_idea: I-431
---

# Wave A2: forward-compat tests for lakeside_peninsula (L0 bearing + EV-1/EV-3 self-contained)

Brief: `~/OpenBot/Shared/briefs/atlas-world-wave-a2-test-compat.md` (Audy §4 Plan Preflight PASS 76b564f0, R2).

## Problem

Wave B1 moves Maro Bell to `lakeside_peninsula`, writes `water_wrap_dirs`/`dry_dirs`/`town_3d_plan` into the live
`world-topology.json` lock, and pushes sibling nodes to >= 0.85 km. Three tests read that live content and would break:
- `test_l0_derived_map_pipeline.py`: Maro Bell placement pinned to `lakeside_cliff` and bearing pinned to E/SE.
- `test_early_map_parity.py::test_ev1_fails_closed_without_bearings_or_plan` copies the live lock as-is.
- `test_early_map_parity.py::test_ev3_flags_siblings_buried_in_the_capital_icon` relies on live sibling coords.

## Why now

Wave B1 (`content-docs` lane) must pass Gate 1 without touching `tests/**`.

## Sketch

- L0 test: accept placement in {lakeside_cliff, lakeside_peninsula}; bearing inside the 45-degree sectors of the
  town's `shore_dirs` (cliff: E/SE = [-67.5, 22.5]; peninsula: N/NE = [22.5, 112.5] or its `shore_dirs`).
- EV-1 test: strip `water_wrap_dirs`, `dry_dirs`, `town_3d_plan` from the copied lock.
- EV-3 test: place the three siblings at 0.05 / 0.57 / 0.69 km from the town on the in-memory Step 4 copy.

## Acceptance criteria

- [ ] Only `tests/test_l0_derived_map_pipeline.py` and `tests/test_early_map_parity.py` change.
- [ ] `python3 -m pytest tests/test_l0_derived_map_pipeline.py tests/test_early_map_parity.py -q` passes.
- [ ] `validate_org.py check-diff --lane tooling-tests --base release/1.38` passes.
- [ ] Gate 1 (`psrw ship --no-deploy`) passes and merges into release/1.38.
