---
title: "Modular map kit Phase 1A: mapkit schemas + analytic walkableSurfaces (Rust/C# golden parity)"
id: F-404
status: refined
from_idea: I-492
---

# Modular map kit Phase 1A: mapkit schemas + analytic walkableSurfaces (Rust/C# golden parity)

Source brief: `~/OpenBot/Shared/briefs/atlas-modular-map-gen-phase1a.md` (Audy-Preflight PASS ca975df4, $0 credits).
Source spec: `~/OpenBot/Shared/briefs/spec-atlas-modular-map-gen-phase1.md` §2.1–§2.5, §4 S1a/S4a/S5/S6a.

## Problem

Clover South Gate was hand-assembled and drew 8 P1 playtest findings (stairs/bridges with no walkable
collision, walk-through boulders, grass through stone). The Walkable-Zone contract exists only at brief
level; maps carry no machine-checkable walkable data, and `server-rs` is 2D with no notion of a bridge
deck or stair, so it pushes players off bridges via `resolve_against_cliffs`.

## Why now

F-396 (raycast walkable layer) shipped to main; Owner approved Modular Map Generation Phase 1
(2026-12-10). Phase 1A freezes the schema + shared analytic surface that Phase 1B (baker/linter) and
Phase 1C (256 m prototype) build on.

## Sketch

- W0 (`content-docs`): 6 draft-07 `content/schemas/mapkit-*.schema.json`, `content/mapkit/{walkable-contract,socket-types}.json`,
  `content/mapkit/fixtures/valid-micro.json` + `fixtures/invalid/**`; optional `envSidecar` on Prop/setpiece modules.
- W1 `server-rs`: optional `mapKind` + `walkableSurfaces` on `UnifiedMapDoc`/`MapConfig`/`TerrainHeightfield`;
  `sample_walkable_height_world`; cliff push-out skipped inside surfaces; no default terrain zones when `mapKind` set;
  `WALKABLE_WRITE_GOLDEN=1` writes `tests/fixtures/walkable_v1_parity.golden.csv`.
- W1 `godot-world-audio`: `UnifiedMapDocument` new optional keys; analytic `WalkableSurfaceHit` path in `TerrainElevation`
  when the doc has surfaces (F-396 raycast path kept otherwise); baked `scatterExclusions` into `handle.ScatterExclusions`
  before Scatter/Build; C# golden replay in `HeightGridVerify`.
- W1 `godot-char-battle`: `EntityManager` grounds remote players/mobs through `SampleWalkableHeight` with `currentY` + `World3D`.

## Acceptance criteria

- [ ] Node Ajv smoke: all 6 mapkit schemas compile; `valid-micro.json` passes; every `fixtures/invalid/**` file fails.
- [ ] `node scripts/check_content.mjs --only=spine && node scripts/check_world_digest.mjs --check` pass.
- [ ] `cd server-rs && cargo fmt --check && cargo clippy --all-targets -- -D warnings && cargo test` pass, with tests for: bridge midpoint not pushed while riverbank outside surface is pushed; stair side entry blocked by an obstacle; 1,000-point golden match <= 0.001 m; all existing maps unchanged (no surfaces, same zones).
- [ ] `from_unified_json` empty-map guard also requires `walkable_surfaces.is_empty()`.
- [ ] `terrain_zones_for_map` returns empty when `map_kind` is set.
- [ ] C# replay of `walkable_v1_parity.golden.csv` in `HeightGridVerify` (`ATLAS_VERIFY_HEIGHTGRID=1`) prints `RESULT: PASS` with max_abs_diff <= 0.001 m.
- [ ] `HuntingZoneSceneLoader` appends `doc.ScatterExclusions` before Scatter/Build use the list.
- [ ] `EntityManager` grounds via `SampleWalkableHeight(wx, wz, MapDocument, World3D?, currentY)`.
- [ ] `dotnet build game-client/GameClient.csproj --no-restore` passes; `ATLAS_VERIFY_PLAYTEST_SANDBOX` still `VERDICT PASS`.
- [ ] Gate 1 (`./scripts/precheck.sh --no-install`) green; shipped `--no-deploy` onto release/1.42. F-403 files untouched.
