---
title: "Stage-1 oracle self-catch guards: legacy_foliage_ban + route_smoothness (#275)"
id: F-377
status: refined
from_idea: I-464
---

# Stage-1 oracle self-catch guards: legacy_foliage_ban + route_smoothness (#275)

Source brief: `TASK-ATLASWORLD-OPT1-ORACLE-TREE-ROAD-GUARD` (`#275`), owner feedback 2026-12-08 22:37–22:41 ICT.
Lane: tooling-tests only (`scripts/verify_hunting_zone_stage1.py`, `tests/test_verify_hunting_zone_stage1.py`).

## Problem

The F-373 Stage-1 oracle (`verify_hunting_zone_stage1.py`) passes zones the owner then rejects by eye:

1. Legacy pre-v3 foliage (`env:maro-broadleaf-tree-*`, `env:maro-apricot-tree-*`, `env:maro-blossom-tree-pink`,
   `env:maro-bush-a/b/c`) instead of the `maro-bell-v3/kit` hero trees and volumetric bushes.
2. Angular, polygonal top-down routes (sparse vertices with hard corners).

Falsifier rounds L109/L110 also found false-pass holes: off-grid nav targets silently skipped, empty scenes
pass grounding, nested `.tres -> .tres` studio-cache leaks, `position = Vector3(...)` nodes ignored,
`{"zones": null}` GPU reports crash, direct `res://...glb#SubNode` anchors use the 0.6 m proxy box, biome
`.tres` chains are not Check-W scanned, distant `SnapToTerrain=false` backdrops off the ALHG grid, and the
sightline check has no walk-through portal rule.

## Why now

Owner rule: the team must catch both defect classes automatically before any render reaches the owner.
Ships on release/1.39 before Stage 2 (the `[-60,60] >= 4.0 m` interior relief check waits for Stage 2's
sculpted `.height.bin`).

## Sketch

Two new fail-closed checks in `CHECKS` / `verify_zone`, plus the L109/L110 folds, all generic (no zone or biome id
hardcoding).

- `legacy_foliage_ban`: banned set = the 8 legacy keys + their manifest `scene` paths; scan every walked
  anchor `ManifestId` (with `#SubNode` stripped) and every walked `.tscn` `ext_resource` path.
- `route_smoothness`: collapse consecutive points `< 1e-3 m` apart, then fail an interior vertex when
  `theta > 35°` and `max(len_prev, len_next) > 10 m`, or `theta > 55°` and `max(...) > 5 m`.

## Acceptance criteria

- [ ] `legacy_foliage_ban` fails on a legacy `env:maro-*` ManifestId, on a direct `res://` manifest scene path in a nested prefab `.tscn` ext_resource, and passes on `maro-bell-v3/kit` hero trees/bushes; the message names node/prefab + id/path and the v3 replacements.
- [ ] `route_smoothness` fails on a sparse angular polygon, on a duplicated corner vertex `[[0,0],[0,20],[0,20],[20,20]]`, and passes on a subdivided curve; the message names route id, vertex index, angle and segment lengths.
- [ ] `anchor_local_aabb` resolves `res://...glb#SubNode` anchors from the GLB, not the proxy box.
- [ ] With `biomeId` set, `biome_<id>.tres` and its nested `.tres` chain are Check-W scanned.
- [ ] `SnapToTerrain=false` anchors outside the ALHG grid are skipped by grounding and counted as `distant_backdrops=N`; in-grid and snapped anchors stay strict.
- [ ] Sightline exempts only walk-through portals (`toll-arch`/`archway`/`gate`/`portal` without `wall`, or `WalkThrough = true`); `env:maro-retaining-wall-arch` stays an occluder.
- [ ] L109 M1a off-grid nav targets fail; M1b 0 anchors fails; M2a nested `.tres` leaks fail; M2b `position = Vector3(...)` parsed; M2c non-dict `zones` fails closed.
- [ ] All existing tests stay green; `verify_hunting_zone_stage1.py --all-scene-zones --skip-gpu-probe` passes on release/1.39; Gate 1 green.
