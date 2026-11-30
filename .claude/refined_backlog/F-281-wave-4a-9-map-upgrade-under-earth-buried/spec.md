---
title: "Wave 4A 9+ Map Upgrade: Under-Earth Buried Maw U1-U3"
id: F-281
from_idea: I-365
status: refined
---

# I-365: Wave 4A 9+ Map Upgrade — Under-Earth Buried Maw U1–U3

## Goal
Upgrade the 3 Under-Earth Buried Maw map plates (`underground-u1.webp` 8.5, `underground-u2.webp` 8.3, `underground-u3.webp` 8.7) to **9+/10 steep ~80° top-down painterly MMORPG cartography** with crisp lantern-lit stone cavern roads, unmistakable save camps, canyon depth on U2, and a clearly defined circular boss fighting floor on U3.

## Acceptance Criteria
- [ ] All 3 raw full-res PNGs (`1672×941`) generated via ChatGPT (`from @claudia`) in one cohesive thread and saved under `~/.local/state/atlas-lane/maps/godscar-underearth-u{1,2,3}-v4-full-20261126.png`.
- [ ] All 3 plates audited by independent Codex Vision QA (`chatgpt-qa --backend codex`) with zero baked text/UI and verified pin coordinates.
- [ ] Optimized WebP plates installed at `content/studio/maps/painted/world-godscar/underground-u{1,2,3}.webp` and all pins/routes aligned in `content/studio/maps/world-godscar-atlas.json`.
- [ ] Gate 1 (`psrw ship --no-deploy`) passes, `catalog.db` rebuilt (`0 unresolved`), and `:8788` verified live (`HTTP 200`).
