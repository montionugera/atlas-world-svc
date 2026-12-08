---
title: "E-014 Slice 3 Wave 1: pin 7 pilot GLBs as Asset Studio pull-only manifest entries + EntityView true scale for h1Vrm/humanoidMob"
id: F-335
status: refined
from_idea: I-421
---

# E-014 Slice 3 Wave 1: pin 7 pilot GLBs as Asset Studio pull-only manifest entries + EntityView true scale for h1Vrm/humanoidMob

## Problem

The 7 verified E-014 Slice 3 pilot GLBs (`npc:vivi_h1`, `mob:hobgoblin_h3`,
`mob:frost_wolf_{mvp,raid,elite,normal,minion}`) are not reachable from the Godot client:
`vivi_h1`, `hobgoblin_h3`, `frost_wolf_mvp` and `frost_wolf_raid` have no manifest entry, and the
existing elite/normal/minion entries pin older batch1-v6 bytes. `EntityView.cs` keeps true 1.0f
scale only for `pipelineCharacter`/`creature`, so the new `h1Vrm` (0.939 m) and `humanoidMob`
(1.75 m) kinds would be chibi-rescaled.

## Why now

Prereqs F-332 (taxonomy kinds), F-333 (forge `rigMode`), F-334 (LICENSES.md rows) shipped on
`release/1.38` @ f90885c7. Wave 2 (`tooling-tests`) flips `epic-check.sh` live after this lands.
Brief: `~/OpenBot/Shared/briefs/atlas-world-e014-slice3-wave1-godot-client.md`.

## Sketch

- Bytes uploaded to local Asset Studio (client `atlas-world`, tag `e014-slice3-v2`); disk SHA-256
  matched the brief's pins before upload. No `.glb` bytes in git, no `.thumbs/**` edits (Guard W).
- `game-client/assets/manifest.json`: add/update the 7 entries as F-174 pull-only `studio-private`
  entries (`render: "model3d"`, `source: "Asset Studio library asset <uuid> (client atlas-world);
  bytes not in this repo"`, `tier: "bespoke"`, `scene: res://studio-cache/<sha256>.glb`,
  `pull {from, assetStudioAsset, tag, sha256}`, `anims {idle,walk,run,attack,death}`).
- `game-client/src/World/EntityView.cs`: add `"h1Vrm" or "humanoidMob"` to the true-scale kind set.
- godot-client lane only: exactly those two files change.

## Acceptance criteria

- [ ] `node scripts/studio-pull.mjs` exits 0 and all 7 SHA-256s are present in `game-client/studio-cache/`.
- [ ] `node scripts/check_asset_manifest.mjs` exits 0 (Guards H/T/U/W pass).
- [ ] `node atelier/asset-forge/validate.mjs --manifest game-client/assets/manifest.json` reports 0 FAIL on the 7 pilot entries.
- [ ] `python3 .agents/skills/godot-asset-integration/scripts/audit_godot_imports.py --strict-3d` reports 0 errors.
- [ ] `ATLAS_VERIFY_PIPELINE_CHAR` Godot probe prints `[PipelineCharVerify] VERDICT PASS`.
- [ ] `validate_org.py check-diff --lane godot-client --base release/1.38` passes; diff is only the 2 owned files.
- [ ] `./scripts/precheck.sh --no-install` exits 0 with `PSRW_GATE_SLOTS`/`PRECHECK_FULL` unset.
