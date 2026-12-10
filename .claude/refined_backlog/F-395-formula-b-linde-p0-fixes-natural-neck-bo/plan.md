# Formula B Linde P0 fixes: natural neck, boot toe weights, skirt-thigh, ankle robe Implementation Plan

Lane `tooling-tests`; files: `atelier/asset-forge/scripts/build_formula_b_character.py`,
`atelier/asset-forge/recipes/formula_b_linde.json`, `atelier/asset-forge/tests/formula-b-masks.test.mjs`,
`atelier/asset-forge/README.md`. No C#, no GLB in git.

1. Pure helpers at module level, unit-tested through Blender's Python: `crown_mask` (mannequin skin by crown
   colour + hue + saturation), `collar_top` (first cloth-majority slice under the bare neck), `foot_shares` (boot
   side / foot / toe shares). Test: `node --test tests/formula-b-masks.test.mjs`.
2. Neck: crown-aware collar top; `lift_shoulders` closes the measured shoulder-line gap to the base body (capped by
   `shoulderLiftMaxM`); `recentre_neck` circle-fits the outfit neck at the face rim and shifts the neck band onto the
   FaceMesh axis; `hug_neck` uses two horizontal ring cuts + band-only subdivide + local Taubin + re-seat (no spokes).
3. QuadriFlow `mend`: crumb islands dropped, small holes filled (thin robe panels).
4. Skin re-tint also takes crown-coloured mannequin texels.
5. `sanitize_feet` after bone heat: boot vertices on own Foot/ToeBase (monotonic toe blend), hem/other vertices lose
   foot weight. Hem chains seeded at the foot joints; front chains parented to `*UpLeg`; residual Hips weight on
   front skirt follows the thigh.
6. Recipe: scout source `glaze_singer_robe_v1.glb`, `shoulderLiftMaxM`.
7. Rebuild all parts, `formula_b_gates.mjs` 22/22, forge `npm test`, Blender sheets, windowed Godot Forward+ verify +
   renders, independent visual check, `psrw ship --no-deploy`.

## Ship notes (2026-12-10)

- Gates: `formula_b_gates.mjs` 22/22 (seam step scout 1.35 mm, vanguard 1.32 mm); forge `npm test` 176 pass / 0 fail / 2 skip; Godot 4.7 Forward+ `MODULAR_OUTFIT_VERIFY` PASS.
- Deviations from spec: collar top lands at 0.875/0.877 H (not 0.865-0.870); the neck reads shorter through `lift_shoulders` (scout +18 mm, vanguard +8 mm) and `recentre_neck` (fit circle on the FaceMesh axis, radial falloff so shoulders stay on the rig). Seam inset is 0.7 mm with a third ring cut at rim+4 mm and adaptive sag splits; QuadriFlow input gets `mend()` (crumb removal, small-hole fill). Bake now fills unreached texels (magenta sentinel) and the neck paint covers only the seated wall (fixed the grey chest blotch).
- Boots: the foot share fades by height only (no instep Foot/Leg step); vertices under 7 cm stay boot even when the hem tail marks them, and boot vertices never join a hem chain (fixed the toe needle in Walk/Run).
- OPEN: the scout's stand collar has an inner lining that `seat` lays onto the outer wall, so the clay close-up still shows a z-fighting sawtooth at 1.104-1.116 m (60-250 of 360 outermost rays hit back faces; vanguard 0-8). Three fixes (normal test, cover test, lining deletion) broke the seam gate or opened holes; 3-strike breaker stopped. Not visible at Godot gameplay distance. Next: separate the lining before remesh.
- Shoulder gap at |x|=0.06 is still 37-45 mm on the scout (no gate measures it).
