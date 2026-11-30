---
title: "Painted map pins: uniform icon size across all 7 pin types"
id: F-244
status: refined
from_idea: I-329
---

# Painted map pins: uniform icon size across all 7 pin types

## Problem

Owner on F-243 (2026-11-21): "เท่ากันเถอะ ไม่มีใครเข้าใจหรอก" — varying pin icon sizes (54/48/46/42/40/34/30 px) read as accidental inconsistency rather than intentional hierarchy; shape, color, and minimalist glyph already carry the 7 types cleanly.

## Sketch

- Set every `.rm-pin` hit box to a uniform `44px x 44px` and every `.rm-pin__icon` to a uniform `36px x 36px` across all 7 pin types (`hub`, `town`, `boss_site`, `story_dungeon`, `optional_instance`, `open_activity`, `hunting_area`).
- Keep subtle drop-shadow accents on `hub` and `boss_site` without changing their dimensions.

## Acceptance criteria

- [ ] All 34 pins on Hearthbloom Basin render at identical `36px x 36px` icon size (`44px x 44px` tap target) verified via Playwright `getBoundingClientRect()`.
- [ ] 0 bounding-box label collisions on desktop (1280x800); phone (390x844) + desktop screenshots captured; `atlas-web-record-map.test.mjs` and Gate 1 pass.
