---
title: "Linde Glaze M8: Organic painterly sakura foliage, grass/rock breakup, SSAO/SSIL & seamless walk-in civic interiors"
id: F-275
epic: E-013
status: refined
from_idea: I-359
---

# Linde Glaze M8: Organic painterly sakura foliage, grass/rock breakup, SSAO/SSIL & seamless walk-in civic interiors

Upgrade shipped **Linde Glaze M7** (`F-268`) to break the boxy/procedural look into an organic painterly perpetual-spring garden city AND deliver **Type 2 Seamless Walk-In Civic Interiors with Automatic Roof Cutaway** (`SmartCameraOccluder.RegisterRoofOrCeilingCanopy`, owner decision 2026-11-25).

## M8 Organic Visual Overhaul & Walk-In Scope

1. **Painterly Alpha-Cutout Sakura, Wisteria & Cypress Leaf-Card Foliage + Spherical Normals (Kill Ping-Pong Ball Trees!):**
   - Author procedural/painted RGBA sakura-blossom & leaf-cluster alpha textures (`game-client/assets/models/env/linde-glaze/textures/linde_leaf_cards.png` `<= 512x512`, `compress/mode=2`, `mipmaps/generate=true`) and replace solid blob/sphere tree crowns in `LindeGlazeVerify.cs` with layered alpha-cutout painterly sakura/cypress/hydrangea leaf-card canopies using **radial spherical normals**, gentle wind sway, and translucent sunlit backlight (`linde_spring_foliage.gdshader`)!
2. **Garden-Edge & Wall-Base Grass-Blade / Flower / Pebble MultiMesh Breakup (Kill 90° Seams!):**
   - Scatter `3,000+` instanced animated 3D grass-blade tufts, blooming lavender/hydrangea edge clumps, and glazed-stone pebbles hugging curved walkway borders, terrace walls, colonnade bases, and S-causeway flanks (`MultiMeshInstance3D`) so ZERO walls or paths cut sharply into flat grass.
3. **Sculpted Organic Hillside Rock Outcrops & Softened Terrace Skirts:**
   - Instance `4–5` sculpted beveled/irregular mossy limestone garden rocks (`MultiMeshInstance3D` or kit mesh in `linde_glaze_m8_kit.glb`, strictly `<= 2.95 MiB`) along outer terrace skirts and hillside transitions while preserving **ZERO outer fortress curtain wall and ZERO moat** (`0` wall/moat nodes).
4. **Godot 4.7 Forward+ Soft Depth Stack (`SSAO + SSIL + Painted Cloud Sky`):**
   - Enable `SsaoEnabled = true` and `SsilEnabled = true` on `WorldEnvironment` (tuned warm porcelain-bounce crevice shadows inside colonnades, under eaves, and along stepped terraces!) plus soft sunlit spring clouds in the sky dome (`<= 20 ms` GPU median, `<= 2500` draws).
5. **Seamless Walk-In Civic Interiors + Auto Roof Cutaway (`SmartCameraOccluder`):**
   - Keep ambient porcelain cottages as closed exterior shells.
   - Build real **seamless walk-in interiors** (open `>= 2.6 m` arched porcelain doorway, Delft-tiled interior floor flush with exterior terrace, interior pottery/loom tables, porcelain display shelves, warm lantern/hearth lights, and separable roof/dome canopy mesh registered via `SmartCameraOccluder.RegisterRoofOrCeilingCanopy`) for **4 key civic landmarks**:
     1. **Crystal Conservatory Interior** (botanical walkway, central palm/lotus garden bed, stained-glass sunbeams)
     2. **Civic Guild Hall** (Delft tiled hall floor, porcelain-weaver reception desk, star-loom tapestry tables, warm lanterns)
     3. **Ceramic Kiln Firing Hall** (brick floor, potter's wheels, shelves of glazed cobalt amphorae, glowing beehive kiln hearth)
     4. **Lower Plaza Wisteria Tea Pavilion** (open inlaid tea seating floor, low porcelain tea tables & teapots)
   - Verify automated walk-in entry + `SmartCameraOccluder` automatic roof cutaway in `LindeGlazeVerify.cs` (`WALKIN_CHECK buildings=4 walkable=4 cutaway=4 PASS`) and render a dedicated **`V7_WalkInInteriorCutaway.png`** shot showing a `1.30 m` Player D standing inside an interior with its roof/dome cleanly cut away!

## Architecture & Isolation Constraints

- **Exclusive Lane B paths (zero overlap with Lane A `I-358`):**
  - `game-client/assets/models/env/linde-glaze/linde_glaze_m8_*.glb` (+ `.import`, each GLB strictly **`<= 2.95 MiB` / `3,093,299 B`**)
  - `game-client/assets/models/env/linde-glaze/textures/linde_*.png` (+ `.import`, `compress/mode=2`, `mipmaps/generate=true`, `<= 512px`)
  - `game-client/assets/shaders/linde_*.gdshader`
  - `game-client/scenes/verify/linde_glaze_verify.tscn`
  - `game-client/src/World/LindeGlazeVerify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/linde_m8_*.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m8_qa_verdict.json`
- **NEVER edit** `VerticalSliceRoot.cs`, `scripts/precheck.sh`, `atelier/atlas-world-panels/env-index.json`, `game-client/assets/manifest.json`, `content/studio/**`, or any `maro-bell-v2` file.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 rebuild/polish rounds** (`<= 60` tool calls) — stop cleanly after Round 3.

## Acceptance criteria

- [ ] Tree & shrub canopies use painterly alpha-cutout sakura/leaf cards with radial spherical normals and wind sway (replacing solid blob/sphere crowns), paired with `3,000+` garden-edge grass-blade/floral/pebble MultiMesh tufts and sculpted mossy garden rock outcrops.
- [ ] `WorldEnvironment` enables `SSAO` + `SSIL` (warm porcelain crevice/colonnade depth) + soft painted cloud sky while staying `<= 25 ms` GPU median (`target <= 15 ms`) and `<= 2500` draws with `0` shader errors.
- [ ] Four key civic landmarks (Crystal Conservatory Interior, Civic Guild Hall, Ceramic Kiln Firing Hall, Wisteria Tea Pavilion) have real seamless walk-in interiors with separable roof canopies registered with `SmartCameraOccluder.RegisterRoofOrCeilingCanopy`, verified by automated `WALKIN_CHECK` (`4/4` seamless entry + auto roof cutaway PASS) and rendered in `V7_WalkInInteriorCutaway.png`.
- [ ] Zero regressions: `0` outer wall/moat nodes, Conservatory `<= 30.0 m`, `5/5` exterior walkable routes (`2,255` samples, `blocked=False`, `terrainPoke=False`, `maxStep <= 0.286 m`), `12/12` grounded `1.30 m` NPCs, `6/6` sightlines `0%`, and every GLB `<= 2.95 MiB` (`3,093,299 B`) with `compress/mode=2` 3D textures.
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/linde_glaze_verify.tscn` prints `VERDICT PASS`, `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `ATLAS_SKIP_STUDIO=1 node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M8"`, target **`>= 8.5/10`**, floor **`>= 8.0/10`**) is run against refs `04` + `06` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m8_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m8_qa_verdict.json` (`owner_approved: false`).
