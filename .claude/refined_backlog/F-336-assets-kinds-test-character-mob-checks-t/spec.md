---
title: "assets-kinds test: character:mob checks taxonomy section, not literal kind"
id: F-336
status: refined
epic: E-014
from_idea: I-422
---

# assets-kinds test: character:mob checks taxonomy section, not literal kind

## Problem

`atelier/atlas-world-panels/tests/assets-kinds.test.mjs` (lines 48-54) asserts every
`character:mob` hit has `e.kind === "character"`. F-332 widened the `character`
section in `content/asset-taxonomy.json` to `["character", "pipelineCharacter", "h1Vrm", "humanoidMob"]`,
so on `feat/F-335` (`mob:hobgoblin_h3`, `kind: "humanoidMob"`) the filter correctly
returns the entry and the test fails on the hardcoded literal.

## Why now

E-014 Slice 3 Wave 1 (F-335) pins humanoidMob pilot GLBs; this test must pass on both
`release/1.38` and `feat/F-335` before that slice ships.

## Sketch

Replace the literal with `sectionForEntry(e, taxonomy) === "character"` (the
already-loaded taxonomy) in both the `every` check and the expected-count filter.
Add an in-memory test: a `mob:*` entry with `kind: "humanoidMob"` is included by
`filterByKind(..., "character:mob", taxonomy)`; a `mob:*` `creature` entry is excluded.
Scope: that one test file only (tooling-tests lane).

## Acceptance criteria

- [ ] `node --test atelier/atlas-world-panels/tests/assets-kinds.test.mjs atelier/atlas-world-panels/tests/taxonomy.test.mjs` passes on the feature branch.
- [ ] The `character:mob` test no longer references `e.kind === "character"`; it checks taxonomy section membership.
- [ ] A new in-memory test proves a `mob:*` `humanoidMob` entry is included and a `mob:*` `creature` entry is excluded by `character:mob`.
- [ ] `validate_org.py check-diff --lane tooling-tests --base release/1.38` reports 1 file within scope.
- [ ] Gate 1 (`./scripts/precheck.sh --no-install`) exits 0.
