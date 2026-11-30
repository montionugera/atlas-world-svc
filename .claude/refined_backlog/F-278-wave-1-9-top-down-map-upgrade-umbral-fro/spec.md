---
title: "Wave 1 9+ Top-Down Map Upgrade: Umbral, Frostbound, Verdant"
id: F-278
from_idea: I-362
status: refined
---

# I-362: Wave 1 9+ Top-Down Map Upgrade — Umbral, Frostbound, Verdant

## Goal
Upgrade the 3 lowest-scoring Surface Continent open-map plates (`continent-umbral.webp` 7.9, `continent-frostbound.webp` 8.1, `continent-verdant.webp` 8.2) to **9+/10 steep ~78° top-down painterly MMORPG cartography** matching `godscar-topdown-master-v2-full.png` and `Sky Tower S1–S3`.

## Design Fixes (from Codex Vision QA Baseline)
1. **Umbral (7.9 → 9+):** Replace muted foggy low-contrast panorama with crisp, luminous moonlit-violet steep top-down cartography — high-contrast silver-cobblestone roads, unmistakable twin mesas, luminous lantern-lit settlements, clearly readable dungeon entrances, and Pale Crossing Mist-Bridge on the west edge.
2. **Frostbound (8.1 → 9+):** Replace snow-swallowed panorama with crisp sapphire-gold steep top-down cartography — warm torch-lit cleared stone highways cutting clearly across glaciers/fjords, iconic fortified timber-and-stone towns, unmistakable dungeon portals, and aurora-lit glacier spine.
3. **Verdant (8.2 → 9+):** Replace foreshortened dense-canopy panorama with crisp emerald-gold steep top-down cartography — sunlit white-stone raised causeways & arched river bridges cutting cleanly through giant banyan canopies, unmistakable tree-city & sun-pyramid silhouettes, and zero northern compression.

## Acceptance Criteria
- [ ] All 3 raw full-res PNGs (`1672×941`) generated via ChatGPT (`from @claudia`) and saved under `~/.local/state/atlas-lane/maps/godscar-continent-{umbral,frostbound,verdant}-v2-full.png`.
- [ ] All 3 plates audited by independent Codex Vision QA (`chatgpt-qa --backend codex`) with zero baked text/UI and verified pin coordinates.
- [ ] Optimized WebP plates installed at `content/studio/maps/painted/world-godscar/continent-{umbral,frostbound,verdant}.webp` and all pins/routes aligned in `content/studio/maps/world-godscar-atlas.json`.
- [ ] Gate 1 (`psrw ship --no-deploy`) passes, `catalog.db` rebuilt (`0 unresolved`), and `:8788` verified live (`HTTP 200`).
