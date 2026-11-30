---
title: "Maro Bell v2 M3: Irregular cliff-edge ramparts, gates, river quay railings & upper aqueduct"
id: F-261
epic: E-012
status: refined
from_idea: I-337
---

# Maro Bell v2 M3: Irregular cliff-edge ramparts, gates, river quay railings & upper aqueduct

Build Milestone 3 (M3) of **Maro Bell v2** (`town-lantern-hollow`, `E-012`) on top of the shipped R58 M2 masterplan (`F-256`), authoring crisp stone masonry details — **irregular cliff-edge low ramparts & retaining bastions (STRICTLY non-circular!), sculpted twin-tower gateways, timber/stone river quay railings & lamp bollards, and the multi-arch upper hillside stone aqueduct feeding the waterfalls** — faithful to concept refs `05-maro-bell-riverside-market.png` and `10-maro-bell-town-concept-showcase.png`.

## M3 Architectural & Craft Scope

1. **Irregular Non-Circular Cliff-Edge Ramparts & Stone Retaining Terraces (V3, V5, V6):**
   - Preserve R58's organic, asymmetric hillside silhouette (NEVER re-introduce a 360° circular ring wall!).
   - Sculpt warm weathered-stone cliff-edge low parapet walls, corner watch bastions, crenellated stone merlons, and recessed retaining-wall blind arches hugging the natural rocky cliff drops and waterfall ledges.
2. **Sculpted Town Gateways & Bridgehead Archways (V1, V3, V5, V6):**
   - Detail the South Bridgehead Gatehouse, West/East/North country-road gates, and Sanctuary forecourt pylons with pitched blue-slate tower roofs, recessed arched vault openings (`>= 4.5 m` clear height x `>= 6.0 m` clear width), stone voussoir trims, guild banners, and warm iron lanterns.
3. **River Quay Safety Railings, Mooring Bollards, Timber Pier Craft & Bridge Parapets (V1, V3):**
   - Detail the crescent riverside market quay with crisp stone coping, warm timber X-braced safety railings & carved mooring bollards along drop-offs (openings at boat-landing stairs), solid `>= 1.1 m` multi-arch stone bridge parapets with lantern piers, and masonry quay water-arches.
4. **Upper Cliff Stone Aqueduct & Waterfall Headworks (V3, V5, V6):**
   - Build an unmistakable multi-arch stone Romanesque aqueduct sweeping down from the NE rolling foothills into the upper cliff terrace and feeding the eastern/western waterfall spillways (`ref 10`), cleanly grounded with tapered masonry piers and stone water channel trough.
5. **Preserve Walkability, Seamless Ground Joins & Texture Discipline:**
   - Keep `-0.44 m` terrain sink + `2.2 m` collar under all paved surfaces, `|ΔY| <= 0.01 m` at seams, `bmesh.ops.recalc_face_normals` closed solids, and ALL `5/5` Godot walkable routes passing (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`).

## Architecture & Isolation Constraints

- **Exclusive Lane A paths (zero overlap with Lane B `E-013`):**
  - `game-client/assets/models/env/maro-bell-v2/maro_bell_v2_m3_masterplan.glb` (+ `.import` + any extracted compressed `mode=2` textures; GLB strictly **`<= 2.95 MiB` / `3,093,299 B`**).
  - `game-client/scenes/verify/maro_bell_v2_verify.tscn`
  - `game-client/src/World/MaroBellV2Verify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/maro_v2_m3_*.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m3_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `env-index.json`, `manifest.json`, `content/studio/**`) during M3.
- **ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`** (zero macOS focus steal!).
- **Hard Iteration Cap:** Maximum **3 full rebuild rounds** (`<= 60` tool calls) — stop cleanly after Round 3 if `< 8.5/10` and hand back the best verified result with red-circle annotated sheet.

## Acceptance criteria

- [ ] Irregular non-circular cliff-edge low stone ramparts, retaining blind arches, and sculpted twin-tower town gateways (`>= 4.5 m` clear arch height) integrate seamlessly into R58's asymmetric hillside layout (zero circular ring wall).
- [ ] Crescent river quay features crisp stone coping, timber X-braced safety railings/mooring bollards with boat-landing stair gaps, and solid `>= 1.1 m` multi-arch stone bridge parapets with lantern piers matching refs `05` and `10`.
- [ ] Multi-arch stone upper hillside aqueduct cleanly spans from the NE foothills into the upper cliff waterfall headworks without floating piers or terrain gaps.
- [ ] All `5/5` Godot walkable routes pass (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`), `3/3` bespoke `1.30 m` Player D proxies are grounded in V1/V2/V4, and Bell Sanctuary height remains `24–30 m` (`<= 32 m` cap).
- [ ] Every GLB under `game-client/assets/models/env/maro-bell-v2/` is `<= 2.95 MiB` (`3,093,299 B`), passes `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` (exit 0) and `node scripts/check_asset_manifest.mjs` (0 failures), `dotnet build` (`0w/0e`), and `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/maro_bell_v2_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`, `<= 25 ms` GPU, `<= 2500` draws).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M3"`, target **`>= 8.5/10`**, floor **`>= 8.0/10`**) is run against refs `05` + `10` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m3_annotated.jpg` whenever `< 8.5/10`, max 3 rebuild rounds), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m3_qa_verdict.json` (`owner_approved: false`).
