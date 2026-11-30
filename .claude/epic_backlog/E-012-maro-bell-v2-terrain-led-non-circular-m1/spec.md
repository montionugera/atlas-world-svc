---
title: "Maro Bell v2: Terrain-Led Non-Circular M1-M7 Rebuild (1.30m Chibi Scale)"
id: E-012
status: epic
---

# Maro Bell v2: Terrain-Led Non-Circular M1-M7 Rebuild (1.30m Chibi Scale)

Rebuild **Maro Bell** (canon node `town-lantern-hollow`, district `district-teacup-meadows`, `continent-01-hearthbloom-basin`) from M1 through M7 on a clean **v2** asset/scene track so the playable 3D town faithfully matches canonical concept art (`05-maro-bell-riverside-market.png` and `10-maro-bell-town-concept-showcase.png`) and breaks through the v1 (`F-248`) `6.5–6.8/10` GPT `vision_qa` structural ceiling.

## Evidence of the Gap (Maro Bell v1 Post-Mortem)

Shipped Maro Bell v1 (`F-248`, `release/1.35`) passed all technical/performance gates (`VERDICT PASS`, `17.20 ms` GPU, `726` draw calls, `0` missing assets), but plateaued at **`6.5–6.8/10`** across 17 polish rounds due to three locked M1–M5 root causes:
1. **Late scale decision:** M1–M5 authored monumental geometry (`15–20 m` bare asphalt-like roads, `44 m` central plaza, `38 m` straight sanctuary stair, `55 m` Bell Sanctuary) before M6 established the playable chibi race band (`1.00–1.58 m`, hero `1.30 m` per `MaroBellVerify.M6.cs:883-887`) and `0.7x` house kit (`2.24 m` doorway).
2. **Diagrammatic ring-donut footprint:** M1–M3 locked a symmetric 360° circular curtain wall, circular moat island, and radial pizza-slice road layout, whereas concept refs `05`/`10` depict an asymmetric cliff-and-river terraced hillside town with plunging waterfalls, open riverside market quay, organic winding streets, and rolling outskirts.
3. **Isolated early QA:** M1–M4 scored `8.1–8.5` as isolated greybox checks without side-by-side concept art comparison or a `1.30 m` Player D scale proxy in frame.

## Outcome

A complete, playable **Maro Bell v2** 9-zone starter town in Godot 4.7 Forward+ (`game-client/assets/models/env/maro-bell-v2/` + standalone scene `game-client/scenes/verify/maro_bell_v2_verify.tscn` + `game-client/src/World/MaroBellV2Verify*.cs`, isolated from v1 until M7 cutover) that:
- Matches concept refs `05` and `10` in silhouette, terrain-led hillside massing, riverside market quay, multi-arch bridge, twin waterfalls, upper cliff aqueduct, and `24–30 m` open-arch Bell Tower Sanctuary.
- Enforces the **Prototype D Chibi Scale Law** from M1 Day 1 (`1.30 m` Player D proxy visible in every M1–M7 hero shot).
- Achieves **GPT `vision_qa >= 7.5/10` at M1** (hard gate + recorded owner sign-off before M2) and **`>= 8.0/10` at M7** (recorded in `m7_qa_verdict.json`), plus Godot `VERDICT PASS`, `--strict-3d` PASS, `check_asset_manifest.mjs` PASS, and Gate 1 green.

## Non-Negotiable Architecture, Scale & Isolation Laws

