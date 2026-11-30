---
title: "Sync Batch-2 V4 20 signed mobs (F5-F8) and add Godot mob death dissolve VFX"
id: F-288
from_idea: I-372
status: refined
---

# I-372: Sync Batch-2 V4 20 Signed Mobs (F5-F8) & Add Godot Mob Death Dissolve VFX

## Goal
Sync all 20 owner-approved Batch-2 V4 5-tier monster Asset Studio IDs (`F5 Rift Dragon Wyvern`, `F6 River Croc`, `F7 Sky Hawk`, `F8 Stoneback Turtle`) into `game-client/assets/manifest.json` and implement a clean Godot 4.7 Forward+ mob death dissolve/fade VFX (`mob_death_dissolve.gdshader` + `MobDeathDissolve.cs`) wired into both `Batch1SandboxArena` and live `EntityView`/`EntityManager`.

## Acceptance Criteria
- [ ] All 20 Batch-2 entries in `game-client/assets/manifest.json` (`mob:rift_dragon_*`, `mob:river_croc_*`, `mob:sky_hawk_*`, `mob:stoneback_turtle_*`) point to the verified V4 Asset Studio IDs from `logs/progress/batch2_asset_studio_ids.json` and pass `check_asset_manifest.mjs` + `validate.mjs`.
- [ ] `game-client/assets/shaders/mob_death_dissolve.gdshader` compiles with zero errors in Godot 4.7 Forward+ and dissolves skinned meshes cleanly from `dissolve_progress = 0.0 -> 1.0` using albedo texture preservation + glowing burn edge (`depth_draw_opaque`, zero translucent depth-sorting artifacts).
- [ ] `MobDeathDissolve.cs` smoothly triggers on mob death after initial collapse, emits lightweight rising magic-ash particles, fades out cleanly, and restores original materials + visibility 100% cleanly on arena respawn (no leaked override materials).
- [ ] Wired into both `Batch1SandboxArena.cs` (40-mob combat sandbox) and `EntityView.cs` / `EntityManager.cs` (live `server-rs` mob death + graceful detached dissolve on despawn).
- [ ] `dotnet build`, `PlaytestSandboxVerify` / `Batch1MobVerify` (with new death dissolve + respawn restore assertions), and real Godot 4.7 visual screenshot verification pass with 0 errors.
