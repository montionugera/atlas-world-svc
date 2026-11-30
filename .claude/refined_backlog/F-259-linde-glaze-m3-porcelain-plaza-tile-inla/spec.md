---
title: "Linde Glaze M3: Porcelain plaza tile inlays, tiered fountain, planters & kiln quarter chimneys"
id: F-259
epic: E-013
status: refined
from_idea: I-344
---

# Linde Glaze M3: Porcelain plaza tile inlays, tiered fountain, planters & kiln quarter chimneys

Build Milestone 3 (M3) of **Linde Glaze** (`town-porcelain-loom-sanctuary`, `E-013`) on top of the shipped M2 masterplan (`F-257`, `8.2/10 CONDITIONAL_PASS`), elevating architectural craftsmanship, plaza/garden detail, and Kiln Quarter authenticity faithful to concept refs `04-linde-glaze-porcelain-garden-city.png` and `06-linde-glaze-the-glazed-garden-town.png`.

## M3 Architectural & Craft Scope

1. **Delft Porcelain Plaza Tile Inlays & Curbed Walkways (V1, V2, V6):**
   - Refine the Lower Fountain Plaza into crisp layered radial cobalt-and-white Delft glazed floral/geometric tile medallions, inlaid stone bands along curved avenues, and crisp chamfered porcelain/stone curbing with zero terrain poke-through (`-0.40 m` terrain depression under all paved footprints, `|ΔY| <= 0.01 m` at every seam).
2. **Hero Tiered Porcelain Fountain & Sculpted Delft Planter Islands (V1, V2):**
   - Upgrade the central plaza fountain (`~6.5–7.2 m` basin) into an unmistakable multi-tiered sculpted porcelain-and-gold fountain with stepped octagonal/scalloped rim, carved mid-tier bowl, slender water spire finial, and stylized shimmering water rings, framed by lush curved Delft-tiled planter islands (cobalt floral mosaic sides, dense multi-hue hydrangeas/lavender/pink blossoms, warm carved lantern posts).
3. **Kiln Quarter Masonry, Beehive Ovens, Drying Racks & Brick Chimneys (V3, V5):**
   - Elevate the Ceramic Kiln Quarter into a rich artisan district: tapered ribbed brick chimneys with iron bands & kiln vents, recessed glowing arched beehive kiln mouths, covered timber-and-cobalt pottery drying porches lined with glazed blue-and-white ceramic amphorae/vases, and stacked brick/stone workshop terraces cleanly joined into the hillside.
4. **Terrace Balustrades, Perimeter Colonnade Craft & Close-Up Seam Continuity (M2 P2 Carry-Forwards):**
   - Refine Type-A colonnade capitals, arched voussoir trims, wisteria trellis brackets, and low Delft-tiled terrace balustrades (`>= 0.95 m` solid colliders along elevated terraces, strictly **ZERO outer fortress curtain wall and ZERO moat**).
   - Verify crisp seam cleanliness and walkability across avenue-to-portal joins and player-scale stair-to-landing joins (resolving both M2 `P2` close-inspection notes) with automated Godot walkable route verification (`terrainPoke=False`, `blocked=False`, `maxStep <= 0.30 m`).

## Architecture & Isolation Constraints

- **Exclusive Lane B paths (zero overlap with Lane A `E-012`):**
  - `game-client/assets/models/env/linde-glaze/linde_glaze_m3_details.glb` (or `linde_glaze_m3_masterplan.glb`, strictly **`<= 2.95 MiB` / `3,093,299 B`** with committed `.import` sidecar).
  - `game-client/scenes/verify/linde_glaze_verify.tscn`
  - `game-client/src/World/LindeGlazeVerify.cs`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/linde_m3_*.py`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m3_qa_verdict.json`
- **NEVER edit shared files** (`VerticalSliceRoot.cs`, `scripts/precheck.sh`, `env-index.json`, `manifest.json`, `content/studio/**`) during M3.
- **Scale & Landform Laws:** `1.300 m` Player D grounded in V1–V4; Conservatory Crown `<= 30.0 m`; stair flights `<= 3.5 m` rise; `0` fortress wall/moat nodes; snow-free `GEO-08` hills; `recalc_face_normals` closed solid walls/balustrades; ALWAYS invoke Godot via `/Users/pasitnusso/.local/bin/godot-bg`.
- **Model Discipline:** Build and iterate strictly on **Gemini 4 Neon** (`Model: "pro"`).

## Acceptance criteria

- [ ] Lower Fountain Plaza displays crisp radial cobalt-and-white Delft glazed tile medallions, sculpted multi-tiered porcelain-and-gold fountain (`~6.5–7.2 m` basin), curved Delft-tiled floral planter islands, and warm lantern posts matching concept refs `04` and `06`.
- [ ] Ceramic Kiln Quarter (`V3`) features unmistakable enclosed brick-and-porcelain firing halls, recessed glowing arched beehive kiln mouths, covered pottery drying porches with glazed ceramic jars/vases, and multi-height tapered brick chimneys cleanly grounded on stepped terraces.
- [ ] Seamless ground joins (`-0.40 m` terrain depression under paved surfaces, `|ΔY| <= 0.01 m` at all road/plaza/portal/stair seams, solid `>= 0.95 m` terrace balustrades, `recalc_face_normals` closed solids) pass automated Godot walkable route verification (`blocked=False`, `terrainPoke=False`, `maxStep <= 0.30 m`) across plaza, colonnades, portals, and Conservatory ascent.
- [ ] Zero outer fortress curtain wall and zero moat (`0` wall/moat nodes), Conservatory Crown `<= 30.0 m`, grounded `1.300 m` Player D visible in V1–V4, and every GLB under `game-client/assets/models/env/linde-glaze/` is `<= 2.95 MiB` (`3,093,299 B`) passing `python3 scripts/audit_godot_imports.py --strict-3d` (exit 0) and `node scripts/check_asset_manifest.mjs` (0 failures).
- [ ] `dotnet build game-client/GameClient.csproj` passes (`0` warn/`0` err) and `/Users/pasitnusso/.local/bin/godot-bg` `res://scenes/verify/linde_glaze_verify.tscn` prints `VERDICT PASS` (`6/6` sightlines `0%`, `<= 25 ms` GPU, `<= 2500` draws) rendering `V1`–`V6` + 2x3 contact sheet (`sheet_m3.jpg`).
- [ ] Independent GPT `vision_qa` (`rubric="env"`, `milestone="M3"`, target **`>= 8.5 / 10`**, floor **`>= 8.0 / 10`**) passes against refs `04` + `06` (with `rubric="raw"` deep-probe & red-circle annotated sheet `sheet_m3_annotated.jpg` whenever `< 8.5 / 10`), recorded in `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m3_qa_verdict.json` (`owner_approved: false`).
