---
title: "Maro Bell v2 M1: Terrain-led hillside masterplan, river/waterfalls & 1.30m chibi massing"
id: F-251
epic: E-012
status: refined
from_idea: I-335
---

# Maro Bell v2 M1: Terrain-Led Hillside Masterplan, River/Waterfalls & 1.30m Chibi Massing

## Goal

Author the **M1 terrain-led masterplan, river basin, twin/triple mossy cliff waterfalls, irregular terraced hillside pads, and Prototype D (`1.30 m` Player D) massing greybox** for **Maro Bell v2** (`E-012`), verified in Godot 4.7 Forward+ via standalone scene `res://scenes/verify/maro_bell_v2_verify.tscn` and passing independent open-ended GPT `vision_qa >= 7.5/10` against concept refs `05` + `10` before M2 starts.

## Governing References

- Concept refs:
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/05-maro-bell-riverside-market.png`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/10-maro-bell-town-concept-showcase.png`
- Parent epic: `E-012` (`spec.md` & `verification.md`).

## Non-Negotiable Spatial & Scale Contract (Prototype D, 1 unit = 1 metre)

- **Footprint:** `260 m x 260 m` active town core nested seamlessly inside a `400 m x 400 m` valley basin surrounded by perpetual-spring (`GEO-08` snow-free) emerald-blue distant mountain ridges (`r = 300..900 m`).
- **NO 360° circular ring wall / NO moat donut:** Asymmetric hillside climbing south-to-north from the foreground turquoise river (`Y = 0.0 m`) up 4 organic stone-retained cliff terraces:
  - **Tier 0 (Waterfront Quay & River Basin, `Y = 0.0..2.5 m`, South `Z = +70..+125 m`):** Broad turquoise river flowing West-to-East, cobblestone Riverside Market Quay (`9 m` carriageway + `3 m` timber waterside apron), moored boat docks, and multi-arch stone bridge massing crossing the river.
  - **Tier 1 (Lower Market, Guild & Cliff Plunge, `Y = 6.5..9.5 m`, `Z = +15..+65 m`):** Winding `7–10 m` carriageways (`11–14 m` facade corridor) flanked by 1-story (`6–7 m` ridge) and 2-story (`11–14 m` ridge) house massing blocks, Adventurer's Guild civic pad (`16–20 m`), plus West and East mossy cliff waterfalls plunging into the river basin.
  - **Tier 2 (Central Plaza, Crafting & Inn Terraces, `Y = 13.0..17.5 m`, `Z = -40..+15 m`):** `24 m` Central Plaza with astrolabe fountain pedestal, Crafting Quarter forge terrace (`15–20 m`), Inn & Residence clusters, Garden & Park terrace, connected by broken stair flights (`<= 3.5 m` rise per flight with landscaped landings).
  - **Tier 3 (Bell Tower Sanctuary Crown & Upper Aqueduct, `Y = 22.0..25.0 m`, `Z = -95..-45 m`):** Open-arch **Bell Tower Sanctuary** massing **`26–28 m` tall** (`<= 30 m` hard cap!) with visible bronze bell bay, flanked by `16–20 m` civic domes, stone aqueduct spanning the upper NE cliff backdrop, and hilltop windmills + rolling outskirts meadows beyond the irregular cliff-edge rampart segments.
- **1.30 m Player D Scale Proxy:** Place `maro_folk_girl.glb` normalized to `1.30 m` height (plus `1.00 m` and `1.58 m` race scale markers in debug toggle) visibly standing on the quay (`V1`), central plaza (`V2`), and sanctuary stair landing (`V4`).

## Exclusive Owned Files (Zero Overlap with Lane B `E-013`)

- Blender builder: `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/maro_v2_m1_masterplan.py`
- Exported GLB + sidecar: `game-client/assets/models/env/maro-bell-v2/maro_bell_v2_m1_masterplan.glb` (+ `.import`)
- Standalone Godot verifier: `game-client/scenes/verify/maro_bell_v2_verify.tscn` + `game-client/src/World/MaroBellV2Verify.cs`
- QA artifacts: `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m1_qa_verdict.json` and renders in `/tmp/maro-v2-m1-renders/`
- **Forbidden edits:** Do NOT touch `VerticalSliceRoot.cs`, `scripts/precheck.sh`, `game-client/assets/models/env/maro-bell/`, `content/studio/nodes/.../town-lantern-hollow.json`, or any `linde-glaze` paths.

## Acceptance Criteria

- [ ] `dotnet build game-client/GameClient.csproj -nologo -v minimal` succeeds with 0 warnings/errors.
- [ ] `godot-bg --headless --import` generates valid `.glb.import`; `audit_godot_imports.py --strict-3d` passes with `0` issues; `check_asset_manifest.mjs` passes with `0` failures.
- [ ] `ATLAS_RENDER_MARO_BELL_V2=/tmp/maro-v2-m1-renders godot-bg --path "$PWD/game-client" res://scenes/verify/maro_bell_v2_verify.tscn` prints `VERDICT PASS` (`gpu_med_ms <= 25.0`, `draw_calls <= 2500`, `0` missing assets, `5/5` sightlines `0%` blocked, automated Prototype D bounds check PASS) and writes 5 PNGs (`V1_QuayMarket`..`V5_TownOverview`).
- [ ] Independent open-ended GPT `vision_qa` comparing all 5 shots side-by-side against refs `05` + `10` scores **`>= 7.5/10`** with `0` P1 circularity/scale defects, recorded in `m1_qa_verdict.json`, plus owner visual sign-off (`owner_approved: true`).
- [ ] Full Gate 1 (`GATE_PARALLEL=0 ATLAS_PROBE_TABS=2 ./scripts/precheck.sh`) passes cleanly.
