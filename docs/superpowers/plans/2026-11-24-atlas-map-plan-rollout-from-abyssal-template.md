# Project Atlas — Map Plan Rollout Guide (Abyssal Underwater Template -> All Map Areas & Sessions)

> **Date:** 2026-11-24  
> **Source Template:** Layer 4 — `Abyssal Layer (Thalassor's Sunken City)` (`docs/superpowers/specs/2026-11-23-living-godscar-world-atlas-spec.md`, ChatGPT `6b04633e-82ec-83ec-b13d-5f0b4509ab03`, staged `f260-stage/abyssal.webp`, Checker `7/10 CONDITIONAL_PASS`)  
> **Scope:** Distribute the validated underwater map-plan structure across all remaining Project Atlas map layers, continents, and 3D town environments.

---

## 1. Core Template Extracted from the Underwater (Abyssal) Map Plan

The **Abyssal Layer** plan (`Thalassor's Sunken City`) established the repeatable blueprint for every Atlas map area:

1. **Consistent Camera & Style Lock:**
   - **65–70° steep top-down cartographic projection** matching locked `hearthbloom-step5-v3-full.png` (never side-view or front-tilted diorama).
   - Painterly gouache/watercolor brushwork, **Tiny-Object Vastness** scale, and high-contrast readability between lit pathways, focal landmarks, and deep/negative terrain.
2. **Continuous Navigable Network (No Scattered Blobs):**
   - Every sub-region is linked by continuous, readable travel arteries (e.g., celadon-porcelain causeways, arched aqueducts, pressurized walkways, bridges, or descent roads).
3. **Explicit Entry Seams & Modular Expansion Margins:**
   - Declare exact entry thresholds connecting to adjacent layers/continents (e.g., NW `Thalassor's Trench Descent` from Surface) and fade outer margins smoothly so future expansions stitch in with **Zero Repaint** of older plates.
4. **World Overview + Related Visual Asset Anchoring:**
   - Every generation brief attaches: (a) locked `hearthbloom-step5-v3-full.png`, (b) World Overview (`cala-7c-v1-1.png` / `godscar-continental`), and (c) relevant architectural/biome concept refs from `~/asset-studio-private/atlas-3d-plan/art-refs-gpt-env/` (e.g., `04-linde-glaze-porcelain-garden-city.png`, `15-the-cala-knight-nine-chapter-atlas.png`).
5. **Strict Negative Rules:**
   - **ZERO** text, labels, map pins, icons, compass rose, decorative frames/borders, or UI overlays.
6. **Verification Gate:**
   - Independent Checker (`~/.local/bin/chatgpt-qa --backend codex`) + compressed WebP (`<= 600 KB` for Tier 0/1 plates, `<= 250 KB` for Tier 3 Hero Portraits).

---

## 2. Rollout Plan Across All Remaining Atlas Map Areas & Sessions

### A. World & Vertical Realm Sub-Layers (`wD:p34` — `F-260` Living Godscar Atlas)

> **Owner Update (2026-11-24):** Each vertical realm (`Sky`, `Underground`, `Abyssal`) is split into **3 discrete altitude/depth sub-layers (`Floor 1 → 2 → 3`)** so no single 16:9 plate is overcrowded and every floor preserves `hearthbloom-step5-v3-full.png`'s spacious `65–70°` top-down Tiny-Object Vastness. Every floor follows the **MMORPG Playable Zone Ladder**: Safe Outpost -> 3–4 Open **Hunter Zones** -> **Field/Regional MVP Arena** -> Floor Portal -> **Floor 3 Raid Boss Lair** (clean painted terrain + data-driven web overlay pins for Hunter Zones, MVPs, and Raid Bosses).

| Realm | Sub-Layers (`Floor 1 → 2 → 3`) | Rollout Action Using Abyssal Template |
|---|---|---|
| **Surface (`L0`)** | `L0` Godscar Heartlands -> 7 Continents | Keep `surface` v3 (`7/10`) as expandable overland base (`Hearthbloom` <-> `Kettle-Whistle Viaduct` <-> `Clockwork Steppe` + 3 vertical entry portals to `S1`, `U1`, `A1`). |
| **Abyssal (`A1 → A2 → A3`)** | `A1` Sunlit Reef & `Thalassor's Trench` Harbor → `A2` Twilight `Glazed Dome Quarter` & Sunken Aqueducts → `A3` Midnight `Indigo Vortex Sanctum` | Split into 3 dedicated spacious `65–70°` top-down plates linked by explicit trench/archway descent seams (`A1` coastal reef -> `A2` porcelain domes -> `A3` maelstrom crater). |
| **Underground (`U1 → U2 → U3`)** | `U1` `Buried Maw` Sunlit Descent & `Underroot Kingdom` → `U2` `Molten Seam` & Sunken Clockwork → `U3` `Living-Mountain Earth-Wyrm Lair` | Split into 3 dedicated spacious `65–70°` top-down plates so `U1` town, `U2` magma-clockwork canyons, and `U3` coiled stone dragon (`Bahamut-Triad`) each breathe with crisp continuous roads. |
| **Sky (`S1 → S2 → S3`)** | `S1` Cloud-Rim `Starfall Anchorage` & `Dimensional Rift` → `S2` Mid-Ring `Cascade Isles` (Upward Waterfalls & Tether-Bridges) → `S3` Apex `Zenith Crown` Citadel | Split into 3 dedicated spacious `65–70°` top-down plates so cloud-sea depth, unbroken starlight bridges, upward cascades, and celestial citadel never fight for space. |

### B. Continent & District Expansion Packages (`content/world/fabric/continent-01..13`)

Each future continent/region ships as a self-contained **Modular Map Package**:
1. **Seam Registration** in `content/studio/maps/world-godscar-atlas.json` (`layer`, world-grid `(wx, wy, scale)`, `travel_links`).
2. **Tier 1 Painted Plate** (`base.webp <= 600 KB` + `anchors` / `dungeon_anchors` / `hunting_anchors`).
3. **Tier 3 Hero Landmark Portraits** (`2–4` per continent, `<= 250 KB` WebP) for focal landmarks.
4. **Threshold / Arrival Card** for the crossing moment (`Viaduct`, `Rift-Dock`, `Trench Descent`).

### C. 3D Town & Environment Sessions (`wF:p5C` — `F-261` Maro Bell v2, `F-262` Linde Glaze, & Future Towns)

| Town / Environment | Active / Planned Scope | Alignment with Map Plan |
|---|---|---|
| **Maro Bell v2** (`F-261` M3 -> M4+ shaders/water/lighting) | Asymmetric cliffside ramparts, 4-arch bridge, crescent quay, Bell Sanctuary | Keep Tier 2 3D layout, waterfront quay, and NE aqueduct/bridge sightlines aligned with `hearthbloom-step5-v3-full.png` and the `Maro Bell` Hero Landmark Portrait (`05`/`10`). |
| **Linde Glaze** (`F-262` M4 -> M5+ Conservatory Dome / Wisteria Gazebo / Guild Hall) | Celadon-porcelain domes, Delft tile plazas, water-gardens, curved walks | Preserve the signature celadon-porcelain dome & arched causeway language that also serves as the architectural motif reference (`04-linde-glaze-porcelain-garden-city.png`) for the Abyssal `Glazed Dome Quarter`. |
| **Ondo Kiln & Remaining Starter/Hub Towns** | Future 3D town builds (`03`/`07` concept boards) | Start every town build from its Tier 1 map anchor, Hero Landmark Portrait (`03`/`07`), and explicit road/portal exit seams (`Kilnwatch Bastion`, `Kettle-Whistle Viaduct` approach). |
