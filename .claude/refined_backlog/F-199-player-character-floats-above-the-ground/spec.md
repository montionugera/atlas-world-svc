---
title: "Player character floats above the ground in Maro Bell (feet not on the ground); check model pivot/foot offset and block-top ground sampling in VerticalSliceRoot/TerrainElevation"
id: F-199
status: refined
from_idea: I-274
---

# Player character floats above the ground in Maro Bell (feet not on the ground); check model pivot/foot offset and block-top ground sampling in VerticalSliceRoot/TerrainElevation

## Problem

The player appears to float above the ground in the main scene. The HUD reads Alt +0.04 m [GROUND], so the height value is fine; suspect the model pivot or foot offset.

## Sketch

Measure the lowest vertex of the loaded player model against PlayerAvatar.Position.Y in the main scene; correct the offset the way the sandbox does (GROUNDED check).

## Acceptance criteria

- [x] A probe measures the player model's lowest point within 0.02 m of the ground height in the main scene.
- [x] A main-scene render shows the feet touching the ground (owner looks).

## Root Cause & Fix
- `VerticalSliceRoot.cs` previously replaced the `PlayerAvatar` container node directly with the instanced `maro_folk_girl` scene (`PlayerAvatar.QueueFree()`), which deleted the grounding `DropShadow` disc, bypassed model foot-offset alignment, and never stepped `SecondarySpringPhysics` on the main-scene avatar.
- Additionally, `VerticalSlice.tscn`'s `DirectionalLight3D` left Godot's default `shadow_normal_bias = 2.0`, detaching cast foot shadows from the 0.94 m character's boots.
- Fixed by preserving `PlayerAvatar` as the grounded container with `EnsurePlayerDropShadow`, measuring actual mesh vertices via `MeasurePlayerLowestVertexWorldY` and aligning `AvatarModel.Position.Y` via `AlignAvatarModelToGround`, calibrating `DirectionalLight3D` (`shadow_bias = 0.02`, `shadow_normal_bias = 0.08`), and stepping `SecondarySpringPhysics` (with non-hardcoded `DetectRestFacingSignZ` + `Head`/`Hips` sphere colliders) each physics tick.
