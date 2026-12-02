# Town pipeline v3 (F-296)

One plan JSON in, one baked JSON out. The scene draws and collides with the baked data only; game code places nothing.
Proof slice: `game-client/assets/data/towns/maro_bell_v3_slice.json` (outer south gate, bridge, main gate, avenue, plaza edge, one stair, terrace).
Whole town: `game-client/assets/data/towns/maro_bell_v3_town.json`, scene `maro_bell_v3_town_greybox.tscn` (same scene script and geometry builder, `baked_path` and `Title` set on the scene).

## Run

```bash
./scripts/town-v3-slice-check.sh                      # everything below, one command, exit 0 = green (about 6 minutes at low load; 511 s measured on 2026-12-01 at load 32-131 including the 20 s property harness; 23 controller mutants, each stopping at its first RED with `--first-red`)
cd tools/town_pipeline_v3 && python3 -m unittest -q test_town_v3      # data-only tests, no engine
python3 tools/town_pipeline_v3/wall_property_harness.py                # 320 seeded synthetic wall plans across 8 hard-shape classes (19.84 s measured on 2026-12-01; also run by town-v3-slice-check.sh on the slice only)
python3 tools/town_pipeline_v3/town_v3.py check <plan.json>
python3 tools/town_pipeline_v3/town_v3.py bake  <plan.json> <baked.json> [--verify]
~/.local/state/atlas-lane/walk-maro-v3-greybox.sh     # walk the grey box
./scripts/town-v3-town-check.sh                       # the same check on the whole town (about 9 minutes at low load; 605 s measured on 2026-12-01 at load 20-140, limit 1000 s; prints seconds and load per stage, runtime and case counts)
TOWN_V3_PLAN=maro_bell_v3_town python3 -m unittest -q test_town_v3    # data-only tests on the town (about four minutes)
~/.local/state/atlas-lane/walk-maro-v3-town-greybox.sh                # walk the whole town
```

## Whole town

- `maro_bell_v3_town.json` is the plan the pipeline reads. `author_maro_town.py` wrote it from the slice plan and `maro_bell_v2.json` and is kept as the record of how; `MARO_BELL_V3_TOWN_CHANGES.md` lists every road, court and lot that moved, merged or went, with the reason.
- Lots are seated flush on a road side or court edge at their own level, at the free place nearest their v2.4 centre. A side typed `ground` that the plan check or the bake's rim band refuses is retyped `wall`; a roof in jump reach of a higher walk is raised. No rule is relaxed for the town.
- A road end needs paving under it and a node with one road needs a court, so each ring bend off an avenue has a square court and each stair off an avenue has a short approach road inside the avenue.
- The plaza is two courts around the fountain mass. The fountain is marked `structure` (no door).
- `test_town_v3.py` and `controller_mutants.py` take the plan from `TOWN_V3_PLAN`; `FIXTURES` names the pieces each mutation breaks per plan. Every controller case generated for the town runs; nothing is sampled.

## Layers

1. **Walk skeleton.** Roads, courts, levels, stairs, ramps, wading floors, typed boundary edges, recovery volume.
2. **Massing and ground.** Gatehouse modules, city walls, building masses with doors, solved ground.
3. **Planting.** Beds, tree pits and trees, placed against a road.
4. **Finish.** Not started. Real meshes, textures and lighting are deferred, and so are market stalls (owner, 2026-11-28).

## What the plan declares and what the generator derives

