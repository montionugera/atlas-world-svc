---
title: "wave A early map parity QA gate: WORLD-06 live, EV-1..4, peninsula solver, loader fix"
id: F-343
status: refined
from_idea: I-430
---

# wave A early map parity QA gate: WORLD-06 live, EV-1..4, peninsula solver, loader fix

Canonical brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-wave-a-early-validate-gate.md` (lane `tooling-tests`; owns `scripts/**`, `tests/**` only; zero edits under `content/**`, `docs/**`, `schemas/**`, `game-client/**`, root files). Audy §4 Plan Preflight: PASS WITH NOTES.

## Problem

Maro Bell's locked town sits at `(8.069, 7.481)` in Hearthbloom, where the Step 4 shoreline does not match the 3D town plan's water/dry bearings. No gate catches this before Step 5 painting: `WORLD-06` is a Phase-1 stub, `step5_qa_gate.py` has no early parity check, `records.py` crashes on `qa-verdicts/*.json`, and the compiler drops v2 town-lock fields.

## Why now

Wave B (content regeneration) needs a gate that fails on the current broken placement and passes on the peninsula fix before any paint is spent.

## Sketch

- `records.py`: only treat JSON with numeric `width`/`height` as painted-map configs.
- `compile_world_maps.py`: keep `map_tier`, `water_wrap_dirs`, `dry_dirs`, `town_3d_plan` on compiled town locks.
- `world_topology_gates.py`: `WORLD-06` accepts `pending_phase4`/`locked_phase4`; locked locks validate bearings, plan path and EV-1.
- `continent_step0_3_pipeline.py`: `lakeside_peninsula` placement solver + locked-town sibling clearance (0.85 km capital/peninsula, 0.55 km other).
- `step5_qa_gate.py`: `--check-early-parity` (EV-1..3, diagnostic PNG) and `--check-underlay-drift` (EV-4, pure PIL); `check_blueprints_preflight` stays backward compatible.

## Acceptance criteria

- [ ] `python3 -m pytest tests/test_early_map_parity.py -q` passes (RED fixtures fail EV-1/EV-3/EV-4; GREEN peninsula + aligned underlays pass).
- [ ] `node --test scripts/tests/step5-map-art.test.mjs` passes.
- [ ] `python3 scripts/step5_qa_gate.py --check-early-parity --continent continent-01-hearthbloom-basin` exits 1 on the current `(8.069, 7.481)` baseline.
- [ ] `GATE_PARALLEL=0 PSRW_GATE_LOCK_TIMEOUT=900 ./scripts/precheck.sh --no-install` passes.
- [ ] `validate_org.py check-diff --org .claude/team-org.json --lane tooling-tests` reports 0 out-of-lane files.
