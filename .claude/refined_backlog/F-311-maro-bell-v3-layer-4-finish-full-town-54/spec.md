---
title: "Maro Bell v3 Layer 4 Finish: Full Town (54 buildings, prop colliders & night mode)"
id: F-311
from_idea: I-395
status: refined
---

# Spec — Maro Bell v3 Layer 4 Finish: Full Town (54 Buildings & Prop Colliders)

- **Status:** APPROVED by Owner (2026-12-02) — Locked D1 = Option 1 (2-Surface House Atlas + Batched Infrastructure), D2 = Night Mode split to `I-396`
- **Idea ID:** `I-395`
- **Predecessor POC:** `F-306` (`maro_bell_v3_slice_finish.tscn`, verified `r29` at `a23290666`: `draw_calls=343`, `fade_ok=true`, `5,099/5,099` 120 Hz GREEN, `color-check 9/9 PASS`, `strict-3d EXIT 0`)
- **Target Baked Input (existing, unmodified):** `game-client/assets/data/towns/maro_bell_v3_town.baked.json`
  - `54` door-bearing buildings (`75` total `mass` solids across `50` tiers), `48` walk zones, `8` stairs, `103` walls, `126` retaining walls, `23` posts, `5` beds, `8` trees, `3` water bodies, `10` markers.
  - Full-town 120 Hz suite: `104` lanes, `282` exits, `106` landings, `16` under_tier, `36` blocks.
