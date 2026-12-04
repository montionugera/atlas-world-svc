---
title: "Promote v15 Meshy 7.1 hero environment kit and Genshin stylized shaders to game-client"
id: F-258
from_idea: I-353
status: refined
---

# Spec: Promote v15 Meshy 7.1 Hero Environment Kit & Genshin Stylized Shaders to `game-client/`

## Goal
Promote the owner-approved Phase-2 v15 stylized environment assets (3 sculpted & remeshed Meshy 7.1 hero GLBs + 7 Genshin-style Godot 4.7 Forward+ `.gdshader` shaders) from the vertical-slice sandbox into `game-client/` in a budget-compliant, VRAM-compressed, C#-integrated, and probe-verified form.

## Scope
1. **Production-Optimized Meshy 7.1 Hero GLBs (`game-client/assets/env/hero/`):**
   - `meshy_liyue_cliff.glb` (10,245 tris, normalized 28.0 m height, `min_y = 0`, `<= 3.00 MiB`, `<= 1024 px` textures, `compress/mode=2`).
   - `meshy_sumeru_arch.glb` (10,121 tris, normalized 16.5 m height, `min_y = 0`, `<= 3.00 MiB`, `<= 1024 px` textures, `compress/mode=2`).
   - `meshy_hero_tree.glb` (normalized 8.4 m height, `min_y = 0`, `<= 3.00 MiB`, `<= 1024 px` textures, `compress/mode=2`).
   - Committed `.glb.import` and extracted texture `.import` sidecars matching `godot-asset-integration` standards (`compress/mode=2`, `mipmaps/generate=true`, no Draco/meshopt/quantization).
2. **Production Stylized Environment Shaders (`game-client/assets/shaders/`):**
   - `meshy_env_cel.gdshader` (preserves Meshy albedo + normal maps; adds bark/canopy palette harmonization, cool teal-slate shadows, upper-canopy wind sway, wet-gorge contrast, and multi-plane periwinkle aerial perspective).
   - `genshin_grass.gdshader`, `stylized_ground.gdshader`, `stylized_rock.gdshader`, `foliage_tree.gdshader`, `genshin_waterfall.gdshader`, `valley_mist.gdshader` (+ `.uid` sidecars).
3. **Reusable C# Integration (`game-client/src/World/` & `game-client/src/UI/Widgets/`):**
   - `StylizedEnvShaders.cs` — canonical asset/shader paths + `ApplyMeshyEnvCel(Node3D, MeshyEnvPreset)` + `ResolvePresetForAsset(string)` helper.
   - `MapChunkStreamer.cs` — automatically applies `StylizedEnvShaders.ApplyMeshyEnvCel` when spawning any Meshy 7.1 hero environment prop into a streamed chunk.
   - `MapBuilderDock.cs` — registers the 3 Meshy 7.1 hero models in `AssetCatalog` (`Nature` / `Landmarks`) so designers can place them directly in-game.
   - `EnvKitVerify.cs` + `VerticalSliceRoot.cs` (`ATLAS_VERIFY_ENV_KIT=1`) — deterministic Godot 4.7.2 Mono probe verifying all 7 shaders compile, all 3 GLBs instantiate with grounded bounds (`|min_y| <= 0.05m`) and textures wired through `meshy_env_cel.gdshader`, and `MapBuilderDock.AssetCatalog` resolves cleanly.

## Acceptance Criteria
- [ ] All 3 Meshy 7.1 hero GLBs exist under `game-client/assets/env/hero/`, each `<= 3.00 MiB`, plain glTF 2.0 (no Draco/quantization/meshopt), grounded `min_y == 0`, with committed `.glb.import` and `compress/mode=2` texture sidecars (`<= 1024 px`, `<= 1.00 MiB`).
- [ ] All 7 v15 `.gdshader` files exist under `game-client/assets/shaders/` and compile cleanly on Godot 4.7.2 Mono.
- [ ] `StylizedEnvShaders.cs`, `MapChunkStreamer.cs`, `MapBuilderDock.cs`, and `EnvKitVerify.cs` build with zero warnings/errors (`dotnet build game-client/GameClient.csproj`).
- [ ] `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py` reports 0 missing `.import` sidecars, 0 lossless 3D textures, 0 GLB import mismatches, and 0 new size/dimension violations.
- [ ] `node scripts/check_asset_manifest.mjs` passes.
- [ ] `scripts/godot-verify.sh ATLAS_VERIFY_ENV_KIT '^\[EnvKitVerify\] VERDICT PASS$'` passes.
- [ ] `scripts/godot-verify.sh ATLAS_VERIFY_MARO_BELL '^\[MaroBellVerify\] VERDICT PASS$'` passes (zero regression).
