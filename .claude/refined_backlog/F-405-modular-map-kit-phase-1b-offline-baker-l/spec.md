---
title: "Modular map kit Phase 1B: offline baker, linter and Gate 1 wiring"
id: F-405
status: refined
from_idea: I-493
---

# Modular map kit Phase 1B: offline baker, linter and Gate 1 wiring

Source brief (Owner-approved, Audy-Preflight PASS b3f35d62): `~/OpenBot/Shared/briefs/atlas-modular-map-gen-phase1b.md`.
Source spec: `~/OpenBot/Shared/briefs/spec-atlas-modular-map-gen-phase1.md` sections 3 and 4 (S7a, S7b).

## Problem

Phase 1A shipped the mapkit schemas and walkable surfaces, but nothing validates `content/mapkit/**`, bakes a plan, or runs in Gate 1.

## Acceptance criteria

- [ ] `checkMapkit` runs in `check_content.mjs --only=spine`, passes with zero plans, soft-skips without `<contentRoot>/mapkit`.
- [ ] `bake_zone_mapkit.py --lint/--bake/--check` enforces MK-G2..G5.
- [ ] Oracle `check_anchor_grounding` / `check_nav` read `walkableSurfaces`; existing zones stay green.
- [ ] `mapkit_gate` is in `GROUP_py` and `SERIAL_PLAN`; `GODOT_CHAR_ENV_PATHS` covers mapkit, Rust `map.rs`, `walkable_v1_`.
- [ ] `tests/test_bake_zone_mapkit.py` covers every failing case in the brief; Gate 1 green; ship `--no-deploy`; no promote.

## Pipeline Reconciliation
- `docs/map-pipeline-checklist.md`: **Keep** (untouched).
- `spec-atlas-modular-map-gen-phase1.md`: Implement **S7a + S7b** (`tooling-tests` ONLY — zero builder/runtime edits in this wave, honoring strict QA/builder separation). Defer `S6b`, `S4c`, `S1b`, `S3`, `S4b`, `S7c` (256m prototype bake, Godot `MK-G6` harness, `:8788` viewer) to **Phase 1C**.

---

## 1. Single Disjoint Lane: `tooling-tests` (`standard` / `Sonnet 5.5`)

- **Owned Files:**
  - `scripts/bake_zone_mapkit.py`
  - `scripts/check_content.mjs`
  - `scripts/verify_hunting_zone_stage1.py`
  - `scripts/precheck.sh`
  - `tests/test_bake_zone_mapkit.py`
