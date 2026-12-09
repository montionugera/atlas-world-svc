---
title: "Hearthbloom foliage, grass perf and horizon kit (Clover S3B)"
id: F-383
status: refined
from_idea: I-470
---

# Hearthbloom foliage, grass perf and horizon kit (Clover S3B)

## Problem

After F-382 (Clover S3 lookdev) Audy's Option B `PASS WITH NOTES` left four visual/perf defects in `clover-south-gate`: shrubs are sphere blobs (`maro_v3_volumetric_bushes.glb` on `maro_v2_sculpted_cel.gdshader`, muddy `(0.58,0.76,0.46)` tint, `*_Lavender_*` nodes on the green material); grass tips wash out to pale cream under HDR and the 12-blade x 7.5/m2 carpet costs ~7.1M prims (40-44.7 fps on M3 Max) with a hard mid-ground cull band; the horizon is discrete ellipsoid domes; `maro_sky_clouds.gdshader` still shears `bank_uv` by `dir.y * 1.4`, leaving diagonal streaks left of Maro Citadel.

## Why now

Wave S3B (Task-Key TASK-ATLASWORLD-HEARTHBLOOM-FOLIAGE-HORIZON-KIT, epic TASK-ATLASWORLD-CLOVER), Option B split from F-382. Owner Genshin grass & shrubs rule 2026-12-09 (`refs/owner-genshin-grass-shrubs-ref-2026-12-09.png`); Audy preflight PASS `ca4b6743` with 7 guardrails. Brief: `OpenBot/Shared/reviews/hunting-zone-clover-south-gate/wave-s3b-foliage-horizon-kit-brief.md`. $0 budget (Blender/Godot only).

## Sketch

`game-client/**` only (godot-client lane):
1. `hearthbloom_shrub_cards.glb` (Blender, textureless, UV2 wind roots, `Shrub_Meadow_A/B`, `Shrub_Lavender`); `mat_bush*.tres` -> `maro_v3_foliage_tree.gdshader` + leaf-cluster textures; all 6 prefabs repointed, lavender keys fixed, tints lifted.
2. Grass: opt-in uniforms in `maro_v3_genshin_grass.gdshader` keeping Maro Bell V3 defaults (`sun_gain 1.26`, `tip_glow_strength 0.18`, `meadow_shift 1.0`); Hearthbloom `mat_grass.tres` sun_gain ~1.0, colours matched to terrain splat, softer fade; `BiomeGrassCarpet` 6-7 blades x 2-3 tris at 4.5-5.0/m2.
3. `hearthbloom_horizon_ridges.glb` continuous ridge ring under `Massing` (cast_shadow 0); old `MM_ridge_*`/`Mesh_ridge_*`/`Mat_hill_*` sub-resources removed.
4. Cloud shader: drop the `dir.y` shear and decouple `billow_relief` from `bank_uv`; defaults and filename unchanged.
5. `.glb.import` sidecars for both GLBs with all 5 `EXPECTED_GLB_PARAMS`.

## Acceptance criteria

- [ ] Commit touches only `game-client/**`; `validate_org.py check-diff` godot-client lane OK
- [ ] `dotnet build game-client/GameClient.csproj` 0 warnings / 0 errors
- [ ] `audit_godot_imports.py --strict-3d` OK with both new GLBs and their `.glb.import` sidecars matching all 5 `EXPECTED_GLB_PARAMS`; each GLB <= 3,145,728 B with no embedded images
- [ ] Real-GPU `ZoneShowcaseCapture` writes `/tmp/clover-s3b-renders/` 01-05 + `S2_topdown_plan.png` + `gpu_report.json` with fps >= 55 and draw_calls <= 350
- [ ] `verify_hunting_zone_stage1.py --all-scene-zones --gpu-report /tmp/clover-s3b-renders/gpu_report.json` RESULT: PASS
- [ ] Maro Bell V3 grass/cloud shader defaults unchanged (opt-in uniforms only)
- [ ] `./scripts/precheck.sh` GATE 1 PASS
- [ ] Not shipped: branch handed to Gina + Audy for Stage 3B Dual-Ref Cold Visual QA (>= 8.0/10, 0 P0/P1)
