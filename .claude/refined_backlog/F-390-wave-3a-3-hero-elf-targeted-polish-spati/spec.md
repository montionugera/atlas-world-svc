---
title: "Wave 3A-3 hero elf targeted polish: spatial trims, slim scout, draped capelet, bangs"
id: F-390
status: refined
from_idea: I-477
---

# Wave 3A-3 hero elf targeted polish: spatial trims, slim scout, draped capelet, bangs

Brief: `~/OpenBot/Shared/briefs/atlas-elf-hero-wave3a3-polish.md`. Lane `tooling-tests` (`atelier/asset-forge/**`). `$0`: pure Blender script polish on the already-downloaded Round-1 Meshy inputs.

## Problem

`falsifier-findings.md` L139 (Pro cold QA 4.5/10, 4 P0 / 3 P1) on the F-389 build:
- **P0** `is_grey()` deletes light cloth faces (collar, shoulders, boots, wrists): holes, and Vanguard X is 36.8 mm asymmetric with a 3.4 mm right-wrist overlap.
- **P0** Scout waist/thighs bloated (`X=[-0.193,+0.103]`), unrequested `WrapLeft`/`WrapRight` cuffs and boxy `Satchel`.
- **P0/P1** Vanguard capelet is a stiff 133-vert slab with a 14 cm drop.
- **P1** fringe reads as 9 sparse comb teeth.

## Sketch

- Replace colour deletion with spatial trims: head above the collar plane, hands beyond symmetric wrist planes, Scout bare arms beyond symmetric cap-sleeve planes; symmetric L/R X clip.
- Slim Scout torso/hips/thighs towards the base silhouette; drop wraps and satchel.
- Rebuild the capelet as a curved shoulder-hugging half-cape (350-600 tris, Spine + <= 6 `sec_cape_*`, 22-28 cm drop, silver hem).
- 12-16 wider overlapping tapered bang strips.

## Acceptance criteria

- [ ] Both outfits: `|abs(minX) - abs(maxX)| <= 0.01 m` (target 5 mm).
- [ ] Vanguard sleeve overlaps the base hand mesh by `>= 15 mm` on both wrists.
- [ ] No `Wrap*` / `Satchel` objects; no Tops in Head / Shoes in Legs.
- [ ] Scout `|X| <= 0.135 m` at skirt hem, thighs `|X| <= 0.072 m`.
- [ ] Capelet 350-600 tris, <= 6 `sec_cape_*` bones, 22-28 cm drop.
- [ ] Fringe 12-16 strips, hair within the `hairPart` budget.
- [ ] Regression tests in `elf-hero-builder.test.mjs`; `npm test`, `validate_org.py check-diff --lane tooling-tests`, Gate 1 pass.
- [ ] Contact sheet `wave3a3-elf-hero-dressed-contact-sheet.png` + `jev_qa` (<= 2 rounds).
