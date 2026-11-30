---
title: "Maro Bell v2: Terrain-Led Non-Circular M1-M7 Rebuild (1.30m Chibi Scale)"
id: E-012
---

# How we will know E-012 works

Prose for humans. Each slice runs its standalone Godot verify scene (`res://scenes/verify/maro_bell_v2_verify.tscn`), independent open-ended GPT `vision_qa`, and Gate 1 on `release/1.35`.

## Assertions

1. **M1 Hard Concept & Scale Gate (recorded before M2 starts):** `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m1_qa_verdict.json` records `gpt_score >= 7.5`, `p1_count == 0` for circularity/scale defects, and `owner_approved: true` across the 5 canonical shots (`V1_QuayMarket`..`V5_TownOverview`) rendered in Godot Forward+ with a `1.30 m` Player D proxy visible in V1, V2, and V4 vs concept refs `05` + `10`.
2. **Prototype D 3D Bounds Contract (`1 unit = 1 metre`):** Automated mesh bounds check in `MaroBellV2Verify` verifies carriageway width `7–10 m` (facade corridor `11–14 m`), Central Plaza `22–28 m`, stair flight rises `<= 4.0 m` between landings, 1-story houses `6–7 m`, 2-story houses `11–14 m`, civic halls `15–22 m`, and Bell Tower Sanctuary `24–30 m` (`<= 32 m` hard cap).
3. **Runtime Godot Performance & Integrity (`MaroBellV2Verify`):** Standalone scene exits `VERDICT PASS` with `gpu_med_ms <= 25.0 ms`, `draw_calls <= 2500`, `0` missing assets, `0` floating props/trees, `5/5` sightlines `0%` blocked, and `100%` pull-only props resolved via `AssetRegistry.Resolve(typeId)` against `game-client/assets/manifest.json`.
4. **Asset, Import & Plate Hygiene (on `release/1.35`):**
   - `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` passes with `0` errors/missing sidecars.
   - `node scripts/check_asset_manifest.mjs` passes with `0` failures.
   - At M7, `MaroBellV2Verify` camera parity is verified by a dedicated parity test, Atelier JPEG plates (`<= 400 KB` each) pass `atelier/atlas-world-panels/tests/env-index.test.mjs`, and legacy `MaroBellVerify` + `PocMaro10mVerify` + `INV-07` remain 100% green.
5. **Final Visual Quality:** `/Users/pasitnusso/asset-studio-private/atlas-3d-plan/env/maro-bell-v2/m7_qa_verdict.json` records `gpt_score >= 8.0` (or `owner_approved: true` with rationale) across all 5 M7 shots vs refs `05` + `10`, and full Gate 1 (`scripts/precheck.sh`) passes cleanly.
