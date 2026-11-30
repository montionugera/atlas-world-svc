# Step 5 Final Detailed Map Specification — Hearthbloom Basin & Tiers 0–3 Cartographic Standard

> **Date:** 2026-11-22  
> **Feature / Idea:** `F-249` / `I-333` (`release/1.35`, grounded at commit `95962b7e7` post-`F-245`, `F-246`, `F-247`)  
> **Primary Scope:** `continent-01-hearthbloom-basin` (**Hearthbloom Basin**, 11 Districts, 43 Nodes, Tiers 0–3)  
> **Supersedes:** Pre-Steps-1–4 assumptions in `docs/superpowers/specs/2026-10-25-lineage2-grade-multiscale-map-and-biome-pipeline-design.md`  
> **Reconciles:** `docs/superpowers/specs/2026-10-20-semantic-zoom-world-atlas-design.md`, `docs/superpowers/specs/2026-11-09-atlas-roadmap-and-maro-bell-10m-poc.md`, `docs/superpowers/specs/2026-11-16-i310-maro-bell-m1-circular-3tier-master-plan.md`, and `docs/unit-contract.md`

---

## 0. Document Header & Supersession Scope

This specification governs **Step 5** of the top-down world-building pipeline (*lore/history -> natural geography -> civilization -> gameplay needs -> final detailed maps*). Every coordinate, node count, level band, portal link, art budget, and UI layout invariant below is anchored to live `release/1.35` studio data following `F-231` through `F-247`.

### 0.1 Delta vs. Superseded Pre-Step-4 Specs (`2026-10-25` & `2026-10-20`)

| Dimension | Kept / Reused | Replaced / Superseded for Step 5 (`release/1.35`) |
|---|---|---|
| **Cartographic Hierarchy** | 4-tier semantic zoom (`Tier 0` Overland -> `Tier 1` District Tactical -> `Tier 2` Town/Field -> `Tier 3` Multi-Floor Dungeon/Boss Arena) | Bound directly to `content/studio/{continents,districts,nodes,maps,canon}/` and `scripts/atlas_world_web/{records.py,record_map.py}`, replacing `t_shaped_world_atlas.json` and the `scripts/catalog_explorer_web.py` monolith as the primary map axis |
| **Canonical Names & IDs** | 6 racial starter hubs + 1 neutral central convergence hub (`Kilnwatch Bastion`) | Canonical `F-245` display names (`Maro Bell`, `Ondo Kiln`, `Linde Glaze`, `Daro Post`, `Tava Fair`, `Silme Echo`) everywhere in prose/UI/DB, keeping stable `town-*` node IDs and `map_id`s intact |
| **Continent Overland Base** | Zero baked text, zero baked pins, painterly Lineage II structural clarity with Genshin Impact lighting/detail | Locked 1:1 to owner-approved Draft 5 `base.webp` (`1672x941`, `443,700` bytes) and `content/studio/maps/hearthbloom-basin-painted.json` (**35** markers) instead of `3920x2320` PIL procedural relief |
| **Pin & Overlay System** | Screen-space crisp pins, semantic filtering, `>=44x44px` coarse-pointer hit targets | **7** uniform `36x36px` vector SVG icons (`<= 1 KB` each, `0.78` opacity / `1.0` hover), translucent pill labels, `.rm-hunting-toggle`, `>= 0.05 * width` pairwise spacing, plus toggleable `district_links` (`18`) and `transport_links` (`3`) |
| **Continent Bands** | South-to-North / West-to-East elevation & difficulty gradient | `continent-01-hearthbloom-basin` Lv `1–32` (Ch 0–II; Lv `1–15` Ch 0 first slice), `continent-02-clockwork-steppe`, `continent-03-shattered-halo` (replacing earlier draft labels/bands) |
| **Tier 2 Town Scale (`Maro Bell`)** | 7 Town Service Marks, 6 NPC color roles, `metres-v1` (`1 unit = 1 metre`), walkable `>=12m` main roads | Reconciles `Maro Bell` M1–M6 (`168m` circular 3-tier town, `World Scale Prototype D` `1.30m` player scale, `54`-module M6 kit) vs `[0.90, 1.20]` `playerScaleBandM` clamps in `compile_world_maps.py` / `validate_studio_hierarchy.py` |
| **Web UI Shell** | Keyboard navigation, non-overlapping legend | Post-`F-247` `<footer id="zoneBgmDock" class="zone-bgm-dock">` outside `#scrollStage`, `.zone-bgm-container--docked`, `100dvh` canvas caps, and `atlas_records_probe.mjs` `0px` overlap checks |

### 0.2 Historical Supersession Mapping Table (`F-245` ID Preservation Contract)

Stable `node.id` and `map_id` strings are **never renamed** (ADR from `I-264` / `F-245`). Display `name` and prose/UI strings exclusively use the canonical `F-245` names:

| Stable `node.id` (Immutable) | Stable `map_id` (Immutable) | `F-245` Canonical Display Name | District (`parent_district_id`) | Role |
|---|---|---|---|---|
| `town-lantern-hollow` | `lantern-hollow` | **Maro Bell** | `district-teacup-meadows` | `Maro Folk` starter (`is_starter_town: true`) |
| `town-root-train-roundhouse` | `root-train-roundhouse` | **Ondo Kiln** | `district-amber-root-hollows` | `Ondo Forge` racial home |
| `town-porcelain-loom-sanctuary` | `porcelain-loom-sanctuary` | **Linde Glaze** | `district-porcelain-cradle` | `Linde Folk` racial home |
| `town-draft-kiln-post` | `draft-kiln-post` | **Daro Post** | `district-ash-bellows-trench` | `Daro Guard` racial home |
| `town-cinnamon-mill-haven` | `cinnamon-mill-haven` | **Tava Fair** | `district-cinnamon-bellows-bluff` | `Tava Kin` racial home |
| `town-carillon-hearth-belfry` | `carillon-hearth-belfry` | **Silme Echo** | `district-terracotta-wind-chimes` | `Silme Seers` racial home |
| `town-kilnwatch-bastion` | `kilnwatch-bastion` | **Kilnwatch Bastion** | `district-kilnfire-terraces` | Neutral convergence hub (`find_party`) |
| `town-ginger-bathhouse-haven` | `ginger-bathhouse-haven` | **Ginger-Bathhouse Haven** | `district-ginger-steam-terraces` | Neutral crossroads & recovery hub |
| `town-glaze-barge-quay` | `glaze-barge-quay` | **Glaze-Barge Quay** | `district-glaze-river-delta` | River trade port |
| `town-saffron-press-village` | `saffron-press-village` | **Saffron-Press Village** | `district-saffron-kiln-orchards` | Orchard & alchemy supply village |

---

## 1. Preconditions & Locked Baseline (`F-231`..`F-247`)

### 1.1 Live Counts on `release/1.35` (`95962b7e7`)

All Step 5 specifications lock against these exact verified counts:

- **Studio Hierarchy (`validate_studio_hierarchy.py --check`):** `1` World History and Concept root, `3` Continents, `34` Districts, `132` Nodes total across the world.
- **Continent 01 (`continent-01-hearthbloom-basin`):**
  - **11 Districts:** `10` `canon` + `1` `mystery` (`district-cardamom-kiln-caldera`, `0` nodes).
  - **43 Nodes:**
    - `10` `canon` Towns (`6` racial home towns + `Kilnwatch Bastion` + `3` supporting towns).
    - `21` Hunting Areas (`12` `canon` + `9` `mystery` `fog_of_lore` locked with `map_id: null`).
    - `9` `canon` Dungeons (`3` `story_dungeon` [Ch 0–II], `2` `optional_instance`, `4` `open_activity`).
    - `3` `mystery` Chapter Boss Sites (`dungeon-boss-great-bell`, `dungeon-boss-still-kiln`, `dungeon-boss-remembrance-kiln`; `map_id: null`, `portals: {}`).
  - **18 `district_links`:** `5` `built`, `6` `P0`, `4` `P1`, `3` `P2` (all 3 `P2` touch `district-cardamom-kiln-caldera`).
  - **3 `transport_links`:** `transport-ondo-linde` (`caravan`), `transport-silme-delta` (`caravan`), `transport-daro-kilnwatch` (`duct_route`).
  - **11 `legacy_portals`:** `6` marked `remove` (3 pairs), `4` marked `becomes_transport` (2 pairs), `1` marked `keep` (`hunting-area-cinder-apron -> town-pinion-terminus`, `C01 -> C02`).
- **Runtime Manifest (`content/maps/_manifest.runtime.json`):**
  - `schemaVersion: 1`, `unitContract: "metres-v1"`, `defaultStarterMapId: "lantern-hollow"`, **`98` `playableMaps`** (`31` in C01) and **`226` `portalRoutingTable`** entries (`mystery` nodes excluded).
- **Painted Map (`content/studio/maps/hearthbloom-basin-painted.json`):**
  - **`35` Pins Total** (`11` district `anchors` + `12` `dungeon_anchors` + `12` `hunting_anchors`). Note: `F-243` shipped `34` pins; `F-246` promoted `hunting-area-lotus-kiln-rim` from `mystery` to `canon` and added the 35th pin at `(48.0, 22.0)`.

