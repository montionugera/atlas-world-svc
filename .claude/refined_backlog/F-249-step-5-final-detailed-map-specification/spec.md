---
title: "Step 5 final detailed map specification"
id: F-249
status: refined
from_idea: I-333
---

# Step 5 final detailed map specification

## Problem

The previous cartographic architecture specs (`docs/superpowers/specs/2026-10-25-lineage2-grade-multiscale-map-and-biome-pipeline-design.md` and `2026-10-20-semantic-zoom-world-atlas-design.md`) predate Steps 1–4 of the top-down world-building pipeline (`F-231` through `F-247`) and now conflict with live `release/1.35` data in several critical ways:
- They reference retired town names, monolithic `scripts/catalog_explorer_web.py` / `t_shaped_world_atlas.json` paths, `3920x2320` PIL parchment renders, and outdated `1.05m` `Maro Bell` scale assumptions (`Maro Bell` M1–M6 uses `World Scale Prototype D` `1.30m` player scale while `compile_world_maps.py` / `validate_studio_hierarchy.py` enforce `[0.90, 1.20]` node clamps).
- `content/studio/maps/hearthbloom-basin-painted.json` now holds `35` coordinate-locked markers (up from `34` after `F-246` added `hunting-area-lotus-kiln-rim`) over the approved Draft 5 `base.webp` (`1672x941`), but lacks a formal Tier 0–3 Step 5 specification locking the 35-pin owner sign-off table, the resolution plan for the GPT-flagged `Lv 15–20` / `Lv 25–35` / `Silme Echo` balance gaps, the Tier 1 tactical district upgrade, the Tier 2 town blueprint rules, and the Tier 3 dungeon/boss-site floorplan contracts.

## Why now

With `F-245` (canonical town display names), `F-246` (`Linde Glaze` <-> `Kilnwatch Bastion` route via `Lotus Kiln Rim` and closure of 2 legacy Linde-area gates), and `F-247` (`#zoneBgmDock` viewport/legend overlap fix) all shipped on `release/1.35` (`95962b7e7`), Steps 1–4 are now grounded in live verified data. Locking the Step 5 Final Detailed Map Specification now prevents art production, district tactical map upgrades, town assemblies (`Maro Bell` M7 / other starter towns), and dungeon floorplan authoring from drifting or re-introducing retired names, scale mismatches, or UI dock regressions.

## Goal

Deliver an authoritative, data-grounded Step 5 specification (`docs/superpowers/specs/2026-11-22-step5-final-detailed-map-spec.md`) that supersedes pre-Step-4 assumptions and defines exact Tier 0–3 cartographic, architectural, balance-gap, art-direction, web-contract, and verification-gate requirements for `Hearthbloom Basin` (`continent-01-hearthbloom-basin`) on `release/1.35`.

## Architecture

- **Authoritative Data Axis**: `content/studio/{continents,districts,nodes,maps,canon}/` compiled to `content/maps/_manifest.runtime.json` (`98` `playableMaps`, `226` `portalRoutingTable` entries) and served via `scripts/atlas_world_web/{records.py,record_map.py}` + `frontend/{01_shell_and_styles.html,02c_records_search.js}` + `#zoneBgmDock`.
- **4-Tier Map Hierarchy**:
  - **Tier 0 (Continent Painted Atlas)**: L2-grade painterly upgrade of Draft 5 `base.webp` (`1672x941` -> 4K master / optimized WebP) with zero baked text/pins/UI, coordinate-locked to `hearthbloom-basin-painted.json` (`35` markers, `7` uniform `36x36px` SVG icons at `0.78` opacity, `44x44px` hit targets), plus toggleable `18` `district_links` and `3` `transport_links`.
  - **Tier 1 (All 11 District Tactical Maps)**: Coordinate-locked regional tactical canvases replacing schematic integer grids, driven by `GEO-01..12`, `far_landmark` sightlines, `12` canon + `9` `fog_of_lore` hunting areas, and `DANGER_GAP >= 8` alerts.
  - **Tier 2 (Town & Hub Blueprints)**: `Maro Bell` M1–M6 (`168m` circular 3-tier town, `56m` plaza, `14m`/`7m` streets, `54`-module M6 kit, Prototype D `1.30m` reconciliation ADR), `Kilnwatch Bastion` central convergence hub, and the remaining 8 canonical towns enforcing 7 Service Marks, 6 NPC color roles, and `metres-v1`.
  - **Tier 3 (9 Dungeons & 3 Chapter Boss Sites)**: Floorplan & multi-floor `floors[]` separation between 3 story approach basements, 3 `mystery` Chapter Boss Climax Arenas (`GOV-06` tier law & `INV-07` lock), 2 optional instances, and 4 open activities, plus `level_range` vs `proposed_level_band` sync rules.

