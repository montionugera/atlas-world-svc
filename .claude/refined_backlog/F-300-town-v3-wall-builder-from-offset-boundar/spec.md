---
title: "Town v3 wall builder from offset boundary runs (replaces mitre patching; newel posts at height changes)"
id: F-300
status: refined
from_idea: I-384
---

# Town v3 wall builder from offset boundary runs

## Problem

F-299 (town v3 free-form roads) fixed visible wall-corner defects by post-processing per-edge wall boxes: mitring meeting ends, dropping stubs, absorbing covered runs. The live Maro Bell slice and town are clean (checks pass, owner satisfied 2026-11-30), but two independent reviews each found new ways for a valid plan to bake a broken wall: review-round-1.md (5 Important) and, after one fix round, review-round-2.md (4 Important), all reproduced with probe plans that are not in today's town:

- a tall upper-tier wall dropped because a low stair railing "covers" its run, leaving a multi-metre visible hole with 0 violations;
- 2.0–2.9 cm through-gaps between walls that pass `wall_run_uncovered`;
- concave alcoves whose collapse apex shoots 2.87 m past 2 m flanks;
- 3-way joints and freshly mitred ends that fail `wall_joint_unmitred` / `wall_stub` on valid plans.

Fixing A broke B twice: the patching approach is at its limit. A second town would be the first plan to hit these.

The remaining visible step: a sloped stair wall mitred to the flat plaza rim steps up to 0.18 m at the outer corner (plaza / `stair_craft_nw_entry`); removing it by geometry would loosen `railing_above_adjacent_walk`.

## Sketch

- Build walls per contiguous boundary run, not per edge: take the run's polyline, offset it by the wall thickness with one join rule (mitre with a limit, else bevel), then cut the offset strip into one solid per chord so the camera fade boxes stay small.
- A run ends where the edge type, owner deck height profile, or wall kind changes; at such an end put a newel post (a square post at least as wide as the wall, as tall as the taller side) instead of joining two walls of different height.
- No dropping or absorbing: a wall exists exactly where its boundary run is.
- Keep the rules (`wall_joint_unmitred`, `wall_stub`, `wall_run_uncovered`, `railing_above_adjacent_walk`); tighten cover tolerance to 1 mm.

## Acceptance criteria

- [x] Every probe case in review-round-1.md and review-round-2.md is a test, and each bakes with 0 violations and no hole, spike, inverted face or gap over 1 mm.
- [x] `wall_run_uncovered` uses a 1 mm tolerance and catches a 2 mm gap between two walls.
- [x] A wall is never removed from a boundary run that needs one; a test removes one and the rule turns red.
- [x] Every joint where wall heights differ carries a newel post; no outer-corner step is visible (the plaza / `stair_craft_nw_entry` corner is checked in a Godot screenshot).
- [x] Live slice and town bake, `scripts/town-v3-slice-check.sh` and `scripts/town-v3-town-check.sh` exit 0, town check within 1000 s.
- [x] The owner walks the town and records satisfied / accepted for now / rejected.

## Owner verdict

2026-11-30: **satisfied** ("พอใจ") after walking the F-300 town. Town check 993 s (cap 1000 s). Synthetic-plan follow-ups from the re-review are filed in docs/superpowers/ideas.md.
