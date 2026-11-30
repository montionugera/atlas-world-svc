---
title: "Hearthbloom Vector Map v2: 7/7 Cartography Complete (Organic Terrain, Fantasy SVG, Aligned Underlay, Inspector Card & Codex QA >= 8.5)"
id: F-293
from_idea: I-377
status: refined
---

# I-377: Hearthbloom Vector Map v2 — 7/7 Cartography Complete

## Problem
Hearthbloom Vector Map v1 (`F-291`/`F-292`) is a structural polygon/circle skeleton that does not yet meet the 7 Map Production Criteria: blocky 8-gon districts, dark wireframe styling, overlapping labels, misaligned painted underlay, missing hunting zone regions and Inspector Card, and zero Visual QA verification.

## Context
Owner approved closing all 7 Map Production Criteria on Hearthbloom Basin (2026-11-27) before moving on to the Monsters & Drops DB phase.

## Proposed Approach
1. Upgrade `content/studio/maps/hearthbloom-vector.json` to v2 with organic landmass coastline, smooth topographic elevation contours (`E0..E4`), meandering multi-point hydrology (Glaze River + Delta branches + Amber Creek + Saffron Canal + Lotus Basin), realistic curved roads following terrain, mountain/forest cartographic feature clusters, and explicit Hunting Zone areas.
2. Upgrade `renderHearthbloomVectorSvg` in `scripts/atlas_world_web/frontend/02c_records_search.js` to a Wonderdraft/Genshin-inspired sunlit fantasy cartographic SVG renderer:
   - Subtle parchment paper grain & coastal water ripples, shaded mountain peaks, tree clusters, compass rose, clean non-overlapping labels (route distance badges on hover/click or clean non-colliding placement), crisp distinct icons for towns/dungeons/hunting zones, and live Scale Bar (`1u = 1m`).
3. Wire click-to-Inspector Card for vector districts, roads, and nodes (showing `km`, `walk_minutes`, `elevation`, `climate/weather`, `spawns`, and `Open Game DB Record →` without abruptly leaving the map).
4. Export headless Blueprint PNG (`rsvg-convert`) directly from `hearthbloom-vector.json`, generate a pixel-aligned Terrain-Only Painted Underlay via ChatGPT (`from @claudia`) matching the exact coastline/rivers/mountains, and save as `content/studio/maps/hearthbloom-vector-underlay.webp`.
5. Render the final composited Vector Map SVG to PNG via `rsvg-convert` and pass **Codex Vision QA (`>= 8.5/10`)** before shipping via `psrw ship --no-deploy`.

## Acceptance criteria
- [ ] Organic landmass, smooth elevation contours, meandering rivers/delta, terrain-following 18 roads, 3 transports, 11 districts, and 43 nodes pass `scripts/validate_vector_map.py` (0 errors).
- [ ] Sunlit fantasy cartographic SVG with mountain/forest/town iconography, compass rose, zero overlapping labels, and pixel-aligned `hearthbloom-vector-underlay.webp` underlay.
- [ ] Clicking any district, road, or node in Vector Mode opens the in-map Inspector Card with metric stats and `Open Game DB Record →`.
- [ ] Rendered Hearthbloom Vector Map PNG passes independent **Codex Vision QA >= 8.5/10** with zero critical readability/overlap defects.
- [ ] `hearthbloom-vector-map.test.mjs`, `atlas-web-record-map.test.mjs`, and Gate 1 (`psrw ship --no-deploy`) all PASS, and `:8788` serves it live.
