---
title: "Unified 6-Menu Game DB IA: Living Godscar Open Map default, 463 Studio Mobs/813 Drops/463 Cards & 58/58 District Geography"
id: F-290
from_idea: I-374
status: refined
---

# I-374: Unified 6-Menu Sidebar IA & Living Godscar Open Map as World Default

## Problem
Clicking `World` in the sidebar lands on the legacy `World studio` (a 5-row cluttered vector/GIS toolbar), while the new Living Godscar Open Map (20 painted 9+ maps, 120 clickable hunting zones) is buried inside a Record Page (`/?r=world:...`). Meanwhile, the sidebar has 11 fragmented sections mixing Game DB pages with Dev/3D tools and legacy concepts, and `Open in World` on Record Pages bounces users back to legacy `?tab=studio`.

## Context
Owner selected the 6-menu sidebar consolidation (`Home`, `World`, `Monsters & Drops`, `Classes & Quests`, `Lore & Art`, `Dev/Archive`) and asked to complete the World Map & Navigation cleanup first before moving on to Mob/Drop DB unification.

## Proposed Approach
1. Consolidate `NAV_GROUPS` in `scripts/atlas_world_web/frontend/02_state_and_composable_layers.js` into 6 clean sections:
   - `Home` (`home`)
   - `World` (`world` as default first tab, `maps` as Map directory)
   - `Monsters & Drops` (`mobs`, `gear`)
   - `Classes & Quests` (`jobs`, `quests`, `dungeons`, `elements`, `enchant`, `siege`)
   - `Lore & Art` (`lore`, `races`, `concept-arts`, `art`)
   - `Dev/Archive` (`studio`, `map-sheets`, `bestiary`, `assets`, `audio`, `coverage`, `sql`, `combat-lab`, `docs`, `brushes`, `map-builder`, `archive`)
2. Make `World` (`tab=world`, `renderWorldAtlas()`) render the live interactive **Living Godscar Open Map** directly (loading `/api/record?kind=world&id=world-history-cradle-of-embers` and mounting `renderGodscarOpenMap` + `initGodscarOpenMap`) instead of the old list/table.
3. Add a clean `← World Map` button on `continent` / `district` / `node` Record Pages (`02c_records_search.js`) and keep all legacy routes (`?tab=studio`, `?tab=map-sheets`, etc.) intact under `Dev/Archive`.
4. Update sidebar label assertions in `scripts/probes/atlas_records_probe.mjs` and `scripts/tests/e2e/atlas-upright-toggle.e2e.mjs` so Gate 1 passes 100%.

## Acceptance criteria
- [ ] Sidebar displays exactly 6 clean top-level sections: `Home`, `World`, `Monsters & Drops`, `Classes & Quests`, `Lore & Art`, `Dev/Archive`.
- [ ] Clicking `World` opens the interactive Living Godscar Open Map directly (no 5-row legacy vector toolbar).
- [ ] Legacy `World studio`, `Map sheets`, and `Bestiary` remain accessible under `Dev/Archive` without breaking existing routes.
- [ ] `atlas-web-record-map.test.mjs`, `atlas_records_probe.mjs`, and Gate 1 (`psrw ship --no-deploy`) all PASS, and `:8788` serves the updated UI cleanly.
