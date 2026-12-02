# Plan: F-307 v3 Town Map Visualizer & Phone UX

1. **Server adapter (`scripts/atlas_world_web/town_maps.py`)**:
   - Project `bridges` from v3 `roads` where `kind == "bridge"` or `id.startswith("bridge_")` using endpoint node coordinates, width, y/y0/y1, and human-readable label.
   - Compute `terrain_contours` in `_v3_view` via padded 2D convex hulls (Andrew's monotone chain) for base land extent and ascending `levels` elevation tiers (`river_wade`..`citadel`) from `courts`, `nodes`, `masses`, and `water`.
   - Enrich v3 `paving_zones` in `_baked_view` with `elevation_tier` (nearest level name), `tier_index`, and tier-specific `style` keys (`river_wade_stone`, `dock_timber`, `forecourt_cobble`, `town_flagstone`, `terrace_slate`, `citadel_marble`).
   - Add `bridges` to `COUNT_KEYS`? Keep `COUNT_KEYS` additive/compatible (existing tests filter specific keys, and `meta.counts` stays backwards-compatible).
2. **Frontend visualizer (`scripts/atlas_world_web/frontend/09_town_map_visualizer.js`)**:
   - Add v3 elevation-tier palette lookup + terrain contour tones (`tier_land`, `tier_dock`, `tier_forecourt`, `tier_town_lower`, `tier_terrace`, `tier_citadel`) and render bridges above paving (`renderTownVizBridges`).
   - Show elevation tier legend in toolbar when v3 tiers are present.
   - Update `Falls / Bridges` stat chip to display `Bridges` cleanly when `waterfalls.length === 0`, preserving `Falls / Bridges` when `> 0`.
   - Fix phone (`<= 640px` / `<= 767px`) tap targets (`>= 44x44px` on `.tv-layer-pill`, `.tv-zoom-btn`, `.tv-header__controls .joy-button/.joy-select`, `.tv-district-btn`, `.tv-modal__head button`) and reposition `.tv-hud--bl` X/Z readout safely inside the top-left / clear of the bottom music dock on mobile.
3. **Tests & Visual QA**:
   - Add `scripts/tests/test_town_maps.py` (Python unittest) and extend `scripts/tests/atlas-web-town-maps.test.mjs` & `scripts/tests/atlas-web-town-viz-render.test.mjs`.
   - Start local `catalog_explorer_web.py` from F-307 worktree and run `ui-visual-verify` (`shoot.mjs`) on `?tab=town-visualizer` at `390x844` and `1280x800`, inspect screenshots, fix any issues.
   - Run independent code review (`invoke_subagent`) + remediate findings.
   - Commit cleanly and run `psrw ship --no-deploy`.
