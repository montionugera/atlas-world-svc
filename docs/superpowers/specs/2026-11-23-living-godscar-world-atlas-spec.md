# Living Godscar Atlas — Expandable 3-Continent World Map Architecture Spec

> **Date:** 2026-11-23  
> **Idea:** `I-352` (`release/1.35`, grounded post-`F-253`, `F-254`, `F-255`)  
> **Owner Decision:** Approved **Concept 1 — Living Godscar Atlas** (following Genshin Impact + Lineage II + Aion Deep Research & GPT architectural brainstorm)  
> **Supersedes:** Any single-frame 16:9 static poster attempt to squeeze all continents into one locked rectangle

---

## 1. Core Design Principle ("Why Not a Single 16:9 Poster?")

Our earlier single-frame 16:9 3-continent paintings failed for three structural reasons:
1. **Everything competed at equal scale** — squeezing 3 continents & 34 districts into one frame prevented iconic landmarks (`Great Bell`, `Kilnwatch Bastion`, `Titan Gears`, `Upward Waterfalls`) from feeling breathtaking.
2. **Vertical geography got flattened** — forcing `The Shattered Halo`'s floating sky-islands onto the same plane as ground terrain made them look like disconnected floating stage-select platforms.
3. **Fixed frame killed 10-year expansion** — hitting the 16:9 border forced repainting old continents whenever a new continent (Year 2–10) is added.

