---
title: "E-014 Slice 3 Wave 2: live check_e014 assertions in epic-check.sh for the 7 pinned pilot entries"
id: F-337
status: refined
from_idea: I-423
---

# E-014 Slice 3 Wave 2: live check_e014 assertions in epic-check.sh for the 7 pinned pilot entries

## Problem

`scripts/epic-check.sh` `check_e014` still ends with a fail-closed stub (`return 1`), so
`psrw epic verify E-014` can never pass, and nothing asserts that the 7 Slice 3 pilot entries
(`npc:vivi_h1`, `mob:hobgoblin_h3`, `mob:frost_wolf_{mvp,raid,elite,normal,minion}`) stay pinned
in `game-client/assets/manifest.json`.

## Why now

Wave 1 (F-335) shipped the 7 pull-only `studio-private` entries on `release/1.38` @ 1a7bdb9e.
Brief: `~/OpenBot/Shared/briefs/atlas-world-e014-slice3-wave2-tooling-tests.md`.

## Sketch

- New `scripts/epic-check.sh E-014-manifest [manifest]` mode: one node assertion over the 7 keys
  (expected `kind`: `h1Vrm` / `humanoidMob` / `creature`; `license: studio-private`;
  `render: model3d`; `pull.from: asset-studio`; `pull.sha256` 64-hex, unique across the 7;
  `scene == res://studio-cache/<sha256>.glb`).
- `check_e014`: manifest assertion, `studio-pull.mjs`, `check_asset_manifest.mjs`, asset-forge
  `npm test`, `validate.mjs`, `audit_godot_imports.py --strict-3d`, `ATLAS_VERIFY_PIPELINE_CHAR`,
  then PASS; stub removed.
- `scripts/tests/epic-check-e014.test.mjs`: real manifest passes; mutated copies (missing key,
  wrong kind, bad sha, scene/sha mismatch, wrong license) fail.
- tooling-tests lane only: exactly those two files change.

## Acceptance criteria

- [ ] `bash -n scripts/epic-check.sh` exits 0.
- [ ] `node --test scripts/tests/epic-check-e014.test.mjs` passes (pass + each mutation fails).
- [ ] `scripts/epic-check.sh E-014` exits 0 and prints the E-014 PASS line.
- [ ] `psrw epic verify E-014` exits 0.
- [ ] `validate_org.py check-diff --lane tooling-tests --base release/1.38` passes; diff is only the 2 owned files.
- [ ] `./scripts/precheck.sh --no-install` exits 0 with `PSRW_GATE_SLOTS`/`PRECHECK_FULL` unset.
