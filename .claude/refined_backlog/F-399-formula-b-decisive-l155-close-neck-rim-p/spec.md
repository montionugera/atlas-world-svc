---
title: "Formula B decisive L155 close: neck rim pin, outer-only sleeve lockstep, UV gutter dilation, back-to-back weight parity gate"
id: F-399
status: refined
from_idea: I-487
---

# Formula B decisive L155 close: neck rim pin, outer-only sleeve lockstep, UV gutter dilation, back-to-back weight parity gate

Source brief: `~/OpenBot/Shared/briefs/atlas-formula-b-f399-decisive-l155-close.md` (Audy-Preflight PASS
`65cd11c0-5c5d-4753-8f30-12edca0faaf5`, dispatch PASS `bb87cb55`). Root-cause follow-up to F-398 on
`falsifier-findings.md#L155`, using Audy's live probes H1-H5 (`b008781a`).

## Problem

After F-398 (32/32 Gate 1) the review still shows: (H1) a sawtooth neck join on the clay base, because
`decimate_with_keys` lifts FaceMesh neck-rim boundary verts and `snap_rim` (reach 4 mm) cannot pull them back;
(H2) purple bell-sleeve lining bursting through in Run/Attack, because `hem_chains()` injects ~297 `sec_hem_*`
weights into hanging sleeves and `lock_double_wall_weights` (12 mm, all polygons) stops on inner faces; (H3) two grey
side-bodice ovals (inward-facing inner-wall tris) and a Glaze inner-thigh smudge; (H4) Vanguard's right-thigh white
dagger and Godot white pinholes, caused by unfilled 6-10 px UV-atlas gutters; (H5) Gate 1 has no guard on
back-to-back double-wall weight parity.

## Why now

Owner approved Track 1+2 continuation (2026-12-10 06:54 ICT) and Track 2 Rev 3 robe integration (07:22 ICT).
`#L155` is the last open in-lane hold on Formula B.

## Sketch

Lane `tooling-tests`, `atelier/asset-forge/**` + backlog only, zero C# edits, zero GLBs committed, `$0`.
- H1 `build_elf_modular_hero.py`: never `bisect_plane` FaceMesh post-join; pin neck-band faces (z < rim_z + 0.025)
  in `decimate_with_keys`; `snap_rim` reach 0.004 -> 0.025; assert 0 neck-column boundary verts in
  (rim_z + 0.0005, rim_z + 0.03); 5 VRM shape keys kept; FaceMesh <= 2200 tris.
- H2 `build_formula_b_character.py`: `hem_chains()` zeroes `tail_w` on arm/sleeve verts (|x| > 0.16, z > 0.72);
  after the hem weight writes strip UpLeg/Leg/sec_hem_* from arm/sleeve verts and renormalise onto arm bones;
  `lock_double_wall_weights` reach 0.035 m with an outer-only BVHTree; smooth the hard x >= 0 skirt step across
  |x| < 0.03.
- H3: sink inward-facing chest-cavity verts (|x| < 0.12, z 0.86-1.08) within 3 mm of / outside an outer bodice face;
  same inward-cavity recess for the Glaze inner thigh.
- H4 `atlas_image()`: capture the source UV occupancy mask before `src` is removed; dilate/flood-fill unused gutter
  texels from the nearest chart texel, keeping the reserved NECK_SKIN strip [1012..1024] untouched.
- H5 `formula_b_gates.mjs`: `double-wall-weight-parity` per outfit: 25 mm spatial hash, back-to-back pairs only
  ((p_j-p_i).n_i < -0.3 d and (p_i-p_j).n_j < -0.3 d), foot/neck and crotch midline (|x| < 0.045, y < 0.75)
  excluded, `max_wdiff <= 0.15`; budget `doubleWallWeightDiffMax: 0.15`.

## Acceptance criteria

- [ ] `formula_b_gates.mjs` has `double-wall-weight-parity` per outfit; unit tests in
      `tests/formula-b-gates.test.mjs` prove it fails on a divergent back-to-back pair, passes on a matched pair and
      ignores face-to-face and midline pairs; budget `doubleWallWeightDiffMax: 0.15` in `formula_b_linde.json`.
- [ ] `tests/formula-b-masks.test.mjs` covers the new pure helpers (arm/sleeve hem exclusion, UV gutter dilation).
- [ ] Base rebuild: 5 VRM shape keys kept, 0 neck-column boundary verts, FaceMesh <= 2200 tris.
- [ ] Two consecutive outfit rebuilds both give `formula_b_gates.mjs` 34/34 PASS with identical gate details.
- [ ] Forge `node --test tests/*.test.mjs` 0 fail; zero C# edits; only `atelier/asset-forge/**` and backlog touched.
- [ ] Built base + outfit GLBs + `formula_b_report.json` copied into `_release/game-client/studio-cache/`.
- [ ] Fresh Blender sheets and windowed Godot 4.7 Forward+ `godot/w2c_*.png` in
      `~/OpenBot/Shared/reviews/atlas-world-svc/formula-b-pilot/`, crops inspected: flat neck join, no Vanguard
      thigh white dagger/pinholes, no purple bell-sleeve burst-through, no grey side-bodice ovals.
- [ ] `psrw ship --no-deploy` Gate 1 green onto `release/1.41`; not promoted.
