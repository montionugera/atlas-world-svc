---
title: "CI flow hygiene: precheck Node floor check, soft promote reminder at 8 shipped, retire F-298/F-367"
id: F-384
status: refined
from_idea: I-471
---

# CI flow hygiene

## Problem

`scripts/precheck.sh` never checks the local Node major against `.release.json` `nodeMajor` (18, the CI pin). It also gives no nudge to promote as a release accumulates shipped features. F-298 and F-367 are superseded but still `open` in the catalog.

## Why now

Retro Batch 2 auto-go (brief `atlas-ci-flow-hygiene`, Audy preflight PASS 123c25f3).

## Sketch

1. `precheck.sh`: read `nodeMajor` from `.release.json`; exit 1 only if local Node major < it; warn (exit 0) when higher. `.release.json` is not edited.
2. `precheck.sh`: print a non-blocking notice when the current release has >= 8 `shipped` features in `_catalog.json`.
3. `_catalog.json`: retire F-298 and F-367 with the F-258 schema.
4. Both checks are reachable via `precheck.sh --check-node-pin` and `--promote-reminder` so unit tests can drive them.

## Acceptance criteria

- [ ] `bash -n scripts/precheck.sh` passes
- [ ] Node major below the pin exits 1 with an actionable message; above the pin warns and exits 0; equal passes silently
- [ ] Promote reminder prints at >= 8 shipped for the current release, is silent below 8, and never changes the exit code
- [ ] F-298 and F-367 are `retired` with `claimed_by` null, `release_version` null and a `retired_note`
- [ ] New unit tests pass, `scripts/tests/node-pin.test.mjs` still passes
- [ ] `./scripts/precheck.sh` GATE 1 PASS
