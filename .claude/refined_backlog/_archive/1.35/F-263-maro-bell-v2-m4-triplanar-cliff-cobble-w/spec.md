---
title: "Maro Bell v2 M4: Triplanar cliff/cobble/water shaders, golden-hour lighting & waterfall VFX"
id: F-263
epic: E-012
status: refined
from_idea: I-338
---

# Maro Bell v2 M4: Triplanar cliff/cobble/water shaders, golden-hour lighting & waterfall VFX

Build Milestone 4 (M4) of **Maro Bell v2** (`town-lantern-hollow`, `E-012`) on top of the shipped M3 masterplan (`F-261`, `1.11 ms` GPU, `5/5` walkable routes pass), elevating surface craft, water/waterfall dynamism, and warm golden-hour coastal-hillside atmosphere via custom Godot 4.7 Forward+ `.gdshader` shaders — aligned 1:1 with `hearthbloom-step5-v3-full.png` and Hero Landmark refs `05-maro-bell-riverside-market.png` & `10-maro-bell-town-concept-showcase.png` (per `docs/superpowers/plans/2026-11-24-atlas-map-plan-rollout-from-abyssal-template.md` §2C).

## M4 Shader, Lighting & Waterfall VFX Scope

1. **Triplanar Cliff, Stone Masonry & Cobble Shader (`game-client/assets/shaders/maro_v2_stone_cobble.gdshader`):**
   - World-space triplanar stone strata & mossy crevice blending on cliff walls, ramparts, bridge arches, aqueduct piers, and retaining terraces (eliminating flat untextured stone flagged in M3 `#6`!), plus warm cobblestone mortar relief on streets, crescent quay, and plazas.
2. **Animated Turquoise River & Waterfall Cascade Shader (`game-client/assets/shaders/maro_v2_water.gdshader`):**
   - Sparkling animated turquoise river flow with directional wave normals, Fresnel sky specular, shoreline/pier foam bands, and rushing white-turquoise vertical waterfall ribbons + plunge-pool spray foam matching refs `05` and `10`.
3. **Warm Plaster, Terracotta/Blue-Slate Roof & Timber Shader (`game-client/assets/shaders/maro_v2_town_masonry.gdshader`):**
   - Subtle sunlit plaster grain, warm ambient occlusion cavity darkening under eaves/arches, glazed blue-slate & terracotta shingle sheen, and warm weathered quay/bridge timber variation.
4. **Sunlit Rolling Hills & Breeze Foliage Shader (`game-client/assets/shaders/maro_v2_hills_foliage.gdshader`):**
   - World-space sunlit meadow/foothill tonal variation (ending flat uniform green hills in `V5`/`V6`!) + gentle wind sway and warm translucent leaf backlight on trees & hilltop shrubs, keeping distant `GEO-08` ridges snow-free emerald-blue.
5. **Golden-Hour Coastal-Hillside Lighting & Atmosphere (`MaroBellV2Verify.cs` + `maro_bell_v2_verify.tscn`):**
   - Warm golden-afternoon directional sun + crisp soft shadows, luminous azure-gold `ProceduralSkyMaterial`, gentle aerial perspective fog separating distant `1–1.85 km` mountains, ACES/AgX Filmic tonemapping + subtle bloom on quay/bridge/pylon lanterns and golden astrolabe/bell highlights — staying well below `<= 25 ms` GPU (`target <= 6 ms`) and `<= 2500` draws.

## Architecture & Isolation Constraints

- **Exclusive Lane A paths (zero overlap with Lane B `E-013`):**
  - `game-client/assets/shaders/maro_v2_stone_cobble.gdshader`
  - `game-client/assets/shaders/maro_v2_water.gdshader`
  - `game-client/assets/shaders/maro_v2_town_masonry.gdshader`
  - `game-client/assets/shaders/maro_v2_hills_foliage.gdshader`
  - `game-client/scenes/verify/maro_bell_v2_verify.tscn`
  - `game-client/src/World/MaroBellV2Verify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m4_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `env-index.json`, `manifest.json`, `content/studio/**`) during M4.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 shader/lighting rounds** (`<= 60` tool calls) — stop cleanly after Round 3.

## Acceptance criteria

- [ ] Four custom Godot 4.7 Forward+ shaders (`maro_v2_stone_cobble.gdshader`, `maro_v2_water.gdshader`, `maro_v2_town_masonry.gdshader`, `maro_v2_hills_foliage.gdshader`) compile with zero shader errors and are applied cleanly to Maro Bell v2 surfaces in `MaroBellV2Verify.cs`.
- [ ] Golden-hour lighting, aerial depth fog over distant `GEO-08` snow-free ridges, animated turquoise river + rushing waterfall foam, triplanar cliff/cobble stone relief, and warm lantern highlights elevate all 6 shots (`V1`–`V6`) matching refs `05` and `10`.
- [ ] Zero regressions: non-circular cliffside layout intact, Bell Sanctuary `24–30 m` (`<= 32 m`), `3/3` `1.30 m` Player D grounded, all `5/5` Godot walkable routes PASS (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`).
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/maro_bell_v2_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`, `<= 25 ms` GPU median, `<= 2500` draws), `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M4"`, target **`>= 8.5/10`**, floor **`>= 8.0/10`**) is run against refs `05` + `10` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m4_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m4_qa_verdict.json` (`owner_approved: false`).
