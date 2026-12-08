---
id: F-354
title: "Move 250-px map pipeline pytest temp dirs from .claude/state to build"
from_idea: I-441
status: refined
---

## Problem
`tests/test_l0_derived_map_pipeline.py` (lines 598 and 610, added by F-349) creates temporary diagnostic directories under `ROOT / ".claude" / "state" / "pytest-ev-250"` and `"pytest-bp-250"` because `scripts/step5_qa_gate.py` bans `/tmp`. Each test deletes only its leaf folder, leaving an empty `.claude/state/` directory inside every feature worktree after Gate 1 (`precheck.sh`).

## Goal
Relocate both temporary pytest output directories to `ROOT / "build" / "pytest-ev-250"` and `ROOT / "build" / "pytest-bp-250"` (`build/` is already gitignored at `.gitignore:12`, allowlisted by `psrw` `worktree_gc`, and outside `BANNED_QA_ROOTS`).

## Acceptance criteria
- [ ] `tests/test_l0_derived_map_pipeline.py` uses `ROOT / "build" / "pytest-ev-250"` and `ROOT / "build" / "pytest-bp-250"`.
- [ ] Running `python3 -m pytest tests/test_l0_derived_map_pipeline.py -q` exits 0 and does not create `.claude/state/`.
- [ ] `psrw ship --no-deploy` passes Gate 1 and tears down the feature worktree cleanly.
