# F-243 critique (2026-11-21)

Method: real screenshots at 1280x800 and 390x844; fresh unprimed visual reviewer asked to count separable pin types, evaluate minimalist readability, and check 34-pin density; Playwright real-click, hunting-toggle, and bounding-box label-collision checks at both sizes (0 label collisions, 0 new tap-target findings).

## Pass 1 findings (unprimed reviewer) & Pass 2 polish
- **7 pin types separable & minimalist:** Reviewer separated all 7 kinds and found the 34-pin desktop map surprisingly clean with 0 pin overlaps.
- **3 visual-separation fixes applied in Pass 2:**
  1. `boss_site.svg` moved from red rim to royal violet (`#c77dff` on `#1d0b2e`) + gold crown so it never shares red with `story_dungeon.svg`.
  2. `town.svg` inverted to warm parchment-cream teardrop + dark espresso house with doorway so it never resembles dark-olive `hunting_area.svg` or an upward arrow.
  3. `optional_instance.svg` simplified to a crisp keyhole inside the sapphire hexagon (immediately self-explanatory without reading the legend).
  4. Nudged `dungeon-boss-still-kiln` inward (`x: 91.5`) away from the right map border.

## Pre-existing / out-of-scope items noted
- Sticky audio player overlaps the bottom legend row at 1280x800 and phone; 5 pre-existing header tap-target findings on 390x844.
