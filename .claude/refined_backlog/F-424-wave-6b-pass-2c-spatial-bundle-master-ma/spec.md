---
title: "Wave 6B Pass 2C: Spatial bundle master_map_sha256 emitter and deterministic regeneration"
id: F-424
from_idea: I-513
status: refined
---

# Wave 6B Pass 2C: Spatial Bundle `master_map_sha256` Emitter & Regeneration (`atlas-world-svc`)

- **Task Key:** `TASK-GINA-W6B-PASS2C-BUNDLE-EMITTER` (`#577`)
- **Target Repo & Base:** `/Users/pasitnusso/workspace/repos/atlas-world-svc` (`release/1.45` @ `d5a397ce`, post `F-423`)
SSoT-Source: /Users/pasitnusso/OpenBot/Shared/plans/continent01-2d-greybox-master-plan.md
SSoT-SHA256: 36d06baccd2fe348183d00d51c232536c113ca8621de8379ce3bd1863e643e7c
- **Dispatch Mode:** `wave-team` (2 disjoint MECE lanes executed in strict sequence inside one worktree: Lane 1 `tooling-tests` -> Lane 2 `content-docs` regeneration -> Integrator verification)
- **User-Visible Deliverable:** `None (internal-only) (synced)` — updates deterministic cross-engine spatial bundle emission and closes `MM-K03` on staged C01 master map; zero client/runtime/UI/3D changes; `HOLD #428` strictly preserved.
- **Code-Feasibility:** `scripts/compile_world_maps.py:2120-2245` (`build_spatial_bundle`, `spatial_bundle_text`, `check_spatial_bundle`), `content/schemas/world-spatial-bundle.schema.json:169-190` (`definitions.region.properties.master_map_sha256`), `tests/test_l0_derived_map_pipeline.py:303-359` (`test_spatial_bundle_is_deterministic_and_schema_valid`).
- **Riskiest-Assumption:** `check_spatial_bundle()` in `scripts/compile_world_maps.py:2238` enforces byte-for-byte parity between `spatial_bundle_text()` and `content/generated/world-spatial-bundle.json` during Gate 1, so emitting `master_map_sha256` without regenerating `content/generated/world-spatial-bundle.json` in the same wave-team commit would break Gate 1; conversely, failing to fail-closed on malformed/non-dict master-map JSON or diverging from the canonical review-state hash (`compute_master_map_sha256`) would cause `MM-K03` drift.

## Objective & Scope (Exactly 3 Files Across 2 Disjoint MECE Lanes)

Implement deterministic `master_map_sha256` emission in `scripts/compile_world_maps.py:build_spatial_bundle()`, add unit tests covering emission + Ajv validation + fail-closed error handling, and regenerate `content/generated/world-spatial-bundle.json` so `MM-K03` passes on `content/studio/maps/master/continent-01-hearthbloom-basin.master-map.json` while Gate 1 stays 100% green.

### Lane 1 — `tooling-tests` (2 files)
1. `scripts/compile_world_maps.py`
   - Import `compute_master_map_sha256` from the `master_map` validator module (ensuring `Path(__file__).resolve().parent` is on `sys.path`, matching the existing `scripts/lib` pattern at line 36, so both CLI execution and pytest imports work reliably).
   - Inside `build_spatial_bundle(studio_dir)`: for each region `rid`, check `master_map_path = maps_dir / "master" / f"{rid}.master-map.json"`.
   - If `master_map_path.is_file()`:
     - Load JSON (fail-closed on malformed JSON).
     - Assert `isinstance(mm_obj, dict)` — otherwise raise `ValueError(f"{rid}: {master_map_path.name} root must be a JSON object")`.
     - Compute `compute_master_map_sha256(mm_obj)` (normalizes `lock` to canonical review state and uses `allow_nan=False`, failing closed on `NaN`/`Infinity`) and set `region_entry["master_map_sha256"]` to that hex string.
   - If `not master_map_path.is_file()`: omit `master_map_sha256` from `region_entry` (backward-compatible with regions without a master map).
   - Do NOT weaken `check_spatial_bundle()` or alter any other region field.
2. `tests/test_l0_derived_map_pipeline.py`
   - Add unit tests verifying:
     1. When `maps/master/<rid>.master-map.json` exists, `build_spatial_bundle()` emits `master_map_sha256 == compute_master_map_sha256(obj)` deterministically (identical across `draft`/`review`/`locked` lock states), and the resulting bundle passes Ajv validation against `content/schemas/world-spatial-bundle.schema.json`.
     2. Regions without a master map file omit `master_map_sha256` and remain Ajv-valid.
     3. Malformed JSON and non-dict JSON roots (e.g., `[]`, `"text"`) in `maps/master/<rid>.master-map.json` fail closed (`ValueError` / `json.JSONDecodeError`).

### Lane 2 — `content-docs` (1 file, runs AFTER Lane 1)
3. `content/generated/world-spatial-bundle.json`
   - Regenerate ONLY via `python3 scripts/compile_world_maps.py --emit-spatial-bundle`.
   - Verify the diff is strictly the addition of `"master_map_sha256": "15137f8e984a7cb8d9a16e761a1cd18296ae89b4a4a338d4ed7704f77dd3c25d"` on the `continent-01-hearthbloom-basin` region entry (zero unintended topology, route, town, lake, or lineage drift).

