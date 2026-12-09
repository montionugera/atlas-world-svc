---
title: "Hero female elf modular builder (VRoid CC0 base+hair) and godot-verify textureless GLB guard"
id: F-386
status: refined
from_idea: I-473
---

# Hero female elf modular builder (VRoid CC0 base+hair) and godot-verify textureless GLB guard

## Problem

The F-379 elf modular pilot (`build_elf_modular_pilot.py`) builds every piece from procedural tubes and reads ~5-6/10 against `race-elf.png` / `elf-swordsman.png`. Separately, `scripts/godot-verify.sh:63-65` deletes a studio-cache `.glb.import` whenever no `<name>_*.jpg|png` sidecar exists, so a legitimately textureless GLB is force-re-imported (~40 s) on every run (L116 L2).

## Why now

Wave 3A-1 (#298) of the Hero Female Elf plan Rev 3 (`OpenBot/Shared/reviews/atlas-world-svc/stage3-hero-female-elf-modular-sculpt-plan.md`, brief `wave3a-tooling-brief.md`, Audy preflight PASS `56d4f6c9`). Wave 3B (godot-client) is gated on this wave's shipped SHA. $0 budget: local CC0 VRoid donors and Blender only.

## Sketch

Lane `tooling-tests` only (`atelier/**`, `scripts/**`, `tests/**`):
1. `atelier/asset-forge/scripts/build_elf_modular_hero.py` (Blender 4.5): license firewall (VRM0 `VRM` extension, `licenseName == CC0`, `commercialUssageName == Allow`, fail-closed otherwise); `HairSample_Female.vrm` face/body -> `char_elf_f_base.glb` (canonical 24 joints + handslots, 5 eye morphs, 5 `Body*Mesh` regions, pointed elf ears, 5 clips); `Sendagaya_Shino.vrm` hair -> `hair_elf_long_wave.glb` (<= 12 `sec_hair_*` bones on `Head`); `elf_f_pilot.slots.json`; auto `stamp.mjs`; `--sync-release-cache`. Outfits: one $0 VRoid-clothing vibe check; if it cannot reach >= 8.0/10 within 2 rounds, emit 2 isolated outfit ref plates for Wave 3A-2 instead of placeholder outfits.
2. `scripts/godot-verify.sh`: only force re-import when the GLB JSON chunk declares `images`.
3. Unit tests: `scripts/tests/` for the guard; pure checks for the license firewall and slot contract.

Generated GLBs stay in gitignored `game-client/studio-cache/` (never committed; public repo).

## Acceptance criteria

- [ ] Commit touches only `atelier/**`, `scripts/**`, `tests/**` (plus psrw bookkeeping)
- [ ] `build_elf_modular_hero.py` refuses a VRM whose license is not CC0/Allow (test against `AvatarSample_A.vrm` and `ondo_girl_preset.vrm` exits non-zero)
- [ ] `char_elf_f_base.glb` <= 5,500 tris / <= 1.1 MB, `hair_elf_long_wave.glb` <= 3,500 tris / <= 0.6 MB, textures <= 1024 px
- [ ] `node atelier/asset-forge/validate.mjs` 0 errors / 0 warnings on every completed GLB; `normalize-characters.mjs --dry` 0 fixes; `intake.mjs` slot meta 0 errors
- [ ] Every completed part matches the base rest pose (<= 1.0 mm, <= 0.1 deg)
- [ ] 4-angle contact sheet beside `race-elf.png` and a `jev_qa` triage recorded
- [ ] Outfits either validated + stamped, or 2 ref plates (`01-hearthbloom-scout-outfit.png`, `02-cala-knight-outfit.png`) delivered with the halt reason
- [ ] `godot-verify.sh` keeps the `.glb.import` of a GLB with no `images`, still forces re-import for one with images; `node --test scripts/tests/<guard>.test.mjs` PASS
- [ ] `npm test` in `atelier/asset-forge` PASS; `./scripts/precheck.sh --no-install` GATE 1 PASS
