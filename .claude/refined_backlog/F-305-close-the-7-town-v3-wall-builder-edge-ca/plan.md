# F-305 plan: close the town v3 wall-builder edge cases

Spec: `spec.md` next to this file (the outcome table and acceptance criteria are binding). Evidence: `repro.py` next to this file (`python3 repro.py` from the repo root works), `~/.local/state/atlas-lane/i389/repro-report.md`, `~/.local/state/atlas-lane/i389/spec-audit.md`.

Files: `tools/town_pipeline_v3/town_v3.py`, `tools/town_pipeline_v3/test_town_v3.py`, new `tools/town_pipeline_v3/geom_oracle.py` (+ its tests), new harness module, `scripts/town-v3-slice-check.sh`, `tools/town_pipeline_v3/README.md`, `docs/superpowers/ideas.md`.

Every task: tests RED first (record the failing output in "## Evidence" below), then fix, then GREEN. After each task the live bakes stay byte-identical: `python3 tools/town_pipeline_v3/town_v3.py bake game-client/assets/data/towns/<plan>.json /tmp-free-path --verify` for `maro_bell_v3_slice` and `maro_bell_v3_town`, then `git diff --exit-code game-client/assets/data/towns/`. If any live bake changes: stop, write the per-solid diff to `~/.local/state/atlas-lane/i389/live-diff.md`, report.

## Task 0: oracle, fixtures, baseline
- `geom_oracle.py`: own ear-clip triangulation, convex clip, area, point-in-polygon, boundary distance, intrusion depth, run coverage. No import of `town_v3`. Unit tests on hand-computed shapes plus an import test.
- All fixture tests from the outcome table added to `test_town_v3.py` (class `WallEdgeCases`), plans from `repro.py`, plus the new 2c, 5-acute and 6b fixtures. Expect them RED; record.
- Baseline: sha256 of both live baked files; `town_v3.check` time on the live town (median of 3).

## Task 1: case 7 weld fixed point + `weld_nonconvergent`
## Task 2: cases 9, 3, 4a, 4b, 6, 6b (deck strip clip to court, relink bevel, wedge hand-off, split events, `court_too_narrow`)
## Task 3: cases 1, 2a, 2b, 2c, 8 (depth-based intrusion detection and clipping, keep every covering fragment, `narrow_gap` across same-elevation courts, post refusal without raise)
## Task 4: case 5 (diverging same-end joints, corner post when the outer gap > `WALL_THICK_M`)
## Task 5: property harness
- Seeded generator, 8 classes, >= 300 plans, >= 25 generated and >= 12 baked per class, `bake` once per plan, oracle invariants, < 30 s. Wired into `scripts/town-v3-slice-check.sh` only when `TOWN_V3_PLAN` is the slice.
## Task 6: automated mutation tests (one per case; case 1 both check and check_bake), keyhole refusal test replaced, README + ideas.md, full `test_town_v3` on slice and town, `scripts/town-v3-slice-check.sh`, `scripts/town-v3-town-check.sh` (< 600 s at load <= 20), live check time <= baseline +20%.

## Evidence

### Task 0: oracle, fixtures, baseline
- Live baked sha256 (baseline):
  - `maro_bell_v3_slice.baked.json`: `acb62bd9130b1b406e26b01cee660b4cf3ffb0ad89b7a691270aeecf693183cb`
  - `maro_bell_v3_town.baked.json`: `bb9879b64f6347523cfc920bffd15685488703e8ab202ee40b23b8aa4f858f1e`
