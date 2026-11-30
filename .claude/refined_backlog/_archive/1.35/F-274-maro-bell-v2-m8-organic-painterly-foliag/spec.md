---
title: "Maro Bell v2 M8: Organic painterly foliage, grass/cliff breakup, SSAO/SSIL & seamless walk-in civic interiors"
id: F-274
epic: E-012
status: refined
from_idea: I-358
---

# Maro Bell v2 M8: Organic painterly foliage, grass/cliff breakup, SSAO/SSIL & seamless walk-in civic interiors

Upgrade shipped **Maro Bell v2 M7** (`F-270`) to break the boxy/procedural look into an organic anime-painterly world AND deliver **Type 2 Seamless Walk-In Civic Interiors with Automatic Roof Cutaway** (`SmartCameraOccluder.RegisterRoofOrCeilingCanopy`, owner decision 2026-11-25).

## M8 Organic Visual Overhaul & Walk-In Scope

1. **Painterly Alpha-Cutout Leaf-Card Foliage + Spherical Normals (Kill Ping-Pong Ball Trees!):**
   - Author a procedural/painted RGBA leaf-cluster alpha texture (`game-client/assets/models/env/maro-bell-v2/textures/maro_v2_leaf_cards.png` `<= 512x512`, `compress/mode=2`, `mipmaps/generate=true`) and replace solid blob/sphere tree crowns in `MaroBellV2Verify.cs` with layered crossed alpha-cutout leaf-card clusters using **radial spherical normals**, wind sway, and sunlit translucent backlight (`maro_v2_hills_foliage.gdshader`) — creating soft Ghibli/Genshin painterly tree silhouettes!
2. **Roadside & Wall-Base Grass-Blade / Pebble MultiMesh Edge Breakup (Kill 90° Seams!):**
   - Scatter `3,000+` instanced animated 3D grass-blade tufts, wildflower clumps, and mossy pebbles hugging street curbs, house foundations, stair flanks, quay walls, and riverbanks (`MultiMeshInstance3D`) to dissolve hard 90° intersections.
3. **Sculpted Organic Cliff Rock Kit & Softened Silhouette Transitions:**
   - Instance `4–5` sculpted organic beveled/irregular cliff rock outcrops (`MultiMeshInstance3D` or kit mesh in `maro_bell_v2_m8_kit.glb`, strictly `<= 2.95 MiB`) along sheer cliff ledges, waterfall drops, and rocky riverbanks so terrain cliffs read as natural hand-sculpted rock rather than angular grid facets.
4. **Godot 4.7 Forward+ Soft Depth Stack (`SSAO + SSIL + Painted Cloud Sky`):**
   - Enable `SsaoEnabled = true` and `SsilEnabled = true` on `WorldEnvironment` (tuned warm crevice shadows under eaves, arches, stair risers, and wall bases!) plus soft drifting sunlit clouds in the sky shader/dome (`<= 20 ms` GPU median, `<= 2500` draws).
5. **Seamless Walk-In Civic Interiors + Auto Roof Cutaway (`SmartCameraOccluder`):**
   - Keep ambient residential houses as closed exterior shells.
   - Build real **seamless walk-in interiors** (open `>= 2.6 m` arched doorway, stone/wood interior floor flush with exterior street, interior counters/tables/bookshelves/forge anvil/warm hearth lights, and separable roof canopy mesh registered via `SmartCameraOccluder.RegisterRoofOrCeilingCanopy`) for **4 key civic landmarks**:
     1. **Adventurer's Guild Hall** (quest board, guild reception counter, oak tables, warm hearth)
     2. **Harbor Hearth Inn** (tavern bar counter, dining tables, lanterns, cozy fireplace)
     3. **Craft Forge & Kiln Workshop** (glowing forge hearth, anvil, weapon/tool racks, workbenches)
     4. **Bell Sanctuary Vault** (open ceremonial nave beneath the hanging bronze Great Bell)
   - Verify automated walk-in entry + `SmartCameraOccluder` automatic roof cutaway in `MaroBellV2Verify.cs` (`WALKIN_CHECK buildings=4 walkable=4 cutaway=4 PASS`) and render a dedicated **`V9_WalkInInteriorCutaway.png`** shot showing a `1.30 m` Player D standing inside an interior with its roof automatically cut away!

## Architecture & Isolation Constraints

- **Exclusive Lane A paths (zero overlap with Lane B `I-359`):**
  - `game-client/assets/models/env/maro-bell-v2/maro_bell_v2_m8_*.glb` (+ `.import`, each GLB strictly **`<= 2.95 MiB` / `3,093,299 B`**)
  - `game-client/assets/models/env/maro-bell-v2/textures/maro_v2_*.png` (+ `.import`, `compress/mode=2`, `mipmaps/generate=true`, `<= 512px`)
  - `game-client/assets/shaders/maro_v2_*.gdshader`
  - `game-client/scenes/verify/maro_bell_v2_verify.tscn`
  - `game-client/src/World/MaroBellV2Verify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/maro_v2_m8_*.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m8_qa_verdict.json`
- **NEVER edit** `VerticalSliceRoot.cs`, `scripts/precheck.sh`, `atelier/atlas-world-panels/env-index.json`, `game-client/assets/manifest.json`, `content/studio/**`, shipped v1 `maro-bell/`, or any `linde-glaze` file.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 rebuild/polish rounds** (`<= 60` tool calls) — stop cleanly after Round 3.

## Acceptance criteria

- [ ] Tree canopies use painterly alpha-cutout leaf cards with radial spherical normals and wind sway (replacing solid blob/sphere crowns), paired with `3,000+` curbside/foundation grass-blade & pebble MultiMesh tufts and sculpted organic cliff rock outcrops across cliffs/riverbanks.
- [ ] `WorldEnvironment` enables `SSAO` + `SSIL` (warm crevice/under-eave depth) + soft painted cloud sky while staying `<= 25 ms` GPU median (`target <= 15 ms`) and `<= 2500` draws with `0` shader errors.
- [ ] Four key civic landmarks (Adventurer's Guild Hall, Harbor Hearth Inn, Craft Forge Workshop, Bell Sanctuary Vault) have real seamless walk-in interiors with separable roof canopies registered with `SmartCameraOccluder.RegisterRoofOrCeilingCanopy`, verified by automated `WALKIN_CHECK` (`4/4` seamless entry + auto roof cutaway PASS) and rendered in `V9_WalkInInteriorCutaway.png`.
- [ ] Zero regressions: `5/5` exterior walkable routes PASS (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.28 m`), Bell Sanctuary `<= 32 m`, `12/12` grounded `1.30 m` NPCs, `6/6` sightlines `0%`, and every GLB `<= 2.95 MiB` (`3,093,299 B`) with `compress/mode=2` 3D textures.
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/maro_bell_v2_verify.tscn` prints `VERDICT PASS`, `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `ATLAS_SKIP_STUDIO=1 node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M8"`, target **`>= 8.5/10`**, floor **`>= 8.0/10`**) is run against refs `05` + `10` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m8_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m8_qa_verdict.json` (`owner_approved: false`).
