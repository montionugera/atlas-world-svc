---
title: "Gate 1 correctness patch: precheck full-mode, no SKIP, promote-glb counts (task 613)"
id: F-434
status: refined
from_idea: I-523
---

# Gate 1 correctness patch: precheck full-mode, no SKIP, promote-glb counts (task 613)

## Problem

Gate 1 (`scripts/precheck.sh`) full-mode correctness gaps found by Alle Tier-2 preflight (task #613): sections can SKIP silently, promote-glb test counts are unchecked, Storybook smoke 9/9 is unasserted.

## Why now

Preflight PASS on diff 56f72f87; must land on release/1.46 before further Gate 1 reliance.

## Sketch

Apply ATLASWORLD-613-GATE1-SMALLDIFF-small-v2.diff (3 files: scripts/precheck.sh, precheck-full-mode.test.mjs, precheck-pipeline-char.test.mjs). No speed fast-path.

## Acceptance criteria

- [ ] The 3 precheck test suites pass under PRECHECK_FULL=0 and PRECHECK_FULL=1
- [ ] A real PRECHECK_FULL=1 Gate 1 exits 0 with 0 SKIP sections, promote-glb nonzero tests, Storybook 9/9
