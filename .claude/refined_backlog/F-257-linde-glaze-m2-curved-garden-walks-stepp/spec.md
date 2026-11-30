---
title: "Linde Glaze M2: Curved garden walks, stepped porcelain terraces & sweeping colonnade arcades"
id: F-257
epic: E-013
status: refined
from_idea: I-343
---

# Linde Glaze M2: Curved garden walks, stepped porcelain terraces & sweeping colonnade arcades

Build Milestone 2 (M2) of **Linde Glaze** (`town-porcelain-loom-sanctuary`, `E-013`) on top of the shipped M1 garden amphitheater masterplan (`F-252`), upgrading circulation, terrace architecture, Type-A sweeping porcelain colonnade arcades, and portal causeway legibility faithful to concept refs `04-linde-glaze-porcelain-garden-city.png` and `06-linde-glaze-the-glazed-garden-town.png`.

## M1 Carry-Forward Defects Addressed in M2

From `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m1_qa_verdict.json`:
1. **P1 (V1, V4–V6 Cross-Tier Circulation Continuity):** Build unmistakable continuous glazed-stone curved garden walks (`7–10 m` primary avenues + `4–5 m` garden paths) and stepped porcelain terrace staircases (`<= 3.5 m` rise per flight with landscaped colonnade landings) linking Lower Fountain Plaza (`Y = 0 m`) → Mid Terrace (`Y = 6 m`) → Kiln/Guild Terrace (`Y = 13 m`) → Upper Conservatory Crown (`Y = 26.5 m`) so every route traces cleanly without gaps in V1, V4, V5, and V6.
2. **P1 (V5/V6 Type-A Colonnade Arcades & Inhabited Terrace Density):** Replace bare retaining edges and exposed green slope gaps with continuous sweeping curved porcelain colonnade arcades (distinct arched bays, piers, eaves, and wisteria trellis silhouettes), low Delft-tiled balustrades, terraced floral beds, and denser layered garden-town cottage/pavilion terraces — strictly **ZERO outer fortress curtain wall and ZERO moat**.
3. **P1 (V5/V6 West / East / North Portal Gateway Clarity):** Make all three canonical Arched Porcelain Portal Gateways (`West -> celadon-causeway`, `East -> resin-arch-tunnel`, `North -> fog_of_lore Lotus Kiln Rim`) unmistakable architectural landmarks with continuous paved causeways/trails visible in V5 and V6 without relying on text labels.
4. **P1 (V4–V6 Conservatory Crown Prominence):** Frame the Upper Crystal Conservatory Crown (`<= 30 m` hard cap, wide glazed dome + flanking blue-domed turrets) with a grand stepped ceremonial porcelain forecourt, twin curved colonnade arms, and terraced cascade landings so it dominates the amphitheater hierarchy as in refs `04` and `06`.

## Architecture & Isolation Constraints

- **Exclusive Lane B paths (zero overlap with Lane A `E-012`):**
  - `game-client/assets/models/env/linde-glaze/linde_glaze_m2_terraces.glb` (or updated M2 masterplan GLB referenced exclusively by `LindeGlazeVerify.cs` — keep every GLB `<= 3.0 MiB` with committed `.import` sidecars).
  - `game-client/scenes/verify/linde_glaze_verify.tscn`
  - `game-client/src/World/LindeGlazeVerify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/linde_m2_*.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m2_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `atelier/atlas-world-panels/env-index.json`, `game-client/assets/manifest.json`, `content/studio/**`) during M2.
- **Scale Law:** `1.30 m` Player D (`npc:maro_folk_girl` normalized to `1.30 m`) visible and grounded in V1, V2, V3, V4; `7–10 m` glazed-stone avenues + `2.0 m` flanking Delft planters/arcades (`11–14 m` facade-to-facade); `4–5 m` garden walks; stair flights `<= 3.5 m` rise per flight; Conservatory Dome `24–30 m` (hard cap `<= 30 m`); snow-free `GEO-08` distant hills (`0.9–1.7 km`); `0` fortress wall/moat nodes.
- **Model Discipline:** Build and iterate strictly on **Gemini 4 Neon** (`Model: "pro"`).

## Acceptance criteria

- [ ] Continuous curved glazed-stone avenues (`7–10 m` walkable, `11–14 m` facade-to-facade with Delft planters/arcades) and `4–5 m` garden paths connect Lower Fountain Plaza (`Y = 0 m`), Mid Terrace (`Y = 6 m`), Kiln & Guild Terraces (`Y = 13 m`), and Upper Conservatory Forecourt (`Y = 26.5 m`) with zero visual gaps or floating/buried slabs in V1–V6.
- [ ] All terrace elevation transitions use stepped porcelain staircases (`<= 3.5 m` rise per flight) with landscaped landings, low Delft-tiled balustrades, and lateral walk tie-ins traceable continuously from plaza to crown.
- [ ] Sweeping curved porcelain colonnade arcades (distinct arched bays, piers, roof eaves, wisteria pergola framing) and low terraced balustrades + flowering garden beds define the Type-A amphitheater perimeter and mid-tier terraces with `0` fortress curtain walls and `0` moat nodes.
- [ ] All 3 canonical Arched Porcelain Portal Gateways (`West -> celadon-causeway`, `East -> resin-arch-tunnel`, `North -> fog_of_lore Lotus Kiln Rim`) and their paved outward causeways/trails are unmistakably readable in V5 (`V5_AmphitheaterOverview.png`) and V6 (`V6_TopDownPlan.png`) without labels, and the Upper Conservatory Crown (`<= 30 m` cap) commands the amphitheater apex.
- [ ] Every exported GLB under `game-client/assets/models/env/linde-glaze/` is `<= 3.0 MiB` (`3,145,728 B`), has committed `.import` sidecars, and passes `python3 scripts/audit_godot_imports.py --strict-3d` (exit 0, 0 size warnings) and `node scripts/check_asset_manifest.mjs` (0 failures).
- [ ] `dotnet build game-client/GameClient.csproj` passes with 0 warnings/0 errors, and headless Godot `res://scenes/verify/linde_glaze_verify.tscn` exits `VERDICT PASS` (`6/6` sightlines clear `0%`, `<= 25 ms` GPU median, `<= 2500` draw calls, `0` fortress wall/moat nodes, grounded `1.30 m` Player D visible in V1–V4) rendering all 6 shots (`V1`–`V6`) + 2x3 contact sheet (`sheet_m2.jpg`).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M2"`, target **`>= 8.5/10`**) is run against refs `04` + `06`; if `< 8.5/10`, run `rubric="raw"` deep-probe itemizing `[CURRENT-MILESTONE-FIXABLE]` vs `[LATER-MILESTONE]` deductions, iterate until **`>= 8.5/10`** (or 3 structural push passes with `0` P0), render red-circle defect overlay (`sheet_m2_annotated.jpg`), and record full evidence in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m2_qa_verdict.json`.
