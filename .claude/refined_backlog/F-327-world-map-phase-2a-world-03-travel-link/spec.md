---
title: "World map Phase 2A: WORLD-03 travel-link reconcile, 9 waiver burn-down, Hearthbloom inland-lake lore, spatial bundle schema"
id: F-327
status: refined
from_idea: I-413
---

# World map Phase 2A: WORLD-03 travel-link reconcile, 9 waiver burn-down, Hearthbloom inland-lake lore, spatial bundle schema

Canonical approved brief: `/Users/pasitnusso/OpenBot/Shared/briefs/atlas-world-map-phase2a-content-docs.md` (Audy §4 Preflight PASS a72b4372 / 02f6d4ba). Lane: `content-docs` (content/** only).

## Problem

`world_topology_gates.py --no-waivers` reports 9 WORLD-03 defects: 3 travel_links whose mode no L0 `edge_contracts` entry allows (05->01 sea_ship, 06->01 sea_ship, 10->05 port_ferry) and 6 missing contracted return links. Hearthbloom lore (Glaze River Delta, Kiln Lighthouse Spit) still describes an open sea that the L0 contract forbids (Hearthbloom has no sea edge).

## Why now

Phase 1A (F-325) and 1B (F-326) shipped the gates and waiver ledger on release/1.38; Phase 2A is the first burn-down wave, and Wave 2B/2C need the spatial bundle schema.

## Sketch

- 05->01: sea_ship -> river_barge (contracted). 06->01 and 10->05: delete (uncontracted; no new 01->06 / 05->10).
- Add contracted returns: 01->04, 01->05, 01->11, 02->11, 03->12, 06->11, 11->10.
- Rewrite delta / lighthouse prose to inland lake-outlet + river-rapids beacon toward Verdant's Delta Canopy Port.
- Delete the 9 WORLD-03 rows from `world-gate-waivers.json` (45 -> 36).
- New `content/schemas/world-spatial-bundle.schema.json`.

## Acceptance criteria

- [ ] `python3 scripts/world_topology_gates.py --no-waivers` reports 0 WORLD-03 violations
- [ ] `python3 scripts/world_topology_gates.py` exits 0 (no STALE_WAIVER)
- [ ] `world-gate-waivers.json` has 36 rows, none WORLD-03
- [ ] `python3 scripts/validate_studio_hierarchy.py --check` exits 0
- [ ] `validate_org.py check-diff --lane content-docs` OK (content/** only)
- [ ] `./scripts/precheck.sh --no-install` (no PRECHECK_FULL) passes
- [ ] All NPCs, quests, town names and districts preserved
