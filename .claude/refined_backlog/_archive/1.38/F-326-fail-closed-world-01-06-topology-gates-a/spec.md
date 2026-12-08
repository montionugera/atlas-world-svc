---
title: "Fail-closed WORLD-01..06 topology gates, anti-gaming step5 QA and entrypoint locks"
id: F-326
status: refined
from_idea: I-412
---

# Fail-closed WORLD-01..06 topology gates, anti-gaming step5 QA and entrypoint locks

Approved brief (verbatim source of truth): `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-map-phase1b-tooling-tests.md` (Phase 1B, lane `tooling-tests`).

## Problem

F-325 froze the L0 world topology, the 4-class surface mask and a 45-row waiver ledger, but nothing reads them. Legacy step0-3 maps invent a south ocean for landlocked Hearthbloom, travel links break the topology contract, and the Step 5 paid-art pipelines can run with no Step 0-1 proof. `step5_qa_gate.py` trusts `/tmp` verdicts and mtimes.

## Why now

Phase 2 regenerates the continent maps; the gates must exist and fail closed first, or Phase 2 repeats the Hearthbloom defects.

## Sketch

- `scripts/world_topology_gates.py`: stdlib + PIL only. Strict validator for both studio schemas, WORLD-01..05 metrics computed verbatim from `world-gate-waivers.json` `metric_definitions`, WORLD-06 stub, strict per-row waiver engine (`--no-waivers`, regression, stale waiver).
- Wire it into `validate_studio_hierarchy.py`, `compile_world_maps.py`, `step5_qa_gate.py` (`--check-step0-1`, SHA-256 bound blind falsifier, no `/tmp`, no mtime).
- In-code entrypoint locks in `step5_gpt_painterly_pipeline.py` and `step5_map_art_renderer.py`; no bypass flags.
- `precheck.sh`: fail closed on a missing compiler; run the new pytest unconditionally.

## Acceptance criteria

- [ ] `python3 -m pytest tests/test_world_topology_gates.py` passes, including the live Hearthbloom `--no-waivers` RED proof (WORLD-01..05 codes).
- [ ] With waivers, all 45 ledger rows match measured values and every non-waived metric is 0, with zero `content/**` edits.
- [ ] Waiver anti-gaming: wildcard, unknown region, duplicate row, regression above `max_baseline_value`, stale waiver all FAIL.
- [ ] Blind falsifier anti-gaming: missing surface/mask hash, duplicate hash reuse, `"true"`/`1` for booleans, `verifier: "self"`, `/tmp` qa dir all FAIL.
- [ ] Entrypoint locks: with the Step 0-1 gate failing, `call_gpt_image_edit` and rendering are never reached (call count 0) from both the function and `main`.
- [ ] `compile_world_maps.py --studio-index` output is byte-identical across runs.
- [ ] `validate_org.py check-diff --lane tooling-tests` passes; `./scripts/precheck.sh --no-install` passes without `PRECHECK_FULL=1` and runs the new tests.
