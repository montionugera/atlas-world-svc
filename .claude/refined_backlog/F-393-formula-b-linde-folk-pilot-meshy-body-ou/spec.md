---
title: "Formula B Linde Folk pilot: Meshy body+outfit, VRoid CC0 head/hair, Godot spring cloth"
id: F-393
status: refined
from_idea: I-480
---

# Formula B Linde Folk pilot: Meshy body+outfit, VRoid CC0 head/hair, Godot spring cloth

Source brief: `~/OpenBot/Shared/briefs/atlas-formula-b-linde-pilot.md` (Audy §4 GO WITH NOTES, 2026-12-09).

## Problem

The F-386/F-389/F-390 hero elf outfits are `conform()`-squashed onto the VRoid body, keep cool-slate mannequin
skin on bare limbs, show only partial body masks, and cannot carry coat-tail spring bones: `EquipOutfit` rebinds
every bind onto the master skeleton and fails closed on any `sec_*` bone. Head/neck seating uses hardcoded 0.94 m
constants (`modular_vroid_head.py`: `collar_z=0.764`, `base_s=0.455`, hair weight band `0.805..0.500`).

## Why now

Two verified `$0` Linde Folk Meshy GLBs are on disk (Glaze Singer, Azure Vanguard); F-392 made
`character_scale_law` the single height source (`scripts/lib/scale_anchor.py`, lunar = 1.40 m).

## Sketch

- **Lane A (Blender 4.5 headless):** `atelier/asset-forge/scripts/build_formula_b_character.py` + JSON recipe.
  Cut the Meshy head at the collar, scale feet-to-collar so the collar seats under the base `neck` joint read
  from the built base GLB (height from `scale_anchor`), quadriflow remesh, Smart UV + Cycles DIFFUSE color bake
  to one 1024² BaseColor, data-transfer normals, re-tint mannequin-grey skin texels to the VRoid FaceMesh tone,
  `ARMATURE_AUTO` onto the 24-joint master rest pose, coat-tails on `sec_hem_*`, capelet on `sec_cape_*`.
  Outputs keep the shipped slot ids (`outfit_elf_hearthbloom_scout` = Glaze Singer,
  `outfit_elf_silvercrest_vanguard` + `outfit_elf_cala_knight` alias = Azure Vanguard) in the gitignored
  `game-client/studio-cache/`; raw Meshy GLBs never enter git. `modular_vroid_head.py` derives its constants
  from `scale_anchor` instead of 0.94 m literals.
- **Lane B (Godot):** `EquipOutfit` keeps a parity-checked `partSkeleton` for outfits with `sec_*` bones, copies
  the 24 core poses from `MasterSkeleton` each frame, and attaches `SecondarySpringPhysics(partSkeleton, Master)`.
  `SecondarySpringPhysics` collider radii scale from the collider skeleton span. `forge.config.json`
  `kinds.outfitPart.maxExtraBones = 12`. Probe + wardrobe hide all 5 body regions for Formula B outfits.

## Acceptance criteria

- [ ] Builder reads height only from `scale_anchor` (no `0.94`/`1.10` scale literals in the new code or in `modular_vroid_head.py`).
- [ ] Neck gate (<1 s): every outfit's collar top is below `neck_z + 0.25 * (Head_z - neck_z)` of the base rig.
- [ ] Mesh gate (<1 s): 0 open boundary loops at boots/bodice, 0 `HairBack` vertices outside the bangs volume, combined active tris <= 15,000.
- [ ] Budgets: outfitPart <= 8,800 tris (9,300 without capelet), <= 2.80 MB, one 1024 px BaseColor, <= 12 `sec_hem_*`/`sec_cape_*` bones, no `sec_coat_*`; capelet <= 500 tris, <= 6 `sec_cape_*`.
- [ ] `atelier/asset-forge` `npm test` and `validate.mjs --manifest game-client/assets/manifest.json` pass.
- [ ] Godot `ATLAS_VERIFY_MODULAR_OUTFIT=1` prints `MODULAR_OUTFIT_VERIFY RESULT: PASS`, covering hair swap, Glaze Singer <-> Azure Vanguard swap, 5-region masks, and non-zero coat-tail spring deflection with 0 leg clip.
- [ ] Renders: `~/OpenBot/Shared/reviews/atlas-world-svc/formula-b-pilot/clay_turnaround_sheet.png` (4-view clay + neck/chest/boots close-ups), `glaze_singer_textured_sheet.png`, `azure_vanguard_textured_sheet.png`; `jev_qa` run, <= 2 polish rounds.
- [ ] `psrw ship --no-deploy` Gate 1 green.
