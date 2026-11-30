---
title: "Living Godscar Atlas: 4-Realm Multi-Floor World Map (Surface / Sky / Underground / Abyssal) with Hunter Zones, MVPs, Raid Bosses & Hero Landmark Portraits"
id: F-260
from_idea: I-352
status: refined
---

# Spec: Living Godscar Atlas — Vertical Slice #1 (`I-352`)

## Governing Specs
- `docs/superpowers/specs/2026-11-23-living-godscar-world-atlas-spec.md` (owner-approved Concept 1 — Living Godscar Atlas, updated 2026-11-24 with Multi-Floor `Floor 1 -> 2 -> 3` + MMORPG Hunter Zone / Field MVP / Raid Boss ladder)
- `docs/superpowers/plans/2026-11-24-atlas-map-plan-rollout-from-abyssal-template.md`

## Goal
Implement Vertical Slice #1 of the expandable **Living Godscar Atlas** on `?r=world:world-history-cradle-of-embers`:
1. Data-driven multi-realm, multi-floor World Atlas config (`content/studio/maps/world-godscar-atlas.json`) supporting:
   - **4 Vertical Realms (`>= 44px` primary pill switcher):** `Surface (L0)` | `Sky (S1–S3)` | `Underground (U1–U3)` | `Abyssal (A1–A3)`.
   - **Multi-Floor Sub-Layer Switcher (`Floor 1 | Floor 2 | Floor 3`):** Each vertical realm supports discrete altitude/depth floors (`S1–S3`, `U1–U3`, `A1–A3`) plus clickable floor-transition portals so no realm is crammed onto one sheet.
   - **MMORPG Gameplay Overlay Markers:** Clean painted base plates (`<= 600 KB` WebP, zero painted text/pins) overlaid with data-driven minimalist translucent SVG pins for **Continents**, **Small Save Camps (`save_camp` — bind/respawn, restock, party rally on every floor)**, **Open & Elite Hunter Zones**, **Field / Regional MVPs**, **Raid Boss Lairs**, and **Physical Open-World Floor Passages (`floor_passage` — stairs, ramps, bridges; NO teleport warps)** (with filter toggles matching Hearthbloom's uniform translucent pin grammar).
2. Clicking any continent on `Surface` navigates directly into `?r=continent:<id>`, and clicking vertical portals switches cleanly between `Surface <-> Floor 1 <-> Floor 2 <-> Floor 3`.
3. Wire **Hero Landmark Portraits** (`<= 250 KB` WebP) onto 3 iconic Hearthbloom landmarks (`Maro Bell`, `Ondo Kiln`, `Linde Glaze`) inside the record view so focal spots showcase dramatic key art alongside the navigable map.

## Acceptance criteria
- [ ] `content/studio/maps/world-godscar-atlas.json` defines `Surface` (`L0` with Hearthbloom Basin, Clockwork Steppe, Kettle-Whistle Viaduct, vertical entry portals to `S1`/`U1`/`A1`, cloud expansion margins) plus multi-floor definitions for `Sky (S1–S3)`, `Underground (U1–U3)`, and `Abyssal (A1–A3)` with typed `hunter_zone`, `mvp`, `raid_boss`, `outpost`, and `floor_portal` markers.
- [ ] `?r=world:world-history-cradle-of-embers` renders the interactive World Atlas with `>= 44px` Realm switcher (`Surface / Sky / Underground / Abyssal`), secondary Floor switcher (`Floor 1 / 2 / 3`), Hunter/MVP/Raid Boss overlay toggle, continent drill-down links, and `0px` overlap with `#zoneBgmDock` on desktop (`1280×800`) & phone (`390×844`).
- [ ] `Maro Bell`, `Ondo Kiln`, and `Linde Glaze` display lazy-loaded Hero Landmark Portraits (`<= 250 KB` WebP) in their record view without bloating initial map load.
- [ ] All unit & browser probes (`atlas-web-record-map.test.mjs`, `atlas_records_probe.mjs`, `validate_studio_hierarchy.py --check`) pass and `ATLAS_MAX_WORKERS=1 psrw ship --no-deploy` passes Gate 1 (`RESULT: GATE 1 PASS`).