- **Requirements (per `spec-atlas-modular-map-gen-phase1.md` §3 & §4 `S7a` + `S7b` + `F-404` Phase 1B carry-overs):**
  1. **`scripts/check_content.mjs` (`MK-G1`):** Add `checkMapkit` using existing `compileSchema` (`:10`) inside the `--only=spine` branch (`:418-425`) to validate `content/mapkit/**` (all 6 `mapkit-*.schema.json` schemas, unique IDs, existing `asset` paths/manifestIds, symmetric `compat`, `envSidecar` optional on `prop`/`setpiece`) and any baked map JSON under the maps directory containing `bake`. Must leave all 47 legacy maps green.
  2. **`scripts/bake_zone_mapkit.py` (`--lint`, `--bake`, `--check`):**
     - `MK-G2` (grid/height): cell `4m`, chunk `64m`, level `0.20m`, riser `0.18–0.22m`, `treadM >= 0.30`, exact stair length, ALHG `1.0m` header/dims, ALHG clamped `<= surfaceY` under connectors, walkable slope `<= 35.0°`.
     - `MK-G3` (socket/seam): `compat` match, level `ΔY <= 0.01m`, 2-end connectors, bit-exact boundary `pinnedHeights`, bridge abutment step `<= 0.12m`.
     - `MK-G4` (collision/walkable/exclusion): `solid: false` only for `ground_cover`/`flora_soft`/`decal`; surface drop-off `> 0.12m` closed by obstacles; bridge parapet `heightM >= 1.0`/`thickM >= 0.45`; walkable corridor `>= 3.2m`; water cells outside bridges have obstacles; spawns/surfaces non-overlapping; `scatterExclusions` on non-`ground_cover`/`flora_soft`; `container`/`furniture` height `0.35–0.90m`.
     - `MK-G5` (determinism): `--check` re-bakes into tmp and asserts byte-identical `.json`, `.height.bin`, `.tscn` + `planSha256` match.
  3. **`scripts/verify_hunting_zone_stage1.py` (R8):** Teach `check_anchor_grounding` (`:373`) and `check_nav` (`:433`) to read `walkableSurfaces[]` (`max(ALHG, surfaceY)` and bridge/stair deck connectivity) while keeping all existing scene-first zones (`clover-south-gate`) 100% green.
  4. **`scripts/precheck.sh` (`S7b` + `F-404` carry-overs):**
     - Add `mapkit_gate()` right after `hunting_zone_stage1()` (`:556-559`) running `pytest tests/test_bake_zone_mapkit.py -q` and `node content/mapkit/fixtures/ajv-smoke.mjs`, and register it in `GROUP_py` (`:858-865`) and `SERIAL_PLAN` (`:870-894`).
     - Extend `GODOT_CHAR_ENV_PATHS` (`:231`) to include `content/mapkit/`, the Rust `map.rs` module under `server-rs`, and the `walkable_v1_` fixture prefix so Rust walkable edits trigger the C# `HeightGridVerify` golden replay.
  5. **`tests/test_bake_zone_mapkit.py`:** Cover double-bake byte equality, 1-byte `.height.bin` tamper failing `--check`, riser `0.25` failing `MK-G2`, non-solid `boulder` failing `MK-G4`, missing stair sidewall failing `MK-G4`, missing water cell obstacle failing `MK-G4`, 1-value boundary `pinnedHeights` mismatch failing `MK-G3`, overlapping surfaces failing `MK-G4`, and `verify_hunting_zone_stage1.py` walkable-surface unit tests.
- **Verify & Ship (`psrw`):**
  - `python3 -m pytest tests/test_bake_zone_mapkit.py -q`
  - `node scripts/check_content.mjs --only=spine && node scripts/check_world_digest.mjs --check`
  - `node content/mapkit/fixtures/ajv-smoke.mjs`
  - `node --test scripts/tests/precheck-*.test.mjs`
  - `./scripts/precheck.sh --no-install` (with `mapkit_gate` green)
  - `psrw ship --no-deploy` onto `release/1.42` (GitHub Actions budget fallback: run all CI + Gate 1/2 locally and merge with `gh pr merge --squash --admin` automatically).

## 2. Audy Implementation Notes (Prevent Round-1 Rework)
1. **Zero-plan handling:** `plans/` and baked mapkit maps arrive in Phase 1C — `checkMapkit` and `bake_zone_mapkit.py --lint/--check` must pass cleanly with `0` plans/baked maps while validating `walkable-contract.json`, `socket-types.json`, and all 47 legacy maps.
2. **Hermetic `--only=spine` (`runSpineGateInProcess`):** `checkMapkit` must read from `opts.contentRoot` (not hardcoded `ROOT/content`) and soft-skip if `${opts.contentRoot}/mapkit` is absent, keeping `scripts/tests/world-gates.test.mjs` hermetic and fast (`~1s`).
3. **Backward-compatible `check_anchor_grounding` signature:** `verify_hunting_zone_stage1.py:373` currently takes `(grid: Grid, anchors: list)` and is called directly by `tests/test_verify_hunting_zone_stage1.py` — add `doc: dict | None = None` as an optional default parameter.
4. **Exact `GODOT_CHAR_ENV_PATHS` regex:** `scripts/tests/precheck-pipeline-char.test.mjs:67,151,184` asserts Rust `main.rs` is `SKIP`, so add specifically the `map.rs` path (`map\.rs$` under Rust content) and `walkable_v1_` fixture prefix (never broad `server-rs/`), and match exact `GROUP_py`/`SERIAL_PLAN` entry strings.
5. **Exact `ALHG` v1 binary header:** Match `tests/test_verify_hunting_zone_stage1.py:24` & `verify_hunting_zone_stage1.py:96-129` (`b"ALHG" + struct.pack("<HHfffII", 1, 0, x0, z0, cell, nx, nz) + struct.pack(f"<{nx*nz}f", *h)`).
