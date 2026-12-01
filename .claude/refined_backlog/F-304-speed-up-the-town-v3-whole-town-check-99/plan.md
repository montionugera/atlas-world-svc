# F-304 plan: speed up the town v3 whole-town check

Spec: `spec.md` next to this file. Baseline before any change: save the full controller run's `GROUP` lines for the town (`godot-bg --headless --path game-client -s tools/town_pipeline_v3/walk_cases_driver.gd -- --cases=game-client/assets/data/towns/maro_bell_v3_town.baked.json`) and the `test_town_v3` pass/skip counts (`TOWN_V3_PLAN=maro_bell_v3_town`, 44 tests, 8 skipped).

## Task 1: `--first-red` in the driver, used only by the mutant loop
- `tools/town_pipeline_v3/walk_cases_driver.gd`: bare flag from `OS.get_cmdline_user_args()`, refused (exit 2) without `--only`; prints `FIRST_RED on`; first `fail()` in the `--only` group prints the FAIL/GROUP/DRIVER_RESULT lines and stops; every `run_*` and inner loop (camera, comfort incl. its final print, landing dirs, exit/edge repeats) returns once halted.
- `scripts/town-v3-slice-check.sh`: mutant loop passes `--first-red`; the full run fails if its log has `FIRST_RED on`; print seconds per stage and the load average.
- Verify: 21 town mutants RED with `failed=1`; `--first-red --only=<g>` on the unmutated town gives the same `GROUP <g>` line as without, for all 9 groups; adding `--first-red` to the full run turns the check RED (record, then revert).

## Task 2: contract test speed
- `tools/town_pipeline_v3/test_town_v3.py`: read-only helper baking the unmodified plan once per process, deep copy per call, used only by tests that do not change `self.plan` or patch `town_v3` (not lines 511, 525, 537, `FreeformRoad.test_chord_tolerances_hold_and_loosening_either_is_refused`, `CornerWeld.test_the_live_town_needs_the_weld`); a test that mutating a returned copy leaves the next call unchanged.
- `tools/town_pipeline_v3/town_v3.py`: `check_bake(plan, baked, pieces=None)` reusing pieces in the bake-mutation test; the plan-mutation test checks once if `bake`'s `ValueError` carries the codes.
- Verify: 44 tests, same pass/skip, slice and town plans; contract stage time.

## Task 3: whole-town run
- `scripts/town-v3-town-check.sh` once: PASS, at most 600 s at load 20 or below, contract at most 280 s; full-run GROUP lines byte-identical to the baseline; `scripts/town-v3-slice-check.sh` PASS and not slower.
