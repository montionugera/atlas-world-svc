---
title: "Linde Glaze M1: Terraced garden amphitheater terrain, porcelain plaza & 1.30m chibi massing"
id: F-252
epic: E-013
status: refined
from_idea: I-342
---

# Linde Glaze M1: Terraced Garden Amphitheater Terrain, Porcelain Plaza & 1.30m Chibi Massing

## Goal

Author the **M1 open terraced garden amphitheater terrain, Lower Porcelain Fountain Plaza, curved colonnade terrace ledges, kiln quarter slope, and Prototype D (`1.30 m` Player D) massing greybox** for **Linde Glaze** (`E-013`, canon node `town-porcelain-loom-sanctuary`), verified in Godot 4.7 Forward+ via standalone scene `res://scenes/verify/linde_glaze_verify.tscn` and passing independent open-ended GPT `vision_qa >= 7.5/10` against concept refs `04` + `06` before M2 starts.

## Governing References

- Concept refs:
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/04-linde-glaze-porcelain-garden-city.png`
  - `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/06-linde-glaze-the-glazed-garden-town.png`
- Parent epic: `E-013` (`spec.md` & `verification.md`).

## Non-Negotiable Spatial & Scale Contract (Prototype D, 1 unit = 1 metre)

- **Footprint:** `260 m x 260 m` active garden town core nested seamlessly inside a `400 m x 400 m` sunlit valley basin surrounded by perpetual-spring (`GEO-08` snow-free) emerald-blue distant hills/mountains (`r = 300..900 m`).
- **Open Garden Amphitheater (NO outer fortress wall / NO circular moat):** Gently curving concave amphitheater rising south-to-north in 4 floral & porcelain terraces:
  - **Tier 0 (Lower Porcelain Fountain Plaza, `Y = 0.0..1.5 m`, South `Z = +55..+105 m`):** `26 m` radial-tiled plaza with central tiered porcelain fountain massing, low Delft-tiled flower planter beds, foreground-left pottery market stalls (`3.2 m` eaves), foreground-right brick kiln workshop (`6–8 m`), and left-mid open **Wisteria Garden Gazebo/Pavilion** (`8–9 m` tall dome).
  - **Tier 1 (Colonnade Arcades & Flower Beds, `Y = 4.0..8.0 m`, `Z = +5..+55 m`):** Sweeping curved porcelain colonnade arcade wings (`6 m` tall arches) framing stepped lavender/pink blossom flower terraces, broken terrace stairs (`<= 3.5 m` rise per flight), and `7–10 m` glazed-stone garden avenues (`11–14 m` arcade-to-arcade corridor).
  - **Tier 2 (Kiln Quarter West & Civic Guild Hall East, `Y = 10.5..15.0 m`, `Z = -50..+10 m`):** Left-mid **Ceramic Kiln Quarter** (clustered terracotta/brick kiln domes & chimneys `14–18 m`, pottery cottages `6–13 m`), right-mid **Blue-and-Gold Domed Civic Guild Hall** (`17–20 m` tall with grand front steps and flanking arcades), plus a hilltop **Windmill** on the distant NW ridge.
  - **Tier 3 (Crystal Conservatory Crown, `Y = 19.5..22.5 m`, `Z = -95..-50 m`):** Grand **Crystal/Glass Conservatory Dome** massing **`26–28 m` tall** (`<= 30 m` hard cap!) with arched glass ribs and central floral medallion bay, flanked by twin blue-domed turrets (`16–18 m`) overlooking the entire amphitheater.
- **1.30 m Player D Scale Proxy:** Place `maro_folk_girl.glb` (or Linde placeholder) normalized to `1.30 m` height visibly standing in the Lower Fountain Plaza (`V1`), beneath the colonnade garden walk (`V2`), and before the Civic Guild Hall steps (`V4`).

## Exclusive Owned Files (Zero Overlap with Lane A `E-012`)

- Blender builder: `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/tools/linde_m1_masterplan.py`
- Exported GLB + sidecar: `game-client/assets/models/env/linde-glaze/linde_glaze_m1_masterplan.glb` (+ `.import`)
- Standalone Godot verifier: `game-client/scenes/verify/linde_glaze_verify.tscn` + `game-client/src/World/LindeGlazeVerify.cs`
- QA artifacts: `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/linde-glaze/m1_qa_verdict.json` and renders in `/tmp/linde-m1-renders/`
- **Forbidden edits:** Do NOT touch `VerticalSliceRoot.cs`, `scripts/precheck.sh`, `game-client/assets/models/env/maro-bell*`, `content/studio/nodes/.../town-porcelain-loom-sanctuary.json`, or any `maro-bell-v2` paths.

## Acceptance Criteria

- [ ] `dotnet build game-client/GameClient.csproj -nologo -v minimal` succeeds with 0 warnings/errors.
- [ ] `godot-bg --headless --import` generates valid `.glb.import`; `audit_godot_imports.py --strict-3d` passes with `0` issues; `check_asset_manifest.mjs` passes with `0` failures.
- [ ] `ATLAS_RENDER_LINDE_GLAZE=/tmp/linde-m1-renders godot-bg --path "$PWD/game-client" res://scenes/verify/linde_glaze_verify.tscn` prints `VERDICT PASS` (`gpu_med_ms <= 25.0`, `draw_calls <= 2500`, `0` missing assets, `5/5` sightlines `0%` blocked, automated Prototype D bounds check PASS) and writes 5 PNGs (`V1_LowerPlazaFountain`..`V5_AmphitheaterOverview`).
- [ ] Independent open-ended GPT `vision_qa` comparing all 5 shots side-by-side against refs `04` + `06` scores **`>= 7.5/10`** with `0` P1 layout/wall/scale defects, recorded in `m1_qa_verdict.json`, plus owner visual sign-off (`owner_approved: true`).
- [ ] Full Gate 1 (`GATE_PARALLEL=0 ATLAS_PROBE_TABS=2 ./scripts/precheck.sh`) passes cleanly.
