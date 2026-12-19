---
title: "Post-promotion live serving parity guard (#709, incident #191)"
id: F-443
status: refined
from_idea: I-532
---

# Post-promotion live serving parity guard (#709, incident #191)

## Problem

After a promotion nothing proves, fail-closed, that the live Inspector (:4177) serves the promoted bytes from the
expected checkout. A stale `_release` mount or a cold `studio-cache` passes unnoticed.

## Why now

Incident #191. Task brief: `OpenBot/Shared/briefs/atlas-post-promote-parity-guard-709.md` (the approved spec).

## Sketch

New read-only `scripts/verify-post-promote-parity.mjs`, unit tests wired into Gate 1, usage in README.
Out of scope: `run_playtest.sh`, `studio-pull.mjs` override logic, `tools/town_pipeline_v3/`, `PlaytestSandboxVerify.cs`.

## Acceptance criteria

- [ ] `--base/--head` or `--all-pull-entries`, `--inspector-url` default `http://127.0.0.1:4177`
- [ ] Fails on degraded `/api/index` or a `sources.world` mode/branch/sha mismatch
- [ ] Fails on a missing or mismatched `studio-cache/<sha>.glb` on `main` or `_release`
- [ ] Fails on non-200 or wrong served SHA, including `internal_rig` keys
- [ ] `node --test` suite wired into `scripts/precheck.sh`; documented in README
