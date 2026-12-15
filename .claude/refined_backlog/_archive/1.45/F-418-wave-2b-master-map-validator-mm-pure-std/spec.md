---
title: "Wave 2B master-map validator (MM-*) pure-stdlib + pytest + precheck wiring (R8 Pass 1)"
id: F-418
from_idea: I-507
status: refined
---

# I-507: Wave 2B Master Map Validator (`MM-*`, Pure Python Stdlib + Pytest + Precheck Wiring — R8 Pass 1)

## Problem
Continent 01 2D Master Map (`content/schemas/world-master-map.schema.json`) has no executable validator (`scripts/master_map/validate_master_map.py`) in `atlas-world-svc`, so Wave 4 (`Scale & Footprints`) and subsequent waves cannot enforce `MM-*` invariants or run automated validator tests in Gate 1 (`scripts/precheck.sh`).

## Why now
Review R0-1 Decisions 3–8 were approved (`2026-12-14`) and Zoni is starting Wave 4 (`#532`). Alle §4 Preflight (`Audy-Preflight: PASS dcee286c`) cleared this `tooling-tests` single-lane Pass 1 slice.

## Proposed approach
Implement self-contained pure Python 3 stdlib `scripts/master_map/validate_master_map.py` (19-keyword Draft 2020-12 schema subset + `parse_constant`, canonical `MM-K01`/`MM-K02` lock hash, NW Y-down positive algebraic shoelace & `atan2(dx, -dy) % 360`, ear-clipping non-convex polygon overlap + island hole subtraction, `MM-S01..S08`/`MM-G01..G08`/`MM-R01..R07`/`MM-RD01..RD06`/`MM-L01..L06`/`MM-K01..K04`, Alle L1/L2/L3, explicit `SKIP`, exit codes `0/1/2`), add `tests/test_validate_master_map.py`, and wire pytest into `studio_hierarchy()` in `scripts/precheck.sh:536-548`.

## Acceptance criteria
- [ ] `scripts/master_map/validate_master_map.py` runs under Homebrew `python3` 3.13.7 with zero third-party deps (`shapely`/`jsonschema` not required), supports `--stage draft|lock`, `--schema`, `--topology`, `--signoff-ledger`, `--repo-root`, `--json-out`, and exits `0` (pass), `1` (fail), or `2` (incomplete).
- [ ] Enforces all 19 Draft 2020-12 keywords in `world-master-map.schema.json` (incl. `exclusiveMaximum` and `minLength`), canonical `MM-K01`/`MM-K02` lock hash, NW Y-down winding/bearing parity with Wave 2C, non-convex ear-clipping overlap, Alle L1/L2/L3, and `▲` WARN-in-draft / FAIL-in-lock promotion.
- [ ] `python3 -m pytest tests/test_validate_master_map.py -q -p no:cacheprovider`, `node --test scripts/tests/precheck-groups.test.mjs`, and full `./scripts/precheck.sh` (Gate 1) pass with `HOLD #428` intact (zero `game-client/` or GLB edits).
