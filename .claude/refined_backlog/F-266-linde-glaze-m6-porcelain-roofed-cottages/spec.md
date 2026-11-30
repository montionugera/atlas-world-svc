---
title: "Linde Glaze M6: Porcelain-roofed cottages, pottery stalls, brick kiln ovens & garden pavilions"
id: F-266
epic: E-013
status: refined
from_idea: I-347
---

# Linde Glaze M6: Porcelain-roofed cottages, pottery stalls, brick kiln ovens & garden pavilions

Build Milestone 6 (M6) of **Linde Glaze** (`town-porcelain-loom-sanctuary`, `E-013`) on top of the shipped M5 hero landmarks (`F-264`, `3.52 ms` GPU, `2,255/2,255` walkable pass), elevating the town's residential fabric, market life, ceramic kiln workshops, and hillside garden pavilions to Prototype D (`1.30 m` Player D) architectural craft — faithful to refs `04-linde-glaze-porcelain-garden-city.png` and `06-linde-glaze-the-glazed-garden-town.png` and preserving the celadon-porcelain dome & arched causeway language anchoring Abyssal `Glazed Dome Quarter` (per `docs/superpowers/plans/2026-11-24-atlas-map-plan-rollout-from-abyssal-template.md` §2C).

## M6 Townhouse, Market Stall, Kiln Workshop & Pavilion Craft Scope

1. **1.30 m-True Porcelain-Roofed Cottages (`6–7 m` 1-story & `11–14 m` 2-story, `V1`, `V2`, `V4`, `V5`):**
   - Upgrade residential clusters across all amphitheater tiers with varied pitched cobalt-glazed & warm-terracotta roofs, recessed `2.4–3.0 m` arched doorways, blue-trimmed shuttered windows with flowerboxes, half-timber/porcelain banding, chimney pots, and cantilevered garden balconies (eliminating uniform repetitive white block facades noted in M5 P2!).
2. **Lower Plaza Porcelain Pottery Market Stalls (`V1`, `V2`):**
   - Detail the foreground-left pottery bazaar with striped cobalt-and-cream fabric canopies, timber framing, `0.58 m` chibi-proportioned display counters loaded with glazed blue-and-white ceramic vases, amphorae, stacked teacups, woven baskets, and hanging warm lanterns matching ref `04`.
3. **Artisan Brick Kiln Ovens & Pottery Drying Workshops (`V3`, `V5`):**
   - Enrich the Kiln Quarter with stepped stone workshop porches, arched brick firing chambers with glowing ember cores & iron flue dampers, firewood racks, rows of unfired terracotta & glazed cobalt porcelain jars cooling on drying shelves, and varied brick-and-porcelain artisan cottages framing the kiln courtyard (`ref 06`).
4. **Hillside Garden Pavilions, Wisteria Pergolas & Planted Terrace Rhythm (`V2`, `V4`, `V5`, `V6`):**
   - Intersperse petite blue-domed tea pavilions, curved wisteria-draped wooden trellises, and lush terraced floral beds along the mid-and-upper slopes so V5 and V6 read as a dense, inhabited living porcelain garden city without touching `0` fortress wall/moat invariants.
5. **Preserve M4 Shaders, M5 Hero Landmarks, Walkability & Budget:**
   - Keep all 4 M4 Forward+ `.gdshader` shaders (`0` errors), M5 Crystal Conservatory (`29.65 m <= 30.0 m`) + Fountain Arcs + Guild Hall, `0` wall/moat nodes, `4/4` `1.300 m` Player D grounded, `WALKABLE_CHECK` 100% PASS (`routes=5`, `blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`, `maxSeamDeltaY <= 0.015 m`), and GLB strictly **`<= 2.95 MiB` (`3,093,299 B`)**.

## Architecture & Isolation Constraints

- **Exclusive Lane B paths (zero overlap with Lane A `E-012`):**
  - `game-client/assets/models/env/linde-glaze/linde_glaze_m6_masterplan.glb` (+ `.import` & compressed `mode=2` textures, strictly **`<= 2.95 MiB` / `3,093,299 B`**).
  - `game-client/assets/shaders/linde_*.gdshader` (optional subtle tweak only if needed).
  - `game-client/scenes/verify/linde_glaze_verify.tscn`
  - `game-client/src/World/LindeGlazeVerify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/linde_m6_masterplan.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m6_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `env-index.json`, `manifest.json`, `content/studio/**`) during M6.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 rebuild rounds** (`<= 60` tool calls) — stop cleanly after Round 3.

## Acceptance criteria

- [ ] 1-story (`6–7 m`) and 2-story (`11–14 m`) porcelain-roofed cottages across all amphitheater tiers feature varied rooflines, `2.4–3.0 m` arched doorways, blue-trimmed shuttered windows/flowerboxes, and balconies breaking flat repetitive terrace silhouettes (`V1`, `V2`, `V4`, `V5`).
- [ ] Lower plaza pottery bazaar displays striped cobalt-and-cream stalls with `0.58 m` counters stocked with glazed blue-and-white vases/pottery and warm lanterns (`V1`).
- [ ] Kiln Quarter (`V3`) displays glowing arched brick kiln ovens, firewood racks, glazed/terracotta pottery drying porches, and artisan workshop facades cleanly integrated on stepped terraces.
- [ ] Zero regressions: all 4 M4 `.gdshader` shaders compile (`0` errors), M5 Crystal Conservatory (`<= 30.0 m`) + Fountain Arcs + Guild Hall intact, `0` wall/moat nodes, `4/4` `1.300 m` Player D grounded, `WALKABLE_CHECK` 100% PASS (`routes=5`, `blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), and GLB `<= 2.95 MiB` (`3,093,299 B`).
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/linde_glaze_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`, `<= 25 ms` GPU, `<= 2500` draws), `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M6"`, target **`>= 8.5/10`**, floor **`>= 8.0/10`**) is run against refs `04` + `06` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m6_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m6_qa_verdict.json` (`owner_approved: false`).
