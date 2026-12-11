---
title: "Wave 2b whole-body hero polish: collar UV reprojection, EB01/EB03 brow sync, mouthless philtrum"
id: F-406
status: refined
from_idea: I-494
---

# Wave 2b whole-body hero polish: collar UV reprojection, EB01/EB03 brow sync, mouthless philtrum

Source brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-whole-body-wave2b-polish.md` (TASK-ATLASWORLD-WHOLE-BODY-CHAR-W2B, Audy-Preflight PASS ed2c4d01, Owner-Budget-Override 2026-12-11T07:21+07:00, $0 external credits).

## Problem

F-403 (Wave 2 hero outfits) failed visual QA at 6.0/10 (`wave2-vision-qa-r2.json`):
- P1: the neck-to-collar join shows a horizontal tone edge and smeared dark/light collar trim (border recolouring in `bridge_neck` / `donor_uv`).
- P1: EB01 and EB03 eyebrows are indistinguishable: regenerated brow PNGs went only to gitignored `studio-cache/`, while Godot loads the stale git-tracked `res://assets/characters/face/eyebrow_*.png`.
- P2: a pale wedge under the nose passes `MOUTH_TOL = 0.10`.

## Why now

Owner approved Wave 2b (2026-12-11 07:21+07:00), $0 credits, surgical polish on existing F-403 GLBs.

## Sketch

- `tooling-tests`: collar-rim UV re-projection + matched neck normals/skin gradient in `build_whole_body_wave2.py`; wig symlink cleanup in `finally:`; EB01 gentle curve vs EB03 angled arch with boosted alpha; `MOUTH_TOL 0.05` + luminance-matched philtrum inpaint in `build_whole_body_pilot.py`; tests in `whole-body-outfit.test.mjs`.
- `godot-char-battle`: sync brow PNGs into `game-client/assets/characters/face/`; tighter forehead/neck close-up framing in `ModularOutfitVerify.cs`.

## Acceptance criteria

- [ ] `MOUTH_TOL == 0.05`; mouth UV patch assertion passes on all 3 GLBs with luminance-matched inpaint (test covers it).
- [ ] `eyebrow_01_soft_arch.png` and `eyebrow_03_confident.png` differ in silhouette (test measures alpha/shape contrast) and the git-tracked copies under `game-client/assets/characters/face/` equal the regenerated ones.
- [ ] Collar rim UVs re-projected; neck/collar bridge has no open edges and no tone step; `validate.mjs --kind wholeBodyOutfit` 0 errors, each GLB `<= 15k` tris, `<= 3 MB`.
- [ ] Wig symlink cleanup runs in a `finally:` block.
- [ ] `audit_godot_imports.py --strict-3d` RC=0; live Godot `ATLAS_VERIFY_MODULAR_OUTFIT=1` prints `MODULAR_OUTFIT_VERIFY RESULT: PASS` with tighter brow/neck close-ups.
- [ ] `vision_qa` >= 8.0/10 with 0 P0 / 0 P1, saved to `whole-body-pilot/wave2b-vision-qa.json`.
- [ ] Full Gate 1 via `psrw ship --no-deploy`; refreshed GLBs + `elf_f_whole_body.slots.json` copied to `_release/game-client/studio-cache/` and `~/.local/state/atlas-lane/F-403-wave2-cache/`. Stop before promote.
