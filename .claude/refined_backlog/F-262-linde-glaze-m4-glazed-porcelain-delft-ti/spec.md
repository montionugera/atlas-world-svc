---
title: "Linde Glaze M4: Glazed porcelain/Delft tile/water/foliage shaders & sunlit perpetual-spring atmosphere"
id: F-262
epic: E-013
status: refined
from_idea: I-345
---

# Linde Glaze M4: Glazed porcelain/Delft tile/water/foliage shaders & sunlit perpetual-spring atmosphere

Build Milestone 4 (M4) of **Linde Glaze** (`town-porcelain-loom-sanctuary`, `E-013`) on top of the shipped M3 masterplan (`F-259`, `2,255/2,255` walkable pass), upgrading material rendering, custom Godot 4.7 Forward+ `.gdshader` shaders, and sunlit perpetual-spring atmosphere faithful to concept refs `04-linde-glaze-porcelain-garden-city.png` and `06-linde-glaze-the-glazed-garden-town.png`.

## M4 Shader, Material & Atmosphere Scope

1. **Custom Glazed Porcelain & Cobalt Roof Shader (`game-client/assets/shaders/linde_porcelain_glaze.gdshader`):**
   - Apply crisp ceramic clearcoat Fresnel rim sheen, subtle world-space micro-stone/plaster variation (eliminating flat/faceted white planes flagged in M3 P2!), warm sunlit diffuse wrap, and soft ambient occlusion cavity darkening across porcelain walls, colonnade arcades, Delft tile inlays, and glossy cobalt glazed roof tiles.
2. **Custom Sparkling Fountain Water & Glass Conservatory Shader (`game-client/assets/shaders/linde_water_glass.gdshader`):**
   - Animated rippling turquoise-azure fountain basin water with concentric specular foam rings, Fresnel sky reflections, and radiant sunlit stained/faceted glass shimmer for the Crystal Conservatory Dome panels (`V1`, `V4`, `V5`).
3. **Custom Perpetual-Spring Foliage & Blossom Shader (`game-client/assets/shaders/linde_spring_foliage.gdshader`):**
   - Gentle vertex wind sway + sunlit translucent cherry-blossom / wisteria / hydrangea / cypress backlight + world-space canopy color richness so floral terraces, wisteria cascades, and hillside groves glow with vibrant anime-painterly warmth (`V1`–`V6`) without blowing out highlights.
4. **Custom Sunlit Hillside Grass & Glazed Stone Ground Shader (`game-client/assets/shaders/linde_terrain_stone.gdshader`):**
   - World-space triplanar-style macro grass color variation (warm sunlit meadow patches + cool shadow slopes, ending flat uniform green hills in `V5`/`V6`!) and crisp mortar/grout relief contrast on paved glazed-stone terraces and stairs.
5. **Sunlit Perpetual-Spring Forward+ Lighting, Sky & Warm Lantern Glow (`LindeGlazeVerify.cs` + `linde_glaze_verify.tscn`):**
   - Tuned golden-spring directional sun (`ShadowBias`, soft cascades), luminous pastel-azure horizon sky (`ProceduralSkyMaterial`), subtle atmospheric aerial perspective fog separating distant `GEO-08` snow-free hills (`0.9–1.7 km`), ACES/AgX Filmic tonemapping with crisp subtle bloom on warm kiln mouths + porcelain lanterns + gold dome finials — all staying well under `<= 25 ms` GPU (`target <= 6 ms`) and `<= 2500` draws!

## Architecture & Isolation Constraints

- **Exclusive Lane B paths (zero overlap with Lane A `E-012`):**
  - `game-client/assets/shaders/linde_porcelain_glaze.gdshader`
  - `game-client/assets/shaders/linde_water_glass.gdshader`
  - `game-client/assets/shaders/linde_spring_foliage.gdshader`
  - `game-client/assets/shaders/linde_terrain_stone.gdshader`
  - `game-client/scenes/verify/linde_glaze_verify.tscn`
  - `game-client/src/World/LindeGlazeVerify.cs`
  - (Optional minor mesh polish only if needed in `game-client/assets/models/env/linde-glaze/linde_glaze_m3_masterplan.glb` — keep strictly `<= 2.95 MiB`!)
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m4_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `env-index.json`, `manifest.json`, `content/studio/**`) during M4.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 shader/lighting tuning rounds** (`<= 60` tool calls) — stop cleanly after Round 3 if `< 8.5/10` and hand back the best verified result with red-circle annotated sheet.

## Acceptance criteria

- [ ] Four custom Godot 4.7 Forward+ shaders (`linde_porcelain_glaze.gdshader`, `linde_water_glass.gdshader`, `linde_spring_foliage.gdshader`, `linde_terrain_stone.gdshader`) compile with zero shader errors and are applied cleanly to Linde Glaze surfaces in `LindeGlazeVerify.cs`.
- [ ] Sunlit perpetual-spring lighting, pastel-azure sky, aerial depth fog over distant `GEO-08` snow-free hills, warm kiln/lantern emissive glow, and glazed porcelain/gold Fresnel highlights elevate visual richness across all 6 shots (`V1`–`V6`) matching refs `04` and `06`.
- [ ] Zero regressions: `0` outer wall/moat nodes, Conservatory Crown `<= 30.0 m`, `4/4` `1.300 m` Player D grounded, `WALKABLE_CHECK` 100% PASS (`routes=5`, `blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`, `maxSeamDeltaY <= 0.015 m`).
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/linde_glaze_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`, `<= 25 ms` GPU median, `<= 2500` draws), `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M4"`, target **`>= 8.5/10`**, floor **`>= 8.0/10`**) is run against refs `04` + `06` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m4_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m4_qa_verdict.json` (`owner_approved: false`).
