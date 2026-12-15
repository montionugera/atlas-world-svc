---
title: "Validate promote-glb --anims kind/state map and GLB clips during prepare (#619)"
id: F-436
from_idea: I-525
status: refined
---

# I-525 — Validate promote-glb --anims kind/state map and GLB clips during prepare (#619)

## Problem
Alle HIGH finding `FF-20261215-0219498e213f`: invalid `--anims` (`idle=123`, `idle="absent"`, unknown state key, or modular kind with `--anims`) passes `prepare()` in `scripts/promote-glb.mjs`, returns exit 0 on fresh `--dry-run`, and executes live Studio `POST` / `keep PUT` writes before failing in `intake()`.

## Why now
Blocks all future `--anims` promotions on `atlas-world-svc` `release/1.46`.

## Approach
Export and reuse `checkAnims` from `atelier/asset-forge/intake.mjs` inside `scripts/promote-glb.mjs` `prepare()`, reject non-null `anims` on modular kinds, and verify every named clip in `anims` exists in the local GLB's `animations` list before `tokenFn()` or any Studio `fetchImpl` call.

## Acceptance criteria
- [ ] Invalid `--anims` (`idle=123`, `idle="absent"`, unknown state key, modular kind with `--anims`) rejects in `prepare()` with 0 `tokenFn`, 0 `fetchImpl`, and 0 `intakeFn` calls across dry-run, fresh upload, and reuse paths.
- [ ] Valid `--anims` referencing real GLB clip name(s) (string or non-empty string array) passes `prepare()`.
- [ ] `node --test scripts/tests/promote-glb.test.mjs scripts/tests/promote-glb-denylist.test.mjs atelier/asset-forge/tests/intake.test.mjs` passes 100%.