| Plan | Derived |
|---|---|
| `gates[]`: node, approach node, opening, depth, tower width and height, lintel clearance | passage floor, two towers (their inner faces are the jambs), lintel mass over the passage, plinth footprint, anchors `abutment`, `stub_l`, `stub_r` |
| `city_walls[]`: `anchor` (a gate stub anchor id), length, height, thickness | wall mass starting on that anchor; a wall has no coordinates of its own |
| a road ending on a gate node | sits on the abutment anchor; deck plus two parapets must fit the opening |
| `masses[].door.edge` | door point (edge midpoint); must be within `scale_contract.door_apron_max_m` (1.5 m) of a road or court at the mass floor level |
| `roads[].sides`: one type, or `[right, left]` | side edges; `ground` means no wall, the ground continues at the rim |
| `scale_contract.player_reference_height_m` (0.94, the measured standing height of the player model) and `height_ratios` | every seen wall, kerb and door height in metres: ratio x reference. `railing` 0.62 = 0.58 m, `sit_rim` 0.36 = 0.34 m, `bed_kerb` 0.10 = 0.09 m, `above_head_wall` 2.55 = 2.40 m, `door` 1.60 = 1.50 m tall, `door_width` 0.95 = 0.89 m wide |
| `parapets`: `default`, `by_kind` (`gate`, `court`, `road`, `stair`, `ramp`), `by_piece`, `by_edge` (`"<piece id>:<edge index>"`), each naming a `height_ratios` kind | the seen height of each wall edge; the first match of edge, piece, kind, default wins. The plan holds no wall, kerb or door height in metres |
| `planting.beds[]` / `pits[]`: road, side, `from_m` (+ length, depth for beds) | rectangle flush to that road's edge, along its tangent; a pit is 2.2 m square |
| `planting.trees[]`: `in` (bed or pit id), `at` | trunk collider, 0.5 m square, 5 m tall |
| `ground_walks[]` | extra walk lanes over ground for the controller run |
| `roads[].centreline`: `[[x, z, width], ...]`, first and last on the `from` and `to` nodes (F-299) | a free-form road: one smooth outline, see Free-form roads |
| nothing | ground height grid, 2 m cells, drawn and collided from the same triangles |

## Free-form roads (F-299)

A road with `centreline` instead of `width` is free-form: control points with a width each, flat only. Straight roads are unchanged and bake byte-identical.

