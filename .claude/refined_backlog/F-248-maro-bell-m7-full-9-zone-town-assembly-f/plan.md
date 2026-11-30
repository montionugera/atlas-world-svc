# Maro Bell M7 (`F-248`) — Implementation Plan

**Goal:** Complete the playable 9-zone Maro Bell town in Godot 4 (`maro_bell_m1_masterplan.glb` + Godot shaders/lighting/MultiMesh + Atelier gallery) with zero per-house solver runs, `< 10 s` offline placement gates, Godot `VERDICT PASS` (`GPU <= 25 ms`), and dual pinned GPT `vision_qa` `>= 7.5` (`0 P1` defects) across all 5 Concept Art shots.

---

## Phase 0 — Speed & Pipeline Guardrails (Mandatory)
- **Zero per-house solves:** Reuse the **31 built M6 kit variations** (`D1-v1` + 30 `D2..D7` `_world.glb` files under `$PLAN/env/m6/designs/`). Never reference unbuilt `D1-v2..v5`.
- **Offline validation (`< 10 s`) before Blender:** Extract terrain & obstacle geometry once (`env/m7/m7_town_cache.npz`), validate all `94 + 6 = 100` plots in pure Python/numpy (`tools/m7_city_houses.py --selftest <worktree>`).
- **Single DCC/Godot serialization:** Only one Blender or Godot job runs at a time per machine; strict file ownership across Lanes A/B/C/D.
- **Look-first QA:** Inspect crops/renders via `atlas-3d` `jev_qa` / `image_crop_inspect` / `vision_qa`; never invent narrow numeric gates for grader-reported visual defects.

---

## Lane A (`M7-A`): 94+6 House City Assembly
**Owned files:**
- `$PLAN/tools/m6_core.py`
- `$PLAN/tools/m7_city_houses.py`
- `$PLAN/tools/blender_maro_m6_houses.py`
- `$PLAN/env/m7/{m7_city_layout.json,m7_offline_gate_report.json,m7_town_cache.npz,m7_town_meta.json}`
- Exports: `game-client/assets/models/env/maro-bell/maro_bell_m1_masterplan.glb` + `game-client/studio-cache/env/m1/maro_bell_m1_masterplan.glb` + `game-client/assets/models/env/maro-bell/m6-kit/m6_gate_report.json`

### Wave 1 (Offline + Hooks, No Blender)
1. Update `m6_core.resolve_worktree` to accept `"F-248"` alongside `"F-234"` (still refusing main checkout and unrelated features).
2. Create `tools/m7_city_houses.py`:
   - Extract/cache `M1_ValleyTerrain` triangles, all `94 M1_DistrictHouse_*` + `6 M1_Z2_Blvd_*` + `4 M1_Z2_MarketStall_*`, and obstacle meshes (`M2_Route*`, `M2_Stair*`, `M3_Route*`, `RW01..10`, `QW01..04`, `CW01..12`, `M3_*`, `M5_*`, `M6_*`, `M1_Zone*`, `M1_Windmill*`).
   - Deterministic `plan_city_layout()`:
     - Assign all 100 plots using the 30 built `D2..D7` variations (`D1-v1` reserved for `M6_D1_*`).
     - Roof-colour zoning: **Blue** near Tier 1A/1B market boulevard, Central Plaza, and Sanctuary/Acropolis; **Terracotta** on residential Zones 3/4/5/6 hillside; **Slate** on Zone 3 Crafting workshops & service plots (~43% / 45% / 12%).
     - Orient `-Y` local front toward nearest road/plaza centerline (Tier 1A blvd aligned along `|front_x| >= 12.5`).
     - Enforce anti-twinning (adjacent neighbours within `25 m` never share `(design, variation_id)`).
     - Seat onto `M1_ValleyTerrain` (`ground_z = max(corners)`, `plinth_bottom_z = min(corners) - 0.55`), shifting slightly along radial/tangent/terrace shelf to avoid roads, stairs, retaining walls, windmills, and excessive terrace-edge slopes (`<= 2.5 m`).
   - Fast `--selftest <worktree>` (`< 10 s`): verifies all 100 plots pass footprint clearance, terrain seating, roof-colour zoning ratio, anti-twinning, and tri/prim budget estimates; writes `env/m7/m7_city_layout.json` and `env/m7/m7_offline_gate_report.json`.
   - `build_city_houses_town(...)`: removes `M1_DistrictHouse_*`, `M1_Z2_Blvd_*`, and `M1_Z2_MarketStall_*`; imports each unique `D2..D7` `_world.glb` mesh datablock once; instantiates `M7_H_###_*` objects sharing `M6_KitOpaque`/`M6_Glass`/`M6_Interior`/`M6_Flowers`; builds one batched `M7_H_PlinthSkirts` mesh for seamless hillside foundation seating + landing steps; preserves all `M6_*` nodes.