### 1.2 Canonical 10-Town Baseline (`F-245`)

| # | `node.id` | `map_id` | Canonical Name | District | `level_range` | Race / Role | `is_starter_town` | Direct Portals (`open`) |
|---:|---|---|---|---|---|---|---|---|
| 1 | `town-lantern-hollow` | `lantern-hollow` | **Maro Bell** | Teacup Meadows | `[1, 5]` | `Maro Folk` starter | `true` | N `Celadon Causeway`, S `Clover South Gate`, E `Kiln East Orchard`, Dungeon `The Under-Hearth Kiln Cellar` *(W `Whispering Mire` mystery)* |
| 2 | `town-porcelain-loom-sanctuary` | `porcelain-loom-sanctuary` | **Linde Glaze** | Porcelain Cradle Sanctuary | `[1, 5]` | `Linde Folk` starter | `false` | N `Lotus Kiln Rim` (`F-246`), W `Celadon Causeway`, Dungeon `Medallion Heart Vault B1` |
| 3 | `town-draft-kiln-post` | `draft-kiln-post` | **Daro Post** | Ash-Bellows Trench | `[14, 17]` | `Daro Guard` starter | `false` | E `Resin-Arch Tunnel` (`F-246`), W `Firebrick Intake Duct`, Dungeon `Ember-Bellows Chamber` *(N `Glaze Flue Vent` mystery)* |
| 4 | `town-root-train-roundhouse` | `root-train-roundhouse` | **Ondo Kiln** | Amber-Root Hollows | `[15, 17]` | `Ondo Forge` starter | `false` | E `Cobalt Sandbar Ford`, W `Resin-Arch Tunnel`, Dungeon `Sap-Heart Cistern B1` *(N `Banyan Canopy Spur` mystery)* |
| 5 | `town-cinnamon-mill-haven` | `cinnamon-mill-haven` | **Tava Fair** | Cinnamon-Bellows Bluff | `[14, 15]` | `Tava Kin` starter | `false` | E `Ginger Aqueduct Bridge`, W `Cinnamon-Bark Viaduct`, Dungeon `Spice-Kiln Cellar` *(N `Star-Anise Promontory` mystery)* |
| 6 | `town-carillon-hearth-belfry` | `carillon-hearth-belfry` | **Silme Echo** | Terracotta Wind-Chime Ridge | `[19, 20]` | `Silme Seers` starter | `false` | E `Apricot Aqueduct Terrace`, W `Chime-Pipe Colonnade`, Dungeon `Ceramic Resonator Crypt` *(N `Flute-Crest Promontory` mystery)* |
| 7 | `town-kilnwatch-bastion` | `kilnwatch-bastion` | **Kilnwatch Bastion** | Kilnfire Terraces | `[10, 15]` | Convergence hub (`find_party`) | `false` | S `Firebrick Intake Duct`, E `Cinder Apron Terraces`, W `Kiln East Orchard` |
| 8 | `town-ginger-bathhouse-haven` | `ginger-bathhouse-haven` | **Ginger-Bathhouse Haven** | Ginger-Steam Terraces | `[14, 15]` | Crossroads (`crossroads`) | `false` | W `Ginger Aqueduct Bridge`, Dungeon `Teapot Steam Cistern` *(N `Cardamom-Cloud Overlook` mystery)* |
| 9 | `town-glaze-barge-quay` | `glaze-barge-quay` | **Glaze-Barge Quay** | Glaze-River Delta | `[19, 20]` | River port | `false` | E `Chime-Pipe Colonnade`, W `Cobalt Sandbar Ford`, Dungeon `Sunken Potter Hold B1` *(N `Kiln-Lighthouse Spit` mystery)* |
| 10 | `town-saffron-press-village` | `saffron-press-village` | **Saffron-Press Village** | Saffron Kiln Orchards | `[19, 20]` | Orchard supply village | `false` | E `Cinnamon-Bark Viaduct`, W `Apricot Aqueduct Terrace`, Dungeon `Nectar-Glaze Vat` *(N `Honeycomb-Kiln Ridge` mystery)* |

*(Note: `is_starter_town: true` remains exclusively on `town-lantern-hollow` for `INV-04` BFS anchoring and `defaultStarterMapId`; all 6 racial starter towns are bound in `world_history_and_concept.json` under `race_taxonomy.playable_and_mob_races` and `starter_town_bindings`.)*

### 1.3 Post-`F-246` Topology Lock & `stage_a_spokes_1_to_10`

`F-246` resolved the open geographic blockers around the northern Porcelain Cradle corridor:
- **Linde Glaze ↔ Kilnwatch Bastion Main Route (`built`):** `town-porcelain-loom-sanctuary` (`North`) <-> (`South`) `hunting-area-lotus-kiln-rim` (`canon`, `map_id: "lotus-kiln-rim"`, `[10, 15]`) <-> (`South`/`North`) `hunting-area-cinder-apron` (`[12, 20]`) <-> (`East`/`West`) `town-kilnwatch-bastion`. `link-porcelain-cradle--kilnfire-terraces` (`Lotus Rim Stairs`, `14m`) is promoted to `priority: "built"`.
- **Two Closed Legacy Linde-Area Gates:** `town-draft-kiln-post <-> hunting-area-celadon-causeway` and `town-porcelain-loom-sanctuary <-> hunting-area-resin-arch-tunnel` are `null` in node portal slots and completely removed from `legacy_portals`.
- **Component B Reachability Bridge (`Daro Post <-> Resin-Arch Tunnel`):** `town-draft-kiln-post` (`East`) <-> (`West`) `hunting-area-resin-arch-tunnel` (`open`, symmetric), preserving 100% C01 graph connectivity (`INV-04`, `GOV-07`, `GOV-09`).
- **Verified `stage_a_spokes_1_to_10` Converging on `Kilnwatch Bastion`:**
  1. `spoke-01-human-teacup` (`Maro Bell`): `Maro Bell -> Kiln East Orchard -> Kilnwatch Bastion`
  2. `spoke-02-ogre-ash-bellows` (`Daro Post`): `Daro Post -> Firebrick Intake Duct -> Kilnwatch Bastion`
  3. `spoke-03-lunar-porcelain` (`Linde Glaze`): `Linde Glaze -> Lotus Kiln Rim -> Cinder Apron Terraces -> Kilnwatch Bastion`
  4. `spoke-04-dwarf-amber-root` (`Ondo Kiln`): `Ondo Kiln -> Resin-Arch Tunnel -> Daro Post -> Firebrick Intake Duct -> Kilnwatch Bastion`
  5. `spoke-05-dark-lunar-chimes` (`Silme Echo`): `Silme Echo -> Chime-Pipe Colonnade -> Glaze-Barge Quay -> Cobalt Sandbar Ford -> Ondo Kiln -> Resin-Arch Tunnel -> Daro Post -> Firebrick Intake Duct -> Kilnwatch Bastion`
  6. `spoke-06-furral-cinnamon` (`Tava Fair`): `Tava Fair -> Cinnamon-Bark Viaduct -> Saffron-Press Village -> Apricot Aqueduct Terrace -> Silme Echo -> ... -> Kilnwatch Bastion` *(plus guided Lv 10 caravan shortcut)*

### 1.4 Locked `canon/decisions.json` & Living World Frames

Every Step 5 map asset and gameplay overlay MUST respect these locked decisions in `content/studio/canon/decisions.json` and the world structure core note:
- **`kilnwatch-first-trip-caravan` (`decided`):** After each race's Lv 1–10 prologue, the first trip to `Kilnwatch Bastion` uses a one-way guided caravan; overland walking remains possible.
- **`danger-fixed-monster-levels` (`decided`):** Fixed monster levels and genuine territorial danger; zero global world-wide level scaling.
- **`first-content-target-lv1-15` (`decided`):** First playable vertical slice targets Lv 1–15, Chapter 0 (`Maro Bell` + `Kilnwatch Bastion`), then expands across Ch I–II.
- **Living World & Horizontal-First Rules:** No linear "Lv X–Y disposable corridor" zones; regions retain veteran return loops (materials, recipes, exploration, regional events). Optional content rewards titles, cosmetics, and crafting recipes—never mandatory combat power.
- **Physics & Unit Contract (`physics-2-5d`, `slope-limit-35`, `metres-v1`):** `1` game unit = `1` metre (`coord_scale = 1.0`), 2.5D rapier2d physics (no height-dependent combat), max walkable terrain slope `35°`, player Lv 1 run speed `3.03 m/s`, AOI `60/64 m`.

### 1.5 Explicit 35-Pin Owner Sign-Off Table (`hearthbloom-basin-painted.json`)

Every pin in `hearthbloom-basin-painted.json` (`1672x941` Draft 5 `base.webp`) is tabulated below. Step 5 final art painting MUST NOT shift these landmarks until the **High-Priority Eye-Check** items receive explicit owner visual approval on the live map (`:8788`):

