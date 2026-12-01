---
title: "Close the 7 town v3 wall-builder edge cases on synthetic plans (F-300 follow-up)"
id: F-305
status: refined
from_idea: I-389
---

# Close the town v3 wall-builder edge cases on synthetic plans (F-300 follow-up)

## Problem

The town v3 wall builder (`tools/town_pipeline_v3/town_v3.py`) is clean on the live Maro Bell slice and town. On synthetic plans shaped like a second town it is not. `repro.py` next to this spec builds each case as a minimal plan. It was re-run on release/1.36 on 2026-12-01, and every case still fails:

| # | Case | Today | Measured |
|---|---|---|---|
| 1 | `deck_intrusions` (L1828) tests only the vertices of the wall/deck overlap; a wall cutting diagonally across a deck corner is never clipped or flagged | **bakes with the defect** (check 0, check_bake 0) | 0.0993 m2 of wall, 0.315 m deep, on walkable deck |
| 2 | `_clip_off` (L1040) / `clear_of` keep only the largest fragment and fall back to the unclipped wall | refused | 2a: 4.54 m of wall run lost; 2b: 2.01 m2 of wall left on the neighbour deck |
| 3 | `_offset_strip` (L904) `relink` lacks the `WALL_MITRE_LIMIT` bevel on a sharp convex niche | refused | 5.04 m spike (limit 0.80 m), 1.59 m run gap |
| 4 | the bevel wedge is lost when chained short chords collapse | refused | 0.0307 m2 wedge dropped, 1.71 m gap |
| 5 | `wall_rule_violations` (L1158) exempts only exact 180° corner-to-corner touches | refused | 2x `wall_joint_unmitred` at 166°, 0 m2 actual overlap |
| 6 | keyhole court: `_offset_strip` has edge-collapse events only, no split events | refused | 0.552 m2 wall-wall overlap across a 0.4 m neck |
| 7 | `weld_corners` (L308) stops after two passes; near-coincident edges about 1 m long do not converge | refused | 1.385 mm seam left, moves again on a second call, 1.20 m run gap |
| 8 | `build_walls` (L1134) crashes when a post's foot is clipped away from its walls | **`check` raises `ValueError`** | `max() iterable argument is empty` |
| 9 | `_deck_strip` (L1028) clips each deck strip only against its two neighbour edges, so a short concave-pocket edge's strip leaves the court | refused (it is the real cause of case 4a's 3.32 m gap) | 3.32 m run gap |

Root causes and fix directions with file:line: `~/.local/state/atlas-lane/i389/repro-report.md` (Gemini Neon high, 2026-12-01).

## Why now

The owner's aim for town v3 is faults that are impossible by construction, with few human checkpoints. A second town will bring courts that Maro Bell does not have: diagonal neighbours, niches, keyholes and near-parallel edges. Case 1 lets a defect through every check, which breaks that aim outright. Case 8 crashes the check. Cases 2-7 and 9 refuse plans a designer would reasonably draw, which pushes people to bend the plan around the builder.

## Sketch

Quality first: each case is closed at its root cause, and the tests measure geometry with an oracle that shares no code with the builder.

**Fix order** (coupled fixes land together, each step with its tests RED first):
1. Case 7: `weld_corners` repeats its pass to a fixed point (cap 16). It stays same-height only, never collapses an edge, and is idempotent. Hitting the cap reports `weld_nonconvergent` through an optional `errors` list that `derive`/`check` read; existing `pieces_of(plan)` callers keep their signature. A test hits the cap with a pass-cap parameter.
2. Cases 9, 3, 4, 6 in the offset strip: a deck strip is clipped to the owning court's polygon, not only to its two neighbour edges. `relink` applies the same `WALL_MITRE_LIMIT` convex bevel as the initial setup. A collapsing chord hands its wedge to the next live chord. Split events (a non-adjacent advancing edge hit before the current time) split the chain, so the two sides of a narrow *exterior* bay meet on its midline with paired end faces.
3. Cases 1, 2, 8 in clipping: detection uses intrusion *depth*, `max(boundary_dist(p, deck) for p in vertices(common) + [centroid(t) for t in triangles(common)]) > WALL_JOINT_TOL_M` over triangulated footprints, and clipping uses the same test. This catches case 1 (0.315 m deep) and keeps the live bakes, whose largest overlap is a 0.02 mm rounding sliver. Clipping keeps every exterior fragment that covers part of the wall's run `(a, b)`: one notched wall when the deck only notches it, and paired sub-walls when the deck severs it. It never falls back to the unclipped wall. A post whose foot is clipped away from its walls is refused with `wall_step_unposted`; nothing raises.
4. Case 5 joints: two walls whose same-end corners touch, whose outward normals diverge and whose footprints do not overlap are a valid joint when the open gap between their outer faces is at most `WALL_THICK_M`. Otherwise the builder places a corner post. Overlapping or unmitred head-to-tail joints stay `wall_joint_unmitred`.

**Expected outcome per case:**

