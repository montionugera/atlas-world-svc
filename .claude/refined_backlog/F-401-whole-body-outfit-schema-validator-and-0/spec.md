---
title: "Whole-body outfit schema, validator and $0 capped-scalp pilot (Wave 1A #336)"
id: F-401
status: refined
from_idea: I-489
---

# Whole-body outfit schema, validator and $0 capped-scalp pilot (Wave 1A #336)

Canonical spec: `/Users/pasitnusso/OpenBot/Shared/briefs/spec-atlas-whole-body-character-pipeline.md`
(Option 1, user decision 2026-12-10). Brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-whole-body-character-pilot.md`
(`TASK-ATLASWORLD-WHOLE-BODY-CHAR-PILOT`, Audy preflight PASS 5fd159e4). Lane: `tooling-tests` only.

## Problem

Formula B split-body outfits (`FaceMesh` + headless outfit body) keep failing on the neck seam (`#L155`, five
recurrences): mismatched head/body ratios, jagged neck cuts, double-wall poke-through. The owner chose Option 1:
one outfit = one complete capped-scalp rigged GLB on the shared 24-bone master skeleton, hair on the `Head` socket,
and a single `Face` material on a standard Face UV layout so eye colour and eyebrow overlays work on every skin.
The asset-forge schema and validator have no kind for that yet.

## Why now

Wave 1B (Godot runtime, wardrobe, verify harness) is blocked on a locked `wholeBodyOutfit` contract and two pilot
GLBs to mount. Zero paid 3D spend is allowed for the pilot.

## Sketch

- `forge.config.json`: new `wholeBodyOutfit` kind (fields per the brief) plus a `faceUvLayout` (Head-anchored metric
  frame + normalized left-eye / right-eye / brow-band boxes) and a `scalpClearance` block (`minM` 0.003, crown
  elevation floor, anchor bone `Head`).
- `intake.mjs`: `cappedScalp` (boolean, checked apart from the string loop) and `faceMaterial` (non-empty string)
  slot fields; `"head"` joins `BODY_REGIONS`.
- `validate.mjs`: for `requireFaceMaterial`, a material named `Face` on a skinned primitive, distinct from at least
  one other material, with every UV in [0,1] and UVs landing in both eye boxes; for `cappedScalp`, radial crown
  clearance per direction bin between the skin and each fitted hair GLB (`hairGlbs` option / `--hair-glb`; manifest
  validation feeds every `hairPart` entry on the same base skeleton). No neck-seam gate for this kind.
- `build_whole_body_pilot.py` (Blender, $0): fail-closed `check_license` on the CC0 donor `HairSample_Female.vrm`,
  then derive from the already-audited `char_elf_f_base.glb` (built from that donor): join `FaceMesh` + the five
  `Body*Mesh` regions into one welded continuous mesh (no neck cut), drop the brow geometry and handslots, project the
  facial surfaces into ONE `Face` material on the canonical UV (front ortho bake of all VRoid face sub-materials,
  brows excluded), bake `iris_mask_standard.png` (R left iris, G right iris, B sclera/catchlight) and starter
  `eyebrow_01..03.png` on the same UV, retint the cloth per outfit (`elf_f_hearthbloom_scout`,
  `elf_f_silvercrest_vanguard`), export without clips, and render a 4-view turnaround sheet (bare scalp + long-wave
  hair). Outputs go only to the gitignored `game-client/studio-cache/`.
- Shortcut: both pilots share the donor's own Tops/Shoes geometry (palette differs); a second-donor or AI-3D outfit
  needs a conform step onto the master rest pose and is out of scope.

## Acceptance criteria

- [ ] `forge.config.json` has `wholeBodyOutfit` with `requiredStates: []`, `rigReference`, `masterRig`,
      `requireRestPose`, `heightRange [1.10,1.60]`, `maxTriangles 15000`, `maxBytes 3145728`, `maxExtraBones 12`,
      `maxTextureSize 1024`, `requireFaceMaterial`, `faceMaterialName "Face"`, `standardFaceUvLayout`, `cappedScalp`,
      and the six `requiredSlotFields`; `whole-body-outfit.test.mjs` asserts it.
- [ ] `checkSlotMeta("wholeBodyOutfit", …)` accepts `cappedScalp: true`, `faceMaterial: "Face"` and all six lowercase
      regions including `"head"`; rejects a non-boolean `cappedScalp`, an empty `faceMaterial`, missing required
      fields; existing `outfitPart` / `hairPart` tests stay green.
- [ ] `validateGlb(kind wholeBodyOutfit)` fails a GLB with no `Face` material, a `Face`-only GLB, Face UVs outside
      [0,1] or missing an eye box, a scalp within 3 mm of (or through) a fitted hair shell, a missing hair reference,
      a > 1 mm rest-pose offset, > 15k tris, > 3 MiB, > 12 extra bones; passes a clean synthetic fixture.
- [ ] `build_whole_body_pilot.py` builds `elf_f_hearthbloom_scout.glb` and `elf_f_silvercrest_vanguard.glb` into
      `game-client/studio-cache/`; both pass `node validate.mjs --kind wholeBodyOutfit --base-glb char_elf_f_base.glb
      --hair-glb hair_elf_long_wave.glb,hair_elf_glaze_bob.glb` with 0 failures, 5 eye morphs, one skin mesh, no
      skin boundary edges in the neck band.
- [ ] `iris_mask_standard.png` and `eyebrow_01..03.png` exist in studio-cache; the iris mask R/G centroids fall in
      the config eye boxes (builder self-check).
- [ ] Turnaround sheet at `/Users/pasitnusso/OpenBot/Shared/reviews/atlas-world-svc/whole-body-pilot/wave1a-turnaround-sheet.png`;
      `jev_qa` triage finds 0 P0 / 0 P1 within 2 polish rounds.
- [ ] `MODULAR_CHARACTER_PIPELINE.md` documents the v3 whole-body + hair-socket + Face contract and marks Formula B
      neck-seam stitching retired.
- [ ] `node --test atelier/asset-forge/tests/*.test.mjs` 0 failures; Gate 1 `precheck.sh` passes; `psrw ship --no-deploy`.
