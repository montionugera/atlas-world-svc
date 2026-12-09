---
title: "Hunting Zone Option 1 Stage-1 Deterministic Oracle & Gate 1 Wiring"
id: F-373
status: refined
from_idea: I-460
---

# Hunting Zone Option 1 Stage-1 Deterministic Oracle & Gate 1 Wiring

Source brief: `~/OpenBot/Shared/plans/2026-12-08-wave1b-stage1-oracle-brief.md` (TASK-ATLASWORLD-OPT1-W1B-STAGE1-ORACLE, Audy preflight b48a32fd CONDITIONAL_PASS, upstream F-372 at 844df041).

## Problem

F-372 shipped the ALHG heightgrid SSoT and the generic `HuntingZoneSceneLoader`, but nothing in Gate 1 proves a scene-first hunting zone is sound: heightgrid parity is never run, a half-declared `visualScene`/`heightmap` map, a floating/buried anchor inside a nested prefab, a `res://studio-cache/` leak, an unreachable route, a foreground tree hiding a landmark, or a re-introduced zone-ID hardcode would all ship silently.

## Why now

Wave 1B of Option 1 (Biome-Kit pivot). Wave 2 migrates Clover South Gate onto the F-372 foundation in parallel; the oracle must exist first so Wave 2 is gated.

## Sketch

Lane `tooling-tests` only (`scripts/**`, `tests/**`).

- `scripts/verify_hunting_zone_stage1.py`: fail-closed CLI (`--map` | `--all-scene-zones`, `--json-out`, `--gpu-report`, `--skip-gpu-probe`, `--skip-godot-run`) with 9 checks: `pair_integrity`, `alhg_valid`, `height_parity`, `anchor_grounding`, `check_w_clean`, `nav_connectivity`, `sightline_occlusion`, `gpu_draw_calls`, `no_hardcoded_zones`.
- Audy contract locks (verbatim): (a) v3 maps recentre `playerSpawn` and `staticObstacles` by `-width/2, -height/2`, keep centred `routes` waypoints, fail closed on 0 nav targets; (b) Stage-1 test + CLI wired into `GROUP_py` + `SERIAL_PLAN` (NOT `PIPELINE_SUB_GATES`), `GODOT_CHAR_ENV_PATHS` extended with `content/maps/.*\.(json|height\.bin)$` + `scripts/verify_hunting_zone_stage1.py`; (c) GPU probe validates `--gpu-report <json>` rejecting `draw_calls <= 0` or `> 350`, Gate 1 runs `--skip-gpu-probe`; (d) recursive instanced prefab `.tscn` parsing composing parent `Transform3D` for `anchor_grounding` and `sightline_occlusion`, ZoneAssetAnchor foliage/prop bounds included in sightline, fail closed on a map with only one of `visualScene`/`heightmap`.
- `scripts/precheck.sh`: `ATLAS_VERIFY_HEIGHTGRID` (`^\[HeightGridVerify\] RESULT: PASS$`) in the Godot verify section.
- Out of scope: `game-client/**`, `server-rs/**`, `content/**`, `art-source/**`.

## Acceptance criteria

- [ ] `python3 -m pytest tests/test_verify_hunting_zone_stage1.py -q` passes, with a positive case and a negative fail-closed case for every check (half-declared map, corrupt/NaN ALHG, nested-prefab floating anchor +0.20 m, buried anchor -1.20 m, studio-cache leak, blocked route / zero nav targets, foliage anchor blocking eye sightline, draw_calls 0 and 400, hardcoded zone-ID)
- [ ] `bash -n scripts/precheck.sh` and `node --test scripts/tests/precheck-*.test.mjs` pass; a `content/maps/*.height.bin` edit selects the Godot verify section without `PRECHECK_FULL=1`
- [ ] `python3 scripts/verify_hunting_zone_stage1.py --all-scene-zones --skip-gpu-probe` exits 0 on the release tree
- [ ] `validate_org.py check-diff --lane tooling-tests` reports OK (0 files outside `scripts/**`, `tests/**`)
- [ ] One Gate 1 via `psrw ship --no-deploy` passes and the feature lands on `release/1.39`