| # | Group | Symbol | ID | Display Label (`record_map.py`) | Status | `(x, y)` % | District | Owner Sign-Off Status |
|---:|---|---|---|---|---|---:|---|---|
| 1 | `anchors` | `town` | `district-cardamom-kiln-caldera` | Cardamom-Kiln Caldera | `mystery` | `(41.5, 10.5)` | `district-cardamom-kiln-caldera` | **High-priority eye-check** (caldera rim vs pool placement) |
| 2 | `anchors` | `town` | `district-terracotta-wind-chimes` | Terracotta Wind-Chime Ridge · Silme Echo | `canon` | `(17.3, 16.8)` | `district-terracotta-wind-chimes` | **High-priority eye-check** (estimated NW ridge anchor) |
| 3 | `anchors` | `hub` | `district-kilnfire-terraces` | Kilnfire Terraces · Kilnwatch Bastion | `canon` | `(59.5, 22.8)` | `district-kilnfire-terraces` | Pending visual confirmation (Draft 5 fortress) |
| 4 | `anchors` | `town` | `district-porcelain-cradle` | Porcelain Cradle Sanctuary · Linde Glaze | `canon` | `(33.0, 29.0)` | `district-porcelain-cradle` | Pending visual confirmation |
| 5 | `anchors` | `town` | `district-amber-root-hollows` | Amber-Root Hollows · Ondo Kiln | `canon` | `(85.0, 34.0)` | `district-amber-root-hollows` | Pending visual confirmation |
| 6 | `anchors` | `town` | `district-cinnamon-bellows-bluff` | Cinnamon-Bellows Bluff · Tava Fair | `canon` | `(17.0, 41.0)` | `district-cinnamon-bellows-bluff` | Pending visual confirmation |
| 7 | `anchors` | `town` | `district-teacup-meadows` | Teacup Meadows · Maro Bell | `canon` | `(49.5, 48.0)` | `district-teacup-meadows` | Pending visual confirmation (central bell valley) |
| 8 | `anchors` | `town` | `district-ash-bellows-trench` | Ash-Bellows Trench · Daro Post | `canon` | `(76.0, 52.5)` | `district-ash-bellows-trench` | Pending visual confirmation |
| 9 | `anchors` | `town` | `district-ginger-steam-terraces` | Ginger-Steam Terraces · Ginger-Bathhouse Haven | `canon` | `(27.0, 56.5)` | `district-ginger-steam-terraces` | Pending visual confirmation |
| 10 | `anchors` | `town` | `district-saffron-kiln-orchards` | Saffron Kiln Orchards · Saffron-Press Village | `canon` | `(73.2, 68.5)` | `district-saffron-kiln-orchards` | **High-priority eye-check** (estimated SE orchard anchor) |
| 11 | `anchors` | `town` | `district-glaze-river-delta` | Glaze-River Delta · Glaze-Barge Quay | `canon` | `(39.5, 81.5)` | `district-glaze-river-delta` | Pending visual confirmation |
| 12 | `dungeon` | `open_activity` | `dungeon-ceramic-resonator-crypt` | Ceramic Resonator Crypt | `canon` | `(10.0, 14.0)` | `district-terracotta-wind-chimes` | Pending visual confirmation (`F-242` terrain bearing) |
| 13 | `dungeon` | `optional_instance` | `dungeon-medallion-heart-vault` | Medallion Heart Vault B1 | `canon` | `(41.5, 27.5)` | `district-porcelain-cradle` | Pending visual confirmation (`F-242` terrain bearing) |
| 14 | `dungeon` | `story_dungeon` | `dungeon-spice-kiln-cellar` | Spice-Kiln Cellar | `canon` | `(8.5, 36.5)` | `district-cinnamon-bellows-bluff` | Pending visual confirmation (`F-242` terrain bearing) |
| 15 | `dungeon` | `open_activity` | `dungeon-teapot-steam-cistern` | Teapot Steam Cistern | `canon` | `(17.5, 55.5)` | `district-ginger-steam-terraces` | Pending visual confirmation (`F-242` terrain bearing) |
| 16 | `dungeon` | `story_dungeon` | `dungeon-kiln-cellar` | The Under-Hearth Kiln Cellar | `canon` | `(58.5, 44.5)` | `district-teacup-meadows` | Pending visual confirmation (`F-242` terrain bearing) |
| 17 | `dungeon` | `story_dungeon` | `dungeon-sap-heart-cistern` | Sap-Heart Cistern B1 | `canon` | `(92.0, 26.0)` | `district-amber-root-hollows` | Pending visual confirmation (`F-242` terrain bearing) |
| 18 | `dungeon` | `optional_instance` | `dungeon-ember-bellows-chamber` | Ember-Bellows Chamber | `canon` | `(86.5, 55.5)` | `district-ash-bellows-trench` | Pending visual confirmation (`F-242` terrain bearing) |
| 19 | `dungeon` | `open_activity` | `dungeon-nectar-glaze-vat` | Nectar-Glaze Vat | `canon` | `(85.5, 68.5)` | `district-saffron-kiln-orchards` | Pending visual confirmation (`F-242` terrain bearing) |
| 20 | `dungeon` | `open_activity` | `dungeon-sunken-potter-hold` | Sunken Potter Hold B1 | `canon` | `(30.5, 82.5)` | `district-glaze-river-delta` | Pending visual confirmation (`F-242` terrain bearing) |
| 21 | `dungeon` | `boss_site` | `dungeon-boss-great-bell` | The Great Bell Spire | `mystery` | `(54.0, 37.5)` | `district-teacup-meadows` | **High-priority eye-check** (Ch 0 climax cliff landmark) |
| 22 | `dungeon` | `boss_site` | `dungeon-boss-still-kiln` | The Still Kiln Sanctuary | `mystery` | `(91.5, 46.5)` | `district-amber-root-hollows` | **High-priority eye-check** (Ch I climax mountain kiln) |
| 23 | `dungeon` | `boss_site` | `dungeon-boss-remembrance-kiln` | The Remembrance Kiln | `mystery` | `(14.0, 29.5)` | `district-cinnamon-bellows-bluff` | **High-priority eye-check** (Ch II climax festival rim) |
| 24 | `hunting` | `hunting_area` | `hunting-area-chime-pipe-colonnade` | Chime-Pipe Colonnade | `canon` | `(24.5, 11.5)` | `district-terracotta-wind-chimes` | Pending visual confirmation |
| 25 | `hunting` | `hunting_area` | `hunting-area-celadon-causeway` | Celadon Causeway | `canon` | `(36.5, 45.5)` | `district-porcelain-cradle` | Pending visual confirmation |
| 26 | `hunting` | `hunting_area` | `hunting-area-cinder-apron` | Cinder Apron Terraces | `canon` | `(69.0, 16.5)` | `district-kilnfire-terraces` | Pending visual confirmation |
| 27 | `hunting` | `hunting_area` | `hunting-area-resin-arch-tunnel` | Resin-Arch Tunnel | `canon` | `(74.5, 32.0)` | `district-amber-root-hollows` | Pending visual confirmation |
| 28 | `hunting` | `hunting_area` | `hunting-area-cinnamon-bark-viaduct` | Cinnamon-Bark Viaduct | `canon` | `(27.5, 41.0)` | `district-cinnamon-bellows-bluff` | Pending visual confirmation |
| 29 | `hunting` | `hunting_area` | `hunting-area-clover-south-gate` | Clover South Gate | `canon` | `(49.5, 63.5)` | `district-teacup-meadows` | Pending visual confirmation |
| 30 | `hunting` | `hunting_area` | `hunting-area-kiln-east-orchard` | Kiln East Orchard | `canon` | `(63.5, 54.5)` | `district-teacup-meadows` | Pending visual confirmation |
| 31 | `hunting` | `hunting_area` | `hunting-area-firebrick-duct` | Firebrick Intake Duct | `canon` | `(70.0, 43.5)` | `district-ash-bellows-trench` | Pending visual confirmation |
| 32 | `hunting` | `hunting_area` | `hunting-area-ginger-aqueduct-bridge` | Ginger Aqueduct Bridge | `canon` | `(38.0, 64.5)` | `district-ginger-steam-terraces` | Pending visual confirmation |
| 33 | `hunting` | `hunting_area` | `hunting-area-apricot-aqueduct-terrace` | Apricot Aqueduct Terrace | `canon` | `(62.0, 73.0)` | `district-saffron-kiln-orchards` | Pending visual confirmation |
| 34 | `hunting` | `hunting_area` | `hunting-area-cobalt-sandbar-ford` | Cobalt Sandbar Ford | `canon` | `(51.0, 82.0)` | `district-glaze-river-delta` | Pending visual confirmation |
| 35 | `hunting` | `hunting_area` | `hunting-area-lotus-kiln-rim` | Lotus Kiln Rim | `canon` | `(48.0, 22.0)` | `district-porcelain-cradle` | **High-priority eye-check** (new 35th pin added in `F-246` on Linde->Kilnwatch rim) |

### 1.6 GPT Balance Gap Resolution Plan & Level-Band Sync Contract

Step 4 (`step4-dungeon-balance-reply.md` & `step4-gameplay-reply.md`) identified three structural balance gaps plus a live data discrepancy across non-story dungeons. Step 5 resolves them without inventing unnecessary dungeon clones:

