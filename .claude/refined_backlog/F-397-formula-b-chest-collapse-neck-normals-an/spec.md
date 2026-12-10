---
title: "Formula B chest collapse, neck normals and Gate-1 normal/weight guards"
id: F-397
status: refined
from_idea: I-484
---

# Formula B chest collapse, neck normals and Gate-1 normal/weight guards

Source brief: `~/OpenBot/Shared/briefs/atlas-formula-b-f397-chest-neck-guards.md` (Audy-Preflight PASS
`40097137-4b90-4a4f-a5cf-92151ba194a5`). Closes the remaining technical P0s of Audy result audit `e233eef9` + Umi
Gate C `10b4b3e2` on `falsifier-findings.md#L155` after F-395.

## Problem

- **P0-1** Glaze Singer (`glaze_singer_robe_v1.glb` -> `outfit_elf_hearthbloom_scout`) chest: QuadriFlow seed 7 is
  accepted with 6 filled holes (`mend()` chords up to 9.4 cm), and the shrink-free `relax()` can still move bust
  vertices inward behind the Meshy outer shell, so the bake hits the hollow inner wall and paints `#98918C` grey on
  the ivory bodice. Bone heat binds inner-chest vertices to `LeftArm`/`RightArm` with no Spine weight, so the
  Godot `Attack` arm raise stretches the bust.
- **P0-2** `hug_neck()` never recomputes face orientation after seating and skips the radial custom-normal
  override on inward-facing polygons, so inverted neck-wall normals (vert 6968 `[-0.982, 0.022, 0.189]`) ship and
  the clay sheet shows a dark collar ring.
- **L1** `formula_b_report.json` carries an old `gates` block through rebuilds (the builder merges the previous
  report).

## Why now

Owner approved Track 1+2 (2026-12-10 06:54 ICT); `release/1.40` promotion of Formula B is held on #L155, and these
defects recurred three times without a gate catching them.

## Sketch

Lane `tooling-tests`, `atelier/asset-forge/**` only, zero C# edits, `$0` (private GLBs stay out of git).
- `remesh()`: try every seed and keep the best single closed surface (fewest filled holes, then shortest longest
  edge); report `holes_filled` and `max_edge_m` per seed.
- `relax()`: clamp each vertex's displacement to 4 mm.
- `sanitize_torso_weights` (pure numpy, unit-tested): inner-chest band vertices drop arm weight (full strip under
  |x| 0.06, fading out to |x| 0.095) and move it to Spine/Spine01/Spine02 by height; runs before `rigid_lock` so
  vanguard pauldrons stay locked.
- `hug_neck()`: `recalc_face_normals` after seating, and every neck-wall polygon gets the outward radial normal
  (no `facing_out` skip).
- Builder drops any carried-over `gates` block; `formula_b_gates.mjs --report` writes the fresh one.
- 3 new Gate-1 checks per outfit in `formula_b_gates.mjs` (pure functions, unit-tested): neck-wall inward normals,
  inner-chest max triangle edge, inner-chest arm-weight bleed.

## Acceptance criteria

- [ ] `formula_b_gates.mjs` has per-outfit `neck-normals` (0 neck-wall verts within rim ± 0.025 m, r < 0.065 m with
      radial dot < -0.1), `chest-edge` (0 inner-chest tris, |x| < 0.060, y in [0.88, 1.06], with max edge > 0.065 m)
      and `chest-arm-weight` (0 inner-chest verts with LeftArm/RightArm weight > 0.10) gates; unit tests prove each
      fails on a bad synthetic mesh and passes on a good one.
- [ ] `sanitize_torso_weights` unit tests: inner-chest arm weight goes to Spine bones, rows still sum to 1,
      shoulder vertices (|x| >= 0.095) untouched.
- [ ] Rebuilt scout, vanguard (and capelet, hair) GLBs in `game-client/studio-cache/` (never committed); live
      `formula_b_gates.mjs --report` 100% PASS including the 3 new gates, and the report's `gates` block matches the
      live run.
- [ ] Rebuilt scout `remesh.quadriflow_tries` chosen seed has `holes_filled == 0` or the smallest available, and
      `relax.max_shift_mm <= 4.0`.
- [ ] `atelier/asset-forge` `npm test` 0 fail; zero C# edits; only `atelier/asset-forge/**` and backlog files
      touched.
- [ ] Fresh Blender `clay_turnaround_sheet.png`, `glaze_singer_textured_sheet.png`, `azure_vanguard_textured_sheet.png`
      and real windowed Godot 4.7 Forward+ `godot/w2c_{hearthbloom_scout,cala_knight,base_unequipped}.png` in
      `~/OpenBot/Shared/reviews/atlas-world-svc/formula-b-pilot/`, inspected directly (bust colour, neck ring,
      Run/Attack rows).
- [ ] `psrw ship --no-deploy` Gate 1 green onto `release/1.40`; not promoted.