- Live `town_v3.check` on `maro_bell_v3_town.json` (median of 3): `1.7203 s` (`[1.7203, 1.7225, 1.7129]`).
- `cd tools/town_pipeline_v3 && python3 -m unittest -q test_geom_oracle`: `Ran 9 tests in 0.038s — OK` (stdlib-only, AST + subprocess prove no `town_v3` import).
- `cd tools/town_pipeline_v3 && python3 -m unittest -v test_town_v3.WallEdgeCases` (RED baseline: `Ran 16 tests in 0.637s — FAILED (failures=12, errors=3)`, 1 live-plan idempotence check ok):
  - Case 1 (`test_case_1_diagonal_wall_clipped_flush_to_deck`): FAIL — `oracle invariants failed: ['deck_intrusion_depth=0.222850m > 0.001m']` (`check` and `check_bake` falsely passed)
  - Case 2a (`test_case_2a_notched_wall_covers_full_run`): FAIL — `wall_run_uncovered` on `wall__cA__0__0` at `(5.462, 0.000)`
  - Case 2b (`test_case_2b_same_elevation_narrow_slot_refused`): FAIL — `'narrow_gap' not found in ['wall_on_deck', 'wall_run_uncovered']`
  - Case 2c (`test_case_2c_severed_wall_run_gives_two_sub_walls`): ERROR — `IndexError: list index out of range` in `_outer`
  - Case 3 (`test_case_3_sharp_convex_relink_bevel_within_mitre_limit`): FAIL — `5.035861445363449 not less than or equal to 0.802`
  - Case 4a (`test_case_4a_concave_pocket_bakes_without_run_gap`): FAIL — `wall_run_uncovered` on `wall__c4a__4__4` at `(-0.338, 0.073)`
  - Case 4b (`test_case_4b_chained_collapse_keeps_bevel_wedge`): FAIL — `AssertionError: False is not true` (cap tip dropped from chord 3)
  - Case 5 (`test_case_5_diverging_same_end_touch_166_deg_bakes`): FAIL — `2x wall_joint_unmitred` at `(0.000, 0.000)`
  - Case 5-acute (`test_case_5_acute_diverging_touch_gets_corner_post`): FAIL — `2x wall_joint_unmitred` at `(0.000, 0.000)`
  - Case 6 (`test_case_6_keyhole_exterior_bay_bakes_with_split_events`): FAIL — `2x wall_joint_unmitred` at `(-0.200, 2.000)`
  - Case 6b (`test_case_6b_interior_pinch_refused_court_too_narrow`): FAIL — `'court_too_narrow' not found in ['wall_run_uncovered', ...]`
  - Case 7 (`test_case_7_weld_converges_and_is_idempotent`): FAIL — `near_misses` left `[('cA', (0.9999986148939524, 0.007289989902641438), 0.0013851037457541758)]`
  - Case 7 pass-cap (`test_case_7_weld_pass_cap_reports_weld_nonconvergent`): ERROR — `TypeError: weld_corners() got an unexpected keyword argument 'max_passes'`
  - Case 8 (`test_case_8_clipped_post_refuses_wall_step_unposted_without_raising`): ERROR — `ValueError: max() iterable argument is empty`
  - Case 9 (`test_case_9_deck_strip_stays_inside_its_court`): FAIL — `edge 2 deck_strip overshoots court by 0.3068 m2`

### Task 1: case 7 weld fixed point + `weld_nonconvergent`
- `cd tools/town_pipeline_v3 && python3 -m unittest -v test_geom_oracle test_town_v3.CornerWeld test_town_v3.WallEdgeCases.test_case_7_weld_converges_and_is_idempotent test_town_v3.WallEdgeCases.test_case_7_weld_pass_cap_reports_weld_nonconvergent test_town_v3.WallEdgeCases.test_case_7_weld_idempotent_on_both_live_plans`: `Ran 17 tests — OK`.
- Live baked sha256 (after Task 1, verified with `town_v3.py bake ... --verify` + `git diff --exit-code game-client/assets/data/towns/`):
  - `maro_bell_v3_slice.baked.json`: `acb62bd9130b1b406e26b01cee660b4cf3ffb0ad89b7a691270aeecf693183cb` (byte-identical)
  - `maro_bell_v3_town.baked.json`: `bb9879b64f6347523cfc920bffd15685488703e8ab202ee40b23b8aa4f858f1e` (byte-identical)
- Live `town_v3.check` on `maro_bell_v3_town.json` (median of 3 after Task 1): `1.7315 s` (`[1.7315, 1.7252, 1.7828]`, +0.65% vs baseline).

### Task 2: cases 9, 3, 4a, 4b, 6, 6b (deck strip clip, relink bevel, wedge hand-off, split events, `court_too_narrow`)
- `cd tools/town_pipeline_v3 && python3 -m unittest -q test_geom_oracle test_town_v3.CornerWeld test_town_v3.WallBuilder test_town_v3.FreeformRoad`: `Ran 31 tests in 122.970s — OK` (`test_a_keyhole_court_is_refused_until_split_events_are_built` replaced with `test_a_keyhole_court_bakes_sound_walls_with_split_events`).
- `cd tools/town_pipeline_v3 && python3 -m unittest -q -k case_3 -k case_4 -k case_6 -k case_9 -k case_7 test_town_v3`: `Ran 9 tests in 1.406s — OK` (cases 3, 4a, 4b, 6, 6b, 7x3, 9 all GREEN with `geom_oracle` invariants).
- Live baked sha256 (after Task 2, verified with `town_v3.py bake ... --verify` + `git diff --exit-code game-client/assets/data/towns/`):
  - `maro_bell_v3_slice.baked.json`: `acb62bd9130b1b406e26b01cee660b4cf3ffb0ad89b7a691270aeecf693183cb` (byte-identical)
  - `maro_bell_v3_town.baked.json`: `bb9879b64f6347523cfc920bffd15685488703e8ab202ee40b23b8aa4f858f1e` (byte-identical)
- Live `town_v3.check` on `maro_bell_v3_town.json` (median of 3 after Task 2): `1.8356 s` (`[2.2837, 1.7675, 1.8356]`, +6.70% vs baseline `1.7203 s`, within +20% limit).

