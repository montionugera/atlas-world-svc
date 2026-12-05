---
title: "Register h1Vrm and humanoidMob kinds in asset taxonomy (E-014 slice 3 prep A)"
id: F-332
status: refined
from_idea: I-418
---

# Register h1Vrm and humanoidMob kinds in asset taxonomy (E-014 slice 3 prep A)

Source brief: `~/OpenBot/Shared/briefs/atlas-world-e014-slice3-prepA-content-docs.md` (Audy §4 Preflight `c02d9f84-e09b-4ad6-a1c1-a5a09e56b223`).

## Problem

`scripts/check_asset_manifest.mjs` (taxonomy guard, ~line 690) rejects any manifest key whose kind is not listed in some `content/asset-taxonomy.json` section's `kinds`. E-014 Slice 3 Wave 1 (`godot-client`) adds pilot humanoid manifest entries of kind `h1Vrm` and `humanoidMob`; today `sections[id="character"].kinds` is `["character", "pipelineCharacter"]`, so those entries would fail.

## Why now

Audy §4 Preflight prescribed this registration before Slice 3 Wave 1 starts.

## Sketch

Append `"h1Vrm"` and `"humanoidMob"` to `sections[id="character"].kinds`. Lane `content-docs`: the only file touched is `content/asset-taxonomy.json`. No script, client, or test change.

## Acceptance criteria

- [ ] `content/asset-taxonomy.json` parses as JSON and `sections[id="character"].kinds` == `["character", "pipelineCharacter", "h1Vrm", "humanoidMob"]`.
- [ ] `validate_org.py check-diff --org .claude/team-org.json --lane content-docs --base release/1.38` prints `OK: content-docs (1 file(s) within scope)`.
- [ ] Gate 1 (`./scripts/precheck.sh --no-install`, `PSRW_GATE_SLOTS`/`PRECHECK_FULL` unset) exits 0.
- [ ] Committed on `feat/F-NNN`, `git status --short` empty; stop before `psrw ship` for Audy §4 Result Audit.
