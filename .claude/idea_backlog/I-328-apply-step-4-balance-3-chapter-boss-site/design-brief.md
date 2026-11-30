# I-328 design brief: Step 4 boss sites + hunting grounds on Hearthbloom painted map

Register: product (`PRODUCT.md`). User: owner inspecting combat/boss coverage across Hearthbloom Basin.
Trigger: owner chose Option A (`sA`, 2026-11-21) after asking if monster/boss dungeons looked too sparse on the map.

## Visual hierarchy (7 distinct silhouettes)
1. **Party Hub (`hub.svg`, 54 px):** Gold 8-point sunburst medallion + citadel (1 pin — Kilnwatch).
2. **Chapter Boss Site (`boss_site.svg`, 48 px):** Deep plum-obsidian spiked crown-octagon with burning gold-crimson rim + crowned boss skull/bell emblem (3 pins — Great Bell, Still Kiln, Remembrance Kiln). Commands immediate visual gravity alongside the Hub.
3. **Story Dungeon (`story_dungeon.svg`, 46 px):** Crimson 45° diamond + flame archway (3 pins).
4. **Optional Instance (`optional_instance.svg`, 42 px):** Sapphire hexagon + portal swirl (2 pins).
5. **Open Activity (`open_activity.svg`, 40 px):** Emerald shield-pennant + flagged peak (4 pins).
6. **Town (`town.svg`, 34 px):** Warm espresso teardrop + white cottage (10 pins, always-visible name pill).
7. **Hunting Ground (`hunting_area.svg`, 30 px graphic in 44 px tap target):** Compact warm-olive dark disc (`#1e2618`) with amber-bronze rim (`#d9a441`) + crisp crossed swords — unmistakably combat/monster territory, intentionally smaller so 11 hunting pins enrich the countryside without visually drowning towns or bosses.

## Restraint & controls
- Hunting ground pins default to **visible** (so the map immediately shows where to fight monsters) and include a single clean pill toggle (`Hide/Show hunting grounds`) in the legend row for uncluttered town/boss inspection.
- Every hunting & boss pin sits on open terrain with 0 bounding-box overlap against town name pills at 1280 px.
- Applied roles drop the "still a proposal" disclaimer from the legend automatically.
