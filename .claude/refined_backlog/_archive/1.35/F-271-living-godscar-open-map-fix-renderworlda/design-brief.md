# Design Brief: F-271 Living Godscar Open Map Redesign

## Problem Observed (Before Screenshots)
1. Global function collision (`08_catalog_and_3d_modal_views.js:880` overwriting `02c_records_search.js:266`) prevented the new 19-plate Living Godscar Open Map from ever rendering; users saw the legacy Maxion / L2Hub Aden Parchment widget squeezed into a narrow column.
2. Even once rendered, the initial `F-260` layout had:
   - Narrow `.record-page` width constraining the painted world map.
   - 10–15 multi-line dark pills rendered simultaneously over the artwork, obscuring terrain details.
   - No interactive Marker Inspector Card for viewing details and jumping to Game DB records or child continents/floors.
   - Center-only wheel zoom (no cursor-anchored zoom, no pinch-to-zoom, no fullscreen mode).

## Design Direction
- **Aesthetic:** Cartographic Dark Atelier — warm gold (`#f5c451`) active realm accents, crisp slate glass overlays (`rgba(10, 15, 28, 0.88)` with `backdrop-filter: blur(8px)`), full-bleed painted map canvas as the undeniable hero.
- **Hierarchy:**
  1. Full-width breakout `.record-page--atlas` (`max-width: 1480px`) so the map breathes on desktop.
  2. Clean 2-tier navigation bar: Realm segmented pills (`Surface`, `Underwater`, `Under-Earth`, `Sky Tower`, `Death Realm`) + horizontally scrollable Continent/Floor chips + compact right-aligned utility toggles (`Zones`, `Routes`, `Labels`, `Fullscreen`).
  3. Uncluttered map pins: crisp color-coded circular markers with single-line compact tags (subtitles revealed on hover/selection or zoom ≥ 1.6x).
  4. Floating Inspector Card (bottom-left on desktop, cleanly docked below canvas on mobile) displaying selected pin type, title, level band/role, and primary CTA (`Enter Continent / Floor →` and/or `Open Game DB Record →`).
- **Accessibility & Touch:** All interactive Atlas buttons ≥ 44×44px; keyboard focusable pins; clean 390×844 mobile stack with zero horizontal overflow.
