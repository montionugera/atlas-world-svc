---
title: "Maro Bell v2 M5: 24-30m Bell Tower Sanctuary, plaza astrolabe fountain & civic guild/craft halls"
id: F-265
epic: E-012
status: refined
from_idea: I-339
---

# Maro Bell v2 M5: 24-30m Bell Tower Sanctuary, plaza astrolabe fountain & civic guild/craft halls

Build Milestone 5 (M5) of **Maro Bell v2** (`town-lantern-hollow`, `E-012`) on top of the shipped M4 shader/golden-hour lighting baseline (`F-263`, `4.64 ms` GPU, `5/5` walkable pass), elevating the town's signature hero landmarks to showcase architectural detail — **the `24–30 m` Open-Arch Bell Tower Sanctuary & suspended bronze Great Bell, the Central Astrolabe Fountain, and the Adventurer's Guild Hall, Hearth Inn & Craft Forge** — faithful to concept refs `05-maro-bell-riverside-market.png` and `10-maro-bell-town-concept-showcase.png` (and aligned with `hearthbloom-step5-v3-full.png` per `docs/superpowers/plans/2026-11-24-atlas-map-plan-rollout-from-abyssal-template.md` §2C).

## M5 Hero Landmark Craft Scope

1. **Hero `24–30 m` Bell Tower Sanctuary & Great Bronze Bell (`<= 32.0 m` hard cap, `V2`, `V4`, `V5`):**
   - Sculpt a commanding multi-tiered open-arch Romanesque Bell Sanctuary Basilica with chamfered ashlar buttresses, moulded stone archivolts, twin flanking cobalt-slate bell turrets with gold finials, vaulted cloister wings, and a richly profiled hanging bronze Great Bell suspended cleanly from a heavy oak-and-iron yoke beam (`0` gap) inside the open archway.
2. **Hero Central Golden Astrolabe Fountain (`V2`, `V5`):**
   - Upgrade the central plaza fountain into a sculpted octagonal limestone basin with sparkling animated turquoise water surface (`maro_v2_water.gdshader`), stepped water rim, ornate central pedestal, and tilted interlocking golden armillary/astrolabe rings + glowing solar core finial matching ref `10`.
3. **Hero Civic Landmarks (`15–22 m`, `V1`, `V2`, `V3`, `V5`):**
   - Detail the **Adventurer's Guild Hall** (steep cobalt-slate hipped roof, arched stone portico, dormer windows, guild crest & twin banners), **Crafting Forge & Kiln Hall** (exposed stone chimney stack, glowing forge hearth arch, covered awning bay), and **Harbor Hearth Inn** overlooking the crescent quay.
4. **Preserve M4 Shaders, Walkability & Budget (DO NOT REGRESS!):**
   - Keep all 4 M4 Forward+ `.gdshader` shaders (`maro_v2_stone_cobble`, `maro_v2_water`, `maro_v2_town_masonry`, `maro_v2_hills_foliage`), 18 warm lanterns, and 5 waterfall/fountain mist `GpuParticles3D` emitters compiling & running cleanly (`0` shader errors), non-circular asymmetric hillside layout intact, `5/5` walkable routes PASS (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), `3/3` `1.30 m` Player D grounded, and GLB strictly **`<= 2.95 MiB` (`3,093,299 B`)**.

## Architecture & Isolation Constraints

- **Exclusive Lane A paths (zero overlap with Lane B `E-013`):**
  - `game-client/assets/models/env/maro-bell-v2/maro_bell_v2_m5_masterplan.glb` (+ `.import`, strictly **`<= 2.95 MiB` / `3,093,299 B`**).
  - `game-client/assets/shaders/maro_v2_*.gdshader` (refine water/foam/stone relief slightly if helpful!).
  - `game-client/scenes/verify/maro_bell_v2_verify.tscn`
  - `game-client/src/World/MaroBellV2Verify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/maro_v2_m5_masterplan.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m5_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `env-index.json`, `manifest.json`, `content/studio/**`) during M5.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 rebuild rounds** (`<= 60` tool calls) — stop cleanly after Round 3.

## Acceptance criteria

- [ ] Open-Arch Bell Tower Sanctuary (`24–30 m`, `<= 32 m` cap) displays layered Romanesque buttresses, twin blue-slate turrets, cloister wings, and a zero-gap yoke-suspended bronze Great Bell clearly legible in V2, V4, and V5.
- [ ] Central plaza features a sculpted octagonal limestone basin with sparkling animated water and interlocking golden astrolabe/armillary rings + solar finial (`V2`).
- [ ] Civic Guild Hall, Craft Forge (with stone chimney & glowing hearth), and Harbor Inn (`15–22 m`) read as distinct civic landmarks across V1, V2, V3, and V5.
- [ ] Zero regressions: all 4 M4 `.gdshader` shaders compile (`0` errors), non-circular hillside layout intact, `5/5` Godot walkable routes PASS (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), `3/3` `1.30 m` Player D grounded, and GLB `<= 2.95 MiB` (`3,093,299 B`).
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0w/0e`), `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/maro_bell_v2_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`, `<= 25 ms` GPU, `<= 2500` draws), `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` exits 0, and `node scripts/check_asset_manifest.mjs` exits 0 (`0` failures).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M5"`, target **`>= 8.5/10`**, floor **`>= 8.0/10`**) is run against refs `05` + `10` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m5_annotated.jpg` whenever `< 8.5/10`, max 3 rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m5_qa_verdict.json` (`owner_approved: false`).
