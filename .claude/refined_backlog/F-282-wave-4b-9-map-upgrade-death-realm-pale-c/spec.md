---
title: "Wave 4B 9+ Map Upgrade: Death Realm Pale Crossing D1-D3"
id: F-282
from_idea: I-366
status: refined
---

# I-366: Wave 4B 9+ Map Upgrade — Death Realm Pale Crossing D1–D3

## Goal
Upgrade the final 3 Death Realm Pale Crossing map plates (`death-d1.webp` 8.4, `death-d2.webp` 8.6, `death-d3.webp` 8.7) to **9+/10 steep ~78° top-down painterly MMORPG cartography** with crisp dark-curbed lantern roads, unmistakable save camps & boss arenas, and zero ambiguous connections.

## Acceptance Criteria
- [ ] All 3 raw full-res PNGs (`1672×941`) generated via ChatGPT (`from @claudia`) in one cohesive thread and saved under `~/.local/state/atlas-lane/maps/godscar-death-d{1,2,3}-v4-full-20261126.png`.
- [ ] All 3 plates audited by independent Codex Vision QA (`chatgpt-qa --backend codex`) with zero baked text/UI and verified pin coordinates.
- [ ] Optimized WebP plates installed at `content/studio/maps/painted/world-godscar/death-d{1,2,3}.webp` and all pins/routes aligned in `content/studio/maps/world-godscar-atlas.json`.
- [ ] Gate 1 (`psrw ship --no-deploy`) passes, `catalog.db` rebuilt (`0 unresolved`), and `:8788` verified live (`HTTP 200`).
