---
title: "Maro Bell v2 M6: 1.30m-true 1-story/2-story townhouse rows, riverside market stalls & kiln workshops"
id: F-267
epic: E-012
status: refined
from_idea: I-340
---

# Maro Bell v2 M6: 1.30m-true 1-story/2-story townhouse rows, riverside market stalls & kiln workshops

Build Milestone 6 (M6) of **Maro Bell v2** (`town-lantern-hollow`, `E-012`) on top of the shipped M5 hero landmarks (`F-265`, `4.30 ms` GPU, `5/5` walkable pass), elevating the town's residential fabric, riverside market stalls, and artisan kiln workshops to Prototype D (`1.30 m` Player D) architectural craft — directly addressing M5's `#2 P1` (quay half-timbering depth) & `#4 P1` (civic vs residential silhouette hierarchy) and staying faithful to refs `05-maro-bell-riverside-market.png` and `10-maro-bell-town-concept-showcase.png` (and §2C map-anchor alignment).

## M6 Townhouse, Market Stall & Kiln Workshop Craft Scope

1. **1.30 m-True Half-Timbered 1-Story (`6–7 m`) & 2-Story (`11–14 m`) Townhouse Rows (`V1`, `V2`, `V3`, `V5`):**
   - Resolve M5 `#2 P1`: articulate foreground quay and hillside townhouses with warm dark-oak half-timber framing, jettied upper stories, recessed `2.4–3.2 m` arched timber doorways, shuttered windows with flowerboxes, dormer gables, stone chimney stacks, and varied terracotta vs cobalt-slate rooflines so residential streets feel handcrafted and subordinate to the `29.85 m` Bell Sanctuary & `16.6–20.8 m` civic halls (`#4 P1`).
2. **Riverside Quay Market Stalls & Timber Landing Props (`V1`, `V3`):**
   - Detail the crescent riverside market promenade with striped crimson-and-cream & blue-and-cream canvas stalls, timber framing, chibi-proportioned display counters loaded with crates, barrels, bread/pottery baskets, fish/produce trays, moored wooden river skiffs with coiled ropes, and warm iron hanging lanterns matching ref `05`.
3. **Artisan Kiln & Blacksmith Workshop Yards (`V2`, `V3`, `V5`):**
   - Enrich the craft quarter around the Forge & Kiln Hall with stone workshop overhangs, firewood stacks, glowing kiln hearths, ceramic/metalwork display tables, and warm timber courtyard fencing.
4. **Preserve M4 Shaders, M5 Hero Landmarks, Walkability & Budget (DO NOT REGRESS!):**
   - Keep all 4 M4 Forward+ `.gdshader` shaders (`0` errors), 18 warm lanterns, 5 waterfall/fountain mist emitters, M5 Bell Sanctuary (`29.85 m <= 32 m`), Astrolabe Fountain, Guild/Forge/Inn civic halls, non-circular hillside layout, `5/5` walkable routes PASS (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), `3/3` `1.30 m` Player D grounded, and GLB strictly **`<= 2.95 MiB` (`3,093,299 B`)**.

## Architecture & Isolation Constraints

- **Exclusive Lane A paths (zero overlap with Lane B `E-013`):**
  - `game-client/assets/models/env/maro-bell-v2/maro_bell_v2_m6_masterplan.glb` (+ `.import`, strictly **`<= 2.95 MiB` / `3,093,299 B`**).
  - `game-client/assets/shaders/maro_v2_*.gdshader` (refine river turquoise-jade contrast `#3 P1` if helpful!).
  - `game-client/scenes/verify/maro_bell_v2_verify.tscn`
  - `game-client/src/World/MaroBellV2Verify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/maro_v2_m6_masterplan.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m6_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `env-index.json`, `manifest.json`, `content/studio/**`) during M6.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 rebuild rounds** (`<= 60` tool calls) — stop cleanly after Round 3.

## Acceptance criteria

- [ ] 1-story (`6–7 m`) and 2-story (`11–14 m`) half-timbered townhouse rows across the crescent quay and hillside feature dark-oak timber framing, recessed `2.4–3.2 m` doorways, shuttered windows/flowerboxes, dormers, and chimneys (`V1`, `V2`, `V3`, `V5`).
- [ ] Crescent riverside quay features stocked striped market stalls (crates, barrels, pottery/produce baskets, hanging lanterns) and detailed wooden river skiffs matching ref `05`.
- [ ] Craft/kiln quarter displays glowing hearth workshops, firewood racks, and artisan work porches clearly subordinate to the `29.85 m` Bell Sanctuary & `16.6–20.8 m` civic halls.
- [ ] Zero regressions: all 4 M4 `.gdshader` shaders compile (`0` errors), non-circular hillside layout intact, `5/5` Godot walkable routes PASS (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), `3/3` `1.30 m` Player D grounded, and GLB `<= 2.95 MiB` (`3,093,299 B`).
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/maro_bell_v2_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`, `<= 25 ms` GPU, `<= 2500` draws), `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M6"`, target **`>= 8.5/10`**, floor **`>= 8.0/10`**) is run against refs `05` + `10` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m6_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m6_qa_verdict.json` (`owner_approved: false`).
