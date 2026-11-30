---
title: "Maro Bell M7: full 9-zone town assembly, foliage, paving, waterfront, lighting and 5-shot concept cross-check"
id: F-248
from_idea: I-332
status: refined
---

# Maro Bell M7 — Full 9-Zone Town Assembly, Foliage, Paving, Waterfront, Atmosphere & 5-Shot Concept Cross-Check (`I-332`)

## 1. Objective
Complete the playable Maro Bell town in Godot 4 (`maro_bell_m1_masterplan.glb` + Godot environment/shaders/materials + server-rs/POC navigation sync) by:
1. **Replacing all remaining M1 placeholder houses (~94 district houses across all 9 zones)** using the shipped M6 modular facade kit (`F-234`, 54 modules / 7 designs / 31 built variations, zero per-house solving, instanced/reused meshes, respecting roof colour zoning: blue near sanctuary/boulevard/market, terracotta on residential hillside, slate on workshops).
2. **Street & Ground Paving:** Give the central market boulevard, plazas, and hillside lanes readable cobblestone/flagstone paving structure and edge transitions (fixing the uniform pink-beige road noted by GPT in M6) within existing texture/draw-call budgets.
3. **Foliage, Canopies & Waterfront Life:** Populate Maro Bell with stylized broadleaf/apricot/cypress trees, flowering bushes, planter boxes, ivy, layered market awnings/wares, and waterfront boats/docks along the M4 river & quays.
4. **Lighting, Fog & Atmosphere:** Tune Godot 4 Forward+ daylight sun/sky/ambient/fog/SSAO so all 5 concept-art camera angles read warm, cohesive, and legible without blowing out plaster or crushing east-facing facades into black shadow.
5. **5-Shot Concept Art Cross-Check (`Shots 1–5`):** Capture all 5 Maro Bell concept-art comparison shots in Godot (`VERDICT PASS`, GPU frame time `<= 25 ms`, draw calls within budget) and run pinned GPT `vision_qa` cross-check against concept refs (`05`, `10`, `11`, etc.) to `>= 7.5` on BOTH runs + `0 P1` defects (floating/clipping/broken geometry/blocked camera) + owner sign-off.

## 2. Speed & Pipeline Pre-Flight (Mandatory Phase 0 — from M6 Speed Advisor)
Before building 94 houses, apply the Top 5 speedups from `/tmp/m6-speed-advisor-report.md` so each look/assembly round takes **10–20 min** instead of 4 hours:
- **Zero per-house solves:** Reuse M6 gains/kit variations; run house-level gates once per unique `(design, variation)` and cache by canonical GLB hash.
- **Offline city-placement gates:** Validate all ~94 plot placements (terrain seating, road/passage clearance, roof-colour zoning, triangle/primitive budgets) in fast offline numpy/Python (<10 s) before opening Blender.
- **Look-first inner loop:** Inspect crops/renders with `atlas-3d` `jev_qa` / `image_crop_inspect` / `vision_qa` early before running full Gate 1; never invent new narrow numeric gates for grader-reported visual defects.
- **Parallel lanes with strict file ownership:** Separate (A) 94-house placement & Blender assembly, (B) foliage/paving/waterfront props, (C) Godot lighting/cameras/verify C# (`MaroBellVerify.M7.cs`), and (D) Atelier gallery M7 section.

## 3. Acceptance Criteria
- [ ] All M1 placeholder district houses (`M1_DistrictHouse*`) replaced with M6 kit variations; zero floating/sinking foundations, zero road/stair/passage encroachments.
- [ ] Paving, foliage (trees/bushes/flowers), market dressing, and waterfront boats/docks present and grounded in Godot 4.
- [ ] `MaroBellVerify` full run `VERDICT PASS` (0 FAIL, M1–M6 invariants intact, M4 GPU `<= 25 ms`, draw calls within budget).
- [ ] Two identical pinned GPT `vision_qa` cross-check runs across all 5 Concept Art shots: **both `>= 7.5` + `0 P1` defects** (owner-approved bar) + owner sign-off.
- [ ] Atelier gallery updated with final M7 5-shot plates; `precheck.sh` Gate 1 PASS (`ATLAS_PROBE_TABS=4`); shipped via `psrw ship`.
