---
title: "Dungeon Wave 1: Overhaul Under-Earth U1-U3 into True Multi-Chamber Dungeons (6 Zones/Floor)"
id: F-285
from_idea: I-369
status: refined
---

# I-369: Dungeon Wave 1 — Overhaul Under-Earth U1–U3 into True Multi-Chamber Dungeons

## Goal
Repaint Under-Earth U1, U2, and U3 as **true sprawling MMORPG multi-chamber dungeons** (tiny ~5% campfire outpost at the entrance, ZERO town plazas or market stalls, 85%+ wild hostile hunting chambers/tunnels with 6 distinct hunting zones per floor = 18 hunting zones), verify via independent Codex Vision QA, wire all 18 zones to real Game DB `hunting_area` nodes with connected routes in `world-godscar-atlas.json`, pass Gate 1, and verify live on `:8788`.

## Acceptance Criteria
- [ ] Raw 16:9 PNGs (`1672×941`) for True Dungeon `U1`, `U2`, `U3` generated via ChatGPT (`from @claudia`) and audited by Codex Vision QA (`chatgpt-qa --backend codex`, zero baked text, true hostile dungeon look, tiny entry outpost only).
- [ ] WebP plates installed at `content/studio/maps/painted/world-godscar/underground-u{1,2,3}.webp`.
- [ ] Each of `u1`, `u2`, `u3` has 6 linked hunting zones (18 total) with real Game DB `hunting_area` nodes, connected routes, and `INV-01..07` + `catalog.db` (`0 unresolved`) passing.
- [ ] Gate 1 (`psrw ship --no-deploy`) passes and `:8788` verified live (`HTTP 200`).
