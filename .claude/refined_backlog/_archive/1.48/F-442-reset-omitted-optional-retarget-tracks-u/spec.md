---
title: "Reset omitted optional retarget tracks (UpperChest) to profile rest (FF-20261219-2867860648f9)"
id: F-442
from_idea: I-531
status: refined
---

# I-531 — Reset omitted optional retarget tracks (UpperChest) to profile rest (FF-20261219-2867860648f9)

## Problem
`KevinProfileRetargetModifier` (`AnimationController.cs`) and `RetargetContractVerify.cs:201-221` never reset omitted optional source skeleton channels (such as `UpperChest`, which exists in `Idle` but is absent from the other 8 clips in `anim:humanoid_f_v1`) to `SkeletonProfileHumanoid` profile rest before sampling/evaluating a clip. As a result, `Idle@5%` (`1.4295°` / `10.493 mm` off profile rest) leaks into all 8 non-Idle clips in both runtime playback and `humanoid_f_v1_animated_poses.contract.json`.

## Why now
Blocks coordinated remediation of Alle HIGH finding `FF-20261219-2867860648f9` across `atlas-world-svc` (`release/1.48`) and `atlas-character-forge` (`feat/F-033`).

## Proposed approach
1. In `AnimationController.cs` (`KevinProfileRetargetModifier`), track which mapped source bones have tracks in the active `AnimationPlayer` clip and reset omitted optional source bones (`ResetBonePose`) to `SkeletonProfileHumanoid` profile rest before computing retargeted master poses (independent of playback history or prior clip exit times).
2. In `RetargetContractVerify.cs`, reset source bone poses before sampling each clip and add an explicit regression verification that compares fresh `Walk` and `Walk` after multiple distinct `Idle` exit times against profile rest on omitted tracks.
3. Regenerate `game-client/assets/data/animations/humanoid_f_v1_animated_poses.contract.json` via `ATLAS_EXPORT_RETARGET_CONTRACT=1`, verify with `ATLAS_VERIFY_RETARGET_CONTRACT=1`, and pass Gate 1 (`psrw ship --no-deploy`).

## Acceptance criteria
- [ ] `AnimationController.cs` resets omitted optional source channels (`UpperChest`) to `SkeletonProfileHumanoid` profile rest independently of playback history.
- [ ] `RetargetContractVerify.cs` resets omitted channels before sampling and fails if fresh `Walk` vs `Walk` after different `Idle` exit times diverge or deviate from profile rest on omitted tracks.
- [ ] `game-client/assets/data/animations/humanoid_f_v1_animated_poses.contract.json` is regenerated and passes `ATLAS_VERIFY_RETARGET_CONTRACT=1`.
- [ ] `psrw ship --no-deploy` (Gate 1) passes on `release/1.48`.
