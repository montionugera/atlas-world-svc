---
title: "Clover S3C maro-clean foliage swap, legacy blob-tree retirement and structural upgrade"
id: F-385
status: refined
from_idea: I-472
---

# Clover S3C maro-clean foliage swap, legacy blob-tree retirement and structural upgrade

## Problem

After F-383 (Clover S3B) Audy L127 still fails `clover-south-gate` on Stage 3C Dual-Ref Cold Visual QA: the 3 legacy sculpted-blob trees (`maro-bell-v3/kit/maro_hero_tree_{emerald,blossom,meshy}.glb`) read as lumpy blobs in both Clover and Maro Bell V3; low shrubs keep a yellow-green leaf-card speckle; and four structural blockers remain: `P0-1` Dew Basin water invisible at eye level from the bridge (square terrain cutout shows), `P0-2` stray blue arrival banner on a white masonry block crowding the arrival sign, `P0-3` placeholder kiln shed (flat boards, grey cylinder chimney, neon-orange door quad) and bare terraces, `P1-3` untextured pastel sine-wave horizon ridges. `P1-1` sparse spiky grass tufts over flat green ground.

## Why now

Wave S3C, brief `OpenBot/Shared/briefs/atlas-clover-s3c-maro-clean-upgrade.md` (#286). Owner chose Option A2 + maro-clean swap and legacy blob-tree retirement on 2026-12-09 (`e2d7ae7f`, `83a2981c`, `c836f695`) to reach >= 8.0/10 before Wave 4. Audy preflight PASS `123c25f3`. $0 budget: local `maro-clean` assets only. A Meshy hero kiln-shed GLB is being prepared in parallel, so the kiln shed must be one isolated node that a single GLB instance can replace.

## Sketch

`game-client/**` only (godot-client lane; no edits to `scripts/verify_hunting_zone_stage1.py`, `tests/**`, `content/maps/*.height.bin`):
1. Trees: 6 Hearthbloom tree prefabs, `biome_hearthbloom_meadow.tres:69-71`, `HuntingZoneV3Lookdev.cs:36-38`, `MaroBellV3Verify.cs:33-35` repointed to `maro-clean/tree_{emerald,blossom}_fluffy.glb` at uniform scale; delete the 14 legacy kit files.
2. Shrubs: Clover low bushes/hydrangeas -> `bush_emerald_large.glb`, `bush_blossom_small.glb`, `hydrangea_planter_clean.glb`.
3. Grass: Hearthbloom ground + grass root matched to `mat_meadow_ground.tres` (warm olive shadow, golden-green tips), denser softer carpet within fps/draw-call budget.
4. Structure: `BasinWater` lifted/framed with `mat_water_basin`/wet-bank stone so it reads from the bridge; `arrival_banner_pole_01` removed; kiln shed rebuilt as one `KilnShed` Node3D (ashlar base, oak-timber frame, terracotta roof, masonry chimney) using maro-clean materials, swappable for one GLB; terraces framed with `curb_border_straight.glb` + wheat; `HorizonRidges` retextured with `mat_cliff_rock`-style layered rock/meadow + `maro_cliff_outcrop_a.glb` and depth fog.

## Acceptance criteria

- [ ] Commit touches only `game-client/**` (plus psrw backlog bookkeeping)
- [ ] `git grep maro_hero_tree -- game-client` returns nothing and the 14 legacy kit files are gone
- [ ] Every tree instance uses uniform scale (x == y == z) on the fluffy GLB
- [ ] `KilnShed` is a single Node3D under `Massing/L2_KilnYard` whose children can be replaced by one GLB instance without touching siblings
- [ ] `dotnet build game-client/GameClient.csproj` 0 errors
- [ ] `audit_godot_imports.py --assets-dir game-client/assets --strict-3d` 0 errors
- [ ] Real-GPU `ZoneShowcaseCapture` writes 01-05 + `S2_topdown_plan.png` + `gpu_report.json` to `/tmp/clover-s3c-renders/` with fps >= 55 and draw_calls <= 350
- [ ] `verify_hunting_zone_stage1.py --all-scene-zones --gpu-report /tmp/clover-s3c-renders/gpu_report.json` RESULT: PASS
- [ ] `MaroBellV3Verify` V3/V5 renders combined into `/tmp/clover-s3c-renders/maro_bell_trees_check.png`
- [ ] `./scripts/precheck.sh` GATE 1 PASS
- [ ] Not shipped: branch handed to Gina + Audy for Stage 3C Dual-Ref Cold Visual QA (>= 8.0/10, 0 P0/P1)
