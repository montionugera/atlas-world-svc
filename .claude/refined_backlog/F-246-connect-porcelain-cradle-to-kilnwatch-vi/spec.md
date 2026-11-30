---
title: "Connect Porcelain Cradle to Kilnwatch via Lotus Kiln Rim and close two legacy Linde gates"
id: F-246
status: refined
from_idea: I-330
---

# Connect Porcelain Cradle to Kilnwatch via Lotus Kiln Rim and close two legacy Linde gates

## Goal

Connect `Porcelain Cradle` (`Linde Glaze`, `town-porcelain-loom-sanctuary`) to the central convergence hub `Kilnwatch` (`town-kilnwatch-bastion` in `district-kilnfire-terraces`) by promoting `hunting-area-lotus-kiln-rim` (`Lotus Kiln Rim`) from `mystery` to `canon` and wiring the P0 `link-porcelain-cradle--kilnfire-terraces` route (`Lotus Rim Stairs`), while closing the two legacy Linde-start danger gates (`town-draft-kiln-post <-> hunting-area-celadon-causeway` and `town-porcelain-loom-sanctuary <-> hunting-area-resin-arch-tunnel`) and maintaining 100% open-portal continent connectivity (`INV-04`, `GOV-01`, `GOV-07`, `GOV-09`).

## Architecture

- **Topology (`S1`)**:
  - Promote `hunting-area-lotus-kiln-rim` (`district-porcelain-cradle`, keeping `grid_coordinates: [1, 0]`, `floor_index: 0`) to `status: "canon"`, `map_id: "lotus-kiln-rim"`, `level_range: [10, 15]`, with `terrain_tile`, `asset_kit_bindings` (`player_scale_band_meters: [0.9, 1.2]`), `resident_npcs: []`, and `resident_spawns` strictly from `["spirit", "construct"]`.
  - Wire `town-porcelain-loom-sanctuary` (`North`, `open`) ↔ `hunting-area-lotus-kiln-rim` (`South`, `open`), and `hunting-area-lotus-kiln-rim` (`North`, `open`) ↔ `hunting-area-cinder-apron` (`South`, `open`), marking `link-porcelain-cradle--kilnfire-terraces` as `priority: "built"`. This connects `Linde Glaze -> Lotus Kiln Rim -> Cinder Apron Terraces -> Kilnwatch Bastion` with zero `DANGER_GAP >= 8` edges.
  - Close Legacy Gate 1 (`town-draft-kiln-post` ↔ `hunting-area-celadon-causeway`) and Legacy Gate 2 (`town-porcelain-loom-sanctuary` ↔ `hunting-area-resin-arch-tunnel`), removing all four corresponding entries from `continent-01-hearthbloom-basin.json:legacy_portals[]` and updating stale NPC/checklist prose with canonical town names.
  - Bridge the 18-node eastern/southern cluster (`Component B`) via `link-ash-bellows-trench--amber-root-hollows` (`priority: "built"`): `town-draft-kiln-post` (`East`, `open`) ↔ `hunting-area-resin-arch-tunnel` (`West`, `open`), eliminating both Lv 1–10 → Lv 14+ cliffs at `Linde Glaze` while keeping `Daro Post` and `Ondo Kiln` connected with level gap `0`.
- **Governance, Maps, DB & Tests**:
  - Update `world_history_and_concept.json` (`ogre_orc` and `lunar` `farming_area_id`, `stage_a_spokes_1_to_10`, `stage_b`, `stage_c`, `continent_chains[0].ordered_mainline_node_chain`, and governance checklist evidence).
  - Add `hunting-area-lotus-kiln-rim` to `content/studio/maps/hearthbloom-basin-painted.json:hunting_anchors` with `>= 0.05 * width` spacing, regenerate `content/maps/_manifest.runtime.json`, and update assertions in `tests/test_validate_studio_hierarchy.py` and `scripts/tests/atlas-web-record-map.test.mjs`.

## Out of scope

- UI/CSS/HTML layout changes (e.g., `#zoneBgmContainer` / `.record-map__legend` overlap fix, handled in M3).
- Step 5 final detailed map specification authoring (handled in M4).
- Modifying `F-198`, `F-234`, or promoting `release/1.35`.
- Renaming stable node `id`s or `map_id`s (`town-porcelain-loom-sanctuary`, `town-draft-kiln-post`, etc.).

