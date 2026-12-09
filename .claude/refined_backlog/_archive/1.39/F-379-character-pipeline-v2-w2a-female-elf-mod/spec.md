---
title: "Character pipeline v2 W2A: female elf modular pilot GLBs (Blender exporter)"
id: F-379
status: refined
from_idea: I-466
---

# Character pipeline v2 W2A: female elf modular pilot GLBs (Blender exporter)

Brief: `TASK-ATLASWORLD-CHAR-FEMALE-ELF-MODULAR-PILOT` (#271, Wave 2A `blender-assets`), `OpenBot/Shared/plans/2026-12-09-female-elf-w2a-blender-assets-brief.md`. Upstream spec: `OpenBot/Shared/reviews/atlas-world-svc/character-pipeline-v2-female-elf-pilot-spec.md` (Rev 2) §2–3. Follows F-375 (W1 validator) and F-376 (W2B runtime). Lane: `tooling-tests`; never edits `game-client/src/**` or `content/maps/**`. Budget `$0` (local Blender 4.5 LTS only).

## Problem

F-376 ships `ModularAvatarAssembler` and the wardrobe wiring for `res://studio-cache/{char_elf_f_base,hair_elf_long_wave,outfit_elf_hearthbloom_scout,outfit_elf_cala_knight}.glb`, but none of the four files exist, so W2C (#274) has nothing to render and the F-375 modular rules have never run on a real part.

## Why now

W1 and W2B are shipped; W2A is the last blocker for the W2C rendered proof.

## Sketch

- New `atelier/asset-forge/scripts/build_elf_modular_pilot.py`: one deterministic Blender 4.5 LTS script (`blender -b --factory-startup --python … -- --out-dir game-client/studio-cache`), no donors, no paid generation, flat-colour materials (no textures).
- One armature builder shared by all four exports, so the 24 meshy-humanoid master joints (`rig-reference/meshy-humanoid.bones.json`) are byte-identical in rest pose across base and outfits.
- `char_elf_f_base.glb`: 24 master joints + `prop_weapon_r -> handslot.r` and `prop_shield_l -> handslot.l` (the `fixedExtras` contract), 5 clips `idle/walk/run/attack/death`, `FaceMesh` with 5 eye morphs, and 5 child body-region meshes `BodyTorsoMesh/BodyArmsMesh/BodyLegsMesh/BodyHandsMesh/BodyFeetMesh`. Elf woman height about 1.15 m (owner race table: elf woman about 1.20 m with ears and hair).
- `hair_elf_long_wave.glb`: own skeleton `Head` + 4 chains x 3 `sec_hair_*` bones (12 extras), authored in model space at the master `Head` rest (the assembler applies the inverse `Head` rest).
- `outfit_elf_hearthbloom_scout.glb` and `outfit_elf_cala_knight.glb`: exactly the 24 master joints, 0 clips, at most 4 influences per vertex, no `skirt_*` bones.
- Pull-only: outputs plus a slot sidecar `elf_f_pilot.slots.json` land in the gitignored `game-client/studio-cache/`; only the script and backlog files are committed.

Decisions (recorded deviations from the brief):
- The base validates as `--kind pipelineCharacter --anims '{idle,walk,run,attack,death}'`: kind `character` demands 1.6–2.0 m and the KayKit/Kenney rig, which contradicts the meshy-humanoid master and the 1.20 m elf height.
- The Cala Knight capelet is weighted rigidly to master joints (`Spine02`, shoulders) with no `sec_cape_*` bones: F-376 `RebindSkin` fails closed on any outfit bind that is not a master joint, and spec §2.1 mounts `sec_cape_*` only as a separate accessory slot.

## Acceptance criteria

- [ ] Running the script in Blender 4.5 LTS writes all four GLBs into `game-client/studio-cache/`, and `git status` shows none of them.
- [ ] `node atelier/asset-forge/validate.mjs` exits 0 on each: base `--kind pipelineCharacter --anims …`; hair `--kind hairPart`; each outfit `--kind outfitPart --base-glb game-client/studio-cache/char_elf_f_base.glb`.
- [ ] Budgets: base <= 5,500 tris and <= 1.1 MB; hair <= 3,500 tris, <= 0.6 MB, <= 12 extra bones; each outfit <= 6,000 tris and <= 1.2 MB; base + hair + either outfit <= 15,000 tris and <= 2,936,012 B.
- [ ] Base has the 5 `Body*Mesh` nodes, a `FaceMesh` with 5 morph targets, and clips idle/walk/run/attack/death.
- [ ] `node atelier/asset-forge/normalize-characters.mjs --dry` on the four files reports `would fix 0/4`.
- [ ] `scripts/precheck.sh` (Gate 1) passes; the diff touches only `atelier/asset-forge/scripts/build_elf_modular_pilot.py` plus backlog metadata.
