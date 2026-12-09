---
title: "Character pipeline v2 W1: outfitPart/hairPart validator and intake kinds"
id: F-375
status: refined
from_idea: I-462
---

# Character pipeline v2 W1: outfitPart/hairPart validator and intake kinds

Brief: `TASK-PATTY-CHAR-MODULAR-VALIDATOR-W1` (team_tasks #272). Upstream spec: `OpenBot/Shared/reviews/atlas-world-svc/character-pipeline-v2-female-elf-pilot-spec.md` (Wave 1, Audy PASS `5b0a2894`). Lane: `tooling-tests`, edits strictly inside `atelier/asset-forge/**`.

## Problem

The modular female-elf pilot (#271) ships 0-clip outfit and hair GLBs. Today `forge.config.json` makes every kind require 5 clips, feet at the origin and a height range, so a modular part cannot pass `validate.mjs`. The contract also disagrees with the SSoT: byte cap `3,145,728 B` vs `2,936,012 B`, `sec_*` depth `_1..4` (`validate.mjs:144`) vs `_1..3`, and `JOINTS_1` (>4 influences) only warns (`validate.mjs:295`).

## Why now

Wave 1 blocks Wave 2 (#271). Tightening the rules globally would break Gate 1 on legacy `npc:maro_folk_girl` (2,949,984 B, `sec_hair_c1_4`) and the legacy `chibiPlayer` warn-only `JOINTS_1` test, so the new rules must be scoped to the new kinds only.

## Sketch

- `forge.config.json`: add `outfitPart` (`maxTriangles 15000`, `maxBytes 2936012`, `requiredStates []`, `rigReference` = meshy-humanoid 24-bone master, `modular: true`) and `hairPart` (`maxTriangles 3500`, `maxBytes 629145`, `maxExtraBones 12`, `requiredStates []`, `groundPivot: false`, `rigReference []`, `modular: true`). No `heightRange` on either (a part has no standalone height; parity to the base skeleton replaces it). Legacy kinds unchanged.
- `validate.mjs`, only when `kindConfig.modular`: `sec_*` must match `_1..3` with an unbroken chain; `skirt_*` bones banned; non-core extras capped (`maxExtraBones`, default 30); `JOINTS_1` is a hard `skin-weights` failure and weights are always checked; `outfitPart` (`requireRestPose`) must match a base rest pose within 1.0 mm per joint (world position and bone length), from `--base-glb <glb|json>` / `baseGlb`, or the manifest entry's `baseSkeleton` (manifest key or path); no reference = fail closed. `heightRange` becomes optional; `groundPivot: false` skips only the `|minY|` check.
- `intake.mjs`: modular kinds are pull-only (copy mode refused), `anims` must stay null, and a slot metadata object is required and validated: `slot`, `hideBodyRegions` (subset of torso/arms/legs/hands/feet), `attachBone` (required for hairPart), `baseSkeleton` (required for outfitPart, used for the parity check), `rights`. The fields are written flat on the manifest entry.
- Rest-pose JSON format: `{ "joints": { "<name>": [x, y, z] }, "parents": { ... } }`; no committed reference yet (the base GLB is authored in Wave 2).

Out of scope (Wave 2 / #260): `content/asset-taxonomy.json` and `render-spec.json` sections for the new kinds (the live drift-gate (T) will refuse a real outfitPart intake until they land), game-client code, any asset.

## Acceptance criteria

- [ ] `node --test atelier/asset-forge/tests/*.test.mjs` passes, with new tests for: outfitPart/hairPart 0 clips pass; rest-pose parity 0.9 mm pass / 1.1 mm fail / no reference fail; `JOINTS_1` hard-fail on modular kinds; `sec_*_3` pass vs `_4` fail; `skirt_*` ban; 2,936,012 B cap (2,936,013 fails); hairPart skips `|minY|` but keeps X/Z; pull-only intake schema (copy refused, anims refused, bad/missing slot metadata refused, good metadata written flat).
- [ ] Legacy non-regression: `chibiPlayer` `JOINTS_1` still warns only; `pipelineCharacter` keeps `maxBytes 3145728` and `_1..4`; `node atelier/asset-forge/validate.mjs --manifest game-client/assets/manifest.json` reports no new failures vs `main` (`npc:maro_folk_girl` unchanged).
- [ ] `scripts/precheck.sh` (Gate 1) passes; diff touches only `atelier/asset-forge/**` plus backlog metadata.