- **Target Finish Scene:** `game-client/scenes/towns/maro_bell_v3_town_finish.tscn` (sibling to `maro_bell_v3_town_greybox.tscn`, which stays 100% untouched).
- **Deferred Follow-Up:** Night Mode (`DayNightCycleController` C# bridge + door-sconce `mat_lantern_glass` + `maro_v3_wall_torch.glb` + Forward+ `OmniLight3D` pools + `--night-frames` falsifier gate) → tracked in `I-396`.

---

## 1. Locked Architectural Decisions

### A. 2-Surface House Trim Atlas & Batched Town Infrastructure (D1 = Option 1)
- **House GLB Surface Consolidation (`8 -> 2` surfaces):** Refactor `tools/town_pipeline_v3/build_maro_v3_house_kit.py` so every modular house GLB exports exactly **2 material surfaces**:
  - **Surface 0 (Opaque Trim Atlas):** Single `1024×1024` VRAM-compressed (`compress/mode=2`) architectural trim/atlas sheet covering plaster, limestone, timber framing, roof tiles (with district-variant palette UVs or per-instance shader tint for guild/market/residential/royal), shutters, and stone trim.
  - **Surface 1 (Glass & Lanterns):** Dedicated window/sconce surface using `mat_window_glow.tres` (and ready for `I-396` Night Mode without re-exporting house geometry).
  - **Result:** `54` houses × `2` surfaces = **`108` house draw calls** while keeping every building as an independent `MeshInstance3D` node — preserving `TownWalkRig.cs:411–460, 538–551` per-building occlusion fade with **zero C# rewrites** and enabling clean per-house interactivity/Night Mode later.
- **Merged Static Infrastructure:** Batch walks (`48`), walls (`103`), fences (`4` Mondstadt styles into `BatchedFenceStone/Caps/Timber/Iron`), retaining masonry (`126`), gates, and shadow proxies so total full-town `draw_calls <= 350` and `gpu_med_ms <= 10.0`.
- **Full Removal Of Slice-Only Hardcoded Coords:** Author `game-client/assets/data/towns/maro_bell_v3_town_finish_kit.json` and replace all slice-scoped coordinates in `TownV3Finish.gd` (`L61–69`, `_fence_context_for_plan` L1278, `_add_avenue_east_garden_kerbs` L1629, `_slice_interior_mask` L3128, `_valley_height` L3144, `_add_scenic_curtain_wall_ring` L3500, `_add_plaza_terrace_retaining_walls` L3584, and `L3804–3963`) with town-plan-derived bounds (`x=[-110.5, 82.5]`, `z=[-72.5, 112.5]`).
- **Plaza Fountain Anchoring:** Map `central_compass_plaza_w` / `central_compass_plaza_e` to the existing baked solid `mass__Plaza_AstrolabeFountain` (`r=2.8m`, `top=10.6m`, `author_maro_town.py:136`), skip `_skin_city_wall()` (`L208`) on it, and anchor the hero fountain GLB + water VFX directly to its AABB/sockets.

### B. Blocking Prop Colliders & 120 Hz Walk-Case Clearance
- Keep `.glb` art models **visual-only** (zero embedded trimesh colliders) and keep Layer 1–3 greybox solids 100% untouched.
- Fountain already has baked solid collision (`mass__Plaza_AstrolabeFountain`); do not double-spawn a collider on it.
- For major blocking Layer 4 urban props (`market stalls`, `benches`, `lamp post bases`):
  - Enforce **`>= 0.6m` clearance from all `104` walk lanes & `282` exits** (relocating any conflicting placement such as slice `PlazaBenchMM[0]` at `(4.2, 5.2, -10.8)`).
  - Spawn lightweight primitive `StaticBody3D` (`BoxShape3D` / `CylinderShape3D`) strictly on **`collision_layer = 1` ONLY** (never layer 2 `CAMERA_LAYER` in `TownWalkRig.cs:366,668`).
  - Tag metadata `kind = "prop"` (avoiding `walk_cases_driver.gd:93` structural exclusion list).
  - Small clutter (`bushes`, `grass`, `flower boxes`, `banners`) remains pass-through.

### C. District-Wide Visual Craft & Locked Process Rules
- **Asset-Anchored Sockets (Zero Magic Coords):** Derive every fountain jet, waterfall plunge ring, banner bracket, and prop attachment from actual GLB AABB/marker sockets.
- **360° Hillside & Shoreline Continuity:** Monolithic limestone cliffs, continuous terrain-anchored woodland canopy seas across full-town perimeter hills (no bald beige strips or floating roots), and sculpted shoreline rocks + plunge-pool foam.
- **Execution Org (`docs/studio/agent-org.json`):** `chief-of-staff`, `game-engine-platform-lead`, `world-map-biome-lead`, `game-designer-lead` on `gemini-4-neon-medium`; `3d-art-visual-director` & `independent-falsifier` strictly on `gemini-4-neon-high`.
- **3 Locked QA Rules:** (1) Asset-Anchored Sockets, (2) Mandatory Builder 1:1 Self-Crop Check before Dual Falsifiers, (3) Strict VETO before user playtest.

---

## Acceptance Criteria

- [ ] **Layer 1–3 Greybox Non-Regression:** `maro_bell_v3_town_greybox.tscn` and full-town greybox checks remain 100% green and unmodified.
- [ ] **Full-Town 120 Hz Physics Parity:** `walk_cases_driver.gd` on `maro_bell_v3_town_finish.tscn` exits `0` (`DRIVER_RESULT GREEN failures=0`) across all full-town cases (`104` lanes, `282` exits, `106` landings, `16` under_tier, `36` blocks, sightlines, camera, comfort, scale) **with layer-1 blocking prop colliders active**.
- [ ] **Full-Town Runtime & VRAM Gate (`verify_finish_town.gd`):** Sibling probe (leaving `verify_finish_slice.gd` untouched) passes `draw_calls <= 350`, `gpu_med_ms <= 10.0`, `fade_ok == true` on multi-district houses, `audit_godot_imports.py --strict-3d` exits `0`, `dotnet build` `0` warnings / `0` errors.
- [ ] **Visual Gates (`town_falsifier_gate.py --suite town`):** Deterministic `--color-check` exits `0` across full-town camera suite (`neon <= 1.0%`, `cobalt <= 1.25%`, `crush <= 1.5%`), and Dual Independent Falsifiers (`trees` + `scene`, 1:1 focal crops) pass `--full-gate` (`score >= 8.0`, `vision_qa >= 7.5`, `p1_count == 0`).
