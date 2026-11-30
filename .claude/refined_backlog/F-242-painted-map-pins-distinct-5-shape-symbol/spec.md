---
title: "Painted map pins: distinct 5-shape symbols and organic terrain placement"
id: F-242
status: refined
from_idea: I-327
---

# Painted map pins: distinct 5-shape symbols and organic terrain placement

## Problem

Owner verdict on F-241 (2026-11-21):
1. "หน้าตาหมุดแต่ละอย่างเหมือนกันมากไป" — shrinking painterly brown/grey cutouts inside near-identical pastel circles turned all non-town pins into blurry pebbles inside pastel dots, while towns blended into the hills.
2. "ตำแหน่ง ดูแพทเทินเหมือนกันเกินไป" — 7 of 9 dungeons had no explicit `dungeon_anchors` and all inherited the same fixed `(+6%, -6.2%)` upper-right vector from their town, creating an identical repeated pair stamp across the map; Cardamom sat in the caldera lake water.

## Sketch

- Replace the 5 blurry painterly cutouts + uniform circular CSS rings with 5 self-contained, high-contrast vector SVG map badges (`content/studio/maps/painted/hearthbloom-basin/{hub,town,story_dungeon,optional_instance,open_activity}.svg`), each with a **unique outer silhouette**, **deep dark interior**, **saturated border**, and **crisp vector glyph**:
  - `hub`: 8-point gilded sunburst medallion (gold `#f5c451` on `#1b140e`, crowned fortress) — largest (52 px)
  - `town`: warm teardrop map pin (sand-cream `#ebd3a7` on `#2a2018`, gabled house) — compact (36 px, 44 px tap target)
  - `story_dungeon`: 45° crimson diamond (scarlet `#ff4d5a` on `#3d0b14`, ornate flame gate) — bold (46 px)
  - `optional_instance`: sapphire hexagon (sky `#45b6ff` on `#0b2242`, swirling portal) — distinct (42 px)
  - `open_activity`: emerald shield-pennant (mint `#3de882` on `#0c2e1f`, flagged peak) — airy (40 px)
- Remove the uniform circular CSS ring/disc wrapper so each pin's true geometric silhouette reads cleanly on both map and legend.
- Give ALL 9 dungeons explicit `dungeon_anchors` placed organically on real Draft 5 terrain features (varied compass directions, >= 6% width separation, avoiding town name pills and bottom music bar), and nudge off-target district anchors (Cardamom onto dry east caldera rim, plus minor centering on Terracotta, Kilnfire, Saffron).

## Out of scope

Step 4 gameplay changes (boss sites, level retunes), hunting-ground pins, new base map art.

## Acceptance criteria

- [ ] Five distinct SVG symbol files exist under `content/studio/maps/painted/hearthbloom-basin/`, each <= 10 KB, with 5 different outer silhouettes; GEO-13 passes.
- [ ] All 9 dungeons have explicit `dungeon_anchors` in `hearthbloom-basin-painted.json` with varied compass offsets (no repeated default stamp) and >= 5% width separation; Cardamom sits on dry rim.
- [ ] Phone (390x844) and desktop (1280x800) screenshots reviewed by a fresh unprimed viewer confirming all 5 pin types separate immediately and positions look organic, not patterned.
- [ ] Real-click check on a town pin and a dungeon pin passes at both sizes; tap targets >= 44 px.
- [ ] `scripts/tests/atlas-web-record-map.test.mjs` and `./scripts/precheck.sh` pass; `design-brief.md` and `critique.md` are in the feature folder.
