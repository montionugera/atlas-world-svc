# F-242 critique (2026-11-21)

Method: real screenshots at 1280x800 and 390x844; fresh unprimed visual reviewer asked to count separable pin types, judge spatial placement, and scan for defects; Playwright real-click + tap-target check at both sizes (20 pins, min tap 44 px, scrollWidth unchanged).

## Pass 1 findings (unprimed reviewer)
- **5 pin types: PASS.** All 5 kinds separated immediately on both desktop and phone by silhouette, hue, and icon: gold sunburst medallion (Hub), dark-brown teardrop with house (Town), red rotated diamond with flame arch (Story Dungeon), blue hexagon with portal swirl (Optional Instance), green shield-pennant with flagged peak (Open Activity). None looked similar.
- **Spatial placement: PASS.** Read as organic and landmark-based rather than grid-like or stamped pairs.
- **Defects caught on Pass 1 (fixed in Pass 2):** Three dungeon pins touched the left/right edges of neighbouring town name pills at 1280 px (`dungeon-medallion-heart-vault` near Terracotta label, `dungeon-spice-kiln-cellar` near Cinnamon label, `dungeon-teapot-steam-cistern` near Ginger label). Moved all three clear of the name-pill rows while preserving >= 8% width separation and varied bearings.

## Pre-existing / out-of-scope items noted
- Sticky audio player overlaps the bottom legend at 1280x800 and phone; 5 pre-existing header tap-target findings on 390x844 (`shoot.mjs`); raw route priority string in continent subtitle.
