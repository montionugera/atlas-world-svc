---
title: "Integrate Batch-1 5-tier monster families (20 mobs) into Godot client"
id: F-269
status: refined
from_idea: I-354
---

# Integrate Batch-1 5-tier monster families (20 mobs) into Godot client

## Problem

All 4 Batch-1 monster families (20 total tiers across Goblinoid, Wolf/Time Shard, Golem, and Sporecap) have passed 480/480 `quad_check.py`, `check_anim_physics.py`, `codex-qa`, and owner sign-off in Asset Studio (`client=atlas-world`), but `game-client/assets/manifest.json` does not yet register them and `EntityView.cs` still scales `"creature"` entries with legacy chibi multipliers instead of honoring true 1m = 1u tier heights.

## Why now

The owner explicitly approved all 4 Batch-1 families (`V6`) and directed immediate Godot 4.7 Mono integration via a `psrw` feature worktree while keeping the public repository compliant with F-174 pull-only `studio-cache` privacy rules.

## Sketch

1. Register all 20 Batch-1 `mob:*` entries (`hobgoblin_{mvp,raid}`, `goblin_{elite,normal,minion}`, `time_shard_wolf_{mvp,raid}`, `frost_wolf_{elite,normal,minion}`, `crystal_golem_{mvp,raid,elite}`, `moss_stone_golem_{normal,minion}`, `sporecap_{mvp,raid,elite,normal,minion}`) in `game-client/assets/manifest.json` as F-174 pull-only `studio-private` bespoke `kind: "creature"` entries (`res://studio-cache/<sha256>.glb`) with exact verified clip mappings (`idle`, `walk`, `run`, `attack` or `["attack", "attack_sweep"]`, `death`).
2. Update `game-client/src/World/EntityView.cs` so true-scale `"creature"` manifest entries use `_visualScale = 1.0f` (matching `"pipelineCharacter"`), preserving all existing legacy `"character"` seed mobs unchanged.
3. Extend `game-client/src/World/PipelineCharVerify.cs` (env-gated `ATLAS_VERIFY_PIPELINE_CHAR=1`, run by Gate 1) to verify all 20 Batch-1 `mob:*` keys resolve as `ResolveTier.Bespoke`, instantiate with `MeshInstance3D` + `Skeleton3D` + `AnimationPlayer`, drive `idle`/`walk`/`run`/`attack`/`death` (plus `attack_sweep` rotation on the 5 dual-attack tiers), and spawn via `EntityView(EntityKind.Mob, key)` at true `1.0f` visual scale.

## Acceptance criteria

- [ ] `node scripts/studio-pull.mjs` pulls and SHA-256 verifies all 20 Batch-1 mob GLBs into gitignored `game-client/studio-cache/` with zero tracked private bytes.
- [ ] `node scripts/check_asset_manifest.mjs` passes with 0 failures (Guard V verifies every clip name inside all 20 GLBs; Guard W verifies zero leaked `studio-cache/` files or `.thumbs` rows).
- [ ] `node atelier/asset-forge/validate.mjs --manifest game-client/assets/manifest.json` passes with 0 failures.
- [ ] `scripts/godot-verify.sh ATLAS_VERIFY_PIPELINE_CHAR '^\[PipelineCharVerify\] VERDICT PASS$'` passes on Godot 4.7.2 Mono verifying all 20 Batch-1 mobs instantiate, animate across all mapped states, and render at true `1.0f` scale.
- [ ] `./scripts/precheck.sh --no-install` passes Gate 1 cleanly in the feature worktree.