- The generator smooths the points (Catmull-Rom, 100 samples per span; the width settles to zero slope at both ends so the edge leaves a node along the road's tangent) and offsets the centreline by half the width on each side.
- Drawn edge: chords at most 1 cm from the true edge (picked at 0.9 cm), no segment under 0.25 m. Each end starts with a 0.25 m run straight along the end tangent, so a straight road or another free-form road with the same tangent and width meets it edge on edge. The walk solid carries these faces (`faces`, `shape: "freeform"`); `own_faces` cuts them like any other face.
- Collision outline (`top`, used by every rule and the collider): a subset of the drawn vertices, chords at most 5 cm from the true edge (picked at 4.5 cm), and a chord may only skip drawn vertices that lie outside it. So on the outside of a bend it is coarser than the drawing and inside it; on the inside of a bend it is the drawn edge itself. It never leaves the drawn edge.
- Walls, railings, retaining faces and barriers stay one solid per collision chord, so camera fade boxes stay small.
- Clear lane: quads along the centreline, sampled every 1 m, 3.5 m wide. Width rule: the narrowest sampled width.
- Walk lanes: centre and both sides 1 m in from the edge, as polylines sampled every 1 m (`<road>@centre`, `@left`, `@right`). Exits run on every free-form wall chord of 0.25 m or more (1 m for straight pieces).
- Joins: at a node with no court, a free-form road needs exactly one other road end, with the same tangent (cross product within 1e-9, facing the other way) and the same width (within 1e-9), compared unrounded. A free-form end alone at a node with no court (a `door` node too) is refused as `freeform_end_unterminated`. A free-form end over a court follows the road-end-over-a-court design.
- Fixture in the slice: `fx_street_south` (plaza court to `n_fx_bend`, 19.1 m, 5.0 to 7.0 m) and `fx_street_north` (`n_fx_bend` to `n_fx_join`, 17.4 m, 5.0 to 6.4 m), both walled, then the straight `fx_yard_lane` (5.0 m) into the walled court `fx_yard`. Teleport 6 is `n_fx_bend`.

## Walls: what is seen and what blocks

A wall edge bakes three solids that trace to the same plan edge (`edge`: `<piece id>:<edge index>`).
- Builder: wall boundary runs are oriented deck-left and chained end to start where the two inner faces meet within 0.3 m (and within half of each run) and their heights overlap at those ends, nearest pair first, the tighter turn winning a tie. Each chain is built as one offset strip, 0.4 m out from the deck edge: a joint is a mitre, or a bevel where a convex mitre would run past twice the thickness (a corner sharper than about 60 deg), both on initial setup and after `relink` on sharp convex niches; a run that a concave corner squeezes shut ends in a triangle where the faces meet, handing its bevel wedge across chained short-chord collapses to the next live chord; split events split non-adjacent advancing faces across narrow exterior bays (< 0.8 m) so both sides meet on the midline with paired end faces; each deck strip is clipped to its owning court polygon so short concave pockets never overshoot. Wall clipping against neighbouring same-band decks uses intrusion depth over triangulated overlaps plus overlap triangle centroids (catching diagonal corner cuts), subtracts the deck cleanly while keeping every run-covering exterior fragment (one notched wall or paired sub-walls when severed, never falling back to the unclipped wall), and refuses a clipped-away post cleanly with `wall_step_unposted` instead of raising. Diverging same-end corner touches whose footprints do not overlap pass when the outer gap is at most `WALL_THICK_M`, and receive a corner post when wider. `weld_corners` repeats to a fixed point (pass cap 16, reporting `weld_nonconvergent` on cap) so metre-long near-coincident seams converge idempotently. Same-elevation narrow court slots refuse as `narrow_gap` and walkable court interior pinches under capsule + margin refuse as `court_too_narrow`. Only a boundary run under 1 cm between two other runs of the same edge takes the type of its longer neighbour. Footprints are written to 0.1 mm.
- Newel posts (`post`): wherever two joined walls' tops differ at a shared corner (a railing meeting a sit rim, a stair wall meeting a flat rim), and wherever a wall end meets another wall it is not joined to (a third end at a three-way corner), a square post at least the wall thickness wide stands over the joint, as tall as the tallest joined wall top inside it, from the lowest joined base, with its own retaining face below and barrier above (`joins` lists the walls). Each of its sides sits 1 cm off the nearest deck edge or wall face, so it never shares a plane with one (coplanar tests on faces 35 m from the origin carry about 2.5 mm of noise). Walls under a post still share their mitre or bevel face, so a sharp concave corner never pushes a square end into a deck.
- Rules (`check` and `check_bake` run the same ones): `wall_stub`, a wall whose top is collapsed, self-crossing or runs backwards; `wall_joint_unmitred`, two wall ends at the same inner corner (1 mm) with overlapping heights that share no end face and stand under no post; `wall_step_unposted`, a shared end face whose two tops differ by more than 2 cm with no post over it; `wall_run_uncovered`, a point of a wall boundary run more than 0.75 mm from every wall, post and deck at its height (the height at that point, within 1 cm), measured exactly along the run, so any gap wider than 1.5 mm turns red; `railing_above_adjacent_walk` also holds a post to the tallest wall it joins; `solid_cap_open`, any solid, decor or water top that `_ear_clip` cannot split into n - 2 triangles. The bake and the scene split every top with the same `_ear_clip` (the scene has no fallback any more), so what is drawn is what collides.
- `wall`: the parapet or railing, drawn dark blue. It starts at its own deck and ends at the `parapets` height above it, at each end of the edge, so top and base both follow a slope (`bottom` holds the base height per corner).
- `retaining`: the face under the wall, from the deck down, drawn in the structure grey. From a lower surface (a stair under a terrace rim, the ramp under the forecourt, the river under the bridge) the player sees this grey face with the low railing on top, not one tall blue wall.
- `barrier`: not drawn, collides. It starts at the parapet top and ends above jump reach of every floor within 8 m, so nobody stands on or vaults the parapet.
- `barrier` is the only kind that is not drawn. Every floor is drawn. The camera pull-in collides with every kind except `barrier` and the see-through kinds `mass`, `retaining`, `wall` and `post` (collision layer 2, see Camera), so a barrier never pushes it.
- City walls and gate masses are `mass` and keep their plan heights. A gate's closing wall is seen at 2.4 m (`by_kind.gate`).

## Camera

The v3 scenes build the rig with `cameraCollision: true`; the shared rig default is off, so the v2 town keeps its camera. From the head pivot (feet + 1.15 m) a 0.2 m sphere is cast toward the orbit position against collision layer 2, which every solid except `barrier` and the see-through kinds carries (and the ground, paving, stairs, water floor, trees). The camera sits where the sphere stops, never closer than 0.25 m. It moves in at 5 m/s and eases back out at 3 m/s along the same ray (never a snap, see Motion comfort); the pitch is raised first so the camera stays 0.5 m above the surface under it, which leaves the pull-in as a last resort. Trees are not on layer 2 any more; they fade like buildings.

Buildings between the camera and the character start to turn see-through as they come near the view (visual only; collision is untouched and the solid still blocks the player). The kinds are `tests.camera.fade_kinds` in the bake (`mass`: building, gate tower, lintel, city wall, fountain; `retaining`; `wall`: railing; `post`: newel post). They sit on layer 4 and in group `camera_fade`, not on layer 2, so the camera keeps its full orbit distance through them.
- Every frame each fadeable solid's box is measured against the view corridor: the segments camera-to-head and camera-to-feet (so the camera end counts too). Within 0.3 m of the corridor the solid is at alpha 0.2; the alpha rises along a smoothstep to opaque at 2.5 m; each solid's alpha moves at most 2.5 per second. A solid beside the path begins fading before it blocks anything. Boxes, not exact surfaces: a long diagonal wall fades by its bounding box.
- A fading solid gets its own copy of the material (alpha blend, depth written, back faces culled) while it fades; at full opacity it gets the shared opaque material back. Nothing else turns transparent.
- Off by default in `TownWalkRig` (`CameraFadeMode`), so the v2 town is unchanged; `TownGreyboxV3` turns it on. Test hook `tests.camera.fade`: `proximity` (real), `blockers` (the old five-ray rule, a mutant), `off`, `all`.
- `fade_view_check.gd` (windowed `godot-bg`, `--cases=<baked>`): at one sample per road behind a mass, the dominant-colour share in the player's screen box must be at most 0.9 with fade on and at least 0.15 lower than with fade off. `--out=<png> --lane=<id> --index=<n> --yawk=<0..7> [--fade=off]` saves the real play-camera frame.

## Motion comfort

All limits live in one record, `TownComfort` (`game-client/src/World/TownComfort.cs`), used only by rigs built with `cameraCollision: true`; the v2 town keeps its old orbit, zoom and follow. No camera roll, bob, shake or FOV change anywhere; the horizon stays level. `walk_cases_driver.gd` group `comfort` (real rig, 120 Hz, injected mouse and wheel input) holds each limit:

| Limit | Value |
|---|---|
| Mouse orbit, yaw / pitch | 0.0035 / 0.0028 rad per px (was 0.0055 / 0.0045) |
| Orbit speed cap, yaw / pitch | 120 / 60 deg/s |
| Orbit acceleration, yaw / pitch | 480 / 240 deg/s2 |
| Orbit lead (target ahead of view) | 40 deg |
| Follow smoothing (critically damped, no overshoot) | 14 per s |
| Wheel step / zoom rate | 0.5 m / 3 m/s |
| Camera distance, pull-in / return | 5 / 3 m/s, never a snap |
| Camera height above the surface under it | 0.5 m (pitch is raised first) |
| Fade core / margin / min alpha | 0.3 m / 2.5 m / 0.2 |
| Fade rate | 2.5 alpha per s |
| Teleport and recovery cut | 0.2 s through black, for a jump over 3 m |

Mutants `orbit_cap_removed`, `distance_snap_restored` and `fade_only_when_blocked` must turn `comfort` red.

## World edge

Every outer (and inner) edge of the drawn ground carries an invisible `barrier` (`barrier__ground_edge_N`, `of: "ground"`): one run per straight stretch, 0.5 m thick on the outside, extended 0.5 m at both ends to close corners, from 0.5 m under the lowest edge ground to above jump reach of the highest floor within 8 m. Rule `ground_edge_open` demands exactly the runs the ground implies. The recovery volume stays as a backstop.

## Recovery

- A body with no floor under it for 0.25 s, down to the recovery volume, is put back at once.
- It goes to a point it walked through, at least 1 m back from where it last stood, so holding the key does not drop it again.
- A second recovery before it stands on a floor sends it to spawn.

## Ground

Height at a point is the lower of two values: a distance-weighted mean of the nearby paving levels, and a cap from every structure.
Each paving piece and gate plinth caps the ground at its own height minus 0.08 m for 3 m around it, then lets it rise at 0.5 m per metre.
Water caps it at the river bed (0.7 m under the water surface) and lets it rise at 0.8 m per metre, so every bank is walkable.
The 3 m shoulder is wider than a grid cell diagonal, so no ground triangle can cross a deck above it.

- Rim band: on every edge typed `ground`, the ground is 0 to 0.15 m below the rim (nominal 0.08 m).
- Where a lower structure or the river is close, the lower one wins and the higher piece stands as a retaining face. Only "never above" holds there.
- A `drop_with_recovery` edge becomes `ground` in the bake when the ground beside it is within one step (0.32 m) of the rim.
- The recovery volume still lies under everything; it now catches a body that leaves the edge of the ground grid.
- Ground exists within 12 m of any piece or mass, and everywhere inside the town hull (the convex hull of every piece, gate plinth and mass, plus one and a half cells). A hull vertex out of every source's reach takes its height from all sources.
- `ground.holes` lists every paving piece and grounded mass footprint. The scene clips the ground triangles against them, and `ground_at` answers nothing inside one.
- A grounded solid has no bottom face; only a floating mass (a lintel) has an `underside`. Nothing lies under paving or inside a mass to land on.

## Deliberate values

- Bed kerb 0.10 of the player height (0.09 m): steppable. The rules are kerb at most half the 0.32 m step limit and ratio at most 0.10. A bed is a walkable surface.
- Railing 0.62 of the player height on bridge, stair sides, terrace rim and every other wall edge; the central plaza rim is a 0.36 sit wall; gate closing walls are above head (ratio at least 1.90, authored 2.55 to stay about 2.4 m).
- The grey-box player capsule is 0.94 m (`TownGreyboxV3.PlayerCapsuleHeightM`); the shared rig default stays 1.24 m for the v2 town.
- Collider slot: two colliders that are not within a step of each other may not be 0.05 to 0.8 m apart (capsule 0.6 m + 0.2 m). Under 0.05 m counts as sealed, and so does a slot with a third collider in it.
- Headroom: a floating mass over a walkway needs 3.0 m clear under it.

## Rules

`check` (plan, refuses the bake): `edge_untyped`, `open_edge_uncovered`, `road_end_unterminated`, `level_change_without_stair`,
`corridor_too_narrow`, `tier_overlap`, `mass_on_walkway`, `mass_top_in_reach`, `shore_without_exit`, `unreachable_piece`,
`gate_unattached`, `gate_opening_exceeded`, `wall_unanchored`, `door_not_on_road`, `narrow_gap`, `ground_edge_unsupported`,
`planting_in_corridor`, `planting_misplaced`, `kerb_not_steppable`, `scale_ratio_out_of_range`, `walk_off_surface`,
`freeform_not_flat` (a free-form road that is a stair or ramp or changes level), `freeform_into_gate` (ends on a gate node, or its outline
overlaps or comes within 2 cm of a gate passage), `freeform_with_planting`, `freeform_zero_span` (two equal consecutive points, or a point
whose neighbours are equal, so the tangent vanishes), `freeform_outline_crosses` (the collision or drawn outline crosses itself),
`freeform_end_unterminated`,
`freeform_off_node`, `freeform_too_bent` (tighter than a radius of its widest width, or the outline centroid falls outside the outline,
which `polys_overlap` relies on), `freeform_join_mismatch`, `court_too_narrow`, `weld_nonconvergent`, and on the mitred walls `wall_stub`, `wall_joint_unmitred`, `wall_step_unposted`, `wall_on_deck` and `wall_run_uncovered` (as in `check_bake`).

`check_bake` (baked output, refuses the write): `untraced_node`, `terrain_above_deck`, `rim_band`, `wall_off_anchor`,
`bridge_outside_opening`, `planting_in_corridor`, `bed_off_tangent`, `tree_outside_bed`, `wall_top_standable`, `barrier_without_wall`,
`barrier_top_in_reach`, `ground_under_structure`, `railing_above_adjacent_walk`, `coplanar_overlap`, `ground_hole_inside_town`,
`chord_error_exceeded` (collision outline over 5 cm or drawn edge over 1 cm from the true edge, both ways, or a drawn segment under 0.25 m),
`collision_past_drawn_edge` (collision outline more than 1.5 mm outside the drawn edge), `wall_stub` (a wall under 0.25 m, a zero-area or untriangulable footprint, or an outer face collapsed or running backwards),
`wall_joint_unmitred` (two wall ends that meet, as above, do not share both the inner and the outer corner within 1 mm), `wall_run_uncovered` (a point of a wall boundary run more than 1 cm from every wall and every other deck at its height). Both measure the drawn edge on the baked `faces`:
the rim of the walk solid's top triangles, skipping the end caps and the part another walk top at the same height owns (the plaza under a
road end). The shortest-segment part measures the generator's drawn vertices, since a court edge legitimately cuts a baked segment short.

