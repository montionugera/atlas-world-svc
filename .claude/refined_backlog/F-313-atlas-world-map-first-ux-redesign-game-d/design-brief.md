# F-313 Design Brief — Atlas World Map-First UX Redesign

## Product Register & Aesthetic Direction
- **Surface:** Game DB Web World Map (`atlas-world.joymify.local.com/?tab=world` and record-page embeds).
- **Register:** Product UI (`Classic Gold & Navy` theme). Restrained dark navy frosted-glass HUD (`rgba(8, 15, 28, 0.90)`) with a single warm gold active accent (`#f5c451`) and deep cartographic ocean backdrop (`radial-gradient(#154d69 -> #061926)`). Retired all 3 clashing neon capsule borders (gold + cyan + green) and removed outer card/toolbar bloat.
- **Typography & Numbers:** Existing `Inter` sans-serif UI tokens (`12–16px` fixed scale, `tabular-nums` on zoom readout & live counts) paired with haloed serif district labels in SVG cartography.

## Spatial Architecture
1. **Full-Bleed Edge-to-Edge Viewport:** Slim top chrome + zero-padding immersive wrapper on `?tab=world` (`y=90px ≤ 120px`, `84.6%` vh on `1440×900` desktop; `80.3%` vh on `375×812` phone; `0px` horizontal overflow).
2. **Top-Left Floating Breadcrumb:** Single-row `← | Surface ▾ / Overview › <Continent> ▾ | ↗ DB` switcher; single-click continent drill-down from World Overview; direct **"Open Town Map →"** drill-down from Town pin inspector into `Town map visualizer`.
3. **Top-Center 3-State Base Map Switch:** `Aerial Art | Hybrid | Vector` segmented control showing the active state (`Hybrid` default when Step 5 exists; `Vector (Step 0–3)` read-only chip on vector-only continents such as `shattered-halo`).
4. **Top-Right Collapsible `Layers` Popover:** Single toggle button + grouped popover (`Terrain` / `Network` / `Gameplay`) with live dynamic payload counts, `aria-disabled="true"` muted empty states (`Transports (0) None`), active-only Step 5 Aerial Art layers (`Towns (N)` + `Labels`), closed by default, dismissed via `Esc` and outside click.
5. **Collision-Free Bottom HUD & Non-Blocking Inspector:**
   - Bottom-Left: dynamic geodetic metric scalebar + compact legend pill (mobile `Key` popover).
   - Bottom-Right: subtle North arrow (`data-wa-compass`, retiring colliding in-SVG compass rose) + `+ / 100% / − / Fit / ⛶`.
   - Inspector: `320px` right slide-over on desktop (clearing top-right & bottom-right HUDs) / non-blocking bottom sheet on mobile.
   - 3-Tier Zoom LOD (`<1.4×`, `1.4–2.4×`, `>2.4×`) + deterministic 2D SVG label collision avoidance.
