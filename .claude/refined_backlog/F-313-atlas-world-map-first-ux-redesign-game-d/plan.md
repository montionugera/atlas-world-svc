# F-313 Implementation Plan — Atlas World Map-First UX Redesign

## Task 1 — Full-Bleed Map-First CSS & Theme Tokens (`01_shell_and_styles.html`)
- Replace `.world-atlas` / `.wa-*` styles (lines 448–539) with full-bleed map-first layout:
  - Immersive mode for `?tab=world` (`.record-page--world-atlas`) fills `#scrollStage` cleanly (`padding: 0`, flex column, `y ≤ 120px`, `≥ 78%` desktop / `≥ 70%` phone height) while record-page embeds stay tall and responsive.
  - Restrained `Classic Gold & Navy` frosted-glass HUD surfaces, single gold active accent (`#f5c451`), WCAG AA contrast (`≥ 4.5:1`), `:focus-visible` outlines, `tabular-nums`, and `@media (prefers-reduced-motion: reduce)`.
  - 3-Tier Zoom LOD CSS selectors driven by `#worldAtlas[data-zoom-tier="1|2|3"]` and layer visibility selectors driven by `data-vlayer-*` / `data-show-*`.
  - Mobile (`≤ 720px`) rules: `≥ 44×44px` touch targets on all HUD buttons, compact bottom-sheet inspector, non-overlapping HUD corners.

## Task 2 — Map-First Markup, 3-State Base Switch, Unified Layers Popover & Town Drill-Down (`02c_records_search.js`)
- Refactor `renderHearthbloomVectorSvg`:
  - Classify routes into `primary`, `secondary`, `footpath` (`data-route-tier`), render `ridges` & `macro_zones` in `elevation` layer when contours are absent, separate hunting areas/zones into `hunts` layer and labels into `labels` layer, and retire colliding in-SVG compass/cartouche/scalebar/legend.
  - Keep `hbFrameClip`, `hbLandClip`, 2-pass `banks_polygon_km`, lake `polygon_km`, legacy hydrology fallback, `image[data-vlayer="underlay"]`, and all `data-vdistrict`/`data-vroute`/`data-vnode`/`data-ventrance`/`data-vbridge`/`data-vselect` attributes intact.
- Refactor `renderGodscarOpenMap` / `renderGodscarOpenMapView` / `initGodscarOpenMap`:
  - Top-Left HUD: unified breadcrumb/switcher (`Realm ▾ / World Overview › View ▾` + `←` back + `↗ DB` button).
  - Top-Center HUD: 3-state segmented base map switch (`Aerial Art` | `Hybrid` | `Vector`), defaulting to `Hybrid` when Step 5 exists, and `Vector`-only with no painted toggles when `!v.image && !step5_image`.
  - Top-Right HUD: single collapsible `Layers` button + grouped popover (`Terrain` / `Network` / `Gameplay`) with live dynamic counts, `aria-disabled="true"` empty-state for `0`-count layers (e.g. `Transports (0)`), `Esc` & outside-click dismissal.
  - Bottom-Left HUD: dynamic metric scalebar + compact legend pill.
  - Bottom-Right HUD: North arrow (`data-wa-compass`) + `+ / − / 100% / Fit / ⛶` controls.
  - Non-blocking right slide-over (desktop) / bottom sheet (mobile) inspector with direct **"Open Town Map →"** action wired to `switchTab('town-visualizer')` + `townVizSelectTown(...)`.
  - Single-click drill-down on World Overview continent pins; live `data-zoom-tier` update in `applyTransform()`.

## Task 3 — Stabilize `atlas_records_probe.mjs`, Add Dedicated World Map UX Probe & Update Unit Tests
- Stabilize `scripts/probes/atlas_records_probe.mjs` with resilient `clickSel` / re-query helper (Fahsai Note 1) and align its F-312 section with the new 3-state base switch + Layers popover.
- Add `scripts/probes/atlas_world_map_ux_probe.mjs` enforcing all desktop `1440×900` + phone `375×812` geometry, overlap, touch-target, a11y (`:focus-visible`, `Esc`, WCAG contrast), `shattered-halo`, Hearthbloom `Transports (0)`, Zoom LOD, and Town Map drill-down gates + optional `--screenshots-dir` capture.
- Wire `atlas_world_map_ux_probe.mjs` into `scripts/precheck.sh` `explorer_probes()`.
- Update `scripts/tests/hearthbloom-vector-map.test.mjs` and add unit tests covering 3-state base switch, dynamic route tiers, `Transports (0)` disabled state, and retired in-SVG compass.

## Task 4 — Real Browser Visual Verification, Independent Review, Ship & Live Deploy Verification
- Run unit tests + `ui-visual-verify` + `atlas_world_map_ux_probe.mjs --screenshots-dir /Users/pasitnusso/OpenBot/Shared/reviews/atlas-world-map-ux` capturing all 8 desktop/phone screenshots.
- Visually inspect all screenshots (`Read` downscaled copies + `vision_qa` independent visual checker).
- Run independent AIOS review chain (`aios-verifier`, parallel `aios-reviewer` + `aios-silent-failures`, remediate, `aios-falsifier`).
- Run `psrw ship --no-deploy` (full Gate 1) onto `release/1.37`.
- Deploy live via `./scripts/deploy-local.sh --web-only` and run `atlas_records_probe.mjs` + `atlas_world_map_ux_probe.mjs` against `http://atlas-world.joymify.local.com/`.
