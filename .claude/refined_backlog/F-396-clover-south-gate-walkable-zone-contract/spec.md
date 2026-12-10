---
title: "Clover South Gate walkable-zone contract and 8 playtest P1 fixes (#326)"
id: F-396
status: refined
from_idea: I-483
---

# Clover South Gate walkable-zone contract and 8 playtest P1 fixes (#326)

Canonical brief (owner-approved 2026-12-10, Audy preflight PASS ff3f4f50):
`/Users/pasitnusso/OpenBot/Shared/briefs/atlas-clover-playtest-polish-326.md`.
Contract SSoT: `docs/walkable-zone-contract.md` (copied from the shared brief).

## Problem

Owner live playtest (2026-12-10, `playtest-triage-2026-12-10.md`) found 8 P1s that automated
gates missed because `ZoneShowcaseCapture.cs` hid the avatar and used a static probe camera:
oversized grass (#1), oversized jars/stair risers (#2b), stair leg clipping (#3), grass
through paving/stairs (#4), foreground lens clipping (#5), bridge abutment water drop (#6),
walk-through boulders (#7: `RebuildStaticObstacles()` never indexes `_authoredStaticObstacles`
into `_spatialObstacleGrid`; 9 `kit_shoreline_boulder_arc_*` have no `staticObstacles[]`),
grass through shrine/lamp plinths (#8). `#2a` (maro_folk_girl 0.94 m) stays in `#316`.

## Why now

Owner approved the Mandatory Walkable-Zone Contract and this fix wave (`#game-world` seq 1672).

## Sketch

4 disjoint lanes in one worktree (team-org.json): content-docs (contract doc + 9 obstacles),
godot-world-audio (grass, scene/prefab scale, obstacle grid, walkable surface helper,
verifier), godot-core (SmartCameraOccluder collider pullback), godot-char-battle
(PlaytestSandboxRoot grounding/camera/1.40 m scale hook). `content/maps/clover-south-gate.height.bin`
untouched. No `atelier/asset-forge/**` edits.

## Acceptance criteria

- [ ] `docs/walkable-zone-contract.md` exists with the 4 contract headers.
- [ ] `content/maps/clover-south-gate.json` `staticObstacles[]` keeps all existing entries and adds 9 `kit_shoreline_boulder_arc_*` boxes; `check_content.mjs` and `cargo test` (spawnAreas clearance) pass.
- [ ] `RebuildStaticObstacles()` indexes authored obstacles into `_spatialObstacleGrid`; `ResolveObstacleCollision()` pushes a probe out of >= 2 boulders/shrine (asserted in ZoneShowcaseCapture).
- [ ] Grass blade max height <= 0.22 m and width <= 0.05 m; `CarpetRouteMargin >= 0.25`; 0 tufts inside exclusion AABBs (asserted).
- [ ] `L2_StoneStair` riser 0.18–0.22 m (hard fail > 0.24); jars 0.45–0.85 m in scene + waystation prefab.
- [ ] Walkable surface grounding on stair + bridge deck/abutment within <= 0.05 m foot-to-surface; bridge approach step <= 0.12 m (asserted).
- [ ] `MainCamera` collider-raycast pullback wired to `_zoneScene`; verifier asserts lens clear of foreground colliders.
- [ ] Every ZoneShowcaseCapture render shows the visible avatar at 1.40 m; contact sheet at `/Users/pasitnusso/OpenBot/Shared/reviews/hunting-zone-clover-south-gate/playtest-polish-326-verify.png`.
- [ ] `clover-south-gate.height.bin` sha256 unchanged; BakedHeightGridParity <= 0.02 m.
- [ ] Gate 1 precheck green; `psrw ship --no-deploy` into release/1.40; no promote.