### Synthesized Formula (Genshin Impact + Lineage II + Aion)
- **Genshin Impact (Teyvat):** Patchwork expandable world canvas veiled by natural clouds/seas + multi-layer `Surface / Sky / Depths` UI + memorable arrival sequences (`Kettle-Whistle Viaduct` / `Root-Train`).
- **Lineage II (Aden / Elmore / Gracia):** Seamless continuous overland landmass for core continents (`Hearthbloom Basin` + `The Clockwork Steppe`) + overseas/sky expansion reached via iconic travel thresholds (`Airship` / `Dimensional Rift`) + unmistakable landmark silhouettes.
- **Aion (Atreia / Abyss / Balaurea):** Cosmology-driven geography where **divine scars shape the world** (Sola's ceramic shield, Krono's uncoiled mainspring, Vesper's inverted-gravity crater) and vertical layers (`Sky`, `Depths`) are first-class playable realms.

---

## 2. Four-Level Atlas Hierarchy

| Tier | View | Role | Asset / Data Source |
|---|---|---|---|
| **Tier 0 — World Canvas** | Expandable pan/zoom World Chart with **Layer Switcher** (`Surface` / `Sky` / `Depths`) | Shows continental continuity, inter-continent travel routes, and cloud-veiled expansion horizons. Never locked to a single planet-wide rectangle. | `content/studio/maps/world-godscar-atlas.json` + modular regional map plates positioned on an expandable world coordinate grid (`world_grid_spec`: `[16_10]..[26_25]`, expandable outward) |
| **Tier 1 — Continent Map** | Dedicated high-detail painted map per continent | Click any continent on Tier 0 to zoom straight into its regional map (e.g., `Hearthbloom Basin` Step 5 v3 `base.webp` + 35 pins + 18+3 toggleable routes). | `content/studio/maps/<continent-slug>-painted.json` + `base.webp` |
| **Tier 2 — District & Town** | District tactical map + Town blueprint | Nodes, portals, danger-gap warnings, 7 Service Marks. | Existing `record_map.district_map()` + Tier 2 blueprints |
| **Tier 3 — Hero Landmark Portrait** | Bespoke scenic **Key Art Portrait** attached to major pins | Solves *"want specific spots to look truly gorgeous"* — clicking `Great Bell Spire`, `Kilnwatch Bastion`, `Kettle-Whistle Viaduct`, `Mainspring Caldera`, or `Starfall Anchorage` reveals a dramatic perspective illustration alongside lore, level band, and travel links. | `hero_portrait` field on landmark/node records + curated GPT/artist plates under `content/studio/maps/portraits/` |

---

## 3. Full World Architecture: 7 Surface Continents + 4 Vertical Multi-Floor Realms (`Underwater` / `Under-Earth` / `Sky Tower` / `Death Realm`) + Continuous Zoom Open Map

> **Owner Master Scope (2026-11-24):**
> 1. **7 Surface Continents** (`Godscar`, `Verdant`, `Frostbound`, `Cindervast`, `Stormtide`, `Umbral`, `Astral`) + **4 Vertical Multi-Floor Realms** (`Underwater A1–A3`, `Under-Earth U1–U3`, `Sky Tower S1–S3`, `Death Realm D1–D3`), all authored at the approved `A1–A3 v3` gameplay detail level (Small Save Camp + Open/Elite Hunter Zones + Field/Regional MVP + Raid Boss Lair).
> 2. **Seamless Open World (NO Warps):** Every floor and continent transition is a physical walkable/climbable passage (`floor_passage`: stairs, ramps, bridges, airship piers — zero teleport warps).
> 3. **Continuous Pan & Smooth Zoom In/Out Open Map:** Players explore the supercontinent seamlessly by panning and zooming in/out — zooming into a continent smoothly cross-fades from the World Overview plate into that continent's high-detail painted plate and gameplay pins (Semantic LOD), while clicking any physical vertical passage (or using the Realm/Floor switcher) transitions into `A1–A3`, `U1–U3`, `S1–S3`, or `D1–D3`.

```mermaid
flowchart TB
  S3["Sky Tower S3: Zenith Crown Apex (Raid Boss)"]
  S2["Sky Tower S2: Cascade Spire & Starlight Bridges (Elite + MVP)"]
  S1["Sky Tower S1: Starfall Base & Wind-Lifts (Save Camp + Hunt + MVP)"]

  SURF["Surface Overworld — 7 Seamless Continents (Continuous Pan & Zoom)<br/>1. Godscar (Hearthbloom+Clockwork) · 2. Verdant · 3. Frostbound · 4. Cindervast · 5. Stormtide · 6. Umbral · 7. Astral"]

  U1["Under-Earth U1: Buried Maw & Underroot (Save Camp + Hunt + MVP)"]
  U2["Under-Earth U2: Molten Seam & Sunken Clockwork (Elite + MVP)"]
  U3["Under-Earth U3: Living-Mountain Earth-Wyrm Lair (Raid Boss)"]

  A1["Underwater A1: Sunlit Reef-Shelf (Save Camp + Hunt + MVP) [APPROVED]"]
  A2["Underwater A2: Glazed Dome Quarter (Elite + MVP) [APPROVED]"]
  A3["Underwater A3: Cracked Porcelain Dome & Thalassor (Raid Boss) [APPROVED]"]

  D1["Death Realm D1: Ashen Shore & Bell-Ferry Crossing (Save Camp + Hunt + MVP)"]
  D2["Death Realm D2: Sunken Ossuary & Pale Lanterns (Elite + MVP)"]
  D3["Death Realm D3: Throne of the Pale Sovereign (Raid Boss)"]

  SURF -- "Astral Ascent / Sky-Stairs" --> S1 --> S2 --> S3
  SURF -- "Buried Maw Ramp (Godscar)" --> U1 --> U2 --> U3
  SURF -- "Thalassor's Trench Stairs (Stormtide)" --> A1 --> A2 --> A3
  SURF -- "Pale Crossing Bridge (Umbral)" --> D1 --> D2 --> D3
```

> **Anti-Cookie-Cutter Topology Law (Owner, 2026-11-25 — "โครงสร้างดูเหมือนกันไปหมด"):**
> NEVER repeat the same `NW Entry -> 3 Hunt -> SE Boss/Exit` diagonal layout across realms or continents. Every continent and vertical realm MUST use a **distinct macro-topology & exploration flow** (e.g. Ring-Atoll, Twin-Bank River Crossing, Central Chasm Spiral, North-South Ceremonial Spine, Fjord Ridge, Volcano Caldera, Monsoon Island Chain, Star-Crater Highlands).

### Realm & Sub-Layer Rules
1. **`Surface (7 Continents, Continuous Zoom Overworld):`**
   - Built **outward** from our locked `Hearthbloom Basin` Step 5 v3 anchor (`35` pins immutable) -> `Godscar Heartlands` (`Hearthbloom` + `Clockwork Steppe` joined by `Kettle-Whistle Viaduct`) -> all **7 Continents** (`Godscar`, `Verdant`, `Frostbound`, `Cindervast`, `Stormtide`, `Umbral`, `Astral`).
   - Each continent is a modular high-detail painted plate registered on the world coordinate grid so smooth zooming transitions seamlessly from World Overview into Continent Detail with **Zero Repaint** of existing plates.
2. **`Sky Tower` Realm (`The Shattered Halo / Sky Spire` — 3 Altitude Tiers `S1 → S2 → S3`):**
   - **`S1` Lower Cloud-Rim:** `Starfall Anchorage` Save Camp + lower sky-island Hunter Zones + Field MVP + sky-stairs to `S2`.
   - **`S2` Mid Spire-Ring:** `Cascade Isles` Elite Hunter Zones, upward waterfalls, starlight bridges + Regional MVP + ascending spire stairs to `S3`.
   - **`S3` Upper Apex:** `Zenith Crown` Raid Staging Camp + Vanguard Elite + Sky-Archon Raid Boss Lair.
3. **`Under-Earth` Realm (`The Underroot Kingdom` & `The Buried Maw` — 3 Depth Tiers `U1 → U2 → U3`):**
   - **`U1` Upper Cavern:** Sunlit `Buried Maw` switchback ramp + `Underroot` Save Camp + 3 Open Hunter Zones + Field MVP + stairs to `U2`.
   - **`U2` Mid Depths:** `Forge-Hearth` Save Camp + `Molten Seam` & Sunken Clockwork Elite Hunter Zones + Regional MVP + Dragon-Gate bridge to `U3`.
   - **`U3` Abyssal Bedrock:** Raid Staging Save Camp + Vanguard Elite + `Living-Mountain Earth-Wyrm Lair` (`Bahamut-Triad`).
4. **`Underwater` Realm (`Thalassor's Sunken City` — Hybrid Porcelain Air-Bells & Parted-Sea, `A1 → A2 → A3` [v3 APPROVED]):**
   - **`A1` Sunlit Reef-Shelf:** `Reef-Gate Save Camp` Air-Dome + 3 Open Hunter Zones + `Anemone Sovereign` Field MVP + Trench Sea-Gate stairs to `A2`.
   - **`A2` Twilight Mid-Sea:** `Glazed Dome` Save Camp + 3 Elite Hunter Zones (Porcelain Gardens, Bell-Towers, Leviathan Bone-Fields) + `Bell-Warden` Regional MVP + Abyssal Bridge to `A3`.
   - **`A3` Midnight Abyss:** `Raid Staging` Air-Dome + 2 Vanguard Elite Zones + monumental cracked Porcelain Dome holding back `Thalassor`'s swirling maelstrom.
5. **`Death Realm` (`The Ashen Veil / Pale Crossing` — 3 Depth Tiers `D1 → D2 → D3`):**
   - Mythic warm-ash, weathered stone cairns, obsidian monoliths, still mirror-mist pools, and pale-celadon lanterns (**NO cliché bells** — bells stay exclusive to `Maro Bell` per owner 2026-11-25!), entered via a physical stone bridge across the mist-chasm in **Umbral**.
   - **`D1` Ashen Shore (Twin-Bank Mist-River):** Pale mist-river crossing + `Pale-Lantern Save Camp` + 3 Open Hunter Zones (Weeping Ash Groves, Shattered Kiln-Tombs, Mist-Reed Flats) + Field MVP + stone stair descent to `D2`.
   - **`D2` Sunken Ossuary (Ruined Cloister Grid):** `Censer-Hearth Save Camp` + 3 Elite Hunter Zones (Silent Stone Cloisters, Petrified Procession Road, Ash-River Aqueducts) + Regional MVP + Soul-Gate stairs to `D3`.
   - **`D3` Throne of the Pale Sovereign (West→East Cliff Peninsula):** Raid Staging Save Camp + 2 Vanguard Elite outcrops + monumental circular cracked-ash & obsidian-monolith amphitheater Raid Boss Lair overhanging the pale-mist void.
6. **Atlas UI — Continuous Pan/Zoom Open Map + 2-Level Vertical Selector:**
   - **Smooth Pan & Zoom Engine (Semantic LOD):** Drag to pan, scroll/pinch to zoom smoothly (`0.6x` World Overview → `2.5x+` Continent Detail cross-fade -> interactive pins & territory rings).
   - **Primary Realm Pills (`>= 44px`):** `Surface (7 Continents)` | `Underwater` | `Under-Earth` | `Sky Tower` | `Death Realm`.
   - **Secondary Floor Pills:** `Floor 1` | `Floor 2` | `Floor 3`, plus clickable physical `floor_passage` markers (`View Floor 2 ↓`) and filter toggles (`Save Camps` / `Hunter` / `Elite` / `MVP` / `Raid Boss`).
5. **MMORPG Playable Zone Ladder per Floor (Save Camp + Hunter Zones + MVPs + Raid Bosses — Owner, 2026-11-24):**
   Every sub-layer floor (`S1–S3`, `U1–U3`, `A1–A3`) is designed as a true Ragnarok Online / Lineage II style multi-floor gameplay progression — **not** a sightseeing diorama:
   - **Small Save Camp (`save_camp`) on EVERY Floor:** Each floor includes a cozy, clearly visible **small expedition camp / campfire outpost** near its entry threshold serving as a **Save Point** (respawn bind, potion/supply restock, gear repair, and party rally before diving into Hunter Zones or Raid Boss attempts).
   - **Floor 1 (`S1` / `U1` / `A1`) — Entry Save Camp + Open Hunter Zones + Field MVP:** Small Save Camp / harbor outpost, 3–4 wide open **Hunter Zones** (distinct mob habitats & party farming loops), 1 natural **Field MVP Arena**, and a guarded passage to Floor 2.
   - **Floor 2 (`S2` / `U2` / `A2`) — Forward Save Camp + Deep Elite Hunter Zones + Regional MVP:** Forward expedition Save Camp, contested party grinding loops, elite monster camps, ancient ruin pockets, 1 **Regional MVP Sanctuary**, and a sealed raid-threshold descending/ascending to Floor 3.
   - **Floor 3 (`S3` / `U3` / `A3`) — Raid Staging Save Camp + Endgame Vanguard + Raid Boss Lair:** Small staging Save Camp before the high-danger outer hunting approach leading into the iconic **Raid Boss / World Boss Lair** (`S3` Zenith Archon, `U3` Living-Mountain Earth-Wyrm `Bahamut-Triad`, `A3` `Thalassor the Trench-Swallower`).
   - **Seamless Open World — Zero Teleport Warps (Owner, 2026-11-24):** All floor transitions (`Surface <-> Floor 1 <-> Floor 2 <-> Floor 3`) are **physical, continuous Open-World passages** (`floor_passage`: spiral stone stairs, switchback ramps, arched trench bridges, sky-stairs/airships) — **NO loading-screen warps/teleports**. Clicking a passage marker on the Atlas switches the map floor view (`View Floor 2 ↓`) to follow the physical path.
   - **Clean Base Painting + Data Overlay:** Painted floor plates show spacious natural clearings, tiny lantern-lit Save Camps, continuous roads/stairs, and dramatic boss arenas (ZERO text/pins/UI painted in); the web Atlas overlays **Save Camp pins, Hunter/Elite Zone rings, Field/Regional MVP pins, Raid Boss pins, and Physical Floor-Passage markers (`floor_passage`)** directly from `world-godscar-atlas.json`.
6. **Atlas UI 2-Level Vertical Selector:**
   - Primary pills (`>= 44px`): `Surface` | `Sky` | `Underground` | `Abyssal`.
   - Secondary Floor/Depth pills (shown when in `Sky`, `Underground`, or `Abyssal`): `Floor 1` | `Floor 2` | `Floor 3` (e.g. `U1 Upper` / `U2 Mid` / `U3 Lair`), plus clickable vertical portal pins on each floor that jump directly to the connected floor above/below.

---

## 4. Modular Expansion Package ("Zero Repaint" Pipeline)

Every future continent or expansion ships as a self-contained **Map Package** — zero edits to older continent paintings:
1. **Geographic Seam Registration:** Declares `layer` (`surface` | `sky` | `depths`), world-grid anchor `(wx, wy, scale)`, and exact threshold coordinates (`travel_links`) on `world-godscar-atlas.json`.
2. **Continent Painted Plate:** Independent high-res `base.webp` (`<= 600 KB`) + marker JSON (`anchors`, `dungeon_anchors`, `hunting_anchors`).
3. **Hero Landmark Portraits (2–4 per continent):** High-impact scenic key art (`16:9` or `3:2` WebP `<= 250 KB`) for the continent's unforgettable focal spots.
4. **Threshold / Arrival Asset:** Visual card for the crossing moment (`Kettle-Whistle Viaduct`, `Pinion Terminus`, `Starfall Anchorage Rift-Dock`).

---

## 5. Vertical Slice #1 — Proof Before Scaling All 34 Districts

Before commissioning art for all 3 continents, ship **Vertical Slice #1** to prove the full Living Godscar Atlas experience end-to-end on `:8788`:
1. **Interactive World Atlas Component (`?r=world:world-history-cradle-of-embers`):**
   - Data-driven expandable canvas reading `content/studio/maps/world-godscar-atlas.json` with a `Surface / Sky` layer switcher (`>= 44px` pill toggle).
   - Displays `Hearthbloom Basin` (using our shipped Step 5 v3 painted silhouette) + `Clockwork Steppe` silhouette/plate + `Root-Train Viaduct` threshold + cloud-veiled expansion edges on `Surface`; switches cleanly to `The Shattered Halo` on `Sky`.
   - Clicking a continent drills directly into `?r=continent:<id>`.
2. **Hero Landmark Portrait Proof (3 iconic Hearthbloom focal spots):**
   - Attach bespoke Hero Landmark Portraits (reusing existing approved concept art in `art-refs-gpt-env/` first — `05`/`10` for **Maro Bell & Great Bell**, `03`/`07` for **Ondo Kiln**, `04`/`06` for **Linde Glaze** — plus 1 new GPT portrait for **Kettle-Whistle Viaduct**!) inside the record drawer / landmark modal so the owner immediately feels *"beautiful focal spots + navigable world"* with minimal rework.

---

## 6. Verification & Quality Gates
- Schema validation (`validate_studio_hierarchy.py --check`) and zero regressions in `atlas-web-record-map.test.mjs` + `atlas_records_probe.mjs` (`0px` overlap with `#zoneBgmDock` on desktop + phone).
- **Target Score >= 9.0/10 + Hunt-Zone Overlay Cross-Check (Owner, 2026-11-25):** Every newly generated continent/floor plate MUST be audited by independent `chatgpt-qa --backend codex` BOTH as a clean base plate AND with a rendered **Save Camp / Open & Elite Hunter Zone / Field & Regional MVP / Raid Boss Overlay Cross-Check** verifying real terrain fit, continuous Open-World routing, Tiny-Object Vastness, and distinct topology (`Score >= 9.0/10` target).
- `ATLAS_MAX_WORKERS=1 psrw ship --no-deploy` passes Gate 1 (`RESULT: GATE 1 PASS`).
