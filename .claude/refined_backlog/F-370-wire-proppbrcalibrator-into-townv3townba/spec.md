---
title: "Wire PropPbrCalibrator into TownV3TownBackdrop._load_scene and commit its .gd.uid"
id: F-370
status: refined
from_idea: I-457
---

# Wire PropPbrCalibrator into TownV3TownBackdrop._load_scene and commit its .gd.uid

## Problem

F-322 added `PropPbrCalibrator.calibrated_scene(...)` and wired it into `TownV3Finish._load_scene` (`TownV3Finish.gd:5,1153`), but `TownV3TownBackdrop._load_scene` (static, `TownV3TownBackdrop.gd:340-345`) still caches raw `load(path)`. Profiled studio-cache props spawned by the backdrop (cliff waterfall, batched MultiMesh scenes, scenic sailboat, outer scenes) skip the PBR clamp. The Godot-generated `PropPbrCalibrator.gd.uid` sidecar is also uncommitted.

## Why now

Backdrop props render with unclamped roughness/metallic next to calibrated Finish props in the same town.

## Sketch

godot-client lane, exactly 2 files: preload `PropPbrCalibrator` next to `PropColliders` in `TownV3TownBackdrop.gd`; cache `PropPbrCalibrator.calibrated_scene(load(path) as PackedScene, path)` in `_load_scene` (keeps `""` -> null, non-scene -> null, non-profiled passthrough); commit `game-client/src/World/PropPbrCalibrator.gd.uid`.

## Acceptance criteria

- [ ] `git diff --name-only release/1.39` lists only `game-client/src/World/TownV3TownBackdrop.gd` and `game-client/src/World/PropPbrCalibrator.gd.uid`
- [ ] A godot-bg probe shows `TownV3TownBackdrop._load_scene` returns a calibrated (different) PackedScene for a profiled `res://studio-cache/` prop, the same object for a non-profiled path, null for `""`, with 0 GDScript errors
- [ ] `validate_org.py check-diff --lane godot-client` OK and the lane verify_cmd (`--strict-3d`) passes
- [ ] Gate 1 (`./scripts/precheck.sh --no-install`) passes
