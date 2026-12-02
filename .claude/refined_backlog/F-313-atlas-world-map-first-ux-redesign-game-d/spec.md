# F-313: Atlas World Map-First UX Redesign (Game DB Web)

## Problem
The World Map view in `atlas-world.joymify.local.com` (`scripts/atlas_world_web/frontend/02c_records_search.js` and `01_shell_and_styles.html`) suffers from four UX defects identified in Umi's audit:
1. **Chrome bloat:** 6 stacked horizontal bars (`wa-toolbar`, `wa-subtabs`, `wa-meta-bar`, `wa-vlayer-bar`, `wa-legend`, plus outer card padding) eat ~45% of desktop viewport height and push the map off-screen on `375px` phones.
2. **Broken mode/layer mental model:** Top-right `Hunt Zones / Routes / Labels` do nothing in Vector mode; `🎨 Painted Art` glows active-gold while displaying the *inactive* mode label; `World Overview` duplicates across 2 rows.
3. **Dead letterbox margins & HUD collision:** Fixed `12/10` aspect ratio + `max-width: calc(74vh * 1672 / 941)` creates abrupt sidebars, and the floating `+ 100% − Reset ⛶` bar directly covers the in-SVG compass rose (`N/E/W/S`).
4. **Visual clutter & no Zoom LOD:** 3 clashing neon capsule outlines read as debug chrome, and rendering 43+ nodes + 85+ 3-tier routes flat at `100%` creates label soup.

Additionally, two non-blocking Slice 1 (`F-312`) notes are folded in:
- Stabilize `scripts/probes/atlas_records_probe.mjs` DOM element querying (re-query element after `waitFor` with positive rect guard) so slow deployed hosts do not fail with stale-element rect errors.
- Explicitly verify `shattered-halo` (vector-only continent, `image: null`) on desktop + phone and Hearthbloom `Transports (0)` disabled/empty-state in the `Layers` popover with zero hardcoded counts.

## Design
1. **Full-Bleed Map-First Canvas:**
   - On `?tab=world`, remove outer `.world-atlas` card padding/margins and stacked toolbars so the map viewport starts at `y ≤ 120px` and fills `≥ 78%` viewport height on `1440×900` desktop and `≥ 70%` on `375×812` mobile (`scrollWidth <= innerWidth`), matching the ocean backdrop with zero `12/10` letterboxing.
   - Use restrained `Classic Gold & Navy` frosted-glass tokens (`#0a111e` dark navy glass, warm gold `#f5c451` active accent, `≥ 4.5:1` WCAG AA contrast; zero triple-neon outlines).
2. **Top-Left Floating Navigation & Drill-Down:**
   - Single compact breadcrumb/switcher (`Realm ▾ / World Overview › <Continent> ▾` + `↗ DB` button when `continent_record` exists + `←` back when history exists).
   - Clicking a continent pin on World Overview drills directly into that continent.
   - Clicking a Town pin/node opens the non-blocking inspector with a direct **"Open Town Map →"** action switching straight into `Town map visualizer` focused on that town.
3. **Explicit 3-State Base Map Switch:**
   - Segmented control (`Aerial Art` | `Hybrid` | `Vector`) displaying the **currently active** style.
   - Default to **`Hybrid`** (Step 5 `underlay_image` + crisp vector overlay) whenever Step 5 exists (`v.vector_map.step5_image`).
   - `Aerial Art` displays the clean Step 5 aerial art (`v.vector_map.step5_image || v.image`) with optional pins/overlays.
   - `Vector` displays clean Step 0–4 true-metric vector cartography (`underlay` hidden).
   - Vector-only continents (`shattered-halo`, no `image`/`step5_image`) open in `Vector` mode with no `Aerial Art`/`Hybrid` toggles.
4. **Single Collapsible `Layers` Popover with Dynamic Live Counts:**
   - One top-right `Layers` toggle button + collapsible popover (closed by default on mobile & desktop, dismissible with `Esc` and outside click).
   - Vector/Hybrid groups: **Terrain** (`Elevation`, `Rivers`), **Network** (`Roads` + `Primary`/`Secondary`/`Footpaths` sub-tiers, `Transports`), **Gameplay** (`Districts`, `Hunt Zones`, `Towns & Nodes`, `Labels`).
   - Every count is computed dynamically from the live `vector_map` / view payload (zero hardcoded numbers). Zero-count layers (e.g. `Transports (0)` in Hearthbloom) render cleanly with `aria-disabled="true"` muted empty-state styling.
   - All toggles function in their active mode (`Labels` hides/shows both SVG labels and pin pills; `Hunt Zones` toggles hunting zones/areas in both Vector/Hybrid and Aerial Art).
5. **Collision-Free HUD, 3-Tier Zoom LOD & Non-Blocking Inspector:**
   - Bottom-Right HUD: `+ / − / 100% / Fit / ⛶` (`tabular-nums`) + subtle North arrow (`data-wa-compass`); retire colliding in-SVG compass rose, cartouche, scalebar, and legend boxes.
   - Bottom-Left HUD: dynamic metric scalebar (updates with zoom) + compact legend pill (`0px` overlap with bottom-right controls).
   - 3-Tier Zoom LOD via `data-zoom-tier="1|2|3"` on `#worldAtlas`: `< 1.4x` (continents, districts, primary trunk roads, major towns, rivers), `1.4x–2.4x` (+ secondary roads, hunt zones, dungeons, sub-labels), `> 2.4x` (+ Tier 3B footpaths, minor nodes, bridges, entrances).
   - Non-blocking Inspector: `320px` right slide-over on desktop (clearing top-right `Layers` & bottom-right zoom HUD), non-blocking bottom sheet on mobile (`Esc` to close).

## Acceptance Criteria
- [ ] Desktop `1440×900` (`?tab=world`): map canvas starts at `y ≤ 120px`, fills `≥ 78%` viewport height, `scrollWidth <= innerWidth`, `0px` overlap across all HUD widgets, zero hardcoded layer counts.
- [ ] Phone `375×812` (`?tab=world`): map canvas fills `≥ 70%` viewport height, `scrollWidth <= innerWidth`, all visible interactive HUD buttons `≥ 44×44px`, `Layers` popover closed by default.
- [ ] Base map switch (`Aerial Art` / `Hybrid` / `Vector`) reflects active state; Hearthbloom defaults to `Hybrid`; `shattered-halo` (`image: null`) renders cleanly in `Vector` mode with no painted toggle on desktop + phone.
- [ ] Single `Layers` popover groups Terrain / Network / Gameplay with live payload counts, `Transports (0)` renders cleanly disabled/empty-state, and `Esc` / outside click dismisses popover and inspector.
- [ ] 3-Tier Zoom LOD activates across `<1.4x`, `1.4x–2.4x`, `>2.4x`, and Town pin inspector provides **"Open Town Map →"** drill-down into `Town map visualizer`.
- [ ] WCAG 2.2 AA: `:focus-visible` outlines, `Esc` dismissal, `≥ 4.5:1` contrast on HUD pills & map labels.
- [ ] `scripts/probes/atlas_records_probe.mjs` stabilized against stale-element rect errors and passes locally + on live `http://atlas-world.joymify.local.com`.
- [ ] 8 browser screenshots saved under `/Users/pasitnusso/OpenBot/Shared/reviews/atlas-world-map-ux/` and visually verified.
- [ ] Full `psrw` Gate 1 (`scripts/precheck.sh`) passes and feature ships via `psrw ship --no-deploy` to `release/1.37`.
