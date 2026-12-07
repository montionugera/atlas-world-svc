---
title: "Clover South Gate Wave 2C-1B: golden_alpine_meadow sky/fog, water_basin ground-flatten, bounded NW Great Lake, F-359 code fixes"
id: F-361
status: refined
from_idea: I-448
---

# Clover South Gate Wave 2C-1B: golden_alpine_meadow sky/fog, water_basin ground-flatten, bounded NW Great Lake, F-359 code fixes

Task `TASK-ATLASWORLD-CLOVER-SOUTH-GATE-W2C-1B`, sub-wave 2C-1B. Lane `godot-client` only:
the diff touches `game-client/src/World/**` and nothing else. Source brief:
`/Users/pasitnusso/OpenBot/Shared/briefs/clover-south-gate-wave2c-1b-godot-sky-lake.md`
(Audy §4 preflight `GO WITH NOTES`, msg `66b3cb3c`). Builds on F-359 (water_basin builder +
5-cam verify probe) and F-360 (rolling terrain, `skyPreset: golden_alpine_meadow`). `$0` paid credits.

## Problem

F-360 renders of `clover-south-gate` show a washed-out hazy sky, a `0.37 m` road trench
across the `water_basin` floor, no NW Great Lake (the NW cove sits at `-0.59..-1.44 m` dry
grass), and Audy's F-359 code findings: hardcoded personal screenshot path, authored-Y
delta only WARNs, a solid basin AABB collider that blocks the authored `3.6 m` bridge
corridor, unrotated `ResolveGroundIdAt` basin footprint, and ~60 per-piece rim materials.

## Why now

Wave 2C-2 landmarks and Wave 4 monster spawns build on this map's look and colliders.

## Sketch

1. `DayNightCycleController.Initialize` caches `mapId` + `skyPreset`; crisp cerulean sky,
   low fog (`<= 0.0008`), `FogAerialPerspective 0.65`, warm sun strictly when
   `mapId == "clover-south-gate" && skyPreset == "golden_alpine_meadow"`, 08:00–16:00.
2. `TerrainElevation` flattens the rotated `water_basin` rectangle with a `2.0 m` skirt
   after road flattening.
3. Rimless lake plane at `y = -0.35` bounded to the NW cove (`x <= -48 && z <= -24`) plus an
   outer NW apron; never full-map.
4. `CloverSouthGateVerify`: `ATLAS_CLOVER_SHOT_DIR` -> `ATLAS_VERIFY_OUT_DIR` -> temp dir;
   authored-Y `|delta| > 0.25 m` FAILs; prints and asserts `basin_delta <= 0.10 m`.
5. `UnifiedMapDocument` skips the synthetic basin collider when authored obstacles overlap
   it; `ResolveGroundIdAt` rotates by `-s.RotY`. `MapChunkStreamer` pools rim materials.

## Acceptance criteria

- [ ] Diff touches only `game-client/src/World/**`; `validate_org.py check-diff --lane godot-client --base release/1.38` prints OK.
- [ ] `dotnet build game-client/GameClient.csproj` reports 0 errors.
- [ ] Sky/fog override and `FogAerialPerspective` apply only when `mapId == "clover-south-gate" && skyPreset == "golden_alpine_meadow"`; other maps unchanged.
- [ ] Lake plane is bounded to the NW cove + outer NW apron; no water in NE/SE/SW valleys.
- [ ] `ATLAS_VERIFY_CLOVER_SOUTH_GATE=1 ATLAS_CLOVER_SHOT_DIR=... godot-bg --path game-client` (no `--headless`) prints `VERDICT PASS`, 0 capsule misses, 0 authored-Y failures, `basin_delta <= 0.10 m`, and refreshes the 5 PNGs.
- [ ] `./scripts/precheck.sh --no-install` prints GATE 1 PASS.
- [ ] Committed on `feat/F-NNN`, not shipped: stops before `psrw ship` for Gina inspection and Audy §4 audit.
