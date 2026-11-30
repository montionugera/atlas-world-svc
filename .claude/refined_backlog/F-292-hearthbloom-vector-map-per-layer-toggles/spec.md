---
title: "Hearthbloom Vector Map: Per-Layer Toggles (Elevation, Rivers, Districts, Roads, Transports, Nodes) & Painted Underlay Blend"
id: F-292
from_idea: I-376
status: refined
---

# I-376: Hearthbloom Vector Map — Per-Layer Toggles & Painted Underlay Blend

## Problem
The Hearthbloom Basin True-Metric Vector Map (`F-291`) renders all SVG layers together without individual toggle controls for Elevation, Rivers, Districts, 18 Roads, 3 Transports, 43 Nodes, or an optional Painted Underlay blend.

## Context
Owner requested per-layer toggle controls and a Painted Underlay toggle on Hearthbloom Vector Map (2026-11-27) to inspect true metric distances, elevation contours, hydrology, and routes cleanly without clutter.

## Proposed Approach
1. Add a `<image data-vlayer="underlay">` Layer 0 inside `renderHearthbloomVectorSvg(vm, bgImage)` (hidden by default, 34% opacity when toggled on) using the view's painted image.
2. Render a compact Vector Layer Toggle Bar (`[data-wa-vlayer]` reusing existing `.wa-filter-btn` styles — zero CSS changes to `01_shell_and_styles.html`) when `vectorMode` is active: `Elevation`, `Rivers`, `Districts`, `Roads (18)`, `Transports (3)`, `Nodes (43)`, and `Painted Underlay`.
3. Wire `[data-wa-vlayer]` click handling in `initGodscarOpenMap` for instant `<1ms` layer toggling.
4. Extend `scripts/tests/hearthbloom-vector-map.test.mjs` to assert all 7 layer groups and toggle controls render cleanly.

## Acceptance criteria
- [ ] All 7 vector layers (`underlay`, `elevation`, `hydrology`, `districts`, `transports`, `routes`, `nodes`) have matching `[data-wa-vlayer]` toggle buttons when Hearthbloom Vector Mode is active.
- [ ] Toggling `Painted Underlay` blends the painted Hearthbloom plate cleanly beneath the crisp metric vector layers without shifting scale or coordinates.
- [ ] `hearthbloom-vector-map.test.mjs`, `atlas-web-record-map.test.mjs`, and Gate 1 (`psrw ship --no-deploy`) all PASS, and `:8788` serves the update live.