## Drawn faces

Every surface is drawn once. After the solids are built, the bake walks every drawn face (top, sides, underside, door and water prisms) in owner order (paving, stair and wading floor; mass; wall; retaining; bed and tree; door; water; then solid order) and cuts from each face whatever an earlier face already covers in the same plane, facing either way. A solid that lost any part carries `faces` (triangles, nine numbers each, 0.01 mm precision); the scene draws those instead of its prism. So a road end over a court, a railing end inside a gate wall, a retaining face against its deck side, a retaining top under another deck and a railing cap against a house wall are each drawn once. The collider still takes the whole prism, exactly as before: drawing from the cut faces is fine, colliding with them left hairline seams the controller fell through (three `roof_reach` cases red).

- `coplanar_overlap`: no two drawn faces (ground triangles included, the part inside a ground hole skipped) lie in one plane within 1 mm and share more than 4 cm2 of area at least 1 mm thick.
- `ground_hole_inside_town`: every ground cell inside the town hull has its ground, or the cell is a structure footprint (sampled at the cell centre and four quarter points).

## Tests

- `test_town_v3.py`: the slice passes both checks; one mutation per rule must turn it red (`MUTATIONS` on the plan, `BAKE_MUTATIONS` on the baked output). `WallEdgeCases` and `WallEdgeCaseMutations` cover the 9 synthetic wall-builder edge cases (F-305: diagonal deck intrusion check + check_bake, notched wall, same-elevation narrow slot, severed wall run, sharp convex relink bevel, concave pocket + chained collapse wedge hand-off, diverging same-end joints + acute corner post, keyhole exterior bay split events + interior pinch `court_too_narrow`, fixed-point weld + `weld_nonconvergent` pass cap, clipped post `wall_step_unposted`, and deck-strip court clip), validated by the independent stdlib-only `geom_oracle.py` (`test_geom_oracle.py`).
- `wall_property_harness.py`: 320 seeded synthetic plans within 20 x 20 m across 8 hard-shape classes (40 generated, >= 12 baked per class), baking once per plan and checking all `geom_oracle` invariants, raw `_offset_strip` mitre bounds, weld idempotence, and named refusal codes in under 30 s; wired into `scripts/town-v3-slice-check.sh` on the slice only.
- `walk_cases_driver.gd`: the real player controller at the engine's 120 Hz step. Groups: `lanes` (three lanes per road, the route, ground walks, both ways), `exits` (every boundary run; `ground` runs walk out and back), `roof_reach`, `under_tier` (also a ray straight down from inside each paving piece and mass, which must hit nothing), `blocks` (walk and sprint-jump straight at each tower face, wall stub and trunk), `sightlines` (a level ray at eye height, 0.9 of the player reference, from 0.3 m inside the deck outward across every wall lower than the eye, one per metre and 0.5 m clear of the wall ends; it may not hit such a wall), `scale` (the player model's mesh height and the collider capsule height, measured in the running scene, are each within 5% of `player_reference_height_m`). A plan probe may set `jump` and `max_recovery_m`. `exits` also runs `edge_probes`: sprint+jump from 1.5 m inside the ground edge, outward and 0.7 rad to each side, at up to 48 runs round the ground; no recovery may fire and the player may not pass the edge. `camera`: at every 3 m along every lane, 8 orbit directions, default distance, after 48 settled frames of the real rig: every see-through solid that the camera-to-head ray crosses or that contains the camera is at alpha 0.3 or lower; no solid is see-through unless one of the five rays crosses it; a camera shorter than the requested distance has a layer 2 collider within 0.35 m; the camera is in no drawn solid but a see-through kind, and the head-to-camera ray (layer 1) crosses nothing but barriers and see-through kinds. Prints the counts.
- `test_town_v3.py` `FreeformRoad` (slice only): one walk solid per free-form road, simple outline, no joint pad; chord errors printed and within 5 cm / 1 cm, and loosening either picking tolerance is refused; a collision vertex moved 0.1 m out is refused; a mass 2 m into the outer edge of the bend is `corridor_too_narrow` and a mass flush to the inner edge is green (the old node-to-node lane got both wrong); lanes stay inside the outline; the three join cases; one mutation per free-form refusal (a free-form road past a 0.1 m stub inside the main gate, a repeated end point, a point turning straight back, a loop across itself, an end alone at a door node among them); deleting every baked face of the street, or two top faces mid-road, is refused by `check_bake`. `WallJoint` mitres synthetic walls: short runs into a concave corner, narrow concave alcoves, a nearly parallel pair across a gap, an acute corner, stub chains and a chamfer, a stair end under an upper tier, three ends at one point, an aligned gap and a hairpin; each must bake a sound footprint that covers every run, or be refused. `PlanImage` prints the luminance contrast of paving (2.46), stairs (1.65) and beds (1.81) against ground, each at least 1.5.
- `controller_mutants.py`: broken bakes that must turn one controller group red. On a plan with a free-form road it adds `remove_barriers_on_the_freeform_street` (exits) and `freeform_lane_pushed_off_the_paving` (lanes); a plan without one still runs the 21.
- `baseline_v2.py`: the same rules on the old build's plan (`contract`, `layers23`, `cases`). Logs: `~/.local/state/atlas-lane/maro-v24-playtest-2026-11-28/f296-baseline-red/`.

