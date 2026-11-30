---
title: "Linde Glaze M7: Full town assembly, sakura/lavender/wisteria flora, NPC life & Atelier plates"
id: F-268
epic: E-013
status: refined
from_idea: I-348
---

# Linde Glaze M7: Full town assembly, sakura/lavender/wisteria flora, NPC life & Atelier plates

Build the **FINAL Milestone 7 (M7)** of **Linde Glaze** (`town-porcelain-loom-sanctuary`, `E-013`) on top of the shipped M6 baseline (`F-266`, `7.2/10`, `2.80 ms` GPU, `2,255/2,255` walkable pass), delivering the complete, living porcelain garden starter town — **lush MultiMesh sakura/lavender/wisteria/cypress flora across terraces & outer hills, floating cherry-blossom petal & fountain-spray VFX, grounded `1.30 m` Linde townsfolk NPC life, crisp kiln/cottage polish, and Atelier review plate registration** — aligned 1:1 with refs `04-linde-glaze-porcelain-garden-city.png` & `06-linde-glaze-the-glazed-garden-town.png` and §2C of `docs/superpowers/plans/2026-11-24-atlas-map-plan-rollout-from-abyssal-template.md`.

## M7 Full Assembly, Living Flora, NPC Life & Atelier Plate Scope

1. **Lush MultiMesh Sakura, Cypress, Lavender & Hydrangea Flora (`LindeGlazeVerify.cs` `MultiMeshInstance3D`):**
   - Populate the terraced garden beds, perimeter Type-A hedges, S-curved causeway borders, and rolling perpetual-spring outer meadow hillsides (`V1`–`V6`) with instanced multi-hue pink cherry-blossom trees, tall cypress spires, flowering lavender/hydrangea tufts, and warm lantern posts (`<= 12 ms` GPU median, `<= 1500` draws) — solving the sparse outer meadow critique from M4–M6 without bloating GLB bytes (`<= 2.95 MiB`)!
   - Add gentle drifting pink sakura-petal `GpuParticles3D` + sparkling fountain spray mist in `V1`/`V2`/`V4`.
2. **Grounded `1.30 m` Linde Folk NPC Life (`AssetRegistry.Resolve`):**
   - Spawn `8–12` grounded `1.30 m` townsfolk/artisan/merchant proxies (reusing bespoke `npc:maro_folk_girl` / manifest character keys normalized to `1.30 m` with varied hair/garment tones & idle/walk poses, grounded via physics raycast onto exact terrace `Y`, strictly ignoring legacy un-rescaled JSON coords!) across Lower Fountain Plaza, Pottery Bazaar, Colonnade Walk, Kiln Quarter, and Conservatory Forecourt.
3. **Final M6 Craft Polish (Kiln Workshop Roofs & Facade Depth):**
   - Sharpen Kiln Quarter workshop gable overhangs, dormer/chimney silhouettes, and colonnade/pavilion joints (`M6 #2/#3 P1`) while keeping `linde_glaze_m7_masterplan.glb` (or updated M6/M7 GLB) strictly `<= 2.95 MiB` (`3,093,299 B`, compressed `mode=2` textures).
4. **Atelier Plates Registration (`atelier/atlas-world-panels/linde-m7-env-plates/`):**
   - Save optimized JPEG plates (`<= 250 KB` each) for all 6 canonical Linde Glaze M7 views (`V1_LowerPlazaFountain.jpg` .. `V6_TopDownPlan.jpg`) under `atelier/atlas-world-panels/linde-m7-env-plates/` and register `"linde_m7"` in `atelier/atlas-world-panels/env-index.json`, ensuring `node --test atelier/atlas-world-panels/tests/env-index.test.mjs` passes 100%.
5. **Zero Regressions:**
   - Keep all 4 M4 `.gdshader` shaders (`0` errors), M5 Crystal Conservatory (`<= 30.0 m`) + Fountain Arcs + Guild Hall, `0` fortress wall/moat nodes, `6/6` sightlines `0%`, and `WALKABLE_CHECK` 100% PASS (`routes=5`, `samples=2255`, `blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`, `maxSeamDeltaY <= 0.015 m`).

## Architecture & Isolation Constraints

- **Exclusive Lane B paths (zero overlap with Lane A `Maro M6`):**
  - `game-client/assets/models/env/linde-glaze/linde_glaze_m7_masterplan.glb` (+ `.import` & compressed `mode=2` textures, strictly **`<= 2.95 MiB` / `3,093,299 B`**).
  - `game-client/assets/shaders/linde_*.gdshader`
  - `game-client/scenes/verify/linde_glaze_verify.tscn`
  - `game-client/src/World/LindeGlazeVerify.cs`
  - `atelier/atlas-world-panels/linde-m7-env-plates/*.jpg`
  - `atelier/atlas-world-panels/env-index.json` (Lane B ONLY — Lane A `Maro M6` does NOT touch `env-index.json`!)
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/linde_m7_masterplan.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m7_qa_verdict.json`
- **NEVER edit** `VerticalSliceRoot.cs`, `scripts/precheck.sh`, `game-client/assets/manifest.json`, `content/studio/**`, or any `maro-bell-v2` file.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 rebuild/polish rounds** (`<= 60` tool calls) — stop cleanly after Round 3.

## Acceptance criteria

- [ ] MultiMesh sakura trees, cypress spires, lavender/hydrangea clusters, and drifting sakura-petal + fountain-spray `GpuParticles3D` dress both the amphitheater terraces and rolling perpetual-spring outer meadow hills (`V1`–`V6`) while staying `<= 25 ms` GPU median (`target <= 12 ms`) and `<= 2500` draws.
- [ ] `8–12` grounded `1.30 m` Linde townsfolk/artisan NPCs populate Lower Plaza, Pottery Bazaar, Colonnade Walk, Kiln Quarter, and Conservatory Forecourt via `AssetRegistry.Resolve` with zero floating or buried feet.
- [ ] All 6 Linde Glaze M7 plates (`<= 250 KB` JPEG each) are saved under `atelier/atlas-world-panels/linde-m7-env-plates/`, registered under `"linde_m7"` in `atelier/atlas-world-panels/env-index.json`, and pass `node --test atelier/atlas-world-panels/tests/env-index.test.mjs`.
- [ ] Zero regressions: all 4 M4 `.gdshader` shaders compile (`0` errors), Conservatory `<= 30.0 m`, `0` fortress wall/moat nodes, `WALKABLE_CHECK` 100% PASS (`routes=5`, `blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), and GLB `<= 2.95 MiB` (`3,093,299 B`).
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/linde_glaze_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`), `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M7"`, target **`>= 8.5/10`**, Epic M7 floor **`>= 8.0/10`**) is run against refs `04` + `06` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m7_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m7_qa_verdict.json` (`owner_approved: false`).
