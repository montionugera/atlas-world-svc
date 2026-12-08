---
title: "Route-vs-obstacle overlap gate in check_content"
id: F-358
status: refined
from_idea: I-445
---

# Route-vs-obstacle overlap gate in check_content

## Problem

v3 `content/maps/*.json` can ship a `routes[]` segment that runs through a `staticObstacles[]` box or a solid `props[]` collider. Nothing in Gate 1 catches it.

## Why now

Approved from the Orbi 72h blocker analysis (brief `atlas-world-route-obstacle-gate.md`).

## Sketch

Add `checkUnifiedMapRoutes` to `scripts/check_content.mjs`: analytic segment-vs-AABB distance, fail when `dist < width/2 - 1e-4`. Per-row `(mapId, routeId, kind:id)` waivers for the legacy v3 maps only; stale waivers fail. Tests in `scripts/tests/check_content.test.mjs`. Touches only those two files.

## Acceptance criteria

- [ ] `node --test scripts/tests/check_content.test.mjs` passes, covering clean, overlap, graze, solid-prop, non-solid-prop and stale-waiver cases
- [ ] `node scripts/check_content.mjs` reports 0 failures on release/1.38
- [ ] `validate_org.py check-diff --lane tooling-tests` passes with 2 files
- [ ] `./scripts/precheck.sh --no-install` passes