1. **`Lv 15–20` Single Optional Instance (`dungeon-ember-bellows-chamber` at `Daro Post`):**
   - *Risk:* `Ember-Bellows Chamber` (`[16, 20]`, 2–5 players) is the sole optional instance in this band and could become the default XP farm.
   - *Resolution:* Do **not** build a second Lv 15–20 dungeon immediately. Activate repeatable 2–4 player outdoor shared elites & short timed objectives in **`Ginger-Steam Terraces`** (`Teapot Steam Cistern` `[14, 18]` `open_activity` + `Ginger Aqueduct Bridge` `[14, 15]`) and **`Kilnfire Terraces`** (`Cinder Apron Terraces` `[12, 20]`), yielding complementary horizontal rewards (bathhouse herbs/cosmetics vs defensive/kiln recipes) tuned so best repeatable XP/hr variance remains **`<= 15%`** across outdoor and instanced options.
2. **`Lv 25–35` Single Story Dungeon (`dungeon-spice-kiln-cellar` at `Tava Fair`):**
   - *Risk:* `Spice-Kiln Cellar` (`[28, 32]`, Ch II story dungeon) is the only instance in the `[25, 35]` band, with no optional party dungeon.
   - *Resolution:* Reserve a future optional `Lv 25–35` expedition slot inside **`district-cardamom-kiln-caldera`** (`Cardamom-Kiln Caldera`, currently `status: "mystery"`, `0` nodes, connected via 3 `P2` links: `Star-Anise Trail`, `Resonator Tunnel`, `Cardamom Rim Bridge`). Promotion from `mystery` to `canon` is gated behind future Chapter II story/geography sign-off and **does not block** the Lv 1–15 Chapter 0 vertical slice.
3. **`Silme Echo` (`district-terracotta-wind-chimes`) Nearby Party Parity:**
   - *Risk:* `Terracotta Wind-Chime Ridge` (`[19, 20]`) has `party_hub_role: null` and `Ceramic Resonator Crypt` is an `open_activity`, leaving `Silme Seers` without a local early instance.
   - *Resolution:* Keep `Ceramic Resonator Crypt` (`[19, 25]`) as a high-value `open_activity` (exploration titles, lore collectibles, resonator shards), reserve **`Silme Deep's Glass Kiln`** for its dedicated later chapter, and guarantee `< 5 min` median party formation and travel-to-activity via `transport-silme-delta` (`district-terracotta-wind-chimes` <-> `district-glaze-river-delta` caravan) + the `Kilnwatch Bastion` party finder interface.
4. **Follow-up Node `level_range` vs. `gameplay_role.proposed_level_band` Sync:**
   - `F-243` aligned `level_range` on the 3 story dungeons and `dungeon-ember-bellows-chamber`, leaving 5 non-story nodes with legacy `level_range` values beside their updated `gameplay_role.proposed_level_band`:
     - `dungeon-medallion-heart-vault`: `level_range [13, 15]` vs `proposed_level_band [12, 15]`
     - `dungeon-teapot-steam-cistern`: `level_range [14, 15]` vs `proposed_level_band [14, 18]`
     - `dungeon-sunken-potter-hold`: `level_range [19, 20]` vs `proposed_level_band [19, 23]`
     - `dungeon-nectar-glaze-vat`: `level_range [19, 20]` vs `proposed_level_band [20, 25]`
     - `dungeon-ceramic-resonator-crypt`: `level_range [19, 20]` vs `proposed_level_band [19, 25]`
   - *Step 5 Data Contract:* When these 5 nodes move from Step 4 tuning into Tier 3 map implementation, a dedicated data-sync feature MUST align `level_range` and `resident_spawns[].level` to `proposed_level_band` while preserving `INV-05` (`<= 15` midpoint delta across open cardinal portals).

---

## 2. Tier 0 — Hearthbloom Basin Final Painted Map (`continent-01-hearthbloom-basin`)

### 2.1 Painting & Production Master Contract

- **Baseline Anchor:** Draft 5 (`content/studio/maps/painted/hearthbloom-basin/base.webp`, `1672x941` px, `443,700` bytes, `16:9`) is the owner-approved composition baseline (`"1. Pass"`, 2026-11-20).
- **L2-Grade Painterly Upgrade Path:**
  - **Production Master:** `3840x2160` (`16:9` exact aspect ratio `1.7778`) layered master kept out of git (`~/.local/state/atlas-lane/maps/` or asset archive), derived strictly from the Draft 5 landmark silhouettes so **all 35 coordinate anchors in `hearthbloom-basin-painted.json` remain pixel-aligned within `<= 0.5%`**.
  - **Committed Runtime Asset (`base.webp`):** Exported via `scripts/make_hearthbloom_painted_art.py` at WebP quality `80–85` (`method=6`): `1672x941` (`<= 600 KB`) for fast web initial load or `2560x1440` (`<= 1.1 MB`) only if sharpness audit requires 1.5x retina detail.
  - **Tiny-Object Vastness Law (Owner 2026-11-20):** Trees, mountains, and town roofs stay ~1/3 scale so forest reads as fine canopy texture and the `~20 km` basin reads as vast between `2–4 km` neighbor settlements.
- **Strict Negative Constraints on Raster Texture:**
  - **Zero baked text or labels** (no district banners, no callout numbers, no compass typography baked into pixels).
  - **Zero baked pin icons or UI chrome** (no circles, shields, diamonds, or dotted road legends painted over settlements).
  - **Zero perpetual-spring violations (`GEO-08`):** No snow peaks, frozen lakes, icicles, or frost biomes anywhere in Hearthbloom Basin.

### 2.2 Sightline & `far_landmark` Fidelity Across All 11 Districts

The Tier 0 painting MUST visually express every `geography.far_landmark` silhouette so overland navigation matches district data:
1. **Teacup Meadows:** Great Bell suspended between twin steep meadow cliffs with warm lantern chains and giant porcelain ribs in valley walls.
2. **Kilnfire Terraces:** Stepped terracotta kiln terraces with an elevated amber/orange glow on the north-north-east rim (`Kilnwatch Bastion`).
3. **Ash-Bellows Trench:** Deep industrial stone trench with three rising grey vapour plumes at `Glaze Flue Vent`.
4. **Porcelain Cradle Sanctuary:** Sunken celadon amphitheater rimmed by pale terraced `Lotus Kiln Rim` with a thin vapour plume behind it.
5. **Amber-Root Hollows:** Eastern ridge crowned by golden banyan canopies (`Banyan Canopy Spur`).
6. **Glaze-River Delta:** Braided southern delta with low cobalt-blue beacon glow at `Kiln-Lighthouse Spit`.
7. **Terracotta Wind-Chime Ridge:** North-west rust-terracotta ridge skyline topped by glazed pipe arches (`Flute-Crest Promontory`).
8. **Saffron Kiln Orchards:** South-east terraced orchards beneath warm gold kiln chimneys (`Honeycomb-Kiln Ridge`).
9. **Cinnamon-Bellows Bluff:** Western bluff with slender bark-louvered spice towers (`Star-Anise Promontory`).
10. **Ginger-Steam Terraces:** Western terraced pools beneath pale steam columns (`Cardamom-Cloud Overlook`).
11. **Cardamom-Kiln Caldera:** North volcanic-spring crater pool with an amber rim glow and low drying domes visible behind the ridge.

### 2.3 Web Overlay, Pin Geometry & Route Layer Contract (`record_map.py` + `02c_records_search.js`)

| Layer / Rule | Contract | Source of Truth |
|---|---|---|
| **Pin Symbols (`7` SVGs)** | `town.svg` (`519 B`), `hub.svg` (`253 B`), `story_dungeon.svg` (`342 B`), `optional_instance.svg` (`428 B`), `open_activity.svg` (`348 B`), `boss_site.svg` (`488 B`), `hunting_area.svg` (`353 B`). All `viewBox="0 0 128 128"`, `<= 1 KB` each. | `content/studio/maps/hearthbloom-basin-painted.json:52-60` |
| **Uniform Pin Sizing & Opacity (`F-244`)** | Every `.rm-pin__icon` renders at **`36x36px`** (`opacity: 0.78` rest; `opacity: 1.0; transform: scale(1.12)` on `:hover` / `:focus-visible`). Every `.rm-pin` hit target is **`>= 44x44px`** (`transform: translate(-50%, -50%)`). | `01_shell_and_styles.html:406-449` |
| **Pill Labels & Filtering** | `.rm-pin__name` translucent pill (`82%` surface mix, `border-radius: 999px`); hidden on `.rm-pin--dungeon` at rest and revealed on hover/focus. `.rm-hunting-toggle` (`min-height: 44px`) toggles `.rm-painted--hide-hunting`. | `02c_records_search.js:151-265` |
| **Collision & Spacing Law** | Pairwise Euclidean distance between any two active markers in pixel space **`>= 0.05 * width`** (`>= 83.6 px` at `1672x941`), enforced in `atlas-web-record-map.test.mjs:201-212`. | `scripts/tests/atlas-web-record-map.test.mjs` |
| **Step 5 Toggleable Route Overlay** | Add an optional toggleable SVG overlay (`Routes: Off / Built+P0 / All + Transport`) rendering the **`18` `district_links`** styled by priority (`5` `built` solid gold/warm stone, `6` `P0` dashed amber, `4` `P1` dotted sage, `3` `P2` faint slate) and **`3` `transport_links`** (`transport-ondo-linde`, `transport-silme-delta` caravan arcs; `transport-daro-kilnwatch` pneumatic duct curve), clearly visually distinct from adjacent road edges (`GEO-09`). | `continent-01-hearthbloom-basin.json`, `record_map.continent_map()` |

