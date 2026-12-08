---
title: "Fix 3 red CI Node tests: Node 18 import.meta.dirname, in_progress=false work-index, clean-HOME validate_org"
id: F-352
status: refined
from_idea: I-439
---

# Fix 3 red CI Node tests: Node 18 import.meta.dirname, in_progress=false work-index, clean-HOME validate_org

## Problem

GitHub Actions run `47599791707` on `main @ fa5f1a8` (Node 18.20.8, promoted `.release.json`
with `in_progress: false`, clean runner `$HOME`) has red Node tests that pass on the laptop:

1. `scripts/tests/studio-maps-index.test.mjs` uses `import.meta.dirname` (Node >= 20.11), which is
   `undefined` on Node 18 and crashes `path.resolve`.
2. `scripts/tests/observatory-work-and-assets.test.mjs` expects `release=current` to return the
   current version's features even when `.release.json` has `in_progress: false`; the handler
   (`query_work_index`) returns `[]` in that state, so the test fails on `main` after promotion.
3. `scripts/tests/precheck-docs-fastpath.test.mjs` "semantic invalid team-org" relies on
   `~/.claude/skills/wave-team/scripts/validate_org.py` existing in the host `$HOME`; on a clean
   runner `precheck.sh` falls back to `json.tool`, which accepts the dead glob.

## Why now

`main` CI is red. Brief `TASK-ATLASWORLD-MAIN-CI-7-FAILS`, lane `tooling-tests`.

## Sketch

Three test files only. (1) `fileURLToPath(new URL('../..', import.meta.url))`. (2) Branch the
live-repo expectation on `releaseJson.in_progress`, and add a fixture test that calls
`query_work_index(root=tmp)` for both an in-progress and a promoted `.release.json`. (3) The
semantic test writes a stub `validate_org.py` (dead-glob check) into a temp `HOME` and runs
`precheck.sh` with it; the json.tool fallback test stays.

## Acceptance criteria

- [ ] `grep -rn "import\.meta\.dirname" scripts/` returns no match
- [ ] `release=current` assertions hold for both `in_progress: true` and `false`, proven by a fixture test that does not depend on the live `.release.json`
- [ ] the semantic team-org test passes with `HOME=$(mktemp -d)` and still fails precheck on a dead glob
- [ ] `node --test` on the 3 files passes normally and under an empty `HOME`
- [ ] `validate_org.py check-diff --lane tooling-tests` reports 3 files within scope; Gate 1 passes
