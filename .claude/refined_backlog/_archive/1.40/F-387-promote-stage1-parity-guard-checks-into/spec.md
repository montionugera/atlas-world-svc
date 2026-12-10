---
title: "Promote stage1_parity_guard checks into verify_hunting_zone_stage1"
id: F-387
status: refined
from_idea: I-474
---

# Promote stage1_parity_guard checks into verify_hunting_zone_stage1

## Problem

`scripts/verify_hunting_zone_stage1.py` has no structural/foliage parity checks (water-feature grounding, landmark road clearance, foliage shader parity, studio-node legacy foliage), and its `V3_FOLIAGE` hint still names the `maro_hero_tree_*` blob trees that F-385 deleted.

## Why now

RSI-2026-W50-gina-01 prototype (`stage1_parity_guard.py`) runs all 4 checks in ~196 ms with `all_pass: true` on release/1.40; Audy ADOPT `5065531f`. F-385 migrated trees to `maro-clean` fluffy, so the legacy hint is stale.

## Sketch

Lane `tooling-tests` only (`scripts/verify_hunting_zone_stage1.py`, `tests/test_verify_hunting_zone_stage1.py`). Port the 4 checks, folding 3 Audy guardrails: `harmonize_tree_mode` parsed as float > 0.5; no `data_driven_ok` failure when biome files scanned > 0 and sculpted_checked == 0; tightened `ROAD_SPAN_EXEMPT_RE` (`gate|sign|plaza`) and `_is_water_feature_name` also applied to instanced `.tscn` root names. Replace `V3_FOLIAGE` with maro-clean fluffy paths and ban `maro_hero_tree_{emerald,blossom,meshy}`. Absent files in synthetic tmp_path roots pass cleanly (skipped), not crash.

## Acceptance criteria

- [ ] `pytest tests/test_verify_hunting_zone_stage1.py` passes with positive and negative tests for all 4 checks, the 3 guardrails, and the legacy blob-tree ban
- [ ] `python3 scripts/verify_hunting_zone_stage1.py --all-scene-zones --skip-gpu-probe` prints `RESULT: PASS` on release/1.40
- [ ] `V3_FOLIAGE` names the maro-clean fluffy paths; `maro_hero_tree_{emerald,blossom,meshy}` anchors/strings fail legacy_foliage_ban
- [ ] Added checks run in under 250 ms per zone
- [ ] `./scripts/precheck.sh --no-install` passes (Gate 1)
