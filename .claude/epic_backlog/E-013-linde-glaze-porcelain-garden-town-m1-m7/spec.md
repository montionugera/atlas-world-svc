---
title: "Linde Glaze: Porcelain Garden Town M1-M7 (1.30m Chibi Scale)"
id: E-013
status: epic
---

# Linde Glaze: Porcelain Garden Town M1-M7 (1.30m Chibi Scale)

Build **Linde Glaze** (canon node `town-porcelain-loom-sanctuary`, canon `map_id`: `porcelain-loom-sanctuary`, district `district-porcelain-cradle`, `continent-01-hearthbloom-basin` — home town of the Linde Folk star-weavers and porcelain artisans) from M1 through M7 in Godot 4.7 Forward+, faithful to canonical concept art (`04-linde-glaze-porcelain-garden-city.png` and `06-linde-glaze-the-glazed-garden-town.png`) with all Maro Bell v1 post-mortem laws baked in from Day 1.

## Canonical World & Visual Identity

- **Canon Binding:**
  - Canon `node_id`: `town-porcelain-loom-sanctuary` (`content/studio/nodes/continent-01-hearthbloom-basin/district-porcelain-cradle/town-porcelain-loom-sanctuary.json`)
  - Canon `map_id`: `porcelain-loom-sanctuary` | 3D asset & verifier folder slug: `linde-glaze` (`game-client/assets/models/env/linde-glaze/`, `LindeGlazeVerify*.cs`).
  - Tile footprint: `400 m x 400 m` valley tile (`260 m x 260 m` active town core); portal approaches align to North (`fog_of_lore` Lotus Kiln Rim steam terrace), East (`resin-arch-tunnel`), West (`celadon-causeway`), and central Dungeon (`medallion-heart-vault`).
  - **Known Legacy Data Note (do not read raw coords):** `town-porcelain-loom-sanctuary.json:115-127` carries un-rescaled 10x `resident_npcs[].position_meters` (`1975/2065`); M1–M6 ignore those raw JSON coords (file separate canon-JSON fix outside M1–M6 so INV-07/studio tests stay untouched).
- **Spatial Silhouette (from refs `04` + `06`):**
  - **Open hillside garden amphitheater — NO outer fortress curtain wall.**
  - **Lower Plaza (foreground):** Stone cobble + radial Delft blue-and-white glazed floral tile paving, central tiered porcelain **Fountain**, wisteria-draped **Garden Gazebo/Pavilion** (left-mid), **Porcelain Pottery Market Stalls** (foreground left), and glowing **Brick Kiln Workshop** (foreground right), framed by low Delft-tiled flower planters (blue hydrangea, pink blossoms, warm lanterns).
  - **Mid-Tier Terraces:** Sweeping curved **porcelain colonnade arcades** draped in wisteria and ivy, stepped **lavender/pink blossom garden beds** with cypress accents, **Ceramic Kiln Quarter** (rounded brick/terracotta kiln domes & chimneys on the left-mid slope), **Blue-and-Gold Domed Civic Guild Hall** (right-mid), and a hilltop **Windmill** on the distant left ridge.
  - **Upper Crown:** Grand **Crystal/Glass Conservatory Dome** (`24–30 m`) with gold mullions and a giant blue-and-white floral medallion, flanked by twin blue-domed turrets against sunlit emerald-blue distant mountain ridges (snow-free perpetual-spring Hearthbloom climate per `GEO-08`) and pink cherry blossom canopy.

## Outcome

