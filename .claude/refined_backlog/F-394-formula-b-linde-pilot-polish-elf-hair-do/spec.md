---
title: "Formula B Linde pilot polish: elf hair donor, neck seam, clay rims, skin tone, Godot renders"
id: F-394
status: refined
from_idea: I-481
---

# Formula B Linde pilot polish: elf hair donor, neck seam, clay rims, skin tone, Godot renders

Source brief: `~/OpenBot/Shared/briefs/atlas-formula-b-f394-polish.md` (Audy-Preflight PASS
`4625ba45-2fa6-458d-8719-fc82aaef4686`). Closes Audy result audit `falsifier-findings.md#L155` on F-393.

## Problem

F-393 shipped the Formula B builder, but the built cache fails its own gates:
- **H1** `hair_elf_glaze_bob.glb` is never written: the `HairSample_Female.vrm` donor floors above the
  3,500-tri budget and the builder asserts; the donor also reads as cat-ear twin-tails, not elf hair.
- **H2** live neck-seam gate fails: scout `stepMm = 5.08`, vanguard `3.22` (limit 3.0 mm).
- **H3** cold visual QA ~4.5/10: mid-neck seam tear, jagged hem/collar rims, spiky chest clay, warm thighs vs
  pale face, dark speckles on the white coat, washed-out eyes.
- **M1** `formula-b-pilot/godot/` is empty and the Blender sheets predate the last rebuild.
- **L1** `formula-b-gates.test.mjs:248` sets `poke = 3` instead of `{ ok: false, count: 3 }`.

## Why now

Owner approved Track 1+2 (2026-12-10 06:54 ICT); `release/1.40` promotion of Formula B is held on #L155.

## Sketch

Lane `tooling-tests`, `atelier/asset-forge/**` only, zero C# edits, `$0` (existing private Meshy GLBs and CC0
VRoid donors on disk; no GLB enters git).
- Recipe: keep slot key `hair_elf_glaze_bob`, donor -> `Sendagaya_Shino.vrm`, strip the small clip primitives.
- Builder: decimate fallback that cannot floor above 3,500 tris; neck stump welded into the FaceMesh neck
  profile inside `neckLimit` (no blind collar raise); boundary-preserving rim smoothing on thin cloth; skin
  re-tint from the true FaceMesh skin colour in the bake colour space; speckle cleanup.
- Rebuild all 5 GLBs, re-import in Godot, windowed Forward+ renders, fresh Blender sheets, `jev_qa` (<= 2 rounds).

## Acceptance criteria

- [ ] `hair_elf_glaze_bob.glb` exists in `game-client/studio-cache/`, donor `Sendagaya_Shino.vrm`, <= 3,500 tris, <= 629,145 B, 0 HairBack poke.
- [ ] Live `formula_b_gates.mjs` against `studio-cache` PASS with 0 failures; neck seam `stepMm <= 3.0` and `neckPokeMm <= 0.5` for both `outfit_elf_hearthbloom_scout` and `outfit_elf_silvercrest_vanguard`; collar top stays inside `neckLimit`.
- [ ] Bare-skin texels on the outfits match the FaceMesh skin tone (gate/report metric), and the white coat carries no dark bake speckles.
- [ ] `formula-b-gates.test.mjs` poke fixture uses `{ ok: false, count: 3 }`.
- [ ] `atelier/asset-forge` `npm test` 0 fail; `validate.mjs --manifest` RC=0; `dotnet build game-client` 0w/0e; `validate_org.py check-diff --lane tooling-tests` OK; zero C# edits.
- [ ] Non-empty Godot 4.7 windowed Forward+ PNGs in `~/OpenBot/Shared/reviews/atlas-world-svc/formula-b-pilot/godot/`, plus fresh `clay_turnaround_sheet.png`, `glaze_singer_textured_sheet.png`, `azure_vanguard_textured_sheet.png` from the final GLBs; `jev_qa` run, <= 2 polish rounds.
- [ ] `psrw ship --no-deploy` Gate 1 green onto `release/1.40`.
