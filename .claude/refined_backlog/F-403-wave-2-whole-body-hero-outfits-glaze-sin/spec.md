---
title: "Wave 2 whole-body hero outfits (glaze singer + silvercrest vanguard) with 100% mouthless face"
id: F-403
status: refined
from_idea: I-491
---

# Wave 2 whole-body hero outfits (glaze singer + silvercrest vanguard) with 100% mouthless face

Source brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-whole-body-wave2-hero-outfits.md` (TASK-ATLASWORLD-WHOLE-BODY-CHAR-W2, Audy-Preflight PASS e096736f, Owner-Budget-Override 2026-12-10 20:28+07:00, $0 external credits).

## Problem

Wave 1A/1B (F-401/F-402) ship whole-body outfit pilots on CC0 placeholder dresses. The face still carries the VRoid open mouth slit (32 verts on `F00_000_00_Face_00_SKIN`) and a painted lip line/gloss, which breaks the owner's 100% mouthless in-game character rule (2026-12-10 19:54+07:00). Re-running the pilot builder clobbers every outfit. Audy H4b: idle breathing inflates `eye_color_pixel_delta` / `eyebrow_pixel_delta` in `ModularOutfitVerify.cs`.

## Why now

Owner approved Wave 2 (2026-12-10 20:28+07:00). Hero source GLBs are already generated and audited on disk ($0).

## Sketch

Three lanes from `.claude/team-org.json`:
- `tooling-tests`: `build_whole_body_pilot.py` (`--only`, seal mouth slit, inpaint lips, mouth UV pixel assertion, drop `FaceMouth`); new `build_whole_body_wave2.py` welds the mouthless VRoid head onto the two Meshy hero bodies reusing `build_formula_b_character.py` helpers, merge-writes all 3 outfits into `elf_f_whole_body.slots.json`.
- `godot-core`: `WardrobeModal.cs` registers `outfit:elf_f_glaze_singer`.
- `godot-char-battle`: `ModularOutfitVerify.cs` freezes `Engine.TimeScale` once across the eye/brow capture block, asserts glaze singer, renders `wave2-hero-godot-contact-sheet.png`.

## Acceptance criteria

- [ ] `build_whole_body_pilot.py --only elf_f_hearthbloom_scout` rebuilds only the scout and leaves other outfits' GLBs and slot entries untouched.
- [ ] `open_skin_edges(body) == 0` after `drop_material_polys`; all 5 eye `EXPRESSIONS` morphs intact; `FaceMouth` in `DROPPED_AFTER_BAKE` and excluded from `front_render`.
- [ ] Mouth UV patch (`u 0.38..0.62, v 0.68..0.85`) pixel assertion: no dark lip line, no white gloss, in both builders.
- [ ] `build_whole_body_wave2.py` produces `elf_f_glaze_singer.glb` and `elf_f_silvercrest_vanguard.glb`, each `<= 15,000` tris and `<= 3 MB`, rigged to the 24-bone master skeleton (rest delta `<= 1 mm`), `<= 12` `sec_hem_*` extra bones, capped scalp `>= 3 mm` inside both wigs, dedicated `Face` material.
- [ ] `elf_f_whole_body.slots.json` holds all 3 outfits after the wave2 build.
- [ ] `node --test atelier/asset-forge/tests/whole-body-outfit.test.mjs` passes; `node atelier/asset-forge/validate.mjs --kind wholeBodyOutfit` reports 0 errors on all 3 GLBs.
- [ ] `WardrobeModal.cs` lists `outfit:elf_f_glaze_singer` with the 6 lowercase `hideBodyRegions`.
- [ ] `ModularOutfitVerify.cs` freezes `Engine.TimeScale = 0.0` once over the whole eye/brow capture block and restores it; asserts glaze singer (rebind parity `<= 1 mm`, `sec_hem_*`, 6-region masks, face shader).
- [ ] Live Godot 4.7.2 `ATLAS_VERIFY_MODULAR_OUTFIT=1` exits 0 with `MODULAR_OUTFIT_VERIFY RESULT: PASS` and renders labeled `>= 1536x1024` `~/OpenBot/Shared/reviews/atlas-world-svc/whole-body-pilot/wave2-hero-godot-contact-sheet.png` (no T-pose weapon/shield bars; bare-head mouthless + heterochromia + EB01/EB03 close-ups).
- [ ] `dotnet build` 0/0; `check_content.mjs`, `check_asset_manifest.mjs` 0 fail; `audit_godot_imports.py --strict-3d` RC=0; `validate_org.py check-diff` OK; full Gate 1 via `psrw ship --no-deploy`.