A complete, playable **Linde Glaze** town in Godot 4.7 Forward+ (`game-client/assets/models/env/linde-glaze/` + standalone scene `game-client/scenes/verify/linde_glaze_verify.tscn` + `game-client/src/World/LindeGlazeVerify*.cs`) that:
- Faithfully matches concept refs `04` and `06` in open terraced garden composition, porcelain/gold/cobalt material craft, wisteria gazebo, colonnade arcades, kiln quarter, and `24–30 m` Crystal Conservatory Dome.
- Enforces the **Prototype D Chibi Scale Law** printed directly on ref `06` from M1 Day 1 (`1.30 m` Player D proxy in every M1–M7 hero shot).
- Achieves **GPT `vision_qa >= 7.5/10` at M1** (hard gate + recorded owner sign-off before M2) and **`>= 8.0/10` at M7** (recorded in `m7_qa_verdict.json`), plus Godot `VERDICT PASS`, `--strict-3d` PASS, `check_asset_manifest.mjs` PASS, and Gate 1 green.

## Non-Negotiable Architecture, Scale & Isolation Laws

1. **Prototype D 3D Scale vs Studio INV-07 Reconciliation (locked Day 1 in M1):**
   - **Studio JSON (`content/studio/nodes/.../town-porcelain-loom-sanctuary.json`) & `validate_studio_hierarchy.py` (`INV-07`) remain UNTOUCHED** (`[0.9, 1.2]` macro band / `13.0 m` corridor contract) so Gate 1 INV-07 never breaks during M1–M6.
   - **3D Hero & Architecture Proportions (Prototype D sheet printed on ref `06`):**
     - Playable chibi race band: `1.00–1.58 m`; reference **Player D = `1.30 m` (4.7 heads)** (`maro_folk_girl.glb` or Linde proxy normalized to `1.30 m` height at runtime, NOT raw `0.94 m` mesh height).
     - Doorways: `2.4–3.2 m` tall (`0.58 m` weaving/pottery counters, `0.14 m` stair risers per canon JSON; note ref `06` decorative arches up to `3.5 m`, while canon JSON specifies `2.1 m` minimum clearance).
     - House (1 story): `6–7 m` ridge; House (2 stories): `11–14 m` ridge.
     - Civic Building (Guild Hall / Kiln Complex): `15–22 m`.
     - Hero Landmark (Crystal Glass Conservatory Dome / Pavilion Crown): **`24–30 m`** (hard cap `<= 32 m`).
     - **Street Corridor Reconciliation:** `7–10 m` walkable glazed-stone avenue + `2.0 m` flanking Delft planters/arcades on each side = `11–14 m` facade-to-facade corridor (satisfies both Prototype D intimacy and `INV-07` `13.0 m` corridor width). Garden paths: `4–5 m`; Lower Fountain Plaza: `22–28 m` diameter; terrace step rises: `<= 3–4 m` between landscaped colonnade landings.
2. **Open Garden Amphitheater with Type-A Porcelain Colonnade Perimeter (Owner Locked 2026-11-23 — NO Fortress Wall / NO Moat / GEO-08 Snow-Free):**
   - Soft terraced hillside curves stepping naturally up from the foreground fountain plaza to the upper conservatory ridge, with **unmistakable Type-A architectural perimeter clarity** (matching ref `06`): continuous sweeping **curved porcelain colonnade arcades** + **low Delft-tiled stone terrace balustrades** + **cypress & flowering garden hedges** wrapping the entire playable town boundary (replacing flat bare retaining slabs!), plus **3 distinct Arched Porcelain Portal Gateways** marking the canonical exits (`West -> celadon-causeway`, `East -> resin-arch-tunnel`, `North -> fog_of_lore Lotus Kiln Rim`).
   - Distant ridges are lush sunlit emerald-blue Hearthbloom hills (`1–2 km` distant, perpetual-spring climate per `GEO-08` — zero snow/frost, zero steep V-valley pinch).
