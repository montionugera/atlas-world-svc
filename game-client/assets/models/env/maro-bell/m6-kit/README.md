# Maro Bell M6 house kit (F-234)

The modular facade kit of the M6 houses: 54 modules, 7 designs (D1-D7), 35 variations. Everything is
original procedural geometry built by the Blender builder in `atlas-3d-plan/tools/` (`m6_core.py`,
`m6_modules.py`, `m6_modules_market.py`, `m6_design_d1.py` .. `m6_design_d7.py`).

## Files here

| File | What it is | Who reads it |
|---|---|---|
| `m6_kit_manifest.json` | snap rules, plaster tints, `kit_scale`, the 7 design rows, 54 module rows, 35 variation rows | builder, `scripts/tests/m6-kit-manifest.test.mjs` |
| `m6_kit.glb` | the 54 modules on an exploded grid, **design units**, gates only | `m6-kit-gates.test.mjs` (never Godot) |
| `m6_kit_sheet.glb` | the same grid at world size (design x `kit_scale`), for the exploded-sheet plate | Godot M6 verify plates only |
| `m6_lineup.glb` | the 7 v1 houses side by side at world size, plus a second `D2-v1` (`M6_D2v1r_*`) on the same meshes | Godot M6 verify plates only |
| `m6_kit_report.json` | build hashes (builder, manifest, the three GLBs), per-module tris, per-variation tris / prims / gates | `m6-kit-gates.test.mjs` |
| `m6_gate_report.json` | D1 (hero house) gate report, bound to the town GLB | `m6-house-gates.test.mjs`, C# verify |
| `textures/` | the kit atlas and the D1 detail map (P2b) | Godot |

The three kit GLBs and the kit report are bound by sha256: re-export them together, commit them together.
Raw GLB bytes change on every build (triangle order); compare builds with `tools/m6_glb_canon.py`.
Godot may load `m6_lineup.glb` and `m6_kit_sheet.glb` only inside the M6 verify plate path and frees them after
the last M6 plate; neither is part of the town scene. `m6_kit.glb` is never loaded by Godot.

## Snap rules (spec "Snap conventions")

- Every number is in design units; the builder applies `kit_scale` 0.7 once, at the end (world = design x 0.7).
- Horizontal grid 2.5 m (one bay). Vertical levels 0 (ground), 3.5 (1-storey eaves), 4.0 (2-storey ground-floor
  top), 4.25 (upper floor), 7.75 (2-storey eaves).
- Authored Z-up in Blender, exported to glTF Y-up. Module origin = bottom-left corner on the outer wall plane;
  the outside faces the module's local -Y. Corners are their own modules, so walls never overlap.
- Wall thickness per storey: stone 0.5, upper 0.3; jetty offset 0.45. 1-storey stone walls are 3.5 tall.
- One roof pitch, 50 degrees (tan 50 = 1.192); spans 5.0, 7.5, 10.0. Ridge = eaves + span / 2 x tan 50 + cap,
  ridge cap 0.15, eaves overhang 0.45, verge 0.5.
- Hanging signs and awnings fix to the ground-floor top (4.0, or 3.5 on 1 storey) on bay lines; sign boards hang
  at least 2.6 m clear above the street.
- Seams close within 1 mm.

## The 54 modules (46 shared + 8 market)

Recount note: the spec says "46 + 1 mullioned frame + 7 market = 54", but its market list names 8 pieces and its
first list already holds the mullioned frame. Same total: **46 shared + 8 market = 54**.

- Shared (46, `m6_modules.py`): stone bays plain / door / shop window / window at 4.0 (`_h4p0`) and 3.5 (`_h3p5`)
  (8); upper bays plain / window / balcony door / brace A / brace B (5); `corner_ground`, `corner_upper` (2);
  `jetty_band` (1); `gable_end` (1, `material` param: plaster with king post, or stone); roof eaves / mid / ridge /
  verge / valley for spans 5.0, 7.5, 10.0 (15); `dormer`, `chimney`, `balcony` (3); door leaves arched plank /
  arched ledged / rect glazed (3); frames ground rect / upper rect / upper mullioned (3); shutters plank / ledged /
  batten (3); `flower_box`, `foundation_plinth` (2).
