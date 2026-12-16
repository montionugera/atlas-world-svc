---
title: "Hero Elf M1a: AnimPack, Combat, WeaponSocket & Hero Swap"
id: F-440
status: refined
from_idea: I-529
---

# Hero Elf M1a: AnimPack, Combat, WeaponSocket & Hero Swap

Canonical plan: `OpenBot/Shared/reviews/ATLASCHAR-M1A-EXECUTION-PLAN-ULTRON-R3-2026-12-16.md` (`f00a7c5e04e8`, Alle preflight PASS). This feature is Lane B (§3 to §7), one worktree, one PR, built in slices.

## Problem

The elf hero cannot replace the old hero: there is no approved 9-clip animation library delivered privately, no game loader that proves its identity, and no combat, weapon-socket or swap code for it.

## Why now

M1a lane B is preflight-approved (Audy PASS f00a7c5e). Lane A (exporter parity) runs in parallel in `atlas-character-forge`.

## Sketch

- Slice 1: `animationLibrary` asset kind, harmless live fixture round trip, `tools/anim_pack/` GLB builder + verifier + contract test, `HumanoidAnimPack.cs` loader with named-reason fallback.
- Slice 2+: `AnimationController.cs`, death/respawn/hit reaction, `WeaponSocket.cs`, hero swap and `HeroM1aVerify`.
- Real `humanoid_f_v1.glb` promotion and ship stay held until Lane A parity, private transfer authorisation and Alle's §4 audit.

## Acceptance criteria

- [ ] `animationLibrary` kind registered in `forge.config.json`, `asset-taxonomy.json`, `render-spec.json` and `promote-glb.mjs`; no change to `studio-pull.mjs`, `lib/studio-pull.mjs`, `lib/pull-entry.mjs`.
- [ ] Live fixture round trip: positional promote of `delivery_fixture.glb`, emptied cache slot restored by `node scripts/studio-pull.mjs` with matching SHA; fixture row and manifest entry never committed.
- [ ] `node --test tests/contract-anim-pack.test.mjs` passes and states the §3.1 table as literal values; editing the pins file alone fails it.
- [ ] `HumanoidAnimPack.cs` never throws: the 28 loader cases plus unpaired `\uD800`/`\uDEAD` keys, duplicate `loop` and `lengthSec 10.0005` each return a named reason.
- [ ] `dotnet build` of `game-client` succeeds with Godot 4.7.2 mono.
- [ ] Slices 2+ per plan §4 to §8, including all probes listed in §8.
