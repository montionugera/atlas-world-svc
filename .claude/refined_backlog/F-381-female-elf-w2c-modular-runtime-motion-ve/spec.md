---
title: "Female Elf W2C modular runtime + motion verify (#274)"
id: F-381
status: refined
from_idea: I-468
---

# Female Elf W2C modular runtime + motion verify (#274)

Brief: `/Users/pasitnusso/OpenBot/Shared/plans/2026-12-09-female-elf-w2c-runtime-motion-verify-brief.md`. Lane: `godot-client` (`game-client/**` only). Budget $0.

## Problem

Wave 2B (F-376) modular avatar runtime has two MEDIUM gaps from Audy L116: WardrobeModal hardcodes `res://studio-cache/*elf*.glb` paths (M1), and mounted outfit/hair GLBs keep raw PBR `StandardMaterial3D` instead of the anime toon shader (M2). Nothing proves the 4 Wave 2A pilot GLBs equip, swap, mask and animate correctly in the real engine.

## Why now

Wave 2A (F-379) pilot GLBs and Wave 2B runtime are on release/1.39; Wave 2C closes the runtime loop before hero-asset work.

## Sketch

- WardrobeModal resolves parts via `AssetRegistry.Instance.Resolve(id)`, falling back to the local pilot path only when the id is unregistered.
- Assembler applies `EntityView.ApplyAnimeToonShading` after mounting each slot.
- New `ModularOutfitVerify.cs` probe + `--verify-modular-outfit` flag: Stage 1 assertions, Stage 2 contact sheet to `/tmp/elf-w2c-verify/`.
- Check L116 LOW watchlist (rest inverse, spring ProcessPriority vs BoneAttachment3D order) on real hair GLB.

Out of scope: hero lookdev (>= 8/10), Stage 3 tube shading, content/server-rs/atelier edits.

## Acceptance criteria

- [ ] `dotnet build game-client/GameClient.csproj` has 0 warnings / 0 errors.
- [ ] `--verify-modular-outfit` prints `MODULAR_OUTFIT_VERIFY RESULT: PASS` with: no player_knight fallback; skeleton bone count unchanged; rebind parity pos <= 1mm, rot <= 0.5deg; torso/legs masked when outfit equipped and restored on unequip; 12 `sec_hair_*` spring bones, 0 NaN/Inf, sway in (0.005m, 0.35m) over run/attack; 0 raw StandardMaterial3D on mounted outfit/hair; weapon/shield sockets track hands.
- [ ] Contact sheet (idle/walk/run/attack x front/3-4/side/back, Scout + Cala Knight) written under `/tmp/elf-w2c-verify/`.
- [ ] WardrobeModal has no hardcoded studio-cache elf path outside the unregistered-id fallback.
- [ ] `node scripts/check_asset_manifest.mjs` 0 failures; Gate 1 green.