- Market (8): `shopfront_open_h4p0`, `shopfront_open_h3p5`, `awning_striped_1bay`, `awning_striped_2bay`,
  `sign_bracket`, `sign_board_rect`, `sign_board_round` (`m6_modules_market.py`) and `workshop_door_bay_h4p0`
  (`m6_design_d6.py`).

Each manifest module row: `id`, `kind`, `head` (`arched` only on doors), `origin_m` (its place on the exploded
sheet, on the 2.5 m grid), `level_m` (a snap level), `tris`.

## Designs, variations and the roof quota

| Design | What | Roof quota blue / terracotta / slate |
|---|---|---|
| D1 | hero house (`v1` built & gated; `v2..v5` in `unbuilt_variations` per A-P4-7 — manifest row quotas stay 3/2/0, D1-v1 town hero = blue) | 3 / 2 / 0 |
| D2 | narrow gable-front | 2 / 2 / 1 |
| D3 | 1-storey gable-front shop | 2 / 3 / 0 |
| D4 | shop house | 3 / 2 / 0 |
| D5 | L-shaped corner house | 2 / 3 / 0 |
| D6 | stone-only workshop | 1 / 2 / 2 |
| D7 | terrace pair (counts as one house) | 3 / 2 / 0 |

Total over the 35 manifest variation rows: 16 blue / 16 terracotta / 3 slate; D1-v1 is blue. Under A-P4-7 fallback, **31 rows are built and gated** (`D1-v1` + all 30 `D2-D7` rows; `D1-v2..v5` remain declared in `unbuilt_variations`); every built `D2-D7` design's 5 variations satisfy `variation_distinct` (>= 0.20 Jaccard) and kit pairs D4-v1/D5-v1 and D6-v1/D7-v1 satisfy `design_pair_distinct` (>= 0.40). Variation keys (17):
`id`, `design`, `seed`, `roof`, `plaster_tint` (0-3), `timber_stain` (0-1), `shutter_colour` (0-3), `dormers` (0-2),
`balcony`, `flower_boxes`, `awning_stripe` and `sign_shape` (D3 / D4 only, else null), `mirrored`, `unit_tint` (0-3 for D7 else null), `window_pattern` (0-2), `chimney` (0-2), `upper_dressing` (0-3). Seeds are unique;
the same seed gives the same build. Top-level `street` holds the 10 boulevard plots (W1-W5, E1-E5, 7 blue / 2 terracotta / 1 slate, D1-v1 at W3).

Budgets (spec "Budgets"): a standard house <= 12,000 triangles and <= 4 primitives, the kit houses <= 9,000 on
average; module set <= 60,000 triangles, `m6_kit.glb` <= 15 MB, plain glTF (no Draco, meshopt or quantisation).

## Kit look gates

Measured on the final composite colour (exported `COLOR_0` x kit base colour at UV0); each fails when an expected
class is absent, and generators aim at the middle of each band (`kit_bands_mid`):
`kit_age_bands` (wall-foot and under-eaves darkening, clean plaster), `kit_bay_tint_soft` (soft bay-to-bay tone on
plaster and stone, no hard step), `kit_no_masonry_patch`, `kit_roof_patches` (broad tonal patches per street-facing
slope), `kit_bands_mid`. Every variation also passes the 16 geometry gates of the lane contract
(`openings_real` .. `world_glb_matches_design`) plus its design's own gates.

## Adding a module or a design

- A module: add a builder to `MODULES` and its row to `MODULE_META` (`kind`, `head`, `level_m`, `size_m`, `bay`) in
  one file (`m6_modules.py`, a `m6_modules_*.py`, or the design file that owns it). Ids are unique kit-wide.
- A design: one file `tools/m6_design_<id>.py` with `DESIGN` (must equal its manifest design row), 5 `VARIATIONS`
  rows and optional `MODULES` / `GATES` / `MUTATIONS`. Check it with `tools/m6_design_check.sh <id>` (rc 0, every
  `[M6 gate]` PASS, under 15 s).
- Then run `--mode kit` (`blender -b --python tools/blender_maro_m6_houses.py -- --mode kit --worktree <worktree>`):
  it gates the module sheet and every variation, re-stages the three GLBs and the kit report, and writes
  `env/m6/kit/manifest_rows.json` with the module and variation rows for the manifest. A new module or design
  changes the counts (54 / 35) the node gates pin, so update the spec first.
