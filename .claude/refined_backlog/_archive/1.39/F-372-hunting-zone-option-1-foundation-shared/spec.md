---
title: "Hunting Zone Option 1 Foundation: Shared ALHG Heightmap SSoT & Generic Scene Loader"
id: F-372
status: refined
from_idea: I-459
---

# Hunting Zone Option 1 Foundation: Shared ALHG Heightmap SSoT & Generic Scene Loader

Source brief: `~/OpenBot/Shared/plans/2026-12-08-wave1-heightmap-loader-oracle-brief.md` (TASK-ATLASWORLD-OPT1-W1-HEIGHTMAP-LOADER, Audy preflight 4385c7c4).

## Problem

Server (`TerrainHeightfield`) and client (`TerrainElevation`) each evaluate analytic trig + terraces, so a sculpted hunting zone cannot share one authored height surface, and Clover South Gate visuals live in hardcoded C# (`HuntingZoneV3Lookdev`, zone-ID checks in `MapChunkStreamer`/`TerrainElevation`). The runtime Docker image does not ship `content/maps`, so a baked file would be missing in prod.

## Why now

Wave 1A of Option 1 (Biome-Kit pivot). Wave 0 (F-371) shipped; Wave 2 migrates `clover-south-gate.json` onto this foundation.

## Sketch

- ALHG v1 binary heightgrid (`content/maps/<zone>.height.bin`, LE: magic `ALHG`, u16 version=1, u16 flags=0, f32 x0, z0, cell>0, u32 nx>=2, nz>=2, nx*nz finite f32 row-major). Identical clamp + `u+v<=1` barycentric sampler in Rust and C#.
- Optional map JSON fields `heightmap`, `visualScene`, `biomeId`. A declared `heightmap` that is missing/invalid fails closed (no silent fallback).
- Commit 1 (lane server-rs): `BakedHeightGrid` in `server-rs/src/content/map.rs`, path resolution `[".", "..", CARGO_MANIFEST_DIR/..]`, Dockerfile runtime copies `content/maps` to `/app/content/maps`.
- Commit 2 (lane godot-client): `BakedHeightGrid.cs`, `ZoneAssetAnchor.cs`, `HuntingZoneSceneLoader.cs` (<=450 LOC, no zone IDs/coords); `TerrainElevation` grid path (exact nx*nz vertices), `IsFlatTerrain` checks HeightGrid first, Clover bay carve / `EnsureDefaultTerraces` / Clover hooks bypassed for scene-first maps; loader wired into both `PlaytestSandboxRoot` and `VerticalSliceRoot`.
- Out of scope: `content/maps/clover-south-gate.json`, `HuntingZoneV3Lookdev.cs`, `scripts/**`, `tests/**`, `art-source/LICENSES.md`.

## Acceptance criteria

- [ ] `cd server-rs && cargo test --lib content::map --jobs 2` passes, covering ALHG round-trip, diagonal split, edge clamping, fail-closed on missing/corrupt/NaN `.height.bin`
- [ ] `dotnet build game-client/GameClient.csproj` exits 0 with 0 errors
- [ ] Rust vs C# parity on one shared ALHG fixture across 1,000 deterministic points: max |rust_y - csharp_y| <= 0.001 m
- [ ] `grep -n clover-south-gate` over HuntingZoneSceneLoader.cs, BakedHeightGrid.cs, ZoneAssetAnchor.cs returns 0 matches; no `res://studio-cache/` in tracked .tscn
- [ ] Commit 1 touches only `server-rs/**`, Commit 2 only `game-client/**`; `validate_org.py check-diff` passes on each
- [ ] `./scripts/precheck.sh --no-install` passes and an independent falsifier review passes before `psrw ship --no-deploy`