---

## 3. Tier 1 — All 11 District Tactical Maps

Currently, `record_map.district_map()` places district nodes on integer `(x, y)` grid cells (`STEP = North/South/East/West`, diagonal `Dungeon`/`Exit`) and computes `danger: true` when an open cross-district portal has `abs(la[0] - lb[0]) >= 8` (`DANGER_GAP = 8`). In Step 5, each of the **11** Hearthbloom districts upgrades from an abstract grid box diagram to a **coordinate-locked Regional Tactical Map** (`2.2x–4.2x` semantic zoom or dedicated district canvas) preserving the `record_map.py` graph invariants while adding terrain contours, hunting territory polygons, `far_landmark` sightline arrows, and gateway priority markers.

### 3.1 Master Specification Matrix — All 11 Hearthbloom Districts

| # | District ID & Name | Status | `terrain_group` (`elev` / `temp`) | `level_range` / `encounter_bands` | `party_hub_role` | Canon Hunting Areas (`12`) | Mystery Hunting Areas (`9`, `fog_of_lore`) | Dungeons / Boss Sites (`12`) | Inter-District Gateways (`district_links`) |
|---:|---|---|---|---|---|---|---|---|---|
| 1 | `district-teacup-meadows` (**Teacup Meadows**) | `canon` | `Green Lowlands` (`1` / `mild`) | `[1,15]` (`starter [1,10]`, `main [10,15]`) | `learn_party` | `Clover South Gate` `[1,10]`, `Kiln East Orchard` `[10,15]` | `The Whispering Teapot Mire` `[10,15]` | `The Under-Hearth Kiln Cellar` (`story_dungeon` Ch 0), `The Great Bell Spire` (`boss_site` Ch 0, `mystery`) | Built: Porcelain, Kilnfire; P0: Ginger, Ash; P1: Amber |
| 2 | `district-kilnfire-terraces` (**Kilnfire Terraces**) | `canon` | `Stone Highlands` (`3` / `cool`) | `[10,20]` (`starter safe`, `main [10,20]`) | `find_party` | `Cinder Apron Terraces` `[12,20]` | `The Vitrified Slag Chasm` `[16,20]` | *(0 — neutral guild/party staging hub)* | Built: Teacup, Porcelain; P0: Amber; P2: Caldera; `C01->C02` Pinion Terminus |
| 3 | `district-porcelain-cradle` (**Porcelain Cradle Sanctuary**) | `canon` | `Green Lowlands` (`1` / `mild`) | `[1,15]` (`starter [1,10]`, `main [10,15]`) | `null` | `Celadon Causeway` `[1,10]`, `Lotus Kiln Rim` `[10,15]` (`F-246`) | *(0 — rim landmark visible from basin)* | `Medallion Heart Vault B1` (`optional_instance` `[12,15]`) | Built: Teacup, Kilnfire (`F-246`); P1: Ginger, Cinnamon |
| 4 | `district-ash-bellows-trench` (**Ash-Bellows Trench**) | `canon` | `Stone Highlands` (`2` / `warm`) | `[12,18]` (`starter [1,10]`, `main [15,25]`) | `coordinated_combat` | `Firebrick Intake Duct` `[12,15]` | `Glaze Flue Vent` `[16,18]` | `Ember-Bellows Chamber` (`optional_instance` `[16,20]`) | Built: Amber (`F-246`); P0: Teacup, Saffron |
| 5 | `district-amber-root-hollows` (**Amber-Root Hollows**) | `canon` | `Stone Highlands` (`2` / `mild`) | `[14,25]` (`starter [1,10]`, `main [15,25]`) | `coordinated_combat` | `Resin-Arch Tunnel` `[14,16]` | `Banyan Canopy Spur` `[17,18]` | `Sap-Heart Cistern B1` (`story_dungeon` Ch I), `The Still Kiln Sanctuary` (`boss_site` Ch I, `mystery`) | Built: Ash; P0: Kilnfire; P1: Teacup |
| 6 | `district-ginger-steam-terraces` (**Ginger-Steam Terraces**) | `canon` | `Old Wilds` (`2` / `mild`) | `[14,15]` (`starter safe`, `main [12,20]`) | `crossroads` | `Ginger Aqueduct Bridge` `[14,15]` | `Cardamom-Cloud Overlook` `[15,15]` | `Teapot Steam Cistern` (`open_activity` `[14,18]`) | Built: Cinnamon; P0: Teacup; P1: Porcelain, Delta |
| 7 | `district-cinnamon-bellows-bluff` (**Cinnamon-Bellows Bluff**) | `canon` | `Old Wilds` (`2` / `mild`) | `[14,32]` (`starter [1,10]`, `main [25,35]`) | `null` | `Cinnamon-Bark Viaduct` `[14,15]` | `Star-Anise Promontory` `[15,15]` | `Spice-Kiln Cellar` (`story_dungeon` Ch II), `The Remembrance Kiln` (`boss_site` Ch II, `mystery`) | Built: Ginger; P0: Terracotta; P1: Porcelain; P2: Caldera |
| 8 | `district-saffron-kiln-orchards` (**Saffron Kiln Orchards**) | `canon` | `Green Lowlands` (`1` / `warm`) | `[19,20]` (`starter safe`, `main [22,30]`) | `null` | `Apricot Aqueduct Terrace` `[19,20]` | `Honeycomb-Kiln Ridge` `[20,20]` | `Nectar-Glaze Vat` (`open_activity` `[20,25]`) | P0: Delta, Ash |
| 9 | `district-glaze-river-delta` (**Glaze-River Delta**) | `canon` | `Green Lowlands` (`0` / `warm`) | `[18,20]` (`starter safe`, `main [18,25]`) | `null` | `Cobalt Sandbar Ford` `[18,19]` | `Kiln-Lighthouse Spit` `[20,20]` | `Sunken Potter Hold B1` (`open_activity` `[19,23]`) | P0: Saffron; P1: Ginger |
| 10 | `district-terracotta-wind-chimes` (**Terracotta Wind-Chime Ridge**) | `canon` | `Old Wilds` (`4` / `cool`) | `[19,20]` (`starter [1,10]`, `main [25,35]`) | `null` | `Chime-Pipe Colonnade` `[19,20]` | `Flute-Crest Promontory` `[20,20]` | `Ceramic Resonator Crypt` (`open_activity` `[19,25]`) | P0: Cinnamon; P2: Caldera |
| 11 | `district-cardamom-kiln-caldera` (**Cardamom-Kiln Caldera**) | `mystery` | `Old Wilds` (`3` / `cool`) | `[14,15]` (`starter null`, `main [30,35]`) | `null` | *(0 — reserved Lv 25–35 expedition)* | *(0)* | *(Future optional Lv 25–35 expedition slot)* | P2: Cinnamon, Terracotta, Kilnfire |

### 3.2 Tier 1 Tactical Map Layer Requirements

1. **Elevation & Gateway Rules (`GEO-04`, `GEO-05`, `GEO-07`):** Any transition where `abs(elevation_band_a - elevation_band_b) >= 2` (e.g., `Kilnfire Terraces [3]` <-> `Teacup Meadows [1]` via `Cinder Apron Steps`, or `Porcelain Cradle [1]` <-> `Kilnfire Terraces [3]` via `Lotus Rim Stairs`) MUST render explicit `"pass"`, `"tunnel"`, or `"stairs"` gateway iconography. Adjacent districts always show their distinct `weather` icons (`GEO-07`).
2. **Danger-Gap Border Alerts (`DANGER_GAP >= 8`):** Open cross-district portals where `abs(level_a[0] - level_b[0]) >= 8` render a crimson warning chevron (`danger: true` from `record_map.district_map()`) so low-level explorers cannot stumble across high-tier zones unwarned.
3. **Mystery Shroud (`INV-07`):** All 9 `mystery` hunting areas and `district-cardamom-kiln-caldera` render as misted `fog_of_lore` silhouettes displaying `mystery_hook.in_world_rumor` and `visual_silhouette` without fake level-geometry or invented portals.
4. **Tactical Territory Polygons:** Canon hunting areas render monster family patrol rings, `encounter_bands` badges, and `transport_links` embarkation docks (`caravan` / `duct_route` icons at district towns/edges).

---

## 4. Tier 2 — Town & Hub Blueprints

Every Tier 2 Town Blueprint adheres to `metres-v1` (`1` unit = `1` metre, `slope-limit-35`, walkable `main_road_width_meters >= 12.0`, `footpath_width_meters >= 4.0`) and implements the **`7` Town Service Marks** (`equip_shop`, `consumable_shop`, `blacksmith`, `temple`, `warehouse`, `guild`, `gatekeeper`) plus the **`6` NPC Color Roles** (`trainer` Red, `merchant` Yellow, `warehouse` Green, `guard` Blue, `gatekeeper` Purple, `priest` Cyan).

