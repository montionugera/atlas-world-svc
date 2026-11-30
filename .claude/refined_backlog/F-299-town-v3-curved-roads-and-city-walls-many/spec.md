---
title: "Town v3 curved roads and city walls (many short pieces along an arc, ring first)"
id: F-299
status: refined
from_idea: I-383
---

# Town v3 free-form roads (curved, variable width): the road type, flat only

## Problem

Every road in town assembly v3 (F-296) is one straight rectangle between two nodes. The owner looked at the Maro Bell v3 plan on 2026-11-29 and said it reads as rectangles chained together, and asked for natural curves "like the river".

Evidence gathered that day:

- Splitting the inner ring into short straight pieces turning 15 degrees each (plan-only) passed the plan rules on 8 of 10 ring segments, but needed a wedge pad at every joint (12 pads, 24 extra paving pieces) and left 2 segments straight because a lot blocks each. Results: `~/.local/state/atlas-lane/i383-curved-ring/results.md`.
- One free-form test street (centreline points with a width per point, smoothed into one outline; 53.9 m, 5.0 to 7.5 m wide, two bends) loaded in the existing geometry loader unchanged and a headless walk found no snag, step or escape. The owner walked it and said "ก็โอเคนะ" (accepted for now, not locked). Branch `exp/i383-curved-street`, commit `987a72d63`, worktree `~/.local/state/atlas-lane/i383-proof-wt`.
- What that proof does NOT show: it was built by a separate script (`curved_street.py`) with its own checks. It never ran `town_v3.py` `check` or `bake`, the ground was flat, and it had no junctions and no lots. It proves that Godot can load and walk a curved polygon, nothing more.
- An independent design review (`~/.local/state/atlas-lane/i383-curved-ring/thinker-brainstorm.md`) recommended curving the road outline rather than chaining pieces, and getting "natural" from variable width and non-radial layout as much as from smoothness.
- A spec audit against the code (2026-11-29) found most rules already work on polygons of any shape (courts are free polygons; the plaza has 18 vertices). About 9 functions in `town_v3.py` assume a straight road, an estimated 250 to 400 changed lines, plus tests.

## Why now

Finish art has not started. Changing what a road is costs the generator and its rules now; after house kits and textures are fitted to straight frontages it costs the art too.

## Sketch

- A road in the plan may carry a centreline (control points) and a width per point instead of one straight run between two nodes. Straight roads stay valid; nothing is migrated.
- The generator derives the road from that one polyline. Rules and collision run on an outline with chord error at most 5 cm. Drawing uses `faces` with chord error at most 1 cm and minimum segment 0.25 m; `own_faces` cuts the fine faces. Neither is authored by hand.
- Rules that used the straight line between the two nodes use the centreline instead: the 3.5 m clear lane is the centreline offset by its half-width, width is checked at every sample, and generated walk lanes are offset centreline polylines (the driver already walks multi-point lanes).
- Joins: at a node shared by two free-form roads, both must have the same tangent and the same width there, compared unrounded. A free-form road end over a court or meeting a straight road follows the existing junction design (a road end over a court).
- Walls and railings stay one solid per chord, so the camera fade boxes stay small.
- Flat only in this slice. `check` refuses, with a named violation, a free-form road that is on a slope or stair, runs into a gate, or carries planting.
- Camera: no automatic alignment to the road direction (motion comfort rule, owner 2026-11-29).

Out of scope, each its own later idea: converting the Maro Bell ring and re-seating its lots on tangent chords (needs a route to regenerate the plan, since `author_maro_town.py` cannot run on release without `maro_bell_v2.json`); sloped free-form roads; curved city walls with towers; a second town built from a plan alone as the scale proof; a baked collision file for the server; speeding up the whole-town check.

## Acceptance criteria

- [ ] `town_v3.py` accepts a road with a centreline and a width per point and bakes it with no overlapping pieces within that road and no joint pads.
- [ ] Collision outline chord error is at most 5 cm and drawn faces chord error at most 1 cm on every free-form road; a test fails when either tolerance is loosened in the bake.
- [ ] The collision outline lies inside the drawn edge on walkable sides; a mutant that moves collision past the drawn edge turns red.
- [ ] The clear-lane and width rules follow the centreline: a mutant that pushes a mass 2 m into the outer edge of a curved road turns red, and a mass flush to the inner edge of the same road stays green.
- [ ] Generated walk lanes on a free-form road stay on its paving for their whole length; a lane that leaves the paving fails the lanes group.
- [ ] Three join cases bake with no `open_edge_uncovered` and pass the walk groups: free-form road to free-form road at a shared node, free-form road end over a court, free-form road to a straight road.
- [ ] `check` refuses a free-form road on a slope or stair, into a gate, or with planting, each with its own named violation and its own test.
- [ ] The slice plan gains one fixture street, free-form, joining a court and a straight road; `scripts/town-v3-slice-check.sh` exits 0 with a controller mutant on that street (barrier removed on a walled side) turning red, and every existing rule and all 21 existing mutants unchanged.
- [ ] `scripts/town-v3-town-check.sh` exits 0 on the unchanged town in at most 1000 s (930 s measured on 2026-11-29).
- [ ] The plan image shows paving and ground with a luminance contrast ratio of at least 1.5.
- [ ] The owner walks the slice with the fixture street and records one of: satisfied, accepted for now, rejected.
