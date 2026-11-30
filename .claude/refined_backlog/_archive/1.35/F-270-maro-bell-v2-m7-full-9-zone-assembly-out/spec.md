---
title: "Maro Bell v2 M7: Full 9-zone assembly, outskirts meadows, NPC/boat life, Atelier plates & v2 cutover"
id: F-270
epic: E-012
status: refined
from_idea: I-341
---

# Maro Bell v2 M7: Full 9-zone assembly, outskirts meadows, NPC/boat life, Atelier plates & v2 cutover

Build the **FINAL Milestone 7 (M7)** of **Maro Bell v2** (`town-lantern-hollow`, `E-012`) on top of the shipped M6 baseline (`F-267`, `7.2/10`, `4.36 ms` GPU, `5/5` walkable routes PASS), delivering the complete, living 9-zone riverside hillside starter town — **lush MultiMesh outskirts meadows & hillside tree groves, drifting petal/mist VFX, grounded `1.30 m` Maro Folk NPC & riverboat life, final M6 forge/roof polish, and Atelier `m7-v2-env-plates/` registration** — aligned 1:1 with `hearthbloom-step5-v3-full.png` & Hero Landmark refs `05-maro-bell-riverside-market.png` + `10-maro-bell-town-concept-showcase.png` (per §2C of `docs/superpowers/plans/2026-11-24-atlas-map-plan-rollout-from-abyssal-template.md`) while keeping shipped v1 (`MaroBellVerify*.cs`, `models/env/maro-bell/`, `content/maps/maro-bell.json`) 100% untouched and green.

## M7 Full Assembly, Living Flora, NPC/Boat Life & Atelier Plate Scope

1. **Lush MultiMesh Outskirts Meadows, Foothill Groves & Terrace Planters (`MultiMeshInstance3D` in `MaroBellV2Verify.cs`):**
   - Dress the rolling `200–400 m` outskirts meadows, northern windmill foothills, riverbanks, cliff ledges, and town terrace planters (`V1`–`V6`) with `2,000+` instanced broadleaf sunlit trees, golden-autumn accents, cypress spires, flowering meadow shrubs, and wildflower tufts (`<= 12 ms` GPU median, `<= 1500` draws) without bloating GLB bytes (`<= 2.95 MiB`), keeping distant `GEO-08` ridges snow-free emerald-blue!
   - Enhance the 5 waterfall/fountain `GpuParticles3D` mist emitters + subtle drifting golden sunlit blossom/pollen particles in `V1`/`V2`/`V4`.
2. **Grounded `1.30 m` Maro Folk NPC & Riverboat Life (`AssetRegistry.Resolve`):**
   - Spawn `10–14` grounded `1.30 m` townsfolk/merchant/adventurer NPCs (reusing bespoke `npc:maro_folk_girl` / manifest character keys normalized to `1.30 m` with varied hair colors via `CharacterCustomization.SetHairColor` and idle/walk/browsing poses, grounded via physics raycast onto exact street/quay/plaza `Y`, strictly clear of sightlines and `5/5` walkable routes!) across the Crescent Quay Market, S-Bridge approach, Astrolabe Plaza, Forge Courtyard, and Bell Sanctuary Forecourt.
   - Add riverboat & quay life touches (gently moored wooden skiffs with lanterns/cargo along the crescent river bend).
3. **Final M6 Craft Polish (Forge East Facade & District Roof Hue Variety):**
   - Resolve M6's 2 P1s: enrich the Forge/Kiln Hall East facade (`V7`) with framed stone arch windows/timber bracing/hearth detail, and introduce natural roof-tone variation (weathered terracotta, muted slate-blue, warm ochre-slate) across hillside districts (`V5`) so the skyline feels organic and hand-built.
4. **Atelier Plates Registration (`atelier/atlas-world-panels/m7-v2-env-plates/`):**
   - Save 6 optimized JPEG plates (`<= 250 KB` each) for canonical Maro Bell v2 M7 shots (`V1_QuayMarket.jpg` .. `V6_TopDownPlan.jpg`) under `atelier/atlas-world-panels/m7-v2-env-plates/` and register `"maro_v2_m7"` in `atelier/atlas-world-panels/env-index.json` (preserving `"m7"` and `"linde_m7"` intact!), ensuring `node --test atelier/atlas-world-panels/tests/env-index.test.mjs` passes 100%.
5. **Safe v1 Compatibility & Zero Regressions:**
   - Keep shipped v1 (`game-client/assets/models/env/maro-bell/`, `MaroBellVerify*.cs`, `PocMaro10mVerify.cs`, `content/maps/maro-bell.json`, `VerticalSliceRoot.cs`, `scripts/precheck.sh`, `game-client/assets/manifest.json`) untouched and green.
   - Keep all 4 M4 `.gdshader` shaders (`0` errors), Bell Sanctuary `29.85 m <= 32 m`, non-circular asymmetric hillside layout, `6/6` sightlines `0%`, `5/5` walkable routes PASS (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), and GLB strictly `<= 2.95 MiB` (`3,093,299 B`).

## Architecture & Isolation Constraints

- **Exclusive Lane A M7 paths:**
  - `game-client/assets/models/env/maro-bell-v2/maro_bell_v2_m7_masterplan.glb` (+ `.import`, strictly **`<= 2.95 MiB` / `3,093,299 B`**).
  - `game-client/assets/shaders/maro_v2_*.gdshader`
  - `game-client/scenes/verify/maro_bell_v2_verify.tscn`
  - `game-client/src/World/MaroBellV2Verify.cs`
  - `atelier/atlas-world-panels/m7-v2-env-plates/*.jpg`
  - `atelier/atlas-world-panels/env-index.json` (adds `"maro_v2_m7"` alongside `"m7"` and `"linde_m7"`)
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/maro_v2_m7_masterplan.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m7_qa_verdict.json`
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 rebuild/polish rounds** (`<= 60` tool calls) — stop cleanly after Round 3.

## Acceptance criteria

- [ ] MultiMesh outskirts meadow groves (`2,000+` instanced trees, shrubs, wildflowers, and terrace planters) + waterfall/blossom `GpuParticles3D` dress the rolling hillside valley and town terraces (`V1`–`V6`) while staying `<= 25 ms` GPU median (`target <= 12 ms`) and `<= 2500` draws.
- [ ] `10–14` grounded `1.30 m` Maro Folk NPCs populate the Crescent Quay Market, S-Bridge, Astrolabe Plaza, Forge Courtyard, and Bell Sanctuary Forecourt via `AssetRegistry.Resolve` with zero floating or buried feet.
- [ ] All 6 Maro Bell v2 M7 plates (`<= 250 KB` JPEG each) are saved under `atelier/atlas-world-panels/m7-v2-env-plates/`, registered under `"maro_v2_m7"` in `atelier/atlas-world-panels/env-index.json` (preserving `"m7"` and `"linde_m7"`), and pass `node --test atelier/atlas-world-panels/tests/env-index.test.mjs`.
- [ ] Zero regressions: all 4 M4 `.gdshader` shaders compile (`0` errors), Bell Sanctuary `<= 32 m`, non-circular hillside layout intact, `5/5` Godot walkable routes PASS (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), shipped v1 untouched, and GLB `<= 2.95 MiB` (`3,093,299 B`).
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/maro_bell_v2_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`), `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M7"`, target **`>= 8.5/10`**, Epic M7 floor **`>= 8.0/10`**) is run against refs `05` + `10` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m7_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m7_qa_verdict.json` (`owner_approved: false`).