### 4.1 `Maro Bell` (`town-lantern-hollow`) — M1–M6 Master Plan & Scale Reconciliation

- **Canonical Role:** `Maro Folk` starter town (`is_starter_town: true`, Lv `[1, 5]`, `E-011` First 10 Minutes POC & `q-maro-01..08` vertical slice).
- **Grounded Spatial Blueprint (`maro_bell_m1_masterplan.glb` + `m6-kit/`):**
  - **Envelope:** `168.0 m` inner diameter (`R = 84.0 m`) circular fortified town seated inside a `520.0 m x 520.0 m` mountain bowl (peaks `Y = +75..+115 m`, NW/E wooded limestone cliffs `Y = +26..+44 m`, recessed curved river channel `bed Y = -4.8 m`, `water Y = -2.2 m`).
  - **Three Elevation Tiers & Nine Zones:**
    - **Tier 1 (`Y = +1.5..+3.2 m`):** Zone 9 South Gate & 3-Arch Stone Bridge (`(0, +2.0, +76)`, river crossing `Z = +76..+98`), Zone 2 Lower Market Boulevard (`(0, +3.0, +46)`, `14.0 m` wide ascending street).
    - **Tier 2 (`Y = +6.5..+9.0 m`):** Zone 1 Central Circular `Great Bell Plaza` (`56.0 m` diameter at `(0, +6.5, -2)` with golden Astrolabe Fountain), Zone 3 Crafting Quarter (`(-46, +6.2, +16)`), Zone 4 Residential Area (`(-44, +8.5, -22)`, `7.0 m` radial streets), Zone 5 Adventurer's Guild (`(+46, +6.8, +12)`, `24.0 m` Civic Hall), Zone 6 Inn & Tavern (`(+44, +8.5, -22)`), Zone 7 Shrine & Records (`(+74, +7.5, +4)`).
    - **Tier 3 (`Y = +15.0..+16.5 m`):** Great Bell Sanctuary Acropolis (`42.0 m` tall, peak `Y = +57.0 m` at `(0, +15.0, -52)` reached by a flared `H = 8.5 m` grand staircase) + Zone 8 North Gate (`(0, +15.5, -82)`).
  - **Modular Architecture (`m6-kit/`):** `54` modular pieces (`46` shared + `8` market), `7` house designs (`D1–D7`), `35` variations (`D1-v1` hero house + `D2–D7` x5), placed on a **`2.5 m` horizontal grid** (`kit_scale = 0.7`) across `10` boulevard plots (`W1–W5`, `E1–E5`).
  - **Locked `E-011` NPCs (`6`):** **Pip** (Spark/traveller, `19`), **Amber** (lantern-oil merchant, `34`), **Bram** (lantern keeper, `60`), **Edda** (bell schedule keeper, `46`), **Reed** (gatekeeper, `38`), **Tovin** (shrine/kiln-record keeper, `65`). *(Note: `town-lantern-hollow.json` currently has `resident_npcs: []` and MUST be populated with these 6 locked NPCs + 7 Service Marks during Tier 2 data wiring.)*
- **Mandatory Scale-Law Reconciliation ADR (`Prototype D 1.30m` vs. `[0.90, 1.20]` Clamps):**
  - *Observed Conflict:* `compile_world_maps.py:54` and `validate_studio_hierarchy.py:593` currently enforce `player_scale_band_meters == [0.90, 1.20]` (`1.05 m` reference height, `2.0x1.5 m` min doors, `0.15 m` max stair riser), whereas `Maro Bell` M1–M6 (`gpt-m1-m7-engineering-standard-2026-11-16.md`) builds to `World Scale Prototype D` (`1.30 m` player height, `3.2 m` doors, `6.0 m` 1-story, `12.0 m` 2-story, `24.0 m` civic hall). Meanwhile, `content/maps/maro-bell.json` is still the legacy `80x160 m` `F-183` flat grey box (`terrainAmplitude: 0`, `road-main` `4 m` wide).
  - *Resolution Contract:* Before `content/maps/maro-bell.json` is replaced by M7 assembly data, an explicit Scale-Law ADR MUST ratify `Prototype D` (`[1.05, 1.35]` or `1.30 m` hero architectural clearance: `>= 3.0 m` civic doors, `14.0 m` main roads, `7.0 m` radial streets, `<= 0.16 m` stair risers, `<= 0.35 m` turf grass) so both `compile_world_maps.py` and `MaroBellVerify` share one non-contradictory scale table.

### 4.2 `Kilnwatch Bastion` (`town-kilnwatch-bastion`) — Central Convergence Hub

- **Canonical Role:** Neutral all-race Level `10–20` convergence hub (`party_hub_role: "find_party"` — the **only** `find_party` district in C01 per `GEO-12`). Not a royal capital; a fortified terracotta potter-garrison and guild crossroads.
- **Blueprint & Service Zones (`400x400 m` tile, `hearthbloom_kilnwatch_terracotta`, `max_terrace_step_meters: 0.16`):**
  - **Central Convergence Plaza:** Steaming glaze-cooling cisterns flanking the central kiln plaza (`find_party` party-board obelisk, shared **Gatekeeper** & **Warehouse** pavilion).
  - **Neutral Faction Compounds (`GOV-04`):** `faction-adventure-guild` Hall (party recruitment, cross-race contracts) and `faction-blacksmith-clan` Open Anvils & Tempering Forge (repair, horizontal-first gear recipes).
  - **Guided Caravan Arrival Dock:** Dedicated disembarkation apron receiving the Lv 10 one-way guided caravans (`decisions.json: kilnwatch-first-trip-caravan`) from all 6 racial starter towns.
  - **Three Cardinal Exits (Verified):** **West** (`Kiln East Orchard` -> `Maro Bell`), **South** (`Firebrick Intake Duct` -> `Daro Post`), **East** (`Cinder Apron Terraces` -> `Lotus Kiln Rim` / `Linde Glaze` & `C01 -> C02` `Pinion Terminus`). *(Must populate `resident_npcs` for the 7 Service Marks before playable slice completion.)*

### 4.3 Remaining 5 Race Starter Towns & 3 Supporting Towns

All 8 remaining C01 towns currently hold `2` `resident_npcs` each in studio JSON; Step 5 Tier 2 blueprints expand each to full `400x400 m` walkable architectural layouts with **all 7 Service Marks**, **6 NPC color roles**, and signature racial silhouette matched to `~/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/` (`03–11`):

| Town (`node.id`) | Architectural Archetype & Art-Ref Anchor | Key Spatial Features & Exits |
|---|---|---|
| **Ondo Kiln** (`town-root-train-roundhouse`) | Forge mountain roundhouse carved into cliffside (`03`, `07`), `Amber-Root Hollows` | Concentric cliff-face forge terraces, rail turntable plaza, amber-sap conduit channels; NPCs `Stationmaster Bramble`, `Boiler-Tinker Pip` + 5 missing Service Mark roles; Exits E `Cobalt Sandbar Ford`, W `Resin-Arch Tunnel`, Dungeon `Sap-Heart Cistern B1` |
| **Linde Glaze** (`town-porcelain-loom-sanctuary`) | Radial porcelain water-garden sanctuary (`04`, `06`), `Porcelain Cradle` | Pale celadon canals, arched porcelain bridges, lotus-basin plaza, radial conservatory rings; NPCs `Loom-Mother Cera`, `Chime-Warden Orin` + 5 roles; Exits **N `Lotus Kiln Rim` (`F-246`)**, W `Celadon Causeway`, Dungeon `Medallion Heart Vault B1` |
| **Daro Post** (`town-draft-kiln-post`) | Basalt & firebrick canyon garrison fortress (`08`, `09`), `Ash-Bellows Trench` | Stepped bastion ramparts, brazier-lit parade yard, heat-duct intake gatehouse; NPCs `Draft-Mason Toma`, `Glaze-Tuner Pell` + 5 roles; Exits E `Resin-Arch Tunnel` (`F-246`), W `Firebrick Intake Duct`, Dungeon `Ember-Bellows Chamber` |
| **Tava Fair** (`town-cinnamon-mill-haven`) | Cliffside wind-mill market & spice terraces (`08`, `09`), `Cinnamon-Bellows Bluff` | Bark-louvered drying towers, stepped festival market, elevated viaduct gate; NPCs `Mill-Steward Clove`, `Grinder-Apprentice Nutmeg` + 5 roles; Exits E `Ginger Aqueduct Bridge`, W `Cinnamon-Bark Viaduct`, Dungeon `Spice-Kiln Cellar` |
| **Silme Echo** (`town-carillon-hearth-belfry`) | Terracotta wind-chime cliff sanctuary (`08`, `09`), `Terracotta Wind-Chime Ridge` | Suspended bronze carillon arches, acoustic amphitheater plaza, misted cliff promenade; NPCs `Carillon-Master Elian`, `Bell-Caster Sana` + 5 roles; Exits E `Apricot Aqueduct Terrace`, W `Chime-Pipe Colonnade`, Dungeon `Ceramic Resonator Crypt` |
| **Ginger-Bathhouse Haven** (`town-ginger-bathhouse-haven`) | Steaming travertine bathhouse crossroads, `Ginger-Steam Terraces` | Open-air herbal steam pools, aqueduct walkway, neutral recovery inns; NPCs `Bathhouse-Matron Yuzu`, `Kettle-Plumber Kabocha`; Exit W `Ginger Aqueduct Bridge`, Activity `Teapot Steam Cistern` |
| **Glaze-Barge Quay** (`town-glaze-barge-quay`) | Braided delta river port & ceramic shipyard, `Glaze-River Delta` | Timber-and-glaze pier quays, crane warehouses, cobalt lighthouse sightline; NPCs `Barge-Master Cobalt`, `Hull-Glazer Miri`; Exits E `Chime-Pipe Colonnade`, W `Cobalt Sandbar Ford`, Activity `Sunken Potter Hold B1` |
| **Saffron-Press Village** (`town-saffron-press-village`) | Terraced orchard & amphora-press hamlet, `Saffron Kiln Orchards` | Stone press courtyards, nectar-glaze vats, stepped orchard lanes; NPCs `Orchard-Steward Marigold`, `Amphora-Cooper Pip`; Exits E `Cinnamon-Bark Viaduct`, W `Apricot Aqueduct Terrace`, Activity `Nectar-Glaze Vat` |

