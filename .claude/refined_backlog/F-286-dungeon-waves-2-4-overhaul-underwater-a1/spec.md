---
title: "Dungeon Waves 2-4: Overhaul Underwater A1-A3, Sky Tower S1-S3, Death Realm D1-D3 into True Dungeons (6 Zones/Floor)"
id: F-286
from_idea: I-370
status: refined
---

# I-370: Dungeon Waves 2–4 — True Multi-Chamber Dungeons for Underwater A1–A3, Sky Tower S1–S3, Death Realm D1–D3

## Goal
Install all 9 remaining True Dungeon floor plates (`abyssal-a{1,2,3}.webp`, `sky-s{1,2,3}.webp`, `death-d{1,2,3}.webp`), expand each floor to **6 distinct hostile hunting chambers/wings** (54 zones across 9 floors, +18 new `hunting_area` Game DB nodes), connect every chamber with dashed routes in `world-godscar-atlas.json`, verify `INV-01..07` + `catalog.db` (`0 unresolved`), pass Gate 1 (`psrw ship --no-deploy`), and verify live on `:8788`.

## Acceptance Criteria
- [ ] All 9 True Dungeon WebP plates (`1672×941`) installed under `content/studio/maps/painted/world-godscar/`.
- [ ] All 9 dungeon floors have 6 linked hunting zones (54 total) with real Game DB `hunting_area` nodes, connected routes, and `INV-01..07` + `catalog.db` (`0 unresolved`) passing.
- [ ] Gate 1 (`psrw ship --no-deploy`) passes and `:8788` verified live (`HTTP 200`).
