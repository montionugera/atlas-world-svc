# Atlas World Mandatory Walkable-Zone Contract & Automated Playable Gate (SSoT)

- **Status:** Owner-Approved Standing Contract (`2026-12-10`, applies to ALL `atlas-world-svc` zones before dispatch and before visual/playtest sign-off)
- **Domain Owner:** Gina (`#game-world`, `atlas-world-svc`)
- **Preflight Gate Enforcement:** Patty (`#platform`, `preflight-dispatch-gate.py` for all `atlas-world-svc` zone briefs)
- **Independent Audit:** Audy (`#game-world`, §4 Preflight & §4 Result Audit)
- **Root Cause Addressed:** Prevents the Clover South Gate "Static Diorama" failure mode (`release/1.40 @ daa0a2e5` — 8 live playtest P1s missed by automated gates because the avatar was hidden in `ZoneShowcaseCapture.cs:325-326`, grass had no dimension/AABB limits, stairs/bridges lacked walkable collision, `UnifiedMapDocument.cs:984-1027` dropped `_authoredStaticObstacles` from `_spatialObstacleGrid` while `kit_shoreline_boulder_arc_*` lacked `staticObstacles[]` entries, and verify used a static probe camera).

---

## 1. Required Contract Headers (Machine-Checked by `preflight-dispatch-gate.py`)

Every `atlas-world-svc` zone spec, zone build brief, or zone look-dev/polish brief **MUST** declare these exact 4 top-level contract keys (non-empty, concrete values, zero placeholders):

```markdown
## Walkable-Zone Contract
- **Scale-Contract**: visible `1.40m` avatar (`AvatarNode.Visible = true`) in EVERY automated verify render (hiding the avatar is BANNED); stair riser `0.18–0.22 m`; human-scale prop bounds vs `1.40m` player (jars/crates `0.35–0.90 m`, doorways/arches `>= 2.0 m`); grass blade cap `height <= 0.22 m, width <= 0.05 m`.
- **Collision-Walkable**: `walkable_surfaces:` bridges, stairs, and terraces declare walkable meshes/colliders sampled by runtime grounding (NEVER bare `TerrainElevation` alone; zero bridge-to-road drop-off trench); `solid_obstacles:` every boulder, shrine, and solid landmark has a runtime obstacle collider in `staticObstacles[]` indexed into `_spatialObstacleGrid` (`staticObstacles > 0`, visual-only props BANNED).
- **Exclusion-Volumes**: `scatter_exclusions:` procedural grass/foliage scatter (`BiomeGrassCarpet` and biome scatter) excludes AABBs of roads, paving slabs, stairs, terraces, shrines, lamps, and all placed structures/props.
- **Playable-Verification-Gate**: `camera_collision:` live third-person `MainCamera` (`SmartCameraOccluder` wired to `_zoneScene` + `SpringArm3D`/collision pullback); `traversal_checks:` automated zone verify tests walkable bridge/stair traversal, obstacle collision blocking, and `1.40 m` avatar-visible scale shots.
```

---

## 2. Detailed Standards & Fail-Closed Thresholds

### 2.1 Scale Contract (`Scale-Contract:`)
1. **Mandatory Visible Avatar Reference (`1.40 m`):** Every automated zone verification screenshot MUST render a visible `1.40 m` player avatar (`Scale SSoT`) standing on playable surfaces (grass meadow, beside stairs, beside hero props/jars, and at bridge approaches). Setting `AvatarNode.Visible = false` in any zone verify harness is **BANNED**.
2. **Stair Riser Cap:** Every walkable stone/wood stair riser MUST be **`0.18–0.22 m`** (hard fail if `> 0.24 m`).
3. **Prop-to-Avatar Scale Bounds:** Everyday ground props (pottery jars, crates, barrels, lean-tos, benches, lamp plinths) MUST be authored at human scale relative to a `1.40 m` player (e.g., jars `0.35–0.90 m`, never `1.5–2×` player height).
4. **Grass Blade Dimension Cap:** Procedural grass tufts (`BiomeGrassCarpet` or biome equivalents) MUST enforce **`blade_height <= 0.22 m`** (target `0.10–0.18 m` velvety carpet per Genshin ref) and **`blade_width <= 0.05 m`** (target `0.02–0.04 m`, never `17–22 cm` paper/palm ribbons).

