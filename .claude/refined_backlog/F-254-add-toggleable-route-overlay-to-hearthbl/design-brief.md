# Design Brief — F-254 Hearthbloom Basin Toggleable Route Overlay

## Purpose
Expose the existing `18` `district_links` (`5` `built`, `6` `P0`, `4` `P1`, `3` `P2`) and `3` `transport_links` (`caravan` / `duct_route`) on the Hearthbloom Basin painted map (`?r=continent:continent-01-hearthbloom-basin`) without adding default visual clutter.

## Visual Direction & Hierarchy
- **Default Off (`data-routes="off"`):** Initial painted map render remains 100% uncluttered so the Step 5 v3 painting and 35 minimalist `36px` pins stay primary.
- **Progressive Disclosure (`Routes: Off` -> `Routes: Built + P0` -> `Routes: All + Transport`):**
  - `built`: solid warm gold (`#f5c451`, `4px`) — active playable corridors.
  - `P0`: dashed amber (`#f0a44b`, `3px`) — next-priority neighbor roads.
  - `P1`: dotted sage (`#8fd3a8`, `2.5px`) — secondary links.
  - `P2`: faint slate (`#9fb0c7`, `2px`) — future mystery caldera links.
  - `caravan` (`#7fd4ff`) & `duct_route` (`#d896ff`): arched quadratic Bezier curves (`stroke-dasharray: 10 6 2 6`) visually separated from straight road edges (`GEO-09`).
- **Accessibility & Touch Targets:** `.rm-routes-toggle` shares `.rm-hunting-toggle` pill styling (`min-height: 44px`, `aria-pressed`), placed inside `.record-map__legend` (`#scrollStage`) with `0px` overlap against `#zoneBgmDock`.
