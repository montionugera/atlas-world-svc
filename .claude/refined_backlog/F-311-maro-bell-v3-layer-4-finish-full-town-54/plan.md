# Implementation Plan — `I-395`: Maro Bell v3 Layer 4 Finish (Full Town: 54 Buildings, 2-Surface Trim Atlas & Prop Colliders)

- **Idea / Target:** `I-395` -> promote after frozen plan into `F-307` (or next `F-NNN` slice in `release/v0.x`)
- **Approved Spec:** [maro-bell-v3-full-town-spec.md](file:///Users/pasitnusso/.gemini/antigravity-cli/brain/c7d45c0a-b569-464b-b43f-22d6fa86594c/maro-bell-v3-full-town-spec.md)
- **Predecessor POC:** `F-306` ([maro_bell_v3_slice_finish.tscn](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-306-maro-bell-v3-layer-4-finish-proof-slice/game-client/scenes/towns/maro_bell_v3_slice_finish.tscn), verified `r29`: `draw_calls=343`, `5,099/5,099` 120 Hz GREEN, `color-check 9/9 PASS`)
- **Baked Input (Immutable):** [maro_bell_v3_town.baked.json](file:///Users/pasitnusso/workspace/repos/atlas-world-svc/.claude/worktrees/F-306-maro-bell-v3-layer-4-finish-proof-slice/game-client/assets/data/towns/maro_bell_v3_town.baked.json) (`plan_sha: 2d365c997be80431`)
- **Non-Regression Invariants:**
  - `maro_bell_v3_town_greybox.tscn` and `maro_bell_v3_slice_finish.tscn` remain 100% unmodified and green.
  - `TownWalkRig.cs` and `TownGreyboxV3.cs` require **zero C# rewrites** (`CameraFade`, `FadingAlphas()`, `SettleCamera()`, `MovePlayerWithStepUp()` work untouched).
  - `verify_finish_slice.gd` and `maro_bell_v3_finish_kit.json` remain untouched and green.

---

## 1. Codebase Audit & Empirical Baselines

### 1.1 Full-Town Geometry & Test Corpus (`maro_bell_v3_town.baked.json` + `maro_bell_v3_town.json`)
- **Ground Grid:** `x0=-112.0, z0=-74.0, cell=2.0, nx=99, nz=95` (`x=[-112.0, 84.0], z=[-74.0, 114.0]`), `h=[-0.70, 12.32]`, `holes=129`.
- **Solid Extents:** `x=[-110.5, 82.5], z=[-72.5, 112.5], y=[-0.6, 40.4]`.
- **Solids (`758` total):** `walk=48`, `water_floor=2` (`river_wade_north`, `river_wade_west`), `stair=8` (includes `bridge_south_main`, `shore_ramp_west`, and 6 stepped stairs), `wall=103` (`28` with `h > 1.2m`), `retaining=126` (`16` with `h > 1.2m`), `barrier=360`, `post=23` (`5` with `h > 1.2m`), `mass=75`, `bed=5` (3 beds + 2 tree pits), `tree=8` (`tree_1_a/b`, `tree_2`, `tree_3`, `tree_4_a/b`, `tree_5_a/b`).
- **Mass Breakdown (`75` solids):**
  - `54` door-bearing building masses (`decor` `kind="door"` = `54`) across 6 building districts:
    - `sanctuary_citadel` (7, incl. `Lot_Sanctuary_Cathedral` `15.8×28.0×15.2`)
    - `crafting_quarter` (9)
    - `adventurers_guild` (9, incl. `Lot_Guild_Hall_Hero` `12.3×14.5×13.5`)
    - `market_district` (10)
    - `garden_park` (11)
    - `hillside_residences` (8)
  - `21` non-door structural masses: `mass__Plaza_AstrolabeFountain` (`x=[-2.8,2.8], z=[-2.8,2.8], y=5.2..10.6`, `bot=-3.0`), `4` gates × (`__tower_r`, `__tower_l`, `__lintel`) = `12` (`Gate_South_Outer`, `Gate_South_Main`, `Gate_West_Bridge`, `Gate_East_Highway`), and `8` city walls (`Wall_South_Main_E/W`, `Wall_South_Outer_E/W`, `Wall_West_N/S`, `Wall_East_N/S`).
- **Water (`3`):** `river_south_bend`, `river_east_reach` (`x=[-6,108], z=[46,99]`), `river_west_reach` (`x=[-88,-52.4], z=[-48,63.8]`), all `y=0.0`.
- **Markers (`10`):** `spawn` + `teleport_1..teleport_9`.
- **120 Hz Walk Suite (`tests`):** `lanes=104`, `exits=282`, `edge_probes=67`, `landings=106`, `under_tier=16`, `sealed=369`, `blocks=36`, `masses=75`, `tiers=50`, `fade_kinds=["mass", "retaining", "wall", "post", "tree"]`.

### 1.2 Critical Empirical Findings & Traps Discovered During Audit
1. **Slice Prop Collision Trap (`Bench0`):** Slice bench `PlazaBenchMM[0]` at `(4.2, 5.2, -10.8)` sits **0.15m** from full-town lane `royal_plaza_approach@+0.00` (not present in the slice), and `Planter1`/`Planter3` are `<0.6m` from lanes/exits. Placing a layer-1 collider there stalls `walk_cases_driver.gd`.
2. **Camera Sight-Ray Layer-1 Trap (`walk_cases_driver.gd:385-396, 518`):** `run_camera` runs `line_blocked(head, at, ignore)` on **collision layer 1** (`ignore = ["barrier"] + fade_kinds`), failing `camera` if ANY non-fade collider blocks the ray from `head` (`feet + 1.15m`) to `Cam` (`~3.5m+` high). Because `kind = "prop"` is NOT in `fade_kinds`, **all Layer-1 blocking prop colliders MUST have top height `<= 0.95m` above local floor** (blocking the `0.94m` player capsule completely while staying strictly below `HeadHeightM = 1.15m` so `head -> Cam` rays pass overhead untouched!).
3. **West Bridge Skinning Gap (`bridge_west_river`):** Unlike `bridge_south_main` (`kind="stair"`), `bridge_west_river` (`x=[-90.3,-64.0], z=[2.3,11.2], y=5.2`) is `kind="walk"`! `TownV3Finish.gd:157` currently treats all `"walk"` solids as flat cobble/flagstone and only calls `_skin_bridge_arched()` on `"stair"` (`L169`), while `L185` hides `retaining__bridge_west_river`. `_skin_walk()` MUST route `_bridge_ids.has(plan_id)` to `_skin_bridge_arched()` (supporting zero-slope flat arched bridges too!).
4. **Gate Axis Assumption (`_skin_gate_piece`, `L2617-2665`):** `_skin_gate_piece` assumes every gate passage runs along `+Z` (`absf(bx.z) > absf(bz.z)`, `bz.z < 0`). `Gate_West_Bridge` and `Gate_East_Highway` run along **X**! `_skin_gate_piece` MUST derive passage forward vector from `baked.anchors["<gate_id>:abutment"]` / tower-pair geometry rather than assuming `Z`.
5. **Fountain Misclassification (`L208`):** `mass__Plaza_AstrolabeFountain` has no door and no `__tower_`/`__lintel`, so `L208` `else: _skin_city_wall()` would skin it as a `10m×7m` curtain wall! Must explicitly check `plan_id == "Plaza_AstrolabeFountain"`, hide its greybox `mesh`, skip `_skin_city_wall()`, and anchor `PlazaFountain` + splash particles + plaza medallion rings (`central_compass_plaza_w` + `_e`) directly to its AABB center/top.
6. **Draw-Call Amplification in Godot Forward+:** `verify_finish_slice.gd` hit `draw_calls=343` on only 7 buildings because `RENDER_TOTAL_DRAW_CALLS_IN_FRAME` sums main pass + PSSM 2-split shadow passes (~1.8–2.2× surface count). Without consolidating **both** houses (`8->2`) **and** gates (`9/6/4 -> 2/2/1`) AND batching walks (`48 -> 2`), stairs (`8 -> 4`), beds (`5 -> 2`), and MultiMeshing stair/gate/plaza lanterns (`~125 -> 5`) + banners (`~88 -> 4`), full town would exceed `700` draw calls. With the consolidated budget below, full town lands at **`220–295 <= 350`**.

---

## 2. Frozen Shared Contracts

### 2.1 Contract A — 2-Surface House & Gate Trim Atlas GLB Contract
Every modular house (`maro_v3_house_{1f_a,1f_b,2f_a,2f_b,2f_c}.glb`, `maro_v3_guild_hall.glb`, `maro_v3_cathedral.glb`) and gate kit asset (`maro_v3_gate_tower.glb`, `maro_v3_gate_arch_bridge.glb`, `maro_v3_curtain_wall.glb`) exports **zero embedded textures**, **zero embedded physics/collision shapes**, and **exactly 2 surfaces** (or **1 surface** for `maro_v3_curtain_wall.glb` which has no glass):
- **Surface 0 (`mat_house_trim_atlas`):** All opaque materials (`mat_plaster`, `mat_stone_plinth`, `mat_ashlar`, `mat_oak_timber`, `mat_roof_terracotta`, `mat_roof_blue`, `mat_stone_coping`, `mat_wrought_iron`, `mat_brass`) merged into one primitive slot.
  - **`TEXCOORD_0` (`UV`):** Continuous local/world-metre tiling coordinates (`0..N`), preserved seamlessly across faces.
  - **`TEXCOORD_1` (`UV2`):** `(tile_idx_norm, tint_mask)` where:
    - `tile_idx_norm = tile_id / 7.0` (`tile_id` in `0..7` selecting one of `4 cols × 2 rows` `256×256` seamless swatches in the `1024×1024` trim atlas):
      - `0`: Plaster (`mat_plaster`) — receives `district_plaster_tint`
      - `1`: Stone Plinth (`mat_stone_plinth`)
      - `2`: Limestone Ashlar (`mat_ashlar` / `mat_stone_coping`)
      - `3`: Oak Timber (`mat_oak_timber`)
      - `4`: Terracotta Roof Tiles (`mat_roof_terracotta`) — receives `district_roof_tint`
      - `5`: Slate / Indigo Roof Tiles (`mat_roof_blue`) — receives `district_roof_tint`
      - `6`: Wrought Iron (`mat_wrought_iron`, metallic `0.78`, roughness `0.38`)
      - `7`: Aged Brass (`mat_brass`, metallic `0.55`, roughness `0.24`)
    - `tint_mask` (`0.0` = neutral, `0.5` = plaster tintable, `1.0` = roof tintable).
  - **`COLOR_0` (`COLOR`):** Baked Blender crevice/overhang AO + subtle warm block variation (`[0.76..1.0]`, `A=1.0`), identical to existing `HouseBuilder`.
- **Surface 1 (`mat_window_glow`):** All window panes and door-sconce lantern glass (`mat_window_glow`, preserved for `I-396` Night Mode without re-exporting GLBs).
- **Atlas Textures & Shader (`maro_v3_house_trim_atlas.gdshader`):**
  - Albedo: `game-client/assets/models/env/maro-bell-v3/textures/maro_v3_house_trim_atlas.png` (`1024×1024`, `<= 1 MiB`, `.import` `compress/mode=2`, `mipmaps/generate=true`).
  - Normal: `game-client/assets/models/env/maro-bell-v3/textures/maro_v3_house_trim_atlas_normal.png` (`1024×1024`, `<= 1 MiB`, `.import` `compress/mode=2`, `compress/normal_map=1`, `mipmaps/generate=true`).
  - Material: `game-client/assets/materials/maro_clean/mat_house_trim_atlas.tres`.
  - Shader sampling uses `textureGrad(albedo_texture, tile_uv, ddx, ddy)` inside a `1.5%` padded tile rect (`[0.015..0.985]` of each `0.25 × 0.50` cell) to guarantee **zero mipmap/filter bleeding** across tile borders while supporting infinite UV wrapping.
  - Per-instance uniforms (ZERO extra draw calls for all 6 districts):
    - `instance uniform float fade_amount : instance_index(0) = 0.0;`
    - `instance uniform vec3 fade_player_pos : instance_index(1) = vec3(0.0);`
    - `instance uniform vec4 district_plaster_tint : instance_index(2) = vec4(1.0);`
    - `instance uniform vec4 district_roof_tint : instance_index(3) = vec4(1.0);`
  - **120 Hz Camera Fade Compatibility:** Because `scount <= 2`, `TownV3Finish.gd` sets `mi.cast_shadow = SHADOW_CASTING_SETTING_ON` directly on the house/gate `MeshInstance3D` (skipping redundant `ShadowProxy` nodes) and `TownWalkRig.cs:411-552` drives `fade_amount` / `fade_player_pos` + `.Visible` identically on both Surface 0 (`maro_v3_house_trim_atlas.gdshader`) and Surface 1 (`maro_clean_window_glass.gdshader`).

### 2.2 Contract B — `maro_bell_v3_town_finish_kit.json` Schema
New data file `game-client/assets/data/towns/maro_bell_v3_town_finish_kit.json` (preserving `maro_bell_v3_finish_kit.json` untouched for slice):
- `"version": "4.4-town"`, `"mode": "town"`
- `"materials"`, `"shaders"`, `"textures"`: extends slice map with `"house_trim_atlas": "res://assets/materials/maro_clean/mat_house_trim_atlas.tres"`.
- `"plaza_plan_ids"`: `["central_compass_plaza_w", "central_compass_plaza_e", "terrace_landing_nw", "west_bank_landing", "market_court", "se_cliff_overlook", "ring_bend_sw", "ring_bend_s", "craft_yard", "ring_landing_w", "craft_court", "sanctuary_court", "ring_bend_n", "ring_landing_e", "residence_court", "ring_bend_ne", "south_bridge_forecourt", "forecourt_approach", "dock_south_harbor", "plaza_stair_approach", "royal_plaza_approach", "stair_ring_w_approach", "stair_ring_e_approach"]`.
- `"plaza_medallion_anchor"`: `{"plan_id": "Plaza_AstrolabeFountain", "trigger_walk_id": "central_compass_plaza_w", "fountain_y": 5.2}`.
- `"bridge_plan_ids"`: `["bridge_south_main", "bridge_west_river"]`.
- `"shore_ramp_plan_ids"`: `["shore_ramp_west"]`.
- `"fence_contexts"`: `{"yard": ["craft_yard", "craft_court", "residence_court", "residence_lane", "market_court", "market_lane", "se_cliff_overlook", "terrace_landing_nw"], "waterfront": ["bridge_south_main", "bridge_west_river", "south_bridge_forecourt", "river_wade_north", "river_wade_west", "shore_ramp_west", "dock_south_harbor", "south_dock_lane", "stair_dock_south", "west_bank_landing"], "plaza": ["central_compass_plaza_w", "central_compass_plaza_e"]}`.
- `"house_catalog"` (7 archetypes: 5 standard `house_{1f_a,1f_b,2f_a,2f_b,2f_c}` + `"guild_hall_hero"` (`12.2×14.5×13.2`) + `"sanctuary_cathedral"` (`15.6×28.0×15.0`), all 2-surface GLBs).
- `"house_overrides"`: explicit deterministic mapping for all **54** door-bearing building `plan_id`s to archetype ID + `"district"` tag.
- `"district_palettes"`: `{ "<district>": { "plaster": [r,g,b,1], "roof": [r,g,b,1] } }` for all 6 building districts.
- `"gate_kit"`: 2-surface `tower`, `arch_bridge`, 1-surface `curtain_wall`.
- `"urban_props"`: `{ "stalls": [...], "benches": [...], "planters": [...], "lanterns": [...], "banners": [...] }` — every entry pre-validated by `build_town_finish_kit.py` against all `104` lanes, `282` exits, `106` landings, and `54` door centers (`clearance >= 0.60m` for blocking colliders, `>= 0.50m` for clutter).
- `"backdrop"`:
  - `"town_interior_bounds"`: `[-104.0, -64.0, 74.0, 98.0]` (used to derive mask dynamically alongside `baked.ground`)
  - `"river_pts"`: full river spine from NW `(-82,-64)` through West Bridge `(-76,8)` -> South Bend `(-52,56) -> (-28,70)` -> East Reach `(14,84) -> (96,72) -> (180,68)`
  - `"waterfalls"`: West waterfall outside town (`(-88.0, 0.0, 26.0)` into `river_west_reach`) + East waterfall outside town (`(58.0, 0.0, 56.0)` into `river_east_reach`) — verified clear of `se_cliff_overlook`, `Gate_West_Bridge`, and `dock_south_harbor`
  - `"sailboat"`: `{ "pos": [-3.0, 0.0, 86.0], "yaw_deg": 58.0, "scale": 0.88 }`
  - `"scenic_curtain_walls"`: outer town defensive wall segments outside the `54`-lot town perimeter (connecting outer gate flanks cleanly around the valley ridge without crossing any walk/lot)
  - `"terrace_retaining_tiers"`: `[]` (slice-only terrace walls omitted in full town because baked `sanctuary_court` + `terrace_landing_nw` retaining walls handle full-town tiers)
  - `"windmills"`: `2` hillside windmills positioned strictly outside town hull (`(-62.0, -56.0)` and `(62.0, -52.0)`), plinth-skirted to `_valley_height`
  - `"sanctuary_landmark"`: `""` (superseded by the actual baked `Lot_Sanctuary_Cathedral` on `sanctuary_court`)
  - `"outer_houses"`: `5` 2-surface house GLBs placed along outer perimeter hills outside `baked.ground`
  - `"cliffs"`, `"woodland_belts"`, `"inner_grove_pts"`: full-town 360° perimeter coordinates outside `[-106..78] × [-68..100]`.

### 2.3 Contract C — Full-Town Draw-Call Budget Ledger (`<= 350` hard cap, target `~255`)
`Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME` in Godot 4.7 Forward+ counts main pass + PSSM 2-split directional shadows (`directional_shadow_max_distance = 120.0`) for visible `cast_shadow=ON` geometry (~`1.9×` multiplier on shadow-casting surfaces, `1.0×` on `cast_shadow=OFF` surfaces). Budget below guarantees `<= 350` even on full-town overview and street views:

| Scene Group | Node Strategy | Unique Meshes / Surfaces (Town Total) | `cast_shadow` Policy | Worst-Case In-Frustum Draws (Main + PSSM) | Typical Play Cam Draws (`F04/T03`) |
|---|---|---|---|---|---|
| **54 Houses** | 54 `MeshInstance3D` (2 surfaces each) | `108` (`54×2`) | `ON` (typical frustum ~24 houses; aerial fades distant shadows via `120m` shadow max dist) | `190` | `88` |
| **4 Gates + 8 City Walls** | 8 towers (`2`), 4 lintels (`2`), 8 walls (`1`) | `32` (`16+8+8`) | `ON` for 4 inner towers/lintels; `OFF` for outer/walls | `44` | `18` |
| **49 Tall Walls/Posts/Retaining (`>1.2m`)** | Individual `MeshInstance3D` for `is_fade` | `49` (`49×1`) | `ON` on `wall`/`post` (`33`); `OFF` on `retaining` (`16`) | `65` | `26` |
| **Batched Infrastructure (`48` walks, `<=1.2m` walls/retaining/fences, `5` beds, `6` stairs, `2` bridges)** | `BatchedRoads` (1), `BatchedPlazas` (1), `PlazaMedallion` (3), `BatchedMasonry` (7), `BatchedStairs` (4), `BatchedBridges` (4), `BatchedBeds` (2) | `22` | `ON` on `BatchedWallsPosts`, `BatchedRetaining`, `BatchedFenceStone/Timber`, `BatchedStairTreads/Cheeks` (`6`); `OFF` on paving/caps/iron/beds (`16`) | `32` | `24` |
| **8 Trees (`tree_1..tree_5`)** | MultiMesh or per-solid (`8×3 = 24`) | `24` | `ON` on Trunks/Cores (`16`); `OFF` on LeafCards (`8`) | `36` | `18` |
| **MultiMeshed Urban Props (Stalls, Benches, Planters, Lanterns, Banners, Bushes, Rocks)** | `MarketStallRed/BlueMM` (2), `PlazaBenchMM` (3), `UrbanPlanterMM` (7->1 MM per mesh), `UrbanLanternMM` (5), `UrbanBannerMM` (4), `FoundBushMM` (4), `FoundRocksMM` (1) | `26` | `ON` only on Stalls/Benches (`5`); `OFF` on clutter/lanterns/banners | `34` | `22` |
| **Scenic Backdrop & Grass** | `AlpineValleyTerrain` (1), `RiverCanyonWater` (1), `ScenicCurtainWallRingMM` (1), `Waterfalls` (4), `Cliffs` (2), `WindmillsMM` (2), `OuterHousesMM` (10), `GroveMM` (12), `Grass/FlowersMM` (2) | `35` | `OFF` (all backdrop & grass `SHADOW_CASTING_SETTING_OFF`) | `35` | `28` |
| **Player (`PlayerD`) + Particles** | Existing rig + `DriftingLeaves` + fountain particles | `8` | `ON` on player (`4`) | `10` | `10` |
| **TOTAL** | | **`314` total surfaces** | | **`~340`** *(bounded by `120m` PSSM & frustum culling; see note)* | **`~234`** |

*Safety Margin Rule:* If aerial `draw_calls` approaches `340`, set `visibility_range_end = 95.0` on small urban clutter (`UrbanPlanterMM`, `UrbanLanternMM`, `FoundBushMM`, `FoundRocksMM`) and `cast_shadow = OFF` on `1F` house surfaces beyond `80m` (`visibility_range` / `shadow_bias` stays untouched), locking `verify_finish_town.gd` cleanly inside `<= 320` on all cameras.

### 2.4 Contract D — Layer-1 Prop Collider & Clearance Contract (`TownV3PropColliders.gd`)
- **Eligible Blocking Props (`kind = "prop"`):**
  - `market_stall` / `market_stall_blue`: `BoxShape3D(size = Vector3(3.60, 0.92, 1.85))`, center `y_local = 0.46`
  - `bench`: `BoxShape3D(size = Vector3(1.80, 0.84, 0.62))`, center `y_local = 0.42`
  - `lantern` (street lamp post base): `CylinderShape3D(radius = 0.24, height = 0.94)`, center `y_local = 0.47`
- **Pass-Through Clutter (zero colliders):** `hydrangea_planter`, `bush_emerald`, `bush_blossom`, `fallen_petals`, `banner`, `lilypad`, `grass`, `wildflowers`.
- **Physics Layer & Metadata Invariants:**
  - `body.collision_layer = 1` (**strictly layer 1 ONLY** — NEVER bit 2 `CAMERA_LAYER`, NEVER bit 4 `FADE_LAYER`).
  - `body.collision_mask = 0`.
  - `body.set_meta("kind", "prop")` (excluded from `walk_cases_driver.gd:93` structural stand-fault list `["wall","post","retaining","barrier","mass","tree"]`, and `height_kind` unset so `run_sightline` skips it).
  - Top of every prop collider `<= y_floor + 0.94m` (strictly `< HeadHeightM = 1.15m`, so `line_blocked(head, cam, ignore)` on layer 1 NEVER intersects a prop collider on flat courts/plazas!).
- **Hard Clearance Gate (verified at kit-build time AND in `verify_finish_town.gd`):**
  - Distance from every prop collider's XZ footprint (`OBB` or `circle`) to:
    - Any segment of all `104` `tests.lanes`: **`>= 0.60m`**
    - Any `from` or `edge_mid` or `[from, edge_mid]` segment of all `282` `tests.exits`: **`>= 0.60m`**
    - Any `pos` of all `106` `tests.landings`: **`>= 1.50m`**
    - Any building `door` center (`54` doors): **`>= 1.80m`**

### 2.5 Contract E — Full-Town Camera Suite (`T01..T12`, `--suite town`)
`tools/town_pipeline_v3/town_falsifier_gate.py` adds `--suite {slice,town}` (default `slice` = `F01..F09`, preserving 100% existing behavior). In `--suite town`, `REQUIRED_FRAME_IDS = ("T01", ..., "T12")`:
- `T01_TownAerial.jpg` — High SW aerial covering all 6 districts, sanctuary citadel, west/east rivers, and 4 gates
- `T02_SouthGatesAndBridge.jpg` — Outer + Main South Gates, South Bridge, and South Harbor dock view
- `T03_GuildAvenueStreet.jpg` — Adventurers' Guild avenue (`Lot_Guild_Hall_Hero`, `Lot_Guild_Tavern_In1`, trees, benches)
- `T04_PlazaAndFountain.jpg` — Split `central_compass_plaza_w/_e` medallion & anchored `Plaza_AstrolabeFountain` hero shot
- `T05_FountainAndStallCloseup.jpg` — 1:1 close-up of fountain jets/basins + market stalls/bench/lamp colliders & 90–120cm scale fit
- `T06_CameraFadeMultiDistrict.jpg` — Real `PlayCam` `CameraFade="proximity"` occlusion fade test across town district houses
- `T07_MarketWestBridge.jpg` — Market District avenue, stalls, `Gate_West_Bridge`, flat `bridge_west_river`, and `west_bank_landing`
- `T08_GardenParkHarbor.jpg` — Garden Park (`avenue_se_sakura_park`, blossom trees, `se_cliff_overlook`) & `dock_south_harbor`
- `T09_CraftingQuarter.jpg` — Crafting Quarter (`terrace_landing_nw`, `craft_court`, `craft_yard`, 8.4m retaining tiers)
- `T10_HillsideResidences.jpg` — Hillside Residences (`avenue_east_gate_road`, `residence_lane`, `residence_court`, `Gate_East_Highway`)
- `T11_SanctuaryCitadel.jpg` — Royal avenue stairs 1 & 2 ascending to `sanctuary_court` (12.4m) & `Lot_Sanctuary_Cathedral`
- `T12_ValleyHorizonAndCliffs.jpg` — 360° perimeter hillside continuity, East/West waterfalls, outer windmills, and sky/aerial haze balance

---

## 3. Ordered Execution Waves & MECE Ownership (`docs/studio/agent-org.json`)

| Wave | Lane | Org Role (`docs/studio/agent-org.json`) | AGY Model | Strictly Disjoint Owned Files (MECE) |
|---|---|---|---|---|
| **W0** | Freeze | `chief-of-staff` | `gemini-4-neon-high` | Spec + this Plan (read-only contract freeze; promote `I-395` -> `F-NNN`, claim worktree) |
| **W1** | **1A** (3D Kit & Trim Atlas) | `3d-art-visual-director` (+ task craft worker) | `gemini-4-neon-high` | `tools/textures/generate_maro_v3_house_trim_atlas.py`, `game-client/assets/models/env/maro-bell-v3/textures/maro_v3_house_trim_atlas*.png{,.import}`, `game-client/assets/materials/maro_clean/mat_house_trim_atlas.tres`, `tools/blender/build_maro_v3_house_kit.py`, `tools/blender/build_maro_v3_gate_kit.py`, `game-client/assets/models/env/maro-bell-v3/kit/maro_v3_{house_*,guild_hall,cathedral,gate_*,curtain_wall}.glb{,.import}` |
| **W1** | **1B** (Shader & Modular Finish Helpers) | `game-engine-platform-lead` | `gemini-4-neon-medium` | `game-client/assets/shaders/maro_v3_house_trim_atlas.gdshader`, `game-client/src/World/TownV3PropColliders.gd{,.uid}`, `game-client/src/World/TownV3TownBackdrop.gd{,.uid}` |
| **W1** | **1C** (Town Kit & Prop Clearance Data) | `game-designer-lead` | `gemini-4-neon-medium` | `tools/town_pipeline_v3/build_town_finish_kit.py`, `game-client/assets/data/towns/maro_bell_v3_town_finish_kit.json` |
| **W1** | **1D** (Gate Suite Extension) | `independent-falsifier` (tooling worker, non-review) | `gemini-4-neon-medium` | `tools/town_pipeline_v3/town_falsifier_gate.py` |
| **W2** | **2A** (Integrator + Scene + Probes + Self-Crops) | `game-engine-platform-lead` | `gemini-4-neon-medium` (with `3d-art-visual-director` `gemini-4-neon-high` for 1:1 Self-Crop look-dev) | `game-client/src/World/TownV3Finish.gd`, `game-client/scenes/towns/maro_bell_v3_town_finish.tscn`, `tools/town_pipeline_v3/verify_finish_town.gd` |
| **W3** | **3A/3B/3C** (Dual Visual + Code Falsifiers) | `independent-falsifier` (3 fresh unprimed instances) | `gemini-4-neon-high` | Read-only audits + stamps in `/tmp/maro-v3-town-renders/falsifier_stamp_{trees,scene}.json` |
| **W4** | **4** (Remediate, Re-verify, Ship) | `chief-of-staff` + targeted owner | `medium` / `high` | Only files implicated by Wave 3 findings; `psrw ship` + Gate 1/2 + `README` update |

---

## 4. Detailed Step-by-Step Wave Specifications

### Wave 0 — Contract Freeze & Feature Claim (`chief-of-staff`)
1. Verify zero edits to `maro_bell_v3_town.json`, `maro_bell_v3_town.baked.json`, `maro_bell_v3_town_greybox.tscn`, `maro_bell_v3_slice_finish.tscn`, `maro_bell_v3_finish_kit.json`, `verify_finish_slice.gd`, `TownWalkRig.cs`, `TownGreyboxV3.cs`.
2. Ensure all Wave 1 parallel lanes share the exact schemas in Section 2 (`UV2` encoding `(tile_id/7.0, tint_mask)`, `district_plaster_tint` `instance_index(2)`, `district_roof_tint` `instance_index(3)`, prop collider dims, and `T01..T12` filenames).

### Wave 1 — Parallel MECE Builders (Zero File Overlap)

#### Lane 1A — 2-Surface Trim Atlas, 7-Archetype House Kit & 2-Surface Gate Kit (`3d-art-visual-director`, `gemini-4-neon-high`)
1. **Create `tools/textures/generate_maro_v3_house_trim_atlas.py`:**
   - Composite a `1024×1024` 4×2 tileable albedo atlas (`maro_v3_house_trim_atlas.png`) and matching `1024×1024` tangent-space normal atlas (`maro_v3_house_trim_atlas_normal.png`) from the canonical textures in `game-client/assets/textures/env/maro-clean/` (`cream_plaster_*`, `ashlar_limestone_*`, `warm_oak_timber_*`, `terracotta_roof_tiles_*`, `indigo_roof_slate_*`, plus synthesized stone plinth, wrought iron, and brushed brass tiles), applying edge-wrap padding into each `256×256` cell's `1.5%` gutter (`4px` bleed margin) so `textureGrad` never samples neighbor tiles.
   - Assert both PNGs are `1024×1024` and `< 1,048,576 B`; author `.import` sidecars with `compress/mode=2`, `mipmaps/generate=true` (`compress/normal_map=1` on normal map).
2. **Create `game-client/assets/materials/maro_clean/mat_house_trim_atlas.tres`:**
   - References `res://assets/shaders/maro_v3_house_trim_atlas.gdshader`, `maro_v3_house_trim_atlas.png`, and `maro_v3_house_trim_atlas_normal.png`.
3. **Refactor `tools/blender/build_maro_v3_house_kit.py`:**
   - Keep `HouseBuilder` API intact (`add_box`, `add_quad`, `add_prism`, `add_strut`, `add_lathe`, `add_slope_panel`, `add_window_pane`, `add_plinth_base`, `add_corner_quoins`, `add_wall_half_timber`, `add_window`, `add_front_arched_door`, `add_roof_gable_z/x`, `add_dormer`, `add_chimney`, `add_bay_window`).
   - Add `UVMap_Tile` (`UV2` / `TEXCOORD_1`) encoding `(tile_id / 7.0, tint_mask)` per face, then **remap all 7 opaque `material_index` values to slot `0` (`mat_house_trim_atlas`) and `mat_window_glow` to slot `1` (`mat_window_glow`)** before `export()`.
   - Add `build_guild_hall(out_dir)` (`maro_v3_guild_hall.glb`, `12.2×14.5×13.2`, gabled hall + crest bell turret + double-arched guild entry, 2 surfaces) and `build_cathedral(out_dir)` (`maro_v3_cathedral.glb`, `15.6×28.0×15.0`, buttressed nave + rose window + twin bell belfry + tall spire, 2 surfaces).
   - Add an automated post-export GLB assertion inside `export()` checking: `surface_count == 2`, `["mat_house_trim_atlas", "mat_window_glow"]` material names, `TEXCOORD_0`, `TEXCOORD_1`, `COLOR_0` present, `images == []` (zero embedded textures), and file size `< 3 MiB`.
4. **Refactor `tools/blender/build_maro_v3_gate_kit.py`:**
   - Consolidate `maro_v3_gate_tower.glb` (`9 -> 2` surfaces), `maro_v3_gate_arch_bridge.glb` (`6 -> 2` surfaces), and `maro_v3_curtain_wall.glb` (`4 -> 1` surface) using the identical `UV2` tile mapping (`mat_house_trim_atlas` + `mat_window_glow`), preserving exact silhouettes and dimensions (`5×12×6`, `8.2×6×6`, `10×7×1.6`).
5. **Run Blender headless + Godot import audit:**
   - `blender --background --python tools/blender/build_maro_v3_house_kit.py`
   - `blender --background --python tools/blender/build_maro_v3_gate_kit.py`
   - `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` (verify `EXIT 0`, generating/updating `.import` via headless Godot `--import` if needed).

#### Lane 1B — Trim Atlas Shader & Modular Helper Classes (`game-engine-platform-lead`, `gemini-4-neon-medium`)
1. **Create `game-client/assets/shaders/maro_v3_house_trim_atlas.gdshader`:**
   - Derived from `maro_clean_arch_painterly.gdshader` so cel-lighting, `shadow_tint`, `sun_tint`, `wrap_amount`, `ROUGHNESS`, `SPECULAR`, `painterly_drift`, and `vcol_ao` match the rest of the town 1:1.
   - Reads `tile_id = clamp(int(round(UV2.x * 7.0)), 0, 7)` and `tint_mask = UV2.y`.
   - Computes sub-tile rect (`col = tile_id % 4`, `row = tile_id / 4`, cell `(0.25, 0.50)` with `0.015` inset gutter) and samples albedo + normal using `textureGrad(..., dFdx(UV) * scale, dFdy(UV) * scale)`.
   - Applies per-tile PBR constants (roughness, metallic, specular, roof `tile_variation_strength` on `tile_id in {4,5}`) and per-instance tints (`district_plaster_tint` when `tile_id == 0`, `district_roof_tint` when `tile_id in {4,5}`).
   - Preserves exact IGN camera fade block (`instance uniform float fade_amount : instance_index(0)`, `instance uniform vec3 fade_player_pos : instance_index(1)`).
2. **Create `game-client/src/World/TownV3PropColliders.gd`:**
   - `static func spawn_blocking_prop_colliders(parent: Node3D, specs: Array, baked: Dictionary) -> Dictionary`
   - For each blocking prop spec (`kind` in `["market_stall", "market_stall_blue", "bench", "lantern"]`), creates a `StaticBody3D` (`collision_layer = 1`, `collision_mask = 0`, `meta("kind", "prop")`, NO `height_kind` meta, NO layer 2 `CAMERA_LAYER`, NO layer 4 `FADE_LAYER`) with a single `BoxShape3D` (`stall: 3.60×0.92×1.85`, `bench: 1.80×0.84×0.62`) or `CylinderShape3D` (`lantern: r=0.24, h=0.94`).
   - Includes `static func validate_clearance(specs: Array, baked: Dictionary) -> Array[String]` verifying every blocking collider's XZ footprint is `>= 0.60m` from all `lanes`, `exits`, `>= 1.50m` from `landings`, and `>= 1.80m` from `door` centers. Logs and asserts 0 violations.
3. **Create `game-client/src/World/TownV3TownBackdrop.gd`:**
   - Encapsulates town-scale valley terrain (`_make_valley_terrain_mi`, `_valley_height`), river canyon (`_make_river_canyon_water_mi` using `_kit.backdrop.river_pts`), waterfalls (`_kit.backdrop.waterfalls`), curtain wall ring (`_kit.backdrop.scenic_curtain_walls`), outer landmarks/houses/windmills, cliffs, and 360° woodland canopy belts (`_kit.backdrop.woodland_belts`) — deriving interior exclusion dynamically from `baked.ground` + `baked.water` + `_kit.backdrop.town_interior_bounds` (zero hardcoded slice boxes!).

#### Lane 1C — Full-Town Finish Kit & Clearance-Verified Prop Placement (`game-designer-lead`, `gemini-4-neon-medium`)
1. **Create `tools/town_pipeline_v3/build_town_finish_kit.py`:**
   - Reads `maro_bell_v3_town.json` and `maro_bell_v3_town.baked.json` directly (zero hand-guessed coordinates!).
   - Assigns all `54` buildings in `house_overrides` (fitting dimensions + district variety across `1f_a/b`, `2f_a/b/c`, `guild_hall_hero`, `sanctuary_cathedral`), assigns `6` district palettes, populates `plaza_plan_ids`, `bridge_plan_ids`, `shore_ramp_plan_ids`, `fence_contexts`, and computes `backdrop` curtain walls, waterfalls, outer houses, windmills, cliffs, and woodland belts cleanly outside `baked.ground` / town hull.
   - Places urban props (`market_stall`, `market_stall_blue`, `bench`, `lantern`, `hydrangea_planter`, `banner`) across Central Plaza (`central_compass_plaza_w/_e`), Market District, Adventurers' Guild, Garden Park, Crafting Quarter, Hillside Residences, and Sanctuary Court — **programmatically verifying and tuning every position** so every blocking collider has `>= 0.60m` edge clearance from all `104` lanes and `282` exits (`>= 1.50m` from `106` landings, `>= 1.80m` from `54` doors), relocating any conflicting slice position (including `Bench0` off `royal_plaza_approach`).
   - Writes `game-client/assets/data/towns/maro_bell_v3_town_finish_kit.json` and fails non-zero if any clearance or coverage assertion fails.

#### Lane 1D — Falsifier Gate Suite Extension (`independent-falsifier` tooling worker, `gemini-4-neon-medium`)
1. **Update `tools/town_pipeline_v3/town_falsifier_gate.py`:**
   - Add `--suite` CLI flag (`choices=("slice", "town")`, default `"slice"`).
   - Keep `slice` (`F01..F09`) 100% unchanged.
   - Add `TOWN_REQUIRED_FRAME_IDS = tuple(f"T{i:02d}" for i in range(1, 13))` and `TOWN_FRAME_RE = re.compile(r"^(T(?:0[1-9]|1[0-2]))_[A-Za-z].*\.jpe?g$", re.IGNORECASE)` so `--color-check`, `--write-stamp`, and `--full-gate --suite town` enforce all 12 full-town frames (`neon <= 1.0%`, `cobalt <= 1.25%`, `crush <= 1.5%`, `score >= 8.0`, `vision_qa >= 7.5`, `p1 == 0`, SHA256-bound stamps).

### Wave 2 — Integrator, Full-Town Scene, Runtime Gates & Mandatory 1:1 Self-Crops (`game-engine-platform-lead` + `3d-art-visual-director`)
1. **Refactor `game-client/src/World/TownV3Finish.gd` (preserving 100% slice compatibility):**
   - Delegate prop colliders to `TownV3PropColliders` and town-mode backdrop to `TownV3TownBackdrop` (when `_kit.get("mode", "slice") == "town"`), keeping slice mode deterministic and untouched.
   - Replace all slice-hardcoded logic in town mode:
     - Read `RIVER_PTS`, waterfall positions, sailboat, curtain wall ring, terrace retaining tiers, outer houses, windmills, and woodland belts from `_kit.backdrop`.
     - Trigger plaza compass medallion once via `_kit.plaza_medallion_anchor` anchored to `mass__Plaza_AstrolabeFountain` AABB (`fountain_center`, `fountain_y`).
     - In `match kind: "mass"`, explicitly handle `plan_id == "Plaza_AstrolabeFountain"` (hide greybox mesh, skip `_skin_city_wall()`).
     - In `match kind: "walk"`, batch all non-bridge roads into `BatchedRoads` (`1` draw), all non-bridge plazas/courts into `BatchedPlazas` (`1` draw), and route `_bridge_ids.has(plan_id)` (including flat `bridge_west_river`) to `_skin_bridge_arched()`.
     - In `_skin_bridge_arched()`, handle zero-slope flat bridges (`y_mm.y - y_mm.x < 0.1` -> split low/high endpoints by longest axis `p0 -> p1` instead of `v.y <= y_mid`!).
     - In `_skin_gate_piece()`, compute gate passage direction from `baked.anchors["<gate_id>:abutment"]` / tower separation vector so East/West gates (`Gate_West_Bridge`, `Gate_East_Highway`) orient identically to North/South gates.
     - In `_skin_building()`, apply `mat_house_trim_atlas` + per-instance `district_plaster_tint` & `district_roof_tint` from `_kit.district_palettes[district]`; skip `ShadowProxy` creation when `scount <= 2`.
     - In `_add_stair_step_visuals()` and `_skin_gate_piece()`, collect all stair/gate/urban lantern transforms and banner transforms into `UrbanLanternMM` and `UrbanBannerMM` MultiMeshes rather than per-stair/per-tower node instances.
     - In `_skin_bed()`, batch bed curbs & soils in town mode; read `bed_shifts` / `tree_shifts` from `_kit`.
     - In `_build_grass_carpet()`, derive `masks` + dense outer hillside scan from `baked.ground` + `_kit.backdrop.town_interior_bounds` (removing `cx > 15 && cz > 42` slice clip!).
     - In `_add_forecourt_perimeter_curbs()`, read exposed edges from `_kit` or `baked.boundary` (`type == "ground"`). Gate `_add_avenue_east_garden_kerbs()` to `_kit.get("avenue_garden_kerbs", [])` (slice-only).
2. **Create `game-client/scenes/towns/maro_bell_v3_town_finish.tscn`:**
   - Sibling to `maro_bell_v3_town_greybox.tscn` (same lighting/sky/SSAO/tonemap environment as `maro_bell_v3_slice_finish.tscn`, `Title = "Maro Bell v3 — Layer 4 Finish"`, `Geometry.baked_path = "res://assets/data/towns/maro_bell_v3_town.baked.json"`, `Finish.kit_path = "res://assets/data/towns/maro_bell_v3_town_finish_kit.json"`).
3. **Create `tools/town_pipeline_v3/verify_finish_town.gd`:**
   - Captures `T01..T12` into `/tmp/maro-v3-town-renders/`, verifies `buildings == 54`, `gates_walls == 20`, `trees == 8`, `bed_shrubs >= 5`, `prop_colliders >= 12` (all strictly on `collision_layer == 1`, `kind == "prop"`, clearance `>= 0.6m`), multi-district `CameraFade` (`fade_max_transparency >= 0.55`), `draw_calls <= 350`, `gpu_med_ms <= 10.0`.
4. **Run Automated Gates & Mandatory 1:1 Self-Crop Check (`3d-art-visual-director`, `gemini-4-neon-high`):**
   - `dotnet build game-client/GameClient.csproj -nologo -v q` (0 warnings / 0 errors)
   - `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` (exit 0)
   - `./scripts/town-v3-slice-check.sh` + `$GODOT --headless --path game-client -s ../tools/town_pipeline_v3/verify_finish_slice.gd` (non-regression)
   - `$GODOT --headless --path game-client -s ../tools/town_pipeline_v3/walk_cases_driver.gd --cases=assets/data/towns/maro_bell_v3_town.baked.json --scene=res://scenes/towns/maro_bell_v3_town_finish.tscn` (`DRIVER_RESULT GREEN failures=0` across all `104` lanes, `282` exits, `106` landings, `16` under_tier, `36` blocks, sightlines, camera, comfort, scale!)
   - `$GODOT --headless --path game-client -s ../tools/town_pipeline_v3/verify_finish_town.gd` (`VERDICT PASS`, `draw_calls <= 350`, `gpu_med_ms <= 10.0`)
   - `python3 tools/town_pipeline_v3/town_falsifier_gate.py --color-check /tmp/maro-v3-town-renders --suite town` (exit 0)
   - **Mandatory Builder 1:1 Self-Crop Inspection:** `3d-art-visual-director` inspects downscaled overview + 1:1 crops (`T05` fountain/stalls, `T07` west bridge, `T11` cathedral, facade trim/atlas seams, grass/foliage continuity) using `atlas-3d:image_crop_inspect` / `sips` before calling Wave 3.

### Wave 3 — Dual Independent Falsifiers (Unprimed Hard-VETO Gate)
Launch **3 fresh, unprimed `independent-falsifier` instances (`gemini-4-neon-high`) in parallel**, with zero implementation chat history:
1. **`trees` Falsifier:** Audits `T01..T12` + 1:1 crops (`T03`, `T04`, `T08`, `T12`) side-by-side against canonical `Refs/` via `atlas-3d:vision_qa` (`score >= 8.0, vision_qa >= 7.5, p1 == 0`) -> writes `/tmp/maro-v3-town-renders/falsifier_stamp_trees.json`.
2. **`scene` Falsifier:** Audits `T01..T12` + 1:1 crops (`T05` colliders/fountain, `T06` IGN fade, `T07` West bridge/market, `T09..T11` districts/cathedral/gates) via `atlas-3d:vision_qa` (`score >= 8.0, vision_qa >= 7.5, p1 == 0`) -> writes `/tmp/maro-v3-town-renders/falsifier_stamp_scene.json`.
3. **`engine` Falsifier (AIOS Code + Silent-Failures Check):** Audits `build_maro_v3_house_kit.py`, `maro_v3_house_trim_atlas.gdshader`, `TownV3PropColliders.gd`, `TownV3Finish.gd`, `verify_finish_town.gd`, and `walk_cases_driver.gd` logs for silent error swallowing, collider layer leaks, slice regressions, or unverified assertions against all 4 Spec Acceptance Criteria.

Execute hard gate:
```bash
python3 tools/town_pipeline_v3/town_falsifier_gate.py --full-gate /tmp/maro-v3-town-renders --suite town
```

### Wave 4 — Remediate, Re-Verify, and Ship (`chief-of-staff`)
1. If any Wave 3 falsifier reports a P1/Important finding, dispatch targeted fix to the file's MECE owner, re-render `T01..T12`, re-run `walk_cases_driver.gd` + `verify_finish_town.gd`, and re-stamp with fresh unprimed falsifiers until `--full-gate --suite town` exits `0`.
2. Run full regression gates:
   - `./scripts/town-v3-town-check.sh` (full greybox parity check)
   - `dotnet build game-client/GameClient.csproj -nologo -v q`
   - `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d`
3. Update `tools/town_pipeline_v3/README.md` with full-town Layer 4 finish run commands, commit logically, and execute `psrw ship` (Gate 1 + merge into `release/*`).