### Explicit Out-of-Scope (HARD GUARD)
- **NO** edits to `world-topology.json`, `step0-3/**`, `step4/**`, `step5/**`, `maps/master/**`, `content/schemas/**`, QA validators/gates, `contracts/**`, `server-rs/**`, or `game-client/**`.
- **HOLD #428 intact:** zero GLB/3D/Blender/Godot/paid-API work.
- `MM-G07` (topology `kettle-whistle-viaduct` `[11.52, 5.498]` + Step 0–4 + bundle regen) and `MM-K04` (Game-DB lock sync) remain cleanly deferred to Pass 2D.

## Pipeline Reconciliation

Reconciled against `docs/map-pipeline-checklist.md`:

| Stage | Disposition | Notes |
|---|---|---|
| L0 World Topology | Keep | Remains at `7ba1a5f8...` in Pass 2C; `[11.52, 5.498]` sync moves to Pass 2D with Step 0–4 regen. |
| Step 0–4 Continent Maps | Keep | Unchanged in Pass 2C. |
| C01 Master Map | Keep | Already staged byte-for-byte in `F-423` (`589f4141...`, canonical review SHA `15137f8e984a7cb8d9a16e761a1cd18296ae89b4a4a338d4ed7704f77dd3c25d`). |
| Spatial Bundle Emitter (`scripts/compile_world_maps.py`) | Upgrade | Emit `regions[].master_map_sha256` from `maps/master/<rid>.master-map.json` using `compute_master_map_sha256` (fail-closed). |
| Spatial Bundle Artifact (`content/generated/world-spatial-bundle.json`) | Upgrade | Regenerate deterministically via `--emit-spatial-bundle` so `check_spatial_bundle()` and `MM-K03` pass. |
| Step 5 Art & 3D Client | Keep | Untouched (`HOLD #428`). |

## Mandatory Guardrails (Alle §4 Preflight — `Audy-Preflight: PASS d2e9b2fe`)

- **G1 (Clean `sys.path` & canonical import):** Add `str(Path(__file__).resolve().parent)` to `sys.path` only if absent, and import `compute_master_map_sha256` and `load_strict_json` from `master_map.validate_master_map` (`scripts/master_map/` is a namespace package with no `__init__.py`). Do NOT duplicate hash or strict-JSON parsing logic.
- **G2 (Strict fail-closed JSON load):** Use `load_strict_json(master_map_path)` (NOT `load_json`), because `compute_master_map_sha256` overwrites `lock` before `allow_nan=False` serialization — strict parsing guarantees `NaN`/`Infinity` fail closed everywhere (including inside `lock`). Also assert `isinstance(mm_obj, dict)` and cover `NaN`, non-dict (`[]`, `"text"`), and malformed JSON in unit tests.
- **G3 (Symlink-safe test isolation):** `tmp_studio()` in `tests/test_l0_derived_map_pipeline.py:67-69` symlinks `maps/master` directly to the live repo. Any Pass 2C test that creates, mutates, or removes `maps/master/*.master-map.json` MUST replace the `maps/master` symlink with a real directory inside `tmp_path` so live `content/studio/maps/master/` is never touched.
- **G4 (Strict 3-file MECE scope & 1-line bundle diff):** Regenerate `content/generated/world-spatial-bundle.json` ONLY via `python3 scripts/compile_world_maps.py --emit-spatial-bundle`, confirm the diff on `content/generated/world-spatial-bundle.json` is strictly the 1 added `"master_map_sha256": "15137f8e984a7cb8d9a16e761a1cd18296ae89b4a4a338d4ed7704f77dd3c25d"` line on `continent-01-hearthbloom-basin`, and keep `HOLD #428` clean.

## Verification Commands (All Must Pass)

1. `python3 -m py_compile scripts/compile_world_maps.py tests/test_l0_derived_map_pipeline.py`
2. `pytest tests/test_l0_derived_map_pipeline.py -q -p no:cacheprovider` (and master-map validator test suite)
3. `python3 scripts/compile_world_maps.py --check` -> PASS (`check_spatial_bundle() == []`)
4. Run the master-map validator on `content/studio/maps/master/continent-01-hearthbloom-basin.master-map.json` (`--stage draft` with live topology, size-classes, and `--repo-root .`) -> **33 PASS, 4 SKIP (`MM-S07, MM-S08, MM-R06, MM-L06`), 2 FAIL (`MM-G07, MM-K04`), 0 WARN** (`MM-K03` now **PASS**)
5. Run spine content gate (`--only=spine`) and world digest check (`--check`) -> PASS
6. `git diff --stat` confirms ONLY the 3 scoped files (`scripts/compile_world_maps.py`, `tests/test_l0_derived_map_pipeline.py`, `content/generated/world-spatial-bundle.json`), `dirty=0`, and full Gate 1 PASS.
