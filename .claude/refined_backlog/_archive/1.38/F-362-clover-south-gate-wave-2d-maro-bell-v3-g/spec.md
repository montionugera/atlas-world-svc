---
title: "Clover South Gate Wave 2D: Maro Bell v3 Genshin renderer overhaul"
id: F-362
from_idea: I-449
status: refined
---

# Wave 2D Pre-Build Spec & Coding Brief (`I-449 -> F-362`, Audy §4 Preflight Patched)

**Task ID:** `TASK-ATLASWORLD-CLOVER-SOUTH-GATE-W2D`
**Target Repo:** `/Users/pasitnusso/workspace/repos/atlas-world-svc` (`release/1.38`, HEAD `2a212304`, via `psrw` claimed worktree `F-362`)
**Execution Lane:** AGY Overflow (`herdr --session openbot`, `--kind agy`, Gemini 4 Neon, NO `/teamwork`, NO `xhigh` — explicitly approved by Owner 2026-12-08 to preserve ~8% Claude CLI weekly quota for `F-315`/`F-317`)
**Audy §4 Preflight:** `CONDITIONAL GO` (`msg 93edcab1`) — ALL 6 P0/P1 findings patched inline below.
**Budget:** `$0` (100% repo-owned shaders & Blender Clean Kit GLBs already committed in `release/1.38`)

---

## 1. Problem Statement & Owner Standing Rule (2026-12-08)

Owner rejected the Wave 2C-1B renders of `clover-south-gate` (**"ไม่สวยเลยอะ"**) and established a **standing rule across ALL Atlas World 3D/environment/town/hunting-zone sessions**:
- **Canonical Reference Pack (MUST READ FIRST):** `/Users/pasitnusso/workspace/agentic-vault/02_Projects/PROJ-atlas-world/Refs/` (`README.md`, `01-genshin-trees-and-foliage-ref.md`, `02-genshin-environment-details-ref.md`, `03-genshin-video-motion-refs.md`, `04-maro-bell-v3-production-concept-pack-ref.md`).
- **Root Cause Verified in Code:** `PlaytestSandboxRoot.cs`, `TerrainElevation.cs`, `DayNightCycleController.cs`, and `MapChunkStreamer.cs` (the hunting-zone renderer) never wired ANY of the Genshin Mondstadt / Maro Bell v3 stack already committed in `release/1.38`. Consequently, `clover-south-gate` rendered with:
  1. Legacy blocky square-grid terrain (`stylized_grass_floor.gdshader`) with zero 3D grass blades.
  2. Flat `ProceduralSkyMaterial` gradient with zero clouds and an empty horizon void.
  3. Flat opaque cyan `StandardMaterial3D` planes for `water_basin` and `GreatLakeWater` with blocky square-box rims.
  4. Legacy `f221` placeholder props (`env:maro-broadleaf-tree-*` pole trunks, rectangular plank bridge slab, twin blue-roof gate booths) instead of the Genshin-grade `maro-bell-v3/kit/` GLBs + `maro_v3_foliage_tree.gdshader`.

---

## 2. Exact File Ownership & Hard Technical Contracts (Audy P0/P1 Locked)