---

## 5. Tier 3 — Dungeons (`9`) & Chapter Boss Sites (`3`)

Step 4 (`F-243`) separated **approach dungeons** from **chapter boss climax arenas** so major chapter endings never occur inside generic town basements. Tier 3 upgrades current `floor_index: -1` single-tile nodes (`200x200 m` for `dungeon-kiln-cellar`, `400x400 m` for the other 8 canon dungeons) into **multi-floor L2J stone-slate architectural blueprints** (`floors[]`, orthogonal chambers, `+` cruciform structural pillars, `>= 6m` wide corridors, `>= 4.5m` ceiling clearance for camera parity, and recessed hazard moats).

### 5.1 Complete 12-Site Tier 3 Specification Table

| Category | Node ID & Display Name | Status / `map_id` | Band (`Lv` / `Proposed`) | Party / Mins | Footprint & `biome_palette` | Tier 3 Blueprint & `GOV-06` Spawn Hierarchy |
|---|---|---|---|---|---|---|
| **Story Approach (Ch 0)** | `dungeon-kiln-cellar` (**The Under-Hearth Kiln Cellar**) | `canon` / `kiln-cellar-b1` | `[13, 15]` / `[13, 15]` | `1–4` / `15–20m` | `200x200 m` (`hearthbloom_kiln_undervault`) | Multi-chamber brick flue labyrinth (`B1` Entry Flues -> `B2` Draft Valve Core); spawns `Kiln Cinder-Beetle` (`13`), `Flue-Valve Brass Sentinel` (`15`, `MINI_BOSS`); unlocks narrative hook to Great Bell |
| **Boss Climax (Ch 0)** | `dungeon-boss-great-bell` (**The Great Bell Spire**) | **`mystery`** / `null` | `[13, 15]` / `[13, 15]` | `1–4` / `15–20m` | Elevated twin-cliff belfry (`floor_index: -2`) | `INV-07` locked until Ch 0 climax; suspended bridge & circular acoustic stone ring; **Bellkeeper** (`RAID_BOSS` / `Ch 0 Climax`), time-echo resonance mechanics |
| **Story Approach (Ch I)** | `dungeon-sap-heart-cistern` (**Sap-Heart Cistern B1**) | `canon` / `sap-heart-cistern-b1` | `[20, 25]` / `[20, 25]` | `1–5` / `20–30m` | `400x400 m` (`hearthbloom_sap_cistern_dungeon`) | Subterranean amber-resin aqueducts & cistern vaults (`B1–B2`); spawns `Ember-Taproot Mole` (`21`), `Cistern Resin-Warden` (`24`, `MINI_BOSS`) |
| **Boss Climax (Ch I)** | `dungeon-boss-still-kiln` (**The Still Kiln Sanctuary**) | **`mystery`** / `null` | `[20, 25]` / `[20, 25]` | `1–5` / `20–30m` | Cliffside monumental kiln (`floor_index: -2`) | `INV-07` locked until Ch I climax; concentric hearth galleries in Ondo Heights; **Brass Castellan** (`RAID_BOSS` / `Ch I Climax`) |
| **Story Approach (Ch II)** | `dungeon-spice-kiln-cellar` (**Spice-Kiln Cellar**) | `canon` / `spice-kiln-cellar-b1` | `[28, 32]` / `[28, 32]` | `1–5` / `20–30m` | `400x400 m` (`hearthbloom_spice_kiln_cellar`) | Stacked spice-vault masonry (`B1–B2`); spawns `Anise-Spore Puff` (`29`), `Cinnamon-Kiln Stag Beetle` (`31`, `MINI_BOSS`) |
| **Boss Climax (Ch II)** | `dungeon-boss-remembrance-kiln` (**The Remembrance Kiln**) | **`mystery`** / `null` | `[28, 32]` / `[28, 32]` | `1–5` / `20–30m` | Stepped festival plateau (`floor_index: -2`) | `INV-07` locked until Ch II climax; festival kiln amphitheater in Tava Grove; **Jubilant Collector** (`RAID_BOSS` / `Ch II Climax`) |
| **Optional Instance** | `dungeon-medallion-heart-vault` (**Medallion Heart Vault B1**) | `canon` / `medallion-heart-vault-b1` | `[13, 15]` / `[12, 15]`* | `2–4` / `12–18m` | `400x400 m` (`hearthbloom_medallion_vault_dungeon`) | Symmetrical porcelain puzzle-lock chambers (`B1`); spawns `Hearth-Loom Wisp` (`13`), `Porcelain Medallion-Sentinel` (`15`, `MINI_BOSS`); horizontal Spellglaze recipe & decor rewards |
| **Optional Instance** | `dungeon-ember-bellows-chamber` (**Ember-Bellows Chamber**) | `canon` / `ember-bellows-chamber-b1` | `[16, 20]` / `[16, 20]` | `2–5` / `15–22m` | `400x400 m` (`hearthbloom_ember_bellows_vault`) | Crucible bellows hall with basalt walkway ribs (`B1`); spawns `Celadon Ember-Wisp` (`17`), `Bellows-Warden Kilnstone` (`20`, `MINI_BOSS`); defensive recipes & cosmetic |
| **Open Activity** | `dungeon-teapot-steam-cistern` (**Teapot Steam Cistern**) | `canon` / `teapot-steam-cistern-b1` | `[14, 15]` / `[14, 18]`* | `1–3` / `8–12m` | `400x400 m` (`hearthbloom_teapot_steam_cistern`) | Public grotto with non-instanced steam-valve events; spawns `Simmering Ginger-Bloom` (`14`), `Porcelain Boiler Golem` (`15`); herbs & bathhouse cosmetics |
| **Open Activity** | `dungeon-sunken-potter-hold` (**Sunken Potter Hold B1**) | `canon` / `sunken-potter-hold-b1` | `[19, 20]` / `[19, 23]`* | `1–4` / `10–15m` | `400x400 m` (`hearthbloom_sunken_potter_hold`) | Flooded limestone hull vaults & stone jetties; spawns `Cobalt Amphora-Golem` (`19`), `Kiln-Barge Lantern-Eel` (`20`); river trade materials |
| **Open Activity** | `dungeon-nectar-glaze-vat` (**Nectar-Glaze Vat**) | `canon` / `nectar-glaze-vat-b1` | `[19, 20]` / `[20, 25]`* | `1–3` / `8–12m` | `400x400 m` (`hearthbloom_nectar_glaze_vat`) | Stepped terraced glaze basins; spawns `Nectar-Glaze Slime` (`19`), `Amber Amphora Beetle` (`20`); food & consumable recipes |
| **Open Activity** | `dungeon-ceramic-resonator-crypt` (**Ceramic Resonator Crypt**) | `canon` / `ceramic-resonator-crypt-b1` | `[19, 20]` / `[19, 25]`* | `1–4` / `10–15m` | `400x400 m` (`hearthbloom_ceramic_resonator_crypt`) | Acoustic colonnade crypt with pipe organs; spawns `Echo-Pipe Swift` (`19`), `Carillon Resonator Colossus` (`20`); exploration title & lore collectibles |

*\*Denotes the 5 non-story nodes scheduled for `level_range` / `resident_spawns[].level` synchronization with `proposed_level_band` (Section 1.6 item 4).*

### 5.2 Tier 3 Floor Schema & `GOV-06` Enforcement

