---
title: "Maro Bell v2 M2: Curving 7-10m street network, broken terraced stairs & multi-arch quay bridge"
id: F-256
epic: E-012
status: refined
from_idea: I-336
---

# Maro Bell v2 M2: Curving 7-10m street network, broken terraced stairs & multi-arch quay bridge

Build Milestone 2 (M2) of **Maro Bell v2** (`town-lantern-hollow`, `E-012`) on top of the shipped M1 terrain-led masterplan (`F-251`), turning the M1 greybox massing into an unmistakable, walkable **curving street network, broken terraced stair circulation, curved riverside quay, multi-arch bridge spine, and legible gateway approaches** faithful to concept refs `05-maro-bell-riverside-market.png` and `10-maro-bell-town-concept-showcase.png`.

## M1 Carry-Forward Defects Addressed in M2

From `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m1_qa_verdict.json`:
1. **P1 (V5/V6 Gateway & Perimeter Legibility):** Give the main South Bridgehead arrival and West/East/North country-road gateways distinct architectural openings, widened forecourts, and clear cobblestone arrival ribbons meeting the outskirts.
2. **P1 (V2/V4 Bell Sanctuary Civic Presence & Podium Depth):** Connect the Bell Sanctuary (`24–30 m`, hard cap `<= 32 m`) to a layered civic podium/hall massing behind the stepped sanctuary stairs so it reads as a commanding multi-tiered tower complex rather than a flat gatehouse.
3. **P2 (V3/V5 Multi-Arch Bridge & Curved Quay Relationship):** Replace the straight flat quay slab with a sculpted, curved multi-tier waterfront quay and widen/elevate the multi-arch stone bridge + approaches so bridge + quay organize the entire riverfront.
4. **P2 (V2/V4 Blank Retaining Faces & Uninterrupted Stair):** Break the central climb from Market Plaza (`Y ~ 15 m`) to Bell Sanctuary (`Y ~ 36 m`) into stepped `<= 3.5 m` rise flights with wide landscaped landings, stone parapets, planter ledges, and horizontal street tie-ins to adjacent terraces.
5. **P2 (V5/V6 District Circulation Legibility):** Differentiate waterfront quay, lower market plaza, mid artisan/guild terraces, and upper sanctuary precinct through distinct curving `7–10 m` street ribbons (`11–14 m` facade-to-facade with `2 m` flanking sidewalks/planters) and `4–5 m` side alleys.

## Architecture & Isolation Constraints

- **Exclusive Lane A paths (zero overlap with Lane B `E-013`):**
  - `game-client/assets/models/env/maro-bell-v2/maro_bell_v2_m2_streets.glb` (or updated M2 masterplan GLB referenced exclusively by `MaroBellV2Verify.cs` — keep `maro_bell_v2_m1_masterplan.glb` intact or cleanly superseded with matching `.import` sidecars and `<= 3.0 MiB` per GLB).
  - `game-client/scenes/verify/maro_bell_v2_verify.tscn`
  - `game-client/src/World/MaroBellV2Verify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/maro_v2_m2_*.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m2_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `atelier/atlas-world-panels/env-index.json`, `game-client/assets/manifest.json`, `content/studio/**`) during M2.
- **Scale Law:** `1.30 m` Player D (`npc:maro_folk_girl` normalized to `1.30 m`) visible and grounded in V1, V2, and V4; `7–10 m` cobblestone carriageway + `2.0 m` sidewalks/planters (`11–14 m` facade-to-facade); stair flights `<= 3.5 m` rise per flight; Bell Sanctuary `24–30 m` (cap `<= 32 m`); snow-free `GEO-08` distant hills (`1–1.85 km`).
- **Model Discipline:** Build and iterate strictly on **Gemini 4 Neon** (`Model: "pro"`).

## Acceptance criteria

- [ ] Curving `7–10 m` cobblestone main streets (`11–14 m` facade-to-facade with `2.0 m` flanking curbs/sidewalks) and `4–5 m` side alleys continuously connect South Bridgehead, Quay Market, Central Fountain Plaza, Mid Terraces, Bell Sanctuary Precinct, and West/East/North Gateways with zero floating or buried road slabs.
- [ ] All vertical town climbs (Quay → Market Plaza → Mid Terraces → Bell Sanctuary) are broken into `<= 3.5 m` rise stair flights separated by landscaped landings, low stone balustrades, and lateral street tie-ins (no single uninterrupted monumental cliff staircase or blank retaining slab).
- [ ] Sculpted multi-arch stone quay bridge (with clear arches, stone piers, parapets, and widened bridgehead approaches) links directly into a contoured riverside market quay terrace and open-piling timber landing matching concept refs `05` and `10`.
- [ ] Primary town gateways (South Bridgehead + West/East/North country-road approaches) and layered Bell Sanctuary civic podium (`24–30 m`, `<= 32 m` cap) are clearly legible in V2, V4, V5, and V6 (`V6_TopDownPlan.png`).
- [ ] Every exported GLB under `game-client/assets/models/env/maro-bell-v2/` is `<= 3.0 MiB` (`3,145,728 B`), has committed `.import` sidecars, and passes `python3 scripts/audit_godot_imports.py --strict-3d` (exit 0, 0 size warnings) and `node scripts/check_asset_manifest.mjs` (0 failures).
- [ ] `dotnet build game-client/GameClient.csproj` passes with 0 warnings/0 errors, and headless Godot `res://scenes/verify/maro_bell_v2_verify.tscn` exits `VERDICT PASS` (`6/6` sightlines clear `0%`, `<= 25 ms` GPU median, `<= 2500` draw calls, grounded `1.30 m` Player D visible in V1/V2/V4) rendering all 6 shots (`V1`–`V6`) + 2x3 contact sheet (`sheet_m2.jpg`).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M2"`, target **`>= 8.5/10`**) is run against refs `05` + `10`; if `< 8.5/10`, run `rubric="raw"` deep-probe itemizing `[CURRENT-MILESTONE-FIXABLE]` vs `[LATER-MILESTONE]` deductions, iterate until **`>= 8.5/10`** (or 3 structural push passes with `0` P0), render red-circle defect overlay (`sheet_m2_annotated.jpg`), and record full evidence in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m2_qa_verdict.json`.
