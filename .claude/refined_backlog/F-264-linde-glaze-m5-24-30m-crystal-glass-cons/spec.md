---
title: "Linde Glaze M5: 24-30m Crystal Glass Conservatory Dome, wisteria gazebo & blue-gold guild hall"
id: F-264
epic: E-013
status: refined
from_idea: I-346
---

# Linde Glaze M5: 24-30m Crystal Glass Conservatory Dome, wisteria gazebo & blue-gold guild hall

Build Milestone 5 (M5) of **Linde Glaze** (`town-porcelain-loom-sanctuary`, `E-013`) on top of the shipped M4 shader/atmosphere build (`F-262`, `3.13 ms` GPU, `2,255/2,255` walkable pass), elevating the town's signature hero landmarks to showcase architectural detail — **the `24–30 m` Crystal Glass Conservatory Dome & twin flanking blue-gold turrets, sculpted wisteria-draped lower-plaza Garden Gazebos, the blue-and-gold domed Civic Guild Hall, and sculpted hero plaza fountain water-spires** — faithful to refs `04-linde-glaze-porcelain-garden-city.png` & `06-linde-glaze-the-glazed-garden-town.png` and preserving the celadon-porcelain dome & arched causeway language anchoring the Abyssal `Glazed Dome Quarter` (per `docs/superpowers/plans/2026-11-24-atlas-map-plan-rollout-from-abyssal-template.md` §2C).

## M5 Hero Landmark Craft Scope (Directly Resolving M4 P1/P2s!)

1. **Hero Crystal Glass Conservatory Dome (`24–30 m`, hard cap `<= 30.0 m`) & Twin Blue-Gold Turrets (`V1`, `V4`, `V5`):**
   - Resolve M4 `#2 P1` ("conservatory reads mainly as a gold wireframe against bright sky"): sculpt a deeply legible translucent-tinted aquamarine/crystal ribbed glass conservatory dome with rich interior botanical greenery/palms visible behind glass, double-tiered gold meridian ribs & lantern cupola finial, an unmistakable cobalt-and-gold Delft floral rose-medallion gable pediment, 12-bay arched porcelain colonnade drum, and flanking blue-and-gold ribbed palace turrets + glazed wintergarden wings.
2. **Hero Wisteria-Draped Garden Gazebos & Sculpted Fountain Spires (`V1`, `V2`, `V5`):**
   - Resolve M4 `#1 P1` ("fountain reads as small static blue"): sculpt tall shimmering parabolic water-arc jets & tiered cascading overflow sheets on the central Delft porcelain fountain, and upgrade the lower plaza's wisteria-draped porcelain gazebos with fluted columns, scalloped cobalt-and-gold cupolas, hanging lanterns, and lush cascading violet wisteria garlands matching ref `04`.
3. **Hero Blue-and-Gold Domed Civic Guild Hall (`15–22 m`, `V4`, `V5`):**
   - Upgrade the mid-right Civic Guild Hall into a commanding porcelain-and-cobalt landmark with ribbed cobalt dome, gold spire finial, grand arched entrance portico, sculpted Delft blue-and-white rose-window medallions, projecting stone balconies, and warm glowing arched clerestory windows matching ref `06`.
4. **Preserve M4 Shaders, Walkability & Budget:**
   - Keep all 4 M4 Forward+ shaders (`linde_porcelain_glaze`, `linde_water_glass`, `linde_spring_foliage`, `linde_terrain_stone`) wired cleanly in `LindeGlazeVerify.cs`, strictly `0` fortress curtain wall/moat nodes, `WALKABLE_CHECK` 100% PASS (`routes=5`, `blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`, `maxSeamDeltaY <= 0.015 m`), and GLB strictly `<= 2.95 MiB` (`3,093,299 B`).

## Architecture & Isolation Constraints

- **Exclusive Lane B paths (zero overlap with Lane A `E-012`):**
  - `game-client/assets/models/env/linde-glaze/linde_glaze_m5_masterplan.glb` (+ `.import` & compressed `mode=2` textures, strictly **`<= 2.95 MiB` / `3,093,299 B`**).
  - `game-client/assets/shaders/linde_*.gdshader` (refine glass/water shader contrast if needed for Conservatory Dome readability!).
  - `game-client/scenes/verify/linde_glaze_verify.tscn`
  - `game-client/src/World/LindeGlazeVerify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/linde_m5_masterplan.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m5_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `env-index.json`, `manifest.json`, `content/studio/**`) during M5.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 rebuild rounds** (`<= 60` tool calls) — stop cleanly after Round 3.

## Acceptance criteria

- [ ] Upper Crystal Glass Conservatory Dome (`24–30 m`, `<= 30.0 m` cap) displays legible tinted crystal glass panels with visible interior greenery, gold meridian ribs + cupola finial, prominent cobalt-and-gold floral pediment medallion, 12-bay arched drum, and flanking blue-gold turrets in V1, V4, and V5.
- [ ] Lower plaza features sculpted shimmering parabolic water-arc jets/cascades on the tiered Delft fountain plus detailed wisteria-draped porcelain gazebos with fluted columns, scalloped cobalt domes, and violet wisteria cascades matching ref `04`.
- [ ] Civic Guild Hall (`15–22 m`, right mid-terrace) features a ribbed blue-and-gold dome, arched portico, Delft medallion trim, balconies, and warm glowing windows matching ref `06`.
- [ ] Zero regressions: all 4 M4 `.gdshader` shaders compile cleanly (`0` errors), `0` wall/moat nodes, `4/4` `1.300 m` Player D grounded, `WALKABLE_CHECK` 100% PASS (`routes=5`, `blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), and GLB `<= 2.95 MiB` (`3,093,299 B`).
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/linde_glaze_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`, `<= 25 ms` GPU, `<= 2500` draws), `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M5"`, target **`>= 8.5/10`**, floor **`>= 8.0/10`**) is run against refs `04` + `06` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m5_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m5_qa_verdict.json` (`owner_approved: false`).
