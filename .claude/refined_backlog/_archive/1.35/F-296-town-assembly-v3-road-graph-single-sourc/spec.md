---
title: "Town assembly v3: road-graph single source of truth + contract tests, proven on Maro Bell gate-to-stair route"
id: F-296
status: refined
from_idea: I-380
---

# Town assembly v3: road-graph single source of truth + contract tests, proven on Maro Bell gate-to-stair route

Owner direction, 2026-11-28: fewer people in the loop; guarantee problems cannot happen from the architecture up; build structure first and check it before anything pretty; prove on a small slice before any district or town rework.

## Problem

The owner's playtest of Maro Bell v2.4 (`game-client/scenes/towns/maro_bell_town_v2.tscn`, commit `684a93d0d`, reported "6/6 proof gates PASS") found defects that every gate missed. Evidence: `~/.m7-feedback.KEOx0M/`, analysis and probes in `~/.local/state/atlas-lane/maro-v24-playtest-2026-11-28/` (`findings.json`).

Reproduced on that commit with the real player controller or the builder's own data:

- Leaving any paving edge is an endless fall: 25 of 25 sampled edge points, about 516 m of exposed edge, no water volume, respawn or floor below.
- Two building collider tops are walkable from a terrace (`Lot_Res_Cottage_Mid3` by walking, `Lot_Res_Gatehouse_Out1` by a jump) because building colliders are half the building height.
- The lower floor sheet continues under the upper terraces; the player walks into the hill.
- Grass sits 0.7 to 1.05 m above the south bridge deck; gate, wall, bridge and ground miss each other by 0.1 to 1.7 m.
- A tree stands 0.9 m off the main avenue centreline; 24 trees were hardcoded in C#, not in the plan; 5 of 7 garden beds lie across a road; the bed kerb (0.34 m) is above the step limit (0.32 m).
- Paving stripes are shadow acne from the sun bias set in `MaroBellTownV2.cs` (0.02 / 0.85).
- House facades deliver 29 to 53 texture px/m against 500 to 580 for the sanctuary kit in the same scene.

One cause sits under four of the six complaints: what the player sees and what the player collides with are generated from different data by different scripts, and nothing ties planting, ground or structures to the roads. The gates test the collision world along 25 hand-picked waypoints, from aerial cameras, are run by hand, and feed the walk bot `dt = 1/60` while the game runs physics at 120 Hz.

## Why now

A second session patched instances after the playtest (`54ea00701`, `3fee53521`). Instance patches can be undone by the next layout edit because the architecture still allows every one of these faults. The owner wants the class of fault removed before more town work is spent.

## Sketch

### One source of truth

The town plan JSON is the only input. The road graph inside it (centrelines, widths, levels, junctions) is authored; everything else is derived or placed against it. Game code reads the plan and the baked output and creates no town content of its own.

### By-construction rules (the generator cannot emit a violation)

| Fault class | Rule |
|---|---|
| Fall off the world, no way back from water | Collision is derived from the same polygons and meshes that are drawn. Every boundary edge of walkable ground carries a declared type: `wall`, `stair`, `shore_with_exit`, `drop_with_recovery`. An untyped edge fails the build. A recovery volume under the whole town returns a fallen body to its last floor position. |
| Roof access | A building collider is the full height of its mesh. A walkable roof needs an explicit `roof_walkable` flag in the plan. |
| Planting or props in the walk line | Corridor polygons are generated from the road graph first. Beds, trees, stalls and planters can only be placed in the remainder, aligned to the adjacent road tangent. |
| Gate, wall, bridge and ground not meeting | A gatehouse is one module that owns its plinth, jambs, wall stubs and bridge abutment. Walls and bridges attach to its anchor points. Terrain height is solved from paving, bridges, plinths and retaining walls with a blend band. |
| Dead ends, stairless level changes | Every road ends at a door, gate, stair or another road. Every level change on a road has a stair. Paving is laid only on corridors, door aprons and named courts. |
| Floor under an upper tier | Level polygons do not overlap in plan; each tier edge is a typed edge. |

### Four layers, each gated before the next starts