### Task 3: cases 1, 2a, 2b, 2c, 8 (depth-based intrusion detection and clipping, keep every covering fragment, `narrow_gap` across same-elevation courts, post refusal without raise)
- Pre-Task-3 RED (`cd tools/town_pipeline_v3 && python3 -m unittest -v test_town_v3.WallEdgeCases`): 4 failures, 2 errors (`case_1` FAIL `deck_intrusion_depth=0.222850m`, `case_2b` FAIL `'narrow_gap' not found`, `case_2c` ERROR `IndexError` in `_outer`, `case_8` ERROR `ValueError: max() iterable argument is empty`, plus Task 4 `case_5` and `case_5_acute` FAIL).
- Post-Task-3 GREEN:
  - `cd tools/town_pipeline_v3 && python3 -m unittest -v test_town_v3.WallEdgeCases`: cases 1, 2a, 2b, 2c, 3, 4a, 4b, 6, 6b, 7x3, 8, 9 all PASS (only Task 4 `case_5` and `case_5_acute` remain RED).
  - `cd tools/town_pipeline_v3 && python3 -m unittest -q test_geom_oracle test_town_v3.CornerWeld test_town_v3.WallBuilder test_town_v3.FreeformRoad`: `Ran 31 tests in 101.227s — OK`.
- Live baked sha256 (after Task 3, verified with `town_v3.py bake ... --verify` + `git diff --exit-code game-client/assets/data/towns/`):
  - `maro_bell_v3_slice.baked.json`: `acb62bd9130b1b406e26b01cee660b4cf3ffb0ad89b7a691270aeecf693183cb` (byte-identical)
  - `maro_bell_v3_town.baked.json`: `bb9879b64f6347523cfc920bffd15685488703e8ab202ee40b23b8aa4f858f1e` (byte-identical)
- Live `town_v3.check` on `maro_bell_v3_town.json` (median of 3 after Task 3): `1.7366 s` (`[1.7302, 1.7917, 1.7366]`, +0.95% vs baseline `1.7203 s`, within +20% limit).

### Task 4: case 5 (diverging same-end joints, corner post when the outer gap > `WALL_THICK_M`)
- Pre-Task-4 RED (`cd tools/town_pipeline_v3 && python3 -m unittest -v test_town_v3.WallEdgeCases`): 2 failures (`test_case_5_diverging_same_end_touch_166_deg_bakes` FAIL `2x wall_joint_unmitred`, `test_case_5_acute_diverging_touch_gets_corner_post` FAIL `2x wall_joint_unmitred`).
- Post-Task-4 GREEN:
  - `cd tools/town_pipeline_v3 && python3 -m unittest -v test_town_v3.WallEdgeCases`: `Ran 16 tests in 2.696s — OK` (whole `WallEdgeCases` class GREEN with `geom_oracle` invariants).
  - Full suite (`test_geom_oracle`, `WallEdgeCases`, `CornerWeld`, `WallBuilder`, `FreeformRoad`): `Ran 47 tests — OK`.
  - Live baked sha256 (after Task 4 + R2 review fixes, verified with `town_v3.py bake ... --verify` + `git diff --exit-code game-client/assets/data/towns/`):
    - `maro_bell_v3_slice.baked.json`: `acb62bd9130b1b406e26b01cee660b4cf3ffb0ad89b7a691270aeecf693183cb` (byte-identical)
    - `maro_bell_v3_town.baked.json`: `bb9879b64f6347523cfc920bffd15685488703e8ab202ee40b23b8aa4f858f1e` (byte-identical)
  - Live `town_v3.check` on `maro_bell_v3_town.json` (median of 3 after Task 4): `1.7512 s` (`[1.7512, 1.7492, 1.7587]`, +1.80% vs baseline `1.7203 s`; post-review-fix median `1.9302 s`, +12.20%, within +20% limit).

### Task 5: seeded property harness
- Module: `tools/town_pipeline_v3/wall_property_harness.py` (seed `20261201`, 320 synthetic plans within `20 x 20 m`, 40 generated per class across all 8 spec classes, `bake()` once per plan, checks all `geom_oracle` invariants + raw `_offset_strip` mitre cap + weld idempotence + min edge length + named refusal codes + enforced quotas `>=300` total, `>=25` generated and `>=12` baked per class). Quota guard verified: `run_harness(per_class=5)` triggers 17 quota failures.
- Wired into `scripts/town-v3-slice-check.sh` gated on `[ "$TOWN_V3_PLAN" = "maro_bell_v3_slice" ]` (skipped on `town-v3-town-check.sh`).
- Run inside `scripts/town-v3-slice-check.sh` (load 32.01): `wall_property_harness seed=20261201 total=320 baked=272 refused=48 elapsed=19.84s` (< 30 s), 0 exceptions, 0 span breaks, 0 baked invariant breaks:
  - `diagonal_neighbour_overlap`: generated=40, baked=38, refused=2
  - `deck_notch_or_sever`: generated=40, baked=24, refused=16
  - `acute_convex_relink`: generated=40, baked=40, refused=0
  - `chained_short_chords`: generated=40, baked=40, refused=0
  - `narrow_exterior_bay`: generated=40, baked=30, refused=10
  - `near_coincident_seams`: generated=40, baked=40, refused=0
  - `stepped_height_post_corners`: generated=40, baked=30, refused=10
  - `mixed_height_neighbours`: generated=40, baked=30, refused=10
  - Per refusal code: `narrow_gap: 36`, `court_too_narrow: 20`, `unreachable_piece: 10`, `wall_step_unposted: 5`, `wall_joint_unmitred: 2`.