- **Primary Lane (`godot-client` ONLY):** `game-client/src/World/**` ONLY (zero edits to `CLAUDE.md`, `.claude/rules/**`, `content/**`, `manifest.json`, or `assets/shaders/*.gdshader`!).
- **HARD SCOPE GATE (Audy P0 #1):**
  - Gate ALL V3 Genshin hunting-zone upgrades strictly on `doc?.MapId == "clover-south-gate"` (NEVER `skyPreset == "golden_alpine_meadow"` — 30+ other maps including `freja-south-gate.json` and `maro-bell-v2.json` share that preset!).
  - When `LoadMap(...)` / `ToggleMap()` switches AWAY from `clover-south-gate` to another map, cleanly restore the original `FloorMesh` material, original `ProceduralSkyMaterial`, and dispose any Clover V3 grass/horizon/landmark nodes so ZERO leakage occurs onto other maps.

### 2.1 Terrain Splat (`TerrainElevation.cs` + `PlaytestSandboxRoot.cs`)
- Bake 4-channel RGBA splat weights into `TerrainElevation.BuildTerrainMesh(...)` vertex colors when `doc?.MapId == "clover-south-gate"`:
  - `R` = warm sunlit cobblestone/gravel path along `doc.Routes` (organic FBM/jittered edge, smooth feather transition).
  - `G` = lush Genshin olive-gold meadow grass (default dominant channel).
  - `B` = triplanar stratified sandstone / mossy hillside rock outcrop on steep slopes (`slopeDeg > 20°` or terrace walls).
  - `A` = wet riverbank pebbles / golden sand shore around `water_basin` perimeter and NW Great Lake shoreline (`x <= -32`, `z <= -10` near water edge).
- Preserve 100% exact barycentric CPU/GPU terrain elevation parity (`<= 0.0001 m`).
- In `PlaytestSandboxRoot.cs`, mount `res://assets/shaders/maro_v3_terrain_splat.gdshader` on `FloorMesh` for `clover-south-gate` (caching original floor material for clean restore on map switch).

### 2.2 3D Genshin Grass Carpet & Wildflowers (`HuntingZoneV3Lookdev.cs` + `MapChunkStreamer.cs`)
- Spawn a GPU-instanced `MultiMeshInstance3D` grass carpet (`14,000–18,000` curved multi-blade grass tufts + `~1,800` clover/warm wildflowers) using `res://assets/shaders/maro_v3_genshin_grass.gdshader` synced 1:1 with `maro_v3_terrain_splat.gdshader` (same olive-gold palette + sweeping cloud shadows + wind waves — reference `MaroBellTown.cs:840-980` and `Refs/02-genshin-environment-details-ref.md`).
- Strictly exclude grass from: `doc.Routes` road widths (with organic feathered margin), `water_basin` interiors, `GreatLakeWater`, and structure/prop footprints (`margin >= 0.35 m`). Ground every blade tuft to `TerrainElevation.SampleBaseTerrainHeight`.
- **Audy P1 #5 (`actor_pos` trap):** Update `actor_pos` uniform from the real player avatar position during gameplay, and explicitly set `actor_pos = new Vector3(9999f, 0f, 9999f)` during headless `CloverSouthGateVerify` probes so the shader's hardcoded default `(4.2, 5.2, -1.5)` never punches a fake bald circle in the meadow!

### 2.3 Stylized Genshin Sky, Distant Horizon Mountains & Lighting (`DayNightCycleController.cs` + `PlaytestSandboxRoot.cs`)
- In `DayNightCycleController.cs`, when `mapId == "clover-south-gate"`, mount `res://assets/shaders/maro_sky_clouds.gdshader` on `WorldEnvironment.Environment.Sky.SkyMaterial` (crisp azure zenith, luminous horizon, volumetric drifting sunlit clouds, golden sun halo — reference `MaroBellVerify.M7.cs` & `Refs/03-genshin-video-motion-refs.md`), caching the original `ProceduralSkyMaterial` and restoring it cleanly when switching to any other map!
- In `PlaytestSandboxRoot.cs`, spawn a stylized distant mountain/rolling-hills horizon backdrop ring outside playable map bounds (`r ~ 125–240 m`), shaded to blend smoothly into `maro_v3_terrain_splat` `aerial_haze_color` / `valley_mist_color` so eye-level cameras (`02`, `04`, `05`) NEVER stare into an empty void!
- Tune `WorldEnvironment` for `clover-south-gate` (Filmic/ACES warm daylight, crisp directional sun shadow softness, subtle SSAO + gentle bloom matching `MaroBellV3Verify.cs`), restoring previous environment values on map switch.

### 2.4 Real Translucent Depth-Ramped Water & Organic Stone Shorelines (`MapChunkStreamer.cs`)
- **NEVER edit `maro_v3_river.gdshader` (shared read-only shader!).** Drive it exclusively via `ShaderMaterial.SetShaderParameter(...)`:
  - **Audy P1 #4a (L3 `water_basin` foam trap):** Currently `BasinFloor` is only `0.045 m` below `WaterSurface`, while default `foam_depth_m = 0.45 m` (which would turn the entire L3 Dew Basin solid white foam!). Fix BOTH sides: visually recess `BasinFloor` to `0.70–0.85 m` below `WaterSurface` (keeping collision/walkability safe) AND set `foam_depth_m = 0.14f`, `deep_depth_m = 1.60f`, `water_mode = 1` (calm turquoise-cerulean spring basin) on the basin's `ShaderMaterial` so clear shallow turquoise edges transition smoothly into cerulean depth with crisp subtle rim foam!
  - **Audy P1 #4b (NW `GreatLakeWater` hard-edge trap):** `maro_v3_river.gdshader` ignores vertex-color alpha (`COLOR.a`). Tuck the inner SE/E/S edges of `GreatLakeWater` smoothly underneath the real sloped terrain shoreline (`TerrainElevation` bank + Channel `A` shore sand/pebbles + mossy boulders/reeds along the waterline), and extend the outer NW horizon edge seamlessly to meet the distant horizon mountain ring so ZERO hard geometric water-sheet edges appear in Shot `05` or Shot `01`!
  - Replace the uniform boxy square blocks around `water_basin` rim with varied, beveled, mossy stone curb masonry + natural shoreline boulders & reeds (`maro_v2_stone_cobble.gdshader` / `maro_wet_bank.gdshader`).

### 2.5 Maro Bell v3 Genshin Foliage & Stonework Kit Integration (`HuntingZoneV3Lookdev.cs` + `MapChunkStreamer.cs`)
- **HARD AABB & `minY` NORMALIZATION LAW (Audy P0 #2 — NEVER USE RAW `prop.scale` ON V3 KIT GLBs!):**
  Every `res://assets/models/env/maro-bell-v3/kit/*.glb` has large authoring dimensions and negative `minY` pivots:
  - `maro_v3_gate_tower.glb`: `23.67 m` tall, `minY = -5.5 m`
  - `maro_v3_gate_arch_bridge.glb`: `9.35 × 11.65 × 6.82 m`, `minY = -4.47 m`
  - `maro_curved_stone_bridge.glb`: **`36.4 m` long × `10.37 m` tall**, `minY = -1.2 m`
  - `maro_hero_tree_meshy.glb`: `12.18 m` wide, `minY = -0.6 m`
  - `maro_harbor_quay_dock.glb`: `11.0 × 4.7 × 10.6 m`
  Therefore, build a reusable `NormalizeAndGroundKitInstance(Node3D root, Vector3 targetMeters)` helper in `HuntingZoneV3Lookdev.cs` that computes the true merged mesh `Aabb`, scales cleanly to target world dimensions (preserving aspect or matching target span/width/height without crushing), and offsets the child by `-aabb.Position.Y * scaleY` so its exact visual base sits flush at `y = 0` (`|ΔY| <= 0.02 m` on `TerrainElevation.SampleBaseTerrainHeight`)!
- **Audy P1 #5 (Foliage shader — canopy ONLY, never trunks!):**
  - `maro_hero_tree_*.glb` contains `2` meshes (bark trunk + leaf canopy). Apply `res://assets/shaders/maro_v3_foliage_tree.gdshader` **ONLY** to foliage/canopy meshes (detecting by mesh/material name or leaf texture, NEVER bark/trunk/wood), forwarding each canopy mesh's existing `albedo_texture` into `albedo_texture` uniform (`Refs/01-genshin-trees-and-foliage-ref.md`).
- **Asset Upgrades for `clover-south-gate` (Zero Collider / Prop-ID Regression — Audy P0 #3):**
  - Trees (`env:maro-broadleaf-tree-a/b`, `env:maro-apricot-tree-a/b`) -> normalized `maro_hero_tree_emerald.glb`, `maro_hero_tree_blossom.glb`, `maro_hero_tree_meshy.glb` (target heights `6.5–10.5 m` with deterministic seeded yaw/scale/tint variety: emerald, sunlit olive, warm apricot-gold, pale blossom — zero identical clones!).
  - Bushes (`env:maro-bush-a/b/c`) -> normalized sub-meshes from `maro_v3_volumetric_bushes.glb` (target `1.1–2.0 m`) with `maro_v3_foliage_tree.gdshader`.
  - **L1 South Gate (`l1_gate_pier_w` / `l1_gate_pier_e` — Audy P0 #3):** Upgrade the pier visuals (`maro_v3_gate_tower.glb` normalized to `<= 8.5 m` tall) AND spawn a dedicated visual-only `maro_v3_gate_arch_bridge.glb` overhead arch spanning between `l1_gate_pier_w` and `l1_gate_pier_e` (`height <= 9.5–10.5 m` cap so it frames Shot `02` cleanly WITHOUT towering over L2 Kiln Mill; clear road opening `>= 6.0 m` wide × `>= 4.5 m` tall!) + flanking `maro_v3_banner_pole.glb` & `old_lantern.glb`, placed as a dedicated landmark node OUTSIDE chunk prop IDs so `CloverSouthGateVerify` prop checks remain 100% intact!
  - **L3 Stone Arch Bridge (`l3_stone_arch_bridge`):** Replace the blocky wooden-plank visual with normalized `maro_curved_stone_bridge.glb` (target span `9–11 m`, width `3.6–4.0 m`, arch height `<= 2.2 m`) spanning cleanly across `l3_dew_basin_water` with flush approach ramps (`|ΔY| <= 0.05 m`) and clear walkway `>= 3.2 m` (NO plank slab covering the pool!).
  - **L4 NW Lake Lookout Pier (visual-only landmark node OUTSIDE chunk prop IDs — Audy P0 #3):** Spawn a normalized `maro_harbor_quay_dock.glb` (target `~6.5 × 2.4 × 5.5 m`) seated cleanly into the NW shoreline & translucent `GreatLakeWater` near the L4 overlook framing Shot `05` (keeping all `doc.Routes` and `staticObstacles` untouched!).
  - Keep ALL existing `staticObstacles`, route clearances, and `content/maps/clover-south-gate.json` untouched.

### 2.6 Verification Harness (`CloverSouthGateVerify.cs`)
- Update `CloverSouthGateVerify.CheckSky()` to accept `ShaderMaterial` (`maro_sky_clouds.gdshader`) and validate its azure/cloud uniforms (Audy P1 #5).
- Add hard FAIL assertions for: `v3_shaders_active=true`, `grass_instances>=12000`, `sky_shader=maro_sky_clouds`, `water_shader=maro_v3_river`, `basin_delta<=0.10m`, `actor_pos` parked at `(9999,0,9999)` during probe, zero authored-Y drift, `draw_calls <= 350`.
- Render all 5 cameras (`01` Aerial, `02` L1 Arrival Eye, `03` L2 Kiln Terrace, `04` L3 Aqueduct & Dew-Basin, `05` L4 NW Lake Overlook) to `/Users/pasitnusso/OpenBot/Shared/reviews/hunting-zone-clover-south-gate/wave2d-godot/01..05-*.png`.

---

## 3. Hard Acceptance & Verification Gates (Audy P0 #3 Exact Commands)

1. **Build & Static Gates:**
   - `dotnet build game-client/GameClient.csproj` (`0` errors).
   - `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` (PASS).
   - `node scripts/check_content.mjs` (`0` route overlaps, `0` waivers on `clover-south-gate`).
   - Delete untracked `game-client/src/World/PropPbrCalibrator.gd.uid` if regenerated by Godot.
   - `python3 ~/.claude/skills/wave-team/scripts/validate_org.py --org .claude/team-org.json --lane godot-client --base release/1.38` (PASS — `game-client/**` ONLY).
2. **Real-GPU Forward+ Metal Render (`/Users/pasitnusso/.local/bin/godot-bg` ONLY):**
   - Run `/Users/pasitnusso/.local/bin/godot-bg` (NEVER raw `Godot`) with `ATLAS_VERIFY_CLOVER_SOUTH_GATE=1` writing 5 fresh PNGs to `/Users/pasitnusso/OpenBot/Shared/reviews/hunting-zone-clover-south-gate/wave2d-godot/01..05-*.png` (`--quit-after 60000`).
3. **Unprimed Cold Independent Visual QA (`>= 8.0 / 10` — Zero Delta Inflation):**
   - Run `atlas-3d` MCP `codex_qa` / `vision_qa` (`rubric="env"`, unprimed open defect scan) comparing `wave2d-godot/01..05-*.png` side-by-side against:
     - `/Users/pasitnusso/OpenBot/Shared/reviews/hunting-zone-clover-south-gate/01-clover-south-gate-master-aerial.png`
     - `/Users/pasitnusso/workspace/agentic-vault/02_Projects/PROJ-atlas-world/Refs/assets/genshin-fragrant-cedar.jpg` & `genshin-cuihua.jpg`
   - Must pass **Technical `>= 8.0/10` AND Stylized Craft/Concept Match `>= 8.0/10`** with ZERO blocky grid terrain, ZERO flat gradient sky, ZERO solid white-foam basin or opaque flat-cyan water, ZERO hard lake sheet edges, ZERO pole trees, ZERO oversized/floating kit GLBs.
   - Iterate up to 2 polish rounds inside the worktree until cold visual QA passes `>= 8.0/10` AND visually inspect your own rendered PNGs before reporting done!
4. **Gate 1 / Pre-Ship (DO NOT `psrw ship` YET — Leave Clean Commit on `feat/F-362` for Audy §4 Dual Audit):**
   - Run `./scripts/precheck.sh --no-install` (with `PSRW_GATE_SLOTS` UNSET!) so Gate 1 passes green.
   - Commit cleanly on `feat/F-362` (with `Co-authored-by: OpenBot <335604065+openbotgit[bot]@users.noreply.github.com>`) and stop cleanly for Gina -> Audy §4 Dual Audit + integrator `.claude/rules/3d-env-town.md` / `CLAUDE.md` commit -> `psrw ship --no-deploy` (GitHub Actions fallback: local Gate 1/2 + `gh pr merge --squash --admin` if needed).

## Acceptance Criteria
- [ ] Strictly gated on `doc?.MapId == "clover-south-gate"` (never `skyPreset`); restores original `FloorMesh` material, `ProceduralSkyMaterial`, and `WorldEnvironment` on map switch (`ToggleMap()`).
- [ ] `TerrainElevation.BuildTerrainMesh` bakes 4-channel RGBA splat weights (`R=cobble road`, `G=meadow grass`, `B=cliff rock`, `A=wet shore`) and `FloorMesh` mounts `maro_v3_terrain_splat.gdshader` with exact CPU/GPU height parity (`<= 0.0001 m`).
- [ ] GPU-instanced `maro_v3_genshin_grass.gdshader` 3D grass carpet (`>= 12,000` blades + wildflowers) grounded cleanly, excluding roads/water/footprints, with `actor_pos` tracked live and parked at `(9999,0,9999)` during headless verify.
- [ ] `DayNightCycleController` mounts `maro_sky_clouds.gdshader` + distant horizon hill/mountain backdrop ring matched to `aerial_haze_color`.
- [ ] `water_basin` and `GreatLakeWater` mount read-only `maro_v3_river.gdshader` with depressed `BasinFloor` (`0.70–0.85 m`) + `foam_depth_m = 0.14` (zero solid-white-foam basin, zero hard square lake edges) + mossy stone curb/boulder shoreline.
- [ ] `maro-bell-v3/kit/` GLBs normalized via merged mesh AABB & `-minY` grounding (`maro_hero_tree_emerald/blossom/meshy`, `maro_v3_volumetric_bushes`, `maro_curved_stone_bridge` span `9–11 m` width `3.6–4.0 m` height `<= 2.2 m`, `maro_v3_gate_arch_bridge` cap `<= 10.5 m` with `>= 6.0 m` road clearance, `maro_harbor_quay_dock`), applying `maro_v3_foliage_tree.gdshader` ONLY to leaf canopies (never trunks) while preserving all colliders and prop IDs.
- [ ] `dotnet build game-client/GameClient.csproj`, `audit_godot_imports.py --strict-3d`, `node scripts/check_content.mjs`, `validate_org.py --lane godot-client`, `/Users/pasitnusso/.local/bin/godot-bg` 5-camera render, unprimed cold visual QA `>= 8.0/10`, and `./scripts/precheck.sh --no-install` all PASS.
