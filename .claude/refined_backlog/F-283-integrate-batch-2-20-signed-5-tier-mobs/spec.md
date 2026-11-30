---
title: "Integrate Batch-2 20 signed 5-tier mobs (F5-F8) into Godot manifest and Playtest Sandbox Arena"
id: F-283
from_idea: I-367
status: refined
---

# Spec: Integrate Batch-2 20 Signed 5-Tier Mobs (F5–F8) into Godot Manifest & Playtest Sandbox Arena

## Goal
Register all 20 signed Batch-2 5-tier monster GLBs (**F5 Rift Dragon Wyvern**, **F6 River Croc**, **F7 Sky Hawk**, **F8 Stoneback Turtle** — 4 families × 5 tiers: `mvp`, `raid`, `elite`, `normal`, `minion`) in `game-client/assets/manifest.json` as F-174 pull-only `studio-private` `kind: "creature"` assets, verify all 40 mobs (Batch-1 + Batch-2) in headless Godot 4.7.2 Mono (`Batch1MobVerify.cs`), and extend the interactive Playtest Sandbox Arena (`Batch1SandboxArena.cs` + `PlaytestSandboxVerify.cs`) to cycle and combat-test all 8 families / 40 tiers live on Maro Bell East Hunting Meadow.

## Asset Provenance (4-Link Signed `review.sign.json` PASS)
- Source ledger: `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/logs/progress/batch2_asset_studio_ids.json`
- Every GLB passed:
  1. `quad_check.py` 24/24 PASS (`480/480`)
  2. `check_anim_physics.py` PASS (`20/20`, including `death_collapse_sanity`)
  3. Mandatory Godot 4.7 Forward+ Idle + 4-phase Attack + 4-phase Death + 5-tier Lineup `review_sheet.png`
  4. Independent `bin/codex-qa` PASS stamp (`F5=9/10`, `F6=8/10`, `F7=8/10`, `F8=9/10`, `0` P0/P1)

## Asset Keys & Animation Contracts (20 New Entries)
- **F5 Rift Dragon Wyvern:** `mob:rift_dragon_{mvp,raid,elite,normal,minion}` (`mvp`/`raid` dual attack `["attack", "attack_sweep"]`; `elite`/`normal`/`minion` single `"attack"`)
- **F6 River Croc:** `mob:river_croc_{mvp,raid,elite,normal,minion}` (`mvp`/`raid` dual attack `["attack", "attack_sweep"]`; `elite`/`normal`/`minion` single `"attack"`)
- **F7 Sky Hawk:** `mob:sky_hawk_{mvp,raid,elite,normal,minion}` (`mvp`/`raid` dual attack `["attack", "attack_sweep"]`; `elite`/`normal`/`minion` single `"attack"`)
- **F8 Stoneback Turtle:** `mob:stoneback_turtle_{mvp,raid,elite,normal,minion}` (`mvp`/`raid` dual attack `["attack", "attack_sweep"]`; `elite`/`normal`/`minion` single `"attack"`)

## Playtest Sandbox Arena Layout
- Extend `Batch1SandboxArena.Families` from 4 families (20 mobs) to 8 families (40 mobs), keeping `[B]` family cycle, `[V]` 5-tier signature attack, and `[Space/F]` melee hit + counter-attack + death + respawn working across all 8 families.
- Use per-family `TierSpacingX` (`7.2f` for F5 Rift Dragon to accommodate the 6.98m MVP wingspan without overlap; `3.2f` for compact families, `3.6f` for F6 Croc/F7 Hawk) and clean row Z spacing so no mobs clip or overlap in Maro Bell East Hunting Meadow (`X=56`).

## Acceptance criteria
- [ ] `node scripts/check_asset_manifest.mjs` PASS (all 20 new `mob:*` entries valid F-174 pull-only `studio-private` records with exact SHA-256).
- [ ] All 20 Batch-2 GLBs cached under `game-client/studio-cache/<sha256>.glb` and resolved as `ResolveTier.Bespoke`, `kind == "creature"`, `scale == 1.0f`, `idle/walk/run/attack/(attack_sweep)/death` all playing cleanly in `ATLAS_VERIFY_PIPELINE_CHAR=1` (40/40 mobs verified).
- [ ] `PlaytestSandboxVerify` passes cleanly verifying all 40 arena mobs, 8-family `[B]` cycle (`F1..F8`), Batch-2 `[V]` attacks, and melee combat + death + respawn.
- [ ] Real Godot 4.7 Forward+ live screenshot of F5–F8 in Maro Bell Playtest Sandbox inspected visually + `codex-qa` PASS.
- [ ] Full Gate 1 (`psrw ship --no-deploy`) GREEN.
