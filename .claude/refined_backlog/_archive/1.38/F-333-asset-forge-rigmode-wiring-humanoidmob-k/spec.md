---
title: "asset-forge rigMode wiring: humanoidMob kind default + validateManifest forwarding"
id: F-333
status: refined
from_idea: I-419
---

# asset-forge rigMode wiring: humanoidMob kind default + validateManifest forwarding

E-014 Slice 3 Prep B, `tooling-tests` lane. Touches only `atelier/asset-forge/{forge.config.json,validate.mjs,tests/**}`.

## Problem

`validateGlb` only applies the humanoid rig checks (core bones, `sec_*` grammar, skin weights) when the caller passes `rigMode: "humanoid"`. `validateManifest()` never forwards a `rigMode`, and `forge.config.json` has no kind-level `rigMode`, so a `humanoidMob` entry in `game-client/assets/manifest.json` (e.g. `hobgoblin_h3.glb`) is validated without humanoid mode and the CLI needs a manual `--rig-mode humanoid`.

## Why now

E-014 Slice 3 is about to add `hobgoblin_h3.glb` (kind `humanoidMob`) to the manifest. Audy §4 Preflight showed it passes with `rigMode="humanoid"` (0 FAILs); the manifest path must apply the same mode before the asset lands.

## Sketch

- `forge.config.json`: `kinds.humanoidMob.rigMode = "humanoid"`.
- `validate.mjs` `validateManifest`: pass `rigMode: entry.rigMode ?? config.kinds[entry.kind]?.rigMode ?? null`.
- `validate.mjs` `validateGlb`: when `opts.rigMode` is omitted, default to `kindConfig.rigMode ?? null` (so the CLI without `--rig-mode` matches the manifest path).
- No existing check is removed or loosened.

## Acceptance criteria

- [ ] `forge.config.json` `kinds.humanoidMob.rigMode === "humanoid"`.
- [ ] A unit test in `atelier/asset-forge/tests/` proves `validateManifest` applies the kind-level `rigMode` (humanoidMob entry on a non-humanoid fixture reports `humanoid rig mode missing required core bones`).
- [ ] The same test proves an entry-level `rigMode` overrides the kind default (entry `rigMode: "h1-vrm"` reports `skeleton-sec-hair`).
- [ ] `(cd atelier/asset-forge && npm test)` passes 100%.
- [ ] `node atelier/asset-forge/validate.mjs /private/tmp/e014_slice3/v2_wave3/h3/hobgoblin_h3.glb --kind humanoidMob` (no `--rig-mode`) prints 0 FAILs, and `validateManifest` on a manifest holding that file as `humanoidMob` returns 0 failures.
- [ ] `validate_org.py check-diff --lane tooling-tests --base release/1.38` prints `OK: tooling-tests`.
- [ ] `./scripts/precheck.sh --no-install` exits 0 (Gate 1), `PSRW_GATE_SLOTS`/`PRECHECK_FULL` unset.
