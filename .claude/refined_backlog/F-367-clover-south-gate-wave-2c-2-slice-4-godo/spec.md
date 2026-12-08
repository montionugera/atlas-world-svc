---
title: "Clover South Gate Wave 2C-2 Slice 4: godot-client bespoke lookdev, obstacle parity and cold visual QA"
id: F-367
status: refined
from_idea: I-454
---

# Clover South Gate Wave 2C-2 Slice 4: godot-client bespoke lookdev, obstacle parity and cold visual QA

## Problem

After F-366 swapped Clover South Gate to the 4 bespoke `env:hearthbloom-*` landmarks, the Godot client still draws legacy procedural C# ghost buildings (kiln oven, workshop, stone toll arch, windmill, aqueduct piers/bridge) on top of them (Audy F-362 M1, Preflight M2), intercepts `env:maro-*` keys and stale `l3_aqueduct_arch_w1` refs, excludes grass with old footprints (Preflight M1), washes bespoke stone out with toon shading (Preflight M3), and loses shadow split/atlas settings on `ToggleMap()` (Audy L1, Preflight M4). `UnifiedMapDocument.RebuildStaticObstacles` never indexes `_authoredStaticObstacles` into the spatial grid and overwrites the 10.2x14.6 m kiln-mill rectangle with a 10x10 m square (Audy Slice 3 M3). `CloverSouthGateVerify.CheckAssets` checks only `env:maro-*` (Preflight H1).

## Why now

F-364..F-366 shipped on release/1.38 (b3350aa4). Brief: `OpenBot/Shared/reviews/hunting-zone-clover-south-gate/wave2c2-slice4-brief.md`.

## Sketch

godot-client lane only: `HuntingZoneV3Lookdev.cs`, `DayNightCycleController.cs`, `MapChunkStreamer.cs`, `CloverSouthGateVerify.cs`, `UnifiedMapDocument.cs`. Strip ghost buildings, keep pier/banners/lanterns/fences/waterfalls re-anchored, matte calibration + toll-arch Y clamp, authored obstacle indexing, warm lighting, layered horizon, translucent L3 water, grass variation, shadow restore, verify asserts.

## Acceptance criteria

- [ ] `BuildCloverHeroLandmarks` draws no procedural kiln oven, workshop, toll arch, windmill, aqueduct piers/arches or bridge; L4 pier, L1 banners/lanterns, meadow fences and L3 waterfalls remain.
- [ ] `TryCreateV3PropVisual` no longer intercepts `env:maro-{gate-tower,windmill,stone-arch-bridge,aqueduct-arch}`; no `l3_aqueduct_arch_w1` reference remains.
- [ ] `RebuildStaticObstacles` indexes authored obstacles into `_spatialObstacleGrid` and keeps the kiln-mill 10.2x14.6 m rectangle.
- [ ] `ToggleMap()` restores shadow splits, blend splits, atlas size and soft shadow quality.
- [ ] `CloverSouthGateVerify` asserts 4/4 hearthbloom keys at `ResolveTier.Bespoke` and spatial hits on `l1_toll_arch_pier_w`, `l3_aqueduct_pier_1`, `l2_hearthbloom_kiln_mill`; run PASS with `grass >= 12000`, `draw_calls <= 350`.
- [ ] 5 Forward+ Metal renders in `wave2c2-godot/`; cold `vision_qa` >= 8.0/10 with 0 P0/P1.
- [ ] `dotnet build` 0 warnings/errors, `audit_godot_imports.py --strict-3d`, `validate_org.py check-diff --lane godot-client`, `precheck.sh --no-install` pass.