1. **Prototype D 3D Scale vs Studio INV-07 Reconciliation (locked Day 1 in M1):**
   - **Studio JSON (`content/studio/nodes/.../town-lantern-hollow.json`) & `validate_studio_hierarchy.py` (`INV-07`) remain UNTOUCHED** (`[0.9, 1.2]` macro band / `14.0 m` corridor contract) so Gate 1 INV-07 never breaks during M1–M6.
   - **3D Godot Playable Footprint:** `260 m x 260 m` active town core inside the `400 m x 400 m` canon valley tile (North/South/East/West portal approaches align to `16 m / 384 m` tile edges without forcing a circular moat).
   - **3D Hero & Architecture Proportions (Prototype D sheet on ref `10`):**
     - Playable chibi race band: `1.00–1.58 m`; reference **Player D = `1.30 m`** (`maro_folk_girl.glb` normalized to `1.30 m` height at runtime per `MaroBellVerify.M6.cs:885`, NOT raw `0.94 m` mesh height).
     - Doorways: `2.4–3.2 m` tall (`0.7x` M6 kit compatible).
     - House (1 story): `6–7 m` ridge; House (2 stories): `11–14 m` ridge.
     - Civic Building (Adventurer's Guild / Crafting Forge / Inn): `15–22 m`.
     - Hero Landmark (Bell Tower Sanctuary): **`24–30 m`** (hard cap `<= 32 m`).
     - **Street Corridor Reconciliation:** `7–10 m` walkable cobblestone carriageway + `2.0 m` flanking sidewalks/planters/awnings on each side = `11–14 m` facade-to-facade street corridor (satisfies both intimate `7–10 m` Prototype D street feel and `INV-07` `12–14 m` corridor clearance). Side alleys: `4–5 m`; Central Plaza: `22–28 m` diameter; stair flights: `<= 3–4 m` rise per flight broken by landscaped landings.
2. **Open Sunlit Terraced Cliff-Plateau (NO 360° Circular Ring Wall & NO Enclosing V-Valley Bowl — owner + GPT raw consult 2026-11-23):**
   - Broad turquoise foreground river (`Y = 0 m`) & cobblestone market quay (`Y = 2–5 m`, ref `05`) stepping up an **open sunlit terraced cliff plateau** (`250–350 m` wide; central plaza `Y = 15–25 m`, Bell Tower precinct `Y = 25–35 m`) with exposed mossy stone cliff edges, twin/triple plunging waterfalls (`10`), and irregular low stone cliff-edge perimeter walls & gates following the natural rock edge.
   - **Open Outskirts & Distant Horizon:** Extend wide open sunlit fields and gentle rolling meadows **`200–400 m` beyond the town walls** on all inland sides (NO steep close left/right mountain flanks pinching the town into a V-valley!); place prominent perpetual-spring (`GEO-08` snow-free) emerald-blue distant mountain silhouettes **`1–2 km` away** behind the countryside to preserve broad sky.
3. **Zero-Overlap Parallel Lane Contract (Lane A vs Lane B `E-013`):**
   - Lane A owns EXCLUSIVELY during M1–M6:
     - `game-client/scenes/verify/maro_bell_v2_verify.tscn` (invoked directly via `godot-bg --path "$PWD/game-client" res://scenes/verify/maro_bell_v2_verify.tscn` — **ZERO edits to `VerticalSliceRoot.cs` or `scripts/precheck.sh` during M1–M6!**)
     - `game-client/src/World/MaroBellV2Verify*.cs`
     - `game-client/assets/models/env/maro-bell-v2/**`
     - `game-client/assets/shaders/maro_v2_*.gdshader`
     - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/**` and `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/maro_v2_*.py`
   - Shared files (`VerticalSliceRoot.cs`, `atelier/atlas-world-panels/env-index.json`, `atelier/atlas-world-panels/tests/env-index.test.mjs`, `scripts/tests/env-cam-parity.test.mjs`, `game-client/assets/manifest.json`) are NOT edited concurrently by Lane A and Lane B; M7 registration runs serially after visual lock.
   - Pull-only shared props MUST resolve via `AssetRegistry.Resolve(typeId)` against `game-client/assets/manifest.json` `entries` keys (using the layout JSON `manifest_key` convention from `MaroBellVerify.M7.cs:1885`), never committed as plain copies under `models/env/`.
4. **Canonical 5-Shot Camera Contract & Machine-Checkable QA Verdict:**
   - Every milestone M1–M7 renders 5 fixed cameras (`V1_QuayMarket` matching ref `05`, `V2_PlazaFountain` player-eye street/plaza, `V3_BridgeWaterfalls` 3/4 river+cliff+bridge, `V4_BellSanctuaryApproach` terraced stair+sanctuary, `V5_TownOverview` 3/4 establishing vista matching ref `10`), with a `1.30 m` Player D proxy visible in V1, V2, and V4.
   - Each milestone writes `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m{N}_qa_verdict.json` (`{ milestone, gpt_score, p1_count, owner_approved, approved_at, renders }`). M1 requires `gpt_score >= 7.5` AND `owner_approved: true` before M2 starts.
5. **Model Discipline:**
   - All 3D modeling, Blender, shader, lighting, and visual-look work runs strictly on **Gemini 4 Neon** (`Model: "pro"` / `gemini-4-neon-high`) — never Hydrogen and never `/teamwork`.

## Concept Art References

- `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/05-maro-bell-riverside-market.png`
- `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/10-maro-bell-town-concept-showcase.png`

## Slices

Order matters: M1 is a hard visual gate before M2–M6; M7 handles final assembly, Atelier plate registration, and safe v1/v2 cutover.

1. Maro Bell v2 M1: Terrain-led hillside masterplan, river/waterfalls & 1.30m chibi massing
2. Maro Bell v2 M2: Curving 7-10m street network, broken terraced stairs & multi-arch quay bridge
3. Maro Bell v2 M3: Irregular cliff-edge ramparts, gates, river quay railings & upper aqueduct
4. Maro Bell v2 M4: Triplanar cliff/cobble/water shaders, golden-hour lighting & waterfall VFX
5. Maro Bell v2 M5: 24-30m Bell Tower Sanctuary, plaza astrolabe fountain & civic guild/craft halls
6. Maro Bell v2 M6: 1.30m-true 1-story/2-story townhouse rows, riverside market stalls & kiln workshops
7. Maro Bell v2 M7: Full 9-zone assembly, outskirts meadows, NPC/boat life, Atelier plates & v2 cutover

## M7 Cutover & Legacy Compatibility Boundary

- Shipped v1 (`game-client/assets/models/env/maro-bell/`, `MaroBellVerify*.cs`, `m6-kit-gates.test.mjs`, `env-cam-parity.test.mjs`) and the Rust gameplay grid (`content/maps/maro-bell.json`, `PocMaro10mVerify.cs`, and the 6 `scripts/tests/*maro*.test.mjs` tests) stay **untouched and green** throughout M1–M6.
- M7 registers Maro Bell v2 plates alongside v1 in Atelier (`m7-v2-env-plates/`), adds dedicated `MaroBellV2Verify` camera parity tests, and only switches runtime default town binding if explicitly approved in M7 without breaking `PocMaro10mVerify.cs` or `content/maps/maro-bell.json`.

## Depends on

- Shipped `F-248` (Maro Bell v1 baseline banked on `release/1.35`, providing reusable `0.7x` M6 house kit and `AssetRegistry` prop pipeline).
- Runs in parallel with **Lane B (`E-013` Linde Glaze)** under the 2-lane cap (strictly zero overlapping files during M1–M6).

## Out of scope

- Mutating `content/studio/nodes/.../town-lantern-hollow.json` or `scripts/validate_studio_hierarchy.py` (`INV-07`).
- Deleting shipped v1 `game-client/assets/models/env/maro-bell/` or rewriting `content/maps/maro-bell.json` (`80x160 m` server grid) prior to M7.
- Starting Town #3 (Ondo Kiln-Forge) before M1 template validation on `E-012` + `E-013`.
