---
title: "Wave 3A-2 hero elf outfit conform, hair-card upgrade and base M1/M2 fixes"
id: F-389
status: refined
from_idea: I-476
---

# Wave 3A-2 hero elf outfit conform, hair-card upgrade and base M1/M2 fixes

Brief: `~/OpenBot/Shared/briefs/atlas-elf-hero-wave3a2-conform.md`. Lane `tooling-tests` (`atelier/asset-forge/**`, `scripts/**`, `tests/**`). `$0`: no Meshy/Tripo spend; both Round-1 outfit GLBs are already downloaded outside the repo.

## Problem

F-386 result audit (falsifier-findings.md 2026-12-09, `PASS WITH NOTES`) left two MEDIUM and two LOW items on `build_elf_modular_hero.py`:
- **M1:** 80 tris of `Tops_01_CLOTH` (turtleneck collar) are welded into `FaceMesh` because `HeadSkin` takes every Head/neck face regardless of material, so no outfit can hide it.
- **M2:** 58 tris of `Shoes_01_CLOTH` land in `BodyLegsMesh` instead of `BodyFeetMesh`.
- **L1:** no outfit ingest: the Scout and Silvercrest Vanguard Meshy GLBs are ~8.5-head mannequins with 60 deg arms and cannot mount on the 1.10 m, ~5.9-head base.
- **L2:** the hair fringe is decimated and lumpy (6/10).

## Why now

Wave 3B (`#299` Godot runtime wiring, Stage 3 Cold Visual QA) consumes these GLBs; it needs a base whose regions hide cleanly and outfits that mount on it.

## Sketch

- M1/M2: `HeadSkin` keeps SKIN materials only; `Tops` faces go to `BodyTorsoMesh`, `Shoes` faces to `BodyFeetMesh` (region by material before dominant bone).
- Hair: rebuild the fringe as clean low-poly anime hair cards on the existing `sec_hair` chain rig.
- `--outfit-scout-glb` / `--outfit-vanguard-glb`: trim the mannequin head/neck/hands, lattice-conform to the base body proportions, repose arms to `ARM_DOWN_DEG`, bind to the base skeleton, decimate to `<= 6,000` tris with 1024 px albedo; Scout gets side slits, a hip satchel and wrist wraps; Vanguard gets rigid pauldron/knee-cop weights and a separate `acc_elf_silvercrest_capelet.glb` (Spine mount, `<= 6` `sec_cape_*` bones).
- Slots sidecar (Audy M1): scout hides `torso, legs, feet`; vanguard hides `torso, arms, legs, feet`; capelet carries `rights`.

## Acceptance criteria

- [ ] `FaceMesh` has 0 `Tops` tris and `BodyLegsMesh` has 0 `Shoes` tris in the rebuilt `char_elf_f_base.glb` (builder report asserts it; unit test covers the region routing rule).
- [ ] `hair_elf_long_wave.glb` fringe is rebuilt from hair cards, within the `hairPart` budget (`<= 3,500` tris, the forge.config cap, stricter than the brief's 4,500), rest parity `<= 1.0 mm`.
- [ ] `outfit_elf_hearthbloom_scout.glb`, `outfit_elf_silvercrest_vanguard.glb`, `acc_elf_silvercrest_capelet.glb` built in gitignored `game-client/studio-cache/` from the Meshy inputs, each `<= 6,000` tris, textures `<= 1024 px`, rest parity `<= 1.0 mm` against the base.
- [ ] `elf_f_pilot.slots.json` lists all slots; vanguard `hideBodyRegions == ["torso","arms","legs","feet"]`, scout `["torso","legs","feet"]`; every slot passes `intake.mjs checkSlotMeta` (unit tested).
- [ ] `validate.mjs` 0 errors on all 5 GLBs; `stamp.mjs` stamped.
- [ ] 4-angle dressed contact sheet saved to `~/OpenBot/Shared/reviews/atlas-world-svc/wave3a2-elf-hero-dressed-contact-sheet.png`, `jev_qa` triage run (`<= 2` rounds).
- [ ] `atelier/asset-forge` `npm test`, `scripts/tests/godot-verify.test.mjs`, `validate_org.py check-diff --lane tooling-tests` and Gate 1 pass; no private GLB tracked in git.
