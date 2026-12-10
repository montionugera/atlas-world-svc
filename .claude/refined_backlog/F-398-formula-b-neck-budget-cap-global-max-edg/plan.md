# Formula B neck budget cap, global max-edge split and double-wall lockstep weights Implementation Plan

Lane `tooling-tests`; files: `atelier/asset-forge/scripts/build_formula_b_character.py`,
`atelier/asset-forge/scripts/formula_b_gates.mjs`, `atelier/asset-forge/recipes/formula_b_linde.json`,
`atelier/asset-forge/tests/formula-b-{gates,masks}.test.mjs`, `atelier/asset-forge/README.md`. No C#, no GLB in git.

1. Gate-1 first: `neckVertRatio` + `bodyEdges` (pure JS) wired into `evaluate` as `neck-vert-ratio` / `body-max-edge`;
   `integrity` fails on any open loop; budgets `neckVertRatioMax 0.12`, `bodyMaxEdgeM 0.08`. Falsifier proof on the
   F-397 cache: FAIL 27/32 (scout 21.3% / 0.2598 m, vanguard 38.1% / 0.1429 m / 2 open loops).
2. `blend_rear_midline` (module-level, unit-tested) behind recipe `rearHemBlend` (Vanguard).
3. `hug_neck`: `refine=1, max_sag=0.0012`, ring subdivide only over 10 mm, bisect selection widened to r < 0.09, twin faces
   dropped, holes filled onto the
   NECK_SKIN strip, `assert open_edges == 0`, no `use_edge_sharp`; `inset=0.0007` unchanged.
4. `split_long_edges(0.075)` after `split_chest_edges` (now a boxed call of the same helper), before `hug_neck`;
   `collapseTris` scout 5,000 / vanguard 6,500; stretched band edges split after the final seat.
5. `lock_double_wall_weights` after hem chains + rear midline, before `limit4`.
6. Two consecutive rebuilds, 32/32 both, identical gate detail; forge `node --test tests/*.test.mjs`.
7. Copy GLBs + report into `_release/game-client/studio-cache/`; Blender sheets + windowed Godot Forward+ renders to
   the review dir; inspect; `psrw ship --no-deploy`.

## Status (2026-12-10)

- Gate 1 32/32 on 3 consecutive rebuilds, byte-identical GLBs. Scout 8,926 tris, neck share 6.9%, max edge
  0.0751 m; Vanguard 7,490 tris, 11.5%, 0.0749 m, 0 open loops (6 twin faces dropped: the refine pass folded a
  sliver into coincident opposite triangles, the source of the F-397 "other 2" loops). Neck normals now corrected
  about the neck joint axis (Gate 1's axis). Double wall (classify first, copy only from outer polygons): scout 1,176 lining verts locked, Vanguard 101; Vanguard
  rear midline 66 verts. Forge `node --test` 182 pass / 0 fail / 2 skip.
- OPEN: clay neck close-up still shows a sawtooth at the face rim. It renders pixel-identical with refine 1 and
  refine 2 and `use_edge_sharp` is gone, so ring density and sharp splits are ruled out; the cause is not found yet.
