# F-307: Fix v3 Town Map Visualizer blind spots & visualizer-only phone UX lint

## Problem
1. **v3 Town Map adapter blind spots (`scripts/atlas_world_web/town_maps.py`):**
   - `maro_bell_v3_town` omits `bridges` (so bridges are missing and the stat chip shows `0 / 0`), omits `terrain_contours` (so the `Terrain & Cliffs` layer renders blank), and omits elevation tier metadata/styles on `paving_zones` (so all 56 paving zones across 6 elevation tiers collapse into flat grey).
2. **Visualizer rendering & phone UX (`scripts/atlas_world_web/frontend/09_town_map_visualizer.js`):**
   - Elevation tiers on paving zones have low-contrast grey stops.
   - `Falls / Bridges` stat chip displays `0 / N` on v3 maps with 0 waterfalls.
   - On phone viewports (`390x844`), layer toggle `<input type="checkbox">` inside `.tv-layer-pill` and visualizer controls fail the `>= 44x44px` tap target check (13x13px checkbox), and the bottom-left X/Z coordinate readout can be clipped/occluded by the bottom music dock.

## Scope Boundary
- Strictly scoped to `scripts/atlas_world_web/town_maps.py`, `scripts/atlas_world_web/frontend/09_town_map_visualizer.js`, and tests (`scripts/tests/test_town_maps.py`, `scripts/tests/atlas-web-town-maps.test.mjs`, `scripts/tests/atlas-web-town-viz-render.test.mjs`).
- Do NOT modify the shared global app-shell header (`01_shell_and_styles.html`).
- Preserve v2 (`maro_bell_v2`) behavior 100% intact.

## Acceptance Criteria
- [ ] `town_maps.load_town_map('maro_bell_v3_town')` returns `len(spec['bridges']) >= 2` with geometry (`x0, z0, x1, z1, width, y, y0, y1`) and labels.
- [ ] `town_maps.load_town_map('maro_bell_v3_town')` returns `len(spec['terrain_contours']) > 0` projecting v3 `levels` elevation envelopes + water/land boundary.
- [ ] `town_maps.load_town_map('maro_bell_v3_town')` attaches elevation tier metadata (`elevation_tier`, `tier_index`, `style`) across `paving_zones` with `>= 4` distinct tiers.
- [ ] `maro_bell_v2` behavior remains 100% unchanged.
- [ ] `09_town_map_visualizer.js` renders v3 elevation-coded paving palettes, bridges on top of river+paving, terrain/land contours, and handles 0 waterfalls cleanly in the stat chip (`Bridges` when `waterfalls.length === 0`, `Falls / Bridges` when `> 0`).
- [ ] On phone (`390x844`), all visualizer tap targets (`>= 44x44px`) pass layout lint with 0 visualizer-scoped defects and the X/Z coordinate readout is fully visible and unobstructed above the bottom music dock.
- [ ] Deterministic Python unit tests + existing Node tests + `ui-visual-verify` (phone + desktop) + independent code review all pass.
