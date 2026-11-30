---
title: "Wave 2 9+ Top-Down Map Upgrade: Stormtide, Embercaldera, Astral"
id: F-279
from_idea: I-363
status: refined
---

# I-363: Wave 2 9+ Top-Down Map Upgrade — Stormtide, Embercaldera, Astral

## Goal
Upgrade the remaining 3 Surface Continent open-map plates (`continent-stormtide.webp` 8.4, `continent-cindervast.webp` -> `continent-embercaldera.webp` 8.5, `continent-astral.webp` 8.6) to **9+/10 steep ~80° top-down painterly MMORPG cartography**.

## Acceptance Criteria
- [ ] All 3 raw full-res PNGs (`1672×941`) generated via ChatGPT (`from @claudia`) and saved under `~/.local/state/atlas-lane/maps/godscar-continent-{stormtide,embercaldera,astral}-v2-full.png`.
- [ ] All 3 plates audited by independent Codex Vision QA (`chatgpt-qa --backend codex`) with zero baked text/UI and verified pin coordinates.
- [ ] Optimized WebP plates installed at `content/studio/maps/painted/world-godscar/` and all pins/routes aligned in `content/studio/maps/world-godscar-atlas.json`.
- [ ] Gate 1 (`psrw ship --no-deploy`) passes, `catalog.db` rebuilt (`0 unresolved`), and `:8788` verified live (`HTTP 200`).