3. Hook `m7_city_houses.build_city_houses_town(...)` into `blender_maro_m6_houses.py --mode town` before `export_glb` / `export_and_stage` / `write_gate_report` so `m6_gate_report.json["glb_sha256"]` matches the final M7 town GLB.

### Wave 2 (Blender Town Export & Coupling Gates)
1. Run `blender -b --python-exit-code 1 --python tools/blender_maro_m6_houses.py -- --mode town --worktree <F-248>`.
2. Verify `node --test scripts/tests/m6-street.test.mjs scripts/tests/m6-house-gates.test.mjs` PASS.
3. Confirm `0` `M1_DistrictHouse_*` / `M1_Z2_Blvd_*` / `M1_Z2_MarketStall_*` nodes remain and `studio-cache/env/m1/maro_bell_m1_masterplan.glb` is byte-identical to `assets/models/env/maro-bell/maro_bell_m1_masterplan.glb`.

---

## Lane B (`M7-B`): Paving, Foliage, Market Wares & Waterfront
**Owned files:**
- `$PLAN/tools/m7_waterfront_assets.py`
- `game-client/assets/shaders/maro_cobble_paving.gdshader`
- `game-client/assets/models/env/maro-bell/props/*`
- `game-client/assets/models/env/maro-bell/textures/*`
- `game-client/assets/models/env/maro-bell/m7_foliage_waterfront_layout.json`

### Wave 1 & 2
1. Author lightweight `m7_wooden_dock.glb` and `m7_river_boat.glb` (`<= 1,200 tris`, `<= 2` materials, `<= 1024 px` textures) via `tools/m7_waterfront_assets.py`; verify with `glb_inspect`.
2. Write `maro_cobble_paving.gdshader` (world-XZ cobblestone/flagstone/stair paving replacing flat pink-beige `M1_RoadCobble`, `M1_PlazaFlagstone`, `M2_Stair0*`).
3. Stage curated foliage (`blossom-tree-pink`, `cypress-pine-a/b`, `apricot-tree-a/b`, `broadleaf-tree-a/b`, `flower-bush-lavender`, `planter-box-flowers`, `ivy-wall-vine`, `bush-a/b/c`) and market wares (`shop-awning`, `crate`, `oil-jar-b`, `bench`, `sign-board`, `barrel`, `old-lantern`) + `<= 1024 px` VRAM-compressed textures (`compress/mode=2` in `.png.import`).
4. Generate & validate `m7_foliage_waterfront_layout.json` (Godot `+Y up` coords) against `M1_ValleyTerrain`, `M2_Route*`, `M4_RiverSurface_Main` (`y = -2.55`), and M7 house AABBs.
5. Run `audit_godot_imports.py --strict-3d`, `node scripts/check_asset_manifest.mjs`, and `node atelier/asset-forge/validate.mjs --manifest game-client/assets/manifest.json`.

---

## Lane C (`M7-C`): Godot Lighting, MultiMesh & 5-Shot Cameras
**Owned files:**
- `game-client/src/World/MaroBellVerify.M7.cs`
- `game-client/src/World/MaroBellVerify.cs` (minimal M7 hook + obsolete M1 placeholder sweep)

