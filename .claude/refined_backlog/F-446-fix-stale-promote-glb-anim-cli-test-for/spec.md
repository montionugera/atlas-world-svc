---
title: "Fix stale promote-glb anim CLI test for F-441 playback report"
id: F-446
status: refined
from_idea: I-535
---

# Fix stale promote-glb anim CLI test for F-441 playback report

## Problem
F-441 made `--playback-report` mandatory for animationLibrary promotes. `scripts/tests/promote-glb-anim-cli.test.mjs` was not updated, so Gate 2 fails 2 of its 3 tests and release/1.48 cannot promote.

## Design
Test-only: write a passing playback report for the fixture in the mock repo and pass `--playback-report`. `scripts/promote-glb.mjs` is unchanged.

## Acceptance criteria
- [ ] `node --test scripts/tests/promote-glb-anim-cli.test.mjs` passes 3/3.
- [ ] No production code changes.
