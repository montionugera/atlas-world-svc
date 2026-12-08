---
title: "Make audit_town_plan selftest and Hearthbloom tests compatible with live local creeks"
id: F-348
status: refined
from_idea: I-435
---

# Make audit_town_plan selftest and Hearthbloom tests compatible with live local creeks

## Problem

Gate 1 on `feat/F-347` (`cinnamon-mill-creek` Step 0-5) fails: `tests/test_audit_town_plan.py`
`TestHearthbloomStep4` assumes Hearthbloom Step 4 has no NW creek at `town-cinnamon-mill-haven`, and
`run_selftest()` hardcodes NW (`cx - over_r, cy - over_r`) for mutations M4a/M4b, so once the creek is
real those mutations stop being "unbacked". `main()` also silently ignores a second positional path
(Audy F-345 P2 advisory).

## Why now

F-347 cannot ship until these tests are creek-agnostic. Lane `tooling-tests`, brief
`TASK-ATLASWORLD-FIX-AUDIT-TESTS-CREEK`.

## Sketch

Two files only: `scripts/audit_town_plan.py`, `tests/test_audit_town_plan.py`. `run_selftest()` picks
the first compass direction without an inbound Step 4 waterway for M4a/M4b. `main()` rejects
`len(paths) != 1` with exit 2. Tests strip `cinnamon-mill-creek` for the pre-creek contract and add a
selftest-with-creek case and a two-positional-paths CLI case.

## Acceptance criteria

- [ ] `run_selftest()` uses an unbacked compass direction for M4a/M4b when Step 4 is given
- [ ] `--selftest` reports 8/8 mutations caught on a Step 4 doc that already holds `cinnamon-mill-creek` NW of `town-cinnamon-mill-haven`
- [ ] Two positional paths without `--step4` exit 2 with a usage error
- [ ] `TestHearthbloomStep4` passes both before and after F-347 lands (creek stripped for pre-creek tests)
- [ ] `python3 -m pytest tests/test_audit_town_plan.py` passes; Gate 1 passes; `validate_org.py check-diff --lane tooling-tests` reports 2 files within scope
