---
title: "Speed up the town v3 whole-town check (993s against a 1000s cap)"
id: F-304
status: refined
from_idea: I-388
---

# Speed up the town v3 whole-town check (993s against a 1000s cap)

## Problem

`scripts/town-v3-town-check.sh` (the whole Maro Bell v3 town: contract, bake, controller cases, controller mutants) took 993 s against the 1000 s cap at the F-300 ship, and 1034 s in the run before. Any new piece of town pushes it over. Measured 2026-12-01 (load average 15-20), stage by stage:

| Stage | Seconds | Where the time goes |
|---|---|---|
| a. contract unit tests (`test_town_v3`, 44 tests) | 386 | two mutation tests 127 + 98; about 20 tests at ~6 s each, each re-baking the same unmutated town |
| a. committed bake matches plan + C# build | under 60 | |
| b. full controller run (all cases, 120 Hz) | 150 | every generated case, must stay whole |
| d. 21 controller mutants, one Godot run each | 520 | each mutant runs its whole group after it has already gone RED: `camera_fades_everything` 167, two `roof_reach` mutants 85 + 79, four `exits` mutants 27-36 |

## Why now

The owner wants towns built with few human checkpoints and faults impossible by construction. That only holds if the whole-town check keeps running on every town change. At 99% of its cap, the next town feature either breaks the cap or tempts someone to sample cases.

## Sketch

1. **Mutants stop at the first RED.** `walk_cases_driver.gd` gets a bare `--first-red` flag (read from `OS.get_cmdline_user_args()`, since `_arg()` only parses `--name=value`), valid only with `--only=<group>`. On the first `fail()` in that group the driver prints its `FAIL`, `GROUP` and `DRIVER_RESULT RED` lines and exits 1; every `run_*` function and every inner loop (the camera lanes x samples x yaws loop, the six comfort subcases and their final print, landing directions, exit and edge repeats) returns at once after that, so no further case is simulated. Only the mutant loop in `scripts/town-v3-slice-check.sh` passes it. A mutant passes when its group is RED, as today; `--first-red` cannot change which mutants pass, it only stops simulating after the verdict is known.
2. **Bake the unmutated plan once per test process, explicitly.** `test_town_v3.py` gets a read-only helper that bakes the unmodified plan file once and returns a deep copy each call. Only tests that neither change `self.plan` nor monkey-patch `town_v3` use it (not the tests at `test_town_v3.py:511, 525, 537`, not `FreeformRoad.test_chord_tolerances_hold_and_loosening_either_is_refused`, not `CornerWeld.test_the_live_town_needs_the_weld`). No global memo on `town_v3.bake` or `pieces_of`.
3. **Cut repeated work in the two mutation tests.** `test_each_bake_mutation_turns_its_plan_to_bake_rule_red` reuses one `pieces_of(plan)` across its 31 bake mutations (an optional argument to `check_bake`, same result). `test_each_mutation_turns_its_rule_red_and_the_generator_refuses_it` checks each mutated plan once, if `bake` already runs `check` and its `ValueError` carries the violation codes; otherwise it stays as it is.
4. **A green run can never carry `--first-red`.** When the flag is on, the driver prints `FIRST_RED on` first. The check fails if the full controller run's log contains that line.
5. **Per-stage seconds.** The check prints the seconds of each stage and the load average, so the next slowdown is visible without a profiler.

Not in scope: running Godot processes in parallel (the machine is shared and loaded), cutting or sampling any case set, speeding up the 150 s full controller run, changing which failure a mutant must produce (today any RED in its group passes; that stays), or moving the slice check in Gate 1 (the pre-ship check).

## Acceptance criteria

- [ ] `scripts/town-v3-town-check.sh` passes in at most 600 s in one run on the owner Mac at a load average of 20 or below, printed with the runtime (993 s before).
- [ ] The full controller run's `GROUP` lines are byte-identical before and after (town: lanes ran=208, exits 885, roof_reach 1698, under_tier 385, blocks 72, sightlines 416, camera 6808, comfort 9, scale 2, all GREEN).
- [ ] Each of the 21 controller mutants is still RED for its own group, and each mutant's `GROUP` line for that group shows `failed=1`.
- [ ] `--first-red` on the unmutated town baked file with `--only=<g>` gives the same `GROUP <g>` line as without the flag, for every group.
- [ ] Putting `--first-red` on the full controller run turns the check RED (a mutant of the script, run once and recorded).
- [ ] `test_town_v3` still runs 44 tests with the same pass and skip counts; the contract stage takes at most 280 s at load 20 or below (386 s before); a test proves that changing the helper's returned bake does not change what the next call returns.
- [ ] `scripts/town-v3-slice-check.sh` (part of Gate 1) still passes, and its runtime does not grow.
- [ ] The check prints the seconds of each stage (contract, bake match, C# build, full controller run, mutants) and the load average.

Audit: `~/.local/state/atlas-lane/i388-spec-audit.md` (Gemini Neon high, 2026-12-01). Findings 1-4, 6, 7 folded in; finding 5 is the existing pass rule, kept and named in Not in scope.