## Acceptance criteria

- [ ] **R2 (`Lotus Kiln Rim` canon promotion & ecology):** `content/studio/nodes/continent-01-hearthbloom-basin/district-porcelain-cradle/hunting-area-lotus-kiln-rim.json` is promoted from `mystery` to `canon` with `unitContract: "metres-v1"`, `map_id: "lotus-kiln-rim"`, `level_range: [10, 15]`, `grid_coordinates: [1, 0]`, `floor_index: 0`, valid `terrain_tile`, `asset_kit_bindings` (`player_scale_band_meters: [0.9, 1.2]`), `resident_npcs: []`, `resident_spawns` using only `district-porcelain-cradle` `ecological_monster_families` (`spirit`, `construct`), and all 5 `quality_checklist` pillars `verified: true`.
- [ ] **R2 (Bidirectional `Linde Glaze` ↔ `Lotus Kiln Rim` ↔ `Cinder Apron` ↔ `Kilnwatch Bastion` portals):** Open bidirectional portals (`INV-03` inverse directions, valid `400x400` edge `trigger_box_meters`/`arrival_point_meters`) connect `town-porcelain-loom-sanctuary` (`North`) ↔ `hunting-area-lotus-kiln-rim` (`South`) and `hunting-area-lotus-kiln-rim` (`North`) ↔ `hunting-area-cinder-apron` (`South`); `district-porcelain-cradle.json` `grid_nodes`/`portal_edges` match `INV-02`; and `link-porcelain-cradle--kilnfire-terraces` in `content/studio/continents/continent-01-hearthbloom-basin.json` has `priority: "built"`.
- [ ] **R3 (Close 2 legacy gates near Linde start):** `town-draft-kiln-post` ↔ `hunting-area-celadon-causeway` and `town-porcelain-loom-sanctuary` ↔ `hunting-area-resin-arch-tunnel` portals are closed (`hunting-area-celadon-causeway.West: null`, `town-porcelain-loom-sanctuary.East: null`, and `town-draft-kiln-post.East` / `hunting-area-resin-arch-tunnel.West` rewired off Linde start), stale NPC greetings/rationales/checklists referencing those legacy doors are updated using canonical town names, and all four corresponding entries (2 pairs) are removed from `continent-01-hearthbloom-basin.json:legacy_portals[]`.
- [ ] **R3 (`INV-04` & `GOV-*` continuity):** `link-ash-bellows-trench--amber-root-hollows` is set to `priority: "built"` with bidirectional `open` portals (`town-draft-kiln-post.East` ↔ `hunting-area-resin-arch-tunnel.West`) so 100% of canon nodes remain reachable from `town-lantern-hollow` (`INV-04`), and `content/studio/world_history_and_concept.json` (`GOV-01` `ogre_orc`/`lunar` `farming_area_id`, `GOV-07` reachability, `GOV-09` `spoke-03..06` and non-repeating 21-node `ordered_mainline_node_chain`) matches the live open portals.
- [ ] **Runtime manifest & painted map sync:** `python3 scripts/compile_world_maps.py` regenerates `content/maps/_manifest.runtime.json` cleanly, `python3 scripts/compile_world_maps.py --check` exits 0, and `content/studio/maps/hearthbloom-basin-painted.json` (`hunting_anchors` including `hunting-area-lotus-kiln-rim` at `{"x": 48.0, "y": 22.0}`) preserves `>= 0.05 * width` spacing across all markers.
- [ ] **Studio, governance & canon-name gates:** `python3 scripts/validate_studio_hierarchy.py --check`, `python3 scripts/studio_world_governance.py --check`, and `node scripts/check_canon_names.mjs` all exit 0 with zero retired town names in any edited or added file and zero `.html`/`.css` modifications.
- [ ] **DB & test verification:** `python3 scripts/build_catalog_db.py`, `python3 -m unittest tests.test_validate_studio_hierarchy tests.test_record_map`, `cd scripts && node --test --test-concurrency=1 tests/catalog-canon.test.mjs tests/catalog-records.test.mjs tests/canon-names.test.mjs tests/atlas-web-records.test.mjs tests/atlas-web-record-map.test.mjs`, and `./scripts/fastcheck.sh` all pass cleanly.