### Wave 1 & 2
1. Implement `MaroBellVerify.M7.cs`:
   - Apply `maro_cobble_paving.gdshader` overrides to `M1_RoadCobble`, `M1_PlazaFlagstone`, `M2_Stair*`.
   - Hide obsolete `M1_PlazaTreeTrunk_*` / `M1_PlazaBlossomCrown_*` / `M1_ValleyTreeCrown_*`.
   - Load `m7_foliage_waterfront_layout.json` into `MultiMeshInstance3D` batches (keeping draw calls well within budget).
   - Configure warm daylight `DirectionalLight3D`, sky, subtle valley fog, and SSAO (preserving `finally` state cleanup).
   - Define the 5 Concept Art cameras (`M7CamView1` Riverside & 3-Arch Bridge, `M7CamView2` Main Market Boulevard, `M7CamView3` Central Plaza & Astrolabe Fountain, `M7CamView4` Great Bell Sanctuary Arch & Grand Staircase, `M7CamView5` Bird's-Eye 9-Zone Overview).
   - Run `EnvRenderPreGate` sightline occlusion (`< 40%`), GPU frame time (`<= 25 ms`), draw-call check, and `0` unmatched materials.
2. Execute `scripts/godot-verify.sh ATLAS_VERIFY_ENV_PREGATE '^\[EnvRenderPreGateVerify\] VERDICT PASS$'` and `scripts/godot-verify.sh ATLAS_VERIFY_MARO_BELL '^\[MaroBellVerify\] VERDICT PASS$'`.
3. Capture 5-shot plates via `ATLAS_RENDER_MARO_BELL`.

---

## Lane D (`M7-D`): Atelier Gallery M7 Section
**Owned files:**
- `atelier/atlas-world-panels/m7-env-plates/*.jpg`
- `atelier/atlas-world-panels/env-index.json`
- `atelier/atlas-world-panels/js/panels/map-sheets.mjs`
- `atelier/atlas-world-panels/css/panels.css`
- `atelier/atlas-world-panels/tests/env-index.test.mjs`

### Execution
1. Downscale/compress M7 5-shot plates to `<= 400 KB` JPEG each under `m7-env-plates/`.
2. Register `"m7"` entry in `env-index.json`, wire `section-m7-plates` in `map-sheets.mjs` + `panels.css`, and extend `tests/env-index.test.mjs` to assert M7 schema & byte caps.
3. Run `node --test atelier/atlas-world-panels/tests/env-index.test.mjs` (PASS).

---

## 5-Shot QA & Ship Loop (`M7-QA`)
1. **System-1 Pre-Gate:** Run `atlas-3d` `jev_qa` + `image_crop_inspect` on raw `M7CamView1..5` renders.
2. **Parallel Second Opinion (Mandatory before polish):** Dispatch parallel GPT `vision_qa` + technical diagnostician (`Ask second opinion for ideas + pick top best candidates`) against concept refs (`05-maro-bell-riverside-market.png`, `10-maro-bell-town-concept-showcase.png`, `11-atlas-cala-knight-town-design-board.png`).
3. **Look-First Polish Rounds:** Apply top targeted fixes in `10–20 min` rounds (camera framing, foliage density, paving contrast, warm sunlight/fill balance, plinth grounding), re-rendering & inspecting crops after each round.
4. **Dual Pinned `vision_qa` Gate:** Run **two identical** pinned GPT `vision_qa` evaluations (`rubric: "env"`, `milestone: "M7"`, `structured: true`) across all 5 shots: **BOTH `>= 7.5` + `0 P1` defects** (no floating, clipping, broken geometry, or blocked camera).
5. **Final Verification & Ship:**
   - Independent Forensic Audit across all 4 lanes.
   - Gate 1: `ATLAS_PROBE_TABS=4 ./scripts/precheck.sh` PASS.
   - Owner summary in plain Thai with blank-line-separated `~/.local/bin/img-preview-link -m` URLs for all 5 shots; optionally ship via `ATLAS_PROBE_TABS=4 psrw ship --skip-design-gate --no-deploy`.
