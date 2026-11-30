---
title: "Wave 3 9+ Top-Down Map Upgrade: Underwater Abyssal A1-A3"
id: F-280
from_idea: I-364
status: refined
---

# I-364: Wave 3 9+ Top-Down Map Upgrade — Underwater Abyssal A1–A3

## Goal
Upgrade the 3 Underwater Abyssal map plates (`abyssal-a1.webp` 8.5, `abyssal-a2.webp` 8.2, `abyssal-a3.webp` 8.4) to **9+/10 steep ~80° top-down painterly MMORPG cartography** with luminous high-contrast porcelain seabed causeways, zero disconnected arenas, and unmistakable A1 → A2 → A3 depth progression.

## Acceptance Criteria
- [ ] All 3 raw full-res PNGs (`1672×941`) generated via ChatGPT (`from @claudia`) in one cohesive thread and saved under `~/.local/state/atlas-lane/maps/godscar-abyssal-a{1,2,3}-v2-full.png`.
- [ ] All 3 plates audited by independent Codex Vision QA (`chatgpt-qa --backend codex`) with zero baked text/UI and verified pin coordinates.
- [ ] Optimized WebP plates installed at `content/studio/maps/painted/world-godscar/abyssal-a{1,2,3}.webp` and all pins/routes aligned in `content/studio/maps/world-godscar-atlas.json`.
- [ ] Gate 1 (`psrw ship --no-deploy`) passes, `catalog.db` rebuilt (`0 unresolved`), and `:8788` verified live (`HTTP 200`).
