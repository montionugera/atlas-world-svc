---
title: "Formula B Linde P0 fixes: natural neck, boot toe weights, skirt-thigh, ankle robe"
id: F-395
status: refined
from_idea: I-482
---

# Formula B Linde P0 fixes: natural neck, boot toe weights, skirt-thigh, ankle robe

Source brief: `~/OpenBot/Shared/briefs/atlas-formula-b-f395-rig-and-robe.md` (Audy-Preflight PASS
`c0f7c666-6b03-49af-9793-30ea2053785c`). Closes Audy result audit `a7712ee7` + Umi Gate C `4ed121a7`
on `falsifier-findings.md#L155` after F-394.

## Problem

- **P0-1** Giraffe neck + mid-neck sawtooth ring: `collar_top` misses pale-peach / neutral-grey mannequin
  heads (low saturation), so the collar sits too low and shoulders sink; the 24-spoke radial bisect leaves
  sliver needles around the neck ring.
- **P0-2** Heeled-boot toe-stretch spike in Godot `Run`: foot weight sanitizer catches robe hem verts and
  blends Foot->ToeBase non-monotonically / across feet.
- **P0-3** Skirt-vs-thigh clipping in Godot `Walk`/`Run`: `hem_chains()` foot seed band catches ankle-robe
  hem verts; front hem chains do not follow the thighs.
- **Track 2** Owner-approved ankle-length split robe `glaze_singer_robe_v1.glb` replaces the scout source.

## Why now

Owner approved Track 1+2 (2026-12-10 06:54 ICT) and the Rev 3 robe (07:22 ICT); `release/1.40` promotion of
Formula B is held on #L155.

## Sketch

Lane `tooling-tests`, `atelier/asset-forge/**` only, zero C# edits, `$0` (private GLBs stay out of git).
- Mannequin head/neck exclusion by RGB distance to the crown median, alongside the slate mask.
- Natural collar height; neck ring from horizontal ring cuts + band-only subdivide + seat + local smooth.
- Foot sanitizer gated radially to each boot core, left/right hemisphere split, monotonic Foot->ToeBase blend
  forward of the ball; pure functions unit-tested.
- Hem chain foot seed narrowed to the boot band; front hem chains parented to `UpLeg`; thigh-follow blend on
  the front skirt. `sec_*` stays 12, spring links <= 24.
- Recipe scout source -> `glaze_singer_robe_v1.glb`; rebuild scout, vanguard, hair.

## Acceptance criteria

- [ ] Recipe `outfit_elf_hearthbloom_scout.source` = `glaze_singer_robe_v1.glb`; rebuilt scout, vanguard and `hair_elf_glaze_bob` GLBs in `game-client/studio-cache/` (never committed).
- [ ] Live `formula_b_gates.mjs` against `studio-cache` 22/22 PASS (budgets: <= 9,300 tris no-capelet, <= 2.8 MiB, <= 15,000 combined, spring links <= 24, neck seam step <= 3.0 mm, poke <= 0.5 mm).
- [ ] Neck: collar top at a natural height (report `collarTopFrac` ~0.865-0.870 H, cut above the 1.1170 m seam ring); no radial spoke faces (report `spoke_faces_added` = 0).
- [ ] Foot weights: no robe-hem vertex bound to `Foot`/`ToeBase`; zero cross-hemisphere foot weight; Foot->ToeBase monotonic forward of the ball (unit tests in `formula-b-masks.test.mjs`).
- [ ] Hem chains: foot seed band excludes robe hem; front chains parented to `LeftUpLeg`/`RightUpLeg`; `sec_*` = 12.
- [ ] `atelier/asset-forge` `npm test` 0 fail; repo `node --test` suites touched pass; zero C# edits; `validate_org.py check-diff --lane tooling-tests` OK.
- [ ] Fresh Blender `clay_turnaround_sheet.png`, `glaze_singer_textured_sheet.png`, `azure_vanguard_textured_sheet.png` and real windowed Godot 4.7 Forward+ `godot/w2c_{hearthbloom_scout,cala_knight,base_unequipped}.png` in `~/OpenBot/Shared/reviews/atlas-world-svc/formula-b-pilot/`, inspected directly (neck closeups, Run row).
- [ ] `psrw ship --no-deploy` Gate 1 green onto `release/1.40`; not promoted.