3. **Zero-Overlap Parallel Lane Contract (Lane B vs Lane A `E-012`):**
   - Lane B owns EXCLUSIVELY during M1–M6:
     - `game-client/scenes/verify/linde_glaze_verify.tscn` (invoked directly via `godot-bg --path "$PWD/game-client" res://scenes/verify/linde_glaze_verify.tscn` — **ZERO edits to `VerticalSliceRoot.cs` or `scripts/precheck.sh` during M1–M6!**)
     - `game-client/src/World/LindeGlazeVerify*.cs`
     - `game-client/assets/models/env/linde-glaze/**`
     - `game-client/assets/shaders/linde_*.gdshader`
     - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/**` and `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/linde_*.py`
   - Shared files (`VerticalSliceRoot.cs`, `atelier/atlas-world-panels/env-index.json`, `atelier/atlas-world-panels/tests/env-index.test.mjs`, `scripts/tests/env-cam-parity.test.mjs`, `game-client/assets/manifest.json`) are NOT edited concurrently by Lane A and Lane B; M7 registration runs serially after visual lock.
   - Pull-only shared props MUST resolve via `AssetRegistry.Resolve(typeId)` against `game-client/assets/manifest.json` `entries` keys (using layout JSON `manifest_key`), never committed as plain copies under `models/env/`.
4. **Canonical 5-Shot Camera Contract & Machine-Checkable QA Verdict:**
   - Every milestone M1–M7 renders 5 fixed cameras (`V1_LowerPlazaFountain` matching ref `04`, `V2_ColonnadeGardenWalk` matching ref `06` mid-center arcade, `V3_KilnWorkshopQuarter` matching ref `06` kiln/left slope, `V4_GuildHallAndConservatory` matching ref `06` mid-right + upper dome, `V5_AmphitheaterOverview` matching ref `06` top panorama), with a `1.30 m` Player D proxy visible in V1, V2, and V4.
   - Each milestone writes `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m{N}_qa_verdict.json` (`{ milestone, gpt_score, p1_count, owner_approved, approved_at, renders }`). M1 requires `gpt_score >= 7.5` AND `owner_approved: true` before M2 starts.
5. **Model Discipline:**
   - All 3D modeling, Blender, shader, lighting, and visual-look work runs strictly on **Gemini 4 Neon** (`Model: "pro"` / `gemini-4-neon-high`) — never Hydrogen and never `/teamwork`.

## Concept Art References

- `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/04-linde-glaze-porcelain-garden-city.png`
- `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/06-linde-glaze-the-glazed-garden-town.png`

## Slices

Order matters: M1 is a hard visual gate before M2–M6; M7 completes full flora/NPC life and Atelier plate registration.

1. Linde Glaze M1: Terraced garden amphitheater terrain, porcelain plaza & 1.30m chibi massing
2. Linde Glaze M2: Curved garden walks, stepped porcelain terraces & sweeping colonnade arcades
3. Linde Glaze M3: Porcelain plaza tile inlays, tiered fountain, planters & kiln quarter chimneys
4. Linde Glaze M4: Glazed porcelain/Delft tile/water/foliage shaders & sunlit perpetual-spring atmosphere
5. Linde Glaze M5: 24-30m Crystal Glass Conservatory Dome, wisteria gazebo & blue-gold guild hall
6. Linde Glaze M6: Porcelain-roofed cottages, pottery stalls, brick kiln ovens & garden pavilions
7. Linde Glaze M7: Full town assembly, sakura/lavender/wisteria flora, NPC life & Atelier plates

## Depends on

- Runs in parallel with **Lane A (`E-012` Maro Bell v2)** under the 2-lane cap (strictly zero overlapping files during M1–M6).
- Canon world node metadata: `content/studio/nodes/continent-01-hearthbloom-basin/district-porcelain-cradle/town-porcelain-loom-sanctuary.json` (read-only during M1–M6).

## Out of scope

- Fixing the legacy 10x `resident_npcs[].position_meters` bug in `town-porcelain-loom-sanctuary.json` or modifying `scripts/validate_studio_hierarchy.py` (`INV-07`) inside M1–M6.
- Interior dungeon scene (`dungeon-medallion-heart-vault`) or hunting area exteriors (`celadon-causeway`, `resin-arch-tunnel`).
- Server-side multiplayer wiring (`E-009`) or Town #3 (Ondo Kiln-Forge) prior to M1 template validation.
