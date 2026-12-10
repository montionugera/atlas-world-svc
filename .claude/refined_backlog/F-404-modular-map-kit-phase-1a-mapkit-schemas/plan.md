# F-404 Modular map kit Phase 1A — Implementation Plan (wave-team, frozen contract)

Brief: `~/OpenBot/Shared/briefs/atlas-modular-map-gen-phase1a.md`. Spec: `~/OpenBot/Shared/briefs/spec-atlas-modular-map-gen-phase1.md` §2, §4.
Do not touch F-403 files or worktree.

## C0. Frozen contract (every lane builds against this; do not change without the orchestrator)

### Baked map keys (world frame, metres, all optional; absent = old behaviour)
- `mapKind`: `"hunting_zone" | "town"`.
- `walkableSurfaces[]`: `{ id, kind: "bridge"|"stair"|"terrace", placementId, rect: {minX,minZ,maxX,maxZ}, profile: "flat"|"steps", ascend: "+X"|"-X"|"+Z"|"-Z"|null, yLow, yHigh, risers:int }`.
- `scatterExclusions[]`: `{ id, placementId, minX, minZ, maxX, maxZ }` (world frame XZ).
- `worldGrid`, `chunks`, `boundarySockets`, `bake`: shapes per spec §2.2/§2.5 (C# deserializes; Rust ignores).

### Analytic walkable sample (identical in Rust and C#, all arithmetic in f32/float)
1. Hit = FIRST surface in array order with `minX <= wx && wx < maxX && minZ <= wz && wz < maxZ` (half-open). None → `(ALHG(wx,wz), false)`.
2. `profile == "flat"` → `surfaceY = yHigh`.
3. `profile == "steps"`:
   - `t` per ascend: `+X: (wx-minX)/(maxX-minX)`, `-X: (maxX-wx)/(maxX-minX)`, `+Z: (wz-minZ)/(maxZ-minZ)`, `-Z: (maxZ-wz)/(maxZ-minZ)`.
   - `step = clamp(floor(t * (float)risers) as int, 0, risers-1)`; `surfaceY = yLow + (float)(step+1) * 0.20f`.
4. `walkY = max(terrainY, surfaceY)`, on_surface = true. `terrainY` = the existing terrain sample (Rust `sample_height_world`, C# `SampleHeight(x,z,doc,currentY)`).
5. Analytic path ignores `currentY` and `World3D`; it applies only when the doc has ≥1 walkable surface. Docs with zero surfaces keep the F-396 raycast path bit-for-bit.

### Server rules
- `resolve_against_cliffs` returns `false` (no push) when the point (converted to world) is inside any surface rect.
- `terrain_zones_for_map` result is `Vec::new()` when `map_kind.is_some()`.
- `from_unified_json` empty-map guard adds `&& doc.walkable_surfaces.is_empty()`.
- `TerrainHeightfield` carries `walkable_surfaces` (copied in `from_map_config`).

### Golden
- Micro fixture (frozen, already written): `server-rs/tests/fixtures/walkable_v1_micro.json` (ALHG = existing `alhg_v1_parity.height.bin`, max 6.5 m; 6 surfaces covering flat + all 4 ascend axes, the ±X and -Z stairs at yLow 7.0 so every step row sits above terrain, stair side-wall and bridge-parapet obstacles).
- `server-rs/tests/fixtures/walkable_v1_parity.golden.csv`: header `wx,wz,y,on_surface`, exactly 1,000 rows, `on_surface` is `1`/`0`, floats written with Rust `{}` Display (round-trip). Written by `WALKABLE_WRITE_GOLDEN=1 cargo test`; the normal test asserts bit-equal replay.
- C# replay: `ATLAS_VERIFY_HEIGHTGRID=1` loads the micro JSON as `UnifiedMapDocument` (+ declared heightmap), replays every row through `TerrainElevation.SampleWalkableHeight(wx,wz,doc,null)` and the on-surface flag; PASS iff all 1,000 rows, `max_abs_diff <= 0.001`, and on_surface flags all equal.

## Waves
- **W0 content-docs (sonnet):** 6 `content/schemas/mapkit-*.schema.json` (draft-07, `additionalProperties:false`), `content/mapkit/{walkable-contract,socket-types}.json`, `content/mapkit/fixtures/valid-micro.json`, `content/mapkit/fixtures/invalid/**`, optional `envSidecar` on Prop/setpiece; Node Ajv smoke.
- **W1 server-rs (sonnet):** spec §4 S1a against C0. Gate: `cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test`.
- **W1 godot-world-audio (opus):** `UnifiedMapDocument.cs`, `TerrainElevation.cs` analytic path, `HuntingZoneSceneLoader.cs` (append `doc.ScatterExclusions` before line 90 `AddFlaggedNodes` → before Scatter `:92` and Build `:95`), `HeightGridVerify.cs` + `TerrainWalkableParity.cs` replay. Gate: `dotnet build game-client/GameClient.csproj --no-restore`.
- **W1 godot-char-battle (integrator inline, 3 lines):** `EntityManager.cs:190` → `currentY` from `_views` + `SampleWalkableHeight(wx, wz, MapDocument, IsInsideTree() ? GetWorld3D() : null, currentY)`.
- **Wb integrator:** cross-lane golden replay (`ATLAS_VERIFY_HEIGHTGRID=1`), `ATLAS_VERIFY_PLAYTEST_SANDBOX`, commit, falsifier review, Gate 1, `psrw ship --no-deploy`.

## C1. Fix round 1 additions to the frozen contract (falsifier + silent-failure findings)
- **Load validation, fail closed on both sides** for a doc that declares `walkableSurfaces` / `scatterExclusions` / `mapKind`: every surface needs `maxX > minX`, `maxZ > minZ`; `profile` ∈ {flat, steps}; `steps` ⇒ `ascend` ∈ {+X,-X,+Z,-Z} and `risers >= 1`; `flat` ⇒ `ascend == null`; `kind` ∈ {bridge, stair, terrace}; every scatter exclusion needs `maxX > minX`, `maxZ > minZ`.
  - Rust: a serde error on a doc whose raw JSON contains `"walkableSurfaces"`, `"scatterExclusions"` or `"mapKind"` panics like the `heightmap` case; invalid surfaces panic with the map id and surface id.
  - C#: invalid surfaces/exclusions throw an exception that `LoadOrDefault` does NOT swallow into the default map (same treatment as `HeightGridLoadException`).
- Schema: `if bake present` ⇒ required `mapKind, worldGrid, walkableSurfaces, scatterExclusions, chunks, bake` and `chunkSizeWorld == 64`; surface `if steps then ascend non-null + risers >= 1 else ascend null + risers == 0` (module and baked-map schemas).
- Deferred to Phase 1B (brief §Pipeline Reconciliation keeps QA/tooling wiring there): wiring `ajv-smoke.mjs`/`checkMapkit` into `precheck.sh`, adding `server-rs/src/content/map.rs` + `server-rs/tests/fixtures/walkable_v1_*` to `GODOT_CHAR_ENV_PATHS`, tightening plan-schema `groundPalettes`/`playerSpawn`.