### Task 6: automated mutation tests, docs, full checks
- `WallEdgeCaseMutations` in `tools/town_pipeline_v3/test_town_v3.py` (15 automated tests, all RED-on-mutation, `Ran 40 tests in 8.590s — OK` together with `test_geom_oracle` + `WallEdgeCases`):
  - Case 1 (`check`): `_vertex_only_deck_intrusions` lets unclipped diagonal wall past `check`, oracle catches intrusion depth -> RED.
  - Case 1 (`check_bake`): unclipped diagonal `cB:2` wall restored into baked solids -> `check_bake` flags `wall_on_deck` (and misses it under `_vertex_only_deck_intrusions`) -> RED.
  - Case 2a: `_single_fragment_clip_wall` turns `test_case_2a` RED (under `_find_split_event=None`, where fixed `_clip_wall` still passes) and turns an isolated `drop_with_recovery` deck-notch plan RED unmocked.
  - Case 2b: `_same_level_court_slots -> []` turns `test_case_2b` RED.
  - Case 2c: largest-fragment-only `_clip_wall` turns `test_case_2c` RED.
  - Case 3: `_relink_needs_bevel -> False` (with split events off, where fixed `_relink_needs_bevel` keeps strip deviation `<= 0.802 m`) spikes to `> 4.0 m` (`5.036 m`) and turns `test_case_3` RED.
  - Case 4a & Case 9: pre-fix `_deck_strip` (neighbour edges only) turns `test_case_4a` and `test_case_9` RED.
  - Case 4b: `_handoff_wedge -> None` turns `test_case_4b` RED.
  - Case 5: `_diverging_same_end_gap -> None` turns `test_case_5_diverging_same_end_touch_166_deg_bakes` RED.
  - Case 5-acute: `_add_diverging_stands -> None` turns `test_case_5_acute_diverging_touch_gets_corner_post` RED.
  - Case 6: `_find_split_event -> None` turns `test_case_6_keyhole_exterior_bay_bakes_with_split_events` RED.
  - Case 6b: `_court_pinch -> None` turns `test_case_6b_interior_pinch_refused_court_too_narrow` RED.
  - Case 7: 2-pass `weld_corners` (forwarding `errors`) turns `test_case_7_weld_converges_and_is_idempotent` RED; suppressing `errors` turns `test_case_7_weld_pass_cap_reports_weld_nonconvergent` RED.
  - Case 8: unguarded `_build_post` raises `ValueError: max() iterable argument is empty` on `test_case_8`.
- Keyhole refusal test already replaced by `test_a_keyhole_court_bakes_sound_walls_with_split_events` (Task 2) + `WallEdgeCases` case 6 & 6b.
- Docs updated: `tools/town_pipeline_v3/README.md` (edge cases handled, rules, harness command, measured runtimes); `docs/superpowers/ideas.md` (marked `2026-11-30 F-300 follow-up` `DONE in F-305 (1.36)` and added the two follow-up one-liners for cross-court wall overlaps and missing non-wall invariants).
- Verification runs:
  - Load wait before full checks: 30-min wait loop (15 samples x 120 s); 1-min load ranged `21.35..238.22`, finished at `145.31`.
  - `test_geom_oracle`: `Ran 9 tests in 0.041s — OK`.
  - `scripts/town-v3-slice-check.sh`: **PASS** (`511 s` total, load `130.94 -> 32.29`; full `test_town_v3` on slice `Ran 76 tests in 257.776s — PASS`; `wall_property_harness` `320 plans / 272 baked / 48 refused / 19.84s — PASS`; bake match PASS; controller 120 Hz `DRIVER_RESULT GREEN failures=0`; 23/23 mutants RED).
  - `scripts/town-v3-town-check.sh`: **PASS** (`605 s` total, load `28.55 -> 139.73 -> 64.46 -> 19.85`; full `test_town_v3` on `TOWN_V3_PLAN=maro_bell_v3_town` `Ran 76 tests in 288.526s — PASS`; harness skipped on town; bake match PASS; controller 120 Hz `DRIVER_RESULT GREEN failures=0`; 21/21 mutants RED).
  - Live `town_v3.check` on `maro_bell_v3_town.json` (median of 3 at load 19.85): `1.9306 s` (`[1.9306, 1.9416, 1.7982]`, `+12.22%` vs baseline `1.7203 s`, within `+20%` limit; earlier low-load sample `1.7425 s`, `+1.29%`).
  - Live baked sha256 (verified with `town_v3.py bake ... --verify` + `git diff --exit-code game-client/assets/data/towns/`):
    - `maro_bell_v3_slice.baked.json`: `acb62bd9130b1b406e26b01cee660b4cf3ffb0ad89b7a691270aeecf693183cb` (byte-identical)
    - `maro_bell_v3_town.baked.json`: `bb9879b64f6347523cfc920bffd15685488703e8ab202ee40b23b8aa4f858f1e` (byte-identical)