## Known limits

- A railing on an upper rim is still above the head of a player lower down a stair or ramp beside it (the terrace rim from the stair, the forecourt rim from the shore ramp); only its 0.58 m is blue.
- A gate's closing wall beside the bridge end is 2.4 m by design (`by_kind.gate`).
- Thin corridor walls are not part of the slot rule.
- Ground still runs under garden beds and tree pits.
- A footprint smaller than one ground triangle would not be cut out of it.
- A wade-floor wall is a railing-height (0.58 m) parapet from the river floor, so it is under water and the barrier above it is unseen.
- Beds sit on flat roads only.
- Free-form roads: flat only, no planting, no gate or gate passage, and a join without a court must be tangent with equal width.
- A boundary run under 0.25 m (cut short where a road crosses a court edge) has no wall of its own and no exit case; the wall it lines up with, or the neighbouring mitred wall, reaches over it.
- Where three wall ends meet at one point, the mutual nearest pair is mitred and the third end stays square; `wall_run_uncovered` still holds round it.
- Outside the town hull, ground still ends 12 m from the nearest piece or mass, so the outer outline is stepped (placeholder).
- Town: a city wall is a straight run from a gate stub. The v2.4 wall arcs and wall towers are not drawn.
- Town: a road side has one type along its whole length, so one unsupported stretch makes the whole side a railing.
- Camera: a walk deck, stair or water floor between camera and character still pulls the camera in (5 m/s in, 3 m/s out, no easing between); only walls and masses fade. The return after a pull-in has no test: `walk_cases_driver.gd` prints the release frame count without asserting it.
- Camera: the pitch floor can tilt the camera on its own at up to 60 deg/s (about 8.8 m/s at 8.4 m reach), faster than the 5 m/s distance cap; neither that rate nor the 0.5 m clearance has a test.
- Camera: no test would catch removing the 40 deg orbit lead clamp.
- Camera: `fade_view_check.gd` picks its 12 samples from where the settled camera ends up, so `bridge_west_river` (the one failure before the proximity fade) left the sample set; it is not shown fixed.
- Camera: a faded solid freed while the rig lives would throw each frame (no `IsInstanceValid` check); nothing frees one today.
- A free-form road refused as `freeform_zero_span` is left out of the pieces, so a neighbour at the shared node also reports `freeform_end_unterminated`, `unreachable_piece` and `corridor_too_narrow` under its own name. The plan is still refused; the extra lines are noise.


