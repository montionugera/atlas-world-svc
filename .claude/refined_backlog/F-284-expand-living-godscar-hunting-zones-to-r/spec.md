---
title: "Expand Living Godscar Hunting Zones to RO/L2 Scale (~90 Zones + Clickable Game DB Records)"
id: F-284
from_idea: I-368
status: refined
---

# I-368: Expand Living Godscar Hunting Zones to RO/L2 Scale (~90 Zones + Clickable Game DB Records)

## Goal
Expand hunting/elite zone coverage across all 20 playable maps in `world-godscar-atlas.json` from tiny 8–15% spots (56 zones) to realistic RO/Lineage 2 open-world hunting fields (~35–55% non-town coverage, ~90 distinct zones: 5–6 per surface continent, 3–4 per vertical realm floor), create/link matching `hunting_area` Game DB records under `content/studio/nodes/`, and make zone pins clickable in the Open Map UI so clicking any hunting zone opens its Inspector Card & Game DB record.

## Acceptance Criteria
- [ ] All 20 playable maps in `content/studio/maps/world-godscar-atlas.json` expanded to 5–6 hunting zones (surface) and 3–4 hunting zones (vertical floors), total ~88–95 zones with ~35–55% map coverage (`rx/ry ~ 14–22`).
- [ ] Every zone has a `record: "node:hunting-area-..."` pointing to a valid Game DB node JSON under `content/studio/nodes/` (registered in its parent district's `grid_nodes` with zero duplicate grid coords and full `INV-01..07` compliance).
- [ ] Clicking any hunting zone pin in the Open Map (`02c_records_search.js`) selects it and shows its Inspector Card with a working `Open Game DB Record ->` link.
- [ ] `catalog.db` builds with `0 unresolved` links, `check_canon_names.mjs` is clean, Gate 1 (`psrw ship --no-deploy`) passes, and `:8788` is verified live (`HTTP 200`).
