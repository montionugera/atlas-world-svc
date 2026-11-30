---
title: "Wire Batch-1 20-mob combat arena into Godot Playtest Sandbox"
id: F-272
status: refined
from_idea: I-356
---

# Wire Batch-1 20-mob combat arena into Godot Playtest Sandbox

## Problem

F-269 registered all 20 Batch-1 5-tier monster GLBs (Goblinoid, Wolf/Time Shard, Golem, Sporecap) into `game-client/assets/manifest.json` and verified them headless, but `PlaytestSandboxRoot.cs` still spawns only the 3 legacy Bell Terrace dummies. Players and developers cannot yet walk up to, visually inspect, or combat-test the 20 Batch-1 mobs inside the interactive Godot Playtest Sandbox (`scripts/run_playtest.sh`).

## Why now

The owner explicitly directed wiring all 20 Batch-1 mobs into Playtest Sandbox so they can walk around, inspect scale/animations, and combat-test all 4 families directly in Godot 4.7 Forward+ (`0 cr`).

## Sketch

1. Add a modular `game-client/src/World/Batch1SandboxArena.cs` manager that spawns all 20 Batch-1 `mob:*` entries (`Batch1MobVerify.AllKeys`) in 4 clean 5-tier rows (`MVP -> Raid -> Elite -> Normal -> Minion`, `3.0m` horizontal spacing, `4.0m` row spacing) on Maro Bell's unobstructed East Meadow (`X in [17.5..29.5], Z in [-32.5..-20.5]`, `0` obstacle/structure hits) at true `1.0f` scale, with dynamically measured overhead nameplate + HP bar heights above each mob's mesh AABB.
2. Integrate `Batch1SandboxArena` into `game-client/src/World/PlaytestSandboxRoot.cs` while keeping the 3 Bell Terrace `Dummies` and landmark indices `0..3` unchanged:
   - Append `"Batch-1 Arena (20 Mobs)"` landmark (`(23.5, 0, -17.0)`) to `MaroBellLandmarks`.
   - Extend melee combat targeting (`TriggerSandboxAttack`) to hit both plaza dummies and all 20 Batch-1 arena mobs with Floating Combat Text, counter-attack playback (rotating `attack` -> `attack_sweep` on dual-attack tiers), `death` clip playback on KO, and auto-respawn back to `idle`.
   - Add interactive HUD buttons + hotkeys: `[B]` (`CycleBatch1Family`) teleports in front of each family row (`F1 Goblinoid` -> `F2 Wolf` -> `F3 Golem` -> `F4 Sporecap`), and `[V]` (`TriggerBatch1MobAttack`) triggers signature attacks on the nearest mob / active family row on demand.
3. Extend `game-client/src/World/PlaytestSandboxVerify.cs` to verify all 20 Batch-1 mobs spawn grounded at true `1.0f` scale with dynamic overhead bars, verify `[B]` family teleport + melee damage + counter-attack (`attack` & `attack_sweep` rotation) + `death`/respawn, and capture a Batch-1 Arena screenshot during windowed `ATLAS_RENDER_PLAYTEST_SANDBOX` runs.

## Acceptance criteria

- [ ] All 20 Batch-1 mobs spawn cleanly in Maro Bell East Meadow at true `1.0f` scale with valid `MeshInstance3D`, `Skeleton3D`, `AnimationPlayer`, and overhead HP bars positioned above each mob's mesh top (`sandbox.Batch1Mobs.Count == 20`), while `sandbox.Dummies.Count == 3` and landmark indices `0..3` remain unchanged.
- [ ] Player melee attack (`TriggerSandboxAttack`) hits nearby Batch-1 mobs, reduces HP, triggers the mob's signature counter-attack (`attack` and `attack_sweep` rotation on dual-attack tiers), plays `death` at 0 HP, and respawns cleanly to `idle`.
- [ ] `[B]` (`CycleBatch1Family`) and `[V]` (`TriggerBatch1MobAttack`) work cleanly via API, keyboard, and HUD buttons.
- [ ] `scripts/godot-verify.sh ATLAS_VERIFY_PLAYTEST_SANDBOX '^\[PlaytestSandboxVerify\] VERDICT PASS$'` passes on Godot 4.7.2 Mono, and a real windowed Godot 4.7 Forward+ screenshot of the Batch-1 Arena passes visual inspection + `codex-qa`.
- [ ] Full Gate 1 (`psrw ship --no-deploy`) passes cleanly and merges to `release/1.35`.
