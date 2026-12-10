# Formula B chest collapse, neck normals and Gate-1 guards Implementation Plan

Lane `tooling-tests`; files: `atelier/asset-forge/scripts/build_formula_b_character.py`,
`atelier/asset-forge/scripts/formula_b_gates.mjs`, `atelier/asset-forge/tests/formula-b-masks.test.mjs`,
`atelier/asset-forge/tests/formula-b-gates*.test.mjs`, `atelier/asset-forge/README.md`. No C#, no GLB in git.

1. Gate-1 checks first (pure JS, unit-tested on synthetic prims): `neckNormals`, `chestEdge`, `chestArmWeight`;
   wire into `evaluate` per outfit; `readGlb` also returns NORMAL / JOINTS_0 / WEIGHTS_0. Run against the current
   studio-cache to confirm they FAIL on the F-395 build (falsifier proof).
2. `sanitize_torso_weights` pure numpy helper at module level + unit test; call before `rigid_lock`.
3. `remesh()` seed choice: all seeds, keep the closed single surface with fewest filled holes, then shortest max edge.
4. `relax()` per-vertex displacement clamp 4 mm.
5. `hug_neck()`: `recalc_face_normals` after seating; outward radial custom normals on every neck-wall polygon.
6. Builder drops carried-over `gates`; rebuild; `formula_b_gates.mjs --report`; forge `npm test`.
7. Blender sheets + windowed Godot Forward+ renders; inspect bust / neck / Run / Attack; independent visual check;
   `psrw ship --no-deploy`.

## Status (2026-12-10) — NOT SHIPPED (3-strike breaker on the bust bake)

- Landed and verified: 3 Gate-1 guards in `formula_b_gates.mjs` (`neck-normals`, `chest-edge`, `chest-arm-weight`);
  against the F-395 cache they FAIL exactly as #L155 describes (scout 10 chest tris to 0.0944 m, arm bleed 98/178
  max 0.731, inward neck verts 299/928; vanguard 51/615 + 51/142, chest edge 0.0452 m PASS). Unit tests: gates 18/18,
  masks 3/3, forge `npm test` 179 pass / 0 fail / 2 skip.
- Builder: `sanitize_torso_weights` (arm bleed 0 on every rebuild), seed choice by (holes, chest edge), relax clamp
  4 mm under rim-4 cm, `recalc_face_normals` + outward neck normals through the gate band, collar lining 2 mm behind
  the wall, `split_chest_edges`, stale `gates` block dropped (L1; `--report` writes the live run).
- OPEN P0-1 (visible): taupe bust patch persists (independent checker: ~35-40% of bodice front) after 3 attempts:
  bake cage 12->30 mm, sinking the hidden torso layer (clay poke-through reduced, not gone), outward wrap onto the
  Meshy outer shell. Root cause not proven; next step is a diagnosis, not a 4th fix: sample the placed Meshy source
  texture at the bust (is the outer bodice really ivory there?) and the bake hit per texel.
- OPEN P0-2 (visible): checker still sees the collar sawtooth + dark ring in clay although no exported neck normal
  points inward.
- OPEN: QuadriFlow is non-deterministic run to run (same seed, +-4 tris), so live gates flip: builds 5/6/7 went
  28/28, 27/28 (neck-normals), 27/28 (neck-seam 5.03 mm: a rim-ring-to-shoulder triangle where the lifted back
  shoulder sits within 15 mm of the rim). Needs a deterministic remesh (single-thread QuadriFlow or retry-until-gates).
- Not done: Godot Forward+ renders, review-dir sheet sync, `psrw ship`.