### 2.2 Collision & Walkable Surface Contract (`Collision-Walkable:`)
1. **Walkable Mesh Grounding (Bridges, Stairs, Terraces):** Runtime locomotion and foot grounding MUST query walkable structure meshes (raycast / baked walkable surface height override) on top of `TerrainElevation`, NEVER bare terrain heightgrid alone. Keep shared `.height.bin` (`ALHG v1`) untouched for bare terrain parity (`<= 0.02 m` client-vs-server) and layer flush bridge abutments + `WalkableSurface` colliders above `TerrainElevation.SampleBaseTerrainHeight`.
2. **Flush Bridge Abutments:** Every bridge approach MUST meet its road/bank flush (step/drop `<= 0.12 m`, zero water trench or cliff drop-off between road and bridge deck).
3. **Solid Obstacle Colliders (Canonical `staticObstacles[]` + `_spatialObstacleGrid`):** Every solid placed `.tscn` boulder, rock cluster, shrine, wall, pillar, or landmark MUST have a matching runtime collider in `content/maps/<zone>.json` `staticObstacles[]` (passing `check_content.mjs` route clearance & `server-rs` `spawnAreas` clearance) AND be indexed into `_spatialObstacleGrid` (plus scene physics collision where applicable). Visual-only solid props or unindexed `_authoredStaticObstacles` are **BANNED**.

### 2.3 Exclusion Contract (`Exclusion-Volumes:`)
1. **Procedural Scatter AABB Exclusion:** `BiomeGrassCarpet` and all biome flora scatterers MUST query an exclusion set covering:
   - Road/route splines (with positive margin `>= 0.25 m`, never `0.0f` flush bleed),
   - Stone paving slabs, terraces, and `L2_StoneStair` footprints,
   - Shrines (`L4_TovinShrine`), lamp post plinths, fences, kiln/shed foundations, and solid boulder/prop AABBs.
2. **Zero Grass-Through-Stone:** Automated verify MUST assert `0` grass tuft origins inside any paving, stair, terrace, shrine, or lamp exclusion AABB.

### 2.4 Playable Verification Gate (`Playable-Verification-Gate:`)
Every automated zone verify harness (active scene-first `ZoneShowcaseCapture.cs` and legacy `CloverSouthGateVerify.cs` / shared zone verify) MUST assert all 4 playable invariants:
1. **Avatar-Visible Scale Shots:** Capture key eye-level shots with a `1.40 m` avatar visible beside grass, stairs, props, and bridge approaches (`AvatarNode.Visible == true`).
2. **Walkable Traversal Probe:** Walk/sample along bridge deck + bridge abutments + stone stairs and assert foot grounding matches the top walkable mesh surface within `<= 0.05 m` (no leg clipping through steps, no drop into river trench).
3. **Obstacle Collision Probe:** Attempt movement into at least 2 placed boulders/landmarks and assert `ResolveObstacleCollision()` blocks movement outside the solid collider radius (no walking inside rocks/shrines).
4. **Live Third-Person Camera Pullback Probe:** Wire `_zoneScene` (`HuntingZoneSceneLoader`) into `SmartCameraOccluder` + collider-raycast camera pullback (safe for batched `MultiMeshInstance3D` kit props) and assert `MainCamera` does not clip inside foreground foliage/props during orbit/pullback.

---

## 3. Preflight Gate Coordination Spec (Live in `preflight-dispatch-gate.py` — Patty)
- **Trigger scope:** Any brief targeting `atlas-world-svc` whose files or content touch `game-client/scenes/zones/**`, `game-client/src/World/Biome*`, `game-client/src/World/Clover*`, `game-client/src/World/ZoneShowcase*`, `game-client/src/World/HuntingZone*`, `content/maps/**`, or declares a zone build/polish task.
- **Required fields (fail-closed `block` if missing):**
  1. `Scale-Contract:` (visible `1.40 m` avatar in automated renders, stair riser cap `0.18..0.22 m`, prop scale bounds, grass blade caps `<= 0.22 m` / `<= 0.05 m`; hiding the avatar triggers `walkable_hidden_avatar_prohibited`)
  2. `Collision-Walkable:` (walkable mesh grounding for stairs/bridges/terraces + canonical `staticObstacles[]` indexed into `_spatialObstacleGrid`)
  3. `Exclusion-Volumes:` (procedural grass/scatter AABB exclusion for roads, paving, stairs, shrines, lamps, and placed structures)
  4. `Playable-Verification-Gate:` (live `MainCamera` collision/pullback, traversal check, obstacle collision check, and avatar-visible scale shots)
- **Enforced reason codes:** `missing_walkable_scale_reference`, `missing_walkable_collision_surfaces`, `missing_walkable_exclusion_volumes`, `missing_walkable_playable_verification`, `walkable_hidden_avatar_prohibited`.
