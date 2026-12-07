# Atlas World — Master Map Pipeline Checklist (Step 0 -> Step 5)

Single source of truth for verifying every Surface Continent (`1 unit = 1 metre`; each continent frame is its L0 `world_bbox_km` in `content/studio/world-topology.json`, drawn at `px_per_km = 250` with Step 0-3 `STEP_M = 20 m`, e.g. Hearthbloom `6.144 x 4.914 km` = 1536x1229 px) BEFORE advancing from Step 4 (Vector/Playable Truth) to Step 5 (Painted Map Art).

---

## Gate Rule: Step 4 Must Pass 100% BEFORE Painting Step 5

Never invoke GPT/ChatGPT image painting for a continent until **Stages 1–5** below pass both automated checks AND owner review in the infinite-zoom Step 4 SVG Vector Viewer.

## Contract-First 6-Stage Map Plan

Every continent or map wave starts from [`content/studio/maps/PLAN_TEMPLATE.md`](../content/studio/maps/PLAN_TEMPLATE.md): Stage 0 World Lock & Town Tier Density Table → Stage 1 3D↔2D Town Contract Card (`town_locks`) → Stage 2 Step 0–3 + Blind Step 0–1 Falsifier → Stage 3 Step 4 Vector + Early Parity + Owner Sign-Off → Stage 4 Step 5 Paint + Auto-Drift → Stage 5 Independent Visual QA + ship. Two gates are mandatory:

- [ ] **Stage 3 Early Parity:** `python3 scripts/step5_qa_gate.py --check-early-parity --continent <cid> --out-dir <review-dir>` exits `0` (EV-1 shoreline bearings vs `water_wrap_dirs`/`dry_dirs`, EV-2 tier/gate fit, EV-3 sibling clearance `>= 0.85 km` for capitals), and the `_early_parity_<cid>.png` card is reviewed BEFORE any paint spend.
- [ ] **Stage 4 Auto-Drift:** `python3 scripts/step5_qa_gate.py --check-underlay-drift --continent <cid> --underlay <painted.png>` (EV-4) shows painted art drift `<= 6 px` from the Step 4 underlay with calibrated IoU.

---

## 1. Landmass & Coastline (Step 0–1)
- [ ] Organic smoothed landmass silhouette (`landmass_km`, zero boxy corners, `0.0m` frame overshoot).
- [ ] Natural bays, headlands, and offshore islands (`islands_km`, distinct per continent — passes Anti-Clone Diversity Gate).
- [ ] Delta islands (`delta_islands_km`) strictly enclosed inside coastal river mouths (no floating inland or mid-ocean boxes).
- [ ] Connected continental land borders (`land_border_continuity_pct == 100.0%` on shared edges).

## 2. Hydrology & Water Systems (Step 1–2)
- [ ] Main rivers & tributaries meander naturally (`sinuosity >= 1.03`, no ruler-straight spears).
- [ ] Every river & creek flows strictly downhill (`all_rivers_downhill == True`, monotonic DEM carving).
- [ ] Zero river/bank geometry protruding outside landmass into open ocean (`I1` Coast-Hydrology Lock).
- [ ] Tributary junctions & deltas merge cleanly (2-pass seamless water rendering — zero inner shoreline seams cutting across confluences).
- [ ] Organic lakes & basins (`polygon_km`) sit inside valid depressions; harbors (`harbor_docks`) snap within `<= 60m` of shoreline.

## 3. Topography & Relief (Step 2)
- [ ] Real DEM elevation field (`dem`) drives smooth, walkable terrain (`max_grade_pct <= 25.0%` along all gameplay roads).
- [ ] Geological features match continent lore (`ridges`, `crater_basins`, `canyon_gorges`, `plateau_terraces`, `escarpment_ridges`).
- [ ] **No crude 4-corner geometric boxes:** all `plateau_terraces` and `macro_zones` polygons are organically subdivided & smoothed (`>= 12` vertices, zero rectangular slabs).
- [ ] No artificial parallel "breadstick" ridge strips (`terrace_steps == 0` for soft highlands).
- [ ] Elevation contour lines (`50m` intervals) render cleanly in the Step 4 SVG viewer to expose actual slopes, peaks, valleys, and basins.

## 4. Biomes & Macro Zones (Step 2–3)
- [ ] Macro zones align with `climate_profile` in `content/studio/continents/<cid>.json` (forests, bamboo valleys, meadows, farmland, wetlands, arid plateaus, rocky highlands).
- [ ] Organic boundaries with natural transitions (no overlapping hard-edged rectangles).

## 5. Gameplay Nodes, Districts & Landmarks (Step 3)
- [ ] 100% of DB nodes present and coordinate-locked:
  - Towns (`kind == "town"`) — `submerged_towns == []`, `towns_without_safe_gate == []`.
  - Hunting Areas (`kind == "hunting_area"` / `H#`).
  - Dungeons (`kind == "dungeon"` / `D#`).
- [ ] All Districts (`districts`) present with non-colliding region labels.
- [ ] Iconic Lore Landmarks (`iconic_landmarks`) match canon without cartoon symbols (no giant spoked wheels, no striped waterfall circles, no nested square slabs overhanging water).
- [ ] **Zero fake duplicate villages:** NO `settlement_cluster` or `hilltop_citadel` landmarks competing with real DB towns (`step5_qa_gate.py --check-blueprints`).

## 6. Roads, Bridges & Cross-Continent Seams (Step 4)
- [ ] 100% of DB routes pass shape & terrain guardrails (`failed_routes == []`, `max_grade_pct <= 25.0%`).
- [ ] Clear 3-tier hierarchy:
  - **Tier 1:** Inter-continent & major highways.
  - **Tier 2:** District/town main roads.
  - **Tier 0:** Hunting-area & dungeon loop/feeder trails (toggleable in vector viewer; kept ultra-subtle on painted World Map).
- [ ] Every river crossing has an exact oriented bridge (`unbridged_water_routes == []`); zero roads crossing lakes or open sea (`lake_crossing_routes == []`, `sea_crossing_routes == []`).
- [ ] Zero broken road junctions (`broken_junctions == []`).
- [ ] Cross-continent border highways align at `0.0m XY` and `<= 1.0m Z`.

## 7. Painted World Map & Visual QA Gate (Step 5 — ONLY AFTER Step 4 Sign-Off)
- [ ] Strictly **90-degree vertical top-down orthographic** perspective (Blueprint-only prompt, NEVER attach oblique 3/4 Concept Art as Image 2).
- [ ] Unique SHA-256 per continent underlay (frame px = `world_bbox_km x px_per_km`, e.g. `1536x1229` / `768x1040` / `1344x1620`, `1.000` pad-crop aspect lock, `max_registration_drift_m <= 8.0m`, `town_registration_failures == []`).
- [ ] Full-plate `vision_qa` >= `7.0` with **`0` open `P1` defects** for every continent.
- [ ] Per-continent **1:1 zoomed-crop `vision_qa`** >= `7.0` with **`0` open `P1` defects**.
- [ ] Independent **AIOS Review Chain + Falsifier** stamp (`verdict == "PASS"`, matching exact `canvas_sha256`).
- [ ] `python3 scripts/step5_qa_gate.py` exits `0` BEFORE sending any preview links.
