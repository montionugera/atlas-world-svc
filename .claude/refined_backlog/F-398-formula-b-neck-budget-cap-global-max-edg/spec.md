---
title: "Formula B neck budget cap, global max-edge split and double-wall lockstep weights"
id: F-398
status: refined
from_idea: I-485
---

# Formula B neck budget cap, global max-edge split and double-wall lockstep weights

Source brief: `~/OpenBot/Shared/briefs/atlas-formula-b-f398-neck-budget-lockstep.md` (Audy-Preflight PASS
`847d804a-00ef-4957-946e-2ad4b635f751`). Root-cause follow-up to F-397 on `falsifier-findings.md#L155`.

## Problem

Audy's forensic `glb_inspect` of the F-397 build (`8345c01e`) traces the remaining in-lane P0/P1 defects to one cause:
`hug_neck()` spends 21-38% of all outfit vertices inside the 5 cm neck band (`refine=4, max_sag=0.0004` plus
`use_edge_sharp` on the +-30 mm guard band, which splits every corner in glTF), so the COLLAPSE decimate starves the
body into 14-26 cm sliver triangles (Glaze skirt tri 188 = 0.2598 m, Vanguard thigh tri 4080 = 0.1429 m). Inner and
outer double-wall vertices (3.08 mm apart) carry divergent bone weights, so the purple skirt/sleeve lining pokes
through in Run/Attack. `hug_neck()`'s partial-selection `bisect_plane` leaves 2 open loops on Vanguard at y 1.118-1.120,
which the `integrity` gate files under "other". Vanguard's rear hip hem has a hard LeftUpLeg/RightUpLeg step at x = 0
with no Hips share (Run spike).

## Why now

Owner approved Track 1+2 continuation (2026-12-10 06:54 ICT). `release/1.40` Formula B is held on #L155.

## Sketch

Lane `tooling-tests`, `atelier/asset-forge/**` + backlog only, zero C# edits, zero GLBs committed, `$0`.
- `hug_neck()`: keep `inset=0.0007`; drop `use_edge_sharp`; `refine=2, max_sag=0.0012`; bisect every face crossing
  each ring plane near the neck; fill any hole it leaves; `assert open_edges == 0`.
- `split_long_edges(low, 0.075)` over the whole outfit after `collapse()` and before `hug_neck()`; `split_chest_edges`
  (0.06) stays; `collapseTris` retuned (scout ~5,200-5,800, vanguard ~6,000-6,500) to stay under the tri caps.
- `lock_double_wall_weights`: inner-lining vertices (normal toward the nearest deform bone axis; foot and neck
  excluded) raycast outward <= 12 mm via `BVHTree.FromPolygons` to an opposite-facing outer triangle and copy its
  barycentric-interpolated weights (0.5 mm inward clearance when closer than 1.5 mm). Runs after the hem-chain
  weights and before `limit4`.
- `blend_rear_midline` (pure numpy, unit-tested): rear centre hem verts (|x| < 0.045, z 0.55-0.80, y > 0.04) blend
  LeftUpLeg/RightUpLeg smoothly across x = 0 with a midline Hips share (0.5 at x = 0, 0 at |x| = 0.045); recipe flag
  `rearHemBlend` (Vanguard).
- Gate-1: per-outfit `neck-vert-ratio` (glTF verts within rim +- 0.03 m, r < 0.07 m, over all verts <= 0.12) and
  `body-max-edge` (max outfit triangle edge <= 0.08 m); `integrity` also fails on any open loop above the knee
  (neck loops can no longer hide in "other"). Budgets `neckVertRatioMax: 0.12`, `bodyMaxEdgeM: 0.08`.

## Acceptance criteria

- [ ] `formula_b_gates.mjs` has `neck-vert-ratio` and `body-max-edge` per outfit and an `integrity` gate that fails on
      any non-boot open loop; unit tests in `tests/formula-b-gates.test.mjs` prove each fails on a bad synthetic mesh
      and passes on a good one; the new gates FAIL on the F-397 cache (falsifier proof).
- [ ] `blend_rear_midline` unit test in `tests/formula-b-masks.test.mjs`: x = 0 vertex carries Hips ~0.5 and equal
      Left/Right UpLeg, |x| >= 0.045 and front/out-of-band vertices untouched, rows sum to 1.
- [ ] Two consecutive rebuilds both give `formula_b_gates.mjs` 32/32 PASS and identical gate details.
- [ ] Forge `node --test tests/*.test.mjs` 0 fail; zero C# edits; only `atelier/asset-forge/**` and backlog touched.
- [ ] Built outfit GLBs + `formula_b_report.json` copied into `_release/game-client/studio-cache/`.
- [ ] Fresh Blender sheets and windowed Godot 4.7 Forward+ `godot/w2c_*.png` in
      `~/OpenBot/Shared/reviews/atlas-world-svc/formula-b-pilot/`, inspected: smooth neck (no sawtooth), no Vanguard
      thigh slivers or collar ticks, no purple lining poke-through on scout Run/Attack, no Vanguard rear-hip spike.
- [ ] `psrw ship --no-deploy` Gate 1 green onto `release/1.40`; not promoted.
