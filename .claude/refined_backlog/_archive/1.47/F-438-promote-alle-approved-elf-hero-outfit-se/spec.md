---
title: "Promote Alle-approved elf hero outfit set (glaze singer F-031 update, silvercrest vanguard, hearthbloom scout) to Asset Studio + manifest"
id: F-438
status: refined
from_idea: I-527
---

# Promote Alle-approved elf hero outfit set (glaze singer F-031 update, silvercrest vanguard, hearthbloom scout) to Asset Studio + manifest

## Problem

The elf female hero outfits reviewed in atlas-character-forge `release/1.5 @ 628db27` (F-030 `2ff0680`, F-031 `1a073c5`; Alle §4 Result Audit PASS WITH NOTES `709cd7ac` + `78333b83`) sit only in `Shared/reviews/atlas-char-master-plan-2026-12-14/elf-635-out/`. The game manifest still points `outfit:elf_f_glaze_singer` at the older F-029 bytes (`fe9d7ab8…`) and has no entry for the two new outfits, so they are not served or playable.

## Why now

Task TASK-GINA-ELF-OUTFIT-SET-PROMOTE-147 (#640) targets release 1.47. P0-11 forbids treating an asset as done while it sits only in `Shared/reviews/`.

## Sketch

Run `scripts/promote-glb.mjs` (dry-run, then real) for each GLB with metadata parity to the existing entry: `--kind wholeBodyOutfit --rights owned --visibility public --source-commit atlas-character-forge@628db27`, slot `{"slot":"outfit","hideBodyRegions":["head","torso","arms","legs","hands","feet"],"baseSkeleton":"char_elf_f_base","cappedScalp":true,"faceMaterial":"Face"}`. No byte changes, no rebuilds. `char_elf_f_base` and `hair:elf_glaze_bob` stay untouched.

| Key | File | sha256 | Tag |
|---|---|---|---|
| `outfit:elf_f_glaze_singer` (update) | `elf_f_glaze_singer.glb` | `2e66a2f5eb2f0283b2766c7199dcbf9823b4c522458173f95774183008b749ab` | `elf-f-glaze-singer-f031-1216` |
| `outfit:elf_f_silvercrest_vanguard` (new) | `elf_f_silvercrest_vanguard.glb` | `a76587e383e099c96db2d6d40e59bfbb6883d54a2dc162e4d368c2d933aea03e` | `elf-f-silvercrest-vanguard-f031-1216` |
| `outfit:elf_f_hearthbloom_scout` (new) | `elf_f_hearthbloom_scout.glb` | `65f11b5c6404660730f3a573950f8656acc37527ef95a4d082f5af8bf76931ce` | `elf-f-hearthbloom-scout-f031-1216` |

## Acceptance criteria

- [ ] All 3 source GLBs hash to the sha256 values in the table before upload.
- [ ] The feature diff touches only `game-client/assets/manifest.json` plus psrw backlog metadata.
- [ ] All 3 manifest entries carry the table's sha256 in `pull.sha256` and `scene`, `kind: wholeBodyOutfit`, `rights: owned`, `visibility: public`, `sourceCommit: atlas-character-forge@628db27`, and the slot fields above.
- [ ] `char_elf_f_base` and `hair:elf_glaze_bob` entries are byte-identical to release/1.47 before the change.
- [ ] Gate 1 (`psrw ship --no-deploy`) exits 0 and the feature merges into `release/1.47`.
- [ ] `node scripts/promote-glb.mjs --verify-live <key>` exits 0 for all 3 keys against the `_release` manifest.