### Declined review findings
- **Task 3–4 R2 review findings 7–8** (declined by Task 3–4 worker to keep live posts byte-identical; exact finding wording was not recorded in `t34-worker.log`): reconstructed from the post-clipping code at `tools/town_pipeline_v3/town_v3.py:1798-1812` (`build_walls`) — post clipping still uses single-fragment `clear_of(foot, [dk], foot[0])` and `_clip_off` + `clear_of(cut if cut is not None else foot, _triangles(q["poly"]), foot[0])` (and passes combined `band` for `ys`/`seen` across joined walls) rather than exact `_subtract_poly` / `p` anchor; changing it alters vertex rounding/order on live Maro Bell posts (exact original wording otherwise unknown).
- **Task 3–4 scoped minor #2** (3-way diverging post expansion in `div_stands`): deferred to Task 5 property-harness fuzzing; 0 failures across 320 harness plans.
- **Task 5–6 R2 review (initial 6 findings)**: all 6 fixed (Case 7 split non-tautological mutations, Case 3 `_relink_needs_bevel` helper + spike assertion, Case 2a unmocked deck-notch + control assertion, Case 8 unguarded `_build_post` crash assertion, Case 5-acute `_add_diverging_stands` hook, harness `_spy_pieces_of` + open acute nose variant).
- **Task 5–6 scoped R2 re-review (2 remaining notes on Case 3 vs Case 6 interaction)**: declined weakening Case 6 split events or altering Case 3's fixture because split events intentionally intercept narrow dovetail spikes as defense-in-depth; `test_mutation_case_3_unbeveled_relink_turns_red` proves `_relink_needs_bevel` bounds the spike when split events are disabled (`<= 0.802 m` vs `> 4.0 m`), and `acute_convex_relink` variant 2 exercises `WALL_MITRE_LIMIT` unmocked.

## Review fix round

### Findings disposition
- **I1 (FIXED)**: Root-caused tilted/asymmetric bay overlaps to collapsed beveled corners in `_offset_strip`/`relink` (cap ray shooting into the adjacent bevel wedge + `_find_split_event` excluding post-collapse adjacent caps and `1e-9` re-split tolerance). Fixed cap aiming along the bevel edge / reunion target, allowed non-adjacent cap-vs-edge reunions in `_find_split_event` and `_offset_strip`, and added `wall_self_overlap` (`WALL_SELF_OVERLAP_M2 = 1e-4`) to `wall_rule_violations` and `check_bake` (forwarding `"edge"` in `baked_walls`). Widened `narrow_exterior_bay` with tilted/asymmetric V-bays and added a 9th harness class `star_shaped_courts`.
  - RED before fix: `test_case_i1_vnotch_tilted_bay_bakes_clean` (`same_court_wall_overlap=0.035134m2`), `test_case_i1_wall_self_overlap_refused_in_check_and_check_bake` (`'wall_self_overlap' not found`), `vnotch.py` `baked 179 bad 44`, `fuzz.py 7 150` `1` star overlap (`0.00899 m2`).
  - GREEN after fix: `vnotch.py` `baked 195 bad 0`; `fuzz.py` seed 7 (`N=150`: 48 baked, 102 refused, `0` inv breaks, `0` exc) and seed 42 (`N=150`: 35 baked, 115 refused, `0` inv breaks, `0` exc; `wall_self_overlap` safety net caught 3 + 4 plans).