1. **Walk skeleton (grey box):** roads, plazas, levels, stairs, bridges, water edges, collision. No art.
2. **Massing and ground:** building boxes at true size, gatehouse modules, solved terrain.
3. **Planting and props:** placed in the corridor remainder only.
4. **Finish:** real meshes, textures, lighting.

### Three test layers

1. **Plan contract tests** (pure data, under 1 s, no engine): edge types complete; road termination and stairs at level changes; clear width at least `scale_contract.min_walkway_clear_m`; no lot top within step or jump of a walkway unless `roof_walkable`; gate, wall and bridge share anchors.
2. **Plan-to-bake contract tests** (seconds, reads the baked meshes and scene): walkable collision footprint equals drawn ground footprint; no terrain above a deck or paving; every scene node traces to a plan id; per-building finish numbers (lower 3 m texel density at or above the threshold, props are separate meshes, normal map present).
3. **Controller tests** (the real `PlayerD` controller at the engine's physics step, about 2 s headless): route walk both ways and up and down on three lanes per road; deliberate exit over every typed edge and into water returns to a floor within 5 s; walk and jump from every stair landing toward roofs never lands inside a lot footprint.

### Test honesty rules

- Each test is first run on a checkout pinned at `684a93d0d` and must be red there.
- Each rule has one mutation case (move a tree onto a road, delete a stair, halve a building collider) that must turn its test red.
- The tests run from `scripts/precheck.sh` (Gate 1 (pre-ship check)); layer 3 and the visual captures run through `godot-bg`.

### Human checkpoints (two, both the owner)

1. Walk the grey box for five minutes after layer 1 is green: is the route readable and pleasant.
2. Same-angle player-camera stills (gate, bridge, bed, paving, one facade at 2.5 m and 8.4 m) and a walk clip, before versus after, with an independent checker pass against R01 to R06 first.

### Proof slice

About 112 m: outer south gate, south bridge, main gate, avenue past the guild bed, plaza south edge, one stair to the second terrace, plus one house facade on that route and one roof micro-case. Built through all four layers in a new scene; shared scenes and the other five districts are not touched.

Facade: try a higher-resolution re-texture of one house first (the source texture is crisp at 1:1 on a shattered UV layout); if it still fails the density threshold or the owner's eye, rebuild the lower 3 m as a modular skirt with separate props.

### Stop and change strategy when

- Collision cannot be derived without hand-placed colliders per spot: derive from baked meshes instead.
- The shadow bias fix detaches contact shadows and three tuning attempts do not settle it: raise shadow resolution and shorten range instead.
- The re-textured facade fails: go to the modular skirt.
- The owner rejects the grey-box walk: fix the plan, not the art.

### Open points

- The texel density threshold (proposed 256 px/m on the lower 3 m) is a judgment computed for a 1080-high view; the owner's frame is 2048 x 1317. Re-measure at that size before locking.
- The v2.4 plan itself has faults a generator cannot hide (the rampart walk crosses levels four times with no stair). The slice does not include them; town-wide rollout will need plan edits.
- Not known which of these the two post-playtest commits fixed or moved. The baseline stays `684a93d0d`.
- No guarantee covers a fault class nobody has seen yet. Checkpoint 1 exists for that.

## Acceptance criteria

- [ ] A checkout pinned at `684a93d0d` exists and every test in the three layers is recorded red on it, with the log kept.
- [ ] Each by-construction rule has a mutation case that turns its test red.
- [ ] On the proof slice, all three test layers are green and run from `scripts/precheck.sh`.
- [ ] On the proof slice, the real controller cannot be made to fall without recovery, reach an unflagged roof, or stand under an upper tier, in the layer 3 run.
- [ ] No town content on the slice is created by C#; every scene node traces to a plan id.
- [ ] The paving stripe metric on lit paving is within 10% of the shadows-off value at the plaza and at one slate terrace camera.
- [ ] One facade on the slice meets the locked texel density on its lower 3 m, with door and barrel as separate meshes.
- [ ] The owner has walked the grey box and recorded satisfied, accepted for now, or rejected.
- [ ] Before and after stills from the same player-camera poses and one walk clip are on the edit host review surface, checked by an independent checker, then judged by the owner.
- [ ] No shared scene and no district outside the slice is modified.
