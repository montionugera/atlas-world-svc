---
title: "Player character in Godot: messy black outline shells over the model (should be a clean anime line); check inverted-hull outline_thickness 0.0065 in EntityView.cs against the pipeline char mesh"
id: F-198
status: refined
from_idea: I-273
---

# Player character in Godot: messy black outline shells over the model (should be a clean anime line); check inverted-hull outline_thickness 0.0065 in EntityView.cs against the pipeline char mesh

## Problem

The player in the main game scene has a scribbly, broken dark outline (rendered on release/1.30, ATLAS_MAP_ID=maro-bell, /tmp/atlas_actual_render.png). The sandbox character looks clean.

## Sketch

Compare inverted-hull outline (outline.gdshader, thickness 0.0065) on the character that loads in the main scene vs the sandbox; fix thickness/normals or skip the outline for that material.

## Root Cause

1. **Model & materials:** The main scene player loads `npc:maro_folk_girl` (`game-client/studio-cache/ea2829d7c7e95a31010276acea48363a6bb8c997a8bfc1f307f29db0e03b85f9.glb`), whose `Body` and `Hair` materials both have `doubleSided = true` with thin multi-strand hair, capelet, and skirt-hem geometry.
2. **Unbounded clip-space extrusion (`game-client/assets/shaders/outline.gdshader`):** The inverted-hull pass extruded vertices in clip space via `n_xy * outline_thickness * max(clip_position.w, 0.0) * dist_scale`. At the main-scene camera distance (`~6.2 m`, `dist_scale = 1.0`), `outline_thickness = 0.0050..0.0065` scaled linearly with `w` to ~3.5–4.5 cm of world-space expansion on a 0.94 m chibi, blowing split normals and double-sided backfaces out in front of the surface as jagged, scribbled black shards (and turning distant NPCs into dark scribbled blobs). In PlaytestSandbox (`dist ~2.2 m`), `dist_scale` was ~0.33 and `w` was ~3x smaller, keeping extrusion ~4 mm and hiding the defect.
3. **Alpha-cutout hair misclassification (`game-client/src/World/EntityView.cs`):** `isEyeOrFacialDecal` matched any material with `Transparency != Disabled`, misclassifying alpha-cutout (`MASK`/`BLEND`) hair materials (e.g., VRoid `Hair_00_HAIR_*`) as facial decals and stripping cel shadow-receive and silhouette outlines from hair.

## Fix

- Replaced unbounded clip-space extrusion in `game-client/assets/shaders/outline.gdshader` with bounded view-space normal extrusion (`min(outline_thickness, 0.0040) * clamp(v_view_dist / 3.5, 0.65, 1.15)`) plus a view-space depth pushback (`view_pos.z -= 0.0240 * dist_scale`) so overlapping cloth/hair planes never z-fight over front faces while preserving `outline_color` and `outline_thickness` uniforms.
- Excluded hair materials (`matName.Contains("hair")`) from `isEyeOrFacialDecal` in `game-client/src/World/EntityView.cs`, skipped the inverted-hull `NextPass` on `doubleSided` (`CullMode == Disabled`) open hair-card layers, and tuned outline thicknesses (`0.0018` face skin, `0.0014` opaque hair, `0.0020` body/garments).
- Tightened player contact drop shadow radius in `game-client/src/VerticalSliceRoot.cs` (`0.21 m`) and added optional `ATLAS_CAPTURE_CAM_*` / `ATLAS_CAPTURE_HIDE_HUD` capture hooks for unobstructed main-scene close-up verification.

## Acceptance criteria

- [x] A new render of the main scene at the same camera shows one continuous thin outline on the player, no broken or scribbled strokes (verified via `main_scene_player_f198_f199.png` + `main_scene_player_closeup_f198_f199.png` and unprimed `vision_qa`).
- [x] The cause is recorded in the spec (which model, which material, why the outline broke).