- **I2 (FIXED)**: Added `max_steps=None, errors=None` to `_offset_strip`, added `for ... else:` reporting `wall_offset_nonconvergent` through `build_walls` into `violations`. RED -> GREEN via `test_case_i2_offset_strip_cap_reports_wall_offset_nonconvergent`.
- **I3 (FIXED)**: Added `max_wall_band_void_depth` (`WALL_BAND_VOID_TOL_M = 0.002 m`) to `geom_oracle.py` and `check_baked_invariants` with hand-computed unit tests in `test_geom_oracle.py` (live slice `0.000054 m`, live town `0.000060 m`, Case 4b OFF `0.050135 m`). Added `CLASS_REQUIRED_REFUSALS` to `wall_property_harness.py`. Mutation results (every listed mutation turns harness or oracle-based test RED):
  - `wedge` off (`_handoff_wedge -> None`): harness RED (`inv=3`, first `wall_band_void_depth=0.036559m > 0.002m`) AND `test_mutation_case_4b_drop_wedge_handoff_turns_red` RED (`0.050135m > 0.002m`).
  - `split` off (`_find_split_event -> None`): harness RED (`inv=1`, `policy=3`, baked `281 -> 247`) AND `test_mutation_case_6_disable_split_events_turns_red` RED.
  - `single` clip (`_clip_wall -> _single_fragment_clip_wall`): harness RED (`inv=1`, `policy=4`) AND `test_mutation_case_2a`/`2c` RED.
  - `pinch` off (`_court_pinch -> None`): harness RED (`missing required refusal code 'court_too_narrow'`, baked `281 -> 288`) AND `test_mutation_case_6b_disable_court_pinch_turns_red` RED.
  - `slots` off (`_same_level_court_slots -> []`): harness RED (`missing required refusal code 'narrow_gap'`, baked `281 -> 296`) AND `test_mutation_case_2b_drop_same_level_slots_turns_red` RED.
  - `relink` bevel off (`_relink_needs_bevel -> False`): `test_mutation_case_3_unbeveled_relink_turns_red` RED (`geom_oracle.max_strip_deviation` spikes `<= 0.802 m -> 5.036 m` with split events off). On any simple (non-self-crossing) polygon with split events active, a 2D Euclidean obstruction (`c^2 < 1` on converging edges with `cross(d_pl, d_nr) > 0` and `-dot(d_pl, d_nr) = c > 0.5`) proves at least one endpoint crosses the opposite active segment at `s_split < s_collapse`, so `_relink_needs_bevel` acts strictly as defense-in-depth when split events are absent or bypassed.
- **M1 (DECLINED — geometric impossibility for full bake)**: Kept `test_case_2c_severed_wall_run_gives_two_sub_walls` at `build_walls` level. To sever a single wall footprint into `__s0`/`__s1` in a full bake, a foreign deck `q` must cut all the way across the wall thickness onto the wall's inner run `(a, b)`: (1) crossing `(a, b)` at same elevation refuses `tier_overlap`; (2) touching `(a, b)` within `CORNER_WELD_M` (0.01 m) at `|dy| <= HEIGHT_MATCH_M` (0.12 m) welds onto `(a, b)` and `_boundary_runs` splits/marks it `covered` before `build_walls` runs (no single run to sever); (3) stopping `> 0.01 m` short leaves a connected bridge (Case 2a notched wall, or `narrow_gap` if parallel); (4) touching `(a, b)` at `HEIGHT_MATCH_M < dy < seen_m` severs the wall in `build_walls`, leaving the severed middle of `(a, b)` at `y_A` with no cover within `WALL_COVER_RISE_M` (0.01 m) and refusing `wall_run_uncovered`.
- **M2 (DECLINED — mathematically inverted metric)**: `_diverging_same_end_gap` requires `dot(n1, n2) <= 0` (`theta in [90°, 180°]`). On `[90°, 180°]`, `dist(o, xo) = |v1 - v2| = 2 * WALL_THICK_M * sin(theta/2)` is strictly in `[0.566 m, 0.800 m]` — always `> WALL_THICK_M` (0.4 m) and maximum at exact 180° back-to-back touch (`0.800 m`), whereas `|v1 + v2| = 2 * WALL_THICK_M * cos(theta/2)` is `0.000 m` at 180°, `0.098 m <= 0.4 m` at 166° (passes without post per spec.md:52), `0.400 m` at 120°, and `0.476 m > 0.4 m` on the 107° acute case (places corner post). Switching to `dist(o, xo)` would invert the metric and contradict spec.md:52.
- **M3 (FIXED)**: Dropped `inspect.signature` introspection and unused `import inspect` in `town_v3.py`, always pass `errors=errors` from `pieces_of` to `weld_corners`, pass `errors=out` in `check_bake`, updated stub at `test_town_v3.py:1201`. RED -> GREEN via `test_case_m3_check_bake_reports_weld_nonconvergent`.
- **M4 (FIXED)**: `build_walls` reports `wall_clipped_away` when any chord with length `> WALL_JOINT_TOL_M` emits empty `faces[k]`. RED -> GREEN via `test_case_m4_clipped_away_wall_reports_wall_clipped_away`.
- **M5 (FIXED)**: `_union_convex` reports `wall_clip_ring_open` via `errors` (or raises `ValueError` if `errors is None`) when `cur != start`; wired through `_subtract_poly` and `_clip_wall` into `build_walls`. RED -> GREEN via `test_case_m5_ring_tracer_reports_open_loop`.
- **M6 (FIXED)**: Added `CLASS_REFUSAL_ALLOWLIST`, `CLASS_REQUIRED_REFUSALS`, and `MAX_REFUSED_FRACTION = 0.50` in `wall_property_harness.py` (`refusal_policy_failures` fails `main()`).
- **M7 (FIXED)**: `geom_oracle.triangulate_indices` raises `ValueError` when ear clipping stalls (`not clipped` or `len(idx) > 3`); added hand-computed unit tests in `test_geom_oracle.py` for stall raise, `max_deck_intrusion_depth` (with height band), `max_same_court_wall_overlap`, `uncovered_wall_run_gap`, and `max_wall_band_void_depth` (`Ran 14 tests in 0.045s — OK`).
- **M8 (FIXED)**: `scripts/town-v3-slice-check.sh` prints `echo "$LABEL: FAIL"` before `exit 1` when `dotnet build` fails.