| # | Outcome | Geometry |
|---|---|---|
| 1 | bake | diagonal wall clipped flush to the deck, intrusion depth <= 1 mm |
| 2a | bake | one notched wall around the neighbour's tip, run fully covered |
| 2b | refuse `narrow_gap` | a 5-8 cm air slot beside a 10 m drop edge is not buildable (the rule widened to courts at the same elevation) |
| 2c (new) | bake | a deck that severs a wall run gives two sub-walls with paired end faces, run covered on both sides |
| 3 | bake | convex bevel within `WALL_MITRE_LIMIT x WALL_THICK_M + 2 mm`, no run gap |
| 4a, 4b | bake | 4a cleared by case 9; 4b's 0.0307 m2 wedge carried across the collapsed chord, outer boundary watertight |
| 5 | bake | the 166 degree touch passes; an acute touch with a wider outer gap gets a corner post |
| 6 | bake | the `repro.py` keyhole is an exterior bay: its walls meet on the midline with paired faces |
| 6b (new) | refuse `court_too_narrow` | a walkable court pinched to 0.4 m inside is a plan defect (capsule plus margin, as `narrow_gap`) |
| 7 | bake | the 1.385 mm seam welds to <= 1e-6 m, idempotent within 1e-9 m, no edge under 1e-6 m |
| 8 | refuse `wall_step_unposted` | never raises |
| 9 | bake | deck strip inside its court, byte-identical live bakes |

**Invariants**, measured by `tools/town_pipeline_v3/geom_oracle.py`, a test-only module that imports nothing from `town_v3` and has its own triangulation and clipping:
- wall or post intrusion depth into any same-band walkable deck <= 1 mm;
- same-court wall-to-wall overlap < 1e-4 m2 (self-overlap, the keyhole case);
- every wall run `(a, b)` covered within `WALL_COVER_TOL_M`;
- raw `_offset_strip` output within `WALL_MITRE_LIMIT x WALL_THICK_M + 2 mm` of its run;
- weld idempotent within 1e-9 m, no edge under 1e-6 m.

**Property harness:** a seeded generator (plans within 20 x 20 m) with eight hard-shape classes: diagonal neighbour overlap, deck notch or sever, acute convex relink, chained short chords <= 0.35 m, narrow exterior bay < 0.8 m, 1-10 mm near-coincident seams, stepped-height post corners, and mixed-height neighbours. Each plan calls `bake` once (it runs `check` and `check_bake` itself). Every plan ends refused with a named code or baked with every invariant held by the oracle, and nothing raises.

Not in scope, filed as ideas lines rather than chased: cross-court wall-to-wall overlaps on the live plans (slice 4 pairs, max 0.166 m2; town 4 pairs; need a visual check), and invariants for door aprons, gate openings, cross-tier headroom, retaining and barrier footprints, and water bands. Also out: new town content, any visible change to the live Maro Bell slice or town, the F-296 camera items, and the F-301 visualizer follow-ups.

## Acceptance criteria

- [ ] Each case in the outcome table (1, 2a, 2b, 2c, 3, 4a, 4b, 5 plus its acute variant, 6, 6b, 7, 8, 9) is a named unit test in `test_town_v3.py`. Each is shown RED on the pre-fix commit (the output is recorded in the plan) and GREEN after, with the outcome and code in the table.
- [ ] Every baked case holds every invariant, measured by `geom_oracle.py`. A test proves the oracle imports nothing from `town_v3`, and the oracle has its own unit tests on hand-computed shapes.
- [ ] Mutation tests are automated: one per case, by monkeypatch or bake mutation, and each turns its test RED. Case 1's covers both sides: unclipped geometry in `check` and an unclipped wall put back into the bake for `check_bake` (`wall_on_deck`).
- [ ] `test_a_keyhole_court_is_refused_until_split_events_are_built` is replaced by the case 6 bake test and the case 6b refusal test. Every other existing refusal test still refuses with the same code.
- [ ] Case 7: a pass-cap test gives `weld_nonconvergent`; weld is idempotent on both live plans; `pieces_of` callers are unchanged.
- [ ] Property harness: at least 300 seeded plans, with at least 25 generated and at least 12 baked in each of the 8 classes; zero exceptions and zero baked invariant breaks; counts printed per class and per refusal code. It runs in under 30 s on the owner Mac, inside `scripts/town-v3-slice-check.sh` only when `TOWN_V3_PLAN` is the slice, so the town check does not run it twice.
- [ ] The live `maro_bell_v3_slice.baked.json` and `maro_bell_v3_town.baked.json` are byte-identical to before. If a fix cannot keep them identical, implementation stops and the per-solid diff goes to the orchestrator before anything is accepted.
- [ ] `scripts/town-v3-slice-check.sh` (part of Gate 1, the pre-ship check) and `scripts/town-v3-town-check.sh` both PASS; the town check stays under 600 s at load 20 or below; `town_v3.check` on the live town gets no more than 20% slower.
- [ ] `tools/town_pipeline_v3/README.md` lists the edge cases the builder now handles and the harness command; ideas.md marks the "2026-11-30 F-300 follow-up" line done with this feature's ID and adds the two out-of-scope lines above.

Audits: `~/.local/state/atlas-lane/i389/repro-report.md` and `spec-audit.md` (Gemini Neon high, 2026-12-01); all 8 audit findings folded in.
