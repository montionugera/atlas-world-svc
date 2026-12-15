---
title: "Wave 6C Master Map Hardening (MM-L07/MM-R08/MM-K04, Precheck Fail-Closed, Gate 2 Consumer Check)"
id: F-429
from_idea: I-518
status: refined
---

# I-518 — Wave 6C Master Map Hardening (MM-L07/MM-R08/MM-K04, Precheck Fail-Closed, Gate 2 Consumer Check)

## Problem
Pre-fix Maro Bell (`town-lantern-hollow`) escaped continent-level QA because `validate_master_map.py` lacked bidirectional cross-scale water parity (`MM-L07`) and wet terminal contact (`MM-R08`), `MM-K04` failed on 10 legacy `tools/town_pipeline_v{2,3}/` references held under `#350`, `scripts/precheck.sh` allow-listed `sub_gate_selected()` (returning `NO/NO/NO` for unknown paths like `foo/bar.xyz`) and lacked `[gate-skip]` tags, and `scripts/integration.sh` lacked sibling-forge consumer contract verification.

## Why now
Owner explicitly approved `SPEC-ATLAS-VELOCITY-REDESIGN-2026-12-15.md` v1.1 (`owner_go:spec-v1.1-d1-d7:2026-12-15`), `#584` (`release/1.45` -> `origin/main`) landed, and Alle issued Tier-2 §4 Preflight `PASS` (`1229e155-bf22-421b-9e23-b8bcf4441b1f`, brief SHA `81afb118`).

## Rough shape
Single-lane `tooling-tests` change across 7 files:
- `scripts/master_map/validate_master_map.py` (keep `MM-S04 <= 1 m²`, add hard `FAIL` `MM-L07` + `--zone-plan-override` for `plan: null` D01 replay, add hard `FAIL` `MM-R08` + legacy polygon receiver/`frame_outflow`, inline `MM_K04_TRACKED_WAIVERS` for the 10 `#350` legacy tuples)
- `scripts/precheck.sh` (Gate 1 master-map wiring, `[gate-skip]` prefix, fail-closed `sub_gate_selected()`, close `.gitignore` fastpath bypass, preserve `studio-cache`/`LICENSES` guards)
- `scripts/integration.sh` (consumer compatibility section via `dirname "$MAIN_ROOT"`)
- `tests/test_validate_master_map.py`, `scripts/tests/precheck-pipeline-char.test.mjs`, `scripts/tests/precheck-docs-fastpath.test.mjs`, `tests/test_precheck_and_integration.py`

## Acceptance criteria
- [ ] `MM-L07`, `MM-R08`, and inline `MM_K04_TRACKED_WAIVERS` pass synthetic tests and replay frozen pre-fix Maro Bell (`plan: null` override) failing `MM-L07` (~6,120.76 m²) and `MM-R08` (3 channels) in `< 10 s` with per-rule parity tracking against `verify_world_zone_crosscheck.py`.
- [ ] Current C01 master map passes `validate_master_map.py --stage draft --repo-root . --topology content/studio/world-topology.json` (exit 0) and is wired into Gate 1 (`scripts/precheck.sh`).
- [ ] `sub_gate_selected()` returns `YES/YES/YES` for `foo/bar.xyz`, `.gitignore` bypass is closed in `docs_fastpath_paths_eligible()`, `studio-cache`/`LICENSES` guards are preserved, `[gate-skip]` is emitted on skipped sections, and both Node selector test suites pass.
- [ ] `scripts/integration.sh` consumer section resolves sibling forges via `dirname "$MAIN_ROOT"` from `_release`-depth path and passes committed changed-contract fixture verification.
- [ ] Full Gate 1 (`./scripts/precheck.sh --no-install`) passes on the claimed worktree.