## Layer 4 Finish — Full Town (`maro_bell_v3_town_finish.tscn`, F-311)

- **Scene:** `game-client/scenes/towns/maro_bell_v3_town_finish.tscn` (sibling to untouched `maro_bell_v3_town_greybox.tscn`)
- **Kit generator:** `python3 tools/town_pipeline_v3/build_town_finish_kit.py` → `game-client/assets/data/towns/maro_bell_v3_town_finish_kit.json` (`54/54` buildings across 6 districts via 2-surface trim atlas + 6 per-instance district palettes, `47` urban + `7` garden park layer-1 blocking prop colliders with `>= 0.90m` lane/exit clearance and `h <= 0.94m`)
- **120 Hz physics parity:**
  `godot-bg --headless --path game-client -s ../tools/town_pipeline_v3/walk_cases_driver.gd -- --cases=res://assets/data/towns/maro_bell_v3_town.baked.json --scene=res://scenes/towns/maro_bell_v3_town_finish.tscn`
- **GPU runtime & visual probes (`T01..T12`):**
  `godot-bg --path game-client -s ../tools/town_pipeline_v3/verify_finish_town.gd`
  `python3 tools/town_pipeline_v3/town_falsifier_gate.py --color-check /tmp/maro-v3-town-renders --suite town`
