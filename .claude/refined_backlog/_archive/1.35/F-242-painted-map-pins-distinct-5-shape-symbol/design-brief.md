# I-327 design brief: 5 unmistakable silhouettes & organic terrain pins

Register: product (`PRODUCT.md`). User: owner reviewing Hearthbloom Basin on desktop and phone.
Trigger: owner on F-241 (2026-11-21): "1 หน้าตาหมุดแต่ละอย่างเหมือนกันมากไป / 2 ตำแหน่ง ดูแพทเทินเหมือนกันเกินไป".

## Root causes diagnosed from F-241 screenshot
1. Painterly isometric icons shrink to ~24 px muddy grey/brown blobs inside pale pastel circles; 3 of 4 framed pins share the exact same circle silhouette.
2. 7 of 9 dungeons fell back to `DUNGEON_OFFSETS[0] = (+6, -3.5*ratio)`, stamping an identical town+NE-dungeon couple across the whole map. Cardamom sat inside the caldera lake.

## Design decisions
1. **Silhouette-first icon system (5 distinct shapes + dark high-contrast interiors + crisp single-idea vector glyphs):**
   - `hub` (1 pin): 8-point gilded star medallion (`#f5c451` on `#1b140e`, 52 px) with crowned citadel — unmistakable focal point.
   - `town` (10 pins): compact warm teardrop map pin (`#ebd3a7` on `#2a2018`, 36 px graphic in 44 px hit box) with gabled cottage — calm, points to the settlement without burying it.
   - `story_dungeon` (3 pins): 45° crimson diamond (`#ff4d5a` on `#3d0b14`, 46 px) with twin-pillar flame archway.
   - `optional_instance` (2 pins): sapphire hexagon (`#45b6ff` on `#0b2242`, 42 px) with arcane portal swirl.
   - `open_activity` (4 pins): emerald shield-pennant (`#3de882` on `#0c2e1f`, 40 px) with flagged mountain peak.
2. **Self-contained SVG badges:** Putting the shaped badge + dark fill + stroke + crisp glyph inside each `.svg` eliminates circular CSS ring clutter and guarantees the legend chips mirror the map 1:1.
3. **Organic terrain placement:** Every dungeon gets an explicit `dungeon_anchors` coordinate on a real Draft 5 landmark (ridge pass, river-bend forest, cliff outcrop, hillside clearing, rocky crag, stepped canyon, cliff ledges, orchard foothills, delta marsh) with varied compass bearings (WNW, NW, WSW, SW, ENE, NE, ESE, SE, W) and >= 6% width spacing.
4. **Hit targets & accessibility:** Every pin button keeps `min-width: 44px; min-height: 44px` and keyboard focus ring.