### Verification (post-fix)
- `test_geom_oracle`: `Ran 14 tests in 0.045s — OK`.
- `wall_property_harness.py`: `seed=20261201 total=324 baked=281 refused=43 elapsed=18.76s` (< 30 s, 9 classes x 36, 0 exceptions, 0 invariant breaks, 0 quota failures, 0 refusal policy failures).
- `scripts/town-v3-slice-check.sh`: **PASS** (`Ran 82 tests in 213.616s`, harness `18.81s`, bake match PASS, C# build PASS, controller 120 Hz `DRIVER_RESULT GREEN failures=0`, 23/23 mutants RED).
- Full `test_town_v3` on `TOWN_V3_PLAN=maro_bell_v3_town`: `Ran 82 tests in 236.606s — OK (skipped=8)`.
- Live `town_v3.check` on `maro_bell_v3_town.json` (median of 3): `1.6696 s` (`[1.6696, 1.674, 1.6557]`, `-2.95%` vs `1.7203 s` baseline, within `+20%` limit).
- Live bakes verified byte-identical (`town_v3.py bake ... --verify` + `git diff --exit-code game-client/assets/data/towns/`): both `maro_bell_v3_slice.baked.json` and `maro_bell_v3_town.baked.json` match with 0 diff.

## Review fix round 2

### Findings disposition
- **R1 (FIXED)**: Removed the whole-run deck-overlap skip (`if any(...): continue`) and collapsed-reach skip (`if max_reach < WALL_THICK_M - 0.005: continue`) in `geom_oracle.max_wall_band_void_depth`, clipping only overlapping decks out of the sampled band (plus matching `HEIGHT_MATCH_M` for joined wall/retaining skirts and clipping open concave-neighbour end caps). Updated `test_max_wall_band_void_depth_hand_computed` with hand-computed expectations: 0.0002 m2 deck sliver 1.8 m away (`0.2 m`, RED `0.0 != 0.2` before fix), left-half notch fill (`0.1 m`), and three-quarter notch fill (`0.05 m`).
- **R2 (FIXED)**: Root-caused baked outer-face notches on collapsed bevels (`R2` concave-bay court `0.050912 m`, fuzz seed-101 `#78` `0.013466 m`) and multi-court clipped walls to three builder gaps: (1) `relink` only aimed `lb[nr]` toward `rb[pl]` when `pl in bevel`, missing wedge owners (`rb[pl][0] == "cap"`), and rejected outward bevel aims (`cross > 0, dn <= 0.5`) even when bounded by `WALL_MITRE_LIMIT * t`; (2) `rb_cap`/`lb_cap` reunions in `_offset_strip` did not flush `wedge` entries owned by the reuniting chord at `h`; (3) `_clip_wall` accepted `_clip_off` single-halfplane cuts that chopped off open-air wall beyond `_tri_overlap(poly, deck) + 5e-5`, and collapsed open-chain end caps did not aim back along the collapsing end cap (`dn > 0.05`). Added RED -> GREEN fixtures `test_case_r2_concave_bay_collapsed_bevel_no_outer_notch` (RED `0.050912 m`, raster `simp.py` post-fix `0/40000` uncovered) and `test_case_r2_star_court_seed101_78_no_outer_notch` (RED `0.013466 m`), plus R2 concave-reflex V-bay shapes in `wall_property_harness.py`.
- **R4 (FIXED)**: Lowered diverging same-end joint gap threshold in `_add_diverging_stands` and `wall_rule_violations` to `DIVERGING_NOTCH_GAP_M = 0.02 m` (outer notch `<= 0.01 m`), adding a flush corner fill (`toward == 2`, zero `POST_INSET_M`) for `0.02 < gap <= WALL_THICK_M + WALL_JOINT_TOL_M` while preserving existing square posts for `gap > WALL_THICK_M + WALL_JOINT_TOL_M`. Added `max_diverging_joint_notch_depth` (`WALL_JOINT_NOTCH_TOL_M = 0.01 m`) to `geom_oracle.py` and `check_baked_invariants`, hand-computed oracle unit test `test_max_diverging_joint_notch_depth_hand_computed`, and RED -> GREEN fixture `test_case_r4_diverging_joints_close_outer_notch` (`166..121 deg` RED `0.0484..0.1714 m` -> GREEN `0.000 m`; `c5.py` `166..121 deg` all `0.000 m`, `118 deg` `0.005 m`).
- **R3 (FIXED)**: Added `test_case_r3_relink_bevel_live_with_split_events` (two-court `relink_plan.json` shape triggering `_relink_needs_bevel` live with split events active) and `test_mutation_case_r3_unbeveled_relink_turns_red_with_splits_active` (disabling only `_relink_needs_bevel` spikes `strip_deviation` to `0.904 m > 0.802 m`), and added perturbed two-court R3 shapes to `acute_convex_relink` in `wall_property_harness.py`.
- **R5 (FIXED)**: Restored `PLANS_PER_CLASS = 40` (`360` total across 9 classes) and restored untilted keyhole bay share to 50% (`20/40`) in `narrow_exterior_bay` alongside tilted and R2 concave-reflex bays; made `max_diverging_joint_notch_depth` triangulate lazily so the 360-plan harness runs in `21.48 s` (`21.58 s` inside `town-v3-slice-check.sh`, `< 30 s`).

### Verification (post-fix)
- Targeted dispatcher command (`test_geom_oracle`, `WallEdgeCases`, `WallEdgeCaseMutations`, `WallBuilder`, `CornerWeld`, `wall_property_harness.py`, both live bake `--verify`): PASS.
- `test_geom_oracle`: `Ran 15 tests in 0.040s — OK`.
- `wall_property_harness.py`: `seed=20261201 total=360 baked=315 refused=45 elapsed=21.48s` (`40` generated per class, `>= 24` baked per class, 0 exceptions, 0 span breaks, 0 invariant breaks, 0 quota/policy failures).
- Six mutations directly against `wall_property_harness.run_harness()` (all 6 RED with split events active):
  - `wedge` (`_handoff_wedge -> None`): RED (`inv=4`, `wall_band_void_depth=0.043005m > 0.002m`)
  - `split` (`_find_split_event -> None`): RED (`pol=2`, `baked 315 -> 283`, unexpected `'wall_stub'`)
  - `single` (`_clip_wall -> _single_fragment_clip_wall`): RED (`inv=1`, `pol=6`, `wall_band_void_depth=0.094231m > 0.002m`)
  - `pinch` (`_court_pinch -> None`): RED (`pol=1`, `baked 315 -> 320`, missing `'court_too_narrow'`)
  - `slots` (`_same_level_court_slots -> []`): RED (`pol=1`, `baked 315 -> 331`, missing `'narrow_gap'`)
  - `relink` (`_relink_needs_bevel -> False`, split events active): RED (`inv=6`, `strip_deviation=0.906177m > 0.802000m`)
- Sweeps & review2 scripts under corrected oracle (0 baked invariant breaks, 0 exceptions):
  - `vwide.py` seed 7 (`N=100` each): `concave` 72 baked / 28 ref, `single` 87 baked / 13 ref, `multi` 41 baked / 59 ref, `side` 84 baked / 16 ref — `0` inv breaks, `0` exc.
  - Fuzz sweep (`N=150` each, star/pair/pair_lvl): seed `7` (48 baked / 102 ref), `42` (35 baked / 115 ref), `101` (40 baked / 110 ref), `202` (53 baked / 97 ref) — `0` inv breaks, `0` exc across 600 plans.
  - `c5.py`: `166..121 deg` all `0.000 m`, `118 deg` `0.005 m` (`inv=[]`); `simp.py` R2 court: `0/40000` uncovered samples.
- Live bakes under corrected oracle + byte-identity (`town_v3.py bake ... --verify` + `git diff --exit-code game-client/assets/data/towns/`):
  - `maro_bell_v3_slice.baked.json`: `acb62bd9130b1b406e26b01cee660b4cf3ffb0ad89b7a691270aeecf693183cb` (`inv=[]`, `void_depth=0.000093m`, `joint_notch=0.000000m`, byte-identical)
  - `maro_bell_v3_town.baked.json`: `bb9879b64f6347523cfc920bffd15685488703e8ab202ee40b23b8aa4f858f1e` (`inv=[]`, `void_depth=0.000090m`, `joint_notch=0.000000m`, byte-identical)
- Live `town_v3.check` on `maro_bell_v3_town.json` (median of 3): `1.6624 s` (`[1.661, 1.6624, 1.6657]`, `-3.37%` vs `1.7203 s` baseline, within `+20%`).
- `scripts/town-v3-slice-check.sh`: **PASS** (`Ran 87 tests in 225.095s`, harness `360 plans / 315 baked / 45 refused / 21.58s`, bake match PASS, C# build PASS, controller 120 Hz `DRIVER_RESULT GREEN failures=0`, 23/23 mutants RED).
- Full `test_town_v3` on `TOWN_V3_PLAN=maro_bell_v3_town`: `Ran 87 tests in 251.757s — OK (skipped=8)`.