- **Multi-Floor `floors[]` Extension:** Each Tier 3 blueprint specifies `floor_id` (`B1`, `B2`, or `Arena`), `dimensions_meters`, `chambers[]` (orthogonal polygons >= `18x18 m` with `+` pillar grids), `corridors[]` (`width >= 6.0 m`, `ceiling >= 4.5 m`), `hazard_moats[]` (condensation/steam/glaze channels with `0.6 m` stone curbs), `spawn_tiers[]`, and bidirectional `warp_portals[]` (`Exit` back to parent town or climb to boss site).
- **`GOV-06` Boss Hierarchy & `7.0x` Boss Scale Law (`character_scale_law`):** All `resident_spawns` MUST declare explicit `boss_tier` strictly ordered `GOD_SEALED > MVP_GOD_SUBORDINATE > RAID_BOSS > MINI_BOSS > NORMAL_MOB`. Chapter Bosses (`RAID_BOSS` / `MVP_GOD_SUBORDINATE`) enforce `min_multiple_of_reference_height >= 7.0` (`>= 7.35 m` at `1.05 m` reference) so climax silhouettes tower unmistakably inside their arenas.
- **`INV-07` Mystery Guardrail:** The 3 Chapter Boss Sites MUST remain `status: "mystery"`, `map_id: null`, `portals: {}` until their respective Chapter 0–II implementation features promote them to `canon`.

---

## 6. Art Direction, Budgets, Technical Contracts, UI Dock (`F-247`) & Verification Gates

### 6.1 Art Direction & Approved Visual Corpus

- **Style Law:** **"Ragnarok Online (RO) characters, Lineage II (L2) structure, Genshin Impact tone and detail."**
  - *L2 Structure:* Clear architectural massing, legible road hierarchies, terraced elevation silhouettes, catacomb slate discipline.
  - *Genshin Impact Tone & Detail:* Luminous perpetual-spring warmth, hand-painted celadon/terracotta/amber colour harmony, crisp readable materials without muddy dark noise.
  - *RO Character Proportions:* Expressive chibi adventurers (`0.90–1.20 m` / `Prototype D 1.30 m`) contrasting against monumental landscapes (*Tiny Human, Massive World*).
- **Approved Reference Plates (`~/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/`):**
  - Towns (`03–11`): `03-ondo-kiln-forge-city-in-the-cliffs.png`, `04-linde-glaze-porcelain-garden-city.png`, `05-maro-bell-riverside-market.png`, `06-linde-glaze-the-glazed-garden-town.png`, `07-ondo-kiln-forge-mountain-town.png`, `08-atlas-starter-towns-concept-board.png`, `09-atlas-six-race-starter-towns.png`, `10-maro-bell-town-concept-showcase.png`, `11-atlas-cala-knight-town-design-board.png`.
  - Zones (`12–14`): `12-autumn-gateway-to-the-crystal-citadel.png`, `13-golden-tava-grove-luminous-valley-forest.png`, `14-enchanted-valley-of-lanterns.png`.
  - Overland Atlas (`15`): `15-the-cala-knight-nine-chapter-atlas.png`.
- **Banned Reference:** The rejected ChatGPT "atmosphere" image of the basin (*"มันไม่ใช่เลย น่าจะมั่ว"*, 2026-11-19) is permanently banned from all moodboards, prompts, and visual QA comparisons.

### 6.2 Asset & Payload Budgets

| Asset Class | Format & Resolution | Byte / Performance Budget | Validation Owner |
|---|---|---|---|
| Tier 0 Production Master | Layered PNG/PSD `3840x2160` (`16:9`) | Stored outside git (`~/.local/state/atlas-lane/maps/`) | Manual art archive |
| Tier 0 Runtime Map (`base.webp`) | WebP (`quality 80–85`, `method=6`), `1672x941` (or `2560x1440` max) | `<= 600 KB` at `1672x941` (`<= 1.1 MB` at `2560x1440`) | `GEO-14` (proposed) |
| Tier 0 Overlay Pins (`7` icons) | Vector SVG (`viewBox="0 0 128 128"`) | `<= 1,024 B` per SVG; rendered uniform `36x36px` (`44x44px` hit) | `GEO-13` / CSS contract |
| Tier 1–3 Web Map Payloads | JSON + dynamic SVG (`record_map.py`) | Zero full-map DOM rebuilds (`< 16 ms` filter/toggle update) | `atlas_records_probe.mjs` |

### 6.3 Technical, Governance & UI Dock (`F-247`) Contracts

1. **Active Automated Gates (`release/1.35`):**
   - `scripts/validate_studio_hierarchy.py`: `INV-01..07` + `GEO-01..13` (hierarchy, grid uniqueness, portal symmetry, BFS starter reachability, level containment, ecology/loot, `mystery` lock, geography/climate/perpetual-spring/gameplay/painted-map existence).
   - `scripts/compile_world_maps.py --check`: Compiles L1–L3 spine (`98` `playableMaps`, `226` `portalRoutingTable`, `100%` zone/continent/story/bestiary binding).
   - `scripts/studio_world_governance.py --check`: `GOV-01..10` (6 races, 6 monster ecologies, 4 history chapters, neutral Guild/Blacksmith, 3 quest tracks, boss hierarchy, Kilnwatch hub reachability, Stage A–L growth path, `stage_a_spokes_1_to_10`, `t_shaped_world_atlas.json`).
   - `scripts/check_canon_names.mjs`: Enforces zero retired strings across `content/`, `docs/worldbuilding/`, `atelier/art-forge/briefs/`.
2. **Proposed Step 5 Hardening Rules (`GEO-14..17`):**
   - **`GEO-14` (Painted Map Budget & Coordinate Lock):** Enforce `base.webp` `16:9` aspect ratio (`abs(w/h - 16/9) <= 0.01`), byte budget, `<= 1 KB` SVG pin size, and `>= 0.05 * width` pairwise pin spacing directly inside Python governance (mirroring `atlas-web-record-map.test.mjs`).
   - **`GEO-15` (Zero Baked Text/Pins Audit):** Every painted base texture replacement requires a vision/human audit confirming zero baked labels/icons before merge.
   - **`GEO-16` (Town Service & NPC Completeness):** Any `canon` town promoted to playable vertical slice MUST define all 7 Service Marks and `>= 6` role-tagged `resident_npcs`.
   - **`GEO-17` (Tier 3 Multi-Floor & Scale Lock):** Any Tier 3 dungeon blueprint MUST pass `floors[]` corridor clearance (`>= 6.0 m`), `GOV-06` `boss_tier`, and scale-law parity (`INV-05`).
3. **Post-`F-247` UI Overlay & `#zoneBgmDock` Compatibility:**
   - DOM structure (`01_shell_and_styles.html:3173-3179`): `.main` flex-column contains `.topbar` -> `.scroll-stage` (`flex: 1; min-height: 0; overflow-y: auto`) -> `<footer id="zoneBgmDock" class="zone-bgm-dock"></footer>` (`flex-shrink: 0`).
   - `zone-bgm.mjs:448-455` mounts `#zoneBgmContainer` inside `#zoneBgmDock` with `.zone-bgm-container--docked` (`position: static`), collapsing via `.zone-bgm-dock:empty { display: none; }`.
   - Viewport caps (`01_shell_and_styles.html:2439-2496`, `2330-2394`) preserve `100dvh` framing so `.record-map__legend`, `.rm-hunting-toggle`, `.record-map__hint`, and `?tab=studio` `.atlas-map-legend` never collide with `#zoneBgmContainer`.
   - **`atlas_records_probe.mjs` Invariant:** Any future Tier 0–3 map UI change MUST pass with `0px` overlap (`sr.bottom <= zr.top + 0.5`, `lgHit === false`, `tailHit === false`, `overflowX === false`) across desktop (`1280x800`), phone portrait (`390x844`), and short landscape phone (`812x375`).

### 6.4 Step 5 Verification & Production Gates

Every Step 5 implementation wave (Tier 0 4K upgrade, Tier 1 tactical canvases, Tier 2 town blueprints, Tier 3 dungeon floorplans) passes these ordered gates before shipping:

1. **Owner Pre-Gate:** Explicit sign-off on the **5 high-priority eye-check pins** (`Cardamom-Kiln Caldera`, `Terracotta Wind-Chime Ridge`, `Saffron Kiln Orchards`, `Lotus Kiln Rim`, and the `3` Chapter Boss Sites) + confirmation of the `Lv 15–20` / `Lv 25–35` / `Silme Echo` balance gap plan + Scale-Law ADR (`Prototype D 1.30m`).
2. **Schema & Data Gate:** `node scripts/check_canon_names.mjs`, `python3 scripts/validate_studio_hierarchy.py --check`, `python3 scripts/compile_world_maps.py --check`, `python3 scripts/studio_world_governance.py --check` all exit `0`.
3. **Web & Layout Gate:** `node --test --test-concurrency=1 scripts/tests/atlas-web-*.test.mjs scripts/tests/catalog-records.test.mjs`, `node --test atelier/atlas-world-panels/tests/*.test.mjs`, `python3 -m unittest tests.test_studio_web_perspectives`, and `node scripts/probes/atlas_records_probe.mjs` pass across `1280x800`, `390x844`, and `812x375`.
4. **Release Gate:** `ATLAS_MAX_WORKERS=1 ./scripts/precheck.sh --no-install` outputs `RESULT: GATE 1 PASS` on a clean git tree.
