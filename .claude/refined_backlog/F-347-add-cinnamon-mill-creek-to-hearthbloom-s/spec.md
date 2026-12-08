---
title: "Add cinnamon-mill-creek to Hearthbloom Step 0-4 and Step 5"
id: F-347
status: refined
from_idea: I-434
---

# Add cinnamon-mill-creek to Hearthbloom Step 0-4 and Step 5

## Problem

The Tava Fair v2 town plan asks for a creek (`source="step4_hydrology_request"`) that Hearthbloom's
Step 0-4 hydrology does not have, so `audit_town_plan.py` EV-1B reports `STALE_HYDROLOGY_REQUEST`.

## Why now

F-346 (Wave 1B) shipped the optional `local-creeks.json` loader; Wave 2 of the town-contract pilot
(`TASK-ATLASWORLD-CINNAMON-CREEK-STEP4-5`, Audy §4 preflight PASS `bcf4f423`) adds the data.

## Sketch

Lane `content-docs` only. Wave 2: add `content/studio/maps/local-creeks.json` (Hearthbloom
`cinnamon-mill-creek`), regenerate only Hearthbloom Step 0-3 + Step 4, export the Step 4 SVG
Vector Viewer for Owner sign-off, and stop unmerged (`STEP5_STALE` expected). Wave 3, after Owner
sign-off, updates Step 5 in the same worktree and ships once.

## Acceptance criteria

- [ ] `content/studio/maps/local-creeks.json` holds `cinnamon-mill-creek` for Hearthbloom only
- [ ] Hearthbloom Step 0-3 and Step 4 carry `cinnamon-mill-creek` as `kind == "creek"`, `sinuosity >= 1.03`, all rivers downhill, no disconnected mouths, no submerged towns, no towns without a safe gate, `unbridged_water_routes == []`
- [ ] `link-ginger-steam-terraces--cinnamon-bellows-bluff` has a bridge over the creek; `town-cinnamon-mill-haven` stays at (3.0, 5.65) with `elev_m` delta <= 0.5 m; `dungeon-spice-kiln-cellar` untouched; W and NW < 0.25 at (3.00, 5.65)
- [ ] `world-topology.json` and the 8 other continents are byte-identical to release/1.38
- [ ] `--check-early-parity` for Hearthbloom exits 0; Tava Fair v2 plan gives EV-1B P1=0 P2=1 unmodified and P1=0 P2=0 when sourced from `step4_hydrology` / `cinnamon-mill-creek`
- [ ] Step 4 SVG Vector Viewer HTML + PNG and a 2.5x Tava Fair creek zoom PNG are exported for Owner sign-off
- [ ] Wave 3 (after sign-off): Step 5 updated, `step5_qa_gate.py` exits 0, one `psrw ship`