## Sketch

1. Author `docs/superpowers/specs/2026-11-22-step5-final-detailed-map-spec.md` with:
   - Header, supersession scope, and delta table vs `2026-10-25` & `2026-10-20` specs.
   - Section 1: Preconditions & Locked Baseline (`F-231`..`F-247`), canonical 10-town table, post-`F-246` topology lock, `decisions.json` & Living World frames, complete 35-pin Owner Sign-Off Table, and GPT Balance Gap Resolution Plan (`Lv 15–20`, `Lv 25–35`, `Silme Echo`).
   - Section 2: Tier 0 Hearthbloom Basin Final Painted Map & web overlay contract.
   - Section 3: Tier 1 All 11 District Tactical Maps specification.
   - Section 4: Tier 2 Town & Hub Blueprints (`Maro Bell`, `Kilnwatch Bastion`, 5 race towns, 3 supporting towns).
   - Section 5: Tier 3 Dungeons (`9`) & Chapter Boss Sites (`3`).
   - Section 6: Art Direction, Budgets, Technical Contracts, `#zoneBgmDock` (`F-247`) compatibility, and Verification Gates (`INV-01..07`, `GEO-01..13`, `GOV-01..10`, proposed `GEO-14+`, `precheck.sh`).
2. Author `.claude/refined_backlog/F-NNN-*/plan.md` with concrete verification steps.

## Out of scope

- Modifying studio JSONs, runtime maps, `build/catalog.sqlite`, web frontend code, or restarting `:8788` (handled in separate implementation/M5 features).
- Painting or generating final 4K Tier 0 raster artwork or new `.glb` town scenes in this spec feature.
- Promoting `release/1.35` or touching external WIP claims (`F-198`, `F-234`, `F-248`).

## Acceptance criteria

- [ ] `docs/superpowers/specs/2026-11-22-step5-final-detailed-map-spec.md` exists and explicitly documents supersession of `2026-10-25` and reconciliation with `2026-10-20`, using `F-245` canonical display names throughout and preserving stable `town-*` IDs/`map_id`s.
- [ ] Section 1 captures exact live `release/1.35` baseline counts (`11` districts, `43` C01 nodes, `18` `district_links`, `3` `transport_links`, `11` `legacy_portals`, `98` `playableMaps`, `226` `portalRoutingTable` entries, `35` painted pins), post-`F-246` topology, a complete 35-pin Owner Sign-Off Table, and the GPT Balance Gap Resolution Plan (`Lv 15–20`, `Lv 25–35`, `Silme Echo`, and 5 non-story `level_range` sync note).
- [ ] Sections 2–5 specify Tier 0 (`base.webp` -> 4K master / optimized WebP, zero baked pins/text, 7 `36x36px` SVG overlays, `district_links`/`transport_links`), Tier 1 (all 11 districts with `far_landmark` and `DANGER_GAP >= 8`), Tier 2 (`Maro Bell` M1–M6 + Prototype D reconciliation, `Kilnwatch Bastion`, 5 race towns, 3 supporting towns), and Tier 3 (`9` dungeons + `3` mystery chapter boss sites).
- [ ] Section 6 codifies art direction (`03-15` references, banning the rejected ChatGPT atmosphere image), asset budgets, `INV-01..07`/`GEO-01..13`/`GOV-01..10` + proposed `GEO-14+` contracts, `#zoneBgmDock` (`F-247`) non-overlap invariants across `1280x800`/`390x844`/`812x375`, and Step 5 verification gates.
- [ ] `node scripts/check_canon_names.mjs`, `python3 scripts/validate_studio_hierarchy.py --check`, `python3 scripts/compile_world_maps.py --check`, `python3 scripts/studio_world_governance.py --check`, and `ATLAS_MAX_WORKERS=1 ./scripts/precheck.sh --no-install` all pass (`RESULT: GATE 1 PASS`) on a clean git tree (zero stray `.html` files).
