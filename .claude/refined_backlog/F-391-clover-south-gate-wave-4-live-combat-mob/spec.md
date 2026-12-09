---
title: "Clover South Gate Wave 4: live combat, mobs, ROOM_IDS, EntityKeys, Asset Studio wiring"
id: F-391
status: refined
from_idea: I-478
---

# Clover South Gate Wave 4: live combat, mobs, ROOM_IDS, EntityKeys, Asset Studio wiring

Brief: `~/OpenBot/Shared/briefs/atlas-clover-south-gate-w4.md` (`TASK-ATLASWORLD-CLOVER-SOUTH-GATE-W4`, `#205`). Audy-Preflight PASS `35b15fd0`. `$0`: no 3D lookdev; both mob GLBs are already promoted in Asset Studio.

## Problem

`clover-south-gate` is a static showcase map: `spawnAreas: []`, absent from server-rs `ROOM_IDS`, and loaded through the legacy `default_play_terrain_zones()` (Ice/Sand/Mud overlays from `map-for-play`). Its two canonical monsters (Warm Soot-Puff, Clover Dew-Beetle) are not in `mobs.json`, `bestiary.json`, the Godot manifest or `EntityKeys.cs`.

## Sketch (5 sequential lane slices, one worktree)

1. `contracts-web`: `warm_soot_puff` (Lv2 Fire Formless) + `clover_dew_beetle` (Lv1 Earth Insect, passive) in `contracts/content/mobs.json`.
2. `content-docs`: 3 dry/flat `spawnAreas` in `content/maps/clover-south-gate.json`; `mob-warm-soot-puff` + `mob-clover-dew-beetle` in `content/bestiary/bestiary.json` (`region: millcross`).
3. `server-rs`: `ROOM_IDS` += `clover-south-gate`; `MapConfig::load` arm (embedded + disk-first + `.height.bin`); map-aware terrain zones (clover gets none of map-for-play's Ice/Sand/Mud); bestiary count 116 -> 118.
4. `godot-core`: `mob:warm_soot_puff` + `mob:clover_dew_beetle` pull-only creature entries in `game-client/assets/manifest.json`; `studio-pull` verifies sha256.
5. `godot-char-battle`: explicit `EntityKeys.ServerRsMob()` + `FormatMobDisplayName()` cases.

## Acceptance criteria

- [ ] `contracts` typecheck + catalog integrity tests pass with both mobs.
- [ ] `check_content.mjs --only=spine` and `check_world_digest.mjs --check` pass; map JSON <= 25 KB.
- [ ] `room_id_for("clover-south-gate") == "clover-south-gate"`.
- [ ] `MapConfig::load("clover-south-gate")`: 140x140, non-empty height grid, both mob types in spawn areas, zero Ice/Sand/Mud zones, every spawn box inside [0..140] and clear of static obstacles.
- [ ] Simulation test: clover room spawns both mob types; damage -> death -> respawn works.
- [ ] Bestiary catalog = 118 and both ids resolve.
- [ ] `studio-pull` exits 0 with sha256 match for both GLBs; manifest `anims` match the pulled GLBs.
- [ ] `EntityKeys` maps both server ids to the new manifest keys without the hash fallback; `dotnet build` green.
- [ ] `validate_org.py check-diff --lane <lane>` passes per slice; Stage 1 Parity Guard + Gate 1 pass; `psrw ship --no-deploy`.
