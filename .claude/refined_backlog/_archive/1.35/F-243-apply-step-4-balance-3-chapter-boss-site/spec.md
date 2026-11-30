---
title: "Apply Step 4 balance, 3 chapter boss sites, and hunting/boss map pins"
id: F-243
status: refined
from_idea: I-328
---

# Apply Step 4 balance, 3 chapter boss sites, and hunting/boss map pins

## Problem

Owner approved Option A (Step 4) on 2026-11-21: apply the GPT Balance v2 decisions to studio data, add the 3 Chapter Boss Sites as real nodes, and draw both the 3 Chapter Boss Sites and the 11 canon Hunting Grounds on the Hearthbloom painted map so combat & boss progression read clearly across the whole basin.

## Sketch

1. **Apply Step 4 balance to Hearthbloom studio data:**
   - Retune `dungeon-sap-heart-cistern` (Ondo, Ch I) `level_range` to `[20, 25]` and `dungeon-spice-kiln-cellar` (Tava, Ch II) `level_range` to `[28, 32]` (syncing parent district `grid_nodes` too).
   - Mark `gameplay_role.status = "applied"` on all 9 existing dungeons and `geography.gameplay.status = "applied"` on all 11 Hearthbloom districts.
2. **Add 3 Chapter Boss Site nodes (`status: "mystery"`, `map_id: null`, `node_type: "dungeon"`, `gameplay_role.verdict: "boss_site"`, `status: "applied"`):**
   - `dungeon-boss-great-bell` ("The Great Bell Spire", Ch 0 — Bellkeeper, Lv `[13, 15]`, in `district-teacup-meadows`)
   - `dungeon-boss-still-kiln` ("The Still Kiln Sanctuary", Ch I — Brass Castellan, Lv `[20, 25]`, in `district-amber-root-hollows`)
   - `dungeon-boss-remembrance-kiln` ("The Remembrance Kiln", Ch II — Jubilant Collector, Lv `[28, 32]`, in `district-cinnamon-bellows-bluff`)
   - Register each in its parent district's `grid_nodes`.
   - Extend `GAMEPLAY_VERDICTS` in `scripts/validate_studio_hierarchy.py` to include `"boss_site"` (allowing `chapter`) and validate `hunting_anchors` in GEO-13.
3. **Draw Boss Sites & Canon Hunting Grounds on the painted map:**
   - Create two new distinct SVG map badges:
     - `boss_site.svg`: dark-violet/crimson-gold **crowned horned-star crest** (`48px`) — unmistakably a Chapter Boss climax site.
     - `hunting_area.svg`: compact olive-amber **crossed-swords circle** (`30px` graphic in `44px` hit box) — clearly reads as monster hunting territory without overpowering towns/dungeons.
   - Add explicit `dungeon_anchors` for the 3 boss sites and explicit `hunting_anchors` for the 11 canon hunting areas in `hearthbloom-basin-painted.json` (organic terrain placement, 0 label collisions with town pills).
   - Update `record_map.py`, `records.py`, `02c_records_search.js`, and `01_shell_and_styles.html` to emit & render `boss_site` and `hunting_area` markers, show the dynamic legend (omitting the "still a proposal" note when roles are applied), and include a clean toggle button for hunting grounds so the user can view with or without hunting pins.

## Out of scope

New 3D geometry for boss arenas (`map_id` stays `null` under `mystery` discipline), renaming legacy town nodes (I-264), Step 5 final map repaint.

## Acceptance criteria

- [ ] Ondo dungeon is Lv `[20, 25]`, Tava dungeon is Lv `[28, 32]`, all 9 dungeons + 11 districts have `status: "applied"`.
- [ ] All 3 Chapter Boss Sites exist as valid studio nodes (`validate_studio_hierarchy.py` passes cleanly with 0 errors).
- [ ] Painted map renders 11 towns/hub + 9 dungeons + 3 boss sites + 11 canon hunting grounds (34 clickable pins, 7 distinct SVG silhouettes), with a working hunting-ground visibility toggle.
- [ ] Desktop (1280x800) and phone (390x844) screenshots reviewed by a fresh unprimed visual reviewer; 0 bounding-box overlaps between non-town pins and town name pills; real-click check passes.
- [ ] `scripts/tests/atlas-web-record-map.test.mjs` and Gate 1 (`psrw ship --no-deploy`) pass; `design-brief.md` and `critique.md` present.
